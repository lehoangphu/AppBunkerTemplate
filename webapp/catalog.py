"""The home page's app catalog and usage tracking.

The canonical list of apps lives in ``registry.py`` (adding an app is a code change). This module
augments that list with two durable signals, stored in the shared database:

* **first_seen_at** — when an app first appeared in a deployment, which drives the "Latest" sort.
* **opens** — one row per app-page view, whose count drives the "Most used" sort.

These are *platform* tables owned by the home launcher, so they are prefixed ``home_`` — the same
discipline every app follows, keeping ownership obvious from the table name.

Everything here degrades gracefully: the database is optional at import time and on every call. If
it is unreachable the home page still renders from the static registry, just without live counts —
losing the catalog must never take the site down.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    MetaData,
    String,
    Table,
    Text,
    func,
    inspect,
    insert,
    select,
)
from sqlalchemy.exc import SQLAlchemyError

import db
from registry import SubApp

TABLE_PREFIX = "home_"

# db.get_engine() raises RuntimeError when nothing is configured; connectivity failures surface as
# SQLAlchemyError/OSError. Treat all three as "the catalog is simply unavailable right now".
CATALOG_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

metadata = MetaData()

apps = Table(
    f"{TABLE_PREFIX}apps",
    metadata,
    Column("slug", String(64), primary_key=True),
    Column("name", String(80), nullable=False),
    Column("description", Text, nullable=False, default=""),
    Column("url", String(128), nullable=False),
    Column("tag", String(40), nullable=False, default=""),
    Column("first_seen_at", DateTime(timezone=True), nullable=False, index=True),
)

opens = Table(
    f"{TABLE_PREFIX}app_opens",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("slug", String(64), nullable=False, index=True),
    Column("opened_at", DateTime(timezone=True), nullable=False, index=True),
)

_lock = threading.Lock()
_ready = False


@dataclass(frozen=True)
class CatalogEntry:
    """A registry app enriched with its catalog signals for the home page."""

    slug: str
    name: str
    description: str
    url: str
    tag: str
    opens: int
    first_seen_at: datetime | None


def slug_for(url: str) -> str:
    """The stable identifier for an app, derived from its URL path (``/translator`` -> ``translator``)."""
    return url.strip("/").split("/")[0]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def ensure_schema() -> None:
    """Create the catalog tables on first use.

    Deliberately lazy so the app still starts and serves when the database is unreachable. Tolerates
    a concurrent creator: several workers can race here on the first request.
    """
    global _ready
    if _ready:
        return

    with _lock:
        if _ready:
            return
        engine = db.get_engine()
        try:
            metadata.create_all(engine, checkfirst=True)
        except SQLAlchemyError:
            if not _tables_exist(engine):
                raise
        _ready = True


def sync_registry(sub_apps: list[SubApp]) -> None:
    """Insert any newly registered apps into the catalog, stamping first_seen_at.

    Existing rows are left untouched so their original first_seen_at (and therefore "Latest"
    ordering) is stable. Name/description/url/tag are refreshed to keep the catalog in step with the
    registry, which stays the source of truth for that metadata.
    """
    ensure_schema()
    now = _now()
    with db.get_engine().begin() as conn:
        existing = {row.slug for row in conn.execute(select(apps.c.slug))}
        for item in sub_apps:
            slug = slug_for(item.url)
            if slug in existing:
                conn.execute(
                    apps.update()
                    .where(apps.c.slug == slug)
                    .values(
                        name=item.name,
                        description=item.description,
                        url=item.url,
                        tag=item.tag,
                    )
                )
            else:
                conn.execute(
                    insert(apps).values(
                        slug=slug,
                        name=item.name,
                        description=item.description,
                        url=item.url,
                        tag=item.tag,
                        first_seen_at=now,
                    )
                )


def _fallback(sub_apps: list[SubApp]) -> list[CatalogEntry]:
    """The catalog we can build without a database: registry order, no counts, no dates."""
    return [
        CatalogEntry(
            slug=slug_for(item.url),
            name=item.name,
            description=item.description,
            url=item.url,
            tag=item.tag,
            opens=0,
            first_seen_at=None,
        )
        for item in sub_apps
    ]


def list_apps(sub_apps: list[SubApp]) -> list[CatalogEntry]:
    """The registry apps enriched with first_seen_at and open counts.

    Returns newest-first. Falls back to the plain registry (in its declared order) whenever the
    database is unavailable, so the home page always renders.
    """
    try:
        sync_registry(sub_apps)
        counts: dict[str, int] = {}
        rows: dict[str, tuple[datetime, ...]] = {}
        with db.get_engine().connect() as conn:
            for slug, total in conn.execute(
                select(opens.c.slug, func.count()).group_by(opens.c.slug)
            ):
                counts[slug] = total
            catalog_rows = conn.execute(
                select(
                    apps.c.slug,
                    apps.c.name,
                    apps.c.description,
                    apps.c.url,
                    apps.c.tag,
                    apps.c.first_seen_at,
                )
            ).all()
    except CATALOG_ERRORS:
        return _fallback(sub_apps)

    # Only surface apps that are still in the registry, so a retired app disappears from the home
    # page even though its catalog row (and history) remain.
    live = {slug_for(item.url) for item in sub_apps}
    entries = [
        CatalogEntry(
            slug=row.slug,
            name=row.name,
            description=row.description,
            url=row.url,
            tag=row.tag,
            opens=counts.get(row.slug, 0),
            first_seen_at=row.first_seen_at,
        )
        for row in catalog_rows
        if row.slug in live
    ]
    entries.sort(
        key=lambda e: (e.first_seen_at or datetime.min.replace(tzinfo=timezone.utc)),
        reverse=True,
    )
    return entries


def record_open(slug: str) -> None:
    """Record one open of an app's page. Silently ignored when the database is unavailable."""
    try:
        ensure_schema()
        with db.get_engine().begin() as conn:
            conn.execute(insert(opens).values(slug=slug, opened_at=_now()))
    except CATALOG_ERRORS:
        return
