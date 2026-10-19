"""HTTP protocol for a persistent worker, independent of any agent host."""

from __future__ import annotations

import hmac
import logging
import math
import re

from flask import jsonify, request

from . import agentdoc, mailer, store, worker_store
from .api import RUNTIME_ERRORS, _error, api_token

_ID = re.compile(r"^[A-Za-z0-9._-]+$")
_log = logging.getLogger(__name__)


def _identifier(value, name: str, limit: int) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= limit or not _ID.fullmatch(value):
        raise ValueError(f"'{name}' must contain 1-{limit} letters, numbers, '.', '_' or '-'.")
    return value


def _report(data: dict) -> str:
    report = data.get("report")
    if not isinstance(report, str) or not report.strip() or len(report) > store.REPORT_MAX_CHARS:
        raise ValueError(f"'report' must be nonempty and at most {store.REPORT_MAX_CHARS} characters.")
    return report


def register_worker_api(bp) -> None:
    @bp.before_request
    def worker_auth():
        if not request.path.startswith("/masterbuilder/api/workers/"):
            return None
        token = api_token()
        if token and not hmac.compare_digest(
            request.headers.get("Authorization", "").encode("utf-8"),
            f"Bearer {token}".encode("utf-8"),
        ):
            return _error("unauthorized", "A valid bearer token is required.", 401)
        return None

    @bp.route("/api/workers/<agent_id>/wait", methods=["POST"])
    def worker_wait(agent_id):
        try:
            _identifier(agent_id, "agentId", 128)
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                raise ValueError("A JSON object is required.")
            request_id = _identifier(data.get("requestId"), "requestId", 64)
            for field in ("name", "model"):
                if not isinstance(data.get(field), str) or not 1 <= len(data[field].strip()) <= 200:
                    raise ValueError(f"'{field}' must be a nonempty string of at most 200 characters.")
            seconds = data.get("waitSeconds", store.WAIT_DEFAULT_SECONDS)
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds):
                raise ValueError("'waitSeconds' must be finite.")
            result = worker_store.wait(
                agent_id, request_id, data["name"].strip(), data["model"].strip(),
                max(0, min(seconds, store.WAIT_MAX_SECONDS)),
            )
        except worker_store.ConflictError as exc:
            return _error("claim_conflict", str(exc), 409)
        except (ValueError, OverflowError) as exc:
            return _error("invalid_request", str(exc), 400)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The managed worker queue is unavailable.", 503)
        return jsonify(
            **result, taskId=result["task"]["taskId"] if result["task"] else None,
            agentDocVersion=agentdoc.version(), workerProtocolVersion=worker_store.PROTOCOL_VERSION,
        )

    @bp.route("/api/workers/<agent_id>/claims/<request_id>", methods=["GET"])
    def worker_claim(agent_id, request_id):
        try:
            _identifier(agent_id, "agentId", 128)
            _identifier(request_id, "requestId", 64)
            result = worker_store.inspect_claim(agent_id, request_id)
        except (ValueError, OverflowError) as exc:
            return _error("invalid_request", str(exc), 400)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The managed worker queue is unavailable.", 503)
        if result is None:
            return _error("not_found", "No such worker request.", 404)
        return jsonify(result)

    @bp.route("/api/workers/<agent_id>/claims/<request_id>/<action>", methods=["POST"])
    def worker_action(agent_id, request_id, action):
        if action not in ("start", "heartbeat", "pause", "resume", "release", "notify", "complete"):
            return _error("not_found", "No such worker action.", 404)
        try:
            _identifier(agent_id, "agentId", 128)
            _identifier(request_id, "requestId", 64)
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                raise ValueError("A JSON object is required.")
            lease = _identifier(data.get("leaseId"), "leaseId", 64)
            reason = data.get("reason", "")
            if not isinstance(reason, str) or len(reason) > 1000:
                raise ValueError("'reason' must be a string of at most 1000 characters.")
            if action == "pause" and not reason.strip():
                raise ValueError("A pause reason is required.")
            report = _report(data) if action in ("notify", "complete") else None
            credits = data.get("creditsUsed")
            tokens = data.get("tokensUsed")
            if credits is not None and (
                isinstance(credits, bool) or not isinstance(credits, (float, int))
                or not math.isfinite(credits) or credits < 0
            ):
                raise ValueError("'creditsUsed' must be a finite nonnegative number.")
            if tokens is not None and (
                isinstance(tokens, bool) or not isinstance(tokens, int) or tokens < 0
                or tokens > 2_147_483_647
            ):
                raise ValueError("'tokensUsed' must be a nonnegative 32-bit integer.")
            if action == "notify":
                result = _notify(agent_id, request_id, lease, report)
            else:
                result = worker_store.transition(
                    agent_id, request_id, lease, action, reason, report, credits, tokens,
                )
        except worker_store.ConflictError as exc:
            return _error("claim_conflict", str(exc), 409)
        except (ValueError, OverflowError) as exc:
            return _error("invalid_request", str(exc), 400)
        except RUNTIME_ERRORS:
            return _error("unavailable", "The managed worker queue is unavailable.", 503)
        return jsonify(result)


def _notify(agent_id: str, request_id: str, lease: str, report: str) -> dict:
    packet, send = worker_store.begin_notification(agent_id, request_id, lease, report)
    if not send:
        receipt = packet["claim"]["notification"]
        if receipt["status"] == "sending":
            # The original HTTP handler may still be in ACS, or have died after
            # acceptance. Neither case authorizes a second email.
            return dict(packet, notification={"status": "unknown"})
        return dict(packet, notification=receipt)
    task = packet["task"]
    raw_owner = task["payload"].get("owner")
    owner = raw_owner.strip() if isinstance(raw_owner, str) else ""
    if not owner:
        receipt = {"status": "no_recipient"}
    elif not mailer.is_configured():
        receipt = {"status": "unavailable"}
    else:
        try:
            message_id, resource = mailer.send(owner, task["title"], report)
            receipt = {
                "status": "accepted", "messageId": message_id, "to": owner,
                "resource": resource.name, "role": resource.role,
                "failedOver": resource.role != "primary",
            }
        except mailer.MAIL_ERRORS as exc:
            # Transport exceptions can occur after acceptance. Do not invite an
            # automatic retry by labelling that uncertainty as a known failure.
            receipt = {"status": "unknown", "to": owner}
            _log.warning("Managed notification outcome unknown for task %s (%s)",
                         task["taskId"], type(exc).__name__)
    result = worker_store.finish_notification(agent_id, request_id, lease, receipt)
    return dict(result, notification=receipt)
