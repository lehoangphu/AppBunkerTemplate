"""SECTION 1 — Dữ liệu lá số & cấu trúc (§7).

The section that must not think. Everything here is a value the engine already computed and the
:class:`fate_reader.snapshot.UnifiedSemanticSnapshot` already hashed; this module's whole job is to
publish those values as approved claims, in one place, with no interpretation attached (§7) and no
opportunity for anything downstream to recalculate one (§35).

**Why a section with no reasoning still needs the claim layer.** It would be shorter to format the
chart dict straight into lines. It would also be the one section where a technical assertion reaches
the reader without a claim behind it — and §34 admits no exception, because the exception is how the
rule stops being checkable. So each structural value becomes an :class:`ApprovedClaim` with its own
fact reference and derivation rule, and the Section 1 test can then assert the far stronger property
it actually wants: *mutating the prose cannot change the value, because the value is not in the
prose.*

**What is deliberately missing.** Birth *location* and *timezone*. §7 asks for them "if
available/used", and this engine uses neither — the chart is cast from a lunar date and an hour
branch. So the section says so, once, instead of leaving a reader to assume a longitude was applied.
An empty field would have been the same lie told more quietly.
"""

from __future__ import annotations

from . import claims as fr_claims, composition as comp, foundation, relevance as rel
from . import composition_registry as cr

SECTION_ID = cr.SECTION_INPUT_AND_STRUCTURE
SECTION_TITLE_VI = "Dữ liệu lá số & cấu trúc"
SUBSECTION = "1.1"
SUBSECTION_TITLE_VI = "Đầu vào và cấu trúc nền"

#: The fact-id namespace for the raw inputs. They are inputs rather than derived facts, so they have
#: no entry in the canonical fact index; naming them explicitly keeps them traceable anyway and stops
#: a reader mistaking one for a placement fact.
INPUT_FACT_PREFIX = "input_identity:"

KIND = "REPORT_INPUT_STRUCTURE"

#: Named rules for the two things this section does derive rather than echo. Everything else is a
#: verbatim input, whose "rule" is that it was given.
RULE_INPUT_IDENTITY = rel.RULE_INPUT_IDENTITY
RULE_STRUCTURE_ECHO = "RULE_STRUCTURE_VALUE_FROM_SNAPSHOT_v1"
RULE_VERSION = "1.0"

#: The reader's own birth data. Defined once in :mod:`fate_reader.claims`, because the provenance
#: classifier there has to know it is a deterministic derivation rather than an undeclared doctrine
#: source — two spellings of this id would make SECTION 1 report itself ``UNSUPPORTED``.
SOURCE_INPUT = fr_claims.SOURCE_USER_BIRTH_DATA

#: §7 — location/timezone. Stated, not silently omitted.
LOCATION_NOTE_VI = ("Lá số này không dùng kinh độ hay múi giờ: giờ sinh vào bàn theo CHI giờ đã "
                    "chọn, nên không có bước quy đổi địa phương nào để công bố.")

#: §9/§24 — internal enums stay out of the reader's lines. The canonical code still travels on the
#: claim and in :func:`structure_values`, which is what the acceptance check compares.
PROFILE_LABELS_VI = {
    "DUONG_NAM": "Dương Nam",
    "DUONG_NU": "Dương Nữ",
    "AM_NAM": "Âm Nam",
    "AM_NU": "Âm Nữ",
}

#: §24 — a source state a reader can act on, in words. ``SOURCE_PENDING`` is deliberately *not*
#: "incomplete": the report is complete, and what is pending is a page reference behind a doctrine
#: the report already declined to assert. Kept for the section-level status (:attr:`source_status`),
#: which is a statement about the *relevance* engine's completeness; S2.8 §11 moved the reader-facing
#: provenance sentence onto :data:`SECTION_SOURCE_SENTENCE_VI`, which is computed from the claims.
SOURCE_STATUS_LABELS_VI = {
    comp.SOURCE_LOCKED: "mọi dữ kiện trong phần này đều đã khóa nguồn",
    comp.SOURCE_VERIFIED: "mọi dữ kiện trong phần này đều đã đối chiếu ấn bản",
    comp.SOURCE_FACT_ONLY: "phần này chỉ công bố dữ kiện, chưa có luận giải nào đủ nguồn",
    comp.SOURCE_PENDING: "một số phần luận còn chờ khóa nguồn nên chưa được khẳng định",
}

#: S2.8 §11 — the provenance sentence, **computed from the claims this section actually renders**.
#:
#: What it replaced said "mọi dữ kiện trong phần này đều đã khóa nguồn" — every fact here is
#: source-locked — and it was derived from ``comp.source_status_for(relevance_set)``, which answers a
#: different question entirely: did the relevance engine find every component it wanted? The two
#: agreed by luck, and an absolute statement about provenance that is computed from something other
#: than provenance is the same trust failure as the canary one section over.
#:
#: The three answers keep apart the two things §11 warns about conflating. Every claim in SECTION 1
#: rests on ``FR_USER_SUPPLIED_BIRTH_DATA`` — the reader's own birth data, and the derived structure
#: computed from it. That is *deterministic*: there is no edition and no page, so there is nothing to
#: lock and nothing that could later come unlocked. Calling it "khóa nguồn" borrows the vocabulary of
#: an edition check that never happened.
SECTION_SOURCE_SENTENCE_VI = {
    fr_claims.SECTION_SOURCE_ALL_LOCKED_DOCTRINE: (
        "mọi dữ kiện trong phần này đều dựa trên nguồn đã khóa theo ấn bản"),
    fr_claims.SECTION_SOURCE_ALL_DETERMINISTIC: (
        "mọi dữ kiện trong phần này là dữ liệu đầu vào và các giá trị suy ra tất định từ đó, "
        "không phụ thuộc ấn bản nào"),
    fr_claims.SECTION_SOURCE_MIXED: (
        "các dữ kiện trong mục này có trạng thái nguồn khác nhau; chi tiết nằm ở phụ lục"),
}

LAYER_SIGNATURE = {"layers": [rel.LAYER_UNSCOPED], "mixed": False}


def _claim(catalogue: comp.SemanticClaimCatalogue, key: str, text_vi: str, *,
           rule_id: str = RULE_STRUCTURE_ECHO) -> fr_claims.ApprovedClaim:
    raw = fr_claims.ApprovedClaim(
        claim_id="",
        kind=KIND,
        text_vi=text_vi,
        fact_ids=(f"{INPUT_FACT_PREFIX}{key}",),
        rule_id=rule_id,
        rule_version=RULE_VERSION,
        source_ids=(SOURCE_INPUT,),
        layer_signature=LAYER_SIGNATURE,
        section=SUBSECTION,
    )
    return comp.adopt(catalogue, raw,
                      adopter=comp._section_role(SECTION_ID, SUBSECTION,  # noqa: SLF001
                                                 comp.LAYER_TECHNICAL))


def structure_values(chart: dict) -> dict:
    """The values §7 asks for, read straight off the chart the snapshot hashed.

    Returned as data so the acceptance check can compare them to the snapshot without going through
    the rendered lines — the point of §35 being that the two can never diverge.
    """
    lunar = chart.get("lunar") or {}
    pillars = chart.get("pillars") or []
    menh = chart.get("menh") or {}
    than = chart.get("than") or {}
    ban_menh = chart.get("banMenh") or {}
    ruleset = chart.get("ruleset") or {}
    profile = foundation.yin_yang_profile(chart)
    decades = chart.get("daiVan") or []
    first_decade = min(decades, key=lambda d: int(d.get("index") or 0)) if decades else {}
    return {
        "lunarDay": lunar.get("day"),
        "lunarMonth": lunar.get("month"),
        "lunarYear": lunar.get("year"),
        "lunarLeap": bool(lunar.get("leap")),
        "lunarYearName": lunar.get("yearName") or "",
        "hourBranch": chart.get("hourBranch"),
        "hourName": chart.get("hourName") or "",
        "gender": chart.get("gender") or "",
        "pillars": [
            {"label": p.get("label"), "name": p.get("name")} for p in pillars
        ],
        "menhBranchName": menh.get("branchName") or "",
        "thanBranchName": than.get("branchName") or "",
        "banMenhName": ban_menh.get("name") or "",
        "banMenhElement": ban_menh.get("element") or "",
        "cuc": chart.get("cuc"),
        "cucName": chart.get("cucName") or "",
        "yinYangProfile": profile.profile_code.value if profile else "",
        "decadeDirection": profile.decade_direction.value if profile else "",
        "decadeStartAge": first_decade.get("startAge"),
        "rulesetId": ruleset.get("id") or "",
        "rulesetVersion": ruleset.get("version") or "",
        "locationUsed": False,
        "timezoneUsed": False,
    }


def build(ctx: comp.CompositionContext) -> comp.ReportSection:
    """SECTION 1, composed. No interpretation layer at all — §7 forbids one."""
    relevance_set = ctx.relevance(rel.SECTION_INPUT_AND_STRUCTURE)
    values = structure_values(ctx.chart)
    catalogue = ctx.catalogue

    records: list[fr_claims.ApprovedClaim] = []

    leap = " (nhuận)" if values["lunarLeap"] else ""
    records.append(_claim(
        catalogue, "lunar",
        f"Ngày sinh âm lịch: {values['lunarDay']}/{values['lunarMonth']}/{values['lunarYear']}"
        f"{leap}, năm {values['lunarYearName']}",
        rule_id=RULE_INPUT_IDENTITY))
    records.append(_claim(
        catalogue, "hour",
        f"Giờ sinh: {values['hourName']} (chi giờ {values['hourBranch']})",
        rule_id=RULE_INPUT_IDENTITY))
    records.append(_claim(
        catalogue, "gender", f"Giới tính: {values['gender']}", rule_id=RULE_INPUT_IDENTITY))
    records.append(_claim(
        catalogue, "location", LOCATION_NOTE_VI, rule_id=RULE_INPUT_IDENTITY))

    pillar_text = ", ".join(f"{p['label']} {p['name']}" for p in values["pillars"])
    records.append(_claim(catalogue, "pillars", f"Tứ trụ can chi: {pillar_text}",
                          rule_id=RULE_INPUT_IDENTITY))

    records.append(_claim(catalogue, "menh_palace",
                          f"Cung Mệnh an tại {values['menhBranchName']}"))
    records.append(_claim(catalogue, "than_palace",
                          f"Cung Thân an tại {values['thanBranchName']}"))
    records.append(_claim(
        catalogue, "ban_menh",
        f"Ngũ hành bản mệnh: {values['banMenhName']} — hành {values['banMenhElement']}"))
    records.append(_claim(catalogue, "cuc",
                          f"Cục: {values['cucName']} (cục số {values['cuc']})"))

    if values["yinYangProfile"]:
        records.append(_claim(
            catalogue, "yin_yang",
            f"Âm Dương – giới tính: "
            f"{PROFILE_LABELS_VI.get(values['yinYangProfile'], values['yinYangProfile'])}; "
            f"đại vận đi {'thuận' if values['decadeDirection'] == 'THUAN' else 'nghịch'}",
            rule_id=foundation.RULE_DIRECTION))
    if values["decadeStartAge"] is not None:
        records.append(_claim(
            catalogue, "decade_start",
            f"Đại vận khởi từ {values['decadeStartAge']} tuổi"))

    records.append(_claim(
        catalogue, "ruleset",
        f"Bộ quy tắc đang chạy: {values['rulesetId']} bản {values['rulesetVersion']}",
        rule_id=RULE_INPUT_IDENTITY))

    source_status = comp.source_status_for(relevance_set)
    # §11 — computed from the claims this section renders, not from the section's completeness. The
    # provenance claim describes the claims that precede it, so it is deliberately built last and is
    # not part of its own subject: a sentence that had to describe itself could never be wrong.
    provenance = fr_claims.section_source_status(records)
    records.append(_claim(
        catalogue, "provenance",
        f"Trạng thái nguồn của phần này: "
        f"{SECTION_SOURCE_SENTENCE_VI[provenance['verdict']]}",
        rule_id=RULE_INPUT_IDENTITY))

    summary = comp.plain_summary(SUBSECTION, records)
    # §22 in its strictest form: the summary of a section whose whole content is structural inputs
    # may only say what those inputs are *for*. It does not get a second, freer paraphrase.
    summary = comp.PlainSummary(
        subsection=SUBSECTION,
        claim_ids=summary.claim_ids,
        text_vi=("Đây là các dữ kiện đầu vào và khung cấu trúc mà toàn bộ bản đọc dựa lên: ngày giờ "
                 "sinh, giới tính, tứ trụ, vị trí Mệnh – Thân, bản mệnh, cục và bộ quy tắc đang "
                 "chạy. Phần này không luận giải; các mục sau mới đọc ý nghĩa từ chúng."),
    )

    subsection = comp.Subsection(
        number=SUBSECTION,
        title_vi=SUBSECTION_TITLE_VI,
        technical_claim_ids=tuple(r.claim_id for r in records),
        technical_lines_vi=tuple(r.text_vi for r in records),
        interpretation_status=comp.INTERPRETATION_FACT_ONLY,
        interpretation_lines_vi=(
            "Mục này chỉ công bố dữ kiện cấu trúc. Không có kết luận nào được rút ra ở đây.",),
        cross_check=comp.bazi_cross_check(
            SUBSECTION, ctx.bazi(),
            lines_vi=(f"Tứ trụ Bát Tự của lá số: {pillar_text}.",)),
        summary=summary,
    )

    return comp.ReportSection(
        section_id=SECTION_ID,
        title_vi=SECTION_TITLE_VI,
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        relevance_set_id=relevance_set.section_id,
        technical_claim_ids=subsection.technical_claim_ids,
        interpretation_claim_ids=(),
        bazi_cross_check=subsection.cross_check,
        summary_claim_ids=summary.claim_ids,
        completeness=relevance_set.completeness,
        source_status=source_status,
        subsections=(subsection,),
        blocked_assertions=(),
        source_pending_components=tuple(relevance_set.completeness_detail),
    )
