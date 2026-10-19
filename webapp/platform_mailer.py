"""Transactional email shared by platform apps, sent through pooled ACS resources.

**Why this module exists at all.** MasterBuilder used to have no mail code, deliberately:
``docs/agent.md`` §6 made the owner email the *worker's* step, sent with the machine's ``send-email``
skill. That skill reads a single ``ACS_EMAIL_CONNECTION_STRING``, so it has exactly one Azure
Communication Services resource and no idea that a second one exists. When that resource is
unhealthy the notification does not happen — and because the send is the last thing a worker does,
nothing on the platform notices.

A fallback cannot be automatic while the send lives outside the app. So the send moves in here, on
top of :mod:`acs_pool`, and gains the property the task asked for:

> **prefer the primary resource, and fall back to the backup only when the primary is not working.**

That is exactly :meth:`acs_pool.Pool.run`'s contract, and the two halves are worth stating because
they are easy to get backwards:

- **Preference is order, not stickiness.** The pool tries resources in declared order — primary
  first — every single time. There is no "current resource" to get stuck on, so a send never keeps
  using the backup once the primary is healthy again.
- **Failure is remembered for :data:`acs_pool.COOLDOWN_SECONDS` (60 s), not rediscovered.** A dead
  primary is skipped for a minute rather than costing every send its timeout first, which matters
  here more than most places: the App Service runs *one worker with 32 threads for the whole site*,
  so a resource that hangs would park threads every app shares. The cooldown expiring is the whole
  fail-back mechanism — there is no health check to run and nothing to reset by hand.

**The connection string and the sender are one unit.** ACS verifies a ``From`` address against one
resource's own domain, so the backup needs its own verified sender; borrowing the primary's would be
rejected every time. :func:`acs_pool.from_env` enforces that by dropping a resource whose sender is
missing, so a half-configured backup counts as *no* backup rather than a broken one.

**Accepted is not delivered.** :func:`send` returns the ACS message id and the resource that took
the message; that is ACS accepting it for delivery and nothing more. ``docs/agent.md`` §6.1 explains
why that distinction is load-bearing here — this app has already had an owner and a worker holding
contradictory accounts of an email with no evidence between them — so the API reports
``status: "accepted"`` and hands the message id back to be written into the task's report verbatim.

Everything degrades the house way: with nothing configured :func:`is_configured` is false, the API
reports ``email: false`` and answers ``503``, and the rest of the app is untouched. The pool is built
once per process because the failure memory *is* the feature, and a pool rebuilt per request forgets
which resource is down.
"""

from __future__ import annotations

import html
import threading

from azure.communication.email import EmailClient
from azure.core.exceptions import AzureError

import acs_pool

# What a caller must be ready for. ``acs_pool.NotConfigured`` is a RuntimeError, so "no email
# resource at all" lands here too — an ordinary state, never a 500.
MAIL_ERRORS = (AzureError, OSError, ValueError, RuntimeError)

CONNECTION_ENV = "ACS_EMAIL_CONNECTION_STRING"
SENDER_ENV = "ACS_EMAIL_SENDER"
BACKUP_CONNECTION_ENV = "ACS_EMAIL_BACKUP_CONNECTION_STRING"
BACKUP_SENDER_ENV = "ACS_EMAIL_BACKUP_SENDER"

# A report is bounded in the database at store.REPORT_MAX_CHARS (200k). An email body is bounded
# lower: ACS caps a message and no owner reads 200k of prose in an inbox. The full text always
# survives on the dashboard, which is the copy §6.1 calls authoritative, so truncating here loses
# nothing — but it is announced in the body rather than done silently.
BODY_MAX_CHARS = 60_000

_lock = threading.Lock()
_pool: acs_pool.Pool | None = None
_clients: dict[str, EmailClient] = {}

__all__ = [
    "BACKUP_CONNECTION_ENV",
    "BACKUP_SENDER_ENV",
    "BODY_MAX_CHARS",
    "CONNECTION_ENV",
    "MAIL_ERRORS",
    "SENDER_ENV",
    "MailError",
    "has_backup",
    "healthy_name",
    "is_configured",
    "pool",
    "resource_status",
    "send",
]


class MailError(AzureError):
    """A resource accepted the request and then reported a non-success status.

    Deliberately an :class:`~azure.core.exceptions.AzureError`, so it sits inside
    :data:`acs_pool.FAILOVER_ERRORS`: "this resource took the message and said it did not succeed"
    is a failure *of that resource*, and the backup deserves its turn. It only reaches the caller
    once every configured resource has been tried.
    """


def pool() -> acs_pool.Pool:
    """The process-wide email pool, built once so failure memory survives between requests."""
    global _pool
    if _pool is not None:
        return _pool
    with _lock:
        if _pool is None:
            _pool = acs_pool.Pool(
                "platform email",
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


def has_backup() -> bool:
    """True when a send can actually fall back — a *usable* second resource, not just a configured one.

    Counting connection strings was the wrong question. A backup whose subscription has been disabled
    is still configured, still listed, and still completely unable to take a message; answering "yes,
    there is a backup" in that state is worse than answering no, because it is the reassurance
    someone accepts instead of going and fixing it. A resource the pool has *learned* is broken
    therefore does not count while it is out.
    """
    return len(pool().usable()) > 1


def resource_status() -> list[dict]:
    """Per-resource health for diagnostics: name, role, endpoint, healthy, cooldownSeconds.

    Makes no network call — it reports what the pool has *learned* from real sends. A silent
    fallback is how a primary that died weeks ago goes unnoticed, so this is surfaced on ``/config``
    and on the dashboard's board poll rather than living only in the log.
    """
    return acs_pool.status(pool())


def healthy_name() -> str | None:
    """The first resource known to be working — the primary unless it is cooling down.

    ``None`` means every configured resource has failed recently. A send is still *attempted* in
    that state (``acs_pool`` appends cooling resources rather than dropping them, because "all of
    them failed" and "there is nothing to try" are different things), but nothing is known to work,
    and a banner that named a resource here would be pointing at one that is down.

    Cheap and network-free, so a caller can report which resource is serving without sending a mail
    to find out.
    """
    for resource in acs_pool.status(pool()):
        if resource["healthy"]:
            return resource["name"]
    return None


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


def send(to: str, subject: str, text: str) -> tuple[str, acs_pool.Resource]:
    """Send one plain-text email, preferring the primary resource, and return ``(id, resource)``.

    ``id`` is the ACS message id — the only handle that can later be traced in the Log Analytics
    ``ACSEmailStatusUpdateOperational`` table, where it appears as ``CorrelationId``. ``resource``
    is which ACS resource actually took the message, so a caller can say *which* one served it
    instead of assuming the primary did.

    Raises :class:`acs_pool.NotConfigured` when nothing is configured, and re-raises the last
    failure once every resource has been tried.
    """
    recipient = (to or "").strip()
    if not recipient:
        # Raised before entering the pool: a missing recipient is the caller's error, and no
        # resource would do any better with it. Entering the pool would turn one honest rejection
        # into two round trips, the same rejection, and both resources marked as failed.
        raise ValueError("recipient required")

    body = text or ""
    if len(body) > BODY_MAX_CHARS:
        body = body[:BODY_MAX_CHARS] + "\n\n[truncated — the full report is on the dashboard]"

    def operation(resource: acs_pool.Resource) -> str:
        message = {
            "senderAddress": resource.sender,
            "recipients": {"to": [{"address": recipient}]},
            "content": {
                "subject": subject or "(no subject)",
                "plainText": body,
                # The report is written by an agent, so it is never treated as markup — the same
                # rule the dashboard follows when it renders a report with textContent. Escaped and
                # wrapped in <pre> it reads correctly in an HTML mail client without giving an agent
                # an injection path into the owner's inbox.
                "html": (
                    '<pre style="white-space:pre-wrap;font-family:ui-monospace,SFMono-Regular,'
                    'Menlo,Consolas,monospace;font-size:13px;line-height:1.5">'
                    f"{html.escape(body)}</pre>"
                ),
            },
        }
        poller = _client_for(resource).begin_send(message)
        result, settled = acs_pool.await_operation(poller)

        status = _result_field(result, "status")
        if settled and status is not None and str(status).lower() != "succeeded":
            raise MailError(f"email send did not succeed: {status}")
        # An unsettled result is ACS still delivering a message it has already accepted. Failing over
        # here would post the same report from the backup resource and put two copies in the owner's
        # inbox, so it is reported as accepted — which is all this function ever claimed to mean.
        return str(_result_field(result, "id") or "")

    return pool().run(operation)


def _result_field(result, name: str):
    """Read a field from the SDK's send result, which may be a dict or an object."""
    if isinstance(result, dict):
        return result.get(name)
    return getattr(result, name, None)
