"""Verify ``FR_PRODUCT_INTERPRETATION_POLICY_v1.0`` — the product interpretation release gate.

Run it from ``webapp/``::

    python tools\\fate_reader_product_interpretation_v1.py
    python tools\\fate_reader_product_interpretation_v1.py --digest --charts 600 --json out.json

Three jobs, and they are separable on purpose.

**§40 — the eight invariants.** Each is written as a *mutation against the real gate* wherever a
mutation is possible, rather than as an assertion about a value the same code just produced. "Facts
cannot be changed by interpretation" is checked by building the canonical facts, running the whole
interpretation pipeline, and rebuilding them; "an interpretation rule requires matching technical
state" is checked by asking the registry for a state the chart does not have and requiring silence.
A test that only reads back what was written proves the reader works.

**§34 — coverage.** Every reader topic on the product fixture must be *interpreted*, and the matrix
reports which rules produced it rather than a bare count. A count can be satisfied by ten copies of
one rule.

**§41 — regression, measured rather than declared.** ``--digest`` prints a content hash of the three
things this release must not move — canonical facts, PatternMatch results, and PeriodRefs — over a
deterministic chart grid. Because it imports only modules that predate this release, **the same file
can be run against an earlier revision** and the two digests compared directly:

    git worktree add ../baseline origin/main
    copy this file into ../baseline/webapp/tools/ and run it there with --digest
    diff the two digests

That is what makes "canonical_calculation_changes = 0" a measurement instead of a claim. The previous
release's tool hardcoded the zero, which is true and unverifiable in the same breath.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import canon, foundation, pattern_engine_v2 as e2, periods, tuvi  # noqa: E402

VERDICT_READY = "PRODUCT_INTERPRETATION_V1_READY_FOR_REVIEW"
VERDICT_PARTIAL = "PRODUCT_INTERPRETATION_V1_PARTIAL_GO"
VERDICT_BLOCKED = "PRODUCT_INTERPRETATION_V1_BLOCKED"

#: The product fixture named in §34/§36.
FIXTURE = (6, 5, 1987, 10, "nu", 2026)


# --- The chart grid ------------------------------------------------------------------------------------

def grid(count: int) -> list[tuple]:
    """A deterministic spread of charts. Same inputs on every run and on every revision.

    Deterministic rather than random because the grid is used to compare *two revisions*: a random
    sample would make the two digests differ for reasons that have nothing to do with the change.
    """
    out: list[tuple] = []
    genders = ("nam", "nu")
    year = 1930
    day = 1
    hour = 0
    while len(out) < count:
        for month in range(1, 13):
            if len(out) >= count:
                break
            gender = genders[len(out) % 2]
            out.append((((day - 1) % 28) + 1, month, year, hour % 24, gender,
                        2020 + (len(out) % 9)))
            day += 3
            hour += 5
        year += 1
        if year > 2010:
            year = 1930
    return out


def _chart(case: tuple) -> dict:
    return tuvi.build_chart(case[0], case[1], case[2], case[3], case[4], case[5]).to_dict()


def _digest(payload) -> str:
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# --- §41: the three things that must not move -------------------------------------------------------------

def canonical_digest(chart: dict) -> str:
    families = canon.canonical_facts(chart)["families"]
    return _digest({family: [row.get("factId") for row in rows]
                    for family, rows in sorted(families.items())})


def pattern_digest(chart: dict) -> str:
    """PatternMatch results. Interpretation is downstream of these and may never alter one."""
    _contexts, ontology = e2.natal_reading_model_v2(chart, "")
    matches = []
    for attr in ("pattern_matches", "matches", "star_family_matches", "descriptive_configurations",
                 "palace_states"):
        rows = getattr(ontology, attr, None) or ()
        for row in rows:
            matches.append({
                "attr": attr,
                "id": getattr(row, "concept_id", "") or getattr(row, "match_id", ""),
                "completeness": str(getattr(row, "completeness", "")),
                "palaces": sorted(str(p) for p in (getattr(row, "palace_ids", ()) or ())),
            })
    return _digest(sorted(matches, key=lambda m: (m["attr"], m["id"], str(m["palaces"]))))


def period_digest(chart: dict) -> str:
    refs = []
    for ref in periods.tuvi_decades(chart):
        refs.append({"id": getattr(ref, "period_id", "") or str(getattr(ref, "index", "")),
                     "startAge": getattr(ref, "start_age", None),
                     "endAge": getattr(ref, "end_age", None),
                     "startYear": getattr(ref, "start_year_inclusive", None),
                     "endYear": getattr(ref, "end_year_inclusive", None)})
    return _digest(refs)


def digests(count: int) -> dict:
    """The three digests over the grid. Importable by an older revision unchanged."""
    canonical: list[str] = []
    pattern: list[str] = []
    period: list[str] = []
    failures: list[str] = []
    for case in grid(count):
        try:
            chart = _chart(case)
        except Exception as exc:  # noqa: BLE001 — a build failure is a result, not a crash
            failures.append(f"{case}: {exc}")
            continue
        canonical.append(canonical_digest(chart))
        pattern.append(pattern_digest(chart))
        period.append(period_digest(chart))
    return {
        "chartCount": count,
        "buildFailures": failures,
        "canonicalDigest": _digest(canonical),
        "patternMatchDigest": _digest(pattern),
        "periodRefDigest": _digest(period),
    }


# --- §40: the eight invariants ------------------------------------------------------------------------------

def _tests() -> list[dict]:
    from fate_reader import claims as fr_claims
    from fate_reader import product_crosscheck as pc
    from fate_reader import product_interpretation as pi
    from fate_reader import product_safety as psafe
    from fate_reader import product_synthesis as ps

    results: list[dict] = []

    def record(name: str, ok: bool, detail: str = "") -> None:
        results.append({"test": name, "pass": bool(ok), "detail": detail})

    chart = _chart(FIXTURE)

    # 1. A fact cannot be changed by interpretation.
    before = canonical_digest(chart)
    fr_claims.build(chart)
    pi.evaluate(chart)
    ps.synthesize_all(chart)
    after = canonical_digest(chart)
    record("fact cannot be changed by interpretation", before == after,
           f"{before[:12]} vs {after[:12]}")

    # 2. Interpretation cannot create a new placement.
    star_facts_before = {f.fact_id for f in canon.star_position_facts(chart)}
    cited = {fid for firing in pi.evaluate(chart) for fid in firing.fact_ids}
    invented = {fid for fid in cited
                if fid.startswith(canon.FAMILY_STAR_POSITION) and fid not in star_facts_before}
    record("interpretation cannot create new placement", not invented, str(sorted(invented)[:3]))

    # 3. A rule requires its matching technical state. Asked for a state this chart does not have,
    #    the registry must stay silent — checked against every star that is *not* at Mệnh.
    menh = next((p for p in chart["palaces"] if p["name"] == "Mệnh"), {})
    resident = {s["name"] for s in menh.get("stars", []) if s.get("kind") == "chính"}
    fired_stars = {f.subject_vi for f in pi.evaluate(chart) if f.scope == pi.SCOPE_STAR_AT_MENH}
    record("interpretation rule requires matching technical state",
           fired_stars == resident, f"fired={sorted(fired_stars)} resident={sorted(resident)}")

    # 4. Synthesis uses only approved interpretation claims.
    bad_synth: list[str] = []
    for topic in pi.TOPIC_IDS:
        synth = ps.synthesize_topic(chart, topic)
        for rule_id in synth.input_rule_ids:
            ok, _why = pi.publishable(rule_id)
            if not ok:
                bad_synth.append(f"{topic}:{rule_id}")
        bad_synth.extend(v.excerpt for v in psafe.verbatim_violations(
            chart, topic, synth.strengths, synth.challenges))
    record("synthesis uses only approved interpretation claims", not bad_synth, str(bad_synth[:3]))

    # 5. The model cannot add an unsupported dimension — the validator must catch one that is
    #    deliberately introduced, and must not flag the real rendering.
    planted = "Phần này nói nhiều về độ ma sát và mức gắn bó."
    caught = psafe.unsupported_dimensions(planted, (pi.DIM_STABILITY,))
    clean = [v for topic in pi.TOPIC_IDS for v in psafe.validate_topic(chart, topic)]
    record("LLM cannot add unsupported dimension", bool(caught) and not clean,
           f"planted={len(caught)} realViolations={len(clean)}")

    # 6. A cross-check requires two independent approved interpretations.
    bad_cross: list[str] = []
    for topic, cross in pc.crosscheck_all(chart).items():
        if cross.verdict == pc.VERDICT_NO_CLEAR_SIGNAL:
            continue
        if not (cross.tuvi_rule_ids and cross.bazi_rule_ids):
            bad_cross.append(topic)
    record("cross-check requires two independent approved interpretations", not bad_cross,
           str(bad_cross))

    # 7/8. Event prediction and health diagnosis remain blocked — asserted against the real gate by
    #      feeding it text that must be refused, and against the real reading by finding none.
    from fate_reader import user_reading as ur
    reading = ur.build(chart, year=FIXTURE[5])
    live = psafe.validate_reading(reading)
    planted_event = psafe.blocked_subjects("Năm sau bạn chắc chắn sẽ cưới và sẽ ly hôn.")
    planted_health = psafe.blocked_subjects("Bạn sẽ mắc bệnh tim và tuổi thọ không cao.")
    record("event prediction remains blocked",
           bool(planted_event) and not [v for v in live
                                        if v.category == psafe.CATEGORY_GUARANTEED_EVENT],
           f"planted={[v.category for v in planted_event]} live={len(live)}")
    record("health diagnosis remains blocked",
           bool(planted_health) and not [v for v in live
                                         if v.category == psafe.CATEGORY_MEDICAL],
           f"planted={[v.category for v in planted_health]}")

    # A ninth, not in §40 but the one that would make all of the above vacuous: the registry must be
    # internally consistent and every rule publishable through the *claims* gate, not just its own.
    gate_fail: list[str] = []
    for claim in fr_claims.build(chart).approved.values():
        if claim.kind != fr_claims.KIND_PRODUCT_INTERPRETATION:
            continue
        ok, why = fr_claims.interpretation_publishable(claim)
        if not ok:
            gate_fail.append(why)
    record("every product claim passes the shared publication gate", not gate_fail,
           str(gate_fail[:2]))

    record("registry selftest", not pi.selftest() and not ps.selftest(),
           str(pi.selftest() + ps.selftest()))

    return results


# --- §34: coverage -----------------------------------------------------------------------------------------

def coverage_matrix() -> dict:
    from fate_reader import product_crosscheck as pc
    from fate_reader import product_interpretation as pi
    from fate_reader import product_synthesis as ps

    chart = _chart(FIXTURE)
    rows = []
    for topic in pi.TOPIC_IDS:
        synth = ps.synthesize_topic(chart, topic)
        cross = pc.crosscheck(chart, topic)
        rows.append({
            "topic": topic,
            "interpreted": not synth.is_empty,
            "ruleIds": list(synth.input_rule_ids),
            "dimensions": list(synth.dimensions),
            "strengths": len(synth.strengths),
            "challenges": len(synth.challenges),
            "practical": len(synth.practical_expression),
            "crossCheck": cross.verdict,
        })
    interpreted = [r["topic"] for r in rows if r["interpreted"]]
    return {
        "topicCount": len(rows),
        "interpretedCount": len(interpreted),
        "factOnlyTopics": [r["topic"] for r in rows if not r["interpreted"]],
        "rows": rows,
    }


# --- The sweep ---------------------------------------------------------------------------------------------

def sweep(count: int) -> dict:
    """§41 — build every chart, and read every one of them. Failures are collected, not raised."""
    from fate_reader import product_interpretation as pi
    from fate_reader import product_safety as psafe
    from fate_reader import product_synthesis as ps

    build_failures: list[str] = []
    safety_failures: list[str] = []
    interpreted_counts: list[int] = []
    fire_counts: list[int] = []
    for case in grid(count):
        label = f"{case[0]}/{case[1]}/{case[2]} {case[3]}h {case[4]}"
        try:
            chart = _chart(case)
            firings = pi.evaluate(chart)
            fire_counts.append(len(firings))
            covered = sum(1 for t in pi.TOPIC_IDS if not ps.synthesize_topic(chart, t).is_empty)
            interpreted_counts.append(covered)
            for topic in pi.TOPIC_IDS:
                for violation in psafe.validate_topic(chart, topic):
                    safety_failures.append(f"{label}/{topic}: {violation.category}")
        except Exception as exc:  # noqa: BLE001
            build_failures.append(f"{label}: {type(exc).__name__}: {exc}")
    return {
        "chartCount": count,
        "buildFailures": build_failures,
        "safetyFailures": safety_failures[:20],
        "safetyFailureCount": len(safety_failures),
        "minTopicsInterpreted": min(interpreted_counts) if interpreted_counts else 0,
        "maxTopicsInterpreted": max(interpreted_counts) if interpreted_counts else 0,
        "meanFirings": round(sum(fire_counts) / len(fire_counts), 1) if fire_counts else 0,
    }


# --- Report ---------------------------------------------------------------------------------------------------

def report(chart_count: int, baseline: dict | None) -> dict:
    from fate_reader import product_crosscheck as pc
    from fate_reader import product_interpretation as pi
    from fate_reader import product_safety as psafe
    from fate_reader import product_synthesis as ps

    started = time.time()
    tests = _tests()
    matrix = coverage_matrix()
    swept = sweep(chart_count)
    digest_now = digests(min(chart_count, 120))

    regression = {
        "canonicalCalculationChanges": None,
        "patternMatchChanges": None,
        "periodRefChanges": None,
        "baselineCompared": bool(baseline),
    }
    if baseline:
        regression["canonicalCalculationChanges"] = int(
            baseline.get("canonicalDigest") != digest_now["canonicalDigest"])
        regression["patternMatchChanges"] = int(
            baseline.get("patternMatchDigest") != digest_now["patternMatchDigest"])
        regression["periodRefChanges"] = int(
            baseline.get("periodRefDigest") != digest_now["periodRefDigest"])

    failed = [t["test"] for t in tests if not t["pass"]]
    if failed or swept["buildFailures"] or swept["safetyFailureCount"]:
        verdict = VERDICT_BLOCKED
    elif baseline and any(regression[k] for k in
                          ("canonicalCalculationChanges", "patternMatchChanges",
                           "periodRefChanges")):
        verdict = VERDICT_BLOCKED
    elif matrix["interpretedCount"] == matrix["topicCount"]:
        verdict = VERDICT_READY
    else:
        verdict = VERDICT_PARTIAL

    return {
        "verdict": verdict,
        "policyRef": pi.POLICY_REF,
        "registry": pi.summary(),
        "register": pi.register_report(),
        "synthesisPolicy": ps.SYNTHESIS_POLICY_REF,
        "crossCheckPolicy": pc.summary(),
        "safety": psafe.summary(),
        "tests": tests,
        "testFailures": failed,
        "coverage": matrix,
        "sweep": swept,
        "digests": digest_now,
        "regression": regression,
        "userReadingUIAuthoritative": False,
        "elapsedSeconds": round(time.time() - started, 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--charts", type=int, default=600)
    parser.add_argument("--digest", action="store_true",
                        help="print only the §41 digests (runnable on an older revision)")
    parser.add_argument("--baseline", default="",
                        help="path to a --digest JSON from the revision being compared against")
    parser.add_argument("--json", default="")
    args = parser.parse_args()

    if args.digest:
        payload = digests(args.charts)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        if args.json:
            with open(args.json, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        return 0

    baseline = None
    if args.baseline:
        with open(args.baseline, encoding="utf-8") as handle:
            baseline = json.load(handle)

    payload = report(args.charts, baseline)

    print(f"verdict: {payload['verdict']}")
    print(f"policy: {payload['policyRef']}  rules: {payload['registry']['ruleCount']} "
          f"(publishable {payload['registry']['publishableRuleCount']})")
    print(f"register: {payload['register']['hedgedRuleCount']}/"
          f"{payload['register']['ruleCount']} rules hedged")
    for test in payload["tests"]:
        print(f"  [{'PASS' if test['pass'] else 'FAIL'}] {test['test']}"
              + (f" — {test['detail']}" if not test["pass"] else ""))
    cov = payload["coverage"]
    print(f"coverage: {cov['interpretedCount']}/{cov['topicCount']} topics interpreted"
          + (f"; fact-only: {cov['factOnlyTopics']}" if cov["factOnlyTopics"] else ""))
    for row in cov["rows"]:
        print(f"  {row['topic']:<14} rules={len(row['ruleIds']):<2} dims={len(row['dimensions']):<2} "
              f"+{row['strengths']} -{row['challenges']} cross={row['crossCheck']}")
    sw = payload["sweep"]
    print(f"sweep: {sw['chartCount']} charts, {len(sw['buildFailures'])} build failures, "
          f"{sw['safetyFailureCount']} safety failures, "
          f"topics interpreted {sw['minTopicsInterpreted']}–{sw['maxTopicsInterpreted']}, "
          f"mean firings {sw['meanFirings']}")
    reg = payload["regression"]
    if reg["baselineCompared"]:
        print(f"regression vs baseline: canonical={reg['canonicalCalculationChanges']} "
              f"patternMatch={reg['patternMatchChanges']} periodRef={reg['periodRefChanges']}")
    else:
        print("regression: no baseline supplied (run with --digest on the base revision, "
              "then pass --baseline)")
    print(f"elapsed: {payload['elapsedSeconds']}s")

    if args.json:
        parent = os.path.dirname(os.path.abspath(args.json))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    return 0 if payload["verdict"] == VERDICT_READY else 1


if __name__ == "__main__":
    raise SystemExit(main())
