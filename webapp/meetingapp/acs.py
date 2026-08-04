"""Azure Communication Services: identities, tokens and 1:1 chat threads.

This is the machinery behind MeetingApp's *real* chat and calling. Every signed-in person is mapped,
once, to a stable ACS communication user (keyed by their Google ``sub``). Messaging is proxied through
the server (the browser polls Flask, which calls ACS with the sender's minted token) because the
``@azure/communication-chat`` browser SDK does not load cleanly from a CDN in this no-build app; voice
calling, which has no server-side SDK, runs in the browser with a short-lived token scoped to ``voip``
(plus ``chat``). The access **key** never leaves the server — only minted tokens do, exactly like the
Translator hands the browser a Speech token rather than the key.

Threads are 1:1 and deduplicated: a conversation between two people is created once and reused, keyed
by a ``pair_key`` (their two subs, sorted). The ACS chat thread itself is created server-side with the
creator's freshly minted token, and both participants are added, so either person can open the same
thread and see the history.

Everything degrades the house way. ``COMMUNICATION_SERVICES_CONNECTION_STRING`` unset -> the whole
feature reports unavailable and callers get an explanatory empty state; the database being unreachable
(which surfaces as ``RuntimeError`` from :func:`db.get_engine`) is caught alongside the Azure and OS
errors so a missing dependency never turns into a 500.
"""

from __future__ import annotations

import os
import threading
from datetime import datetime, timezone

from azure.communication.chat import (
    ChatClient,
    ChatMessageType,
    ChatParticipant,
    CommunicationTokenCredential,
)
from azure.communication.identity import (
    CommunicationIdentityClient,
    CommunicationUserIdentifier,
    CommunicationTokenScope,
)
from azure.core.exceptions import AzureError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

import db

from .schema import acs_users, ensure_schema, people, thread_members, threads

# get_engine() raises RuntimeError when nothing is configured — an ordinary state, not a bug — so it
# is caught alongside the Azure and OS errors. A missing dependency must degrade, never 500.
ACS_ERRORS = (AzureError, SQLAlchemyError, OSError, RuntimeError, ValueError)

CONNECTION_ENV = "COMMUNICATION_SERVICES_CONNECTION_STRING"

# chat for messaging, voip for 1:1 voice calls — the token carries both so one mint serves both.
TOKEN_SCOPES = [CommunicationTokenScope.CHAT, CommunicationTokenScope.VOIP]

_lock = threading.Lock()
_client: CommunicationIdentityClient | None = None
_endpoint: str = ""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_connection_string(conn: str) -> tuple[str, str]:
    """Return ``(endpoint, access_key)`` from a ``key=value;`` ACS connection string."""
    parts = dict(
        piece.split("=", 1) for piece in conn.split(";") if "=" in piece
    )
    endpoint = (parts.get("endpoint") or "").rstrip("/")
    access_key = parts.get("accesskey") or ""
    if not endpoint or not access_key:
        raise ValueError("ACS connection string missing endpoint or accesskey")
    return endpoint, access_key


def is_configured() -> bool:
    """True when the ACS connection string is present, so chat and calling can operate."""
    return bool(os.environ.get(CONNECTION_ENV))


def endpoint() -> str:
    """The ACS resource endpoint (``https://<res>.communication.azure.com``), or ``""``."""
    _ensure_client()
    return _endpoint


def _ensure_client() -> CommunicationIdentityClient:
    global _client, _endpoint
    if _client is not None:
        return _client
    with _lock:
        if _client is not None:
            return _client
        conn = os.environ.get(CONNECTION_ENV)
        if not conn:
            raise RuntimeError("ACS is not configured")
        _endpoint, _ = _parse_connection_string(conn)
        _client = CommunicationIdentityClient.from_connection_string(conn)
        return _client


def _sub_from_directory_id(directory_id: str) -> str:
    """Directory ids are ``g-<sub>``; recover the bare Google ``sub``."""
    return directory_id[2:] if directory_id.startswith("g-") else directory_id


def get_or_create_identity(google_sub: str) -> str:
    """Return the stable ACS user id for a person, minting and remembering it on first use.

    Idempotent and race-tolerant: two concurrent callers may both create an ACS identity, but the
    unique ``google_sub`` key means only one is stored; the other becomes an unused orphan and the
    winning id is returned to both.
    """
    if not google_sub:
        raise ValueError("google_sub required")
    ensure_schema()
    engine = db.get_engine()
    with engine.begin() as connection:
        row = connection.execute(
            select(acs_users.c.acs_user_id).where(acs_users.c.google_sub == google_sub)
        ).first()
        if row:
            return row.acs_user_id

    client = _ensure_client()
    acs_user_id = client.create_user().properties["id"]

    with engine.begin() as connection:
        connection.execute(
            pg_insert(acs_users)
            .values(google_sub=google_sub, acs_user_id=acs_user_id, created_at=_now())
            .on_conflict_do_nothing(index_elements=["google_sub"])
        )
        # Re-read so a concurrent creator's id wins consistently for everyone.
        stored = connection.execute(
            select(acs_users.c.acs_user_id).where(acs_users.c.google_sub == google_sub)
        ).first()
    return stored.acs_user_id if stored else acs_user_id


def issue_token(google_sub: str) -> dict:
    """Mint a short-lived ACS token (chat + voip) for a person's identity.

    Returns ``{userId, token, expiresOn, endpoint}`` — the browser uses ``userId``/``token`` to
    construct an ACS credential and ``endpoint`` to reach the resource.
    """
    acs_user_id = get_or_create_identity(google_sub)
    client = _ensure_client()
    result = client.get_token(CommunicationUserIdentifier(acs_user_id), TOKEN_SCOPES)
    expires_on = result.expires_on
    if hasattr(expires_on, "isoformat"):
        expires_on = expires_on.isoformat()
    return {
        "userId": acs_user_id,
        "token": result.token,
        "expiresOn": str(expires_on),
        "endpoint": endpoint(),
    }


def _pair_key(sub_a: str, sub_b: str) -> str:
    return "|".join(sorted([sub_a, sub_b]))


def _person_summary(connection, google_sub: str) -> dict:
    row = connection.execute(
        select(people).where(people.c.google_sub == google_sub)
    ).first()
    if not row:
        return {"id": f"g-{google_sub}", "name": "", "email": "", "picture": ""}
    return {
        "id": row.id,
        "name": row.name,
        "email": row.email,
        "picture": row.picture_url or "",
    }


def get_or_create_thread(me_sub: str, other_directory_id: str) -> dict:
    """Find or create the 1:1 chat thread between the caller and another directory person.

    The ACS thread is created server-side with the caller's minted token and both participants added,
    so either person opens the same thread. Deduplicated on ``pair_key`` — a second concurrent create
    leaves an unused orphan ACS thread and returns the winning stored thread.

    Returns ``{threadId, topic, other}`` where ``other`` is the directory summary of the counterpart.
    """
    other_sub = _sub_from_directory_id(other_directory_id)
    if not other_sub or other_sub == me_sub:
        raise ValueError("invalid chat target")

    ensure_schema()
    engine = db.get_engine()
    pair = _pair_key(me_sub, other_sub)

    with engine.begin() as connection:
        existing = connection.execute(
            select(threads.c.thread_id, threads.c.topic).where(threads.c.pair_key == pair)
        ).first()
        if existing:
            return {
                "threadId": existing.thread_id,
                "topic": existing.topic or "",
                "other": _person_summary(connection, other_sub),
            }

    # Ensure both identities, then create the ACS thread as the caller.
    my_acs = get_or_create_identity(me_sub)
    other_acs = get_or_create_identity(other_sub)

    with engine.begin() as connection:
        me_summary = _person_summary(connection, me_sub)
        other_summary = _person_summary(connection, other_sub)

    client = _ensure_client()
    my_token = client.get_token(CommunicationUserIdentifier(my_acs), TOKEN_SCOPES).token
    chat_client = ChatClient(endpoint(), CommunicationTokenCredential(my_token))
    topic = other_summary.get("name") or other_summary.get("email") or "Chat"
    create = chat_client.create_chat_thread(
        topic,
        thread_participants=[
            ChatParticipant(
                identifier=CommunicationUserIdentifier(my_acs),
                display_name=me_summary.get("name") or me_summary.get("email") or "You",
            ),
            ChatParticipant(
                identifier=CommunicationUserIdentifier(other_acs),
                display_name=other_summary.get("name") or other_summary.get("email") or "",
            ),
        ],
    )
    thread_id = create.chat_thread.id

    now = _now()
    with engine.begin() as connection:
        connection.execute(
            pg_insert(threads)
            .values(
                thread_id=thread_id,
                pair_key=pair,
                topic=topic,
                created_by=me_sub,
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=["pair_key"])
        )
        winner = connection.execute(
            select(threads.c.thread_id, threads.c.topic).where(threads.c.pair_key == pair)
        ).first()
        won_thread_id = winner.thread_id if winner else thread_id
        for sub in (me_sub, other_sub):
            connection.execute(
                pg_insert(thread_members)
                .values(thread_id=won_thread_id, google_sub=sub)
                .on_conflict_do_nothing(index_elements=["thread_id", "google_sub"])
            )
        result_topic = winner.topic if winner else topic

    return {"threadId": won_thread_id, "topic": result_topic or "", "other": other_summary}


def list_threads(me_sub: str) -> list[dict]:
    """List the caller's 1:1 threads, newest first, each with the counterpart's directory summary."""
    ensure_schema()
    engine = db.get_engine()
    with engine.begin() as connection:
        mine = connection.execute(
            select(thread_members.c.thread_id).where(thread_members.c.google_sub == me_sub)
        ).all()
        thread_ids = [r.thread_id for r in mine]
        if not thread_ids:
            return []
        rows = connection.execute(
            select(threads.c.thread_id, threads.c.topic, threads.c.created_at)
            .where(threads.c.thread_id.in_(thread_ids))
            .order_by(threads.c.created_at.desc())
        ).all()
        out = []
        for row in rows:
            others = connection.execute(
                select(thread_members.c.google_sub).where(
                    (thread_members.c.thread_id == row.thread_id)
                    & (thread_members.c.google_sub != me_sub)
                )
            ).all()
            other_sub = others[0].google_sub if others else me_sub
            out.append(
                {
                    "threadId": row.thread_id,
                    "topic": row.topic or "",
                    "other": _person_summary(connection, other_sub),
                }
            )
    return out


def _is_member(connection, thread_id: str, me_sub: str) -> bool:
    return connection.execute(
        select(thread_members.c.google_sub).where(
            (thread_members.c.thread_id == thread_id)
            & (thread_members.c.google_sub == me_sub)
        )
    ).first() is not None


def _thread_client_for(me_sub: str, thread_id: str):
    """A ChatThreadClient authenticated as the caller, after verifying they belong to the thread."""
    ensure_schema()
    engine = db.get_engine()
    with engine.begin() as connection:
        if not _is_member(connection, thread_id, me_sub):
            raise PermissionError("not a member of this thread")
    my_acs = get_or_create_identity(me_sub)
    client = _ensure_client()
    my_token = client.get_token(CommunicationUserIdentifier(my_acs), TOKEN_SCOPES).token
    chat = ChatClient(endpoint(), CommunicationTokenCredential(my_token))
    return chat.get_chat_thread_client(thread_id), my_acs


def list_messages(me_sub: str, thread_id: str) -> list[dict]:
    """Return the thread's text messages oldest-first, each flagged ``mine`` for the caller.

    Raises :class:`PermissionError` if the caller is not a member of the thread.
    """
    thread_client, my_acs = _thread_client_for(me_sub, thread_id)
    out = []
    for msg in thread_client.list_messages(results_per_page=100):
        if msg.type != ChatMessageType.TEXT:
            continue
        sender = getattr(msg.sender, "properties", {}).get("id") if msg.sender else ""
        created = msg.created_on.isoformat() if getattr(msg, "created_on", None) else ""
        out.append(
            {
                "id": msg.id,
                "content": (msg.content.message if msg.content else "") or "",
                "senderId": sender or "",
                "senderDisplayName": msg.sender_display_name or "",
                "createdOn": created,
                "mine": bool(sender) and sender == my_acs,
            }
        )
    out.sort(key=lambda m: m["id"])  # ACS message ids are monotonic timestamps -> chronological
    return out


def send_message(me_sub: str, thread_id: str, content: str, display_name: str = "") -> dict:
    """Send a text message to the thread as the caller. Returns ``{id}``.

    Raises :class:`PermissionError` if the caller is not a member of the thread, and ``ValueError``
    on empty content.
    """
    text = (content or "").strip()
    if not text:
        raise ValueError("empty message")
    thread_client, _ = _thread_client_for(me_sub, thread_id)
    result = thread_client.send_message(
        content=text,
        sender_display_name=display_name or "You",
        chat_message_type=ChatMessageType.TEXT,
    )
    return {"id": result.id}
