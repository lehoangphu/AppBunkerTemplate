"""Data access for Memorial — pages, their photos and audio, and visitor tributes.

Every function creates the schema on first use and speaks in plain dicts, so the routes never touch
SQLAlchemy directly. Reads never carry the media bytes: a memorial lists its photos as metadata and
the browser fetches each one from ``/memorial/api/media/<id>/raw`` on demand. Only
:func:`media_bytes` returns a payload, and only for one item at a time — a page with thirty photos
would otherwise load thirty full-size images into one JSON response.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from sqlalchemy import delete, func, insert, select, update

import db

from . import schema
from .schema import AUDIO, IMAGE, comments, media, pages

# The gestures a visitor can leave alongside their words. Kept server-side too, so a hand-made
# request cannot store a token the page has no way to render.
TOKENS = ("candle", "flower", "heart", "dove", "star")

# The default slideshow dwell, and the range the creator may choose between.
DEFAULT_SLIDE_SECONDS = 7
MIN_SLIDE_SECONDS = 3
MAX_SLIDE_SECONDS = 30

DEFAULT_ACCENT = "#8b6fae"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    return secrets.token_hex(16)


def _clamp_slide_seconds(value) -> int:
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        return DEFAULT_SLIDE_SECONDS
    return max(MIN_SLIDE_SECONDS, min(MAX_SLIDE_SECONDS, seconds))


# ── Memorials ────────────────────────────────────────────────────────────────────────────────────


def _page_row_to_dict(row, *, photos=0, has_audio=False, tributes=0, cover=None) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "headline": row.headline,
        "born": row.born,
        "died": row.died,
        "story": row.story,
        "accent": row.accent or DEFAULT_ACCENT,
        "slideSeconds": row.slide_seconds or DEFAULT_SLIDE_SECONDS,
        "createdBy": row.created_by,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
        "photoCount": photos,
        "hasAudio": has_audio,
        "tributeCount": tributes,
        "coverUrl": f"/memorial/api/media/{cover}/raw" if cover else "",
        "url": f"/memorial/m/{row.id}",
    }


def list_pages() -> list[dict]:
    """Every memorial, newest first, with just enough for a card: cover photo and counts.

    The counts are aggregated in the database rather than by loading each memorial's media, because
    the whole point of the list is to render without ever touching a photo's bytes.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        rows = conn.execute(select(pages).order_by(pages.c.created_at.desc())).all()

        photo_counts = dict(
            conn.execute(
                select(media.c.memorial_id, func.count())
                .where(media.c.kind == IMAGE)
                .group_by(media.c.memorial_id)
            ).all()
        )
        audio_ids = set(
            conn.execute(
                select(media.c.memorial_id).where(media.c.kind == AUDIO).distinct()
            ).scalars()
        )
        tribute_counts = dict(
            conn.execute(
                select(comments.c.memorial_id, func.count()).group_by(comments.c.memorial_id)
            ).all()
        )
        covers = {}
        for row in conn.execute(
            select(media.c.memorial_id, media.c.id)
            .where(media.c.kind == IMAGE)
            .order_by(media.c.memorial_id, media.c.position.asc(), media.c.created_at.asc())
        ):
            covers.setdefault(row.memorial_id, row.id)

    return [
        _page_row_to_dict(
            row,
            photos=photo_counts.get(row.id, 0),
            has_audio=row.id in audio_ids,
            tributes=tribute_counts.get(row.id, 0),
            cover=covers.get(row.id),
        )
        for row in rows
    ]


def get_page(memorial_id: str) -> dict | None:
    """One memorial with its photos, audio tracks and tributes — everything the page renders."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(select(pages).where(pages.c.id == memorial_id)).first()
        if row is None:
            return None
        items = _list_media(conn, memorial_id)
        tributes = _list_comments(conn, memorial_id)

    photos = [item for item in items if item["kind"] == IMAGE]
    audio = [item for item in items if item["kind"] == AUDIO]
    payload = _page_row_to_dict(
        row,
        photos=len(photos),
        has_audio=bool(audio),
        tributes=len(tributes),
        cover=photos[0]["id"] if photos else None,
    )
    payload["photos"] = photos
    payload["audio"] = audio
    payload["comments"] = tributes
    return payload


def create_page(
    *,
    name: str,
    headline: str = "",
    born: str = "",
    died: str = "",
    story: str = "",
    accent: str = "",
    slide_seconds=None,
    created_by: str = "",
) -> dict:
    """Start a memorial. The creator's address is the only thing that will let it be edited later."""
    schema.ensure_schema()
    memorial_id = _new_id()
    now = _now()
    with db.get_engine().begin() as conn:
        conn.execute(
            insert(pages).values(
                id=memorial_id,
                name=name,
                headline=headline or "",
                born=born or "",
                died=died or "",
                story=story or "",
                accent=accent or DEFAULT_ACCENT,
                slide_seconds=_clamp_slide_seconds(slide_seconds),
                created_by=created_by or "",
                created_at=now,
                updated_at=now,
            )
        )
    return get_page(memorial_id) or {"id": memorial_id}


_EDITABLE = {
    "name": "name",
    "headline": "headline",
    "born": "born",
    "died": "died",
    "story": "story",
    "accent": "accent",
    "slideSeconds": "slide_seconds",
}


def update_page(memorial_id: str, values: dict) -> dict | None:
    """Edit a memorial's text. Unknown keys are ignored rather than rejected."""
    schema.ensure_schema()
    changes = {}
    for key, column in _EDITABLE.items():
        if key not in values:
            continue
        value = values[key]
        if column == "slide_seconds":
            changes[column] = _clamp_slide_seconds(value)
        else:
            changes[column] = "" if value is None else str(value)
    if not changes:
        return get_page(memorial_id)
    changes["updated_at"] = _now()
    with db.get_engine().begin() as conn:
        changed = conn.execute(
            update(pages).where(pages.c.id == memorial_id).values(**changes)
        ).rowcount
    if not changed:
        return None
    return get_page(memorial_id)


def delete_page(memorial_id: str) -> bool:
    """Remove a memorial and everything attached to it. Returns True if a row was deleted."""
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        conn.execute(delete(comments).where(comments.c.memorial_id == memorial_id))
        conn.execute(delete(media).where(media.c.memorial_id == memorial_id))
        removed = conn.execute(delete(pages).where(pages.c.id == memorial_id)).rowcount
    return bool(removed)


def page_owner(memorial_id: str) -> str | None:
    """The creator's address, or ``None`` when there is no such memorial.

    Separate from :func:`get_page` on purpose: a permission check runs on every mutating request and
    has no business loading a memorial's whole media list to answer one question.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(
            select(pages.c.created_by).where(pages.c.id == memorial_id)
        ).first()
    return None if row is None else (row.created_by or "")


# ── Media ────────────────────────────────────────────────────────────────────────────────────────


def _media_row_to_dict(row) -> dict:
    return {
        "id": row.id,
        "memorialId": row.memorial_id,
        "kind": row.kind,
        "caption": row.caption,
        "mime": row.mime,
        "sourceName": row.source_name,
        "byteSize": row.byte_size,
        "position": row.position,
        "narration": bool(row.narration),
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "url": f"/memorial/api/media/{row.id}/raw",
    }


_MEDIA_COLUMNS = (
    media.c.id,
    media.c.memorial_id,
    media.c.kind,
    media.c.caption,
    media.c.mime,
    media.c.source_name,
    media.c.byte_size,
    media.c.position,
    media.c.narration,
    media.c.created_at,
)


def _list_media(conn, memorial_id: str) -> list[dict]:
    rows = conn.execute(
        select(*_MEDIA_COLUMNS)
        .where(media.c.memorial_id == memorial_id)
        .order_by(media.c.position.asc(), media.c.created_at.asc())
    ).all()
    return [_media_row_to_dict(row) for row in rows]


def list_media(memorial_id: str) -> list[dict]:
    """A memorial's photos and audio, in slideshow order. Never the bytes."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        return _list_media(conn, memorial_id)


def add_media(
    *,
    memorial_id: str,
    kind: str,
    data: bytes,
    mime: str,
    source_name: str,
    caption: str = "",
    narration: bool = False,
    narration_key: str = "",
    narration_voice: str = "",
) -> dict:
    """Append one photo or audio track to a memorial and return its metadata."""
    if kind not in schema.KINDS:
        raise ValueError(f"unknown media kind: {kind!r}")
    schema.ensure_schema()
    item_id = _new_id()
    now = _now()
    with db.get_engine().begin() as conn:
        next_position = conn.execute(
            select(func.coalesce(func.max(media.c.position), -1)).where(
                media.c.memorial_id == memorial_id
            )
        ).scalar_one() + 1
        conn.execute(
            insert(media).values(
                id=item_id,
                memorial_id=memorial_id,
                kind=kind,
                caption=caption or "",
                mime=mime or "application/octet-stream",
                source_name=source_name or "",
                byte_size=len(data),
                data=data,
                position=next_position,
                narration=bool(narration),
                narration_key=narration_key or "",
                narration_voice=narration_voice or "",
                created_at=now,
            )
        )
        conn.execute(
            update(pages).where(pages.c.id == memorial_id).values(updated_at=now)
        )
        row = conn.execute(select(*_MEDIA_COLUMNS).where(media.c.id == item_id)).first()
    return _media_row_to_dict(row)


def narration_track(memorial_id: str) -> dict | None:
    """The generated reading stored for this memorial: ``{item, key, voice}``, or ``None``.

    ``key`` and ``voice`` are kept out of the media dict on purpose. The media dict is what goes
    into a response for a page anyone can read, and neither of them is anything a visitor has a use
    for; this is the one caller that needs them, and it asks for them by name.
    """
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(
            select(*_MEDIA_COLUMNS, media.c.narration_key, media.c.narration_voice)
            .where(media.c.memorial_id == memorial_id, media.c.narration.is_(True))
            .order_by(media.c.created_at.desc())
        ).first()
    if row is None:
        return None
    return {
        "item": _media_row_to_dict(row),
        "key": row.narration_key or "",
        "voice": row.narration_voice or "",
    }


def replace_narration(
    *,
    memorial_id: str,
    data: bytes,
    mime: str,
    caption: str,
    key: str = "",
    voice: str = "",
) -> dict:
    """Store generated narration, dropping any previous generated track for this memorial.

    Re-narrating an edited story is the normal case, so without the delete a memorial would end up
    with a stack of stale readings all trying to play at once.

    ``key`` fingerprints the words that were read and ``voice`` records who read them, which is what
    lets the next visitor be given this recording instead of paying for a new one.
    """
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        conn.execute(
            delete(media).where(
                media.c.memorial_id == memorial_id, media.c.narration.is_(True)
            )
        )
    return add_media(
        memorial_id=memorial_id,
        kind=AUDIO,
        data=data,
        mime=mime,
        source_name="narration.mp3",
        caption=caption,
        narration=True,
        narration_key=key,
        narration_voice=voice,
    )


def media_owner(item_id: str) -> tuple[str, str] | None:
    """``(memorial_id, creator_email)`` for one media item, or ``None`` when it is gone."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(
            select(media.c.memorial_id, pages.c.created_by).join(
                pages, pages.c.id == media.c.memorial_id
            ).where(media.c.id == item_id)
        ).first()
    if row is None:
        return None
    return row.memorial_id, (row.created_by or "")


def media_bytes(item_id: str) -> dict | None:
    """The stored bytes and mime for one item, or ``None`` if it's gone."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(
            select(media.c.data, media.c.mime, media.c.byte_size).where(media.c.id == item_id)
        ).first()
    if row is None:
        return None
    return {
        "data": bytes(row.data),
        "mime": row.mime or "application/octet-stream",
        "byteSize": row.byte_size,
    }


def update_media(item_id: str, *, caption=None) -> dict | None:
    """Edit one item's caption. Returns the updated metadata, or ``None`` if it's gone."""
    schema.ensure_schema()
    if caption is None:
        with db.get_engine().connect() as conn:
            row = conn.execute(select(*_MEDIA_COLUMNS).where(media.c.id == item_id)).first()
        return None if row is None else _media_row_to_dict(row)
    with db.get_engine().begin() as conn:
        changed = conn.execute(
            update(media).where(media.c.id == item_id).values(caption=str(caption))
        ).rowcount
        if not changed:
            return None
        row = conn.execute(select(*_MEDIA_COLUMNS).where(media.c.id == item_id)).first()
    return _media_row_to_dict(row)


def delete_media(item_id: str) -> bool:
    """Remove one photo or audio track. Returns True if a row was deleted."""
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        removed = conn.execute(delete(media).where(media.c.id == item_id)).rowcount
    return bool(removed)


def reorder_media(memorial_id: str, ordered_ids: list[str]) -> list[dict]:
    """Set slideshow positions to match the given id order, scoped to one memorial.

    The ``memorial_id`` guard is not decoration: without it a creator could renumber items on
    somebody else's memorial by naming their ids.
    """
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        for position, item_id in enumerate(ordered_ids):
            conn.execute(
                update(media)
                .where(media.c.id == item_id, media.c.memorial_id == memorial_id)
                .values(position=position)
            )
        offset = len(ordered_ids)
        remaining = conn.execute(
            select(media.c.id)
            .where(
                media.c.memorial_id == memorial_id,
                media.c.id.not_in(ordered_ids) if ordered_ids else media.c.id.is_not(None),
            )
            .order_by(media.c.position.asc(), media.c.created_at.asc())
        ).scalars().all()
        for extra_position, item_id in enumerate(remaining, start=offset):
            conn.execute(
                update(media).where(media.c.id == item_id).values(position=extra_position)
            )
    return list_media(memorial_id)


# ── Tributes ─────────────────────────────────────────────────────────────────────────────────────


def _comment_row_to_dict(row) -> dict:
    return {
        "id": row.id,
        "memorialId": row.memorial_id,
        "author": row.author_name,
        "token": row.token,
        "body": row.body,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
    }


_COMMENT_COLUMNS = (
    comments.c.id,
    comments.c.memorial_id,
    comments.c.author_name,
    comments.c.token,
    comments.c.body,
    comments.c.created_at,
)


def _list_comments(conn, memorial_id: str) -> list[dict]:
    rows = conn.execute(
        select(*_COMMENT_COLUMNS)
        .where(comments.c.memorial_id == memorial_id)
        .order_by(comments.c.created_at.desc())
    ).all()
    return [_comment_row_to_dict(row) for row in rows]


def list_comments(memorial_id: str) -> list[dict]:
    """A memorial's tributes, newest first. The author's email is never returned."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        return _list_comments(conn, memorial_id)


def add_comment(
    *, memorial_id: str, author_name: str, author_email: str = "", token: str = "", body: str = ""
) -> dict:
    """Leave one tribute on a memorial."""
    schema.ensure_schema()
    comment_id = _new_id()
    now = _now()
    with db.get_engine().begin() as conn:
        conn.execute(
            insert(comments).values(
                id=comment_id,
                memorial_id=memorial_id,
                author_name=author_name or "",
                author_email=author_email or "",
                token=token if token in TOKENS else "",
                body=body or "",
                created_at=now,
            )
        )
        row = conn.execute(select(*_COMMENT_COLUMNS).where(comments.c.id == comment_id)).first()
    return _comment_row_to_dict(row)


def comment_actors(comment_id: str) -> tuple[str, str, str] | None:
    """``(memorial_id, memorial_creator, comment_author)`` — everyone allowed to delete it."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(
            select(comments.c.memorial_id, comments.c.author_email, pages.c.created_by)
            .join(pages, pages.c.id == comments.c.memorial_id)
            .where(comments.c.id == comment_id)
        ).first()
    if row is None:
        return None
    return row.memorial_id, (row.created_by or ""), (row.author_email or "")


def delete_comment(comment_id: str) -> bool:
    """Remove one tribute. Returns True if a row was deleted."""
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        removed = conn.execute(delete(comments).where(comments.c.id == comment_id)).rowcount
    return bool(removed)
