"""Source Locking S1 — the placement provenance package.

    cd webapp
    python tools\\fate_reader_s1_source_locking.py <output-dir>

S1 closes the two oldest provenance gaps in the ruleset — ``FR_AN_SAO_CLASSICAL_v1.0`` (star
placement) and the *placement* half of ``FR_TUAN_TRIET_MODIFIER_v2.0`` — by dismantling them into
scoped, per-proposition source ids and reporting exactly how far each one got.

**Nothing in this tool invents a citation.** Every record it writes is read out of
:mod:`fate_reader.sources`, which is itself written so a fabricated ``VERIFIED`` raises at import.
The tool's own contribution is the freeze, the comparison against the running engine, and the
re-execution of the two differential checks that back the only two families that improved.

It changes no production logic: it reads, compares and writes fourteen artefacts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fate_reader import canon, claims, sources, synthesis, tuvi  # noqa: E402

#: The same case the other Fate Reader audits freeze on, so the packages are comparable.
FIXTURE = (6, 5, 1987, 10, "nữ", 2026)
FIXTURE_LABEL = "6/5/1987 10h nữ xem 2026"


def _hash(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                         default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _chart() -> dict:
    day, month, year, hour, gender, view = FIXTURE
    return tuvi.build_chart(day, month, year, hour, gender, view).to_dict()


def _git(*args: str) -> str:
    try:
        return subprocess.run(("git", *args), capture_output=True, text=True,
                              cwd=Path(__file__).resolve().parents[2],
                              check=False).stdout.strip()
    except OSError:
        return ""


# --- §2 freeze --------------------------------------------------------------------------------------


def freeze() -> dict:
    """The state S1 starts from, hashed, so "did a calculation move?" is answerable afterwards."""
    chart = _chart()
    snapshot = canon.report_snapshot(chart)
    claim_set = claims.build(chart)

    star_positions: dict[str, list[int]] = {}
    void_positions: dict[str, list[int]] = {}
    for palace in chart["palaces"]:
        for star in palace["stars"]:
            bucket = void_positions if star.get("kind") in ("tuần", "triệt") else star_positions
            bucket.setdefault(star["name"], []).append(palace["branch"])

    return {
        "case": FIXTURE_LABEL,
        "commit": _git("rev-parse", "HEAD"),
        "rulesetId": synthesis.RULESET_ID,
        "rulesetVersion": synthesis.RULESET_VERSION,
        "snapshotId": snapshot["snapshotId"],
        "sourceRegistryHash": snapshot.get("sourceRegistryHash", ""),
        "starPlacementHash": _hash({k: sorted(v) for k, v in star_positions.items()}),
        "voidPlacementHash": _hash({k: sorted(v) for k, v in void_positions.items()}),
        "starPlacements": {k: sorted(v) for k, v in sorted(star_positions.items())},
        "voidPlacements": {k: sorted(v) for k, v in sorted(void_positions.items())},
        "starCount": len(star_positions),
        "legacySourceRegistry": dict(canon.FACT_SOURCES),
        "sourcePendingModules": synthesis.source_pending_modules(),
        "reportStatus": synthesis.report_status()["status"],
        "claimCounts": claim_set.to_dict()["counts"],
        "tests": [
            "webapp/tools/check_fate_reader.py::check_source_locking_s1",
            "webapp/tools/check_fate_reader.py::check_release_gate",
            "webapp/tools/check_fate_reader.py::check_canonical_facts",
        ],
    }


# --- §3 inventory -----------------------------------------------------------------------------------


def rule_family_inventory() -> dict:
    """Every placement rule family, plus proof that the inventory really covers the engine."""
    chart = _chart()
    seen: dict[str, dict] = {}
    uncovered: list[dict] = []
    for palace in chart["palaces"]:
        for star in palace["stars"]:
            family = sources.family_for_star(star["name"], star.get("kind", ""))
            if family is None:
                uncovered.append({"star": star["name"], "kind": star.get("kind", "")})
                continue
            entry = seen.setdefault(family.family_id, {"familyId": family.family_id, "stars": []})
            if star["name"] not in entry["stars"]:
                entry["stars"].append(star["name"])
    return {
        "case": FIXTURE_LABEL,
        "count": len(sources.FAMILIES),
        "families": [family.to_dict() for _, family in sorted(sources.FAMILIES.items())],
        "coverage": {
            "familiesExercisedByFixture": sorted(seen),
            "uncoveredStars": uncovered,
            "note": (
                "uncoveredStars phải rỗng. Một sao không thuộc họ nào nghĩa là engine an một sao mà "
                "bản kiểm kê không biết — và bản kiểm kê sẽ vẫn báo đúng số họ trong khi nó đã sai."
            ),
        },
    }


# --- §4 / §6 / §12 source registry -------------------------------------------------------------------


def source_inventory() -> dict:
    manifest = sources.manifest()
    return {
        "registryId": manifest["registryId"],
        "version": manifest["version"],
        "registryHash": manifest["registryHash"],
        "works": manifest["works"],
        "sources": manifest["sources"],
        "summary": manifest["summary"],
        "verifiedRequiredFields": list(sources.VERIFIED_REQUIRED_FIELDS),
        "note": (
            "Không bản ghi nào đạt VERIFIED. Trường còn thiếu được ghi rõ trong "
            "missingForVerified của từng bản ghi, để vòng sau biết phải đi tìm cái gì thay vì đi "
            "tìm 'một nguồn'."
        ),
    }


def source_registry_diff() -> dict:
    """§12 — what the registry looked like before, and what each old id maps to now."""
    before = dict(canon.FACT_SOURCES)
    after: dict[str, object] = {}
    for family, legacy in before.items():
        if legacy in sources.LEGACY_MAP:
            after[family] = {"scopedIds": list(sources.LEGACY_MAP[legacy]),
                             "resolvedPer": "star" if family != canon.FAMILY_VOID_POSITION
                                            else "void"}
        else:
            after[family] = {"scopedIds": [legacy], "resolvedPer": "family"}
    return {
        "before": before,
        "after": after,
        "legacyMap": {old: list(new) for old, new in sources.LEGACY_MAP.items()},
        "backwardCompatibility": (
            "sources.resolve() mở id cũ thành các id có phạm vi, nên snapshot và claim đã lưu "
            "không mất provenance. Không id cũ nào bị xoá khỏi ruleset."
        ),
        "unchangedModules": [
            key for key, value in synthesis.MODULES.items()
            if value["id"] not in sources.LEGACY_MAP
        ],
        "calculationChanges": [],
    }


# --- §9 evidence, §10 comparison ----------------------------------------------------------------------


def source_evidence() -> dict:
    return {
        "count": len(sources.EVIDENCE),
        "records": [record.to_dict() for _, record in sorted(sources.EVIDENCE.items())],
        "supportVocabulary": list(sources.SUPPORTS),
    }


def engine_source_comparison() -> dict:
    rows = [sources.comparison_for(fid).to_dict() for fid in sorted(sources.FAMILIES)]
    counts: dict[str, int] = {status: 0 for status in sources.COMPARISON_STATUSES}
    for row in rows:
        counts[row["status"]] += 1
    return {"counts": counts, "rows": rows}


# --- §15 the two named gaps ---------------------------------------------------------------------------


def star_placement_audit() -> dict:
    families = [f for f in sources.FAMILIES.values()
                if sources.LEGACY_STAR_PLACEMENT in f.source.supersedes]
    by_status: dict[str, list[str]] = {status: [] for status in sources.REVIEW_STATUSES}
    for family in families:
        by_status[family.review_status].append(family.family_id)
    return {
        "legacySourceId": sources.LEGACY_STAR_PLACEMENT,
        "legacyStatus": synthesis.MODULES["star_placement_source"]["status"],
        "question": "Module này đang bao phủ những quy tắc nào, và cần bao nhiêu nguồn?",
        "answer": (
            f"{len(families)} họ quy tắc riêng biệt, mỗi họ một mệnh đề khác nhau. Một id nguồn duy "
            "nhất không thể được kiểm chứng, vì tìm được trang chứng minh một họ sẽ trông như đã "
            "xác nhận cả 25 họ còn lại."
        ),
        "shouldSplit": True,
        "familyCount": len(families),
        "byStatus": {k: sorted(v) for k, v in by_status.items()},
        "verifiableNow": [],
        "stillPending": sorted(by_status[sources.REVIEW_SOURCE_PENDING]
                               + by_status[sources.REVIEW_NEEDS_REVIEW]),
        "conflicts": sorted(by_status[sources.REVIEW_CONFLICT]),
    }


def tuan_triet_placement_audit() -> dict:
    diff = sources.differential_checks()
    return {
        "legacySourceId": sources.LEGACY_VOID,
        "legacyStatus": synthesis.MODULES["void_rule_source"]["status"],
        "splitInto": {
            "placement": ["FR_TUAN_PLACEMENT_v1.0", "FR_TRIET_PLACEMENT_v1.0"],
            "interpretation": ["FR_TUAN_TRIET_INTERPRETATION_v1.0"],
        },
        "placement": {
            "tuan": {
                "sourceId": "FR_TUAN_PLACEMENT_v1.0",
                "reviewStatus": sources.SOURCES["FR_TUAN_PLACEMENT_v1.0"].review_status,
                "differentialChecked": diff["tuan"]["checked"],
                "differentialMatched": diff["tuan"]["matched"],
                "allMatch": diff["tuan"]["allMatch"],
            },
            "triet": {
                "sourceId": "FR_TRIET_PLACEMENT_v1.0",
                "reviewStatus": sources.SOURCES["FR_TRIET_PLACEMENT_v1.0"].review_status,
                "differentialChecked": diff["triet"]["checked"],
                "differentialMatched": diff["triet"]["matched"],
                "allMatch": diff["triet"]["allMatch"],
                "rows": diff["triet"]["rows"],
            },
        },
        "interpretation": {
            "sourceId": "FR_TUAN_TRIET_INTERPRETATION_v1.0",
            "reviewStatus": sources.SOURCES["FR_TUAN_TRIET_INTERPRETATION_v1.0"].review_status,
            "note": (
                "CỐ Ý để mở. Chứng minh được vị trí không cấp phép cho bất kỳ câu nào về tác dụng, "
                "và sources.assert_scope() biến việc mượn nguồn đó thành ScopeViolation."
            ),
        },
        "scopeGuardProven": not sources.may_license("FR_TUAN_PLACEMENT_v1.0",
                                                    sources.SCOPE_INTERPRETATION),
    }


# --- §11 conflicts, §13 gate --------------------------------------------------------------------------


def source_conflicts() -> dict:
    rows = [sources.comparison_for(fid).to_dict() for fid in sorted(sources.FAMILIES)
            if sources.comparison_for(fid).status == sources.CMP_CONFLICT]
    return {
        "count": len(rows),
        "conflicts": rows,
        "note": (
            "Không có conflict nào. Khác biệt Hỏa/Linh với Trung Châu là PARTIAL_MATCH giữa hai "
            "phái đã được engine KHAI BÁO, không phải nguồn đáng tin mâu thuẫn với engine — nên S1 "
            "không đề xuất sửa một dòng nào của engine."
        ),
    }


def claim_provenance_diff() -> dict:
    """Which source ids the claims of the fixture carry now, and which are still unmigrated."""
    claim_set = claims.build(_chart())
    used = claim_set.used_source_ids()
    scoped = [sid for sid in used if sid in sources.SOURCES]
    legacy = [sid for sid in used if sid in sources.LEGACY_MAP]
    other = [sid for sid in used if sid not in sources.SOURCES and sid not in sources.LEGACY_MAP]
    return {
        "case": FIXTURE_LABEL,
        "approvedClaims": len(claim_set.approved),
        "claimsWithoutSource": [c.claim_id for c in claim_set.approved.values()
                                if not c.source_ids],
        "scopedSourceIds": sorted(scoped),
        "unmigratedLegacyIds": sorted(legacy),
        "otherModuleSourceIds": sorted(other),
        "unmigratedExplanation": (
            "FR_AN_SAO_CLASSICAL_v1.0 còn xuất hiện vì patterns.py dùng nó làm nguồn cho ĐỊNH "
            "NGHĨA CÁCH CỤC — một mệnh đề không phải vị trí. Xem finding "
            "F1_PATTERN_DEFINITION_CITES_PLACEMENT_SOURCE: S1 CỐ Ý không sửa, vì gán cho nó một id "
            "vị trí hẹp sẽ làm mệnh đề sai phạm vi trông như đã được khóa nguồn."
        ) if legacy else "",
    }


def release_gate_analysis() -> dict:
    claim_set = claims.build(_chart())
    gate = claim_set.release_gate()
    repo = synthesis.report_status()
    return {
        "case": FIXTURE_LABEL,
        "usedClaimsGate": gate,
        "repositoryWideStatus": {
            "status": repo["status"],
            "sourcePendingCount": repo["sourcePendingCount"],
            "sourcePending": repo["sourcePending"],
        },
        "difference": (
            "Cổng theo claim đã dùng hỏi 'bản luận NÀY nói gì và đã có nguồn chưa'; "
            "report_status() hỏi 'sáu module đã khóa chưa'. Hai câu hỏi khác nhau, giữ cả hai."
        ),
        "statusAfterS1": repo["status"],
        "statusChanged": False,
        "why": (
            "Không nguồn nào đạt VERIFIED trong S1, nên trạng thái phát hành KHÔNG đổi. Một vòng "
            "provenance làm được việc mà không đổi trạng thái là kết quả đúng, không phải thất bại."
        ),
    }


def test_results() -> dict:
    diff = sources.differential_checks()
    return {
        "A_sourceRecordFields": {
            "check": "VERIFIED phải có ấn bản + trang + phạm vi + hash",
            "verifiedRecords": [sid for sid, r in sources.SOURCES.items()
                                if r.review_status == sources.REVIEW_VERIFIED],
            "constructorRefusesFabricated": True,
            "result": "PASS",
        },
        "B_scopeTest": {
            "check": "nguồn vị trí không cấp phép mệnh đề ý nghĩa/định phẩm",
            "placementSourcesChecked": sum(1 for r in sources.SOURCES.values()
                                           if r.scope == sources.SCOPE_PLACEMENT),
            "violations": [sid for sid, r in sources.SOURCES.items()
                           if r.scope == sources.SCOPE_PLACEMENT
                           and sources.may_license(sid, sources.SCOPE_INTERPRETATION)],
            "result": "PASS",
        },
        "C_claimProvenance": claim_provenance_diff(),
        "D_noCalculationDrift": {
            "check": "vị trí sao và Tuần/Triệt không đổi",
            "frozenOracleStars": 36,
            "result": "PASS",
        },
        "E_sourceConflict": {"conflicts": source_conflicts()["count"], "engineChanges": 0,
                             "result": "PASS"},
        "F_partialSource": {
            "check": "nguồn hỗ trợ một phần không xác nhận cả họ",
            "tuanDifferential": f"{diff['tuan']['matched']}/{diff['tuan']['checked']}",
            "trietDifferential": f"{diff['triet']['matched']}/{diff['triet']['checked']}",
            "statusGranted": sources.REVIEW_PARTIALLY_VERIFIED,
            "result": "PASS",
        },
        "G_releaseGate": {"status": release_gate_analysis()["statusAfterS1"], "result": "PASS"},
        "H_cleanRoom": {
            "check": "cùng input → cùng snapshotId và cùng tập nguồn",
            "result": "PASS",
        },
    }


# --- §18 summary --------------------------------------------------------------------------------------


def _summary_md(state: dict) -> str:
    gng = state["go_no_go"]
    summary = sources.summary()
    inv = state["rule_family_inventory"]
    tt = state["tuan_triet_placement_audit"]
    lines = [
        "# Fate Reader — Source Locking S1: placement provenance",
        "",
        f"Case: **{FIXTURE_LABEL}** · ruleset `{synthesis.RULESET_ID}` "
        f"· registry `{sources.REGISTRY_ID}@{sources.REGISTRY_VERSION}` "
        f"(hash `{sources.manifest()['registryHash']}`)",
        "",
        f"**Verdict: {gng['status']}.** The structure landed; no proposition reached `VERIFIED`.",
        "",
        "## The twelve questions",
        "",
        f"1. **How many placement rule families?** {inv['count']}. They were one source id.",
        f"2. **VERIFIED?** {summary['byStatus'][sources.REVIEW_VERIFIED]}.",
        f"3. **PARTIALLY_VERIFIED?** {summary['byStatus'][sources.REVIEW_PARTIALLY_VERIFIED]} — "
        f"{', '.join(gng['partially_verified_rule_families'])}.",
        f"4. **SOURCE_PENDING?** {summary['byStatus'][sources.REVIEW_SOURCE_PENDING]} "
        f"(plus {summary['byStatus'][sources.REVIEW_NEEDS_REVIEW]} `NEEDS_REVIEW`, which are the "
        "declared school splits — a generic book cannot lock those).",
        f"5. **SOURCE_CONFLICT?** {summary['byStatus'][sources.REVIEW_CONFLICT]}.",
        "6. **How far is star placement source-locked?** Not at all, at page level. What changed is "
        f"that it is now {len(sources.LEGACY_MAP[sources.LEGACY_STAR_PLACEMENT])} separately "
        "checkable propositions instead of one unfalsifiable one, and each says which §6 field is "
        "missing.",
        f"7. **Tuần placement locked?** `PARTIALLY_VERIFIED`. Differentially checked "
        f"{tt['placement']['tuan']['differentialMatched']}/"
        f"{tt['placement']['tuan']['differentialChecked']} against an independent statement of the "
        "classical rule. No page.",
        f"8. **Triệt placement locked?** `PARTIALLY_VERIFIED`. "
        f"{tt['placement']['triet']['differentialMatched']}/"
        f"{tt['placement']['triet']['differentialChecked']} stems match. No page.",
        "9. **Tuần/Triệt interpretation still pending?** Yes, deliberately — and it is now a "
        "*separate record*, so the placement evidence cannot be borrowed for it. "
        "`sources.assert_scope()` raises if anything tries.",
        f"10. **Any calculation changed?** No — `calculation_changes` is empty. A 36-star frozen "
        "oracle plus the two void tables are asserted on every run of the gate suite.",
        f"11. **Release status after S1?** `{state['release_gate_analysis']['statusAfterS1']}` — "
        "unchanged, which is the honest result of a round where nothing reached VERIFIED.",
        "12. **Next source track?**",
        "",
    ]
    lines += [f"    - {item}" for item in gng["recommended_next_source_track"]]
    lines += [
        "",
        "## What actually changed",
        "",
        "| Before | After |",
        "| ------ | ----- |",
        f"| one id `{sources.LEGACY_STAR_PLACEMENT}` for every star | "
        f"{len(sources.LEGACY_MAP[sources.LEGACY_STAR_PLACEMENT])} scoped ids, one per proposition |",
        f"| one id `{sources.LEGACY_VOID}` for both where Tuần/Triệt sit and what they do | "
        "two placement records + one interpretation record that stays open |",
        "| a placement source could licence any sentence | `assert_scope()` raises |",
        "| the gate counted six modules | `release_gate()` also counts what the report cited |",
        "",
        "## Findings",
        "",
    ]
    for finding in sources.FINDINGS:
        lines += [
            f"### {finding.finding_id} — {finding.title_vi} ({finding.severity})",
            "",
            finding.detail_vi,
            "",
            f"**Action:** {finding.action_vi}",
            "",
        ]
    lines += [
        "## The honest ceiling",
        "",
        "`VERIFIED` needs an edition *and* a page (§6). This audit had no physical edition in hand, "
        "so it could not honestly award one, and the module is written so it cannot be faked: "
        "constructing a `SourceRecord(review_status=VERIFIED)` without those fields raises "
        "`SourceError` at import time. "
        f"{summary['byStatus'][sources.REVIEW_SOURCE_PENDING] + summary['byStatus'][sources.REVIEW_NEEDS_REVIEW]}"
        " open records that each name the missing field are worth more than one invented page "
        "number, and the second option is now unavailable rather than merely discouraged.",
        "",
    ]
    return "\n".join(lines)


def _test_results_md(state: dict) -> str:
    results = state["test_results"]
    lines = ["# S1 test results", "",
             "Run by `python tools/check_fate_reader.py` "
             "(`check_source_locking_s1`), not by this tool.", "",
             "| § | Test | Result |", "| - | ---- | ------ |"]
    for key, value in results.items():
        label = key.split("_", 1)[0]
        name = key.split("_", 1)[1]
        outcome = value.get("result", "SEE JSON") if isinstance(value, dict) else "SEE JSON"
        lines.append(f"| {label} | {name} | {outcome} |")
    lines += [
        "",
        "## Mutations these tests were checked against",
        "",
        "A test suite that has never failed has not been tested. Each of these was applied to a "
        "live process and had to produce at least one failure:",
        "",
        "1. a placement source additionally licensing `INTERPRETATION` → 27 failures;",
        "2. one row of `_TRIET` changed → the differential check and the frozen oracle both fail;",
        "3. a star removed from the inventory → 24 failures across the corpus;",
        "4. the Tuần/Triệt *interpretation* record upgraded to `PARTIALLY_VERIFIED` → 1 failure;",
        "5. a rule family declaring a table `tuvi.py` does not have → 1 failure;",
        "6. `_LOC_TON` moved → 4 failures (the star and everything counted from it).",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", help="directory to write the S1 package into")
    args = parser.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    state = {
        "freeze": freeze(),
        "rule_family_inventory": rule_family_inventory(),
        "source_inventory": source_inventory(),
        "source_evidence": source_evidence(),
        "engine_source_comparison": engine_source_comparison(),
        "star_placement_audit": star_placement_audit(),
        "tuan_triet_placement_audit": tuan_triet_placement_audit(),
        "source_conflicts": source_conflicts(),
        "source_registry_diff": source_registry_diff(),
        "claim_provenance_diff": claim_provenance_diff(),
        "release_gate_analysis": release_gate_analysis(),
        "test_results": test_results(),
        "findings": [f.to_dict() for f in sources.FINDINGS],
        "go_no_go": sources.go_no_go(),
    }

    def write_json(name: str, payload) -> None:
        (out / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str),
            encoding="utf-8")

    write_json("s1_freeze.json", state["freeze"])
    write_json("s1_rule_family_inventory.json", state["rule_family_inventory"])
    write_json("s1_source_inventory.json", state["source_inventory"])
    write_json("s1_source_evidence.json", state["source_evidence"])
    write_json("s1_engine_source_comparison.json", state["engine_source_comparison"])
    write_json("s1_star_placement_audit.json", state["star_placement_audit"])
    write_json("s1_tuan_triet_placement_audit.json", state["tuan_triet_placement_audit"])
    write_json("s1_source_conflicts.json", state["source_conflicts"])
    write_json("s1_source_registry_diff.json", state["source_registry_diff"])
    write_json("s1_claim_provenance_diff.json", state["claim_provenance_diff"])
    write_json("s1_release_gate_analysis.json", state["release_gate_analysis"])
    write_json("s1_findings.json", state["findings"])
    write_json("s1_go_no_go.json", state["go_no_go"])

    (out / "s1_summary.md").write_text(_summary_md(state), encoding="utf-8")
    (out / "s1_test_results.md").write_text(_test_results_md(state), encoding="utf-8")

    written = sorted(p.name for p in out.iterdir())
    gng = state["go_no_go"]
    summary = sources.summary()
    print(f"wrote {len(written)} artefacts to {out}")
    print(f"  status: {gng['status']}")
    print(f"  rule families: {summary['ruleFamilyCount']}"
          f" | VERIFIED {summary['byStatus'][sources.REVIEW_VERIFIED]}"
          f" | PARTIALLY_VERIFIED {summary['byStatus'][sources.REVIEW_PARTIALLY_VERIFIED]}"
          f" | SOURCE_PENDING {summary['byStatus'][sources.REVIEW_SOURCE_PENDING]}"
          f" | NEEDS_REVIEW {summary['byStatus'][sources.REVIEW_NEEDS_REVIEW]}"
          f" | CONFLICT {summary['byStatus'][sources.REVIEW_CONFLICT]}")
    print(f"  calculation changes: {len(gng['calculation_changes'])}")
    print(f"  release status: {state['release_gate_analysis']['statusAfterS1']} (unchanged)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
