"""The single table behind MasterBuilder's task queue.

Every table an app creates is prefixed with the app name, so apps can share one database without
their data mixing. ``masterbuilder_tasks`` is the whole store: one row per claimable task. A claim
is a conditional delete of its row, so a claimed task simply stops existing — the queue is exactly
the set of rows present.
"""

from __future__ import annotations

import threading

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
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
    # Liveness of the worker holding a running task. Stamped at claim time and refreshed by the
    # agent every few minutes; a running row whose heartbeat has gone quiet for longer than the
    # stale timeout is assumed abandoned (the agent died) and is swept back to 'ready' so another
    # agent can pick it up. Indexed because the sweep scans on it.
    Column("heartbeat_at", DateTime(timezone=True), nullable=True, index=True),
    # Which registered agent claimed the task, when the claimer identified itself. It is what lets
    # an ordinary agent heartbeat double as a heartbeat for the tasks that agent is working, so a
    # worker that only pings /api/agents/<id>/heartbeat never has its task reclaimed underneath it.
    Column("agent_id", String(128), nullable=True, index=True),
    # How many times this task has been requeued after its worker went silent. Never reset, so a
    # task that repeatedly kills its agent is visible on the dashboard rather than silently
    # cycling.
    Column("stale_count", Integer, nullable=False, default=0, server_default="0"),
    # Denormalised routing key. The selected model is also persisted in payload for agents and
    # backwards-compatible clients; this column keeps matching atomic and backend-neutral.
    Column("model", String(200), nullable=True, index=True),
    # Azure AI credits actually spent working the task, reported by the agent when it completes
    # (1 credit = 1 cent). Nullable on purpose: it is only known if the worker measured and reported
    # it, so a NULL means "not reported" and the Stat tab falls back to its runtime estimate for that
    # task. Stored as credits rather than USD so the unit matches what the agent measures.
    Column("credits_used", Float, nullable=True),
    # Total LLM tokens consumed while the agent worked the task, reported by the worker on completion.
    Column("tokens_used", Integer, nullable=True),
    # What the worker did, in its own words — the same report it emails the owner on completion.
    # Stored so the dashboard can show it to someone who would rather not go to their inbox, which
    # until now was the only place this text existed. Nullable because it is reported, not derived:
    # a worker that completes without one, or a task finished before this column existed, has none.
    Column("report", Text, nullable=True),
)

# Files attached to a task. A task can carry any number of attachments alongside its text
# instruction — screenshots, mockups, a voice memo, a specification PDF — so they live in their own
# child table (one row per file) rather than being stuffed into the JSON payload: that keeps the
# payload, and the list/board/claim responses that echo it, small, while a blob is fetched only by
# the retrieval endpoint that asks for it. The bytes are stored base64-encoded as Text so the column
# behaves identically on any backend, exactly like `payload`.
#
# The table is still named `…_task_pictures` because attachments began as images-only. Renaming it
# would mean migrating every existing row for a name that only this module ever spells, so the name
# stayed and the meaning widened. `mime_type` is what tells the two apart.
task_pictures = Table(
    f"{TABLE_PREFIX}task_pictures",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    # The owning task. Indexed so all of a task's files are fetched cheaply; ON DELETE CASCADE
    # so attachments never outlive their task (tasks are never deleted today, but this keeps the
    # relationship honest if that ever changes).
    Column(
        "task_id",
        String(64),
        ForeignKey(f"{TABLE_PREFIX}tasks.task_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    # Preserves the order the user attached them in, so a retrieved task lists its files the way
    # they were added.
    Column("position", Integer, nullable=False, default=0),
    # Any type, not just images. Defaults to the generic binary type rather than image/png, because
    # a row with no type is now far more likely to be a file whose type the browser could not name
    # than a PNG.
    Column("mime_type", String(128), nullable=False, default="application/octet-stream"),
    Column("filename", String(255), nullable=True),
    # The file bytes, base64-encoded (no `data:` prefix). Text, like payload, so it is
    # backend-neutral.
    Column("data", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# Agent registrations are deliberately separate from the task queue. A heartbeat updates the
# liveness timestamp; callers should treat an agent as available only while that timestamp is fresh
# and the explicit availability flag is true.
agents = Table(
    f"{TABLE_PREFIX}agents",
    metadata,
    Column("agent_id", String(128), primary_key=True),
    Column("name", String(200), nullable=False),
    Column("model", String(200), nullable=False),
    Column("available", Boolean, nullable=False, default=True, index=True),
    Column("registered_at", DateTime(timezone=True), nullable=False),
    Column("last_seen_at", DateTime(timezone=True), nullable=False, index=True),
)

# The lifecycle columns were added after the table first shipped, so an existing database already
# has masterbuilder_tasks without them. create_all() never alters an existing table, so migrate them
# in explicitly; ADD COLUMN IF NOT EXISTS makes it idempotent and safe to race.
_MIGRATIONS = (
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS claimed_at TIMESTAMPTZ',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS model VARCHAR(200)',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS credits_used DOUBLE PRECISION',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS tokens_used INTEGER',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS heartbeat_at TIMESTAMPTZ',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS agent_id VARCHAR(128)',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS stale_count INTEGER NOT NULL DEFAULT 0',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS report TEXT',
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
        # create_all above already made the current columns. Each statement gets its own
        # transaction so one failure cannot roll back the migrations that already succeeded.
        for statement in _MIGRATIONS:
            try:
                with engine.begin() as conn:
                    conn.execute(text(statement))
            except SQLAlchemyError:
                pass
        _ready = True
