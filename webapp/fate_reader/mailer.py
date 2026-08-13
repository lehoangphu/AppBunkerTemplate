"""Transactional email for Fate Reader — share a reading to someone's inbox.

The result screen lets a reader pick which sections of their chart to share (the summary cards, the
readings, and the chart itself as an image) and email them to a friend. That send goes through Azure
Communication Services **email**, which is a *different* ACS resource from the one MeetingApp uses for
chat/calling: email needs a verified sender domain, and only the ``phublogACS2`` resource has one. So
this module reads ``ACS_EMAIL_CONNECTION_STRING`` / ``ACS_EMAIL_SENDER`` — **never**
``COMMUNICATION_SERVICES_CONNECTION_STRING`` — and both must be set for the feature to be available.

Everything degrades the house way: with the two variables unset, :func:`is_configured` is false, the
API reports ``email: false`` and returns a clean 503, and the rest of the app is untouched. The Azure
client is created lazily and cached, so the app still imports and serves when email is unconfigured.
"""

from __future__ import annotations

import os
import threading

from azure.communication.email import EmailClient
from azure.core.exceptions import AzureError

# get_client() raises RuntimeError when nothing is configured — an ordinary state, not a bug — so it
# is caught alongside the Azure and OS errors. A missing dependency must degrade, never 500.
MAIL_ERRORS = (AzureError, OSError, ValueError, RuntimeError)

CONNECTION_ENV = "ACS_EMAIL_CONNECTION_STRING"
SENDER_ENV = "ACS_EMAIL_SENDER"

_lock = threading.Lock()
_client: EmailClient | None = None


class MailError(Exception):
    """A send failed after the message was accepted for delivery by the SDK."""


def is_configured() -> bool:
    """True when both the connection string and a sender address are present."""
    return bool(os.environ.get(CONNECTION_ENV) and os.environ.get(SENDER_ENV))


def _get_client() -> EmailClient:
    global _client
    if _client is not None:
        return _client
    with _lock:
        if _client is not None:
            return _client
        conn = os.environ.get(CONNECTION_ENV)
        if not conn:
            raise RuntimeError("ACS email is not configured")
        _client = EmailClient.from_connection_string(conn)
        return _client


def send(
    to: str,
    subject: str,
    html: str,
    text: str,
    attachments: list[dict] | None = None,
) -> str:
    """Send one email and return the ACS message id.

    ``attachments`` is a list of ``{"name", "contentType", "contentInBase64"}`` dicts (the shape the
    ACS SDK expects). Raises :class:`MailError` if ACS accepts the request but reports a non-success
    status, and lets the SDK's own errors (in :data:`MAIL_ERRORS`) propagate to the caller.
    """
    sender = os.environ.get(SENDER_ENV)
    if not sender:
        raise RuntimeError("ACS email sender is not configured")

    message: dict = {
        "senderAddress": sender,
        "recipients": {"to": [{"address": to}]},
        "content": {"subject": subject, "plainText": text, "html": html},
    }
    if attachments:
        message["attachments"] = attachments

    poller = _get_client().begin_send(message)
    result = poller.result()

    status = _result_field(result, "status")
    if status is not None and str(status).lower() != "succeeded":
        raise MailError(f"email send did not succeed: {status}")
    return str(_result_field(result, "id") or "")


def _result_field(result, name: str):
    """Read a field from the SDK's send result, which may be a dict or an object."""
    if isinstance(result, dict):
        return result.get(name)
    return getattr(result, name, None)
