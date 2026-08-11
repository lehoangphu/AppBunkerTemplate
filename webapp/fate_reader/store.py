"""Database helpers for Fate Reader's saved charts.

A signed-in user can save a cast chart to their account and later load it back. Everything here is
scoped by the owner's Google ``sub``: a chart is read, listed or deleted only for the user who owns
it, so accounts never see each other's charts.

Everything degrades. :func:`db.get_engine` raises ``RuntimeError`` when nothing is configured, and
connectivity failures surface as ``SQLAlchemyError``/``OSError`` — the tuple :data:`SAVE_ERRORS`
gathers all three so the API layer can turn them into a tidy ``503`` rather than a 500 HTML page.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, insert, select
from sqlalchemy.exc import SQLAlchemyError

import db

from . import schema
from .schema import charts

# The same errors every other app treats as "the database is unavailable". RuntimeError matters
# because db.get_engine() raises it when no connection string is configured, so a narrow except would
# turn a missing database into a 500 for JSON clients.
SAVE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

MAX_NAME_LEN = 120
MAX_CHARTS_PER_USER = 200


def is_configured() -> bool:
    """True when a database is configured, so saving is even possible. No connection is opened."""
    return db.is_configured()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _summary(row) -> dict:
    """A saved chart without its bulky ``data`` — what the list endpoint returns."""
    return {"id": row.id, "name": row.name or "", "createdAt": _iso(row.created_at)}


def normalise_name(raw) -> str:
    """Trim a user-given name to a single sensible line, clamped to :data:`MAX_NAME_LEN`."""
    name = " ".join(str(raw or "").split())
    return name[:MAX_NAME_LEN]


def save_chart(user_sub: str, name: str, payload: dict) -> dict:
    """Store one chart for a user and return its summary ``{id, name, createdAt}``.

    ``payload`` is the ``{birth, chart}`` object the client already holds; it is stored verbatim as
    JSON so a later load re-renders exactly what was cast.
    """
    schema.ensure_schema()
    chart_id = uuid.uuid4().hex
    created = _now()
    with db.get_engine().begin() as conn:
        conn.execute(
            insert(charts).values(
                id=chart_id,
                user_sub=user_sub,
                name=name,
                data=json.dumps(payload, ensure_ascii=False),
                created_at=created,
            )
        )
    return {"id": chart_id, "name": name, "createdAt": _iso(created)}


def list_charts(user_sub: str) -> list[dict]:
    """A user's saved charts, newest first, as summaries (no ``data``)."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(charts)
            .where(charts.c.user_sub == user_sub)
            .order_by(charts.c.created_at.desc())
            .limit(MAX_CHARTS_PER_USER)
        ).all()
    return [_summary(row) for row in rows]


def get_chart(user_sub: str, chart_id: str) -> dict | None:
    """One saved chart in full (``{id, name, createdAt, birth, chart}``) or ``None`` if not the
    user's."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(
            select(charts).where(
                charts.c.id == chart_id, charts.c.user_sub == user_sub
            )
        ).first()
    if row is None:
        return None
    try:
        data = json.loads(row.data) if row.data else {}
    except (ValueError, TypeError):
        data = {}
    return {
        "id": row.id,
        "name": row.name or "",
        "createdAt": _iso(row.created_at),
        "birth": data.get("birth"),
        "chart": data.get("chart"),
    }


def delete_chart(user_sub: str, chart_id: str) -> bool:
    """Delete a user's saved chart. Returns True if a row was removed."""
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        result = conn.execute(
            delete(charts).where(
                charts.c.id == chart_id, charts.c.user_sub == user_sub
            )
        )
    return bool(result.rowcount)
