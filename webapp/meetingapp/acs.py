"""Azure Communication Services: identities, tokens and 1:1 chat threads, across a pool of resources.

This is the machinery behind MeetingApp's *real* chat and calling. Every signed-in person is mapped,
once per ACS resource, to a stable ACS communication user (keyed by their Google ``sub``). Messaging
is proxied through the server (the browser polls Flask, which calls ACS with the sender's minted
token) because the ``@azure/communication-chat`` browser SDK does not load cleanly from a CDN in this
no-build app; voice calling, which has no server-side SDK, runs in the browser with a short-lived
token scoped to ``voip`` (plus ``chat``). The access **key** never leaves the server — only minted
tokens do, exactly like the Translator hands the browser a Speech token rather than the key.

Threads are 1:1 and deduplicated: a conversation between two people is created once and reused, keyed
by a ``pair_key`` (their two subs, sorted). The ACS chat thread itself is created server-side with the
creator's freshly minted token, and both participants are added, so either person can open the same
thread and see the history.

**Failover is not a connection-string swap, and that is the whole design of this module.** ACS
identities and chat threads are *resource-scoped*: a user id minted on one resource is a 401 on any
other, and a thread id created on one does not exist on any other. So moving to the backup while
still handing out ids minted on the primary would not degrade — it would break, silently and
confusingly. Instead :mod:`acs_pool` chooses the resource, the database records **which resource**
every identity and thread belongs to, and the two rules below keep that honest:

* **A logical unit runs entirely on one resource.** Anything that needs two identities to be able to
  see each other — creating a thread, placing a call — resolves both inside a single
  :meth:`acs_pool.Pool.run`, so a failover retries the whole unit rather than leaving the two halves
  on different resources.
* **An existing thread is pinned to the resource that created it.** Reading or writing it uses
  :meth:`acs_pool.Pool.run_on` with no failover, because retrying elsewhere would turn a plain
  outage into a 404 about a thread the user can plainly see.

Failing over therefore mints a fresh identity on the backup, and conversations started there are
separate from the ones on the primary. That is the only behaviour that can work, and it is
reversible: when the primary answers again the pool prefers it, and the original identities and
threads — which were never deleted — come back.

Everything degrades the house way. With no connection string configured at all the whole feature
reports unavailable and callers get an explanatory empty state; the database being unreachable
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

import acs_pool
import db

from .schema import acs_users, ensure_schema, people, thread_members, threads

# get_engine() raises RuntimeError when nothing is configured — an ordinary state, not a bug — so it
# is caught alongside the Azure and OS errors. A missing dependency must degrade, never 500.
# acs_pool.NotConfigured is a RuntimeError, so "no ACS resource at all" lands here too.
ACS_ERRORS = (AzureError, SQLAlchemyError, OSError, RuntimeError, ValueError)

CONNECTION_ENV = "COMMUNICATION_SERVICES_CONNECTION_STRING"
BACKUP_CONNECTION_ENV = "COMMUNICATION_SERVICES_BACKUP_CONNECTION_STRING"

# chat for messaging, voip for 1:1 voice calls — the token carries both so one mint serves both.
TOKEN_SCOPES = [CommunicationTokenScope.CHAT, CommunicationTokenScope.VOIP]

_lock = threading.Lock()
_pool: acs_pool.Pool | None = None
_clients: dict[str, CommunicationIdentityClient] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def pool() -> acs_pool.Pool:
    """The process-wide ACS pool, built once.

    Cached deliberately: the pool remembers which resources have recently failed, and a pool rebuilt
    per request would forget that and re-probe a dead resource on every call.
    """
    global _pool
    if _pool is not None:
        return _pool
    with _lock:
        if _pool is None:
            _pool = acs_pool.Pool(
                "meetingapp",
                acs_pool.from_env(CONNECTION_ENV, BACKUP_CONNECTION_ENV),
            )
        return _pool


def is_configured() -> bool:
    """True when at least one ACS resource is present, so chat and calling can operate."""
    return bool(os.environ.get(CONNECTION_ENV) or os.environ.get(BACKUP_CONNECTION_ENV))


def primary_resource_name() -> str:
    """The name of the first-choice resource, or ``""``. Used to backfill pre-failover rows."""
    resources = pool().all_resources()
    return resources[0].name if resources else ""


def endpoint() -> str:
    """The endpoint of the resource that would be tried first. Makes no network call."""
    preferred = pool().preferred()
    return preferred.endpoint if preferred else ""


def resource_status() -> list[dict]:
    """Per-resource health, for the app's config endpoint."""
    return acs_pool.status(pool())


def _client_for(resource: acs_pool.Resource) -> CommunicationIdentityClient:
    """The identity client for one resource, cached per resource name."""
    existing = _clients.get(resource.name)
    if existing is not None:
        return existing
    with _lock:
        existing = _clients.get(resource.name)
        if existing is None:
            existing = CommunicationIdentityClient.from_connection_string(
                resource.connection, **acs_pool.client_kwargs()
            )
            _clients[resource.name] = existing
        return existing


def _sub_from_directory_id(directory_id: str) -> str:
    """Directory ids are ``g-<sub>``; recover the bare Google ``sub``."""
    return directory_id[2:] if directory_id.startswith("g-") else directory_id


def _identity_on(resource: acs_pool.Resource, google_sub: str) -> str:
    """Return this person's ACS user id **on this resource**, minting it on first use.

    Idempotent and race-tolerant: two concurrent callers may both create an ACS identity, but the
    unique ``(google_sub, resource)`` key means only one is stored; the other becomes an unused
    orphan and the winning id is returned to both.
    """
    ensure_schema()
    engine = db.get_engine()
    with engine.begin() as connection:
        row = connection.execute(
            select(acs_users.c.acs_user_id).where(
                (acs_users.c.google_sub == google_sub) & (acs_users.c.resource == resource.name)
            )
        ).first()
        if row:
            return row.acs_user_id

    acs_user_id = _client_for(resource).create_user().properties["id"]

    with engine.begin() as connection:
        connection.execute(
            pg_insert(acs_users)
            .values(
                google_sub=google_sub,
                resource=resource.name,
                acs_user_id=acs_user_id,
                created_at=_now(),
            )
            .on_conflict_do_nothing(index_elements=["google_sub", "resource"])
        )
        # Re-read so a concurrent creator's id wins consistently for everyone.
        stored = connection.execute(
            select(acs_users.c.acs_user_id).where(
                (acs_users.c.google_sub == google_sub) & (acs_users.c.resource == resource.name)
            )
        ).first()
    return stored.acs_user_id if stored else acs_user_id


def get_or_create_identity(google_sub: str) -> str:
    """Return the ACS user id for a person on whichever resource is currently answering.

    Used to address someone for a call. The caller's own token comes from :func:`issue_token`, which
    starts from the same preferred resource, so the two agree unless a failover happens in between —
    seconds apart, and self-correcting on the next token refresh.
    """
    if not google_sub:
        raise ValueError("google_sub required")
    value, _resource = pool().run(lambda resource: _identity_on(resource, google_sub))
    return value


def issue_token(google_sub: str) -> dict:
    """Mint a short-lived ACS token (chat + voip) for a person's identity.

    Returns ``{userId, token, expiresOn, endpoint, resource}`` — the browser uses ``userId``/``token``
    to construct an ACS credential and ``endpoint`` to reach the resource. ``endpoint`` is the one
    that actually minted the token, not a fixed configured value: a token is only valid against its
    own resource, so shipping the pair together is what makes failover invisible to the client.
    """
    if not google_sub:
        raise ValueError("google_sub required")

    def operation(resource: acs_pool.Resource) -> dict:
        acs_user_id = _identity_on(resource, google_sub)
        result = _client_for(resource).get_token(
            CommunicationUserIdentifier(acs_user_id), TOKEN_SCOPES
        )
        expires_on = result.expires_on
        if hasattr(expires_on, "isoformat"):
            expires_on = expires_on.isoformat()
        return {
            "userId": acs_user_id,
            "token": result.token,
            "expiresOn": str(expires_on),
            "endpoint": resource.endpoint,
            "resource": resource.name,
        }

    value, _resource = pool().run(operation)
    return value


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
    so either person opens the same thread. Deduplicated on ``(resource, pair_key)`` — a second
    concurrent create leaves an unused orphan ACS thread and returns the winning stored thread.

    Both identities and the thread are resolved inside one failover attempt, so a mid-operation
    failover retries the whole unit rather than leaving the two participants on different resources,
    where they could not see each other.

    Returns ``{threadId, topic, other}`` where ``other`` is the directory summary of the counterpart.
    """
    other_sub = _sub_from_directory_id(other_directory_id)
    if not other_sub or other_sub == me_sub:
        # Raised before entering the pool: a bad target is the caller's error, and retrying it on
        # the backup would only reach the same conclusion twice.
        raise ValueError("invalid chat target")

    ensure_schema()
    engine = db.get_engine()
    pair = _pair_key(me_sub, other_sub)

    def operation(resource: acs_pool.Resource) -> dict:
        with engine.begin() as connection:
            existing = connection.execute(
                select(threads.c.thread_id, threads.c.topic).where(
                    (threads.c.pair_key == pair) & (threads.c.resource == resource.name)
                )
            ).first()
            if existing:
                return {
                    "threadId": existing.thread_id,
                    "topic": existing.topic or "",
                    "other": _person_summary(connection, other_sub),
                }

        my_acs = _identity_on(resource, me_sub)
        other_acs = _identity_on(resource, other_sub)

        with engine.begin() as connection:
            me_summary = _person_summary(connection, me_sub)
            other_summary = _person_summary(connection, other_sub)

        my_token = _client_for(resource).get_token(
            CommunicationUserIdentifier(my_acs), TOKEN_SCOPES
        ).token
        chat_client = ChatClient(
            resource.endpoint,
            CommunicationTokenCredential(my_token),
            **acs_pool.client_kwargs(),
        )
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
                    resource=resource.name,
                    topic=topic,
                    created_by=me_sub,
                    created_at=now,
                )
                .on_conflict_do_nothing(index_elements=["resource", "pair_key"])
            )
            winner = connection.execute(
                select(threads.c.thread_id, threads.c.topic).where(
                    (threads.c.pair_key == pair) & (threads.c.resource == resource.name)
                )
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

    value, _resource = pool().run(operation)
    return value


def list_threads(me_sub: str) -> list[dict]:
    """List the caller's 1:1 threads, newest first, each with the counterpart's directory summary.

    A pure database read — no ACS call, so it works during an outage. Threads belonging to a resource
    that is no longer configured are omitted rather than listed as entries that cannot be opened.
    """
    ensure_schema()
    configured = pool().names()
    engine = db.get_engine()
    with engine.begin() as connection:
        mine = connection.execute(
            select(thread_members.c.thread_id).where(thread_members.c.google_sub == me_sub)
        ).all()
        thread_ids = [r.thread_id for r in mine]
        if not thread_ids:
            return []
        rows = connection.execute(
            select(threads.c.thread_id, threads.c.topic, threads.c.created_at, threads.c.resource)
            .where(threads.c.thread_id.in_(thread_ids))
            .order_by(threads.c.created_at.desc())
        ).all()
        out = []
        for row in rows:
            if configured and (row.resource or "") not in configured:
                continue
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


def _thread_resource(thread_id: str) -> acs_pool.Resource:
    """The resource a thread lives on. Raises if it is no longer configured.

    A thread exists on exactly one ACS resource, so this is a lookup, not a choice — see the module
    docstring on why an existing thread is never failed over.
    """
    engine = db.get_engine()
    with engine.begin() as connection:
        row = connection.execute(
            select(threads.c.resource).where(threads.c.thread_id == thread_id)
        ).first()
    name = (row.resource if row else "") or primary_resource_name()
    resource = pool().by_name(name)
    if resource is None:
        raise acs_pool.NotConfigured(f"thread lives on unconfigured ACS resource {name!r}")
    return resource


def _thread_client_for(me_sub: str, thread_id: str):
    """A ChatThreadClient authenticated as the caller, after verifying they belong to the thread."""
    ensure_schema()
    engine = db.get_engine()
    with engine.begin() as connection:
        if not _is_member(connection, thread_id, me_sub):
            raise PermissionError("not a member of this thread")

    resource = _thread_resource(thread_id)

    def operation(res: acs_pool.Resource):
        my_acs = _identity_on(res, me_sub)
        my_token = _client_for(res).get_token(
            CommunicationUserIdentifier(my_acs), TOKEN_SCOPES
        ).token
        chat = ChatClient(
            res.endpoint, CommunicationTokenCredential(my_token), **acs_pool.client_kwargs()
        )
        return chat.get_chat_thread_client(thread_id), my_acs

    return pool().run_on(resource, operation)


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
    body = (content or "").strip()
    if not body:
        raise ValueError("empty message")
    thread_client, _ = _thread_client_for(me_sub, thread_id)
    result = thread_client.send_message(
        content=body,
        sender_display_name=display_name or "You",
        chat_message_type=ChatMessageType.TEXT,
    )
    return {"id": result.id}
