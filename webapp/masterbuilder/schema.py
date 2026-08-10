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
    text,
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
    # The task's place in its lifecycle: 'ready' (pending, in the queue), 'running' (claimed by a
    # worker) or 'done' (completed). A claim is an atomic conditional UPDATE ready->running, so the
    # one-task-one-agent guarantee is preserved without deleting the row — which is what lets the
    # dashboard show running and completed tasks, not just pending ones.
    Column("status", String(16), nullable=False, default="ready", index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    # Stamped when the task is claimed (ready->running) and completed (running->done). Nullable
    # because a pending task has neither yet. Indexed so the running/completed tables can order by
    # "most recently claimed/completed" cheaply.
    Column("claimed_at", DateTime(timezone=True), nullable=True, index=True),
    Column("completed_at", DateTime(timezone=True), nullable=True, index=True),
)

# The lifecycle columns were added after the table first shipped, so an existing database already
# has masterbuilder_tasks without them. create_all() never alters an existing table, so migrate them
# in explicitly; ADD COLUMN IF NOT EXISTS makes it idempotent and safe to race.
_MIGRATIONS = (
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS claimed_at TIMESTAMPTZ',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ',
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
        # Bring an already-existing table up to the current shape. Idempotent, and an error here
        # (e.g. the table genuinely does not exist yet on a brand-new DB) is non-fatal because
        # create_all above already made the current columns.
        try:
            with engine.begin() as conn:
                for statement in _MIGRATIONS:
                    conn.execute(text(statement))
        except SQLAlchemyError:
            pass
        _ready = True
