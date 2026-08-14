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

import base64
import json
import os
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, insert, or_, select, text, update

import db

from . import schema
from .schema import agents, task_pictures, tasks

READY = "ready"
RUNNING = "running"
DONE = "done"

# A data URL is what the browser produces from a file: "data:image/png;base64,AAAA…". We accept
# exactly that shape for an attached picture and split it into its MIME type and raw base64 bytes.
_DATA_URL_RE = re.compile(r"^data:(?P<mime>[\w.+/-]+);base64,(?P<data>[A-Za-z0-9+/=\s]+)$")

# Guard rails so a client cannot wedge the queue with unbounded uploads. These are generous — a
# dozen phone photos — while keeping any single task's storage bounded.
MAX_PICTURES = 12
MAX_PICTURE_BYTES = 8 * 1024 * 1024  # 8 MB decoded, per picture.
HEARTBEAT_TIMEOUT_SECONDS = 120
# How recently an agent must have sent a heartbeat to appear in the directory at all.
# Agents that have been silent longer than this are dropped from the listing entirely,
# so the Task Builder's registered-agents list stays short and current rather than
# accumulating every worker that ever registered.
AGENT_DISPLAY_WINDOW_SECONDS = 30 * 60  # 30 minutes


class PictureError(ValueError):
    """A supplied picture was not a valid, in-limits base64 image data URL."""


def normalise_pictures(raw) -> list[dict]:
    """Validate and normalise the client's ``pictures`` into rows ready to store.

    Accepts a list whose items are either a ``data:<mime>;base64,<data>`` **string**, or an
    **object** ``{"dataUrl"|"data": <data url>, "filename"?: str}``. Returns a list of
    ``{"mimeType", "filename", "data"}`` where ``data`` is the raw base64 payload (no ``data:``
    prefix). Raises :class:`PictureError` (→ ``400``) on anything malformed or over the limits.
    ``None``/empty yields ``[]``.
    """
    if raw is None or raw == []:
        return []
    if not isinstance(raw, list):
        raise PictureError("'pictures' must be a list.")
    if len(raw) > MAX_PICTURES:
        raise PictureError(f"At most {MAX_PICTURES} pictures may be attached to a task.")

    out: list[dict] = []
    for index, item in enumerate(raw):
        filename = None
        if isinstance(item, str):
            data_url = item
        elif isinstance(item, dict):
            data_url = item.get("dataUrl") or item.get("data") or ""
            fn = item.get("filename")
            filename = fn if isinstance(fn, str) and fn.strip() else None
        else:
            raise PictureError("Each picture must be a data URL string or an object.")

        if not isinstance(data_url, str):
            raise PictureError("Each picture must be a base64 data URL.")
        match = _DATA_URL_RE.match(data_url.strip())
        if not match:
            raise PictureError("Each picture must be an image base64 data URL.")

        mime = match.group("mime").lower()
        if not mime.startswith("image/"):
            raise PictureError("Only image pictures are allowed.")

        b64 = re.sub(r"\s+", "", match.group("data"))
        try:
            decoded = base64.b64decode(b64, validate=True)
        except (ValueError, TypeError) as exc:
            raise PictureError("A picture was not valid base64.") from exc
        if not decoded:
            raise PictureError("A picture was empty.")
        if len(decoded) > MAX_PICTURE_BYTES:
            raise PictureError(
                f"Each picture must be under {MAX_PICTURE_BYTES // (1024 * 1024)} MB."
            )

        out.append({"mimeType": mime, "filename": filename, "data": b64})
    return out


# How each table on the dashboard is ordered — always "most recent first" for the relevant moment
# in the task's life: when it was filed, claimed, or completed.
_ORDER = {
    READY: (tasks.c.created_at.desc(),),
    RUNNING: (tasks.c.claimed_at.desc(), tasks.c.created_at.desc()),
    DONE: (tasks.c.completed_at.desc(), tasks.c.created_at.desc()),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    """Treat a naive datetime as UTC so tz-aware and tz-naive rows can be subtracted safely."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _picture_rows_to_list(rows) -> list[dict]:
    """Shape stored picture rows as the JSON objects the API returns.

    Each becomes ``{"mimeType", "filename", "dataUrl"}``, reconstructing the browser-ready
    ``data:<mime>;base64,<data>`` URL from the stored MIME type and base64 bytes.
    """
    pictures = []
    for row in rows:
        mime = row.mime_type or "image/png"
        pictures.append(
            {
                "mimeType": mime,
                "filename": row.filename,
                "dataUrl": f"data:{mime};base64,{row.data}",
            }
        )
    return pictures


def _pictures_for(conn, task_id: str) -> list[dict]:
    rows = conn.execute(
        select(task_pictures)
        .where(task_pictures.c.task_id == task_id)
        .order_by(task_pictures.c.position.asc(), task_pictures.c.id.asc())
    ).all()
    return _picture_rows_to_list(rows)


def _row_to_task(row) -> dict:
    """Shape a table row as the JSON task object the API returns."""
    try:
        payload = json.loads(row.payload) if row.payload else {}
    except (ValueError, TypeError):
        payload = {}
    model = getattr(row, "model", None) or (payload.get("model") if isinstance(payload, dict) else None)
    credits = getattr(row, "credits_used", None)
    status = row.status
    claimed_at = getattr(row, "claimed_at", None)
    completed_at = getattr(row, "completed_at", None)
    # Price the task the same way the Stat tab does: measured spend wins, otherwise the runtime
    # estimate. This makes every task carry a cost the Completed table can show directly, rather
    # than only the aggregate on the Stat tab.
    cost_usd = _task_cost_usd(
        status,
        claimed_at,
        completed_at,
        datetime.now(timezone.utc),
        cost_rate_usd_per_hour(),
        credits,
    )
    return {
        "taskId": row.task_id,
        "title": row.title or "",
        "payload": payload,
        "priority": row.priority,
        "status": status,
        "createdAt": _iso(row.created_at),
        "claimedAt": _iso(claimed_at),
        "completedAt": _iso(completed_at),
        "model": model,
        # Measured Azure AI spend, when the worker reported it. None means "not reported".
        "creditsUsed": float(credits) if credits is not None else None,
        # What this task cost in USD, computed the same way as the Stat tab total. Present on every
        # task; the Completed table renders it per row.
        "costUsd": round(cost_usd, 2),
        # Whether the cost above is real measured spend (True) or the runtime estimate (False), so
        # the UI can mark estimates as approximate.
        "costMeasured": credits is not None,
    }


def _model_clause(model: str | None):
    """Match legacy any-model tasks only when no agent model is supplied.

    A missing model on a task means any registered model may claim it. A missing model on a caller
    is kept compatible with old clients by allowing only those legacy tasks, never model-targeted work.
    """
    if model:
        return or_(tasks.c.model.is_(None), tasks.c.model == model)
    return tasks.c.model.is_(None)


def _agent_available(row, now: datetime | None = None) -> bool:
    now = now or _now()
    last_seen = getattr(row, "last_seen_at", None)
    if not row.available or not last_seen:
        return False
    return (now - _as_utc(last_seen)).total_seconds() <= HEARTBEAT_TIMEOUT_SECONDS


def _agent_dict(row, now: datetime | None = None) -> dict:
    last_seen = getattr(row, "last_seen_at", None)
    available = _agent_available(row, now)
    return {
        "agentId": row.agent_id,
        "name": row.name,
        "model": row.model,
        "available": available,
        "status": "available" if available else "busy",
        "registeredAt": _iso(row.registered_at),
        "lastSeenAt": _iso(last_seen),
    }


def _agent_recent(row, now: datetime | None = None) -> bool:
    """Whether the agent has a heartbeat within the display window (last 30 minutes)."""
    now = now or _now()
    last_seen = getattr(row, "last_seen_at", None)
    if not last_seen:
        return False
    return (now - _as_utc(last_seen)).total_seconds() <= AGENT_DISPLAY_WINDOW_SECONDS


def list_agents() -> dict:
    """Return recently-seen registrations and model choices.

    Only agents whose last heartbeat is within ``AGENT_DISPLAY_WINDOW_SECONDS`` are
    listed, so the directory does not grow stale and unbounded. Within that set,
    heartbeats older than ``HEARTBEAT_TIMEOUT_SECONDS`` are still marked unavailable.
    """
    schema.ensure_schema()
    now = _now()
    with db.get_engine().connect() as conn:
        rows = conn.execute(select(agents).order_by(agents.c.name.asc(), agents.c.agent_id.asc())).all()
    items = [_agent_dict(row, now) for row in rows if _agent_recent(row, now)]
    models = sorted({item["model"] for item in items if item["model"]})
    return {"agents": items, "models": models, "heartbeatTimeoutSeconds": HEARTBEAT_TIMEOUT_SECONDS}


def register_agent(agent_id: str, name: str, model: str, available: bool = True) -> dict:
    """Create or refresh an agent registration without requiring a separate migration."""
    schema.ensure_schema()
    now = _now()
    with db.get_engine().begin() as conn:
        row = conn.execute(select(agents).where(agents.c.agent_id == agent_id)).first()
        if row is None:
            conn.execute(
                insert(agents).values(
                    agent_id=agent_id,
                    name=name,
                    model=model,
                    available=bool(available),
                    registered_at=now,
                    last_seen_at=now,
                )
            )
        else:
            conn.execute(
                update(agents)
                .where(agents.c.agent_id == agent_id)
                .values(name=name, model=model, available=bool(available), last_seen_at=now)
            )
        row = conn.execute(select(agents).where(agents.c.agent_id == agent_id)).first()
    return _agent_dict(row, now)


def heartbeat_agent(agent_id: str, available: bool | None = None, name: str | None = None,
                    model: str | None = None) -> dict | None:
    """Refresh an existing registration. ``available=false`` is an explicit graceful offline state."""
    schema.ensure_schema()
    values = {"last_seen_at": _now()}
    if available is not None:
        values["available"] = bool(available)
    if name is not None:
        values["name"] = name
    if model is not None:
        values["model"] = model
    with db.get_engine().begin() as conn:
        row = conn.execute(select(agents).where(agents.c.agent_id == agent_id)).first()
        if row is None:
            return None
        conn.execute(update(agents).where(agents.c.agent_id == agent_id).values(**values))
        row = conn.execute(select(agents).where(agents.c.agent_id == agent_id)).first()
    return _agent_dict(row)


def agent_model(agent_id: str) -> str | None:
    """Return a registered agent's model so claims can be bound to its registration."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(select(agents.c.model).where(agents.c.agent_id == agent_id)).first()
    return row.model if row else None


def list_tasks(limit: int = 50, status: str = READY, model: str | None = None) -> list[dict]:
    """Tasks in a given state, in the order a puller should try them (priority, then oldest).

    Defaults to the ready queue — the set an agent claims from.
    """
    schema.ensure_schema()
    limit = max(1, min(int(limit), 200))
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(tasks)
            .where(tasks.c.status == status, _model_clause(model) if model is not None else True)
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


def add_task(
    title: str,
    payload: dict | None,
    priority: int = 0,
    pictures: list[dict] | None = None,
) -> dict:
    """Create one task and return it.

    ``pictures`` is an optional list of normalised picture rows
    (``{"mimeType", "filename", "data"}``, see :func:`normalise_pictures`); each is stored in the
    child ``masterbuilder_task_pictures`` table in the order given. The task and all of its pictures
    are written in one transaction, so a task never lands with a partial set of images. The returned
    task echoes its ``pictures`` as browser-ready ``{"mimeType", "filename", "dataUrl"}`` objects.
    """
    schema.ensure_schema()
    task_id = uuid.uuid4().hex
    payload = dict(payload if payload is not None else {})
    model = payload.get("model")
    body = json.dumps(payload, ensure_ascii=False)
    now = _now()
    pictures = pictures or []
    with db.get_engine().begin() as conn:
        conn.execute(
            insert(tasks).values(
                task_id=task_id,
                title=(title or "")[:200],
                payload=body,
                priority=int(priority),
                status="ready",
                created_at=now,
                model=model,
            )
        )
        if pictures:
            conn.execute(
                insert(task_pictures),
                [
                    {
                        "task_id": task_id,
                        "position": index,
                        "mime_type": pic.get("mimeType") or "image/png",
                        "filename": pic.get("filename"),
                        "data": pic["data"],
                        "created_at": now,
                    }
                    for index, pic in enumerate(pictures)
                ],
            )
    return {
        "taskId": task_id,
        "title": (title or "")[:200],
        "payload": payload,
        "priority": int(priority),
        "status": "ready",
        "createdAt": now.isoformat(),
        "pictures": [
            {
                "mimeType": pic.get("mimeType") or "image/png",
                "filename": pic.get("filename"),
                "dataUrl": f"data:{pic.get('mimeType') or 'image/png'};base64,{pic['data']}",
            }
            for pic in pictures
        ],
    }


def get_task(task_id: str) -> dict | None:
    """Inspect a task without claiming it, **including all of its attached pictures**. ``None`` if
    it is gone.

    This is the retrieval method a client uses to fetch a task with both its description (in the
    payload) and every picture attached to it: the returned task carries a ``pictures`` list of
    browser-ready ``{"mimeType", "filename", "dataUrl"}`` objects, in the order they were attached.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(select(tasks).where(tasks.c.task_id == task_id)).first()
        if row is None:
            return None
        task = _row_to_task(row)
        task["pictures"] = _pictures_for(conn, task_id)
    return task


def claim_by_id(task_id: str, model: str | None = None) -> dict | None:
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
            .where(tasks.c.task_id == task_id, tasks.c.status == READY, _model_clause(model))
            .values(status=RUNNING, claimed_at=_now())
            .returning(*tasks.c)
        ).first()
    return _row_to_task(row) if row else None


def claim_next(model: str | None = None) -> dict | None:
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
              AND (model IS NULL OR model = :model)
            ORDER BY priority DESC, created_at ASC
            LIMIT 1
            FOR UPDATE SKIP LOCKED
        )
        RETURNING task_id, title, payload, priority, status, created_at, claimed_at, completed_at, model
        """
    )
    with db.get_engine().begin() as conn:
        row = conn.execute(statement,         {"now": _now(), "model": model}).first()
    return _row_to_task(row) if row else None


def complete_task(task_id: str, credits_used: float | None = None) -> dict | None:
    """Mark a running task done. Atomic UPDATE running->done; ``None`` if it was not running.

    ``credits_used`` is the Azure AI credit spend the worker measured for the task (1 credit =
    1 cent). It is optional: a worker that does not measure simply omits it, and the task keeps a
    NULL, which the Stat tab reads as "fall back to the runtime estimate for this one".
    """
    schema.ensure_schema()
    values = {"status": DONE, "completed_at": _now()}
    if credits_used is not None:
        values["credits_used"] = float(credits_used)
    with db.get_engine().begin() as conn:
        row = conn.execute(
            update(tasks)
            .where(tasks.c.task_id == task_id, tasks.c.status == RUNNING)
            .values(**values)
            .returning(*tasks.c)
        ).first()
    return _row_to_task(row) if row else None


# --- Statistics (powers the Stat tab) ------------------------------------------------------------
#
# The queue is small (one row per task), so the honest, backend-neutral way to compute breakdowns is
# to read every task once and aggregate in Python — no database-specific JSON operators, so it behaves
# identically on any backend, exactly like everything else here. Buckets are keyed in **UTC** (the
# stored timestamps are timezone-aware UTC); the UI labels them as such.

_MAX_DAYS = 60      # cap the day series so the response stays small on a long-lived queue
_MAX_WEEKS = 26     # ~6 months of weeks

# What a task "costs" in USD. Two sources, in order of preference:
#
#   1. **Measured spend.** If the worker reported `credits_used` when it completed the task, that is
#      the real Azure AI spend for the task (1 credit = 1 cent), and it is used verbatim. This is the
#      honest number and always wins when present.
#   2. **Runtime estimate.** Otherwise there is no per-token billing wired into the queue, so the
#      tunable proxy is **agent runtime**: an agent holds a session for as long as a task runs, and
#      that compute is what money is spent on. Cost is `running_hours * rate`, where the rate is a
#      flat USD/hour the operator can override with MASTERBUILDER_COST_USD_PER_HOUR without a code
#      change. A ready task has not run yet, so it costs nothing; a running task accrues cost from
#      when it was claimed up to now; a completed task's cost is fixed at its claimed→completed span.
_DEFAULT_COST_USD_PER_HOUR = 6.0

# 1 Azure AI Credit == 1 cent.
USD_PER_CREDIT = 0.01


def cost_rate_usd_per_hour() -> float:
    """The USD/hour rate used to price a task's runtime. Env-overridable, never negative."""
    raw = os.environ.get("MASTERBUILDER_COST_USD_PER_HOUR", "").strip()
    if raw:
        try:
            value = float(raw)
            if value >= 0:
                return value
        except ValueError:
            pass
    return _DEFAULT_COST_USD_PER_HOUR


def _task_cost_usd(status: str, claimed_at, completed_at, now: datetime, rate: float,
                   credits_used=None) -> float:
    """Price one task.

    Measured spend wins: a reported ``credits_used`` is the real bill, so it is converted straight to
    USD regardless of how long the task ran. Otherwise fall back to runtime — ready → 0;
    running → now − claimed; done → completed − claimed.
    """
    if credits_used is not None:
        try:
            credits = float(credits_used)
        except (TypeError, ValueError):
            credits = 0.0
        return max(0.0, credits) * USD_PER_CREDIT
    if not claimed_at:
        return 0.0
    if status == DONE and completed_at:
        end = completed_at
    elif status == RUNNING:
        end = now
    else:
        return 0.0
    # Postgres stores TIMESTAMPTZ (tz-aware); some backends (e.g. SQLite) return naive datetimes, so
    # coerce both sides to UTC before subtracting rather than raising on a naive/aware mismatch.
    claimed_at = _as_utc(claimed_at)
    end = _as_utc(end)
    seconds = (end - claimed_at).total_seconds()
    if seconds <= 0:
        return 0.0
    return (seconds / 3600.0) * rate


def _app_of(payload: dict, title: str) -> str:
    app = payload.get("app") if isinstance(payload, dict) else None
    return (app or title or "").strip() or "—"


def _user_of(payload: dict) -> str:
    owner = payload.get("owner") if isinstance(payload, dict) else None
    return (owner or "").strip() or "—"


def _day_key(value) -> str | None:
    return value.date().isoformat() if value else None


def _week_key(value) -> str | None:
    if not value:
        return None
    iso = value.isocalendar()
    # isocalendar() is a named tuple on 3.9+, but index access works everywhere.
    return f"{iso[0]}-W{iso[1]:02d}"


def stats() -> dict:
    """Aggregate the whole queue into the breakdowns the Stat tab renders.

    Returns overall totals plus per-app, per-user, per-day and per-week breakdowns. Each time bucket
    reports how many tasks were *created* and how many were *completed* in it, so the same series
    doubles as an activity chart. Everything is derived from a single pass over the tasks, keyed in
    UTC.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(
                tasks.c.title,
                tasks.c.payload,
                tasks.c.status,
                tasks.c.created_at,
                tasks.c.claimed_at,
                tasks.c.completed_at,
                tasks.c.credits_used,
            )
        ).all()

    totals = {READY: 0, RUNNING: 0, DONE: 0}
    by_app: dict[str, dict] = {}
    by_user: dict[str, dict] = {}
    by_day: dict[str, dict] = {}
    by_week: dict[str, dict] = {}
    complete_durations: list[float] = []
    rate = cost_rate_usd_per_hour()
    now = _now()
    total_cost = 0.0
    measured_tasks = 0  # how many tasks priced from real reported spend rather than the estimate

    def _bucket(store_: dict, key: str) -> dict:
        slot = store_.get(key)
        if slot is None:
            slot = {"created": 0, "completed": 0}
            store_[key] = slot
        return slot

    for row in rows:
        try:
            payload = json.loads(row.payload) if row.payload else {}
        except (ValueError, TypeError):
            payload = {}
        status = row.status if row.status in totals else READY
        totals[status] += 1

        cost = _task_cost_usd(
            status, row.claimed_at, row.completed_at, now, rate,
            getattr(row, "credits_used", None),
        )
        total_cost += cost
        if getattr(row, "credits_used", None) is not None:
            measured_tasks += 1

        app = _app_of(payload, row.title or "")
        app_slot = by_app.setdefault(
            app, {"app": app, "total": 0, READY: 0, RUNNING: 0, DONE: 0, "cost": 0.0}
        )
        app_slot["total"] += 1
        app_slot[status] += 1
        app_slot["cost"] += cost

        user = _user_of(payload)
        user_slot = by_user.setdefault(user, {"user": user, "total": 0, DONE: 0, "cost": 0.0})
        user_slot["total"] += 1
        user_slot["cost"] += cost
        if status == DONE:
            user_slot[DONE] += 1

        created_day = _day_key(row.created_at)
        if created_day:
            _bucket(by_day, created_day)["created"] += 1
        created_week = _week_key(row.created_at)
        if created_week:
            _bucket(by_week, created_week)["created"] += 1

        if status == DONE and row.completed_at:
            done_day = _day_key(row.completed_at)
            if done_day:
                _bucket(by_day, done_day)["completed"] += 1
            done_week = _week_key(row.completed_at)
            if done_week:
                _bucket(by_week, done_week)["completed"] += 1
            if row.claimed_at:
                delta = (row.completed_at - row.claimed_at).total_seconds()
                if delta >= 0:
                    complete_durations.append(delta)

    def _series(store_: dict, key_name: str, cap: int) -> list[dict]:
        # Newest buckets are the interesting ones; keep the last `cap`, returned oldest-first so the
        # UI can draw a left-to-right timeline.
        ordered = sorted(store_.keys())
        kept = ordered[-cap:]
        return [
            {key_name: k, "created": store_[k]["created"], "completed": store_[k]["completed"]}
            for k in kept
        ]

    by_app_list = sorted(by_app.values(), key=lambda a: (-a["total"], a["app"].lower()))
    by_user_list = sorted(by_user.values(), key=lambda u: (-u["total"], u["user"].lower()))
    # Round each aggregate to cents so the client renders exact currency, not a long float.
    for slot in by_app_list:
        slot["cost"] = round(slot["cost"], 2)
    for slot in by_user_list:
        slot["cost"] = round(slot["cost"], 2)

    avg_seconds = (sum(complete_durations) / len(complete_durations)) if complete_durations else None

    return {
        "totals": {
            READY: totals[READY],
            RUNNING: totals[RUNNING],
            DONE: totals[DONE],
            "total": totals[READY] + totals[RUNNING] + totals[DONE],
            "apps": len(by_app),
            "users": len(by_user),
            "avgCompleteSeconds": avg_seconds,
            "costUsd": round(total_cost, 2),
            "costRateUsdPerHour": rate,
            # How many tasks were priced from real measured spend. The rest use the runtime
            # estimate, so the UI can say how trustworthy the total is.
            "costMeasuredTasks": measured_tasks,
        },
        "byApp": by_app_list,
        "byUser": by_user_list,
        "byDay": _series(by_day, "date", _MAX_DAYS),
        "byWeek": _series(by_week, "week", _MAX_WEEKS),
    }
