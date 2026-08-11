"""Anle's tables, created lazily on first use.

Everything an app stores is prefixed with its name, so ownership is obvious from the table name
alone: this app owns the two ``anle_*`` tables below and nothing else. They are created on first
write rather than at import time, so the app still starts and serves its page when the database is
unreachable — only persistence is lost, never the app.

The shape follows how the app is used:

* ``anle_media`` is one row per uploaded item. Because the site shows images, audio *and* video from
  the same wall, ``kind`` tags which it is and the bytes live in ``data`` so the media survives a
  redeploy (App Service's filesystem does not). ``position`` is the admin-chosen order the wall is
  rendered in, and ``title``/``caption`` are the editable text that sits with each item.
* ``anle_settings`` is a tiny key/value store for the page-level things the admin edits — the site
  title, the intro paragraph and the layout mode. A key/value table rather than columns so adding a
  new editable knob later is an ``INSERT``, not a migration.
"""

from __future__ import annotations

import threading

from sqlalchemy import (
    Column,
    DateTime,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Text,
    inspect,
)
from sqlalchemy.exc import SQLAlchemyError

import db

TABLE_PREFIX = "anle_"

# RFC 5321's maximum address length. Long enough that no real address is ever truncated.
MAX_EMAIL = 320

# The kinds of media the wall shows. Stored as text rather than an enum type so adding a kind later
# is an ordinary insert instead of an ``ALTER TYPE``.
IMAGE = "image"
AUDIO = "audio"
VIDEO = "video"
KINDS = (IMAGE, AUDIO, VIDEO)

metadata = MetaData()

# One row per uploaded item. ``data`` holds the raw bytes so media survives a redeploy; ``kind``
# says which of image/audio/video it is; ``position`` is the admin-ordered place on the wall and is
# what the gallery sorts by. ``title``/``caption`` are the editable captions shown beside the item.
media = Table(
    f"{TABLE_PREFIX}media",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("kind", String(16), nullable=False),
    Column("title", String(300), nullable=False, default=""),
    Column("caption", Text, nullable=False, default=""),
    Column("mime", String(128), nullable=False, default=""),
    Column("source_name", String(300), nullable=False, default=""),
    Column("byte_size", Integer, nullable=False, default=0),
    Column("data", LargeBinary, nullable=False),
    Column("position", Integer, nullable=False, default=0),
    Column("uploaded_by", String(MAX_EMAIL), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index(f"ix_{TABLE_PREFIX}media_position", "position"),
)

# The page-level editable settings, one row per knob. Values are text; the app knows how to read
# each key. A tiny table on purpose — the whole site chrome is a handful of rows.
settings = Table(
    f"{TABLE_PREFIX}settings",
    metadata,
    Column("key", String(64), primary_key=True),
    Column("value", Text, nullable=False, default=""),
    Column("updated_at", DateTime(timezone=True), nullable=False),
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
