"""Optional route telemetry shared by future apps."""

from __future__ import annotations

import time
from flask import g, request
import telemetry

VALUE_DURATION = "duration_ms"
SCENARIOS: dict[tuple[str, str], tuple[str, str, str | None]] = {}
DIRECT_EVENTS: dict[str, set[str]] = {}
_STARTED = "_telemetry_started"


def init_app(app) -> None:
    @app.before_request
    def _telemetry_start():
        setattr(g, _STARTED, time.monotonic())

    @app.after_request
    def _telemetry_record(response):
        try:
            rule = request.url_rule
            if rule is None or not (200 <= response.status_code < 300):
                return response
            entry = SCENARIOS.get((request.method, rule.rule))
            if entry is None:
                return response
            slug, event, value_kind = entry
            value = None
            if value_kind == VALUE_DURATION:
                started = getattr(g, _STARTED, None)
                if started is not None:
                    value = int((time.monotonic() - started) * 1000)
            telemetry.record(slug, event, value=value)
        except Exception:
            pass
        return response


def declared_routes() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {slug: list(events) for slug, events in DIRECT_EVENTS.items()}
    for slug, event, _ in SCENARIOS.values():
        out.setdefault(slug, []).append(event)
    for events in out.values():
        events.sort()
    return out
