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

from sqlalchemy import delete, insert, select, update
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
# How many of *other* users' charts to offer in the compare picker (newest first).
MAX_OTHER_CHARTS = 200

# The six aspect keys and the đại vận index range the reader can open. Progress is validated against
# these so a stored blob can never grow unbounded or carry junk — it only ever names real sections.
_ASPECT_KEYS = {
    "tong_quan", "cong_viec", "suc_khoe", "hon_nhan", "ban_be", "gia_dinh",
}
_MAX_PERIOD_INDEX = 20  # đại vận periods are capped near age 80; 20 is a generous ceiling.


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


def _owner_label(row) -> str:
    """A short, human display name for whoever saved a chart, for the compare picker.

    Falls back to an empty string when the owner name is unknown (older rows saved before the
    ``owner_name`` column existed); the API layer localises that into "an anonymous reader".
    """
    return (getattr(row, "owner_name", "") or "").strip()


def _birth_of(row) -> dict | None:
    try:
        data = json.loads(row.data) if row.data else {}
    except (ValueError, TypeError):
        return None
    birth = data.get("birth")
    return birth if isinstance(birth, dict) else None


def _target_summary(row, is_self: bool) -> dict:
    """A summary of a saved chart offered in the compare picker.

    Deliberately narrow: the chart's given name, whose it is, when it was saved, and just enough of
    the birth data (year + gender) to tell two similarly named charts apart. The full chart is never
    listed — it is only ever read server-side, inside a comparison, via
    :func:`get_compare_target`. ``self`` flags the caller's own charts so the picker can group and
    label them separately from other accounts'.
    """
    birth = _birth_of(row) or {}
    year = birth.get("year")
    gender = birth.get("gender")
    return {
        "id": row.id,
        "name": row.name or "",
        "owner": _owner_label(row),
        "createdAt": _iso(row.created_at),
        "birthYear": int(year) if isinstance(year, (int, float)) else None,
        "gender": gender if gender in ("nam", "nữ") else None,
        "self": is_self,
    }


def normalise_name(raw) -> str:
    """Trim a user-given name to a single sensible line, clamped to :data:`MAX_NAME_LEN`."""
    name = " ".join(str(raw or "").split())
    return name[:MAX_NAME_LEN]


def normalise_progress(raw) -> dict:
    """Sanitise a client-supplied viewing-progress blob into a safe, bounded dict.

    Progress records *which* interpretation sections the reader has opened, never their text, so it
    is language-independent and tiny. Anything unexpected is dropped rather than trusted, so the
    stored value can never grow unbounded or carry data the reader could not have produced:

    - ``aspectsLoaded`` / ``daiVanLoaded`` — booleans: did they open the six-aspect summaries / the
      đại vận overview at all.
    - ``aspects`` — the subset of the six known aspect keys whose deep reading they expanded.
    - ``periods`` — the đại vận period indexes (1.._MAX_PERIOD_INDEX) whose detail they expanded.
    - ``lang`` — the language last viewed in ("vi"/"en"), informational only.
    """
    data = raw if isinstance(raw, dict) else {}
    aspects = data.get("aspects")
    periods = data.get("periods")
    aspect_list = sorted(
        {a for a in aspects if a in _ASPECT_KEYS}
    ) if isinstance(aspects, list) else []
    period_list = sorted(
        {
            int(p)
            for p in periods
            if isinstance(p, (int, float)) and 1 <= int(p) <= _MAX_PERIOD_INDEX
        }
    ) if isinstance(periods, list) else []
    lang = data.get("lang")
    return {
        "aspectsLoaded": bool(data.get("aspectsLoaded")),
        "daiVanLoaded": bool(data.get("daiVanLoaded")),
        "aspects": aspect_list,
        "periods": period_list,
        "lang": lang if lang in ("vi", "en") else "vi",
    }


def _progress_of(row) -> dict:
    """Read a saved chart's stored progress blob, tolerant of a NULL/legacy/corrupt value."""
    raw = getattr(row, "progress", None)
    if not raw:
        return normalise_progress({})
    try:
        return normalise_progress(json.loads(raw))
    except (ValueError, TypeError):
        return normalise_progress({})


def save_chart(user_sub: str, name: str, payload: dict, owner_name: str = "") -> dict:
    """Store one chart for a user and return its summary ``{id, name, createdAt}``.

    ``payload`` is the ``{birth, chart}`` object the client already holds; it is stored verbatim as
    JSON so a later load re-renders exactly what was cast. ``owner_name`` is the saver's display
    name, kept so a comparison against this chart can show whose it is.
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
                owner_name=normalise_name(owner_name),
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
        "progress": _progress_of(row),
    }


def save_progress(user_sub: str, chart_id: str, progress: dict) -> bool:
    """Store the reader's viewing progress for one of their saved charts.

    Scoped by owner ``sub`` exactly like every other read/write here, so a user can only update
    progress on a chart they own. ``progress`` is sanitised by :func:`normalise_progress` before it
    is written. Returns True when a row was updated (the chart exists and is the user's), False
    otherwise.
    """
    schema.ensure_schema()
    clean = normalise_progress(progress)
    with db.get_engine().begin() as conn:
        result = conn.execute(
            update(charts)
            .where(charts.c.id == chart_id, charts.c.user_sub == user_sub)
            .values(progress=json.dumps(clean, ensure_ascii=False))
        )
    return bool(result.rowcount)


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


def rename_chart(user_sub: str, chart_id: str, name: str) -> dict | None:
    """Rename one of a user's saved charts and return its updated summary.

    Scoped to the caller's own charts exactly like every other per-user read/write here, so a user
    can only rename a chart they own. Returns the ``{id, name, createdAt}`` summary on success, or
    ``None`` when no such chart belongs to the user (already deleted, or another account's).
    """
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        result = conn.execute(
            update(charts)
            .where(charts.c.id == chart_id, charts.c.user_sub == user_sub)
            .values(name=name)
        )
        if not result.rowcount:
            return None
        row = conn.execute(
            select(charts).where(
                charts.c.id == chart_id, charts.c.user_sub == user_sub
            )
        ).first()
    return _summary(row) if row is not None else None


def list_compare_targets(user_sub: str) -> list[dict]:
    """Charts the user can compare their current cast against, as narrow picker summaries.

    Offers both the caller's **own** saved charts (``self: true``, newest first) and *other*
    accounts' charts (``self: false``, newest first), own charts first. Including the user's own is
    what makes the picker usable for someone who is the only person to have saved anything — the
    common case. Each item is ``{id, name, owner, createdAt, birthYear, gender, self}``; the full
    chart is never listed, only read inside a comparison via :func:`get_compare_target`.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        own_rows = conn.execute(
            select(charts)
            .where(charts.c.user_sub == user_sub)
            .order_by(charts.c.created_at.desc())
            .limit(MAX_CHARTS_PER_USER)
        ).all()
        other_rows = conn.execute(
            select(charts)
            .where(charts.c.user_sub != user_sub)
            .order_by(charts.c.created_at.desc())
            .limit(MAX_OTHER_CHARTS)
        ).all()
    targets = [_target_summary(row, True) for row in own_rows]
    targets += [_target_summary(row, False) for row in other_rows]
    return targets


def get_compare_target(user_sub: str, chart_id: str) -> dict | None:
    """Load a saved chart to compare against — the caller's own or another account's.

    Unlike a plain per-user read this is not scoped to the caller, so a user can compare their
    current chart against one they saved earlier *or* one another account saved. Every stored chart
    is owned by some account, so this exposes nothing a comparison could not already reach. Returns
    ``{id, name, owner, createdAt, birth, chart, self}`` or ``None`` when no such chart exists.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(select(charts).where(charts.c.id == chart_id)).first()
    if row is None:
        return None
    try:
        data = json.loads(row.data) if row.data else {}
    except (ValueError, TypeError):
        data = {}
    return {
        "id": row.id,
        "name": row.name or "",
        "owner": _owner_label(row),
        "createdAt": _iso(row.created_at),
        "birth": data.get("birth"),
        "chart": data.get("chart"),
        "self": row.user_sub == user_sub,
    }
