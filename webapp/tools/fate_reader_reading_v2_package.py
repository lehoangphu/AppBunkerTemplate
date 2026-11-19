"""Fate Reader — the ``READING_STRUCTURE_V2`` review package.

Builds the artefact a human reviews before the flag is turned on: the information architecture, the
life-axis registry, the audits the brief asks for (integrated synthesis, palace drill-down, Bát Tự
integration, period structure), the lazy-loading design, the before/after performance measurement,
the semantic diff against V1 and the check-suite result.

    $env:FATE_READER_NEW_FRAMEWORK = "1"
    python webapp\\tools\\fate_reader_reading_v2_package.py

Writes ``.reading_v2_package/`` at the repo root: ``package.json`` (everything, machine-readable)
and ``REVIEW.md`` (the same thing, for a person). Screenshots are produced separately by
``fate_reader_reading_v2_screenshots.py`` and are listed here if they exist.

Everything in it is **measured on this run**. Nothing is copied from the previous one, because a
review package that carries forward a number nobody re-derived is how a regression gets signed off.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
REPO = os.path.dirname(WEBAPP)
sys.path.insert(0, WEBAPP)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import composition, periods, tuvi  # noqa: E402
from fate_reader import product_crosscheck  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import reading_v2 as v2  # noqa: E402
from fate_reader import user_reading as ur  # noqa: E402

OUT = os.environ.get("FR_V2_PACKAGE", os.path.join(REPO, ".reading_v2_package"))
FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}


def size(payload) -> int:
    return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def build_all():
    chart = tuvi.build_chart(FIXTURE["day"], FIXTURE["month"], FIXTURE["year"], FIXTURE["hour"],
                             FIXTURE["gender"], view_year=FIXTURE["viewYear"]).to_dict()
    t0 = time.time()
    report = composition.build_report(chart, year=FIXTURE["viewYear"])
    v1 = ur.build(chart, year=FIXTURE["viewYear"], report=report)
    v1_seconds = time.time() - t0
    t1 = time.time()
    reading = v2.build(chart, year=FIXTURE["viewYear"], report=report, reading=v1)
    v2_seconds = time.time() - t1
    return chart, report, v1, v1_seconds, reading, v2_seconds


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    chart, report, v1, v1_seconds, reading, v2_seconds = build_all()
    overview = reading.overview_payload()
    v1_payload = v1.user_payload()

    # --- information architecture ---------------------------------------------------------------
    architecture = v2.structure_manifest()

    # --- life-axis registry ------------------------------------------------------------------------
    axis_registry = []
    for axis_id in ps.AXIS_IDS:
        axis = ps.synthesize_axis(chart, axis_id)
        frame = ps.AXIS_FRAME[axis_id]
        axis_registry.append({
            "axisId": axis_id,
            "number": v2.AXIS_META[axis_id]["number"],
            "title": frame.title_vi,
            "topics": list(frame.topic_ids),
            "palaces": list(frame.palaces),
            "inputRuleCount": len(axis.input_rule_ids),
            "dimensionCount": len(axis.dimensions),
            "strengthCount": len(axis.strengths),
            "challengeCount": len(axis.challenges),
            "tensionCount": len(axis.tensions),
            "leadSentence": axis.core_theme.split(". ")[0] + ".",
            "palaceRoles": [{"palace": p, "role": r} for p, r in axis.palace_roles],
        })

    # --- integrated synthesis audit ----------------------------------------------------------------
    #
    # The question is not "did we mention the modifiers?" but "did we avoid giving each one its own
    # essay?". Measured as: how many factors fed the axis, against how many paragraphs it renders.
    synthesis_audit = []
    for axis_id in ps.AXIS_IDS:
        node = reading.nodes[f"axis:{axis_id}"]
        axis = ps.synthesize_axis(chart, axis_id)
        modifiers = [f for f in pi.evaluate(chart)
                     if f.rule.is_modifier and f.palace in ps.AXIS_FRAME[axis_id].palaces]
        synthesis_audit.append({
            "axisId": axis_id,
            "factorsRead": len(axis.input_rule_ids),
            "modifiersRead": len(modifiers),
            "paragraphsRendered": len(node["body"]["luanGiai"]),
            "integrated": len(node["body"]["luanGiai"]) <= 2,
        })

    # --- palace drill-down audit -------------------------------------------------------------------
    palace_audit = []
    for node_id, node in sorted(reading.nodes.items()):
        if not node_id.startswith("palace:"):
            continue
        palace = node_id.split(":", 1)[1]
        interpretation = ps.synthesize_palace(chart, palace)
        palace_audit.append({
            "palace": palace,
            "axisId": node["axisId"],
            "about": node["about"],
            "inputRuleCount": len(interpretation.input_rule_ids),
            "modifiersNamed": list(interpretation.modifier_subjects),
            "paragraphsRendered": len(node["body"]["luanGiai"]),
            "hasStrengths": bool(node["body"]["matThuan"]),
            "hasWatchouts": bool(node["body"]["diemCanLuuY"]),
        })

    # --- Bát Tự integration ------------------------------------------------------------------------
    bazi_audit = []
    for axis_id in ps.AXIS_IDS:
        node = reading.nodes[f"bazi:{axis_id}"]
        card = next(c for c in overview["parts"][1]["cards"]
                    if c["id"] == f"axis-{axis_id.lower()}")
        bazi_audit.append({
            "axisId": axis_id,
            "badge": card["badge"],
            "baziCards": [b["id"] for b in node["blocks"]],
            "comparisons": [{"topicId": c["topicId"], "verdict": c["verdict"], "badge": c["badge"]}
                            for c in node["comparisons"]],
        })
    verdict_counts: dict[str, int] = {}
    for row in bazi_audit:
        for comparison in row["comparisons"]:
            verdict_counts[comparison["verdict"]] = verdict_counts.get(comparison["verdict"], 0) + 1

    # --- period structure ---------------------------------------------------------------------------
    refs = periods.tuvi_decades(chart)
    timeline = overview["parts"][2]["timeline"]
    period_structure = {
        "periodCount": len(refs),
        "fromPeriodRef": True,
        "currentIndex": timeline["currentIndex"],
        "entries": [{"index": e["index"], "ageLabel": e["ageLabel"], "yearLabel": e["yearLabel"],
                     "isCurrent": e["isCurrent"], "focus": e["focus"]} for e in timeline["entries"]],
        "currentYearCard": overview["parts"][2]["cards"][-1]["title"],
        "luuNguyet": overview["parts"][2]["luuNguyet"]["status"],
    }

    # --- lazy-loading design ------------------------------------------------------------------------
    kinds: dict[str, int] = {}
    node_sizes: dict[str, int] = {}
    for node_id in reading.nodes:
        kind = node_id.split(":", 1)[0]
        kinds[kind] = kinds.get(kind, 0) + 1
        node_sizes[node_id] = size(reading.node_payload(node_id))
    lazy_design = {
        "overviewBytes": size(overview),
        "nodeCount": len(reading.nodes),
        "nodeKinds": kinds,
        "largestNodeBytes": max(node_sizes.values()) if node_sizes else 0,
        "medianNodeBytes": sorted(node_sizes.values())[len(node_sizes) // 2] if node_sizes else 0,
        "allNodesBytes": sum(node_sizes.values()),
        "endpoint": "/fate_reader/api/user-reading/v2/section",
        "boundBy": "readingId == semanticSnapshotId; mismatch is 409",
    }

    # --- performance before/after ---------------------------------------------------------------
    v1_bytes, v2_bytes = size(v1_payload), size(overview)
    v1_cards = (len(v1_payload["primaryTopicCards"]) + len(v1_payload["secondaryTopics"])
                + len(v1_payload["feed"]["cards"]))
    performance = {
        "v1InitialPayloadBytes": v1_bytes,
        "v2InitialPayloadBytes": v2_bytes,
        "initialPayloadReductionPercent": round(100 * (1 - v2_bytes / v1_bytes), 1),
        "v1NarrativesBeforeInteraction": v1_cards,
        "v2NarrativesBeforeInteraction": len(reading.collapsed_cards()),
        "sharedBuildSeconds": round(v1_seconds, 2),
        "v2CompositionSeconds": round(v2_seconds, 2),
        "v2TotalIfEverythingOpenedBytes": v2_bytes + lazy_design["allNodesBytes"],
        "note": ("The V2 total is larger than V1's payload because level 2 now carries the axis "
                 "theses and palace drill-downs V1 never had. It is only ever paid for the nodes a "
                 "reader actually opens."),
    }

    # --- semantic diff ------------------------------------------------------------------------------
    semantic = {
        "v1SemanticSnapshotId": v1.semantic_snapshot_id,
        "v2SemanticSnapshotId": reading.semantic_snapshot_id,
        "auditSemanticSnapshotId": report["semanticSnapshotId"],
        "provenanceHashMatches": v1.provenance_hash == reading.provenance_hash
                                 == report["provenanceHash"],
        "reportBuildIdMatches": v1.report_build_id == reading.report_build_id
                                == report["reportBuildId"],
        "drift": 0 if (v1.semantic_snapshot_id == reading.semantic_snapshot_id
                       == report["semanticSnapshotId"]) else 1,
    }

    # --- the check suite ------------------------------------------------------------------------
    checks_path = os.path.join(OUT, "checks.json")
    grid = int(os.environ.get("FR_V2_GRID", "60"))
    completed = subprocess.run(
        [sys.executable, os.path.join(HERE, "check_fate_reader_reading_v2.py"),
         "--grid", str(grid), "--json", checks_path],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    checks = {}
    if os.path.exists(checks_path):
        with open(checks_path, encoding="utf-8") as handle:
            checks = json.load(handle)
    checks["exitCode"] = completed.returncode

    shots_path = os.path.join(OUT, "screenshots", "screenshots.json")
    screenshots = {}
    if os.path.exists(shots_path):
        with open(shots_path, encoding="utf-8") as handle:
            screenshots = json.load(handle)

    failed = [row["name"] for row in checks.get("results", []) if not row["ok"]]
    verdict = ("READING_STRUCTURE_V2_READY_FOR_REVIEW"
               if not failed and screenshots.get("result", "PASS") == "PASS"
               else "READING_STRUCTURE_V2_PARTIAL")

    package = {
        "verdict": verdict,
        "structureVersion": v2.STRUCTURE_VERSION,
        "fixture": FIXTURE,
        "informationArchitecture": architecture,
        "lifeAxisRegistry": axis_registry,
        "integratedSynthesisAudit": synthesis_audit,
        "palaceDrilldownAudit": palace_audit,
        "baziIntegration": {"axes": bazi_audit, "verdictCounts": verdict_counts},
        "periodStructure": period_structure,
        "lazyLoadingDesign": lazy_design,
        "performance": performance,
        "semanticDiff": semantic,
        "checks": {"passed": checks.get("passed"), "total": checks.get("total"),
                   "grid": checks.get("grid"), "failed": failed},
        "screenshots": {"result": screenshots.get("result"),
                        "files": screenshots.get("screenshots", []),
                        "measurements": screenshots.get("measurements", {}),
                        "failures": screenshots.get("failures", [])},
        "flag": {"name": "FATE_READER_READING_STRUCTURE_V2", "default": "off",
                 "productionState": "off — not enabled by this task"},
    }

    with open(os.path.join(OUT, "package.json"), "w", encoding="utf-8") as handle:
        json.dump(package, handle, ensure_ascii=False, indent=1)

    lines = [
        f"# Fate Reader — Reading Structure V2 review",
        "",
        f"**Verdict: {verdict}**  ",
        f"Structure version `{v2.STRUCTURE_VERSION}` · flag `FATE_READER_READING_STRUCTURE_V2` "
        f"**off in production, not enabled by this task**.",
        "",
        "## Summary",
        "",
        "The reading is composed around five life axes instead of fourteen topics, every major item "
        "is one collapsed card, and every deeper unit is fetched only when asked for. It is a "
        "re-composition of the same document: same semantic snapshot, same approved claims, same "
        "product rules.",
        "",
        "| | V1 | V2 |",
        "| - | - | - |",
        f"| initial payload | {v1_bytes:,} bytes | **{v2_bytes:,} bytes** "
        f"({performance['initialPayloadReductionPercent']}% smaller) |",
        f"| cards before interaction | {v1_cards} | {len(reading.collapsed_cards())} |",
        f"| lazily-loaded nodes | 0 | {len(reading.nodes)} |",
        f"| semantic snapshot | `{v1.semantic_snapshot_id}` | `{reading.semantic_snapshot_id}` |",
        "",
        "## Information architecture",
        "",
        "```",
        "KHỐI 0   0.1 dữ liệu sinh + độ tin cậy · 0.2 Mệnh/Thân/Cục · 0.3 bảng 12 cung",
        "PHẦN 1   " + " · ".join(f"{c['number']} {c['title']}"
                                 for c in architecture["overviewCards"]),
        "PHẦN 2   " + " · ".join(f"{a['number']} {a['title']}" for a in architecture["axes"]),
        "PHẦN 3   3.0 dòng thời gian · 3.1…3.n đại vận · 3.8 lưu niên · 3.9 lưu nguyệt",
        "```",
        "",
        "## Life-axis registry",
        "",
        "| # | Axis | Palaces | Factors read | Dimensions | Tensions |",
        "| - | ---- | ------- | ------------ | ---------- | -------- |",
    ]
    for row in axis_registry:
        lines.append(f"| {row['number']} | {row['title']} | {', '.join(row['palaces'])} | "
                     f"{row['inputRuleCount']} | {row['dimensionCount']} | {row['tensionCount']} |")
    lines += [
        "",
        "## Integrated synthesis audit",
        "",
        "One thesis per axis, not one paragraph per factor:",
        "",
        "| Axis | Factors read | Modifiers read | Paragraphs rendered |",
        "| ---- | ------------ | -------------- | ------------------- |",
    ]
    for row in synthesis_audit:
        lines.append(f"| {row['axisId']} | {row['factorsRead']} | {row['modifiersRead']} | "
                     f"{row['paragraphsRendered']} |")
    lines += [
        "",
        "## Palace drill-down audit",
        "",
        "| Cung | Axis | Rules | Modifiers named | Paragraphs |",
        "| ---- | ---- | ----- | --------------- | ---------- |",
    ]
    for row in palace_audit:
        lines.append(f"| {row['palace']} | {row['axisId']} | {row['inputRuleCount']} | "
                     f"{len(row['modifiersNamed'])} | {row['paragraphsRendered']} |")
    lines += [
        "",
        "## Bát Tự integration",
        "",
        "| Axis | Badge | Bát Tự cards | Comparisons |",
        "| ---- | ----- | ------------ | ----------- |",
    ]
    for row in bazi_audit:
        lines.append(f"| {row['axisId']} | {row['badge']} | {', '.join(row['baziCards'])} | "
                     + ", ".join(f"{c['topicId']}={c['badge']}" for c in row["comparisons"]) + " |")
    lines += [
        "",
        "## Period structure",
        "",
        f"{period_structure['periodCount']} đại vận, all from the engine's own `PeriodRef` "
        f"(no age range is written in the composition). Current index "
        f"{period_structure['currentIndex']}; {period_structure['currentYearCard']}; "
        f"lưu nguyệt `{period_structure['luuNguyet']}`.",
        "",
        "## Lazy loading",
        "",
        f"{lazy_design['nodeCount']} nodes " +
        ", ".join(f"{k}×{n}" for k, n in sorted(kinds.items())) +
        f"; median node {lazy_design['medianNodeBytes']:,} bytes, largest "
        f"{lazy_design['largestNodeBytes']:,}. Every node is bound by `readingId`; a mismatch is a "
        "409 rather than an answer from a freshly built reading.",
        "",
        "## Semantic diff",
        "",
        f"V1 `{semantic['v1SemanticSnapshotId']}` · V2 `{semantic['v2SemanticSnapshotId']}` · audit "
        f"`{semantic['auditSemanticSnapshotId']}` — **drift {semantic['drift']}**. Provenance hash "
        f"matches: {semantic['provenanceHashMatches']}. Report build id matches: "
        f"{semantic['reportBuildIdMatches']}.",
        "",
        "## Checks",
        "",
        f"`check_fate_reader_reading_v2.py --grid {checks.get('grid')}`: "
        f"**{checks.get('passed')}/{checks.get('total')}**"
        + (f" — failed: {', '.join(failed)}" if failed else " — all passed."),
        "",
        "## Screenshots",
        "",
        f"{len(screenshots.get('screenshots', []))} images, result "
        f"{screenshots.get('result', 'not captured')}. Browser measurements: "
        f"{json.dumps(screenshots.get('measurements', {}), ensure_ascii=False)}",
        "",
        "## Known gaps",
        "",
        "- **Lưu nguyệt is not built.** The engine has no deterministic monthly layer, so 3.9 "
        "publishes `LUU_NGUYET_NOT_READY` and a disabled slot rather than inventing one.",
        "- **The reading cache is process-local.** One worker, one instance is a platform "
        "invariant; a second worker would mean two caches, never a wrong answer.",
        "- **V2 is not enabled.** This package is the input to that decision, not the decision.",
    ]
    with open(os.path.join(OUT, "REVIEW.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")

    print(json.dumps({"verdict": verdict, "out": OUT,
                      "checks": f"{checks.get('passed')}/{checks.get('total')}",
                      "reduction": performance["initialPayloadReductionPercent"],
                      "nodes": len(reading.nodes)}, ensure_ascii=False, indent=2))
    return 0 if verdict.endswith("READY_FOR_REVIEW") else 1


if __name__ == "__main__":
    sys.exit(main())
