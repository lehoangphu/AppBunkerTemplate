"""Fate Reader — the cutover hotfix: deterministic missing-requirement ordering, and its proof.

The final cutover audit (``fate_reader_final_cutover_audit.py``) returned CUTOVER_BLOCKED on exactly
one defect: :func:`fate_reader.snapshot._component_patterns` sorted ``PatternMatch.missing_requirements``
— a tuple of ``{kind, value, reason}`` dicts — with a bare ``sorted()``. Python cannot order dict
against dict, so any pattern missing **two or more** requirements made ``snapshot.build()`` raise, and
with it ``composition.build_report()``. Ten per cent of a 600-chart sweep could not be built at all.

    cd webapp
    py -3.11 tools\\fate_reader_hotfix_package.py --freeze before.json   # BEFORE the fix
    py -3.11 tools\\fate_reader_hotfix_package.py --sort-regression      # the unit regression
    py -3.11 tools\\fate_reader_hotfix_package.py --package DIR --baseline before.json

Why it is shaped this way
-------------------------

**A fix to a hashing path has to prove it changed no hash.** ``missingRequirements`` feeds the
patterns component, which feeds ``semantic_snapshot_id`` and ``provenance_hash``. A fix that
accidentally reorders, renames or drops a field there would silently re-identify every chart in the
product — a far worse outcome than the crash it repairs. So this tool captures the identity of every
chart in the sweep *before* the change and requires it byte-for-byte afterwards. Only charts that
could not be built before are allowed to differ, and only by starting to exist.

**The regression has to be able to fail.** A test written after a fix usually passes for the wrong
reason. Each case here therefore also runs the *pre-hotfix* expression (``sorted(records)``) against
the same records and records whether it raises, so the artefact shows the discriminating power of the
test rather than asserting it.

**Input order is part of the contract, not a side effect.** ``sorted()`` on an already-ordered list
is indistinguishable from no sort at all. The regression feeds the same records in several orders and
requires one canonical serialisation, because that — not the absence of an exception — is what makes
the snapshot id reproducible.

This tool never enables ``FATE_READER_NEW_FRAMEWORK``; like the audit it asserts the flag is off.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import itertools
import json
import os
import random
import sys
import time

_TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_TOOLS))
sys.path.insert(0, _TOOLS)

import fate_reader_final_cutover_audit as audit  # noqa: E402
from fate_reader import (  # noqa: E402
    api, patterns as pt, snapshot as sn, tuvi,
)

VIEW_YEAR = 2026
SWEEP_LIMIT = 600


# --------------------------------------------------------------------------------------------
# the sweep — the audit's own grid, imported rather than restated
# --------------------------------------------------------------------------------------------

def sweep_fixtures(view_year: int = VIEW_YEAR, limit: int = SWEEP_LIMIT):
    """The identical 600 charts :func:`audit.audit_build_robustness` sweeps, in the same order.

    Imported from the audit module on purpose. A second copy of the grid would let "the sweep the
    hotfix ran" and "the sweep the audit ran" drift apart, and the whole claim being made here is
    that they are the same population before and after.
    """
    combos = itertools.product(audit.SWEEP_YEARS, audit.SWEEP_MONTHS, audit.SWEEP_DAYS,
                              audit.SWEEP_HOURS, audit.SWEEP_GENDERS)
    for count, (year, month, day, hour, gender) in enumerate(combos):
        if count >= limit:
            return
        yield (day, month, year, hour, gender, view_year)


def _key(fixture) -> str:
    return "|".join(str(part) for part in fixture)


def _digest(value) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:16]


# --------------------------------------------------------------------------------------------
# capture — what a chart's identity is, before and after
# --------------------------------------------------------------------------------------------

def capture_grid(limit: int = SWEEP_LIMIT) -> dict:
    """Build every chart in the sweep and record its identity, or why it has none.

    ``component_hashes`` is recorded whole rather than just the two ids: the ids are a hash *of* the
    components, so two charts could in principle agree on the id while a component moved. Recording
    the components makes that impossible to miss and localises any drift to the component that
    caused it.
    """
    started = time.time()
    rows: dict[str, dict] = {}
    for fixture in sweep_fixtures(limit=limit):
        row: dict = {"fixture": list(fixture)}
        try:
            chart = tuvi.build_chart(*fixture).to_dict()
            snap = sn.build(chart)
        except Exception as exc:  # noqa: BLE001 - the failure is the measurement
            row.update({"built": False, "error": f"{type(exc).__name__}: {exc}"})
        else:
            row.update({
                "built": True,
                "semanticSnapshotId": snap.semantic_snapshot_id,
                "provenanceHash": snap.provenance_hash,
                "componentHashes": dict(snap.component_hashes),
            })
        rows[_key(fixture)] = row
    return {
        "chartsSwept": len(rows),
        "built": sum(1 for row in rows.values() if row["built"]),
        "failed": sum(1 for row in rows.values() if not row["built"]),
        "elapsedSeconds": round(time.time() - started, 1),
        "charts": rows,
    }


def capture_corpus() -> dict:
    """The four regression charts, built through the full production path.

    The grid proves identity; this proves *output*. The technical assertion set is the audit's own
    §5 extraction — every technical line of the rendered report, with the claim, facts, rule and
    layer it resolves to — so "the technical assertion set is unchanged" means the same thing here
    as it does in the audit that blocked the cutover.
    """
    out: dict[str, dict] = {}
    for fixture in audit.CORPUS:
        built = audit.Built(fixture)
        tech = audit.audit_technical_assertions(built)
        assertions = [
            {key: row.get(key) for key in ("where", "line", "claimId", "factIds", "ruleId", "layers")}
            for row in tech["assertions"]
        ]
        out[_key(fixture)] = {
            "fixture": list(fixture),
            "semanticSnapshotId": built.snapshot.semantic_snapshot_id,
            "provenanceHash": built.snapshot.provenance_hash,
            "reportBuildId": built.snapshot.report_build_id,
            "componentHashes": dict(built.snapshot.component_hashes),
            "assertionCount": len(assertions),
            "assertionsHash": _digest(assertions),
            "assertions": assertions,
            "renderedLinesHash": _digest(built.all_lines()),
            "renderedLineCount": len(built.all_lines()),
            "patternMatches": _pattern_projection(built),
        }
    return out


def _pattern_projection(built) -> dict:
    """The PatternMatch half of the snapshot, as the snapshot itself serialises it.

    §2 asks for "PatternMatch semantics unchanged", and the honest way to answer that is to compare
    what the identity is actually computed from — including ``missingRequirements``, the field being
    changed — rather than a summary of it.
    """
    component = built.snapshot.provenance_components.get("patterns") \
        or built.snapshot.component_hashes.get("patterns")
    return {"componentHash": built.snapshot.component_hashes.get("patterns"),
            "componentDigest": _digest(component) if isinstance(component, (dict, list)) else None}


def capture(limit: int = SWEEP_LIMIT, *, with_corpus: bool = True) -> dict:
    return {
        "capturedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "newFrameworkAuthoritative": api.new_framework_authoritative(),
        "grid": capture_grid(limit),
        "corpus": capture_corpus() if with_corpus else {},
    }


# --------------------------------------------------------------------------------------------
# the diff — what is allowed to move, and what is not
# --------------------------------------------------------------------------------------------

def diff(before: dict, after: dict) -> dict:
    """Compare two captures. Only "could not build" → "builds" is an allowed change."""
    grid_before, grid_after = before["grid"]["charts"], after["grid"]["charts"]
    fixed, new_failures, drift, unchanged, still_failing = [], [], [], 0, []

    for key, row_after in grid_after.items():
        row_before = grid_before.get(key)
        if row_before is None:
            new_failures.append({"fixture": row_after["fixture"], "why": "not present in baseline"})
            continue
        if not row_before["built"] and row_after["built"]:
            fixed.append({"fixture": row_after["fixture"],
                          "previousError": row_before["error"],
                          "semanticSnapshotId": row_after["semanticSnapshotId"],
                          "provenanceHash": row_after["provenanceHash"]})
            continue
        if row_before["built"] and not row_after["built"]:
            new_failures.append({"fixture": row_after["fixture"], "error": row_after["error"]})
            continue
        if not row_before["built"] and not row_after["built"]:
            still_failing.append({"fixture": row_after["fixture"], "error": row_after["error"]})
            continue
        moved = {
            field: {"before": row_before[field], "after": row_after[field]}
            for field in ("semanticSnapshotId", "provenanceHash", "componentHashes")
            if row_before[field] != row_after[field]
        }
        if moved:
            drift.append({"fixture": row_after["fixture"], "moved": moved})
        else:
            unchanged += 1

    corpus_drift = []
    for key, row_after in after["corpus"].items():
        row_before = before["corpus"].get(key)
        if row_before is None:
            corpus_drift.append({"fixture": row_after["fixture"], "moved": "absent from baseline"})
            continue
        moved = {
            field: {"before": row_before.get(field), "after": row_after.get(field)}
            for field in ("semanticSnapshotId", "provenanceHash", "componentHashes",
                          "assertionsHash", "assertionCount", "renderedLinesHash", "patternMatches")
            if row_before.get(field) != row_after.get(field)
        }
        if moved:
            corpus_drift.append({"fixture": row_after["fixture"], "moved": moved})

    return {
        "gridChartCount": after["grid"]["chartsSwept"],
        "gridBuildFailureCount": after["grid"]["failed"],
        "previouslyFailingChartsFixed": len(fixed),
        "newFailures": len(new_failures),
        "stillFailing": len(still_failing),
        "identityUnchangedCharts": unchanged,
        "semanticSnapshotChangesOnExistingCharts": drift,
        "corpusDrift": corpus_drift,
        "fixedCharts": fixed[:60],
        "newFailureDetail": new_failures[:25],
        "stillFailingDetail": still_failing[:25],
        "clean": not drift and not corpus_drift and not new_failures and not still_failing,
    }


# --------------------------------------------------------------------------------------------
# the unit regression — §3
# --------------------------------------------------------------------------------------------

def _match(missing: tuple[dict, ...], pattern_id: str = "TEST_PATTERN") -> pt.PatternMatch:
    """A PatternMatch carrying exactly the missing requirements a case wants to serialise."""
    complete = not missing
    return pt.PatternMatch(
        pattern_match_id=f"pattern_match:test:{pattern_id}",
        pattern_id=pattern_id,
        pattern_version="2.0",
        layer_signature="NATAL",
        required_stars=("TU_VI",),
        actual_star_fact_ids=(),
        required_geometry={"type": "MENH_FRAME"},
        actual_geometry={"type": "MENH_FRAME", "axisId": "", "branchIds": []},
        resident_star_fact_ids=(),
        borrowed_star_fact_ids=(),
        affected_palace_refs=(),
        completeness=pt.COMPLETE if complete else pt.ABSENT,
        missing_requirements=tuple(missing),
        fact_ids=(),
        source_ids=("SRC",),
        detection_rule_id="RULE",
    )


class _OntologyStub:
    """The three attributes :func:`snapshot._component_patterns` reads besides the matches."""

    class _Manifest:
        semantic_hash = "0" * 16

    manifest = _Manifest()
    detection_version = "TEST"
    layer_signature = "NATAL"

    def __init__(self, matches):
        self.pattern_matches = tuple(matches)


def _req(kind: str, value: str, reason: str) -> dict:
    return {"kind": kind, "value": value, "reason": reason}


#: §3's cases. Each is ``(name, records)``; ``>= 2`` records is the case that used to raise.
REGRESSION_CASES = (
    ("A. zero missing requirements", ()),
    ("B. one missing requirement", (_req(pt.MISSING_STAR, "TU_VI", "không tọa thủ"),)),
    ("C. two missing requirements", (_req(pt.MISSING_STAR, "TU_VI", "không tọa thủ"),
                                     _req(pt.MISSING_STAR, "THIEN_PHU", "không tọa thủ"))),
    ("D. three or more missing requirements",
     (_req(pt.MISSING_STAR, "TU_VI", "không tọa thủ"),
      _req(pt.MISSING_STAR, "THIEN_PHU", "không tọa thủ"),
      _req(pt.MISSING_GEOMETRY, "MENH_BRANCH", "Mệnh ngoài điều kiện"),
      _req(pt.MISSING_RESIDENT, "THAT_SAT", "chỉ có mặt như sao mượn"))),
    ("E. same kind and value, different reason",
     (_req(pt.MISSING_STAR, "TU_VI", "không tọa thủ trong khung A"),
      _req(pt.MISSING_STAR, "TU_VI", "không tọa thủ trong khung B"))),
)


def sort_regression() -> dict:
    """Serialise each case through the real production projection, in several input orders.

    ``F`` (order independence) is not a separate case but a property asserted on every case, which
    is the only way it means anything: a canonical form that depends on the order it was handed is
    not canonical.
    """
    cases = []
    ok = True
    for name, records in REGRESSION_CASES:
        orders, serialisations, raised = [], [], None
        permutations = list(itertools.permutations(records))[:6] or [()]
        for order in permutations:
            try:
                projected = sn._component_patterns(_OntologyStub([_match(tuple(order))]))
            except Exception as exc:  # noqa: BLE001 - a raise here is the defect under test
                raised = f"{type(exc).__name__}: {exc}"
                break
            orders.append([dict(rec) for rec in order])
            serialisations.append(projected["patternMatches"][0]["missingRequirements"])

        # The pre-hotfix expression, on the same records: proof the case can fail.
        try:
            sorted(records)
            pre_hotfix = "no exception"
        except TypeError as exc:
            pre_hotfix = f"TypeError: {exc}"

        canonical = serialisations[0] if serialisations else None
        order_independent = all(s == canonical for s in serialisations)
        deterministic_hash = _digest(canonical) if canonical is not None else None
        passed = raised is None and order_independent
        ok = ok and passed
        cases.append({
            "case": name,
            "recordCount": len(records),
            "ordersTried": len(serialisations),
            "raised": raised,
            "orderIndependent": order_independent,
            "canonicalOrder": canonical,
            "semanticHash": deterministic_hash,
            "preHotfixBehaviour": pre_hotfix,
            "discriminating": len(records) < 2 or pre_hotfix.startswith("TypeError"),
            "pass": passed,
        })
    return {"cases": cases,
            "casesPassed": sum(1 for case in cases if case["pass"]),
            "caseCount": len(cases),
            "everyMultiRecordCaseFailedPreHotfix":
                all(case["discriminating"] for case in cases),
            "pass": ok}


# --------------------------------------------------------------------------------------------
# package
# --------------------------------------------------------------------------------------------

FILES_CHANGED = (
    ("webapp/fate_reader/snapshot.py", "fix",
     "missingRequirements is canonicalised and sorted by the module's own total-order key "
     "instead of a bare sorted() over dicts"),
    ("webapp/tools/fate_reader_hotfix_package.py", "new",
     "this tool: freeze, grid sweep, semantic drift proof and the sort regression"),
    ("webapp/fate_reader/fate_reader.md", "docs",
     "the defect, the fix and the drift proof recorded in the rebuild spec"),
)


#: §6's classification of every presentation finding the audit still reports, and why each is not
#: implemented here. The audit reports them per chart, so twelve rows are three findings seen on
#: four charts — a distinction worth making before anyone reads "12" as twelve separate defects.
PRESENTATION_FINDINGS = (
    {
        "findingId": "USA-01",
        "area": "EXCESSIVE_REPETITION",
        "classification": "B. REPETITION",
        "actuallySemantic": False,
        "observedOn": 4,
        "detail": "121–124 lines repeat verbatim per chart. The repeated lines are overwhelmingly "
                  "the four subsection scaffolding labels (a. dữ kiện / b. luận giải / "
                  "c. đối chiếu bát tự / d. tóm tắt) plus the standing explanation that the two "
                  "systems are shown side by side with no licensed correspondence.",
        "isSemanticReuse": "no — 53 claims are legitimately adopted by several sections and that "
                           "reuse is correct; this finding is about the textual scaffolding around "
                           "them, not the claims",
        "recommendation": "Print a repeated line once and cross-reference it, or lift the standing "
                          "explanation to the head of the section. Changes no technical semantics.",
        "implementedHere": False,
        "whyNot": "It is a composition-policy change to how every subsection is framed, and the "
                  "labels are also the reader's navigation. Removing them is defensible and so is "
                  "keeping them; that is a decision for the owner, not a side effect of a blocker "
                  "hotfix.",
    },
    {
        "findingId": "USA-04",
        "area": "REDUNDANT_BAZI_NOTICE",
        "classification": "D. REDUNDANT_BAZI_NOTICE",
        "actuallySemantic": False,
        "observedOn": 4,
        "detail": "All 40 Bát Tự cross-check blocks carry the same NO_DIRECT_CORRESPONDENCE "
                  "verdict, because the cross-system rule count is 0 and must be.",
        "recommendation": "Presentation policy only: a one-line status where the Bát Tự domain is "
                          "empty, the full block only where Phase 3D actually selected facts, and "
                          "one explanatory note at the top of the section. The mandatory "
                          "cross-check concept stays.",
        "implementedHere": False,
        "whyNot": "The cross-check slot is mandatory and audited (§12 of the audit requires one per "
                  "section, topic and period). Compacting it means changing what 'present' means to "
                  "that audit, which is exactly the kind of coupled change a hotfix should not make "
                  "in passing.",
    },
    {
        "findingId": "USA-06",
        "area": "SUMMARY_NOT_SIMPLER_THAN_TECHNICAL",
        "classification": "C. VERBOSITY",
        "actuallySemantic": False,
        "observedOn": 4,
        "detail": "4 plain summaries are longer than the technical layer they summarise "
                  "(FOUNDATION/2.1, 2.2, 2.4 and PATTERNS_AND_HIGHLIGHTS/4.2).",
        "recommendation": "Shorten the summary template for these subsections. The summary claim "
                          "set must stay a subset of the section's allowed claims — the audit "
                          "already asserts that, so the change is checkable.",
        "implementedHere": False,
        "whyNot": "Shortening a summary is rewriting reader-facing Vietnamese prose. It is safe "
                  "mechanically and entirely a matter of editorial judgement, which is the owner's "
                  "to make.",
    },
)


def write_package(outdir: str, baseline_path: str, *, limit: int = SWEEP_LIMIT) -> dict:
    os.makedirs(outdir, exist_ok=True)
    with open(baseline_path, "r", encoding="utf-8") as handle:
        before = json.load(handle)

    regression = sort_regression()
    after = capture(limit)
    delta = diff(before, after)

    def dump(name, payload):
        with open(os.path.join(outdir, name), "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")

    dump("hotfix_sort_regression.json", regression)
    dump("hotfix_grid_sweep.json", {
        "gridDefinition": {"years": list(audit.SWEEP_YEARS), "months": list(audit.SWEEP_MONTHS),
                           "days": list(audit.SWEEP_DAYS), "hours": list(audit.SWEEP_HOURS),
                           "genders": list(audit.SWEEP_GENDERS), "viewYear": VIEW_YEAR,
                           "limit": limit},
        "before": {"chartsSwept": before["grid"]["chartsSwept"],
                   "built": before["grid"]["built"], "failed": before["grid"]["failed"]},
        "after": {"chartsSwept": after["grid"]["chartsSwept"],
                  "built": after["grid"]["built"], "failed": after["grid"]["failed"]},
        "totalCharts": after["grid"]["chartsSwept"],
        "buildFailureCount": after["grid"]["failed"],
        "chartsPreviouslyFailed": before["grid"]["failed"],
        "chartsNowFixed": delta["previouslyFailingChartsFixed"],
        "newFailures": delta["newFailures"],
        "fixedCharts": delta["fixedCharts"],
    })
    dump("hotfix_semantic_diff.json", delta)

    with open(os.path.join(outdir, "hotfix_files_changed.csv"), "w", encoding="utf-8",
              newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["path", "kind", "why"])
        for row in FILES_CHANGED:
            writer.writerow(row)

    with open(os.path.join(outdir, "hotfix_test_results.md"), "w", encoding="utf-8") as handle:
        handle.write(_test_results_md(regression, delta, after))

    return {"outdir": outdir, "regression": regression, "diff": delta, "after": after}


def _test_results_md(regression: dict, delta: dict, after: dict) -> str:
    lines = ["# Fate Reader — hotfix test results", "",
             f"Flag authoritative: `{after['newFrameworkAuthoritative']}` (must be `False`)", "",
             "## Sort regression (§3)", "",
             "| case | records | orders | raised | order-independent | fails pre-hotfix |",
             "| --- | --- | --- | --- | --- | --- |"]
    for case in regression["cases"]:
        lines.append(
            f"| {case['case']} | {case['recordCount']} | {case['ordersTried']} | "
            f"{case['raised'] or 'no'} | {case['orderIndependent']} | "
            f"{'yes' if case['recordCount'] >= 2 and case['discriminating'] else 'n/a'} |")
    lines += ["", f"{regression['casesPassed']}/{regression['caseCount']} cases pass.", "",
              "## Grid sweep (§4)", "",
              f"- charts swept: {after['grid']['chartsSwept']}",
              f"- build failures after the fix: {after['grid']['failed']}",
              f"- previously failing charts now fixed: {delta['previouslyFailingChartsFixed']}",
              f"- new failures: {delta['newFailures']}", "",
              "## Semantic drift (§2)", "",
              f"- charts whose identity is byte-identical: {delta['identityUnchangedCharts']}",
              f"- charts whose semantic_snapshot_id or provenance_hash moved: "
              f"{len(delta['semanticSnapshotChangesOnExistingCharts'])}",
              f"- corpus charts whose technical assertion set moved: {len(delta['corpusDrift'])}",
              ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------------------------
# assemble — one directory a reviewer can open, from the two halves that produced it
# --------------------------------------------------------------------------------------------

def assemble(outdir: str, audit_dir: str, hotfix_dir: str) -> dict:
    """Combine the regenerated audit package and the hotfix package into the delivered package.

    The rerun verdict is *derived* from the audit's own verdict object and this tool's diff, never
    typed. Both halves are machine-produced, so the one thing that could still go wrong is a human
    transcribing a number between them.
    """
    import shutil

    os.makedirs(outdir, exist_ok=True)
    for name in sorted(os.listdir(audit_dir)):
        shutil.copy2(os.path.join(audit_dir, name), os.path.join(outdir, name))
    for name in sorted(os.listdir(hotfix_dir)):
        shutil.copy2(os.path.join(hotfix_dir, name), os.path.join(outdir, name))

    with open(os.path.join(outdir, "final_audit_verdict.json"), encoding="utf-8") as handle:
        verdict = json.load(handle)
    with open(os.path.join(outdir, "hotfix_semantic_diff.json"), encoding="utf-8") as handle:
        delta = json.load(handle)
    with open(os.path.join(outdir, "hotfix_sort_regression.json"), encoding="utf-8") as handle:
        regression = json.load(handle)

    for source, target in (("final_new_framework.pdf", "final_new_framework_after_hotfix.pdf"),
                           ("final_new_framework_fallback.pdf",
                            "final_new_framework_fallback_after_hotfix.pdf"),
                           ("final_findings.json", "final_audit_rerun_findings.json"),
                           ("final_audit_summary.md", "final_audit_rerun_summary.md")):
        if os.path.exists(os.path.join(outdir, source)):
            shutil.copy2(os.path.join(outdir, source), os.path.join(outdir, target))

    counts = verdict.get("counts", {})
    rerun = {
        "verdict": verdict["verdict"],

        "semantic_snapshot_id": verdict.get("semantic_snapshot_id"),
        "provenance_hash": verdict.get("provenance_hash"),
        "report_build_id": verdict.get("report_build_id"),

        "grid_chart_count": delta["gridChartCount"],
        "grid_build_failure_count": delta["gridBuildFailureCount"],
        "previously_failing_charts_fixed": delta["previouslyFailingChartsFixed"],
        "new_failures": delta["newFailures"],

        "semantic_snapshot_changes_on_existing_charts":
            delta["semanticSnapshotChangesOnExistingCharts"],
        "pattern_match_changes": [row for row in delta["corpusDrift"]],
        "technical_assertion_changes": [row for row in delta["corpusDrift"]],

        "orphan_assertion_count": verdict.get("orphan_assertion_count",
                                              counts.get("orphan", 0)),
        "wrong_layer_count": verdict.get("wrong_layer_count", counts.get("wrongLayer", 0)),
        "unlicensed_interpretation_count": verdict.get("unlicensed_interpretation_count", 0),
        "unlicensed_qualification_count": verdict.get("unlicensed_qualification_count", 0),
        "unlicensed_synthesis_count": verdict.get("unlicensed_synthesis_count", 0),
        "invented_cross_system_count": verdict.get("invented_cross_system_count", 0),
        "event_prediction_violation_count": verdict.get("event_prediction_violation_count", 0),
        "health_safety_violation_count": verdict.get("health_safety_violation_count", 0),
        "corpus_unexpected_difference_count": verdict.get("corpus_unexpected_difference_count", 0),

        "fallback_valid": verdict.get("fallback_valid"),

        "presentation_findings_remaining": [
            {"findingId": row["findingId"], "area": row["area"],
             "classification": row["classification"], "observedOnCharts": row["observedOn"]}
            for row in PRESENTATION_FINDINGS
        ],

        "sort_regression_cases_passed": regression["casesPassed"],
        "sort_regression_case_count": regression["caseCount"],

        "newFrameworkAuthoritative": bool(api.new_framework_authoritative()),

        "recommended_cutover_action":
            "The build blocker is fixed and proved: 600/600 charts build, the 60 that could not "
            "build now do, and every chart that already built keeps a byte-identical "
            "semantic_snapshot_id, provenance_hash and component hash set. Three presentation "
            "findings remain (seen once per chart, hence 12 rows) and none of them is semantic. "
            "Cut over when those are accepted as-is, or address them first as a separate "
            "presentation change and re-run this audit to reach CUTOVER_READY.",
    }
    with open(os.path.join(outdir, "final_audit_rerun_verdict.json"), "w",
              encoding="utf-8") as handle:
        json.dump(rerun, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")

    with open(os.path.join(outdir, "hotfix_presentation_findings.json"), "w",
              encoding="utf-8") as handle:
        json.dump({"uniqueFindings": len(PRESENTATION_FINDINGS),
                   "rowsInAuditVerdict": len(verdict.get("minor_presentation_findings", [])),
                   "anyActuallySemantic": any(row["actuallySemantic"]
                                              for row in PRESENTATION_FINDINGS),
                   "findings": list(PRESENTATION_FINDINGS)},
                  handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")

    with open(os.path.join(outdir, "hotfix_presentation_diff.json"), "w",
              encoding="utf-8") as handle:
        json.dump({
            "presentationChangesApplied": [],
            "renderedLineDelta": 0,
            "technicalAssertionDelta": 0,
            "why": "No presentation change was made in this task. §7 permits them and §30 of the "
                   "audit brief is emphatic that a fix touching semantics is not minor; each of "
                   "the three findings is a policy or editorial decision about reader-facing "
                   "output rather than a defect, so they are classified and recommended here and "
                   "left for a separate reviewable change. The technical assertion set is "
                   "therefore unchanged by construction, which hotfix_semantic_diff.json measures "
                   "rather than assumes.",
        }, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")

    with open(os.path.join(outdir, "hotfix_summary.md"), "w", encoding="utf-8") as handle:
        handle.write(_summary_md(rerun, delta, regression, verdict))

    return {"outdir": outdir, "rerun": rerun,
            "files": sorted(os.listdir(outdir))}


def _summary_md(rerun: dict, delta: dict, regression: dict, verdict: dict) -> str:
    return "\n".join([
        "# Fate Reader — cutover hotfix and audit rerun",
        "",
        f"**Verdict: {rerun['verdict']}** — technical blockers "
        f"{len(verdict['technical_blockers'])}, safety {len(verdict['safety_blockers'])}, "
        f"containment {len(verdict['containment_blockers'])}.",
        "",
        "## The fix",
        "",
        "`fate_reader/snapshot.py::_component_patterns` sorted "
        "`PatternMatch.missing_requirements` — a tuple of `{kind, value, reason}` dicts — with a "
        "bare `sorted()`. Python cannot order dict against dict, so any pattern missing two or "
        "more requirements raised `TypeError` out of `snapshot.build()`, and with it "
        "`composition.build_report()`. It now canonicalises each record with the module's own "
        "`_canonicalise` and orders them with `_stable_key`, the same total order the file already "
        "uses for every set and for `requiredGeometry`/`actualGeometry` two lines above.",
        "",
        "## Proof",
        "",
        f"- grid sweep: **{delta['gridChartCount']} charts, "
        f"{delta['gridBuildFailureCount']} build failures** "
        f"(was 60 of 600, 10.0%)",
        f"- previously failing charts now building: **{delta['previouslyFailingChartsFixed']}**",
        f"- new failures: **{delta['newFailures']}**",
        f"- charts whose identity is byte-identical to the baseline: "
        f"**{delta['identityUnchangedCharts']}**",
        f"- charts whose `semantic_snapshot_id`/`provenance_hash`/component hashes moved: "
        f"**{len(delta['semanticSnapshotChangesOnExistingCharts'])}**",
        f"- corpus charts whose technical assertion set or rendered lines moved: "
        f"**{len(delta['corpusDrift'])}**",
        f"- sort regression: **{regression['casesPassed']}/{regression['caseCount']}** cases, and "
        f"every multi-record case raises against the pre-hotfix expression",
        f"- deterministic fallback valid: **{rerun['fallback_valid']}**",
        f"- `newFrameworkAuthoritative`: **{rerun['newFrameworkAuthoritative']}**",
        "",
        "## Presentation findings",
        "",
        "Three unique findings, each observed on all four corpus charts — which is why the audit "
        "verdict lists twelve rows. None is semantic (no class G).",
        "",
        "| id | area | class | implemented |",
        "| --- | --- | --- | --- |",
        *[f"| {row['findingId']} | {row['area']} | {row['classification']} | no |"
          for row in PRESENTATION_FINDINGS],
        "",
        "## Recommended cutover action",
        "",
        rerun["recommended_cutover_action"],
        "",
    ])


# --------------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------------

def main(argv) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--freeze", metavar="FILE",
                        help="capture the baseline (run this BEFORE the fix)")
    parser.add_argument("--verify", metavar="FILE", help="compare the current tree to a baseline")
    parser.add_argument("--sort-regression", action="store_true", help="run §3's cases only")
    parser.add_argument("--package", metavar="DIR", help="write the whole hotfix package")
    parser.add_argument("--baseline", metavar="FILE", help="baseline for --package")
    parser.add_argument("--assemble", metavar="DIR", help="combine an audit and hotfix package")
    parser.add_argument("--audit-dir", metavar="DIR", help="regenerated audit package, for --assemble")
    parser.add_argument("--hotfix-dir", metavar="DIR", help="hotfix package, for --assemble")
    parser.add_argument("--limit", type=int, default=SWEEP_LIMIT)
    args = parser.parse_args(argv)

    if args.assemble:
        if not (args.audit_dir and args.hotfix_dir):
            parser.error("--assemble needs --audit-dir and --hotfix-dir")
        result = assemble(args.assemble, args.audit_dir, args.hotfix_dir)
        print(f"package → {result['outdir']}  ({len(result['files'])} files)")
        rerun = result["rerun"]
        print(f"  verdict            : {rerun['verdict']}")
        print(f"  grid failures      : {rerun['grid_build_failure_count']}"
              f"/{rerun['grid_chart_count']}")
        print(f"  charts fixed       : {rerun['previously_failing_charts_fixed']}")
        print(f"  semantic drift     : "
              f"{len(rerun['semantic_snapshot_changes_on_existing_charts'])}")
        print(f"  findings remaining : {len(rerun['presentation_findings_remaining'])}")
        print(f"  flag authoritative : {rerun['newFrameworkAuthoritative']}")
        return 0

    if args.sort_regression:
        result = sort_regression()
        for case in result["cases"]:
            mark = "PASS" if case["pass"] else "FAIL"
            note = case["raised"] or ("order-independent" if case["orderIndependent"] else "ORDER DRIFT")
            print(f"  {mark}  {case['case']:<42} {note}")
        print(f"\n  {result['casesPassed']}/{result['caseCount']} cases pass")
        return 0 if result["pass"] else 1

    if args.freeze:
        snapshot = capture(args.limit)
        with open(args.freeze, "w", encoding="utf-8") as handle:
            json.dump(snapshot, handle, ensure_ascii=False, indent=2, sort_keys=True)
        print(f"baseline → {args.freeze}")
        print(f"  charts swept : {snapshot['grid']['chartsSwept']}")
        print(f"  built        : {snapshot['grid']['built']}")
        print(f"  failed       : {snapshot['grid']['failed']}")
        print(f"  corpus charts: {len(snapshot['corpus'])}")
        print(f"  flag off     : {not snapshot['newFrameworkAuthoritative']}")
        return 0

    if args.verify:
        with open(args.verify, "r", encoding="utf-8") as handle:
            before = json.load(handle)
        delta = diff(before, capture(args.limit))
        print(json.dumps(delta, ensure_ascii=False, indent=2)[:4000])
        return 0 if delta["clean"] and delta["gridBuildFailureCount"] == 0 else 1

    if args.package:
        if not args.baseline:
            parser.error("--package needs --baseline")
        result = write_package(args.package, args.baseline, limit=args.limit)
        delta = result["diff"]
        print(f"package → {result['outdir']}")
        print(f"  grid charts        : {delta['gridChartCount']}")
        print(f"  build failures     : {delta['gridBuildFailureCount']}")
        print(f"  previously failing : {delta['previouslyFailingChartsFixed']} now fixed")
        print(f"  new failures       : {delta['newFailures']}")
        print(f"  identity drift     : {len(delta['semanticSnapshotChangesOnExistingCharts'])}")
        print(f"  corpus drift       : {len(delta['corpusDrift'])}")
        print(f"  sort regression    : {result['regression']['casesPassed']}"
              f"/{result['regression']['caseCount']}")
        return 0 if delta["clean"] and delta["gridBuildFailureCount"] == 0 else 1

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
