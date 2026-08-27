"""Privacy-safe telemetry for the installed-WebKit introduction handoff.

The browser sends only state-machine shape: opaque run id, sequence number, elapsed timings,
runtime category, engine decisions and AudioContext state. User-authored introduction text, timer
labels and device identifiers are deliberately not accepted.
"""

from __future__ import annotations

import re

import telemetry

EVENT = "intro_trace"
MAX_EVENTS_PER_TRACE = 48

STAGES = frozenset(
    {
        "run_start",
        "intro_session_start",
        "chunk_start",
        "azure_buffer_ready",
        "azure_context_check",
        "azure_started",
        "audio_state",
        "azure_complete",
        "azure_fallback",
        "device_started",
        "device_complete",
        "chunk_advance",
        "intro_session_finish",
        "intro_cancelled",
        "intro_callback",
        "chain_started",
        "first_timer_dispatched",
        "intro_not_started",
        "user_skip",
        "run_reset",
    }
)

_TRACE = re.compile(r"^[a-f0-9]{16,64}$")
_ASSET = re.compile(r"^[a-f0-9]{12}$")

_INTEGER_FIELDS = {
    "seq": (0, MAX_EVENTS_PER_TRACE - 1),
    "elapsedMs": (0, 600_000),
    "runSerial": (0, 1_000_000),
    "timerIndex": (0, 1000),
    "chunkIndex": (0, 1000),
    "chunkCount": (0, 1000),
    "chars": (0, 100_000),
    "clipMs": (0, 300_000),
    "remainingMs": (-300_000, 300_000),
}
_BOOLEAN_FIELDS = {"serverReady", "synthReady", "serialMatch", "interrupted"}
_ENUM_FIELDS = {
    "runtime": {"native", "pwa"},
    "visibility": {"visible", "hidden", "prerender", "unknown"},
    "runStatus": {"idle", "intro", "running", "paused", "done", "unknown"},
    "contextState": {"running", "suspended", "interrupted", "closed", "none", "unknown"},
    "engine": {"azure", "device", "none"},
    "reason": {
        "audio_ended",
        "duration_elapsed",
        "early_interruption",
        "fetch_failed",
        "context_unavailable",
        "context_not_running",
        "server_unavailable",
        "device_ended",
        "device_idle",
        "device_error",
        "device_exception",
        "device_unavailable",
        "chunk_watchdog",
        "device_watchdog",
        "reading_ceiling",
        "final_chunk",
        "next_chunk",
        "intro_complete",
        "stale_callback",
        "user_skip",
        "reset",
        "no_engine",
    },
}


def record(payload) -> bool:
    """Validate and enqueue one trace point. Return false for any unrecognised shape."""
    if not isinstance(payload, dict):
        return False
    trace = payload.get("trace")
    stage = payload.get("stage")
    asset = payload.get("asset")
    if not isinstance(trace, str) or not _TRACE.fullmatch(trace):
        return False
    if stage not in STAGES:
        return False
    if asset is not None and (not isinstance(asset, str) or not _ASSET.fullmatch(asset)):
        return False

    meta = {"trace": trace, "stage": stage}
    if asset:
        meta["asset"] = asset

    for field, (minimum, maximum) in _INTEGER_FIELDS.items():
        value = payload.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
            if field in {"seq", "elapsedMs"}:
                return False
            continue
        meta[field] = value

    for field in _BOOLEAN_FIELDS:
        value = payload.get(field)
        if isinstance(value, bool):
            meta[field] = value

    for field, allowed in _ENUM_FIELDS.items():
        value = payload.get(field)
        if isinstance(value, str) and value in allowed:
            meta[field] = value

    telemetry.record("timer", EVENT, value=meta["elapsedMs"], meta=meta, anonymous=True)
    return True
