"""Transactional email for Fate Reader — share a reading to someone's inbox.

The result screen lets a reader pick which sections of their chart to share (the summary cards, the
readings, and the chart itself as an image) and email them to a friend. That send goes through Azure
Communication Services **email**, which is a *different* ACS resource from the one MeetingApp uses for
chat/calling: email needs a verified sender domain, so this module reads its own
``ACS_EMAIL_CONNECTION_STRING`` / ``ACS_EMAIL_SENDER`` — **never**
``COMMUNICATION_SERVICES_CONNECTION_STRING``.

**A send falls back to a second resource.** ``ACS_EMAIL_BACKUP_CONNECTION_STRING`` /
``ACS_EMAIL_BACKUP_SENDER`` describe a backup email resource, and :mod:`acs_pool` moves to it when the
primary refuses or fails to deliver, then moves back once the primary answers again.

The connection string and the sender travel together and are configured as a pair, because **a sender
address is verified against one resource's domain**: ACS rejects a ``From`` that belongs to another
resource, so borrowing the primary's sender while sending through the backup would fail every time.
:func:`acs_pool.from_env` enforces that by dropping a resource whose sender is missing, which is why a
half-configured backup is treated as no backup rather than as a broken one.

Failing over is invisible to the reader except for the ``From`` address, which necessarily changes to
the backup's verified sender.

Everything degrades the house way: with nothing configured, :func:`is_configured` is false, the API
reports ``email: false`` and returns a clean 503, and the rest of the app is untouched. Clients are
created lazily and cached per resource, so the app still imports and serves when email is
unconfigured.
"""

from __future__ import annotations

import os
import threading

from azure.communication.email import EmailClient
from azure.core.exceptions import AzureError

import acs_pool

# get_client() raises RuntimeError when nothing is configured — an ordinary state, not a bug — so it
# is caught alongside the Azure and OS errors. A missing dependency must degrade, never 500.
# acs_pool.NotConfigured is a RuntimeError, so "no email resource at all" lands here too.
MAIL_ERRORS = (AzureError, OSError, ValueError, RuntimeError)

CONNECTION_ENV = "ACS_EMAIL_CONNECTION_STRING"
SENDER_ENV = "ACS_EMAIL_SENDER"
BACKUP_CONNECTION_ENV = "ACS_EMAIL_BACKUP_CONNECTION_STRING"
BACKUP_SENDER_ENV = "ACS_EMAIL_BACKUP_SENDER"

_lock = threading.Lock()
_pool: acs_pool.Pool | None = None
_clients: dict[str, EmailClient] = {}


class MailError(AzureError):
    """A send failed after the message was accepted for delivery by the SDK.

    Deliberately an :class:`~azure.core.exceptions.AzureError`: "ACS took the message and then
    reported a status that is not success" is a failure *of that resource*, so it belongs in
    :data:`acs_pool.FAILOVER_ERRORS` and must let the backup have its turn. It only reaches the
    caller when every resource has failed, and :data:`MAIL_ERRORS` still covers it either way.
    """


def pool() -> acs_pool.Pool:
    """The process-wide email pool, built once so failure memory survives between requests."""
    global _pool
    if _pool is not None:
        return _pool
    with _lock:
        if _pool is None:
            _pool = acs_pool.Pool(
                "fate_reader email",
                acs_pool.from_env(
                    CONNECTION_ENV,
                    BACKUP_CONNECTION_ENV,
                    sender_env=SENDER_ENV,
                    backup_sender_env=BACKUP_SENDER_ENV,
                ),
            )
        return _pool


def is_configured() -> bool:
    """True when at least one resource has both a connection string and a sender address."""
    return pool().available()


def resource_status() -> list[dict]:
    """Per-resource health, for diagnostics."""
    return acs_pool.status(pool())


def _client_for(resource: acs_pool.Resource) -> EmailClient:
    """The email client for one resource, cached per resource name."""
    existing = _clients.get(resource.name)
    if existing is not None:
        return existing
    with _lock:
        existing = _clients.get(resource.name)
        if existing is None:
            existing = EmailClient.from_connection_string(
                resource.connection, **acs_pool.client_kwargs()
            )
            _clients[resource.name] = existing
        return existing


def send(
    to: str,
    subject: str,
    html: str,
    text: str,
    attachments: list[dict] | None = None,
) -> str:
    """Send one email and return the ACS message id, falling back to the backup resource.

    ``attachments`` is a list of ``{"name", "contentType", "contentInBase64"}`` dicts (the shape the
    ACS SDK expects). Raises :class:`MailError` if a resource accepts the request but reports a
    non-success status, and lets the SDK's own errors (in :data:`MAIL_ERRORS`) propagate to the
    caller — in both cases only after every configured resource has been tried.
    """
    if not (to or "").strip():
        # Raised before entering the pool: a missing recipient is the caller's error, and no
        # resource would do better with it.
        raise ValueError("recipient required")

    def operation(resource: acs_pool.Resource) -> str:
        message: dict = {
            "senderAddress": resource.sender,
            "recipients": {"to": [{"address": to}]},
            "content": {"subject": subject, "plainText": text, "html": html},
        }
        if attachments:
            message["attachments"] = attachments

        poller = _client_for(resource).begin_send(message)
        result, settled = acs_pool.await_operation(poller)

        status = _result_field(result, "status")
        if settled and status is not None and str(status).lower() != "succeeded":
            raise MailError(f"email send did not succeed: {status}")
        # Unsettled means ACS accepted the message and is still delivering it. Failing over would
        # send the same reading twice, so it counts as accepted.
        return str(_result_field(result, "id") or "")

    message_id, _resource = pool().run(operation)
    return message_id


def _result_field(result, name: str):
    """Read a field from the SDK's send result, which may be a dict or an object."""
    if isinstance(result, dict):
        return result.get(name)
    return getattr(result, name, None)
