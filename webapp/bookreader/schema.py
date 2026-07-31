"""The Book Reader's tables, created lazily on first use.

Everything an app stores is prefixed with its name, so ownership is obvious from the table name
alone: this app owns the six ``bookreader_*`` tables below and nothing else. They are created on
first write rather than at import time, so the app still starts and serves its page when the
database is unreachable — only persistence is lost, never the app.

The shape follows how the app is used:

* A book is uploaded once and read by everyone, so ``books``, ``blocks`` and ``chapters`` are public
  and shared.
* ``blocks`` is the unit of *everything* — narration, seeking, chapter starts and progress all
  address a block index, which is why the text is stored pre-split rather than re-split on each
  request.
* ``audio`` is a cache, not a source of truth: any row can be deleted at any time and the only cost
  is re-synthesising it. That is what makes least-recently-used eviction safe.
* ``progress`` and ``discussion`` are per listener. There is no login, so a listener is a random id
  the browser keeps in ``localStorage``.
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
    LargeBinary,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    inspect,
)
from sqlalchemy.exc import SQLAlchemyError

import db

TABLE_PREFIX = "bookreader_"

metadata = MetaData()

# One row per uploaded book. Public: every listener sees every book. `block_count` and `char_count`
# are denormalised so the library list never has to count rows in `blocks`.
books = Table(
    f"{TABLE_PREFIX}books",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("title", String(300), nullable=False),
    Column("author", String(200), nullable=False, default=""),
    Column("source_format", String(16), nullable=False, default=""),
    Column("source_name", String(300), nullable=False, default=""),
    Column("char_count", Integer, nullable=False, default=0),
    Column("block_count", Integer, nullable=False, default=0),
    Column("uploaded_at", DateTime(timezone=True), nullable=False, index=True),
)

# The book split into narration units, ordered by `idx` from 0. Stored pre-split so a block index
# means the same thing forever: progress saved today must still point at the same words tomorrow.
blocks = Table(
    f"{TABLE_PREFIX}blocks",
    metadata,
    Column("book_id", String(32), nullable=False),
    Column("idx", Integer, nullable=False),
    Column("text", Text, nullable=False, default=""),
    PrimaryKeyConstraint("book_id", "idx", name=f"pk_{TABLE_PREFIX}blocks"),
)

# Synthesised narration, cached so a public book is spoken once and is instant for everyone after.
# `voice` is part of the key because the same words in a different voice are different audio.
# `last_used_at` is touched on every hit and is what least-recently-used eviction sorts by.
audio = Table(
    f"{TABLE_PREFIX}audio",
    metadata,
    Column("book_id", String(32), nullable=False),
    Column("idx", Integer, nullable=False),
    Column("voice", String(64), nullable=False),
    Column("audio", LargeBinary, nullable=False),
    Column("mime", String(64), nullable=False, default="audio/mpeg"),
    Column("byte_size", Integer, nullable=False, default=0),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("last_used_at", DateTime(timezone=True), nullable=False),
    PrimaryKeyConstraint("book_id", "idx", "voice", name=f"pk_{TABLE_PREFIX}audio"),
    Index(f"ix_{TABLE_PREFIX}audio_last_used", "last_used_at"),
)

# Where each listener is in each book. One row per (listener, book) — updated in place, so the
# table stays small no matter how long someone listens.
progress = Table(
    f"{TABLE_PREFIX}progress",
    metadata,
    Column("listener_id", String(64), nullable=False),
    Column("book_id", String(32), nullable=False),
    Column("block_idx", Integer, nullable=False, default=0),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    PrimaryKeyConstraint("listener_id", "book_id", name=f"pk_{TABLE_PREFIX}progress"),
)

# One row per spoken turn in discussion mode, the user's question and the answer being two rows.
discussion = Table(
    f"{TABLE_PREFIX}discussion",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("listener_id", String(64), nullable=False),
    Column("book_id", String(32), nullable=False),
    Column("role", String(16), nullable=False),  # "user" | "assistant"
    Column("text", Text, nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index(f"ix_{TABLE_PREFIX}discussion_thread", "listener_id", "book_id", "id"),
)

# The book's table of contents, one row per chapter, ordered by `idx` from 0. `start_block` is the
# block the chapter begins at, which is what makes "jump to chapter" the same operation as any other
# seek. `generated` marks an outline the app invented for a book that carried no chapters of its own,
# so the page can label it honestly rather than claiming it is the publisher's contents.
chapters = Table(
    f"{TABLE_PREFIX}chapters",
    metadata,
    Column("book_id", String(32), nullable=False),
    Column("idx", Integer, nullable=False),
    Column("title", String(300), nullable=False, default=""),
    Column("start_block", Integer, nullable=False, default=0),
    Column("generated", Boolean, nullable=False, default=False),
    PrimaryKeyConstraint("book_id", "idx", name=f"pk_{TABLE_PREFIX}chapters"),
)

_lock = threading.Lock()
_ready = False


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def ensure_schema() -> None:
    """Create the tables on first use.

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
