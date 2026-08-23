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
import queue
import socket
import struct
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

# A translation session works off the *audio timeline*, and a hole in that timeline costs it its
# voice: measured across seven targets, a session whose first audio arrived 9 s after
# ``session.update`` still spoke, while 10 s and beyond returned the transcript and translation as
# text with no audio at all — for the rest of the call. Nothing errors, so a room simply goes
# quiet. Any gap longer than this is therefore filled with silence.
WARM_AFTER = 0.4

# One filler never covers more than this, so a long silence is paced rather than dumped in.
WARM_MAX_SECONDS = 2.0

# How often the warmer looks for a hole to fill.
WARM_TICK = 0.25

# Frames a browser may fall behind before it is dropped. ~100 ms of audio each, so this is about
# 12 s of backlog — far longer than any recoverable network hiccup, and it bounds what one wedged
# participant can make the server hold.
MAX_PENDING = 120

# How long a refused socket waits for its parting error frame to go out before the handler returns
# and flask-sock closes the connection under the writer.
CLOSE_FLUSH = 2.0

# `websockets` defaults `close_timeout` to 10 s, and its close() waits for the peer's handshake
# *and* for TCP to terminate. A session is only ever closed because it is finished or its owner is
# gone, so there is nothing worth waiting that long for — and a close that slow is dangerous
# rather than merely slow, because it happens on threads other work is waiting behind.
SESSION_CLOSE_TIMEOUT = 1.0

# Ceiling on one `sendall` to the model, armed with SO_SNDTIMEO — see `_bound_sends`. Generous:
# a frame is ~100 ms of audio and leaves in microseconds on a healthy socket, and the timeout
# applies per underlying send(), so a slow-but-progressing peer never trips it.
SEND_TIMEOUT = 5.0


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


def _bound_sends(sock) -> None:
    """Put a ceiling on how long one `sendall` to the model may block.

    Frames go out on the gunicorn worker thread (`bridge` → `_Timeline.feed` → `_deliver` →
    `conn.send` → `socket.sendall`), and websockets leaves the socket blocking with no timeout —
    it only calls `settimeout` while closing. So if the peer stops reading, TCP zero-window
    probing continues indefinitely and that request thread is parked for good. The startup command
    runs `--workers 1 --threads 32`, and those 32 threads serve *every* app in the process, so
    enough wedged sessions would stop the site serving plain HTTP. `MAX_SESSION_SECONDS` cannot
    rescue it, because the thread is parked inside `feed`, not at the loop condition.

    `settimeout()` is **not** the way to do this, and it is the obvious-looking wrong answer:
    websockets reads the same socket from its own `recv_events` thread, so it would kill every
    session after this many seconds of quiet. Measured — an idle `recv` raises `TimeoutError` in
    exactly the timeout. `SO_SNDTIMEO` arms the send direction only; measured on the same pair, a
    quiet `recv` was untouched after 2.5× the timeout while a wedged `sendall` raised.

    The timeout applies per underlying `send()`, not to the whole `sendall`, so a slow but
    progressing peer is never cut off. A raise here is already a handled path: `_deliver` catches
    it and stops the session, and the pump opens a replacement.
    """
    try:
        if sys.platform == "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, int(SEND_TIMEOUT * 1000))
        else:
            sock.setsockopt(
                socket.SOL_SOCKET,
                socket.SO_SNDTIMEO,
                struct.pack("ll", int(SEND_TIMEOUT), int(SEND_TIMEOUT % 1 * 1_000_000)),
            )
    except OSError:
        # Bounded sends are a safety net, not a requirement. A platform that refuses the option
        # should still get a working translator.
        pass


def _open_translation(target_code: str):
    """One keyed socket to the translation model, already told which language to speak.

    The pool only ever offers resources that actually carry the translation deployment, so a
    backup without it is absent here rather than tried and refused — which matters far more on
    this path than on the one-utterance one, because a live room opens a session per speaker per
    language and would otherwise pay a full connect timeout for each of them, repeatedly, for the
    length of the meeting.
    """
    import websockets.sync.client as wsc  # lazy: the app still starts without the dependency

    last_error: Exception | None = None
    for attempt in realtime.pool().attempts(translate=True):
        try:
            conn = wsc.connect(
                attempt.url,
                additional_headers=attempt.headers,
                open_timeout=realtime.CONNECT_TIMEOUT,
                close_timeout=SESSION_CLOSE_TIMEOUT,
                max_size=None,
            )
        except Exception as exc:  # noqa: BLE001 — try the next resource, then report
            realtime.pool().note_failed(attempt, exc)
            last_error = exc
            continue

        _bound_sends(conn.socket)
        try:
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
        except Exception as exc:  # noqa: BLE001
            # The handshake succeeded, so there is a live socket and a reader thread behind this
            # connection. Letting the exception out without closing leaks both — nobody upstream has
            # a reference to hand back.
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
            realtime.pool().note_failed(attempt, exc)
            last_error = exc
            continue

        realtime.pool().note_ok(attempt)
        return conn

    raise realtime.RealtimeError(
        f"Could not reach the translation model: {last_error}"
        if last_error
        else "No translation deployment is configured."
    )


class _Timeline:
    """One participant's microphone feed into their model sessions, kept continuous.

    Two threads write here — the socket thread carrying the microphone, and a warmer filling in
    the silence when it stops — so both go through one lock. ``deliver`` is supplied by the owner
    because the in-person bridge holds a fixed pair of sessions while a meeting's set changes as
    people come and go.
    """

    def __init__(self, deliver):
        self._deliver = deliver
        self._lock = threading.Lock()
        self.fed = time.monotonic()

    def feed(self, pcm: bytes) -> None:
        frame = json.dumps(
            {
                "type": "session.input_audio_buffer.append",
                "audio": base64.b64encode(bytes(pcm)).decode(),
            }
        )
        with self._lock:
            self.fed = time.monotonic()
            self._deliver(frame)

    def fill(self) -> None:
        """Cover any hole with silence. Cheap to call often; does nothing while audio flows."""
        gap = time.monotonic() - self.fed
        if gap < WARM_AFTER:
            return
        span = min(gap, WARM_MAX_SECONDS)
        self.feed(b"\x00" * (int(span * realtime.SAMPLE_RATE) * realtime.SAMPLE_WIDTH))


def _warm(timeline: _Timeline, stop: threading.Event) -> None:
    while not stop.wait(WARM_TICK):
        try:
            timeline.fill()
        except Exception:  # noqa: BLE001 — the session died; the pump will report it
            return


class _Client:
    """The browser socket, written to by many threads through one bounded outbound queue.

    A queue rather than a plain lock because a *room* fans one speaker out to several listeners
    from a single thread. ``ws.send`` blocks while a listener's TCP send buffer is full — a phone
    on bad wifi, or a half-open connection the OS has not given up on yet — so sending inline
    would let one wedged participant stall every other listener and back up the model stream
    behind them. The writer thread absorbs that, and a participant who falls ``MAX_PENDING``
    frames behind is dropped rather than allowed to hold up the room.
    """

    def __init__(self, ws):
        self._ws = ws
        self._queue: "queue.Queue" = queue.Queue(MAX_PENDING)
        self._closing = threading.Event()
        self._writable = True
        self.alive = True
        self._writer = threading.Thread(target=self._drain, daemon=True)
        self._writer.start()

    def event(self, payload: dict) -> bool:
        return self._send(json.dumps(payload))

    def audio(self, pcm: bytes) -> bool:
        return self._send(pcm)

    def _send(self, frame) -> bool:
        if not self.alive:
            return False
        try:
            self._queue.put_nowait(frame)
            return True
        except queue.Full:
            # Backed up beyond recovery. Dropping the odd frame would desynchronise the audio
            # anyway, so give up on this participant and let their socket loop notice.
            self.alive = False
            return False

    def _drain(self) -> None:
        while True:
            try:
                frame = self._queue.get(timeout=WARM_TICK)
            except queue.Empty:
                # Only leave once the backlog is gone, so a parting error frame still lands.
                if self._closing.is_set():
                    return
                continue
            if frame is None:
                return
            if not self._writable:
                continue
            try:
                self._ws.send(frame)
            except Exception:  # noqa: BLE001 — the browser hung up; the caller should stop
                self._writable = False
                self.alive = False

    def close(self, timeout: float = 0.0) -> None:
        """Stop accepting frames and let the writer finish. Safe to call more than once.

        ``timeout`` waits for the backlog to go out, which matters on the paths that refuse a
        socket: the browser needs the error frame before the handler returns and flask-sock
        closes the connection underneath it.
        """
        self.alive = False
        self._closing.set()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        if not timeout:
            return
        self._writer.join(timeout)
        if self._writer.is_alive():
            # Still inside a blocking sendall on a socket that will not drain. Returning now hands
            # the fd back to flask-sock to close, and a pending write against a *recycled* fd would
            # land in an unrelated connection, so break the send here instead: shutdown makes it
            # raise at once, which is also the only way this daemon thread ever exits — TCP would
            # otherwise hold it for the retransmission timeout.
            self._writable = False
            try:
                self._ws.sock.shutdown(socket.SHUT_RDWR)
            except Exception:  # noqa: BLE001 — already gone, or not a socket we can reach
                pass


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
        client.close(CLOSE_FLUSH)
        return

    source = _code(hello.get("source"))
    target = _code(hello.get("target"))
    if not target:
        client.event({"t": "error", "error": "Unknown target language."})
        client.close(CLOSE_FLUSH)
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
        client.close(CLOSE_FLUSH)
        return

    stop = threading.Event()
    for index, (conn, code) in enumerate(zip(conns, targets)):
        threading.Thread(
            target=_pump, args=(conn, client, code, index == 0, stop), daemon=True
        ).start()

    # The microphone does not arrive for as long as the browser's permission prompt is on screen,
    # and a session that waits too long for its first audio never speaks again.
    timeline = _Timeline(lambda frame: [conn.send(frame) for conn in conns])
    threading.Thread(target=_warm, args=(timeline, stop), daemon=True).start()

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
                timeline.feed(data)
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
        client.close(CLOSE_FLUSH)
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
