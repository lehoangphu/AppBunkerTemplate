"""Ephemeral tables backing the voice room.

Every table an app creates is prefixed with the app name, so apps can share one database without
their data mixing. Nothing here is durable history — each table self-prunes on write.
"""

from __future__ import annotations

import threading

from sqlalchemy import (
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    inspect,
)
from sqlalchemy.exc import SQLAlchemyError

import db

TABLE_PREFIX = "translatordemo_"

metadata = MetaData()

utterances = Table(
    f"{TABLE_PREFIX}utterances",
    metadata,
    # Autoincrementing id doubles as the polling cursor.
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("room", String(64), nullable=False, index=True),
    # Carried through to listeners so a final can retire that speaker's live row exactly,
    # rather than guessing by display name.
    Column("client_id", String(64), nullable=False, default=""),
    Column("from_name", String(40), nullable=False),
    Column("source_lang", String(16), nullable=False),
    Column("source_text", Text, nullable=False),
    # JSON serialised to text so it behaves identically on any backend.
    Column("translations", Text, nullable=False, default="{}"),
    Column("voice_gender", String(6)),
    Column("pitch_pct", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

presence = Table(
    f"{TABLE_PREFIX}presence",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("room", String(64), nullable=False, index=True),
    Column("client_id", String(64), nullable=False, index=True),
    Column("name", String(40), nullable=False),
    Column("lang", String(16), nullable=False),
    Column("last_seen", DateTime(timezone=True), nullable=False, index=True),
)

partials = Table(
    f"{TABLE_PREFIX}partials",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("room", String(64), nullable=False, index=True),
    # One row per client — the live phrase they are currently speaking.
    Column("client_id", String(64), nullable=False, index=True),
    Column("from_name", String(40), nullable=False),
    Column("source_lang", String(16), nullable=False),
    Column("source_text", Text, nullable=False),
    Column("translations", Text, nullable=False, default="{}"),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

_lock = threading.Lock()
_ready = False


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def ensure_schema() -> None:
    """Create the tables on first use.

    Deliberately lazy: the app must still start and serve pages when the database is unreachable,
    so this runs on the first API call rather than at import time.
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
            # Another worker may have won the race to create them.
            if not _tables_exist(engine):
                raise
        _ready = True
