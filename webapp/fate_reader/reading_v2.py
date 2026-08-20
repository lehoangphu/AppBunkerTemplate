"""``READING_STRUCTURE_V2`` — the life-axis reading, composed on the server and loaded lazily.

What it is
==========

V1 (:mod:`fate_reader.user_reading`) reads a chart as **fourteen topics**, each a card, each
carrying its whole level-2 body in the first payload. V2 reads the same chart as **five life axes**
and ships only what a reader can see before they tap anything. Two changes, and they are
independent:

* **Composition.** The unit of interpretation is a life axis — Con người và nội tâm, Sự nghiệp và
  xã hội, Tài chính và tài sản, Tình cảm và gia đình, Sức khỏe và áp lực — read as *one* thesis
  built from every relevant factor at once. A palace, a Tứ Hóa, a brightness band or a Tuần/Triệt is
  **evidence inside that thesis**, never a paragraph of its own. That is the brief's central rule
  and it is enforced upstream: :func:`fate_reader.product_synthesis.synthesize_axis` combines the
  approved firings and cannot emit a per-factor essay because it never had one to emit.
* **Delivery.** The overview carries level 1 only — the collapsed face of each card. Every deeper
  unit (an axis's deep reading, a palace drill-down, a Bát Tự dive, a decade, the year) is a
  **node** fetched on demand and bound to this reading's ``semanticSnapshotId``.

What it is not
==============

It is not a second astrology pipeline, and it does not fork the one that exists. Every substantive
sentence here comes from the same places V1 takes them from — an approved product rule through
:mod:`fate_reader.product_synthesis`, an approved claim through
:func:`fate_reader.composition.build_report`, or the Bát Tự reading — and the reading binds the same
``semantic_snapshot_id`` as both the audit report and V1. Concretely: **V1 and V2 built from the
same chart contain the same astrology**, differing only in how it is grouped and when it is sent.

The one thing V2 owns that V1 does not is *which factors are read together*, and that is data
(:data:`fate_reader.product_synthesis.AXIS_FRAMES`), not prose.

Snapshot safety
===============

Lazy loading a fragment of a reading is only safe if the fragment cannot come from a different
reading than the overview it appears beneath. Every node payload therefore carries ``readingId``,
and the route refuses a request whose ``readingId`` does not match the reading it just built. An
overview from snapshot A beside a detail from snapshot B is invisible to the reader and to any test
that only checks status codes, which is exactly why it is refused rather than reconciled.

Lưu Nguyệt
==========

There is **no deterministic monthly (lưu nguyệt) layer in the engine**. Part 3 therefore publishes
:data:`LUU_NGUYET_NOT_READY` and a disabled slot, and nothing here invents monthly astrology to fill
it. See :data:`LUU_NGUYET`.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

from . import bazi_reading
from . import cards as cards_mod
from . import composition
from . import composition_registry as cr
from . import deep_interpretation as di
from . import periods
from . import product_crosscheck
from . import product_interpretation as pi
from . import product_synthesis as ps
from . import user_reading as ur

MODE_V2 = "READING_STRUCTURE_V2"

#: Bumped when the *shape* of this composition changes — a part, a node kind, a payload key. It is
#: not a semantic identity and never participates in one: ``semanticSnapshotId`` still says what the
#: chart means, and this says how it was arranged.
STRUCTURE_VERSION = "FR_READING_STRUCTURE_V2_v1.1"

#: §20 of the brief. The engine has no deterministic lưu nguyệt calculation — searched for, not
#: assumed — so the slot exists, says so, and stays disabled. Fabricating monthly astrology to fill
#: a heading is the one failure mode this section is written to make impossible.
LUU_NGUYET_NOT_READY = "LUU_NGUYET_NOT_READY"

LUU_NGUYET = {
    "id": "luu-nguyet",
    "number": "3.9",
    "title": "Lưu nguyệt",
    "status": LUU_NGUYET_NOT_READY,
    "available": False,
    "note": ("Phần lưu nguyệt chưa mở. Bản đọc này chỉ kết luận ở những phần có cách tính tất định; "
             "lưu nguyệt hiện chưa có, nên phần này để trống thay vì đoán."),
}


#: Every sentence this module composes itself, as a template.
#:
#: Interpretation is never written here — it comes from an approved rule, through
#: :mod:`fate_reader.product_synthesis`, or from an approved claim. But a few **structural**
#: sentences are genuinely V2's: how many đại vận this chart has, which one the reader is in, and
#: what a birth hour determines. They are declared here rather than formatted inline so that the
#: check suite can assert the complement — *every* collapsed sentence is either approved text or one
#: of these — which turns "no invented prose" from a habit into a property. Add a sentence to this
#: module without adding its template here and check 48 fails.
TPL_DECADE_SPAN = ("Lá số này chia thành {count} đại vận, từ {first_age} tuổi ({first_years}) "
                   "đến {last_age} tuổi ({last_years}).")
TPL_CURRENT_DECADE = "Bạn đang ở đại vận {age} tuổi ({years}), trọng tâm ở {focus}."
TPL_RHYTHM_NOTE = "Mỗi đại vận là một nhịp, không phải một dự báo sự kiện."
TPL_MODIFIERS_WEIGHED = "Đã tính cả: {subjects}."

#: §19 — the period transition, at the level of approved themes.
#:
#: The brief asks the current decade to explain *what changed*, *why it matters* and *what direction
#: the next one takes*, and is explicit that comparing palace names is not that. Each line is the
#: adjacent period's own approved theme, so the comparison is between two readings rather than two
#: labels, and nothing here derives a boundary, an age or a date — those come from ``PeriodRef``.
TPL_PERIOD_PREV = "Giai đoạn trước ({label}): {theme}"
TPL_PERIOD_NOW = "Giai đoạn này ({label}): {theme}"
TPL_PERIOD_NEXT = "Giai đoạn kế ({label}): {theme}"

#: §20 — the three layers a year is read through, kept technically separate and shown in order.
#:
#: "2026 kích hoạt Thiên Di, Phu Thê, Phúc Đức, Mệnh" is where the year reading used to stop. The
#: layers below are the same approved themes it already had, arranged as *nền → giai đoạn → năm* so
#: the emphasis is read inside its decade instead of beside it. No layer is merged into another.
TPL_LAYER_NATAL = "Nền lá số: {theme}"
TPL_LAYER_DECADE = "Trong giai đoạn {label}: {theme}"
TPL_LAYER_YEAR = "Riêng năm {year}: {theme}"

STRUCTURAL_SENTENCES: tuple[str, ...] = (
    TPL_DECADE_SPAN, TPL_CURRENT_DECADE, TPL_RHYTHM_NOTE, TPL_MODIFIERS_WEIGHED,
    TPL_PERIOD_PREV, TPL_PERIOD_NOW, TPL_PERIOD_NEXT,
    TPL_LAYER_NATAL, TPL_LAYER_DECADE, TPL_LAYER_YEAR,
)


def structural_patterns() -> tuple:
    """:data:`STRUCTURAL_SENTENCES` as regexes, for the check that nothing else is composed here."""
    import re  # noqa: PLC0415 — only the audit path needs it

    out = []
    for template in STRUCTURAL_SENTENCES + ps.SYNTHESIS_TEMPLATES + di.DEEP_TEMPLATES:
        pattern = re.escape(template)
        pattern = re.sub(r"\\\{[a-z_]+\\\}", ".+?", pattern)
        out.append(re.compile("^" + pattern + "$", re.IGNORECASE | re.UNICODE))
    # The confidence notes are fixed strings rather than templates, and are declared the same way.
    for text in (CONFIDENCE_WITH_HOUR, CONFIDENCE_WITHOUT_HOUR, LUU_NGUYET["note"]):
        out.append(re.compile("^" + re.escape(text) + "$", re.IGNORECASE | re.UNICODE))
    return tuple(out)


#: 0.1's note. Not a hedge and not astrology: a statement about the *input*, which is the one thing
#: a reader can actually check and correct.
CONFIDENCE_WITH_HOUR = ("Giờ sinh quyết định vị trí cung Thân và một phần các sao an theo giờ. "
                        "Nếu giờ sinh chưa chắc, phần liên quan tới Thân nên được xem lại trước.")
CONFIDENCE_WITHOUT_HOUR = ("Chưa có giờ sinh, nên phần liên quan tới cung Thân và các sao an theo "
                           "giờ không được kết luận.")


class ReadingV2Error(Exception):
    """The V2 reading could not be built. Never falls back to a partially composed one."""


# --- the information architecture, as data ---------------------------------------------------------
#
# The brief numbers every heading, and the numbers are load-bearing: a reader navigates by them and
# the review reads them back. They are declared here rather than formatted at each call site so a
# heading cannot exist in the payload without a number, or drift from the one the review saw.

PART_1 = "phan-1"
PART_2 = "phan-2"
PART_3 = "phan-3"

PART_TITLES: tuple[tuple[str, str, str], ...] = (
    (PART_1, "1", "Tổng quan"),
    (PART_2, "2", "Trục cuộc sống"),
    (PART_3, "3", "Đại vận và thời điểm"),
)

#: Part 1's six cards. ``source`` names where each one's approved content comes from, so a card can
#: never quietly change which part of the reading it is a view of.
OVERVIEW_CARDS: tuple[tuple[str, str, str, str], ...] = (
    ("p1-1", "1.1", "Chân dung tổng thể", "portrait"),
    ("p1-2", "1.2", "Cơ chế bản thân", "mechanism"),
    ("p1-3", "1.3", "Quan hệ với môi trường sống", "environment"),
    ("p1-4", "1.4", "Cấu trúc nổi bật của lá số", "patterns"),
    ("p1-5", "1.5", "Nhịp cuộc đời", "rhythm"),
    ("p1-6", "1.6", "Điểm mạnh, điểm dễ mất cân bằng, mâu thuẫn", "balance"),
)

#: Axis id → (section number, the Bát Tự cards that deepen it, the topics its cross-check reads).
#:
#: The Bát Tự cards are named rather than derived because the two vocabularies genuinely differ: the
#: Bát Tự reading is filed by topic and an axis reads several topics at once. Deriving it would mean
#: guessing, and a wrong guess renders another axis's Bát Tự reading under this one — a mistake no
#: reader could detect.
AXIS_META: dict[str, dict] = {
    ps.AXIS_SELF: {
        "number": "2.1",
        "bazi_cards": ("bazi-personality", "bazi-inner"),
        "crosscheck_topics": (pi.TOPIC_PERSONALITY, pi.TOPIC_INNER_LIFE),
        "v1_topics": ("identity", "personality", "inner"),
    },
    ps.AXIS_CAREER: {
        "number": "2.2",
        "bazi_cards": ("bazi-career", "bazi-social"),
        "crosscheck_topics": (pi.TOPIC_CAREER, pi.TOPIC_SOCIAL),
        "v1_topics": ("career", "social"),
    },
    ps.AXIS_WEALTH: {
        "number": "2.3",
        "bazi_cards": ("bazi-finance",),
        "crosscheck_topics": (pi.TOPIC_FINANCE, pi.TOPIC_PROPERTY),
        "v1_topics": ("finance", "property"),
    },
    ps.AXIS_FAMILY: {
        "number": "2.4",
        "bazi_cards": ("bazi-relationship", "bazi-family"),
        "crosscheck_topics": (pi.TOPIC_RELATIONSHIP, pi.TOPIC_FAMILY, pi.TOPIC_CHILDREN),
        "v1_topics": ("love", "family", "children"),
    },
    ps.AXIS_HEALTH: {
        "number": "2.5",
        "bazi_cards": ("bazi-health",),
        "crosscheck_topics": (pi.TOPIC_HEALTH,),
        "v1_topics": ("health",),
    },
}

#: §13's badge vocabulary, keyed by the cross-check verdict the policy already produces. A badge is
#: a *report* of that verdict, never a second judgement — which is why this is a lookup and not a
#: rule.
BAZI_BADGE: dict[str, str] = {
    product_crosscheck.VERDICT_REINFORCES: "CỦNG CỐ",
    product_crosscheck.VERDICT_COMPLEMENTS: "BỔ SUNG",
    product_crosscheck.VERDICT_DIFFERS: "KHÁC GÓC NHÌN",
    product_crosscheck.VERDICT_NO_CLEAR_SIGNAL: "CHƯA CÓ TÍN HIỆU RÕ",
}

CTA_DEEP = cards_mod.CTA_DEEP
CTA_PALACES = "Các cung liên quan"
CTA_BAZI = "Đào sâu bằng Bát Tự"
CTA_TECHNICAL = "Xem cơ sở kỹ thuật"

NODE_AXIS = "axis"
NODE_PALACE = "palace"
NODE_BAZI = "bazi"
NODE_OVERVIEW = "overview"
NODE_PERIOD = "period"
NODE_YEAR = "year"
NODE_LUU_NGUYET = "luu-nguyet"


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def _dedupe(items) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items or ():
        text = _clean(item)
        key = text.casefold()
        if not text or key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def _unsaid(blocks, said: set[str]) -> list[str]:
    """The same blocks with sentences an earlier card already showed removed.

    Sentence-level rather than block-level, because the approved blocks overlap partially: two cards
    reading the same axis share a lead sentence and then diverge, and dropping the whole block would
    throw away the half that is genuinely new. Splitting uses :func:`user_copy.sentences`, the same
    splitter :mod:`fate_reader.cards` selects with, so a sentence cannot be "used" under one
    definition and re-selected under another.
    """
    from . import user_copy  # noqa: PLC0415 — local, to keep the module's import surface small

    out: list[str] = []
    for block in blocks or ():
        kept = [s for s in user_copy.sentences(block or "")
                if _clean(s).casefold() not in said]
        text = " ".join(_clean(s) for s in kept)
        if text:
            out.append(text)
    return out


def _remember(card: dict, said: set[str]) -> None:
    for text in cards_mod.collapsed_text(card):
        from . import user_copy  # noqa: PLC0415

        for sentence in user_copy.sentences(text):
            said.add(_clean(sentence).casefold())


def _card(card_id: str, number: str, title: str, eyebrow: str, *, headline_sources,          reading_sources, strengths=(), watchouts=(), detail_node: str = "",
          detail_label: str = CTA_DEEP, badge: str = "", purpose: str = "") -> dict:
    """One **collapsed** card — level 1, and the only thing the overview ships.

    Built through :func:`fate_reader.cards.collapse`, so V2 inherits V1's budget, its sentence
    limits and its two content filters rather than re-deriving them. A collapsed face that obeyed a
    different rule from V1's would make the two experiences incomparable in exactly the dimension
    the review is about.
    """
    collapsed = cards_mod.collapse(
        headline_sources=list(headline_sources or []),
        reading_sources=list(reading_sources or []),
        strengths=list(strengths or []),
        watchouts=list(watchouts or []),
        cta=detail_label,
    )
    return {
        "id": card_id,
        "number": number,
        "title": title,
        "eyebrow": eyebrow,
        "badge": badge,
        "purpose": purpose,
        "collapsed": collapsed,
        "detail": {
            "available": bool(detail_node),
            "nodeId": detail_node,
            "label": detail_label,
        },
    }


# --- Khối 0 ------------------------------------------------------------------------------------------


def _khoi_0(chart: dict, reading: ur.UserReading) -> dict:
    """0.1 birth data and confidence, 0.2 the chart's own structure, 0.3 the twelve palaces.

    Compact by instruction: this block is *information*, and every sentence of interpretation that
    tried to live here belongs to Part 1 or Part 2.
    """
    identity = reading.identity or {}
    facts = list(identity.get("facts") or [])
    hour_line = identity.get("hourLine", "")

    palaces = []
    for palace in chart.get("palaces") or ():
        stars = palace.get("stars") or []
        main = [s.get("name", "") for s in stars if s.get("kind") == "chính"]
        support = [s.get("name", "") for s in stars if s.get("kind") == "phụ"]
        palaces.append({
            "name": palace.get("name", ""),
            "branch": palace.get("branchName", ""),
            "can": palace.get("can", ""),
            "mainStars": [s for s in main if s],
            "supportStars": [s for s in support if s][:6],
            "isMenh": palace.get("name") == "Mệnh",
            "isThan": bool(palace.get("than")) or palace.get("name") == identity.get("thanPalace"),
        })

    return {
        "id": "khoi-0",
        "number": "0",
        "title": "Thông tin lá số",
        "birth": {
            "number": "0.1",
            "title": "Dữ liệu sinh và độ tin cậy",
            "genderLabel": identity.get("genderLabel", ""),
            "birthLine": identity.get("birthLine", ""),
            "hourLine": hour_line,
            "viewingYearLabel": identity.get("viewingYearLabel", ""),
            "confidenceNote": (CONFIDENCE_WITH_HOUR if hour_line else CONFIDENCE_WITHOUT_HOUR),
        },
        "structure": {
            "number": "0.2",
            "title": "Mệnh, Thân, Cục, âm dương thuận nghịch",
            "facts": facts,
            "rows": list((reading.foundation_compact or {}).get("rows") or []),
        },
        "chart": {
            "number": "0.3",
            "title": "Bảng 12 cung",
            "palaces": palaces,
            "openLabel": "Xem lá số 12 cung",
        },
    }


# --- Phần 1 ------------------------------------------------------------------------------------------


def _axis_readings(chart: dict) -> dict[str, ps.AxisInterpretation]:
    return {axis_id: ps.synthesize_axis(chart, axis_id) for axis_id in ps.AXIS_IDS}


def _portrait_sources(reading: ur.UserReading, axes: dict) -> tuple[list[str], list[str]]:
    """1.1 — Mệnh, Thân and Phúc Đức synthesised, plus the self axis's own thesis.

    ``core_profile`` carries a block per palace it profiles, and a palace with nothing on it
    contributes its **domain frame** — "Cung Phu Thê — bạn đời, quan hệ đôi lứa và đời sống chung.
    Phần này cho thấy kiểu quan hệ gần mà đương số hướng tới…". In a portrait that reads as a
    definition of a palace rather than a statement about the person, which is §24's rejected shape
    in the one section a reader opens first. Blocks that are wholly frame are dropped; blocks that
    merely *end* on a caveat are kept whole (see :func:`_is_all_methodology`).
    """
    blocks = (reading.core_profile or {}).get("blocks") or []
    core_lines: list[str] = []
    for block in blocks:
        core_lines.extend(block.get("overview") or [])
    self_axis = axes[ps.AXIS_SELF]
    return (_dedupe([self_axis.core_theme] + _readable_blocks(core_lines)),
            _dedupe(self_axis.summary_lines))


def _mechanism_sources(chart: dict, axes: dict) -> list[str]:
    """1.2 — how the person decides, works and recovers, from the dimensions that fired."""
    personality = ps.synthesize_topic(chart, pi.TOPIC_PERSONALITY)
    inner = ps.synthesize_topic(chart, pi.TOPIC_INNER_LIFE)
    return _dedupe([personality.core_theme, inner.core_theme, *personality.practical_expression])


def _environment_sources(chart: dict, reading: ur.UserReading) -> list[str]:
    """1.3 — Âm Dương + Mệnh/Cục + Thiên Di, integrated rather than listed."""
    scoped = [f for f in pi.evaluate(chart)
              if f.scope in (pi.SCOPE_YIN_YANG, pi.SCOPE_MENH_CUC) or f.palace == "Thiên Di"]
    lines = [f.rule.luan_giai_vi for f in sorted(scoped, key=lambda f: (f.palace == "", f.rule_id))]
    rows = [row.get("value", "") for row in (reading.foundation_compact or {}).get("rows") or []
            if row.get("label") in ("Âm / Dương", "Mệnh – Cục")]
    return _dedupe(lines + rows)


def _rhythm_sources(reading: ur.UserReading, view_year: int) -> list[str]:
    """1.5 — the rhythm across phases. Structural, and deliberately free of event language."""
    timeline = reading.decade_timeline or {}
    entries = timeline.get("entries") or []
    current = next((e for e in entries if e.get("isCurrent")), None)
    lines: list[str] = []
    if entries:
        first, last = entries[0], entries[-1]
        lines.append(TPL_DECADE_SPAN.format(
            count=len(entries),
            first_age=first.get("ageLabel", ""), first_years=first.get("yearLabel", ""),
            last_age=last.get("ageLabel", ""), last_years=last.get("yearLabel", "")))
    if current:
        lines.append(TPL_CURRENT_DECADE.format(
            age=current.get("ageLabel", ""), years=current.get("yearLabel", ""),
            focus=current.get("focus", "")))
        lines.extend(current.get("overview") or [])
    lines.append(TPL_RHYTHM_NOTE)
    return _dedupe(lines)


def _balance(axes: dict) -> dict:
    """1.6 — the three groups, aggregated across the five axes and deduplicated."""
    strengths: list[str] = []
    challenges: list[str] = []
    tensions: list[str] = []
    for axis_id in ps.AXIS_IDS:
        axis = axes[axis_id]
        strengths.extend(axis.strengths)
        challenges.extend(axis.challenges)
        tensions.extend(axis.tensions)
    return {
        "strengths": _dedupe(strengths)[:6],
        "challenges": _dedupe(challenges)[:6],
        "tensions": _dedupe(tensions)[:4],
    }


def _deep_block(record) -> dict:
    """The deep-interpretation record as node keys, or nothing at all.

    Attached to the node rather than folded into ``body`` because the two answer different
    questions. ``body`` is what a reader sees; ``deep`` is the same content addressable per field —
    mechanism, tensions, conditions, development, and the rule ids behind each — which is what §41's
    traceability and the audit package read. A section with nothing genuinely relatable emits
    neither key, so an empty record can never be mistaken for a shallow reading of a rich chart.
    """
    if record is None or record.is_empty:
        return {}
    return {"deep": record.to_dict(), "deepVersion": record.deep_version}


def _rhythm_entries(chart: dict, reading: ur.UserReading) -> list[dict]:
    """Each decade as ``{label, theme}`` — §31's input, and the only thing it is allowed to compare.

    The theme is the decade's *synthesised* meaning, not V1's section blurb: the blurb is the same
    sentence on every decade of every chart, so a comparison built on it reports that nothing ever
    changes. That is the identical trap :func:`_transition` documents, one level up.

    The palace each decade runs on comes from :func:`fate_reader.periods.tuvi_decades` — the
    engine's own ``PeriodRef`` — and not from the timeline entry, which does not carry one. Reading
    it off the entry produced no theme for any decade, so §31's comparison silently rendered
    nothing at all while every other part of the section still looked right.
    """
    entries = (reading.decade_timeline or {}).get("entries") or []
    refs = {ref.index: ref for ref in periods.tuvi_decades(chart)}
    out: list[dict] = []
    for entry in entries:
        ref = refs.get(int(entry.get("index") or 0))
        if ref is None:
            continue
        theme = _period_theme(chart, {"palace": ref.label, "ageLabel": entry.get("ageLabel", "")})
        if not theme:
            continue
        out.append({"label": f"{entry.get('ageLabel', '')} tuổi".strip(), "theme": theme})
    return out


def _part_1(chart: dict, reading: ur.UserReading, axes: dict, view_year: int
            ) -> tuple[list[dict], dict[str, dict]]:
    """The six overview cards, plus their level-2 nodes."""
    cards: list[dict] = []
    nodes: dict[str, dict] = {}
    eyebrow = "Tổng quan"
    portrait_lines, portrait_short = _portrait_sources(reading, axes)
    mechanism = _mechanism_sources(chart, axes)
    environment = _environment_sources(chart, reading)
    patterns = (reading.pattern_overview or {}).get("items") or []
    patterns_note = (reading.pattern_overview or {}).get("note", "")
    rhythm = _rhythm_sources(reading, view_year)
    balance = _balance(axes)
    self_axis = axes[ps.AXIS_SELF]
    said: set[str] = set()

    # §21–§24 — the deep records behind the four overview sections the brief singles out. Each is
    # built once and used in two places: its ``narrative`` deepens the level-2 body, and the record
    # itself is attached to the node so the audit package and the traceability check can read the
    # mechanism, the tensions and their supporting rule ids rather than re-deriving them from prose.
    #
    # ``for_chart`` reads every approved firing rather than one axis's, because a tension that lives
    # between two axes — stability on one and change on another — is invisible from inside either,
    # and §24 asks precisely for the chart's most meaningful internal pulls.
    chart_deep = di.for_chart(chart, noun="lá số này")
    self_deep = di.for_axis(chart, ps.AXIS_SELF, axis=self_axis)
    career_deep = di.for_axis(chart, ps.AXIS_CAREER, axis=axes[ps.AXIS_CAREER])
    # 1.2 must not repeat 1.1 (§22), so the portrait keeps the whole-chart record and the mechanism
    # section keeps the self axis's own — the same discipline the collapsed faces already follow.
    mechanism_deep = self_deep
    rhythm_deep = di.rhythm_lines(_rhythm_entries(chart, reading))

    plan = {
        "portrait": {
            "headline": [self_axis.core_theme] + portrait_short,
            "reading": portrait_lines,
            "strengths": self_axis.strengths,
            "watchouts": self_axis.challenges,
            # §21 — the richest high-level portrait: core drive (mechanism), what the structure is
            # holding together (its primary tension, one of them), how the same structure matures,
            # and the technical evidence behind it. The full tension unpacking is 1.6's job.
            "deep": {"luan_giai": portrait_lines, "chieu_sau": list(chart_deep.render(
                         di.SECTION_MECHANISM, di.SECTION_RELATIONS, di.SECTION_TENSIONS,
                         di.SECTION_DEVELOPMENT, di.SECTION_ANCHORS, tension_limit=1)),
                     "mat_thuan": self_axis.strengths,
                     "diem_can_luu_y": self_axis.challenges, "noi_gon": portrait_short},
            "record": chart_deep,
        },
        "mechanism": {
            "headline": mechanism[:1],
            "reading": mechanism,
            "strengths": axes[ps.AXIS_SELF].strengths,
            "watchouts": axes[ps.AXIS_SELF].challenges,
            # §22 — decision mechanism, reaction to pressure, how competing tendencies get resolved.
            # The self axis's own record, and explicitly *not* 1.1's: two sections reading the same
            # chart must not render the same paragraphs.
            "deep": {"luan_giai": mechanism, "chieu_sau": list(mechanism_deep.render(
                         di.SECTION_MECHANISM, di.SECTION_RELATIONS, di.SECTION_CONDITIONS,
                         di.SECTION_TWO_SIDED)),
                     "thuc_hanh": list(ps.synthesize_topic(chart, pi.TOPIC_PERSONALITY)
                                       .practical_expression)},
            "record": mechanism_deep,
        },
        "environment": {
            "headline": environment[:1],
            "reading": environment,
            "strengths": axes[ps.AXIS_CAREER].strengths[:2],
            "watchouts": axes[ps.AXIS_CAREER].challenges[:2],
            # §23 asks what the self↔environment relationship means *behaviourally* — does the
            # person adapt, reshape, resist, need external structure. That is the career axis's
            # mechanism and its redirects: the axis that actually reads Thiên Di and Nô Bộc.
            "deep": {"luan_giai": environment, "chieu_sau": list(career_deep.render(
                di.SECTION_MECHANISM, di.SECTION_RELATIONS, di.SECTION_TWO_SIDED))},
            "record": career_deep,
        },
        "patterns": {
            "headline": patterns[:1],
            "reading": patterns[:3],
            "deep": {"luan_giai": list(patterns), "noi_gon": [patterns_note] if patterns_note
                     else []},
        },
        "rhythm": {
            "headline": rhythm[:1],
            "reading": rhythm,
            # §31 — a longitudinal reading compares periods by theme. The palace names were already
            # here; what was missing is the comparison between them.
            "deep": {"luan_giai": rhythm, "chieu_sau": list(rhythm_deep)},
        },
        "balance": {
            "headline": balance["tensions"][:1] or balance["strengths"][:1],
            "reading": balance["strengths"][:1] + balance["challenges"][:1],
            "strengths": balance["strengths"],
            "watchouts": balance["challenges"],
            # §24 — the section the brief calls "especially important", and the one that gained the
            # most: each tension now says why both sides exist, how it shows up, when each side
            # dominates and how the two work together, instead of one line per pair. Tensions and
            # their conditions only — the mechanism and the development path belong to 1.1.
            "deep": {"luan_giai": balance["tensions"], "chieu_sau": list(chart_deep.render(
                         di.SECTION_TENSIONS)),
                     "mat_thuan": balance["strengths"],
                     "diem_can_luu_y": balance["challenges"]},
            "record": chart_deep,
        },
    }

    for card_id, number, title, key in OVERVIEW_CARDS:
        spec = plan[key]
        node_id = f"{NODE_OVERVIEW}:{key}"
        cards.append(_card(
            card_id, number, title, eyebrow,
            headline_sources=_unsaid(spec.get("headline", []), said),
            reading_sources=_unsaid(spec.get("reading", []), said),
            strengths=_unsaid(spec.get("strengths", []), said),
            watchouts=_unsaid(spec.get("watchouts", []), said),
            detail_node=node_id,
        ))
        # §dedup, learned the expensive way in V1: two cards that are different questions must not
        # render the same answer. 1.1 and 1.2 read the same axis, so without this the portrait and
        # the mechanism came out byte-identical on headline, short reading, strength and watch-out —
        # which reads as a bug even though both were correct. The deeper reading is untouched: only
        # the *collapsed face* of a later card avoids sentences an earlier one already used, and a
        # card left with nothing renders shorter rather than repeating.
        _remember(cards[-1], said)
        record = spec.get("record")
        nodes[node_id] = {
            "nodeId": node_id,
            "kind": NODE_OVERVIEW,
            "title": title,
            "number": number,
            "body": cards_mod.deep(**spec["deep"]),
            **_deep_block(record),
        }
    return cards, nodes


# --- Phần 2 ------------------------------------------------------------------------------------------


def _bazi_block(axis_id: str, chart: dict, bazi_cards: dict) -> dict:
    """§13 — the collapsed Bát Tự block that sits under an axis: conclusion, badge, one CTA.

    The verdict comes from :mod:`fate_reader.product_crosscheck`, which already compares the two
    systems' *declared dimensions*. The worst available verdict across the axis's topics is the one
    shown, because "củng cố ở một chủ đề, chưa rõ ở hai chủ đề khác" is more honestly reported as the
    weaker claim than as the stronger one.
    """
    meta = AXIS_META[axis_id]
    checks = [product_crosscheck.crosscheck(chart, topic) for topic in meta["crosscheck_topics"]]
    order = (product_crosscheck.VERDICT_REINFORCES, product_crosscheck.VERDICT_COMPLEMENTS,
             product_crosscheck.VERDICT_DIFFERS, product_crosscheck.VERDICT_NO_CLEAR_SIGNAL)
    verdict = product_crosscheck.VERDICT_NO_CLEAR_SIGNAL
    for candidate in order:
        if any(c.verdict == candidate for c in checks):
            verdict = candidate
            break
    lead = next((c for c in checks if c.verdict == verdict), checks[0] if checks else None)

    conclusion: list[str] = []
    if lead is not None:
        conclusion = _dedupe([lead.explanation_vi, *lead.bazi_lines_vi])[:3]

    cards = [bazi_cards[cid] for cid in meta["bazi_cards"] if cid in bazi_cards]
    return {
        "nodeId": f"{NODE_BAZI}:{axis_id}",
        "title": "Đào sâu bằng Bát Tự",
        "badge": BAZI_BADGE.get(verdict, ""),
        "verdict": verdict,
        "conclusion": conclusion,
        "cta": "Xem phân tích Bát Tự →",
        "available": bool(cards),
    }


def _bazi_node(axis_id: str, chart: dict, bazi_cards: dict) -> dict:
    """§14 — the expanded Bát Tự dive for one axis: its own thesis, then the comparison.

    The Bát Tự cards are the ones :mod:`fate_reader.bazi_reading` already built, so this is a
    selection of an existing independent reading rather than a second Bát Tự interpretation. The
    strength gates and Thập Thần mechanics stay where they were — level 3 — exactly as §14 asks.
    """
    meta = AXIS_META[axis_id]
    blocks = []
    for card_id in meta["bazi_cards"]:
        card = bazi_cards.get(card_id)
        if not card:
            continue
        blocks.append({
            "id": card_id,
            "title": card.get("title", ""),
            "eyebrow": card.get("eyebrow", ""),
            "deep": card.get("deep", {}),
            "evidence": card.get("evidence", {}),
        })
    comparisons = []
    for topic in meta["crosscheck_topics"]:
        check = product_crosscheck.crosscheck(chart, topic)
        comparisons.append({
            "topicId": topic,
            "verdict": check.verdict,
            "verdictVi": check.verdict_vi,
            "badge": BAZI_BADGE.get(check.verdict, ""),
            "explanation": check.explanation_vi,
            "baziLines": list(check.bazi_lines_vi),
        })
    return {
        "nodeId": f"{NODE_BAZI}:{axis_id}",
        "kind": NODE_BAZI,
        "title": "Phân tích Bát Tự",
        "blocks": blocks,
        "comparisonTitle": "Tử Vi và Bát Tự nhấn mạnh gì",
        "comparisons": comparisons,
        # §15 — agreement is reported, never converted into a prediction. Said once, here, rather
        # than under every comparison row.
        "note": ("Hai hệ được đọc độc lập rồi mới đối chiếu. Trùng nhau là một quan sát, "
                 "không phải căn cứ để dự đoán sự việc."),
    }


def _palace_node(chart: dict, palace: str, axis_id: str, axis_role: str = "",
                 axis_tensions: tuple[str, ...] = ()) -> dict:
    """§12 — one palace, one thesis, answering what it contributed. Per-factor rows stay at level 3.

    ``conditions`` used to be rendered straight into the page under the palace body. Every sentence
    in it is a rule's ``conditions_vi``, and every one of those is methodology — "Sao ở Quan Lộc cho
    biết phong cách làm việc…", "Đọc theo cung đang xét, không phải là đánh giá tốt xấu cho cả lá
    số." §24 rejects exactly those, so they are filtered out of the reading and kept on the
    :class:`~fate_reader.product_synthesis.PalaceInterpretation` for the technical basis.

    ``axis_tensions`` are the axis's own counterbalances, passed down and shown only when *this*
    palace declared one of the dimensions involved. That is §11's "local mechanism": a palace with a
    single approved factor still has something to explain if it is one half of the pull the axis
    above it is holding.
    """
    reading = ps.synthesize_palace(chart, palace, axis_role=axis_role)
    lines = _dedupe([reading.core_theme])
    if reading.modifier_subjects:
        # Named, not explained. This says the factor was weighed; the explanation of what each one
        # means is methodology and belongs to the technical basis.
        lines.append(TPL_MODIFIERS_WEIGHED.format(subjects=", ".join(reading.modifier_subjects)))
    relevant = ps.tensions_for_dimensions(axis_tensions, reading.dimensions)
    # §29 — a drill-down's job is the *mechanism* under the axis thesis, and it is allowed to be
    # more technical than the axis card. That is exactly the deep record: technical anchor, what it
    # means here, how other factors modify it, what this palace contributes.
    deep = di.for_palace(chart, palace, axis_role=axis_role, reading=reading)
    return {
        "nodeId": f"{NODE_PALACE}:{palace}",
        "kind": NODE_PALACE,
        "title": f"Cung {palace}",
        "axisId": axis_id,
        "about": reading.about,
        "role": axis_role,
        "body": cards_mod.deep(
            luan_giai=lines,
            chieu_sau=deep.narrative,
            mat_thuan=reading.strengths,
            diem_can_luu_y=reading.challenges,
            noi_gon=reading.summary_lines,
        ),
        "tensionsTitle": "Mâu thuẫn / điều kiện biểu hiện" if relevant else "",
        "tensions": list(relevant),
        "conditions": [c for c in reading.conditions if not ps.is_methodology(c)],
        "empty": reading.is_empty,
        **_deep_block(deep),
    }


def _part_2(chart: dict, reading: ur.UserReading, axes: dict, bazi_cards: dict
            ) -> tuple[list[dict], dict[str, dict]]:
    """The five life-axis cards, and every node that hangs beneath them."""
    cards: list[dict] = []
    nodes: dict[str, dict] = {}

    for axis_id in ps.AXIS_IDS:
        axis = axes[axis_id]
        meta = AXIS_META[axis_id]
        node_id = f"{NODE_AXIS}:{axis_id}"
        frame = ps.AXIS_FRAME[axis_id]

        bazi_block = _bazi_block(axis_id, chart, bazi_cards)
        # §25–§28's quality bar for this axis: why the tendency arises, what interacts with what,
        # which two valid pulls disagree, when each side shows, and how the same structure matures.
        deep = di.for_axis(chart, axis_id, axis=axis)
        roles = dict(axis.palace_roles)
        palace_children = []
        for palace in frame.detail_palaces or frame.palaces:
            role = roles.get(palace, "")
            palace_node = _palace_node(chart, palace, axis_id, axis_role=role,
                                       axis_tensions=axis.tensions)
            nodes[palace_node["nodeId"]] = palace_node
            palace_children.append({
                "nodeId": palace_node["nodeId"],
                "title": palace_node["title"],
                "role": role,
                "label": f"Chi tiết cung {palace}",
            })

        cards.append(_card(
            f"axis-{axis_id.lower()}", meta["number"], axis.title_vi, "Trục cuộc sống",
            headline_sources=[axis.core_theme] + list(axis.summary_lines),
            reading_sources=[axis.core_theme] + list(axis.summary_lines),
            strengths=axis.strengths,
            watchouts=axis.challenges,
            detail_node=node_id,
            purpose=frame.noun,
            badge=bazi_block["badge"],
        ))

        nodes[node_id] = {
            "nodeId": node_id,
            "kind": NODE_AXIS,
            "axisId": axis_id,
            "number": meta["number"],
            "title": axis.title_vi,
            "body": cards_mod.deep(
                luan_giai=[axis.core_theme],
                chieu_sau=deep.narrative,
                mat_thuan=axis.strengths,
                diem_can_luu_y=axis.challenges,
                thuc_hanh=axis.practical_expression,
                noi_gon=axis.summary_lines,
            ),
            "tensionsTitle": "Mâu thuẫn / điều kiện biểu hiện",
            # §22's tensions and §5's conditions of expression — both are readings. What used to be
            # appended here, ``axis.conditions``, is not: every one of those sentences explains how
            # to read a palace rather than what this chart says, so the block that promised the
            # reader a contradiction was delivering four lines of methodology instead (§24). They
            # remain on the :class:`~fate_reader.product_synthesis.AxisInterpretation`, which is what
            # the review package and the technical basis read, and are simply not sent to the page.
            "tensions": list(axis.tensions) + list(axis.conditions_of_expression),
            "palacesTitle": CTA_PALACES,
            "palaces": palace_children,
            "bazi": bazi_block,
            "evidence": {
                "title": CTA_TECHNICAL,
                # Level 3 is V1's evidence store, reached through the endpoint that already exists.
                # A second technical basis would be a second answer to the same question.
                "topicIds": list(meta["v1_topics"]),
                "available": True,
            },
            **_deep_block(deep),
        }
        nodes[bazi_block["nodeId"]] = _bazi_node(axis_id, chart, bazi_cards)
    return cards, nodes


def _is_all_methodology(block: str) -> bool:
    """True when **every** sentence in a block explains the reading rather than gives one.

    Whole blocks, deliberately, and this is the one decision in the filter worth defending. Dropping
    an individual sentence out of an approved paragraph would leave a string that exists nowhere in
    the approved corpus, so check 48/59 — the guard that says V2 invents no prose — could no longer
    tell an edited paragraph from a composed one, and the strongest property this reading has would
    be traded for a tidier caveat. A paragraph that is *entirely* methodology has no reading to
    lose; one that merely ends on a caveat keeps it.
    """
    from . import user_copy  # noqa: PLC0415 — only the composition path needs it

    parts = [s for s in user_copy.sentences(block or "") if _clean(s)]
    if not parts:
        return False
    return all(ps.is_methodology(s) for s in parts)


def _readable_blocks(blocks) -> list[str]:
    return [b for b in _dedupe(blocks) if not _is_all_methodology(b)]


# --- Phần 3 ------------------------------------------------------------------------------------------

TRANSITION_TITLE = "Chuyển giữa các giai đoạn"
LAYERS_TITLE = "Nền · giai đoạn · năm"


def _transition(chart: dict, entries: list[dict], index: int) -> list[str]:
    """§19 — the current decade beside the one before and the one after, as themes.

    The theme is **synthesised per decade**, not read off the timeline. The timeline's own
    ``theme`` is V1's section blurb, which is the identical sentence for every decade on every
    chart — so a transition built from it compared three periods and reported that nothing had
    changed, which is §19's failure written out in full ("do not compare only palace names").
    Synthesising gives each decade the meaning of the palace it actually runs on.

    Only the periods that exist are named: the first decade has nothing before it and the last has
    nothing after, and inventing either would be inventing astrology to fill a heading — the same
    failure :data:`LUU_NGUYET` exists to avoid. Three syntheses, not twelve: this block is only
    built for the decade the reader is in.
    """
    by_index = {int(e.get("index") or 0): e for e in entries}
    out: list[str] = []
    for offset, template in ((-1, TPL_PERIOD_PREV), (0, TPL_PERIOD_NOW), (1, TPL_PERIOD_NEXT)):
        entry = by_index.get(index + offset)
        if not entry:
            continue
        label = f"{entry.get('ageLabel', '')} tuổi · {entry.get('yearLabel', '')}".strip(" ·")
        theme = _period_theme(chart, entry)
        if not theme:
            continue
        out.append(template.format(label=label, theme=theme))
    return out


def _period_theme(chart: dict, entry: dict) -> str:
    """One decade's theme, from the natal meaning of the palace that decade runs on."""
    palace = _clean(str(entry.get("palace") or ""))
    if not palace:
        return ""
    try:
        reading = ps.synthesize_period(chart, ps.PERIOD_DECADE,
                                       str(entry.get("ageLabel") or ""), (palace,))
    except (KeyError, ValueError):
        return ""
    return _clean(reading.summary or "")


def _year_layers(chart: dict, axes: dict, entries: list[dict], current_index: int,
                 year_source: dict, view_year: int) -> list[str]:
    """§20 — natal baseline, then the decade it sits in, then what the year emphasises.

    The three layers stay technically separate: each line is one layer's own approved theme and no
    line is derived from another. What is new is only that they are shown *in that order*, which is
    what turns "2026 activates Thiên Di, Phu Thê…" into a statement about 2026 inside this decade.

    The natal line is the axis the year's own emphasis belongs to, so the baseline shown is the one
    the year is actually modulating rather than a general summary of the chart.
    """
    out: list[str] = []
    takeaway = _clean(year_source.get("takeaway") or "")
    natal = _natal_baseline(axes, year_source)
    if natal:
        out.append(TPL_LAYER_NATAL.format(theme=natal))
    current = next((e for e in entries if int(e.get("index") or 0) == current_index), None)
    decade_theme = _period_theme(chart, current) if current else ""
    if current and decade_theme:
        label = f"{current.get('ageLabel', '')} tuổi · {current.get('yearLabel', '')}".strip(" ·")
        out.append(TPL_LAYER_DECADE.format(label=label, theme=decade_theme))
    if takeaway:
        out.append(TPL_LAYER_YEAR.format(year=view_year, theme=takeaway))
    return out


def _natal_baseline(axes: dict, year_source: dict) -> str:
    """The natal thesis of the axis the year's emphasised palaces belong to.

    Falls back to the self axis, which is the one baseline every chart has. Matching is on the
    palaces the year activates, so a year that emphasises Phu Thê is read against the relationship
    axis rather than against whatever happens to be first.
    """
    activated = " ".join(str(a) for a in (year_source.get("activated") or []))
    best: tuple[int, str] = (0, "")
    for axis_id, axis in (axes or {}).items():
        hits = sum(1 for palace in ps.AXIS_FRAME[axis_id].palaces if palace in activated)
        if hits > best[0] and axis.summary:
            best = (hits, axis.summary)
    if best[1]:
        return best[1]
    self_axis = (axes or {}).get(ps.AXIS_SELF)
    return _clean(getattr(self_axis, "summary", "") or "")


def _period_dimensions(chart: dict, palace: str) -> tuple[str, ...]:
    """The dimensions the palace this period runs on actually declared.

    A period's own emphasis, in the same closed vocabulary the natal reading uses, so §30's "what
    tension becomes louder" can be an intersection rather than an assertion. An unknown or empty
    palace yields nothing, which correctly gives that period no deep block at all.
    """
    palace = _clean(palace)
    if not palace:
        return ()
    firings = [f for f in pi.firings_for_palace(chart, palace) if not f.rule.is_modifier]
    return ps.ordered_dimensions(firings) if firings else ()


def _part_3(chart: dict, reading: ur.UserReading, view_year: int, axes: dict | None = None
            ) -> tuple[dict, list[dict], dict, dict[str, dict]]:
    """3.0 the timeline, 3.1…3.n the actual đại vận, 3.8 the year, 3.9 the honest empty slot.

    Every period comes from :func:`fate_reader.periods.tuvi_decades` — the engine's own
    :class:`PeriodRef` list — so no age range is written here. The brief is explicit that the
    example range it quotes must not be hard-coded, and the way to guarantee that is to have no age
    arithmetic in this module at all.
    """
    nodes: dict[str, dict] = {}
    timeline_src = reading.decade_timeline or {}
    entries = timeline_src.get("entries") or []
    refs = {ref.index: ref for ref in periods.tuvi_decades(chart)}
    # §20's rule, applied to depth: a period may make an existing structural pull louder, and may
    # not introduce one. The natal dimension list is therefore the gate every period and the year
    # are read through.
    natal_dims = ps.ordered_dimensions([f for f in pi.evaluate(chart) if not f.rule.is_modifier])

    timeline_entries = []
    period_cards: list[dict] = []
    for entry in entries:
        index = int(entry.get("index") or 0)
        ref = refs.get(index)
        node_id = f"{NODE_PERIOD}:{index}"
        theme = (entry.get("overview") or [""])[0]
        timeline_entries.append({
            "index": index,
            "nodeId": node_id,
            "ageLabel": entry.get("ageLabel", ""),
            "yearLabel": entry.get("yearLabel", ""),
            "isCurrent": bool(entry.get("isCurrent")),
            "currentMark": entry.get("currentMark", ""),
            "focus": entry.get("focus", ""),
            "theme": theme,
            "startYear": ref.start_year_inclusive if ref is not None else None,
            "endYear": ref.end_year_inclusive if ref is not None else None,
            # The palace this decade runs on, straight off the engine's own PeriodRef. Carried so
            # the transition block can synthesise a real theme per decade rather than repeating the
            # timeline blurb three times.
            "palace": ref.label if ref is not None else "",
        })

    current = reading.current_decade or {}
    current_index = int(timeline_src.get("currentIndex") or 0)
    for entry in timeline_entries:
        is_current = entry["isCurrent"]
        source = current if is_current else {}
        headline = [source.get("takeaway", "")] if source else [entry["theme"]]
        reading_lines = (source.get("overview") or [])[:2] if source else [entry["theme"]]
        period_cards.append(_card(
            f"period-{entry['index']}", f"3.{entry['index']}",
            f"{entry['ageLabel']} tuổi · {entry['yearLabel']}", "Đại vận",
            headline_sources=headline,
            reading_sources=reading_lines,
            strengths=(source.get("matThuan") or []) if source else [],
            watchouts=(source.get("diemCanLuuY") or []) if source else [],
            detail_node=entry["nodeId"],
            badge=entry["currentMark"] or ("Hiện tại" if is_current else ""),
            purpose=entry["focus"],
        ))
        body_source = source if source else {}
        # The deep reading is ``luanGiai`` and **not** ``luanGiai + overview``. For a topic card V1's
        # ``overview`` is the reading; for a period it is the section's own purpose line plus the
        # pointer at the evidence below it — "Mười năm bạn đang ở trong, và những cung mà cấu trúc
        # giai đoạn này chạm tới." and "Các dữ kiện chi tiết của phần này được trình bày trong phần
        # Cơ sở luận giải bên dưới." Folding those in put §24's two rejected shapes, a section
        # description and a methodology pointer, inside the interpretation itself. They are V1 chrome
        # and V1 renders them as chrome; only V2's fold made them read as the conclusion.
        deep_lines = _readable_blocks([body_source.get("takeaway", "")]
                                      + list(body_source.get("luanGiai") or []))
        if not deep_lines:
            deep_lines = _readable_blocks(body_source.get("overview") or [entry["theme"]])
        # §30 — the current decade is read as natal baseline → what it activates → what tension
        # becomes louder → what developmental task follows. The first two were already here as the
        # transition block; the last two are the deep record, and only the *current* decade gets
        # them: a period nobody is in has no task to emerge, and saying so twelve times would make
        # the one that matters unfindable.
        period_deep = di.for_period(
            chart, _period_dimensions(chart, entry["palace"]), natal_dims,
            f"{entry['ageLabel']} tuổi") if is_current else None
        nodes[entry["nodeId"]] = {
            "nodeId": entry["nodeId"],
            "kind": NODE_PERIOD,
            "index": entry["index"],
            "title": f"Đại vận {entry['ageLabel']} tuổi ({entry['yearLabel']})",
            "focus": entry["focus"],
            "isCurrent": is_current,
            "body": cards_mod.deep(
                luan_giai=deep_lines,
                chieu_sau=(period_deep.narrative if period_deep is not None else ()),
                mat_thuan=body_source.get("matThuan") or [],
                diem_can_luu_y=body_source.get("diemCanLuuY") or [],
                thuc_hanh=body_source.get("thucHanh") or [],
                noi_gon=body_source.get("noiGon") or [],
                bazi=body_source.get("bazi") or {},
                status_note=body_source.get("statusNote", ""),
            ),
            "transitionTitle": TRANSITION_TITLE if is_current else "",
            "transition": _transition(chart, timeline_entries, entry["index"]) if is_current
            else [],
            "activatedTitle": "Các lĩnh vực được kích hoạt",
            "activated": list(body_source.get("activated") or []),
            "baziNodeId": f"{NODE_BAZI}:period" if is_current else "",
            "evidence": {"title": CTA_TECHNICAL,
                         "topicIds": ["current-decade" if is_current else "decades"],
                         "available": True},
            **_deep_block(period_deep),
        }

    year_source = reading.current_year or {}
    year_node = f"{NODE_YEAR}:{view_year}"
    year_deep = _readable_blocks([year_source.get("takeaway", "")]
                                 + list(year_source.get("luanGiai") or []))
    if not year_deep:
        year_deep = _readable_blocks(year_source.get("overview") or [])
    # §32 — the year is read as natal baseline + current decade + annual emphasis, and the question
    # it has to answer beyond "which palaces are active" is *which existing tension this year turns
    # up*. The palaces the year activates are the year's own emphasis, so their dimensions are what
    # is intersected with the natal ones; a year that emphasises nothing the chart declared gets no
    # deep block rather than a manufactured one.
    year_palaces = [_clean(str(a)) for a in (year_source.get("activated")
                                             or ur._annual_palaces(chart))]
    year_dims: list[str] = []
    for palace in year_palaces:
        for dim in _period_dimensions(chart, palace):
            if dim not in year_dims:
                year_dims.append(dim)
    year_record = di.for_period(chart, tuple(year_dims), natal_dims, str(view_year),
                                domain=f"năm {view_year}")
    year_card = _card(
        "current-year", "3.8", year_source.get("title", f"Năm {view_year}"), "Lưu niên",
        headline_sources=[year_source.get("takeaway", "")],
        reading_sources=(year_source.get("overview") or [])[:2],
        strengths=year_source.get("matThuan") or [],
        watchouts=year_source.get("diemCanLuuY") or [],
        detail_node=year_node,
        badge="Hiện tại",
        purpose=year_source.get("decadeContext", ""),
    )
    nodes[year_node] = {
        "nodeId": year_node,
        "kind": NODE_YEAR,
        "title": year_source.get("title", f"Năm {view_year}"),
        "decadeContext": year_source.get("decadeContext", ""),
        "body": cards_mod.deep(
            luan_giai=year_deep,
            chieu_sau=year_record.narrative,
            mat_thuan=year_source.get("matThuan") or [],
            diem_can_luu_y=year_source.get("diemCanLuuY") or [],
            thuc_hanh=year_source.get("thucHanh") or [],
            noi_gon=year_source.get("noiGon") or [],
            bazi=year_source.get("bazi") or {},
            status_note=year_source.get("statusNote", ""),
        ),
        "layersTitle": LAYERS_TITLE,
        "layers": _year_layers(chart, axes, timeline_entries, current_index, year_source,
                               view_year),
        "activatedTitle": year_source.get("activatedTitle", "") or "Các lĩnh vực được kích hoạt",
        # §21 asks which life axis the year emphasises, and the annual section publishes no
        # activation list — so V1 falls back to the engine's own ``luuNien`` focus plus its tam hợp,
        # and V2 has to make the same fallback or the year is the one layer that names nothing. Left
        # to ``year_source`` alone this list was empty on every chart, which reads as "nothing is
        # emphasised this year" rather than as a missing lookup.
        "activated": list(year_source.get("activated") or ur._annual_palaces(chart)),
        "baziNodeId": f"{NODE_BAZI}:year",
        "evidence": {"title": CTA_TECHNICAL, "topicIds": ["current-year"], "available": True},
        **_deep_block(year_record),
    }

    nodes[f"{NODE_LUU_NGUYET}:{view_year}"] = {
        "nodeId": f"{NODE_LUU_NGUYET}:{view_year}",
        "kind": NODE_LUU_NGUYET,
        "title": LUU_NGUYET["title"],
        "status": LUU_NGUYET_NOT_READY,
        "available": False,
        "note": LUU_NGUYET["note"],
    }

    timeline = {
        "id": "timeline",
        "number": "3.0",
        "title": "Dòng thời gian tổng quan",
        "lede": timeline_src.get("lede", ""),
        "currentIndex": current_index,
        "entries": timeline_entries,
    }
    return timeline, period_cards, year_card, nodes


# --- the model -----------------------------------------------------------------------------------------


@dataclass
class ReadingV2:
    """One chart, one viewing year, arranged as V2. Levels 1 and 2 are deliberately separate."""

    semantic_snapshot_id: str
    provenance_hash: str
    report_build_id: str
    framework: str
    khoi_0: dict
    part_1_cards: list[dict]
    axis_cards: list[dict]
    timeline: dict
    period_cards: list[dict]
    year_card: dict
    view_year: int
    #: Level 2, keyed by node id. **Never shipped with the overview** — that is the whole feature.
    nodes: dict = field(default_factory=dict)
    method: dict = field(default_factory=dict)
    structure_version: str = STRUCTURE_VERSION

    def overview_payload(self) -> dict:
        """Level 1 only: Khối 0, six collapsed Part 1 cards, five collapsed axes, the timeline."""
        return {
            "mode": MODE_V2,
            "framework": self.framework,
            "structureVersion": self.structure_version,
            "readingId": self.semantic_snapshot_id,
            "viewYear": self.view_year,
            "khoi0": self.khoi_0,
            "parts": [
                {"id": PART_1, "number": "1", "title": "Tổng quan", "cards": self.part_1_cards},
                {"id": PART_2, "number": "2", "title": "Trục cuộc sống", "cards": self.axis_cards},
                {
                    "id": PART_3, "number": "3", "title": "Đại vận và thời điểm",
                    "timeline": self.timeline,
                    "cards": self.period_cards + [self.year_card],
                    "luuNguyet": dict(LUU_NGUYET,
                                      nodeId=f"{NODE_LUU_NGUYET}:{self.view_year}"),
                },
            ],
            "method": self.method,
            "lazy": {
                "nodeCount": len(self.nodes),
                "nodeIds": sorted(self.nodes),
            },
        }

    def node_payload(self, node_id: str) -> dict | None:
        """Level 2 for one node, bound to this reading. ``None`` when the node does not exist."""
        node = self.nodes.get(node_id)
        if node is None:
            return None
        return {
            "mode": MODE_V2,
            "readingId": self.semantic_snapshot_id,
            "structureVersion": self.structure_version,
            **node,
        }

    # -- what the audits read ---------------------------------------------------------------------

    def level_1_text(self) -> list[str]:
        """Every string the overview can put in front of a reader. What the level-1 lint counts."""
        out: list[str] = []

        def walk(node) -> None:
            if isinstance(node, str):
                out.append(node)
            elif isinstance(node, dict):
                for key, value in node.items():
                    if key in ("trace", "readingId", "nodeId", "nodeIds", "verdict", "status",
                               "structureVersion", "mode", "framework", "topicIds", "axisId",
                               "kind", "id"):
                        continue
                    walk(value)
            elif isinstance(node, (list, tuple)):
                for value in node:
                    walk(value)

        walk(self.overview_payload())
        return [t for t in out if t]

    def level_2_text(self) -> list[str]:
        out: list[str] = []
        for node_id in self.nodes:
            payload = self.node_payload(node_id) or {}
            for value in _walk_strings(payload):
                out.append(value)
        return out

    def collapsed_cards(self) -> list[dict]:
        return list(self.part_1_cards) + list(self.axis_cards) + list(self.period_cards) + [
            self.year_card]


def _walk_strings(node) -> list[str]:
    out: list[str] = []
    if isinstance(node, str):
        return [node] if node else []
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("readingId", "nodeId", "kind", "axisId", "verdict", "topicIds", "status"):
                continue
            # The deep-interpretation record is an *audit* surface, not a reader surface. Its
            # ``narrative`` is already on the page through ``body.chieuSau``, and the rest of it —
            # rule ids, claim ids, dimension names, relationship types — is engine vocabulary by
            # design, so walking it made the level-2 lint report a leak for content no reader is
            # ever shown. Skipped here rather than sanitised, because the ids being intact is the
            # entire point of §41's traceability.
            if key in ("deep", "deepVersion"):
                continue
            out.extend(_walk_strings(value))
    elif isinstance(node, (list, tuple)):
        for value in node:
            out.extend(_walk_strings(value))
    return out


def build(chart: dict, *, year: int | None = None, decade_index: int | None = None,
          report: dict | None = None, reading: ur.UserReading | None = None) -> ReadingV2:
    """Compose V2 for one chart.

    ``report`` and ``reading`` may be passed when the caller already built them, so the V1 reading,
    the audit document and this composition are provably the same document rather than three builds
    that happen to agree — the property that makes "semantic drift = 0" checkable instead of hoped
    for.
    """
    try:
        view_year = int(year) if year not in (None, "") else int(chart.get("viewYear") or 0)
    except (TypeError, ValueError):
        view_year = 0
    if not view_year:
        raise ReadingV2Error("thiếu năm đang xem")

    try:
        doc = report if report is not None else composition.build_report(
            chart, decade_index=decade_index, year=view_year)
        base = reading if reading is not None else ur.build(
            chart, year=view_year, decade_index=decade_index, report=doc)
    except ur.UserReadingError:
        raise
    except Exception as exc:  # noqa: BLE001 — a half-composed V2 is still a V2 failure
        raise ReadingV2Error(str(exc)) from exc

    bazi_cards = {card["id"]: card for card in (base.bazi_access or {}).get("cards") or []}
    axes = _axis_readings(chart)

    khoi_0 = _khoi_0(chart, base)
    part_1_cards, part_1_nodes = _part_1(chart, base, axes, view_year)
    axis_cards, part_2_nodes = _part_2(chart, base, axes, bazi_cards)
    timeline, period_cards, year_card, part_3_nodes = _part_3(chart, base, view_year, axes)

    nodes: dict[str, dict] = {}
    nodes.update(part_1_nodes)
    nodes.update(part_2_nodes)
    nodes.update(part_3_nodes)

    return ReadingV2(
        semantic_snapshot_id=base.semantic_snapshot_id,
        provenance_hash=base.provenance_hash,
        report_build_id=base.report_build_id,
        framework=base.framework,
        khoi_0=khoi_0,
        part_1_cards=part_1_cards,
        axis_cards=axis_cards,
        timeline=timeline,
        period_cards=period_cards,
        year_card=year_card,
        view_year=view_year,
        nodes=nodes,
        method=dict(base.methodology_access or {}),
    )


# --- the reading cache -----------------------------------------------------------------------------
#
# Lazy loading only helps if fetching a node is *cheap*. It is not, by default: a node request is
# stateless, so the server rebuilds the composition to answer it — measured at ~3.5 s, which is
# slower than the whole V1 payload it was supposed to improve on. Shipping that would have made the
# structure a regression disguised as an optimisation, and the failure mode is the worst kind: the
# metric everyone quotes (initial payload) improves while the experience gets worse.
#
# So one reading is kept per (chart, viewing year) and every node of it is answered from memory.
# Three properties make this safe rather than clever:
#
# * **The key contains the versions.** A composition or structure change cannot be answered from an
#   entry built by the previous one.
# * **It is process-local**, like the meeting rooms, and the App Service runs one worker by platform
#   invariant. A second worker would simply mean two caches, not a wrong answer.
# * **It holds a whole reading, never a fragment.** A cache of individual nodes could serve two nodes
#   from two different builds, which is exactly the mixing the ``readingId`` check exists to prevent.

_CACHE_MAX = 32
_cache: "OrderedDict[str, ReadingV2]" = OrderedDict()
_cache_lock = threading.Lock()


def cache_key(chart: dict, year: int) -> str:
    body = json.dumps(chart, sort_keys=True, ensure_ascii=False, default=str)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:32]
    return f"{digest}:{year}:{STRUCTURE_VERSION}:{cr.COMPOSITION_VERSION_ID}"


def cached(chart: dict, *, year: int, produce) -> ReadingV2:
    """The reading for this chart and year, built at most once per process while it stays hot.

    ``produce`` is called outside the lock: it takes seconds, and holding a process-wide lock across
    it would serialise every reader in the app behind whoever asked first — the same rule the
    meeting rooms follow about never doing slow work under a lock. Two concurrent misses therefore
    build twice and the second wins, which costs one duplicate build and cannot produce a wrong
    answer, since both builds of the same chart are the same reading.
    """
    key = cache_key(chart, year)
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
            return hit
    reading = produce()
    with _cache_lock:
        _cache[key] = reading
        _cache.move_to_end(key)
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    return reading


def cache_clear() -> None:
    """Drop every cached reading. For tests and for a deliberate operator reset."""
    with _cache_lock:
        _cache.clear()


def cache_stats() -> dict:
    with _cache_lock:
        return {"entries": len(_cache), "max": _CACHE_MAX}


def structure_manifest() -> dict:
    """The information architecture, with no chart in front of it. What the review reads back."""
    return {
        "mode": MODE_V2,
        "structureVersion": STRUCTURE_VERSION,
        "parts": [{"id": pid, "number": number, "title": title}
                  for pid, number, title in PART_TITLES],
        "overviewCards": [{"id": cid, "number": number, "title": title}
                          for cid, number, title, _key in OVERVIEW_CARDS],
        "axes": [{"axisId": axis_id, "number": AXIS_META[axis_id]["number"],
                  "title": ps.AXIS_FRAME[axis_id].title_vi,
                  "palaces": list(ps.AXIS_FRAME[axis_id].palaces),
                  "topics": list(ps.AXIS_FRAME[axis_id].topic_ids),
                  "baziCards": list(AXIS_META[axis_id]["bazi_cards"])}
                 for axis_id in ps.AXIS_IDS],
        "nodeKinds": [NODE_OVERVIEW, NODE_AXIS, NODE_PALACE, NODE_BAZI, NODE_PERIOD, NODE_YEAR,
                      NODE_LUU_NGUYET],
        "luuNguyet": dict(LUU_NGUYET),
        "compositionVersion": cr.COMPOSITION_VERSION_ID,
    }

