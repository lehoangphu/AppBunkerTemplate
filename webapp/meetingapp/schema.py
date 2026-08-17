"""The MeetingApp's tables.

Everything this app stores is prefixed with its name, so ownership is obvious from the table name
alone. It owns the tenant directory (``meetingapp_people``), the Azure Communication Services
mapping tables that back real chat and calling — ``meetingapp_acs_users`` (person -> ACS identity),
``meetingapp_threads`` (deduplicated 1:1 chat threads) and ``meetingapp_thread_members`` (who is in
each thread) — and the meeting aggregate: ``meetingapp_meetings``, ``meetingapp_meeting_members``,
``meetingapp_lobby_requests``, ``meetingapp_meeting_messages`` and ``meetingapp_meeting_events``.
Tables are created on first use rather than at import time, so the app still starts and
serves its page when the database is unreachable — only the *real* directory and chat are lost, and
search falls back to an empty tenant (see :mod:`meetingapp.directory`).

The meeting tables are the application's own record of who may be in a meeting. That authority
deliberately does **not** live in ACS: the app runs a lobby *outside* the call, so a person waiting
for admission has no token and no locator and therefore cannot be in the media session yet. See
:mod:`meetingapp.meetings` for why the topology is a plain ACS group call rather than a Room.

The row shape mirrors what Google's OpenID Connect userinfo gives us, plus a ``is_sample`` flag that
distinguishes the seeded demo people from real signed-in users. Both kinds are searchable, because
the whole point is that the directory looks alive and "finds everybody" even on a fresh deployment
with a single real user.

``google_sub`` is the stable Google account identifier and the natural key for a real person — an
email can change, the ``sub`` does not — so upserts key on it. Sample people have no ``sub`` and are
keyed by a synthetic ``id`` instead.
"""

from __future__ import annotations

import threading

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Index,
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

TABLE_PREFIX = "meetingapp_"

metadata = MetaData()

# One row per person known to the tenant. Real people are upserted on sign-in keyed by `google_sub`;
# sample people are seeded once with `is_sample=true` and a synthetic id. `name`/`email` are what
# search matches on; `picture_url` drives the avatar (falling back to coloured initials in the UI).
people = Table(
    f"{TABLE_PREFIX}people",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("google_sub", String(255), unique=True),  # null for sample people
    Column("email", String(320), nullable=False, default=""),
    Column("name", String(200), nullable=False, default=""),
    Column("given_name", String(120), nullable=False, default=""),
    Column("picture_url", String(1024), nullable=False, default=""),
    Column("is_sample", Boolean, nullable=False, default=False),
    Column("first_seen_at", DateTime(timezone=True), nullable=False),
    Column("last_seen_at", DateTime(timezone=True), nullable=False),
    Index(f"ix_{TABLE_PREFIX}people_name", "name"),
    Index(f"ix_{TABLE_PREFIX}people_email", "email"),
)

# Maps a signed-in person (Google `sub`) to their stable Azure Communication Services user id. Minted
# once on first use so a person keeps the same ACS identity — and therefore the same chat history and
# reachability for calls — across sessions and devices.
#
# `resource` is part of the key because **an ACS identity is only valid on the resource that minted
# it**. When the pool fails over to the backup, a stored primary id is not a usable identity there —
# it is a 401 — so each resource keeps its own row, and failing back finds the original id again
# rather than orphaning it. See :mod:`acs_pool`.
acs_users = Table(
    f"{TABLE_PREFIX}acs_users",
    metadata,
    Column("google_sub", String(255), primary_key=True),
    Column("resource", String(64), primary_key=True, server_default=""),
    Column("acs_user_id", String(512), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# One row per 1:1 chat thread. `pair_key` is the two participants' subs sorted and joined, unique per
# resource so a conversation between two people is created once and reused. `thread_id` is the ACS
# chat thread id — which, like an identity, exists only on the resource that created it, so the
# uniqueness that deduplicates a conversation is scoped to `resource` too. A thread is therefore
# pinned: it is read and written on its own resource or not at all.
threads = Table(
    f"{TABLE_PREFIX}threads",
    metadata,
    Column("thread_id", String(512), primary_key=True),
    Column("pair_key", String(600)),  # null reserved for future group threads
    Column("resource", String(64), nullable=False, server_default=""),
    Column("topic", String(400), nullable=False, default=""),
    Column("created_by", String(255), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index(f"ux_{TABLE_PREFIX}threads_resource_pair", "resource", "pair_key", unique=True),
)

# Membership of a thread: which people (by Google `sub`) belong to which thread. Drives "my threads"
# and resolving the counterpart of a 1:1 conversation.
thread_members = Table(
    f"{TABLE_PREFIX}thread_members",
    metadata,
    Column("thread_id", String(512), primary_key=True),
    Column("google_sub", String(255), primary_key=True),
    Index(f"ix_{TABLE_PREFIX}thread_members_sub", "google_sub"),
)

# ---- The meeting aggregate ---------------------------------------------------------------------
#
# A meeting is a state machine, not a page: `status` is the whole lifecycle and `version` makes an
# edit safe against a second organizer editing at the same time. `code` is the human-enterable join
# code, and `acs_group_id` is the media locator — a GUID the browser only ever receives *after* the
# server has authorised the join, which is what makes the app-managed lobby meaningful.
meetings = Table(
    f"{TABLE_PREFIX}meetings",
    metadata,
    Column("id", String(40), primary_key=True),
    Column("code", String(16), nullable=False, unique=True),
    Column("organizer_sub", String(255), nullable=False),
    Column("organizer_name", String(200), nullable=False, default=""),
    Column("title", String(300), nullable=False, default=""),
    Column("starts_at", DateTime(timezone=True), nullable=False),
    Column("ends_at", DateTime(timezone=True), nullable=False),
    # scheduled | open | in_progress | ended | cancelled
    Column("status", String(20), nullable=False, default="scheduled"),
    # everyone | invited | organizer — who may bypass the lobby.
    Column("admission", String(20), nullable=False, default="invited"),
    Column("acs_group_id", String(64), nullable=False, default=""),
    Column("version", Integer, nullable=False, default=1),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True)),
    Column("ended_at", DateTime(timezone=True)),
    Index(f"ix_{TABLE_PREFIX}meetings_organizer", "organizer_sub"),
    Index(f"ix_{TABLE_PREFIX}meetings_starts", "starts_at"),
)

# Who belongs to a meeting and with what authority. The server reads role from *here*, never from
# request JSON — that is the whole authorization model. Name and picture are denormalised so the
# roster renders without a join against the directory (and still renders for someone who has since
# been removed from it).
meeting_members = Table(
    f"{TABLE_PREFIX}meeting_members",
    metadata,
    Column("meeting_id", String(40), primary_key=True),
    Column("google_sub", String(255), primary_key=True),
    # organizer | presenter | attendee
    Column("role", String(20), nullable=False, default="attendee"),
    # invited | joined | left | removed
    Column("state", String(20), nullable=False, default="invited"),
    Column("display_name", String(200), nullable=False, default=""),
    Column("email", String(320), nullable=False, default=""),
    Column("picture_url", String(1024), nullable=False, default=""),
    Column("invited_at", DateTime(timezone=True), nullable=False),
    Column("joined_at", DateTime(timezone=True)),
    Column("left_at", DateTime(timezone=True)),
    # Non-null means the hand is up; the timestamp orders the queue of raised hands.
    Column("hand_raised_at", DateTime(timezone=True)),
    # Heartbeat from the client's state poll. Drives "who is actually here" without trusting a
    # leave request to always arrive — a closed laptop never sends one.
    Column("seen_at", DateTime(timezone=True)),
    Index(f"ix_{TABLE_PREFIX}meeting_members_sub", "google_sub"),
)

# One row per person per meeting, so admit/deny is idempotent by construction: a second decision
# updates the same row and two organizers racing produce one terminal result rather than two.
lobby_requests = Table(
    f"{TABLE_PREFIX}lobby_requests",
    metadata,
    Column("meeting_id", String(40), primary_key=True),
    Column("google_sub", String(255), primary_key=True),
    Column("display_name", String(200), nullable=False, default=""),
    Column("email", String(320), nullable=False, default=""),
    Column("picture_url", String(1024), nullable=False, default=""),
    # waiting | admitted | denied | cancelled
    Column("state", String(20), nullable=False, default="waiting"),
    Column("requested_at", DateTime(timezone=True), nullable=False),
    Column("decided_at", DateTime(timezone=True)),
    Column("decided_by", String(255), nullable=False, default=""),
    Index(f"ix_{TABLE_PREFIX}lobby_state", "meeting_id", "state"),
)

# In-meeting chat. `seq` is a BIGSERIAL, so it is monotonic and a client can resume from the last
# one it accepted. `client_key` makes a retried send idempotent instead of a duplicate message.
meeting_messages = Table(
    f"{TABLE_PREFIX}meeting_messages",
    metadata,
    Column("seq", BigInteger, primary_key=True, autoincrement=True),
    Column("meeting_id", String(40), nullable=False),
    Column("sender_sub", String(255), nullable=False),
    Column("sender_name", String(200), nullable=False, default=""),
    Column("body", Text, nullable=False, default=""),
    Column("client_key", String(64), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index(f"ix_{TABLE_PREFIX}meeting_messages_meeting", "meeting_id", "seq"),
    Index(
        f"ux_{TABLE_PREFIX}meeting_messages_key",
        "meeting_id",
        "client_key",
        unique=True,
    ),
)

# The meeting's event stream — lobby decisions, joins and leaves, hands, reactions, lifecycle. Also
# a BIGSERIAL, for the same resume semantics. `payload` is a small JSON blob; meeting *content*
# (chat bodies) deliberately lives in its own table with its own retention, never in here.
meeting_events = Table(
    f"{TABLE_PREFIX}meeting_events",
    metadata,
    Column("seq", BigInteger, primary_key=True, autoincrement=True),
    Column("meeting_id", String(40), nullable=False),
    Column("type", String(48), nullable=False),
    Column("actor_sub", String(255), nullable=False, default=""),
    Column("actor_name", String(200), nullable=False, default=""),
    Column("payload", Text, nullable=False, default="{}"),
    # Events that only privileged viewers may see (lobby identities) are marked, and filtered out of
    # an attendee's projection before serialisation.
    Column("privileged", Boolean, nullable=False, default=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index(f"ix_{TABLE_PREFIX}meeting_events_meeting", "meeting_id", "seq"),
)

_lock = threading.Lock()
_ready = False


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def _migrate_acs_resource(engine) -> None:
    """Add the ``resource`` column to the two ACS tables on a database that predates failover.

    ``metadata.create_all`` only creates missing *tables*, so a deployment that already has
    ``meetingapp_acs_users`` would silently keep the old single-resource shape — and every identity
    row would then be ambiguous about which ACS resource minted it. Existing rows are backfilled with
    the pool's primary, which is where they were in fact minted.

    Idempotent by construction: the presence of the column is the gate, and every statement inside is
    ``IF EXISTS``/``IF NOT EXISTS``, so a concurrent worker running it at the same time cannot make
    it fail.
    """
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    todo = [
        name
        for name in (acs_users.name, threads.name)
        if name in tables
        and "resource" not in {col["name"] for col in inspector.get_columns(name)}
    ]
    if not todo:
        return

    primary = ""
    try:
        # Imported lazily: acs imports this module, so a module-level import would be a cycle.
        from . import acs as _acs

        primary = _acs.primary_resource_name()
    except Exception:  # noqa: BLE001 - a migration must never depend on ACS being configured
        primary = ""

    with engine.begin() as connection:
        if acs_users.name in todo:
            connection.execute(
                text(
                    f"ALTER TABLE {acs_users.name} "
                    "ADD COLUMN IF NOT EXISTS resource varchar(64) NOT NULL DEFAULT ''"
                )
            )
            connection.execute(
                text(f"UPDATE {acs_users.name} SET resource = :p WHERE resource = ''"),
                {"p": primary},
            )
            connection.execute(
                text(f"ALTER TABLE {acs_users.name} DROP CONSTRAINT IF EXISTS {acs_users.name}_pkey")
            )
            connection.execute(
                text(f"ALTER TABLE {acs_users.name} ADD PRIMARY KEY (google_sub, resource)")
            )
        if threads.name in todo:
            connection.execute(
                text(
                    f"ALTER TABLE {threads.name} "
                    "ADD COLUMN IF NOT EXISTS resource varchar(64) NOT NULL DEFAULT ''"
                )
            )
            connection.execute(
                text(f"UPDATE {threads.name} SET resource = :p WHERE resource = ''"),
                {"p": primary},
            )
            # The old shape made pair_key unique on its own; the same two people may now have a
            # thread on each resource, so uniqueness moves to (resource, pair_key).
            connection.execute(
                text(
                    f"ALTER TABLE {threads.name} "
                    f"DROP CONSTRAINT IF EXISTS {threads.name}_pair_key_key"
                )
            )
            connection.execute(
                text(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{TABLE_PREFIX}threads_resource_pair "
                    f"ON {threads.name} (resource, pair_key)"
                )
            )


def ensure_schema() -> None:
    """Create the table on first use.

    Deliberately lazy so the app still starts when the database is unreachable, and tolerant of a
    concurrent creator: several workers can race here on the first request, so "already exists" is
    treated as success.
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
        _migrate_acs_resource(engine)
        _ready = True
