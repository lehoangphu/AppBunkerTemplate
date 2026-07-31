"""Ephemeral storage for the voice room.

Every write prunes expired rows in the same transaction, so there is no cron job, no background
worker, and nothing to coordinate between workers.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, insert, select

import db
from .schema import ensure_schema, partials, presence, utterances

DEFAULT_ROOM = "main"

# These values are load-bearing; see the spec before changing them.
UTTERANCE_TTL = timedelta(seconds=30)
PRESENCE_TTL = timedelta(seconds=12)
PARTIAL_TTL = timedelta(seconds=6)

UTTERANCE_PAGE_SIZE = 50

MAX_NAME = 40
MAX_LANG = 16
MAX_TEXT = 2000
MAX_CLIENT_ID = 64
MAX_PITCH_PCT = 30
MAX_ROOM = 24

_ROOM_SEPARATORS = re.compile(r"[^a-z0-9]+")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def clean_text(value, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def clean_name(value) -> str:
    return clean_text(value, MAX_NAME) or "Guest"


def clean_lang(value) -> str:
    return clean_text(value, MAX_LANG)


def clean_client_id(value) -> str:
    return clean_text(value, MAX_CLIENT_ID)


def clean_room(value) -> str:
    """Fold a typed room code to a canonical key.

    Every run of unsafe characters collapses to a single hyphen, so ``Team 42``, ``TEAM--42``
    and ``team_42`` all land in ``team-42``. People share room codes by voice and by hand, so
    near-misses have to agree or two halves of a meeting end up in different rooms.
    """
    if not isinstance(value, str):
        return DEFAULT_ROOM
    code = _ROOM_SEPARATORS.sub("-", value.strip().lower()).strip("-")
    return code[:MAX_ROOM].strip("-") or DEFAULT_ROOM


def clean_translations(value) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    cleaned: dict[str, str] = {}
    for code, text in value.items():
        code = clean_lang(code)
        text = clean_text(text, MAX_TEXT)
        if code and text:
            cleaned[code] = text
    return cleaned


def clean_voice_gender(value) -> str | None:
    return value if value in ("male", "female") else None


def clean_pitch_pct(value) -> int | None:
    try:
        pitch = int(value)
    except (TypeError, ValueError):
        return None
    return max(-MAX_PITCH_PCT, min(MAX_PITCH_PCT, pitch))


def _dump(translations: dict[str, str]) -> str:
    return json.dumps(translations, ensure_ascii=False)


def _load(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    try:
        loaded = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def add_utterance(
    *,
    client_id: str,
    from_name: str,
    source_lang: str,
    source_text: str,
    translations: dict,
    voice_gender=None,
    pitch_pct=None,
    room: str = DEFAULT_ROOM,
) -> dict:
    """Store one finished utterance and clear that client's partial, which it supersedes."""
    ensure_schema()

    client_id = clean_client_id(client_id)
    now = _now()
    row = {
        "room": room,
        "client_id": client_id,
        "from_name": clean_name(from_name),
        "source_lang": clean_lang(source_lang),
        "source_text": clean_text(source_text, MAX_TEXT),
        "translations": _dump(clean_translations(translations)),
        "voice_gender": clean_voice_gender(voice_gender),
        "pitch_pct": clean_pitch_pct(pitch_pct),
        "created_at": now,
    }

    with db.get_engine().begin() as connection:
        connection.execute(
            delete(utterances).where(utterances.c.created_at < now - UTTERANCE_TTL)
        )
        if client_id:
            connection.execute(
                delete(partials).where(
                    partials.c.room == room, partials.c.client_id == client_id
                )
            )
        result = connection.execute(insert(utterances).values(**row).returning(utterances.c.id))
        row_id = result.scalar_one()

    return {
        "id": row_id,
        "clientId": row["client_id"],
        "fromName": row["from_name"],
        "sourceLang": row["source_lang"],
        "sourceText": row["source_text"],
        "translations": _load(row["translations"]),
        "voiceGender": row["voice_gender"],
        "pitchPct": row["pitch_pct"],
        "created_at": now.isoformat(),
    }


def list_utterances(after: int = 0, room: str = DEFAULT_ROOM) -> list[dict]:
    """Utterances newer than the cursor, oldest first, so playback stays in order."""
    ensure_schema()
    cutoff = _now() - UTTERANCE_TTL

    query = (
        select(utterances)
        .where(
            utterances.c.room == room,
            utterances.c.id > after,
            utterances.c.created_at >= cutoff,
        )
        .order_by(utterances.c.id.asc())
        .limit(UTTERANCE_PAGE_SIZE)
    )

    with db.get_engine().connect() as connection:
        rows = connection.execute(query).mappings().all()

    return [
        {
            "id": row["id"],
            "clientId": row["client_id"],
            "fromName": row["from_name"],
            "sourceLang": row["source_lang"],
            "sourceText": row["source_text"],
            "translations": _load(row["translations"]),
            "voiceGender": row["voice_gender"],
            "pitchPct": row["pitch_pct"],
            "created_at": row["created_at"].isoformat(),
        }
        for row in rows
    ]


def upsert_partial(
    *,
    client_id: str,
    from_name: str,
    source_lang: str,
    source_text: str,
    translations: dict,
    room: str = DEFAULT_ROOM,
) -> None:
    """Replace this client's live phrase. Empty text clears it rather than storing a blank row."""
    ensure_schema()

    client_id = clean_client_id(client_id)
    if not client_id:
        return

    now = _now()
    text = clean_text(source_text, MAX_TEXT)

    with db.get_engine().begin() as connection:
        connection.execute(delete(partials).where(partials.c.updated_at < now - PARTIAL_TTL))
        # Delete-then-insert rather than a dialect-specific upsert.
        connection.execute(
            delete(partials).where(partials.c.room == room, partials.c.client_id == client_id)
        )
        if not text:
            return
        connection.execute(
            insert(partials).values(
                room=room,
                client_id=client_id,
                from_name=clean_name(from_name),
                source_lang=clean_lang(source_lang),
                source_text=text,
                translations=_dump(clean_translations(translations)),
                updated_at=now,
            )
        )


def list_partials(room: str = DEFAULT_ROOM) -> list[dict]:
    ensure_schema()
    cutoff = _now() - PARTIAL_TTL

    query = select(partials).where(
        partials.c.room == room,
        partials.c.updated_at >= cutoff,
    )

    with db.get_engine().connect() as connection:
        rows = connection.execute(query).mappings().all()

    return [
        {
            "clientId": row["client_id"],
            "fromName": row["from_name"],
            "sourceLang": row["source_lang"],
            "sourceText": row["source_text"],
            "translations": _load(row["translations"]),
        }
        for row in rows
    ]


def heartbeat(*, client_id: str, name: str, lang: str, room: str = DEFAULT_ROOM) -> list[dict]:
    """Refresh this client's presence, drop anyone stale, and return the current roster."""
    ensure_schema()

    client_id = clean_client_id(client_id)
    now = _now()

    with db.get_engine().begin() as connection:
        connection.execute(delete(presence).where(presence.c.last_seen < now - PRESENCE_TTL))
        if client_id:
            connection.execute(
                delete(presence).where(
                    presence.c.room == room, presence.c.client_id == client_id
                )
            )
            connection.execute(
                insert(presence).values(
                    room=room,
                    client_id=client_id,
                    name=clean_name(name),
                    lang=clean_lang(lang),
                    last_seen=now,
                )
            )

        rows = (
            connection.execute(
                select(presence)
                .where(presence.c.room == room, presence.c.last_seen >= now - PRESENCE_TTL)
                .order_by(presence.c.id.asc())
            )
            .mappings()
            .all()
        )

    return [
        {"clientId": row["client_id"], "name": row["name"], "lang": row["lang"]} for row in rows
    ]


def room_languages(room: str = DEFAULT_ROOM) -> set[str]:
    """Every language currently present in ``room``, read without touching the roster.

    ``heartbeat`` writes as well as reads, so it cannot be used to *observe* a room. The live
    room hub needs exactly that: a participant on the Azure Speech engine never opens a socket
    and exists only as a presence row, but the hub still has to hold a translation session
    aimed at their language or they hear nothing at all.
    """
    ensure_schema()

    now = _now()
    with db.get_engine().connect() as connection:
        rows = (
            connection.execute(
                select(presence.c.lang).where(
                    presence.c.room == room, presence.c.last_seen >= now - PRESENCE_TTL
                )
            )
            .scalars()
            .all()
        )

    return {lang for lang in (clean_lang(row) for row in rows) if lang}


def leave(*, client_id: str, room: str = DEFAULT_ROOM) -> None:
    """Remove a participant immediately rather than waiting for their presence to expire."""
    ensure_schema()

    client_id = clean_client_id(client_id)
    if not client_id:
        return

    with db.get_engine().begin() as connection:
        connection.execute(
            delete(presence).where(presence.c.room == room, presence.c.client_id == client_id)
        )
        connection.execute(
            delete(partials).where(partials.c.room == room, partials.c.client_id == client_id)
        )
