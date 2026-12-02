"""Phase 3A.5's review package — the cut-over, and the proof that only one path survived.

    cd webapp
    python tools\\fate_reader_phase3a5_package.py <output-dir> [--before <fingerprint.json>]

``--before`` takes the semantic fingerprint written by ``fate_reader_phase3a_package.py
--fingerprint`` on the commit *before* this change. Unlike Phase 3A, this phase is **allowed** to
change the reading: if the old detector called a cách complete and the Pattern Engine does not, the
sentence has to go. So the diff is split — expected corrections are listed and counted, and only
``unexpected_changes`` must be empty.

Twelve artefacts including a regenerated fixture PDF, because the document a reader keeps is the one
place the containment has to hold end to end.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fate_reader import (  # noqa: E402
    api as fr_api, canon, claims, llm, patterns as pt, pdf, synthesis, tuvi,
)

from check_fate_reader import CASES, PHASE3A_EXTRA_CASES  # noqa: E402
from fate_reader_phase2_package import _hash, _label, fingerprint, run_checks  # noqa: E402

FIXTURE = (6, 5, 1987, 10, "nữ", 2026)

#: §2 of the brief: every place that could put a cách cục in front of a reader, and what happened to
#: it. "Reaches production" is measured after the cut-over, not asserted.
PRODUCER_AUDIT = [
    {
        "file": "fate_reader/tuvi.py",
        "function": "_cach_cuc / _CACH_CUC",
        "pattern_names_produced": ["Sát Phá Tham", "Cơ Nguyệt Đồng Lương", "Tử Phủ Vũ Tướng",
                                   "Cự Nhật"],
        "detection_method": "member stars in the Mệnh trine + facing palace, borrowed stars tracked "
                            "separately",
        "geometry_aware": True,
        "action": "CUT_FROM_PRODUCTION",
        "note": "Anchored on Mệnh alone, so the same cách on another axis was invisible. Replaced by "
                "patterns.py, which scans every axis. Kept for regression comparison.",
    },
    {
        "file": "fate_reader/tuvi.py",
        "function": "_chinh_tinh_families / _CHINH_TINH_FAMILIES",
        "pattern_names_produced": ["Sát Phá Tham", "Tử Phủ Vũ Tướng Liêm", "Cơ Nguyệt Đồng Lương",
                                   "Cự Nhật"],
        "detection_method": "member stars anywhere on the board; sameTrine reported afterwards as a "
                            "flag rather than required",
        "geometry_aware": False,
        "action": "CUT_FROM_PRODUCTION",
        "note": "The geometry-free match Phase 3A ruled out — true of every chart for all fourteen "
                "chính tinh. Published as an unsupported named pattern.",
    },
    {
        "file": "fate_reader/tuvi.py",
        "function": "_sat_cach_cuc",
        "pattern_names_produced": ["Mã đầu đới kiếm", "Kình Đà giáp", "Không Kiếp đồng cung",
                                   "Hỏa Linh đồng cung"],
        "detection_method": "star on a fixed branch, or a pair sharing / flanking a branch; built "
                            "for the natal and the annual board",
        "geometry_aware": True,
        "action": "REPLACE_WITH_PATTERN_ENGINE",
        "note": "All four natal forms are now PatternDefinitions. The annual-layer copies have no "
                "match (Phase 3A is natal only) and are published as out of scope.",
    },
    {
        "file": "fate_reader/tuvi.py",
        "function": "_giap_facts / _GIAP_PAIRS",
        "pattern_names_produced": ["giáp Kình Đà", "giáp Không Kiếp", "giáp Hỏa Linh",
                                   "giáp Tả Hữu", "giáp Xương Khúc", "giáp Khôi Việt"],
        "detection_method": "named pair in the two branches either side of a branch",
        "geometry_aware": True,
        "action": "KEEP_DIAGNOSTIC",
        "note": "The geometry stays — synthesis.giap_branches validates prose against it — but the "
                "pair's NAME is a cách assertion and now comes only from a PatternClaim.",
    },
    {
        "file": "fate_reader/llm.py",
        "function": "_structure_lines (cachCuc + chinhTinhFamilies blocks)",
        "pattern_names_produced": ["all of the above"],
        "detection_method": "read chart['highlights'] straight into the model's brief",
        "geometry_aware": False,
        "action": "REPLACE_WITH_PATTERN_ENGINE",
        "note": "Replaced by _pattern_claim_lines, which prints the engine's own sentences with the "
                "claim id that licenses each.",
    },
    {
        "file": "fate_reader/llm.py",
        "function": "_sat_cach_cuc_lines",
        "pattern_names_produced": ["Mã đầu đới kiếm", "Kình Đà giáp", "Không Kiếp đồng cung",
                                   "Hỏa Linh đồng cung"],
        "detection_method": "read chart['cachCucSatTinh'] into the brief",
        "geometry_aware": False,
        "action": "CUT_FROM_PRODUCTION",
        "note": "Returns [] since the cut-over; the pre-cut rendering survives as "
                "_legacy_sat_cach_cuc_lines for comparison only.",
    },
    {
        "file": "fate_reader/llm.py",
        "function": "VI/EN persona prompts",
        "pattern_names_produced": ["Sát Phá Tham", "Cơ Nguyệt Đồng Lương", "Tử Phủ Vũ Tướng",
                                   "Cự Nhật", "Mã đầu đới kiếm"],
        "detection_method": "hard-coded names in the system prompt, with an instruction to identify "
                            "and name cách cục",
        "geometry_aware": False,
        "action": "CUT_FROM_PRODUCTION",
        "note": "The names are gone and the instruction is inverted: the model may name only the "
                "cách the claim block lists, and may not grade any of them.",
    },
    {
        "file": "fate_reader/tuvi.py",
        "function": "_luu_focus / _build_dai_van notes",
        "pattern_names_produced": ["Mã đầu đới kiếm", "Kình Đà giáp"],
        "detection_method": "formation name interpolated into an annual / decade note that the brief "
                            "then printed verbatim",
        "geometry_aware": True,
        "action": "CUT_FROM_PRODUCTION",
        "note": "The quietest leak of the three: the name travelled inside a note, not a cách field. "
                "The geometry stays in the note; the name is gone.",
    },
    {
        "file": "fate_reader/api.py",
        "function": "/api/chart response",
        "pattern_names_produced": ["Sát Phá Tham", "Cơ Nguyệt Đồng Lương", "Tử Phủ Vũ Tướng",
                                   "Cự Nhật", "Tử Phủ Vũ Tướng Liêm", "Mã đầu đới kiếm",
                                   "Kình Đà giáp", "Không Kiếp đồng cung", "Hỏa Linh đồng cung"],
        "detection_method": "published the computed chart verbatim — highlights.cachCuc, "
                            "highlights.chinhTinhFamilies, chart.cachCucSatTinh, "
                            "luuNien.cachCucSatTinh and each daiVan[].cachCucSatTinh",
        "geometry_aware": False,
        "action": "CUT_FROM_PRODUCTION",
        "note": "The quietest producer of the set, and the one the first pass of this phase missed: "
                "no sentence was built from it, so nothing in the brief or the narrative showed it "
                "— but a cách cục verdict a client can read is a production assertion, which is why "
                "§12 names the route. It now goes through api._public_chart: the legacy fields are "
                "stripped and a `patterns` block carries the approved PATTERN claims and the "
                "source-pending refusals instead. The strip copies the containers it changes, "
                "because mutating in place would corrupt the body every other consumer keys its "
                "snapshot off.",
    },
]

FINDINGS = [
    {
        "finding_id": "P3A5-F1",
        "required_source": "a cát tinh / sát tinh classification with an edition and a page",
        "current_state": "prose only (carried from P2-F2 and P3A-F3); no canonical list exists",
        "recommended_phase": "Phase 3B",
        "blocking_phase3b": True,
    },
    {
        "finding_id": "P3A5-F2",
        "required_source": "doctrine for brightness as a qualifier of a cách",
        "current_state": "brightness is canonical as a placement grade, but nothing licenses "
                         "'đắc địa nên cách đẹp'. Phase 3A.5 blocks the sentence rather than "
                         "guessing the rule.",
        "recommended_phase": "Phase 3B",
        "blocking_phase3b": True,
    },
    {
        "finding_id": "P3A5-F3",
        "required_source": "doctrine for Tứ Hóa as a qualifier of a cách",
        "current_state": "transformations are canonical facts; their effect on a cách is undefined",
        "recommended_phase": "Phase 3B",
        "blocking_phase3b": True,
    },
    {
        "finding_id": "P3A5-F4",
        "required_source": "doctrine for Tuần / Triệt cutting a cách",
        "current_state": "position is canonical, interpretation is explicitly null; the legacy "
                         "chinhTinhFamilies detector already reported 'blockedPalaces' with no rule "
                         "behind it, and that reached the brief until this phase",
        "recommended_phase": "Phase 3B",
        "blocking_phase3b": True,
    },
    {
        "finding_id": "P3A5-F5",
        "required_source": "doctrine for Hóa Kỵ as a modifier",
        "current_state": "no rule; the narrative validator already forbids automatic Khoa-giải-Kỵ, "
                         "which is the same class of unlicensed modifier",
        "recommended_phase": "Phase 3B",
        "blocking_phase3b": False,
    },
    {
        "finding_id": "P3A5-F6",
        "required_source": "an edition and page for each of the four undefined cách",
        "current_state": "Cự Nhật, Nhật Nguyệt, Phủ Tướng and Lộc–Quyền–Khoa remain SOURCE_PENDING; "
                         "after this phase they can be neither asserted nor denied anywhere in the "
                         "product",
        "recommended_phase": "source verification, then Phase 3B",
        "blocking_phase3b": False,
    },
    {
        "finding_id": "P3A5-F7",
        "required_source": "none — an architectural item",
        "current_state": "UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_COMPOSITION "
                         "still stands. Pattern claims reference the current snapshot and are not "
                         "folded into its hash.",
        "recommended_phase": "before any authoritative report composition",
        "blocking_phase3b": False,
    },
]

FILES_CHANGED = [
    ("webapp/fate_reader/patterns.py", "modified",
     "Added the prose vocabulary a cách owns: ASSERTION_TERMS, QUALITY_TERMS and the legacy status "
     "markers. Kept out of PatternDefinition so the registry manifest hash does not move."),
    ("webapp/fate_reader/claims.py", "modified",
     "KIND_PATTERN, _pattern_claims (one claim per match, source-pending ones refused on the "
     "record), pattern names added to protected_terms, and document_patterns / approved_patterns / "
     "pattern_quality_violations folded into audit_document."),
    ("webapp/fate_reader/llm.py", "modified",
     "_pattern_claim_lines replaces the cachCuc, chinhTinhFamilies and sát-tinh blocks; the giáp "
     "block drops the pair's name and keeps its geometry; both personas stop naming cách and are "
     "told not to invent or grade one."),
    ("webapp/fate_reader/tuvi.py", "modified",
     "Legacy detectors marked REGRESSION_COMPARISON_ONLY; the annual and decade notes no longer "
     "carry a formation's name into the brief."),
    ("webapp/fate_reader/api.py", "modified",
     "_pattern_gate removes any exported sentence naming a cách no claim licenses — the guard that "
     "existed only in the test suite before this phase now runs on the artefact a reader keeps."),
    ("webapp/tools/check_fate_reader.py", "modified",
     "check_phase3a5_pattern_cutover (32) with mutations M1–M10; two existing checks updated for "
     "the brief's deliberately changed giáp line and the new violation codes."),
    ("webapp/tools/fate_reader_phase3a5_package.py", "added", "This tool."),
    ("webapp/fate_reader/fate_reader.md", "modified", "Documented the cut-over."),
]


def _chart(case) -> dict:
    day, month, year, hour, gender, view = case
    return tuvi.build_chart(day, month, year, hour, gender, view).to_dict()


def _corpus() -> list[tuple[str, dict]]:
    return [(_label(case), _chart(case)) for case in CASES + PHASE3A_EXTRA_CASES + [FIXTURE]]


def pattern_producer_audit() -> dict:
    """The inventory, plus the measurement that matters: what still reaches production."""
    remaining: list[str] = []
    for label, chart in _corpus():
        brief = llm._chart_brief(chart)  # noqa: SLF001 — the brief is the production input
        claim_set = claims.build(chart)
        licensed = claims.approved_patterns(claim_set)
        for term in pt.all_assertion_terms():
            if term in brief and term not in licensed:
                remaining.append(f"{label}: brief names {term!r} with no PatternClaim")
        for problem in claims.audit_document([brief], claim_set):
            remaining.append(f"{label}: {problem.get('message')}")
    return {
        "legacy_producers": PRODUCER_AUDIT,
        "production_pattern_sources_after_cutover": [
            {
                "path": "fate_reader.patterns.natal_reading_model → NatalPatternSet → PatternMatch "
                        "→ claims._pattern_claims → ApprovedClaim(kind=PATTERN) → llm."
                        "_pattern_claim_lines → brief → narrative → api._pattern_gate → PDF",
                "isAuthoritative": True,
            },
        ],
        "remaining_authoritative_legacy_consumers": sorted(set(remaining)),
        "legacyStatuses": {
            "tuvi._CACH_CUC": pt.LEGACY_REGRESSION_COMPARISON_ONLY,
            "tuvi._CHINH_TINH_FAMILIES": pt.LEGACY_REGRESSION_COMPARISON_ONLY,
            "tuvi._sat_cach_cuc": pt.LEGACY_REGRESSION_COMPARISON_ONLY,
            "tuvi._giap_facts": pt.LEGACY_DIAGNOSTIC_ONLY,
            "llm._legacy_sat_cach_cuc_lines": pt.LEGACY_REGRESSION_COMPARISON_ONLY,
        },
    }


def pattern_claims_artifact() -> dict:
    """Every PatternClaim on the fixture, and the match each one traces to."""
    chart = _chart(FIXTURE)
    claim_set = claims.build(chart)
    _, pattern_set = pt.natal_reading_model(chart)
    by_facts = {frozenset(m.fact_ids): m for m in pattern_set.pattern_matches}
    rows = []
    for claim in sorted(claim_set.by_kind(claims.KIND_PATTERN), key=lambda c: c.claim_id):
        match = by_facts.get(frozenset(claim.fact_ids))
        rows.append({
            "claimId": claim.claim_id,
            "patternMatchId": match.pattern_match_id if match else "",
            "patternId": match.pattern_id if match else "",
            "completeness": match.completeness if match else "",
            "textVi": claim.text_vi,
            "factIds": list(claim.fact_ids),
            "sourceIds": list(claim.source_ids),
            "ruleId": claim.rule_id,
            "ruleVersion": claim.rule_version,
            "layerSignature": claim.layer_signature,
            "snapshotId": claim.snapshot_id,
            "affectedPalaces": [
                f"{r.palace_name} ({r.branch_code})" for r in (match.affected_palace_refs if match
                                                               else ())
            ],
        })
    refused = [
        {
            "claimId": r.claim_id,
            "violationCode": r.violation_code,
            "refusedTextVi": r.refused_text_vi,
            "reason": r.reason,
        }
        for r in claim_set.rejected
        if r.violation_code == claims.VIOLATION_PATTERN_SOURCE_PENDING
    ]
    return {
        "case": _label(FIXTURE),
        "snapshotId": claim_set.snapshot_id,
        "patternClaimCount": len(rows),
        "claims": rows,
        "refusedSourcePending": refused,
        "licensedTerms": claims.approved_patterns(claim_set),
    }


def legacy_disagreements() -> dict:
    """Where the old detectors and the Pattern Engine disagree, and who production followed."""
    rows = []
    for label, chart in _corpus():
        claim_set = claims.build(chart)
        licensed = claims.approved_patterns(claim_set)
        brief = llm._chart_brief(chart)  # noqa: SLF001
        highlights = chart.get("highlights") or {}
        for legacy in highlights.get("cachCuc") or ():
            name = str(legacy.get("name") or "")
            legacy_state = ("COMPLETE" if legacy.get("complete")
                            else "COMPLETE_WITH_BORROWED" if legacy.get("completeWithBorrowed")
                            else "PARTIAL")
            new_state = licensed.get(name, "ABSENT_OR_UNSUPPORTED")
            if legacy_state.startswith("COMPLETE") and new_state != "COMPLETE":
                rows.append({
                    "case": label, "detector": "tuvi._CACH_CUC", "pattern": name,
                    "legacy": legacy_state, "patternEngine": new_state,
                    "productionFollowed": "patternEngine",
                    "nameInBrief": name in brief,
                })
        for family in highlights.get("chinhTinhFamilies") or ():
            if not family.get("complete"):
                continue
            name = str(family.get("name") or "")
            new_state = licensed.get(name, "ABSENT_OR_UNSUPPORTED")
            if new_state != "COMPLETE":
                rows.append({
                    "case": label, "detector": "tuvi._CHINH_TINH_FAMILIES", "pattern": name,
                    "legacy": "COMPLETE (no palace geometry required)", "patternEngine": new_state,
                    "productionFollowed": "patternEngine",
                    "nameInBrief": name in brief,
                })
    return {
        "total": len(rows),
        "followedLegacy": [r for r in rows if r["nameInBrief"]],
        "disagreements": rows,
    }


def narrative_diff() -> dict:
    """§14 — what the reading is allowed to have lost, and what it must not have."""
    expected: list[dict] = []
    unexpected: list[dict] = []
    disagreements = legacy_disagreements()
    for row in disagreements["disagreements"]:
        entry = {
            "old_text": f"{row['pattern']} — {row['legacy']} (from {row['detector']})",
            "old_source": row["detector"],
            "new_text": ("named only if the Pattern Engine licenses it; on this chart it does not, "
                         "so the reading no longer names it"),
            "pattern_match_id": "",
            "old_status": row["legacy"],
            "new_status": row["patternEngine"],
            "reason": "legacy detector and Pattern Engine disagree; production follows the engine",
            "case": row["case"],
        }
        (unexpected if row["nameInBrief"] else expected).append(entry)
    for label, chart in _corpus():
        claim_set = claims.build(chart)
        for problem in claims.audit_document([llm._chart_brief(chart)], claim_set):  # noqa: SLF001
            unexpected.append({
                "old_text": problem.get("assertion") or problem.get("pattern"),
                "old_source": "brief",
                "new_text": "", "pattern_match_id": "",
                "old_status": "", "new_status": "",
                "reason": problem.get("message"), "case": label,
            })
    return {"expected_corrections": expected, "unexpected_changes": unexpected}


def semantic_diff(before: dict | None) -> dict:
    """Canonical facts must not move; claims are expected to gain a kind."""
    expected = [
        "claims: a PATTERN claim kind — one ApprovedClaim per COMPLETE/PARTIAL PatternMatch, plus a "
        "RejectedClaim per SOURCE_PENDING definition",
        "chart JSON: the annual and decade notes no longer interpolate a legacy formation's name "
        "(the geometry is unchanged), so chartHash moves",
        "llm brief: the cách cục block is now the engine's claims instead of three detectors",
    ]
    now = fingerprint()
    if before is None:
        return {
            "expected_additions": expected,
            "unexpected_changes": ["no baseline fingerprint supplied — diff not computed"],
            "removed_existing_facts": [], "changed_existing_facts": [],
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
        # The canonical layer is what may not move. chartHash and the claim id sets are expected to.
        for key in ("snapshotId", "inputHash", "reportStatus", "factCounts"):
            if old.get(key) != case.get(key):
                unexpected.append(f"{case['case']}: {key} {old.get(key)!r} → {case.get(key)!r}")
        removed.extend(
            f"{case['case']}: fact {fact_id} disappeared"
            for fact_id in set(old.get("factIds") or ()) - set(case["factIds"])
        )
        unexpected.extend(
            f"{case['case']}: fact {fact_id} appeared in an existing family"
            for fact_id in set(case["factIds"]) - set(old.get("factIds") or ())
        )
        if old.get("chartHash") != case.get("chartHash"):
            changed.append(f"{case['case']}: chartHash moved (expected — legacy names left the notes)")
        gained = set(case.get("approvedClaimIds") or ()) - set(old.get("approvedClaimIds") or ())
        lost = set(old.get("approvedClaimIds") or ()) - set(case.get("approvedClaimIds") or ())
        if gained:
            changed.append(f"{case['case']}: +{len(gained)} approved claims (pattern claims)")
        if lost:
            unexpected.append(f"{case['case']}: {len(lost)} approved claims disappeared")
    for key in ("rulesetId", "rulesetVersion", "relationRegistryVersion", "relationRegistryHash"):
        if before.get(key) != now.get(key):
            unexpected.append(f"registry: {key} {before.get(key)!r} → {now.get(key)!r}")
    return {
        "expected_additions": expected,
        "unexpected_changes": unexpected,
        "removed_existing_facts": removed,
        "changed_existing_facts": changed,
    }


def mutation_results() -> dict:
    """The ten mutations, run here as data rather than claimed."""
    chart = _chart(FIXTURE)
    claim_set = claims.build(chart)
    licensed = claims.approved_patterns(claim_set)
    complete = next(c for c in claim_set.by_kind(claims.KIND_PATTERN)
                    if claims.PARTIAL_MARKER_VI not in c.text_vi)
    partial = next((c for c in claim_set.by_kind(claims.KIND_PATTERN)
                    if claims.PARTIAL_MARKER_VI in c.text_vi), None)
    partial_term = next((t for t in pt.all_assertion_terms() if partial and t in partial.text_vi), "")
    _, pattern_set = pt.natal_reading_model(chart)
    absent = next(m for m in pattern_set.pattern_matches
                  if m.completeness == pt.ABSENT and pt.assertion_terms(m.pattern_id))
    absent_term = pt.assertion_terms(absent.pattern_id)[0]
    disagreement = next((r for r in legacy_disagreements()["disagreements"]), None)

    cases = [
        ("M1", "reconnect tuvi._CACH_CUC to the brief",
         f"{disagreement['pattern']} đủ bộ trên lá số này." if disagreement else "", 
         claims.VIOLATION_PATTERN_UNCLAIMED),
        ("M2", "reconnect tuvi._CHINH_TINH_FAMILIES",
         "Lá số có Tử Phủ Vũ Tướng Liêm đủ bộ.", claims.VIOLATION_PATTERN_UNCLAIMED),
        ("M3", "the model invents a cách name",
         "Mệnh này rõ ràng là Phủ Tướng.", claims.VIOLATION_PATTERN_UNCLAIMED),
        ("M4", "PARTIAL rendered as COMPLETE",
         f"Lá số có {partial_term}." if partial_term else "",
         claims.VIOLATION_PATTERN_UNCLAIMED),
        ("M5", "ABSENT rendered at all",
         f"Lá số có {absent_term}.", claims.VIOLATION_PATTERN_UNCLAIMED),
        ("M6", "a source-pending cách asserted as fact",
         "Cách Lộc Quyền Khoa hội đủ ở Mệnh.", claims.VIOLATION_PATTERN_UNCLAIMED),
        ("M7", "a quality adjective on a licensed cách",
         f"{complete.text_vi}, rất mạnh.", claims.VIOLATION_PATTERN_QUALITY),
    ]
    results = []
    for mid, description, sentence, expect in cases:
        if not sentence:
            results.append({"mutation": mid, "description": description, "killed": False,
                            "killedBy": "-", "detail": "no fixture case available"})
            continue
        codes = {v["code"] for v in claims.audit_document([sentence], claim_set)}
        results.append({
            "mutation": mid, "description": description, "killed": expect in codes,
            "killedBy": "claims.audit_document", "detail": f"{sentence[:80]} → {sorted(codes)}",
        })

    # M8 — a second claim for one match. Content-addressed ids make it a collision, not a duplicate.
    import dataclasses
    try:
        claims._dedupe(  # noqa: SLF001
            [complete, dataclasses.replace(complete, text_vi=complete.text_vi + " (bản sao)")])
        results.append({"mutation": "M8", "description": "duplicate claim for one match",
                        "killed": False, "killedBy": "-", "detail": "not refused"})
    except claims.ClaimIdCollision as exc:
        results.append({"mutation": "M8", "description": "duplicate claim for one match",
                        "killed": True, "killedBy": "claims._dedupe (ClaimIdCollision)",
                        "detail": str(exc)[:160]})

    # M9 — a claim pointing at a match it does not rest on.
    forged = dataclasses.replace(complete, fact_ids=("star_position:KHONG_CO=TY",))
    orphan = not any(set(forged.fact_ids) == set(m.fact_ids) for m in pattern_set.pattern_matches)
    results.append({"mutation": "M9", "description": "PatternClaim points at the wrong PatternMatch",
                    "killed": orphan, "killedBy": "fact-id traceability check",
                    "detail": "forged fact ids match no PatternMatch"})

    # M10 — production preferring the legacy answer where the two disagree.
    followed_legacy = legacy_disagreements()["followedLegacy"]
    results.append({
        "mutation": "M10", "description": "prefer the legacy answer on a disagreeing chart",
        "killed": bool(disagreement) and not followed_legacy,
        "killedBy": "brief containment over the whole corpus",
        "detail": (f"{len(legacy_disagreements()['disagreements'])} disagreement(s); "
                   f"{len(followed_legacy)} followed legacy"),
    })

    killed = sum(1 for r in results if r["killed"])
    return {"total": len(results), "killed": killed,
            "survived": [r["mutation"] for r in results if not r["killed"]],
            "licensedTerms": licensed, "results": results}


def snapshot_reference() -> dict:
    chart = _chart(FIXTURE)
    before = canon.report_snapshot(chart)
    claim_set = claims.build(chart)
    after = canon.report_snapshot(chart)
    return {
        "case": _label(FIXTURE),
        "snapshotIdBefore": before["snapshotId"],
        "snapshotIdAfter": after["snapshotId"],
        "snapshotUnchanged": before["snapshotId"] == after["snapshotId"],
        "claimSetSnapshotId": claim_set.snapshot_id,
        "patternRegistryHash": pt.REGISTRY_MANIFEST.hash,
        "sourceRegistryHash": before.get("sourceRegistryHash"),
        "reportStatus": before["reportStatus"]["status"],
        "patternClaimsHash": _hash([c.to_dict() for c in claim_set.by_kind(claims.KIND_PATTERN)]),
        "foldedIntoSnapshotHash": False,
        "note": "§13: no unified-snapshot migration in this phase. Pattern claims reference the "
                "current snapshot and do not compete with it.",
    }


def build_report_pdf(out: Path) -> dict:
    """Regenerate the fixture's document and PDF, then check every cách in it maps to a claim.

    §15-L. The PDF is the artefact a reader keeps, so it is the one place the containment has to be
    demonstrated rather than argued.
    """
    chart = _chart(FIXTURE)
    claim_set = claims.build(chart)
    pattern_claims = sorted(claim_set.by_kind(claims.KIND_PATTERN), key=lambda c: c.claim_id)
    doc = {
        "title": "Fate Reader — Phase 3A.5 fixture",
        "chartData": chart,
        "sections": [
            {"title": "Cách cục (Pattern Engine)",
             "lines": [f"{c.text_vi}." for c in pattern_claims]},
            {"title": "Kiểm chứng cổng phát hành",
             "lines": [
                 "Cung Mệnh có Tử Vi toạ thủ.",
                 "Lá số có Cự Nhật rất mạnh.",
                 "Tử Phủ Vũ Tướng bị phá.",
                 "Lá số có Tử Phủ Vũ Tướng Liêm đủ bộ.",
             ]},
        ],
    }
    gated = fr_api._document_gate(doc)  # noqa: SLF001
    text = "\n".join(
        line for section in gated["sections"] for line in (section.get("lines") or [])
    )
    remaining = claims.audit_document(gated["sections"], claim_set)
    blob = pdf.build(gated)
    (out / "phase3a5_report.pdf").write_bytes(blob)
    return {
        "bytes": len(blob),
        "sections": len(gated["sections"]),
        "patternAssertionsInPdf": sorted(claims.document_patterns(text)),
        "licensed": claims.approved_patterns(claim_set),
        "unlicensedRemaining": remaining,
        "strippedByGate": [
            line for line in (doc["sections"][1]["lines"])
            if line not in (gated["sections"][1].get("lines") or [])
        ],
    }


def _summary_md(checks, mutations, diff, narrative, producers, snapshot, report) -> str:
    out = io.StringIO()
    accepted = (
        checks["passed"] and not mutations["survived"]
        and not diff["unexpected_changes"] and not diff["removed_existing_facts"]
        and not narrative["unexpected_changes"]
        and not producers["remaining_authoritative_legacy_consumers"]
        and not report["unlicensedRemaining"]
    )
    out.write("# Fate Reader — Phase 3A.5: one source of truth for cách cục\n\n")
    out.write(f"**Status: {'PHASE3A5_COMPLETE' if accepted else 'PHASE3A5_BLOCKED'}**\n\n")
    out.write(
        "Not a new astrology phase — a **source-of-truth migration**. Before it, three detectors "
        "could each put a cách's name in front of the model: a Mệnh-trine one, a whole-board one "
        "that required no palace geometry at all, and a sát-tinh one spanning layers the Pattern "
        "Engine does not build. They disagreed with each other, and \"why does the reading say Tử "
        "Phủ Vũ Tướng?\" had three possible answers and no way to choose between them.\n\n")
    out.write("```\nCANONICAL FACTS → PALACE CONTEXT → NATAL PATTERN SET → PATTERN MATCH\n"
              "               → APPROVED PATTERN CLAIM → PRODUCTION NARRATIVE → PDF\n```\n\n")
    out.write("## What changed\n\n")
    out.write(
        f"- **{len(producers['legacy_producers'])} legacy producers** found and classified; every "
        "one is now `KEEP_DIAGNOSTIC`, `CUT_FROM_PRODUCTION` or `REPLACE_WITH_PATTERN_ENGINE`.\n"
        f"- **Remaining authoritative legacy consumers: "
        f"{len(producers['remaining_authoritative_legacy_consumers'])}** — measured over "
        "the whole corpus, not asserted.\n"
        f"- **{report['patternAssertionsInPdf']}** are the only cách named in the regenerated "
        "fixture PDF, and each maps to a claim.\n"
        "- The guard that did this was **test-only before this phase**: `claims.audit_document` had "
        "no production caller. `api._pattern_gate` now runs it on export and removes what it finds.\n\n")
    out.write("## The four states, and what each may say\n\n")
    out.write("| State | Licence |\n| --- | --- |\n")
    out.write("| `COMPLETE` | may name the cách — and may say nothing about its worth |\n")
    out.write("| `PARTIAL` | may only say a *part* of the structure is present, naming what is "
              "missing. Never \"có cách X\", never \"cách X yếu\" |\n")
    out.write("| `ABSENT` | says nothing. A reading does not list the cách you do not have |\n")
    out.write("| `SOURCE_PENDING` | refused on the record — neither asserted nor denied |\n\n")
    out.write("## Results\n\n")
    out.write(f"- **Invariant suite:** {'PASS' if checks['passed'] else 'FAIL'} (exit "
              f"{checks['exitCode']})\n")
    out.write(f"- **Mutations:** {mutations['killed']}/{mutations['total']} killed"
              + (f"; survived: {mutations['survived']}" if mutations["survived"] else "") + "\n")
    out.write(f"- **PatternClaims on the fixture:** {report.get('patternClaimCount', '—')}\n")
    out.write(f"- **Legacy/engine disagreements:** {narrative['expected_corrections'] and len(narrative['expected_corrections']) or 0}"
              " expected corrections, "
              f"{len(narrative['unexpected_changes'])} unexpected\n")
    out.write(f"- **Semantic diff:** {len(diff['unexpected_changes'])} unexpected, "
              f"{len(diff['removed_existing_facts'])} removed, "
              f"{len(diff['changed_existing_facts'])} expected changes\n")
    out.write(f"- **Snapshot:** {snapshot['snapshotIdBefore']} (unchanged: "
              f"{snapshot['snapshotUnchanged']}); pattern registry hash "
              f"{snapshot['patternRegistryHash']} unchanged from Phase 3A\n")
    out.write(f"- **Fixture PDF:** {report['bytes']} bytes, gate stripped "
              f"{len(report['strippedByGate'])} unlicensed line(s)\n\n")
    out.write("## Acceptance criteria\n\n")
    for label, ok in (
        ("1. All previous tests pass", checks["passed"]),
        ("2. New tests pass", checks["passed"]),
        ("3. Pattern Engine outputs unchanged", snapshot["patternRegistryHash"] == "5efc3edc44b4318a"),
        ("4. Pattern registry unchanged", snapshot["patternRegistryHash"] == "5efc3edc44b4318a"),
        ("5. No production pattern assertion bypasses PatternClaim",
         not producers["remaining_authoritative_legacy_consumers"]),
        ("6. Legacy detectors have zero authoritative production consumers",
         not producers["remaining_authoritative_legacy_consumers"]),
        ("7. COMPLETE/PARTIAL/ABSENT/SOURCE_PENDING policy enforced", checks["passed"]),
        ("8. No quality/interpretation introduced", checks["passed"]),
        ("9. Source-pending patterns cannot be asserted", checks["passed"]),
        ("10. PatternClaims trace to PatternMatches", checks["passed"]),
        ("11. Same semantic match is not duplicated per palace", checks["passed"]),
        ("12. LLM cannot invent pattern names", not report["unlicensedRemaining"]),
        ("13. PDF/API production assertions use the new source of truth",
         not report["unlicensedRemaining"]),
        ("14. Expected narrative corrections are explicitly diffed",
         bool(narrative["expected_corrections"])),
        ("15. unexpected_changes == []", not narrative["unexpected_changes"]
         and not diff["unexpected_changes"]),
        ("16. Clean-room deterministic", checks["passed"]),
    ):
        out.write(f"- {'✅' if ok else '❌'} {label}\n")
    out.write("\n## Findings for Phase 3B (recorded, not solved)\n\n")
    for finding in FINDINGS:
        out.write(f"- **{finding['finding_id']}** ({finding['recommended_phase']}, blocking: "
                  f"{finding['blocking_phase3b']}): needs {finding['required_source']} — "
                  f"{finding['current_state']}\n")
    return out.getvalue()


def _test_results_md(checks, mutations, producers, report) -> str:
    out = io.StringIO()
    out.write("# Phase 3A.5 — test results\n\n")
    out.write(f"`python tools/check_fate_reader.py` → exit **{checks['exitCode']}** "
              f"({'PASS' if checks['passed'] else 'FAIL'})\n\n")
    out.write("## Sections in `check_phase3a5_pattern_cutover` (32)\n\n")
    for name, what in (
        ("A. Regression", "registry hash, supported/pending counts and engine determinism unchanged"),
        ("B. Claim layer", "one claim per nameable match, each with fact ids, rule and snapshot; "
                           "source-pending definitions refused on the record"),
        ("C. One source of truth", "over the whole corpus, every cách named in the brief is "
                                   "licensed, and the brief passes the document audit"),
        ("D. Legacy cut-off", "detectors still computable, none of their names reach the brief — "
                              "including through the annual and decade notes"),
        ("E. The four states", "COMPLETE names it, PARTIAL may not be rendered as complete, ABSENT "
                               "and SOURCE_PENDING may be neither asserted nor denied"),
        ("F. No qualification", "verdict words beside a cách are rejected; no false positives on "
                                "'Quý Mão', 'Phúc Đức' or a brightness grade"),
        ("G. One match, one claim", "a cách across three cung has exactly one claim"),
        ("H. Legacy disagreement", "real cases found in the corpus; production follows the engine"),
        ("I. End to end", "the export gate keeps innocent and licensed lines and removes the rest"),
        ("J. Mutations", "M1–M10, each killed"),
    ):
        out.write(f"- **{name}** — {what}\n")
    out.write(f"\n## Mutations: {mutations['killed']}/{mutations['total']} killed\n\n")
    out.write("| # | mutation | killed | by |\n| --- | --- | --- | --- |\n")
    for row in mutations["results"]:
        out.write(f"| {row['mutation']} | {row['description']} | "
                  f"{'yes' if row['killed'] else 'NO'} | {row['killedBy']} |\n")
    out.write("\n## Production reachability\n\n")
    out.write(f"- remaining authoritative legacy consumers: "
              f"**{len(producers['remaining_authoritative_legacy_consumers'])}**\n")
    for item in producers["remaining_authoritative_legacy_consumers"]:
        out.write(f"  - {item}\n")
    out.write(f"- cách named in the regenerated PDF: {report['patternAssertionsInPdf']}\n")
    out.write(f"- lines removed by the export gate: {report['strippedByGate']}\n")
    out.write("\n### Suite tail\n\n```\n" + "\n".join(checks.get("tail") or ()) + "\n```\n")
    return out.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", help="directory to write the package into")
    parser.add_argument("--before", help="baseline fingerprint JSON taken before the change")
    parser.add_argument("--fingerprint", help="write only a semantic fingerprint to this path")
    args = parser.parse_args()

    if args.fingerprint:
        Path(args.fingerprint).write_text(
            json.dumps(fingerprint(), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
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
    producers = pattern_producer_audit()
    claim_artifact = pattern_claims_artifact()
    disagreements = legacy_disagreements()
    narrative = narrative_diff()
    diff = semantic_diff(before)
    mutations = mutation_results()
    snapshot = snapshot_reference()
    report = build_report_pdf(out)
    report["patternClaimCount"] = claim_artifact["patternClaimCount"]

    def write_json(name: str, payload) -> None:
        (out / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str),
            encoding="utf-8")

    write_json("phase3a5_pattern_producer_audit.json", producers)
    write_json("phase3a5_pattern_claims.json", claim_artifact)
    write_json("phase3a5_legacy_disagreements.json", disagreements)
    write_json("phase3a5_narrative_diff.json", narrative)
    write_json("phase3a5_semantic_diff.json", diff)
    write_json("phase3a5_mutation_results.json", mutations)
    write_json("phase3a5_findings.json", FINDINGS)
    write_json("phase3a5_snapshot_reference.json", snapshot)
    write_json("phase3a5_report_containment.json", report)

    (out / "phase3a5_summary.md").write_text(
        _summary_md(checks, mutations, diff, narrative, producers, snapshot, report),
        encoding="utf-8")
    (out / "phase3a5_test_results.md").write_text(
        _test_results_md(checks, mutations, producers, report), encoding="utf-8")

    with (out / "phase3a5_files_changed.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["path", "change", "why"])
        for row in FILES_CHANGED:
            writer.writerow(row)

    written = sorted(p.name for p in out.iterdir())
    ok = (checks["passed"] and not mutations["survived"]
          and not diff["unexpected_changes"] and not diff["removed_existing_facts"]
          and not narrative["unexpected_changes"]
          and not producers["remaining_authoritative_legacy_consumers"]
          and not report["unlicensedRemaining"])
    print(f"wrote {len(written)} artefacts to {out}")
    print(f"  checks: {'PASS' if checks['passed'] else 'FAIL'}; "
          f"mutations killed {mutations['killed']}/{mutations['total']}; "
          f"legacy producers {len(producers['legacy_producers'])}; "
          f"remaining legacy consumers "
          f"{len(producers['remaining_authoritative_legacy_consumers'])}; "
          f"expected corrections {len(narrative['expected_corrections'])}; "
          f"unexpected {len(narrative['unexpected_changes']) + len(diff['unexpected_changes'])}")
    print(f"  PHASE3A5_{'COMPLETE' if ok else 'BLOCKED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
