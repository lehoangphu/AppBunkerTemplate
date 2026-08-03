"""Reading and writing LegalRally's data.

The one invariant this module exists to protect: **a run's snapshot is written once**. ``create_run``
is the only function that supplies ``target_seconds``, ``polyline`` and ``spans_json``, and no update
statement anywhere touches those columns. That is what makes "once you accept the challenge it is a
race against time" a property of the system rather than a promise in the UI.

Leaderboards are queries, not a table. Keeping them derived means a voided run simply stops matching
the ``status = 'finished'`` filter — there is no second place to remember to delete it from.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import and_, func, or_, select

import db

from .schema import ensure_schema, friends, profiles, run_samples, routes, runs, telemetry

# How many breadcrumbs to keep per run. Enough to verify a time, not enough to be a movement diary.
MAX_SAMPLES_PER_RUN = 600

_HANDLE_CLEAN = re.compile(r"[^a-z0-9]+")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def signature_for(origin: tuple[float, float], destination: tuple[float, float]) -> str:
    """A stable id for "this commute", so separate drivers' runs land on one leaderboard.

    Coordinates are rounded to roughly 100 m before hashing: two people setting off from the same
    car park should share a board, but the next suburb over should not.
    """
    raw = "%.3f,%.3f>%.3f,%.3f" % (origin[0], origin[1], destination[0], destination[1])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:40]


def _handle_from(user: dict) -> str:
    base = (user.get("name") or user.get("email") or "driver").split("@")[0].lower()
    base = _HANDLE_CLEAN.sub("", base)[:20] or "driver"
    return base


def ensure_profile(user: dict) -> dict:
    """Create or refresh the signed-in driver's profile, returning it."""
    ensure_schema()
    sub = user["sub"]
    with db.get_engine().begin() as connection:
        row = connection.execute(
            select(profiles).where(profiles.c.user_sub == sub)
        ).mappings().first()
        if row:
            connection.execute(
                profiles.update()
                .where(profiles.c.user_sub == sub)
                .values(
                    display_name=user.get("name") or row["display_name"],
                    avatar_url=user.get("picture") or row["avatar_url"],
                )
            )
            return {**dict(row), "display_name": user.get("name") or row["display_name"]}

        handle = _handle_from(user)
        taken = connection.execute(
            select(profiles.c.handle).where(profiles.c.handle.like(f"{handle}%"))
        ).scalars().all()
        if handle in taken:
            suffix = 2
            while f"{handle}{suffix}" in taken:
                suffix += 1
            handle = f"{handle}{suffix}"

        values = {
            "user_sub": sub,
            "handle": handle,
            "display_name": user.get("name") or handle,
            "avatar_url": user.get("picture") or "",
            "units": "metric",
            "consent_at": None,
            "created_at": _now(),
        }
        connection.execute(profiles.insert().values(**values))
        return values


def record_consent(sub: str) -> None:
    ensure_schema()
    with db.get_engine().begin() as connection:
        connection.execute(
            profiles.update().where(profiles.c.user_sub == sub).values(consent_at=_now())
        )


def set_units(sub: str, units: str) -> None:
    ensure_schema()
    with db.get_engine().begin() as connection:
        connection.execute(
            profiles.update()
            .where(profiles.c.user_sub == sub)
            .values(units="imperial" if units == "imperial" else "metric")
        )


def upsert_route(
    *,
    signature: str,
    owner_sub: str | None,
    origin: dict,
    destination: dict,
) -> int:
    """Remember this commute, once, so runs can hang off it."""
    ensure_schema()
    with db.get_engine().begin() as connection:
        existing = connection.execute(
            select(routes.c.id).where(routes.c.signature == signature).limit(1)
        ).scalar()
        if existing:
            return int(existing)
        result = connection.execute(
            routes.insert()
            .values(
                signature=signature,
                owner_sub=owner_sub,
                name=f"{origin.get('label') or 'Start'} → {destination.get('label') or 'Finish'}"[:160],
                origin_label=origin.get("label") or "",
                origin_lat=float(origin["lat"]),
                origin_lng=float(origin["lng"]),
                dest_label=destination.get("label") or "",
                dest_lat=float(destination["lat"]),
                dest_lng=float(destination["lng"]),
                created_at=_now(),
            )
            .returning(routes.c.id)
        )
        return int(result.scalar())


def create_run(
    *,
    signature: str,
    route_id: int | None,
    user_sub: str | None,
    persona: str,
    target_seconds: int,
    distance_m: int,
    encoded_polyline: str,
    profile: dict,
    demo: bool,
) -> dict:
    """Start a run. This is the **only** place ``target_seconds`` and the snapshot are ever written."""
    ensure_schema()
    run_id = str(uuid.uuid4())
    started_at = _now()
    with db.get_engine().begin() as connection:
        connection.execute(
            runs.insert().values(
                id=run_id,
                signature=signature,
                route_id=route_id,
                user_sub=user_sub,
                persona=persona,
                target_seconds=int(target_seconds),
                distance_m=int(distance_m),
                travelled_m=0,
                status="running",
                demo=bool(demo),
                polyline=encoded_polyline,
                spans_json=json.dumps(profile, separators=(",", ":")),
                started_at=started_at,
            )
        )
    return {"id": run_id, "started_at": started_at, "target_seconds": int(target_seconds)}


def get_run(run_id: str) -> dict | None:
    ensure_schema()
    with db.get_engine().connect() as connection:
        row = connection.execute(select(runs).where(runs.c.id == run_id)).mappings().first()
    return dict(row) if row else None


def update_progress(
    run_id: str,
    *,
    travelled_m: int,
    over_limit_seconds: int,
    max_speed_mps: float,
    avg_speed_mps: float,
) -> None:
    """Mutable progress only. Note what is absent: target_seconds, polyline, spans_json."""
    ensure_schema()
    with db.get_engine().begin() as connection:
        connection.execute(
            runs.update()
            .where(runs.c.id == run_id)
            .values(
                travelled_m=int(travelled_m),
                over_limit_seconds=int(over_limit_seconds),
                max_speed_mps=float(max_speed_mps),
                avg_speed_mps=float(avg_speed_mps),
            )
        )


def count_reroute(run_id: str) -> int:
    """Going off course is a statistic, not a penalty and not a reprieve."""
    ensure_schema()
    with db.get_engine().begin() as connection:
        connection.execute(
            runs.update()
            .where(runs.c.id == run_id)
            .values(reroute_count=runs.c.reroute_count + 1)
        )
        return int(
            connection.execute(
                select(runs.c.reroute_count).where(runs.c.id == run_id)
            ).scalar()
            or 0
        )


def finish_run(
    run_id: str,
    *,
    actual_seconds: int,
    delta_seconds: int,
    status: str,
    void_reason: str,
    points: int,
    travelled_m: int,
    over_limit_seconds: int,
    max_speed_mps: float,
    avg_speed_mps: float,
) -> None:
    ensure_schema()
    with db.get_engine().begin() as connection:
        connection.execute(
            runs.update()
            .where(runs.c.id == run_id)
            .values(
                actual_seconds=int(actual_seconds),
                delta_seconds=int(delta_seconds),
                status=status,
                void_reason=void_reason,
                points=int(points),
                travelled_m=int(travelled_m),
                over_limit_seconds=int(over_limit_seconds),
                max_speed_mps=float(max_speed_mps),
                avg_speed_mps=float(avg_speed_mps),
                finished_at=_now(),
            )
        )


def add_samples(run_id: str, samples: list[dict]) -> None:
    if not samples:
        return
    ensure_schema()
    with db.get_engine().begin() as connection:
        existing = connection.execute(
            select(func.count()).select_from(run_samples).where(run_samples.c.run_id == run_id)
        ).scalar()
        room = MAX_SAMPLES_PER_RUN - int(existing or 0)
        if room <= 0:
            return
        connection.execute(
            run_samples.insert(),
            [
                {
                    "run_id": run_id,
                    "t_offset_s": int(s.get("t", 0)),
                    "lat": float(s["lat"]),
                    "lng": float(s["lng"]),
                    "speed_mps": float(s.get("speed") or 0.0),
                    "limit_mps": float(s.get("limit") or 0.0),
                }
                for s in samples[:room]
            ],
        )


MAX_TELEMETRY_PER_RUN = 4000

# The event kinds the client may write. An unknown kind is dropped rather than stored, so a stale
# client cannot fill the table with a typo.
TELEMETRY_KINDS = {
    "env",        # once per run: device, permissions, capabilities
    "fix",        # a GPS fix and what route matching made of it
    "maneuver",   # the on-screen instruction changed
    "spoke",      # a voice line was issued
    "offroute",   # a fix landed beyond the off-route threshold
    "reroute",    # new guidance requested / received
    "void",       # the server voided the run
    "arrive",     # the drive ended by reaching the destination
    "wake",       # screen wake lock acquired / lost
    "visibility", # the page was backgrounded or restored
    "note",       # anything else, with `detail`
}


def add_telemetry(run_id: str, events: list[dict], user_sub: str | None = None) -> int:
    """Append diagnostic events for a run. Returns how many were stored.

    Capped per run so a device stuck in a loop cannot grow the table without bound, and unknown
    kinds are dropped. Callers treat a failure here as nothing at all — telemetry must never be
    able to interrupt a drive.
    """
    if not events:
        return 0
    ensure_schema()
    now = _now()
    with db.get_engine().begin() as connection:
        existing = connection.execute(
            select(func.count()).select_from(telemetry).where(telemetry.c.run_id == run_id)
        ).scalar()
        room = MAX_TELEMETRY_PER_RUN - int(existing or 0)
        if room <= 0:
            return 0

        rows = []
        for event in events[:room]:
            kind = str(event.get("kind") or "")
            if kind not in TELEMETRY_KINDS:
                continue
            detail = event.get("detail")
            rows.append(
                {
                    "run_id": run_id,
                    "user_sub": user_sub,
                    "t_offset_ms": int(_number(event.get("t"), 0)),
                    "kind": kind,
                    "lat": _optional_number(event.get("lat")),
                    "lng": _optional_number(event.get("lng")),
                    "accuracy_m": _optional_number(event.get("accuracy")),
                    "heading_deg": _optional_number(event.get("heading")),
                    "speed_mps": _optional_number(event.get("speed")),
                    "match_offset_m": _optional_number(event.get("matchOffset")),
                    "along_m": _optional_number(event.get("along")),
                    "accepted": None if event.get("accepted") is None else bool(event.get("accepted")),
                    "reason": str(event.get("reason") or "")[:32],
                    "maneuver_index": (
                        None
                        if event.get("maneuverIndex") is None
                        else int(_number(event.get("maneuverIndex"), 0))
                    ),
                    "maneuver_text": str(event.get("maneuverText") or "")[:400],
                    "detail": (
                        detail if isinstance(detail, str) else json.dumps(detail, default=str)
                    )[:2000]
                    if detail is not None
                    else "",
                    "created_at": now,
                }
            )
        if not rows:
            return 0
        connection.execute(telemetry.insert(), rows)
        return len(rows)


def _number(value, fallback: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return fallback
    return fallback if result != result or result in (float("inf"), float("-inf")) else result


def _optional_number(value):
    if value is None or value == "":
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return None if result != result or result in (float("inf"), float("-inf")) else result


def telemetry_for(run_id: str, limit: int = 4000) -> list[dict]:
    """The raw trace for one run, oldest first."""
    ensure_schema()
    with db.get_engine().connect() as connection:
        rows = connection.execute(
            select(telemetry)
            .where(telemetry.c.run_id == run_id)
            .order_by(telemetry.c.t_offset_ms, telemetry.c.id)
            .limit(limit)
        ).mappings()
        return [
            {
                "t": int(row["t_offset_ms"]),
                "kind": row["kind"],
                "lat": row["lat"],
                "lng": row["lng"],
                "accuracy": row["accuracy_m"],
                "heading": row["heading_deg"],
                "speed": row["speed_mps"],
                "matchOffset": row["match_offset_m"],
                "along": row["along_m"],
                "accepted": row["accepted"],
                "reason": row["reason"],
                "maneuverIndex": row["maneuver_index"],
                "maneuverText": row["maneuver_text"],
                "detail": row["detail"],
            }
            for row in rows
        ]


def diagnose(events: list[dict]) -> dict:
    """Turn a raw trace into the handful of numbers that explain a bad drive.

    Reading a few thousand rows by eye is not debugging. Everything measured here is something that
    has actually made guidance feel wrong: GPS too coarse to match a road, fixes arriving too slowly
    to give warning of a turn, matches landing far off the line, and instructions that changed and
    changed back — the signature of a driver being told about the wrong turn.
    """
    fixes = [e for e in events if e["kind"] == "fix"]
    accepted = [e for e in fixes if e.get("accepted")]
    rejected = [e for e in fixes if e.get("accepted") is False]
    accuracies = [e["accuracy"] for e in fixes if e.get("accuracy") is not None]
    offsets = [e["matchOffset"] for e in accepted if e.get("matchOffset") is not None]
    maneuvers = [e for e in events if e["kind"] == "maneuver"]

    gaps = []
    times = [e["t"] for e in fixes]
    for earlier, later in zip(times, times[1:]):
        if later > earlier:
            gaps.append(later - earlier)

    # A maneuver index that goes down has taken the driver backwards through the instruction list.
    # It is always a bug or a bad match, never something a road does.
    regressions = 0
    previous = None
    for event in maneuvers:
        index = event.get("maneuverIndex")
        if index is not None and previous is not None and index < previous:
            regressions += 1
        if index is not None:
            previous = index

    reasons: dict[str, int] = {}
    for event in rejected:
        reasons[event.get("reason") or "unknown"] = reasons.get(event.get("reason") or "unknown", 0) + 1

    duration_ms = max((e["t"] for e in events), default=0)
    return {
        "events": len(events),
        "durationMs": duration_ms,
        "fixes": len(fixes),
        "fixesAccepted": len(accepted),
        "fixesRejected": len(rejected),
        "rejectionReasons": reasons,
        "accuracyM": _spread(accuracies),
        "matchOffsetM": _spread(offsets),
        "fixGapMs": _spread(gaps),
        "maneuverChanges": len(maneuvers),
        "maneuverRegressions": regressions,
        "offRoute": sum(1 for e in events if e["kind"] == "offroute"),
        "reroutes": sum(1 for e in events if e["kind"] == "reroute"),
        "backgrounded": sum(1 for e in events if e["kind"] == "visibility"),
        "concerns": _concerns(accuracies, offsets, gaps, regressions, len(rejected), len(fixes)),
    }


def _spread(values: list[float]) -> dict | None:
    if not values:
        return None
    ordered = sorted(values)
    return {
        "min": round(ordered[0], 1),
        "median": round(ordered[len(ordered) // 2], 1),
        "p95": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 1),
        "max": round(ordered[-1], 1),
    }


def _concerns(accuracies, offsets, gaps, regressions, rejected, fixes) -> list[str]:
    """Plain-English candidates for what went wrong, worst first."""
    out = []
    if regressions:
        out.append(
            f"The on-screen instruction went backwards {regressions} time(s). Guidance jumped to an "
            "earlier maneuver, which usually means a fix matched the wrong part of the route."
        )
    if fixes and rejected / max(1, fixes) > 0.3:
        out.append(
            f"{rejected} of {fixes} fixes were too poor to use for matching. The driver's position "
            "on the route was mostly inferred, so turn distances would have been stale."
        )
    if accuracies:
        median = sorted(accuracies)[len(accuracies) // 2]
        if median > 25:
            out.append(
                f"Median GPS accuracy was {median:.0f} m. Below about 25 m it is hard to tell one "
                "road from the one beside it, so the wrong street can be matched."
            )
    if gaps:
        median = sorted(gaps)[len(gaps) // 2]
        if median > 4000:
            out.append(
                f"Fixes arrived only every {median / 1000:.1f} s. At 50 km/h that is {median / 1000 * 14:.0f} m "
                "between updates, which is enough to pass a turn before being told about it."
            )
    if offsets:
        p95 = sorted(offsets)[min(len(offsets) - 1, int(len(offsets) * 0.95))]
        if p95 > 30:
            out.append(
                f"Matched positions sat up to {p95:.0f} m from the route line. The driver may have "
                "been on a parallel road, or the route geometry is coarse there."
            )
    if not out:
        out.append("Nothing anomalous. Positioning, timing and instruction order all look healthy.")
    return out


def streak_for(user_sub: str) -> int:
    """Consecutive finished, non-void runs ending at the most recent one.

    Simulated runs are skipped entirely rather than counted: a test drive scores nothing, so
    letting one extend a streak would mean keeping the streak alive without leaving the sofa.
    """
    ensure_schema()
    with db.get_engine().connect() as connection:
        rows = connection.execute(
            select(runs.c.status)
            .where(
                and_(
                    runs.c.user_sub == user_sub,
                    runs.c.finished_at.isnot(None),
                    runs.c.demo.is_(False),
                )
            )
            .order_by(runs.c.finished_at.desc())
            .limit(50)
        ).scalars().all()
    streak = 0
    for status in rows:
        if status != "finished":
            break
        streak += 1
    return streak


def _board_query(signature: str):
    """Best legal time per driver on one commute."""
    return (
        select(
            runs.c.user_sub,
            func.min(runs.c.actual_seconds).label("best"),
            func.count().label("attempts"),
            func.max(runs.c.points).label("points"),
        )
        .where(
            and_(
                runs.c.signature == signature,
                runs.c.status == "finished",
                runs.c.actual_seconds.isnot(None),
                runs.c.demo.is_(False),
            )
        )
        .group_by(runs.c.user_sub)
        .order_by(func.min(runs.c.actual_seconds).asc())
    )


def leaderboard(
    signature: str, *, viewer_sub: str | None = None, scope: str = "global", limit: int = 25
) -> list[dict]:
    ensure_schema()
    query = _board_query(signature).limit(limit)
    if scope == "friends" and viewer_sub:
        followees = select(friends.c.followee_sub).where(friends.c.follower_sub == viewer_sub)
        query = query.where(or_(runs.c.user_sub == viewer_sub, runs.c.user_sub.in_(followees)))

    with db.get_engine().connect() as connection:
        rows = connection.execute(query).mappings().all()
        subs = [r["user_sub"] for r in rows if r["user_sub"]]
        names = {}
        if subs:
            names = {
                p["user_sub"]: p
                for p in connection.execute(
                    select(profiles).where(profiles.c.user_sub.in_(subs))
                ).mappings()
            }

    board = []
    for position, row in enumerate(rows, start=1):
        person = names.get(row["user_sub"]) or {}
        board.append(
            {
                "rank": position,
                "handle": person.get("handle") or "anonymous",
                "name": person.get("display_name") or "Anonymous driver",
                "avatar": person.get("avatar_url") or "",
                "bestSeconds": int(row["best"] or 0),
                "attempts": int(row["attempts"] or 0),
                "points": int(row["points"] or 0),
                "you": bool(viewer_sub and row["user_sub"] == viewer_sub),
            }
        )
    return board


def history(user_sub: str, limit: int = 20) -> list[dict]:
    ensure_schema()
    with db.get_engine().connect() as connection:
        rows = connection.execute(
            select(
                runs.c.id,
                runs.c.signature,
                runs.c.persona,
                runs.c.target_seconds,
                runs.c.actual_seconds,
                runs.c.delta_seconds,
                runs.c.distance_m,
                runs.c.status,
                runs.c.void_reason,
                runs.c.points,
                runs.c.demo,
                runs.c.finished_at,
                routes.c.name,
            )
            .select_from(runs.outerjoin(routes, runs.c.route_id == routes.c.id))
            .where(and_(runs.c.user_sub == user_sub, runs.c.finished_at.isnot(None)))
            .order_by(runs.c.finished_at.desc())
            .limit(limit)
        ).mappings().all()

    return [
        {
            "id": row["id"],
            "signature": row["signature"],
            "route": row["name"] or "Unnamed commute",
            "persona": row["persona"],
            "targetSeconds": row["target_seconds"],
            "actualSeconds": row["actual_seconds"],
            "deltaSeconds": row["delta_seconds"],
            "distanceM": row["distance_m"],
            "status": row["status"],
            "voidReason": row["void_reason"],
            "points": row["points"],
            "demo": bool(row["demo"]),
            "finishedAt": row["finished_at"].isoformat() if row["finished_at"] else None,
        }
        for row in rows
    ]


def stats(user_sub: str) -> dict:
    """The numbers the profile card shows.

    Void runs count as attempts but win nothing. Simulated runs are excluded from every figure —
    the card is a record of real driving, so a test drive must not inflate distance, rallies won or
    anything else.
    """
    ensure_schema()
    real = and_(runs.c.user_sub == user_sub, runs.c.demo.is_(False))
    with db.get_engine().connect() as connection:
        totals = connection.execute(
            select(
                func.count().label("runs"),
                func.coalesce(func.sum(runs.c.points), 0).label("points"),
                func.coalesce(func.sum(runs.c.distance_m), 0).label("distance"),
            ).where(and_(real, runs.c.finished_at.isnot(None)))
        ).mappings().first()

        beaten = connection.execute(
            select(func.count()).where(
                and_(real, runs.c.status == "finished", runs.c.delta_seconds < 0)
            )
        ).scalar()

        rallies = connection.execute(
            select(func.count()).where(
                and_(
                    real,
                    runs.c.status == "finished",
                    runs.c.persona == "rally",
                    runs.c.delta_seconds < 0,
                )
            )
        ).scalar()

        voided = connection.execute(
            select(func.count()).where(and_(real, runs.c.status == "void"))
        ).scalar()

    return {
        "runs": int(totals["runs"] or 0),
        "points": int(totals["points"] or 0),
        "distanceM": int(totals["distance"] or 0),
        "targetsBeaten": int(beaten or 0),
        "ralliesWon": int(rallies or 0),
        "voided": int(voided or 0),
        "streak": streak_for(user_sub),
    }


def follow(follower_sub: str, handle: str) -> dict:
    """Follow another driver by handle. Returns the followed profile."""
    ensure_schema()
    with db.get_engine().begin() as connection:
        target = connection.execute(
            select(profiles).where(profiles.c.handle == handle.strip().lower())
        ).mappings().first()
        if not target:
            raise LookupError("No driver with that handle.")
        if target["user_sub"] == follower_sub:
            raise ValueError("You are already yourself.")
        exists = connection.execute(
            select(friends.c.followee_sub).where(
                and_(
                    friends.c.follower_sub == follower_sub,
                    friends.c.followee_sub == target["user_sub"],
                )
            )
        ).scalar()
        if not exists:
            connection.execute(
                friends.insert().values(
                    follower_sub=follower_sub,
                    followee_sub=target["user_sub"],
                    created_at=_now(),
                )
            )
    return {
        "handle": target["handle"],
        "name": target["display_name"],
        "avatar": target["avatar_url"],
    }


def unfollow(follower_sub: str, handle: str) -> None:
    ensure_schema()
    with db.get_engine().begin() as connection:
        target = connection.execute(
            select(profiles.c.user_sub).where(profiles.c.handle == handle.strip().lower())
        ).scalar()
        if not target:
            return
        connection.execute(
            friends.delete().where(
                and_(friends.c.follower_sub == follower_sub, friends.c.followee_sub == target)
            )
        )


def list_friends(follower_sub: str) -> list[dict]:
    ensure_schema()
    with db.get_engine().connect() as connection:
        rows = connection.execute(
            select(profiles.c.handle, profiles.c.display_name, profiles.c.avatar_url)
            .select_from(friends.join(profiles, friends.c.followee_sub == profiles.c.user_sub))
            .where(friends.c.follower_sub == follower_sub)
            .order_by(profiles.c.display_name)
        ).mappings().all()
    return [
        {"handle": r["handle"], "name": r["display_name"], "avatar": r["avatar_url"]} for r in rows
    ]
