"""Reading the memorial aloud — Azure Speech narration for a memorial.

The task asks that a visitor hear audio while the photographs play. A family that has a recording of
the person, or a piece of music, uploads it and that is what plays. **Most families have neither**,
and a slideshow with no sound is a slideshow with the feature missing, so this module turns the
written page into a spoken one instead. **It happens on its own**: the reading starts with the
slideshow, and nobody has to have pressed a button first (see :mod:`memorial.api`).

Four things are worth knowing before changing anything here:

* **The reading is the person, not just the story.** :func:`reading_text` opens with the name, the
  headline and the dates and only then reads the story, because a visitor who arrives at a shared
  link is being told *who this is* before they are told about them. Those fields are read as the
  family typed them — nothing is invented around them, and the em dash the page shows between the
  dates is deliberately not spoken, because a voice reads punctuation like that either literally or
  not at all.
* **The key never leaves the server, and there is no key here at all.** Narration goes through
  :mod:`speech_pool`, so a story the primary Speech resource cannot serve is read by the backup
  instead of failing. ``AGENTS.md`` is emphatic that no app may read ``AZURE_SPEECH_KEY`` directly.
* **A long story is synthesized in pieces and joined.** Azure caps a single synthesis request, and a
  life story is easily longer than that cap, so the text is split on sentence boundaries and the
  resulting MP3s are concatenated. MP3 is a stream of self-contained frames, so joining the bytes
  produces one playable file with no re-encoding — which is exactly why the output format is MP3 and
  not WAV, where the same trick would leave a header in the middle of the audio.
* **:func:`reading_key` is what keeps that from happening on every visit.** It hashes the exact words
  that were read, so a stored reading can be matched against the memorial as it is *now* with one
  database query. Without it "is this reading still current?" could only be answered by synthesizing
  a new one and comparing — i.e. by doing the expensive thing in order to find out whether the
  expensive thing was needed.
"""

from __future__ import annotations

import hashlib
import re
from xml.sax.saxutils import escape

import speech_pool

# MP3 at 24 kHz — good enough for a spoken voice, small enough to store per memorial, and frame-wise
# concatenable (see the module docstring).
OUTPUT_FORMAT = "audio-24khz-96kbitrate-mono-mp3"
OUTPUT_MIME = "audio/mpeg"

# The voices offered. Multilingual first: a memorial story often carries names, places and phrases
# from another language, and a monolingual voice mangles exactly the words that matter most here.
VOICES = (
    {"id": "en-US-AvaMultilingualNeural", "label": "Ava — warm, female"},
    {"id": "en-US-AndrewMultilingualNeural", "label": "Andrew — gentle, male"},
    {"id": "en-US-EmmaMultilingualNeural", "label": "Emma — soft, female"},
    {"id": "en-US-BrianMultilingualNeural", "label": "Brian — steady, male"},
)
DEFAULT_VOICE = VOICES[0]["id"]
_VOICE_IDS = {voice["id"] for voice in VOICES}

# Read a little slower than conversational. This is a eulogy, not an announcement.
PROSODY_RATE = "-8%"

# How much text one request carries. Azure's own ceiling is larger; staying well under it keeps a
# single slow chunk from pushing the whole narration past the request timeout.
CHUNK_CHARS = 1800

# The most we will read in one go. Roughly 40 minutes of speech — far past any real memorial, and
# the point at which "generate narration" stops being a click and starts being a job. It is measured
# against the whole reading, not the story alone, since the whole reading is what gets synthesized.
MAX_READING_CHARS = 24000

# Sentence-ish boundaries. Deliberately generous about what ends a sentence, because a story typed
# into a textarea uses line breaks as punctuation at least as often as full stops.
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n{2,}")


class NarrationError(RuntimeError):
    """A narration could not be produced. ``status`` carries Azure's code when there was one."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def is_enabled() -> bool:
    """True when any Speech resource is configured.

    Deliberately not "is the primary answering". A capability that hid itself the moment its primary
    went unhealthy would take narration away from users the backup serves perfectly well.
    """
    return speech_pool.is_enabled()


def resources_status() -> list[dict]:
    """Per-resource Speech health for ``/config`` — a silent fallback is how a dead primary goes
    unnoticed, because the feature still works and nobody looks."""
    return speech_pool.status()


def clean_voice(voice) -> str:
    """The requested voice if we offer it, else the default. Never trust a name from the client."""
    return voice if isinstance(voice, str) and voice in _VOICE_IDS else DEFAULT_VOICE


def voice_label(voice: str) -> str:
    """The short human name of a voice — "Ava" — for a caption under the track."""
    for offered in VOICES:
        if offered["id"] == voice:
            return offered["label"].split("—")[0].strip()
    return voice


def reading_text(page: dict) -> str:
    """The whole reading for one memorial: who this is, then their story.

    The fields are spoken as the family typed them, in the order the page shows them, with one
    difference that matters: the dates are read as *sentences* rather than as the ``1932 — 2026``
    the page prints. An em dash is not something a voice can say — depending on the engine it is
    either skipped, so the two years run together into one number, or read out as a word.

    Each part is its own paragraph. :data:`_SENTENCE_SPLIT` treats a blank line as a break, so this
    also decides where the text may be cut into synthesis requests, and the cut can never land
    inside the person's name.

    A memorial always has a name, so this is never empty — which is what lets the reading exist for
    a family who has not written a story yet.
    """
    parts: list[str] = []
    for field in ("name", "headline"):
        value = (page.get(field) or "").strip()
        if value:
            parts.append(value if value.endswith((".", "!", "?", "…")) else f"{value}.")

    born = (page.get("born") or "").strip()
    died = (page.get("died") or "").strip()
    dates = []
    if born:
        dates.append(f"Born {born.rstrip('.')}.")
    if died:
        dates.append(f"Died {died.rstrip('.')}.")
    if dates:
        parts.append(" ".join(dates))

    story = (page.get("story") or "").strip()
    if story:
        parts.append(story)
    return "\n\n".join(parts)


def reading_key(text: str) -> str:
    """A stable fingerprint of the words that were read.

    Stored beside a generated track so a later visit can ask "does this reading still match the
    memorial?" in one query. It hashes the text and nothing else — deliberately **not** the voice —
    so that editing a comma regenerates the reading while merely re-opening the page never does, and
    a creator's chosen voice survives an edit rather than being reset to the default (see
    :func:`store.narration_voice`).
    """
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


def chunk(text: str) -> list[str]:
    """Split a story into request-sized pieces at sentence boundaries.

    A sentence longer than a whole chunk is passed through rather than cut mid-word: it is rare, it
    is still within Azure's real limit, and hard-slicing it would put a break in the middle of a
    phrase someone chose carefully.
    """
    text = (text or "").strip()
    if not text:
        return []
    pieces: list[str] = []
    current = ""
    for sentence in (s.strip() for s in _SENTENCE_SPLIT.split(text) if s and s.strip()):
        if not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= CHUNK_CHARS:
            current = f"{current} {sentence}"
        else:
            pieces.append(current)
            current = sentence
    if current:
        pieces.append(current)
    return pieces


def build_ssml(text: str, voice: str) -> str:
    """Wrap one chunk in SSML.

    ``escape`` is doing real work: the story is free text somebody typed, so a single ``&`` would
    make the document invalid and Azure would answer 400 for that chunk — a silent gap in the middle
    of a reading, with nothing on the page to explain it.
    """
    return (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">'
        f'<voice name="{escape(voice)}">'
        f'<prosody rate="{PROSODY_RATE}">{escape(text)}</prosody>'
        "</voice></speak>"
    )


def narrate(text: str, voice: str | None = None) -> tuple[bytes, str, str]:
    """Read a memorial aloud. Returns ``(mp3_bytes, mime, voice_used)``.

    ``text`` is a whole reading as :func:`reading_text` composes it, not the raw story.

    Raises :class:`NarrationError` for anything the caller can act on — no Speech configured, nothing
    to read, a reading past the ceiling, or a service failure that outlived both resources.
    """
    text = (text or "").strip()
    if not text:
        raise NarrationError("There is nothing to read yet.")
    if len(text) > MAX_READING_CHARS:
        raise NarrationError(
            f"This memorial is longer than narration supports ({MAX_READING_CHARS:,} characters)."
        )

    chosen = clean_voice(voice)
    pieces = chunk(text)
    if not pieces:
        raise NarrationError("There is nothing to read yet.")

    audio = bytearray()
    for piece in pieces:
        try:
            part, _resource = speech_pool.synthesize(
                build_ssml(piece, chosen),
                OUTPUT_FORMAT,
                user_agent="prototype-memorial",
            )
        except speech_pool.NotConfigured as exc:
            raise NarrationError("Narration is not configured on the server.") from exc
        except speech_pool.SpeechError as exc:
            raise NarrationError(str(exc), status=exc.status) from exc
        audio.extend(part)

    if not audio:
        raise NarrationError("The narration came back empty.", status=502)
    return bytes(audio), OUTPUT_MIME, chosen
