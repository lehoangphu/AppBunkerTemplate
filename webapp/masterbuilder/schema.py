"""The single table behind MasterBuilder's task queue.

Every table an app creates is prefixed with the app name, so apps can share one database without
their data mixing. ``masterbuilder_tasks`` is the whole store: one row per claimable task. A claim
is a conditional delete of its row, so a claimed task simply stops existing — the queue is exactly
the set of rows present.
"""

from __future__ import annotations

import threading
import json
from datetime import datetime, timezone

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
    select,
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
    Column("managed_request_id", String(64), nullable=True, index=True),
    Column("worker_state", String(20), nullable=True),
    Column("worker_reason", String(1000), nullable=True),
    Column("legacy_notification_at", DateTime(timezone=True), nullable=True),
)

# A request ID is a durable replay key, not a new claim on every HTTP retry.
# Terminal rows remain as small tombstones so an old request can never acquire new work.
worker_claims = Table(
    f"{TABLE_PREFIX}worker_claims",
    metadata,
    Column("request_id", String(64), primary_key=True),
    Column("agent_id", String(128), nullable=False, index=True),
    Column("lease_id", String(64), nullable=False),
    Column("model", String(200), nullable=False),
    Column("task_id", String(64), nullable=True, index=True),
    Column("state", String(20), nullable=False),
    Column("reason", String(1000), nullable=True),
    Column("notification", Text, nullable=True),
    Column("report", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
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

# Signed-in MasterBuilder accounts.  The role is intentionally stored here rather than inferred from
# the Google session: it lets the operator grandfather existing task owners and approve upgrades
# without changing the platform-wide authentication contract.
users = Table(
    f"{TABLE_PREFIX}users",
    metadata,
    Column("email", String(320), primary_key=True),
    Column("google_sub", String(255), nullable=True, index=True),
    Column("name", String(200), nullable=True),
    Column("role", String(16), nullable=False, default="demo", server_default="demo", index=True),
    Column("task_count", Integer, nullable=False, default=0, server_default="0"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

# Upgrade requests are separate so the admin can audit both pending and completed decisions.
upgrade_requests = Table(
    f"{TABLE_PREFIX}upgrade_requests",
    metadata,
    Column("request_id", String(64), primary_key=True),
    Column("email", String(320), ForeignKey(f"{TABLE_PREFIX}users.email"), nullable=False, index=True),
    Column("message", Text, nullable=True),
    Column("status", String(16), nullable=False, default="pending", server_default="pending", index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("reviewed_at", DateTime(timezone=True), nullable=True),
    Column("reviewed_by", String(320), nullable=True),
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
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS managed_request_id VARCHAR(64)',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS worker_state VARCHAR(20)',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS worker_reason VARCHAR(1000)',
    f'ALTER TABLE {tasks.name} ADD COLUMN IF NOT EXISTS legacy_notification_at TIMESTAMPTZ',
    f'ALTER TABLE {users.name} ADD COLUMN IF NOT EXISTS google_sub VARCHAR(255)',
    f'ALTER TABLE {users.name} ADD COLUMN IF NOT EXISTS name VARCHAR(200)',
    f'ALTER TABLE {users.name} ADD COLUMN IF NOT EXISTS role VARCHAR(16) NOT NULL DEFAULT \'demo\'',
    f'ALTER TABLE {users.name} ADD COLUMN IF NOT EXISTS task_count INTEGER NOT NULL DEFAULT 0',
    f'ALTER TABLE {users.name} ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ',
    f'ALTER TABLE {users.name} ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ',
    f'ALTER TABLE {upgrade_requests.name} ADD COLUMN IF NOT EXISTS message TEXT',
    f'ALTER TABLE {upgrade_requests.name} ADD COLUMN IF NOT EXISTS status VARCHAR(16) NOT NULL DEFAULT \'pending\'',
    f'ALTER TABLE {upgrade_requests.name} ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ',
    f'ALTER TABLE {upgrade_requests.name} ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ',
    f'ALTER TABLE {upgrade_requests.name} ADD COLUMN IF NOT EXISTS reviewed_by VARCHAR(320)',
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
        required_worker_columns = {
            "managed_request_id", "worker_state", "worker_reason", "legacy_notification_at",
        }
        if not required_worker_columns.issubset({
            column["name"] for column in inspect(engine).get_columns(tasks.name)
        }):
            raise RuntimeError("MasterBuilder worker schema migration is incomplete.")
        _backfill_users(engine)
        _ready = True


try:
    from registry import GRANDFATHER_OWNER

    _LEGACY_ADMIN_EMAIL = GRANDFATHER_OWNER.strip().lower()
except Exception:
    _LEGACY_ADMIN_EMAIL = ""


def _backfill_users(engine) -> None:
    """Grandfather task owners and registered app owners as normal users.

    User sessions were never persisted before role support, so the only durable identities available
    to migrate are task owners and app owners.  New identities are inserted as demo users by the
    store.  The operation is idempotent and uses PostgreSQL's conflict-safe insert because the
    deployed database is PostgreSQL and multiple requests may race on first startup.
    """
    try:
        owners: set[str] = {_LEGACY_ADMIN_EMAIL} if _LEGACY_ADMIN_EMAIL else set()
        owner_counts: dict[str, int] = {}
        with engine.connect() as conn:
            for row in conn.execute(select(tasks.c.payload)).all():
                try:
                    payload = json.loads(row.payload or "{}")
                except (TypeError, ValueError):
                    payload = {}
                owner = payload.get("owner") if isinstance(payload, dict) else None
                if isinstance(owner, str) and owner.strip():
                    owner = owner.strip().lower()
                    owners.add(owner)
                    owner_counts[owner] = owner_counts.get(owner, 0) + 1
        try:
            from registry import SUB_APPS

            for sub in SUB_APPS:
                if isinstance(sub.owner, str) and sub.owner.strip():
                    owners.add(sub.owner.strip().lower())
                for admin in getattr(sub, "admins", ()):
                    if isinstance(admin, str) and admin.strip():
                        owners.add(admin.strip().lower())
        except Exception:
            pass
        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            for email in owners:
                conn.execute(
                    text(
                        f"INSERT INTO {users.name} "
                        "(email, role, task_count, created_at, updated_at) "
                        "VALUES (:email, :role, :task_count, :now, :now) "
                        "ON CONFLICT (email) DO NOTHING"
                    ),
                    {
                        "email": email,
                        "role": "admin" if email == _LEGACY_ADMIN_EMAIL else "normal",
                        "task_count": owner_counts.get(email, 0),
                        "now": now,
                    },
                )
                if email != _LEGACY_ADMIN_EMAIL:
                    conn.execute(
                        text(
                            f"UPDATE {users.name} SET role = 'normal', updated_at = :now "
                            "WHERE lower(email) = :email AND role = 'demo'"
                        ),
                        {"now": now, "email": email},
                    )
                if owner_counts.get(email, 0):
                    conn.execute(
                        text(
                            f"UPDATE {users.name} SET task_count = "
                            "CASE WHEN task_count < :count THEN :count ELSE task_count END "
                            "WHERE lower(email) = :email"
                        ),
                        {"count": owner_counts[email], "email": email},
                    )
            conn.execute(
                text(f"UPDATE {users.name} SET role = 'admin', updated_at = :now WHERE lower(email) = :email"),
                {"now": now, "email": _LEGACY_ADMIN_EMAIL},
            )
    except Exception:
        # Schema creation must remain as tolerant as the pre-existing queue tables.  A later request
        # can still create the account lazily when the database is healthy.
        pass
