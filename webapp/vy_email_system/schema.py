"""Lazy PostgreSQL schema for the Vy email system."""
from __future__ import annotations

import threading
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, Text, UniqueConstraint
from sqlalchemy.sql import func

import db

metadata = MetaData()
searches = Table(
    "vy_email_system_searches", metadata,
    Column("id", String(64), primary_key=True),
    Column("company", String(240), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)
contacts = Table(
    "vy_email_system_contacts", metadata,
    Column("id", String(64), primary_key=True),
    Column("search_id", String(64), nullable=False),
    Column("company", String(240), nullable=False),
    Column("person_name", String(240), nullable=False),
    Column("role", String(80), nullable=False),
    Column("linkedin_url", String(1000)),
    Column("email", String(320)),
    Column("email_source", String(40)),
    Column("confidence", Integer, nullable=False, server_default="0"),
    Column("sources_json", Text, nullable=False, server_default="[]"),
    Column("validation_status", String(30), nullable=False, server_default="unverified"),
    Column("last_tested_at", DateTime(timezone=True)),
    Column("validation_message_id", String(200)),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("search_id", "person_name", "email", name="uq_vy_email_system_contact"),
)

_lock = threading.Lock()
_ready = False


def ensure_schema() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        metadata.create_all(db.get_engine(), tables=[searches, contacts], checkfirst=True)
        _ready = True
