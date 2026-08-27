"""Verify platform telemetry: the writer, the route map and the catalogue.

Run from ``webapp/``::

    python tools\\check_telemetry.py

Telemetry has an unusual failure mode: when it is broken it produces *silence*, and silence is
indistinguishable from "nobody used the feature". A dashboard reporting a broken pipeline as fact is
worse than no dashboard. So the assertions here are mostly about the ways it can be quietly wrong:

* a declared route that does not exist — a signal that will never fire, invisible forever;
* a catalogue unit that disagrees with what is actually recorded — a wrong word next to a real
  number ("3200 blocks" when it is 3200 ms);
* a catalogued event nothing emits — a scenario the console would show as never used;
* recording that blocks, raises, or leaks personal data.

The database is stubbed, so this runs anywhere with no network.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("FLASK_SECRET_KEY", "check-telemetry-secret")

import scenarios  # noqa: E402
import telemetry  # noqa: E402
from admin import catalogue  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  -- {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def main() -> int:
    import app as webapp

    # --- The route map is real -----------------------------------------------------------
    print("== the route map points at routes that exist ==")
    real = {
        (method, str(rule.rule))
        for rule in webapp.app.url_map.iter_rules()
        for method in (rule.methods or set())
    }
    missing = sorted(key for key in scenarios.SCENARIOS if key not in real)
    check(
        f"all {len(scenarios.SCENARIOS)} declared routes exist",
        not missing,
        f"missing: {missing}" if missing else "",
    )
    # A check that cannot fail proves nothing, so prove this one can.
    check(
        "the existence check would catch a wrong rule",
        ("POST", "/legalrally/api/definitely-not-a-route") not in real,
    )

    # --- The catalogue agrees with what is recorded ---------------------------------------
    print("\n== the catalogue matches what is actually recorded ==")
    declared = scenarios.declared_routes()

    unit_drift = []
    for (_method, _rule), (slug, event, value_kind) in scenarios.SCENARIOS.items():
        unit = catalogue.unit_for(slug, event)
        if value_kind == scenarios.VALUE_DURATION and unit != "ms":
            unit_drift.append(f"{slug}.{event} records ms but is labelled {unit!r}")
        if value_kind is None and unit:
            unit_drift.append(f"{slug}.{event} records no value but is labelled {unit!r}")
    check("no unit says one thing while the code records another", not unit_drift, str(unit_drift[:3]))

    orphan_catalogue = []
    for slug, entries in catalogue.CATALOGUE.items():
        for event in entries:
            if event not in declared.get(slug, []):
                orphan_catalogue.append(f"{slug}.{event}")
    check(
        "no catalogued event is impossible to emit",
        not orphan_catalogue,
        f"would show as never-used: {orphan_catalogue}" if orphan_catalogue else "",
    )

    check(
        "an uncatalogued event still gets a readable label",
        catalogue.label_for("bookreader", "some_new_thing") == "Some new thing",
        "a missing label must never hide a real signal",
    )
    check(
        "the Timer introduction trace is declared as elapsed milliseconds",
        catalogue.unit_for("timer", "intro_trace") == "ms"
        and "intro_trace" in declared.get("timer", []),
    )

    # --- Identity is one-way --------------------------------------------------------------
    print("\n== identity ==")
    email = "someone@example.com"
    key = telemetry.user_key(email)
    check("a user key is produced", bool(key) and len(key) == 32, f"len={len(key or '')}")
    check("it is stable for the same person", key == telemetry.user_key(email))
    check("it differs per person", key != telemetry.user_key("other@example.com"))
    check("it does not contain the address", email not in (key or ""), "not an email in a costume")
    check("anonymous stays anonymous", telemetry.user_key(None) is None)

    real_salt = telemetry._salt
    telemetry._salt = lambda: "a-different-deployment"
    try:
        check("the salt changes the key", telemetry.user_key(email) != key, "not a bare sha256 of the address")
    finally:
        telemetry._salt = real_salt

    # --- Recording is safe ----------------------------------------------------------------
    print("\n== recording ==")
    captured: list[list[dict]] = []
    real_write = telemetry._write
    telemetry._write = lambda rows: captured.append(list(rows))
    try:
        telemetry.record("timer", "chain_created", value=3, meta={"source": "explore"})
        telemetry.flush(timeout=2.0)
        row = captured[0][0] if captured and captured[0] else {}
        check("a plain event is recorded", row.get("event") == "chain_created", str(row.get("event")))
        check("its value is kept", row.get("value") == 3)
        check("its meta is kept", '"source":"explore"' in (row.get("meta") or ""))

        captured.clear()
        telemetry.record("timer", "x", meta={"nested": {"a": 1}, "ok": 2, "big": "y" * 500})
        telemetry.flush(timeout=2.0)
        meta = (captured[0][0].get("meta") or "") if captured and captured[0] else ""
        check("a nested object is dropped from meta", "nested" not in meta, meta[:60])
        check("a scalar survives", '"ok":2' in meta, meta[:60])
        check("a long string is truncated, not dropped whole", '"big"' in meta and len(meta) < 400)

        captured.clear()
        telemetry.record("", "no_slug")
        telemetry.record("timer", "")
        telemetry.flush(timeout=2.0)
        check("an empty slug or event records nothing", not captured, str(captured))
    finally:
        telemetry._write = real_write

    # A failing database must not surface to the caller. Stubbed at the *engine*, so this exercises
    # the real _write error handling rather than replacing the thing under test.
    import db as real_db

    original_engine = real_db.get_engine

    def no_engine():
        raise RuntimeError("no database configured")

    real_db.get_engine = no_engine
    telemetry._schema_ready = False
    try:
        before = telemetry.stats()["failed"]
        telemetry.record("timer", "chain_created")
        telemetry.flush(timeout=2.0)
        check(
            "a database failure is swallowed and counted, not raised",
            telemetry.stats()["failed"] > before,
            f"failed {telemetry.stats()['failed'] - before}",
        )
    finally:
        real_db.get_engine = original_engine
        telemetry._schema_ready = False

    # --- Recording does not block ---------------------------------------------------------
    print("\n== recording never blocks the request ==")
    slow = threading.Event()

    def stall(rows):
        slow.wait(3.0)

    telemetry._write = stall
    try:
        started = time.monotonic()
        for _ in range(50):
            telemetry.record("timer", "chain_created")
        elapsed = (time.monotonic() - started) * 1000
        check(
            "50 events queue in well under a millisecond each",
            elapsed < 250,
            f"{elapsed:.1f}ms total for 50",
        )
    finally:
        slow.set()
        # Drain without writing. Letting these flush would put 50 synthetic rows into whatever
        # database is configured — a check tool must not leave fake usage behind in the very table
        # the console reports on.
        telemetry._drain(1000)
        telemetry._write = real_write

    # The queue is a buffer, not a store: full means drop, never block.
    real_queue = telemetry._queue
    import queue as _q

    telemetry._queue = _q.Queue(maxsize=2)
    try:
        dropped_before = telemetry.stats()["dropped"]
        for _ in range(20):
            telemetry.record("timer", "chain_created")
        check(
            "a full queue drops rather than blocking",
            telemetry.stats()["dropped"] > dropped_before,
            f"dropped {telemetry.stats()['dropped'] - dropped_before}",
        )
    finally:
        telemetry._queue = real_queue

    # --- High-frequency routes stay out ---------------------------------------------------
    print("\n== the noisy routes are deliberately not instrumented ==")
    noisy = [
        ("POST", "/legalrally/api/runs/<run_id>/samples"),
        ("POST", "/masterbuilder/api/agents/<agent_id>/heartbeat"),
        ("POST", "/masterbuilder/api/agents/<agent_id>/wait"),
        ("POST", "/translatordemo/voice/partial"),
        ("POST", "/vietnamese/voice/partial"),
    ]
    instrumented_noisy = [f"{m} {r}" for m, r in noisy if (m, r) in scenarios.SCENARIOS]
    check(
        "no per-tick route is instrumented",
        not instrumented_noisy,
        f"would swamp the table: {instrumented_noisy}" if instrumented_noisy else "",
    )

    # --- The hook only counts successes ----------------------------------------------------
    print("\n== the hook ==")
    captured.clear()
    telemetry._write = lambda rows: captured.append(list(rows))
    try:
        client = webapp.app.test_client()
        # An unauthenticated POST to an instrumented route is refused, so nothing may be recorded.
        response = client.post("/masterbuilder/api/tasks", json={"title": "x"})
        telemetry.flush(timeout=2.0)
        recorded = [row for batch in captured for row in batch]
        check(
            f"a refused request ({response.status_code}) records nothing",
            not recorded,
            "a 4xx is a scenario that did not happen",
        )

        captured.clear()
        client.get("/timer/api/chains/explore")
        telemetry.flush(timeout=2.0)
        recorded = [row for batch in captured for row in batch]
        check(
            "a successful request records its scenario",
            any(r["event"] == "explore_viewed" for r in recorded),
            str([r["event"] for r in recorded]),
        )

        captured.clear()
        diagnostic = {
            "trace": "0123456789abcdef0123456789abcdef",
            "stage": "chain_started",
            "seq": 9,
            "elapsedMs": 3210,
            "runtime": "pwa",
            "asset": "0123456789ab",
            "runStatus": "running",
            "runSerial": 2,
            "timerIndex": 0,
            "contextState": "suspended",
            "text": "must not be stored",
        }
        with client.session_transaction() as signed_in:
            signed_in["user"] = {
                "sub": "timer-diagnostic-owner",
                "email": "owner@example.invalid",
            }
        response = client.post("/timer/api/intro-diagnostics", json=diagnostic)
        telemetry.flush(timeout=2.0)
        recorded = [row for batch in captured for row in batch]
        row = next((item for item in recorded if item["event"] == "intro_trace"), {})
        check("a valid installed-intro trace point is accepted", response.status_code == 204)
        check("the trace stores elapsed milliseconds", row.get("value") == 3210, str(row))
        check("the trace cannot be linked to a signed-in person", row.get("user_key") is None)
        check("the trace stores state shape but never extra content",
              '"stage":"chain_started"' in (row.get("meta") or "")
              and "must not be stored" not in (row.get("meta") or ""))

        captured.clear()
        diagnostic["stage"] = "invented_stage"
        response = client.post("/timer/api/intro-diagnostics", json=diagnostic)
        telemetry.flush(timeout=2.0)
        check("an unknown diagnostic stage is refused",
              response.status_code == 400 and not captured, str(response.status_code))

        oversized = json.dumps({**diagnostic, "stage": "chain_started", "padding": "x" * 5000})
        response = client.open(
            "/timer/api/intro-diagnostics",
            method="POST",
            data=oversized,
            content_type="application/json",
            environ_overrides={"CONTENT_LENGTH": "", "wsgi.input_terminated": True},
        )
        telemetry.flush(timeout=2.0)
        check("a chunked body cannot bypass the diagnostic size limit",
              response.status_code == 400 and not captured, str(response.status_code))
    finally:
        telemetry._write = real_write
        # Anything still queued from driving those routes is discarded rather than written, for the
        # same reason as above: running the checks must not manufacture usage.
        telemetry._drain(1000)

    print("\n" + ("ALL PASSED" if not failures else f"FAILURES ({len(failures)}): {failures}"))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
