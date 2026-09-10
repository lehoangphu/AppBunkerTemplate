"""Lazy, app-owned persistence; no database work happens at import time."""

import threading

from sqlalchemy import (
    Boolean, Column, Integer, JSON, LargeBinary, MetaData, String, Table, inspect,
)
from sqlalchemy.exc import SQLAlchemyError

import db

metadata = MetaData()
users = Table(
    "prank_sound_users", metadata,
    Column("owner_sub", String(255), primary_key=True),
    Column("initialized", Boolean, nullable=False, default=False),
)
sounds = Table(
    "prank_sound_sounds", metadata,
    Column("owner_sub", String(255), primary_key=True),
    Column("id", String(64), primary_key=True),
    Column("name", String(80), nullable=False),
    Column("kind", String(16), nullable=False),
    Column("builtin", String(16)),
    Column("audio_url", String(2048)),
    Column("attribution", JSON),
    Column("audio", LargeBinary),
    Column("mime", String(32)),
    Column("position", Integer, nullable=False),
)

_lock = threading.Lock()
_ready_engine = None


def ensure_schema():
    global _ready_engine
    engine = db.get_engine()
    with _lock:
        if _ready_engine is engine:
            return engine
        try:
            metadata.create_all(engine, checkfirst=True)
        except SQLAlchemyError:
            existing = set(inspect(engine).get_table_names())
            if not set(metadata.tables).issubset(existing):
                raise
        _ready_engine = engine
    return engine
