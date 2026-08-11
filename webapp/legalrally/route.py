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

from . import pace, polyline, scoring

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
        "The fewest miles on the ground. Not always the quickest.",
    ),
    "rally": (
        "The Rally",
        "The fun way. Longer, but the fewest junctions per mile.",
    ),
    "expressway": (
        "The Expressway",
        "As much motorway as this trip allows. Longest straights, fewest decisions.",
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

# Above this share of motorway a route is not a backroad. It is the single definition of "backroad"
# in this module and is deliberately used in all three places that need one, so they cannot drift
# apart: `_backroad_band` picks The Rally from below it, `is_thin` flags a Rally above it, and
# `_claim_order` reads a pool with nothing above it as having no expressway to offer.
BACKROAD_MAX_MOTORWAY_SHARE = 0.25

# Two routes whose junction density differs by less than this are equally quiet to drive. It exists
# so a rounding-level difference between two effectively identical roads cannot make `is_thin` call
# a perfectly good screen bad.
JUNCTION_TIE_PER_KM = 0.05

# The resolution at which The Rally compares motorway share. Below one step two routes are equally
# "off the motorway" and junction density decides between them; a step or more apart, the road with
# less motorway wins even though it stops more often. It is what stops the junction sort from
# walking The Rally up to the top of the backroad band — see `_rally_key`. Absolute, like
# `BACKROAD_MAX_MOTORWAY_SHARE`, so a route's rank stays a property of the route and never of the
# set it arrives in.
RALLY_MOTORWAY_STEP = 0.05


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
            "targetSeconds": scoring.target_for(self.duration),
            "routedSeconds": round(self.duration),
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


def _motorway_bucket(option: RouteOption) -> int:
    """Motorway share rounded down to a whole ``RALLY_MOTORWAY_STEP``."""
    return int(option.motorway_share / RALLY_MOTORWAY_STEP)


def _rally_key(option: RouteOption) -> tuple[int, float, float]:
    """How good a Rally a route would make: least motorway first, then fewest junctions.

    **Both terms are needed, and the motorway one must come first.** Motorway share and junction
    density are inversely correlated — a freeway has almost no junctions per kilometre — so ranking
    the backroad band on junctions alone systematically selects its *most* motorway-ish member.
    Membership in the band is a flat ``<= 0.25``, so that put The Rally on a 24%-motorway road
    beside an Expressway showing 0%, under copy promising "as much motorway as this trip allows",
    with a "% motorway" chip on both cards saying so. Measured across 20,000 pools, ranking on
    junctions alone doubled The Rally's mean motorway share (0.030 → 0.060), tripled the 90th
    percentile (0.083 → 0.202), and made The Rally the more motorway-ish of the two cards on 13.9%
    of screens against 2.5% — by up to the full 25 points, because nothing capped the drift.

    The bucket, rather than the raw share, is what keeps the first term from swamping the second: a
    route that touches a slip road for thirty metres less than the next is not a difference anybody
    can feel, and it must not outrank a road that genuinely flows better. One step is coarse enough
    that only a *material* motorway difference wins, and the chip on the card rounds to whole
    percent, so a difference this comparison ignores is a difference the screen cannot show either.

    An earlier version got this effect from a band that ran from the least-motorway candidate, which
    worked but made membership depend on the set — see :func:`_backroad_band`. Bucketing is the same
    idea expressed as a property of the route alone, so the picker and :func:`is_thin` can share it.
    """
    return (_motorway_bucket(option), option.junctions_per_km, option.duration)


def _backroad_band(options: list[RouteOption]) -> list[RouteOption]:
    """Every candidate that is a backroad at all. May be empty.

    One absolute threshold, ``BACKROAD_MAX_MOTORWAY_SHARE`` — the same one :func:`is_thin` uses to
    decide a Rally is on the wrong sort of road, and the same one :func:`_claim_order` uses to
    decide there is no expressway to be had. Comparing motorway share more finely than that would
    separate routes by whichever happens to touch a slip road for thirty metres less than the next,
    which is not a difference anybody can feel.

    **Membership is a property of the route, never of the set it arrives in, and that is the whole
    point.** :func:`_pick_rally` chooses from the routes still unclaimed and :func:`is_thin` judges
    the three cards, so anything computed *from* the argument — a floor at the least-motorway
    member, or a fallback to the whole list when none qualifies — makes the two mean different
    things. With a relative floor, a 0.00-motorway candidate that never became a card floored the
    picker's band low enough to exclude a 0.086 route, which The Expressway then took, and the
    judge, floored at 0.048 because that candidate was not on screen, flagged the pick the picker
    had deliberately made. Measured across 20,000 pools: 535 disagreements with a relative floor,
    680 with an absolute ceiling over a relative floor, 601 with an absolute threshold that fell
    back to the whole list when empty, and **0** with this one.

    The two callers handle emptiness themselves, because they want different things from it: the
    picker still has to return a route, while the judge has nothing to say about the junction count
    of a Rally that is not a backroad — condition 2 has already reported that screen.
    """
    return [o for o in options if o.motorway_share <= BACKROAD_MAX_MOTORWAY_SHARE]


def _pick_rally(options: list[RouteOption]) -> RouteOption:
    """The fun one: off the motorway, and with the fewest junctions to negotiate.

    Sorting on motorway share alone picks whichever candidate happens to touch a slip road for
    thirty metres less than the next, which is not a difference anybody can feel — and sorting on
    junctions alone picks a motorway every time, because a freeway has almost no junctions per
    kilometre, which is exactly what makes it dull. So the backroads are taken first, and
    :func:`_rally_key` — motorway share to a step anybody would notice, then junctions per
    kilometre, the thing that actually decides whether a drive flows or stops — chooses between
    them. Both halves of that key are load-bearing; ranking the band on junctions alone walks The
    Rally to the top of it.

    Where nothing on offer is a backroad there is still a card to fill, so the whole list is used
    and the best of a bad lot wins. :func:`is_thin` reports that screen through condition 2.
    """
    return min(_backroad_band(options) or options, key=_rally_key)


def _pick_shortest(options: list[RouteOption]) -> RouteOption:
    """Fewest metres, tie-broken on time. The one persona that is a plain measurable fact."""
    return min(options, key=lambda o: (o.length_m, o.duration))


def _pick_expressway(options: list[RouteOption]) -> RouteOption:
    """As much motorway as this trip allows, and where there is none, the quickest big roads.

    The ``-duration`` tie-break is what keeps this honest on a town-centre drive where nothing is
    a motorway: every candidate scores 0.0 and the fastest wins, which is exactly what a driver
    means by "put me on the fast road" when there is no fast road.
    """
    return max(options, key=lambda o: (o.motorway_share, -o.duration))


# The order in which personas *claim* a route, which is deliberately not the order they are shown
# in. Shortest goes first because it is an objective fact and any other card claiming it would be a
# lie. The Expressway goes next because it is the fussiest — it wants a specific kind of road, and
# claiming last would leave it with whatever nobody else wanted. The Rally goes last because its
# measure, fewest junctions per kilometre, finds something worth driving in almost any leftover.
_CLAIM_ORDER = ("shortest", "expressway", "rally")

# ...except where there is no motorway left to claim, and The Expressway goes **last**.
_TOWN_CLAIM_ORDER = ("shortest", "rally", "expressway")

_PICKERS = {
    "shortest": _pick_shortest,
    "expressway": _pick_expressway,
    "rally": _pick_rally,
}


def _claim_order(remaining: list[RouteOption]) -> tuple[str, ...]:
    """Who picks first, decided by whose measure can actually tell *these* candidates apart.

    The Expressway claims early because it is fussy — but it is only fussy when there is motorway
    to be fussy about. Faced with none, ``max(motorway_share, -duration)`` degenerates to "the
    quickest", which is not a preference at all, and a persona with no preference must not claim
    ahead of one that has a real one.

    Left unfixed this inverts the card it robs. On a plain town pool — 4.0 km at 3.00 junctions/km,
    4.4 km at **1.36**, 4.3 km at 3.26, no motorway anywhere — The Short Way took the first,
    The Expressway took the 1.36 road purely because it was 40 s quicker, and The Rally was handed
    the 3.26 road: the busiest on the screen, under a card reading "the fewest junctions per mile",
    and paying the game's top 1.25× multiplier for it. Letting The Rally claim first gives it the
    1.36 road and leaves The Expressway the leftover it was indifferent about all along.

    **The argument is the routes still unclaimed, never the whole pool, and that distinction is the
    whole fix.** Deciding the order once up front reads the pool *before* The Short Way has taken
    anything, so a trip whose only motorway is on the shortest route — a freeway that is both the
    direct way and the fast way, which is an ordinary suburban shape — looked like a motorway trip
    and kept The Expressway claiming second, by which point there was no motorway left for it to
    want. It went back to stealing the quiet backroad on a duration tie-break, and The Rally was
    inverted again on 2.4% of such pools. Asking the question again at each turn is what makes the
    answer true when it is used.

    The threshold is ``BACKROAD_MAX_MOTORWAY_SHARE`` rather than a bare ``0.0`` for the same reason
    it is used everywhere else: if the most-motorway candidate still on offer is itself a backroad,
    there is no expressway to be had and this persona's measure has nothing left to say.
    """
    most_motorway = max((o.motorway_share for o in remaining), default=0.0)
    if most_motorway <= BACKROAD_MAX_MOTORWAY_SHARE:
        return _TOWN_CLAIM_ORDER
    return _CLAIM_ORDER


def _next_claimant(pending: list[str], remaining: list[RouteOption]) -> str:
    """The persona among those still waiting that should claim from ``remaining`` next."""
    for persona in _claim_order(remaining):
        if persona in pending:
            return persona
    return pending[0]


def distinct(options: list[RouteOption]) -> list[RouteOption]:
    """One representative per genuinely different drive, in the order they arrived.

    Three HERE calls routinely return the same road more than once — the shortest route is often
    also one of the fast alternatives — and two candidates that differ by a lane change are not two
    choices. Collapsing them here is what lets :func:`classify` hand each persona its own route and
    know the routes are really different.
    """
    unique: list[RouteOption] = []
    for option in options:
        if not any(_same_route(option, kept) for kept in unique):
            unique.append(option)
    return unique


def classify(options: list[RouteOption]) -> list[RouteOption]:
    """Cast the candidates as Short Way / Rally / Expressway and return one card per persona.

    Each persona claims a **different** route. Letting them all run ``min``/``max`` over the same
    list independently is the obvious implementation and it is wrong: on a short town drive the
    same road is the shortest, the fastest and the least-motorway one, so all three personas picked
    it and the driver was shown a single card reading "Also the Rally and the Expressway" — one
    option, on a screen whose entire purpose is choosing between three. Claiming in turn from a
    deduplicated pool means three real choices whenever three real choices exist.

    ``also`` survives for the case that is genuinely unavoidable: when the pool holds fewer distinct
    routes than there are personas, because there is only one sensible way to drive it. Then a
    persona that could not claim a route of its own is listed on the route it would have picked.
    """
    if not options:
        return []

    pool = distinct(options)

    claimed: list[RouteOption] = []
    picks: dict[str, RouteOption] = {}
    pending = list(_CLAIM_ORDER)
    while pending:
        remaining = [o for o in pool if not any(o is taken for taken in claimed)]
        if not remaining:
            break
        persona = _next_claimant(pending, remaining)
        pending.remove(persona)
        chosen = _PICKERS[persona](remaining)
        picks[persona] = chosen
        claimed.append(chosen)

    cards: list[RouteOption] = []
    for persona in PERSONAS:
        option = picks.get(persona)
        if option is None:
            continue
        option.persona = persona
        option.also = []
        cards.append(option)

    # Whatever went uncast above ran out of pool, which means every pool member is already a card.
    # Name each such persona on the route it would have chosen, so "this is also the shortest" is
    # still said out loud rather than silently dropped.
    for persona in pending:
        if not cards:
            break
        host = _PICKERS[persona](cards)
        if persona != host.persona and persona not in host.also:
            host.also.append(persona)
    return cards


def is_thin(cards: list[RouteOption]) -> bool:
    """True when the cards on offer are not three honest choices.

    Every question HERE can be asked has already been asked by the time this runs — fast with
    alternatives, shortest, and motorways avoided — so this is not a trigger for another call. It
    is the definition of a bad screen, and the caller logs it. Three independent reasons, an **or**
    and not an and:

    1. **Fewer cards than personas.** Every persona claimed the same handful of routes because that
       is all HERE returned, so a driver on a four-mile town trip was offered one card on a screen
       whose whole purpose is choosing between three.
    2. **The Rally is not a backroad.** About the *character* of the route, never about how many
       cards came back. An earlier version made this an **and** with "fewer than three cards", on
       the reasoning that three distinct routes are already a full set — but that is the case where
       it matters most. HERE returned three genuinely distinct Seattle→Redmond routes that were
       81%, 77% and 82% motorway, and the guard suppressed the backroad call, so the driver was
       offered "The Rally" — the backroads persona — on a road that is three-quarters freeway.
       Worse, whether it fired depended on how many alternatives HERE happened to return that
       minute, so the same trip was right at one time of day and wrong at another.
    3. **The Rally is not the best Rally on the screen.** Personas claim in turn, so on a thin pool
       The Rally takes what the other two left and can end up on a road the picker itself would have
       passed over — measured at 2.34 junctions/km against The Short Way's 1.34/km on a real
       one-mile hop. The promise on that card is "the fewest junctions per mile", so a Rally beaten
       on its own measure by a sibling is simply wrong.

       **The comparison is `_rally_key` over `_backroad_band(cards)` — the same band and the same
       ranking `_pick_rally` used — and sharing both is load-bearing.** Comparing a backroad with a
       motorway on junctions per kilometre is the category error the band exists to prevent: a
       motorway has almost no junctions per kilometre, which is exactly what makes it dull. Judged
       against every card instead, this fired on a *genuine* 0%-motorway Rally at 0.25/km purely
       because the 94%-motorway Expressway beside it managed 0.14 — two of every three warnings
       across six measured trips were that false alarm. Judging on junctions where the picker ranks
       on motorway-then-junctions is the same mistake in the other direction: it would flag the
       deliberate trade every time the picker took a 0%-motorway road over a quieter 24% one.

       Because the two share a key, this can only fire when a persona claiming *earlier* took a road
       that would have made the better Rally — which is exactly the screen worth reporting. Anything
       still unclaimed at The Rally's turn already lost to it under this same comparison.

       Reaching here means condition 2 did not fire, so The Rally is a backroad and is therefore
       always a member of the set it is judged against. That is only guaranteed because band
       membership is an absolute property of a route rather than anything computed from the list
       it arrives in; see :func:`_backroad_band` for the 601-per-20,000 disagreement that a
       set-relative definition produced.

    All three must stay. Collapsing 1 and 2 into an `and` hides the freeway-Rally; dropping 1 hides
    the single-card trip; dropping 3 hides a Rally that is the busiest road on offer.
    """
    if len(cards) < len(PERSONAS):
        return True
    rally = next((c for c in cards if c.persona == "rally" or "rally" in c.also), None)
    if rally is None:
        return True
    if rally.motorway_share > BACKROAD_MAX_MOTORWAY_SHARE:
        return True
    # Condition 2 above guarantees the Rally is itself a backroad, so `peers` always holds it and
    # is never empty.
    peers = _backroad_band(cards)
    best = min(peers, key=_rally_key)
    if _motorway_bucket(best) < _motorway_bucket(rally):
        return True
    # Same bucket, so the picker would have separated them on junctions alone — and `best` holds the
    # fewest in that bucket, The Rally included.
    return best.junctions_per_km + JUNCTION_TIE_PER_KM < rally.junctions_per_km



