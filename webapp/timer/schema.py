"""The tables behind Timer's saved chains.

Every table an app creates is prefixed with the app name, so apps can share one database without
their data mixing. ``timer_chains`` holds one row per saved chain: its name, the purpose it was
filed under (yoga, meditation, …), the introduction read aloud before it starts, the closing words
shown and spoken when it finishes, and its steps as JSON text.

The steps are stored as JSON rather than as a child table on purpose. A chain is only ever read,
written and deleted **whole** — there is no query that asks "which chains contain a 90-second
step" — so a child table would buy nothing and cost a join on every read.

``timer_chain_loads`` is the one place that is a child table, and for the opposite reason: it holds
**one row per load** of a chain from Explore, which is what "popular" is counted from. A counter
column on the chain itself would be a write to the chain on every load — contending with the owner's
own saves, and losing the ordering a row-per-event keeps — so the events are appended and counted,
exactly as the home launcher counts app opens in ``home_app_opens``.

``timer_favourites`` is the third: one row per chain a person has starred. It is a table rather than
a column on the chain for the reason that is easy to get wrong — **a favourite belongs to the
reader, not to the chain**, and the same chain is starred by different people independently.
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
    text as sql_text,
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
    # Spoken aloud before the first countdown starts. It belongs to the chain rather than to the
    # user, because a warm-up routine and a meditation want different words said before them.
    Column("intro", Text, nullable=False, default="", server_default=""),
    Column("intro_translations", Text, nullable=False, default="{}", server_default="{}"),
    # The language of the primary text stored in `intro` and each step. Cached translations remain
    # per-field; this tells an older or partially translated chain which side to regenerate from.
    Column("language", String(2), nullable=False, default="vi", server_default="vi"),
    # The closing words, JSON-serialised: the phrases the user chose, in the order they arranged
    # them — [{"id": "done"}, {"id": "custom", "text": "Hẹn gặp lại"}]. Ids rather than sentences,
    # so the line reads in the language of whoever opens the chain; see :data:`store.CLOSING_PHRASES`.
    # It belongs to the chain for the same reason the introduction does: a yoga session and a
    # meditation want different words said at the end of them.
    Column("closing", Text, nullable=False, default="", server_default=""),
    # The reading speed this chain starts at, as one of `voice.SPEEDS`' signed steps (0 = the app's
    # own pace). An integer rather than a multiplier so the stored value cannot drift out of the set
    # the server will actually honour, and so a chain saved today still means the same thing if the
    # factors behind those steps are ever retuned.
    Column("intro_speed", Integer, nullable=False, default=0, server_default="0"),
    # The steps, JSON-serialised to text so the column behaves identically on any backend:
    # [{"label": "Warm up", "seconds": 300}, …]
    Column("steps", Text, nullable=False, default="[]"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

# One row per time somebody loaded a chain from Explore. Counting these is what orders Explore by
# "popular"; there is no foreign key, so this table can be created on an already-deployed database
# with no lock on the chains table, and :func:`store.delete_chain` clears a deleted chain's rows
# itself rather than relying on a cascade.
chain_loads = Table(
    f"{TABLE_PREFIX}chain_loads",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("chain_id", String(64), nullable=False, index=True),
    Column("loaded_at", DateTime(timezone=True), nullable=False),
)

# One row per chain somebody has starred in Explore. Two columns and a date, because that is the
# whole of what a favourite is: a person, a chain, and when they marked it.
#
# **The pair is the primary key, and that is the uniqueness rule rather than a check in the code.**
# Starring is a button someone can double-tap on a phone, and two rows for the same pair would show
# the chain twice in their list and make un-starring appear not to work. A composite key makes that
# unrepresentable, so :func:`store.add_favourite` can be plainly idempotent instead of guarding.
#
# No foreign key, for the same two reasons as ``chain_loads``: it can be created on an
# already-deployed database with no lock on the chains table, and :func:`store.delete_chain` clears
# a deleted chain's rows in its own transaction. Orphans matter more here than for loads — a stale
# row would put a chain nobody can open in somebody's favourites, and a reused id would silently
# hand them a stranger's chain.
favourites = Table(
    f"{TABLE_PREFIX}favourites",
    metadata,
    Column("owner_email", String(320), primary_key=True),
    Column("chain_id", String(64), primary_key=True, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

_lock = threading.Lock()
_ready = False


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def _migrate(engine) -> None:
    """Add columns that a database created by an earlier version does not have.

    ``create_all`` only ever creates whole tables, so a column added later would exist in the model
    and never in an already-deployed database — every read of it would fail at runtime rather than
    at deploy time. The presence of the column is the gate and the statement is ``IF NOT EXISTS``,
    so this is safe to run on every start and safe for two workers to run at once.

    Each column is checked **on its own**. An early version of this gated the whole function on
    ``intro`` and returned, which was correct while there was one added column and silently wrong
    the moment there were two: a database that already had ``intro`` would never be offered
    ``closing``, and the failure would land on the first read of a chain rather than at deploy.
    """
    added = {
        "intro": "TEXT NOT NULL DEFAULT ''",
        "intro_translations": "TEXT NOT NULL DEFAULT '{}'",
        # Timer was Vietnamese-only before translation metadata existed, so `vi` is the truthful
        # backward-compatible source for rows that predate this column.
        "language": "VARCHAR(2) NOT NULL DEFAULT 'vi'",
        "closing": "TEXT NOT NULL DEFAULT ''",
        "intro_speed": "INTEGER NOT NULL DEFAULT 0",
    }
    columns = {column["name"] for column in inspect(engine).get_columns(chains.name)}
    missing = {name: ddl for name, ddl in added.items() if name not in columns}
    if not missing:
        return
    with engine.begin() as connection:
        for name, ddl in missing.items():
            connection.execute(
                sql_text(f"ALTER TABLE {chains.name} ADD COLUMN IF NOT EXISTS {name} {ddl}")
            )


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
        _migrate(engine)
        _ready = True
