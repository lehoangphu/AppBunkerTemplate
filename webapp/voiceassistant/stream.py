"""Full-duplex voice bridge: the browser's live microphone ↔ the Azure OpenAI realtime model.

The one-shot ``/reply`` endpoint (see :mod:`api`) answers a whole utterance at a time, so the user
must wait for the assistant to finish before speaking again. This module gives the assistant a
*persistent* realtime session instead, so the two can talk over each other: the browser streams its
microphone continuously and hears the reply as it is spoken, and the moment the user starts talking
the model stops — true barge-in.

Why a server proxy at all? The realtime socket only accepts the real Azure subscription key, sent as
a request header the browser cannot set, and this resource is not in a region that issues browser-
usable ephemeral WebRTC credentials. So the browser holds a WebSocket to *us*, we hold the keyed
WebSocket to Azure, and this module pumps audio and events between the two.

Barge-in and turn-taking are the model's job, not ours: the session runs Azure *server VAD* with
``interrupt_response`` on, so Azure detects when the user starts and stops speaking, cancels its own
in-flight reply when interrupted, and auto-creates the next response. We only forward events and
persist transcripts. The ``function_call`` events the model emits are the seam for giving the
assistant actions later; forwarding one more event type here is all that takes.
"""

from __future__ import annotations

import base64
import json
import threading

from . import realtime, store

# Persistence is best-effort: a database problem must degrade to a memoryless chat, never break the
# live conversation. get_engine() raises RuntimeError when unconfigured, which is an ordinary state.
STORE_ERRORS = (Exception,)

# Server-side voice-activity detection. These are the knobs that decide how eagerly the model treats
# incoming sound as the user starting to speak (and so how eagerly it interrupts itself):
#   threshold          – how loud, relative to noise, counts as speech (0–1; higher = less trigger-happy)
#   prefix_padding_ms  – audio kept before the detected start, so the first syllable is not clipped
#   silence_duration_ms– how long a pause ends the user's turn
#   create_response    – auto-answer once the user's turn ends (no manual response.create)
#   interrupt_response – cancel the assistant's in-flight reply the instant the user speaks (barge-in)
TURN_DETECTION = {
    "type": "server_vad",
    "threshold": 0.5,
    "prefix_padding_ms": 300,
    "silence_duration_ms": 600,
    "create_response": True,
    "interrupt_response": True,
}

# Long enough to seed real continuity, capped so the first turn's latency and token cost stay bounded.
HISTORY_TURNS = 20

# How long to wait for the browser's opening handshake before giving up on a socket.
HELLO_TIMEOUT = 10


def _session(voice: str) -> dict:
    """The persistent realtime session: like the one-shot one, but with server VAD driving turns.

    Add a ``tools`` key here to give the assistant actions; the surrounding pump does not change.
    """
    return {
        "type": "realtime",
        "instructions": realtime.INSTRUCTIONS,
        "output_modalities": ["audio"],
        "audio": {
            "input": {
                "format": {"type": "audio/pcm", "rate": realtime.SAMPLE_RATE},
                "turn_detection": TURN_DETECTION,
                "transcription": {"model": realtime.TRANSCRIBE_MODEL},
            },
            "output": {
                "format": {"type": "audio/pcm", "rate": realtime.SAMPLE_RATE},
                "voice": voice,
            },
        },
    }


def _load_history(conversation_id: str) -> list[tuple[str, str]]:
    if not conversation_id:
        return []
    try:
        return [
            (row["role"], row["text"])
            for row in store.list_messages(conversation_id=conversation_id)
        ]
    except STORE_ERRORS:
        return []


def _persist(conversation_id: str, role: str, text: str) -> None:
    if not conversation_id or not text:
        return
    try:
        store.add_message(conversation_id=conversation_id, role=role, text=text)
    except STORE_ERRORS:
        pass  # the live conversation is unaffected; only its memory is lost


def _open_azure():
    """Connect the keyed realtime socket, preferring the deployment that last answered."""
    import websockets.sync.client as wsc  # lazy: the app still starts without the dependency

    host = realtime.endpoint().split("://", 1)[-1]
    key = realtime.api_key()

    order = realtime.deployments()
    if realtime._chosen in order:
        order = [realtime._chosen] + [d for d in order if d != realtime._chosen]

    last_error: Exception | None = None
    for deployment in order:
        url = f"wss://{host}/openai/v1/realtime?model={deployment}"
        try:
            conn = wsc.connect(
                url,
                additional_headers={"api-key": key},
                open_timeout=realtime.CONNECT_TIMEOUT,
                max_size=None,
            )
            realtime._chosen = deployment
            return conn
        except Exception as exc:  # noqa: BLE001 — try the next deployment, then report
            last_error = exc
    raise realtime.RealtimeError(
        f"Could not reach the realtime service: {last_error}"
        if last_error
        else "No realtime deployment is configured."
    )


def _to_client(ws, payload: dict) -> bool:
    """Send one event to the browser. Returns False once the socket is gone."""
    try:
        ws.send(json.dumps(payload))
        return True
    except Exception:  # noqa: BLE001 — the browser hung up; the caller should stop
        return False


def _pump_from_azure(azure, ws, conversation_id: str, stop: threading.Event) -> None:
    """Forward model events to the browser and persist finished transcripts.

    Runs on its own thread so it can read Azure while the main thread reads the browser. It is the
    *only* writer to the browser socket, and the only reader of the Azure socket, so no lock is
    needed between the two directions.
    """
    try:
        for raw in azure:
            if stop.is_set():
                break
            event = json.loads(raw)
            kind = event.get("type", "")

            if kind == "response.output_audio.delta":
                # Base64 PCM16 @ 24 kHz — forwarded as-is; the browser schedules it for playback.
                if not _to_client(ws, {"t": "audio", "b64": event.get("delta", "")}):
                    break
            elif kind == "input_audio_buffer.speech_started":
                # The user has started talking: the browser must flush any queued reply audio so the
                # assistant falls silent immediately (the model has already cancelled its reply).
                if not _to_client(ws, {"t": "speech_started"}):
                    break
            elif kind == "input_audio_buffer.speech_stopped":
                if not _to_client(ws, {"t": "speech_stopped"}):
                    break
            elif kind == "response.output_audio_transcript.delta":
                if not _to_client(ws, {"t": "assistant_delta", "text": event.get("delta", "")}):
                    break
            elif kind == "response.output_audio_transcript.done":
                text = event.get("transcript", "") or ""
                _to_client(ws, {"t": "assistant_done", "text": text})
                _persist(conversation_id, "assistant", text)
            elif kind == "conversation.item.input_audio_transcription.completed":
                text = event.get("transcript", "") or ""
                _to_client(ws, {"t": "user", "text": text})
                _persist(conversation_id, "user", text)
            elif kind == "response.done":
                status = (event.get("response") or {}).get("status", "")
                _to_client(ws, {"t": "response_done", "status": status})
            elif kind == "error":
                message = (event.get("error") or {}).get("message", "") or "Realtime error."
                _to_client(ws, {"t": "error", "error": message})
    except Exception:  # noqa: BLE001 — Azure closed or a frame was malformed; end the session
        pass
    finally:
        stop.set()
        try:
            ws.close()
        except Exception:  # noqa: BLE001
            pass


def bridge(ws) -> None:
    """Handle one browser voice session end to end. ``ws`` is a flask-sock ``Server``.

    Protocol with the browser:
      • first message is JSON ``{"type": "start", "conversationId", "voice"}``
      • thereafter, binary frames are raw PCM16 @ 24 kHz microphone audio
      • a JSON ``{"type": "stop"}`` (or a closed socket) ends the session
    """
    try:
        hello_raw = ws.receive(timeout=HELLO_TIMEOUT)
    except Exception:  # noqa: BLE001
        return
    if not hello_raw:
        return
    try:
        hello = json.loads(hello_raw)
    except (ValueError, TypeError):
        hello = {}
    if hello.get("type") != "start":
        return

    if not realtime.is_enabled():
        _to_client(ws, {"t": "error", "error": "The voice assistant is not configured."})
        return

    conversation_id = store.clean_conversation_id(hello.get("conversationId", ""))
    voice = realtime.clean_voice(hello.get("voice"))
    history = _load_history(conversation_id)

    try:
        azure = _open_azure()
    except realtime.RealtimeError as exc:
        _to_client(ws, {"t": "error", "error": str(exc)})
        return

    stop = threading.Event()
    try:
        azure.send(json.dumps({"type": "session.update", "session": _session(voice)}))
        for role, text in history[-HISTORY_TURNS:]:
            if text:
                azure.send(json.dumps(realtime._history_item(role, text)))

        _to_client(ws, {"t": "ready"})

        pump = threading.Thread(
            target=_pump_from_azure,
            args=(azure, ws, conversation_id, stop),
            daemon=True,
        )
        pump.start()

        while not stop.is_set():
            data = ws.receive(timeout=None)
            if data is None:
                break
            if isinstance(data, (bytes, bytearray)):
                azure.send(
                    json.dumps(
                        {
                            "type": "input_audio_buffer.append",
                            "audio": base64.b64encode(bytes(data)).decode(),
                        }
                    )
                )
            else:
                try:
                    control = json.loads(data)
                except (ValueError, TypeError):
                    continue
                if control.get("type") == "stop":
                    break
    except Exception:  # noqa: BLE001 — either socket dropped; tear the session down cleanly
        pass
    finally:
        stop.set()
        try:
            azure.close()
        except Exception:  # noqa: BLE001
            pass


def register_stream(sock, path: str) -> None:
    """Attach the bridge to a flask-sock ``Sock`` at ``path`` (e.g. ``/voiceassistant/stream``).

    The endpoint name is derived from the path rather than left to default. flask-sock names the
    route after the decorated function, so every app registering a socket this way would otherwise
    collide on the same endpoint and Flask would refuse to start.
    """

    @sock.route(path, endpoint=path.strip("/").replace("/", "_"))
    def _stream(ws):  # noqa: ANN001 — flask-sock passes the Server object
        bridge(ws)
