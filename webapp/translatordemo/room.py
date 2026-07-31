"""Simultaneous translation for an online meeting: everyone hears everyone, in their own language.

``/gpt/utterance`` translates one finished clip at a time, so the room hears nothing until the
speaker stops — the same pause face-to-face mode used to have, and for the same reason. The fix is
the same too: hold the model open and feed it continuously (see ``stream.py``). What a meeting
adds is *fan-out*, and that is what this module is.

The shape follows from one measured behaviour: **a translation session speaks exactly one
language**, and one whose target is the language already being spoken emits the transcript and no
audio. So a room needs a session per *(speaker, other language present)* pair — three people in
three languages is six sessions — and the server, not the browser, has to own them, because the
browser cannot hold Azure's key and does not have anyone else's microphone.

Each participant holds **one** socket that carries their microphone up and everyone else's
translated voice back down. Audio frames are prefixed with the speaker's four-byte stream id so a
listener can keep concurrent speakers on separate playback queues instead of splicing two voices
into one.

Rooms live in **process memory**, which is the one thing to know before changing how this is
deployed: two gunicorn workers would put half a room in each and neither half would hear the
other. The App Service startup command therefore runs a single worker with many threads — see
``AGENTS.md``.

The relay is still written. Azure Speech participants in the same room have no socket here, so
every finished utterance is also flushed to the database relay they poll. That is what keeps a
mixed room working. There is no end-of-turn event to flush on — the model emits deltas and nothing
else, no ``.done``, no ``.completed`` — so the boundary is a quiet period, ``IDLE_FLUSH_MS``.

Protocol with the browser:
  • first message is JSON ``{"type": "join", "room", "clientId", "name", "lang"}``
  • thereafter, binary frames are raw PCM16 @ 24 kHz microphone audio
  • ``{"type": "mute", "on": bool}`` stops/resumes forwarding without dropping the room
  • ``{"type": "leave"}`` (or a closed socket) ends the session

Back down the same socket:
  • binary frames — ``<uint32 LE speaker stream id><PCM16 @ 24 kHz>`` to play immediately
  • ``{"t": "ready", "id": n, "room": ...}`` once the room has accepted this participant
  • ``{"t": "roster", "people": [{"id", "clientId", "name", "lang"}]}`` on every membership change
  • ``{"t": "gap", "id": n, "ms": n}`` — leave a pause this long before that speaker's next audio
  • ``{"t": "heard", "id": n, "clientId": ..., "text": ...}`` — what a speaker said, as they say it
  • ``{"t": "said", "id": n, "clientId": ..., "text": ...}`` — its translation into *my* language
  • ``{"t": "error", "error": ...}`` — fatal; the browser falls back to the one-utterance path
"""

from __future__ import annotations

import base64
import json
import struct
import threading
import time

from . import languages, realtime, store
from .stream import (
    CLOSE_FLUSH,
    HELLO_TIMEOUT,
    MAX_FRAME_BYTES,
    MAX_GAP_MS,
    MAX_SESSION_SECONDS,
    RECEIVE_TIMEOUT,
    SILENCE_PEAK,
    WARM_TICK,
    _Client,
    _Timeline,
    _open_translation,
    _peak,
)

# A meeting is a conversation, not a broadcast. The cap exists because sessions grow with the
# *product* of people and languages, not their sum.
MAX_PEOPLE = 8

# The real ceiling. Eight people in eight languages would be 56 model sessions; this stops the
# room long before that, and stops one room from starving the rest of the site.
MAX_SESSIONS = 20

# No quiet period shorter than this ends an utterance for relay purposes. The model gives no
# end-of-turn event of any kind, so this is the only boundary available.
IDLE_FLUSH_MS = 1500

# How often the housekeeping thread looks for utterances to flush.
FLUSH_TICK = 0.5

# Sessions are opened off the socket threads, so a slow connect never stalls audio for the room.
RECONCILE_TICK = 0.25

# How long to leave a participant alone after a failed session open. Without it a resource that is
# refusing connections is retried every RECONCILE_TICK for the length of the meeting, which storms
# both Azure and the browser's error handler.
OPEN_RETRY_SECONDS = 5.0

# Azure Speech participants exist only as presence rows, so the roster has to be read from the
# database. Cached this long because the reconciler runs four times a second and the answer changes
# about as often as somebody joins.
RELAY_LANGS_TTL = 2.0

_rooms: dict[str, "_Room"] = {}

# Lock order is **_rooms_lock, then a room's own lock** — never the other way round. Joining has to
# hold both at once: a room that is emptied between "get it from the registry" and "put myself in
# it" is deleted with a live participant inside, and its housekeeping thread stops with it.
_rooms_lock = threading.Lock()


class _Session:
    """One model socket: this speaker, translated into this one language."""

    def __init__(self, conn, target: str):
        self.conn = conn
        self.target = target
        self.stop = threading.Event()

    def close(self) -> None:
        self.stop.set()
        try:
            self.conn.close()
        except Exception:  # noqa: BLE001
            pass


class _Person:
    """One participant: their socket, their sessions, and the utterance being assembled."""

    def __init__(self, stream_id: int, client_id: str, name: str, lang: str, client: _Client):
        self.id = stream_id
        self.client_id = client_id
        self.name = name
        self.lang = lang
        self.client = client
        self.sessions: dict[str, _Session] = {}
        self.muted = False
        self.gone = False
        self.stop = threading.Event()
        # Their sessions are opened when they join and their microphone may be many seconds
        # behind — a browser permission prompt is all it takes. A hole in the timeline costs a
        # session its voice, so it is kept continuous whether they are speaking or not.
        self.timeline = _Timeline(self._deliver)
        # The utterance in flight, flushed to the relay once it goes quiet.
        self.heard = ""
        self.said: dict[str, str] = {}
        self.touched = 0.0
        # Set when a session open fails, so a resource that is down is not hammered.
        self.retry_at = 0.0
        threading.Thread(target=self._warm, daemon=True).start()

    def _deliver(self, frame: str) -> None:
        for session in list(self.sessions.values()):
            try:
                session.conn.send(frame)
            except Exception:  # noqa: BLE001 — the pump will notice and reopen
                session.stop.set()

    def _warm(self) -> None:
        """Keep this participant's audio timeline continuous. One thread each, deliberately.

        Measured, not assumed: a translation session that waits too long for audio stops
        producing any. Across seven targets, a session first fed 9 s after ``session.update``
        still spoke; at 10 s and beyond every one of them returned the transcript and the
        translation as text and never made a sound. Nothing errors, so the room simply goes
        quiet with the captions still scrolling. The browser streams ungated and so normally
        keeps its own timeline going, but it cannot cover the gap before capture starts — a
        permission prompt is enough — and it deliberately sends nothing while muted.

        **Per participant, not per room.** Filling the timeline ends in ``conn.send`` →
        ``socket.sendall``, which blocks under TCP backpressure with no timeout; a room at the
        ``MAX_SESSIONS`` ceiling pushes on the order of a megabyte a second through these
        sockets, so backpressure is ordinary rather than exotic. One shared warmer would let a
        single wedged upstream socket carry the whole room past the ten-second cliff — the exact
        failure this defends against. A thread each contains it to the participant whose socket
        is the problem.
        """
        while not self.stop.wait(WARM_TICK):
            if self.gone:
                return
            if not self.sessions:
                continue
            try:
                self.timeline.fill()
            except Exception:  # noqa: BLE001 — the pump reports a dead session and reopens it
                pass

    def card(self) -> dict:
        return {"id": self.id, "clientId": self.client_id, "name": self.name, "lang": self.lang}


class _Room:
    def __init__(self, code: str):
        self.code = code
        self.people: dict[str, _Person] = {}
        self.lock = threading.RLock()
        self.next_id = 1
        self.closing = threading.Event()
        self.wake = threading.Event()
        self._relay_langs: set[str] = set()
        self._relay_read = 0.0
        threading.Thread(target=self._keep, daemon=True).start()

    # -- membership ---------------------------------------------------------

    def roster(self) -> list[dict]:
        with self.lock:
            return [person.card() for person in self.people.values()]

    def announce(self) -> None:
        people = self.roster()
        for person in list(self.people.values()):
            person.client.event({"t": "roster", "people": people})

    def add(self, client_id: str, name: str, lang: str, client: _Client) -> tuple:
        """Seat a participant. Returns ``(person, displaced)``; the caller tears ``displaced`` down.

        The old participant is evicted here but closed by the caller, because this runs under
        ``_rooms_lock`` and closing a session waits on a socket — long enough to hold up every
        other room's joins.
        """
        with self.lock:
            # A reconnecting tab reuses its client id; replace it rather than stacking a ghost.
            old = self.people.pop(client_id, None)
            if old:
                old.gone = True
            if len(self.people) >= MAX_PEOPLE:
                return None, old
            person = _Person(self.next_id, client_id, name, lang, client)
            self.next_id += 1
            self.people[client_id] = person
        self.wake.set()
        return person, old

    def remove(self, person: _Person) -> None:
        # _rooms_lock first: a join holds it across its whole get-or-create-and-seat, so taking it
        # here is what makes "the room is empty" and "the room is in the registry" one decision.
        with _rooms_lock:
            with self.lock:
                person.gone = True
                if self.people.get(person.client_id) is person:
                    del self.people[person.client_id]
                empty = not self.people
            if empty and _rooms.get(self.code) is self:
                del _rooms[self.code]
                self.closing.set()
        _drop_sessions(person)
        self.wake.set()

    # -- fan-out ------------------------------------------------------------

    def listeners(self, speaker: _Person, lang: str) -> list[_Person]:
        with self.lock:
            return [
                person
                for person in self.people.values()
                if person is not speaker and person.lang == lang
            ]

    def everyone(self) -> list[_Person]:
        with self.lock:
            return list(self.people.values())

    # -- housekeeping -------------------------------------------------------

    def _keep(self) -> None:
        """Open and close model sessions, and flush finished utterances to the relay.

        Both jobs run here, off the socket threads, because ``_open_translation`` blocks for about
        a second and doing that on a participant's own thread would stall their microphone — and
        doing it while holding the room lock would stall everyone's. Warming deliberately does
        *not* run here; each participant warms themselves (``_Person._warm``), because this thread
        blocks for up to ``realtime.CONNECT_TIMEOUT`` — 15 s, longer than the ten-second cliff a
        session goes mute at — every time it opens one.
        """
        last_flush = time.monotonic()
        while not self.closing.is_set():
            self.wake.wait(timeout=RECONCILE_TICK)
            self.wake.clear()
            try:
                self._reconcile()
            except Exception:  # noqa: BLE001 — one bad cycle must not end the room
                pass
            now = time.monotonic()
            if now - last_flush >= FLUSH_TICK:
                last_flush = now
                try:
                    self._flush()
                except Exception:  # noqa: BLE001
                    pass

    def _relay_languages(self) -> set[str]:
        """Languages of participants who are in the room but not on a socket here.

        Anyone on the Azure Speech engine — and anyone whose browser fell back to the one-utterance
        path — appears only in the presence table. Without them the reconciler builds no session
        aimed at their language, so they hear the room and the room never hears them.
        """
        now = time.monotonic()
        if now - self._relay_read < RELAY_LANGS_TTL:
            return set(self._relay_langs)
        self._relay_read = now
        try:
            self._relay_langs = store.room_languages(self.code)
        except Exception:  # noqa: BLE001
            # Deliberately broader than api.py's RELAY_ERRORS. This runs first in _reconcile, so
            # anything that escapes lands in _keep's blanket catch and skips the *whole* cycle —
            # no sessions opened for anyone, every cycle, in silence. No database is a supported
            # state; it must never be able to cost the socket participants their meeting.
            self._relay_langs = set()
        return set(self._relay_langs)

    def _reconcile(self) -> None:
        """Give every participant one session per other language in the room, and no more."""
        present = self._relay_languages()
        now = time.monotonic()
        with self.lock:
            langs = {person.lang for person in self.people.values()} | set(present)
            plan = []
            budget = MAX_SESSIONS
            for person in self.people.values():
                wanted = {code for code in langs if code != person.lang}
                # Deterministic ordering so the same pairs survive when the budget bites.
                keep = sorted(wanted)[: max(budget, 0)]
                budget -= len(keep)
                plan.append((person, set(keep)))

        for person, wanted in plan:
            for code in sorted(set(person.sessions) - wanted):
                session = person.sessions.pop(code, None)
                if session:
                    session.close()
            if now < person.retry_at:
                continue
            for code in sorted(wanted - set(person.sessions)):
                if person.gone:
                    break
                try:
                    conn = _open_translation(code)
                except Exception as exc:  # noqa: BLE001 — tell them, keep the room alive
                    # Whatever stopped this one will stop the next — the target language is only
                    # sent *after* the handshake, so a bad code comes back as an error event, not
                    # as an exception here — so stand off rather than working through the list
                    # and reporting the same failure once per language. The order is fixed and
                    # the retry restarts at the same first element, so a hypothetical failure
                    # specific to one language would starve every later one; nothing observed
                    # behaves that way.
                    person.retry_at = time.monotonic() + OPEN_RETRY_SECONDS
                    person.client.event(
                        {"t": "error", "error": f"Could not reach the translation model: {exc}"}
                    )
                    break
                session = _Session(conn, code)
                with self.lock:
                    stale = person.gone
                    if not stale:
                        person.sessions[code] = session
                # Never close under the room lock. close() waits for the peer's handshake *and*
                # for TCP to terminate, and remove() now holds the process-wide _rooms_lock while
                # waiting for this one — so a slow teardown here would block joins to every other
                # room in the process, not just this one.
                if stale:
                    session.close()
                    break
                threading.Thread(
                    target=_pump, args=(self, person, session), daemon=True
                ).start()

    def _flush(self) -> None:
        """Write utterances that have gone quiet into the relay Azure Speech participants poll."""
        now = time.monotonic()
        ready = []
        with self.lock:
            for person in self.people.values():
                if not person.heard.strip():
                    continue
                if (now - person.touched) * 1000 < IDLE_FLUSH_MS:
                    continue
                ready.append((person, person.heard.strip(), dict(person.said)))
                person.heard = ""
                person.said = {}
        for person, heard, said in ready:
            try:
                store.add_utterance(
                    client_id=person.client_id,
                    from_name=person.name,
                    source_lang=person.lang,
                    source_text=heard,
                    translations={k: v.strip() for k, v in said.items() if v.strip()},
                    voice_gender=None,
                    pitch_pct=None,
                    room=self.code,
                )
            except Exception:  # noqa: BLE001 — no database is a supported state; captions still work
                pass


def _drop_sessions(person: _Person) -> None:
    person.stop.set()
    for session in list(person.sessions.values()):
        session.close()
    person.sessions.clear()


def _reporter(person: _Person, session: _Session) -> bool:
    """Every session hears the same microphone, so only one of them reports what was said."""
    codes = sorted(person.sessions)
    return bool(codes) and codes[0] == session.target


def _pump(room: _Room, person: _Person, session: _Session) -> None:
    """Forward one session's output to whoever in the room speaks its target language."""
    gap_ms = 0.0
    spoke = False
    try:
        for raw in session.conn:
            if session.stop.is_set() or person.gone:
                break
            event = json.loads(raw)
            kind = event.get("type", "")

            # Matched by suffix: the prefixes change between API versions.
            if kind.endswith("output_audio.delta"):
                blob = base64.b64decode(event.get("delta") or "")
                if not blob:
                    continue
                span = len(blob) / (realtime.SAMPLE_RATE * realtime.SAMPLE_WIDTH) * 1000
                if _peak(blob) < SILENCE_PEAK:
                    gap_ms += span
                    continue
                listeners = room.listeners(person, session.target)
                if spoke and gap_ms > 0:
                    marker = {"t": "gap", "id": person.id, "ms": int(min(gap_ms, MAX_GAP_MS))}
                    for listener in listeners:
                        listener.client.event(marker)
                gap_ms = 0.0
                spoke = True
                frame = struct.pack("<I", person.id) + blob
                for listener in listeners:
                    listener.client.audio(frame)
            elif kind.endswith("output_transcript.delta"):
                chunk = event.get("delta") or ""
                if not chunk:
                    continue
                with room.lock:
                    person.said[session.target] = person.said.get(session.target, "") + chunk
                    person.touched = time.monotonic()
                payload = {
                    "t": "said",
                    "id": person.id,
                    "clientId": person.client_id,
                    "text": chunk,
                }
                for listener in room.listeners(person, session.target):
                    listener.client.event(payload)
            elif kind.endswith("input_transcript.delta"):
                if not _reporter(person, session):
                    continue
                chunk = event.get("delta") or ""
                if not chunk:
                    continue
                with room.lock:
                    person.heard += chunk
                    person.touched = time.monotonic()
                payload = {
                    "t": "heard",
                    "id": person.id,
                    "clientId": person.client_id,
                    "text": chunk,
                }
                for listener in room.everyone():
                    listener.client.event(payload)
            elif kind.endswith("error"):
                message = (event.get("error") or {}).get("message", "") or "Translation error."
                person.client.event({"t": "error", "error": message})
    except Exception:  # noqa: BLE001 — the model hung up or sent something unreadable
        pass
    finally:
        session.stop.set()
        # Close the connection here, not just at the call sites. Two paths break out of a *live*
        # socket — `person.gone` and a send failure in _deliver — and on both of them this thread
        # pops itself before _drop_sessions' snapshot can see it, so nothing else ever closes it.
        # An abandoned websockets connection is not collected either: its recv_events thread holds
        # a strong reference for as long as it runs, and breaking out of `for raw in conn` runs no
        # cleanup. The result is a live TCP connection to Azure plus a thread, held after the
        # participant has left. Closing an already-closed connection is a no-op, so this is also
        # correct on the normal path.
        session.close()
        # Let the room notice a session that died on its own and open a replacement.
        if person.sessions.get(session.target) is session:
            person.sessions.pop(session.target, None)
            room.wake.set()


def _join(code: str, client_id: str, name: str, lang: str, client: _Client) -> tuple:
    """Get-or-create the room **and** take a seat in it, as one indivisible step.

    Doing these separately is a real race, not a theoretical one: the last participant leaving
    deletes the room from the registry and stops its housekeeping thread. A joiner that fetched
    the room a moment earlier then lands in an object nobody else can reach, whose reconciler has
    already exited — so no sessions are ever opened, nothing is warmed, and the socket sits
    silent until the session cap expires. Reconnects make this the *normal* path.

    Returns ``(room, person)``, and the room it returns is the one the participant is actually in
    — looking it up again afterwards would reopen the very window this closes.
    """
    with _rooms_lock:
        room = _rooms.get(code)
        fresh = room is None
        if room is None:
            room = _Room(code)
            _rooms[code] = room
        person, displaced = room.add(client_id, name, lang, client)
        if person is None and fresh:
            # Nothing will ever call remove() on it, so retire the room we just started.
            del _rooms[code]
            room.closing.set()

    if displaced:
        _drop_sessions(displaced)
        displaced.client.close()
    return room, person


def bridge(ws) -> None:
    """Handle one participant's socket end to end. ``ws`` is a flask-sock ``Server``."""
    try:
        hello_raw = ws.receive(timeout=HELLO_TIMEOUT)
    except Exception:  # noqa: BLE001
        return
    if not hello_raw:
        return
    try:
        hello = json.loads(hello_raw)
    except (ValueError, TypeError):
        return
    if hello.get("type") != "join":
        return

    client = _Client(ws)

    if not realtime.translates():
        client.event({"t": "error", "error": "Live meetings aren't configured on this server."})
        client.close(CLOSE_FLUSH)
        return

    language = languages.get((hello.get("lang") or "").strip())
    if not language:
        client.event({"t": "error", "error": "Unknown language."})
        client.close(CLOSE_FLUSH)
        return

    client_id = store.clean_text(hello.get("clientId"), 64)
    if not client_id:
        client.event({"t": "error", "error": "Missing client id."})
        client.close(CLOSE_FLUSH)
        return
    name = store.clean_text(hello.get("name"), 40) or "Guest"
    code = store.clean_room(hello.get("room") or "")

    room, person = _join(code, client_id, name, language["code"], client)
    if person is None:
        client.event({"t": "error", "error": "That meeting is full."})
        client.close(CLOSE_FLUSH)
        return

    client.event({"t": "ready", "id": person.id, "room": code, "lang": language["code"]})
    room.announce()

    deadline = time.monotonic() + MAX_SESSION_SECONDS
    try:
        while not person.gone and client.alive and time.monotonic() < deadline:
            data = ws.receive(timeout=RECEIVE_TIMEOUT)
            if data is None:
                continue
            if isinstance(data, (bytes, bytearray)):
                if len(data) > MAX_FRAME_BYTES:
                    continue
                # Muting stops the microphone reaching the model, but the timeline still has to
                # run — a session with a hole in it stops speaking. The warmer fills it.
                if person.muted:
                    continue
                person.timeline.feed(data)
            else:
                try:
                    control = json.loads(data)
                except (ValueError, TypeError):
                    continue
                kind = control.get("type")
                if kind == "leave":
                    break
                if kind == "mute":
                    person.muted = bool(control.get("on"))
    except Exception:  # noqa: BLE001 — the browser dropped; tear down cleanly
        pass
    finally:
        client.close(CLOSE_FLUSH)
        room.remove(person)
        room.announce()


def register_room(sock, path: str) -> None:
    """Attach the room bridge to a flask-sock ``Sock`` at ``path``.

    The endpoint name is derived from the path for the same reason as in ``stream.py``: flask-sock
    names the route after the decorated function, so two apps registering this would collide and
    Flask would refuse to start.
    """

    @sock.route(path, endpoint=path.strip("/").replace("/", "_"))
    def _room(ws):  # noqa: ANN001 — flask-sock passes the Server object
        bridge(ws)
