"""Durable, fenced claims for independently supervised workers.

Only short database transactions take locks. HTTP waits, agent execution and ACS
sends happen outside them. Uncertain execution pauses instead of being retried.
"""

from __future__ import annotations

import hmac
import json
import threading
import time
import uuid
from datetime import datetime, timedelta

from sqlalchemy import insert, select, update

import db
from . import schema, store
from .schema import agents, tasks, worker_claims as claims

PROTOCOL_VERSION = 1
ACTIVE = ("claimed", "executing", "finalizing")
TERMINAL = ("done", "released")
# SQLite development checks do not implement SELECT FOR UPDATE. Production
# correctness also uses row locks, so this process lock is not the DB guarantee.
_transaction_lock = threading.Lock()


class ConflictError(ValueError):
    """The lease, state, or request identity no longer permits this operation."""


def _claim(row) -> dict:
    return {
        "requestId": row.request_id,
        "agentId": row.agent_id,
        "leaseId": row.lease_id,
        "taskId": row.task_id,
        "state": row.state,
        "reason": row.reason,
        "notification": json.loads(row.notification) if row.notification else None,
        "report": row.report,
    }


def _packet(conn, row) -> dict:
    task = conn.execute(select(tasks).where(tasks.c.task_id == row.task_id)).first()
    return {"claim": _claim(row), "task": store._row_to_task(task, include_report=True) if task else None}


def inspect_claim(agent_id: str, request_id: str) -> dict | None:
    schema.ensure_schema()
    pause_expired()
    with db.get_engine().connect() as conn:
        row = conn.execute(
            select(claims).where(claims.c.request_id == request_id, claims.c.agent_id == agent_id)
        ).first()
        return _packet(conn, row) if row else None


def _acquire(agent_id: str, request_id: str, model: str) -> tuple[dict | None, bool]:
    now = store._now()
    with _transaction_lock, db.get_engine().begin() as conn:
        # One assignment at a time for this worker, including concurrent request IDs.
        agent = conn.execute(
            select(agents).where(agents.c.agent_id == agent_id).with_for_update()
        ).first()
        if agent is None or store._normalise_model(agent.model) != store._normalise_model(model):
            raise ConflictError("Worker registration changed.")
        existing = conn.execute(select(claims).where(claims.c.request_id == request_id)).first()
        if existing:
            if existing.agent_id != agent_id:
                raise ConflictError("Request ID belongs to another worker.")
            if store._normalise_model(existing.model) != store._normalise_model(model):
                raise ConflictError("A request cannot change its execution model.")
            if existing.state != "waiting":
                if existing.state == "paused":
                    conn.execute(update(agents).where(agents.c.agent_id == agent_id).values(available=False))
                return _packet(conn, existing), False
        held = conn.execute(
            select(claims.c.request_id).where(
                claims.c.agent_id == agent_id,
                claims.c.state.not_in(TERMINAL),
                claims.c.request_id != request_id,
            )
        ).first()
        if held:
            raise ConflictError("Recover the worker's existing request before requesting another task.")
        legacy_task = conn.execute(
            select(tasks.c.task_id).where(
                tasks.c.agent_id == agent_id, tasks.c.status == store.RUNNING,
                tasks.c.managed_request_id.is_(None),
            ).limit(1)
        ).first()
        if legacy_task:
            raise ConflictError("Finish this identity's legacy task before starting a managed worker.")
        if existing is None:
            conn.execute(insert(claims).values(
                request_id=request_id, agent_id=agent_id, lease_id=uuid.uuid4().hex, model=model,
                state="waiting", created_at=now, updated_at=now,
            ))
        candidate = conn.execute(
            select(tasks.c.task_id)
            .where(tasks.c.status == store.READY, tasks.c.managed_request_id.is_(None),
                   tasks.c.legacy_notification_at.is_(None),
                   store._model_clause(model))
            .order_by(tasks.c.priority.desc(), tasks.c.created_at.asc())
            .limit(1).with_for_update(skip_locked=True)
        ).first()
        if candidate is None:
            return None, False
        task = conn.execute(
            update(tasks).where(
                tasks.c.task_id == candidate.task_id, tasks.c.status == store.READY,
                tasks.c.managed_request_id.is_(None),
            ).values(
                status=store.RUNNING, agent_id=agent_id, claimed_at=now, heartbeat_at=now,
                managed_request_id=request_id, worker_state="claimed", worker_reason=None,
            ).returning(tasks.c.task_id)
        ).first()
        if task is None:
            return None, False
        row = conn.execute(
            update(claims).where(claims.c.request_id == request_id)
            .values(task_id=task.task_id, state="claimed", updated_at=now)
            .returning(*claims.c)
        ).first()
        return _packet(conn, row), True


def wait(agent_id: str, request_id: str, name: str, model: str, seconds: float) -> dict:
    schema.ensure_schema()
    pause_expired()
    with _transaction_lock:
        store.register_agent(agent_id, name, model, True)
    mark = store._dispatch_mark()
    packet, created = _acquire(agent_id, request_id, model)
    if packet:
        return dict(packet, reason="claimed" if created else "recovered")
    with store._waiters_lock:
        if store._waiters >= store.MAX_WAITERS:
            return {"claim": None, "task": None, "reason": "busy"}
        store._waiters += 1
    try:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            mark = store._await_dispatch(
                mark, min(deadline - time.monotonic(), store._WAIT_RECHECK_SECONDS)
            )
            store.touch_agent(agent_id)
            packet, created = _acquire(agent_id, request_id, model)
            if packet:
                return dict(packet, reason="claimed" if created else "recovered")
        return {"claim": None, "task": None, "reason": "timeout"}
    finally:
        with store._waiters_lock:
            store._waiters -= 1


def _owned(conn, agent_id: str, request_id: str, lease_id: str):
    # Task first, then journal: matches the stale-sweep and dashboard lock order.
    binding = conn.execute(
        select(claims.c.task_id).where(
            claims.c.request_id == request_id, claims.c.agent_id == agent_id
        )
    ).first()
    if binding is None:
        raise ConflictError("Unknown worker request.")
    task = conn.execute(
        select(tasks).where(tasks.c.task_id == binding.task_id).with_for_update()
    ).first()
    row = conn.execute(
        select(claims).where(
            claims.c.request_id == request_id, claims.c.agent_id == agent_id
        ).with_for_update()
    ).first()
    if not hmac.compare_digest(row.lease_id, lease_id):
        raise ConflictError("Claim generation changed; stop the old execution.")
    if row.state == "waiting" and row.task_id is None:
        return row, None
    if row.state not in TERMINAL and (
        task is None or task.managed_request_id != request_id or task.agent_id != agent_id
        or task.status != store.RUNNING
    ):
        raise ConflictError("Task is no longer owned by this claim.")
    if row.state in ACTIVE and (
        store._now() - store._as_utc(row.updated_at)
    ).total_seconds() >= store.task_stale_timeout_seconds():
        raise ConflictError("Claim expired; stop execution and reconcile its paused state.")
    return row, task


def _set_state(conn, row, state: str, reason: str | None = None, **extra):
    now = store._now()
    values = {"state": state, "reason": reason, "updated_at": now, **extra}
    changed = conn.execute(
        update(claims).where(claims.c.request_id == row.request_id)
        .values(**values).returning(*claims.c)
    ).first()
    conn.execute(update(tasks).where(
        tasks.c.task_id == row.task_id, tasks.c.managed_request_id == row.request_id,
    ).values(worker_state=state, worker_reason=reason, heartbeat_at=now))
    return changed


def transition(agent_id: str, request_id: str, lease_id: str, action: str,
               reason: str = "", report: str | None = None,
               credits_used: float | None = None, tokens_used: int | None = None) -> dict:
    schema.ensure_schema()
    pause_expired()
    with _transaction_lock, db.get_engine().begin() as conn:
        row, task = _owned(conn, agent_id, request_id, lease_id)
        if action == "resume":
            if row.state != "paused":
                raise ConflictError("Only a paused claim can be explicitly resumed.")
            receipt = json.loads(row.notification) if row.notification else None
            if receipt and receipt.get("status") in ("sending", "unknown"):
                raise ConflictError("Email outcome is uncertain; reconcile it before retrying work.")
            row = _set_state(conn, row, "finalizing" if receipt else "claimed",
                             lease_id=uuid.uuid4().hex)
        elif action == "release":
            if row.state == "released":
                return _packet(conn, row)
            if row.state not in ("paused", "waiting"):
                raise ConflictError("Pause and stop the execution before explicitly requeueing it.")
            row = _set_state(conn, row, "released", "Explicit operator requeue")
            if task is not None:
                conn.execute(update(tasks).where(tasks.c.task_id == task.task_id).values(
                    status=store.READY, agent_id=None, managed_request_id=None,
                    worker_state=None, worker_reason=None, claimed_at=None, heartbeat_at=None,
                ))
        elif action == "complete":
            if row.state == "done":
                if task is None or task.report != report:
                    raise ConflictError("Completion replay does not match the stored report.")
                return _packet(conn, row)
            if row.state != "finalizing":
                raise ConflictError("A task must finalize its owner notification before completion.")
            notification = json.loads(row.notification or "{}")
            if notification.get("status") not in ("accepted", "failed", "unavailable", "no_recipient"):
                raise ConflictError("Notification outcome is uncertain; completion is paused.")
            if row.report != report:
                raise ConflictError("Completion must use the exact notification report.")
            row = _set_state(conn, row, "done", report=None)
            values = {"status": store.DONE, "completed_at": store._now(), "report": report}
            values["model"] = row.model
            if credits_used is not None:
                values["credits_used"] = credits_used
            if tokens_used is not None:
                values["tokens_used"] = tokens_used
            conn.execute(update(tasks).where(tasks.c.task_id == task.task_id).values(**values))
        elif action == "pause":
            if row.state not in (*ACTIVE, "paused"):
                raise ConflictError("This claim cannot be paused.")
            row = _set_state(conn, row, "paused", reason[:1000])
            conn.execute(update(agents).where(agents.c.agent_id == agent_id).values(available=False))
        elif action == "start":
            if row.state not in ("claimed", "executing"):
                raise ConflictError("This claim is not ready for execution.")
            row = _set_state(conn, row, "executing")
        elif action == "heartbeat":
            if row.state not in ACTIVE:
                raise ConflictError("Only an active execution may renew its lease.")
            row = _set_state(conn, row, row.state, row.reason)
            conn.execute(update(agents).where(agents.c.agent_id == agent_id).values(
                last_seen_at=store._now(), available=True,
            ))
        else:
            raise ValueError("Unknown worker action.")
        result = _packet(conn, row)
    if action == "release":
        store._announce_task()
    return result


def begin_notification(agent_id: str, request_id: str, lease_id: str, report: str) -> tuple[dict, bool]:
    """Persist send intent before ACS. A replay never initiates a second send."""
    schema.ensure_schema()
    pause_expired()
    with _transaction_lock, db.get_engine().begin() as conn:
        row, task = _owned(conn, agent_id, request_id, lease_id)
        if row.state not in ("executing", "finalizing"):
            raise ConflictError("Only a running execution can notify its owner.")
        if row.notification:
            if row.report != report:
                raise ConflictError("Notification replay changed the report.")
            return _packet(conn, row), False
        row = _set_state(conn, row, "finalizing", report=report,
                         notification=json.dumps({"status": "sending"}))
        return _packet(conn, row), True


def finish_notification(agent_id: str, request_id: str, lease_id: str, receipt: dict) -> dict:
    with _transaction_lock, db.get_engine().begin() as conn:
        row, _ = _owned(conn, agent_id, request_id, lease_id)
        if row.state != "finalizing":
            raise ConflictError("Notification lost its claim; its outcome requires review.")
        state = "paused" if receipt["status"] == "unknown" else "finalizing"
        row = _set_state(
            conn, row, state,
            "Email outcome is uncertain; do not resend automatically." if state == "paused" else None,
            notification=json.dumps(receipt),
        )
        if state == "paused":
            conn.execute(update(agents).where(agents.c.agent_id == agent_id).values(available=False))
        return _packet(conn, row)


def pause_expired() -> None:
    schema.ensure_schema()
    cutoff = store._now() - timedelta(seconds=store.task_stale_timeout_seconds())
    with _transaction_lock, db.get_engine().begin() as conn:
        conn.execute(update(tasks).where(
            tasks.c.legacy_notification_at < cutoff,
            tasks.c.managed_request_id.is_(None),
        ).values(worker_state="paused",
                 worker_reason="Legacy notification was interrupted; review before using dashboard recovery."))
        stale_tasks = conn.execute(
            select(tasks).where(
                tasks.c.status == store.RUNNING, tasks.c.managed_request_id.is_not(None),
                tasks.c.worker_state.in_(ACTIVE), tasks.c.heartbeat_at < cutoff,
            ).with_for_update(skip_locked=True)
        ).all()
        for task in stale_tasks:
            row = conn.execute(select(claims).where(
                claims.c.request_id == task.managed_request_id
            ).with_for_update()).first()
            if row and row.state in ACTIVE and store._as_utc(row.updated_at) < cutoff:
                _set_state(conn, row, "paused", "Worker lease expired; operator review required.")
                conn.execute(update(agents).where(agents.c.agent_id == row.agent_id).values(available=False))


def is_managed(task_id: str) -> bool:
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        return conn.execute(select(tasks.c.managed_request_id).where(
            tasks.c.task_id == task_id
        )).scalar_one_or_none() is not None


def reserve_legacy_notification(task_id: str) -> datetime:
    """Fence legacy send intent against reclaim/managed assignment, without a network lock."""
    schema.ensure_schema()
    with _transaction_lock, db.get_engine().begin() as conn:
        task = conn.execute(select(tasks).where(
            tasks.c.task_id == task_id
        ).with_for_update()).first()
        if task is None or task.managed_request_id or task.legacy_notification_at:
            raise ConflictError("Task changed ownership or already has an outstanding notification.")
        stamp = store._now()
        conn.execute(update(tasks).where(tasks.c.task_id == task_id).values(
            legacy_notification_at=stamp,
        ))
    return stamp


def finish_legacy_notification(task_id: str, stamp: datetime) -> None:
    with db.get_engine().begin() as conn:
        conn.execute(update(tasks).where(
            tasks.c.task_id == task_id, tasks.c.managed_request_id.is_(None),
            tasks.c.legacy_notification_at == stamp,
        ).values(legacy_notification_at=None, worker_state=None, worker_reason=None))
