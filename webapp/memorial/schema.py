"""Memorial's tables, created lazily on first use.

Every table an app owns is prefixed with the app's name, so ownership is obvious from the table name
alone: this app owns the three ``memorial_*`` tables below and nothing else. They are created on
first write rather than at import time, so the app still starts and serves its page when the
database is unreachable — only persistence is lost, never the app.

The shape follows how a memorial is actually used:

* ``memorial_pages`` is one row per person remembered. The dates are **text**, not ``Date``, because
  the ones families have are ragged — "1932", "March 1932", "12 March 1932, Hue" — and forcing them
  into a date column would make the app reject the only answer someone has. ``created_by`` is the
  Google address of whoever made the page and is the whole edit-permission model.
* ``memorial_media`` is one row per photo or audio track. The bytes live in ``data`` so a memorial
  survives a redeploy (App Service's filesystem does not), and ``position`` is the order the
  slideshow runs in. ``narration`` marks a track this app generated from the story with Azure
  Speech, which is what lets it be replaced rather than piling up a new copy on every re-narrate.
  ``narration_key`` and ``narration_voice`` are what make that reading *automatic*: the key is a
  hash of the exact words that were read, so a visitor's page load can tell in one query whether the
  stored reading still matches the memorial or has been left behind by an edit — without which every
  visit would have to re-synthesize to find out. The voice is remembered separately so a creator who
  chose Andrew keeps Andrew when the story is edited and the reading is regenerated for them.
* ``memorial_comments`` is one row per visitor tribute. ``token`` is the small gesture chosen
  alongside the words (a candle, flowers, a heart); it is stored as short text rather than an enum
  type so adding a gesture later is an insert, not an ``ALTER TYPE``.
"""

from __future__ import annotations

import threading

from sqlalchemy import (
    Boolean,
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
    text,
)
from sqlalchemy.exc import SQLAlchemyError

import db

TABLE_PREFIX = "memorial_"

# RFC 5321's maximum address length. Long enough that no real address is ever truncated.
MAX_EMAIL = 320

# The two kinds of media a memorial holds. Photos make the slideshow; audio plays alongside it.
IMAGE = "image"
AUDIO = "audio"
KINDS = (IMAGE, AUDIO)

metadata = MetaData()

# One row per person remembered.
pages = Table(
    f"{TABLE_PREFIX}pages",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("name", String(200), nullable=False),
    Column("headline", String(200), nullable=False, default=""),
    Column("born", String(60), nullable=False, default=""),
    Column("died", String(60), nullable=False, default=""),
    Column("story", Text, nullable=False, default=""),
    Column("accent", String(16), nullable=False, default=""),
    Column("slide_seconds", Integer, nullable=False, default=7),
    Column("created_by", String(MAX_EMAIL), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Index(f"ix_{TABLE_PREFIX}pages_created_at", "created_at"),
)

# One row per photo or audio track belonging to a memorial.
media = Table(
    f"{TABLE_PREFIX}media",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("memorial_id", String(32), nullable=False),
    Column("kind", String(16), nullable=False),
    Column("caption", Text, nullable=False, default=""),
    Column("mime", String(128), nullable=False, default=""),
    Column("source_name", String(300), nullable=False, default=""),
    Column("byte_size", Integer, nullable=False, default=0),
    Column("data", LargeBinary, nullable=False),
    Column("position", Integer, nullable=False, default=0),
    Column("narration", Boolean, nullable=False, default=False),
    # Set only on a generated reading: a hash of the words that were read, and the voice that read
    # them. See the module docstring — together they are what lets a visitor's page load decide
    # "this reading is still the memorial" without calling Azure to find out.
    Column("narration_key", String(64), nullable=False, default=""),
    Column("narration_voice", String(80), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index(f"ix_{TABLE_PREFIX}media_page", "memorial_id", "kind", "position"),
)

# One row per visitor tribute.
comments = Table(
    f"{TABLE_PREFIX}comments",
    metadata,
    Column("id", String(32), primary_key=True),
    Column("memorial_id", String(32), nullable=False),
    Column("author_name", String(120), nullable=False, default=""),
    Column("author_email", String(MAX_EMAIL), nullable=False, default=""),
    Column("token", String(16), nullable=False, default=""),
    Column("body", Text, nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index(f"ix_{TABLE_PREFIX}comments_page", "memorial_id", "created_at"),
)

_lock = threading.Lock()
_ready = False

# Columns added after this app first shipped. ``create_all`` only ever *creates*, so a table that
# already exists in a deployed database never gains them from the definition above — this list, and
# :func:`_migrate`, are the only things that do. Adding a column here is the whole migration.
_ADDED_MEDIA_COLUMNS = (
    ("narration_key", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ("narration_voice", "VARCHAR(80) NOT NULL DEFAULT ''"),
)


def _tables_exist(engine) -> bool:
    existing = set(inspect(engine).get_table_names())
    return {table.name for table in metadata.tables.values()}.issubset(existing)


def _migrate(engine) -> None:
    """Bring an already-created ``memorial_media`` up to the definition above.

    Read first and only then write, so the ordinary case — every column already present — costs one
    catalogue query and takes no lock on a table the slideshow is reading. ``IF NOT EXISTS`` carries
    the rest: several workers can reach this at once on the first request after a deploy, and the
    losers of that race must succeed rather than raise, exactly as ``ensure_schema`` treats an
    already-created table as success.
    """
    existing = {column["name"] for column in inspect(engine).get_columns(media.name)}
    missing = [(name, ddl) for name, ddl in _ADDED_MEDIA_COLUMNS if name not in existing]
    if not missing:
        return
    with engine.begin() as conn:
        for name, ddl in missing:
            conn.execute(
                text(f"ALTER TABLE {media.name} ADD COLUMN IF NOT EXISTS {name} {ddl}")
            )


def ensure_schema() -> None:
    """Create the tables on first use.

    Deliberately lazy so the app still starts when the database is unreachable, and tolerant of a
    concurrent creator: several threads can race here on the first request, so "already exists" is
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
