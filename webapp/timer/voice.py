"""Timer's spoken voice — Azure AI Speech neural text to speech.

Timer used to speak with the browser's own ``speechSynthesis``, and the trade was written down at
the time: no network, no key, no latency, at the cost of "whatever voice the device happens to
have". That cost turned out to be the whole feature. A chain is listened to from a mat or a
treadmill with the screen face-down, so the *only* thing the app is on those minutes is a voice —
and on most phones the default is the old formant synthesiser, which reads a paragraph of
Vietnamese in a flat robotic register. An introduction someone wrote to set the tone of a session
was being read by the worst voice on the device.

So the announcements and both introductions are now synthesised server-side by Azure's neural
voices and played as ordinary audio, exactly the way :mod:`legalrally.voice` does it. The
subscription key never leaves the server — the browser only ever talks to us and receives MP3
bytes — and which Speech resource answers is :mod:`speech_pool`'s decision, so an unhealthy primary
costs a moment rather than a silent session.

**Web Speech is kept as the fallback and that is deliberate.** Speech being unconfigured, a network
that drops mid-chain, or a 502 must cost the user the *timbre* of the voice and nothing else — a
chain that stops talking is a chain someone stops trusting. The client falls back per utterance.

### Which voices, and why these are "the latest"

Measured against the pool on 2026-08-20, not assumed:

* The HD tier (``en-US-Ava:DragonHDLatestNeural`` and friends) is **not served by either pooled
  resource**. Both live in ``centralus``, and every HD voice name is refused there with a bare
  ``400`` — including through a multi-service AI Foundry resource in the same region. The voice
  list for that region returns 556 voices and not one of them is HD.
* So the newest generation actually reachable is the **multilingual neural** family for English
  (``en-US-AvaMultilingualNeural``) and the native neural voices for Vietnamese
  (``vi-VN-HoaiMyNeural``). BookReader measured the multilingual voices at 94% intelligibility
  against 93.5% for the native Vietnamese ones, so they are the same tier of model; the native
  voice is chosen for Vietnamese because accent is the point of a native voice, not intelligibility.

Both are overridable by environment variable for exactly that reason: the day a pooled resource
serves HD, adopting it is a setting rather than a deploy. The page also offers a fixed allowlist of
standard neural voices, including the deep Vietnamese male ``vi-VN-NamMinhNeural``.
"""

from __future__ import annotations

import os
import threading
from xml.sax.saxutils import escape

import speech_pool

# 24 kHz mono MP3 — the rate the neural voices are modelled at, and a tenth the bytes of WAV. An
# announcement is a couple of seconds, so a whole chain's speech is a few tens of KB.
OUTPUT_FORMAT = "audio-24khz-48kbitrate-mono-mp3"
AUDIO_MIME = "audio/mpeg"

# The interface languages Timer offers. A request for anything else is read as Vietnamese, which is
# the app's own default, rather than rejected — the client only ever sends these two.
LOCALES = {"vi": "vi-VN", "en": "en-US"}
DEFAULT_LANG = "vi"

# The newest generation reachable on the pool; see the module docstring for the measurement.
DEFAULT_VOICES = {
    "vi": "vi-VN-HoaiMyNeural",
    "en": "en-US-AvaMultilingualNeural",
}

# These are the voices the page offers. They are all standard neural voices available on the pooled
# centralus resources; the Vietnamese male voice is deliberately first-class rather than only a retry.
VOICE_OPTIONS = {
    "vi": (
        {"id": "vi-VN-HoaiMyNeural", "label": {"vi": "Hoài My (nữ)", "en": "Hoài My (female)"}},
        {"id": "vi-VN-NamMinhNeural", "label": {"vi": "Nam Minh (nam trầm)", "en": "Nam Minh (deep male)"}},
    ),
    "en": (
        {"id": "en-US-AvaMultilingualNeural", "label": {"vi": "Ava (nữ)", "en": "Ava (female)"}},
        {"id": "en-US-GuyNeural", "label": {"vi": "Guy (nam trầm)", "en": "Guy (deep male)"}},
        {"id": "en-US-DavisNeural", "label": {"vi": "Davis (nam)", "en": "Davis (male)"}},
    ),
}

# Tried once, and only when Speech actively refused the configured voice *name* with a 400. It is
# the longest-standing neural voice for each language, so "the voice name is wrong" can never be
# the reason a chain goes quiet.
FALLBACK_VOICES = {
    "vi": "vi-VN-NamMinhNeural",
    "en": "en-US-JennyNeural",
}

# The only status worth a second attempt. Speech answers 400 to an unknown voice immediately, so
# the retry costs milliseconds; every other failure has already been tried on every resource in the
# pool by the time it gets here, and retrying it would hold a gunicorn worker for a second full
# timeout. Those 32 threads serve every app in the process.
RETRY_STATUS = 400

# Two paces, because the app has two kinds of speech and the difference is the point of the
# introduction. An announcement is glanced at ("Timer 1, 7 minutes, starting"); an introduction is
# *listened to*. The client's Web Speech path uses rate 0.78 for the same reason — a neural voice
# does not need to be slowed as far to stay clear, and below about -20% it starts to drag rather
# than enunciate, so this is the equivalent, not the same number.
#
# These are **multipliers** rather than the SSML percentage strings they used to be, because the
# reader can now speed the reading up or slow it down (:data:`SPEEDS`) and the two have to compose.
# One number multiplied by another is a rate anyone can reason about; two percentages added
# together is a rate that has to be worked out.
BASE_RATES = {"announce": 1.0, "intro": 0.88}
DEFAULT_STYLE = "announce"

# Reading speed, as the **+ / − control on the run head** moves it. The step is the wire format: a
# small signed integer, so 0 always means "as the app would read it anyway" whatever the two base
# rates above happen to be, and a client from a different deployment cannot ask for a pace this one
# has never heard of.
#
# The factors are what the reader is shown (0.8×, 1.0×, 1.3×), which is why they are round numbers
# rather than the percentages that reach Azure. Five steps, not a slider: this is pressed while a
# reading is under way, often on a phone, and a control you can hit without looking beats one you
# can tune precisely. The slowest is deliberately not slower than 0.8 — combined with the intro
# base that is already about -30%, and past roughly -40% a neural voice drags rather than
# enunciates, which is worse than it is slow.
SPEEDS = {-2: 0.8, -1: 0.9, 0: 1.0, 1: 1.15, 2: 1.3}
DEFAULT_SPEED = 0

# One chunk of an introduction, capped by the client at 120 characters, plus headroom for an
# announcement built from a long timer name. This endpoint is reachable by anyone, so it is also
# the abuse bound.
MAX_CHARS = 600

TIMEOUT_SECONDS = 15

# Announcements repeat relentlessly — "Timer 1, 5 minutes, starting" is said on every run of every
# chain that has it — and an introduction is re-read every time its chain is started. A cache hit
# costs nothing and is heard instantly. Roughly 10 MB at 48 kbit/s, which is generous for one
# process.
CACHE_MAX_ENTRIES = 300

_cache: dict[tuple[str, str, str], bytes] = {}
_cache_lock = threading.Lock()


class VoiceError(RuntimeError):
    """Raised when Speech is unreachable or refuses the request.

    ``status`` is the HTTP status Speech answered with, or ``None`` when the request never got an
    answer at all. The difference is what decides whether a retry is worth anything — see
    :func:`say`.
    """

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def clean_lang(value: str | None) -> str:
    code = (value or "").strip().lower()[:5]
    return code if code in LOCALES else DEFAULT_LANG


def clean_style(value: str | None) -> str:
    style = (value or "").strip().lower()
    return style if style in BASE_RATES else DEFAULT_STYLE


def clean_speed(value) -> int:
    """Normalise a requested reading speed to one of :data:`SPEEDS`.

    Falls back to the default rather than erroring, for the same reason ``clean_sort`` does: an
    unrecognised step is a client from another deployment or a hand-typed URL, and there is an
    obviously correct answer. It must never raise — this runs on the path that produces the voice,
    and a 500 here is a chain that goes silent mid-reading.
    """
    try:
        step = int(value)
    except (TypeError, ValueError):
        return DEFAULT_SPEED
    return step if step in SPEEDS else DEFAULT_SPEED


def prosody_rate(style: str, speed: int) -> str:
    """The SSML ``rate`` for one style at one speed, e.g. ``-30%``.

    Composed rather than tabulated: the base rate says what kind of speech this is and the speed
    says how fast the reader wants it, and a table of every pair would have to be kept true by hand.
    Clamped because SSML takes a relative percentage and a wild one is refused with a 400 — which
    would be silence in the middle of a reading with nothing on screen to explain it.
    """
    multiplier = BASE_RATES.get(style, BASE_RATES[DEFAULT_STYLE]) * SPEEDS.get(speed, 1.0)
    percent = max(-50, min(100, round((multiplier - 1) * 100)))
    return f"{percent:+d}%"


def voice_for(lang: str, requested: str | None = None) -> str:
    """The selected voice, with a server-configured default and a fixed allowlist."""
    options = {item["id"] for item in VOICE_OPTIONS.get(lang, ())}
    if requested in options:
        return requested
    override = os.environ.get(f"TIMER_VOICE_{lang.upper()}", "").strip()
    return override or DEFAULT_VOICES.get(lang, DEFAULT_VOICES[DEFAULT_LANG])


def voice_options() -> dict[str, list[dict]]:
    """The non-secret voice choices shown by ``/timer/config``."""
    return {
        lang: [
            {"id": item["id"], "label": dict(item["label"])}
            for item in options
        ]
        for lang, options in VOICE_OPTIONS.items()
    }


def is_enabled() -> bool:
    """True when any Speech resource is configured.

    Deliberately not "is the primary answering": a capability that hid itself the moment its
    primary went unhealthy would take the better voice away from users the backup serves perfectly
    well. Without any resource at all the client keeps its own Web Speech voice.
    """
    return speech_pool.is_enabled()


def resources_status() -> list[dict]:
    """Per-resource health for ``/config`` — a silent fallback is how a dead primary goes unnoticed."""
    return speech_pool.status()


def build_ssml(text: str, name: str, lang: str, style: str, speed: int = DEFAULT_SPEED) -> str:
    """Wrap one utterance in SSML.

    ``escape`` is doing real work: an introduction is free text someone typed, so a single ``&``
    would otherwise make the document invalid and Azure would answer 400 for that chunk — silence
    in the middle of a reading, with nothing on screen to explain it.
    """
    return (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        f'xml:lang="{LOCALES[lang]}">'
        f'<voice name="{escape(name)}">'
        f'<prosody rate="{prosody_rate(style, speed)}">{escape(text)}</prosody>'
        "</voice></speak>"
    )


def _synthesise(text: str, name: str, lang: str, style: str, speed: int) -> bytes:
    try:
        audio, _resource = speech_pool.synthesize(
            build_ssml(text, name, lang, style, speed),
            OUTPUT_FORMAT,
            user_agent="prototype-timer",
            timeout=TIMEOUT_SECONDS,
        )
    except speech_pool.NotConfigured as exc:
        raise VoiceError("Speech is not configured on the server.", status=None) from exc
    except speech_pool.SpeechError as exc:
        raise VoiceError(str(exc), status=exc.status) from exc
    return audio


def say(
    text: str,
    lang: str | None = None,
    style: str | None = None,
    speed=None,
    requested_voice: str | None = None,
) -> bytes:
    """MP3 for one spoken line. Cached, because a chain says the same things every time."""
    text = (text or "").strip()
    if not text:
        raise VoiceError("Nothing to say.")
    if len(text) > MAX_CHARS:
        raise VoiceError("That is longer than one spoken line.")
    if not is_enabled():
        raise VoiceError("Speech is not configured on the server.")

    lang = clean_lang(lang)
    style = clean_style(style)
    speed = clean_speed(speed)
    name = voice_for(lang, requested_voice)

    # Speed is part of the key, not a variation of one entry: the same sentence at two paces is two
    # different pieces of audio. Leaving it out would serve whichever pace was asked for first and
    # make the +/- control do nothing at all for every line already in the cache — a bug that would
    # look exactly like the buttons not being wired up.
    cache_key = (name, style, speed, text)
    with _cache_lock:
        hit = _cache.get(cache_key)
    if hit is not None:
        return hit

    try:
        audio = _synthesise(text, name, lang, style, speed)
    except VoiceError as first:
        fallback = FALLBACK_VOICES.get(lang, "")
        if first.status != RETRY_STATUS or not fallback or name == fallback:
            raise
        audio = _synthesise(text, fallback, lang, style, speed)

    if not audio:
        raise VoiceError("Speech returned no audio.")

    with _cache_lock:
        if len(_cache) >= CACHE_MAX_ENTRIES:
            for stale in list(_cache)[: len(_cache) - CACHE_MAX_ENTRIES + 1]:
                _cache.pop(stale, None)
        _cache[cache_key] = audio
    return audio
