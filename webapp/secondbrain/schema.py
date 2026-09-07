"""Lazy, prefixed Second Brain PostgreSQL schema."""
import threading
from sqlalchemy import Boolean, Column, DateTime, Integer, MetaData, String, Table, Text, UniqueConstraint, text
from sqlalchemy.sql import func

import db

metadata = MetaData()

workspaces = Table("secondbrain_workspaces", metadata,
    Column("id", String(64), primary_key=True), Column("name", String(200), nullable=False),
    Column("created_by", String(255), nullable=False), Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False))
members = Table("secondbrain_members", metadata,
    Column("workspace_id", String(64), nullable=False), Column("subject", String(255), nullable=False),
    Column("email", String(320), nullable=False, server_default=""), Column("role", String(20), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "subject", name="uq_secondbrain_member"))
invitations = Table("secondbrain_invitations", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("email", String(320), nullable=False), Column("role", String(20), nullable=False),
    Column("token", String(128), nullable=False, unique=True), Column("status", String(20), nullable=False, server_default="pending"),
    Column("created_by", String(255), nullable=False), Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False))
upload_sessions = Table("secondbrain_upload_sessions", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("subject", String(255), nullable=False), Column("filename", String(500), nullable=False),
    Column("content_type", String(200), nullable=False), Column("size_bytes", Integer), Column("storage_key", String(1000)),
    Column("status", String(30), nullable=False, server_default="created"),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False))
sources = Table("secondbrain_sources", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("kind", String(30), nullable=False), Column("title", String(500), nullable=False),
    Column("status", String(30), nullable=False, server_default="queued"), Column("inline_text", Text),
    Column("content_hash", String(128)), Column("created_by", String(255), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False), Column("deleted_at", DateTime(timezone=True)))
source_versions = Table("secondbrain_source_versions", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("source_id", String(64), nullable=False), Column("version", Integer, nullable=False),
    Column("extractor", String(100), nullable=False), Column("status", String(30), nullable=False),
    Column("current", Boolean, nullable=False, server_default="true"),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("source_id", "version", name="uq_secondbrain_source_version"))
chunks = Table("secondbrain_chunks", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("source_id", String(64), nullable=False), Column("version_id", String(64), nullable=False),
    Column("ordinal", Integer, nullable=False), Column("text", Text, nullable=False),
    Column("token_count", Integer, nullable=False), Column("char_start", Integer, nullable=False), Column("char_end", Integer, nullable=False))
embedding_models = Table("secondbrain_embedding_models", metadata,
    Column("id", String(64), primary_key=True), Column("name", String(200), nullable=False),
    Column("dimensions", Integer), Column("active", Boolean, nullable=False, server_default="false"))
embeddings = Table("secondbrain_embeddings", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("chunk_id", String(64), nullable=False), Column("model_id", String(64), nullable=False),
    Column("vector_text", Text), UniqueConstraint("chunk_id", "model_id", name="uq_secondbrain_embedding"))
ingestion_jobs = Table("secondbrain_ingestion_jobs", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("source_id", String(64), nullable=False), Column("kind", String(40), nullable=False),
    Column("status", String(30), nullable=False, server_default="queued"), Column("attempts", Integer, nullable=False, server_default="0"),
    Column("available_at", DateTime(timezone=True), server_default=func.now(), nullable=False), Column("lease_until", DateTime(timezone=True)),
    Column("lease_owner", String(128)),
    Column("last_error", Text), Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False), Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False))
conversations = Table("secondbrain_conversations", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("subject", String(255), nullable=False), Column("title", String(300), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False))
messages = Table("secondbrain_messages", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("conversation_id", String(64), nullable=False), Column("subject", String(255), nullable=False),
    Column("role", String(20), nullable=False), Column("content", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False))
retrieval_runs = Table("secondbrain_retrieval_runs", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("conversation_id", String(64)), Column("query", Text, nullable=False), Column("result_count", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False))
citations = Table("secondbrain_citations", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("retrieval_run_id", String(64), nullable=False), Column("message_id", String(64)), Column("chunk_id", String(64), nullable=False),
    Column("quote", Text, nullable=False), Column("rank", Integer, nullable=False))
audit_events = Table("secondbrain_audit_events", metadata,
    Column("id", String(64), primary_key=True), Column("workspace_id", String(64), nullable=False),
    Column("subject", String(255), nullable=False), Column("action", String(100), nullable=False), Column("target_id", String(64)),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False))

_tables = [workspaces, members, invitations, upload_sessions, sources, source_versions, chunks, embedding_models, embeddings,
           ingestion_jobs, conversations, messages, retrieval_runs, citations, audit_events]
_lock = threading.Lock()
_ready = False


def ensure_schema():
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        engine = db.get_engine()
        metadata.create_all(engine, tables=_tables, checkfirst=True)
        # ``create_all`` does not alter tables that existed before a release added a column.
        # Keep these two additive migrations here so a rolling deploy can use the new lease and
        # current-version semantics without requiring a manual database migration step.
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE secondbrain_source_versions ADD COLUMN IF NOT EXISTS current BOOLEAN NOT NULL DEFAULT TRUE"))
            connection.execute(text("UPDATE secondbrain_source_versions AS version_row SET current = (version = (SELECT MAX(latest.version) FROM secondbrain_source_versions AS latest WHERE latest.source_id = version_row.source_id))"))
            connection.execute(text("ALTER TABLE secondbrain_ingestion_jobs ADD COLUMN IF NOT EXISTS lease_owner VARCHAR(128)"))
        _ready = True
