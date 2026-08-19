"""Narration: Azure AI Speech neural text-to-speech.

Why Speech and not a generative model: narration must be *verbatim*. A book is someone's writing,
and a generative model asked to "read this aloud" will paraphrase, summarise or skip. Neural TTS
speaks exactly the characters it is given, is fast enough to synthesize a block while the previous
one plays, and costs a fraction as much. GPT-realtime earns its place in discussion mode, where
generating is the point.

The subscription key never leaves the server. Unlike the Translator, which mints a browser token for
the Speech SDK, narration is synthesized here and returned as audio bytes, because the result is
cached and shared between listeners — synthesizing in the browser would re-bill every play.

Which Speech resource does the work is :mod:`speech_pool`'s decision, not this module's: it holds a
primary and a backup and moves between them on its own. Narration used to read ``AZURE_SPEECH_KEY``
directly, so a single unhealthy resource silenced every book in the library at once.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

import speech_pool

# MP3 rather than WAV: roughly a tenth the bytes for speech, which matters because every block is
# stored in Postgres and shipped to the browser. 24 kHz is the sample rate the neural voices are
# modelled at, so asking for more only inflates the file.
AUDIO_FORMAT = "audio-24khz-48kbitrate-mono-mp3"
AUDIO_MIME = "audio/mpeg"

_TIMEOUT_SECONDS = 60

# A curated shortlist. Azure offers hundreds of voices, but a book is long-form listening, so the
# choice is narrowed to voices that hold up over hours. The requested voice is validated against this
# list server-side — an arbitrary string would otherwise reach the upstream API, and an unknown voice
# fails the whole request rather than the one block.
#
# `lang` is the bare language a voice is *for*. `multilingual` is a different question and the one
# that matters for a book in another language: **only Azure's "Multilingual" voices can read text
# outside their own locale.** The plain regional voices below are excellent English narrators and
# produce nonsense on anything else. Measured on real passages of the Vietnamese book in the
# library, round-tripped back through Vietnamese recognition:
#
#     en-US-BrianMultilingualNeural     94.3%   0.276 s/syllable   multilingual
#     vi-VN-NamMinhNeural               93.9%   0.266 s/syllable   native
#     vi-VN-HoaiMyNeural                93.5%   0.267 s/syllable   native
#     en-US-EmmaMultilingualNeural      93.0%   0.268 s/syllable   multilingual
#     en-US-AvaMultilingualNeural       92.1%   0.267 s/syllable   multilingual
#     en-US-AndrewMultilingualNeural    90.8%   0.300 s/syllable   multilingual
#     en-AU-NatashaNeural               11.2%   0.356 s/syllable   ENGLISH ONLY
#     en-GB-RyanNeural                   8.3%   0.337 s/syllable   ENGLISH ONLY
#     en-GB-SoniaNeural                  5.2%   0.307 s/syllable   ENGLISH ONLY
#
# That is not a gradient, it is a cliff: the multilingual voices are within noise of the native ones
# and the regional voices are unusable. So `multilingual` gates the fallback tier — see
# :func:`voices_for` — and a book in a language we have no native voice for is still narratable,
# while nobody is ever offered Sonia to read Vietnamese.
#
# `xml:lang` is *not* the lever. The multilingual voices detect the language from the text and
# scored within one point either way, and stamping `vi-VN` on Sonia does not help her at all.
#
# The reverse is not symmetric and is the reason a book's language must be detected rather than
# assumed: a native `vi-VN` voice reading English produces gibberish, scoring 19%.
VOICES: tuple[dict[str, object], ...] = (
    {
        "id": "en-US-AndrewMultilingualNeural",
        "label": "Andrew — warm, US",
        "locale": "en-US",
        "lang": "en",
        "multilingual": True,
    },
    {
        "id": "en-US-AvaMultilingualNeural",
        "label": "Ava — clear, US",
        "locale": "en-US",
        "lang": "en",
        "multilingual": True,
    },
    {
        "id": "en-US-BrianMultilingualNeural",
        "label": "Brian — relaxed, US",
        "locale": "en-US",
        "lang": "en",
        "multilingual": True,
    },
    {
        "id": "en-US-EmmaMultilingualNeural",
        "label": "Emma — bright, US",
        "locale": "en-US",
        "lang": "en",
        "multilingual": True,
    },
    {
        "id": "en-GB-RyanNeural",
        "label": "Ryan — British",
        "locale": "en-GB",
        "lang": "en",
        "multilingual": False,
    },
    {
        "id": "en-GB-SoniaNeural",
        "label": "Sonia — British",
        "locale": "en-GB",
        "lang": "en",
        "multilingual": False,
    },
    {
        "id": "en-AU-NatashaNeural",
        "label": "Natasha — Australian",
        "locale": "en-AU",
        "lang": "en",
        "multilingual": False,
    },
    {
        "id": "vi-VN-HoaiMyNeural",
        "label": "Hoài My — nữ, Việt Nam",
        "locale": "vi-VN",
        "lang": "vi",
        "multilingual": False,
    },
    {
        "id": "vi-VN-NamMinhNeural",
        "label": "Nam Minh — nam, Việt Nam",
        "locale": "vi-VN",
        "lang": "vi",
        "multilingual": False,
    },
)

DEFAULT_VOICE = VOICES[0]["id"]
_VOICE_IDS = {voice["id"] for voice in VOICES}
_BY_ID = {voice["id"]: voice for voice in VOICES}


class TtsError(RuntimeError):
    """Raised when synthesis fails upstream. The API turns this into a 502."""


def subscription_key() -> str | None:
    return speech_pool.subscription_key()


def region() -> str | None:
    return speech_pool.region()


def is_enabled() -> bool:
    """Narration needs a Speech resource; without one the player explains itself instead of failing."""
    return speech_pool.is_enabled()


def resources_status() -> list[dict]:
    """Per-resource health for ``/config`` — a silent fallback is how a dead primary goes unnoticed."""
    return speech_pool.status()


def clean_voice(value: str | None) -> str:
    """Fall back to the default rather than rejecting — an unknown voice is not worth a 400."""
    candidate = (value or "").strip()
    return candidate if candidate in _VOICE_IDS else DEFAULT_VOICE


def voices_for(lang: str | None) -> tuple[dict[str, object], ...]:
    """The voices offered for a book in ``lang``, best first.

    A book's own language leads, then **multilingual** English voices as the fallback tier. That
    second tier is what makes a book in a language we have no native voice for narratable at all,
    and it is why the filter is ``multilingual`` rather than ``lang == "en"``: Azure's plain
    regional voices are English-only and score 5–11% on Vietnamese — unusable, not merely accented.
    Offering Sonia to read a Vietnamese book is offering a broken choice, and the listener has no
    way to know it is broken until they press play.

    Vietnamese voices are likewise **not** offered for an English book: they are native voices and
    read English at 19%, which is the same mistake in the other direction.

    The order is what the page turns into a ``<select>``, so "best first" is the whole contract: the
    first entry is what the book is narrated with until someone chooses otherwise.
    """
    code = (lang or "").strip().lower()
    if not code or code == "en":
        return tuple(voice for voice in VOICES if voice["lang"] == "en")
    matching = tuple(voice for voice in VOICES if voice["lang"] == code)
    fallback = tuple(voice for voice in VOICES if voice["lang"] == "en" and voice["multilingual"])
    return matching + fallback


def default_voice_for(lang: str | None) -> str:
    """The voice a book in ``lang`` is narrated with until its listener picks another."""
    offered = voices_for(lang)
    return offered[0]["id"] if offered else DEFAULT_VOICE


def voice_lang(voice: str) -> str:
    """The bare language a voice is for. Unknown voices report English, matching the fallback."""
    entry = _BY_ID.get(voice)
    return entry["lang"] if entry else "en"


def locale_of(voice: str) -> str:
    """The locale to stamp into the SSML.

    Falling back to ``en-US`` for an unrecognised voice would be wrong for a native voice — a
    ``vi-VN`` voice told it is speaking ``en-US`` is being contradicted about the one thing it does —
    so the locale is derived from the voice's own name when the entry is missing. Azure voice ids are
    ``<language>-<REGION>-<Name>Neural``, which is exactly the locale plus a suffix.
    """
    entry = _BY_ID.get(voice)
    if entry:
        return entry["locale"]
    parts = (voice or "").split("-")
    if len(parts) >= 3 and 2 <= len(parts[0]) <= 3 and parts[1].isalpha():
        return f"{parts[0]}-{parts[1]}"
    return "en-US"


def build_ssml(text: str, voice: str) -> str:
    """Wrap the block in SSML.

    ``escape`` is doing real work: book text is full of ``&`` and angle brackets, and an unescaped
    one makes the whole document invalid, which Azure answers with a 400 for that block only —
    a single stray ampersand would silently break one paragraph of an otherwise fine book.

    There is no rate control here on purpose. Playback speed is the browser's ``playbackRate``, so
    one cached recording serves every listener whatever speed they choose; baking the rate into the
    audio would fork the cache per speed and re-bill synthesis for the whole book.
    """
    return (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        f'xml:lang="{locale_of(voice)}">'
        f'<voice name="{voice}">{escape(text or "")}</voice>'
        "</speak>"
    )


def synthesize(text: str, voice: str | None = None) -> tuple[bytes, str]:
    """Synthesize one narration block. Returns ``(audio_bytes, mime_type)``.

    The resource is chosen by :mod:`speech_pool`, so a block that the primary cannot serve is
    narrated by the backup instead of failing the play.
    """
    text = (text or "").strip()
    if not text:
        raise TtsError("Nothing to narrate.")

    voice = clean_voice(voice)
    ssml = build_ssml(text, voice)

    try:
        audio, _resource = speech_pool.synthesize(
            ssml,
            AUDIO_FORMAT,
            user_agent="prototype-bookreader",
            timeout=_TIMEOUT_SECONDS,
        )
    except speech_pool.NotConfigured as exc:
        raise TtsError("Speech is not configured on the server.") from exc
    except speech_pool.SpeechError as exc:
        raise TtsError(str(exc)) from exc

    return audio, AUDIO_MIME
