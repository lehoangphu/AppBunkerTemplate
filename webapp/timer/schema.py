"""The one table behind Timer's saved chains.

Every table an app creates is prefixed with the app name, so apps can share one database without
their data mixing. ``timer_chains`` holds one row per saved chain: its name, the purpose it was
filed under (yoga, meditation, …) and its steps as JSON text.

The steps are stored as JSON rather than as a child table on purpose. A chain is only ever read,
written and deleted **whole** — there is no query that asks "which chains contain a 90-second
step" — so a child table would buy nothing and cost a join on every read.
"""

from __future__ import annotations

import threading

from sqlalchemy import (
    Column,
    DateTime,
    MetaData,
    String,
    Table,
    Text,
    inspect,
)
from sqlalchemy.exc import SQLAlchemyError

import db

TABLE_PREFIX = "timer_"

metadata = MetaData()

chains = Table(
    f"{TABLE_PREFIX}chains",
    metadata,
    Column("chain_id", String(64), primary_key=True),
    # The Google account that saved it, normalised (trimmed, lowercased). Every read is scoped to
    # one owner, so it is indexed; a chain is private to whoever saved it.
    Column("owner_email", String(320), nullable=False, index=True),
    Column("name", String(120), nullable=False),
    # What the chain is for — "yoga", "meditation", a user's own words. Free text rather than an
    # enum: the built-in purposes are only the starting suggestions, and an enum would make the
    # first unforeseen purpose a schema migration.
    Column("purpose", String(120), nullable=False, default=""),
    # The steps, JSON-serialised to text so the column behaves identically on any backend:
    # [{"label": "Warm up", "seconds": 300}, …]
    Column("steps", Text, nullable=False, default="[]"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

_lock = threading.Lock()
_ready = False


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def ensure_schema() -> None:
    """Create the table on first use.

    Deliberately lazy so the app still starts and serves pages when the database is unreachable, and
    tolerant of a concurrent creator: several threads can race here on the first request, so an
    "already exists" error is treated as success.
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
