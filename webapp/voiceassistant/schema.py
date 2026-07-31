"""The VoiceAssistant's one table, created lazily on first use.

Everything an app stores is prefixed with its name, so ownership is obvious from the table name
alone: this app owns ``voiceassistant_messages`` and nothing else. The table is created on first
write rather than at import time, so the app still starts and serves its page when the database is
unreachable — only persistence is lost, never the app.
"""

from __future__ import annotations

import threading

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Index,
    MetaData,
    String,
    Table,
    Text,
    inspect,
)
from sqlalchemy.exc import SQLAlchemyError

import db

TABLE_PREFIX = "voiceassistant_"

metadata = MetaData()

# One row per spoken turn — the user's transcribed utterance and the assistant's reply are two
# separate rows, ordered by id. conversation_id namespaces one browser's chat from another's.
messages = Table(
    f"{TABLE_PREFIX}messages",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("conversation_id", String(64), nullable=False),
    Column("role", String(16), nullable=False),  # "user" | "assistant"
    Column("text", Text, nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Index(f"ix_{TABLE_PREFIX}messages_conversation", "conversation_id", "id"),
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
