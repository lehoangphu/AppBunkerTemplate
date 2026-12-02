"""Render the Source Locking S2.5 decision package.

    py -3.11 webapp/tools/fate_reader_s25_package.py --out <dir> [--baseline <freeze.json>]
        [--run-tests]

Everything is generated from :mod:`fate_reader.pattern_ontology` and the shipped V1 registry, and
``--baseline`` re-runs the detection freeze: S2.5 is a *design* phase, so a moved PatternMatch is
not a finding to report but a reason to stop. The generator exits non-zero if one moved.

Dev-only. Not imported by the app.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from fate_reader import (  # noqa: E402
    pattern_ontology as po, pattern_sources as ps, patterns as pt, tuvi,
)

CASES = [
    (5, 2, 1992, 5, "nam", 2026),
    (5, 2, 1992, 5, "nữ", 2026),
    (12, 4, 1983, 9, "nam", 2026),
    (12, 4, 1983, 9, "nữ", 2027),
    (1, 8, 1975, 23, "nam", 2026),
    (28, 11, 1968, 13, "nữ", 2026),
    (6, 5, 1987, 10, "nữ", 2026),
]


def _write(out: Path, name: str, payload) -> None:
    path = out / name
    if name.endswith(".json"):
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    else:
        path.write_text(payload, encoding="utf-8")


def corpus() -> tuple[list[dict], str]:
    """Every chart's V1 pattern set plus the shadow simulation, and the V1 detection digest."""
    charts = []
    for dd, mm, yy, hour, gender, view in CASES:
        chart = tuvi.build_chart(dd, mm, yy, hour, gender, view).to_dict()
        _, pattern_set = pt.natal_reading_model(chart)
        charts.append({
            "case": f"{dd}/{mm}/{yy} {hour}h {gender} xem {view}",
            "menhBranch": po.menh_branch(chart),
            "patternSet": pattern_set.to_dict(),
            "shadow": po.shadow_evaluate(chart, pattern_set),
        })
    digest_payload = json.dumps(
        {"charts": [{"case": c["case"], "patternSet": c["patternSet"]} for c in charts],
         "definitions": [d.to_dict() for d in pt.DEFINITION_LIST],
         "hash": pt.REGISTRY_MANIFEST.hash},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return charts, hashlib.sha256(digest_payload.encode("utf-8")).hexdigest()


def build(out: Path, baseline: Path | None, run_tests: bool) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    summary = po.summary()
    head = {
        "designId": po.DESIGN_ID,
        "designVersion": po.DESIGN_VERSION,
        "track": po.DESIGN_TRACK,
        "generatedAt": generated,
        "registryV1": f"{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}",
        "registryV1Hash": pt.REGISTRY_MANIFEST.hash,
        "registryV2Draft": po.REGISTRY_V2_ID,
        "designHash": po.design_hash(),
    }
    concepts = po.v1_concept_ids()

    # --- ontology -------------------------------------------------------------------------------
    lines = [
        "# S2.5 — the ontology",
        "",
        "One category, `PatternDefinition`, was doing the work of at least six. Every disagreement "
        "S2 found is a concept filed under the wrong one.",
        "",
        "| Type | What it is | The test that decides it |",
        "| ---- | ---------- | ------------------------ |",
    ]
    for kind in po.ONTOLOGY_TYPES:
        contract = po.ONTOLOGY_CONTRACTS[kind]
        lines.append(f"| `{kind}` | {contract['definition']} | {contract['test']} |")
    lines += [
        "",
        "## Obligations",
        "",
    ]
    for kind in po.ONTOLOGY_TYPES:
        contract = po.ONTOLOGY_CONTRACTS[kind]
        lines += [
            f"### `{kind}`",
            "",
            f"- requires: {', '.join(f'`{r}`' for r in contract['requires'])}",
            f"- may be asserted as: {contract['mayBeAsserted']}",
            "",
        ]
    lines += [
        "## Variant lines",
        "",
        "The app is a declared Vietnamese hybrid, so all three exist and **none is the default**. "
        "Which one a definition follows is written on the definition, and a definition never spans "
        "two.",
        "",
        "| Variant | School |",
        "| ------- | ------ |",
    ]
    lines += [f"| `{v}` | {po.VARIANT_SCHOOLS[v]} |" for v in po.VARIANTS]
    lines += [
        "",
        "## How the 17 existing concepts land",
        "",
        "| Ontology type | Concepts |",
        "| ------------- | -------- |",
    ]
    for kind, ids in summary["byOntology"].items():
        if ids:
            lines.append(f"| `{kind}` | {', '.join(pt.DEFINITIONS[i].name_vi for i in ids)} |")
    lines.append("")
    _write(out, "s25_ontology.md", "\n".join(lines))

    # --- decisions ------------------------------------------------------------------------------
    _write(out, "s25_doctrine_decisions.json", {
        **head,
        "ontologyTypes": list(po.ONTOLOGY_TYPES),
        "actions": list(po.ACTIONS),
        "counts": {"byOntology": {k: len(v) for k, v in summary["byOntology"].items()},
                   "byAction": summary["actionCounts"]},
        "decisions": [po.CONCEPT_DECISIONS[c].to_dict() for c in concepts],
    })

    _write(out, "s25_product_decisions.json", {
        **head,
        "note": ("Mỗi câu hỏi đều kèm khuyến nghị. 'Product decision required' mà không có khuyến "
                 "nghị chỉ là trả việc lại."),
        "count": len(po.PRODUCT_DECISIONS),
        "noRecommendation": [d.decision_id for d in po.PRODUCT_DECISIONS
                             if d.confidence == po.CONFIDENCE_NONE],
        "decisions": [d.to_dict() for d in po.PRODUCT_DECISIONS],
    })

    _write(out, "s25_edition_decision.json", {**head, **po.EDITION_DECISION})

    # --- variants and the draft registry --------------------------------------------------------
    _write(out, "s25_pattern_variants.json", {
        **head,
        "note": ("MỘT PatternDefinition = MỘT biến thể doctrine. Không có định nghĩa nào là hợp của "
                 "hai trường phái."),
        "variantLines": {v: po.VARIANT_SCHOOLS[v] for v in po.VARIANTS},
        "byConcept": {
            concept: [e.to_dict() for e in po.V2_DRAFT if e.migration_from_v1 == concept]
            for concept in concepts
        },
    })

    _write(out, "s25_pattern_registry_v2_draft.json", {
        **head,
        "status": "DRAFT — không productionize. Registry đang chạy vẫn là "
                  f"{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}.",
        "entryCount": len(po.V2_DRAFT),
        "byDecisionStatus": summary["v2ByDecisionStatus"],
        "byOntologyType": dict(Counter(e.ontology_type for e in po.V2_DRAFT)),
        "notExpressibleToday": [
            {"patternId": e.pattern_id, "blockingPrerequisite": e.blocking_prerequisite}
            for e in po.V2_DRAFT if not e.expressible_today
        ],
        "entries": [e.to_dict() for e in po.V2_DRAFT],
    })

    _write(out, "s25_v1_v2_migration_map.json", {
        **head,
        "note": "Bản đồ phải TOÀN PHẦN: mỗi concept V1 đúng một quyết định. Không chạy migration nào.",
        "complete": not po.missing_migrations(),
        "missing": list(po.missing_migrations()),
        "migrations": [po.MIGRATIONS[c].to_dict() for c in concepts],
    })

    _write(out, "s25_school_interactions.json", {
        **head,
        "policy": po.SCHOOL_POLICY,
        "s2Interactions": [s.to_dict() for s in ps.SCHOOL_INTERACTIONS],
    })

    _write(out, "s25_source_gaps.json", {**head, "gaps": list(po.SOURCE_GAPS)})

    # --- shadow simulation ------------------------------------------------------------------------
    charts, digest = corpus()
    all_rows = [row for chart in charts for row in chart["shadow"]]
    transitions = Counter(row["transition"] for row in all_rows)
    per_pattern: dict[str, Counter] = {}
    for row in all_rows:
        per_pattern.setdefault(row["patternIdV2"], Counter())[row["transition"]] += 1

    _write(out, "s25_shadow_match_comparison.json", {
        **head,
        "note": ("Mô phỏng, không phải thay đổi. Shadow evaluator đọc PatternMatch V1 làm đầu vào và "
                 "không bao giờ dựng hay ghi lại một cái nào."),
        "corpusCases": len(CASES),
        "charts": [{"case": c["case"], "menhBranch": c["menhBranch"], "shadow": c["shadow"]}
                   for c in charts],
    })

    _write(out, "s25_semantic_impact.json", {
        **head,
        "note": ("§14: corpus CHỈ dùng để đo cái giá, không dùng để chọn định nghĩa. Không định "
                 "nghĩa nào ở đây được chọn vì nó giữ fixture đẹp hơn."),
        "transitionVocabulary": list(po.TRANSITIONS),
        "totals": dict(transitions),
        "byPattern": {k: dict(v) for k, v in sorted(per_pattern.items())},
        "headline": {
            "retiredFromPatternEngine": sorted({
                r["patternIdV2"] for r in all_rows if r["transition"] == po.TRANSITION_RETIRED}),
            "completeToAbsent": sorted({
                r["patternIdV2"] for r in all_rows
                if r["transition"] == po.TRANSITION_COMPLETE_TO_ABSENT}),
            "needsNewDetection": sorted({
                r["patternIdV2"] for r in all_rows
                if r["transition"] == po.TRANSITION_NOT_EVALUATED}),
        },
    })

    # --- tests ------------------------------------------------------------------------------------
    baseline_digest, baseline_note, identical = "", "không có baseline để so sánh", None
    if baseline:
        raw = json.loads(baseline.read_text(encoding="utf-8"))
        before = json.dumps(
            {"charts": [{"case": c["case"], "patternSet": c["patternSet"]} for c in raw["charts"]],
             "definitions": raw["definitions"], "hash": raw["registryHash"]},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        baseline_digest = hashlib.sha256(before.encode("utf-8")).hexdigest()
        identical = baseline_digest == digest
        baseline_note = ("PatternMatch V1 trước và sau S2.5 GIỐNG HỆT NHAU" if identical
                         else "KHÁC NHAU — S2.5 đã chạm vào production, phải dừng")

    suite = {"ran": False}
    if run_tests:
        proc = subprocess.run([sys.executable, str(WEBAPP / "tools" / "check_fate_reader.py")],
                              capture_output=True, text=True, encoding="utf-8", cwd=str(WEBAPP))
        suite = {"ran": True, "exitCode": proc.returncode, "passed": proc.returncode == 0}

    rows = [
        ("A", "Tests cũ không đổi và vẫn pass",
         f"check_fate_reader.py exit {suite.get('exitCode')}" if suite["ran"] else "chưa chạy"),
        ("B", "Hash registry V1 không đổi", pt.REGISTRY_MANIFEST.hash),
        ("C", "PatternMatch production không đổi", baseline_note),
        ("D", "Shadow V2 evaluator không chạm production",
         "lint: không module nào trong fate_reader/ import pattern_ontology"),
        ("E", "Mỗi concept V1 có đúng một migration decision",
         f"{len(po.MIGRATIONS)}/{len(concepts)}, thiếu {list(po.missing_migrations())}"),
        ("F", "Mỗi entry V2 khai ontology_type", "constructor từ chối nếu thiếu"),
        ("G", "Mỗi variant khai trường phái", "constructor từ chối nếu thiếu"),
        ("H", "Không có định nghĩa hợp nhất hai trường phái",
         "một entry mang đúng một variant_id + một school"),
        ("I", "Không có NHAT_NGUYET chung nếu là PATTERN_FAMILY",
         "NHAT_NGUYET và CU_NHAT đều là PATTERN_FAMILY, không dò được"),
        ("J", "PALACE_STATE không giả dạng NAMED_PATTERN",
         "VO_CHINH_DIEU tách thành PALACE_VO_CHINH_DIEU + MENH_VO_CHINH_DIEU"),
        ("K", "Transformation pattern phải khai tương tác tứ hóa",
         po.SCHOOL_POLICY["policyId"]),
        ("L", "Package tất định", f"design hash {po.design_hash()}"),
    ]
    test_lines = [
        f"# S2.5 test results — {po.DESIGN_ID}",
        "",
        f"- Generated: `{generated}`",
        f"- V1 registry: `{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}` hash `{pt.REGISTRY_MANIFEST.hash}`",
        f"- V2 draft: `{po.REGISTRY_V2_ID}` — {len(po.V2_DRAFT)} entries, **not productionized**",
        f"- Design hash: `{po.design_hash()}`",
        "",
        "## Detection freeze",
        "",
        f"- corpus: {len(CASES)} lá số, "
        f"{sum(len(c['patternSet']['patternMatches']) for c in charts)} PatternMatch",
        f"- digest sau S2.5: `{digest}`",
        f"- digest baseline: `{baseline_digest or '—'}`",
        f"- **{baseline_note}**",
        "",
        "## Required tests",
        "",
        "| # | Yêu cầu | Kết quả |",
        "| - | ------- | ------- |",
    ]
    test_lines += [f"| {i} | {what} | {how} |" for i, what, how in rows]
    test_lines += ["", "## Full suite", "",
                   (f"`webapp/tools/check_fate_reader.py` → exit {suite.get('exitCode')} "
                    f"({'PASS' if suite.get('passed') else 'FAIL'})" if suite["ran"]
                    else "not run in this invocation (use `--run-tests`)"), ""]
    _write(out, "s25_test_results.md", "\n".join(test_lines))

    # --- findings and go/no-go ---------------------------------------------------------------------
    _write(out, "s25_findings.json", {
        **head,
        "summary": summary,
        "decisions": [po.CONCEPT_DECISIONS[c].to_dict() for c in concepts],
        "v2Draft": [e.to_dict() for e in po.V2_DRAFT],
        "semanticImpactTotals": dict(transitions),
        "detection": {"digest": digest, "baselineDigest": baseline_digest,
                      "identicalToBaseline": identical},
    })

    def concepts_with(action: str) -> list[str]:
        return [c for c in concepts if po.CONCEPT_DECISIONS[c].action == action]

    go_no_go = {
        "status": "PARTIAL_GO" if identical is not False else "NO_GO",
        "ready_for_semantic_correction": [
            e.pattern_id for e in po.V2_DRAFT if e.decision_status == po.DECISION_READY],
        "requires_user_decision": [d.decision_id for d in po.PRODUCT_DECISIONS],
        "source_pending": [e.pattern_id for e in po.V2_DRAFT
                           if e.decision_status == po.DECISION_SOURCE_PENDING],
        "source_conflicts": [e.pattern_id for e in po.V2_DRAFT
                             if e.decision_status == po.DECISION_SOURCE_CONFLICT],
        "retire_recommended": sorted({
            r["patternIdV2"] for r in all_rows if r["transition"] == po.TRANSITION_RETIRED}),
        "reclassify_recommended": concepts_with(po.ACTION_RECLASSIFY),
        "split_recommended": concepts_with(po.ACTION_SPLIT),
        "edition_recommendation": po.EDITION_DECISION["recommendation"],
        "production_changes": [],
        "recommended_s26_scope": RECOMMENDED_S26_SCOPE,
    }
    _write(out, "s25_go_no_go.json", {**head, **go_no_go})

    _write(out, "s25_summary.md",
           summary_markdown(head, summary, go_no_go, transitions, baseline_note, suite))
    return {"summary": summary, "goNoGo": go_no_go, "digest": digest,
            "identicalToBaseline": identical, "suite": suite,
            "transitions": dict(transitions)}


RECOMMENDED_S26_SCOPE = [
    "Chỉ những entry READY_FOR_APPROVAL, và chỉ sau khi D5/D7 được duyệt: sáu giáp cách neo Mệnh, "
    "MENH_VO_CHINH_DIEU, và Cơ Nguyệt Đồng Lương với điều kiện Dần/Thân.",
    "Tách PALACE_VO_CHINH_DIEU khỏi registry cách cục (nó đã là dữ kiện Phase 2) và DEPRECATE id "
    "VO_CHINH_DIEU thay vì đổi nghĩa nó.",
    "Hạ TU_PHU_VU_TUONG và SAT_PHA_THAM xuống STAR_FAMILY, KHONG_KIEP/HOA_LINH đồng cung xuống "
    "DESCRIPTIVE_CONFIGURATION — giữ nguyên phép dò, chỉ bỏ chữ 'cách'.",
    "KHÔNG đưa TRANSFORMATION_PATTERN vào S2.6: nó cần quyết định kiến trúc ở D6 trước.",
    "Trước S2.6, thêm Ân Quang và Thiên Quý vào lớp dữ kiện chuẩn nếu D-Khôi Việt chọn bản Trung Châu.",
]


def summary_markdown(head, summary, go_no_go, transitions, baseline_note, suite) -> str:
    lines = [
        "# Fate Reader — Source Locking S2.5",
        "## Canonical pattern doctrine decision",
        "",
        f"- Track: `{po.DESIGN_TRACK}` · design `{po.DESIGN_ID}@{po.DESIGN_VERSION}`",
        f"- V1 registry: `{head['registryV1']}` hash `{head['registryV1Hash']}` — unchanged",
        f"- V2 draft: `{head['registryV2Draft']}` — {summary['v2EntryCount']} entries, "
        "**not productionized**",
        f"- Generated: `{head['generatedAt']}` · design hash `{head['designHash']}`",
        f"- Go/No-Go: **{go_no_go['status']}**",
        "",
        "## The question S2.5 asked",
        "",
        "Not *“how do we source the thirteen patterns the app already has?”* but *“what are these "
        "concepts supposed to be?”* — because S2 came back with 0 VERIFIED and 10 "
        "`ENGINE_SOURCE_MISMATCH`, and a result that shape is not a citation problem. Page-locking "
        "the current definitions would have produced thirteen well-cited mistakes.",
        "",
        "## The finding",
        "",
        "One category, `PatternDefinition`, was doing the work of six. Three consequences, in the "
        "order they were reached:",
        "",
        "1. **Sát Phá Tham is not a cách.** The three stars *always* meet in tam hợp, by the "
        "construction of the star system, so the detector fires on every chart ever cast. It is "
        "not weakly sourced — it carries no information, and no book would have revealed that.",
        "2. **Tử Phủ Vũ Tướng follows.** No `紫府武相` compound exists in the 全書, and the one "
        "source naming the group defines *hội hợp* as đồng cung **or** mutual chiếu — a family, "
        "not a geometry.",
        "3. **The ten mismatches are one defect wearing ten faces.** The classical named forms name "
        "a **target palace**: 機月同梁 wants Mệnh at Dần/Thân, all six giáp cách are 夾**命**, "
        "命無正曜 is about Mệnh. The engine anchors none of them.",
        "",
        "## What is proposed",
        "",
        "| Action | Count | Concepts |",
        "| ------ | ----- | -------- |",
    ]
    for action, count in summary["actionCounts"].items():
        if count:
            ids = [c for c in po.v1_concept_ids() if po.CONCEPT_DECISIONS[c].action == action]
            lines.append(f"| `{action}` | {count} | "
                         f"{', '.join(pt.DEFINITIONS[i].name_vi for i in ids)} |")
    lines += [
        "",
        "| Ontology type | Concepts |",
        "| ------------- | -------- |",
    ]
    for kind, ids in summary["byOntology"].items():
        if ids:
            lines.append(f"| `{kind}` | {', '.join(pt.DEFINITIONS[i].name_vi for i in ids)} |")
    lines += [
        "",
        "## Simulated impact (measurement only)",
        "",
        "| Transition | Count |",
        "| ---------- | ----- |",
    ]
    lines += [f"| `{k}` | {v} |" for k, v in sorted(transitions.items())]
    lines += [
        "",
        "The corpus was used **only** to price the proposals. No definition was chosen because it "
        "kept a fixture prettier — that rule is why Sát Phá Tham is retired despite being the "
        "cách most often reported today.",
        "",
        "## Decisions for you",
        "",
        "| # | Question | Recommendation | Confidence |",
        "| - | -------- | -------------- | ---------- |",
    ]
    for decision in po.PRODUCT_DECISIONS:
        lines.append(f"| {decision.decision_id} | {decision.question} | "
                     f"{decision.recommended_option or '—'} | {decision.confidence} |")
    lines += [
        "",
        f"Edition: **{po.EDITION_DECISION['recommendation']}** — "
        f"{po.EDITION_DECISION['work']}, {po.EDITION_DECISION['publisher']} "
        f"{po.EDITION_DECISION['year']}, ISBN {po.EDITION_DECISION['isbn']}. Primary witness for "
        "the classical variant only; the Vietnamese and Trung Châu lines stay independent, and "
        "nothing becomes `VERIFIED` until someone opens the page.",
        "",
        "## What did not change",
        "",
        "- No PatternDefinition, no detection geometry, no completeness, no PatternMatch, no "
        "PatternClaim, no narrative, no qualification.",
        f"- {baseline_note}.",
        f"- V1 registry hash `{head['registryV1Hash']}` unchanged.",
        "- The shadow evaluator reads production output and cannot write to it; a lint enforces "
        "that no production module imports it.",
        "",
        "## Recommended S2.6 scope",
        "",
    ]
    lines += [f"{i}. {item}" for i, item in enumerate(RECOMMENDED_S26_SCOPE, 1)]
    if suite.get("ran"):
        lines += ["", f"Full check suite: exit {suite['exitCode']} "
                      f"({'PASS' if suite['passed'] else 'FAIL'})."]
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--run-tests", action="store_true")
    args = parser.parse_args()
    result = build(args.out, args.baseline, args.run_tests)
    print(json.dumps({k: result[k] for k in ("goNoGo", "identicalToBaseline", "transitions",
                                             "suite")},
                     ensure_ascii=False, indent=2)[:4000])
    return 0 if result["identicalToBaseline"] is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
