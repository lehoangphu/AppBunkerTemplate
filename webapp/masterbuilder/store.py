"""Database helpers for the MasterBuilder queue.

The one thing that matters here is that **claiming a task is atomic**. A claim is a conditional
delete of the task's row: whoever's ``DELETE`` returns the row owns the task, and everyone else's
returns nothing. Two agents can therefore race on the same task and exactly one wins — the database,
not the application, arbitrates. Both claim paths use ``DELETE … RETURNING`` so there is no
list-then-delete window in which two callers could both believe they own the same row.

Everything degrades: :func:`db.get_engine` raises ``RuntimeError`` when nothing is configured, and
connectivity failures surface as ``SQLAlchemyError``/``OSError``. Callers in ``api.py`` translate
those into a ``503`` rather than a 500, so a missing database never turns into an HTML error page.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, insert, select, text

import db

from . import schema
from .schema import tasks


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _row_to_task(row) -> dict:
    """Shape a table row as the JSON task object the API returns."""
    try:
        payload = json.loads(row.payload) if row.payload else {}
    except (ValueError, TypeError):
        payload = {}
    created = row.created_at
    return {
        "taskId": row.task_id,
        "title": row.title or "",
        "payload": payload,
        "priority": row.priority,
        "status": row.status,
        "createdAt": created.isoformat() if created else None,
    }


def list_tasks(limit: int = 50) -> list[dict]:
    """Claimable tasks, highest priority first then oldest — the order a puller should try them."""
    schema.ensure_schema()
    limit = max(1, min(int(limit), 200))
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(tasks)
            .where(tasks.c.status == "ready")
            .order_by(tasks.c.priority.desc(), tasks.c.created_at.asc())
            .limit(limit)
        ).all()
    return [_row_to_task(row) for row in rows]


def add_task(title: str, payload: dict | None, priority: int = 0) -> dict:
    """Create one task and return it."""
    schema.ensure_schema()
    task_id = uuid.uuid4().hex
    body = json.dumps(payload if payload is not None else {}, ensure_ascii=False)
    now = _now()
    with db.get_engine().begin() as conn:
        conn.execute(
            insert(tasks).values(
                task_id=task_id,
                title=(title or "")[:200],
                payload=body,
                priority=int(priority),
                status="ready",
                created_at=now,
            )
        )
    return {
        "taskId": task_id,
        "title": (title or "")[:200],
        "payload": payload if payload is not None else {},
        "priority": int(priority),
        "status": "ready",
        "createdAt": now.isoformat(),
    }


def get_task(task_id: str) -> dict | None:
    """Inspect a task without claiming it. ``None`` if it is gone."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(select(tasks).where(tasks.c.task_id == task_id)).first()
    return _row_to_task(row) if row else None


def claim_by_id(task_id: str) -> dict | None:
    """Claim a specific task by deleting its row.

    Returns the task if this caller's delete removed it, or ``None`` when the row was already gone —
    which is exactly the "another agent got there first" signal the API turns into a ``404``. The
    ``RETURNING`` makes the check-and-remove a single atomic statement.
    """
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        row = conn.execute(
            delete(tasks).where(tasks.c.task_id == task_id).returning(*tasks.c)
        ).first()
    return _row_to_task(row) if row else None


def claim_next() -> dict | None:
    """Atomically claim the highest-priority ready task, or ``None`` when the queue is empty.

    One statement, no list-then-delete window:

    ``DELETE … WHERE task_id = (SELECT task_id … ORDER BY priority DESC, created_at ASC
    LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING …``

    ``FOR UPDATE SKIP LOCKED`` lets concurrent callers each grab a *different* row instead of
    contending on the same one, so N agents draining the queue never collide and never double-work.
    """
    schema.ensure_schema()
    table = tasks.name
    statement = text(
        f"""
        DELETE FROM {table}
        WHERE task_id = (
            SELECT task_id FROM {table}
            WHERE status = 'ready'
            ORDER BY priority DESC, created_at ASC
            LIMIT 1
            FOR UPDATE SKIP LOCKED
        )
        RETURNING task_id, title, payload, priority, status, created_at
        """
    )
    with db.get_engine().begin() as conn:
        row = conn.execute(statement).first()
    return _row_to_task(row) if row else None
