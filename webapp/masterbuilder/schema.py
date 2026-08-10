"""The single table behind MasterBuilder's task queue.

Every table an app creates is prefixed with the app name, so apps can share one database without
their data mixing. ``masterbuilder_tasks`` is the whole store: one row per claimable task. A claim
is a conditional delete of its row, so a claimed task simply stops existing — the queue is exactly
the set of rows present.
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

TABLE_PREFIX = "masterbuilder_"

metadata = MetaData()

tasks = Table(
    f"{TABLE_PREFIX}tasks",
    metadata,
    # Opaque short id (uuid4 hex). Doubles as the claim key.
    Column("task_id", String(64), primary_key=True),
    Column("title", String(200), nullable=False, default=""),
    # The opaque work spec the agent acts on, JSON serialised to text so it behaves identically on
    # any backend.
    Column("payload", Text, nullable=False, default="{}"),
    Column("priority", Integer, nullable=False, default=0, index=True),
    # Reserved for a future lease/visibility state. v1 only ever writes 'ready'.
    Column("status", String(16), nullable=False, default="ready", index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

_lock = threading.Lock()
_ready = False


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def ensure_schema() -> None:
    """Create the table on first use.

    Deliberately lazy so the app still starts and serves pages when the database is unreachable, and
    tolerant of a concurrent creator: several workers can race here on the first request, so an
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
