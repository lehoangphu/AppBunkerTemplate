"""Where you are on the route, and whether you are winning.

Two jobs live here:

* **Geometry.** Distances on the sphere, and projecting a GPS fix onto the route polyline to get the
  distance travelled along it. Everything is done in a local flat frame around the segment being
  tested — at the scale of one road segment the error is far below GPS noise, and it avoids
  trigonometry per segment on the hot path.
* **Pace.** The one number the driver watches. It is always *projected finish versus the locked
  target*::

      delta = eta_remaining - time_remaining

  ``time_remaining`` is the static countdown — ``target_seconds`` minus wall-clock elapsed — and
  never moves for any reason. ``eta_remaining`` is how long the geometry currently being followed
  says the rest of the drive takes from here. Negative means you are ahead (green ``-02:15``),
  positive means behind (red ``+01:30``).

  After an off-course re-route ``eta_remaining`` comes from the new leg, so the indicator keeps
  telling the truth — but the target it is measured against is the one locked at the start line.
"""

from __future__ import annotations

import math
from typing import Sequence

EARTH_RADIUS_M = 6_371_008.8

# Beyond this distance from the line we treat the fix as off-route rather than as progress.
OFF_ROUTE_METRES = 60.0

# How many segments either side of the last known position to search before giving up and scanning
# the whole line. Keeps the common case O(1) while still recovering from a teleport or a re-route.
SEARCH_WINDOW = 80

Point = tuple[float, float]


def haversine(a: Point, b: Point) -> float:
    """Great-circle distance between two ``(lat, lng)`` points, in metres."""
    lat1, lng1 = math.radians(a[0]), math.radians(a[1])
    lat2, lng2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def segment_lengths(points: Sequence[Point]) -> list[float]:
    """Length in metres of each segment, so ``len(result) == len(points) - 1``."""
    return [haversine(points[i], points[i + 1]) for i in range(len(points) - 1)]


def _project_onto_segment(p: Point, a: Point, b: Point) -> tuple[float, float]:
    """Return ``(t, perpendicular_metres)`` for ``p`` against segment ``a``→``b``, ``t`` in [0, 1]."""
    # Flat local frame: one degree of latitude is constant, one of longitude shrinks with latitude.
    lat_scale = 111_320.0
    lng_scale = lat_scale * math.cos(math.radians(a[0]))
    ax, ay = 0.0, 0.0
    bx = (b[1] - a[1]) * lng_scale
    by = (b[0] - a[0]) * lat_scale
    px = (p[1] - a[1]) * lng_scale
    py = (p[0] - a[0]) * lat_scale

    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom <= 0:
        return 0.0, math.hypot(px, py)
    t = (px * dx + py * dy) / denom
    t = max(0.0, min(1.0, t))
    cx, cy = dx * t, dy * t
    return t, math.hypot(px - cx, py - cy)


class RouteGeometry:
    """A decoded route with the cumulative profiles the game reads on every GPS fix.

    ``cum_distance[i]`` and ``cum_time[i]`` are the planned distance and time at vertex ``i``;
    ``limits[i]`` is the legal speed limit in m/s on the segment *starting* at vertex ``i`` (or 0.0
    where HERE did not supply one).
    """

    __slots__ = ("points", "cum_distance", "cum_time", "limits")

    def __init__(
        self,
        points: Sequence[Point],
        cum_distance: Sequence[float],
        cum_time: Sequence[float],
        limits: Sequence[float],
    ) -> None:
        self.points = list(points)
        self.cum_distance = list(cum_distance)
        self.cum_time = list(cum_time)
        self.limits = list(limits)

    @property
    def total_distance(self) -> float:
        return self.cum_distance[-1] if self.cum_distance else 0.0

    @property
    def total_time(self) -> float:
        return self.cum_time[-1] if self.cum_time else 0.0

    def locate(self, lat: float, lng: float, hint: int = 0) -> tuple[int, float, float]:
        """Snap a fix to the line.

        Returns ``(vertex_index, distance_along_metres, offset_metres)``. ``offset_metres`` above
        :data:`OFF_ROUTE_METRES` means the driver has left the route and needs guidance re-routing —
        which changes nothing about the clock.
        """
        if len(self.points) < 2:
            return 0, 0.0, 0.0

        fix = (lat, lng)
        best = self._search(fix, max(0, hint - 5), min(len(self.points) - 1, hint + SEARCH_WINDOW))
        # A poor local match means we jumped: pay for one full scan rather than report nonsense.
        if best[2] > OFF_ROUTE_METRES:
            whole = self._search(fix, 0, len(self.points) - 1)
            if whole[2] < best[2]:
                best = whole
        return best

    def _search(self, fix: Point, start: int, end: int) -> tuple[int, float, float]:
        best_index = start
        best_offset = float("inf")
        best_along = self.cum_distance[start] if start < len(self.cum_distance) else 0.0
        for i in range(start, min(end, len(self.points) - 1)):
            t, offset = _project_onto_segment(fix, self.points[i], self.points[i + 1])
            if offset < best_offset:
                span = self.cum_distance[i + 1] - self.cum_distance[i]
                best_offset = offset
                best_index = i
                best_along = self.cum_distance[i] + span * t
        if best_offset == float("inf"):
            # The window held no segment at all. Report it as off-route so `locate` full-scans
            # rather than silently claiming a perfect match.
            return best_index, best_along, float("inf")
        return best_index, best_along, best_offset

    def planned_time_at(self, distance_m: float) -> float:
        """The plan's elapsed time at a distance along the route, linearly interpolated."""
        return _interpolate(self.cum_distance, self.cum_time, distance_m)

    def eta_remaining(self, distance_m: float) -> float:
        """How long the plan says the rest of the drive takes from here."""
        return max(0.0, self.total_time - self.planned_time_at(distance_m))

    def limit_at(self, distance_m: float) -> float:
        """Legal speed limit in m/s at a distance along the route, or ``0.0`` when unknown."""
        if not self.limits:
            return 0.0
        index = _bisect(self.cum_distance, distance_m)
        index = max(0, min(index, len(self.limits) - 1))
        return self.limits[index]


def _bisect(values: Sequence[float], target: float) -> int:
    """Index of the last entry not greater than ``target``."""
    low, high = 0, len(values) - 1
    if high < 0:
        return 0
    if target <= values[0]:
        return 0
    if target >= values[high]:
        return high
    while low < high - 1:
        mid = (low + high) // 2
        if values[mid] <= target:
            low = mid
        else:
            high = mid
    return low


def _interpolate(xs: Sequence[float], ys: Sequence[float], x: float) -> float:
    if not xs:
        return 0.0
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = _bisect(xs, x)
    x0, x1 = xs[i], xs[min(i + 1, len(xs) - 1)]
    y0, y1 = ys[i], ys[min(i + 1, len(ys) - 1)]
    if x1 <= x0:
        return y0
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def delta_seconds(eta_remaining: float, time_remaining: float) -> float:
    """The pace number. Negative is ahead of the locked target, positive is behind it."""
    return eta_remaining - time_remaining


def format_delta(seconds: float) -> str:
    """``-02:15`` when ahead, ``+01:30`` when behind — the format the driver sees."""
    sign = "+" if seconds >= 0 else "-"
    total = int(abs(round(seconds)))
    return f"{sign}{total // 60:02d}:{total % 60:02d}"
