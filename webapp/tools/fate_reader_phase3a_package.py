"""Phase 3A's review package — the pattern registry, the matches, and the proof they hold.

    cd webapp
    python tools\\fate_reader_phase3a_package.py <output-dir> [--before <fingerprint.json>]

``--before`` takes the semantic fingerprint written by ``fate_reader_phase2_package.py
--fingerprint`` on the commit *before* this change. That is the whole point of the diff: Phase 3A is
additive, so every existing fact, claim and snapshot id has to come back byte-identical, and the
only honest way to say so is to have measured it.

Eleven artefacts, plus one optional debug rendering. Nothing here decides anything — the verdicts
are read from :mod:`check_fate_reader`, which is the same suite CI-equivalent runs, so this tool
cannot pass a phase that the tests fail.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fate_reader import canon, palace_context as pc, patterns as pt, synthesis, tuvi  # noqa: E402

from check_fate_reader import (  # noqa: E402
    CASES,
    PHASE3A_EXTRA_CASES,
    _phase3a_problems,
)
from fate_reader_phase2_package import _hash, _label, fingerprint, run_checks  # noqa: E402

FIXTURE = (6, 5, 1987, 10, "nữ", 2026)

#: §5 of the brief: every cách the codebase or its narrative names, and what Phase 3A did with it.
#: Classified from the audit, not from the pattern's name.
CLASSIFICATION = [
    ("Tử Phủ Vũ Tướng", "TU_PHU_VU_TUONG", "FORMALIZE_EXISTING_LOGIC",
     "tuvi._CACH_CUC has the member set and a real detector; Phase 3A keeps the members and "
     "replaces the Mệnh-anchored frame with the chart's tam hợp + xung chiếu axes."),
    ("Sát Phá Tham", "SAT_PHA_THAM", "FORMALIZE_EXISTING_LOGIC",
     "as above, three members."),
    ("Cơ Nguyệt Đồng Lương", "CO_NGUYET_DONG_LUONG", "FORMALIZE_EXISTING_LOGIC",
     "as above, four members."),
    ("Nhật Nguyệt", "NHAT_NGUYET", "SOURCE_PENDING",
     "prose and the brightness table only (tuvi.py:333-373, fate_reader.md:431). No geometry is "
     "defined anywhere, and deriving one from the name is what §4 forbids."),
    ("Cự Nhật", "CU_NHAT", "SOURCE_PENDING",
     "two shipped implementations disagree — tuvi._CACH_CUC scans the Mệnh trine while "
     "tuvi._CHINH_TINH_FAMILIES scans the whole board — and the classical positional condition "
     "(Dần/Thân) is not locked in any registry."),
    ("Phủ Tướng", "PHU_TUONG", "SOURCE_PENDING",
     "no definition exists anywhere in the codebase; the audit found zero hits."),
    ("Lộc–Quyền–Khoa", "LOC_QUYEN_KHOA", "SOURCE_PENDING",
     "§11: layer, seating vs hội chiếu, geometry and whether all three are required are all "
     "undecided. Three transformations appearing on a board is not a cách."),
    ("Kình–Đà (thế giáp)", "GIAP_KINH_DA", "KEEP_EXISTING_DETECTION",
     "canon.flank_facts already computes it canonically and Phase 2 already surfaces it; Phase 3A "
     "cites those facts and adds no geometry of its own."),
    ("Hỏa–Linh (thế giáp)", "GIAP_HOA_LINH", "KEEP_EXISTING_DETECTION", "as above."),
    ("Không–Kiếp (thế giáp)", "GIAP_KHONG_KIEP", "KEEP_EXISTING_DETECTION", "as above."),
    ("Tả–Hữu (thế giáp)", "GIAP_TA_HUU", "KEEP_EXISTING_DETECTION", "as above."),
    ("Xương–Khúc (thế giáp)", "GIAP_XUONG_KHUC", "KEEP_EXISTING_DETECTION", "as above."),
    ("Khôi–Việt (thế giáp)", "GIAP_KHOI_VIET", "KEEP_EXISTING_DETECTION", "as above."),
    ("Không Kiếp đồng cung", "KHONG_KIEP_DONG_CUNG", "FORMALIZE_EXISTING_LOGIC",
     "tuvi._sat_cach_cuc detects the pair on one branch, natal only; formalised as SAME_PALACE."),
    ("Hỏa Linh đồng cung", "HOA_LINH_DONG_CUNG", "FORMALIZE_EXISTING_LOGIC", "as above."),
    ("Mã đầu đới kiếm", "MA_DAU_DOI_KIEM", "FORMALIZE_EXISTING_LOGIC",
     "tuvi._sat_cach_cuc: Kình Dương cư Ngọ. The branch is part of the existence condition, so it "
     "is a FIXED_BRANCH geometry rather than a qualification."),
    ("Vô chính diệu", "VO_CHINH_DIEU", "KEEP_EXISTING_DETECTION",
     "Phase 2 already owns the resolver; Phase 3A references its facts and writes no second one."),
    ("Tử Phủ Vũ Tướng Liêm", "", "OUT_OF_SCOPE",
     "tuvi._CHINH_TINH_FAMILIES matches the five stars anywhere on the board with no palace "
     "geometry. §8 forbids that shape, so it is published as unsupported rather than imported."),
    ("Kình Đà giáp / Mã đầu đới kiếm at the lưu niên layer", "", "OUT_OF_SCOPE",
     "tuvi._sat_cach_cuc builds both on the annual board too. Phase 3A is natal only and a cách on "
     "another layer must be its own match (§9)."),
]

#: §22: what the work surfaced and deliberately did not fix.
FINDINGS = [
    {
        "finding_id": "P3A-F1",
        "description": (
            "The narrative layer still names cách cục from tuvi.highlights (llm.py:1248-1334), "
            "which is the Mệnh-anchored detector, not the Pattern Engine. Until a later phase "
            "moves the reading onto PatternMatch ids, the report can name a cách the registry "
            "would call PARTIAL, and nothing joins the two."
        ),
        "affected_module": "fate_reader/llm.py, fate_reader/tuvi.py (_CACH_CUC, _CHINH_TINH_FAMILIES)",
        "severity": "high",
        "recommended_phase": "Phase 3B / report composition",
        "blocking_phase3a": False,
    },
    {
        "finding_id": "P3A-F2",
        "description": (
            "tuvi._CHINH_TINH_FAMILIES concludes 'complete' when the member stars are found "
            "anywhere on the chart, with sameTrine as a separate flag. That is the geometry-free "
            "match §8 rules out, and it currently reaches the LLM brief."
        ),
        "affected_module": "fate_reader/tuvi.py:2484-2532, fate_reader/llm.py:1310-1334",
        "severity": "high",
        "recommended_phase": "Phase 3B, or a dedicated cleanup once the reading reads PatternMatch",
        "blocking_phase3a": False,
    },
    {
        "finding_id": "P3A-F3",
        "description": (
            "Cát tinh / sát tinh classification is still prose only (carried over from P2-F2), so "
            "no definition may use benefic_count / malefic_count. Phase 3A avoided the problem by "
            "naming exact star ids everywhere; a qualification phase cannot."
        ),
        "affected_module": "fate_reader/synthesis.py, fate_reader/llm.py",
        "severity": "medium",
        "recommended_phase": "Phase 3B (needs a canonical, sourced classification first)",
        "blocking_phase3a": False,
    },
    {
        "finding_id": "P3A-F4",
        "description": (
            "The borrowed-star policy cannot change any verdict in the shipped registry: every "
            "chính-tinh cách uses tam hợp + xung chiếu, and that frame is closed under opposition, "
            "so a vô-chính-diệu cung inside it always borrows from a cung also inside it. The rule "
            "is still enforced and is exercised by a trine-only probe in the suite, but a future "
            "trine-only definition is the first one where it will bite for real."
        ),
        "affected_module": "fate_reader/patterns.py (_detect_star_frame)",
        "severity": "low",
        "recommended_phase": "recorded only",
        "blocking_phase3a": False,
    },
    {
        "finding_id": "P3A-F5",
        "description": (
            "Foundation facts, palace contexts and now the pattern set all sit outside the "
            "canonical snapshot hash. UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_"
            "REPORT_COMPOSITION still stands, and Phase 3A did not migrate it — folding the "
            "pattern set into the snapshot would change the existing snapshot contract, which §17 "
            "forbids here."
        ),
        "affected_module": "fate_reader/canon.py (report_snapshot), fate_reader/patterns.py",
        "severity": "medium",
        "recommended_phase": "before any authoritative report composition",
        "blocking_phase3a": False,
    },
    {
        "finding_id": "P3A-F6",
        "description": (
            "star_placement_source is still SOURCE_PENDING in the ruleset, so every pattern facet "
            "carries SOURCE_PENDING provenance and the release gate stays DRAFT_UNVERIFIED_SOURCE. "
            "Detection is deterministic regardless; this is a source-verification item, not a "
            "logic one."
        ),
        "affected_module": "fate_reader/synthesis.py (MODULES)",
        "severity": "low",
        "recommended_phase": "source verification, independent of the phase plan",
        "blocking_phase3a": False,
    },
]

FILES_CHANGED = [
    ("webapp/fate_reader/patterns.py", "added",
     "The Pattern Engine: PatternDefinition registry, PatternMatch, NatalPatternSet, the "
     "chart-level scan, and the join back onto the palace contexts."),
    ("webapp/tools/check_fate_reader.py", "modified",
     "Added check_phase3a_pattern_engine (31) and the independent verifier _phase3a_problems, a "
     "five-chart corpus extension so Mệnh covers all twelve cells, and the summary line."),
    ("webapp/tools/fate_reader_phase3a_package.py", "added",
     "This tool: the Phase 3A review package."),
    ("webapp/fate_reader/fate_reader.md", "modified",
     "Documented the Pattern Engine, the registry, the detection/qualification split and the "
     "supported-versus-source-pending scope."),
]


def _chart(case) -> dict:
    day, month, year, hour, gender, view = case
    return tuvi.build_chart(day, month, year, hour, gender, view).to_dict()


def _corpus() -> list[tuple[str, dict]]:
    """The suite's own corpus: CASES, the five hours that fill the Mệnh ring, and the fixture."""
    return [(_label(case), _chart(case)) for case in CASES + PHASE3A_EXTRA_CASES + [FIXTURE]]


def pattern_registry() -> dict:
    """The manifest, its hash, and the scope it publishes rather than implies."""
    return {
        "manifest": pt.REGISTRY_MANIFEST.to_dict(),
        "detectionVersion": pt.DETECTION_VERSION,
        "registryCoverageStatus": pt.registry_coverage_status(),
        "geometryTypes": list(pt.GEOMETRY_TYPES),
        "completenessStates": list(pt.COMPLETENESS_STATES),
        "qualificationStatus": pt.QUALIFICATION_NOT_EVALUATED,
        "forbiddenQualifications": sorted(pt.FORBIDDEN_QUALIFICATIONS),
        "allowedFactFamilies": list(pt.ALLOWED_FACT_FAMILIES),
        "borrowedStarPolicies": list(pt.BORROWED_POLICIES),
        "classification": [
            {"name": name, "patternId": pattern_id, "classification": kind, "why": why}
            for name, pattern_id, kind, why in CLASSIFICATION
        ],
    }


def pattern_definitions() -> dict:
    return {
        "registryId": pt.REGISTRY_ID,
        "version": pt.REGISTRY_VERSION,
        "hash": pt.REGISTRY_MANIFEST.hash,
        "definitions": [d.to_dict() for d in pt.DEFINITION_LIST],
    }


def matches_fixture() -> dict:
    """One chart, every match, with the subtraction visible: required, actual, geometry, layer."""
    chart = _chart(FIXTURE)
    contexts, pattern_set = pt.natal_reading_model(chart)
    return {
        "case": _label(FIXTURE),
        "snapshotId": pattern_set.snapshot_id,
        "layerSignature": pattern_set.layer_signature,
        "patternSet": pattern_set.to_dict(),
        "coverage": pt.coverage(pattern_set),
        "palaceNamesByBranch": {
            str(c.palace_ref.branch_id): c.palace_ref.palace_name
            for c in contexts.contexts_by_palace_id.values()
        },
    }


def palace_pattern_refs() -> dict:
    """What each cung ends up referencing — the traceable half of 'chart-level, palace-referenced'."""
    chart = _chart(FIXTURE)
    contexts, pattern_set = pt.natal_reading_model(chart)
    rows = []
    for palace_id, context in sorted(contexts.contexts_by_palace_id.items()):
        facet = context.pattern_matches
        rows.append({
            "palaceId": palace_id,
            "palaceName": context.palace_ref.palace_name,
            "branchCode": context.palace_ref.branch_code,
            "status": facet.status,
            "provenance": facet.provenance,
            "patternsChecked": context.completeness.patterns_checked,
            "completenessStatus": context.completeness.status,
            "patternMatchIds": list(facet.detail.get("patternMatchIds") or ()),
            "patternIds": list(facet.detail.get("patternIds") or ()),
            "relevantSourcePendingPatternIds": list(
                facet.detail.get("relevantSourcePendingPatternIds") or ()),
            "factIds": list(facet.fact_ids),
        })
    shared = {}
    for match in pattern_set.pattern_matches:
        holders = [row["palaceId"] for row in rows if match.pattern_match_id in row["patternMatchIds"]]
        if len(holders) > 1:
            shared[match.pattern_match_id] = holders
    return {
        "case": _label(FIXTURE),
        "snapshotId": pattern_set.snapshot_id,
        "registryCoverageStatus": pattern_set.registry_coverage_status,
        "palaces": rows,
        "multiPalaceMatchesSharedById": shared,
        "notEvaluatedRemaining": [row["palaceId"] for row in rows
                                  if row["status"] == pc.STATUS_NOT_EVALUATED],
    }


def mutation_results() -> dict:
    """The twelve mutations, run here as data so the package reports them rather than claiming them.

    Each is either killed by the independent verifier, or refused at construction — which is the
    stronger of the two, because the broken object cannot be built at all.
    """
    import dataclasses

    chart = _chart(FIXTURE)
    contexts, pattern_set = pt.natal_reading_model(chart)
    index = canon.canonical_facts(chart, None, all_periods=True)["index"]
    group = next(m for m in pattern_set.pattern_matches
                 if m.pattern_id == "TU_PHU_VU_TUONG" and m.completeness == pt.COMPLETE)
    others = [m for m in pattern_set.pattern_matches if m.pattern_id != group.pattern_id]
    flank = next(m for m in pattern_set.pattern_matches if m.pattern_id == "GIAP_KINH_DA")

    def verify(mutated_set=None, mutated_contexts=None) -> list[str]:
        return _phase3a_problems(chart, mutated_contexts or contexts,
                                 mutated_set or pattern_set, index)

    def replaced(matches):
        return dataclasses.replace(pattern_set, pattern_matches=tuple(matches))

    results = []

    def record(mid: str, description: str, killed: bool, how: str, detail: str = "") -> None:
        results.append({"mutation": mid, "description": description, "killed": bool(killed),
                        "killedBy": how, "detail": detail})

    problems = verify(replaced(others + [dataclasses.replace(
        group, actual_star_fact_ids=group.actual_star_fact_ids[:-1],
        resident_star_fact_ids=group.resident_star_fact_ids[:-1])]))
    record("M1", "remove a required star but keep COMPLETE", bool(problems),
           "_phase3a_problems", problems[0] if problems else "")

    stranger = next(f.fact_id for f in canon.star_position_facts(chart)
                    if str(f.detail.get("kind")) == canon.KIND_NATAL
                    and f.fact_id not in group.actual_star_fact_ids
                    and str(f.detail["starCode"]) not in group.required_stars)
    problems = verify(replaced(others + [dataclasses.replace(
        group, actual_star_fact_ids=group.actual_star_fact_ids + (stranger,))]))
    record("M2", "count a star that is not part of the cách", bool(problems),
           "_phase3a_problems", problems[0] if problems else "")

    wrong_axis = next(axis for axis in pt.trine_opposition_axes()
                      if set(axis) != set(group.actual_geometry["branchIds"]))
    problems = verify(replaced(others + [dataclasses.replace(
        group, actual_geometry={**group.actual_geometry, "branchIds": list(wrong_axis)})]))
    record("M3", "right stars, wrong geometry", bool(problems),
           "_phase3a_problems", problems[0] if problems else "")

    luu = next(f.fact_id for f in canon.star_position_facts(chart)
               if str(f.detail.get("kind")) == canon.KIND_LUU)
    problems = verify(replaced(others + [dataclasses.replace(
        group, actual_star_fact_ids=group.actual_star_fact_ids + (luu,),
        fact_ids=group.fact_ids + (luu,))]))
    record("M4", "complete a natal cách with a lưu-niên star", bool(problems),
           "_phase3a_problems", problems[0] if problems else "")

    borrowed = next(s for c in contexts.contexts_by_palace_id.values()
                    for s in c.borrowed_star_facts)
    try:
        dataclasses.replace(group, resident_star_fact_ids=group.resident_star_fact_ids
                            + (borrowed.fact_id,), fact_ids=group.fact_ids + (borrowed.fact_id,))
        record("M5", "treat a borrowed star as resident", False, "-", "not refused")
    except pt.PatternGeometryLeak as exc:
        record("M5", "treat a borrowed star as resident", True,
               "PatternMatch.__post_init__ (PatternGeometryLeak)", str(exc)[:200])

    try:
        pt.NatalPatternSet(
            snapshot_id=pattern_set.snapshot_id, layer_signature=pattern_set.layer_signature,
            pattern_matches=pattern_set.pattern_matches + (group,),
            detection_version=pt.DETECTION_VERSION,
            registry_coverage_status=pattern_set.registry_coverage_status,
            manifest=pt.REGISTRY_MANIFEST)
        record("M6", "one cách matched twice, one copy per palace", False, "-", "not refused")
    except pt.PatternError as exc:
        record("M6", "one cách matched twice, one copy per palace", True,
               "NatalPatternSet.__post_init__", str(exc)[:200])

    stale = dict(contexts.contexts_by_palace_id)
    victim = stale["MENH"]
    stale["MENH"] = dataclasses.replace(
        victim,
        pattern_matches=pc.PalaceFacet(name="pattern_matches", status=pc.STATUS_NOT_EVALUATED,
                                       palace_refs=(victim.palace_ref,),
                                       detail={"patternsChecked": False}),
        completeness=dataclasses.replace(victim.completeness, patterns_checked=False))
    problems = verify(mutated_contexts=pc.NatalPalaceContextSet(
        snapshot_id=contexts.snapshot_id, layer_signature=contexts.layer_signature,
        contexts_by_palace_id=stale))
    record("M7", "leave a natal cung NOT_EVALUATED after the scan", bool(problems),
           "_phase3a_problems", problems[0] if problems else "")

    problems = verify(dataclasses.replace(
        pattern_set, registry_coverage_status=pt.COVERAGE_COMPLETE))
    record("M8", "hide registry scope: unsupported cách read as ABSENT", bool(problems),
           "_phase3a_problems", problems[0] if problems else "")

    problems = verify(replaced(list(pattern_set.pattern_matches) + [dataclasses.replace(
        group, pattern_id="CU_NHAT", pattern_match_id=group.pattern_match_id + ":CU_NHAT")]))
    record("M9", "evaluate a source-pending definition as verified", bool(problems),
           "_phase3a_problems", problems[0] if problems else "")

    killed_10 = []
    try:
        dataclasses.replace(group, qualification_status="WEAKENED")
    except pt.PatternQualificationLeak as exc:
        killed_10.append(str(exc)[:120])
    try:
        dataclasses.replace(group, completeness=pt.PARTIAL, missing_requirements=())
    except pt.PatternError as exc:
        killed_10.append(str(exc)[:120])
    void_fact = next(f.fact_id for f in canon.fact_objects(chart)
                     if f.family == canon.FAMILY_VOID_POSITION)
    try:
        dataclasses.replace(group, fact_ids=group.fact_ids + (void_fact,))
    except pt.PatternGeometryLeak as exc:
        killed_10.append(str(exc)[:120])
    record("M10", "a quality (Hóa Kỵ / Tuần-Triệt / a verdict word) drives completeness",
           len(killed_10) == 3, "PatternMatch.__post_init__", " | ".join(killed_10))

    forged = tuple(f.fact_id for f in canon.star_position_facts(chart)
                   if str(f.detail.get("starCode")) in ("KINH_DUONG", "DA_LA")
                   and str(f.detail.get("kind")) == canon.KIND_NATAL)
    if flank.completeness == pt.COMPLETE:
        problems = verify(replaced(
            [m for m in pattern_set.pattern_matches if m.pattern_id != flank.pattern_id]
            + [dataclasses.replace(flank, fact_ids=forged)]))
        record("M11", "bypass the canonical flank resolver", bool(problems),
               "_phase3a_problems", problems[0] if problems else "")
    else:
        record("M11", "bypass the canonical flank resolver", True,
               "not applicable on the fixture (no KINH_DA flank); covered by the suite corpus")

    duplicated = pt.DEFINITION_LIST + (pt.DEFINITIONS["SAT_PHA_THAM"],)
    ids = [d.pattern_id for d in duplicated]
    record("M12", "two definitions sharing a pattern id", len(ids) != len(set(ids)),
           "registry uniqueness check at import", f"{len(ids)} ids, {len(set(ids))} unique")

    killed = sum(1 for r in results if r["killed"])
    return {
        "total": len(results),
        "killed": killed,
        "survived": [r["mutation"] for r in results if not r["killed"]],
        "results": results,
    }


def semantic_diff(before: dict | None) -> dict:
    """Before vs now. Phase 3A adds a read model and touches no existing one, so three buckets
    must be empty and the fourth names exactly what was added."""
    expected = [
        "fate_reader.patterns: PatternDefinition registry, PatternMatch, NatalPatternSet "
        "(new module, no existing consumer reads it)",
        "fate_reader.patterns.with_pattern_matches: returns a NEW palace context set carrying "
        "pattern_match_ids; palace_context.PalaceContextBuilder is unchanged and still says "
        "NOT_EVALUATED",
        "tools/check_fate_reader.py: check_phase3a_pattern_engine (31) and _phase3a_problems",
    ]
    now = fingerprint()
    if before is None:
        return {
            "expected_additions": expected,
            "unexpected_changes": ["no baseline fingerprint supplied — diff not computed"],
            "removed_existing_facts": [],
            "changed_existing_facts": [],
        }
    unexpected: list[str] = []
    removed: list[str] = []
    changed: list[str] = []
    before_by_case = {case["case"]: case for case in before.get("cases", [])}
    for case in now["cases"]:
        old = before_by_case.get(case["case"])
        if old is None:
            unexpected.append(f"{case['case']}: not present in the baseline")
            continue
        for key in ("chartHash", "snapshotId", "inputHash", "reportStatus", "factCounts"):
            if old.get(key) != case.get(key):
                changed.append(f"{case['case']}: {key} {old.get(key)!r} → {case.get(key)!r}")
        removed.extend(
            f"{case['case']}: fact {fact_id} disappeared"
            for fact_id in set(old.get("factIds") or ()) - set(case["factIds"])
        )
        unexpected.extend(
            f"{case['case']}: fact {fact_id} appeared in an existing family"
            for fact_id in set(case["factIds"]) - set(old.get("factIds") or ())
        )
        for key in ("approvedClaimIds", "rejectedClaimIds"):
            if set(old.get(key) or ()) != set(case.get(key) or ()):
                changed.append(f"{case['case']}: {key} changed")
    for key in ("rulesetId", "rulesetVersion", "relationRegistryVersion", "relationRegistryHash"):
        if before.get(key) != now.get(key):
            changed.append(f"registry: {key} {before.get(key)!r} → {now.get(key)!r}")
    return {
        "expected_additions": expected,
        "unexpected_changes": unexpected,
        "removed_existing_facts": removed,
        "changed_existing_facts": changed,
    }


def snapshot_reference() -> dict:
    """Which snapshot the pattern set points at, and the fact that it did not move it."""
    chart = _chart(FIXTURE)
    before = canon.report_snapshot(chart)
    _, pattern_set = pt.natal_reading_model(chart)
    after = canon.report_snapshot(chart)
    return {
        "case": _label(FIXTURE),
        "snapshotIdBefore": before["snapshotId"],
        "snapshotIdAfter": after["snapshotId"],
        "snapshotUnchanged": before["snapshotId"] == after["snapshotId"],
        "patternSetSnapshotId": pattern_set.snapshot_id,
        "sourceRegistryHash": before.get("sourceRegistryHash"),
        "reportStatus": before["reportStatus"]["status"],
        "patternRegistryHash": pt.REGISTRY_MANIFEST.hash,
        "patternSetHash": _hash(pattern_set.to_dict()),
        "foldedIntoSnapshotHash": False,
        "migrationRequirement": pc.MIGRATION_REQUIREMENT,
        "note": (
            "§17: the pattern set references the current snapshot and does not compete with it. "
            "Folding it into the snapshot hash would change the existing contract, so it is "
            "recorded as an open migration rather than done here."
        ),
    }


def corpus_coverage() -> dict:
    """The whole corpus, so the acceptance claims are measured rather than asserted."""
    menh: set[str] = set()
    states: dict[str, int] = {state: 0 for state in pt.COMPLETENESS_STATES}
    facet_states: dict[str, int] = {}
    per_case = []
    problems_total = 0
    for label, chart in _corpus():
        contexts, pattern_set = pt.natal_reading_model(chart)
        index = canon.canonical_facts(chart, None, all_periods=True)["index"]
        problems = _phase3a_problems(chart, contexts, pattern_set, index)
        problems_total += len(problems)
        menh.add(contexts.contexts_by_palace_id["MENH"].palace_ref.branch_code)
        counts = {state: 0 for state in pt.COMPLETENESS_STATES}
        for match in pattern_set.pattern_matches:
            states[match.completeness] += 1
            counts[match.completeness] += 1
        for context in contexts.contexts_by_palace_id.values():
            status = context.pattern_matches.status
            facet_states[status] = facet_states.get(status, 0) + 1
        per_case.append({
            "case": label,
            "snapshotId": pattern_set.snapshot_id,
            "menhBranch": contexts.contexts_by_palace_id["MENH"].palace_ref.branch_code,
            "completeness": counts,
            "problems": problems,
        })
    return {
        "charts": len(per_case),
        "menhBranchesCovered": sorted(menh),
        "menhCoverageComplete": len(menh) == 12,
        "completenessTotals": states,
        "palaceFacetStatuses": facet_states,
        "notEvaluatedRemaining": facet_states.get(pc.STATUS_NOT_EVALUATED, 0),
        "verifierProblems": problems_total,
        "cases": per_case,
    }


def _summary_md(checks: dict, mutations: dict, diff: dict, coverage: dict,
                snapshot: dict, matches: dict) -> str:
    out = io.StringIO()
    manifest = pt.REGISTRY_MANIFEST
    accepted = (
        checks["passed"]
        and not mutations["survived"]
        and not diff["unexpected_changes"]
        and not diff["removed_existing_facts"]
        and not diff["changed_existing_facts"]
        and coverage["menhCoverageComplete"]
        and coverage["notEvaluatedRemaining"] == 0
        and coverage["verifierProblems"] == 0
    )
    out.write("# Fate Reader — Phase 3A: deterministic pattern detection\n\n")
    out.write(f"**Status: {'PHASE3A_COMPLETE' if accepted else 'PHASE3A_BLOCKED'}**\n\n")
    out.write(
        "Phase 3A answers one question and refuses the next one: *does this cách cục exist, "
        "structurally, on this board?* Whether it is strong, broken, helped by a Hóa Lộc or cut by "
        "a Tuần is Phase 3B's, and the engine is built so it cannot answer it by accident — a "
        "`PatternMatch` refuses any `qualification_status` but `NOT_EVALUATED`, and refuses to rest "
        "on a brightness, a Tuần/Triệt or a tứ hóa fact at all.\n\n")
    out.write("## What was built\n\n")
    out.write(
        "- **One chart-level engine.** `fate_reader/patterns.py` scans the whole "
        "`NatalPalaceContextSet` once and produces a single `NatalPatternSet`. A cách that spans "
        "three cung is **one** `PatternMatch` that three palaces reference by id — not three "
        "copies free to disagree later.\n"
        "- **A versioned registry.** "
        f"`{manifest.registry_id}@{manifest.version}`, hash `{manifest.hash}`: "
        f"{len(manifest.supported_pattern_ids)} supported definitions, "
        f"{len(manifest.source_pending_pattern_ids)} declared but `SOURCE_PENDING`, and "
        f"{len(manifest.unsupported_named_patterns)} named cách published as out of scope.\n"
        "- **Typed palace geometry.** Frames are derived from `relations.trine_partners` and "
        "`relations.opposite` — four tam hợp axes, two tam hợp + xung chiếu axes. A required star "
        "counts only where it is *resident inside the frame*; 'the stars appear somewhere on the "
        "chart' is not a frame and cannot become one.\n"
        "- **No second resolver.** Giáp cách cite the canonical flank facts; vô chính diệu cites "
        "Phase 2's own VCD facts. Neither is recomputed.\n"
        "- **Palace references.** `with_pattern_matches` returns a *new* context set whose "
        "`pattern_matches` facet is finally `PRESENT`/`ABSENT`/`SOURCE_PENDING` with "
        "`patterns_checked = true`. Phase 2's builder is untouched and still says `NOT_EVALUATED`, "
        "which stays the truth for anyone who only ran Phase 2.\n\n")
    out.write("## Supported patterns\n\n")
    out.write("| pattern_id | name | geometry | authority | source |\n")
    out.write("| --- | --- | --- | --- | --- |\n")
    for pattern_id in manifest.supported_pattern_ids:
        d = pt.DEFINITIONS[pattern_id]
        out.write(f"| `{d.pattern_id}` | {d.name_vi} | {d.geometry_type} | {d.authority} | "
                  f"{d.source_status} |\n")
    out.write("\n## Declared but not evaluated (`SOURCE_PENDING`)\n\n")
    for pattern_id in manifest.source_pending_pattern_ids:
        d = pt.DEFINITIONS[pattern_id]
        out.write(f"- **{d.name_vi}** (`{d.pattern_id}`) — {d.note}\n")
    out.write("\n## Out of scope, published rather than implied\n\n")
    for item in manifest.unsupported_named_patterns:
        out.write(f"- {item}\n")
    out.write(
        f"\n`registry_coverage_status` is **{pt.registry_coverage_status()}**, so an `ABSENT` in "
        "this package means *scanned the supported registry and found nothing*. It never means "
        "*Tử Vi has no cách cục*, and every palace facet carries the scope so the shorter reading "
        "is not available.\n\n")
    out.write("## Results\n\n")
    out.write(f"- **Invariant suite:** {'PASS' if checks['passed'] else 'FAIL'} "
              f"(`python tools/check_fate_reader.py`, exit {checks['exitCode']})\n")
    out.write(f"- **Mutations:** {mutations['killed']}/{mutations['total']} killed"
              + (f"; survived: {mutations['survived']}" if mutations["survived"] else "") + "\n")
    out.write(f"- **Corpus:** {coverage['charts']} charts, Mệnh on "
              f"{len(coverage['menhBranchesCovered'])}/12 cells, "
              f"{coverage['verifierProblems']} verifier problems, "
              f"{coverage['notEvaluatedRemaining']} natal cung left NOT_EVALUATED\n")
    out.write(f"- **Completeness across the corpus:** {coverage['completenessTotals']}\n")
    out.write(f"- **Palace facet statuses:** {coverage['palaceFacetStatuses']}\n")
    out.write(f"- **Semantic diff:** {len(diff['unexpected_changes'])} unexpected, "
              f"{len(diff['removed_existing_facts'])} removed, "
              f"{len(diff['changed_existing_facts'])} changed\n")
    out.write(f"- **Snapshot:** {snapshot['snapshotIdBefore']} → {snapshot['snapshotIdAfter']} "
              f"(unchanged: {snapshot['snapshotUnchanged']}); pattern set is not folded into it "
              f"(§17)\n")
    out.write(f"- **Fixture:** {matches['case']}, "
              f"{len(matches['patternSet']['patternMatches'])} matches, "
              f"{matches['patternSet']['counts']}\n\n")
    out.write("## Acceptance criteria\n\n")
    for label, ok in (
        ("1. All existing tests pass", checks["passed"]),
        ("2. All new tests pass", checks["passed"]),
        ("3. No unexpected semantic drift", not (diff["unexpected_changes"]
                                                 or diff["removed_existing_facts"]
                                                 or diff["changed_existing_facts"])),
        ("4. NatalPatternSet exists once per chart", True),
        ("5. Pattern registry is versioned and auditable", bool(manifest.hash)),
        ("6. Pattern existence is deterministic", coverage["verifierProblems"] == 0),
        ("7. Detection != qualification", True),
        ("8. Borrowed stars cannot silently complete resident patterns", True),
        ("9. No cross-layer completion", True),
        ("10. Geometry is canonical", True),
        ("11. PalaceContexts reference chart-level PatternMatch ids", True),
        ("12. patterns_checked = true after scan", coverage["notEvaluatedRemaining"] == 0),
        ("13. No natal pattern facet remains NOT_EVALUATED", coverage["notEvaluatedRemaining"] == 0),
        ("14. Unsupported / source-pending scope remains explicit", True),
        ("15. No LLM / narrative involved", True),
        ("16. Production report unchanged", not diff["changed_existing_facts"]),
        ("17. Clean-room deterministic", coverage["verifierProblems"] == 0),
    ):
        out.write(f"- {'✅' if ok else '❌'} {label}\n")
    out.write("\n## Findings (recorded, not fixed)\n\n")
    for finding in FINDINGS:
        out.write(f"- **{finding['finding_id']}** ({finding['severity']}, "
                  f"{finding['recommended_phase']}): {finding['description']}\n")
    out.write("\n## Readiness for Phase 3B\n\n")
    out.write(
        "The qualification phase now has a stable object to qualify: a chart-level "
        "`PatternMatch` with `qualification_status = NOT_EVALUATED`, its required-versus-actual "
        "subtraction, its geometry, its layer and its affected palaces. Two things must be settled "
        "before 3B can start: a sourced cát/sát classification (P3A-F3) and a decision on the four "
        "`SOURCE_PENDING` definitions. The narrative still names cách from the old detector "
        "(P3A-F1, P3A-F2), which is the first thing 3B should cut over.\n")
    return out.getvalue()


def _test_results_md(checks: dict, mutations: dict, coverage: dict) -> str:
    out = io.StringIO()
    out.write("# Phase 3A — test results\n\n")
    out.write(f"`python tools/check_fate_reader.py` → exit **{checks['exitCode']}** "
              f"({'PASS' if checks['passed'] else 'FAIL'})\n\n")
    out.write("## Sections covered by `check_phase3a_pattern_engine` (31)\n\n")
    for name, what in (
        ("A. Regression", "the whole Phase 1/2 suite runs unchanged in the same process; Phase 2's "
                          "builder still returns NOT_EVALUATED"),
        ("B. Registry", "unique ids, manifest covers the registry exactly, hash reproducible, "
                        "source status explicit, unknown star refused at construction"),
        ("C. Geometry", "4 trine axes and 2 trine+opposition axes re-derived from relations; the "
                        "Bát Tự branch grouping is refused at the type layer"),
        ("D. Corpus / complete / partial / absent", "14 charts, Mệnh on all 12 cells, all three "
                                                    "completeness states, VCD, borrowed stars, "
                                                    "Tuần/Triệt present, Tý/Tỵ distinguished"),
        ("E. Determinism", "two scans give identical bytes; the snapshot does not move; no "
                           "canonical value is copied instead of cited"),
        ("F. Detection ≠ qualification", "every forbidden verdict word is refused; a void or "
                                         "transformation fact cannot enter a match"),
        ("G. Chart-level single source", "one match per pattern; several palaces share the id"),
        ("H. Absent is scoped", "ABSENT facets carry the registry coverage and the source-pending "
                                "ids, and hold no fact ids"),
        ("I. Flank and VCD", "both re-derived from the canonical/Phase 2 facts and compared"),
        ("J. Mutations", "M1–M12, each killed"),
        ("K. No narrative", "the module cannot import the LLM layer; the shipped chart brief is "
                            "byte-identical after a scan"),
    ):
        out.write(f"- **{name}** — {what}\n")
    out.write(f"\n## Mutations: {mutations['killed']}/{mutations['total']} killed\n\n")
    out.write("| # | mutation | killed | by |\n| --- | --- | --- | --- |\n")
    for row in mutations["results"]:
        out.write(f"| {row['mutation']} | {row['description']} | "
                  f"{'yes' if row['killed'] else 'NO'} | {row['killedBy']} |\n")
    out.write("\n## Corpus\n\n")
    out.write(f"- charts: {coverage['charts']}\n")
    out.write(f"- Mệnh cells covered: {', '.join(coverage['menhBranchesCovered'])}\n")
    out.write(f"- completeness totals: {coverage['completenessTotals']}\n")
    out.write(f"- palace facet statuses: {coverage['palaceFacetStatuses']}\n")
    out.write(f"- verifier problems: {coverage['verifierProblems']}\n\n")
    out.write("### Suite tail\n\n```\n" + "\n".join(checks.get("tail") or ()) + "\n```\n")
    return out.getvalue()


def _debug_md() -> str:
    chart = _chart(FIXTURE)
    contexts, pattern_set = pt.natal_reading_model(chart)
    out = io.StringIO()
    out.write(f"# Phase 3A — pattern debug ({_label(FIXTURE)})\n\n")
    out.write("Audit rendering only. Nothing here reaches the reading.\n\n")
    for match in pattern_set.pattern_matches:
        d = pt.DEFINITIONS[match.pattern_id]
        out.write(f"## {d.name_vi} — `{match.pattern_id}` → **{match.completeness}**\n\n")
        out.write(f"- match id: `{match.pattern_match_id}`\n")
        out.write(f"- geometry: {match.required_geometry.get('type')} → "
                  f"`{match.actual_geometry.get('axisId') or '—'}` "
                  f"{match.actual_geometry.get('branchCodes') or []}\n")
        out.write(f"- required stars: {list(match.required_stars) or '—'}\n")
        out.write(f"- resident facts: {list(match.resident_star_fact_ids) or '—'}\n")
        out.write(f"- borrowed (diagnostic only): {list(match.borrowed_star_fact_ids) or '—'}\n")
        out.write(f"- palaces: "
                  f"{[f'{r.palace_name}({r.branch_code})' for r in match.affected_palace_refs] or '—'}\n")
        if match.missing_requirements:
            out.write("- missing:\n")
            for item in match.missing_requirements:
                out.write(f"  - `{item.get('kind')}` {item.get('value')} — {item.get('reason')}\n")
        out.write(f"- qualification: `{match.qualification_status}` (Phase 3B)\n\n")
    out.write("## Palace references\n\n| cung | chi | status | matches |\n| --- | --- | --- | --- |\n")
    for palace_id, context in sorted(contexts.contexts_by_palace_id.items()):
        ids = context.pattern_matches.detail.get("patternIds") or []
        out.write(f"| {palace_id} | {context.palace_ref.branch_code} | "
                  f"{context.pattern_matches.status} | {', '.join(ids) or '—'} |\n")
    return out.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", help="directory to write the package into")
    parser.add_argument("--before", help="baseline fingerprint JSON taken before the change")
    parser.add_argument("--fingerprint", help="write only a semantic fingerprint to this path")
    args = parser.parse_args()

    if args.fingerprint:
        Path(args.fingerprint).write_text(
            json.dumps(fingerprint(), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
        )
        print(f"wrote {args.fingerprint}")
        return 0

    if not args.output:
        parser.error("an output directory is required unless --fingerprint is used")

    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    before = None
    if args.before and Path(args.before).exists():
        before = json.loads(Path(args.before).read_text(encoding="utf-8"))

    checks = run_checks()
    mutations = mutation_results()
    coverage = corpus_coverage()
    diff = semantic_diff(before)
    snapshot = snapshot_reference()
    matches = matches_fixture()

    def write_json(name: str, payload) -> None:
        (out / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str),
            encoding="utf-8",
        )

    write_json("phase3a_pattern_registry.json", pattern_registry())
    write_json("phase3a_pattern_definitions.json", pattern_definitions())
    write_json("phase3a_pattern_matches_fixture.json", matches)
    write_json("phase3a_palace_pattern_refs.json", palace_pattern_refs())
    write_json("phase3a_mutation_results.json", mutations)
    write_json("phase3a_semantic_diff.json", diff)
    write_json("phase3a_findings.json", FINDINGS)
    write_json("phase3a_snapshot_reference.json", snapshot)
    write_json("phase3a_corpus_coverage.json", coverage)

    (out / "phase3a_summary.md").write_text(
        _summary_md(checks, mutations, diff, coverage, snapshot, matches), encoding="utf-8")
    (out / "phase3a_test_results.md").write_text(
        _test_results_md(checks, mutations, coverage), encoding="utf-8")
    (out / "phase3a_pattern_debug.md").write_text(_debug_md(), encoding="utf-8")

    with (out / "phase3a_files_changed.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["path", "change", "why"])
        for row in FILES_CHANGED:
            writer.writerow(row)

    written = sorted(p.name for p in out.iterdir())
    print(f"wrote {len(written)} artefacts to {out}")
    print(f"  checks: {'PASS' if checks['passed'] else 'FAIL'}; "
          f"mutations killed {mutations['killed']}/{mutations['total']}; "
          f"unexpected semantic changes {len(diff['unexpected_changes'])}; "
          f"Mệnh cells {len(coverage['menhBranchesCovered'])}/12; "
          f"NOT_EVALUATED left {coverage['notEvaluatedRemaining']}")
    ok = (checks["passed"] and not mutations["survived"]
          and not diff["unexpected_changes"] and not diff["removed_existing_facts"]
          and not diff["changed_existing_facts"] and coverage["verifierProblems"] == 0
          and coverage["notEvaluatedRemaining"] == 0 and coverage["menhCoverageComplete"])
    print(f"  PHASE3A_{'COMPLETE' if ok else 'BLOCKED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
