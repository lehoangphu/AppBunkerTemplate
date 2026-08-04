"""Turn-by-turn voice, spoken by Azure AI Speech.

The original implementation was the browser's own ``speechSynthesis``, and it failed in the two
ways that matter in a moving car:

1. **It stops.** Mobile engines suspend synthesis when the tab is backgrounded, when the screen
   locks, or simply after a long idle stretch, and they do it silently — nothing throws, the
   utterance is just never spoken. A driver two junctions past the last thing they heard has no
   way to know the voice died rather than the road being straight.
2. **It sounds bad.** The stock voice differs on every phone, and on most of them it is the old
   formant synthesiser, which is exactly the thing you cannot understand over road noise.

Synthesising server-side turns guidance into ordinary audio playback, which a browser will not
suspend once it has been unlocked by a user gesture, and gives every driver the same neural voice.

The subscription key never leaves the server: unlike the Translator, which needs a token because
the *browser* talks to Speech, here the browser only ever talks to us and receives MP3 bytes.

Instructions repeat heavily on a single drive ("Turn left.", "Keep right.") and across every drive
anyone takes, so results are cached in-process. A cache hit is the common case and costs nothing.
"""

from __future__ import annotations

import os
import threading
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

# 24 kHz mono MP3: small enough to fetch on a phone connection between two junctions, and far more
# than enough for speech. The browser decodes it with the WebAudio decoder it already has.
OUTPUT_FORMAT = "audio-24khz-48kbitrate-mono-mp3"

# Neural, and multilingual so a street name in another language is not mangled. Overridable because
# voice is taste, and because a region that has retired a voice must not take guidance down with it.
DEFAULT_VOICE = "en-US-AvaMultilingualNeural"

# If the configured voice is refused, this one is tried once. It is the longest-standing US neural
# voice there is, so "the voice name is wrong" can never be the reason a driver hears nothing.
FALLBACK_VOICE = "en-US-JennyNeural"

# The only status worth a second attempt. Speech answers 400 to an unknown voice name, and answers
# it at once — so the retry costs milliseconds. Every other failure is retried into a second full
# timeout for nothing; see `say`.
RETRY_STATUS = 400

# Slightly brisk. Guidance that arrives late is worse than guidance that arrives fast.
RATE = "+8%"

# A driving instruction is a sentence. Anything longer is not guidance, and this endpoint is
# reachable by anyone, so it is also the abuse bound.
MAX_CHARS = 300

TIMEOUT_SECONDS = 10

# Roughly 12 MB at 48 kbit/s — a few thousand distinct instructions, which is far more than one
# process will ever see. Cheap insurance against a busy day, not a design constraint.
CACHE_MAX_ENTRIES = 400

_cache: dict[tuple[str, str], bytes] = {}
_cache_lock = threading.Lock()


class VoiceError(RuntimeError):
    """Raised when Speech is unreachable or refuses the request.

    ``status`` is the HTTP status Speech answered with, or ``None`` when the request never got an
    answer at all (timeout, DNS, connection refused). The difference decides whether retrying is
    worth anything — see :func:`say`.
    """

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def _env(*names: str) -> str | None:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def key() -> str | None:
    return _env("AZURE_SPEECH_KEY", "SPEECH_KEY")


def region() -> str | None:
    return _env("AZURE_SPEECH_REGION", "SPEECH_REGION")


def voice() -> str:
    return _env("LEGALRALLY_VOICE") or DEFAULT_VOICE


def is_enabled() -> bool:
    """Both halves are needed. Without them the client falls back to the browser's own voice."""
    return bool(key() and region())


def _ssml(text: str, name: str) -> bytes:
    return (
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">'
        f'<voice name="{escape(name)}"><prosody rate="{RATE}">{escape(text)}</prosody></voice>'
        f"</speak>"
    ).encode("utf-8")


def _synthesise(text: str, name: str) -> bytes:
    current_region = region()
    url = f"https://{current_region}.tts.speech.microsoft.com/cognitiveservices/v1"
    request = urllib.request.Request(
        url,
        data=_ssml(text, name),
        method="POST",
        headers={
            "Ocp-Apim-Subscription-Key": key() or "",
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": OUTPUT_FORMAT,
            "User-Agent": "LegalRally",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise VoiceError(f"Speech returned HTTP {exc.code}.", status=exc.code) from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise VoiceError(f"Could not reach Speech: {exc}", status=None) from exc


def say(text: str) -> bytes:
    """MP3 for one spoken instruction. Cached, because guidance repeats itself constantly."""
    text = (text or "").strip()
    if not text:
        raise VoiceError("Nothing to say.")
    if len(text) > MAX_CHARS:
        raise VoiceError("That is longer than a driving instruction.")
    if not is_enabled():
        raise VoiceError("Speech is not configured on the server.")

    name = voice()
    cache_key = (name, text)
    with _cache_lock:
        hit = _cache.get(cache_key)
    if hit is not None:
        return hit

    try:
        audio = _synthesise(text, name)
    except VoiceError as first:
        # Retry ONLY when Speech actively refused the voice *name*, which it answers 400 to. That
        # reply is immediate, so the second attempt is nearly free.
        #
        # Retrying anything else is worse than useless. `_synthesise` raises the same VoiceError
        # for a timeout as for a bad voice, so an unconditional retry gives an uncached request a
        # worst case of 2 x TIMEOUT_SECONDS holding a gunicorn worker — and those 32 threads serve
        # every app in the process, not just this one — while sending a struggling Speech region a
        # second request per call. A bad key (401/403), throttling (429), a 5xx and a dead network
        # (status None) all fail the same way twice, so they propagate on the first attempt.
        if first.status != RETRY_STATUS or name == FALLBACK_VOICE:
            raise
        audio = _synthesise(text, FALLBACK_VOICE)

    if not audio:
        raise VoiceError("Speech returned no audio.")

    with _cache_lock:
        if len(_cache) >= CACHE_MAX_ENTRIES:
            for stale in list(_cache)[: len(_cache) - CACHE_MAX_ENTRIES + 1]:
                _cache.pop(stale, None)
        _cache[cache_key] = audio
    return audio
