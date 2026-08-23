"""Reading the story aloud — Azure Speech narration for a memorial.

The task asks that a visitor hear audio while the photographs play. A family that has a recording of
the person, or a piece of music, uploads it and that is what plays. **Most families have neither**,
and a slideshow with no sound is a slideshow with the feature missing, so this module turns the
written story into a spoken one instead. The creator presses "Read the story aloud" once and the
result is stored as an ordinary audio track, indistinguishable to the player from an uploaded one.

Two things are worth knowing before changing anything here:

* **The key never leaves the server, and there is no key here at all.** Narration goes through
  :mod:`speech_pool`, so a story the primary Speech resource cannot serve is read by the backup
  instead of failing. ``AGENTS.md`` is emphatic that no app may read ``AZURE_SPEECH_KEY`` directly.
* **A long story is synthesized in pieces and joined.** Azure caps a single synthesis request, and a
  life story is easily longer than that cap, so the text is split on sentence boundaries and the
  resulting MP3s are concatenated. MP3 is a stream of self-contained frames, so joining the bytes
  produces one playable file with no re-encoding — which is exactly why the output format is MP3 and
  not WAV, where the same trick would leave a header in the middle of the audio.
"""

from __future__ import annotations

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

# The most story we will read in one go. Roughly 40 minutes of speech — far past any real memorial,
# and the point at which "generate narration" stops being a click and starts being a job.
MAX_STORY_CHARS = 24000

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


def narrate(story: str, voice: str | None = None) -> tuple[bytes, str, str]:
    """Read a story aloud. Returns ``(mp3_bytes, mime, voice_used)``.

    Raises :class:`NarrationError` for anything the caller can act on — no Speech configured, an
    empty story, a story past the ceiling, or a service failure that outlived both resources.
    """
    story = (story or "").strip()
    if not story:
        raise NarrationError("There is no story to read yet.")
    if len(story) > MAX_STORY_CHARS:
        raise NarrationError(
            f"The story is longer than narration supports ({MAX_STORY_CHARS:,} characters)."
        )

    chosen = clean_voice(voice)
    pieces = chunk(story)
    if not pieces:
        raise NarrationError("There is no story to read yet.")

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
