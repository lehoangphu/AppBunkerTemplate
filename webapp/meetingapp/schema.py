"""The MeetingApp's tables.

Everything this app stores is prefixed with its name, so ownership is obvious from the table name
alone. It owns the tenant directory (``meetingapp_people``) plus the Azure Communication Services
mapping tables that back real chat and calling: ``meetingapp_acs_users`` (person -> ACS identity),
``meetingapp_threads`` (deduplicated 1:1 chat threads) and ``meetingapp_thread_members`` (who is in
each thread). Tables are created on first use rather than at import time, so the app still starts and
serves its page when the database is unreachable — only the *real* directory and chat are lost, and
search falls back to an empty tenant (see :mod:`meetingapp.directory`).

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
    Boolean,
    Column,
    DateTime,
    Index,
    MetaData,
    String,
    Table,
    inspect,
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
acs_users = Table(
    f"{TABLE_PREFIX}acs_users",
    metadata,
    Column("google_sub", String(255), primary_key=True),
    Column("acs_user_id", String(512), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# One row per 1:1 chat thread. `pair_key` is the two participants' subs sorted and joined, unique so a
# conversation between two people is created once and reused. `thread_id` is the ACS chat thread id.
threads = Table(
    f"{TABLE_PREFIX}threads",
    metadata,
    Column("thread_id", String(512), primary_key=True),
    Column("pair_key", String(600), unique=True),  # null reserved for future group threads
    Column("topic", String(400), nullable=False, default=""),
    Column("created_by", String(255), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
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

_lock = threading.Lock()
_ready = False


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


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
        _ready = True
