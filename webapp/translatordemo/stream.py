"""Simultaneous face-to-face translation: the reply starts while the speaker is still talking.

``/gpt/translate`` answers a whole utterance at a time, so nothing is heard until the speaker
stops — the pause everyone notices. That is a limitation of how we were *calling*
``gpt-realtime-translate``, not of the model. Fed a continuous stream it behaves like a human
interpreter instead: measured against a 25 s mixed clip, output audio began 200 ms in and the
translation of a sentence started roughly three seconds behind the voice and stayed there, while
the person kept talking. This module exposes that behaviour.

Two people sharing one device need both directions at once, and a translation session speaks
exactly one language, so the bridge holds **two** sessions and feeds both the same microphone.
That sounds wasteful until you see what a session does when asked to translate into the language
already being spoken: it emits the transcript and *no audio at all*. So the pair self-routes —
whoever speaks, only the opposite session answers — and neither the server nor the browser ever
has to guess which language was used. On a mixed Vietnamese/English clip the two output tracks
never once overlapped.

Both sessions emit a *continuous* output track for the whole call, of which roughly two thirds is
digital silence. Forwarding that verbatim would cost ~100 KB/s to say nothing, so silent deltas are
dropped and replaced with a short ``gap`` marker that nudges the browser's playback cursor: the
natural pauses survive, the dead air does not.

Protocol with the browser:
  • first message is JSON ``{"type": "start", "source": "<code>", "target": "<code>"}``
  • thereafter, binary frames are raw PCM16 @ 24 kHz microphone audio
  • a JSON ``{"type": "stop"}`` (or a closed socket) ends the session

Back down the same socket:
  • binary frames — PCM16 @ 24 kHz to play immediately
  • ``{"t": "ready", "targets": [...]}`` once both sessions are live
  • ``{"t": "gap", "ms": n}`` — leave a pause this long before the next audio
  • ``{"t": "heard", "text": ...}`` — what the microphone heard, in whatever language it was said
  • ``{"t": "said", "lang": ..., "text": ...}`` — a translation, as it is spoken
  • ``{"t": "error", "error": ...}`` — the browser falls back to the one-shot endpoint
"""

from __future__ import annotations

import base64
import json
import sys
import threading
import time
from array import array

from . import languages, realtime

# A delta is silence when its loudest sample falls below this. The model emits exact zeros between
# phrases and speech peaks in the thousands, so anything in between is comfortably a gap.
SILENCE_PEAK = 200  # of 32767 — about -44 dBFS

# The longest pause worth reproducing. Real gaps run to whole seconds and replaying them would just
# be dead air on a line whose entire point is that it keeps up.
MAX_GAP_MS = 400

# How long to wait for the browser's opening handshake before giving up on a socket.
HELLO_TIMEOUT = 10

# The browser read wakes up this often so a session that ended upstream is noticed promptly.
RECEIVE_TIMEOUT = 1.0

# 2 s of 24 kHz mono PCM16. The browser sends ~100 ms frames; anything this size is not ours.
MAX_FRAME_BYTES = realtime.SAMPLE_RATE * realtime.SAMPLE_WIDTH * 2

# These routes are unauthenticated, and an idle socket keeps paying for two model sessions, so a
# call cannot run forever. Long enough for any real conversation.
MAX_SESSION_SECONDS = 15 * 60


def _peak(pcm: bytes) -> int:
    """Loudest sample in a little-endian PCM16 buffer."""
    usable = len(pcm) - (len(pcm) % 2)
    if usable < 2:
        return 0
    samples = array("h")
    samples.frombytes(pcm[:usable])
    if sys.byteorder != "little":
        samples.byteswap()
    return max(max(samples), -min(samples))


def _code(value) -> str:
    language = languages.get((value or "").strip() if isinstance(value, str) else "")
    return language["code"] if language else ""


def _open_translation(target_code: str):
    """One keyed socket to the translation model, already told which language to speak."""
    import websockets.sync.client as wsc  # lazy: the app still starts without the dependency

    host = realtime.endpoint().split("://", 1)[-1]
    url = f"wss://{host}{realtime.TRANSLATE_PATH}?model={realtime.translate_deployment()}"
    conn = wsc.connect(
        url,
        additional_headers={"api-key": realtime.api_key()},
        open_timeout=realtime.CONNECT_TIMEOUT,
        max_size=None,
    )
    conn.send(
        json.dumps(
            {
                "type": "session.update",
                "session": {
                    "audio": {
                        "input": {"transcription": {"model": realtime.TRANSCRIBE_MODEL}},
                        "output": {"language": target_code},
                    }
                },
            }
        )
    )
    return conn


class _Client:
    """The browser socket. Both pumps write to it, so every send is serialised behind one lock."""

    def __init__(self, ws):
        self._ws = ws
        self._lock = threading.Lock()
        self.alive = True

    def event(self, payload: dict) -> bool:
        return self._send(json.dumps(payload))

    def audio(self, pcm: bytes) -> bool:
        return self._send(pcm)

    def _send(self, frame) -> bool:
        with self._lock:
            if not self.alive:
                return False
            try:
                self._ws.send(frame)
                return True
            except Exception:  # noqa: BLE001 — the browser hung up; the caller should stop
                self.alive = False
                return False


def _pump(azure, client: _Client, lang: str, report_input: bool, stop: threading.Event) -> None:
    """Forward one session's output to the browser, dropping the silence between phrases.

    Runs on its own thread so both directions can be read while the main thread reads the browser.
    Each pump is the only reader of its own Azure socket, and ``_Client`` serialises the shared
    write end, so nothing else needs locking.
    """
    gap_ms = 0.0
    spoke = False
    try:
        for raw in azure:
            if stop.is_set():
                break
            event = json.loads(raw)
            kind = event.get("type", "")

            # Matched by suffix, not equality: the prefixes on these names change between API
            # versions and tolerant matching is what makes the same code work across them.
            if kind.endswith("output_audio.delta"):
                blob = base64.b64decode(event.get("delta") or "")
                if not blob:
                    continue
                span = len(blob) / (realtime.SAMPLE_RATE * realtime.SAMPLE_WIDTH) * 1000
                if _peak(blob) < SILENCE_PEAK:
                    gap_ms += span
                    continue
                # A gap before the first word is just the model warming up — never replay it.
                if spoke and gap_ms > 0:
                    if not client.event({"t": "gap", "ms": int(min(gap_ms, MAX_GAP_MS))}):
                        break
                gap_ms = 0.0
                spoke = True
                if not client.audio(blob):
                    break
            elif kind.endswith("output_transcript.delta"):
                if not client.event({"t": "said", "lang": lang, "text": event.get("delta") or ""}):
                    break
            elif kind.endswith("input_transcript.delta"):
                # Both sessions hear everything, so only one of them reports what was said.
                if report_input:
                    if not client.event({"t": "heard", "text": event.get("delta") or ""}):
                        break
            elif kind.endswith("error"):
                message = (event.get("error") or {}).get("message", "") or "Translation error."
                client.event({"t": "error", "error": message})
    except Exception:  # noqa: BLE001 — Azure closed or sent a malformed frame; end the session
        pass
    finally:
        stop.set()


def bridge(ws) -> None:
    """Handle one browser translation session end to end. ``ws`` is a flask-sock ``Server``."""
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

    client = _Client(ws)

    # Only the purpose-built translation model streams; the conversational one answers a whole
    # clip at a time. Saying so lets the browser fall back to /gpt/translate rather than fail.
    if not realtime.translates():
        client.event(
            {"t": "error", "error": "Simultaneous translation isn't configured on this server."}
        )
        return

    source = _code(hello.get("source"))
    target = _code(hello.get("target"))
    if not target:
        client.event({"t": "error", "error": "Unknown target language."})
        return

    # One session per direction — but two people who chose the same language need only one.
    targets = [target] if not source or source == target else [target, source]

    conns: list = []
    try:
        for code in targets:
            conns.append(_open_translation(code))
    except Exception as exc:  # noqa: BLE001 — report it and let the browser fall back
        for conn in conns:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
        client.event({"t": "error", "error": f"Could not reach the translation model: {exc}"})
        return

    stop = threading.Event()
    for index, (conn, code) in enumerate(zip(conns, targets)):
        threading.Thread(
            target=_pump, args=(conn, client, code, index == 0, stop), daemon=True
        ).start()

    client.event({"t": "ready", "targets": targets})

    deadline = time.monotonic() + MAX_SESSION_SECONDS
    try:
        while not stop.is_set() and time.monotonic() < deadline:
            # A finite timeout returns None; a closed socket raises. That is what lets this loop
            # notice a session that ended on the Azure side instead of blocking forever.
            data = ws.receive(timeout=RECEIVE_TIMEOUT)
            if data is None:
                continue
            if isinstance(data, (bytes, bytearray)):
                if len(data) > MAX_FRAME_BYTES:
                    continue
                frame = json.dumps(
                    {
                        "type": "session.input_audio_buffer.append",
                        "audio": base64.b64encode(bytes(data)).decode(),
                    }
                )
                for conn in conns:
                    conn.send(frame)
            else:
                try:
                    control = json.loads(data)
                except (ValueError, TypeError):
                    continue
                if control.get("type") == "stop":
                    break
    except Exception:  # noqa: BLE001 — either side dropped; tear the session down cleanly
        pass
    finally:
        stop.set()
        client.alive = False
        for conn in conns:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass


def register_stream(sock, path: str) -> None:
    """Attach the bridge to a flask-sock ``Sock`` at ``path`` (e.g. ``/vietnamese/gpt/stream``).

    The endpoint name is derived from the path rather than left to default. flask-sock names the
    route after the decorated function, so every app registering a socket this way would otherwise
    collide on the same endpoint and Flask would refuse to start.
    """

    @sock.route(path, endpoint=path.strip("/").replace("/", "_"))
    def _stream(ws):  # noqa: ANN001 — flask-sock passes the Server object
        bridge(ws)
