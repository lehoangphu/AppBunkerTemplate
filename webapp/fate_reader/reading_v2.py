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

import difflib
import hashlib
import json
import os
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

from . import bazi_reading
from . import board
from . import architecture
from . import architecture_synthesis as arch_syn
from . import cards as cards_mod
from . import composition
from . import composition_registry as cr
from . import deep_interpretation as di
from . import palace_mechanism as pm
from . import periods
from . import product_crosscheck
from . import product_interpretation as pi
from . import product_synthesis as ps
from . import relations
from . import synthesis_roles as sr
from . import user_reading as ur

MODE_V2 = "READING_STRUCTURE_V2"

#: Bumped when the *shape* of this composition changes — a part, a node kind, a payload key. It is
#: not a semantic identity and never participates in one: ``semanticSnapshotId`` still says what the
#: chart means, and this says how it was arranged.
STRUCTURE_VERSION = "FR_READING_STRUCTURE_V2_v2.2"

#: Two sentences are the same statement at or above this similarity. See :func:`_near`.
NEAR_RATIO = 0.90

#: §20 of the brief. The engine has no deterministic lưu nguyệt calculation — searched for, not
#: assumed — so the slot exists, says so, and stays disabled. Fabricating monthly astrology to fill
#: a heading is the one failure mode this section is written to make impossible.
LUU_NGUYET_NOT_READY = "LUU_NGUYET_NOT_READY"

LUU_NGUYET = {
    "id": "luu-nguyet",
    "number": "3.3",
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
#: The same sentence when the reading presents fewer đại vận than the chart has.
#:
#: :data:`fate_reader.periods.READING_DECADE_LIMIT` trims what is *shown*, and the count in the
#: sentence above is the count of what is shown — so on a twelve-period chart it would have said
#: "chia thành 8 đại vận", which is a statement about tử vi and it is false. A reading that trims
#: itself has to say so rather than restate the chart smaller.
TPL_DECADE_SPAN_LIMITED = ("Lá số này chia thành {total} đại vận; phần luận trình bày {count} đại "
                           "vận đầu, từ {first_age} tuổi ({first_years}) đến {last_age} tuổi "
                           "({last_years}).")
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

#: §19 — what a *secondary* copy is replaced with.
#:
#: The layout reset gives every interpretation exactly one primary home (:data:`CONTENT_OWNERSHIP`).
#: A card that would otherwise have repeated a sentence another card owns says where it lives
#: instead. It is a pointer, never a second telling, and it is declared here for the same reason the
#: other structural sentences are: so the "no invented prose" audit can tell a cross-reference from a
#: paragraph somebody composed.
#:
#: **The section number is deliberately not in the sentence.** ``cards.collapse`` selects by
#: sentence, and its splitter reads the dot in "mục 2.1 Con người" as a full stop — so a pointer
#: carrying a number rendered on the card as "…được luận ở mục 2." followed by a stray "1 Con người
#: và nội tâm.". The title alone is unambiguous and is what the heading actually says.
TPL_SEE_SECTION = "Nội dung này được trình bày ở mục {title}."

#: §13/§19 — how a đại vận the engine could not read presents itself.
#:
#: This used to be how *every* non-current decade presented itself, because only the current one was
#: ever run through the period-reading machinery: the other eleven cards carried a frame and a
#: pointer where their luận giải belonged. They now each get their own approved reading
#: (:func:`fate_reader.user_reading._decade_timeline`), so these two sentences are the **fallback**
#: rather than the rule — what a decade says when its activation list yields no palace the product
#: policy can read, which is the only remaining case in which there is genuinely nothing to say.
#:
#: Keeping them is not tidiness. Without a fallback that names the period and points at the axis
#: owning its palace, such a decade would render an empty card, and an empty card is
#: indistinguishable from a broken one.
TPL_PERIOD_THEME = "Giai đoạn {label} chạy trên cung {palace}."
TPL_PERIOD_OWNER = "Nền của giai đoạn này được luận ở mục {title}."

STRUCTURAL_SENTENCES: tuple[str, ...] = (
    TPL_DECADE_SPAN, TPL_DECADE_SPAN_LIMITED, TPL_CURRENT_DECADE, TPL_RHYTHM_NOTE,
    TPL_MODIFIERS_WEIGHED,
    TPL_PERIOD_PREV, TPL_PERIOD_NOW, TPL_PERIOD_NEXT,
    TPL_LAYER_NATAL, TPL_LAYER_DECADE, TPL_LAYER_YEAR,
    TPL_SEE_SECTION, TPL_PERIOD_THEME, TPL_PERIOD_OWNER,
)


def structural_patterns() -> tuple:
    """:data:`STRUCTURAL_SENTENCES` as regexes, for the check that nothing else is composed here."""
    import re  # noqa: PLC0415 — only the audit path needs it

    out = []
    for template in (STRUCTURAL_SENTENCES + ps.SYNTHESIS_TEMPLATES + di.DEEP_TEMPLATES
                     + pm.PALACE_TEMPLATES + arch_syn.ARCHITECTURE_TEMPLATES):
        pattern = re.escape(template)
        pattern = re.sub(r"\\\{[a-z_]+\\\}", ".+?", pattern)
        out.append(re.compile("^" + pattern + "$", re.IGNORECASE | re.UNICODE))
    # The confidence notes are fixed strings rather than templates, and are declared the same way.
    for text in (CONFIDENCE_WITH_HOUR, CONFIDENCE_WITHOUT_HOUR, LUU_NGUYET["note"],
                 BAZI_EXPLORE_LEDE):
        out.append(re.compile("^" + re.escape(text) + "$", re.IGNORECASE | re.UNICODE))
    return tuple(out)


#: 0.1's note. Not a hedge and not astrology: a statement about the *input*, which is the one thing
#: a reader can actually check and correct.
CONFIDENCE_WITH_HOUR = ("Giờ sinh quyết định vị trí cung Thân và một phần các sao an theo giờ. "
                        "Nếu giờ sinh chưa chắc, phần liên quan tới Thân nên được xem lại trước.")
CONFIDENCE_WITHOUT_HOUR = ("Chưa có giờ sinh, nên phần liên quan tới cung Thân và các sao an theo "
                           "giờ không được kết luận.")

#: §9A — the second entry point into Bát Tự.
#:
#: Bát Tự is *not* a second report appended to the reading: its primary home is inside the life axis
#: it deepens (§9B, :func:`_bazi_block`). This directory is an alternative *route* to those very same
#: nodes — the same ``bazi:<axis>`` payloads, listed in one place for a reader who came looking for
#: Bát Tự rather than for a life question. Because it links nodes instead of copying them, adding it
#: cannot create a second primary home for anything.
BAZI_EXPLORE_LEDE = ("Bát Tự được đọc độc lập rồi mới đối chiếu với Tử Vi. Mỗi mục dưới đây mở phần "
                     "Bát Tự của đúng trục cuộc sống tương ứng.")
BAZI_EXPLORE_TITLE = "Khám phá Bát Tự"


class ReadingV2Error(Exception):
    """The V2 reading could not be built. Never falls back to a partially composed one."""


#: Per-build, per-thread memo for :func:`_period_theme`.
#:
#: **Thread-local and cleared by every build, deliberately.** The App Service runs one gunicorn
#: worker with 32 threads for the whole site, so a module-level dict here would let one visitor's
#: chart answer another visitor's decade — a wrong reading with no error anywhere, which is the one
#: class of bug this app spends most of its checks preventing.
_build_state = threading.local()


def _period_themes() -> dict:
    cache = getattr(_build_state, "period_themes", None)
    if cache is None:
        cache = {}
        _build_state.period_themes = cache
    return cache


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

#: Khối 0's identity, declared here rather than written into :func:`_khoi_0`'s literal, because the
#: loading checklist names it too and a second copy of the title is how the checklist and the
#: heading it describes drift apart.
KHOI_0_ID = "khoi-0"
KHOI_0_NUMBER = "0"
KHOI_0_TITLE = "Thông tin lá số"

#: §57 — the two build stages that happen *after* the composition, and therefore the only two in
#: :func:`build_plan` that are not named by the composition registry.
#:
#: ``compose`` is :func:`fate_reader.user_reading.build`: the approved report turned into the cards a
#: normal reader is given. ``structure`` is :func:`build` in this module: those cards arranged into
#: Khối 0 and Phần 1–3. Both are named for what the reader gets out of them rather than for the
#: function that does it — "Viết lời cho từng mục" is a fact about the product, "user_reading.build"
#: would be the engine narrating itself, which §57 forbids and ``check_fate_reader_loading.py``
#: fails on.
PROGRESS_COMPOSE_ID = "compose"
PROGRESS_COMPOSE_LABEL = "Viết lời cho từng mục"
PROGRESS_STRUCTURE_ID = "structure"
PROGRESS_STRUCTURE_LABEL = "Sắp xếp bản đọc theo từng phần"

#: Part 3's subsections, and the reason this is declared rather than formatted at each call site.
#:
#: The brief that built V2 numbered periods "3.1…3.n" while *also* fixing 3.8 = lưu niên and
#: 3.9 = lưu nguyệt. Those cannot both hold: this engine gives most charts twelve đại vận, so period
#: 8 and the year were both "3.8", and period 9 and lưu nguyệt were both "3.9". The old code shipped
#: that collision literally and the audit worked around it internally (``Đ<n>``), which kept a real
#: duplicate from hiding behind it but left two headings sharing a number on the page.
#:
#: Part 3 is therefore one level deeper. Đại vận is a **section** (3.1) whose children are the
#: individual decades (3.1.1…3.1.n), so lưu niên and lưu nguyệt get the next two section numbers and
#: nothing can collide however many decades a chart has:
#:
#: * ``3.0`` dòng thời gian tổng quan — the timeline, which is also Part 3's navigation
#: * ``3.1`` đại vận — ``3.1.1 … 3.1.n``, numbered from :func:`fate_reader.periods.tuvi_decades`
#: * ``3.2`` lưu niên
#: * ``3.3`` lưu nguyệt — the honest empty slot, still ``LUU_NGUYET_NOT_READY``
PART_3_TIMELINE_NUMBER = "3.0"
PART_3_PERIODS_NUMBER = "3.1"
PART_3_YEAR_NUMBER = "3.2"
PART_3_LUU_NGUYET_NUMBER = LUU_NGUYET["number"]

#: ``(id, number, title)`` per Part 3 subsection. The manifest publishes it, so a review can read the
#: information architecture back without a chart in front of it.
PART_3_SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("timeline", PART_3_TIMELINE_NUMBER, "Dòng thời gian tổng quan"),
    ("dai-van", PART_3_PERIODS_NUMBER, "Đại vận"),
    ("luu-nien", PART_3_YEAR_NUMBER, "Lưu niên"),
    ("luu-nguyet", PART_3_LUU_NGUYET_NUMBER, "Lưu nguyệt"),
)

#: The 3.1 group heading, rendered once above the đại vận cards.
#:
#: It exists because 3.1.1…3.1.n are *children* of something, and a child number with no parent on
#: the page reads as a typo. It carries no interpretation and no age range — the timeline above it
#: already prioritises real ages and years (and must keep doing so), so this is a label only.
PART_3_PERIOD_GROUP = {
    "id": "dai-van",
    "number": PART_3_PERIODS_NUMBER,
    "title": "Đại vận",
}


def period_number(ordinal: int) -> str:
    """``3.1.k`` for the *k*-th đại vận, counting from 1 in ``PeriodRef`` order.

    ``ordinal`` is a position in :func:`fate_reader.periods.tuvi_decades`, never a chart-supplied
    index and never an age. Deriving it from the PeriodRef order is what keeps the numbering
    contiguous and collision-free on a chart whose ``daiVan`` entries are numbered from zero, or
    from something else entirely.
    """
    return f"{PART_3_PERIODS_NUMBER}.{int(ordinal)}"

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

#: §3 again, applied to the architecture: **one idea has one home.**
#:
#: 1.4 owns the chart's architecture. An axis gets only the part of it that lands on the palaces that
#: axis actually reads, under its own label, and it is deliberately kept *beside* the axis reading
#: rather than merged into it. Merging would put the same sentences in two owners and make the
#: layout audit right to complain; restating the whole of 1.4 here is exactly what the brief asked
#: not to happen.
ARCHITECTURE_CONTEXT_TITLE = "Vị trí trong kiến trúc lá số"

#: 1.4's second block. The local configurations are **supporting structures**, and the brief is
#: explicit that they must not take the head of the section — so they sit below the synthesis under a
#: heading that says what they are, rather than under the mechanism heading every other card uses.
OTHER_STRUCTURES_TITLE = "Các cấu trúc đáng chú ý khác"

NODE_AXIS = "axis"
NODE_PALACE = "palace"
NODE_BAZI = "bazi"
NODE_OVERVIEW = "overview"
NODE_PERIOD = "period"
#: §12 — the *collapsed face* of a đại vận nobody has selected yet.
#:
#: Kept apart from :data:`NODE_PERIOD`, which is that period's deep reading. A reader who taps a tick
#: on the timeline gets this — a headline and a short overview — and only a second tap loads the
#: reading. Before the reset the overview shipped all twelve collapsed period cards at once, which is
#: the "expand every decade" shape §12 rejects: eleven readings nobody asked for, in a continuous
#: feed, drowning the two periods that are actually about now.
NODE_PERIOD_CARD = "period-card"
NODE_YEAR = "year"
NODE_LUU_NGUYET = "luu-nguyet"

#: §3 and §27 — **one idea has one home**, declared rather than left implicit.
#:
#: Each entry is ``block key -> (section number, section title)``. Two things read it: the collapsed
#: faces, which are deduplicated in *this* order so a section can never be stripped of the content it
#: owns by a section that merely mentions it; and the layout audit, which reports any user-facing
#: block that has no home (an orphan) or two homes (a duplicate).
#:
#: The order is ownership order, **not render order**, and the difference is the whole fix. Part 1
#: renders first but reads across the chart, so left to render order it claimed each axis's thesis
#: and Part 2 — where §3 puts the axis theses — repeated it a screen later. Claiming is therefore
#: done Part 2 → Part 3 → Part 1, and Part 1's cards are composed from what they alone own: the
#: portrait blocks, the decision mechanism, the environment rules, the pattern overview, the
#: structural rhythm sentences and the cross-axis tensions.
CONTENT_OWNERSHIP: tuple[tuple[str, str, str], ...] = (
    ("axis-thesis", "2.x.1", "Kết luận trục"),
    ("palace-mechanism", "2.x.n", "Chi tiết cung"),
    ("bazi-axis", "2.x", "Đào sâu bằng Bát Tự"),
    ("period-reading", f"{PART_3_PERIODS_NUMBER}.x", "Đại vận"),
    ("year-reading", PART_3_YEAR_NUMBER, "Lưu niên"),
    ("portrait", "1.1", "Chân dung tổng thể"),
    ("mechanism", "1.2", "Cơ chế bản thân"),
    ("environment", "1.3", "Quan hệ với môi trường sống"),
    ("patterns", "1.4", "Cấu trúc nổi bật của lá số"),
    ("rhythm", "1.5", "Nhịp cuộc đời"),
    ("balance", "1.6", "Điểm mạnh, điểm dễ mất cân bằng, mâu thuẫn"),
    ("birth-data", "0.1", "Dữ liệu sinh và độ tin cậy"),
    ("chart-structure", "0.2", "Mệnh, Thân, Cục, âm dương thuận nghịch"),
    ("chart-table", "0.3", "Bảng 12 cung"),
    ("technical-evidence", "L3", "Cơ sở luận giải"),
    ("method", "i", "Phương pháp & nguồn"),
)

#: Where a Part 1 card's content lives when Parts 2/3 already claimed all of it.
#:
#: Only ever used for the cross-reference in :data:`TPL_SEE_SECTION`, and only when a card would
#: otherwise render empty — which on the reference chart happens to none of them. It is derived from
#: the axis frames rather than typed out, so an axis that is renamed cannot leave a pointer aimed at
#: a heading that no longer exists.
OWNER_BY_KEY: dict[str, tuple[str, str]] = {
    "portrait": (AXIS_META[ps.AXIS_SELF]["number"], ps.AXIS_FRAME[ps.AXIS_SELF].title_vi),
    "mechanism": (AXIS_META[ps.AXIS_SELF]["number"], ps.AXIS_FRAME[ps.AXIS_SELF].title_vi),
    "environment": (AXIS_META[ps.AXIS_CAREER]["number"], ps.AXIS_FRAME[ps.AXIS_CAREER].title_vi),
    "patterns": ("0.3", "Bảng 12 cung"),
    "rhythm": ("3.0", "Dòng thời gian tổng quan"),
    "balance": (AXIS_META[ps.AXIS_SELF]["number"], ps.AXIS_FRAME[ps.AXIS_SELF].title_vi),
}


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


def _near(text: str, said: dict[str, str], owner: str, ratio: float = NEAR_RATIO) -> bool:
    """Has a **different** section already claimed this sentence, exactly or near enough?

    Exact matching is not enough and this is not a theoretical worry — it is what the reset was
    filed about. "Về con người bạn, lá số của bạn nói nhiều nhất về cách dùng nguồn lực và độ ổn
    định." and "Về con người và nội tâm bạn, lá số của bạn nói nhiều nhất về cách dùng nguồn lực và
    độ ổn định." are different strings and the same claim, so sentence-identical dedup let the reader
    meet it twice a screen apart and reported zero duplicates while doing it.

    ``owner`` is what makes this safe to run in any order. Claims are tagged with the section that
    made them, so a section is never stripped of its own content by its own earlier claim — which is
    what lets ownership be declared (:data:`CONTENT_OWNERSHIP`) instead of being an accident of which
    part happens to be composed first.
    """
    key = _clean(text).casefold()
    if not key:
        return False
    holder = said.get(key)
    if holder is not None:
        return holder != owner
    # ``set_seq2`` once and ``set_seq1`` per candidate: SequenceMatcher indexes its *second* sequence
    # and reuses that index, so constructing one matcher per pair rebuilt the same index for every
    # entry in ``said``. This runs over every candidate sentence in the reading against everything
    # already claimed, and ``said`` grew a lot when all eight đại vận started claiming their
    # readings — enough to make V2's composition cost more than the whole shared build.
    matcher = difflib.SequenceMatcher(None)
    matcher.set_seq2(key)
    for other, other_owner in said.items():
        if other_owner == owner:
            continue
        # Cheap length gate first: two sentences whose lengths differ by more than a quarter cannot
        # reach the ratio, and this runs over every candidate sentence in the reading.
        if abs(len(other) - len(key)) > max(len(other), len(key)) * 0.25:
            continue
        matcher.set_seq1(other)
        # Both are documented upper bounds on ``ratio()``, in increasing order of cost, so this is a
        # pure speedup: anything they reject could not have reached the threshold anyway.
        if matcher.real_quick_ratio() < ratio or matcher.quick_ratio() < ratio:
            continue
        if matcher.ratio() >= ratio:
            return True
    return False


def _unsaid(blocks, said: dict[str, str], owner: str = "") -> list[str]:
    """The same blocks with sentences **another** section already claimed removed.

    Sentence-level rather than block-level, because the approved blocks overlap partially: two cards
    reading the same axis share a lead sentence and then diverge, and dropping the whole block would
    throw away the half that is genuinely new. Splitting uses :func:`user_copy.sentences`, the same
    splitter :mod:`fate_reader.cards` selects with, so a sentence cannot be "used" under one
    definition and re-selected under another.
    """
    from . import user_copy  # noqa: PLC0415 — local, to keep the module's import surface small

    out: list[str] = []
    for block in blocks or ():
        kept = [s for s in user_copy.sentences(block or "") if not _near(s, said, owner)]
        text = " ".join(_clean(s) for s in kept)
        if text:
            out.append(text)
    return out


def _claim(blocks, said: dict[str, str], owner: str) -> None:
    """Record every sentence in ``blocks`` as belonging to ``owner``. First claim wins."""
    from . import user_copy  # noqa: PLC0415

    for block in blocks or ():
        for sentence in user_copy.sentences(block or ""):
            key = _clean(sentence).casefold()
            if key:
                said.setdefault(key, owner)


def _remember(card: dict, said: dict[str, str], owner: str = "") -> None:
    _claim(cards_mod.collapsed_text(card), said, owner or card.get("number", ""))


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


_CONFIGURATION_STARS = (
    ("Tử Vi", "Tử"),
    ("Thiên Phủ", "Phủ"),
    ("Vũ Khúc", "Vũ"),
    ("Thiên Tướng", "Tướng"),
    ("Liêm Trinh", "Liêm"),
)


def _configuration_analysis(chart: dict) -> dict:
    """Return the ten-check, evidence-first 1.4.1 inspection for the five-star formulation.

    The reference checklist is deliberately implemented as a read model, not as a second astrology
    engine. Every row below is assembled from chart data already computed by ``tuvi`` or from the
    canonical foundation/star catalogues. The result can therefore explain *why* the five-star
    structure deserves a deeper reading while still refusing an unsourced school-specific ranking.
    """
    from . import foundation
    from . import star_traits
    from . import tuvi

    def _branch_base(branch_name: str) -> str:
        return str(branch_name or "").strip().strip("+-")

    def _ring_entry(palace: dict, ring_names: set[str]) -> str:
        for item in palace.get("stars") or ():
            if item.get("kind") == "vòng" and str(item.get("name") or "") in ring_names:
                return str(item.get("name") or "")
        return ""

    def _branch_index(palace: dict) -> int | None:
        try:
            return int(palace.get("branch"))
        except (TypeError, ValueError):
            return None

    def _polarity(palace: dict) -> str:
        branch = _branch_index(palace)
        if branch is None:
            return ""
        # The canonical branch order starts at Tý (Dương) and alternates Âm/Dương.
        return "Dương" if branch % 2 == 0 else "Âm"

    def _find_star(name: str) -> dict | None:
        for palace in chart.get("palaces") or ():
            for item in palace.get("stars") or ():
                raw = str(item.get("name") or "").strip()
                if raw == name or raw.startswith(name + " "):
                    return {"star": name, "palace": palace, "item": item}
        return None

    def _triad_text(rows: list[dict], key: str, label: str) -> str:
        return "; ".join(
            f'{row["palace"]} ({row["branch"] or "?"}): {label}={row.get(key) or "-"}'
            for row in rows
        ) or "Chưa đủ dữ liệu tam hợp Mệnh–Tài–Quan."

    relation_labels = {
        foundation.RELATION_MENH_SINH_CUC: "sao sinh hành cung",
        foundation.RELATION_CUC_SINH_MENH: "hành cung sinh sao",
        foundation.RELATION_MENH_KHAC_CUC: "sao khắc hành cung",
        foundation.RELATION_CUC_KHAC_MENH: "hành cung khắc sao",
        foundation.RELATION_TUONG_HOA: "đồng hành",
    }

    ring_thai_tue = set(tuvi.THAI_TUE_NAMES)
    ring_loc_ton = set(tuvi.BAC_SI_NAMES)
    ring_trang_sinh = set(tuvi.TRANG_SINH_NAMES)
    sat_tinh = {
        "Kình Dương", "Đà La", "Hỏa Tinh", "Linh Tinh", "Địa Không", "Địa Kiếp",
        "Kiếp Sát", "Thiên Không", "Hóa Kỵ", "Thiên Hình", "Bạch Hổ", "Đại Hao", "Tiểu Hao",
    }

    by_star = {}
    palaces_by_name = {}
    for palace in chart.get("palaces") or ():
        palace_name = str(palace.get("name") or "")
        if palace_name:
            palaces_by_name[palace_name] = palace
        branch = _branch_index(palace)
        for star in palace.get("stars") or ():
            name = str(star.get("name") or "").strip()
            for canonical, short in _CONFIGURATION_STARS:
                if name == canonical or name.startswith(canonical + " "):
                    by_star.setdefault(canonical, {
                        "star": canonical,
                        "short": short,
                        "palace": palace_name,
                        "branch": str(palace.get("branchName") or ""),
                        "branchIndex": branch,
                        "kind": str(star.get("kind") or ""),
                        "state": str(star.get("bright") or star.get("state") or "").strip(),
                    })
                    break

    ordered = []
    for canonical, short in _CONFIGURATION_STARS:
        ordered.append(by_star.get(canonical) or {
            "star": canonical,
            "short": short,
            "palace": "Chưa ghi nhận trong dữ liệu lá số",
            "branch": "",
            "kind": "",
            "state": "",
        })

    present = [item for item in ordered if item["palace"] != "Chưa ghi nhận trong dữ liệu lá số"]
    location_text = "; ".join(
        f'{item["star"]}: {item["palace"]}' + (f' ({item["branch"]})' if item["branch"] else "")
        for item in ordered
    )

    principal_states = []
    for item in present:
        if item.get("state"):
            principal_states.append(f'{item["star"]}: {item["state"]} tại {item["palace"]} ({item["branch"]})')
    principal_state_text = "; ".join(principal_states) or "Chưa có đủ trạng thái chính tinh để đối chiếu."

    triad_rows = []
    for palace_name in ("Mệnh", "Tài Bạch", "Quan Lộc"):
        palace = palaces_by_name.get(palace_name) or {}
        branch = str(palace.get("branchName") or "")
        triad_rows.append({
            "palace": palace_name,
            "branch": branch,
            "branchIndex": _branch_index(palace),
            "polarity": _polarity(palace),
            "thaiTue": _ring_entry(palace, ring_thai_tue),
            "locTon": _ring_entry(palace, ring_loc_ton),
            "trangSinh": _ring_entry(palace, ring_trang_sinh),
        })
    triad_text = _triad_text(triad_rows, "thaiTue", "Thái Tuế")

    menh_branch = _branch_index(palaces_by_name.get("Mệnh") or {})
    triad_branch_set = set()
    if menh_branch is not None:
        triad_branch_set = {menh_branch, *relations.trine_partners(menh_branch)}
    triad_names = {row["palace"] for row in triad_rows}
    in_triad = [item for item in present if item.get("palace") in triad_names]
    resident_in_triad = [item for item in in_triad if item.get("kind") == "chính"]
    same_trine = len(present) == len(_CONFIGURATION_STARS) and len(resident_in_triad) == len(_CONFIGURATION_STARS)
    triad_branch_label = "–".join(
        row["branch"] for name in ("Mệnh", "Quan Lộc", "Tài Bạch")
        for row in triad_rows if row["palace"] == name and row["branch"]
    )
    formation_text = (
        f'Đủ cả 5 sao chính tinh trong tam hợp Mệnh–Tài–Quan '
        f'({triad_branch_label}): '
        "đây là một cấu trúc liên kết theo trục, không phải năm sao rải rác trên toàn bàn."
        if same_trine else
        f'Mới ghi nhận {len(in_triad)}/{len(_CONFIGURATION_STARS)} sao chính tinh trong tam hợp '
        "Mệnh–Tài–Quan; cần giữ trạng thái này là chưa đủ cấu trúc năm sao."
    )
    formation = {
        "complete": same_trine,
        "residentCount": len(resident_in_triad),
        "triadBranches": [row["branch"] for row in triad_rows if row["branch"]],
        "triadPalaces": [row["palace"] for row in triad_rows],
        "text": formation_text,
    }

    traits_table = star_traits.lookup()
    ngu_hanh_lines = []
    menh_element = str(((chart.get("banMenh") or {}).get("element")) or "")
    for item in present:
        branch = _branch_base(item.get("branch") or "")
        branch_element = _branch_base(board.BRANCH_ELEMENT.get(branch, ""))
        star_element, _nature = star_traits.traits_for(item["star"], traits_table)
        if not branch_element or not star_element:
            continue
        relation = foundation.element_relation(star_element, branch_element)
        ngu_hanh_lines.append(
            f'{item["star"]} ({star_element}) tại {item["palace"]} ({branch_element}): '
            f'{relation_labels.get(relation, "đối chiếu ngũ hành")}'
        )
    if menh_element and present:
        for item in present:
            star_element, _nature = star_traits.traits_for(item["star"], traits_table)
            if not star_element:
                continue
            relation = foundation.element_relation(star_element, menh_element)
            ngu_hanh_lines.append(
                f'{item["star"]} ({star_element}) so với Bản Mệnh {menh_element}: '
                f'{relation_labels.get(relation, "đối chiếu ngũ hành")}'
            )
    menh_cuc = foundation.menh_cuc_relation(chart)
    menh_cuc_text = ""
    if menh_cuc:
        menh_cuc_text = (
            f'{menh_cuc.label_vi} (Cục {menh_cuc.cuc_element} — Bản Mệnh {menh_cuc.menh_element}).'
        )
    ngu_hanh_text = "; ".join(ngu_hanh_lines) or "Chưa đủ dữ kiện hành sao/hành cung để lập bảng đối chiếu ngũ hành."
    if menh_cuc_text:
        ngu_hanh_text = menh_cuc_text + " " + ngu_hanh_text

    profile = foundation.yin_yang_profile(chart)
    triad_polarity_text = "; ".join(
        f'{row["palace"]} tại {row["branch"]}: {row["polarity"] or "chưa xác định"}'
        for row in triad_rows
    )
    if profile:
        yin_yang_text = (
            f'Can năm {profile.year_stem} thuộc {"Dương" if profile.year_stem_polarity.value == "DUONG" else "Âm"}; '
            f'{"nam" if profile.gender.value == "NAM" else "nữ"} mệnh; đại vận đi '
            f'{"thuận" if profile.decade_direction.value == "THUAN" else "nghịch"}. '
            f'Tam hợp Mệnh–Tài–Quan: {triad_polarity_text or "chưa đủ dữ liệu"}.'
        )
    else:
        yin_yang_text = "Chưa đủ dữ liệu can năm và giới tính để đối chiếu Âm/Dương."

    sun = _find_star("Thái Dương")
    moon = _find_star("Thái Âm")
    sun_moon_parts = []
    if sun:
        sun_moon_parts.append(
            f'Thái Dương {sun["item"].get("bright", "")} tại {sun["palace"].get("name", "")} '
            f'({sun["palace"].get("branchName", "")})'.strip()
        )
    if moon:
        sun_moon_parts.append(
            f'Thái Âm {moon["item"].get("bright", "")} tại {moon["palace"].get("name", "")} '
            f'({moon["palace"].get("branchName", "")})'.strip()
        )
    same_sun_moon = bool(sun and moon and sun["palace"] is moon["palace"])
    natal_luc = next((item for item in chart.get("tuHoa") or () if item.get("label") == "Hóa Lộc"), None)
    if same_sun_moon:
        sun_moon_parts.append("hai sao đồng cung")
    if natal_luc and natal_luc.get("star") == "Thái Âm":
        sun_moon_parts.append(
            f'Hóa Lộc (Thái Âm) tại {natal_luc.get("palace", "")} ({natal_luc.get("branchName", "")})'
        )
    sun_moon_text = "; ".join(sun_moon_parts) or "Chưa đủ dữ liệu Thái Âm và Thái Dương để đối chiếu."

    disruption_hits = []
    pressure_rows = []
    for palace_name in ("Mệnh", "Tài Bạch", "Quan Lộc"):
        palace = palaces_by_name.get(palace_name) or {}
        hits = []
        for star in palace.get("stars") or ():
            star_name = str(star.get("name") or "")
            if star_name in sat_tinh or star_name.startswith("Tuần") or star_name.startswith("Triệt"):
                hits.append(star_name)
        pressure_rows.append({"palace": palace_name, "branch": palace.get("branchName", ""), "stars": hits})
    for palace in chart.get("palaces") or ():
        palace_name = str(palace.get("name") or "")
        branch = str(palace.get("branchName") or "")
        for star in palace.get("stars") or ():
            star_name = str(star.get("name") or "")
            if star_name in sat_tinh:
                disruption_hits.append(f"{star_name} tại {palace_name} ({branch})")
            if star_name.startswith("Tuần") or star_name.startswith("Triệt"):
                disruption_hits.append(f"{star_name} tại {palace_name} ({branch})")
    disruption_text = "; ".join(disruption_hits) if disruption_hits else "Không thấy dấu hiệu Tuần/Triệt hoặc sát tinh trong dữ liệu hiện có."

    pressure_text = "; ".join(
        f'{row["palace"]} ({row["branch"]}): {", ".join(row["stars"]) or "không ghi nhận"}'
        for row in pressure_rows
    )
    direct_cuts = [
        f'{row["palace"]} ({row["branch"]}) có {", ".join(row["stars"])}'
        for row in pressure_rows if any(s in ("Tuần", "Triệt") for s in row["stars"])
    ]
    cut_text = (
        "Có Tuần/Triệt án trực tiếp tại " + "; ".join(direct_cuts) + "."
        if direct_cuts else
        "Không có Tuần/Triệt án trực tiếp lên ba cung Mệnh–Tài–Quan trong dữ liệu này."
    )

    support_names = {"Tuần", "Triệt", *sat_tinh}
    support_rows = []
    pairs = {
        frozenset(("Đào Hoa", "Hồng Loan")): "Đào Hoa–Hồng Loan",
        frozenset(("Tả Phụ", "Hữu Bật")): "Tả Phụ–Hữu Bật",
        frozenset(("Văn Xương", "Văn Khúc")): "Văn Xương–Văn Khúc",
        frozenset(("Thiên Khôi", "Thiên Việt")): "Thiên Khôi–Thiên Việt",
    }
    triad_star_set = set()
    for row in triad_rows:
        palace = palaces_by_name.get(row["palace"]) or {}
        chosen = []
        for item in palace.get("stars") or ():
            name = str(item.get("name") or "")
            if item.get("kind") != "phụ" or name in support_names or name.startswith("L."):
                continue
            chosen.append(name)
            triad_star_set.add(name)
        support_rows.append({"palace": row["palace"], "branch": row["branch"], "stars": chosen[:6]})
    pair_names = [label for group, label in pairs.items() if group <= triad_star_set]
    support_text = "; ".join(
        f'{row["palace"]} ({row["branch"]}): {", ".join(row["stars"]) or "không có sao phụ nổi bật được chọn"}'
        for row in support_rows
    )
    if pair_names:
        support_text += ". Bộ sao đôi ghi nhận: " + ", ".join(pair_names) + "."
    hoa_text = "; ".join(
        f'{item.get("label", "")} {item.get("star", "")} tại {item.get("palace", "")} ({item.get("branchName", "")})'
        + (" — trong trục Mệnh–Tài–Quan" if item.get("branch") in triad_branch_set else "")
        for item in chart.get("tuHoa") or ()
    )
    if hoa_text:
        support_text += " Tứ Hóa bản mệnh: " + hoa_text + "."

    conclusion_bits = []
    if same_trine:
        conclusion_bits.append("5/5 chính tinh nằm trên cùng tam hợp Mệnh–Tài–Quan")
    else:
        conclusion_bits.append(f'{len(in_triad)}/5 chính tinh nằm trên tam hợp Mệnh–Tài–Quan')
    if all(item.get("state") and item.get("state") != "Hãm" for item in present):
        conclusion_bits.append("các sao đã có trạng thái được ghi nhận không rơi vào Hãm")
    if not direct_cuts:
        conclusion_bits.append("ba cung trục không bị Tuần/Triệt án trực tiếp")
    else:
        conclusion_bits.append("trục có điểm cần cân nhắc do Tuần/Triệt án trực tiếp")
    conclusion_text = (
        "Kết luận cấu trúc: " + "; ".join(conclusion_bits) + ". "
        "Đây là nền chứng cứ để luận Mệnh–Tài–Quan theo một trục liên kết; các vòng và sao phụ "
        "bổ sung sắc thái, còn lực cắt phải được cân cùng chính tinh thay vì đọc tách rời. "
        "Khối này xác nhận cấu trúc và mức độ đầy đủ của dữ kiện, không tự gắn nhãn xếp hạng học phái."
    )

    def _step(label: str, facts: str, reading: str) -> dict:
        """Keep the evidence and its reading attached so the UI cannot show a bare inventory."""
        return {"label": label, "value": f"{facts} Cách đọc: {reading}"}

    return {
        "number": "1.4.1",
        "title": "Nhận diện cách cục đặc biệt: Tử Phủ Vũ Tướng Liêm",
        "summary": "Đọc theo checklist 10 bước: xác định đủ cấu trúc, rồi lần lượt cân vị trí, ngũ hành, Âm/Dương, Nhật Nguyệt, ba vòng, lực cắt và sao hỗ trợ.",
        "steps": [
            _step("Bước 1 — Xác định đúng vị trí của 5 sao",
                   formation_text + " " + (location_text or "Chưa có dữ liệu vị trí để đối chiếu.")
                   + " Độ sáng: " + principal_state_text,
                   "đọc năm sao như một chuỗi Mệnh–Quan–Tài liên kết, không tách thành năm sao rải rác."),
            _step("Bước 2 — Xét ngũ hành giữa sao, cung, Cục và Bản Mệnh", ngu_hanh_text,
                   "giữ cả chiều sinh và khắc trong cùng một đoạn; quan hệ ngũ hành là cơ chế cần cân, không tự biến thành nhãn tốt/xấu."),
            _step("Bước 3 — Xét Âm Dương của sao, cung và tuổi", yin_yang_text,
                   "nếu trục cốt lõi nằm trên các chi Dương trong khi chủ thể là Âm nữ, vai trò xã hội có thể biểu hiện chủ động hơn cảm giác bên trong; đây là tương phản cần kiểm chứng, không phải phán tính cách một chiều."),
            _step("Bước 4 — Kiểm tra Thái Âm và Thái Dương", sun_moon_text,
                   "Nhật Nguyệt là lớp môi trường và nguồn lực bên ngoài cần được cân cùng trục chính, không được bỏ qua khi đánh giá độ đầy đủ của cấu trúc."),
            _step("Bước 5 — Xem tam hợp Mệnh–Tài–Quan trong vòng Thái Tuế", triad_text,
                   "vòng này cho biết trục quyền lực vận hành thiên về trực diện hay qua trí, quan hệ và cách xử lý tình thế; phải đọc như một sắc thái của trục, không thay cho chính tinh."),
            _step("Bước 6 — Xem tam hợp của vòng Lộc Tồn", _triad_text(triad_rows, "locTon", "Lộc Tồn/Bác Sĩ"),
                   "xác định cách nguồn lực được vận động qua ba cung, thay vì mặc định rằng có một dòng tài lộc thụ động chỉ vì tên vòng có chữ Lộc."),
            _step("Bước 7 — Xem tam hợp của vòng Trường Sinh", _triad_text(triad_rows, "trangSinh", "Trường Sinh"),
                   "đọc nhịp phát triển, suy giảm và chuyển pha của trục; vòng này bổ sung nhịp vận hành, không tự quyết định kết quả đời sống."),
            _step("Bước 8 — Kiểm tra Sát tinh, Kỵ, Hình, Không và ám tinh",
                   pressure_text + (". Toàn bàn: " + disruption_text if disruption_text else ""),
                   "đặt áp lực đúng vào cung mà nó chạm: Mệnh là cách ra quyết định, Quan là biến động cấu trúc và con người, Tài là yêu cầu kiểm soát rủi ro; không chuyển thành dự báo sự kiện."),
            _step("Bước 9 — Kiểm tra Tuần và Triệt", cut_text,
                   "nếu ba cung lõi không bị án trực tiếp thì chính tinh được đọc nguyên vị trí, nhưng ảnh hưởng của các cung bị cắt ở tam hợp/xung chiếu vẫn phải giữ đúng mức giảm đã quy ước."),
            _step("Bước 10 — Xét cát tinh, trung tinh và các bộ sao đôi",
                   support_text or "Chưa đủ dữ liệu sao hỗ trợ để đối chiếu.",
                   "dùng sao đôi và tứ hóa để tinh chỉnh cách biểu hiện của trục, không để chúng lấn át thứ tự chính tinh → tứ hóa → lực cắt → sao phụ."),
            {"label": "Kết luận", "value": conclusion_text},
        ],
        "placements": ordered,
        "triad": triad_rows,
        "formation": formation,
        "pressure": pressure_rows,
        "support": support_rows,
        "sunMoon": {"samePalace": same_sun_moon, "text": sun_moon_text},
        "qualified": False,
    }


def _khoi_0(chart: dict, reading: ur.UserReading) -> dict:
    """0.1 birth data, 0.2 structure, 0.3 the twelve palaces.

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
        "id": KHOI_0_ID,
        "number": KHOI_0_NUMBER,
        "title": KHOI_0_TITLE,
        "birth": {
            "number": "0.1",
            "title": "Dữ liệu sinh và độ tin cậy",
            "genderLabel": identity.get("genderLabel", ""),
            # Both calendars, as two rows. The reader knows their birthday by the Gregorian date and
            # the chart is cast from the lunar one, so showing only one of them either hides what
            # they can check or hides what the reading is actually built on. ``birthLine`` stays for
            # any consumer that renders a single line.
            "birthLine": identity.get("birthLine", ""),
            "solarLine": identity.get("solarLine", ""),
            "lunarLine": identity.get("lunarLine", ""),
            "solarDate": identity.get("solarDate", ""),
            "lunarDate": identity.get("lunarDate", ""),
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
            "title": "Lá số 12 cung",
            "palaces": palaces,
            "openLabel": "Xem lá số 12 cung",
            # §0.3 — the same twelve palaces arranged as a lá số, because the form carries meaning a
            # list cannot: the cell opposite Mệnh is its xung chiếu and the two at 120° are its tam
            # hợp. Composed by :mod:`fate_reader.board`, which positions and labels what the engine
            # published and computes no astrology of its own.
            "board": board.build(chart, reading),
        },
    }


# --- Phần 1 ------------------------------------------------------------------------------------------


def _axis_readings(chart: dict) -> dict[str, ps.AxisInterpretation]:
    return {axis_id: ps.synthesize_axis(chart, axis_id) for axis_id in ps.AXIS_IDS}


def _portrait_sources(reading: ur.UserReading, axes: dict) -> tuple[list[str], list[str]]:
    """1.1 — Mệnh, Thân and Phúc Đức synthesised into one portrait of the person.

    ``core_profile`` carries a block per palace it profiles, and a palace with nothing on it
    contributes its **domain frame** — "Cung Phu Thê — bạn đời, quan hệ đôi lứa và đời sống chung.
    Phần này cho thấy kiểu quan hệ gần mà đương số hướng tới…". In a portrait that reads as a
    definition of a palace rather than a statement about the person, which is §24's rejected shape
    in the one section a reader opens first. Blocks that are wholly frame are dropped; blocks that
    merely *end* on a caveat are kept whole (see :func:`_is_all_methodology`).

    **The self axis's own thesis is deliberately not the lead any more.** It used to be, and that one
    line was the single most visible duplication in the reading: §3 gives the axis thesis its home at
    2.1.1, so leading 1.1 with it made the first card the reader sees and the first card of Part 2
    open on the same sentence. The portrait blocks are what 1.1 owns; the axis thesis is kept only as
    a **fallback**, for a chart whose core profile is entirely domain frame and would otherwise leave
    the opening card blank.
    """
    blocks = (reading.core_profile or {}).get("blocks") or []
    core_lines: list[str] = []
    for block in blocks:
        core_lines.extend(block.get("overview") or [])
    self_axis = axes[ps.AXIS_SELF]
    owned = _dedupe(_readable_blocks(core_lines))
    if not owned:
        owned = _dedupe([self_axis.core_theme])
    return owned, _dedupe(self_axis.summary_lines)


def _mechanism_sources(chart: dict, axes: dict) -> list[str]:
    """1.2 — how the person decides, works and recovers, from the dimensions that fired.

    **Practical expression leads, the topic core themes only back it up.** Both topics here feed the
    self axis, so a core theme phrased "Về con người bạn, lá số của bạn nói nhiều nhất về …" and
    2.1's "Về con người và nội tâm bạn, lá số của bạn nói nhiều nhất về …" are the same statement in
    two wordings — different strings, so sentence dedup never caught them, and the reader saw the
    identical claim twice a screen apart. That was the single worst remaining near-duplicate in the
    reading. §3 gives 1.2 the *decision mechanism*, which is precisely what
    ``practical_expression`` says and what a core theme does not.
    """
    personality = ps.synthesize_topic(chart, pi.TOPIC_PERSONALITY)
    inner = ps.synthesize_topic(chart, pi.TOPIC_INNER_LIFE)
    return _dedupe([*personality.practical_expression, *inner.practical_expression,
                    personality.core_theme, inner.core_theme])


def _environment_sources(chart: dict, reading: ur.UserReading) -> list[str]:
    """1.3 — Âm Dương + Mệnh/Cục + Thiên Di, integrated rather than listed."""
    scoped = [f for f in pi.evaluate(chart)
              if f.scope in (pi.SCOPE_YIN_YANG, pi.SCOPE_MENH_CUC) or f.palace == "Thiên Di"]
    lines = [f.rule.luan_giai_vi for f in sorted(scoped, key=lambda f: (f.palace == "", f.rule_id))]
    rows = [row.get("value", "") for row in (reading.foundation_compact or {}).get("rows") or []
            if row.get("label") in ("Âm / Dương", "Mệnh – Cục")]
    return _dedupe(lines + rows)


def _rhythm_sources(reading: ur.UserReading, view_year: int,
                    rhythm_entries: list[dict] | None = None) -> list[str]:
    """1.5 — the rhythm across phases. Structural, and deliberately free of event language.

    §24: the count, the current period and the metadata are the *frame* of this section, not its
    reading. The longitudinal synthesis — what changes across the phases around now — is what makes
    1.5 a section rather than a caption, so it is composed here and sits on the card's own face.
    """
    timeline = reading.decade_timeline or {}
    entries = timeline.get("entries") or []
    current = next((e for e in entries if e.get("isCurrent")), None)
    arc = di.rhythm_arc(rhythm_entries or [])
    lines: list[str] = []
    if entries:
        first, last = entries[0], entries[-1]
        total = int(timeline.get("decadeCount") or len(entries))
        template = TPL_DECADE_SPAN_LIMITED if total > len(entries) else TPL_DECADE_SPAN
        lines.append(template.format(
            count=len(entries), total=total,
            first_age=first.get("ageLabel", ""), first_years=first.get("yearLabel", ""),
            last_age=last.get("ageLabel", ""), last_years=last.get("yearLabel", "")))
    if current:
        lines.append(TPL_CURRENT_DECADE.format(
            age=current.get("ageLabel", ""), years=current.get("yearLabel", ""),
            focus=current.get("focus", "")))
    # The arc's head sentence sits here, ahead of the timeline chrome, because a collapsed face keeps
    # whole sentences from the front and drops them from the back (:func:`cards.collapse`). Behind the
    # chrome it existed only in the opened body, which would have left the *glance* at 1.5 saying how
    # many periods there are and nothing about what moves between them — §24's complaint exactly.
    lines.extend(arc[:1])
    if current:
        # Filtered, for the same reason the period cards no longer lead on it: the timeline's
        # ``overview`` is V1 chrome describing what the section is, not what this life's rhythm is.
        lines.extend(_readable_blocks(current.get("overview") or []))
    lines.extend(arc[1:])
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
        # ``domain`` is what that palace is about in life terms — :data:`product_synthesis.
        # PALACE_FRAME`'s existing purpose copy, so §24's longitudinal synthesis can say *what* moves
        # between phases without a second answer to "what is Điền Trạch about".
        out.append({"label": f"{entry.get('ageLabel', '')} tuổi".strip(), "theme": theme,
                    "palace": ref.label, "domain": ps.PALACE_FRAME.get(ref.label, ""),
                    "index": ref.index, "isCurrent": bool(entry.get("isCurrent"))})
    return out


def _part_1(chart: dict, reading: ur.UserReading, axes: dict, view_year: int,
            said: dict[str, str] | None = None) -> tuple[list[dict], dict[str, dict]]:
    """The six overview cards, plus their level-2 nodes.

    ``said`` arrives already holding every sentence Parts 2 and 3 claimed, because those sections own
    the axis theses and the period readings (:data:`CONTENT_OWNERSHIP`). Part 1 is composed last for
    exactly that reason and is composed from what it alone owns, so "the same interpretation appears
    several times" cannot survive being built this way round.
    """
    cards: list[dict] = []
    nodes: dict[str, dict] = {}
    eyebrow = "Tổng quan"
    portrait_lines, portrait_short = _portrait_sources(reading, axes)
    mechanism = _mechanism_sources(chart, axes)
    environment = _environment_sources(chart, reading)
    patterns = (reading.pattern_overview or {}).get("items") or []
    pattern_reading = list((reading.pattern_overview or {}).get("reading") or [])
    pattern_others = list((reading.pattern_overview or {}).get("others") or [])
    pattern_lines = [entry.get("line", "") for entry
                     in ((reading.pattern_overview or {}).get("entries") or [])
                     if entry.get("line")]
    pattern_evidence = list((reading.pattern_overview or {}).get("architecture") or [])
    patterns_note = (reading.pattern_overview or {}).get("note", "")
    # Built once: §24's arc sits on 1.5's own face and §31's pairwise comparison deepens it, and two
    # derivations of the same twelve decades would eventually disagree about what a phase is about.
    rhythm_entries = _rhythm_entries(chart, reading)
    rhythm = _rhythm_sources(reading, view_year, rhythm_entries)
    balance = _balance(axes)
    self_axis = axes[ps.AXIS_SELF]
    said = said if said is not None else {}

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
    rhythm_deep = di.rhythm_lines(rhythm_entries)

    plan = {
        "portrait": {
            "headline": portrait_lines,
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
            "headline": (pattern_reading or patterns)[:1],
            "reading": (pattern_reading or patterns)[:3],
            # The collapsed face keeps the conclusion — it is a glance, and §26 gives it a word
            # budget, so the two or three sentences it can afford are spent on what the frame *is*
            # rather than on which star sits where. The opened body then runs the whole section in
            # order: the reading, then the local configurations with their explanations, and the
            # placement facts last under their own heading. A structure nobody can read is not
            # deepened by listing three more of them — what 1.4 was missing first was one sentence
            # saying what "tạo thế giáp tại cung Thiên Di" describes, and what it was still missing
            # after that was one sentence saying what the whole board adds up to. Both come from
            # ``patternOverview``; nothing is composed here.
            "deep": {"luan_giai": pattern_reading or pattern_lines or list(patterns),
                     "chieu_sau": [line for line in pattern_lines
                                   if line not in pattern_reading] or pattern_others,
                     "chieu_sau_title": OTHER_STRUCTURES_TITLE,
                     "noi_gon": [patterns_note] if patterns_note else []},
            # The placement facts, under their own heading at the foot of the node. Carried as an
            # explicit block rather than appended to ``luan_giai`` so the inventory cannot creep back
            # into the reading it is evidence for — and so a reader who wants "which stars, where"
            # still has every one of the sentences 1.4 used to open with.
            "extra": {"evidenceTitle": ur.ARCHITECTURE_EVIDENCE_TITLE,
                      "architecture": pattern_evidence},
            "configuration": _configuration_analysis(chart),
        },
        "rhythm": {
            "headline": rhythm[:1],
            "reading": rhythm,
            # §31 — a longitudinal reading compares periods by theme. The palace names were already
            # here; what was missing is the comparison between them.
            "deep": {"luan_giai": rhythm, "chieu_sau": list(rhythm_deep)},
        },
        # §3 gives 1.6 the *internal tensions*, and only those, at level 1. The aggregated strengths
        # and watch-outs stay in its deep body as an explicit roll-up: every one of them is already a
        # strength or watch-out row on the axis card that owns it, so rendering them on the collapsed
        # face put five axes' worth of bullets in front of the reader twice.
        "balance": {
            "headline": balance["tensions"][:1],
            "reading": balance["tensions"],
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
        headline = _unsaid(spec.get("headline", []), said, number)
        short = _unsaid(spec.get("reading", []), said, number)
        if not headline and not short:
            # §19 — the card is not deleted and its content is not repeated. It says where the
            # content lives, in the one declared cross-reference sentence.
            owner = OWNER_BY_KEY.get(key)
            if owner:
                headline = [TPL_SEE_SECTION.format(number=owner[0], title=owner[1])]
        cards.append(_card(
            card_id, number, title, eyebrow,
            headline_sources=headline,
            reading_sources=short,
            strengths=_unsaid(spec.get("strengths", []), said, number),
            watchouts=_unsaid(spec.get("watchouts", []), said, number),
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
            **(spec.get("extra") or {}),
            **({"configuration": spec["configuration"]}
               if spec.get("configuration") else {}),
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
                 axis_tensions: tuple[str, ...] = (), arch=None) -> dict:
    """§12 — one palace, read as a mechanism a reader can follow section by section.

    The body is composed by :mod:`fate_reader.palace_mechanism`, which re-partitions the *same*
    approved material this function used to hand over as two paragraphs: the resident chính tinh is
    named with its brightness under **Cơ chế nền**, what reinforces it and what pulls against it get
    their own headings, and Tứ Hóa / độ sáng / Tuần-Triệt / Tràng Sinh are gathered under *how the
    mechanism expresses* rather than being listed as further tendencies. Nothing new is said; what
    changes is that each sentence now arrives labelled with the job it is doing.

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
    # §5 of the palace brief — the architecture is read *after* the palace itself, and only the
    # part that names this cung. Passed in rather than rebuilt: it is one pure read over placement
    # facts for the whole part.
    arch_context = arch_syn.context_line(arch, (palace,)) if arch is not None else ""
    mechanism = pm.build(chart, palace, reading=reading, deep=deep, axis_role=axis_role,
                         architecture_context=arch_context, axis_tensions=relevant)
    return {
        "nodeId": f"{NODE_PALACE}:{palace}",
        "kind": NODE_PALACE,
        "title": f"Cung {palace}",
        "axisId": axis_id,
        "about": reading.about,
        "role": axis_role,
        "body": cards_mod.sections(
            mechanism.blocks,
            luan_giai=lines,
            chieu_sau=deep.narrative,
            mat_thuan=reading.strengths,
            diem_can_luu_y=reading.challenges,
            noi_gon=reading.summary_lines,
        ),
        "mechanism": {"baseStructure": mechanism.base_structure,
                      "voChinhDieu": mechanism.is_vcd,
                      "namedSupport": list(mechanism.named_support),
                      "namedPressure": list(mechanism.named_pressure),
                      "namedModifier": list(mechanism.named_modifier),
                      "namedContext": list(mechanism.named_context),
                      "auxWithheld": list(mechanism.aux_withheld),
                      "auxNotInDomain": list(mechanism.aux_not_in_domain)},
        "tensionsTitle": "Mâu thuẫn / điều kiện biểu hiện" if relevant else "",
        "tensions": list(relevant),
        "conditions": [c for c in reading.conditions if not ps.is_methodology(c)],
        "empty": reading.is_empty,
        **_deep_block(deep),
    }


def _part_2(chart: dict, reading: ur.UserReading, axes: dict, bazi_cards: dict,
            said: dict[str, str] | None = None) -> tuple[list[dict], dict[str, dict], list[dict]]:
    """The five life-axis cards, every node beneath them, and the §9A Bát Tự directory.

    Composed **first**, because §3 gives the axis thesis its primary home here. Each card's collapsed
    face is recorded in ``said`` as it is built, so Part 1 — composed last — cannot repeat it.
    """
    cards: list[dict] = []
    nodes: dict[str, dict] = {}
    explore: list[dict] = []
    said = said if said is not None else {}

    # Built once for the whole part: it is a pure read over placement facts, and building it per
    # axis would be five identical passes over the same board.
    try:
        arch = architecture.build(chart)
    except architecture.BUILD_ERRORS:
        arch = None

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
                                       axis_tensions=axis.tensions, arch=arch)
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
        _remember(cards[-1], said)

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
            "architectureContextTitle": ARCHITECTURE_CONTEXT_TITLE,
            # Context, never content: **where these palaces sit in the frame 1.4 described**, and
            # nothing else of 1.4. It used to be a second inventory — "Theo kiến trúc chung của lá
            # số: Quan Lộc có Thiên Tướng – Tử Vi." — which repeated the stars 1.4 had just listed
            # and answered no question the axis had. One clause, no themes, no meaning: the themes
            # are 1.4's and the meaning is the axis's own reading, immediately above it.
            "architectureContext": (arch_syn.context_line(
                arch, frame.detail_palaces or frame.palaces) if arch is not None else ""),
            "tensionsTitle": "Mâu thuẫn / điều kiện biểu hiện",            # §22's tensions and §5's conditions of expression — both are readings. What used to be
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
        if bazi_block["available"]:
            explore.append({
                "axisId": axis_id,
                "number": meta["number"],
                "title": axis.title_vi,
                "nodeId": bazi_block["nodeId"],
                "badge": bazi_block["badge"],
                "label": f"Bát Tự · {axis.title_vi}",
            })
    return cards, nodes, explore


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
#: The period's own argument, given its own block above the supporting evidence.
#:
#: It is a *block*, not two more lines of ``luanGiai``, for two reasons that point the same way. A
#: reader meets the period's main point before the natal evidence for it, which is the order §19
#: asks for; and ``luanGiai`` stays a set of lines each of which is approved rule prose, so the
#: "no two đại vận are given the same reading" check keeps comparing what it was written to compare.
PROJECTION_TITLE = "Giai đoạn này làm gì với nguyên cục"
TRAJECTORY_TITLE = "Mạch đi giữa các đại vận"
YEAR_LAYER_TITLE = "Năm nay nằm ở đâu trong giai đoạn"


def _axis_owning(palace: str) -> tuple[str, str] | None:
    """``(section number, title)`` of the life axis that owns a palace, or ``None``.

    Read straight off :data:`fate_reader.product_synthesis.AXIS_FRAME`, so the pointer a decade card
    prints can never name an axis that does not in fact read that palace.
    """
    name = _clean(palace)
    if not name:
        return None
    for axis_id in ps.AXIS_IDS:
        frame = ps.AXIS_FRAME[axis_id]
        if name in (frame.detail_palaces or frame.palaces):
            return AXIS_META[axis_id]["number"], frame.title_vi
    return None


def _transition(chart: dict, entries: list[dict], index: int, steps=()) -> list[str]:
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

    ``steps`` leads, and is the part that was missing. Three themes side by side is an improvement
    on three palace names and is still not an answer to *how* this period differs from its
    neighbours — the reader was left to diff two paragraphs of approved prose. The step lines state
    the movement outright (:func:`fate_reader.deep_interpretation.period_step`); the three themes
    stay underneath as the evidence for it.
    """
    by_index = {int(e.get("index") or 0): e for e in entries}
    out: list[str] = list(steps)
    for offset, template in ((-1, TPL_PERIOD_PREV), (0, TPL_PERIOD_NOW), (1, TPL_PERIOD_NEXT)):
        entry = by_index.get(index + offset)
        if not entry:
            continue
        label = f"{entry.get('ageLabel', '')} tuổi · {entry.get('yearLabel', '')}".strip(" ·")
        theme = _period_theme(chart, entry)
        if not theme:
            continue
        out.append(template.format(label=label, theme=theme))
    return _dedupe(out)


def _period_theme(chart: dict, entry: dict) -> str:
    """One decade's theme, from the natal meaning of the palace that decade runs on.

    Memoised per palace for the life of one build. Three callers want the same twelve answers —
    §31's rhythm comparison, the timeline, and the current decade's transition block — and the
    synthesis is the most expensive thing this module does, so computing it three times over
    pushed the whole V2 composition past the budget check 46 enforces. The cache is keyed by
    palace because that is the only input to the synthesis; the age label is metadata.
    """
    palace = _clean(str(entry.get("palace") or ""))
    if not palace:
        return ""
    cached = _period_themes().get(palace)
    if cached is not None:
        return cached
    try:
        reading = ps.synthesize_period(chart, ps.PERIOD_DECADE,
                                       str(entry.get("ageLabel") or ""), (palace,))
    except (KeyError, ValueError):
        return ""
    theme = _clean(reading.summary or "")
    _period_themes()[palace] = theme
    return theme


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
    firings = [f for f in pi.firings_for_palace(chart, palace) if not sr.is_attached(f)]
    return ps.ordered_dimensions(firings) if firings else ()


def _part_3(chart: dict, reading: ur.UserReading, view_year: int, axes: dict | None = None,
            said: dict[str, str] | None = None) -> tuple[dict, list[dict], dict, dict[str, dict]]:
    """3.0 the timeline, 3.1 đại vận (3.1.1…3.1.n), 3.2 the year, 3.3 the honest empty slot.

    Every period comes from :func:`fate_reader.periods.tuvi_decades` — the engine's own
    :class:`PeriodRef` list — so no age range is written here. The brief is explicit that the
    example range it quotes must not be hard-coded, and the way to guarantee that is to have no age
    arithmetic in this module at all. **The section numbers come from that same list**: a decade's
    number is its *ordinal position* in it, never the chart's own ``index`` and never an age, which
    is what makes 3.1.1…3.1.n contiguous and free of the collision the flat 3.1…3.n scheme had with
    lưu niên and lưu nguyệt (see :data:`PART_3_SECTIONS`).

    ``n`` is the number of periods the reading **presents**, which
    :data:`fate_reader.periods.READING_DECADE_LIMIT` bounds — not the number the chart has. The
    entries arrive already trimmed, so nothing here slices and nothing here knows the limit.

    **Only the current period's collapsed card is returned for the overview** (§12). Every other
    period's card is a :data:`NODE_PERIOD_CARD` node, fetched when a reader taps its tick on the
    timeline, and its *reading* is a second tap after that. The periods still all exist, are all on
    the timeline and are all reachable; what changed is that the rest are no longer rendered at a
    reader who asked about now.

    **Every one of them is genuinely read**, current or not: the source is looked up per period from
    :attr:`fate_reader.user_reading.UserReading.decade_details`. Lazy is about *when* a reading is
    delivered, and it used to be silently doing double duty as *whether* one existed — a decade the
    reader tapped opened onto a frame and a cross-reference. Only ``chieu_sau`` stays current-only
    (§30): a developmental task belongs to the period someone is living in.
    """
    nodes: dict[str, dict] = {}
    said = said if said is not None else {}
    timeline_src = reading.decade_timeline or {}
    entries = timeline_src.get("entries") or []
    decades = periods.tuvi_decades(chart)
    refs = {ref.index: ref for ref in decades}
    # §3.1's ordinals, straight off the PeriodRef order. A chart whose ``daiVan`` entries are
    # numbered from zero — or not numbered contiguously at all — still gets 3.1.1…3.1.n, because the
    # number is a position in this list rather than anything the chart supplied.
    ordinals = {ref.index: position for position, ref in enumerate(decades, start=1)}
    # §20's rule, applied to depth: a period may make an existing structural pull louder, and may
    # not introduce one. The natal dimension list is therefore the gate every period and the year
    # are read through.
    natal_dims = ps.ordered_dimensions([f for f in pi.evaluate(chart) if not sr.is_attached(f)])

    timeline_entries = []
    period_cards: list[dict] = []
    for position, entry in enumerate(entries, start=1):
        index = int(entry.get("index") or 0)
        ref = refs.get(index)
        node_id = f"{NODE_PERIOD}:{index}"
        item = {
            "index": index,
            # §3.1 — this tick's section number. Carried so the card, the navigation and the
            # accessibility label all read it from one place instead of each formatting its own.
            # ``ordinals`` is keyed by the PeriodRef index; ``position`` is the fallback for a
            # timeline entry the engine emitted without a matching ref, which keeps the numbering
            # contiguous rather than leaving a hole.
            "number": period_number(ordinals.get(index, position)),
            "nodeId": node_id,
            # §13 — the tick's own first tap. The collapsed card for this period, and nothing more.
            "cardNodeId": f"{NODE_PERIOD_CARD}:{index}",
            "ageLabel": entry.get("ageLabel", ""),
            "yearLabel": entry.get("yearLabel", ""),
            "isCurrent": bool(entry.get("isCurrent")),
            "currentMark": entry.get("currentMark", ""),
            "focus": entry.get("focus", ""),
            "startYear": ref.start_year_inclusive if ref is not None else None,
            "endYear": ref.end_year_inclusive if ref is not None else None,
            # The palace this decade runs on, straight off the engine's own PeriodRef. Carried so
            # the transition block can synthesise a real theme per decade rather than repeating the
            # timeline blurb three times.
            "palace": ref.label if ref is not None else "",
        }
        # The decade's own theme, synthesised from the palace it runs on. **Not** the timeline's
        # ``overview`` line: that is V1's section blurb — "Bối cảnh của mười năm này trên lá số." —
        # which is the identical sentence for every decade on every chart. Used as a headline it put
        # one generic string on twelve cards, which is §19's duplication and §24's "section
        # description as interpretation" in the same sentence.
        item["theme"] = _period_theme(chart, item) or _clean((entry.get("overview") or [""])[0])
        timeline_entries.append(item)

    current = reading.current_decade or {}
    # §13/§19, revised — every presented đại vận now carries its own approved reading, so the source
    # is looked up per period instead of being "the current one, or nothing". The fallback chain is
    # deliberate and ordered: this decade's own reading, then the current-decade block for the period
    # that is current (identical object today, kept so a model built by an older caller still works),
    # then the honest frame below for a decade the engine could not read at all.
    details = reading.decade_details or {}
    current_index = int(timeline_src.get("currentIndex") or 0)

    # §24 applied to 3.0 — the presented đại vận as one movement rather than eight self-contained
    # periods. Dimensions stay server-side: they are engine vocabulary, and the sentences composed
    # from them are the only form of it a reader ever meets.
    #
    # ``read`` is **the period's own ranked themes**, taken from the trace of the reading it actually
    # published, and not the dimension list of the palace it runs on. Those are two different sets:
    # ``plan_period`` ranks over the whole activation triad, so a decade on Điền Trạch published
    # "nhấn vào chiều tri thức và phân tích và độ ma sát" while its palace declared quan hệ với môi
    # trường and độ ổn định. Reading them from different places put two statements about the same
    # decade's emphasis side by side, naming different things — a contradiction on the page, and one
    # only visible once the projection existed to disagree with the thesis.
    #
    # ``scope`` is the union over every palace the period activates, which is the honest denominator
    # for "what recedes": a natal dimension the decade touches through its tam phương has not gone
    # quiet just because it is not the headline.
    step_entries = []
    for item in timeline_entries:
        detail = details.get(item["index"]) or (current if item["isCurrent"] else {})
        trace = (detail or {}).get("trace") or {}
        read = tuple(d for d in (trace.get("primaryTheme"), trace.get("secondaryTheme")) if d)
        palaces = [p for p in (trace.get("productPalaces") or []) if p] or [item["palace"]]
        scope: list[str] = []
        for palace in palaces:
            for dim in _period_dimensions(chart, palace):
                if dim not in scope:
                    scope.append(dim)
        own = _period_dimensions(chart, item["palace"])
        step_entries.append({
            "label": f"{item['ageLabel']} tuổi".strip(),
            "domain": ps.PALACE_FRAME.get(item["palace"], ""),
            "dims": read or own,
            "scope": tuple(scope) or own,
            # What :func:`deep_interpretation.for_period` is given. The period's **whole** activation
            # scope, not the two dimensions it leads with: a tension needs two sides and the pair has
            # to be one the tension vocabulary knows, so a two-dimension input finds one only by
            # luck. It is the same denominator the projection's "what recedes" uses, which is what
            # keeps the two blocks talking about one period rather than about two different ones.
            "deepDims": tuple(scope) or own,
            "isCurrent": item["isCurrent"],
        })
    for position, item in enumerate(timeline_entries):
        item["move"] = di.period_move(step_entries, position)
    trajectory = list(di.period_trajectory(step_entries))

    # The current đại vận claims its reading before any other period is composed. Periods are
    # composed in timeline order, so without this Đ1 would take a shared sentence off 3.1.4 — the one
    # decade the reader actually arrived on, and the only one whose card is on the overview. Claiming
    # first is how a section outranks another without the loop having to be reordered.
    current_number = next((e["number"] for e in timeline_entries if e["isCurrent"]), "")
    if current_number:
        _claim(_readable_blocks([current.get("takeaway", "")]
                                + list(current.get("luanGiai") or [])), said, current_number)
    current_step: dict = {}
    for position, entry in enumerate(timeline_entries):
        is_current = entry["isCurrent"]
        step = step_entries[position]
        if is_current:
            current_step = step
        # The period's own argument (§30, extended): what it brings forward out of the natal chart,
        # what it leaves in the background, and the domain that now carries it. Computed for every
        # period, because "what does this decade do to my chart" is the question a reader taps a
        # tick to ask, and until this existed no decade answered it.
        projection_core = list(di.period_projection(
            step["dims"], natal_dims, scope_dims=step["scope"],
            span="mười năm này", domain=step["domain"]))
        # The tick's own step line leads the block, so a period opened from the timeline says where
        # it sits in the sequence before it says what it does. 3.0 states the movement across the
        # whole span; this is the same movement at one stop, and it is the only place the reader
        # meets it when they arrive by tapping a tick rather than by reading 3.0.
        projection = ([entry["move"]] if entry.get("move") else []) + projection_core
        source = details.get(entry["index"]) or (current if is_current else {})
        owner_key = entry["number"]
        if source:
            # The collapsed reading comes from ``luanGiai``, not ``overview``. For a topic card V1's
            # ``overview`` *is* the reading; for a period it is the section's own purpose line plus a
            # pointer at the evidence — "Mười năm bạn đang ở trong, và những cung mà cấu trúc giai
            # đoạn này chạm tới." That is a description of the section, which §24 rejects and which
            # the review saw sitting where this decade's conclusion belongs. V1 renders it as chrome;
            # only V2 promoting it to the card face made it read as the interpretation.
            body_lines = _readable_blocks(list(source.get("luanGiai") or [])) \
                or _readable_blocks(source.get("overview") or [])
            headline = _unsaid([source.get("takeaway", "")], said, owner_key) \
                or [source.get("takeaway", "")]
            reading_lines = _unsaid(body_lines[:2], said, owner_key) or body_lines[:1]
        else:
            # §19 — frame, then point. The theme itself belongs to the life axis that owns this
            # palace, so repeating it here would give one statement two primary homes; naming the
            # decade and the palace it runs on, and saying where the reading lives, does not.
            label = f"{entry['ageLabel']} tuổi · {entry['yearLabel']}".strip(" ·")
            owner = _axis_owning(entry["palace"])
            headline = [TPL_PERIOD_THEME.format(label=label, palace=entry["palace"])]
            reading_lines = list(headline)
            if owner:
                reading_lines.append(TPL_PERIOD_OWNER.format(number=owner[0], title=owner[1]))
        card = _card(
            f"period-{entry['index']}", entry["number"],
            f"{entry['ageLabel']} tuổi · {entry['yearLabel']}", "Đại vận",
            headline_sources=headline,
            # The arrival card is the only Part 3 surface a reader sees without tapping, and the
            # period's own argument belongs on it rather than one tap behind the natal evidence for
            # it. Only the current period's card is on the arrival payload, so only that one leads
            # with the projection; every other card is already a tap from its tick and keeps the
            # ordering it had.
            reading_sources=(projection_core[:1] + reading_lines)
            if (is_current and projection_core) else reading_lines,
            strengths=(source.get("matThuan") or []) if source else [],
            watchouts=(source.get("diemCanLuuY") or []) if source else [],
            detail_node=entry["nodeId"],
            badge=entry["currentMark"] or ("Hiện tại" if is_current else ""),
            purpose=entry["focus"],
        )
        period_cards.append(card)
        if is_current:
            # The one period that is about now claims its sentences, so 1.5 cannot open on them too.
            _remember(card, said)
        else:
            # §12/§22 — off the arrival payload entirely, reachable in one tap from its tick.
            nodes[entry["cardNodeId"]] = {
                "nodeId": entry["cardNodeId"],
                "kind": NODE_PERIOD_CARD,
                "index": entry["index"],
                "card": card,
            }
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
        # §3 — one primary home, applied to the period bodies as well as to the card faces. The card
        # was already filtered this way; the node body was not, because until every đại vận was read
        # the only body that could collide was the current one's. Now eight of them explain
        # themselves from natal palace meanings, and two decades on the same tam phương, or a decade
        # and the axis owning its cung, reach for the identical paragraph. Each period keeps what is
        # its own and claims it, so the next period cannot say it again.
        kept = _unsaid(deep_lines, said, owner_key) if deep_lines else []
        if kept:
            deep_lines = kept
            _claim(deep_lines, said, owner_key)
        else:
            deep_lines = []
        if not deep_lines:
            # Only reachable now when the engine could read nothing for this decade at all. It then
            # says what it runs on and where that is read — the same framing as its card. The
            # alternative is printing the owning axis's conclusion a second time under a decade
            # heading, which is exactly the duplication this reset removes.
            deep_lines = list(_dedupe(reading_lines))
        else:
            # §19's "1–2 main arguments, the rest as supporting evidence", enforced where the
            # selection happens. The projection above is the argument; ``luanGiai`` is the natal
            # material it was argued from, so it is kept and trimmed rather than dropped — a period
            # nobody is in gets two paragraphs of evidence and the one the reader is living in gets
            # three, which is the *only* place depth is allowed to differ between periods.
            deep_lines = deep_lines[:3 if is_current else 2]
        # §30 — the current decade is read as natal baseline → what it activates → what tension
        # becomes louder → what developmental task follows. The first two were already here as the
        # transition block; the last two are the deep record, and only the *current* decade gets
        # them: a period nobody is in has no task to emerge, and saying so twelve times would make
        # the one that matters unfindable.
        period_deep = di.for_period(
            chart, step["deepDims"], natal_dims,
            f"{entry['ageLabel']} tuổi") if is_current else None
        nodes[entry["nodeId"]] = {
            "nodeId": entry["nodeId"],
            "kind": NODE_PERIOD,
            "index": entry["index"],
            "title": f"Đại vận {entry['ageLabel']} tuổi ({entry['yearLabel']})",
            "focus": entry["focus"],
            "isCurrent": is_current,
            # Above ``body``, and outside it, because it is this period's conclusion and ``body`` is
            # the evidence. Outside also keeps it out of the "no two đại vận read alike" comparison,
            # which is written about ``luanGiai`` and would otherwise be measuring two sentences
            # built from the same closed vocabulary against each other.
            "projectionTitle": PROJECTION_TITLE if projection else "",
            "projection": projection,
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
            "transition": _transition(chart, timeline_entries, entry["index"],
                                      di.period_step(step_entries, position)) if is_current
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
    # Level 2 obeys the same one-home rule as the collapsed face. The annual reading quotes the natal
    # Thân/Phu Thê statement to explain why 2026 lands where it does; that statement's home is 1.1,
    # so the year keeps what is about the year and the natal line is read where it lives.
    year_deep = _unsaid(year_deep, said, PART_3_YEAR_NUMBER) or year_deep
    # §32 — the year is read as natal baseline + current decade + annual emphasis, and the question
    # it has to answer beyond "which palaces are active" is *which existing tension this year turns
    # up*. The palaces the year activates are the year's own emphasis, so their dimensions are what
    # is intersected with the natal ones; a year that emphasises nothing the chart declared gets no
    # deep block rather than a manufactured one.
    year_palaces = [_clean(str(a)) for a in (year_source.get("activated")
                                             or ur._annual_palaces(chart))]
    year_scope: list[str] = []
    for palace in year_palaces:
        for dim in _period_dimensions(chart, palace):
            if dim not in year_scope:
                year_scope.append(dim)
    year_trace = (year_source.get("trace") or {})
    year_read = tuple(d for d in (year_trace.get("primaryTheme"), year_trace.get("secondaryTheme"))
                      if d) or tuple(year_scope)
    # §32 — the year is the third layer of *nguyên cục → đại vận → lưu niên*, so its own reading is
    # what it adds **on top of** the decade. Read from the full year dimension set it was not: the
    # decade and the year both intersect the same natal tensions, so ``for_period`` returned the same
    # top-two tension for both and the year's chiều sâu came back word for word identical to the
    # decade's. A year that adds nothing the decade is not already reaching now says nothing here
    # rather than saying the decade's sentence a second time — the year's relation to the decade is
    # stated in ``yearLayer`` below, which is the statement that was actually missing.
    period_scope = tuple(current_step.get("scope") or ())
    year_own_dims = tuple(d for d in year_scope if d not in set(period_scope))
    year_record = di.for_period(chart, year_own_dims, natal_dims, str(view_year),
                                domain=f"năm {view_year}")
    year_layer = list(di.year_in_period(
        year_read, tuple(current_step.get("scope") or ()), natal_dims, year=view_year,
        year_domain=ps.PALACE_FRAME.get(year_palaces[0], "") if year_palaces else "",
        period_domain=current_step.get("domain", "")))
    year_card = _card(
        "current-year", PART_3_YEAR_NUMBER, year_source.get("title", f"Năm {view_year}"), "Lưu niên",
        headline_sources=(_unsaid([year_source.get("takeaway", "")], said, PART_3_YEAR_NUMBER)
                          or [year_source.get("takeaway", "")]),
        # §19 — the year's job is 2026, so a *natal* sentence that 1.1 owns is dropped here rather
        # than printed under a second heading. Sourced from the reading rather than from
        # ``overview``, whose first line is the section's purpose ("Thời điểm đang xem trên lá số.")
        # and not a statement about the year. The fallback keeps the card from going blank.
        #
        # The layer line leads for the same reason the current period's projection leads its card:
        # the year card is on the arrival payload, and "what this year is inside this decade" is the
        # thing the card exists to answer.
        reading_sources=(year_layer[:1]
                         + (_unsaid(year_deep[:2], said, PART_3_YEAR_NUMBER) or year_deep[:1]
                            or (year_source.get("overview") or [])[:1])),
        strengths=year_source.get("matThuan") or [],
        watchouts=year_source.get("diemCanLuuY") or [],
        detail_node=year_node,
        badge="Hiện tại",
        purpose=year_source.get("decadeContext", ""),
    )
    _remember(year_card, said, PART_3_YEAR_NUMBER)
    nodes[year_node] = {
        "nodeId": year_node,
        "kind": NODE_YEAR,
        "title": year_source.get("title", f"Năm {view_year}"),
        "decadeContext": year_source.get("decadeContext", ""),
        "yearLayerTitle": YEAR_LAYER_TITLE if year_layer else "",
        "yearLayer": year_layer,
        "body": cards_mod.deep(
            luan_giai=year_deep[:3],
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
        "number": PART_3_TIMELINE_NUMBER,
        "title": "Dòng thời gian tổng quan",
        "lede": timeline_src.get("lede", ""),
        # §24 — 3.0's own reading. Without it the section was a control: a lede, eight ticks and no
        # statement anywhere about what moves between them, which is the "danh sách các vận độc lập"
        # the review named. Its scope is the whole presented span, so it does not repeat 1.5, whose
        # arc reads only the three phases around now.
        "trajectoryTitle": TRAJECTORY_TITLE if trajectory else "",
        "trajectory": trajectory,
        "currentIndex": current_index,
        "entries": timeline_entries,
        # §11 — the timeline *is* the navigation for Part 3, so it has to say so to the client.
        "selectLabel": "Xem đại vận này",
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
    #: §9A — the Bát Tự directory. Entries point at the very same ``bazi:<axis>`` nodes the life
    #: axes link to, so this is a second *route*, never a second copy.
    bazi_explore: list[dict] = field(default_factory=list)
    #: Level 2, keyed by node id. **Never shipped with the overview** — that is the whole feature.
    nodes: dict = field(default_factory=dict)
    method: dict = field(default_factory=dict)
    structure_version: str = STRUCTURE_VERSION

    # -- Part 3's arrival slice -----------------------------------------------------------------

    @property
    def current_period_card(self) -> dict | None:
        """The one đại vận card the overview ships (§12). ``None`` if no period is current."""
        for card, entry in zip(self.period_cards, self.timeline.get("entries") or []):
            if entry.get("isCurrent"):
                return card
        return None

    def part_3_cards(self) -> list[dict]:
        """Timeline-first: the current decade, then the year. Nothing else is expanded on arrival."""
        current = self.current_period_card
        return ([current] if current else []) + [self.year_card]

    def overview_cards(self) -> list[dict]:
        """Every collapsed card a reader actually receives before tapping anything."""
        return list(self.part_1_cards) + list(self.axis_cards) + self.part_3_cards()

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
                    # §3.1 — the parent of 3.1.1…3.1.n. Rendered once, above the đại vận cards, so a
                    # child number is never shown without the section it belongs to.
                    "periods": dict(PART_3_PERIOD_GROUP),
                    # The subsection list, so navigation and a review read the same four numbers the
                    # manifest publishes rather than each inferring them from what happens to render.
                    "sections": [{"id": sid, "number": number, "title": title}
                                 for sid, number, title in PART_3_SECTIONS],
                    # §12 — the current decade and the year, and no other decade. The rest are
                    # ``period-card:<i>`` nodes, one tap from their tick on the timeline above.
                    "cards": self.part_3_cards(),
                    "luuNguyet": dict(LUU_NGUYET,
                                      nodeId=f"{NODE_LUU_NGUYET}:{self.view_year}"),
                },
            ],
            # §9A — an optional directory, deliberately outside the three numbered parts so it
            # cannot read as a fourth section of the reading.
            "baziExplore": {
                "id": "bazi-explore",
                "title": BAZI_EXPLORE_TITLE,
                "lede": BAZI_EXPLORE_LEDE,
                "entries": self.bazi_explore,
            },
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
    # This build's decade themes. Cleared here rather than left to accumulate, so the memo can never
    # outlive the chart it was computed for.
    _build_state.period_themes = {}

    khoi_0 = _khoi_0(chart, base)
    # Ownership order, not render order — see CONTENT_OWNERSHIP. Parts 2 and 3 own the axis theses
    # and the period readings, so they are composed first and claim their sentences; Part 1 is
    # composed last from what it alone owns. Building it the other way round is precisely what made
    # the same interpretation appear under Tổng quan and again under its own trục.
    #
    # The one thing claimed *before* Part 3 is the natal portrait, because 1.1 owns the natal
    # statement and 3.2 owns the year. Without this the annual card opened on "Thân cư Phu Thê. Vị
    # trí này cho thấy quan hệ đôi lứa … trở thành một trục quan trọng của đời sống." — a fact about
    # the birth chart, not about 2026, and the reader's second sighting of it.
    said: dict[str, str] = {}
    axis_cards, part_2_nodes, bazi_explore = _part_2(chart, base, axes, bazi_cards, said)
    _claim(_portrait_sources(base, axes)[0], said, OVERVIEW_CARDS[0][1])
    # 1.2 and 1.3 are claimed here for the same reason and by the same rule, and they became
    # load-bearing when every đại vận started carrying a real reading. A period is read from the
    # natal meanings of the palaces it activates, so the decade running on Thiên Di explains itself
    # with the paragraph 1.3 owns, and the decade running on Mệnh with 1.1's — measured at 0.977 and
    # 0.932 similarity, i.e. the same claim with two primary homes. Claiming before Part 3 is what
    # makes ownership a declaration rather than an artefact of composition order: Part 1 still
    # renders them, because ``_near`` never strips a section using its own claim.
    _claim(_mechanism_sources(chart, axes), said, OVERVIEW_CARDS[1][1])
    _claim(_environment_sources(chart, base), said, OVERVIEW_CARDS[2][1])
    timeline, period_cards, year_card, part_3_nodes = _part_3(chart, base, view_year, axes, said)
    part_1_cards, part_1_nodes = _part_1(chart, base, axes, view_year, said)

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
        bazi_explore=bazi_explore,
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

#: The modules whose source actually decides what a reading *says*.
#:
#: Named rather than derived, because "affects the logic" is a judgement and the whole point of this
#: list is that it is one somebody made on purpose. A module missing from it is a module whose edit
#: can be served from a stale cache; a module wrongly in it costs one rebuild after a deploy that
#: did not need one. Those two mistakes are not symmetric, so when in doubt, add it.
LOGIC_MODULES: tuple[str, ...] = (
    "reading_v2.py", "user_reading.py", "cards.py", "composition.py", "composition_registry.py",
    "deep_interpretation.py", "product_interpretation.py", "product_synthesis.py",
    "product_crosscheck.py", "topic_narrative.py", "periods.py", "decade.py", "annual.py",
    "natal_synthesis.py", "section1.py", "section2.py", "section2_adapter.py", "section3.py",
    "section4.py", "topics.py", "user_copy.py", "vocabulary.py",
    # Found by ``check_fate_reader_cache_key.py`` when it was first run: every one of these is
    # reached from the reading build and every one of them can change what a card says, so an edit
    # to any was being served from a cache keyed on a digest that had not moved. Same defect as
    # :data:`SNAPSHOT_MODULES` below, one layer in, and equally silent.
    "architecture.py", "architecture_synthesis.py", "palace_mechanism.py", "structure_gloss.py",
    "bazi_interpretation.py", "bazi_reading.py", "bazi_synthesis.py",
)

#: The modules whose source decides ``semantic_snapshot_id`` — the ``readingId`` a stored reading is
#: **bound to**, not merely built alongside.
#:
#: This list exists because leaving it out cost readers their deep readings, silently and
#: permanently. :data:`LOGIC_MODULES` answers "what does a reading *say*", and every module here is
#: outside it: an edit to ``tuvi.py`` or ``aux_stars.py`` moves what the chart *means*, so the server
#: rebuilds a different ``readingId``, while the browser's cache key — built from
#: :data:`LOGIC_MODULES` alone — did not move. The browser therefore kept serving a stored overview
#: carrying the *old* id, and every "Xem luận giải chi tiết" on it was refused ``409 stale_reading``
#: by :func:`api.user_reading_v2_section`, which is exactly the check doing its job against a client
#: that had been left no way to notice.
#:
#: That failure is worse than an ordinary stale cache in two ways, which is why the fix is here
#: rather than only in the client:
#:
#: * it is **invisible until the reader taps** — the overview renders perfectly, because a stale
#:   reading is a perfectly well-formed reading;
#: * it is **permanent** — a ``409`` deliberately offers no retry, and the advice it gives ("recast
#:   the chart") could not help, because the browser's store is keyed on birth data and would hand
#:   back the same stale overview again.
#:
#: Measured on the deploy that shipped it (``ece8c3b1``, which touched ``tuvi.py``, ``aux_stars.py``
#: and ``aux_star_positional.py`` and no :data:`LOGIC_MODULES` entry): ``LOGIC_VERSION`` stood still
#: while ``semantic_snapshot_id`` moved on **2 of 60** sweep charts. Every returning reader among
#: that 3% lost every deep reading on the page until their storage was cleared by hand.
#:
#: Derived once from the import closure of :mod:`fate_reader.snapshot` and of the chart builder that
#: feeds it, then written down — and ``check_fate_reader_cache_key.py`` recomputes that closure and
#: fails if this list has fallen behind, so the judgement stays explicit but can no longer rot in
#: silence. Over-inclusion costs one rebuild after a deploy that did not need one; omission costs a
#: reader their reading, so when in doubt, add it.
SNAPSHOT_MODULES: tuple[str, ...] = (
    "aux_star_positional.py", "aux_stars.py", "bazi.py", "bazi_interactions.py", "bazi_periods.py",
    "bazi_states.py", "canon.py", "causal_guard.py", "claims.py", "domain_projection.py",
    "foundation.py", "interpretation.py", "layers.py", "lunar.py", "palace_context.py",
    "palace_state.py", "pattern_engine_v2.py", "pattern_registry_v2.py", "patterns.py",
    "period_context.py", "provenance.py", "qualification.py", "relations.py", "relevance.py",
    "reportability.py", "schema.py", "snapshot.py", "sources.py", "star_traits.py", "strength.py",
    "synthesis.py", "synthesis_roles.py", "ten_gods.py", "tuvi.py",
)

#: Modules the reading build reaches that decide **neither** what it says nor what it is bound to,
#: named so that ``check_fate_reader_cache_key.py`` can tell "deliberately excluded" from "nobody
#: has looked at it yet". A module is only allowed in here when a change to it cannot alter a single
#: byte of a reading or of ``semantic_snapshot_id``; anything else belongs in a list above, because
#: over-inclusion costs one rebuild and omission costs a reader their reading.
NON_SEMANTIC_MODULES: tuple[str, ...] = (
    "board.py",      # the developer board — never on a reader's path
    "pdf.py",        # renders an already-built reading into a file; cannot change what it says
    "progress.py",   # the loading checklist's instrumentation; carries no astrology and no text
)

#: Every module the cache key is a digest of: what a reading says, plus what it is bound to.
CACHE_KEY_MODULES: tuple[str, ...] = tuple(sorted(set(LOGIC_MODULES) | set(SNAPSHOT_MODULES)))


def _logic_version() -> str:
    """A digest of the source of every module in :data:`CACHE_KEY_MODULES`, computed once at import.

    Why this exists, given that :data:`STRUCTURE_VERSION` and ``COMPOSITION_VERSION_ID`` are already
    in the key: **both are constants somebody has to remember to bump.** A deploy that changes what a
    reading says and does not touch either one is answered from a cache built by the previous
    deploy — and it fails silently, because a stale reading is a perfectly well-formed reading. That
    is the same shape as every other silent-staleness bug in this codebase, one layer out.

    Hashing the source makes the answer automatic and, more usefully, makes it *negative* too: a
    deploy that changes nothing about the logic leaves the digest alone, so a reader's cached reading
    survives it. That is the half the requirement actually asks for — "cache it so the next visit is
    fast, and refresh it when a deploy changes the logic".

    Read once, at import: a per-request stat of two dozen files would be a syscall storm for an
    answer that cannot change inside a process. A file that cannot be read is folded in by name, so
    the digest still changes if it comes back.

    **It covers two questions, not one.** :data:`LOGIC_MODULES` decides what a reading *says*;
    :data:`SNAPSHOT_MODULES` decides the ``readingId`` a stored reading is *bound to*. Hashing only
    the first is what let a deploy move ``semantic_snapshot_id`` under a cache key that stood still —
    see :data:`SNAPSHOT_MODULES` for what that cost.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    digest = hashlib.sha256()
    for name in CACHE_KEY_MODULES:
        digest.update(name.encode("utf-8"))
        try:
            with open(os.path.join(here, name), "rb") as handle:
                digest.update(handle.read())
        except OSError:
            digest.update(b"<unreadable>")
    return digest.hexdigest()[:12]


#: What the reader's browser is told to key its own cache on, and what the server keys its own on.
#: One value for both, so the two can never disagree about which deploy a reading belongs to.
LOGIC_VERSION = _logic_version()


def cache_key(chart: dict, year: int) -> str:
    body = json.dumps(chart, sort_keys=True, ensure_ascii=False, default=str)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:32]
    return (f"{digest}:{year}:{STRUCTURE_VERSION}:{cr.COMPOSITION_VERSION_ID}"
            f":{LOGIC_VERSION}")


def cached(chart: dict, *, year: int, produce, refresh: bool = False) -> ReadingV2:
    """The reading for this chart and year, built at most once per process while it stays hot.

    ``produce`` is called outside the lock: it takes seconds, and holding a process-wide lock across
    it would serialise every reader in the app behind whoever asked first — the same rule the
    meeting rooms follow about never doing slow work under a lock. Two concurrent misses therefore
    build twice and the second wins, which costs one duplicate build and cannot produce a wrong
    answer, since both builds of the same chart are the same reading.

    ``refresh`` skips the *read* and not the write: the reader who pressed the button pays for a
    fresh build and everyone after them gets it. Skipping the write instead would make the button
    a way to disable the cache for as long as someone keeps pressing it.
    """
    key = cache_key(chart, year)
    if not refresh:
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
        return {"entries": len(_cache), "max": _CACHE_MAX, "logicVersion": LOGIC_VERSION}


def section_plan() -> list[dict]:
    """The V2 reading's sections as the loading checklist consumes them — ``[{"id", "label"}, …]``.

    §57's rule, one structure over: the checklist names **contents**, never internal stages, and it
    is on screen before the first call answers. That is only possible if the list does not come out
    of the payload it is describing, so it is served from ``/fate_reader/config`` and read at boot.

    The labels carry the section number because the headings on the page do — a checklist entry
    reading "Tổng quan" beside a heading reading "1 Tổng quan" makes the reader match them by eye.
    Titles are taken from :data:`PART_TITLES` and the Khối 0 constants rather than repeated here:
    the client keeps no copy of either, so the checklist cannot describe a page the server no longer
    builds. A client that cannot reach ``/config`` simply gets no section entries and falls back to
    the two-call checklist, which is a shorter list rather than a wrong one.
    """
    plan = [{"id": KHOI_0_ID, "label": f"{KHOI_0_NUMBER} {KHOI_0_TITLE}"}]
    plan += [{"id": pid, "label": f"{number} {title}"} for pid, number, title in PART_TITLES]
    return plan


def build_plan() -> list[dict]:
    """The stages *inside* ``Dựng bản đọc``, as the loading checklist consumes them.

    ``section_plan()`` above names what the reader is about to be shown; this names what is being
    worked out while they wait for it, and the two answer different halves of the same complaint.
    The reader who prompted this watched a checklist that named the sections correctly and then sat
    on one entry — *Dựng bản đọc* — for the five to eight seconds the build actually takes, with
    nothing on screen moving. Their question was exactly this list: *"trong bước dựng lá số, có chia
    nhỏ các step … báo hiệu tới đâu không?"*

    Three properties make it honest rather than decorative, and none of them is optional:

    * **Every entry is a real unit of work that is really bracketed.** The first is
      :func:`fate_reader.composition.build_context`; the middle eight are the composition's own
      section builders, in the order :data:`fate_reader.composition_registry.SLOTS` declares them;
      the last two are the two assembly calls the route makes after the composition lands. Nothing
      here is a phase invented to make the list longer, and nothing advances on a timer.
    * **The titles are not copied.** They come from the same registry the composition is built from,
      so a section that is renamed, added or removed changes this list with it and the checklist can
      never describe a report the server does not build.
    * **It is served before the build starts** — ``readingStructure.buildPlan`` on
      ``/fate_reader/config`` — so the whole list can be on screen while the first stage runs,
      rather than appearing one entry at a time as work finishes, which would tell the reader only
      what is already over.

    Measured on the reference chart (warm process): ``chart-facts`` ~1.1 s, ``FOUNDATION`` ~1.0 s,
    ``TOPICS`` ~0.4 s, ``CORE_MENH_THAN_PHUC`` ~0.2 s, the remaining sections under 10 ms each,
    ``compose`` ~0.6 s and ``structure`` ~2.0 s. So the two ends of this list carry most of the wait,
    which is the argument for naming the fast ones too: a list that stopped at the slow stages would
    jump.
    """
    plan = [{"id": composition.PROGRESS_CONTEXT_ID,
             "label": composition.PROGRESS_CONTEXT_LABEL}]
    plan += [{"id": slot.section_id,
              "label": composition.section_progress_label(slot.section_id)}
             for slot in cr.SLOTS]
    plan += [{"id": PROGRESS_COMPOSE_ID, "label": PROGRESS_COMPOSE_LABEL},
             {"id": PROGRESS_STRUCTURE_ID, "label": PROGRESS_STRUCTURE_LABEL}]
    return plan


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
        "nodeKinds": [NODE_OVERVIEW, NODE_AXIS, NODE_PALACE, NODE_BAZI, NODE_PERIOD,
                      NODE_PERIOD_CARD, NODE_YEAR, NODE_LUU_NGUYET],
        # Part 3 is the one part whose subsections are not one-per-card, so it publishes them: 3.1
        # is a section with n children, and a review that cannot see that reads 3.1.4 as a typo.
        "part3Sections": [{"id": sid, "number": number, "title": title}
                          for sid, number, title in PART_3_SECTIONS],
        "periodNumberPattern": f"{PART_3_PERIODS_NUMBER}.n",
        "contentOwnership": [{"block": key, "number": number, "title": title}
                             for key, number, title in CONTENT_OWNERSHIP],
        "baziEntryPoints": ["axis", "explore"],
        "luuNguyet": dict(LUU_NGUYET),
        "compositionVersion": cr.COMPOSITION_VERSION_ID,
    }

