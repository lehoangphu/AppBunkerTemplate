"""Points, and the rules that stop points rewarding speed.

The name is the constraint. A game that pays out in proportion to how far under the target you
finish is a game that pays out for speeding, so:

* **Beating the target is capped.** Past :data:`BEAT_CAP_SECONDS` under target, finishing faster
  earns nothing more. There is never a reason to push.
* **Over the limit voids the run.** Not "flags", not "deducts" — a void run scores zero and never
  appears on a leaderboard. The limit comes from HERE's ``maxSpeed`` spans, with a tolerance for GPS
  noise and a minimum sustained duration so a single bad fix cannot ruin an honest drive.
* **Impossible is impossible.** A sustained speed no legal road supports voids the run outright,
  which is what catches someone spoofing location or riding a train.
* **The upside is in the choosing.** The persona multiplier rewards taking the interesting route, and
  the streak rewards showing up. Both are things you can do at zero mph.
"""

from __future__ import annotations

# Finishing at all is most of the score.
FINISH_POINTS = 100

# The most that beating the target can ever add, and the margin at which that maximum is reached.
MAX_BEAT_BONUS = 60
BEAT_CAP_SECONDS = 300.0

# Missing the target costs, but never below zero, and never more than the finish is worth.
LATE_PENALTY_PER_MINUTE = 4
MAX_LATE_PENALTY = 60

# Taking the harder character is worth more than taking the motorway. `gridlock` is retired but
# stays here so a run driven before the personas changed still scores the way it did on the day.
PERSONA_MULTIPLIER = {"rally": 1.25, "shortest": 1.0, "gridlock": 1.0, "expressway": 1.05}

STREAK_POINTS = 5
MAX_STREAK_POINTS = 50

# --- Anti-speeding thresholds -------------------------------------------------------------------

# GPS speed is noisy and limits change at signs, not at polyline vertices, so a small tolerance is
# needed before an over-limit reading means anything. 4 m/s is about 9 mph / 14 km/h.
SPEED_TOLERANCE_MPS = 4.0

# Total seconds spent above the limit that void the run. A short overtake or a bad fix will not
# reach it; sustained speeding will.
OVER_LIMIT_VOID_SECONDS = 45

# No public road in the world legally supports this. 55 m/s is about 123 mph / 198 km/h.
IMPOSSIBLE_SPEED_MPS = 55.0

VOID_OVER_LIMIT = "over_limit"
VOID_IMPOSSIBLE = "impossible_speed"
VOID_ABANDONED = "abandoned"


def is_over_limit(speed_mps: float, limit_mps: float) -> bool:
    """True when a fix is meaningfully above the legal limit for where it was taken."""
    if limit_mps <= 0:
        return False
    return speed_mps > limit_mps + SPEED_TOLERANCE_MPS


def void_reason(over_limit_seconds: float, max_speed_mps: float) -> str:
    """The reason this run cannot count, or ``""`` if it can."""
    if max_speed_mps >= IMPOSSIBLE_SPEED_MPS:
        return VOID_IMPOSSIBLE
    if over_limit_seconds >= OVER_LIMIT_VOID_SECONDS:
        return VOID_OVER_LIMIT
    return ""


def score(
    *,
    target_seconds: float,
    actual_seconds: float,
    persona: str,
    streak: int = 0,
    voided: bool = False,
) -> int:
    """Points for a finished run. A void run is worth nothing, whatever the clock said."""
    if voided or actual_seconds <= 0:
        return 0

    delta = actual_seconds - target_seconds  # negative means under target
    total = float(FINISH_POINTS)

    if delta < 0:
        beat = min(-delta, BEAT_CAP_SECONDS)
        total += MAX_BEAT_BONUS * (beat / BEAT_CAP_SECONDS)
    else:
        total -= min(MAX_LATE_PENALTY, LATE_PENALTY_PER_MINUTE * (delta / 60.0))

    total *= PERSONA_MULTIPLIER.get(persona, 1.0)
    total += min(MAX_STREAK_POINTS, max(0, streak) * STREAK_POINTS)
    return max(0, int(round(total)))


def summarise(*, target_seconds: float, actual_seconds: float) -> str:
    """The one-line verdict shown on the result screen."""
    delta = actual_seconds - target_seconds
    if delta <= -60:
        return "Comfortably inside the target."
    if delta < 0:
        return "Beat the clock."
    if delta < 60:
        return "Photo finish."
    return "The clock won this one."
