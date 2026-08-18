"""SECTION 4 — Cách cục & điểm nổi bật (§16–§21).

The section people expect to be the interesting one, and the one Phase 4A deliberately makes the
least dramatic. §18 is the reason: with no verified qualification rule in the registry, the honest
content of this section is

    WHAT STRUCTURES ARE PRESENT + WHERE THEY ACT

and **not** how good they are. So there is no "cách mạnh", no "bị phá", no "phú quý" — not because
the wording is unfashionable but because :data:`fate_reader.qualification` currently produces zero
QualificationEffects, and a sentence that ranks a structure would be asserting a rule that does not
exist.

Three filters run before anything reaches the reader, and each catches a different mistake
-------------------------------------------------------------------------------------------

**Ontology type** (§16, §17). S2.6 already gave every V2 concept its own claim kind and its own
sentence shape, so "Sát Phá Tham" cannot be written as a *cách* — it is a ``STAR_FAMILY`` and its
claim says "bộ sao". This module therefore never formats a concept name itself; it emits the claim's
engine-authored text, which is the only wording that was type-checked. That is the difference
between enforcing §17 and hoping for it.

**Reportability** (§16, §20). Sát Phá Tham is on every chart ever cast, so its being *true* was
never the question. ``DIAGNOSTIC_ONLY`` concepts are excluded here as well as in the relevance
engine — twice, because this is the exact failure S2.7 was written for and one gate is one accident
away from none.

**Relevance** (§20). ``REPORT_IF_RELEVANT`` needs a relevance record, and no model picks which
pattern "looks important". The highlights are whatever Phase 3D selected, in Phase 3D's categorical
order, and there is no place in this file where that could be overridden.

**SOURCE_PENDING is not asserted** (§16, §24). A pattern whose definition has no locked source is
neither claimed nor denied; it is listed as withheld, so the reader learns nothing false and the
audit learns exactly what was held back.
"""

from __future__ import annotations

from . import claims as fr_claims, composition as comp, relevance as rel, reportability as rp
from . import composition_registry as cr
from . import pattern_registry_v2 as v2

SECTION_ID = cr.SECTION_PATTERNS_AND_HIGHLIGHTS
SECTION_TITLE_VI = "Cách cục & điểm nổi bật"

SUBSECTION_STRUCTURES = "4.1"
SUBSECTION_HIGHLIGHTS = "4.2"

SUBSECTION_TITLES = {
    SUBSECTION_STRUCTURES: "Cấu trúc có mặt trên lá số",
    SUBSECTION_HIGHLIGHTS: "Điểm nổi bật",
}

#: §16 — ontology types this section may narrate. ``STAR_FAMILY`` is absent from the *narrative*
#: list on purpose: it is admitted only when reportability allows, which today it never does, and
#: ``PATTERN_FAMILY`` is metadata that is never a user assertion at all.
NARRATIVE_TYPES = (v2.NAMED_PATTERN, v2.FLANK_PATTERN, v2.PALACE_STATE,
                   v2.DESCRIPTIVE_CONFIGURATION)

#: §16 — declared so the exclusion is a decision on the record rather than an absence.
METADATA_ONLY_TYPES = (v2.PATTERN_FAMILY,)

#: §18 — what this section is not allowed to have concluded. Reported as blocked assertions so the
#: status object can show that the silence was deliberate.
BLOCKED_ASSERTIONS = (
    "PATTERN_STRENGTH_WITHOUT_RULE",
    "PATTERN_DAMAGE_WITHOUT_RULE",
    "PATTERN_FORTUNE_OUTCOME_WITHOUT_RULE",
)

#: §19 — the ontology type in the reader's language. The canonical name still travels on the claim
#: and in the section record; what a reader sees is the phrase, because "DESCRIPTIVE_CONFIGURATION"
#: is an internal enum and §9 keeps those out of the main report.
TYPE_LABELS_VI = {
    v2.NAMED_PATTERN: "cách có tên",
    v2.FLANK_PATTERN: "cách giáp có tên",
    v2.PALACE_STATE: "trạng thái cung",
    v2.DESCRIPTIVE_CONFIGURATION: "cấu hình mô tả",
}

#: §19 — geometry, likewise glossed.
GEOMETRY_LABELS_VI = {
    v2.GEOM_FLANK: "thế giáp hai bên",
    v2.GEOM_SAME_PALACE: "đồng cung",
    v2.GEOM_BOARD_TRINE: "tam hợp trên bàn",
    v2.GEOM_TARGET_TRINE_OPPOSITION: "tam phương tứ chính của cung đích",
    v2.GEOM_PALACE_STATE: "trạng thái của chính cung",
    v2.GEOM_FIXED_BRANCH: "địa chi cố định",
}

LAYER_LABELS_VI = {
    "NATAL": "nguyên cục",
    "UNSCOPED": "không gắn lớp vận",
}

INTERPRETATION_VI = (
    "Mục này công bố CÁC CẤU TRÚC CÓ MẶT và CHÚNG TÁC ĐỘNG Ở ĐÂU. Bộ quy tắc hiện chưa có quy tắc "
    "định phẩm nào đã khóa nguồn, nên không cấu trúc nào ở đây được xếp hạng hơn kém, được khen "
    "chê, hay được gán cho một kết quả đời sống nào — đó là phần việc của một phase sau, khi có "
    "quy tắc có nguồn.")


def _technical_display(claim: fr_claims.ApprovedClaim) -> str:
    """§19 — name, type, geometry and layer, with no raw id in the reader's line.

    Ids stay out of the main prose and live in the section record, where an auditor reads them. The
    claim text already carries the type-safe naming, so this only adds the structural coordinates
    around it.
    """
    concept = v2.CONCEPTS.get(claim.concept_id) if claim.concept_id else None
    bits = [claim.text_vi.rstrip(".")]
    if concept is not None:
        bits.append(f"loại cấu trúc: {TYPE_LABELS_VI.get(concept.ontology_type, concept.ontology_type)}")
        geometry = getattr(concept, "geometry", "")
        if geometry:
            bits.append(f"hình học: {GEOMETRY_LABELS_VI.get(geometry, geometry)}")
    layers = tuple((claim.layer_signature or {}).get("layers") or ())
    if layers:
        bits.append("lớp: " + "/".join(LAYER_LABELS_VI.get(name, name) for name in layers))
    return " — ".join(bits) + "."


def _withheld(ctx: comp.CompositionContext) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """What was kept out, and why. Two lists, because the two reasons are not the same failure."""
    relevance_set = ctx.relevance(rel.SECTION_PATTERNS_AND_HIGHLIGHTS)
    diagnostic = tuple(sorted({
        record.subject_ref.split(":")[-1]
        for record in relevance_set.diagnostic_records
    }))
    pending = tuple(sorted({
        claim_id for claim_id, reason in relevance_set.exclusion_reasons.items()
        if reason == rel.EXCLUDED_SOURCE_PENDING_ASSERTION
    }))
    return diagnostic, pending


def build(ctx: comp.CompositionContext) -> comp.ReportSection:
    relevance_set = ctx.relevance(rel.SECTION_PATTERNS_AND_HIGHLIGHTS)

    admitted: list[fr_claims.ApprovedClaim] = []
    for claim in ctx.claims_for(relevance_set):
        if claim.ontology_type and claim.ontology_type not in NARRATIVE_TYPES:
            # §16/§17 — a STAR_FAMILY or a PATTERN_FAMILY reaching the narrative is the category
            # error S2.5/S2.6 removed; it is refused here too rather than trusted upstream.
            continue
        if claim.reportability == rp.DIAGNOSTIC_ONLY:
            continue
        admitted.append(claim)

    migrated = [
        comp.adopt(ctx.catalogue, claim,
                   adopter=comp._section_role(SECTION_ID, SUBSECTION_STRUCTURES,  # noqa: SLF001
                                              comp.LAYER_TECHNICAL))
        for claim in admitted
    ]

    lines = tuple(_technical_display(claim) for claim in migrated)
    # §18, checked rather than trusted: the engine wrote these lines, so a qualification word here
    # would be an engine bug, and it is exactly the kind of bug a later edit introduces quietly.
    for line in lines:
        offending = comp.qualification_violations(line)
        if offending:
            raise comp.CompositionError(
                f"{SECTION_ID}: dòng kỹ thuật mang chữ định phẩm {offending} mà chưa có quy tắc — §18"
            )

    diagnostic, pending = _withheld(ctx)

    structures = comp.Subsection(
        number=SUBSECTION_STRUCTURES,
        title_vi=SUBSECTION_TITLES[SUBSECTION_STRUCTURES],
        technical_claim_ids=tuple(c.claim_id for c in migrated),
        technical_lines_vi=lines,
        interpretation_status=comp.INTERPRETATION_FACT_ONLY,
        interpretation_lines_vi=(INTERPRETATION_VI,),
        cross_check=comp.bazi_cross_check(
            SUBSECTION_STRUCTURES, ctx.bazi(),
            lines_vi=("Bát Tự không cần có một 'cách' tương ứng một-đối-một với Tử Vi; các dữ kiện "
                      "Bát Tự được chọn cho phần này được trình bày riêng.",)),
        summary=comp.plain_summary(SUBSECTION_STRUCTURES, migrated,
                                   technical_chars=sum(len(line) for line in lines)),
    )

    # §20 — the highlights are the relevance engine's own ranking, which is categorical, not a
    # judgement about importance. PRIMARY and DIRECT are the two rungs anchored to a palace the
    # reader asked about; anything below them is support, and support is not a highlight.
    #
    # The join is on the **concept**, not on ``record.claim_ids``. A relevance record selects a
    # subject — a configuration, a palace state — and the claim admission is tracked separately in
    # ``allowed_claim_ids``; reading the empty ``claim_ids`` tuple as "nothing was selected" is a
    # silent way to produce an empty highlights list on a chart that has three.
    highlight_concepts: set[str] = set()
    for record in (*relevance_set.primary_records, *relevance_set.direct_records):
        highlight_concepts.update(record.subject_ref.split(":"))
    highlights = [
        claim for claim in migrated
        if claim.concept_id and claim.concept_id in highlight_concepts
    ]
    highlight_lines = tuple(
        f"{claim.text_vi.rstrip('.')}." for claim in highlights
    ) or ("Phase 3D chưa chọn cấu trúc nào vào nhóm nổi bật cho lá số này.",)

    highlight_sub = comp.Subsection(
        number=SUBSECTION_HIGHLIGHTS,
        title_vi=SUBSECTION_TITLES[SUBSECTION_HIGHLIGHTS],
        technical_claim_ids=tuple(c.claim_id for c in highlights),
        technical_lines_vi=highlight_lines,
        interpretation_status=comp.INTERPRETATION_FACT_ONLY,
        interpretation_lines_vi=(
            "Danh sách này do engine chọn theo cấu trúc (cung nào, hình học nào), không do mô hình "
            "chọn theo cảm nhận cái nào 'quan trọng'.",),
        cross_check=comp.bazi_cross_check(SUBSECTION_HIGHLIGHTS, ctx.bazi()),
        summary=comp.plain_summary(SUBSECTION_HIGHLIGHTS, highlights,
                                   technical_chars=sum(len(line) for line in highlight_lines)),
    )

    summary_ids = tuple(dict.fromkeys(
        (*structures.summary.claim_ids, *highlight_sub.summary.claim_ids)))

    return comp.ReportSection(
        section_id=SECTION_ID,
        title_vi=SECTION_TITLE_VI,
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        relevance_set_id=relevance_set.section_id,
        technical_claim_ids=tuple(dict.fromkeys(
            (*structures.technical_claim_ids, *highlight_sub.technical_claim_ids))),
        interpretation_claim_ids=(),
        bazi_cross_check=structures.cross_check,
        summary_claim_ids=summary_ids,
        completeness=relevance_set.completeness,
        source_status=comp.source_status_for(relevance_set),
        subsections=(structures, highlight_sub),
        blocked_assertions=(*BLOCKED_ASSERTIONS,
                            *(f"DIAGNOSTIC_ONLY_WITHHELD:{name}" for name in diagnostic),
                            *(f"SOURCE_PENDING_WITHHELD:{name}" for name in pending)),
        source_pending_components=tuple(relevance_set.completeness_detail),
    )
