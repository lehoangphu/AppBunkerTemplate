"""SECTION 2 — Nền tảng tổng thể, composed from foundation facts through approved claims.

Phase 1 of the framework refactor. Four subsections, each with the same four layers:

    A. DỮ KIỆN KỸ THUẬT      only deterministic facts, each carried by an approved claim
    B. LUẬN GIẢI TỬ VI       source-backed interpretation only, else FACT_ONLY
    C. ĐỐI CHIẾU BÁT TỰ      always shown; canonical Bát Tự facts, never recomputed
    D. TÓM TẮT DỄ HIỂU       paraphrase of this subsection's approved claims and nothing else

Three properties this module is built around
--------------------------------------------

**Nothing technical bypasses the claim layer.** Every line in layer A is rendered from an
:class:`fate_reader.claims.ApprovedClaim`; the section never formats a fact directly. So
``SECTION_2_TECHNICAL_CLAIMS ⊆ APPROVED_CLAIMS ⊆ CANONICAL_FACTS`` holds by construction rather
than by inspection afterwards.

**Interpretation is separated from placement, and its absence is stated.** ``Cục sinh Mệnh`` is
arithmetic. "Cục sinh Mệnh nên cuộc đời thuận lợi" is doctrine, and this round has no sourced rule
for it — so layer B prints ``FACT_ONLY`` with a technical explanation of what the fact is *for*,
rather than a reading nobody sourced. The same applies to Đế Vượng, Tử and Tuyệt: the ring is placed,
its meaning is not asserted.

**The plain summary cannot invent.** :func:`plain_summary` takes claim ids and their approved text —
**not the chart** — so there is no path by which it could reach a star, a hóa, a palace or a
relation that its subsection did not already license. The invariant
``PlainLanguageSummary.claim_ids ⊆ Subsection.approved_claim_ids`` is checked, not hoped for.

The Bát Tự bridge is deliberately conservative
----------------------------------------------

The full cross-check engine is Phase 7. Phase 1 still has to show Bát Tự after every subsection, so
it uses a bridge that reads canonical Bát Tự facts and returns
:data:`CROSSCHECK_NO_DIRECT_CORRESPONDENCE` unless a **named correspondence rule** exists — and none
does yet. The two systems are therefore presented side by side and no third conclusion is drawn,
which is the honest state and the one the audit asked for. When Phase 7 lands, only the verdict
resolution changes; the shape does not.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from . import canon, claims, foundation, product_interpretation, synthesis

SECTION_ID = "SECTION_2_NEN_TANG_TONG_THE"
SECTION_TITLE_VI = "Nền tảng tổng thể"

SUBSECTION_YIN_YANG = "2.1"
SUBSECTION_MENH_CUC = "2.2"
SUBSECTION_TRANG_SINH = "2.3"
SUBSECTION_TU_HOA = "2.4"

SUBSECTION_TITLES = {
    SUBSECTION_YIN_YANG: "Âm Dương thuận/nghịch",
    SUBSECTION_MENH_CUC: "Quan hệ Mệnh – Cục",
    SUBSECTION_TRANG_SINH: "Vòng Tràng Sinh Tử Vi",
    SUBSECTION_TU_HOA: "Tứ Hóa nguyên cục",
}

#: The four verdicts, and only these four. ``NO_DIRECT_CORRESPONDENCE`` is the default, not a
#: failure: a cross-check with no named rule may return nothing else.
CROSSCHECK_SUPPORTS = "SUPPORTS"
CROSSCHECK_COMPLEMENTS = "COMPLEMENTS"
CROSSCHECK_CONTRASTS = "CONTRASTS"
CROSSCHECK_NO_DIRECT_CORRESPONDENCE = "NO_DIRECT_CORRESPONDENCE"

CROSSCHECK_VERDICTS = (CROSSCHECK_SUPPORTS, CROSSCHECK_COMPLEMENTS,
                       CROSSCHECK_CONTRASTS, CROSSCHECK_NO_DIRECT_CORRESPONDENCE)

#: Correspondence rules licensed for Phase 1. Empty on purpose — Phase 7 owns this, and an empty
#: registry is what forces every verdict to ``NO_DIRECT_CORRESPONDENCE``.
CORRESPONDENCE_RULES: dict[str, str] = {}

#: Interpretation rules licensed for Phase 1. Also empty: no doctrine in this round is
#: edition-sourced, so layer B is FACT_ONLY everywhere and says so.
INTERPRETATION_RULES: dict[str, str] = {}

INTERPRETATION_FACT_ONLY = "FACT_ONLY"
INTERPRETATION_SOURCED = "SOURCED"


# --- Records ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class BaziCrossCheck:
    """What Bát Tự says beside a Tử Vi subsection, and whether a rule joins them."""

    subsection: str
    verdict: str
    bazi_fact_ids: tuple[str, ...]
    bazi_lines_vi: tuple[str, ...]
    rule_id: str = ""
    note_vi: str = ""

    def to_dict(self) -> dict:
        return {
            "subsection": self.subsection,
            "verdict": self.verdict,
            "ruleId": self.rule_id,
            "baziFactIds": list(self.bazi_fact_ids),
            "baziLinesVi": list(self.bazi_lines_vi),
            "noteVi": self.note_vi,
        }


@dataclass(frozen=True)
class PlainLanguageSummary:
    """A paraphrase of approved claims. Built from claims, never from the chart."""

    subsection: str
    claim_ids: tuple[str, ...]
    text_vi: str

    def to_dict(self) -> dict:
        return {"subsection": self.subsection, "claimIds": list(self.claim_ids),
                "textVi": self.text_vi}


@dataclass(frozen=True)
class Subsection:
    """One numbered subsection with its four layers."""

    number: str
    title_vi: str
    technical_claim_ids: tuple[str, ...]
    technical_lines_vi: tuple[str, ...]
    interpretation_status: str
    interpretation_lines_vi: tuple[str, ...]
    cross_check: BaziCrossCheck
    summary: PlainLanguageSummary
    #: Layer B — the product interpretation claims this subsection carries. Separate from
    #: ``technical_claim_ids`` because layer A may hold facts only, and ``approved_claim_ids`` is the
    #: union that a reader-facing consumer asks for.
    interpretation_claim_ids: tuple[str, ...] = ()

    @property
    def approved_claim_ids(self) -> tuple[str, ...]:
        return self.technical_claim_ids + self.interpretation_claim_ids

    def to_dict(self) -> dict:
        return {
            "number": self.number,
            "titleVi": self.title_vi,
            "technicalClaimIds": list(self.technical_claim_ids),
            "technicalLinesVi": list(self.technical_lines_vi),
            "interpretationStatus": self.interpretation_status,
            "interpretationLinesVi": list(self.interpretation_lines_vi),
            "interpretationClaimIds": list(self.interpretation_claim_ids),
            "crossCheck": self.cross_check.to_dict(),
            "summary": self.summary.to_dict(),
        }


# --- Claims for the foundation facts ----------------------------------------------------------------


def foundation_claims(chart: dict, snapshot_id: str = "") -> dict[str, claims.ApprovedClaim]:
    """One approved claim per foundation fact, with its rule and its source.

    Built here rather than inside :mod:`fate_reader.claims` because Phase 1 is additive: the existing
    claim set for the fixture must not change, and a Section 2 consumer asks for these explicitly.
    """
    if not snapshot_id:
        snapshot_id = canon.report_snapshot(chart)["snapshotId"]
    out: dict[str, claims.ApprovedClaim] = {}

    profile = foundation.yin_yang_profile(chart)
    if profile:
        text = (f"Can năm {profile.year_stem} thuộc "
                f"{'Dương' if profile.year_stem_polarity is foundation.Polarity.DUONG else 'Âm'}, "
                f"giới tính {'nam' if profile.gender is foundation.Gender.NAM else 'nữ'} — "
                f"{'Dương Nam' if profile.profile_code is foundation.YinYangProfileCode.DUONG_NAM else ''}"
                f"{'Dương Nữ' if profile.profile_code is foundation.YinYangProfileCode.DUONG_NU else ''}"
                f"{'Âm Nam' if profile.profile_code is foundation.YinYangProfileCode.AM_NAM else ''}"
                f"{'Âm Nữ' if profile.profile_code is foundation.YinYangProfileCode.AM_NU else ''}"
                f", đại vận đi "
                f"{'thuận' if profile.decade_direction is foundation.Direction.THUAN else 'nghịch'}")
        claim = claims.ApprovedClaim(
            claim_id=claims._claim_id(  # noqa: SLF001 — the semantic-id contract is shared
                "FOUNDATION_YIN_YANG", profile.profile_code.value,
                fact_ids=(profile.fact_id,),
                layer_signature={"layers": [synthesis.LAYER_NATAL], "mixed": False},
                section=SUBSECTION_YIN_YANG, rule=profile.direction_rule_id),
            kind="FOUNDATION_YIN_YANG",
            text_vi=text,
            fact_ids=(profile.fact_id,),
            rule_id=profile.direction_rule_id,
            rule_version=foundation.RULE_VERSION,
            source_ids=(profile.source_id,),
            layer_signature={"layers": [synthesis.LAYER_NATAL], "mixed": False},
            section=SUBSECTION_YIN_YANG,
            snapshot_id=snapshot_id,
        )
        out[claim.claim_id] = claim

    relation = foundation.menh_cuc_relation(chart)
    if relation:
        text = (f"Bản mệnh hành {relation.menh_element}, cục hành {relation.cuc_element} — "
                f"{relation.label_vi}")
        claim = claims.ApprovedClaim(
            claim_id=claims._claim_id(  # noqa: SLF001
                "FOUNDATION_MENH_CUC", relation.relation,
                fact_ids=(relation.fact_id,),
                layer_signature={"layers": [synthesis.LAYER_NATAL], "mixed": False},
                section=SUBSECTION_MENH_CUC, rule=relation.derivation_rule_id),
            kind="FOUNDATION_MENH_CUC",
            text_vi=text,
            fact_ids=(relation.fact_id,),
            rule_id=relation.derivation_rule_id,
            rule_version=foundation.RULE_VERSION,
            source_ids=(relation.source_id,),
            layer_signature={"layers": [synthesis.LAYER_NATAL], "mixed": False},
            section=SUBSECTION_MENH_CUC,
            snapshot_id=snapshot_id,
        )
        out[claim.claim_id] = claim

    for fact in foundation.trang_sinh_facts(chart):
        text = f"{fact.stage_vi} tại địa chi {canon._branch_vi(fact.branch)}"  # noqa: SLF001
        claim = claims.ApprovedClaim(
            claim_id=claims._claim_id(  # noqa: SLF001
                "FOUNDATION_TRANG_SINH", fact.fact_id,
                fact_ids=(fact.fact_id,),
                layer_signature={"layers": [fact.layer], "mixed": False},
                section=SUBSECTION_TRANG_SINH, rule=fact.rule_id),
            kind="FOUNDATION_TRANG_SINH",
            text_vi=text,
            fact_ids=(fact.fact_id,),
            rule_id=fact.rule_id,
            rule_version=foundation.RULE_VERSION,
            source_ids=(fact.source_id,),
            layer_signature={"layers": [fact.layer], "mixed": False},
            section=SUBSECTION_TRANG_SINH,
            snapshot_id=snapshot_id,
        )
        out[claim.claim_id] = claim

    return out


# --- The Bát Tự bridge ------------------------------------------------------------------------------


def _bazi_lines(chart: dict, subsection: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Canonical Bát Tự facts relevant to a subsection, as ``(fact_ids, display lines)``.

    **Nothing here is computed.** Every value is read from what ``ten_gods``, ``strength`` and
    ``bazi`` already published on the chart; this function selects and renders, and a narrative model
    never touches it.
    """
    balance = chart.get("elementBalance") or {}
    strength = balance.get("dayMasterStrength") or {}
    fact_ids: list[str] = []
    lines: list[str] = []

    if subsection == SUBSECTION_YIN_YANG:
        luck = chart.get("baziLuck") or {}
        if luck:
            forward = luck.get("forward")
            fact_ids.append("bazi:luck_direction")
            lines.append(
                f"Đại vận Bát Tự khởi từ trụ tháng, đi "
                f"{'thuận' if forward else 'nghịch'}, khởi vận quanh "
                f"{luck.get('startAge')} tuổi theo tiết {luck.get('termName')}."
            )
    elif subsection == SUBSECTION_MENH_CUC:
        if strength:
            fact_ids.append("bazi:day_master_strength")
            lines.append(
                f"Nhật chủ {strength.get('can')} hành {strength.get('element')}, trạng thái mùa "
                f"{strength.get('seasonalStateVi')}, phán định {strength.get('verdictVi')} "
                f"({strength.get('strengthRuleId')})."
            )
        counts = balance.get("counts") or {}
        if counts:
            fact_ids.append("bazi:element_counts")
            lines.append("Kiểm kê ngũ hành tứ trụ: "
                         + ", ".join(f"{k} {v}" for k, v in counts.items() if v))
    elif subsection == SUBSECTION_TRANG_SINH:
        # The Bát Tự twelve-stage cycle is a DIFFERENT ring on a different key. It is named here to
        # be explicit that the two are not being compared, which is the whole point of the type split.
        fact_ids.append("bazi:chang_sheng_ring")
        lines.append(
            "Bát Tự cũng có một vòng mười hai trạng thái, nhưng vòng đó an theo THIÊN CAN nhật chủ, "
            "không theo cục như vòng Tràng Sinh Tử Vi ở trên. Hai vòng trùng tên nhưng khác cơ sở, "
            "nên không được đối chiếu trực tiếp."
        )
    elif subsection == SUBSECTION_TU_HOA:
        # §10 — ``stemTenGods`` maps **all ten heavenly stems** to the Ten God each one is, relative
        # to the day master. It is a reference table, not a statement about this chart's pillars.
        #
        # What shipped read it three ways wrong at once, and every one of them was silent. Iterating
        # a dict yields its *keys*, so the ``isinstance(g, dict)`` branch never ran and the list was
        # the stem names; ``[:6]`` then cut the ten-entry table down to six, which is why the sentence
        # read "Giáp, Ất, Bính, Đinh, Mậu, Kỷ" — the first six stems of the cycle, presented as
        # though they were Ten Gods. And the wording claimed they were the stems *of the four
        # pillars*, which they were not either: this chart's pillar stems are Đinh, Ất, Ất, Tân.
        #
        # The fix reads the four pillars and maps each stem through the same locked table, so the
        # sentence says the thing it always claimed to. The day pillar's stem *is* the day master, so
        # it is named as such rather than as its self-relation.
        stem_ten_gods = balance.get("stemTenGods") or {}
        pillars = chart.get("pillars") or []
        day_master = ((balance.get("dayMaster") or {}).get("can") or "")
        if stem_ten_gods and pillars:
            fact_ids.append("bazi:ten_gods")
            parts: list[str] = []
            for pillar in pillars:
                can = str(pillar.get("can") or "")
                entry = stem_ten_gods.get(can) or {}
                label = str(entry.get("label") or "") if isinstance(entry, dict) else str(entry)
                if can and can == day_master and str(pillar.get("label") or "") == "Ngày":
                    parts.append(f"{pillar.get('label')} {can} — nhật chủ")
                elif label:
                    parts.append(f"{pillar.get('label')} {can} — {label}")
            if parts:
                lines.append(
                    f"Thập thần của can bốn trụ, so với nhật chủ {day_master}: "
                    + "; ".join(parts) + "."
                )

    if not lines:
        lines.append("Không có dữ kiện Bát Tự nào được lớp chuẩn công bố cho mục này.")
    return tuple(fact_ids), tuple(lines)


def bazi_cross_check(chart: dict, subsection: str) -> BaziCrossCheck:
    """The conservative Phase 1 bridge: canonical Bát Tự facts, and no synthesis without a rule."""
    fact_ids, lines = _bazi_lines(chart, subsection)
    rule_id = CORRESPONDENCE_RULES.get(subsection, "")
    verdict = CROSSCHECK_NO_DIRECT_CORRESPONDENCE if not rule_id else CROSSCHECK_SUPPORTS
    note = (
        "Hai hệ được trình bày song song; bộ quy tắc hiện chưa có quy tắc có tên để hợp nhất chúng "
        "thành một kết luận chung."
        if verdict == CROSSCHECK_NO_DIRECT_CORRESPONDENCE else ""
    )
    return BaziCrossCheck(subsection=subsection, verdict=verdict, bazi_fact_ids=fact_ids,
                          bazi_lines_vi=lines, rule_id=rule_id, note_vi=note)


# --- The plain-language summary ---------------------------------------------------------------------

#: Modal strength, weakest first. A summary may not use a modal stronger than its source claims do —
#: turning *có xu hướng* into *sẽ* is a new claim wearing the clothes of a paraphrase.
_MODAL_ORDER = ("có thể", "thường", "có xu hướng", "nhiều khả năng", "chắc chắn", "sẽ")


def _flatten(text: str) -> str:
    return unicodedata.normalize("NFC", (text or "")).lower()


def modal_strength(text: str) -> int:
    """The strongest modal present in ``text``, as an index into :data:`_MODAL_ORDER`; -1 if none."""
    body = _flatten(text)
    found = -1
    for index, modal in enumerate(_MODAL_ORDER):
        if modal in body:
            found = max(found, index)
    return found


def plain_summary(subsection: str, claim_records: list[claims.ApprovedClaim]) -> PlainLanguageSummary:
    """A paraphrase built from approved claims **only**.

    The signature is the guarantee: this function never receives the chart, so it cannot reach a
    star, a hóa, a palace or a relation its subsection did not license. The text is assembled
    deterministically from the claims' own words, which also means it carries no modal at all and
    therefore cannot raise certainty.
    """
    ids = tuple(claim.claim_id for claim in claim_records)
    if not claim_records:
        return PlainLanguageSummary(subsection=subsection, claim_ids=(),
                                    text_vi="Mục này chưa có dữ kiện nào được duyệt.")
    if subsection == SUBSECTION_TRANG_SINH:
        # Twelve stage claims read as a list, not as a sentence; naming the ring is the useful part.
        text = ("Vòng Tràng Sinh của lá số được an theo cục, mỗi địa chi mang một trạng thái trong "
                "mười hai trạng thái đã liệt kê ở trên. Đây là vị trí, chưa phải lời luận.")
    else:
        text = " ".join(claim.text_vi.rstrip(".") + "." for claim in claim_records)
    return PlainLanguageSummary(subsection=subsection, claim_ids=ids, text_vi=text)


def summary_violations(summary: PlainLanguageSummary,
                       claim_records: list[claims.ApprovedClaim]) -> list[str]:
    """Every way a summary exceeded its claims. Empty is the only acceptable result.

    Four checks, one per way the audit says a summary may not drift: it may not cite a claim the
    subsection does not hold, it may not name an entity absent from those claims, it may not raise
    certainty, and it may not predict an event.
    """
    allowed_ids = {claim.claim_id for claim in claim_records}
    problems: list[str] = []

    for claim_id in summary.claim_ids:
        if claim_id not in allowed_ids:
            problems.append(f"summary cites {claim_id}, which is not an approved claim of "
                            f"subsection {summary.subsection}")

    # No entity may appear in the summary that no source claim mentions. Checked over the closed
    # vocabularies the engine owns, not over free text.
    approved_text = _flatten(" ".join(claim.text_vi for claim in claim_records))
    body = _flatten(summary.text_vi)
    vocabularies = (
        list(synthesis.HOA_NAMES.values())
        + list(canon.ALL_STAR_NAMES.values())
        + list(synthesis.PALACE_CODES)
    )
    for term in vocabularies:
        if not term or len(term) < 3:
            continue
        if _flatten(term) in body and _flatten(term) not in approved_text:
            problems.append(f"summary names {term!r}, which no approved claim of this subsection "
                            f"mentions")

    source_modal = max((modal_strength(claim.text_vi) for claim in claim_records), default=-1)
    if modal_strength(summary.text_vi) > source_modal:
        problems.append("summary uses a stronger modal than its source claims")

    if re.search(r"\bsẽ\s+(xảy ra|gặp|bị|được)\b", body):
        problems.append("summary predicts an event")

    return problems


# --- Composition -------------------------------------------------------------------------------------


def build_section(chart: dict, snapshot_id: str = "") -> dict:
    """SECTION 2 as four subsections, each with its four layers. Pure composition."""
    if not snapshot_id:
        snapshot_id = canon.report_snapshot(chart)["snapshotId"]
    catalogue = foundation_claims(chart, snapshot_id)
    context = foundation.natal_foundation_context(chart, snapshot_id)

    # 2.4 reuses the EXISTING natal transformation claims — Phase 1 does not rebuild the tứ hóa
    # engine, does not touch the table and does not change the school.
    natal_transformation_claims = [
        claim for claim in claims.build(chart).approved.values()
        if claim.kind == claims.KIND_TRANSFORMATION and "nguyên cục" in claim.text_vi
    ]

    by_section = {
        SUBSECTION_YIN_YANG: [c for c in catalogue.values() if c.section == SUBSECTION_YIN_YANG],
        SUBSECTION_MENH_CUC: [c for c in catalogue.values() if c.section == SUBSECTION_MENH_CUC],
        SUBSECTION_TRANG_SINH: sorted(
            (c for c in catalogue.values() if c.section == SUBSECTION_TRANG_SINH),
            key=lambda c: c.text_vi),
        SUBSECTION_TU_HOA: sorted(natal_transformation_claims, key=lambda c: c.text_vi),
    }

    interpretation = {
        SUBSECTION_YIN_YANG: (
            "Đây là cơ sở xác định CHIỀU ĐI của đại vận, không phải một lời luận về tính cách. "
            "Bộ quy tắc hiện chưa có quy tắc có tên và có nguồn cho ý nghĩa tâm lý của thuận/nghịch, "
            "nên mục này chỉ nêu dữ kiện."),
        SUBSECTION_MENH_CUC: (
            "Quan hệ ngũ hành giữa bản mệnh và cục là một dữ kiện xác định được. Ý nghĩa của nó — "
            "thuận môi trường, phải bỏ nhiều sức, được nâng đỡ — là phần luận và cần quy tắc có "
            "nguồn; bộ quy tắc hiện chưa có, nên mục này dừng ở dữ kiện."),
        SUBSECTION_TRANG_SINH: (
            "Vị trí mười hai trạng thái là xác định được theo cục. Ý nghĩa của từng trạng thái — "
            "Đế Vượng, Tử, Tuyệt — KHÔNG được mặc định là tốt hay xấu khi chưa có quy tắc có nguồn, "
            "nên mục này chỉ công bố vị trí."),
        SUBSECTION_TU_HOA: (
            "Tứ hóa nguyên cục lấy nguyên từ lớp dữ kiện chuẩn đang dùng, đúng bảng và đúng trường "
            "phái đã khai báo. Mọi kết luận ghép hóa với sao hay với cung phải đi qua quy tắc tổng "
            "hợp có tên."),
    }

    # §35 — the foundation must produce an actual reading for all four facets. The product policy's
    # claims are looked up by scope from the chart's own claim set, so the prose below is a fallback
    # for a ruleset with no product rules rather than the section's permanent state.
    product_by_scope: dict[str, list[claims.ApprovedClaim]] = {}
    for claim in claims.build(chart).approved.values():
        if claim.kind != claims.KIND_PRODUCT_INTERPRETATION:
            continue
        rule = product_interpretation.RULES.get(claim.rule_id)
        if rule is None:
            continue
        product_by_scope.setdefault(rule.scope, []).append(claim)

    scope_for = {
        SUBSECTION_YIN_YANG: product_interpretation.SCOPE_YIN_YANG,
        SUBSECTION_MENH_CUC: product_interpretation.SCOPE_MENH_CUC,
        SUBSECTION_TRANG_SINH: product_interpretation.SCOPE_TRANG_SINH,
        SUBSECTION_TU_HOA: product_interpretation.SCOPE_TU_HOA,
    }

    subsections = []
    product_claims: dict[str, claims.ApprovedClaim] = {}
    for number in (SUBSECTION_YIN_YANG, SUBSECTION_MENH_CUC, SUBSECTION_TRANG_SINH,
                   SUBSECTION_TU_HOA):
        records = by_section[number]
        summary = plain_summary(number, records)
        product = sorted(product_by_scope.get(scope_for[number], ()),
                         key=lambda c: (product_interpretation.reading_order(c.rule_id),
                                        c.rule_id, c.claim_id))
        product_claims.update({c.claim_id: c for c in product})
        lines = tuple(c.text_vi for c in product) if product else (interpretation[number],)
        subsections.append(
            Subsection(
                number=number,
                title_vi=SUBSECTION_TITLES[number],
                technical_claim_ids=tuple(c.claim_id for c in records),
                technical_lines_vi=tuple(c.text_vi for c in records),
                interpretation_status=(INTERPRETATION_SOURCED
                                       if product or INTERPRETATION_RULES.get(number)
                                       else INTERPRETATION_FACT_ONLY),
                interpretation_lines_vi=lines,
                interpretation_claim_ids=tuple(c.claim_id for c in product),
                cross_check=bazi_cross_check(chart, number),
                summary=summary,
            )
        )

    return {
        "sectionId": SECTION_ID,
        "titleVi": SECTION_TITLE_VI,
        "snapshotId": snapshot_id,
        "context": context.to_dict(),
        "claims": {cid: claim.to_dict() for cid, claim in catalogue.items()},
        "subsections": [sub.to_dict() for sub in subsections],
        "_subsectionObjects": subsections,
        "_claimObjects": catalogue,
        "_transformationClaims": {c.claim_id: c for c in natal_transformation_claims},
        # The layer-B claim *objects*, not just their ids. The composition adapter needs to find each
        # one in the report catalogue, which is keyed by **semantic** id assigned at adoption — so an
        # id from here resolves to nothing there, and layer B silently vanished from the composed
        # section while this builder's own output looked perfectly correct.
        "_productClaims": product_claims,
    }


def render_lines(section: dict) -> list[str]:
    """SECTION 2 as PDF/document lines, in the app's existing ``{title, lines}`` idiom.

    Backward compatible on purpose: it produces the same shape every other section produces, so it
    can be inserted into the current report composition without changing anything else.
    """
    from . import pdf  # noqa: PLC0415 — only for the heading marker

    lines: list[str] = []
    for sub in section["subsections"]:
        lines.append(f"{pdf.HEADING}{sub['number']} {sub['titleVi']}")
        lines.append("A. Dữ kiện kỹ thuật")
        lines.extend(f"• {text}" for text in sub["technicalLinesVi"])
        lines.append(f"B. Luận giải Tử Vi [{sub['interpretationStatus']}]")
        lines.extend(sub["interpretationLinesVi"])
        lines.append("C. Đối chiếu Bát Tự")
        lines.extend(sub["crossCheck"]["baziLinesVi"])
        if sub["crossCheck"]["noteVi"]:
            lines.append(sub["crossCheck"]["noteVi"])
        lines.append("D. Tóm tắt dễ hiểu")
        lines.append(sub["summary"]["textVi"])
    return lines
