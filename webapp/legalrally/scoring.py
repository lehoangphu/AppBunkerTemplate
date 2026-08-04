"""Points, and the rules that stop points rewarding speed.

The name is the constraint. A game that pays out in proportion to how far under the target you
finish is a game that pays out for speeding, so:

* **Beating the target is capped.** Past :data:`BEAT_CAP_SECONDS` under target, finishing faster
  earns nothing more. There is never a reason to push.
* **The target carries a buffer.** :data:`TARGET_BUFFER` pads the router's own estimate, because a
  target you usually miss is one you are tempted to speed for. Making the clock beatable at the
  limit is an anti-speeding measure, not a generosity — it is the same lever as capping the bonus,
  pointed at the other end.
* **Over the limit warns; it does not void.** Speeding is the driver's business and the law's, and a
  run that vanishes teaches nothing. The seconds spent over are counted, shown live, and reported on
  the result, so the driver always knows — but the run still stands.
* **Impossible is impossible.** A sustained speed no legal road supports still voids the run
  outright. That is not a speeding rule: it is what catches someone spoofing location or riding a
  train, and without it a leaderboard is worthless.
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

# --- The target ---------------------------------------------------------------------------------

# How much slack the locked clock carries over the router's own estimate. HERE's traffic-aware
# duration assumes an uninterrupted drive at the limit; a real one stops to park, waits at a light
# that just changed, and pulls out of a drive. Racing the raw estimate therefore means usually
# losing, and a clock you usually lose to is one you are tempted to speed for.
TARGET_BUFFER = 0.10


def target_for(duration_seconds: float) -> int:
    """The locked target for a route whose routed duration is *duration_seconds*.

    **The only place the buffer is applied.** Both the number on the option card and the number
    written to `legalrally_runs.target_seconds` come through here, so what the driver was shown is
    exactly what they are racing. Applying it in one of the two would show 9:43 and then lock 10:41,
    which reads as a bug and destroys the one promise the app makes.
    """
    return int(round(max(0.0, duration_seconds) * (1.0 + TARGET_BUFFER)))


# --- Anti-speeding thresholds -------------------------------------------------------------------

# GPS speed is noisy and limits change at signs, not at polyline vertices, so a small tolerance is
# needed before an over-limit reading means anything. 4 m/s is about 9 mph / 14 km/h.
SPEED_TOLERANCE_MPS = 4.0

# Total seconds above the limit before the driver is told they have been speeding for a while. It
# no longer voids anything — see the module docstring — but it is still the point at which "you are
# over" becomes "you have been over for a while", which is the honest thing to say.
OVER_LIMIT_WARN_SECONDS = 45

# No public road in the world legally supports this. 55 m/s is about 123 mph / 198 km/h.
IMPOSSIBLE_SPEED_MPS = 55.0

VOID_IMPOSSIBLE = "impossible_speed"
VOID_ABANDONED = "abandoned"

# Retired. Kept as a constant because runs voided under the old rule are still in the database and
# still render their reason on the result screen; removing it would show them a blank verdict.
VOID_OVER_LIMIT = "over_limit"


def is_over_limit(speed_mps: float, limit_mps: float) -> bool:
    """True when a fix is meaningfully above the legal limit for where it was taken."""
    if limit_mps <= 0:
        return False
    return speed_mps > limit_mps + SPEED_TOLERANCE_MPS


def void_reason(over_limit_seconds: float, max_speed_mps: float) -> str:
    """The reason this run cannot count, or ``""`` if it can.

    Note what is *not* here: sustained speeding. It is warned about, counted and reported, but it no
    longer voids — only a speed no road can legally support does, because that is evidence the
    device was not in a car at all.
    """
    if max_speed_mps >= IMPOSSIBLE_SPEED_MPS:
        return VOID_IMPOSSIBLE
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
