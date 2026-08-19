"""SECTION 3 — Mệnh, Thân, Phúc Đức, and what may be said about the three together (§10–§15).

This is the section that establishes who the person is before any topic reading, and it is the one
where the standard palace formula has to be *proved applied* rather than merely applied. §11 lists
seven facets plus the pattern references, and asks for something subtler than "read them all": the
section must show it **checked** each facet, while not being obliged to write a sentence about the
ones that found nothing.

Those two requirements pull in opposite directions, and the resolution is the whole design of this
module:

    completeness is carried as data (``facets_checked``), never as prose.

So ``flank = ABSENT`` produces no line — §11 is explicit that "không có thế giáp" need not be
written — and yet the section can still be audited for having looked, because the facet's status
travels with the subsection. A test asserts every facet was checked; a reader is never told about an
absence that carries no meaning.

**Nothing is reconstructed.** Every facet is read off the :class:`PalaceReadingContext` Phase 2
built. This module contains no geometry: no tam hợp arithmetic, no opposition lookup, no borrowed
star resolution. If a facet is missing from the context it is missing from the section, because the
alternative — deriving it here — is a second source of truth for the same question.

**Thân is not "after 30".** §12 forbids the age rule outright, and the conservative framing it
permits is only allowed if approved doctrine supports the wording. None does, so 3.2 says what Thân
*is structurally* and stops.
"""

from __future__ import annotations

from . import claims as fr_claims, composition as comp, palace_context as pc, relevance as rel
from . import composition_registry as cr
from . import pattern_engine_v2 as e2
from . import product_interpretation

SECTION_ID = cr.SECTION_CORE_MENH_THAN_PHUC
SECTION_TITLE_VI = "Mệnh – Thân – Phúc"

SUBSECTION_MENH = "3.1"
SUBSECTION_THAN = "3.2"
SUBSECTION_PHUC = "3.3"
SUBSECTION_SYNTHESIS = "3.4"

SUBSECTION_TITLES = {
    SUBSECTION_MENH: "Mệnh",
    SUBSECTION_THAN: "Thân",
    SUBSECTION_PHUC: "Phúc Đức",
    SUBSECTION_SYNTHESIS: "Tổng hợp Mệnh – Thân – Phúc",
}

RELEVANCE_FOR = {
    SUBSECTION_MENH: rel.SECTION_CORE_MENH,
    SUBSECTION_THAN: rel.SECTION_CORE_THAN,
    SUBSECTION_PHUC: rel.SECTION_CORE_PHUC,
}

PALACE_FOR = {
    SUBSECTION_MENH: "MENH",
    SUBSECTION_PHUC: "PHUC_DUC",
}

#: §11 — the facets the formula owes. ``pattern_matches`` is the eighth item on §11's list, and it is
#: a facet of the context like the rest, so it is checked the same way rather than special-cased.
REQUIRED_FACETS = pc.FACET_NAMES

#: §13 — conclusions Phúc Đức may not be turned into without a named rule. Recorded so the section
#: can report *what it refused*, which is more useful than silently not saying it.
PHUC_BLOCKED_ASSERTIONS = (
    "PHUC_DUC_AS_ANCESTRAL_KARMA",
    "PHUC_DUC_AS_GUARANTEED_FAMILY_FORTUNE",
    "PHUC_DUC_AS_LIFESPAN",
)

#: §12 — the rule this section is forbidden to use.
THAN_BLOCKED_ASSERTIONS = ("THAN_AS_LIFE_AFTER_THIRTY",)

#: §12/§34 — the Thân placement is a technical assertion, so it is a claim like every other one.
#: It was briefly a bare line, which is exactly the "orphan technical assertion" §34 forbids: true,
#: engine-authored, and traceable to nothing.
KIND_THAN_PLACEMENT = "REPORT_INPUT_STRUCTURE"
THAN_FACT_ID = "input_identity:than_palace"
RULE_STRUCTURE_ECHO = "RULE_STRUCTURE_VALUE_FROM_SNAPSHOT_v1"
RULE_VERSION = "1.0"
SOURCE_INPUT = "FR_USER_SUPPLIED_BIRTH_DATA"

INTERPRETATION_VI = {
    SUBSECTION_MENH: (
        "Phần Mệnh ở đây mới dừng ở CẤU TRÚC: cung Mệnh gồm những gì, nhận tam hợp và xung chiếu từ "
        "đâu, có thế giáp hay không, có hóa vào hay không. Bộ quy tắc hiện chưa có quy tắc có nguồn "
        "để chuyển các dữ kiện đó thành kết luận về tính cách, nên mục này không luận tính cách."),
    SUBSECTION_THAN: (
        "Thân là một trọng tâm hành động của lá số. Bộ quy tắc hiện KHÔNG có quy tắc có nguồn cho "
        "cách nói 'Mệnh trước 30 tuổi, Thân sau 30 tuổi', nên mục này không dùng mốc tuổi nào; nó "
        "chỉ công bố Thân cư cung nào và cung đó được đọc bằng đúng công thức như mọi cung khác."),
    SUBSECTION_PHUC: (
        "Cung Phúc Đức ở đây là một cung được đọc bằng đúng công thức chuẩn. Các cách hiểu phổ biến "
        "— phúc phần tổ tiên, vận may gia đạo, thọ yểu — đều cần quy tắc có nguồn; bộ quy tắc hiện "
        "chưa có, nên mục này dừng ở dữ kiện."),
}


def _facet_status_map(context: pc.PalaceReadingContext) -> dict:
    """§11 — proof that every facet was checked, whatever each one found."""
    return {name: context.facet(name).status for name in REQUIRED_FACETS}


def _than_palace_id(chart: dict, context_set: pc.NatalPalaceContextSet) -> str:
    """Which cung Thân sits in — read from the chart's own Thân branch, never guessed."""
    branch = int(((chart.get("than") or {}).get("branch")))
    context = context_set.by_branch(branch)
    for palace_id, candidate in context_set.contexts_by_palace_id.items():
        if candidate is context:
            return palace_id
    raise comp.CompositionError("không xác định được cung chứa Thân")


def _product_claims(ctx: comp.CompositionContext, number: str,
                    palace_name: str) -> list[fr_claims.ApprovedClaim]:
    """The product interpretation claims this subsection carries, adopted into layer B.

    Scoped by *palace*, plus the chart-wide Âm Dương profile on the Mệnh subsection — which is the
    one place a chart-wide statement about how the person develops belongs, because that subsection
    is where the reader is told who they are.

    Modifiers are admitted here too, since they are scoped to the same palace and would otherwise be
    the one part of the reading a reader could see nowhere: a Triệt on Phúc Đức is exactly the sort
    of thing the Phúc Đức subsection exists to say.
    """
    firings = product_interpretation.firings_for_palace(ctx.chart, palace_name)
    if number == SUBSECTION_MENH:
        firings = firings + [f for f in product_interpretation.evaluate(ctx.chart)
                             if f.scope == product_interpretation.SCOPE_YIN_YANG]
    wanted = {(f.rule_id, tuple(sorted(f.fact_ids))) for f in firings}
    if not wanted:
        return []
    adopter = comp._section_role(SECTION_ID, number, comp.LAYER_INTERPRETATION)  # noqa: SLF001
    out: list[fr_claims.ApprovedClaim] = []
    for claim in ctx.catalogue.by_semantic_id.values():
        if claim.kind != fr_claims.KIND_PRODUCT_INTERPRETATION:
            continue
        if (getattr(claim, "rule_id", ""), tuple(sorted(claim.fact_ids))) in wanted:
            out.append(comp.adopt(ctx.catalogue, claim, adopter=adopter))
    return sorted(out, key=lambda c: (product_interpretation.reading_order(c.rule_id),
                                      c.rule_id, c.claim_id))


def _subsection(ctx: comp.CompositionContext, number: str, context: pc.PalaceReadingContext,
                extra_claims=()) -> tuple[comp.Subsection, list[fr_claims.ApprovedClaim]]:
    relevance_set = ctx.relevance(RELEVANCE_FOR[number])
    adopter = comp._section_role(SECTION_ID, number, comp.LAYER_TECHNICAL)  # noqa: SLF001
    records = ctx.claims_for(relevance_set)
    migrated = [comp.adopt(ctx.catalogue, claim, adopter=adopter) for claim in records]
    migrated = [*extra_claims, *migrated]
    # Phase 4C §3 — resolved through the catalogue's reverse map, which is now correct for *every*
    # adopter, and with no fallback beneath it. Phase 4A wrote an "or the first four claims" default
    # here, and that default was load-bearing in the worst way: the reverse map answered for the
    # first adopter, so this list came out empty for the other two subsections and the fallback
    # quietly summarised an arbitrary prefix instead. A summary built from a set nobody selected is
    # not a smaller summary, it is an unlicensed one — §3 says remove the fallback, and removing it
    # is only safe because the lookup beneath it is no longer guessing.
    summary_allowed = set(relevance_set.summary_allowed_claim_ids)
    summary_records = [
        claim for claim in migrated
        if ctx.catalogue.legacy_for(claim.claim_id) in summary_allowed
    ]
    summary = comp.plain_summary(number, summary_records,
                                 technical_chars=sum(len(c.text_vi) for c in migrated))
    product = _product_claims(ctx, number, context.palace_ref.palace_name)
    subsection = comp.Subsection(
        number=number,
        title_vi=SUBSECTION_TITLES[number],
        technical_claim_ids=tuple(c.claim_id for c in migrated),
        technical_lines_vi=tuple(c.text_vi for c in migrated),
        interpretation_status=(comp.INTERPRETATION_SOURCED if product
                               else comp.INTERPRETATION_FACT_ONLY),
        interpretation_claim_ids=tuple(c.claim_id for c in product),
        interpretation_lines_vi=(tuple(c.text_vi for c in product) if product
                                 else (INTERPRETATION_VI[number],)),
        cross_check=comp.bazi_cross_check(number, ctx.bazi(), lines_vi=_bazi_lines(ctx)),
        summary=summary,
        facets_checked=_facet_status_map(context),
    )
    return subsection, migrated


def _bazi_lines(ctx: comp.CompositionContext) -> tuple[str, ...]:
    """§15 — the Bát Tự facts Phase 3D selected, presented, not merged.

    Nhật chủ, strength and Ten Gods appear only because the relevance engine put them in the
    ``BAZI_CROSS_CHECK`` set. This function never asks the chart for a Bát Tự value directly, which
    is what stops §15's "do not automatically say Bát Tự confirms personality X" from depending on a
    prompt.
    """
    bazi_set = ctx.bazi()
    lines: list[str] = []
    for record in sorted(bazi_set.bazi_records, key=lambda r: r.order_key):
        subject = record.subject_ref.split(":", 1)[-1]
        lines.append(f"Dữ kiện Bát Tự được chọn cho phần này: {subject}.")
    return tuple(lines)


def build(ctx: comp.CompositionContext) -> comp.ReportSection:
    # §11 lists "relevant Pattern V2 references" among the facets the formula owes, and Phase 2's
    # contexts leave ``pattern_matches`` at NOT_EVALUATED on purpose — running the ontology engine is
    # a separate pass. Taking the bare Phase 2 set here would therefore ship a section that never
    # checked one of its eight facets while looking complete, so the joined pair is what this section
    # reads. ``NOT_EVALUATED`` and ``ABSENT`` are different answers, and only one of them is allowed
    # to appear in a finished section.
    context_set, _ontology = e2.natal_reading_model_v2(ctx.chart, ctx.snapshot.semantic_snapshot_id)
    than_palace_id = _than_palace_id(ctx.chart, context_set)

    subsections: list[comp.Subsection] = []
    technical: list[str] = []
    summary_ids: list[str] = []
    pending: list[str] = []
    blocked: list[str] = list(THAN_BLOCKED_ASSERTIONS) + list(PHUC_BLOCKED_ASSERTIONS)
    per_subsection: dict[str, list[fr_claims.ApprovedClaim]] = {}

    for number in (SUBSECTION_MENH, SUBSECTION_THAN, SUBSECTION_PHUC):
        palace_id = PALACE_FOR.get(number) or than_palace_id
        context = context_set.contexts_by_palace_id[palace_id]
        extra: tuple[fr_claims.ApprovedClaim, ...] = ()
        if number == SUBSECTION_THAN:
            # §12 — the placement fact itself, as a claim, with no age framing anywhere near it.
            extra = (comp.adopt(
                ctx.catalogue,
                fr_claims.ApprovedClaim(
                    claim_id="",
                    kind=KIND_THAN_PLACEMENT,
                    text_vi=(f"Thân cư cung {context.palace_ref.palace_name} "
                             f"({context.palace_ref.branch_vi}); cung này được đọc bằng đúng công "
                             f"thức chuẩn như mọi cung khác"),
                    fact_ids=(THAN_FACT_ID,),
                    rule_id=RULE_STRUCTURE_ECHO,
                    rule_version=RULE_VERSION,
                    source_ids=(SOURCE_INPUT,),
                    layer_signature={"layers": [rel.LAYER_NATAL], "mixed": False},
                    section=SUBSECTION_THAN,
                ),
                adopter=comp._section_role(SECTION_ID, SUBSECTION_THAN,  # noqa: SLF001
                                           comp.LAYER_TECHNICAL)),)
        subsection, migrated = _subsection(ctx, number, context, extra_claims=extra)
        subsections.append(subsection)
        per_subsection[number] = migrated
        technical.extend(subsection.technical_claim_ids)
        summary_ids.extend(subsection.summary.claim_ids)
        pending.extend(ctx.relevance(RELEVANCE_FOR[number]).completeness_detail)

    synthesis = _synthesis(per_subsection)
    subsections.append(
        comp.Subsection(
            number=SUBSECTION_SYNTHESIS,
            title_vi=SUBSECTION_TITLES[SUBSECTION_SYNTHESIS],
            technical_claim_ids=(),
            technical_lines_vi=(),
            interpretation_status=comp.INTERPRETATION_FACT_ONLY,
            interpretation_lines_vi=synthesis.narrative_lines_vi,
            cross_check=comp.bazi_cross_check(SUBSECTION_SYNTHESIS, ctx.bazi(),
                                              lines_vi=_bazi_lines(ctx)),
            summary=comp.PlainSummary(
                subsection=SUBSECTION_SYNTHESIS,
                claim_ids=(),
                text_vi=("Ba phần Mệnh, Thân và Phúc Đức được đặt cạnh nhau; bộ quy tắc hiện chưa "
                         "có quy tắc tổng hợp có tên nên chưa rút ra kết luận chung nào.")),
        )
    )

    completeness = rel.COMPLETE
    for number in (SUBSECTION_MENH, SUBSECTION_THAN, SUBSECTION_PHUC):
        state = ctx.relevance(RELEVANCE_FOR[number]).completeness
        if rel.COMPLETENESS_STATES.index(state) > rel.COMPLETENESS_STATES.index(completeness):
            completeness = state

    return comp.ReportSection(
        section_id=SECTION_ID,
        title_vi=SECTION_TITLE_VI,
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        relevance_set_id="+".join(RELEVANCE_FOR[n] for n in
                                  (SUBSECTION_MENH, SUBSECTION_THAN, SUBSECTION_PHUC)),
        technical_claim_ids=tuple(dict.fromkeys(technical)),
        interpretation_claim_ids=(),
        bazi_cross_check=subsections[0].cross_check,
        summary_claim_ids=tuple(dict.fromkeys(summary_ids)),
        completeness=completeness,
        source_status=(comp.SOURCE_FACT_ONLY if completeness == rel.PARTIAL_UNSUPPORTED
                       else comp.SOURCE_PENDING if completeness == rel.PARTIAL_SOURCE_PENDING
                       else comp.SOURCE_LOCKED),
        subsections=tuple(subsections),
        synthesis=synthesis,
        blocked_assertions=tuple(blocked),
        source_pending_components=tuple(sorted(set(pending))),
    )


def _synthesis(per_subsection: dict) -> comp.CoreProfileSynthesis:
    """§14 — side by side, because there is no rule that would license anything more.

    ``output_claim_ids`` stays empty and :class:`CoreProfileSynthesis` enforces that it must, given
    an empty ``SYNTHESIS_RULES``. The narrative is allowed to say the three were read; it is not
    allowed to say what they mean together, and the difference is a technical claim.
    """
    inputs: list[str] = []
    for number in (SUBSECTION_MENH, SUBSECTION_THAN, SUBSECTION_PHUC):
        inputs.extend(claim.claim_id for claim in per_subsection.get(number, ()))
    rules = tuple(sorted(comp.SYNTHESIS_RULES))
    return comp.CoreProfileSynthesis(
        input_claim_ids=tuple(dict.fromkeys(inputs)),
        synthesis_rule_ids=rules,
        output_claim_ids=(),
        narrative_lines_vi=(
            "Ba mục trên được đọc độc lập bằng cùng một công thức: Mệnh, cung chứa Thân, và Phúc "
            "Đức.",
            "Bộ quy tắc hiện chưa có quy tắc tổng hợp có tên cho việc gộp ba cung này thành một kết "
            "luận chung, nên phần này chỉ đặt ba bản đọc cạnh nhau và không rút thêm mệnh đề kỹ "
            "thuật nào.",
        ),
    )
