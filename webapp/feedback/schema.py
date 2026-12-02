"""Lazy PostgreSQL schema for platform feedback submissions and private media."""

from __future__ import annotations

import threading
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, MetaData, String, Table, Text, UniqueConstraint
from sqlalchemy.exc import SQLAlchemyError

import db

metadata = MetaData()

submissions = Table(
    "feedback_submissions",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("idempotency_key", String(80), nullable=False),
    Column("user_sub", String(255), nullable=False),
    Column("user_email", String(320), nullable=False),
    Column("text", Text, nullable=False),
    Column("page_url", String(2048), nullable=False, default=""),
    Column("page_title", String(300), nullable=False, default=""),
    Column("element", Text, nullable=False, default="{}"),
    Column("annotations", Text, nullable=False, default="[]"),
    Column("status", String(32), nullable=False, default="pending"),
    Column("github_issue_number", Integer),
    Column("github_issue_url", String(2048)),
    Column("error_code", String(64)),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("user_sub", "idempotency_key", name="feedback_submission_idem_uq"),
)

attachments = Table(
    "feedback_attachments",
    metadata,
    Column("id", String(36), primary_key=True),
    Column(
        "submission_id",
        String(36),
        ForeignKey("feedback_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("blob_name", String(500), nullable=False, unique=True),
    Column("original_name", String(255), nullable=False),
    Column("content_type", String(120), nullable=False),
    Column("size", Integer, nullable=False),
    Column("sha256", String(64), nullable=False),
    Column("status", String(32), nullable=False, default="stored"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)

_schema_lock = threading.Lock()
_schema_ready = False

SCHEMA_ERRORS = (SQLAlchemyError, OSError, RuntimeError)


def now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_schema() -> None:
    """Create feedback tables lazily and tolerate a concurrent creator."""
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        engine = db.get_engine()
        try:
            metadata.create_all(engine, checkfirst=True)
        except SQLAlchemyError:
            # A concurrent creator can report an already-exists error. Verify both tables before
            # treating it as success; a real outage must still reach the caller as a 503.
            from sqlalchemy import inspect

            existing = set(inspect(engine).get_table_names())
            if not {submissions.name, attachments.name}.issubset(existing):
                raise
        _schema_ready = True
