"""Azure AI Speech token minting for Fate Reader's voice dictation in the "Đối thoại với AI" panel.

The subscription key stays on the server; the browser only ever receives a short-lived authorization
token, which is what the Speech SDK wants for in-browser recognition. This is the same server-token
pattern MasterBuilder's "Talk to edit" and the Translator use, and it is what makes the chat's voice
input reliable across browsers (the old ``webkitSpeechRecognition`` path is Chrome-only and drops
Vietnamese on many devices).

The resource behind that token comes from :mod:`speech_pool`, which holds a primary and a backup and
moves between them on its own — this module used to read ``AZURE_SPEECH_KEY`` directly, so a dead
resource took dictation away with nothing to fall back to.

Following the platform rule, the capability still disables itself cleanly: with *no* resource
configured :func:`is_enabled` is false, the client hides the Azure path (falling back to the browser
recogniser where available), and the token route reports it rather than 500-ing.
"""

from __future__ import annotations

import speech_pool
from speech_pool import SpeechError  # noqa: F401 — re-exported; callers catch ``speech.SpeechError``


def subscription_key() -> str | None:
    return speech_pool.subscription_key()


def region() -> str | None:
    return speech_pool.region()


def is_enabled() -> bool:
    """True when any Speech resource is configured; without one the client hides the voice control."""
    return speech_pool.is_enabled()


def resources_status() -> list[dict]:
    """Per-resource health for ``/config`` — a silent fallback is how a dead primary goes unnoticed."""
    return speech_pool.status()


def mint_token() -> tuple[str, str]:
    """Exchange the subscription key for a token valid for roughly ten minutes.

    Returns ``(token, region)`` for the resource that served it. A token is only valid in its own
    region, so those two travel together all the way to the browser.
    """
    return speech_pool.mint_token()
