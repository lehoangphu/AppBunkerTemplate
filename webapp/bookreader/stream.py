"""Full-duplex discussion: the listener's live microphone ↔ the Azure OpenAI realtime model.

The one-shot ``POST /discuss`` endpoint (see :mod:`api`) answers a whole question at a time: record,
release, wait, hear the answer. That is a walkie-talkie, and it is the wrong shape for talking about
a book — you cannot interrupt with "wait, go back", and every question costs a fresh connection and
a fresh upload of the book excerpt.

This module keeps a *persistent* realtime session open for as long as discussion mode is on. The
browser streams its microphone continuously and hears the reply as it is spoken, and the moment the
listener starts talking the model stops — true barge-in. It is the same architecture as
``webapp/voiceassistant/stream.py``, with two differences that matter:

* **The session is grounded in the book**, using the same spoiler-free excerpt as the one-shot path
  (:func:`realtime.build_instructions` over :func:`store.text_up_to`). The excerpt is sent *once*,
  at session start, instead of on every question — which is the other reason a persistent session is
  better here: the book excerpt is by far the largest part of the prompt.
* **The position is fixed for the life of the socket.** Narration and discussion are mutually
  exclusive in the UI, so the listener cannot advance while discussing, and the excerpt cannot go
  stale underneath the model. Moving on means closing the socket and opening a new one.

Why a server proxy at all? The realtime socket only accepts the real Azure subscription key, sent as
a request header the browser cannot set, and this resource is not in a region that issues browser-
usable ephemeral WebRTC credentials. So the browser holds a WebSocket to *us*, and we hold the keyed
WebSocket to Azure.

Turn-taking is the model's job, not ours: the session runs Azure *server VAD* with
``interrupt_response`` on, so Azure decides when the listener has started and stopped speaking,
cancels its own in-flight reply when interrupted, and auto-creates the next response.
"""

from __future__ import annotations

import base64
import json
import threading

from . import access, realtime, store

# Persistence and lookup are best-effort: a database problem must degrade to a memoryless discussion
# about a book we cannot quote, never break the live conversation. get_engine() raises RuntimeError
# when unconfigured, which is an ordinary state here, so the net is deliberately wide.
STORE_ERRORS = (Exception,)

# Server-side voice-activity detection. These knobs decide how eagerly the model treats incoming
# sound as the listener starting to speak (and so how eagerly it interrupts itself):
#   threshold          – how loud, relative to noise, counts as speech (0–1; higher = less trigger-happy)
#   prefix_padding_ms  – audio kept before the detected start, so the first syllable is not clipped
#   silence_duration_ms– how long a pause ends the listener's turn
#   create_response    – auto-answer once the turn ends (no manual response.create)
#   interrupt_response – cancel the in-flight reply the instant the listener speaks (barge-in)
#
# The silence window is longer than the voice assistant's: people think mid-sentence when they are
# working out what to ask about a book, and cutting them off at 600 ms makes the model answer half a
# question.
TURN_DETECTION = {
    "type": "server_vad",
    "threshold": 0.5,
    "prefix_padding_ms": 300,
    "silence_duration_ms": 900,
    "create_response": True,
    "interrupt_response": True,
}

# How long to wait for the browser's opening handshake before giving up on a socket.
HELLO_TIMEOUT = 10


def _session(voice: str, instructions: str) -> dict:
    """The persistent session: the one-shot session, but with server VAD driving turns.

    Everything else — the book-grounded instructions, PCM in and out at 24 kHz, Whisper transcription
    — is deliberately identical to :func:`realtime._session`, so the two paths cannot drift into
    answering differently.
    """
    config = realtime._session(voice, instructions)
    config["audio"]["input"]["turn_detection"] = TURN_DETECTION
    return config


def _book_context(book_id: str, block_idx: int, access: dict) -> tuple[dict | None, str]:
    """The book row and the spoiler-free instructions for a listener at ``block_idx``.

    Returns ``(None, "")`` when the book cannot be read at all — missing, unreachable, or private
    and not the caller's — which the caller reports as an error rather than quietly discussing a
    book this listener is not allowed to see.
    """
    try:
        book = store.get_book(book_id, **access)
    except STORE_ERRORS:
        return None, ""
    if book is None:
        return None, ""

    try:
        excerpt = store.text_up_to(
            book_id=book_id, idx=block_idx, max_chars=realtime.CONTEXT_CHARS
        )
    except STORE_ERRORS:
        excerpt = ""

    total = book.get("blockCount") or 0
    position = ""
    if total > 1:
        percent = round(((block_idx + 1) / total) * 100)
        position = f"about {max(1, min(99, percent))}%"

    return book, realtime.build_instructions(
        title=book.get("title", ""),
        author=book.get("author", ""),
        excerpt=excerpt,
        position=position,
    )


def _load_history(listener_id: str, book_id: str) -> list[tuple[str, str]]:
    if not listener_id or not book_id:
        return []
    try:
        return [
            (row["role"], row["text"])
            for row in store.list_discussion(
                listener_id=listener_id, book_id=book_id, limit=realtime.HISTORY_TURNS
            )
        ]
    except STORE_ERRORS:
        return []


def _persist(listener_id: str, book_id: str, role: str, text: str) -> None:
    if not listener_id or not book_id or not text:
        return
    try:
        store.add_discussion(listener_id=listener_id, book_id=book_id, role=role, text=text)
    except STORE_ERRORS:
        pass  # the live discussion is unaffected; only its memory is lost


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
    raise realtime.DiscussError(
        f"Could not reach the discussion service: {last_error}"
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


def _pump_from_azure(azure, ws, listener_id: str, book_id: str, stop: threading.Event) -> None:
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
                # The listener has started talking: the browser must flush any queued reply audio so
                # the answer falls silent immediately (the model has already cancelled its reply).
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
                _persist(listener_id, book_id, "assistant", text)
            elif kind == "conversation.item.input_audio_transcription.completed":
                text = event.get("transcript", "") or ""
                _to_client(ws, {"t": "user", "text": text})
                _persist(listener_id, book_id, "user", text)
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
    """Handle one discussion session end to end. ``ws`` is a flask-sock ``Server``.

    Protocol with the browser:
      • first message is JSON ``{"type": "start", "bookId", "listenerId", "blockIdx", "voice"}``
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
        _to_client(ws, {"t": "error", "error": "Discussion mode is not configured."})
        return

    book_id = store.clean_id(hello.get("bookId", ""))
    listener_id = store.clean_listener_id(hello.get("listenerId", ""))
    voice = realtime.clean_voice(hello.get("voice"))
    try:
        block_idx = max(0, int(hello.get("blockIdx", 0)))
    except (TypeError, ValueError):
        block_idx = 0

    book, instructions = _book_context(book_id, block_idx, access.of())
    if book is None:
        _to_client(ws, {"t": "error", "error": "That book could not be opened for discussion."})
        return

    history = _load_history(listener_id, book_id)

    try:
        azure = _open_azure()
    except realtime.DiscussError as exc:
        _to_client(ws, {"t": "error", "error": str(exc)})
        return

    stop = threading.Event()
    try:
        azure.send(
            json.dumps({"type": "session.update", "session": _session(voice, instructions)})
        )
        for role, text in history[-realtime.HISTORY_TURNS :]:
            if text:
                azure.send(json.dumps(realtime._history_item(role, text)))

        _to_client(ws, {"t": "ready", "title": book.get("title", "")})

        pump = threading.Thread(
            target=_pump_from_azure,
            args=(azure, ws, listener_id, book_id, stop),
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
    """Attach the bridge to a flask-sock ``Sock`` at ``path`` (e.g. ``/bookreader/stream``).

    The endpoint name is derived from the path rather than left to default. flask-sock names the
    route after the decorated function, so every app registering a socket this way would otherwise
    collide on the same endpoint and Flask would refuse to start.
    """

    @sock.route(path, endpoint=path.strip("/").replace("/", "_"))
    def _stream(ws):  # noqa: ANN001 — flask-sock passes the Server object
        bridge(ws)
