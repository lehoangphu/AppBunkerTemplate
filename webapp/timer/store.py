"""Reading and writing saved chains.

There are two query surfaces, and the difference between them is the whole of Timer's sharing model:

* **Yours** — :func:`list_chains`, scoped to one owner. These are the chains that owner may edit,
  overwrite and delete.
* **Explore** — :func:`list_public_chains`, every chain anyone has saved. It is a read-only view:
  nothing here can be written through, because both :func:`save_chain` and :func:`delete_chain`
  carry the owner in their WHERE clause rather than trusting a chain id.

Saving is an **upsert keyed on (owner, name)** so pressing Save twice with the same name updates the
chain the user is looking at instead of quietly filling their list with duplicates — which is what
"save this layout so I can reopen it later" means in practice. It is also what makes "use someone
else's chain" safe: loading a chain from Explore and saving it writes a *new* row under the person
who saved it, and can never touch the original.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, insert, select, update

import db

from . import schema

# The ceilings a chain is held to. They exist so one client cannot write a row big enough to hurt
# every later read of that owner's list; the front end enforces the same numbers for a clean error.
MAX_STEPS = 60
MAX_SECONDS = 24 * 3600 - 1
MAX_NAME = 120
MAX_LABEL = 80
# The introduction is spoken, so its ceiling is a length someone would sit and listen to: 2000
# characters is roughly three minutes of speech at the rate the page reads it.
MAX_INTRO = 2000
# A *timer's* own introduction is shorter, and deliberately so: the chain's is a welcome someone
# sits and listens to before anything runs, while a timer's opens a countdown that is already
# running, so a passage longer than about a minute would still be being read when the timer it
# introduces has finished. 500 characters is roughly that minute at the rate it is read.
MAX_STEP_INTRO = 500
# How many chains Explore returns. Explore is "everything in the system", which is unbounded by
# definition, so it is bounded here rather than in the client: one oversized response would cost
# every visitor the page's first paint, and nobody scrolls two hundred cards.
MAX_PUBLIC = 200


def _now() -> datetime:
    return datetime.now(timezone.utc)


def display_owner(email: str) -> str:
    """The name shown beside a chain in Explore.

    Only the part before the ``@`` is published. Explore is visible to anyone who opens the app,
    including signed-out visitors, and a full address on a public page is a mailable address — the
    point of the credit is "who made this", which the local part answers on its own.
    """
    if not isinstance(email, str):
        return ""
    return email.split("@", 1)[0][:64]


def _clean_text(value, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def clean_steps(raw) -> list[dict]:
    """Normalise a client's steps into what is stored, dropping anything unusable.

    Returns ``[]`` when nothing survives, which the caller treats as an invalid chain — a saved
    chain with no steps could never be run, so it is a client bug rather than an empty state.
    """
    if not isinstance(raw, list):
        return []
    steps: list[dict] = []
    for item in raw[:MAX_STEPS]:
        if not isinstance(item, dict):
            continue
        try:
            seconds = int(item.get("seconds", 0))
        except (TypeError, ValueError):
            continue
        if seconds <= 0:
            continue
        steps.append({
            "label": _clean_text(item.get("label", ""), MAX_LABEL),
            "intro": _clean_text(item.get("intro", ""), MAX_STEP_INTRO),
            "seconds": min(seconds, MAX_SECONDS),
        })
    return steps


def clean_intro(raw) -> str:
    """Normalise the spoken introduction: text only, trimmed, and bounded."""
    return _clean_text(raw, MAX_INTRO)


def _row_to_chain(row, viewer: str = "") -> dict:
    try:
        steps = json.loads(row.steps)
    except (TypeError, ValueError):
        steps = []
    return {
        "id": row.chain_id,
        "name": row.name,
        "purpose": row.purpose,
        "intro": row.intro or "",
        "steps": steps if isinstance(steps, list) else [],
        "owner": display_owner(row.owner_email),
        # Whether the person looking at this row may edit it. The client uses it to decide which
        # buttons a card gets; the server never trusts it back, so it is a hint, not a permission.
        "mine": bool(viewer) and row.owner_email == viewer,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def list_chains(owner: str) -> list[dict]:
    """Every chain that owner saved, most recently updated first."""
    schema.ensure_schema()
    statement = (
        select(schema.chains)
        .where(schema.chains.c.owner_email == owner)
        .order_by(schema.chains.c.updated_at.desc())
    )
    with db.get_engine().connect() as connection:
        return [_row_to_chain(row, owner) for row in connection.execute(statement)]


def list_public_chains(viewer: str = "") -> list[dict]:
    """Every chain in the system, most recently updated first — what Explore shows.

    ``viewer`` only decides which rows come back marked ``mine``; it never filters. A signed-out
    visitor sees the same chains as everyone else, which is the point of the section.
    """
    schema.ensure_schema()
    statement = (
        select(schema.chains)
        .order_by(schema.chains.c.updated_at.desc())
        .limit(MAX_PUBLIC)
    )
    with db.get_engine().connect() as connection:
        return [_row_to_chain(row, viewer) for row in connection.execute(statement)]


def save_chain(owner: str, name: str, purpose: str, steps: list[dict], intro: str = "") -> dict:
    """Insert the chain, or update the owner's existing chain of the same name."""
    schema.ensure_schema()
    now = _now()
    payload = json.dumps(steps, ensure_ascii=False)
    with db.get_engine().begin() as connection:
        existing = connection.execute(
            select(schema.chains.c.chain_id, schema.chains.c.created_at).where(
                schema.chains.c.owner_email == owner,
                schema.chains.c.name == name,
            )
        ).first()
        if existing is not None:
            connection.execute(
                update(schema.chains)
                .where(schema.chains.c.chain_id == existing.chain_id)
                .values(purpose=purpose, intro=intro, steps=payload, updated_at=now)
            )
            chain_id = existing.chain_id
            created_at = existing.created_at
        else:
            chain_id = uuid.uuid4().hex
            created_at = now
            connection.execute(
                insert(schema.chains).values(
                    chain_id=chain_id,
                    owner_email=owner,
                    name=name,
                    purpose=purpose,
                    intro=intro,
                    steps=payload,
                    created_at=now,
                    updated_at=now,
                )
            )
    return {
        "id": chain_id,
        "name": name,
        "purpose": purpose,
        "intro": intro,
        "steps": steps,
        "owner": display_owner(owner),
        "mine": True,
        "createdAt": created_at.isoformat() if created_at else None,
        "updatedAt": now.isoformat(),
    }


def delete_chain(owner: str, chain_id: str) -> bool:
    """Delete one of that owner's chains. False when it was not theirs, or never existed.

    The owner is part of the WHERE clause rather than checked first, so there is no window in which
    a chain could change hands between the check and the delete.
    """
    schema.ensure_schema()
    statement = delete(schema.chains).where(
        schema.chains.c.chain_id == chain_id,
        schema.chains.c.owner_email == owner,
    )
    with db.get_engine().begin() as connection:
        return connection.execute(statement).rowcount > 0
