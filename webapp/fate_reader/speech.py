"""Azure AI Speech token minting for Fate Reader's voice dictation in the "Đối thoại với AI" panel.

The subscription key stays on the server; the browser only ever receives a short-lived authorization
token, which is what the Speech SDK wants for in-browser recognition. This is the same server-token
pattern MasterBuilder's "Talk to edit" and the Translator use, and it is what makes the chat's voice
input reliable across browsers (the old ``webkitSpeechRecognition`` path is Chrome-only and drops
Vietnamese on many devices).

Following the platform rule, the capability disables itself cleanly: without a key and region
:func:`is_enabled` is false, the client hides the Azure path (falling back to the browser recogniser
where available), and the token route reports it rather than 500-ing.
"""

from __future__ import annotations

import os
import urllib.error
import urllib.request

_KEY_VARS = ("AZURE_SPEECH_KEY", "SPEECH_KEY")
_REGION_VARS = ("AZURE_SPEECH_REGION", "SPEECH_REGION")

_TOKEN_TIMEOUT_SECONDS = 10


class SpeechError(RuntimeError):
    """Raised when the upstream token service cannot be reached."""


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
    """Both halves are required; without them the client hides the Azure voice control."""
    return bool(subscription_key() and region())


def mint_token() -> tuple[str, str]:
    """Exchange the subscription key for a token valid for roughly ten minutes."""
    key = subscription_key()
    current_region = region()
    if not key or not current_region:
        raise SpeechError("Speech is not configured on the server.")

    url = f"https://{current_region}.api.cognitive.microsoft.com/sts/v1.0/issueToken"
    request = urllib.request.Request(
        url,
        data=b"",
        method="POST",
        headers={
            "Ocp-Apim-Subscription-Key": key,
            "Content-Length": "0",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=_TOKEN_TIMEOUT_SECONDS) as response:
            token = response.read().decode("utf-8").strip()
    except urllib.error.HTTPError as exc:
        raise SpeechError(f"Token service returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise SpeechError(f"Could not reach the token service: {exc}") from exc

    if not token:
        raise SpeechError("Token service returned an empty token.")

    return token, current_region
