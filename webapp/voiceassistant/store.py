"""Reads and writes for the VoiceAssistant's conversation history.

Every spoken turn is one row. The assistant's memory is simply the last N rows for a conversation,
replayed into the realtime session on the next turn. Input is cleaned here so nothing downstream has
to trust the caller, and every function tolerates the database being unreachable — the app falls
back to a memoryless, unpersisted chat rather than failing.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import delete, insert, select

import db

from .schema import ensure_schema, messages

MAX_CONVERSATION_ID = 64
MAX_TEXT = 4000

# How many rows to hand back when rebuilding a session's memory. Comfortably above the realtime
# client's seed window so it, not this, decides how much history to replay.
HISTORY_LIMIT = 200

ROLES = ("user", "assistant")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def clean_conversation_id(value) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:MAX_CONVERSATION_ID]


def clean_text(value, limit: int = MAX_TEXT) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def _row(record) -> dict:
    return {
        "id": record.id,
        "role": record.role,
        "text": record.text,
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }


def add_message(*, conversation_id: str, role: str, text: str) -> dict:
    """Append one turn and return it. Raises if the role is unknown or the text is empty."""
    conversation_id = clean_conversation_id(conversation_id)
    text = clean_text(text)
    if not conversation_id or role not in ROLES or not text:
        raise ValueError("A conversation id, a known role and non-empty text are required.")

    ensure_schema()
    now = _now()
    with db.get_engine().begin() as conn:
        new_id = conn.execute(
            insert(messages)
            .values(conversation_id=conversation_id, role=role, text=text, created_at=now)
            .returning(messages.c.id)
        ).scalar_one()

    return {"id": new_id, "role": role, "text": text, "created_at": now.isoformat()}


def list_messages(*, conversation_id: str, limit: int = HISTORY_LIMIT) -> list[dict]:
    """The conversation's turns, oldest first."""
    conversation_id = clean_conversation_id(conversation_id)
    if not conversation_id:
        return []

    ensure_schema()
    with db.get_engine().connect() as conn:
        # Take the most recent `limit` rows, then present them oldest-first.
        rows = conn.execute(
            select(messages.c.id, messages.c.role, messages.c.text, messages.c.created_at)
            .where(messages.c.conversation_id == conversation_id)
            .order_by(messages.c.id.desc())
            .limit(max(1, limit))
        ).all()
    return [_row(record) for record in reversed(rows)]


def clear(*, conversation_id: str) -> None:
    """Forget a conversation entirely."""
    conversation_id = clean_conversation_id(conversation_id)
    if not conversation_id:
        return
    ensure_schema()
    with db.get_engine().begin() as conn:
        conn.execute(delete(messages).where(messages.c.conversation_id == conversation_id))
