"""Phase 4C §14–§21, §23 — SECTION 8, lưu niên: one year, inside one decade, on one layer.

The identity that makes this section safe
-----------------------------------------

§16 asks for an annual fact to bind three things: the **year**, the **active decade**, and the
**annual layer**. Not two. A fact bound to year alone would let 2026 and 2027 share facts the moment
their stems repeated; a fact bound to layer alone would float free of the decade that contains it,
which §14's read model needs in order to place the year at all. So :class:`AnnualReadingContext`
carries all three, and the layer binding compares typed identity — ``ANNUAL:2026`` — never a branch
or a can.

Only the viewing year is rendered
---------------------------------

§23 is explicit: render the years the product asks for, and the default production report renders
the current viewing year. Generating a decade's worth of annual prose "while we are here" is both
expensive and wrong — none of it was requested, and every extra year is another surface on which
the adjacent-year leak §16 forbids could appear. Audit artefacts may sweep more years; that is a
tool's job, and :func:`build_year` takes the year as an argument so the tool can.

What it will not say
--------------------

**No event.** §19 lists ten — marriage, divorce, job loss, promotion, bankruptcy, accident, illness,
death, childbirth, property — and says none may be predicted from one annual star, hóa or fact.
:data:`fate_reader.composition.EVENT_PREDICTION_RULES` is empty, so none may be predicted from any
number of them either, and the gate applies to every line the section emits.

**No cross-layer conclusion.** §17 draws the line precisely: displaying a natal fact, a decade fact
and an annual fact as three traceable records is *selection* and is allowed; combining them into a
fourth technical claim is *synthesis* and is denied by default. This section therefore lists the
layers separately, labelled, and never joins them.

**No promotion of adjacency to agreement.** §20: the Bát Tự year is quoted exactly, and the same
branch, the same element or a xung does not become confirmation or a bad omen. Without a rule, the
verdict is ``NO_DIRECT_CORRESPONDENCE``.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import canon
from . import claims as fr_claims
from . import composition as comp
from . import composition_registry as cr
from . import palace_context as pc
from . import period_context as pctx
from . import periods as pr
from . import relevance as rel
from .decade import EVENT_WORDS_VI, PERIOD_VERDICT_WORDS_VI

SECTION_ID = cr.SECTION_ANNUAL
SECTION_TITLE_VI = "Lưu niên"
RELEVANCE_SECTION_ID = rel.SECTION_ANNUAL

#: §19 — the annual layer is where event prediction is most tempting, so the same two word lists as
#: the decade section apply here, imported rather than restated. Two copies of a prohibition are two
#: things to keep in step, and the copy that is forgotten is the one that lets the sentence through.
ANNUAL_VERDICT_WORDS_VI = PERIOD_VERDICT_WORDS_VI
ANNUAL_EVENT_WORDS_VI = EVENT_WORDS_VI

BLOCKED_ASSERTIONS: tuple[str, ...] = (
    "ANNUAL_NO_EVENT_PREDICTION_WITHOUT_RULE",
    "ANNUAL_NO_QUALITY_VERDICT_WITHOUT_RULE",
    "ANNUAL_NO_CROSS_LAYER_SYNTHESIS_WITHOUT_RULE",
    "ANNUAL_NO_ADJACENT_YEAR_FACTS",
    "ANNUAL_BAZI_ADJACENCY_IS_NOT_CONFIRMATION",
)

LAYER_LABELS_VI = {
    rel.LAYER_NATAL: "Nguyên cục (năng lực / cấu trúc nền)",
    rel.LAYER_DECADE: "Đại vận (bối cảnh giai đoạn)",
    rel.LAYER_ANNUAL: "Lưu niên (thời điểm / kích hoạt)",
}

FRAMEWORK_NOTE_VI = ("Ba lớp dưới đây được trình bày tách nhau: nguyên cục là cấu trúc nền, đại vận "
                     "là bối cảnh, lưu niên là thời điểm. Đây là cách sắp xếp để đọc, không phải "
                     "quy tắc cho phép cộng ba lớp lại thành một kết luận kỹ thuật mới.")
NO_INTERPRETATION_VI = ("Bộ quy tắc hiện chưa có quy tắc luận giải có nguồn cho lưu niên, nên mục "
                        "này chỉ công bố dữ kiện của đúng năm xem và không dự đoán sự việc nào.")
OVERLAP_LEAD_VI = "Phần chồng lấn với đại vận đang hiệu lực:"


class AnnualError(comp.CompositionError):
    """An annual reading that leaked a year, joined two layers, or predicted an event."""


def _assert_annual_language(where: str, lines) -> None:
    flat = comp._flatten(" ".join(lines))  # noqa: SLF001
    verdicts = [w for w in ANNUAL_VERDICT_WORDS_VI if w in flat]
    if verdicts:
        raise AnnualError(
            f"{where}: câu lưu niên mang nhận định {verdicts} mà chưa có quy tắc luận giải — §10/§12"
        )
    events = [w for w in ANNUAL_EVENT_WORDS_VI if w in flat]
    if events:
        raise AnnualError(f"{where}: câu lưu niên dự đoán sự kiện {events} mà chưa có quy tắc — §19")


@dataclass(frozen=True)
class AnnualComposition:
    """One built year: its read model, its rendered subsection, and what it refused."""

    year: int
    reading_context: pctx.AnnualReadingContext
    subsection: comp.Subsection
    cross_check: pctx.BaziPeriodCrossCheck | None = None
    blocked_assertions: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "year": self.year,
            "readingContext": self.reading_context.to_dict(),
            "subsection": self.subsection.to_dict(),
            "crossCheck": self.cross_check.to_dict() if self.cross_check else None,
            "blockedAssertions": list(self.blocked_assertions),
        }


def _decade_for_year(ctx: comp.CompositionContext, year: int) -> pr.PeriodRef | None:
    """§15.1 — place the year inside the đại vận that contains it, from the canonical registry."""
    for period in pctx.decade_periods(ctx):
        if period.covers_year(year):
            return period
    return None


def build_year(ctx: comp.CompositionContext, year: int) -> AnnualComposition:
    """§15 — one lưu niên, in the required order, with each step recorded."""
    rctx = pctx.relevance_context(ctx)
    decade = _decade_for_year(ctx, year)
    binding = pctx.annual_binding(ctx, rctx, year, decade)
    number = f"8.{year}"
    adopter = comp._section_role(SECTION_ID, number, comp.LAYER_TECHNICAL)  # noqa: SLF001
    steps: dict[str, str] = {name: pctx.STEP_NOT_CHECKED for name in pctx.ANNUAL_STEPS}

    steps["1_YEAR_INSIDE_ACTIVE_DECADE"] = (
        pctx.STEP_CHECKED if decade is not None else pctx.STEP_CHECKED_NONE_FOUND)

    # 2–4. Lưu Mệnh, its palace formula, its tam phương tứ chính.
    menh_palace_id = rel.period_palace_id(rctx, binding.signature, "Mệnh")
    steps["2_LUU_MENH"] = pctx.STEP_CHECKED if menh_palace_id else pctx.STEP_CHECKED_NONE_FOUND
    context_refs: list[str] = []
    tam_phuong: tuple[str, ...] = ()
    if menh_palace_id:
        context = rctx.context_for(menh_palace_id)
        if context is not None:
            context_refs.append(context.context_id)
        tam_phuong = rel.tam_phuong_of(rctx, menh_palace_id)
        for palace_id in tam_phuong:
            other = rctx.context_for(palace_id)
            if other is not None and other.context_id not in context_refs:
                context_refs.append(other.context_id)
    steps["3_ANNUAL_PALACE_CONTEXT"] = (
        pctx.STEP_CHECKED if context_refs else pctx.STEP_CHECKED_NONE_FOUND)
    steps["4_ANNUAL_TAM_PHUONG_TU_CHINH"] = (
        pctx.STEP_CHECKED if tam_phuong else pctx.STEP_CHECKED_NONE_FOUND)

    # 5–6. This year's tứ hóa and this year's other facts — by typed identity, so the adjacent year
    # cannot contribute one of them (§16).
    mapping_facts = pctx.facts_of_layer(rctx, binding, canon.FAMILY_PALACE_MAPPING)
    transformation_facts = pctx.facts_of_layer(rctx, binding, canon.FAMILY_TRANSFORMATION)
    star_facts = tuple(
        fact_id for fact_id in pctx.facts_of_layer(rctx, binding)
        if fact_id not in mapping_facts and fact_id not in transformation_facts
    )
    steps["5_ANNUAL_TRANSFORMATIONS"] = (
        pctx.STEP_CHECKED if transformation_facts else pctx.STEP_CHECKED_NONE_FOUND)
    steps["6_ANNUAL_STAR_FACTS"] = (
        pctx.STEP_CHECKED if star_facts else pctx.STEP_CHECKED_NONE_FOUND)

    # 7. Natal palaces this year structurally touches (§18) — records, never prose.
    activations: list[pctx.LayerActivation] = []
    if menh_palace_id:
        activations.append(pctx.LayerActivation(
            source_layer=binding.layer_type,
            source_ref=binding.layer_instance_id,
            target_natal_palace_ref=menh_palace_id,
            activation_type=pctx.ACTIVATION_STRUCTURAL_OVERLAY,
            fact_ids=pctx.mapping_facts_for_palace(rctx, binding, menh_palace_id),
        ))
        for other in tam_phuong:
            facts = pctx.mapping_facts_for_palace(rctx, binding, other)
            if not facts:
                continue
            activations.append(pctx.LayerActivation(
                source_layer=binding.layer_type,
                source_ref=binding.layer_instance_id,
                target_natal_palace_ref=other,
                activation_type=pctx.ACTIVATION_TAM_PHUONG,
                fact_ids=facts,
            ))
    for fact_id in transformation_facts:
        fact = rctx.fact_index.get(fact_id) or {}
        branch = (fact.get("detail") or {}).get("branch")
        if branch is None:
            continue
        try:
            palace_id = rctx.contexts.by_branch(int(branch)).palace_ref.palace_id
        except (pc.PalaceContextError, TypeError, ValueError):
            continue
        activations.append(pctx.LayerActivation(
            source_layer=binding.layer_type,
            source_ref=binding.layer_instance_id,
            target_natal_palace_ref=palace_id,
            activation_type=pctx.ACTIVATION_TRANSFORMATION,
            fact_ids=(fact_id,),
        ))
    unique: dict[str, pctx.LayerActivation] = {}
    for activation in activations:
        unique.setdefault(activation.activation_id, activation)
    activations = list(unique.values())
    steps["7_ACTIVATED_NATAL_PALACES"] = (
        pctx.STEP_CHECKED if activations else pctx.STEP_CHECKED_NONE_FOUND)

    # 8. Overlap with the active decade — displayed as a separate, labelled layer (§17).
    decade_binding = None
    decade_facts: tuple[str, ...] = ()
    if decade is not None:
        decade_binding = pctx.decade_binding(ctx, rctx, decade)
        decade_facts = pctx.facts_of_layer(rctx, decade_binding, canon.FAMILY_TRANSFORMATION)
    steps["8_DECADE_OVERLAP"] = (
        pctx.STEP_CHECKED if decade is not None else pctx.STEP_CHECKED_NONE_FOUND)

    # 9. Patterns — same-layer only, and no annual PatternDefinition exists (§11 applies here too).
    steps["9_PATTERN_REFERENCES_SAME_LAYER"] = (
        pctx.STEP_CHECKED if comp.PERIOD_PATTERN_RULES else pctx.STEP_UNLICENSED)

    # §24 — every annual assertion is a claim first, carrying this year's layer signature.
    claims: list[fr_claims.ApprovedClaim] = []
    for fact_id in mapping_facts:
        claims.append(pctx.period_claim(
            ctx.catalogue, kind=pctx.KIND_ANNUAL_MAPPING,
            text_vi=pctx.fact_text(rctx, fact_id), fact_ids=(fact_id,),
            binding=binding, adopter=adopter))
    for fact_id in transformation_facts:
        claims.append(pctx.period_claim(
            ctx.catalogue, kind=pctx.KIND_ANNUAL_TRANSFORMATION,
            text_vi=pctx.fact_text(rctx, fact_id), fact_ids=(fact_id,),
            binding=binding, adopter=adopter))
    for activation in activations:
        claims.append(pctx.period_claim(
            ctx.catalogue, kind=pctx.KIND_PERIOD_ACTIVATION,
            text_vi=(f"[{binding.signature}] cung {activation.target_natal_palace_ref} được cấu "
                     f"trúc lưu niên chạm tới ({activation.activation_type})"),
            fact_ids=activation.fact_ids, binding=binding, adopter=adopter,
            rule_id=pctx.RULE_PERIOD_ACTIVATION))

    # 10. Opportunities and pressures — withheld, because no licensed interpretation exists (§15.10).
    interpretation_lines: list[str] = [NO_INTERPRETATION_VI, FRAMEWORK_NOTE_VI]
    if decade is not None:
        interpretation_lines.append(OVERLAP_LEAD_VI)
        interpretation_lines.append(f"• {LAYER_LABELS_VI[rel.LAYER_DECADE]}: {decade.span_vi()}")
        interpretation_lines.append(
            f"• {LAYER_LABELS_VI[rel.LAYER_ANNUAL]}: năm {year}, lớp {binding.signature}")
    steps["10_OPPORTUNITIES_ONLY_IF_LICENSED"] = (
        pctx.STEP_CHECKED if comp.INTERPRETATION_RULES else pctx.STEP_UNLICENSED)

    # 11. Bát Tự for the year — the canonical facts, exactly, with adjacency kept out of it (§20).
    cross = pctx.bazi_cross_check(decade, ctx.snapshot) if decade is not None else None
    bazi_lines: list[str] = []
    bazi_year_facts: tuple[str, ...] = tuple(dict.fromkeys(
        fact_id for record in ctx.bazi().bazi_records for fact_id in record.fact_ids))
    if cross is not None:
        bazi_lines.extend(cross.lines_vi)
    bazi_lines.append(
        "Dữ kiện Bát Tự của năm được giữ nguyên theo hệ Bát Tự; trùng chi, trùng hành hay xung "
        "không được coi là xác nhận hay điềm xấu khi chưa có quy tắc liên hệ hai hệ.")
    steps["11_BAZI_YEAR_CROSS_CHECK"] = pctx.STEP_CHECKED

    # 12. The plain summary, from this year's claims only (§21).
    summary = comp.plain_summary(number, claims[:6],
                                 technical_chars=sum(len(c.text_vi) for c in claims))
    steps["12_PLAIN_SUMMARY"] = pctx.STEP_CHECKED if claims else pctx.STEP_CHECKED_NONE_FOUND

    technical_lines = tuple(claim.text_vi for claim in claims)
    _assert_annual_language(f"{SECTION_ID}/{number}",
                            (*technical_lines, *interpretation_lines, *bazi_lines,
                             summary.text_vi))

    relevance_set = ctx.relevance(RELEVANCE_SECTION_ID)
    completeness = rel.COMPLETE if (menh_palace_id and decade is not None) else rel.ERROR

    subsection = comp.Subsection(
        number=number,
        title_vi=f"Lưu niên {year}",
        technical_claim_ids=tuple(c.claim_id for c in claims),
        technical_lines_vi=technical_lines,
        interpretation_claim_ids=(),
        interpretation_status=comp.INTERPRETATION_FACT_ONLY,
        interpretation_lines_vi=tuple(interpretation_lines),
        cross_check=comp.BaziCrossCheck(
            subsection=number,
            verdict=pctx.CROSS_CHECK_NONE,
            # Phase 3D's selection, same as everywhere else — the luck-pillar spans are periods, and
            # they are carried as ``bazi_year_fact_refs``/``bazi_period_refs`` on the read model.
            bazi_fact_ids=tuple(dict.fromkeys(
                fact_id for record in ctx.bazi().bazi_records for fact_id in record.fact_ids)),
            bazi_lines_vi=tuple(bazi_lines),
            rule_id="",
            note_vi=(cross.note_vi if cross else
                     "Không xác định được đại vận chứa năm này nên không có ô đối chiếu trụ vận."),
        ),
        summary=summary,
        facets_checked=dict(steps),
    )

    reading_context = pctx.AnnualReadingContext(
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        year=year,
        active_decade_period_ref=decade,
        binding=binding,
        annual_menh_palace_ref=menh_palace_id,
        palace_context_refs=tuple(context_refs),
        annual_transformation_fact_refs=transformation_facts,
        annual_star_fact_refs=star_facts,
        activated_natal_palace_refs=tuple(
            dict.fromkeys(a.target_natal_palace_ref for a in activations)),
        decade_overlap_refs=decade_facts,
        activations=tuple(activations),
        ontology_concept_refs=(),
        technical_claim_ids=tuple(c.claim_id for c in claims),
        interpretation_claim_ids=(),
        bazi_year_fact_refs=bazi_year_facts,
        completeness=completeness,
        steps=steps,
    )

    return AnnualComposition(
        year=year,
        reading_context=reading_context,
        subsection=subsection,
        cross_check=cross,
        blocked_assertions=BLOCKED_ASSERTIONS,
    )


def rendered_years(ctx: comp.CompositionContext) -> tuple[int, ...]:
    """§23 — the years the production report renders. The viewing year, and only it."""
    year = pctx.view_year(ctx)
    return (year,) if year is not None else ()


def build_years(ctx: comp.CompositionContext, years=None) -> list[AnnualComposition]:
    chosen = tuple(years) if years is not None else rendered_years(ctx)
    return [build_year(ctx, int(year)) for year in chosen]


def build(ctx: comp.CompositionContext, *, years=None) -> comp.ReportSection:
    """§14–§21 — the ANNUAL section of ``NEW_FRAMEWORK_V1``."""
    relevance_set = ctx.relevance(RELEVANCE_SECTION_ID)
    built = build_years(ctx, years)
    if not built:
        raise AnnualError(
            f"{SECTION_ID}: lá số không có năm xem, nên không dựng được mục lưu niên — §23"
        )

    technical: list[str] = []
    summary_ids: list[str] = []
    blocked: list[str] = []
    completeness = rel.COMPLETE
    for annual in built:
        technical.extend(annual.subsection.technical_claim_ids)
        if annual.subsection.summary is not None:
            summary_ids.extend(annual.subsection.summary.claim_ids)
        blocked.extend(annual.blocked_assertions)
        if annual.reading_context.completeness == rel.ERROR:
            completeness = rel.ERROR

    return comp.ReportSection(
        section_id=SECTION_ID,
        title_vi=SECTION_TITLE_VI,
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        relevance_set_id=f"{relevance_set.section_id}@{relevance_set.registry_hash}",
        technical_claim_ids=tuple(dict.fromkeys(technical)),
        interpretation_claim_ids=(),
        bazi_cross_check=built[0].subsection.cross_check,
        summary_claim_ids=tuple(dict.fromkeys(summary_ids)),
        completeness=completeness,
        source_status=comp.source_status_for(relevance_set),
        subsections=tuple(a.subsection for a in built),
        synthesis=None,
        blocked_assertions=tuple(dict.fromkeys(blocked)),
        source_pending_components=tuple(relevance_set.completeness_detail),
    )


def manifest(ctx: comp.CompositionContext, *, years=None) -> dict:
    """The §14 read models as data, for the audit appendix and the package tool."""
    built = build_years(ctx, years)
    return {
        "sectionId": SECTION_ID,
        "renderedYears": [a.year for a in built],
        "years": [a.to_dict() for a in built],
    }
