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

from sqlalchemy import func, insert, select, text, update

import db

from . import schema
from .schema import tasks

READY = "ready"
RUNNING = "running"
DONE = "done"

# How each table on the dashboard is ordered — always "most recent first" for the relevant moment
# in the task's life: when it was filed, claimed, or completed.
_ORDER = {
    READY: (tasks.c.created_at.desc(),),
    RUNNING: (tasks.c.claimed_at.desc(), tasks.c.created_at.desc()),
    DONE: (tasks.c.completed_at.desc(), tasks.c.created_at.desc()),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _row_to_task(row) -> dict:
    """Shape a table row as the JSON task object the API returns."""
    try:
        payload = json.loads(row.payload) if row.payload else {}
    except (ValueError, TypeError):
        payload = {}
    return {
        "taskId": row.task_id,
        "title": row.title or "",
        "payload": payload,
        "priority": row.priority,
        "status": row.status,
        "createdAt": _iso(row.created_at),
        "claimedAt": _iso(getattr(row, "claimed_at", None)),
        "completedAt": _iso(getattr(row, "completed_at", None)),
    }


def list_tasks(limit: int = 50, status: str = READY) -> list[dict]:
    """Tasks in a given state, in the order a puller should try them (priority, then oldest).

    Defaults to the ready queue — the set an agent claims from.
    """
    schema.ensure_schema()
    limit = max(1, min(int(limit), 200))
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(tasks)
            .where(tasks.c.status == status)
            .order_by(tasks.c.priority.desc(), tasks.c.created_at.asc())
            .limit(limit)
        ).all()
    return [_row_to_task(row) for row in rows]


def counts() -> dict:
    """How many tasks sit in each lifecycle state — powers the tab badge and the table headers."""
    schema.ensure_schema()
    out = {READY: 0, RUNNING: 0, DONE: 0}
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(tasks.c.status, func.count()).group_by(tasks.c.status)
        ).all()
    for status, n in rows:
        out[status] = int(n)
    return out


def page_tasks(status: str, page: int = 1, per_page: int = 5) -> dict:
    """One page of tasks in a state, newest-first, with enough metadata to render a pager.

    Returns ``{items, total, page, pages, perPage}``. ``page`` is 1-based and clamped into range.
    """
    schema.ensure_schema()
    per_page = max(1, min(int(per_page), 50))
    order = _ORDER.get(status, (tasks.c.created_at.desc(),))
    with db.get_engine().connect() as conn:
        total = int(
            conn.execute(
                select(func.count()).select_from(tasks).where(tasks.c.status == status)
            ).scalar_one()
        )
        pages = max(1, (total + per_page - 1) // per_page)
        page = max(1, min(int(page), pages))
        rows = conn.execute(
            select(tasks)
            .where(tasks.c.status == status)
            .order_by(*order)
            .limit(per_page)
            .offset((page - 1) * per_page)
        ).all()
    return {
        "items": [_row_to_task(row) for row in rows],
        "total": total,
        "page": page,
        "pages": pages,
        "perPage": per_page,
    }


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
    """Claim a specific task by moving it from ready to running.

    An atomic conditional UPDATE: only a row that is still ``ready`` transitions, and the
    ``RETURNING`` reports whether this caller's update was the one that moved it. ``None`` means the
    row was already claimed or gone — exactly the "another agent got there first" signal the API
    turns into a ``404``. The task is *not* deleted; it lives on as ``running`` so the dashboard can
    show it, while the guarantee that only one caller ever claims it is unchanged.
    """
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        row = conn.execute(
            update(tasks)
            .where(tasks.c.task_id == task_id, tasks.c.status == READY)
            .values(status=RUNNING, claimed_at=_now())
            .returning(*tasks.c)
        ).first()
    return _row_to_task(row) if row else None


def claim_next() -> dict | None:
    """Atomically claim the highest-priority ready task, or ``None`` when the queue is empty.

    One statement, no list-then-claim window: it selects the next ready row with
    ``FOR UPDATE SKIP LOCKED`` and flips it to ``running`` in place. ``SKIP LOCKED`` lets concurrent
    callers each grab a *different* row instead of contending on the same one, so N agents draining
    the queue never collide and never double-work.
    """
    schema.ensure_schema()
    table = tasks.name
    statement = text(
        f"""
        UPDATE {table} SET status = 'running', claimed_at = :now
        WHERE task_id = (
            SELECT task_id FROM {table}
            WHERE status = 'ready'
            ORDER BY priority DESC, created_at ASC
            LIMIT 1
            FOR UPDATE SKIP LOCKED
        )
        RETURNING task_id, title, payload, priority, status, created_at, claimed_at, completed_at
        """
    )
    with db.get_engine().begin() as conn:
        row = conn.execute(statement, {"now": _now()}).first()
    return _row_to_task(row) if row else None


def complete_task(task_id: str) -> dict | None:
    """Mark a running task done. Atomic UPDATE running->done; ``None`` if it was not running."""
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        row = conn.execute(
            update(tasks)
            .where(tasks.c.task_id == task_id, tasks.c.status == RUNNING)
            .values(status=DONE, completed_at=_now())
            .returning(*tasks.c)
        ).first()
    return _row_to_task(row) if row else None
