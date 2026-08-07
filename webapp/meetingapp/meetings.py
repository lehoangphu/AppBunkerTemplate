"""Meetings: lifecycle, roles, lobby, and the media join grant.

This is the part of MeetingApp that owns *product* state. Azure Communication Services owns the
media; everything about who may be in a meeting, who may act on it, and what has happened in it
lives here.

## The three decisions this module encodes

**A meeting is a state machine, not a page.** ``status`` is the lifecycle and every transition is
checked against :data:`TRANSITIONS`. Being *joinable* is deliberately **derived** rather than stored
(:func:`_is_open`) — a fifth ``open`` row state would have to be written by whichever request first
noticed the clock, which is a race with no user-visible benefit. So the spec's
``scheduled -> open -> in_progress`` maps here to ``scheduled`` plus a computed ``open`` flag, and
``in_progress`` is written by the first real join.

**Authorization is read from the database, never from the request.** :data:`CAPABILITIES` maps a
capability to the roles that hold it, and the caller's role comes from their ``meeting_members`` row.
A role in request JSON is ignored. Lobby identities are stripped from an unprivileged viewer's
projection *server-side* (:func:`state`), not hidden in CSS.

**The lobby is outside the call.** Someone waiting has no ACS token and no group id, so they cannot
be in the media session — that is what makes admission mean something. The group id is released only
by :func:`join_grant`, and only after the member row says they are in.

## Why a group call and not an ACS Room

Rooms give a service-enforced participant allowlist, which is strictly better. They are not used
here because Call Automation transcription and media features in Rooms were preview at the time the
reference architecture was written, and the house rule is that a preview capability cannot silently
become a production dependency. This app therefore takes the documented fallback: a plain ACS group
call whose GUID is treated as a secret released only after authorization.

**The honest limitation of that choice:** a group-call locator is a bearer capability. Anyone who
obtains the GUID could join the media session even though the app never admitted them, and the app
cannot force them out of ACS — ``remove`` marks them removed and stops the app from serving them
anything, but the media session itself has no server-enforced allowlist. Moving to Rooms is the only
real fix, and it is recorded in the known-gaps section of ``meetingapp.md``.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

import db

from . import acs
from .errors import AppError
from .schema import (
    ensure_schema,
    lobby_requests,
    meeting_events,
    meeting_members,
    meeting_messages,
    meetings,
)

# db.get_engine() raises RuntimeError when nothing is configured — an ordinary state, not a bug — so
# it is caught alongside the database and OS errors. A missing dependency degrades, never 500s.
MEETING_ERRORS = (SQLAlchemyError, OSError, RuntimeError)

# ---- Domain constants ---------------------------------------------------------------------------

ROLES = ("organizer", "coorganizer", "presenter", "attendee")

# Which roles hold which authority. The server checks this; the UI merely mirrors it.
CAPABILITIES: dict[str, frozenset[str]] = {
    "meeting.edit": frozenset({"organizer"}),
    "meeting.cancel": frozenset({"organizer"}),
    "meeting.end": frozenset({"organizer", "coorganizer"}),
    "lobby.view": frozenset({"organizer", "coorganizer"}),
    "lobby.decide": frozenset({"organizer", "coorganizer"}),
    "member.role": frozenset({"organizer"}),
    "member.remove": frozenset({"organizer", "coorganizer"}),
    "content.share": frozenset({"organizer", "coorganizer", "presenter"}),
    "chat.post": frozenset(ROLES),
    "hand.raise": frozenset(ROLES),
    "reaction.send": frozenset(ROLES),
}

# Stored lifecycle. `open` (joinable) is derived — see the module docstring.
TRANSITIONS: dict[str, frozenset[str]] = {
    "scheduled": frozenset({"in_progress", "ended", "cancelled"}),
    "in_progress": frozenset({"ended"}),
    "ended": frozenset(),
    "cancelled": frozenset(),
}

# Who may skip the lobby.
ADMISSION_POLICIES = ("everyone", "invited", "organizer")

REACTIONS = ("like", "love", "applause", "laugh", "surprised", "sad")

# How long after a meeting's scheduled end it can still be joined. Generous on purpose: a meeting
# that overruns must not lock its own participants out.
JOIN_GRACE = timedelta(hours=4)

# A member is "present" while their client keeps polling. Without this the roster would depend on a
# leave request always arriving, and a closed laptop never sends one.
PRESENCE_TTL = timedelta(seconds=45)

INSTANT_DURATION = timedelta(hours=1)

MAX_TITLE = 300
MAX_MESSAGE = 4000
MAX_PAGE = 200

# Reactions are cheap to send and expensive to render, so they are throttled per person per meeting.
# In-process state is correct here only because the platform runs one worker on one instance (see
# AGENTS.md); a second worker would double the allowance rather than break anything.
REACTION_INTERVAL = 0.7
_reaction_seen: dict[tuple[str, str], float] = {}
_reaction_lock = threading.Lock()

# Ambiguity-free alphabet: no 0/o, 1/l/i.
_CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_code() -> str:
    pick = lambda n: "".join(secrets.choice(_CODE_ALPHABET) for _ in range(n))  # noqa: E731
    return f"{pick(3)}-{pick(4)}-{pick(3)}"


def _aware(value: datetime | None) -> datetime | None:
    """Postgres can hand back a naive datetime depending on the driver; normalise to UTC."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _engine():
    ensure_schema()
    return db.get_engine()


# ---- Serialisation ------------------------------------------------------------------------------


def _is_open(row) -> bool:
    """Joinable right now? Derived, never stored — see the module docstring."""
    if row.status not in ("scheduled", "in_progress"):
        return False
    ends = _aware(row.ends_at)
    return ends is None or _now() <= ends + JOIN_GRACE


def _meeting_dict(row) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "title": row.title,
        "startsAt": _aware(row.starts_at).isoformat(),
        "endsAt": _aware(row.ends_at).isoformat(),
        "status": row.status,
        "open": _is_open(row),
        "admission": row.admission,
        "version": row.version,
        "organizer": {"sub": row.organizer_sub, "name": row.organizer_name},
    }


def _member_dict(row, *, present: bool) -> dict:
    return {
        "sub": row.google_sub,
        "name": row.display_name,
        "email": row.email,
        "picture": row.picture_url,
        "role": row.role,
        "state": row.state,
        "present": present,
        "handRaised": row.hand_raised_at is not None,
        "handRaisedAt": _aware(row.hand_raised_at).isoformat() if row.hand_raised_at else None,
    }


def capabilities_for(role: str) -> list[str]:
    return sorted(name for name, roles in CAPABILITIES.items() if role in roles)


def _require(role: str | None, capability: str) -> None:
    if role is None:
        raise AppError("AUTH_FORBIDDEN", "You are not part of this meeting.")
    if role not in CAPABILITIES.get(capability, frozenset()):
        raise AppError(
            "ROLE_FORBIDDEN",
            "Your role does not allow that.",
            detail=f"role={role} capability={capability}",
        )


def _emit(
    connection,
    meeting_id: str,
    type_: str,
    *,
    actor_sub: str = "",
    actor_name: str = "",
    payload: dict | None = None,
    privileged: bool = False,
) -> None:
    connection.execute(
        meeting_events.insert().values(
            meeting_id=meeting_id,
            type=type_,
            actor_sub=actor_sub,
            actor_name=actor_name,
            payload=json.dumps(payload or {}),
            privileged=privileged,
            created_at=_now(),
        )
    )


# ---- Reading ------------------------------------------------------------------------------------


def _load(connection, meeting_id: str):
    row = connection.execute(
        select(meetings).where(meetings.c.id == meeting_id)
    ).one_or_none()
    if row is None:
        raise AppError("MEETING_NOT_FOUND")
    return row


def _member(connection, meeting_id: str, sub: str):
    return connection.execute(
        select(meeting_members).where(
            and_(
                meeting_members.c.meeting_id == meeting_id,
                meeting_members.c.google_sub == sub,
            )
        )
    ).one_or_none()


def _role_of(connection, row, sub: str) -> str | None:
    """The caller's role, with the organizer always authoritative even if their row is missing."""
    if row.organizer_sub == sub:
        return "organizer"
    member = _member(connection, meeting_id=row.id, sub=sub)
    if member is None or member.state == "removed":
        return None
    return member.role


def _assert_live(row) -> None:
    if row.status == "cancelled":
        raise AppError("MEETING_CANCELLED")
    if row.status == "ended":
        raise AppError("MEETING_ENDED")


# ---- Creating and editing -----------------------------------------------------------------------


def _person_fields(user: dict) -> tuple[str, str, str, str]:
    sub = user.get("sub") or ""
    name = user.get("name") or user.get("email") or "Someone"
    return sub, name, user.get("email") or "", user.get("picture") or ""


def _clean_title(title: str, fallback: str) -> str:
    title = (title or "").strip()[:MAX_TITLE]
    return title or fallback


def _parse_dt(value, field: str) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise AppError("VALIDATION_FAILED", f"{field} is not a valid time.") from None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def create(
    user: dict,
    *,
    title: str = "",
    starts_at=None,
    ends_at=None,
    admission: str = "invited",
    invitees: list[str] | None = None,
    instant: bool = False,
) -> dict:
    """Create a scheduled or instant meeting owned by ``user``."""
    sub, name, _email, _picture = _person_fields(user)
    if not sub:
        raise AppError("AUTH_REQUIRED")
    if admission not in ADMISSION_POLICIES:
        raise AppError("VALIDATION_FAILED", "Unknown admission policy.")

    now = _now()
    if instant:
        start, end = now, now + INSTANT_DURATION
    else:
        start = _parse_dt(starts_at, "starts_at") if starts_at else now
        end = _parse_dt(ends_at, "ends_at") if ends_at else start + INSTANT_DURATION
    if end <= start:
        raise AppError("VALIDATION_FAILED", "The meeting must end after it starts.")

    meeting_id = uuid.uuid4().hex
    row = {
        "id": meeting_id,
        "organizer_sub": sub,
        "organizer_name": name,
        "title": _clean_title(title, "Instant meeting" if instant else "Meeting"),
        "starts_at": start,
        "ends_at": end,
        "status": "scheduled",
        "admission": admission,
        # The media locator. Generated up front so a meeting always has one, and never sent to a
        # browser until join_grant has authorised that browser.
        "acs_group_id": str(uuid.uuid4()),
        "version": 1,
        "created_at": now,
        "updated_at": now,
    }

    with _engine().begin() as connection:
        # The code is short and human-enterable, so a collision is possible rather than impossible.
        for attempt in range(6):
            row["code"] = _new_code()
            try:
                with connection.begin_nested():
                    connection.execute(meetings.insert().values(**row))
                break
            except SQLAlchemyError:
                if attempt == 5:
                    raise
        _upsert_member(
            connection,
            meeting_id,
            user,
            role="organizer",
            state="invited",
        )
        for invitee in invitees or []:
            if invitee and invitee != sub:
                _upsert_member(
                    connection,
                    meeting_id,
                    {"sub": invitee},
                    role="attendee",
                    state="invited",
                )
        _emit(
            connection,
            meeting_id,
            "meeting.created",
            actor_sub=sub,
            actor_name=name,
            payload={"title": row["title"]},
        )
        return _meeting_dict(_load(connection, meeting_id))


def _upsert_member(connection, meeting_id: str, user: dict, *, role: str, state: str) -> None:
    """Insert a membership, leaving an existing role and richer identity alone.

    Deliberately non-destructive: joining must never demote an organizer, and a directory-less
    invitee (a bare ``sub``) must never blank out a name the person already has.
    """
    sub, name, email, picture = _person_fields(user)
    now = _now()
    statement = pg_insert(meeting_members).values(
        meeting_id=meeting_id,
        google_sub=sub,
        role=role,
        state=state,
        display_name=name if user.get("name") or user.get("email") else "",
        email=email,
        picture_url=picture,
        invited_at=now,
    )
    updates = {}
    if user.get("name") or user.get("email"):
        updates = {
            "display_name": statement.excluded.display_name,
            "email": statement.excluded.email,
            "picture_url": statement.excluded.picture_url,
        }
    if not updates:
        connection.execute(
            statement.on_conflict_do_nothing(
                index_elements=["meeting_id", "google_sub"]
            )
        )
        return
    connection.execute(
        statement.on_conflict_do_update(
            index_elements=["meeting_id", "google_sub"], set_=updates
        )
    )


def update_meeting(user: dict, meeting_id: str, *, version: int | None = None, **fields) -> dict:
    """Edit a meeting. ``version`` enables optimistic concurrency; a stale one is a ``CONFLICT``."""
    sub, name, _e, _p = _person_fields(user)
    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _require(_role_of(connection, row, sub), "meeting.edit")
        _assert_live(row)
        if version is not None and int(version) != row.version:
            raise AppError(
                "CONFLICT",
                "Someone else changed this meeting first.",
                detail=f"sent={version} current={row.version}",
            )

        values: dict = {}
        if "title" in fields:
            values["title"] = _clean_title(fields["title"], row.title)
        if "admission" in fields:
            if fields["admission"] not in ADMISSION_POLICIES:
                raise AppError("VALIDATION_FAILED", "Unknown admission policy.")
            values["admission"] = fields["admission"]
        if fields.get("starts_at"):
            values["starts_at"] = _parse_dt(fields["starts_at"], "starts_at")
        if fields.get("ends_at"):
            values["ends_at"] = _parse_dt(fields["ends_at"], "ends_at")
        start = values.get("starts_at", _aware(row.starts_at))
        end = values.get("ends_at", _aware(row.ends_at))
        if end <= start:
            raise AppError("VALIDATION_FAILED", "The meeting must end after it starts.")
        if not values:
            return _meeting_dict(row)

        values["version"] = row.version + 1
        values["updated_at"] = _now()
        connection.execute(meetings.update().where(meetings.c.id == meeting_id).values(**values))
        _emit(
            connection,
            meeting_id,
            "meeting.updated",
            actor_sub=sub,
            actor_name=name,
            payload={"fields": sorted(k for k in values if k not in ("version", "updated_at"))},
        )
        return _meeting_dict(_load(connection, meeting_id))


def _transition(connection, row, to: str, *, actor: dict, extra: dict | None = None) -> None:
    if to not in TRANSITIONS.get(row.status, frozenset()):
        if row.status == to:
            return  # idempotent: ending an ended meeting is success, not an error
        raise AppError(
            "CONFLICT",
            "That meeting is no longer in a state where this is possible.",
            detail=f"{row.status} -> {to}",
        )
    sub, name, _e, _p = _person_fields(actor)
    values = {"status": to, "updated_at": _now(), "version": row.version + 1}
    if to == "in_progress":
        values["started_at"] = _now()
    if to in ("ended", "cancelled"):
        values["ended_at"] = _now()
    connection.execute(meetings.update().where(meetings.c.id == row.id).values(**values))
    _emit(
        connection,
        row.id,
        f"meeting.{to}",
        actor_sub=sub,
        actor_name=name,
        payload=extra or {},
    )


def cancel(user: dict, meeting_id: str) -> dict:
    sub, _n, _e, _p = _person_fields(user)
    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _require(_role_of(connection, row, sub), "meeting.cancel")
        _transition(connection, row, "cancelled", actor=user)
        return _meeting_dict(_load(connection, meeting_id))


def end(user: dict, meeting_id: str) -> dict:
    """End for all: close the meeting and mark everyone left."""
    sub, _n, _e, _p = _person_fields(user)
    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _require(_role_of(connection, row, sub), "meeting.end")
        _transition(connection, row, "ended", actor=user)
        connection.execute(
            meeting_members.update()
            .where(
                and_(
                    meeting_members.c.meeting_id == meeting_id,
                    meeting_members.c.state == "joined",
                )
            )
            .values(state="left", left_at=_now(), hand_raised_at=None)
        )
        connection.execute(
            lobby_requests.update()
            .where(
                and_(
                    lobby_requests.c.meeting_id == meeting_id,
                    lobby_requests.c.state == "waiting",
                )
            )
            .values(state="cancelled", decided_at=_now(), decided_by=sub)
        )
        return _meeting_dict(_load(connection, meeting_id))


# ---- Finding ------------------------------------------------------------------------------------


def resolve_code(code: str) -> dict:
    """Turn a human-entered join code into a meeting. Whitespace and dashes are forgiving."""
    normalised = "".join(ch for ch in (code or "").lower() if ch.isalnum())
    if not normalised:
        raise AppError("VALIDATION_FAILED", "Enter a meeting code.")
    with _engine().connect() as connection:
        rows = connection.execute(
            select(meetings).where(meetings.c.status != "cancelled")
        ).all()
    for row in rows:
        if "".join(ch for ch in row.code if ch.isalnum()) == normalised:
            return _meeting_dict(row)
    raise AppError("MEETING_NOT_FOUND", "No meeting has that code.")


def get(user: dict, meeting_id: str) -> dict:
    sub, _n, _e, _p = _person_fields(user)
    with _engine().connect() as connection:
        row = _load(connection, meeting_id)
        role = _role_of(connection, row, sub)
    payload = _meeting_dict(row)
    payload["myRole"] = role
    return payload


def list_range(user: dict, start: datetime, end: datetime, *, limit: int = MAX_PAGE) -> list[dict]:
    """Meetings the caller organises or belongs to that overlap ``[start, end)``."""
    sub, _n, _e, _p = _person_fields(user)
    with _engine().connect() as connection:
        mine = select(meeting_members.c.meeting_id).where(
            and_(
                meeting_members.c.google_sub == sub,
                meeting_members.c.state != "removed",
            )
        )
        rows = connection.execute(
            select(meetings)
            .where(
                and_(
                    meetings.c.status != "cancelled",
                    meetings.c.starts_at < end,
                    meetings.c.ends_at > start,
                    or_(meetings.c.organizer_sub == sub, meetings.c.id.in_(mine)),
                )
            )
            .order_by(meetings.c.starts_at)
            .limit(limit)
        ).all()
    return [_meeting_dict(row) for row in rows]


def _layout(events: list[dict]) -> list[dict]:
    """Assign side-by-side columns to overlapping events, the way the timeline renders them."""
    ordered = sorted(events, key=lambda e: (e["_start"], e["_end"]))
    group: list[dict] = []
    group_end = None
    out: list[dict] = []

    def flush(items: list[dict]) -> None:
        columns: list[float] = []
        for item in items:
            placed = False
            for index, free_at in enumerate(columns):
                if item["_start"] >= free_at:
                    columns[index] = item["_end"]
                    item["column"] = index
                    placed = True
                    break
            if not placed:
                item["column"] = len(columns)
                columns.append(item["_end"])
        for item in items:
            item["columns"] = max(1, len(columns))
        out.extend(items)

    for event in ordered:
        if group and group_end is not None and event["_start"] >= group_end:
            flush(group)
            group, group_end = [], None
        group.append(event)
        group_end = event["_end"] if group_end is None else max(group_end, event["_end"])
    if group:
        flush(group)
    return out


def calendar_day(user: dict, day: str = "", offset_minutes: int = 0) -> dict:
    """The caller's meetings for one local day, in the timeline's event shape.

    ``offset_minutes`` is the browser's ``getTimezoneOffset()`` — minutes to *add* to local time to
    get UTC — because the server stores UTC and "a day" is only meaningful in the viewer's zone.
    """
    try:
        offset = max(-14 * 60, min(14 * 60, int(offset_minutes)))
    except (TypeError, ValueError):
        offset = 0
    shift = timedelta(minutes=offset)

    if day:
        try:
            local_midnight = datetime.strptime(day[:10], "%Y-%m-%d")
        except ValueError:
            raise AppError("VALIDATION_FAILED", "date must be YYYY-MM-DD.") from None
    else:
        local_midnight = (_now() - shift).replace(hour=0, minute=0, second=0, microsecond=0)
        local_midnight = local_midnight.replace(tzinfo=None)

    start_utc = local_midnight.replace(tzinfo=timezone.utc) + shift
    end_utc = start_utc + timedelta(days=1)
    day_end = local_midnight + timedelta(days=1)

    def to_viewer_local(iso: str) -> datetime:
        """An ISO instant as the viewer's naive wall clock.

        ``startsAt`` carries the *server's* UTC offset, not the viewer's, so it has to be
        normalised to UTC before the viewer's offset is applied. Subtracting the offset from the
        string as-parsed double-shifts it — which rendered every event `offset` hours early.
        """
        return datetime.fromisoformat(iso).astimezone(timezone.utc).replace(tzinfo=None) - shift

    events = []
    for meeting in list_range(user, start_utc, end_utc):
        starts = to_viewer_local(meeting["startsAt"])
        ends = to_viewer_local(meeting["endsAt"])
        # Clip to the day so a meeting spanning midnight still renders inside the timeline.
        low = max(starts, local_midnight)
        high = min(ends, day_end)
        # Minutes from the day's start, not `hour * 60 + minute`: a meeting clipped at midnight
        # lands on the *next* day's 00:00 and would otherwise collapse to minute 0 of this one.
        low_minutes = int((low - local_midnight).total_seconds() // 60)
        high_minutes = int((high - local_midnight).total_seconds() // 60)
        events.append(
            {
                "id": meeting["id"],
                "meetingId": meeting["id"],
                "code": meeting["code"],
                "title": meeting["title"],
                "subtitle": meeting["organizer"]["name"],
                "category": "meeting" if meeting["status"] != "in_progress" else "live",
                "status": meeting["status"],
                "open": meeting["open"],
                "start": f"{low_minutes // 60}:{low_minutes % 60:02d}",
                "end": f"{high_minutes // 60}:{high_minutes % 60:02d}",
                "tentative": False,
                "_start": low_minutes,
                "_end": max(high_minutes, low_minutes + 15),
            }
        )

    laid_out = _layout(events)
    for event in laid_out:
        event.pop("_start", None)
        event.pop("_end", None)
    laid_out.sort(key=lambda e: (len(e["start"]), e["start"]))
    return {
        "date": local_midnight.strftime("%Y-%m-%d"),
        "label": local_midnight.strftime("%B"),
        "events": laid_out,
    }


# ---- Joining ------------------------------------------------------------------------------------


def request_join(user: dict, meeting_id: str) -> dict:
    """Ask to join. Returns the caller's admission state; the lobby is *outside* the call.

    Idempotent: one row per person per meeting, so a retry — or a second browser tab — resolves to
    the same terminal answer rather than queueing twice.
    """
    sub, name, email, picture = _person_fields(user)
    if not sub:
        raise AppError("AUTH_REQUIRED")

    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _assert_live(row)
        if not _is_open(row):
            raise AppError("MEETING_ENDED", "That meeting is no longer open to join.")

        member = _member(connection, meeting_id, sub)
        if member is not None and member.state == "removed":
            raise AppError("LOBBY_DENIED", "You were removed from this meeting.")

        bypass = (
            row.organizer_sub == sub
            or row.admission == "everyone"
            or (row.admission == "invited" and member is not None)
            or (member is not None and member.role in ("organizer", "coorganizer"))
        )
        if bypass:
            _admit_now(connection, row, user, decided_by=sub, announce=member is None)
            return {"state": "admitted", "meeting": _meeting_dict(row)}

        existing = connection.execute(
            select(lobby_requests).where(
                and_(
                    lobby_requests.c.meeting_id == meeting_id,
                    lobby_requests.c.google_sub == sub,
                )
            )
        ).one_or_none()
        if existing is not None and existing.state in ("admitted", "denied"):
            return {"state": existing.state, "meeting": _meeting_dict(row)}

        now = _now()
        statement = pg_insert(lobby_requests).values(
            meeting_id=meeting_id,
            google_sub=sub,
            display_name=name,
            email=email,
            picture_url=picture,
            state="waiting",
            requested_at=now,
        )
        connection.execute(
            statement.on_conflict_do_update(
                index_elements=["meeting_id", "google_sub"],
                set_={
                    "state": "waiting",
                    "requested_at": now,
                    "display_name": statement.excluded.display_name,
                    "picture_url": statement.excluded.picture_url,
                    "decided_at": None,
                    "decided_by": "",
                },
            )
        )
        if existing is None or existing.state != "waiting":
            # Privileged: only organizers and co-organizers may learn who is waiting.
            _emit(
                connection,
                meeting_id,
                "lobby.waiting",
                actor_sub=sub,
                actor_name=name,
                payload={"sub": sub, "name": name},
                privileged=True,
            )
        return {"state": "waiting", "meeting": _meeting_dict(row)}


def _admit_now(connection, row, user: dict, *, decided_by: str, announce: bool = True) -> None:
    sub, name, _e, _p = _person_fields(user)
    role = "organizer" if row.organizer_sub == sub else "attendee"
    _upsert_member(connection, row.id, user, role=role, state="invited")
    connection.execute(
        lobby_requests.update()
        .where(
            and_(
                lobby_requests.c.meeting_id == row.id,
                lobby_requests.c.google_sub == sub,
            )
        )
        .values(state="admitted", decided_at=_now(), decided_by=decided_by)
    )
    if announce:
        _emit(
            connection,
            row.id,
            "lobby.admitted",
            actor_sub=decided_by,
            actor_name=name,
            payload={"sub": sub, "name": name},
        )


def decide(user: dict, meeting_id: str, target_sub: str, *, admit: bool) -> dict:
    """Admit or deny a waiting person. Two organizers racing produce one terminal result."""
    sub, name, _e, _p = _person_fields(user)
    if not target_sub:
        raise AppError("VALIDATION_FAILED", "Who are you deciding about?")

    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _require(_role_of(connection, row, sub), "lobby.decide")
        _assert_live(row)

        request = connection.execute(
            select(lobby_requests).where(
                and_(
                    lobby_requests.c.meeting_id == meeting_id,
                    lobby_requests.c.google_sub == target_sub,
                )
            )
        ).one_or_none()
        if request is None:
            raise AppError("MEETING_NOT_FOUND", "That person is not waiting.")
        if request.state in ("admitted", "denied"):
            # Already decided — report the winner rather than overwriting it.
            return {"state": request.state, "sub": target_sub, "decided": False}

        if admit:
            _admit_now(
                connection,
                row,
                {
                    "sub": target_sub,
                    "name": request.display_name,
                    "email": request.email,
                    "picture": request.picture_url,
                },
                decided_by=sub,
            )
            return {"state": "admitted", "sub": target_sub, "decided": True}

        connection.execute(
            lobby_requests.update()
            .where(
                and_(
                    lobby_requests.c.meeting_id == meeting_id,
                    lobby_requests.c.google_sub == target_sub,
                )
            )
            .values(state="denied", decided_at=_now(), decided_by=sub)
        )
        _emit(
            connection,
            meeting_id,
            "lobby.denied",
            actor_sub=sub,
            actor_name=name,
            payload={"sub": target_sub},
            privileged=True,
        )
        return {"state": "denied", "sub": target_sub, "decided": True}


def join_grant(user: dict, meeting_id: str) -> dict:
    """Release the short-lived values the browser needs to enter the media session.

    This is the only place the ACS group id leaves the server, and it happens only after the member
    row proves the caller was admitted. The ACS token is minted per person and expires on its own.
    """
    sub, name, _e, _p = _person_fields(user)
    if not sub:
        raise AppError("AUTH_REQUIRED")
    if not acs.is_configured():
        raise AppError("ACS_TOKEN_FAILED", "Calling is not configured.")

    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _assert_live(row)
        if not _is_open(row):
            raise AppError("MEETING_ENDED", "That meeting is no longer open to join.")

        member = _member(connection, meeting_id, sub)
        if row.organizer_sub != sub and (member is None or member.state == "removed"):
            raise AppError("LOBBY_DENIED", "You have not been admitted to this meeting.")

        now = _now()
        if member is None:
            # Only reachable for the organizer, whose authority comes from the meeting row rather
            # than a member row. Re-materialise the row so presence and the roster stay truthful.
            _upsert_member(connection, meeting_id, user, role="organizer", state="invited")
            member = _member(connection, meeting_id, sub)
        connection.execute(
            meeting_members.update()
            .where(
                and_(
                    meeting_members.c.meeting_id == meeting_id,
                    meeting_members.c.google_sub == sub,
                )
            )
            .values(state="joined", joined_at=member.joined_at or now, seen_at=now)
        )
        if member is None or member.state != "joined":
            _emit(
                connection,
                meeting_id,
                "member.joined",
                actor_sub=sub,
                actor_name=name,
                payload={"sub": sub, "name": name},
            )
        if row.status == "scheduled":
            _transition(connection, row, "in_progress", actor=user)
        group_id = row.acs_group_id

    try:
        token = acs.issue_token(sub)
    except acs.ACS_ERRORS as exc:
        raise AppError("ACS_TOKEN_FAILED", detail=str(exc)) from exc
    return {"groupId": group_id, **token}


def leave(user: dict, meeting_id: str) -> dict:
    sub, name, _e, _p = _person_fields(user)
    with _engine().begin() as connection:
        _load(connection, meeting_id)
        member = _member(connection, meeting_id, sub)
        if member is None:
            return {"left": True}
        connection.execute(
            meeting_members.update()
            .where(
                and_(
                    meeting_members.c.meeting_id == meeting_id,
                    meeting_members.c.google_sub == sub,
                )
            )
            .values(state="left", left_at=_now(), hand_raised_at=None, seen_at=None)
        )
        if member.state == "joined":
            _emit(
                connection,
                meeting_id,
                "member.left",
                actor_sub=sub,
                actor_name=name,
                payload={"sub": sub, "name": name},
            )
    return {"left": True}


def set_role(user: dict, meeting_id: str, target_sub: str, role: str) -> dict:
    sub, name, _e, _p = _person_fields(user)
    if role not in ROLES:
        raise AppError("VALIDATION_FAILED", "Unknown role.")
    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _require(_role_of(connection, row, sub), "member.role")
        if target_sub == row.organizer_sub:
            raise AppError("VALIDATION_FAILED", "The organizer's role cannot be changed.")
        result = connection.execute(
            meeting_members.update()
            .where(
                and_(
                    meeting_members.c.meeting_id == meeting_id,
                    meeting_members.c.google_sub == target_sub,
                )
            )
            .values(role=role)
        )
        if not result.rowcount:
            raise AppError("MEETING_NOT_FOUND", "That person is not in this meeting.")
        _emit(
            connection,
            meeting_id,
            "member.role",
            actor_sub=sub,
            actor_name=name,
            payload={"sub": target_sub, "role": role},
        )
    return {"sub": target_sub, "role": role}


def remove_member(user: dict, meeting_id: str, target_sub: str) -> dict:
    """Remove someone from the *application's* meeting.

    Honest about its limits: with a group-call topology this stops the app serving them the meeting
    and revokes future join grants, but ACS has no server-enforced allowlist to eject them from the
    media session itself. See the module docstring.
    """
    sub, name, _e, _p = _person_fields(user)
    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _require(_role_of(connection, row, sub), "member.remove")
        if target_sub == row.organizer_sub:
            raise AppError("VALIDATION_FAILED", "The organizer cannot be removed.")
        connection.execute(
            meeting_members.update()
            .where(
                and_(
                    meeting_members.c.meeting_id == meeting_id,
                    meeting_members.c.google_sub == target_sub,
                )
            )
            .values(state="removed", left_at=_now(), hand_raised_at=None, seen_at=None)
        )
        connection.execute(
            lobby_requests.update()
            .where(
                and_(
                    lobby_requests.c.meeting_id == meeting_id,
                    lobby_requests.c.google_sub == target_sub,
                )
            )
            .values(state="denied", decided_at=_now(), decided_by=sub)
        )
        _emit(
            connection,
            meeting_id,
            "member.removed",
            actor_sub=sub,
            actor_name=name,
            payload={"sub": target_sub},
        )
    return {"sub": target_sub, "removed": True}


# ---- In-meeting -----------------------------------------------------------------------------------


def set_hand(user: dict, meeting_id: str, raised: bool) -> dict:
    sub, name, _e, _p = _person_fields(user)
    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _require(_role_of(connection, row, sub), "hand.raise")
        _assert_live(row)
        result = connection.execute(
            meeting_members.update()
            .where(
                and_(
                    meeting_members.c.meeting_id == meeting_id,
                    meeting_members.c.google_sub == sub,
                )
            )
            .values(hand_raised_at=_now() if raised else None)
        )
        if not result.rowcount:
            raise AppError("AUTH_FORBIDDEN", "You are not part of this meeting.")
        _emit(
            connection,
            meeting_id,
            "hand.raised" if raised else "hand.lowered",
            actor_sub=sub,
            actor_name=name,
            payload={"sub": sub, "name": name},
        )
    return {"handRaised": raised}


def react(user: dict, meeting_id: str, reaction: str) -> dict:
    sub, name, _e, _p = _person_fields(user)
    if reaction not in REACTIONS:
        raise AppError("VALIDATION_FAILED", "Unknown reaction.")

    key = (sub, meeting_id)
    with _reaction_lock:
        last = _reaction_seen.get(key, 0.0)
        now_mono = time.monotonic()
        if now_mono - last < REACTION_INTERVAL:
            raise AppError("RATE_LIMITED", "Slow down a little.")
        _reaction_seen[key] = now_mono

    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _require(_role_of(connection, row, sub), "reaction.send")
        _assert_live(row)
        _emit(
            connection,
            meeting_id,
            "reaction",
            actor_sub=sub,
            actor_name=name,
            payload={"reaction": reaction, "sub": sub, "name": name},
        )
    return {"reaction": reaction}


def post_message(user: dict, meeting_id: str, body: str, client_key: str = "") -> dict:
    """Post to the meeting's chat. ``client_key`` makes a retried send idempotent."""
    sub, name, _e, _p = _person_fields(user)
    text = (body or "").strip()[:MAX_MESSAGE]
    if not text:
        raise AppError("VALIDATION_FAILED", "Write something first.")
    key = (client_key or uuid.uuid4().hex)[:64]

    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        _require(_role_of(connection, row, sub), "chat.post")
        _assert_live(row)
        statement = (
            pg_insert(meeting_messages)
            .values(
                meeting_id=meeting_id,
                sender_sub=sub,
                sender_name=name,
                body=text,
                client_key=key,
                created_at=_now(),
            )
            .on_conflict_do_nothing(index_elements=["meeting_id", "client_key"])
            .returning(meeting_messages.c.seq)
        )
        created = connection.execute(statement).one_or_none()
        if created is None:  # the retry of an already-accepted send
            existing = connection.execute(
                select(meeting_messages.c.seq).where(
                    and_(
                        meeting_messages.c.meeting_id == meeting_id,
                        meeting_messages.c.client_key == key,
                    )
                )
            ).one_or_none()
            return {"seq": existing.seq if existing else None, "duplicate": True}
    return {"seq": created.seq, "duplicate": False}


# ---- The viewer's projection ---------------------------------------------------------------------


def state(
    user: dict,
    meeting_id: str,
    *,
    since: int = 0,
    message_since: int = 0,
) -> dict:
    """Everything the caller is allowed to know about a meeting, plus what is new since a cursor.

    One poll serves the whole screen: lifecycle, roster, my own admission state, the privileged
    lobby (only for those who may see it), new events and new chat. Events and chat have separate
    cursors because they come from separate sequences.
    """
    sub, name, _e, _p = _person_fields(user)
    if not sub:
        raise AppError("AUTH_REQUIRED")

    with _engine().begin() as connection:
        row = _load(connection, meeting_id)
        role = _role_of(connection, row, sub)
        member = _member(connection, meeting_id, sub)

        my_lobby = connection.execute(
            select(lobby_requests.c.state).where(
                and_(
                    lobby_requests.c.meeting_id == meeting_id,
                    lobby_requests.c.google_sub == sub,
                )
            )
        ).one_or_none()
        lobby_state = my_lobby.state if my_lobby else None

        # Removed means out, even if a stale lobby row survives the removal.
        if member is not None and member.state == "removed":
            raise AppError("AUTH_FORBIDDEN", "You were removed from this meeting.")
        # Neither a member nor a waiting arrival: reveal nothing but that the meeting exists.
        if role is None and lobby_state is None:
            raise AppError("AUTH_FORBIDDEN", "You are not part of this meeting.")

        # Someone in the lobby is *outside* the meeting, so they get the minimum that lets them
        # wait: the meeting's identity and their own admission state. No roster, no events, no
        # chat — waiting must not be a way to watch a meeting you were never let into.
        if role is None:
            return {
                "meeting": _meeting_dict(row),
                "me": {
                    "sub": sub,
                    "name": name,
                    "role": None,
                    "state": None,
                    "lobbyState": lobby_state,
                    "handRaised": False,
                    "capabilities": [],
                },
                "roster": [],
                "presentCount": 0,
                "lobbyCount": 0,
                "lobby": [],
                "events": [],
                "seq": int(since or 0),
                "messages": [],
                "messageSeq": int(message_since or 0),
            }

        # Heartbeat. Only while actually in the call, so prejoin polling cannot fake presence.
        if member is not None and member.state == "joined":
            connection.execute(
                meeting_members.update()
                .where(
                    and_(
                        meeting_members.c.meeting_id == meeting_id,
                        meeting_members.c.google_sub == sub,
                    )
                )
                .values(seen_at=_now())
            )

        members = connection.execute(
            select(meeting_members)
            .where(
                and_(
                    meeting_members.c.meeting_id == meeting_id,
                    meeting_members.c.state != "removed",
                )
            )
            .order_by(meeting_members.c.invited_at)
        ).all()

        privileged = role in CAPABILITIES["lobby.view"]
        waiting_rows = connection.execute(
            select(lobby_requests)
            .where(
                and_(
                    lobby_requests.c.meeting_id == meeting_id,
                    lobby_requests.c.state == "waiting",
                )
            )
            .order_by(lobby_requests.c.requested_at)
        ).all()
        # The *count* is truthful for everyone — hiding the lobby must not make the app lie about
        # how many people are waiting. Only the identities are privileged.
        lobby = (
            [
                {
                    "sub": item.google_sub,
                    "name": item.display_name,
                    "email": item.email,
                    "picture": item.picture_url,
                    "requestedAt": _aware(item.requested_at).isoformat(),
                }
                for item in waiting_rows
            ]
            if privileged
            else []
        )

        event_rows = connection.execute(
            select(meeting_events)
            .where(
                and_(
                    meeting_events.c.meeting_id == meeting_id,
                    meeting_events.c.seq > int(since or 0),
                )
            )
            .order_by(meeting_events.c.seq)
            .limit(MAX_PAGE)
        ).all()

        message_rows = connection.execute(
            select(meeting_messages)
            .where(
                and_(
                    meeting_messages.c.meeting_id == meeting_id,
                    meeting_messages.c.seq > int(message_since or 0),
                )
            )
            .order_by(meeting_messages.c.seq)
            .limit(MAX_PAGE)
        ).all()

    cutoff = _now() - PRESENCE_TTL
    roster = [
        _member_dict(
            item,
            present=item.state == "joined"
            and _aware(item.seen_at) is not None
            and _aware(item.seen_at) >= cutoff,
        )
        for item in members
    ]

    payload = _meeting_dict(row)
    # Privileged events carry lobby identities, so they are removed for everyone else rather than
    # merely hidden — a single broadcast payload must never contain data a subscriber cannot see.
    events = [
        {
            "seq": item.seq,
            "type": item.type,
            "actor": {"sub": item.actor_sub, "name": item.actor_name},
            "payload": json.loads(item.payload or "{}"),
            "at": _aware(item.created_at).isoformat(),
        }
        for item in event_rows
        if privileged or not item.privileged
    ]
    messages = [
        {
            "seq": item.seq,
            "sub": item.sender_sub,
            "name": item.sender_name,
            "body": item.body,
            "at": _aware(item.created_at).isoformat(),
            "mine": item.sender_sub == sub,
        }
        for item in message_rows
    ]

    payload = _meeting_dict(row)
    return {
        "meeting": payload,
        "me": {
            "sub": sub,
            "name": name,
            "role": role,
            "state": member.state if member else None,
            "lobbyState": lobby_state,
            "handRaised": bool(member and member.hand_raised_at),
            "capabilities": capabilities_for(role) if role else [],
        },
        "roster": roster,
        "presentCount": sum(1 for item in roster if item["present"]),
        # Truthful aggregate for everyone; identities only for those allowed to see them.
        "lobbyCount": len(waiting_rows),
        "lobby": lobby,
        "events": events,
        "seq": event_rows[-1].seq if event_rows else int(since or 0),
        "messages": messages,
        "messageSeq": message_rows[-1].seq if message_rows else int(message_since or 0),
    }


def purge(meeting_id: str) -> None:  # pragma: no cover - operational helper
    """Delete a meeting and everything attached to it. Used by tests and manual cleanup."""
    with _engine().begin() as connection:
        for table in (meeting_events, meeting_messages, lobby_requests, meeting_members):
            connection.execute(delete(table).where(table.c.meeting_id == meeting_id))
        connection.execute(delete(meetings).where(meetings.c.id == meeting_id))


__all__ = [
    "ADMISSION_POLICIES",
    "CAPABILITIES",
    "MEETING_ERRORS",
    "REACTIONS",
    "ROLES",
    "calendar_day",
    "cancel",
    "capabilities_for",
    "create",
    "decide",
    "end",
    "get",
    "join_grant",
    "leave",
    "list_range",
    "post_message",
    "purge",
    "react",
    "remove_member",
    "request_join",
    "resolve_code",
    "set_hand",
    "set_role",
    "state",
    "update_meeting",
]
