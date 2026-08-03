"""The Book Reader's tables, created lazily on first use.

Everything an app stores is prefixed with its name, so ownership is obvious from the table name
alone: this app owns the six ``bookreader_*`` tables below and nothing else. They are created on
first write rather than at import time, so the app still starts and serves its page when the
database is unreachable — only persistence is lost, never the app.

The shape follows how the app is used:

* A book belongs to whoever uploaded it and is **private until its owner publishes it**, so
  ``books`` carries an ``owner_email`` and a ``visibility``. Everything downstream — the library
  listing, the reader, narration audio and discussion — is gated on those two columns. It also
  carries a ``language``, because the voice reading a book aloud has to match the words in it.
* ``blocks`` is the unit of *everything* — narration, seeking, chapter starts and progress all
  address a block index, which is why the text is stored pre-split rather than re-split on each
  request.
* ``audio`` is a cache, not a source of truth: any row can be deleted at any time and the only cost
  is re-synthesising it. That is what makes least-recently-used eviction safe.
* ``progress`` and ``discussion`` are per listener — a random id the browser keeps in
  ``localStorage``, independent of who is signed in, so a position survives signing out.
"""

from __future__ import annotations

import os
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
    text as sql_text,
)
from sqlalchemy.exc import SQLAlchemyError

import db

TABLE_PREFIX = "bookreader_"

# The two states a book can be in. Stored as text rather than an enum type so adding a state later
# is an ordinary migration instead of an ALTER TYPE.
PRIVATE = "private"
PUBLIC = "public"
VISIBILITIES = (PRIVATE, PUBLIC)

# RFC 5321's maximum address length. Long enough that no real address is ever truncated.
MAX_EMAIL = 320

# Room for a bare code (`vi`) or a full locale (`zh-Hant-TW`) should the app ever store one.
MAX_LANGUAGE = 16

# Books uploaded before ownership existed are adopted by this account on first run after the
# upgrade. Overridable so a different deployment can adopt its own legacy books.
DEFAULT_LEGACY_OWNER = "lehoangphu@gmail.com"

metadata = MetaData()


def legacy_owner() -> str:
    """The account that inherits books uploaded before ownership existed. Blank disables adoption."""
    raw = os.environ.get("BOOKREADER_LEGACY_OWNER")
    return normalize_email(DEFAULT_LEGACY_OWNER if raw is None else raw)


def normalize_email(value) -> str:
    """Fold an address to the one form used as the ownership key: trimmed and lowercased.

    Ownership is compared as a string, so ``Reader@Gmail.com`` and ``reader@gmail.com`` have to
    become the same value on the way in or the same person would not own their own book.
    """
    if not isinstance(value, str):
        return ""
    return value.strip().lower()[:MAX_EMAIL]


# One row per uploaded book. `owner_email` is the account that uploaded it and `visibility` decides
# who else may see it — private by default, so nothing is exposed by accident. `block_count` and
# `char_count` are denormalised so the library list never has to count rows in `blocks`. `language`
# is the detected language of the text, and is what decides which voices are offered to narrate it;
# blank means "not determined", which is a real state and falls back to the multilingual voices.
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
    Column("owner_email", String(MAX_EMAIL), nullable=False, default=""),
    Column("visibility", String(16), nullable=False, default=PRIVATE),
    Column("language", String(MAX_LANGUAGE), nullable=False, default=""),
    Index(f"ix_{TABLE_PREFIX}books_owner", "owner_email"),
    Index(f"ix_{TABLE_PREFIX}books_visibility", "visibility"),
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


def _book_columns(conn) -> set[str]:
    rows = conn.execute(
        sql_text(
            "select column_name from information_schema.columns where table_name = :name"
        ),
        {"name": books.name},
    ).scalars()
    return set(rows)


def _migrate(engine) -> None:
    """Bring an existing books table up to the current shape and adopt its ownerless books.

    ``create_all`` only creates tables that are missing entirely, so a database that predates
    ownership keeps a books table without the newer columns. They are added here instead.

    The adoption of legacy books has to happen **exactly once**, and the signal for "this is the
    first run against an old table" is precise: ``owner_email`` did not exist a moment ago. Keying
    off the column rather than off blank values matters, because a deployment with sign-in switched
    off writes blank owners as a matter of course — re-running the adoption would quietly hand those
    books to someone who never uploaded them.

    ``language`` needs no adoption pass of its own. It is added blank and each book is labelled the
    first time it is opened, from the text already stored — which costs nothing and, unlike a bulk
    migration, cannot lock a large table on the first request after a deploy.

    Two workers can reach this together on the first request. Both would compute the same
    ``adopting`` flag and run the same idempotent UPDATE, so the race is harmless.
    """
    with engine.begin() as conn:
        adopting = "owner_email" not in _book_columns(conn)

        conn.execute(
            sql_text(
                f"alter table {books.name} "
                f"add column if not exists owner_email varchar({MAX_EMAIL}) not null default ''"
            )
        )
        conn.execute(
            sql_text(
                f"alter table {books.name} "
                f"add column if not exists visibility varchar(16) not null default '{PRIVATE}'"
            )
        )
        conn.execute(
            sql_text(
                f"alter table {books.name} "
                f"add column if not exists language varchar({MAX_LANGUAGE}) not null default ''"
            )
        )

        # `create_all` skips a table that already exists, and skips its indexes with it, so an
        # existing database would never get these however many times it restarted.
        for column in ("owner_email", "visibility"):
            conn.execute(
                sql_text(
                    f"create index if not exists ix_{TABLE_PREFIX}books_"
                    f"{'owner' if column == 'owner_email' else column} "
                    f"on {books.name} ({column})"
                )
            )

        if not adopting:
            return

        owner = legacy_owner()
        if owner:
            conn.execute(
                sql_text(
                    f"update {books.name} set owner_email = :owner where owner_email = ''"
                ),
                {"owner": owner},
            )


def ensure_schema() -> None:
    """Create the tables on first use, then bring an older database up to the current shape.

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
        _migrate(engine)
        _ready = True
