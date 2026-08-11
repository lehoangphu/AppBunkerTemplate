"""Data access for Anle — the media wall and the page settings.

Every function here creates the schema on first use and speaks in plain dicts, so the routes never
touch SQLAlchemy directly. Reads never expose the media bytes (the wall lists metadata and fetches
each item's bytes on demand); only :func:`media_bytes` returns the payload.

The settings store is a defaulted key/value map: :func:`get_settings` always returns the full set
with sensible defaults filled in, so a fresh install renders a complete page before the admin has
touched anything.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from sqlalchemy import delete, func, insert, select, update

import db

from . import schema
from .schema import KINDS, media, settings

# The editable page chrome and its defaults. Anything not in the database falls back to these, so the
# site is complete on first load. ``layout`` and ``columns`` drive how the wall is arranged.
DEFAULT_SETTINGS = {
    "title": "Anle",
    "intro": "A personal collection of images, sound and video.",
    "layout": "grid",  # grid | masonry | list
    "columns": "3",  # 1..6, how many columns the grid/masonry uses on a wide screen
    "accent": "#7c3aed",
}

# The layouts the admin may choose between. Kept server-side too so a hand-edited request can't set a
# layout the front end doesn't know how to render.
LAYOUTS = ("grid", "masonry", "list")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    return secrets.token_hex(16)


def _row_to_item(row) -> dict:
    """A media row as the metadata dict the wall renders (no bytes)."""
    return {
        "id": row.id,
        "kind": row.kind,
        "title": row.title,
        "caption": row.caption,
        "mime": row.mime,
        "sourceName": row.source_name,
        "byteSize": row.byte_size,
        "position": row.position,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "url": f"/anle/api/media/{row.id}/raw",
    }


# ── Settings ─────────────────────────────────────────────────────────────────────────────────────


def get_settings() -> dict:
    """The full settings map, defaults filled in for anything the admin hasn't set."""
    schema.ensure_schema()
    result = dict(DEFAULT_SETTINGS)
    with db.get_engine().connect() as conn:
        for row in conn.execute(select(settings.c.key, settings.c.value)):
            result[row.key] = row.value
    return result


def set_settings(values: dict) -> dict:
    """Upsert the given settings keys (only known keys are written) and return the full map."""
    schema.ensure_schema()
    now = _now()
    with db.get_engine().begin() as conn:
        for key, value in values.items():
            if key not in DEFAULT_SETTINGS:
                continue
            text_value = "" if value is None else str(value)
            updated = conn.execute(
                update(settings)
                .where(settings.c.key == key)
                .values(value=text_value, updated_at=now)
            ).rowcount
            if not updated:
                conn.execute(
                    insert(settings).values(key=key, value=text_value, updated_at=now)
                )
    return get_settings()


# ── Media ────────────────────────────────────────────────────────────────────────────────────────


def list_media() -> list[dict]:
    """All items on the wall, in admin-chosen order (position, then upload time)."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        rows = conn.execute(
            select(
                media.c.id,
                media.c.kind,
                media.c.title,
                media.c.caption,
                media.c.mime,
                media.c.source_name,
                media.c.byte_size,
                media.c.position,
                media.c.created_at,
            ).order_by(media.c.position.asc(), media.c.created_at.asc())
        ).all()
    return [_row_to_item(row) for row in rows]


def add_media(
    *,
    kind: str,
    data: bytes,
    mime: str,
    source_name: str,
    title: str,
    caption: str,
    uploaded_by: str,
) -> dict:
    """Insert one item at the end of the wall and return its metadata."""
    if kind not in KINDS:
        raise ValueError(f"unknown media kind: {kind!r}")
    schema.ensure_schema()
    item_id = _new_id()
    now = _now()
    with db.get_engine().begin() as conn:
        next_position = conn.execute(
            select(func.coalesce(func.max(media.c.position), -1))
        ).scalar_one() + 1
        conn.execute(
            insert(media).values(
                id=item_id,
                kind=kind,
                title=title or "",
                caption=caption or "",
                mime=mime or "",
                source_name=source_name or "",
                byte_size=len(data),
                data=data,
                position=next_position,
                uploaded_by=uploaded_by or "",
                created_at=now,
            )
        )
    items = [item for item in list_media() if item["id"] == item_id]
    return items[0] if items else {"id": item_id}


def media_bytes(item_id: str) -> dict | None:
    """The stored bytes and mime for one item, or ``None`` if it's gone."""
    schema.ensure_schema()
    with db.get_engine().connect() as conn:
        row = conn.execute(
            select(media.c.data, media.c.mime, media.c.byte_size, media.c.source_name).where(
                media.c.id == item_id
            )
        ).first()
    if row is None:
        return None
    return {
        "data": bytes(row.data),
        "mime": row.mime or "application/octet-stream",
        "byteSize": row.byte_size,
        "sourceName": row.source_name,
    }


def update_media(item_id: str, *, title=None, caption=None) -> dict | None:
    """Edit an item's caption text. Returns the updated metadata, or ``None`` if it's gone."""
    schema.ensure_schema()
    values = {}
    if title is not None:
        values["title"] = str(title)
    if caption is not None:
        values["caption"] = str(caption)
    if values:
        with db.get_engine().begin() as conn:
            changed = conn.execute(
                update(media).where(media.c.id == item_id).values(**values)
            ).rowcount
        if not changed:
            return None
    items = [item for item in list_media() if item["id"] == item_id]
    return items[0] if items else None


def delete_media(item_id: str) -> bool:
    """Remove an item. Returns True if a row was deleted."""
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        deleted = conn.execute(delete(media).where(media.c.id == item_id)).rowcount
    return bool(deleted)


def reorder_media(ordered_ids: list[str]) -> list[dict]:
    """Set positions to match the given id order. Ids not present are left after the ordered ones."""
    schema.ensure_schema()
    now = _now()
    with db.get_engine().begin() as conn:
        for position, item_id in enumerate(ordered_ids):
            conn.execute(
                update(media).where(media.c.id == item_id).values(position=position)
            )
        # Anything the client didn't mention keeps a stable order after the explicitly placed items.
        offset = len(ordered_ids)
        remaining = conn.execute(
            select(media.c.id)
            .where(media.c.id.not_in(ordered_ids) if ordered_ids else media.c.id.is_not(None))
            .order_by(media.c.position.asc(), media.c.created_at.asc())
        ).scalars().all()
        for extra_position, item_id in enumerate(remaining, start=offset):
            conn.execute(
                update(media).where(media.c.id == item_id).values(position=extra_position)
            )
    _ = now
    return list_media()
