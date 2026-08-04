"""Turning a HERE response into three route characters.

HERE hands back candidate routes with no notion of personality. This module normalises each one —
geometry, cumulative distance/time profile, speed limits, maneuvers — and then casts three of them:

* **The Short Way** — fewest metres on the ground, whatever that costs in time.
* **The Expressway** — whichever candidate spends the most of its length on controlled-access road.
* **The Rally** — the backroad with the fewest junctions to negotiate.

Only Expressway is purely a *selection*: there is no "prefer motorway" parameter, so it is picked
out of whatever came back. The other two are **asked for**, because picking them out of a
traffic-optimised set does not work:

* Shortest is requested with ``routingMode=short``. Choosing the least-long of the fast
  alternatives usually returns the fastest route again, so the card told the driver nothing.
* Rally has a fallback that re-asks with ``avoid[features]=controlledAccessHighway`` when nothing
  on offer is meaningfully a backroad.

Two personas can legitimately land on the same road — in a small town the shortest way *is* the
backroad — and when they do the card says so instead of inventing a third option.

The profile built here is the whole basis of the game: ``cum_time`` at each vertex is what lets the
pace indicator answer "how long does the rest of this take from where I am", and ``limits`` is what
makes the anti-speeding rule enforceable.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import pace, polyline

# HERE's functional class 1 is motorway-grade road. The street attribute is the more precise signal
# but is not always populated, so either counts.
MOTORWAY_ATTRIBUTES = {"controlledaccesshighway", "motorway"}
MOTORWAY_FUNCTIONAL_CLASS = 1

# Maneuver actions that are not a junction the driver has to negotiate. Everything else — turn,
# keep, ramp, merge, exit, roundabout*, uTurn — is somewhere you slow down and make a decision.
# `continue` is excluded deliberately: HERE emits it where a road changes name under your wheels,
# which costs nothing to drive through.
NON_JUNCTION_ACTIONS = {"depart", "arrive", "continue"}

PERSONAS = ("shortest", "rally", "expressway")

PERSONA_COPY = {
    "shortest": (
        "The Short Way",
        "Fewest miles on the ground. Not always the quickest.",
    ),
    "rally": (
        "The Rally",
        "Backroads and side streets, picked for the fewest junctions.",
    ),
    "expressway": (
        "The Expressway",
        "Motorway dominant. Longest straights, fewest decisions.",
    ),
    # Retired, and kept only so a run recorded before the personas changed still shows the name it
    # was driven under. Never offered: `PERSONAS` is what `classify` casts.
    "gridlock": (
        "The Gridlock",
        "Straight through traffic, exactly as it is right now.",
    ),
}

# A route only counts as a distinct persona if it differs from the others by more than this.
DISTINCT_METRES = 200.0

# Above this share of motorway, a route is not a backroad and cannot honestly be cast as The Rally,
# so the caller re-asks HERE with highways avoided.
BACKROAD_MAX_MOTORWAY_SHARE = 0.25

# How far above the least-motorway candidate still counts as "equally a backroad", so that junction
# count rather than a fraction of a percent of motorway decides which one is the fun drive.
RALLY_MOTORWAY_BAND = 0.05


@dataclass
class Maneuver:
    offset: int
    text: str
    action: str
    lat: float
    lng: float
    distance_m: float
    duration_s: float
    road: str = ""

    def as_json(self) -> dict:
        return {
            "offset": self.offset,
            "text": self.text,
            "action": self.action,
            "lat": round(self.lat, 6),
            "lng": round(self.lng, 6),
            "distanceM": round(self.distance_m),
            "durationS": round(self.duration_s),
            "road": self.road,
        }


@dataclass
class RouteOption:
    """One candidate route, normalised. ``duration`` is the number that becomes the Target Time."""

    encoded: str
    duration: float
    base_duration: float
    typical_duration: float
    length_m: float
    geometry: pace.RouteGeometry
    maneuvers: list[Maneuver]
    motorway_share: float
    persona: str = ""
    also: list[str] = field(default_factory=list)

    @property
    def traffic_delay(self) -> float:
        """Seconds live traffic is costing over free flow — the "why" behind the target."""
        return max(0.0, self.duration - self.base_duration)

    @property
    def junctions(self) -> int:
        """Junctions the driver has to negotiate — the closest thing the data has to "stops".

        HERE reports no intersection count and no traffic signals, so this counts the maneuvers
        that are not simply carrying on: every turn, fork, ramp, merge and roundabout. Junctions
        you drive straight through do not appear in the data at all, which is the honest limit of
        this measure — but it is what separates a clear run through the lanes from a route that
        zig-zags across a grid.
        """
        return sum(1 for m in self.maneuvers if m.action not in NON_JUNCTION_ACTIONS)

    @property
    def junctions_per_km(self) -> float:
        km = self.length_m / 1000.0
        return (self.junctions / km) if km > 0 else 0.0

    def bounds(self) -> dict:
        lats = [p[0] for p in self.geometry.points]
        lngs = [p[1] for p in self.geometry.points]
        if not lats:
            return {}
        return {"north": max(lats), "south": min(lats), "east": max(lngs), "west": min(lngs)}

    def as_json(self, *, include_profile: bool = False) -> dict:
        name, tagline = PERSONA_COPY.get(self.persona, ("Route", ""))
        payload = {
            "persona": self.persona,
            "name": name,
            "tagline": tagline,
            "also": [PERSONA_COPY[p][0] for p in self.also if p in PERSONA_COPY],
            "targetSeconds": round(self.duration),
            "typicalSeconds": round(self.typical_duration),
            "freeflowSeconds": round(self.base_duration),
            "trafficDelaySeconds": round(self.traffic_delay),
            "distanceM": round(self.length_m),
            "motorwayShare": round(self.motorway_share, 3),
            "junctions": self.junctions,
            "polyline": self.encoded,
            "bounds": self.bounds(),
            "maneuvers": [m.as_json() for m in self.maneuvers],
        }
        if include_profile:
            payload["profile"] = {
                "distance": [round(v, 1) for v in self.geometry.cum_distance],
                "time": [round(v, 1) for v in self.geometry.cum_time],
                "limits": [round(v, 2) for v in self.geometry.limits],
            }
        return payload


def _street_is_motorway(span: dict) -> bool:
    attributes = span.get("streetAttributes") or []
    if isinstance(attributes, str):
        attributes = [attributes]
    if any(str(a).lower() in MOTORWAY_ATTRIBUTES for a in attributes):
        return True
    return span.get("functionalClass") == MOTORWAY_FUNCTIONAL_CLASS


def _build_geometry(
    points: list[tuple[float, float]],
    spans: list[dict],
    total_length: float,
    total_duration: float,
) -> tuple[pace.RouteGeometry, float]:
    """Cumulative distance/time/limit profiles per vertex, plus the motorway share of the length.

    HERE gives length and duration per *span*, not per vertex. Within a span the geometric length of
    each segment decides how its metres and seconds are shared out, and the whole span is rescaled so
    its total matches HERE's own figure — so the profile agrees with the summary to the metre even
    where the polyline is simplified.
    """
    count = len(points)
    if count < 2:
        geometry = pace.RouteGeometry(points, [0.0] * count, [0.0] * count, [0.0] * max(count, 1))
        return geometry, 0.0

    geo = pace.segment_lengths(points)
    cum_distance = [0.0] * count
    cum_time = [0.0] * count
    limits = [0.0] * count
    motorway_metres = 0.0

    ordered = sorted(
        (s for s in spans if isinstance(s.get("offset"), int)), key=lambda s: s["offset"]
    )
    if not ordered:
        # No spans came back: fall back to spreading the summary evenly over the geometry.
        ordered = [{"offset": 0, "length": total_length, "duration": total_duration}]

    for position, span in enumerate(ordered):
        start = max(0, min(int(span["offset"]), count - 1))
        end = int(ordered[position + 1]["offset"]) if position + 1 < len(ordered) else count - 1
        end = max(start, min(end, count - 1))
        if end == start:
            continue

        raw = sum(geo[start:end]) or 0.0
        length = float(span.get("length") or raw)
        duration = float(span.get("duration") or 0.0)
        scale = (length / raw) if raw > 0 else 0.0
        speed = (length / duration) if duration > 0 else 0.0
        limit = float(span.get("maxSpeed") or 0.0)
        motorway = _street_is_motorway(span)
        if motorway:
            motorway_metres += length

        for i in range(start, end):
            step = geo[i] * scale if raw > 0 else (length / (end - start))
            cum_distance[i + 1] = cum_distance[i] + step
            cum_time[i + 1] = cum_time[i] + (step / speed if speed > 0 else 0.0)
            limits[i] = limit
        limits[end] = limit

    # Any vertices past the final span (defensive; HERE always covers the line) keep the last value.
    for i in range(1, count):
        if cum_distance[i] < cum_distance[i - 1]:
            cum_distance[i] = cum_distance[i - 1]
        if cum_time[i] < cum_time[i - 1]:
            cum_time[i] = cum_time[i - 1]

    # The summary is authoritative for the total; stretch the profile onto it so the pace indicator
    # and the locked target can never disagree about how long the route is meant to take.
    if cum_time[-1] > 0 and total_duration > 0:
        factor = total_duration / cum_time[-1]
        cum_time = [t * factor for t in cum_time]
    elif total_duration > 0 and cum_distance[-1] > 0:
        factor = total_duration / cum_distance[-1]
        cum_time = [d * factor for d in cum_distance]

    share = (motorway_metres / total_length) if total_length > 0 else 0.0
    return pace.RouteGeometry(points, cum_distance, cum_time, limits), min(1.0, share)


def _maneuvers(
    actions: list[dict], turn_by_turn: list[dict], points: list[tuple[float, float]]
) -> list[Maneuver]:
    roads: dict[int, str] = {}
    for entry in turn_by_turn:
        offset = entry.get("offset")
        if not isinstance(offset, int):
            continue
        road = entry.get("nextRoad") or entry.get("currentRoad") or {}
        names = road.get("name") or []
        if isinstance(names, list) and names:
            value = names[0].get("value") if isinstance(names[0], dict) else names[0]
            if value:
                roads[offset] = str(value)

    result: list[Maneuver] = []
    for action in actions:
        offset = action.get("offset")
        if not isinstance(offset, int):
            offset = 0
        offset = max(0, min(offset, max(0, len(points) - 1)))
        lat, lng = points[offset] if points else (0.0, 0.0)
        result.append(
            Maneuver(
                offset=offset,
                text=str(action.get("instruction") or action.get("action") or "Continue"),
                action=str(action.get("action") or "continue"),
                lat=lat,
                lng=lng,
                distance_m=float(action.get("length") or 0.0),
                duration_s=float(action.get("duration") or 0.0),
                road=roads.get(offset, ""),
            )
        )
    return result


def parse_route(route: dict) -> RouteOption | None:
    """Normalise one entry of ``response["routes"]``. Returns ``None`` if it has no usable geometry."""
    sections = route.get("sections") or []
    points: list[tuple[float, float]] = []
    spans: list[dict] = []
    actions: list[dict] = []
    turn_by_turn: list[dict] = []
    duration = base = typical = length = 0.0

    for section in sections:
        encoded = section.get("polyline") or ""
        decoded = polyline.decode(encoded) if encoded else []
        offset = len(points)
        if points and decoded and points[-1] == decoded[0]:
            decoded = decoded[1:]  # sections share their join vertex
            offset -= 1
        points.extend(decoded)

        # A section's offsets are local to its own polyline; `offset` is where that polyline starts
        # in the concatenated line, so local index k is global index offset + k.
        for span in section.get("spans") or []:
            shifted = dict(span)
            if isinstance(span.get("offset"), int):
                shifted["offset"] = span["offset"] + offset
            spans.append(shifted)
        for action in section.get("actions") or []:
            shifted = dict(action)
            if isinstance(action.get("offset"), int):
                shifted["offset"] = action["offset"] + offset
            actions.append(shifted)
        for entry in section.get("turnByTurnActions") or []:
            shifted = dict(entry)
            if isinstance(entry.get("offset"), int):
                shifted["offset"] = entry["offset"] + offset
            turn_by_turn.append(shifted)

        summary = section.get("summary") or {}
        duration += float(summary.get("duration") or 0.0)
        base += float(summary.get("baseDuration") or summary.get("duration") or 0.0)
        typical += float(summary.get("typicalDuration") or summary.get("duration") or 0.0)
        length += float(summary.get("length") or 0.0)

    if len(points) < 2 or duration <= 0:
        return None

    geometry, share = _build_geometry(points, spans, length, duration)
    return RouteOption(
        encoded=polyline.encode(points),
        duration=duration,
        base_duration=base,
        typical_duration=typical,
        length_m=length or geometry.total_distance,
        geometry=geometry,
        maneuvers=_maneuvers(actions, turn_by_turn, points),
        motorway_share=share,
    )


def parse_response(payload: dict) -> list[RouteOption]:
    options = []
    for route in payload.get("routes") or []:
        parsed = parse_route(route)
        if parsed is not None:
            options.append(parsed)
    return options


def _same_route(a: RouteOption, b: RouteOption) -> bool:
    if a is b:
        return True
    if a.encoded == b.encoded:
        return True
    return abs(a.length_m - b.length_m) < DISTINCT_METRES and abs(a.duration - b.duration) < 30


def _pick_rally(options: list[RouteOption]) -> RouteOption:
    """The fun one: off the motorway, and with the fewest junctions to negotiate.

    Sorting on motorway share alone picks whichever candidate happens to touch a slip road for
    thirty metres less than the next, which is not a difference anybody can feel. So everything
    within ``RALLY_MOTORWAY_BAND`` of the least-motorway candidate is treated as equally a
    backroad, and junctions per kilometre — the thing that actually decides whether a drive flows
    or stops — chooses between them.
    """
    floor = min(o.motorway_share for o in options)
    band = [o for o in options if o.motorway_share <= floor + RALLY_MOTORWAY_BAND]
    return min(band, key=lambda o: (o.junctions_per_km, o.duration))


def classify(options: list[RouteOption]) -> list[RouteOption]:
    """Cast the candidates as Short Way / Rally / Expressway and return the distinct cards.

    A route that wins more than one persona keeps the first and lists the rest in ``also``, so the
    driver is told "this is both the shortest and the least motorway" rather than shown a duplicate.
    """
    if not options:
        return []

    picks = {
        "shortest": min(options, key=lambda o: (o.length_m, o.duration)),
        "rally": _pick_rally(options),
        "expressway": max(options, key=lambda o: (o.motorway_share, -o.duration)),
    }

    cards: list[RouteOption] = []
    for persona in PERSONAS:
        option = picks[persona]
        existing = next((c for c in cards if _same_route(c, option)), None)
        if existing is None:
            option.persona = persona
            option.also = []
            cards.append(option)
        elif persona not in existing.also and persona != existing.persona:
            existing.also.append(persona)
    return cards


def needs_backroad_fallback(cards: list[RouteOption]) -> bool:
    """True when nothing on offer is meaningfully a backroad route, so Rally has to be requested.

    This asks about the *character* of the Rally candidate, never about how many cards came back.
    An earlier version also required ``len(cards) < 3``, on the reasoning that three distinct routes
    are already a full set — but that is the one case where the fallback matters most. HERE returned
    three genuinely distinct Seattle→Redmond routes that were 81%, 77% and 82% motorway, and the
    guard suppressed the second call, so the driver was offered "The Rally" — the backroads
    persona — on a road that is three-quarters freeway. Worse, whether it fired depended on how many
    alternatives HERE happened to return that minute, so the same trip was right at one time of day
    and wrong at another.
    """
    rally = next((c for c in cards if c.persona == "rally" or "rally" in c.also), None)
    if rally is None:
        return True
    return rally.motorway_share > BACKROAD_MAX_MOTORWAY_SHARE
