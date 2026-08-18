"""Phase 4C §7–§13, §22 — SECTION 7, đại vận: every decade, read in one order, on one layer.

What a decade section is allowed to be
--------------------------------------

A decade reading is **selection**, not calculation and not prophecy. Every line traces to a
canonical fact that already carried ``DECADE#n`` in its own layer field, through an approved claim,
to the renderer. Nothing here computes a boundary (:mod:`fate_reader.periods` owns those), maps a
palace (the canonical facts own that) or decides that a decade is good.

The eleven steps are a record, not a habit
------------------------------------------

§8 lists eleven things a decade reading must do and adds: *"do not skip steps merely because the
narrative would be shorter"*. A prose-first pipeline cannot honour that — a step that produced no
sentence is indistinguishable from a step nobody ran. So each step writes its outcome into
:attr:`DecadeReadingContext.steps`, and ``CHECKED_NONE_FOUND`` is a different, visible answer from
``NOT_CHECKED``.

Three things this section refuses, and why each is specific
-----------------------------------------------------------

**It will not call a natal star a decade star** (§10). The decade board *is* the natal board with a
different Mệnh on it, so the stars under the decade Mệnh are natal residents the decade activates.
Recording that as a decade resident is a rename away, and it is how "Kình Dương ở Ngọ" becomes "đại
vận có Kình Dương" — a sentence about a different object. Every natal fact this section touches is
therefore carried as an *activation* record with a rule id, never as a period fact.

**It will not complete a pattern across layers** (§11). Natal PatternDefinitions are not run over a
mixture of natal stars and decade transformations, because a cách is defined on one board.
:data:`fate_reader.composition.PERIOD_PATTERN_RULES` is empty, so the section presents the
structural facts separately and says so, rather than announcing "đại vận hình thành cách X".

**It will not say the decade is good** (§12). "Đại vận tốt", "phát tài", "tai họa" are
interpretations, and interpretations need a rule that does not exist. What survives is structural:
which cung and which theme the decade puts at the centre — and even that only because the
activation records license naming the palace.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import claims as fr_claims
from . import composition as comp
from . import composition_registry as cr
from . import canon
from . import palace_context as pc
from . import period_context as pctx
from . import periods as pr
from . import relevance as rel

SECTION_ID = cr.SECTION_DECADE
SECTION_TITLE_VI = "Đại vận"
RELEVANCE_SECTION_ID = rel.SECTION_DECADE

#: §12 — words a decade section may not use about a period while no interpretation rule exists.
#: Deliberately broader than Section 4's list: a period reading is where fortune-telling language
#: arrives if it arrives anywhere.
PERIOD_VERDICT_WORDS_VI = (
    "đại vận tốt", "đại vận xấu", "vận tốt", "vận xấu", "phát tài", "phát lộc", "tai họa",
    "hoạn nạn", "đại hạn xấu", "thăng quan", "phá sản", "làm ăn thất bại", "gặp may",
    "vận may", "xui xẻo", "hung vận", "cát vận",
)

#: §19 — event words no period section may assert without a named prediction rule. Listed here in
#: full because §19 lists them in full, and a partial copy is a list that quietly permits the rest.
EVENT_WORDS_VI = (
    "kết hôn", "ly hôn", "ly dị", "mất việc", "thăng chức", "phá sản", "tai nạn", "bệnh nặng",
    "qua đời", "tử vong", "sinh con", "mua nhà", "mua đất", "cưới",
)

BLOCKED_ASSERTIONS: tuple[str, ...] = (
    "DECADE_NO_QUALITY_VERDICT_WITHOUT_RULE",
    "DECADE_NO_EVENT_PREDICTION_WITHOUT_RULE",
    "DECADE_NO_MIXED_LAYER_PATTERN_COMPLETION",
    "DECADE_NATAL_STARS_ARE_ACTIVATED_NOT_RESIDENT",
    "DECADE_BAZI_OVERLAP_IS_NOT_SUPPORT",
)

FOCUS_LEAD_VI = ("Giai đoạn này đặt trọng tâm vào các cung dưới đây theo cấu trúc đại vận; đây là "
                 "mô tả cấu trúc, không phải dự đoán tốt xấu:")
NO_INTERPRETATION_VI = ("Bộ quy tắc hiện chưa có quy tắc luận giải có nguồn cho đại vận, nên mục "
                        "này chỉ công bố dữ kiện và không đưa ra nhận định hay dự đoán sự kiện.")
PATTERN_POLICY_VI = ("Các cách cục nguyên cục không được ghép với tứ hóa đại vận để tạo thành cách "
                     "mới; hai lớp được trình bày tách nhau.")
ACTIVATION_LEAD_VI = "Các cung nguyên cục được cấu trúc đại vận này chạm tới:"


class DecadeError(comp.CompositionError):
    """A decade reading that crossed a layer, qualified a period, or predicted an event."""


def _assert_period_language(where: str, lines) -> None:
    """§12/§19 — checked rather than trusted, because these lines are engine-written.

    Both lists are applied to every line the section emits, including the fixed copy above. A phrase
    that reads naturally in Vietnamese is exactly what would be added later to make a period section
    feel less clinical, and this is the gate that makes that edit fail instead of ship.
    """
    flat = comp._flatten(" ".join(lines))  # noqa: SLF001
    verdicts = [w for w in PERIOD_VERDICT_WORDS_VI if w in flat]
    if verdicts:
        raise DecadeError(
            f"{where}: câu đại vận mang nhận định {verdicts} mà chưa có quy tắc luận giải — §12"
        )
    events = [w for w in EVENT_WORDS_VI if w in flat]
    if events:
        raise DecadeError(
            f"{where}: câu đại vận dự đoán sự kiện {events} mà chưa có quy tắc — §19"
        )


@dataclass(frozen=True)
class DecadeComposition:
    """One built decade: its read model, its rendered subsection, and what it refused."""

    period: pr.PeriodRef
    reading_context: pctx.DecadeReadingContext
    subsection: comp.Subsection
    cross_check: pctx.BaziPeriodCrossCheck
    is_current: bool = False
    blocked_assertions: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "period": self.period.to_dict(),
            "readingContext": self.reading_context.to_dict(),
            "subsection": self.subsection.to_dict(),
            "crossCheck": self.cross_check.to_dict(),
            "isCurrent": self.is_current,
            "blockedAssertions": list(self.blocked_assertions),
        }


def _natal_palace_under(rctx: rel.RelevanceContext, palace_id: str) -> str:
    """The natal cung the decade Mệnh stands on — a *reference*, which is §10's whole point.

    The decade Mệnh occupies a branch, and that branch already has a natal palace on it. Naming that
    relationship is allowed and useful; collapsing it — treating the natal palace's residents as the
    decade's own — is not.
    """
    context = rctx.context_for(palace_id)
    return context.palace_ref.palace_id if context is not None else ""


def _activations(rctx: rel.RelevanceContext, binding: pctx.LayerBinding, menh_palace_id: str,
                 mapping_facts, transformation_facts) -> tuple[pctx.LayerActivation, ...]:
    """§18 — every natal palace this decade structurally touches, as records with a rule.

    Three kinds, and they are kept apart because they are different claims about the chart: the
    palace the decade Mệnh overlays, the palaces on its tam phương tứ chính, and the palaces a
    decade transformation lands on. A single "activated" bucket would let the weakest of the three
    borrow the authority of the strongest.

    Each activation cites the facts of *its own* cung — see
    :func:`fate_reader.period_context.mapping_facts_for_palace` for why sharing one fact set between
    them is both a miscitation and, downstream, a claim-id collision.
    """
    out: list[pctx.LayerActivation] = []
    if menh_palace_id:
        out.append(pctx.LayerActivation(
            source_layer=binding.layer_type,
            source_ref=binding.layer_instance_id,
            target_natal_palace_ref=menh_palace_id,
            activation_type=pctx.ACTIVATION_STRUCTURAL_OVERLAY,
            fact_ids=pctx.mapping_facts_for_palace(rctx, binding, menh_palace_id),
        ))
        for other in rel.tam_phuong_of(rctx, menh_palace_id):
            facts = pctx.mapping_facts_for_palace(rctx, binding, other)
            if not facts:
                # No mapping fact for that cung on this layer means nothing licenses saying the
                # decade reaches it. §18 is a permission, not an obligation: no record, no sentence.
                continue
            out.append(pctx.LayerActivation(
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
        out.append(pctx.LayerActivation(
            source_layer=binding.layer_type,
            source_ref=binding.layer_instance_id,
            target_natal_palace_ref=palace_id,
            activation_type=pctx.ACTIVATION_TRANSFORMATION,
            fact_ids=(fact_id,),
        ))
    # Deduplicated on identity, so one palace reached two ways is one activation of each type and
    # never two identical records inflating a count somebody might read as emphasis.
    seen: dict[str, pctx.LayerActivation] = {}
    for activation in out:
        seen.setdefault(activation.activation_id, activation)
    return tuple(seen.values())


def build_decade(ctx: comp.CompositionContext, period: pr.PeriodRef, *,
                 is_current: bool = False) -> DecadeComposition:
    """§8 — one đại vận, in the required order, with each step recorded."""
    rctx = pctx.relevance_context(ctx)
    binding = pctx.decade_binding(ctx, rctx, period)
    number = f"7.{period.index}"
    adopter = comp._section_role(SECTION_ID, number, comp.LAYER_TECHNICAL)  # noqa: SLF001
    steps: dict[str, str] = {name: pctx.STEP_NOT_CHECKED for name in pctx.DECADE_STEPS}

    # 1–2. The decade Mệnh, and the natal cung it stands on.
    menh_palace_id = rel.period_palace_id(rctx, binding.signature, "Mệnh")
    steps["1_DECADE_MENH"] = pctx.STEP_CHECKED if menh_palace_id else pctx.STEP_CHECKED_NONE_FOUND
    natal_under = _natal_palace_under(rctx, menh_palace_id) if menh_palace_id else ""
    steps["2_NATAL_PALACE_UNDER_DECADE_MENH"] = (
        pctx.STEP_CHECKED if natal_under else pctx.STEP_CHECKED_NONE_FOUND)

    # 3–4. The palace formula, and the trine/opposition, both through Phase 2's contexts.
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
    steps["3_DECADE_MENH_PALACE_CONTEXT"] = (
        pctx.STEP_CHECKED if context_refs else pctx.STEP_CHECKED_NONE_FOUND)
    steps["4_DECADE_TAM_PHUONG_TU_CHINH"] = (
        pctx.STEP_CHECKED if tam_phuong else pctx.STEP_CHECKED_NONE_FOUND)

    # 5–6. Tứ hóa and modifiers of *this* layer, by typed identity (§9).
    mapping_facts = pctx.facts_of_layer(rctx, binding, canon.FAMILY_PALACE_MAPPING)
    transformation_facts = pctx.facts_of_layer(rctx, binding, canon.FAMILY_TRANSFORMATION)
    modifier_facts = tuple(
        fact_id for fact_id in pctx.facts_of_layer(rctx, binding)
        if fact_id not in mapping_facts and fact_id not in transformation_facts
    )
    steps["5_DECADE_TRANSFORMATIONS"] = (
        pctx.STEP_CHECKED if transformation_facts else pctx.STEP_CHECKED_NONE_FOUND)
    steps["6_DECADE_MODIFIERS"] = (
        pctx.STEP_CHECKED if modifier_facts else pctx.STEP_CHECKED_NONE_FOUND)

    # 7. Patterns — checked, and withheld, because no same-layer decade rule exists (§11).
    steps["7_PATTERN_REFERENCES_SAME_LAYER"] = (
        pctx.STEP_CHECKED if comp.PERIOD_PATTERN_RULES else pctx.STEP_UNLICENSED)

    # 8. Which natal palaces this decade structurally activates (§18).
    activations = _activations(rctx, binding, menh_palace_id, mapping_facts, transformation_facts)
    steps["8_ACTIVATED_NATAL_PALACES"] = (
        pctx.STEP_CHECKED if activations else pctx.STEP_CHECKED_NONE_FOUND)

    # §24 — facts become claims before they become sentences. One claim per canonical fact, each
    # carrying this decade's layer signature, so a claim of DECADE#2 can never render under
    # DECADE#4 even when the two share stems and branches.
    claims: list[fr_claims.ApprovedClaim] = []
    for fact_id in mapping_facts:
        claims.append(pctx.period_claim(
            ctx.catalogue, kind=pctx.KIND_DECADE_MAPPING,
            text_vi=pctx.fact_text(rctx, fact_id), fact_ids=(fact_id,),
            binding=binding, adopter=adopter))
    for fact_id in transformation_facts:
        claims.append(pctx.period_claim(
            ctx.catalogue, kind=pctx.KIND_DECADE_TRANSFORMATION,
            text_vi=pctx.fact_text(rctx, fact_id), fact_ids=(fact_id,),
            binding=binding, adopter=adopter))
    for activation in activations:
        claims.append(pctx.period_claim(
            ctx.catalogue, kind=pctx.KIND_PERIOD_ACTIVATION,
            text_vi=(f"[{binding.signature}] cung {activation.target_natal_palace_ref} được cấu "
                     f"trúc đại vận chạm tới ({activation.activation_type})"),
            fact_ids=activation.fact_ids, binding=binding, adopter=adopter,
            rule_id=pctx.RULE_PERIOD_ACTIVATION))

    # 9. Themes — structural only, and only where an activation licenses naming the palace (§12).
    interpretation_lines: list[str] = [NO_INTERPRETATION_VI, PATTERN_POLICY_VI]
    if activations:
        interpretation_lines.append(FOCUS_LEAD_VI)
        interpretation_lines.append(ACTIVATION_LEAD_VI)
        for activation in activations:
            interpretation_lines.append(
                f"• {activation.target_natal_palace_ref} ({activation.activation_type})")
    steps["9_THEMES_FROM_LICENSED_CLAIMS"] = (
        pctx.STEP_CHECKED if activations else pctx.STEP_CHECKED_NONE_FOUND)

    # 10. Bát Tự — mandatory for every decade, and never merged (§13).
    cross = pctx.bazi_cross_check(period, ctx.snapshot)
    steps["10_BAZI_PERIOD_CROSS_CHECK"] = pctx.STEP_CHECKED

    # 11. The plain summary, from this decade's claims only (§21).
    summary = comp.plain_summary(number, claims[:6],
                                 technical_chars=sum(len(c.text_vi) for c in claims))
    steps["11_PLAIN_SUMMARY"] = pctx.STEP_CHECKED if claims else pctx.STEP_CHECKED_NONE_FOUND

    technical_lines = tuple(claim.text_vi for claim in claims)
    _assert_period_language(f"{SECTION_ID}/{number}",
                            (*technical_lines, *interpretation_lines, *cross.lines_vi,
                             cross.note_vi, summary.text_vi))

    relevance_set = ctx.relevance(RELEVANCE_SECTION_ID)
    completeness = rel.COMPLETE if menh_palace_id else rel.ERROR

    subsection = comp.Subsection(
        number=number,
        title_vi=f"{period.span_vi()}",
        technical_claim_ids=tuple(c.claim_id for c in claims),
        technical_lines_vi=technical_lines,
        interpretation_claim_ids=(),
        interpretation_status=comp.INTERPRETATION_FACT_ONLY,
        interpretation_lines_vi=tuple(interpretation_lines),
        cross_check=comp.BaziCrossCheck(
            subsection=number,
            verdict=pctx.CROSS_CHECK_NONE,
            # The Bát Tự *facts* a section may quote are Phase 3D's ``BAZI_CROSS_CHECK`` selection
            # and nothing else — that invariant holds for a period section exactly as for a natal
            # one, and it is why the luck-pillar spans are not smuggled in here as fact ids. They
            # are periods, not facts: they live in ``DecadeReadingContext.bazi_period_refs`` and are
            # printed in the lines below, where a reader can see both clocks side by side.
            bazi_fact_ids=tuple(dict.fromkeys(
                fact_id for record in ctx.bazi().bazi_records for fact_id in record.fact_ids)),
            bazi_lines_vi=cross.lines_vi,
            rule_id="",
            note_vi=cross.note_vi,
        ),
        summary=summary,
        facets_checked=dict(steps),
    )

    reading_context = pctx.DecadeReadingContext(
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        period_ref=period,
        binding=binding,
        decade_menh_palace_ref=menh_palace_id,
        natal_palace_under_decade_menh=natal_under,
        palace_context_refs=tuple(context_refs),
        transformation_fact_refs=transformation_facts,
        modifier_fact_refs=modifier_facts,
        activated_natal_palace_refs=tuple(
            dict.fromkeys(a.target_natal_palace_ref for a in activations)),
        activations=activations,
        ontology_concept_refs=(),
        technical_claim_ids=tuple(c.claim_id for c in claims),
        interpretation_claim_ids=(),
        bazi_period_refs=tuple(p.period_id for p in cross.bazi_periods),
        completeness=completeness,
        steps=steps,
    )

    return DecadeComposition(
        period=period,
        reading_context=reading_context,
        subsection=subsection,
        cross_check=cross,
        is_current=is_current,
        blocked_assertions=BLOCKED_ASSERTIONS,
    )


def build_decades(ctx: comp.CompositionContext) -> list[DecadeComposition]:
    """§22 — every đại vận the registry declares, all through the same engine.

    The current decade is *identified* and not special-cased: §22 forbids hand-coded current-decade
    logic, so ``is_current`` is a flag on an otherwise identical composition. A product that wants
    to display it larger may; the engine that produced it is the same one.
    """
    current = pctx.active_decade(ctx)
    current_id = current.period_id if current else ""
    return [
        build_decade(ctx, period, is_current=(period.period_id == current_id))
        for period in pctx.decade_periods(ctx)
    ]


def build(ctx: comp.CompositionContext) -> comp.ReportSection:
    """§7–§13 — the DECADE section of ``NEW_FRAMEWORK_V1``."""
    relevance_set = ctx.relevance(RELEVANCE_SECTION_ID)
    decades = build_decades(ctx)
    if not decades:
        raise DecadeError(
            f"{SECTION_ID}: lá số không có đại vận nào trong registry PeriodRef — §22"
        )

    technical: list[str] = []
    summary_ids: list[str] = []
    blocked: list[str] = []
    completeness = rel.COMPLETE
    for decade in decades:
        technical.extend(decade.subsection.technical_claim_ids)
        if decade.subsection.summary is not None:
            summary_ids.extend(decade.subsection.summary.claim_ids)
        blocked.extend(decade.blocked_assertions)
        if decade.reading_context.completeness == rel.ERROR:
            completeness = rel.ERROR

    return comp.ReportSection(
        section_id=SECTION_ID,
        title_vi=SECTION_TITLE_VI,
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        relevance_set_id=f"{relevance_set.section_id}@{relevance_set.registry_hash}",
        technical_claim_ids=tuple(dict.fromkeys(technical)),
        interpretation_claim_ids=(),
        bazi_cross_check=decades[0].subsection.cross_check,
        summary_claim_ids=tuple(dict.fromkeys(summary_ids)),
        completeness=completeness,
        source_status=comp.source_status_for(relevance_set),
        subsections=tuple(d.subsection for d in decades),
        synthesis=None,
        blocked_assertions=tuple(dict.fromkeys(blocked)),
        source_pending_components=tuple(relevance_set.completeness_detail),
    )


def manifest(ctx: comp.CompositionContext) -> dict:
    """The §7 read models as data, for the audit appendix and the package tool."""
    decades = build_decades(ctx)
    return {
        "sectionId": SECTION_ID,
        "decadeCount": len(decades),
        "decades": [d.to_dict() for d in decades],
    }
