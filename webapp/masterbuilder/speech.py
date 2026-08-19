"""Azure AI Speech configuration and token minting for the Task builder's "Talk to edit".

The subscription key stays on the server. The browser only ever receives a short-lived
authorization token, which is what the Speech SDK actually wants for in-browser recognition.

The resource behind that token comes from :mod:`speech_pool`, which holds a primary and a backup
and moves between them on its own. This module used to read ``AZURE_SPEECH_KEY`` directly, along
with three near-identical copies of itself in other apps — so one dead resource silently took the
voice out of every app at once, and each reported it as its own local failure. Everything below is
now a thin, deliberately boring wrapper: the failover policy lives in one place, and
``mint_token()`` returns the region of whichever resource actually answered so the page is
failover-safe with no change of its own.
"""

from __future__ import annotations

import speech_pool
from speech_pool import SpeechError  # noqa: F401 — re-exported; callers catch ``speech.SpeechError``


def subscription_key() -> str | None:
    return speech_pool.subscription_key()


def region() -> str | None:
    return speech_pool.region()


def is_enabled() -> bool:
    """True when any Speech resource is configured; without one the client hides the control."""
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
