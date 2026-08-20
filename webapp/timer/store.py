"""Reading and writing saved chains.

There are two query surfaces, and the difference between them is the whole of Timer's sharing model:

* **Yours** — :func:`list_chains`, scoped to one owner. These are the chains that owner may edit,
  overwrite and delete.
* **Explore** — :func:`list_public_chains`, every chain anyone has saved. It is a read-only view:
  nothing here can be written through, because both :func:`save_chain` and :func:`delete_chain`
  carry the owner in their WHERE clause rather than trusting a chain id.

Explore is ordered either way round: **latest** (most recently updated first, the default) or
**popular**. Popularity is counted from :func:`record_load` — one row per time a chain was loaded
*from Explore* — so it measures the only thing the server can actually see somebody do with
somebody else's chain. Loading your own chain from **Yours** is not counted: that is a person
reopening their own work, and counting it would let an owner rank their own chain by pressing a
button.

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

from sqlalchemy import delete, func, insert, select, update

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
# The closing sound a timer plays as it runs out. It is stored as an **id**, not a file or a
# frequency, because the sounds are synthesised in the browser — the server's only job is to carry
# the choice back unchanged, and an id it does not recognise is a client from a newer or older
# deployment rather than an error worth rejecting a whole chain over.
SOUNDS = ("none", "temple", "bowl", "handbell", "chime", "beep")
DEFAULT_SOUND = "temple"

# The closing words shown and spoken when the whole chain has finished. They are stored as **ids**
# for the same reason the sounds are, and for one more that matters here: the wording of each phrase
# lives in the browser's own string table, so a chain saved by a Vietnamese user reads in English to
# an English one. Storing the resolved sentence would freeze the chain into the language whoever
# saved it happened to be using.
#
# ``custom`` is the exception and carries its own ``text``: those are the user's own words, in
# whatever language they typed them, so there is nothing to translate and the text is what is stored.
CLOSING_PHRASES = ("done", "wellDone", "breathe", "stretch", "gratitude", "seeYou")
CUSTOM_PHRASE = "custom"
# What a chain closes with when it was saved before this existed — the one line the app used to
# show, so an old chain reopened after this change ends exactly as it did.
DEFAULT_CLOSING = ({"id": "done"},)
# Small ceilings, because this is a closing line rather than a second introduction: eight phrases is
# already longer than anyone listens to at the end of a session, and 200 characters is one sentence.
MAX_CLOSING_PARTS = 8
MAX_CLOSING_TEXT = 200
# How many chains Explore returns. Explore is "everything in the system", which is unbounded by
# definition, so it is bounded here rather than in the client: one oversized response would cost
# every visitor the page's first paint, and nobody scrolls two hundred cards.
MAX_PUBLIC = 200

# How Explore may be ordered. `latest` is the default because it is the only order that is right on
# a brand-new system: with nothing loaded yet every chain has a popularity of zero, so a
# popular-by-default Explore would show an arbitrary order and look broken. Latest always says
# something true.
SORT_LATEST = "latest"
SORT_POPULAR = "popular"
SORTS = (SORT_LATEST, SORT_POPULAR)
DEFAULT_SORT = SORT_LATEST


def clean_sort(raw) -> str:
    """Normalise a requested sort, falling back to the default rather than erroring.

    An unknown value is a client that is out of date or a hand-typed URL, and neither is worth a
    400 when there is an obviously correct answer.
    """
    if isinstance(raw, str) and raw.strip().lower() in SORTS:
        return raw.strip().lower()
    return DEFAULT_SORT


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


def clean_sound(raw) -> str:
    """Normalise a step's closing sound to one of :data:`SOUNDS`.

    A chain saved before the sound was choosable has no ``sound`` key at all, and falls through to
    the temple bell — which is the one thing every timer used to play, so an old chain reopened
    after this change sounds exactly as it did.
    """
    return raw if raw in SOUNDS else DEFAULT_SOUND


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
            "sound": clean_sound(item.get("sound")),
            "seconds": min(seconds, MAX_SECONDS),
        })
    return steps


def clean_intro(raw) -> str:
    """Normalise the spoken introduction: text only, trimmed, and bounded."""
    return _clean_text(raw, MAX_INTRO)


def clean_closing(raw) -> list[dict]:
    """Normalise the chosen closing words into what is stored.

    The client sends the chosen phrases **in the order the user arranged them**, so the order of
    this list is the whole of the arrangement and is preserved exactly.

    Each item is ``{"id": <phrase id>}``, or ``{"id": "custom", "text": "…"}`` for words the user
    typed. An id this deployment does not know is **dropped**, not defaulted: unlike a sound, there
    is no phrase that is obviously the right substitute, and saying the wrong thing at the end of
    somebody's session is worse than saying one thing fewer. A ``custom`` entry with no text is
    dropped for the same reason — an empty phrase would render as a stray separator.

    ``None``/absent (a client that predates this, or a chain saved before it) returns
    :data:`DEFAULT_CLOSING`, which is the single line the app used to show. Returning ``[]`` there
    would silently take the closing line away from every existing chain. An explicit empty list is
    honoured, because "I want nothing said at the end" is a real choice.
    """
    if raw is None:
        return [dict(part) for part in DEFAULT_CLOSING]
    if not isinstance(raw, list):
        return [dict(part) for part in DEFAULT_CLOSING]

    parts: list[dict] = []
    for item in raw[:MAX_CLOSING_PARTS]:
        if isinstance(item, str):
            item = {"id": item}
        if not isinstance(item, dict):
            continue
        phrase_id = item.get("id")
        if phrase_id == CUSTOM_PHRASE:
            text = _clean_text(item.get("text"), MAX_CLOSING_TEXT)
            if text:
                parts.append({"id": CUSTOM_PHRASE, "text": text})
            continue
        if phrase_id in CLOSING_PHRASES:
            parts.append({"id": phrase_id})
    return parts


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
        # A row written before the closing words existed has an empty column, which `clean_closing`
        # reads as "not specified" and answers with the line the app always used to show.
        "closing": _closing_from_row(getattr(row, "closing", None)),
        "steps": steps if isinstance(steps, list) else [],
        "owner": display_owner(row.owner_email),
        # How many times this chain has been loaded from Explore. Present on every chain, including
        # the ones in Yours, so a person can see whether anybody picked theirs up.
        "loads": int(getattr(row, "loads", 0) or 0),
        # Whether the person looking at this row may edit it. The client uses it to decide which
        # buttons a card gets; the server never trusts it back, so it is a hint, not a permission.
        "mine": bool(viewer) and row.owner_email == viewer,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def _closing_from_row(raw) -> list[dict]:
    """Decode the stored closing words, re-cleaning them on the way out.

    Re-cleaning matters because the column outlives the code: a phrase id retired in a later
    deployment is dropped on read rather than sent to a client that has no wording for it, which
    would render as a blank slot in the closing line.
    """
    if not raw:
        return [dict(part) for part in DEFAULT_CLOSING]
    try:
        return clean_closing(json.loads(raw))
    except (TypeError, ValueError):
        return [dict(part) for part in DEFAULT_CLOSING]


# The load count, per chain, as a grouped subquery rather than a correlated count: one aggregate
# scan serves the whole list, where a correlated count is one scan per row.
_load_counts = (
    select(
        schema.chain_loads.c.chain_id.label("chain_id"),
        func.count().label("loads"),
    )
    .group_by(schema.chain_loads.c.chain_id)
    .subquery()
)


def _chains_with_loads():
    """Every chain column plus its load count, zero for a chain nobody has loaded.

    The join is an OUTER join and the count is coalesced, because a chain with no loads has no rows
    in ``timer_chain_loads`` at all — an inner join would silently drop every chain nobody has
    picked up yet, which is most of them.
    """
    return select(
        schema.chains,
        func.coalesce(_load_counts.c.loads, 0).label("loads"),
    ).select_from(
        schema.chains.outerjoin(
            _load_counts, _load_counts.c.chain_id == schema.chains.c.chain_id
        )
    )


def list_chains(owner: str) -> list[dict]:
    """Every chain that owner saved, most recently updated first."""
    schema.ensure_schema()
    statement = (
        _chains_with_loads()
        .where(schema.chains.c.owner_email == owner)
        .order_by(schema.chains.c.updated_at.desc())
    )
    with db.get_engine().connect() as connection:
        return [_row_to_chain(row, owner) for row in connection.execute(statement)]


def list_public_chains(viewer: str = "", sort: str = DEFAULT_SORT) -> list[dict]:
    """Every chain in the system — what Explore shows, in the order it was asked for.

    ``viewer`` only decides which rows come back marked ``mine``; it never filters. A signed-out
    visitor sees the same chains as everyone else, which is the point of the section.

    ``sort`` is ``latest`` (most recently updated first) or ``popular`` (most loaded first).
    **Popular still tie-breaks on ``updated_at``**, so the chains nobody has loaded yet — which is
    every chain on a fresh install — keep a stable, meaningful order instead of whatever the
    database happens to return. The ``MAX_PUBLIC`` cap is applied *after* ordering, so popular
    really is the most-loaded 200 rather than the newest 200 reshuffled.
    """
    schema.ensure_schema()
    order = (
        [func.coalesce(_load_counts.c.loads, 0).desc(), schema.chains.c.updated_at.desc()]
        if clean_sort(sort) == SORT_POPULAR
        else [schema.chains.c.updated_at.desc()]
    )
    statement = _chains_with_loads().order_by(*order).limit(MAX_PUBLIC)
    with db.get_engine().connect() as connection:
        return [_row_to_chain(row, viewer) for row in connection.execute(statement)]


def record_load(chain_id: str) -> int | None:
    """Count one load of a chain from Explore, returning its new total.

    ``None`` means there is no such chain — a card the browser is still showing for a chain that has
    since been deleted. The existence check and the insert share one transaction so a load can never
    be counted against a chain that is being deleted underneath it.
    """
    schema.ensure_schema()
    with db.get_engine().begin() as connection:
        exists = connection.execute(
            select(schema.chains.c.chain_id).where(schema.chains.c.chain_id == chain_id)
        ).first()
        if exists is None:
            return None
        connection.execute(
            insert(schema.chain_loads).values(chain_id=chain_id, loaded_at=_now())
        )
        return int(
            connection.execute(
                select(func.count())
                .select_from(schema.chain_loads)
                .where(schema.chain_loads.c.chain_id == chain_id)
            ).scalar_one()
        )


def save_chain(
    owner: str,
    name: str,
    purpose: str,
    steps: list[dict],
    intro: str = "",
    closing: list[dict] | None = None,
) -> dict:
    """Insert the chain, or update the owner's existing chain of the same name."""
    schema.ensure_schema()
    now = _now()
    payload = json.dumps(steps, ensure_ascii=False)
    parts = clean_closing(closing)
    closing_payload = json.dumps(parts, ensure_ascii=False)
    loads = 0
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
                .values(
                    purpose=purpose,
                    intro=intro,
                    closing=closing_payload,
                    steps=payload,
                    updated_at=now,
                )
            )
            chain_id = existing.chain_id
            created_at = existing.created_at
            # Overwriting a chain keeps its history: this is the same chain being edited, not a new
            # one, so the loads it already earned are still its own.
            loads = int(
                connection.execute(
                    select(func.count())
                    .select_from(schema.chain_loads)
                    .where(schema.chain_loads.c.chain_id == chain_id)
                ).scalar_one()
            )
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
                    closing=closing_payload,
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
        "closing": parts,
        "steps": steps,
        "owner": display_owner(owner),
        "loads": loads,
        "mine": True,
        "createdAt": created_at.isoformat() if created_at else None,
        "updatedAt": now.isoformat(),
    }


def delete_chain(owner: str, chain_id: str) -> bool:
    """Delete one of that owner's chains, and the loads counted against it. False when it was not
    theirs, or never existed.

    The owner is part of the WHERE clause rather than checked first, so there is no window in which
    a chain could change hands between the check and the delete. The load rows go in the same
    transaction: there is no foreign key to cascade for us, and orphaned rows would resurrect the
    old count if a new chain ever reused the id.
    """
    schema.ensure_schema()
    statement = delete(schema.chains).where(
        schema.chains.c.chain_id == chain_id,
        schema.chains.c.owner_email == owner,
    )
    with db.get_engine().begin() as connection:
        deleted = connection.execute(statement).rowcount > 0
        if deleted:
            connection.execute(
                delete(schema.chain_loads).where(schema.chain_loads.c.chain_id == chain_id)
            )
        return deleted
