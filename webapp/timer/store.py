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

from sqlalchemy import and_, delete, func, insert, literal, select, update

import db

from . import schema

# The ceilings a chain is held to. They exist so one client cannot write a row big enough to hurt
# every later read of that owner's list; the front end enforces the same numbers for a clean error.
MAX_STEPS = 60
MAX_SECONDS = 24 * 3600 - 1
MAX_NAME = 120
MAX_LABEL = 80
# **The two introductions are not capped for editing, and that is deliberate.** They used to be
# 2000 (the chain's) and 500 (a timer's), chosen as "how long someone would sit and listen" — a
# judgement about content, enforced by *silently truncating* the user's own words at save time and
# by a `maxlength` that stopped the keyboard mid-sentence. Both halves were wrong for the same
# reason: how long an introduction should be is the person writing it's decision, and a limit that
# takes words away without saying so is the worst way to express any decision.
#
# What replaces them is not "no limit" but a limit with a different job. :data:`MAX_TEXT_ABSOLUTE`
# is a safety valve, not an editing ceiling: it is far past any prose a person will type (roughly
# 20,000 words, some hours of speech), and going over it is **refused with a 400 that says so**
# rather than trimmed. That distinction is the whole change — nothing is ever lost quietly again.
#
# It cannot simply be dropped. Explore is public and returns up to :data:`MAX_PUBLIC` chains with
# their introductions in one payload, so an unbounded row is not only its author's problem; and
# `steps` is one JSON text column, so 60 unbounded step introductions are one row.
MAX_TEXT_ABSOLUTE = 100_000
# The closing sound a timer plays as it runs out. It is stored as an **id**, not a file or a
# frequency, because the sounds are synthesised in the browser — the server's only job is to carry
# the choice back unchanged, and an id it does not recognise is a client from a newer or older
# deployment rather than an error worth rejecting a whole chain over.
SOUNDS = ("none", "temple", "bowl", "handbell", "chime", "beep")
DEFAULT_SOUND = "temple"

# The closing words shown and spoken when the whole chain has finished. The client now sends **one
# box of the user's own text**, as a single ``custom`` part — the ids below are what a chain saved by
# the older page carries, and they are still read so such a chain keeps its ending.
#
# ``custom`` carries its own ``text``: those are the user's own words, in whatever language they
# typed them, so there is nothing to translate and the text is what is stored.
CLOSING_PHRASES = ("done", "wellDone", "breathe", "stretch", "gratitude", "seeYou")
CUSTOM_PHRASE = "custom"
# What a chain closes with when it was saved before this existed — the one line the app used to
# show, so an old chain reopened after this change ends exactly as it did.
DEFAULT_CLOSING = ({"id": "done"},)
# Eight parts is what an old arranged ending could hold, and is kept so one still reads back whole.
# The text ceiling was set to a *timer's introduction's* when one box replaced the sentence picker,
# so an old chain with several lines chosen could flatten into it without losing a word. That
# reference point has since gone (introductions are no longer capped for editing), so the number
# stands on its own: 500 characters is about a minute of speech, which is what an ending is.
MAX_CLOSING_PARTS = 8
MAX_CLOSING_TEXT = 500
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


def clean_language(raw) -> str:
    """Return a supported authored-text language, defaulting legacy data to Vietnamese."""
    language = raw.strip().lower() if isinstance(raw, str) else ""
    return language if language in ("vi", "en") else "vi"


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


def _clean_text(value, limit: int | None) -> str:
    """Trim a client's text, and cut it to ``limit`` when there is one.

    ``limit=None`` means "keep every character". It is not a convenience: the fields that pass it
    are the two introductions, and truncating those is the defect this exists to avoid.
    """
    if not isinstance(value, str):
        return ""
    cleaned = value.strip()
    return cleaned if limit is None else cleaned[:limit]


def over_absolute_limit(value) -> bool:
    """Whether a piece of introduction text is past the safety valve (:data:`MAX_TEXT_ABSOLUTE`).

    Asked *instead of* truncating, so the caller can refuse the save and say why. A boolean rather
    than a clamp on purpose — the one thing this must never do is return a shorter string that
    looks like what the user typed.
    """
    return isinstance(value, str) and len(value) > MAX_TEXT_ABSOLUTE


def clean_speed(raw) -> int:
    """Normalise a chain's stored reading speed to one of ``voice.SPEEDS``' steps.

    Lives here rather than being imported from ``voice`` at module scope on purpose: ``store`` is
    about what a chain *is*, and it must keep working on a deployment with no Speech configured at
    all — where the chain still has a pace, the browser's own voice still honours it, and only the
    server-side audio is absent.
    """
    from . import voice  # noqa: PLC0415 — kept local so store never hard-depends on Speech

    try:
        step = int(raw)
    except (TypeError, ValueError):
        return voice.DEFAULT_SPEED
    return step if step in voice.SPEEDS else voice.DEFAULT_SPEED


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
        translations = {}
        raw_translations = item.get("translations")
        if isinstance(raw_translations, dict):
            for field, limit in (("label", MAX_LABEL), ("intro", None)):
                values = raw_translations.get(field)
                if not isinstance(values, dict):
                    continue
                cleaned = {
                    language: _clean_text(value, limit)
                    for language, value in values.items()
                    if language in ("vi", "en") and isinstance(value, str) and value.strip()
                }
                if cleaned:
                    translations[field] = cleaned
        steps.append({
            "label": _clean_text(item.get("label", ""), MAX_LABEL),
            # Not capped: a timer's introduction is the user's own words. `create_chain` refuses a
            # save past the safety valve rather than letting a shortened version through here.
            "intro": _clean_text(item.get("intro", ""), None),
            "sound": clean_sound(item.get("sound")),
            "seconds": min(seconds, MAX_SECONDS),
            "translations": translations,
        })
    return steps


def clean_intro(raw) -> str:
    """Normalise the spoken introduction: text only, trimmed, and **not** shortened.

    The trim is whitespace only. There is no character ceiling here by design — see
    :data:`MAX_TEXT_ABSOLUTE` for the one bound that remains and why it refuses rather than cuts.
    """
    return _clean_text(raw, None)


def clean_closing(raw) -> list[dict]:
    """Normalise the chosen closing words into what is stored.

    The client sends the chosen phrases **in the order the user arranged them**, so the order of
    this list is the whole of the arrangement and is preserved exactly.

    Each item is ``{"id": <phrase id>}``, or
    ``{"id": "custom", "text": "…", "translations": {"vi": "…", "en": "…"}}`` for words the
    user typed. The translation cache is nested in the custom part so old phrase ids remain
    language-neutral and no database migration is needed. An id this deployment does not know is
    **dropped**, not defaulted: unlike a sound, there is no phrase that is obviously the right
    substitute, and saying the wrong thing at the end of somebody's session is worse than saying
    one thing fewer. A ``custom`` entry with no text is dropped for the same reason — an empty
    phrase would render as a stray separator.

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
                translations = {
                    key: _clean_text(value, MAX_CLOSING_TEXT)
                    for key, value in (item.get("translations") or {}).items()
                    if key in ("vi", "en") and isinstance(value, str) and value.strip()
                } if isinstance(item.get("translations"), dict) else {}
                part = {"id": CUSTOM_PHRASE, "text": text}
                if translations:
                    part["translations"] = translations
                parts.append(part)
            continue
        if phrase_id in CLOSING_PHRASES:
            parts.append({"id": phrase_id})
    return parts


def _row_to_chain(row, viewer: str = "") -> dict:
    try:
        steps = json.loads(row.steps)
    except (TypeError, ValueError):
        steps = []
    try:
        intro_translations = json.loads(getattr(row, "intro_translations", "{}") or "{}")
    except (TypeError, ValueError):
        intro_translations = {}
    if not isinstance(intro_translations, dict):
        intro_translations = {}
    return {
        "id": row.chain_id,
        "name": row.name,
        "purpose": row.purpose,
        "intro": row.intro or "",
        "introTranslations": {
            key: value for key, value in intro_translations.items()
            if key in ("vi", "en") and isinstance(value, str)
        },
        "language": clean_language(getattr(row, "language", "vi")),
        # A row written before the reading speed was configurable has no column at all — `getattr`
        # answers 0, which is the app's own pace, so such a chain reads exactly as it always did.
        "introSpeed": clean_speed(getattr(row, "intro_speed", 0)),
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
        # Whether *this viewer* has starred it. It is per-viewer rather than a property of the chain
        # — that is the whole difference between a favourite and a load count — so a signed-out
        # visitor always gets `false` and every card draws an empty star.
        "starred": bool(getattr(row, "starred", False)),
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


def _chains_with_loads(viewer: str = ""):
    """Every chain column, its load count, and whether ``viewer`` has starred it.

    The load join is an OUTER join and the count is coalesced, because a chain with no loads has no
    rows in ``timer_chain_loads`` at all — an inner join would silently drop every chain nobody has
    picked up yet, which is most of them. The favourites join is outer for exactly the same reason,
    one level up: almost nothing is starred.

    ``starred`` is a **literal false** when nobody is signed in rather than a join that cannot
    match. Two reasons, and the second is the one that bites: an empty ``viewer`` would otherwise
    join on ``owner_email = ''`` on every row of the busiest query in the app, and — worse — the
    column has to exist in the result either way, because :func:`_row_to_chain` reads it for every
    caller. A shape that changes with who is looking is how a signed-out visitor gets a 500.
    """
    starred = literal(False).label("starred")
    joined = schema.chains.outerjoin(
        _load_counts, _load_counts.c.chain_id == schema.chains.c.chain_id
    )
    if viewer:
        joined = joined.outerjoin(
            schema.favourites,
            and_(
                schema.favourites.c.chain_id == schema.chains.c.chain_id,
                schema.favourites.c.owner_email == viewer,
            ),
        )
        starred = schema.favourites.c.chain_id.isnot(None).label("starred")
    return select(
        schema.chains,
        func.coalesce(_load_counts.c.loads, 0).label("loads"),
        starred,
    ).select_from(joined)


def list_chains(owner: str) -> list[dict]:
    """Every chain that owner saved, most recently updated first."""
    schema.ensure_schema()
    statement = (
        _chains_with_loads(owner)
        .where(schema.chains.c.owner_email == owner)
        .order_by(schema.chains.c.updated_at.desc())
    )
    with db.get_engine().connect() as connection:
        return [_row_to_chain(row, owner) for row in connection.execute(statement)]


def list_favourite_chains(owner: str) -> list[dict]:
    """The chains ``owner`` has starred, most recently starred first.

    **Their own chains are excluded**, and that is a product decision rather than a filter for
    tidiness: these are shown in Yours *underneath* that person's own chains, so a chain that
    appeared in both lists would be the same card twice on one screen, with two different buttons
    on it. Starring your own chain is therefore not offered by the page — and if a row for one ever
    exists anyway, this is the query that makes it harmless rather than confusing.

    Ordered by when it was starred, not by when the chain was updated: this is a list the reader
    built, so the order they built it in is the one that means something to them.
    """
    schema.ensure_schema()
    statement = (
        _chains_with_loads(owner)
        # `_chains_with_loads` has already outer-joined the favourites **scoped to this owner**, so
        # requiring the row to exist is what turns that into an inner join. Joining the table a
        # second time here is the obvious way to write this and is an outright error — Postgres
        # rejects the duplicate alias — which is a good deal better than the silent cross product it
        # could have been.
        .where(
            schema.favourites.c.chain_id.isnot(None),
            schema.chains.c.owner_email != owner,
        )
        .order_by(schema.favourites.c.created_at.desc())
        .limit(MAX_PUBLIC)
    )
    with db.get_engine().connect() as connection:
        return [_row_to_chain(row, owner) for row in connection.execute(statement)]


def add_favourite(owner: str, chain_id: str) -> bool | None:
    """Star a chain for ``owner``. ``None`` when there is no such chain.

    Idempotent by construction: the pair is the table's primary key, so starring something already
    starred is a no-op that answers ``True`` rather than an error. A star is a toggle on a card
    somebody can double-tap, so "you already did that" is never worth telling them about.

    The existence check and the insert share one transaction, so a chain cannot be starred while it
    is being deleted underneath — which would leave a favourite pointing at nothing.
    """
    schema.ensure_schema()
    with db.get_engine().begin() as connection:
        exists = connection.execute(
            select(schema.chains.c.chain_id).where(schema.chains.c.chain_id == chain_id)
        ).first()
        if exists is None:
            return None
        already = connection.execute(
            select(schema.favourites.c.chain_id).where(
                schema.favourites.c.owner_email == owner,
                schema.favourites.c.chain_id == chain_id,
            )
        ).first()
        if already is None:
            connection.execute(
                insert(schema.favourites).values(
                    owner_email=owner, chain_id=chain_id, created_at=_now()
                )
            )
        return True


def remove_favourite(owner: str, chain_id: str) -> bool:
    """Un-star a chain. ``False`` when it was not starred by that person in the first place.

    Deliberately **not** an error when there was nothing to remove: the page asks the user to
    confirm before calling this, and answering 404 to somebody who has just confirmed they want the
    star gone would be the app arguing with an outcome it already agrees with.
    """
    schema.ensure_schema()
    statement = delete(schema.favourites).where(
        schema.favourites.c.owner_email == owner,
        schema.favourites.c.chain_id == chain_id,
    )
    with db.get_engine().begin() as connection:
        return connection.execute(statement).rowcount > 0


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
    statement = _chains_with_loads(viewer).order_by(*order).limit(MAX_PUBLIC)
    with db.get_engine().connect() as connection:
        return [_row_to_chain(row, viewer) for row in connection.execute(statement)]


def get_chain(chain_id: str, viewer: str = "") -> dict | None:
    """One chain by id, or ``None`` when there is no such chain.

    Deliberately **not** scoped to an owner, and that is what makes a shared link work: a link is
    handed to somebody who does not own the chain and usually is not signed in at all, so scoping
    this would turn every share into a 404 for exactly the people it was sent to. ``viewer`` only
    decides the ``mine`` and ``starred`` hints on the way out, the same way Explore uses it — and
    ``mine`` is what the page reads to decide whether the editor opens editable or read-only.
    """
    schema.ensure_schema()
    statement = _chains_with_loads(viewer).where(schema.chains.c.chain_id == chain_id)
    with db.get_engine().connect() as connection:
        row = connection.execute(statement).first()
    return _row_to_chain(row, viewer) if row is not None else None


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
    intro_speed: int = 0,
    intro_translations: dict | None = None,
    language: str = "vi",
) -> dict:
    """Insert the chain, or update the owner's existing chain of the same name."""
    schema.ensure_schema()
    now = _now()
    payload = json.dumps(steps, ensure_ascii=False)
    parts = clean_closing(closing)
    closing_payload = json.dumps(parts, ensure_ascii=False)
    translations = {
        key: value.strip() for key, value in (intro_translations or {}).items()
        if key in ("vi", "en") and isinstance(value, str) and value.strip()
    }
    translations_payload = json.dumps(translations, ensure_ascii=False)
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
                    intro_translations=translations_payload,
                    language=clean_language(language),
                    closing=closing_payload,
                    intro_speed=intro_speed,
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
                    intro_translations=translations_payload,
                    language=clean_language(language),
                    closing=closing_payload,
                    intro_speed=intro_speed,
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
        "introTranslations": translations,
        "language": clean_language(language),
        "introSpeed": intro_speed,
        "closing": parts,
        "steps": steps,
        "owner": display_owner(owner),
        "loads": loads,
        "mine": True,
        # Always false, and not a lookup: a chain you own is one the page never offers a star on,
        # so the honest answer is fixed. The key is present because every other chain the client
        # sees carries it, and a card that has to test for the field is a card that will forget to.
        "starred": False,
        "createdAt": created_at.isoformat() if created_at else None,
        "updatedAt": now.isoformat(),
    }


def delete_chain(owner: str, chain_id: str) -> bool:
    """Delete one of that owner's chains, and the loads and stars counted against it. False when it
    was not theirs, or never existed.

    The owner is part of the WHERE clause rather than checked first, so there is no window in which
    a chain could change hands between the check and the delete. The load rows go in the same
    transaction: there is no foreign key to cascade for us, and orphaned rows would resurrect the
    old count if a new chain ever reused the id.

    **The favourite rows go with them, and that one is not merely tidiness.** A star left behind
    points at a chain that no longer exists, so somebody else's favourites list would carry a card
    whose Load button 404s — and if the id were ever reused, it would quietly hand them a stranger's
    chain under the name they starred.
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
            connection.execute(
                delete(schema.favourites).where(schema.favourites.c.chain_id == chain_id)
            )
        return deleted
