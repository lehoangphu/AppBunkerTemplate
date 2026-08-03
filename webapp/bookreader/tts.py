"""Narration: Azure AI Speech neural text-to-speech.

Why Speech and not a generative model: narration must be *verbatim*. A book is someone's writing,
and a generative model asked to "read this aloud" will paraphrase, summarise or skip. Neural TTS
speaks exactly the characters it is given, is fast enough to synthesize a block while the previous
one plays, and costs a fraction as much. GPT-realtime earns its place in discussion mode, where
generating is the point.

The subscription key never leaves the server. Unlike the Translator, which mints a browser token for
the Speech SDK, narration is synthesized here and returned as audio bytes, because the result is
cached and shared between listeners — synthesizing in the browser would re-bill every play.
"""

from __future__ import annotations

import os
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

_KEY_VARS = ("AZURE_SPEECH_KEY", "SPEECH_KEY")
_REGION_VARS = ("AZURE_SPEECH_REGION", "SPEECH_REGION")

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


def _first_env(names: tuple[str, ...]) -> str | None:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def subscription_key() -> str | None:
    return _first_env(_KEY_VARS)


def region() -> str | None:
    return _first_env(_REGION_VARS)


def is_enabled() -> bool:
    """Narration needs both halves; without them the player explains itself instead of failing."""
    return bool(subscription_key() and region())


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


def _endpoint(current_region: str) -> str:
    """The TTS host is derived from the region, not from ``AZURE_SPEECH_ENDPOINT``.

    That variable points at the Cognitive Services control plane
    (``https://<region>.api.cognitive.microsoft.com/``), which does not serve synthesis. Speech has
    a separate data plane host per region, and using the wrong one returns 404.
    """
    return f"https://{current_region}.tts.speech.microsoft.com/cognitiveservices/v1"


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
    """Synthesize one narration block. Returns ``(audio_bytes, mime_type)``."""
    key = subscription_key()
    current_region = region()
    if not key or not current_region:
        raise TtsError("Speech is not configured on the server.")

    text = (text or "").strip()
    if not text:
        raise TtsError("Nothing to narrate.")

    voice = clean_voice(voice)
    ssml = build_ssml(text, voice)

    request = urllib.request.Request(
        _endpoint(current_region),
        data=ssml.encode("utf-8"),
        method="POST",
        headers={
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": AUDIO_FORMAT,
            "User-Agent": "prototype-bookreader",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            audio = response.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:200].strip()
        except OSError:
            pass
        raise TtsError(f"Speech returned HTTP {exc.code}. {detail}".strip()) from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise TtsError(f"Could not reach the Speech service: {exc}") from exc

    if not audio:
        raise TtsError("Speech returned no audio.")

    return audio, AUDIO_MIME
