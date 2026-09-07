"""Durable ingestion worker primitives; run from a separately supervised process."""
import hashlib
import logging
import os
import time
from datetime import datetime, timezone

from sqlalchemy import select, update

from . import schema
from .repository import Repository

log = logging.getLogger(__name__)
CHUNK_CHARS = int(os.getenv("SECONDBRAIN_CHUNK_CHARS", "1200"))


def split_text(text):
    text = " ".join((text or "").split())
    if not text:
        return []
    return [text[i:i + CHUNK_CHARS] for i in range(0, len(text), CHUNK_CHARS)]


def process_job(repo, job):
    source = repo.source_for_worker(job["source_id"], job["workspace_id"])
    if not source:
        raise ValueError("source not found")
    if source["kind"] != "note":
        repo.fail_job(job["id"], job["workspace_id"], "This first release ingests text notes only.", permanent=True, lease_owner=repo.worker_id)
        return
    text = source.get("inline_text") or ""
    if not text.strip():
        repo.fail_job(job["id"], job["workspace_id"], "The note has no text.", permanent=True, lease_owner=repo.worker_id)
        return
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    pieces = split_text(text)
    repo.complete_note_job(job, digest, pieces)


def run_once(repo=None):
    repo = repo or Repository()
    job = repo.claim_job()
    if not job:
        return False
    try:
        process_job(repo, job)
    except Exception as exc:  # worker must keep processing later jobs
        log.exception("secondbrain ingestion job failed")
        repo.fail_job(job["id"], job["workspace_id"], str(exc), permanent=False, lease_owner=repo.worker_id)
    return True


def run_forever():
    repo = Repository()
    interval = float(os.getenv("SECONDBRAIN_WORKER_POLL_SECONDS", "2"))
    while True:
        if not run_once(repo):
            time.sleep(interval)


if __name__ == "__main__":
    run_forever()
