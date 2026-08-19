"""SECTION 2 — Nền tảng tổng thể, brought into the Phase 4A composition (§8, §9).

Phase 1 already built this section correctly: four subsections, four layers each, every technical
line carried by an approved claim, layer B honest about having no sourced doctrine. Phase 4A does not
rewrite it. §28 is explicit that the objective is not to preserve word count, and the corollary holds
too — content that already came through the claim path does not need to be re-derived to satisfy a
new framework it already satisfies.

What this adapter adds is the three things the new contract requires and Phase 1 had no way to
provide:

1. **Relevance.** Each subsection is bounded by its own Phase 3D ``FOUNDATION_*`` set, so the tứ hóa
   subsection can no longer take whatever transformation claims happen to exist — it takes the ones
   the engine selected for it, and a decade or annual hóa is excluded by layer rather than by the
   substring match Phase 1 used (``"nguyên cục" in claim.text_vi``, which is prose-reading of exactly
   the kind this whole migration exists to remove).
2. **Semantic claim ids** (§5), so the composed section is in the new id universe.
3. **A :class:`ReportSection`**, so the server's composition owns it.
"""

from __future__ import annotations

from . import claims as fr_claims, composition as comp, relevance as rel, section2
from . import composition_registry as cr

SECTION_ID = cr.SECTION_FOUNDATION
SECTION_TITLE_VI = section2.SECTION_TITLE_VI

#: Subsection number → the Phase 3D relevance section that bounds it.
RELEVANCE_FOR = {
    section2.SUBSECTION_YIN_YANG: rel.SECTION_FOUNDATION_YINYANG,
    section2.SUBSECTION_MENH_CUC: rel.SECTION_FOUNDATION_MENH_CUC,
    section2.SUBSECTION_TRANG_SINH: rel.SECTION_FOUNDATION_TRANG_SINH,
    section2.SUBSECTION_NATAL_TRANSFORMATIONS
    if hasattr(section2, "SUBSECTION_NATAL_TRANSFORMATIONS") else section2.SUBSECTION_TU_HOA:
        rel.SECTION_FOUNDATION_NATAL_TRANSFORMATIONS,
}

SUBSECTION_ORDER = (section2.SUBSECTION_YIN_YANG, section2.SUBSECTION_MENH_CUC,
                    section2.SUBSECTION_TRANG_SINH, section2.SUBSECTION_TU_HOA)


def _relevant_transformation_claims(ctx: comp.CompositionContext) -> list[fr_claims.ApprovedClaim]:
    """2.4 — natal tứ hóa, chosen by layer signature rather than by reading the sentence.

    §8's "no decade/annual leakage" is a statement about *layers*, and the layer is on the claim. So
    the filter is the layer, and the Phase 3D selection on top of it; the wording is never consulted.
    """
    relevance_set = ctx.relevance(rel.SECTION_FOUNDATION_NATAL_TRANSFORMATIONS)
    allowed = set(relevance_set.allowed_claim_ids)
    out: list[fr_claims.ApprovedClaim] = []
    for legacy_id, claim in sorted(ctx.claim_set.approved.items()):
        if claim.kind != fr_claims.KIND_TRANSFORMATION:
            continue
        layers = tuple((claim.layer_signature or {}).get("layers") or ())
        if layers != (rel.LAYER_NATAL,) or (claim.layer_signature or {}).get("mixed"):
            continue
        if allowed and legacy_id not in allowed:
            continue
        out.append(claim)
    out.sort(key=lambda c: c.text_vi)
    return out


def build(ctx: comp.CompositionContext) -> comp.ReportSection:
    built = section2.build_section(ctx.chart, ctx.claim_set.snapshot_id)
    catalogue = ctx.catalogue

    natal_transformations = _relevant_transformation_claims(ctx)

    by_number: dict[str, list[fr_claims.ApprovedClaim]] = {}
    for claim in built["_claimObjects"].values():
        by_number.setdefault(claim.section, []).append(claim)
    by_number[section2.SUBSECTION_TU_HOA] = natal_transformations

    subsections: list[comp.Subsection] = []
    technical: list[str] = []
    interpretation: list[str] = []
    summary_ids: list[str] = []
    pending: list[str] = []

    phase1_by_number = {sub.number: sub for sub in built["_subsectionObjects"]}

    for number in SUBSECTION_ORDER:
        relevance_set = ctx.relevance(RELEVANCE_FOR[number])
        pending.extend(relevance_set.completeness_detail)
        records = sorted(by_number.get(number, ()), key=lambda c: c.text_vi)
        migrated = [
            comp.adopt(catalogue, claim,
                       adopter=comp._section_role(SECTION_ID, number,  # noqa: SLF001
                                                  comp.LAYER_TECHNICAL))
            for claim in records
        ]
        phase1 = phase1_by_number[number]
        summary = comp.plain_summary(
            number, migrated,
            technical_chars=sum(len(c.text_vi) for c in migrated))
        # Layer B comes through from the Phase 1 builder, which is where the product policy was
        # applied. Adopting it here rather than rebuilding it keeps one source of truth for what the
        # foundation says; rebuilding would give the adapter its own opinion, and the two would
        # disagree the first time either changed.
        product = [
            comp.adopt(catalogue, claim,
                       adopter=comp._section_role(SECTION_ID, number,  # noqa: SLF001
                                                  comp.LAYER_INTERPRETATION))
            for claim in built["_productClaims"].values()
            if claim.claim_id in set(phase1.interpretation_claim_ids)
        ]
        subsections.append(
            comp.Subsection(
                number=number,
                title_vi=section2.SUBSECTION_TITLES[number],
                technical_claim_ids=tuple(c.claim_id for c in migrated),
                technical_lines_vi=tuple(c.text_vi for c in migrated),
                interpretation_status=(comp.INTERPRETATION_SOURCED if product
                                       else comp.INTERPRETATION_FACT_ONLY),
                interpretation_claim_ids=tuple(c.claim_id for c in product),
                interpretation_lines_vi=tuple(phase1.interpretation_lines_vi),
                cross_check=comp.bazi_cross_check(
                    number, ctx.bazi(), lines_vi=tuple(phase1.cross_check.bazi_lines_vi)),
                summary=summary,
            )
        )
        technical.extend(c.claim_id for c in migrated)
        interpretation.extend(c.claim_id for c in product)
        summary_ids.extend(summary.claim_ids)

    # The section's own completeness is the weakest of its four — a section is not more complete
    # than the least complete thing in it, and averaging would hide a source-pending subsection.
    completeness = rel.COMPLETE
    for number in SUBSECTION_ORDER:
        state = ctx.relevance(RELEVANCE_FOR[number]).completeness
        if rel.COMPLETENESS_STATES.index(state) > rel.COMPLETENESS_STATES.index(completeness):
            completeness = state

    return comp.ReportSection(
        section_id=SECTION_ID,
        title_vi=SECTION_TITLE_VI,
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        relevance_set_id="+".join(RELEVANCE_FOR[n] for n in SUBSECTION_ORDER),
        technical_claim_ids=tuple(technical),
        interpretation_claim_ids=tuple(dict.fromkeys(interpretation)),
        bazi_cross_check=subsections[0].cross_check,
        summary_claim_ids=tuple(dict.fromkeys(summary_ids)),
        completeness=completeness,
        source_status=comp.SOURCE_FACT_ONLY if completeness == rel.PARTIAL_UNSUPPORTED
        else (comp.SOURCE_PENDING if completeness == rel.PARTIAL_SOURCE_PENDING
              else comp.SOURCE_LOCKED),
        subsections=tuple(subsections),
        blocked_assertions=(),
        source_pending_components=tuple(sorted(set(pending))),
    )
