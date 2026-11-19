"""Phase 4B §32 — generate ``OLD_REPORT`` and ``NEW_FRAMEWORK_V1`` side by side for the ten topics.

The cutover strategy is unchanged from Phase 4A and unchanged by this phase: build both, compare
them over a corpus, and make the new framework authoritative only after Phase 4C and a final
end-to-end audit. ``FATE_READER_NEW_FRAMEWORK`` stays **default off** for the whole of Phase 4B, so
this tool is how the comparison is looked at rather than guessed at.

    cd webapp
    py -3.11 tools\\fate_reader_phase4b_package.py            # summary to stdout
    py -3.11 tools\\fate_reader_phase4b_package.py --json     # the full artefact

What it reports, and why each column is here
--------------------------------------------

**Identity (§2, §31).** ``semantic_snapshot_id`` and ``provenance_hash`` must be *identical* to the
pre-migration freeze and ``report_build_id`` must differ. That is the whole of the §2 freeze in
three values: a phase that only changed composition cannot have moved the first two, and a phase
that changed composition must have moved the third. A run where the first two differ is
``PHASE4B_BLOCKED`` and the migration stops.

**Per-topic completeness (§30).** Which of the four states each topic reached, which dependencies it
resolved, and whether its Bát Tự slot was filled from a declared domain or correctly left empty.
``COMPLETE_FACT_ONLY`` and ``COMPLETE_WITH_SOURCE_PENDING`` are finished states, not warnings.

**Technical assertions (§7, §36).** Every technical line, and whether an approved claim carries it.
The answer must be "all of them"; the column exists so that a topic which starts formatting a fact
directly shows up as a number rather than as a discovery.

**What was refused (§13–§21).** The named conclusions each topic declined to reach. A reader cannot
tell "nothing to say" from "refused to say it", and the second is what matters when someone asks why
the report is quiet about divorce, diagnosis or a number of children.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import (  # noqa: E402
    composition as cmp, composition_registry as creg, llm, relevance as rel, snapshot as sn,
    topics as tp, tuvi,
)

CORPUS = (
    (6, 5, 1987, 10, "nữ", 2026),
    (5, 2, 1992, 5, "nam", 2026),
    (12, 11, 1975, 3, "nam", 2026),
    (23, 9, 2001, 0, "nữ", 2026),
)

#: The identities Phase 4A froze for the corpus charts it covered. §2 says astrology semantic drift
#: is ``PHASE4B_BLOCKED``, so they are pinned here rather than merely printed — a tool that shows a
#: number nobody compares is how drift ships.
FROZEN = {
    (6, 5, 1987): ("463fe46fbe7009b7", "0a16e798eabf3520"),
    (5, 2, 1992): ("5b77b50dd83e5e66", "0a16e798eabf3520"),
    (12, 11, 1975): ("68f923460fc56935", "0a16e798eabf3520"),
}


def _old_report_shape(chart: dict) -> dict:
    """What the old pipeline would compose for the same chart, without calling a model.

    ``_chart_brief`` is the deterministic half of the old path. Comparing against that rather than
    against generated prose is the only reproducible comparison, and also the honest one: §33 asks
    whether the new framework carries the same *technical content*, not whether two models wrote
    similar sentences. §33 is equally explicit that a shorter report is not a regression.
    """
    try:
        brief = llm._chart_brief(chart)  # noqa: SLF001 — the deterministic half of the old path
    except Exception as exc:  # noqa: BLE001
        return {"framework": creg.FRAMEWORK_OLD, "error": str(exc)}
    lines = [line for line in (brief or "").splitlines() if line.strip()]
    return {"framework": creg.FRAMEWORK_OLD, "briefLines": len(lines),
            "briefChars": len(brief or "")}


def compare_one(fixture: tuple) -> dict:
    chart = tuvi.build_chart(*fixture).to_dict()
    built = sn.build(chart)
    new = cmp.build_report(chart)
    ctx = new["_context"]
    catalogue = ctx.catalogue
    built_topics = tp.build_topics(ctx)

    frozen = FROZEN.get(tuple(fixture[:3]))
    drift = []
    if frozen:
        if built.semantic_snapshot_id != frozen[0]:
            drift.append(f"semantic_snapshot_id {frozen[0]} → {built.semantic_snapshot_id}")
        if built.provenance_hash != frozen[1]:
            drift.append(f"provenance_hash {frozen[1]} → {built.provenance_hash}")

    rows = []
    technical_lines = 0
    carried = 0
    for topic in built_topics:
        sub = topic.subsection
        approved = {catalogue.get(cid).text_vi for cid in sub.technical_claim_ids
                    if catalogue.get(cid)}
        for line in sub.technical_lines_vi:
            technical_lines += 1
            if line in approved:
                carried += 1
        rows.append({
            "topicId": topic.slot.topic_id,
            "number": topic.slot.number,
            "status": topic.status.status,
            "interpretationStatus": topic.status.interpretation_status,
            "baziSlot": topic.status.bazi_cross_check_status,
            "summaryStatus": topic.status.summary_status,
            "requiredDependencies": list(topic.status.required_dependencies),
            "resolvedDependencies": list(topic.status.resolved_dependencies),
            "technicalClaims": len(sub.technical_claim_ids),
            "narratedLines": len(sub.technical_lines_vi),
            "summaryClaims": len(sub.summary.claim_ids) if sub.summary else 0,
            "baziFacts": len(sub.cross_check.bazi_fact_ids) if sub.cross_check else 0,
            "refused": list(topic.blocked_assertions),
            "relevanceSetId": topic.reading_context.relevance_set_id,
            "primaryPalaceContextRefs": list(topic.reading_context.primary_palace_context_refs),
            "supportingPalaceContextRefs": list(
                topic.reading_context.supporting_palace_context_refs),
        })

    section = {s.section_id: s for s in new["_sectionObjects"]}["TOPICS"]
    return {
        "fixture": list(fixture),
        "identity": {
            "semanticSnapshotId": built.semantic_snapshot_id,
            "provenanceHash": built.provenance_hash,
            "reportBuildId": built.report_build_id,
            "frozenSemanticSnapshotId": frozen[0] if frozen else None,
            "astrologyDrift": drift,
        },
        "old": _old_report_shape(chart),
        "new": {
            "framework": creg.FRAMEWORK_NEW,
            "status": new["status"]["status"],
            "topicsCompleteness": section.completeness,
            "topicsSourceStatus": section.source_status,
            "technicalLines": technical_lines,
            "linesCarriedByClaim": carried,
            "renderedLines": len(cmp.deterministic_section_lines(section)),
            "topics": rows,
        },
    }


def main() -> int:
    as_json = "--json" in sys.argv
    results = [compare_one(fixture) for fixture in CORPUS]
    artefact = {
        "phase": "4B",
        "composition": creg.manifest(),
        "compositionRegistryHash": creg.registry_hash(),
        "relevanceRegistryHash": rel.registry_hash(),
        "newFrameworkAuthoritative": bool(
            (os.getenv("FATE_READER_NEW_FRAMEWORK") or "").strip()),
        "interpretationRules": sorted(cmp.INTERPRETATION_RULES),
        "crossSystemRules": sorted(cmp.CROSS_SYSTEM_RULES),
        "narrativeTiers": list(tp.NARRATIVE_TIERS),
        "results": results,
    }
    if as_json:
        print(json.dumps(artefact, ensure_ascii=False, sort_keys=True, indent=2))
        return 0

    print(f"Phase 4B — {creg.COMPOSITION_VERSION_ID} (registry {creg.registry_hash()})")
    print(f"  sections: {', '.join(creg.DEFINITION.sections)}")
    print(f"  topics:   {', '.join(creg.DEFINITION.topic_ids)}")
    print(f"  để lại cho 4C: {', '.join(creg.DEFINITION.future_sections)}")
    print(f"  FATE_READER_NEW_FRAMEWORK authoritative: "
          f"{artefact['newFrameworkAuthoritative']}")
    bad = 0
    for result in results:
        new = result["new"]
        fixture = "/".join(str(p) for p in result["fixture"][:3])
        orphans = new["technicalLines"] - new["linesCarriedByClaim"]
        errored = [r["topicId"] for r in new["topics"] if r["status"] == tp.TOPIC_ERROR]
        empty_bazi = sum(1 for r in new["topics"] if r["baziSlot"] == tp.BAZI_SLOT_EMPTY_DOMAIN)
        print(f"  {fixture:>12}  {new['status']:<30} "
              f"{new['technicalLines']:>3} dòng kỹ thuật, {orphans} không có claim, "
              f"{empty_bazi}/10 miền Bát Tự trống đúng chủ ý")
        if result["identity"]["astrologyDrift"]:
            print(f"      PHASE4B_BLOCKED — {result['identity']['astrologyDrift']}")
            bad += 1
        if errored:
            print(f"      chủ đề ERROR: {errored}")
            bad += 1
        if orphans:
            print(f"      {orphans} mệnh đề kỹ thuật không có claim đỡ")
            bad += 1
    print("OK" if not bad else f"{bad} vấn đề phải xử lý trước khi đóng phase")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
