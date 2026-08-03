"""The tenant directory: remember everyone who signs in, and let everyone find everyone.

This is the app's one real feature, and it holds **only real people** — no fabricated colleagues are
ever seeded, so searching the tenant returns exactly the set of humans who have actually signed in.
Two operations:

* :func:`remember` — called on every page load with the signed-in user (or ``None``). It upserts a
  real person into ``meetingapp_people`` keyed by their Google ``sub``, so the act of signing in is
  what puts you in the directory. Idempotent and best-effort: it must never break the page, so any
  database trouble (including *no database configured*, which surfaces as ``RuntimeError``) is
  swallowed.

* :func:`search` — substring match over name and email across the whole tenant. When the database is
  unavailable there is nothing to fall back to (the directory is genuinely empty without it), so it
  returns no results rather than inventing any.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

import db

from .schema import ensure_schema, people

# get_engine() raises RuntimeError when nothing is configured, which is an ordinary state: the app
# still runs, the directory is simply empty until a database is attached.
DIRECTORY_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

SEARCH_LIMIT = 50


def _now() -> datetime:
    return datetime.now(timezone.utc)


def remember(user: dict | None) -> None:
    """Record the signed-in user in the directory. No-op when signed out or the DB is unavailable."""
    if not user or not user.get("sub"):
        return
    name = (user.get("name") or user.get("email") or "").strip()
    email = (user.get("email") or "").strip()
    given = name.split(" ", 1)[0] if name else ""
    now = _now()
    try:
        ensure_schema()
        engine = db.get_engine()
        with engine.begin() as connection:
            connection.execute(
                pg_insert(people)
                .values(
                    id=f"g-{user['sub']}",
                    google_sub=user["sub"],
                    email=email,
                    name=name or email,
                    given_name=given,
                    picture_url=user.get("picture") or "",
                    is_sample=False,
                    first_seen_at=now,
                    last_seen_at=now,
                )
                .on_conflict_do_update(
                    index_elements=["google_sub"],
                    set_={
                        "email": email,
                        "name": name or email,
                        "given_name": given,
                        "picture_url": user.get("picture") or "",
                        "last_seen_at": now,
                    },
                )
            )
    except DIRECTORY_ERRORS:
        # Best-effort: a missing or unreachable database must never stop the page rendering.
        return


def _row_to_person(row) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "email": row.email,
        "given_name": row.given_name,
        "picture": row.picture_url or "",
        "is_sample": bool(row.is_sample),
    }


def search(query: str) -> list[dict]:
    """Find people whose name or email contains ``query`` (case-insensitive), across the tenant.

    An empty query returns the whole directory (capped), so the People search opens populated rather
    than blank. Returns no results when the database cannot be reached — the directory has no content
    of its own to offer.
    """
    needle = (query or "").strip()
    try:
        ensure_schema()
        engine = db.get_engine()
        with engine.begin() as connection:
            stmt = select(people)
            if needle:
                like = f"%{needle.lower()}%"
                stmt = stmt.where(
                    or_(
                        func.lower(people.c.name).like(like),
                        func.lower(people.c.email).like(like),
                    )
                )
            stmt = stmt.order_by(func.lower(people.c.name)).limit(SEARCH_LIMIT)
            rows = connection.execute(stmt).all()
        return [_row_to_person(row) for row in rows]
    except DIRECTORY_ERRORS:
        return []
