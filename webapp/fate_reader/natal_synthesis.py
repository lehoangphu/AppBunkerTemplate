"""Phase 4C §5/§6 — SECTION 6, tổng hợp nguyên cục: what a synthesis may be with no synthesis rule.

The one decision this module makes
----------------------------------

:data:`fate_reader.composition.SYNTHESIS_RULES` is empty. §5 says that in that state the section
must **not** create new technical conclusions, and may instead offer a *structured editorial*
synthesis. So this section reads the claims Sections 2–5 already published and does three things
that are not conclusions:

- names the structural themes those claims are about;
- says which facts recur across independent sections;
- says which areas several sections emphasised.

and then stops. ``output_claim_ids`` is empty and stays empty while no rule exists — the moment it
were not, the section would have authored a technical claim, which is the thing §5 forbids.

The sentence that is easiest to write and hardest to justify
------------------------------------------------------------

"Điều này lặp lại ở ba mục nên là điểm mạnh nổi bật." §5 addresses it directly: *"repeated across
sections" does not mean "therefore stronger" unless a rule exists*. Repetition here is a property of
the **dependency registry** — Mệnh is read by the core section and by half the topics, so anything
about Mệnh will recur — and reading strength out of it would be reading the report's own shape back
as a finding about the person. So recurrence is reported as recurrence, in those words, and
:func:`_assert_no_amplification` fails the build if an amplifying phrase reaches the text.

Why it takes claim ids and not sentences
----------------------------------------

Every input is an approved claim id and every output line is either fixed copy or a rendering of
those claims. There is no path from the chart into this section, so it cannot reach a star Section 3
declined to publish — and the adoption relation (§3) is what lets one claim be an input here *and*
in Section 3 and in two topics, without duplicating it or losing track of who used it.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import claims as fr_claims
from . import composition as comp
from . import composition_registry as cr
from . import relevance as rel
from . import reportability as rp

SECTION_ID = cr.SECTION_NATAL_SYNTHESIS
SECTION_TITLE_VI = "Tổng hợp nguyên cục"
RELEVANCE_SECTION_ID = rel.SECTION_NATAL_SYNTHESIS

#: §5 — the sections whose approved claims this one synthesises. Sections 2–5, as §5 lists them.
SOURCE_SECTION_IDS: tuple[str, ...] = (
    cr.SECTION_FOUNDATION,
    cr.SECTION_CORE_MENH_THAN_PHUC,
    cr.SECTION_PATTERNS_AND_HIGHLIGHTS,
    cr.SECTION_TOPICS,
)

#: §6 — the six parts, in order. A part with nothing licensed to say is *still rendered*, with the
#: reason, because §6.F asks for "những điểm chưa đủ rule/source để kết luận" rendered naturally.
PART_NATURE = "6.1"
PART_STRENGTHS = "6.2"
PART_TENSIONS = "6.3"
PART_CAREER_FINANCE = "6.4"
PART_LIFE = "6.5"
PART_UNRESOLVED = "6.6"

PART_TITLES_VI = {
    PART_NATURE: "Bản chất & năng lực nổi bật",
    PART_STRENGTHS: "Điểm mạnh có thể phát huy",
    PART_TENSIONS: "Điểm yếu / mâu thuẫn cần quản lý",
    PART_CAREER_FINANCE: "Sự nghiệp & tài chính",
    PART_LIFE: "Tình cảm / gia đình / sức khỏe",
    PART_UNRESOLVED: "Những điểm chưa đủ căn cứ để kết luận",
}

PART_ORDER = (PART_NATURE, PART_STRENGTHS, PART_TENSIONS, PART_CAREER_FINANCE, PART_LIFE,
              PART_UNRESOLVED)

#: §6.B/§6.C — the two parts that exist only under a licensed interpretation. With none, they say so
#: in the reader's own language rather than printing a status code (§6.F, "not as internal codes").
UNLICENSED_VI = {
    PART_STRENGTHS: ("Phần này cần một quy tắc luận giải có nguồn để nói điều gì là điểm mạnh; bộ "
                     "quy tắc hiện chưa có quy tắc nào như vậy, nên mục này không đưa ra đánh giá."),
    PART_TENSIONS: ("Tương tự, việc gọi một cấu trúc là điểm yếu hay mâu thuẫn cần quy tắc có "
                    "nguồn; chưa có, nên phần này dừng ở việc nêu các dữ kiện đã được duyệt."),
}

TOPIC_REFERENCE_VI = {
    PART_CAREER_FINANCE: ("Các dữ kiện về sự nghiệp và tài chính đã được trình bày đầy đủ ở mục 5.2 "
                          "và 5.3; phần này chỉ dẫn lại, không thêm kết luận mới."),
    PART_LIFE: ("Các dữ kiện về tình cảm, gia đình và sức khỏe đã được trình bày ở mục 5.4, 5.5 và "
                "5.9; phần này chỉ dẫn lại, không thêm kết luận mới."),
}

NATURE_LEAD_VI = ("Phần tổng hợp này chỉ sắp xếp lại những dữ kiện đã được duyệt ở các mục trước; "
                  "không có dữ kiện tử vi nào được tính thêm ở đây.")

RECURRENCE_LEAD_VI = ("Những dữ kiện dưới đây được nhiều mục độc lập cùng đọc tới. Việc một dữ kiện "
                      "xuất hiện ở nhiều mục là do khung phụ thuộc của từng mục, không có nghĩa là "
                      "dữ kiện đó mạnh hơn:")

UNRESOLVED_LEAD_VI = ("Những điều sau đây lá số có nêu dữ kiện nhưng bộ quy tắc chưa đủ căn cứ để "
                      "kết luận, nên báo cáo để nguyên chứ không suy đoán:")

#: §5 — phrases that turn recurrence into strength. Checked rather than trusted: the lines here are
#: engine-written, so one of these appearing would be an engine bug, and it is exactly the kind a
#: later edit introduces while making the prose read better.
AMPLIFYING_WORDS_VI = (
    "nên càng", "vì vậy càng", "do đó mạnh", "càng mạnh", "khẳng định thêm", "củng cố thêm",
    "chứng tỏ", "cho thấy rõ", "nổi bật hơn hẳn", "đặc biệt mạnh", "rất mạnh",
)

BLOCKED_ASSERTIONS: tuple[str, ...] = (
    "NATAL_SYNTHESIS_NO_TECHNICAL_CONCLUSION_WITHOUT_RULE",
    "NATAL_SYNTHESIS_RECURRENCE_IS_NOT_STRENGTH",
    "NATAL_SYNTHESIS_NO_PERSONALITY_VERDICT",
)


class SynthesisError(comp.CompositionError):
    """A synthesis that concluded something. Never downgraded to a warning."""


def _assert_no_amplification(lines) -> None:
    flat = comp._flatten(" ".join(lines))  # noqa: SLF001 — one flattener for the whole phase
    offending = [word for word in AMPLIFYING_WORDS_VI if word in flat]
    if offending:
        raise SynthesisError(
            f"{SECTION_ID}: câu tổng hợp mang chữ khuếch đại {offending} mà chưa có quy tắc tổng "
            f"hợp — §5 cấm biến 'lặp lại' thành 'mạnh hơn'"
        )


@dataclass(frozen=True)
class NatalSynthesisContext:
    """§5 — the read model. Inputs, rules, outputs, and what stayed unresolved.

    ``synthesis_rule_ids`` empty and ``output_claim_ids`` empty is the *expected* pairing, not a
    degenerate one, and :meth:`__post_init__` refuses the combination that would matter: outputs
    without a rule.
    """

    semantic_snapshot_id: str
    provenance_hash: str
    source_section_ids: tuple[str, ...] = ()
    input_claim_ids: tuple[str, ...] = ()
    synthesis_rule_ids: tuple[str, ...] = ()
    output_claim_ids: tuple[str, ...] = ()
    recurring_claim_ids: tuple[str, ...] = ()
    unresolved_tensions: tuple[str, ...] = ()
    completeness: str = rel.ERROR

    def __post_init__(self) -> None:
        if self.output_claim_ids and not self.synthesis_rule_ids:
            raise SynthesisError(
                "NatalSynthesisContext sinh claim mới mà không có quy tắc tổng hợp có tên — §5"
            )

    def to_dict(self) -> dict:
        return {
            "semanticSnapshotId": self.semantic_snapshot_id,
            "provenanceHash": self.provenance_hash,
            "sourceSectionIds": list(self.source_section_ids),
            "inputClaimIds": list(self.input_claim_ids),
            "synthesisRuleIds": list(self.synthesis_rule_ids),
            "outputClaimIds": list(self.output_claim_ids),
            "recurringClaimIds": list(self.recurring_claim_ids),
            "unresolvedTensions": list(self.unresolved_tensions),
            "completeness": self.completeness,
        }


def _adopter(part: str) -> str:
    return comp._section_role(SECTION_ID, part, comp.LAYER_TECHNICAL)  # noqa: SLF001


def _input_claims(ctx: comp.CompositionContext) -> list[fr_claims.ApprovedClaim]:
    """The claims this section may synthesise: its own relevance set, narrowed as everywhere else."""
    relevance_set = ctx.relevance(RELEVANCE_SECTION_ID)
    out: list[fr_claims.ApprovedClaim] = []
    for claim in ctx.claims_for(relevance_set):
        if claim.reportability == rp.DIAGNOSTIC_ONLY:
            continue
        out.append(claim)
    return out


def _recurring(ctx: comp.CompositionContext, claims) -> list[tuple[fr_claims.ApprovedClaim,
                                                                  tuple[str, ...]]]:
    """Claims adopted by more than one *other* section, with the sections that adopted them.

    This is the query Phase 4C §3 was really for. Before the many-to-many relation existed the
    answer could not be computed at all — a claim knew one adopter — so "which facts do several
    independent sections read?" had no source but a guess.
    """
    out: list[tuple[fr_claims.ApprovedClaim, tuple[str, ...]]] = []
    for claim in claims:
        sections = tuple(
            section for section in ctx.catalogue.sections_for(claim.claim_id)
            if not section.startswith(f"{SECTION_ID}/")
        )
        if len(sections) > 1:
            out.append((claim, sections))
    out.sort(key=lambda pair: (-len(pair[1]), pair[0].kind, pair[0].text_vi))
    return out


def build_context(ctx: comp.CompositionContext) -> NatalSynthesisContext:
    relevance_set = ctx.relevance(RELEVANCE_SECTION_ID)
    claims = _input_claims(ctx)
    recurring = _recurring(ctx, claims)
    unresolved: list[str] = []
    if not comp.SYNTHESIS_RULES:
        unresolved.append("SYNTHESIS_RULES_EMPTY")
    if not comp.INTERPRETATION_RULES:
        unresolved.append("INTERPRETATION_RULES_EMPTY")
    if not comp.CROSS_SYSTEM_RULES:
        unresolved.append("CROSS_SYSTEM_RULES_EMPTY")
    return NatalSynthesisContext(
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        source_section_ids=SOURCE_SECTION_IDS,
        input_claim_ids=tuple(c.claim_id for c in claims),
        synthesis_rule_ids=tuple(sorted(comp.SYNTHESIS_RULES)),
        output_claim_ids=(),
        recurring_claim_ids=tuple(c.claim_id for c, _ in recurring),
        unresolved_tensions=tuple(unresolved),
        completeness=relevance_set.completeness,
    )


def build(ctx: comp.CompositionContext) -> comp.ReportSection:
    """§5/§6 — SECTION 6, composed from claims Sections 2–5 already published."""
    relevance_set = ctx.relevance(RELEVANCE_SECTION_ID)
    model = build_context(ctx)
    claims = _input_claims(ctx)
    recurring = _recurring(ctx, claims)

    # §3 — adopting these claims here is what makes Section 6 a *reader* of them. It adds a
    # membership, never a second claim: the ids below are the same ids Section 3 and the topics
    # published, which is why an auditor can follow one fact through four sections.
    adopted_by_part: dict[str, list[fr_claims.ApprovedClaim]] = {}
    nature = [c for c in claims if c.kind in ("palace_main_star_state", "star_position",
                                              "palace_mapping", "transformation")] or claims
    adopted_by_part[PART_NATURE] = [
        comp.adopt(ctx.catalogue, claim, adopter=_adopter(PART_NATURE)) for claim in nature[:12]
    ]
    adopted_by_part[PART_CAREER_FINANCE] = [
        comp.adopt(ctx.catalogue, claim, adopter=_adopter(PART_CAREER_FINANCE))
        for claim, _ in recurring[:6]
    ]

    subsections: list[comp.Subsection] = []
    all_lines: list[str] = []

    for part in PART_ORDER:
        lines: list[str] = []
        part_claims = adopted_by_part.get(part, [])
        if part == PART_NATURE:
            lines.append(NATURE_LEAD_VI)
            lines.extend(f"• {claim.text_vi}" for claim in part_claims)
            if recurring:
                lines.append(RECURRENCE_LEAD_VI)
                for claim, sections in recurring[:6]:
                    lines.append(f"• {claim.text_vi} — được {len(sections)} mục cùng đọc tới")
        elif part in UNLICENSED_VI:
            lines.append(UNLICENSED_VI[part])
        elif part in TOPIC_REFERENCE_VI:
            lines.append(TOPIC_REFERENCE_VI[part])
            lines.extend(f"• {claim.text_vi}" for claim in part_claims)
        else:
            lines.append(UNRESOLVED_LEAD_VI)
            lines.append("• Chưa có quy tắc tổng hợp có nguồn, nên phần này không rút ra kết luận "
                         "kỹ thuật mới từ các dữ kiện đã nêu.")
            lines.append("• Chưa có quy tắc luận giải có nguồn, nên báo cáo không đưa ra nhận định "
                         "về tính cách hay vận mệnh tổng thể.")
            lines.append("• Chưa có quy tắc liên hệ Tử Vi – Bát Tự, nên hai hệ được trình bày song "
                         "song chứ không hợp nhất.")

        _assert_no_amplification(lines)
        # §18's vocabulary applies here too: a synthesis is the most tempting place in the whole
        # report to write "cách mạnh", and the gate is the same one Section 4 uses.
        for line in lines:
            offending = comp.qualification_violations(line)
            if offending:
                raise SynthesisError(
                    f"{SECTION_ID}/{part}: câu mang chữ định phẩm {offending} mà chưa có quy tắc"
                )
        all_lines.extend(lines)
        subsections.append(comp.Subsection(
            number=part,
            title_vi=PART_TITLES_VI[part],
            technical_claim_ids=tuple(c.claim_id for c in part_claims),
            technical_lines_vi=tuple(f"{c.text_vi}" for c in part_claims),
            interpretation_claim_ids=(),
            interpretation_status=comp.INTERPRETATION_FACT_ONLY,
            interpretation_lines_vi=tuple(lines),
            # The Bát Tự slot is mandatory on every subsection of every section, and a synthesis is
            # the last place it should be dropped: this is where two systems would be merged if they
            # were going to be. It is filled from Phase 3D's own selection, so the section cannot
            # widen what Bát Tự it quotes, and the verdict stays NO_DIRECT_CORRESPONDENCE.
            cross_check=comp.bazi_cross_check(part, ctx.bazi()),
            summary=None,
        ))

    technical = tuple(dict.fromkeys(
        claim.claim_id for part in PART_ORDER for claim in adopted_by_part.get(part, [])
    ))

    # §21's principle applied to the natal synthesis: the summary may only speak from the claims
    # this section itself adopted, so it can neither import a period nor raise certainty.
    summary_allowed = set(relevance_set.summary_allowed_claim_ids)
    summary_claims = [
        ctx.catalogue.by_semantic_id[cid] for cid in technical
        if ctx.catalogue.legacy_for(cid) in summary_allowed
    ]
    summary = comp.plain_summary(
        PART_NATURE, summary_claims,
        technical_chars=sum(len(ctx.catalogue.by_semantic_id[cid].text_vi) for cid in technical))

    synthesis = comp.CoreProfileSynthesis(
        input_claim_ids=model.input_claim_ids,
        synthesis_rule_ids=model.synthesis_rule_ids,
        output_claim_ids=model.output_claim_ids,
        narrative_lines_vi=tuple(all_lines),
    )

    return comp.ReportSection(
        section_id=SECTION_ID,
        title_vi=SECTION_TITLE_VI,
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        relevance_set_id=f"{relevance_set.section_id}@{relevance_set.registry_hash}",
        technical_claim_ids=technical,
        interpretation_claim_ids=(),
        bazi_cross_check=comp.bazi_cross_check(PART_NATURE, ctx.bazi()),
        summary_claim_ids=tuple(c.claim_id for c in summary_claims),
        completeness=relevance_set.completeness,
        source_status=comp.source_status_for(relevance_set),
        subsections=tuple(subsections),
        synthesis=synthesis,
        blocked_assertions=BLOCKED_ASSERTIONS,
        source_pending_components=tuple(relevance_set.completeness_detail),
    )


def manifest(ctx: comp.CompositionContext) -> dict:
    """The §5 read model as data, for the audit appendix and the package tool."""
    return build_context(ctx).to_dict()
