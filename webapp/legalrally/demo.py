"""A canned route, so the whole game is playable before anyone has a HERE key.

Demo routes are synthesised in HERE's own response shape and then pushed through
:func:`legalrally.route.parse_response`, so every line of parsing, profiling, persona classification,
pace and scoring code runs exactly as it does live. The only thing the demo replaces is the network
call — which is precisely the thing that needs a key.

Routes are generated *from the driver's actual origin* rather than from a fixed city, so geolocation,
the map and the maneuver list all still make sense. Generation is deterministic in the coordinates,
so re-planning the same commute offers the same three routes.
"""

from __future__ import annotations

import math
import random

from . import pace, polyline as flexpolyline, route

METRES_PER_DEGREE_LAT = 111_320.0

# When no destination is given, invent one this far away on a pseudo-random bearing.
DEFAULT_TRIP_METRES = 8_400.0

_PROFILES = {
    # Durations are set relative to a nominal straight-line time rather than derived from the
    # realized geometry, so the three characters always come out in a believable order however the
    # random bends land: the short way quickest, Expressway close behind it, Rally the scenic
    # slowest. The demo profile keys are persona names, so `classify` casts them the same way a
    # live response is cast.
    "shortest": {
        "time_factor": 1.00,
        "freeflow_factor": 1.38,  # how much of the duration is traffic rather than distance
        "wiggle": 200.0,
        "limit": 13.9,  # 50 km/h
        "functional_class": 3,
        "motorway_fraction": 0.12,
    },
    "rally": {
        "time_factor": 1.26,
        "freeflow_factor": 1.08,
        "wiggle": 1_100.0,
        "limit": 13.9,
        "functional_class": 5,
        "motorway_fraction": 0.0,
    },
    "expressway": {
        "time_factor": 1.07,
        "freeflow_factor": 1.52,
        "wiggle": 2_300.0,
        "limit": 27.8,  # 100 km/h
        "functional_class": 1,
        "motorway_fraction": 0.62,
    },
}

# Seconds per metre of straight-line distance for the baseline route — about 40 km/h door to door,
# which is a realistic urban commute once junctions and traffic are counted.
NOMINAL_SECONDS_PER_METRE = 1 / 11.0

# Motorway spans run this much faster than the rest of the same route.
MOTORWAY_SPEED_RATIO = 1.7

_TURNS = (
    "Turn right onto Mill Lane",
    "Turn left onto Cobbler Street",
    "Continue onto the ring road",
    "Bear right at the roundabout",
    "Turn left onto Station Approach",
    "Keep right onto the bypass",
    "Turn right onto Orchard Way",
    "Bear left onto Riverside",
)


def _offset(point: tuple[float, float], north_m: float, east_m: float) -> tuple[float, float]:
    lat = point[0] + north_m / METRES_PER_DEGREE_LAT
    lng = point[1] + east_m / (METRES_PER_DEGREE_LAT * math.cos(math.radians(point[0])) or 1.0)
    return (lat, lng)


def invent_destination(origin: tuple[float, float]) -> tuple[float, float]:
    """Somewhere plausible to drive to, when the driver has not said where they are going."""
    rng = random.Random(f"{origin[0]:.3f},{origin[1]:.3f}")
    bearing = rng.uniform(0, 2 * math.pi)
    return _offset(
        origin,
        DEFAULT_TRIP_METRES * math.cos(bearing),
        DEFAULT_TRIP_METRES * math.sin(bearing),
    )


def _geometry(
    origin: tuple[float, float],
    destination: tuple[float, float],
    wiggle_m: float,
    seed: str,
    steps: int = 96,
) -> list[tuple[float, float]]:
    """A believable road: the straight line bent by a couple of smooth curves plus fine noise."""
    rng = random.Random(seed)
    north = (destination[0] - origin[0]) * METRES_PER_DEGREE_LAT
    east = (destination[1] - origin[1]) * METRES_PER_DEGREE_LAT * math.cos(
        math.radians(origin[0])
    )
    length = math.hypot(north, east) or 1.0
    # Unit vector perpendicular to the direct line, to push the road sideways.
    perp = (-east / length, north / length)

    phase = rng.uniform(0, math.pi)
    lobes = rng.choice((1.0, 1.5, 2.0))
    points = []
    for i in range(steps + 1):
        t = i / steps
        # Taper the bend to zero at both ends so the road actually starts and finishes where it says.
        taper = math.sin(math.pi * t)
        bend = wiggle_m * taper * math.sin(lobes * math.pi * t + phase)
        jitter = rng.uniform(-12.0, 12.0) * (1.0 if 0 < i < steps else 0.0)
        along_n, along_e = north * t, east * t
        side = bend + jitter
        points.append(_offset(origin, along_n + perp[0] * side, along_e + perp[1] * side))
    return points


def _section(
    points: list[tuple[float, float]],
    *,
    duration: float,
    freeflow_factor: float,
    limit_mps: float,
    functional_class: int,
    motorway_fraction: float,
) -> dict:
    """Assemble a HERE-shaped section: polyline, spans, actions and summary."""
    lengths = pace.segment_lengths(points)
    total = sum(lengths) or 1.0
    average_speed = total / duration

    # Spans every eight vertices. The motorway, where there is one, is a single run through the
    # middle of the route — you join it, stay on it, and come off again.
    step = 8
    low = 0.5 - motorway_fraction / 2
    high = 0.5 + motorway_fraction / 2
    raw: list[tuple[int, float, bool]] = []
    for start in range(0, len(points) - 1, step):
        end = min(start + step, len(points) - 1)
        fraction = start / max(1, len(points) - 1)
        core = motorway_fraction > 0 and low <= fraction < high
        raw.append((start, sum(lengths[start:end]), core))

    # Distribute the section's duration across the spans by length, with the motorway spans running
    # faster than the rest, then normalise so the parts still add up to the whole.
    weights = [length / (MOTORWAY_SPEED_RATIO if core else 1.0) for _, length, core in raw]
    weight_total = sum(weights) or 1.0
    spans = [
        {
            "offset": start,
            "length": round(length, 1),
            "duration": round(duration * weight / weight_total, 1),
            "maxSpeed": limit_mps if core else min(limit_mps, 16.7),
            "functionalClass": functional_class if core else max(functional_class, 3),
            "streetAttributes": ["controlledAccessHighway"] if core else ["urban"],
        }
        for (start, length, core), weight in zip(raw, weights)
    ]

    actions = [
        {
            "action": "depart",
            "offset": 0,
            "instruction": "Head out and start the clock",
            "length": round(lengths[0] if lengths else 0.0, 1),
            "duration": 0,
        }
    ]
    turn_points = [i for i in range(step, len(points) - step, max(step, len(points) // 7))]
    for n, offset in enumerate(turn_points):
        segment = sum(lengths[offset : min(offset + step, len(lengths))])
        actions.append(
            {
                "action": "turn",
                "offset": offset,
                "instruction": _TURNS[n % len(_TURNS)],
                "length": round(segment, 1),
                "duration": round(segment / average_speed, 1),
            }
        )
    actions.append(
        {
            "action": "arrive",
            "offset": len(points) - 1,
            "instruction": "Arrive at your destination",
            "length": 0,
            "duration": 0,
        }
    )

    return {
        "id": "demo",
        "type": "vehicle",
        "polyline": flexpolyline.encode(points),
        "spans": spans,
        "actions": actions,
        "turnByTurnActions": [],
        "summary": {
            "duration": round(duration),
            "baseDuration": round(duration / freeflow_factor),
            "typicalDuration": round(duration * 0.94),
            "length": round(total),
        },
    }


def build_response(
    origin: tuple[float, float], destination: tuple[float, float]
) -> dict:
    """A HERE-shaped routing response with three genuinely different candidates."""
    seed = f"{origin[0]:.4f},{origin[1]:.4f}>{destination[0]:.4f},{destination[1]:.4f}"
    straight = pace.haversine(origin, destination) or DEFAULT_TRIP_METRES
    nominal = straight * NOMINAL_SECONDS_PER_METRE
    routes = []
    for name, profile in _PROFILES.items():
        points = _geometry(origin, destination, profile["wiggle"], f"{seed}:{name}")
        routes.append(
            {
                "id": f"demo-{name}",
                "sections": [
                    _section(
                        points,
                        duration=nominal * profile["time_factor"],
                        freeflow_factor=profile["freeflow_factor"],
                        limit_mps=profile["limit"],
                        functional_class=profile["functional_class"],
                        motorway_fraction=profile["motorway_fraction"],
                    )
                ],
            }
        )
    return {"routes": routes}


def options(
    origin: tuple[float, float], destination: tuple[float, float]
) -> list[route.RouteOption]:
    """Three demo routes, already cast as Short Way / Rally / Expressway."""
    return route.classify(route.parse_response(build_response(origin, destination)))


def leg(
    origin: tuple[float, float], destination: tuple[float, float]
) -> route.RouteOption | None:
    """A single guidance leg, for demo-mode re-routing after going off course."""
    payload = build_response(origin, destination)
    parsed = route.parse_response({"routes": payload["routes"][:1]})
    return parsed[0] if parsed else None
