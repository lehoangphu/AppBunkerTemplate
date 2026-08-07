"""The typed error model.

Every client-visible failure carries a **stable code**, a safe message, a correlation id, whether it
is worth retrying and — where there is one — a remediation the user can actually act on. The point is
that the browser branches on ``code``, never on a humanised string, and that the UI can never show a
success-shaped fallback when a service action failed.

Two rules this encodes, both from the product requirements:

* **The message is safe to display.** Provider errors are normalised into these codes; a raw ACS or
  SQLAlchemy message never reaches the browser. The correlation id is the only thread back to the
  server log, which is where the untruncated detail stays.
* **A missing capability is not a bug.** ``DEPENDENCY_UNAVAILABLE`` is a ``503`` with
  ``retryable: true``, so losing the database or ACS degrades the feature that needed it and nothing
  else — it never becomes a ``500`` HTML page in front of a JSON client.

``raise AppError(...)`` anywhere in the domain; :func:`register_error_handler` turns it into the JSON
body below. Codes are additive — never renumber or repurpose one, because clients match on them.
"""

from __future__ import annotations

import logging
import uuid

from flask import jsonify

log = logging.getLogger(__name__)

# code -> (http status, retryable, default safe message)
#
# Kept as data rather than a class hierarchy so the whole client-visible surface is auditable in one
# glance, and so adding a code cannot accidentally change an existing one's status.
CATALOG: dict[str, tuple[int, bool, str]] = {
    "AUTH_REQUIRED": (401, False, "Sign in to continue."),
    "AUTH_FORBIDDEN": (403, False, "You do not have access to this."),
    "ROLE_FORBIDDEN": (403, False, "Your role does not allow that."),
    "MEETING_NOT_FOUND": (404, False, "That meeting does not exist."),
    "MEETING_CANCELLED": (409, False, "That meeting was cancelled."),
    "MEETING_ENDED": (409, False, "That meeting has ended."),
    "LOBBY_DENIED": (403, False, "You were not admitted to the meeting."),
    "LOBBY_TIMEOUT": (408, True, "Nobody admitted you in time."),
    "VALIDATION_FAILED": (400, False, "That request was not valid."),
    "CONFLICT": (409, True, "Someone else changed this first."),
    "RATE_LIMITED": (429, True, "Too fast — try again in a moment."),
    "ACS_TOKEN_FAILED": (503, True, "Could not get a calling token."),
    "CALL_CONNECT_FAILED": (502, True, "Could not connect the call."),
    "DEPENDENCY_UNAVAILABLE": (503, True, "That service is unavailable right now."),
    "CAPTIONS_UNAVAILABLE": (503, False, "Captions are not available."),
    "RECORDING_UNAVAILABLE": (503, False, "Recording is not available."),
    "AI_UNAVAILABLE": (503, False, "The assistant is not available."),
}


class AppError(Exception):
    """A failure the browser is allowed to see, in the shape it is allowed to see it."""

    def __init__(
        self,
        code: str,
        message: str = "",
        *,
        remediation: str = "",
        detail: str = "",
        status: int | None = None,
    ) -> None:
        known = CATALOG.get(code)
        if known is None:  # an unknown code must not become a 200 or a stack trace
            known = CATALOG["DEPENDENCY_UNAVAILABLE"]
        default_status, retryable, default_message = known
        self.code = code
        self.status = status or default_status
        self.retryable = retryable
        self.message = message or default_message
        self.remediation = remediation
        # Never serialised. Carries the provider's own words to the log and nowhere else.
        self.detail = detail
        self.correlation_id = uuid.uuid4().hex[:12]
        super().__init__(f"{code}: {self.message}")

    def to_dict(self) -> dict:
        body = {
            "error": {
                "code": self.code,
                "message": self.message,
                "retryable": self.retryable,
                "correlationId": self.correlation_id,
            }
        }
        if self.remediation:
            body["error"]["remediation"] = self.remediation
        return body


def response(err: AppError):
    """The ``(json, status)`` pair for an :class:`AppError`, logging the private detail."""
    log.warning(
        "meetingapp %s [%s] %s",
        err.code,
        err.correlation_id,
        err.detail or err.message,
    )
    return jsonify(err.to_dict()), err.status


def register_error_handler(bp) -> None:
    """Let any route in the blueprint ``raise AppError`` and get the typed body for free."""

    @bp.errorhandler(AppError)
    def _handle(err: AppError):  # pragma: no cover - exercised through the routes
        return response(err)
