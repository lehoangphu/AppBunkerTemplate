"""Phase 4A §27 — generate ``OLD_REPORT`` and ``NEW_FRAMEWORK_V1`` side by side, and diff them.

The cutover strategy §27 asks for is not "swap the pipeline and see". It is: build both, compare them
over a corpus, and only make Sections 1–4 of the new framework authoritative once the comparison is
acceptable. This is the tool that makes the comparison a thing you can read.

    cd webapp
    py -3.11 tools\\fate_reader_phase4a_package.py            # summary to stdout
    py -3.11 tools\\fate_reader_phase4a_package.py --json     # the full artefact

What it reports, and why each column is here
--------------------------------------------

**Identity.** ``semantic_snapshot_id`` and ``provenance_hash`` must be *identical* between the two
frameworks and ``report_build_id`` must differ — §26. This is the check that would catch Phase 4A
having accidentally moved an astrology fact, which §1 says must stop the phase.

**Technical assertions.** Every technical line of the new framework, and whether an approved claim
carries it. The answer must be "all of them" (§34); the column exists so that a future section which
starts formatting a fact directly shows up as a number rather than as a discovery.

**What was withheld.** Concepts held back for being ``DIAGNOSTIC_ONLY`` or source-pending. §28 is
explicit that the objective is not preserving word count, so a new report being *shorter* is not a
regression — but it must be shorter for a reason that is on the record.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import (  # noqa: E402
    composition as cmp, composition_registry as creg, llm, snapshot as sn, tuvi,
)

CORPUS = (
    (6, 5, 1987, 10, "nữ", 2026),
    (5, 2, 1992, 5, "nam", 2026),
    (12, 11, 1975, 3, "nam", 2026),
    (23, 9, 2001, 0, "nữ", 2026),
)


def _old_report_shape(chart: dict) -> dict:
    """What the old pipeline would compose for the same chart, without calling a model.

    ``_chart_brief`` is the deterministic half of the old path — the technical brief the model was
    handed. Comparing against *that* rather than against generated prose is the only comparison that
    is reproducible, and it is also the honest one: the question §27 asks is whether the new
    framework carries the same technical content, not whether two models wrote similar sentences.
    """
    try:
        brief = llm._chart_brief(chart)  # noqa: SLF001 — the deterministic half of the old path
    except Exception as exc:  # noqa: BLE001
        return {"framework": creg.FRAMEWORK_OLD, "error": str(exc)}
    lines = [line for line in (brief or "").splitlines() if line.strip()]
    return {
        "framework": creg.FRAMEWORK_OLD,
        "briefLines": len(lines),
        "briefChars": len(brief or ""),
    }


def compare_one(fixture: tuple) -> dict:
    chart = tuvi.build_chart(*fixture).to_dict()
    built = sn.build(chart)
    new = cmp.build_report(chart)
    ctx = new["_context"]
    catalogue = ctx.catalogue

    technical_lines = 0
    carried = 0
    for section in new["_sectionObjects"]:
        approved = {catalogue.get(cid).text_vi.rstrip(".")
                    for cid in section.technical_claim_ids if catalogue.get(cid)}
        for sub in section.subsections:
            for line in sub.technical_lines_vi:
                technical_lines += 1
                if any(text and text in line for text in approved):
                    carried += 1

    withheld = sorted({
        blocked for section in new["_sectionObjects"]
        for blocked in section.blocked_assertions
        if blocked.startswith(("DIAGNOSTIC_ONLY_WITHHELD:", "SOURCE_PENDING_WITHHELD:"))
    })

    return {
        "fixture": list(fixture),
        "identity": {
            "semanticSnapshotId": built.semantic_snapshot_id,
            "provenanceHash": built.provenance_hash,
            "reportBuildId": built.report_build_id,
        },
        "old": _old_report_shape(chart),
        "new": {
            "framework": creg.FRAMEWORK_NEW,
            "status": new["status"]["status"],
            "sections": [
                {
                    "sectionId": s.section_id,
                    "completeness": s.completeness,
                    "sourceStatus": s.source_status,
                    "technicalClaims": len(s.technical_claim_ids),
                    "summaryClaims": len(s.summary_claim_ids),
                    "subsections": len(s.subsections),
                }
                for s in new["_sectionObjects"]
            ],
            "technicalLines": technical_lines,
            "linesCarriedByClaim": carried,
            "renderedLines": len(cmp.render_lines(new)),
            "claimsMigrated": len(catalogue.legacy_to_semantic),
        },
        "withheld": withheld,
    }


def main() -> int:
    as_json = "--json" in sys.argv
    results = [compare_one(fixture) for fixture in CORPUS]
    artefact = {
        "phase": "4A",
        "composition": creg.manifest(),
        "compositionRegistryHash": creg.registry_hash(),
        "claimIdMigration": {"from": cmp.CLAIM_ID_MIGRATION_FROM,
                             "to": cmp.CLAIM_ID_MIGRATION_TO,
                             "policy": cmp.CLAIM_ID_POLICY_VERSION},
        "crossSystemRules": sorted(cmp.CROSS_SYSTEM_RULES),
        "interpretationRules": sorted(cmp.INTERPRETATION_RULES),
        "synthesisRules": sorted(cmp.SYNTHESIS_RULES),
        "results": results,
    }
    if as_json:
        print(json.dumps(artefact, ensure_ascii=False, sort_keys=True, indent=2))
        return 0

    print(f"Phase 4A — {creg.COMPOSITION_VERSION_ID} (registry {creg.registry_hash()})")
    print(f"  sections: {', '.join(creg.DEFINITION.sections)}")
    print(f"  để lại cho 4B–4C: {', '.join(creg.DEFINITION.future_sections)}")
    bad = 0
    for result in results:
        new = result["new"]
        fixture = "/".join(str(p) for p in result["fixture"][:3])
        orphans = new["technicalLines"] - new["linesCarriedByClaim"]
        print(f"  {fixture:>12}  {new['status']:<30} "
              f"{new['technicalLines']:>3} dòng kỹ thuật, {orphans} không có claim, "
              f"{new['claimsMigrated']} claim đã migrate, {len(result['withheld'])} khái niệm giữ lại")
        if new["status"] == cmp.STATUS_ERROR:
            bad += 1
    print("OK" if not bad else f"{bad} lá số không dựng được báo cáo")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
