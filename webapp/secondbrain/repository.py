"""The sole SQL boundary for Second Brain."""
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
import os
import socket
from sqlalchemy import and_, delete, insert, select, update, or_
from sqlalchemy.exc import SQLAlchemyError

import db
from . import schema
from .access import AccessContext


def _id(prefix="sb"):
    return f"{prefix}_{token_urlsafe(12)}"


def _rows(result):
    return [dict(row._mapping) for row in result]

class SourceLimitExceeded(Exception):
    """Raised when a workspace reaches its configured source limit."""


class Repository:
    MAX_JOB_ATTEMPTS = 5
    LEASE_SECONDS = 600

    def __init__(self):
        self.worker_id = f"{socket.gethostname()}:{os.getpid()}:{token_urlsafe(6)}"

    def _engine(self):
        schema.ensure_schema()
        return db.get_engine()

    def member_context(self, subject, workspace_id, email=""):
        with self._engine().connect() as c:
            row = c.execute(select(schema.members).where(and_(schema.members.c.workspace_id == workspace_id, schema.members.c.subject == subject))).first()
            return AccessContext(workspace_id, subject, row.role, row.email or email) if row else None

    def list_workspaces(self, subject):
        with self._engine().connect() as c:
            return _rows(c.execute(select(schema.workspaces, schema.members.c.role).join(schema.members, schema.members.c.workspace_id == schema.workspaces.c.id).where(schema.members.c.subject == subject).order_by(schema.workspaces.c.created_at)))

    def create_workspace(self, subject, email, name):
        wid = _id("ws")
        with self._engine().begin() as c:
            c.execute(insert(schema.workspaces).values(id=wid, name=name, created_by=subject))
            c.execute(insert(schema.members).values(workspace_id=wid, subject=subject, email=email, role="owner"))
            c.execute(insert(schema.audit_events).values(id=_id("audit"), workspace_id=wid, subject=subject, action="workspace.created", target_id=wid))
        return {"id": wid, "name": name, "role": "owner"}

    def list_members(self, ctx):
        with self._engine().connect() as c:
            return _rows(c.execute(select(schema.members).where(schema.members.c.workspace_id == ctx.workspace_id).order_by(schema.members.c.created_at)))

    def accept_invitation(self, subject, email, token):
        with self._engine().begin() as c:
            invitation = c.execute(select(schema.invitations).where(and_(schema.invitations.c.token == token, schema.invitations.c.status == "pending"))).first()
            if not invitation or invitation.email.lower() != email.lower():
                return None
            existing = c.execute(select(schema.members.c.subject).where(and_(schema.members.c.workspace_id == invitation.workspace_id, schema.members.c.subject == subject))).first()
            if not existing:
                c.execute(insert(schema.members).values(workspace_id=invitation.workspace_id, subject=subject, email=email, role=invitation.role))
            c.execute(update(schema.invitations).where(schema.invitations.c.id == invitation.id).values(status="accepted"))
            return {"workspaceId": invitation.workspace_id, "role": invitation.role}

    def invite(self, ctx, email, role):
        invitation = {"id": _id("inv"), "workspace_id": ctx.workspace_id, "email": email.lower(), "role": role, "token": token_urlsafe(32), "created_by": ctx.subject}
        with self._engine().begin() as c:
            c.execute(insert(schema.invitations).values(**invitation))
        # No mail provider is wired yet; the owner must be able to deliver this one-time token
        # through their own trusted channel until invitation email is implemented.
        return invitation

    def source_for_worker(self, source_id, workspace_id):
        with self._engine().connect() as c:
            row = c.execute(select(schema.sources).where(and_(schema.sources.c.id == source_id, schema.sources.c.workspace_id == workspace_id, schema.sources.c.deleted_at.is_(None)))).first()
            return dict(row._mapping) if row else None

    def create_note(self, ctx, title, text, max_sources=None):
        source_id, job_id = _id("src"), _id("job")
        with self._engine().begin() as c:
            if max_sources is not None:
                # Lock the stable workspace row so concurrent note creations cannot both pass
                # the count check when the workspace is at its configured limit.
                c.execute(select(schema.workspaces.c.id).where(schema.workspaces.c.id == ctx.workspace_id).with_for_update()).first()
                count = c.execute(select(schema.sources.c.id).where(and_(schema.sources.c.workspace_id == ctx.workspace_id, schema.sources.c.deleted_at.is_(None)))).fetchall()
                if len(count) >= max_sources:
                    raise SourceLimitExceeded()
            c.execute(insert(schema.sources).values(id=source_id, workspace_id=ctx.workspace_id, kind="note", title=title, status="queued", inline_text=text, created_by=ctx.subject))
            c.execute(insert(schema.ingestion_jobs).values(id=job_id, workspace_id=ctx.workspace_id, source_id=source_id, kind="note", status="queued", attempts=0))
            c.execute(insert(schema.audit_events).values(id=_id("audit"), workspace_id=ctx.workspace_id, subject=ctx.subject, action="source.created", target_id=source_id))
        return {"id": source_id, "jobId": job_id, "status": "queued", "kind": "note", "title": title}

    def list_sources(self, ctx, limit=100):
        with self._engine().connect() as c:
            return _rows(c.execute(select(schema.sources).where(and_(schema.sources.c.workspace_id == ctx.workspace_id, schema.sources.c.deleted_at.is_(None))).order_by(schema.sources.c.created_at.desc()).limit(limit)))

    def get_source(self, ctx, source_id):
        with self._engine().connect() as c:
            row = c.execute(select(schema.sources).where(and_(schema.sources.c.id == source_id, schema.sources.c.workspace_id == ctx.workspace_id, schema.sources.c.deleted_at.is_(None)))).first()
            return dict(row._mapping) if row else None

    def delete_source(self, ctx, source_id):
        with self._engine().begin() as c:
            result = c.execute(update(schema.sources).where(and_(schema.sources.c.id == source_id, schema.sources.c.workspace_id == ctx.workspace_id)).values(deleted_at=datetime.now(timezone.utc), status="deleted"))
            if not result.rowcount:
                return False
            c.execute(insert(schema.audit_events).values(id=_id("audit"), workspace_id=ctx.workspace_id, subject=ctx.subject, action="source.deleted", target_id=source_id))
            return True

    def claim_job(self):
        """Claim one queued job, reclaiming leases abandoned by a dead worker."""
        now = datetime.now(timezone.utc)
        eligible = or_(
            and_(schema.ingestion_jobs.c.status == "queued", schema.ingestion_jobs.c.available_at <= now),
            and_(schema.ingestion_jobs.c.status == "running", schema.ingestion_jobs.c.lease_until < now, schema.ingestion_jobs.c.attempts < self.MAX_JOB_ATTEMPTS),
        )
        with self._engine().begin() as c:
            # A worker that died after its final lease must not create a sixth attempt.
            c.execute(update(schema.ingestion_jobs).where(and_(schema.ingestion_jobs.c.status == "running", schema.ingestion_jobs.c.lease_until < now, schema.ingestion_jobs.c.attempts >= self.MAX_JOB_ATTEMPTS)).values(status="failed", last_error="ingestion lease expired after maximum attempts", lease_until=None, lease_owner=None, updated_at=now))
            row = c.execute(select(schema.ingestion_jobs).where(eligible).order_by(schema.ingestion_jobs.c.created_at).with_for_update(skip_locked=True).limit(1)).first()
            if not row:
                return None
            job = dict(row._mapping)
            attempts = int(job.get("attempts") or 0) + 1
            c.execute(update(schema.ingestion_jobs).where(schema.ingestion_jobs.c.id == job["id"]).values(status="running", attempts=attempts, lease_until=now + timedelta(seconds=self.LEASE_SECONDS), lease_owner=self.worker_id, updated_at=now))
            job["attempts"] = attempts
            job["lease_owner"] = self.worker_id
            return job

    def complete_note_job(self, job, digest, pieces):
        version_id = _id("ver")
        with self._engine().begin() as c:
            active = c.execute(select(schema.ingestion_jobs.c.id).where(and_(schema.ingestion_jobs.c.id == job["id"], schema.ingestion_jobs.c.workspace_id == job["workspace_id"], schema.ingestion_jobs.c.status == "running", schema.ingestion_jobs.c.lease_owner == self.worker_id))).first()
            if not active:
                raise RuntimeError("ingestion lease is no longer owned by this worker")
            previous = c.execute(select(schema.source_versions.c.version).where(schema.source_versions.c.source_id == job["source_id"]).order_by(schema.source_versions.c.version.desc()).limit(1)).scalar()
            version = int(previous or 0) + 1
            c.execute(update(schema.source_versions).where(and_(schema.source_versions.c.source_id == job["source_id"], schema.source_versions.c.current.is_(True))).values(current=False))
            c.execute(insert(schema.source_versions).values(id=version_id, workspace_id=job["workspace_id"], source_id=job["source_id"], version=version, extractor="text-note-v1", status="ready", current=True))
            start = 0
            for ordinal, piece in enumerate(pieces):
                end = start + len(piece)
                c.execute(insert(schema.chunks).values(id=_id("chk"), workspace_id=job["workspace_id"], source_id=job["source_id"], version_id=version_id, ordinal=ordinal, text=piece, token_count=len(piece.split()), char_start=start, char_end=end))
                start = end
            c.execute(update(schema.sources).where(schema.sources.c.id == job["source_id"]).values(status="ready", content_hash=digest))
            c.execute(update(schema.ingestion_jobs).where(schema.ingestion_jobs.c.id == job["id"]).values(status="succeeded", updated_at=datetime.now(timezone.utc), lease_until=None))

    def fail_job(self, job_id, workspace_id, error, permanent=False, lease_owner=None):
        with self._engine().begin() as c:
            now = datetime.now(timezone.utc)
            predicate = and_(schema.ingestion_jobs.c.id == job_id, schema.ingestion_jobs.c.workspace_id == workspace_id)
            if lease_owner:
                predicate = and_(predicate, schema.ingestion_jobs.c.lease_owner == lease_owner, schema.ingestion_jobs.c.status == "running")
            job = c.execute(select(schema.ingestion_jobs.c.attempts).where(predicate)).first()
            if not job:
                return False
            attempts = int(job[0] or 0)
            dead = permanent or attempts >= self.MAX_JOB_ATTEMPTS
            values = {"status": "failed" if dead else "queued", "last_error": str(error)[:1000], "lease_until": None, "lease_owner": None, "available_at": now if dead else now + timedelta(seconds=30), "updated_at": now}
            c.execute(update(schema.ingestion_jobs).where(predicate).values(**values))
            return True

    def jobs(self, ctx, limit=100):
        with self._engine().connect() as c:
            return _rows(c.execute(select(schema.ingestion_jobs).where(schema.ingestion_jobs.c.workspace_id == ctx.workspace_id).order_by(schema.ingestion_jobs.c.created_at.desc()).limit(limit)))

    def lexical_rows(self, ctx, limit=5000):
        with self._engine().connect() as c:
            query = select(schema.chunks.c.id.label("chunk_id"), schema.chunks.c.source_id, schema.chunks.c.ordinal, schema.chunks.c.text, schema.sources.c.title).join(schema.sources, schema.sources.c.id == schema.chunks.c.source_id).join(schema.source_versions, and_(schema.source_versions.c.id == schema.chunks.c.version_id, schema.source_versions.c.current.is_(True))).where(and_(schema.chunks.c.workspace_id == ctx.workspace_id, schema.sources.c.deleted_at.is_(None), schema.sources.c.status == "ready")).limit(limit)
            return _rows(c.execute(query))

    def create_conversation(self, ctx, title="New conversation"):
        cid = _id("conv")
        with self._engine().begin() as c:
            c.execute(insert(schema.conversations).values(id=cid, workspace_id=ctx.workspace_id, subject=ctx.subject, title=title))
        return {"id": cid, "title": title}

    def add_message(self, ctx, conversation_id, role, content):
        mid = _id("msg")
        with self._engine().begin() as c:
            exists = c.execute(select(schema.conversations.c.id).where(and_(schema.conversations.c.id == conversation_id, schema.conversations.c.workspace_id == ctx.workspace_id))).first()
            if not exists:
                return None
            c.execute(insert(schema.messages).values(id=mid, workspace_id=ctx.workspace_id, conversation_id=conversation_id, subject=ctx.subject, role=role, content=content))
        return {"id": mid, "role": role, "content": content}

    def save_retrieval(self, ctx, conversation_id, query, evidence, message_id=None):
        rid = _id("ret")
        with self._engine().begin() as c:
            c.execute(insert(schema.retrieval_runs).values(id=rid, workspace_id=ctx.workspace_id, conversation_id=conversation_id, query=query, result_count=len(evidence)))
            for rank, item in enumerate(evidence, 1):
                c.execute(insert(schema.citations).values(id=_id("cit"), workspace_id=ctx.workspace_id, retrieval_run_id=rid, message_id=message_id, chunk_id=item.chunk_id, quote=item.text[:500], rank=rank))
        return rid

    def messages(self, ctx, conversation_id):
        with self._engine().connect() as c:
            return _rows(c.execute(select(schema.messages).where(and_(schema.messages.c.workspace_id == ctx.workspace_id, schema.messages.c.conversation_id == conversation_id)).order_by(schema.messages.c.created_at)))

    def export_workspace(self, ctx):
        return {"workspace": ctx.workspace_id, "sources": self.list_sources(ctx), "members": self.list_members(ctx)}
