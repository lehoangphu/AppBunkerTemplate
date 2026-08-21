"""``USER_READING_MODE`` — the server-owned reading a normal person sees.

This module builds :class:`UserReading`, the read model behind the progressive-disclosure UI:

    TỔNG QUAN  →  CHỌN MỘT CHỦ ĐỀ  →  ĐỌC Ý NGHĨA  →  (tùy chọn) CƠ SỞ KỸ THUẬT

What it is
==========

It is a **presentation layer and nothing else**. It is derived from the same
:func:`composition.build_report` document that ``AUDIT_TECHNICAL_MODE`` serves, and it may only
select, group, order, summarise and re-word what is already there. Concretely, it:

* casts no chart, resolves no palace, computes no relevance and reaches no conclusion;
* takes every substantive sentence from an **approved claim's own ``text_vi``**, from an approved
  interpretation line, or from an approved :class:`composition.PlainSummary` — never from prose
  written here;
* rewrites engine tokens into reader words through :mod:`vocabulary`, which is a label table taken
  from the engine's canonical maps rather than a second copy;
* binds the same ``semantic_snapshot_id`` as audit mode, and carries it on every lazily-loaded
  detail so a stale fragment cannot be shown beside a fresh overview (§60).

Why the read model lives on the server
======================================

The obvious cheap version of this feature is to keep serving the technical report and hide most of
it with CSS. That fails in two different ways at once, and both are why §27 puts the model here.

It fails the reader: the browser would download every technical block to render an overview, so
first paint waits on content nobody asked for. And it fails the audit: "what does the user see?"
would have no answer on the server, so the internal-term guarantee of §31 could only ever be tested
against a rendered DOM — a test that passes right up until someone changes a selector.

So the server decides the hierarchy, the summaries, the grouping, the status wording and the
timeline, and the client renders what it is given. :meth:`UserReading.user_payload` is deliberately
**not** the report with fields hidden: it carries no ``technicalLinesVi``, no subsection layers and
no claim catalogue. Level 3 evidence is a separate, snapshot-bound request that most readers never
make.

What it must never become
=========================

A second astrology pipeline. Every guard in here points the same way: if this module ever needs to
decide *what is true* rather than *what to show first*, the decision belongs upstream in the
engine, under a named rule with a source, where the audit can see it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging

from . import architecture
from . import architecture_synthesis as arch_syn
from . import bazi as bazi_mod
from . import bazi_reading
from . import cards as cards_mod
from . import claims as claims_mod
from . import composition
from . import composition_registry as cr
from . import lunar as fr_lunar
from . import periods
from . import product_crosscheck
from . import product_interpretation
from . import product_synthesis
from . import snapshot as sn
from . import structure_gloss
from . import synthesis
from . import topic_narrative
from . import user_copy
from . import vocabulary as vocab

_log = logging.getLogger(__name__)

MODE_USER = "USER_READING_MODE"
MODE_AUDIT = "AUDIT_TECHNICAL_MODE"
MODES = (MODE_USER, MODE_AUDIT)

#: §9 — the fact-only situation, explained **once**, at the top of the reading.
#:
#: The version this replaced explained it fourteen times, once per section, in the engine's own
#: words ("Bộ quy tắc hiện chưa có quy tắc có nguồn cho…"). Every one of those sentences was true,
#: and repeating a true disclosure until it becomes wallpaper is its own kind of dishonesty: the
#: reader stops reading it, so it stops disclosing anything. Said once here and marked with
#: :data:`STATUS_STRUCTURAL` where it applies, it is read.
CENTRAL_FACT_ONLY_NOTICE = (
    "Fate Reader chỉ đưa ra những kết luận có đủ cơ sở trong bộ quy tắc hiện tại. "
    "Ở những phần chưa đủ cơ sở để luận sâu, ứng dụng sẽ trình bày cấu trúc lá số "
    "thay vì tự suy diễn."
)

#: §9's subtle per-section marker. Deliberately four words: it is a status, not a disclaimer.
STATUS_STRUCTURAL = "Đang đọc ở mức cấu trúc."
STATUS_PARTLY_STRUCTURAL = "Một phần mục này đang đọc ở mức cấu trúc."

#: §8/§16 — the one sentence that makes moving detail down a *promise* rather than a deletion. It is
#: the reason §4 can say "do not delete the underlying information" and be satisfied by this module:
#: every sentence routed to level 3 sits behind this pointer, one tap away.
POINTER_WITH_PALACES = ("Các dữ kiện chi tiết của những cung này được trình bày trong phần "
                        "Cơ sở luận giải bên dưới.")
POINTER_PLAIN = ("Các dữ kiện chi tiết của phần này được trình bày trong phần "
                 "Cơ sở luận giải bên dưới.")

#: §15 — the single compact Bát Tự convention, used wherever the two systems are merely shown side
#: by side. The full explanation of *why* they are not merged keeps its place in the Bát Tự section
#: and in level 3; what it may not do is repeat itself under every heading.
#:
#: **It no longer says "Bát Tự được xem song song".** §32 forbids that sentence as the final product
#: once an actual comparison exists, and one now does: :mod:`fate_reader.bazi_synthesis` builds an
#: independent Bát Tự reading and :mod:`fate_reader.product_crosscheck` compares its declared
#: dimensions against the Tử Vi ones. So what is left is the one case the comparison cannot cover —
#: this particular card has no merged verdict — and its job is to point at the reading that does
#: exist rather than to describe a parallelism nobody can see.
BAZI_COMPACT_NOTE = "Bản luận Bát Tự riêng nằm ở mục Bát Tự."


class UserReadingError(Exception):
    """The reading could not be built. §58 — never silently invent content, never fall back."""


# --- the topic catalogue ---------------------------------------------------------------------------
#
# One row per thing a reader can open. ``source`` is the *only* link to the engine: a section id and
# the subsection numbers whose approved content this card is allowed to use. Nothing here selects a
# palace or a fact — the composition already did that, and this table says which of its answers a
# given card is a view of.


@dataclass(frozen=True)
class TopicDef:
    topic_id: str
    title: str
    lede: str
    section_id: str
    subsections: tuple[str, ...] = ()
    primary: bool = False
    group: str = ""
    related: tuple[str, ...] = ()
    #: Which :mod:`fate_reader.composition_registry` topic the product policy reads this card as.
    #: Separate from ``topic_id`` because the two vocabularies exist for different jobs — "love" is
    #: a card a reader clicks, ``RELATIONSHIP`` is a slot the engine composes — and the mismatch
    #: fails *silently*: a card asking for its own id gets an empty synthesis and simply renders
    #: without a reading, which is indistinguishable from a chart that had nothing to say.
    product_topic: str = ""
    #: Which **role** this card plays when two cards are views of the same ``product_topic``.
    #:
    #: Two cards on one topic is not a mistake to be removed — "Bạn là ai" and "Tính cách & năng
    #: lực" are genuinely different questions — but sharing a synthesis and rendering all of it
    #: twice is, and that is what shipped: the two cards were **byte-identical** on headline,
    #: takeaway, short reading, strength and watch-out, on every chart. The policy is not to
    #: manufacture a second interpretation so they differ; it is to split the one approved meaning
    #: by role, which is a selection decision and changes no astrology:
    #:
    #: * :data:`ROLE_PORTRAIT` — the broad synthesis. Leads with the thesis, keeps one strength and
    #:   one watch-out, and defers the explanation, the practical expression and the remaining
    #:   strengths and challenges to the detail card.
    #: * :data:`ROLE_DETAIL` — the deeper component. Keeps all of that, and leads with the first
    #:   line of its own explanation instead of the thesis the portrait already carries.
    #:
    #: Empty is every other card: the only view of its topic, so it takes the whole plan.
    role: str = ""


#: See :attr:`TopicDef.role`.
ROLE_PORTRAIT = "portrait"
ROLE_DETAIL = "detail"


#: §6 — the eight primary cards, and §7's secondary set, in one table so the two can never drift out
#: of agreement about which section a topic reads.
#:
#: ``lede`` is presentation copy that says *what the card is for*, never what the chart says. "Cách
#: bạn làm việc, môi trường nghề nghiệp và nguồn lực cộng tác" is a description of a topic; "bạn hợp
#: nghề kỹ thuật" would be a reading, and this table is not allowed to contain one.
TOPICS: tuple[TopicDef, ...] = (
    TopicDef("identity", "Bạn là ai",
             "Mệnh, Thân và Phúc Đức — nền tính cách và gốc đời sống.",
             cr.SECTION_CORE_MENH_THAN_PHUC, ("3.1", "3.2", "3.3", "3.4"),
             primary=True, group="self", related=("personality", "inner"),
             product_topic=cr.TOPIC_PERSONALITY, role=ROLE_PORTRAIT),
    TopicDef("personality", "Tính cách & năng lực",
             "Cách bạn phản ứng, làm việc và dùng năng lực của mình.",
             cr.SECTION_TOPICS, ("5.1",), group="self", related=("identity", "career"),
             product_topic=cr.TOPIC_PERSONALITY, role=ROLE_DETAIL),
    TopicDef("inner", "Nội tâm",
             "Đời sống bên trong, nền phúc đức và chỗ dựa tinh thần.",
             cr.SECTION_TOPICS, ("5.10",), group="self", related=("identity", "health"),
             product_topic=cr.TOPIC_INNER_LIFE),
    TopicDef("career", "Sự nghiệp",
             "Cách làm việc, môi trường nghề nghiệp và nguồn lực cộng tác.",
             cr.SECTION_TOPICS, ("5.2",), primary=True, group="work",
             related=("finance", "social"), product_topic=cr.TOPIC_CAREER),
    TopicDef("finance", "Tài chính",
             "Nguồn tiền, cách giữ tiền và các cung liên quan tới tài sản.",
             cr.SECTION_TOPICS, ("5.3",), primary=True, group="work",
             related=("career", "property"), product_topic=cr.TOPIC_FINANCE),
    TopicDef("love", "Tình cảm",
             "Quan hệ đôi lứa và cung Phu Thê trên lá số.",
             cr.SECTION_TOPICS, ("5.4",), primary=True, group="family",
             related=("family", "identity"), product_topic=cr.TOPIC_RELATIONSHIP),
    TopicDef("family", "Gia đình",
             "Cha mẹ, anh em và nền gia đạo.",
             cr.SECTION_TOPICS, ("5.5",), primary=True, group="family",
             related=("love", "children"), product_topic=cr.TOPIC_FAMILY),
    TopicDef("children", "Con cái",
             "Cung Tử Tức và những gì lá số nói về đời sau.",
             cr.SECTION_TOPICS, ("5.6",), group="family", related=("family", "love"),
             product_topic=cr.TOPIC_CHILDREN),
    TopicDef("social", "Bạn bè / cộng sự",
             "Người đồng hành, cộng sự và môi trường xã hội.",
             cr.SECTION_TOPICS, ("5.7",), group="family", related=("career", "family"),
             product_topic=cr.TOPIC_SOCIAL),
    TopicDef("property", "Nhà cửa & tài sản",
             "Cung Điền Trạch — nơi ở và tài sản cố định.",
             cr.SECTION_TOPICS, ("5.8",), group="life", related=("finance", "family"),
             product_topic=cr.TOPIC_PROPERTY),
    TopicDef("health", "Sức khỏe",
             "Cung Tật Ách và những điểm cần giữ gìn.",
             cr.SECTION_TOPICS, ("5.9",), primary=True, group="life",
             related=("inner", "identity"), product_topic=cr.TOPIC_HEALTH),
    TopicDef("patterns", "Cấu trúc nổi bật",
             "Những bộ sao và thế giáp có mặt trên lá số này.",
             cr.SECTION_PATTERNS_AND_HIGHLIGHTS, ("4.1", "4.2"), group="explore",
             related=("identity", "foundation")),
    TopicDef("foundation", "Nền lá số",
             "Âm Dương, Mệnh – Cục, Tràng Sinh và Tứ Hóa nguyên cục.",
             cr.SECTION_FOUNDATION, ("2.1", "2.2", "2.3", "2.4"), group="explore",
             related=("identity", "patterns")),
)

TOPICS_BY_ID: dict[str, TopicDef] = {t.topic_id: t for t in TOPICS}

#: §8 — human navigation. Deliberately not the engine's Section 1–8 numbering, which is an audit
#: ordering and means nothing to a reader. It follows :data:`SECTION_TITLES` exactly, because a
#: table of contents in a different order from the thing it indexes is worse than none.
#:
#: ``core`` is not a topic id — it expands to the Mệnh / Thân / Phúc Đức cards, whose titles come
#: from the report rather than from this table. *Bạn là ai* is listed nowhere here but under Tổng
#: quan's own card: it is a top-level card in the feed, and repeating it under "Khám phá lá số"
#: offered a second route to a card the reader had already scrolled past.
NAV_GROUPS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("overview", "Tổng quan", ()),
    ("work", "Công việc & tài chính", ("career", "finance")),
    ("family", "Tình cảm & gia đình", ("love", "family", "children", "social")),
    ("life", "Đời sống", ("property", "health")),
    ("periods", "Vận", ("decades", "current-year")),
    ("self", "Bản thân", ("personality", "inner", "core")),
    ("explore", "Khám phá lá số", ("patterns", "foundation", "chart", "bazi")),
    ("method", "Phương pháp & nguồn", ()),
)


# --- small helpers ---------------------------------------------------------------------------------


def _clean(text: str) -> str:
    return vocab.humanise(text or "")


def _sentences(text: str) -> list[str]:
    """Split approved prose into sentences without inventing punctuation or reflowing meaning."""
    out: list[str] = []
    buf = ""
    for ch in text or "":
        buf += ch
        if ch in ".!?" and len(buf.strip()) > 24:
            out.append(buf.strip())
            buf = ""
    if buf.strip():
        out.append(buf.strip())
    return out


def _join_vi(items: list[str], *, limit: int = 4, noun: str = "mục",
             count_tail: bool = True) -> str:
    """``a, b và c``, truncated honestly. Never silently drops the tail without saying so.

    ``count_tail=False`` is for levels 1 and 2, and it is not a licence to drop the tail quietly —
    it is the other half of :data:`POINTER_WITH_PALACES`. "(cùng 2 cung nữa)" is a count of rows the
    engine admitted, printed inside a sentence a reader is trying to read; §3 and §21 want zero of
    them above level 3. The honesty it provided is provided once, better, by the pointer sentence
    that promises the rest is one tap away, instead of eight times as a parenthetical.
    """
    picked = items[:limit]
    rest = len(items) - len(picked)
    if not picked:
        return ""
    if len(picked) == 1:
        head = picked[0]
    else:
        head = ", ".join(picked[:-1]) + " và " + picked[-1]
    if rest > 0 and count_tail:
        head += f" (cùng {rest} {noun} nữa)"
    return head


def _display(value, *keys: str) -> str:
    """A chart display string, whatever shape the chart stored it in.

    Several chart fields are ``{"name": …, "element": …}`` rather than a bare string. Interpolating
    the dict gives ``{'name': 'Lư Trung Hỏa', …}`` on the page — a Python repr in front of a reader,
    which no amount of CSS makes acceptable and which no test looking for *engine enums* would ever
    catch. So unwrapping is done once, here, rather than at each call site.
    """
    if value is None:
        return ""
    if isinstance(value, dict):
        for key in keys or ("name", "text", "label", "branchName"):
            found = value.get(key)
            if found:
                return _clean(str(found))
        return ""
    return _clean(str(value))


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = " ".join((item or "").split()).casefold()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


# --- the reading -----------------------------------------------------------------------------------


@dataclass
class TopicCard:
    """One thing a reader can open. Level 2 lives here; level 3 is fetched separately."""

    topic_id: str
    title: str
    kicker: str
    #: §11 — present only when a licensed interpretation supports it. Empty is the honest answer for
    #: a fact-only section, and §7 forbids filling it with a restated technical fact.
    takeaway: str
    #: §10 — what the *tile* says at level 1: the topic's purpose, plus one approved highlight when
    #: there is one. It carried a source line and a fact count until §3 ruled both out — a chooser
    #: answers "is this worth opening?", and eight cards each reciting how many rows they read is
    #: eight copies of the same non-answer.
    tile: dict
    overview: list[str]
    highlight: str
    noi_gon: list[str]
    bazi: dict
    status_note: str
    evidence_available: bool
    evidence_count: int
    related: list[dict]
    #: §31's reader format. Filled from the product synthesis for this card's topic; empty when the
    #: policy has nothing approved for it, which is the honest state and renders as absence rather
    #: than as a placeholder.
    luan_giai: list[str] = field(default_factory=list)
    mat_thuan: list[str] = field(default_factory=list)
    diem_can_luu_y: list[str] = field(default_factory=list)
    #: §14's practical face — what the approved dimensions suggest doing. Never advice invented for
    #: the topic; always the practical expression of a dimension this chart actually produced.
    thuc_hanh: list[str] = field(default_factory=list)
    #: §28 — retained so "why did the UI say this?" is answerable. Never rendered (§13).
    trace: dict = field(default_factory=dict)
    #: The section label a card is filed under. Rendered as the card's small muted eyebrow, so a
    #: reader scanning a feed always knows which part of their chart they are in.
    eyebrow: str = ""
    #: A short standing marker — "Hiện tại" on the period cards. Never colour alone (§56).
    badge: str = ""

    # -- the three disclosure levels ---------------------------------------------------------------
    #
    # Level 1 and level 2 are both computed from the blocks above rather than stored, so a card can
    # never carry a collapsed face that disagrees with the reading it is a face of.

    def collapsed(self) -> dict:
        """Level 1. Approved sentences only, chosen and budgeted — never rewritten (§26/§29)."""
        return cards_mod.collapse(
            headline_sources=[self.takeaway, (self.tile or {}).get("highlight", ""),
                              *(self.luan_giai[:1] or self.overview[:1])],
            reading_sources=(list(self.luan_giai) or []) + list(self.overview),
            strengths=self.mat_thuan,
            watchouts=self.diem_can_luu_y,
        )

    def deep(self, collapsed: dict | None = None) -> dict:
        """Level 2 — the complete deep reading. Level 1 is swapped out for it, never stacked on it.

        ``luan_giai`` and ``overview`` are concatenated rather than chosen between. They are two
        different things: the first is the product policy's reading of the topic, the second is the
        structural paragraph — what this part of the chart is, and which axis it is read on. The
        page this replaced rendered both, and picking one silently dropped every structural
        paragraph on any card that had a licensed reading. ``cards.deep`` deduplicates, so a card
        that has only one of the two is unaffected.
        """
        return cards_mod.deep(
            luan_giai=list(self.luan_giai) + list(self.overview),
            mat_thuan=self.mat_thuan,
            diem_can_luu_y=self.diem_can_luu_y,
            thuc_hanh=self.thuc_hanh,
            noi_gon=self.noi_gon,
            bazi=self.bazi,
            status_note=self.status_note,
        )

    def to_dict(self) -> dict:
        collapsed = self.collapsed()
        return {
            "id": self.topic_id,
            "title": self.title,
            "eyebrow": self.eyebrow,
            "badge": self.badge,
            "kicker": self.kicker,
            "takeaway": self.takeaway,
            "tile": dict(self.tile),
            "overview": list(self.overview),
            "collapsed": collapsed,
            "deep": self.deep(collapsed),
            "luanGiai": list(self.luan_giai),
            "matThuan": list(self.mat_thuan),
            "diemCanLuuY": list(self.diem_can_luu_y),
            "thucHanh": list(self.thuc_hanh),
            "highlight": self.highlight,
            "noiGon": list(self.noi_gon),
            "bazi": dict(self.bazi),
            "statusNote": self.status_note,
            "evidence": {
                "available": self.evidence_available,
                "label": cards_mod.CTA_TECHNICAL,
                "groupCount": self.evidence_count,
            },
            "related": list(self.related),
            "trace": dict(self.trace),
        }


    def reader_text(self) -> list[str]:
        """Every string this card can put in front of a reader. What §31's audit counts."""
        out = [self.title, self.kicker, self.takeaway, self.highlight, self.status_note]
        out.extend(self.tile.values())
        out.extend(self.overview)
        out.extend(self.luan_giai)
        out.extend(self.mat_thuan)
        out.extend(self.diem_can_luu_y)
        out.extend(self.thuc_hanh)
        out.extend(self.noi_gon)
        out.extend(self.bazi.get("lines", []))
        out.append(self.bazi.get("note", ""))
        out.append(self.bazi.get("title", ""))
        out.extend(item.get("label", "") for item in self.related)
        return [t for t in out if t]


@dataclass
class UserReading:
    """The whole ``USER_READING_MODE`` model for one chart, one viewing year."""

    semantic_snapshot_id: str
    provenance_hash: str
    report_build_id: str
    framework: str
    identity: dict
    overview: dict
    navigation_groups: list[dict]
    core_profile: dict
    primary_topic_cards: list[TopicCard]
    secondary_topics: list[TopicCard]
    pattern_overview: dict
    foundation_compact: dict
    decade_timeline: dict
    current_decade: dict
    current_year: dict
    chart_access: dict
    bazi_access: dict
    methodology_access: dict
    #: Level 3, built but not shipped with the overview. Keyed by topic id.
    evidence: dict = field(default_factory=dict)
    #: One approved reading per **presented** đại vận, keyed by its 1-based position on the timeline.
    #:
    #: Deliberately *not* in :meth:`user_payload`. Every decade now has a real luận giải, and putting
    #: eight of them in the arrival payload is precisely the level-2 body the V2 structure exists to
    #: keep out of it — :mod:`fate_reader.reading_v2` reads this off the model and publishes each one
    #: as a node the reader taps for. ``current_decade`` is the same object as ``[current position]``,
    #: not a copy, so the open card and the tapped card can never disagree.
    decade_details: dict = field(default_factory=dict)
    #: The card feed — every card a reader can see, already collapsed, in one flat list. Ordered and
    #: grouped by :attr:`sections`, which holds ids rather than cards so a card can appear in exactly
    #: one place and the client cannot accidentally render one twice.
    feed_cards: list = field(default_factory=list)
    #: The subset of :attr:`feed_cards` that exists nowhere else in the payload — the core,
    #: foundation, decade and chart-information cards. This is what ships; the topic cards are
    #: already in ``primaryTopicCards`` / ``secondaryTopics`` and the client merges by id.
    extra_cards: list = field(default_factory=list)
    sections: list = field(default_factory=list)
    presentation_version: str = vocab.PRESENTATION_VERSION

    # -- payloads ---------------------------------------------------------------------------------

    def user_payload(self) -> dict:
        """What the browser gets for level 1 + level 2. No technical evidence, no report internals.

        ``readingId`` is the semantic snapshot id under a neutral name. It is here because §60 needs
        every lazily-loaded detail to prove it belongs to *this* reading, and it is never rendered,
        because §13 forbids showing it. Those two facts are not in tension: one is about binding,
        the other about display.
        """
        return {
            "mode": MODE_USER,
            "framework": self.framework,
            "presentationVersion": self.presentation_version,
            "readingId": self.semantic_snapshot_id,
            "identity": self.identity,
            "overview": self.overview,
            "navigationGroups": self.navigation_groups,
            "coreProfile": self.core_profile,
            "primaryTopicCards": [c.to_dict() for c in self.primary_topic_cards],
            "secondaryTopics": [c.to_dict() for c in self.secondary_topics],
            "patternOverview": self.pattern_overview,
            "foundationCompact": self.foundation_compact,
            "decadeTimeline": self.decade_timeline,
            "currentDecade": self.current_decade,
            "currentYear": self.current_year,
            "chartAccess": self.chart_access,
            "baziAccess": self.bazi_access,
            "methodologyAccess": self.methodology_access,
            "feed": {"sections": self.sections, "cards": self.extra_cards},
        }

    def evidence_payload(self, topic_id: str) -> dict | None:
        """Level 3 for one topic, bound to this reading. ``None`` when the topic has no evidence."""
        block = self.evidence.get(topic_id)
        if block is None:
            return None
        return {
            "mode": MODE_USER,
            "readingId": self.semantic_snapshot_id,
            "presentationVersion": self.presentation_version,
            **block,
        }

    def reader_text(self) -> list[str]:
        """Every reader-visible string in the whole model, evidence included.

        This is the single definition of "what a normal user can see", and both the internal-term
        audit and the mutation tests read it. Keeping it beside the model rather than in the test is
        deliberate: a new rendered field that this method forgets is a field the audit stops
        checking, so it is written to walk the payload rather than to list fields by hand.
        """
        out: list[str] = []

        def walk(node, *, key: str = "") -> None:
            if isinstance(node, str):
                # ``trace`` is the one branch that legitimately carries ids (§28/§42). It is never
                # rendered, so counting it would make the audit unpassable for the wrong reason.
                out.append(node)
            elif isinstance(node, dict):
                for k, v in node.items():
                    if k in ("trace", "readingId"):
                        continue
                    walk(v, key=k)
            elif isinstance(node, (list, tuple)):
                for v in node:
                    walk(v, key=key)

        walk(self.user_payload())
        for topic_id in self.evidence:
            walk(self.evidence_payload(topic_id))
        return [t for t in out if t]

    # -- levels -------------------------------------------------------------------------------------

    #: Surfaces that are *destinations* for methodology rather than places it leaked to. §4 names
    #: both by name — "XEM CƠ SỞ LUẬN GIẢI" and "PHƯƠNG PHÁP & NGUỒN" — and §15 sanctions the Bát Tự
    #: detail explaining why the two systems are not merged. They are labelled rather than skipped so
    #: a report can show that the text arrived somewhere, and the §21 targets are stated over levels
    #: 1 and 2 only.
    DESTINATION_LEVELS = ("method", "detail", "level3")

    def level_entries(self) -> list[tuple[str, str, str]]:
        """``(level, field, text)`` for every reader-visible string, labelled by disclosure level.

        Written out field by field rather than walked. ``reader_text`` walks the payload because its
        question — "is any engine token visible anywhere?" — has the same answer for every field, so
        a field it forgets is a hole. This one answers "*which level* is this on?", which is a
        different answer per field, and a walk would have to guess it from the key name. A guess is
        exactly what must not decide whether a sentence counts against §21's targets.
        """
        out: list[tuple[str, str, str]] = []

        def add(level: str, field: str, value) -> None:
            if isinstance(value, str):
                if value:
                    out.append((level, field, value))
            elif isinstance(value, (list, tuple)):
                for index, item in enumerate(value):
                    add(level, f"{field}[{index}]", item)

        ov = self.overview
        add("level1", "overview.takeaway", ov.get("takeaway", ""))
        add("level1", "overview.paragraphs", ov.get("paragraphs", []))
        add("level1", "overview.statusNote", ov.get("statusNote", ""))

        for card in self.primary_topic_cards + self.secondary_topics:
            cid = card.topic_id
            add("level1", f"card[{cid}].title", card.title)
            add("level1", f"card[{cid}].tile.purpose", card.tile.get("purpose", ""))
            add("level1", f"card[{cid}].tile.highlight", card.tile.get("highlight", ""))
            add("level2", f"card[{cid}].kicker", card.kicker)
            add("level2", f"card[{cid}].takeaway", card.takeaway)
            add("level2", f"card[{cid}].overview", card.overview)
            add("level2", f"card[{cid}].noiGon", card.noi_gon)
            add("level2", f"card[{cid}].bazi.lines", card.bazi.get("lines", []))
            add("level2", f"card[{cid}].bazi.note", card.bazi.get("note", ""))
            add("level2", f"card[{cid}].statusNote", card.status_note)

        for block in self.core_profile.get("blocks", []):
            add("level2", f"core[{block.get('id', '')}].overview", block.get("overview", []))

        add("level2", "patternOverview.lede", self.pattern_overview.get("lede", ""))
        add("level2", "patternOverview.items", self.pattern_overview.get("items", []))
        # The explained form, which is what the opened section renders. Listed as its own field
        # rather than folded into ``items`` so the lint reports which of the two a hit came from.
        add("level2", "patternOverview.entries",
            [entry.get("line", "") for entry in self.pattern_overview.get("entries", [])])
        add("level2", "patternOverview.note", self.pattern_overview.get("note", ""))
        # The evidence tier. It used to reach the lint through ``items``, which it no longer leads;
        # listing it explicitly keeps every architecture sentence under the same methodology lint it
        # has always been under, rather than losing coverage as a side effect of being demoted.
        add("level2", "patternOverview.architecture",
            self.pattern_overview.get("architecture", []))

        add("level2", "decadeTimeline.lede", self.decade_timeline.get("lede", ""))
        for entry in self.decade_timeline.get("entries", []):
            eid = entry.get("id", "")
            add("level2", f"decade[{eid}].focus", entry.get("focus", ""))
            add("level2", f"decade[{eid}].overview", entry.get("overview", []))

        for label, block in (("currentDecade", self.current_decade),
                             ("currentYear", self.current_year)):
            if not block:
                continue
            for key in ("takeaway", "decadeContext", "statusNote"):
                add("level2", f"{label}.{key}", block.get(key, ""))
            for key in ("overview", "activated", "noiGon"):
                add("level2", f"{label}.{key}", block.get(key, []))
            bazi = block.get("bazi") or {}
            add("level2", f"{label}.bazi.lines", bazi.get("lines", []))
            add("level2", f"{label}.bazi.note", bazi.get("note", ""))

        add("detail", "baziAccess.note", self.bazi_access.get("note", ""))
        add("method", "methodologyAccess.notes", self.methodology_access.get("notes", []))
        for topic_id, block in self.evidence.items():
            add("level3", f"evidence[{topic_id}].method", block.get("method", []))

        # The card feed. Its strings are *selections* from the fields already listed above, so this
        # is not a second source of reader text — it is the same text, labelled with the level it is
        # actually rendered at. That distinction is the whole point of the rebuild: a sentence that
        # used to be somewhere on an open page is now either on a collapsed face (level 1) or behind
        # a tap (level 2), and §21's targets are stated per level.
        for card in self.feed_cards:
            cid = card.get("id", "")
            collapsed = card.get("collapsed") or {}
            body = card.get("deep") or {}
            add("level1", f"feed[{cid}].headline", collapsed.get("headline", ""))
            add("level1", f"feed[{cid}].shortReading", collapsed.get("shortReading", []))
            add("level1", f"feed[{cid}].strength", collapsed.get("strength", ""))
            add("level1", f"feed[{cid}].watchout", collapsed.get("watchout", ""))
            add("level2", f"feed[{cid}].luanGiai", body.get("luanGiai", []))
            add("level2", f"feed[{cid}].matThuan", body.get("matThuan", []))
            add("level2", f"feed[{cid}].diemCanLuuY", body.get("diemCanLuuY", []))
            add("level2", f"feed[{cid}].thucHanh", body.get("thucHanh", []))
            add("level2", f"feed[{cid}].noiGon", body.get("noiGon", []))
            add("level2", f"feed[{cid}].bazi.note", (body.get("bazi") or {}).get("note", ""))
            add("level2", f"feed[{cid}].statusNote", body.get("statusNote", ""))

        return out

    def level_1_2(self) -> list[tuple[str, str, str]]:
        """Only the two levels §21 states its targets over."""
        return [row for row in self.level_entries() if row[0] in ("level1", "level2")]


# --- building ---------------------------------------------------------------------------------------


def _subsections(report: dict, section_id: str, numbers: tuple[str, ...]):
    """The named subsections of one composed section, in the order the engine built them."""
    for section in report["_sectionObjects"]:
        if section.section_id != section_id:
            continue
        if not numbers:
            return section, list(section.subsections)
        wanted = set(numbers)
        return section, [s for s in section.subsections if s.number in wanted]
    raise UserReadingError(f"báo cáo không có mục {section_id!r}")


def _claims(ctx, subs) -> list:
    """Every approved claim admitted to these subsections, deduplicated, engine order preserved.

    Both layers, deliberately. This used to read ``technical_claim_ids`` alone, which was correct
    only while no licensed interpretation existed anywhere in the product: with layer B always empty,
    "the technical claims" and "the claims" were the same list. They are no longer the same list, and
    reading only layer A would make a topic's licensed conclusions invisible to the very measurement
    that exists to count them — a coverage matrix structurally guaranteed to report zero.
    """
    out = []
    seen: set[str] = set()
    for sub in subs:
        for claim_id in sub.approved_claim_ids:
            if claim_id in seen:
                continue
            claim = ctx.catalogue.by_semantic_id.get(claim_id)
            if claim is None:
                continue
            seen.add(claim_id)
            out.append(claim)
    return out


def _relevant_palaces(subs) -> list[str]:
    """The palaces this topic reads, taken from the engine's own completeness record.

    ``facets_checked`` is keyed ``MENH.self_palace`` for a topic that reads several palaces and
    ``self_palace`` for one that reads a single palace. Reading the palace out of that key is not a
    resolution step — the engine already decided, and this is where it wrote the decision down.

    For the single-palace form there is no code in the key, so the subsection's own engine-authored
    title is used instead: subsections 3.1–3.3 are titled exactly ``Mệnh``, ``Thân`` and
    ``Phúc Đức``. The length guard keeps out ``Tổng hợp Mệnh – Thân – Phúc``, which is a synthesis
    heading rather than a palace, and would otherwise be presented to a reader as one.
    """
    names: list[str] = []
    for sub in subs:
        prefixed = False
        for key in sub.facets_checked:
            if "." not in key:
                continue
            prefixed = True
            code = key.split(".", 1)[0]
            label = synthesis.PALACE_NAMES_BY_CODE.get(code)
            if label and label not in names:
                names.append(label)
        if not prefixed:
            title = _clean(sub.title_vi)
            if title and len(title) <= 12 and not title.startswith("Tổng hợp"):
                if title not in names:
                    names.append(title)
    return names


def _approved_prose(subs) -> list[str]:
    """The approved layer-B lines, humanised. These are already written for a reader."""
    lines: list[str] = []
    for sub in subs:
        for text in sub.interpretation_lines_vi:
            cleaned = _clean(text)
            # Bullet fragments ("• Điền Trạch (cung chính…)") are structural detail, not prose; they
            # belong in Nói gọn and the evidence panel, not in a paragraph.
            if cleaned.startswith("•") or cleaned.endswith(":"):
                continue
            lines.append(cleaned)
    return _dedupe(lines)


def _structure_bullets(subs) -> list[str]:
    """The bulleted structural detail the engine emitted inside layer B, humanised."""
    out: list[str] = []
    for sub in subs:
        for text in sub.interpretation_lines_vi:
            cleaned = _clean(text)
            if cleaned.startswith("•"):
                out.append(cleaned.lstrip("• ").strip())
    return _dedupe(out)


#: §1.4 reads **top-down**, and this table is what makes it do so.
#:
#: The order used to be an accident. :func:`composition.CompositionContext.claims_for` sorts by
#: ``(kind, text_vi, claim_id)`` — alphabetically by the internal ontology enum name — so
#: ``DESCRIPTIVE_CONFIGURATION`` led every chart ever produced, purely because ``D`` sorts before
#: ``F``, ``P``, ``S`` and ``V``. A reader met "Kình Dương – Đà La tạo thế giáp tại cung Thiên Di"
#: before anything had told them what the chart is built out of.
#:
#: The three tiers are the reading hierarchy, not a ranking of importance within a tier:
#:
#: 1. **the chart's major architecture** — which chính tinh systems hold the load-bearing seats;
#: 2. **local structures the product is allowed to recognise** — named patterns first, then the
#:    palace states, then the descriptive geometries that carry no name in any source;
#: 3. **modifiers** — the branch-level restatement of a flank, and Tuần/Triệt.
#:
#: Sorting is **stable**, so within a tier the existing claim order is preserved exactly. This
#: changes what leads 1.4; it does not reorder anything inside a tier and it removes nothing.
TIER_ARCHITECTURE = 0
TIER_STRUCTURE = 1
TIER_MODIFIER = 2

#: The heading the placement facts sit under once they stop being the section's opening. They are
#: still 1.4's evidence and still shown in full — see :func:`_pattern_overview` — but a reader who
#: wants the reading should not have to walk an inventory to reach it.
ARCHITECTURE_EVIDENCE_TITLE = "Cơ sở kiến trúc"

_STRUCTURE_TIER: dict[str, tuple[int, int]] = {
    # kind -> (tier, rank within tier)
    "PATTERN": (TIER_STRUCTURE, 0),
    "STAR_FAMILY": (TIER_STRUCTURE, 1),
    "PALACE_STATE": (TIER_STRUCTURE, 2),
    "DESCRIPTIVE_CONFIGURATION": (TIER_STRUCTURE, 3),
    "FLANKED_BRANCH": (TIER_MODIFIER, 0),
    "VOID_POSITION": (TIER_MODIFIER, 1),
}


def _structure_claims(claims) -> list:
    """The claims 1.4 is built from, deduplicated by the clause they render as.

    Split out of :func:`_structures` so the same selection feeds both the short list and the
    explained one. Two functions choosing which structures count would eventually choose
    differently, and the reader would get an explanation for a structure that is not on the list —
    or, worse, a structure with no explanation beside five that have one.

    §23: a flank the engine also approved *by branch* is the same configuration written twice, so
    Level 2 renders it once. The dropped clause is a duplicate **representation**, not a duplicate
    meaning — both spellings stay in ``trace.claimIds``, which is where an audit looks — and the
    surviving line names the identical stars, geometry and place. Left in, 1.4 showed six lines for
    three structures and the reader had no way to tell that half the section was an echo.

    Then ordered by :data:`_STRUCTURE_TIER`, so the section reads general-before-local rather than in
    alphabetical-enum order. The sort is stable, so it re-tiers the list without disturbing it, and
    it runs **after** the §23 suppression: de-duplicating and then ranking keeps the two decisions
    independent, where ranking first would leave the tier of a line that is about to be dropped
    deciding where its survivor sits.
    """
    kept: list = []
    seen: set[str] = set()
    for claim in claims:
        if claim.kind not in _STRUCTURE_TIER:
            continue
        head = _clean(claim.text_vi).split(" — ")[0].strip()
        if not head or head in seen:
            continue
        seen.add(head)
        kept.append(claim)

    flank_index = structure_gloss.palace_flank_index(
        (c.kind, _clean(c.text_vi).split(" — ")[0].strip()) for c in kept)
    surviving = [c for c in kept
                 if not structure_gloss.restates_palace_flank(
                     c.kind, _clean(c.text_vi).split(" — ")[0].strip(), flank_index)]
    return sorted(surviving, key=lambda c: _STRUCTURE_TIER.get(c.kind, (TIER_MODIFIER, 9)))


def restated_structures(claims) -> list[dict]:
    """The §23 duplicates that Level 2 suppressed, for the audit artifact.

    Reported rather than silently dropped: "we render this once" and "we lost one" look identical
    from the outside, and only one of them is correct.
    """
    kept: list = []
    seen: set[str] = set()
    for claim in claims:
        if claim.kind not in _STRUCTURE_TIER:
            continue
        head = _clean(claim.text_vi).split(" — ")[0].strip()
        if not head or head in seen:
            continue
        seen.add(head)
        kept.append(claim)
    flank_index = structure_gloss.palace_flank_index(
        (c.kind, _clean(c.text_vi).split(" — ")[0].strip()) for c in kept)
    out: list[dict] = []
    for claim in kept:
        head = _clean(claim.text_vi).split(" — ")[0].strip()
        palace = structure_gloss.restates_palace_flank(claim.kind, head, flank_index)
        if palace:
            out.append({"claimId": getattr(claim, "claim_id", ""), "text": head,
                        "restatesPalace": palace})
    return out


def _structures(claims) -> list[str]:
    return [_clean(c.text_vi).split(" — ")[0].strip() for c in _structure_claims(claims)]


def _structure_entries(claims) -> list[dict]:
    """Each structure with the one sentence that says what its shape means.

    ``line`` is the joined paragraph rather than something a consumer assembles, so the page, the
    payload and the PDF cannot end up joining the two halves differently — and so the sentence a
    reader actually sees exists in this read model, where the "nothing is composed downstream"
    audits can find it.
    """
    out: list[dict] = []
    structures = [(claim.kind, _clean(claim.text_vi).split(" — ")[0].strip())
                  for claim in _structure_claims(claims)]
    by_branch = structure_gloss.palace_by_branch(structures)
    for kind, text in structures:
        meaning = structure_gloss.gloss(kind, text, by_branch)
        out.append({"text": text, "meaning": meaning,
                    "line": structure_gloss.line(text, meaning)})
    return out


def _licensed_lines(claims) -> list[str]:
    """The approved **interpretation- and synthesis-class** claims this topic may assert.

    §5 and §19 both turn on this list, and it is deliberately derived from
    :func:`claims.claim_class` and :func:`claims.interpretation_publishable` rather than from reading
    the Vietnamese. "Does this section have a reading?" is a question about claim class and source
    provenance, and answering it from prose is how a presentation layer starts inventing doctrine it
    does not have.

    On the current ruleset this returns ``[]`` for every topic, and that is the finding, not a bug:
    all 576 approved claims are fact-class. §7 is explicit that the correct response is a clean
    structural reading rather than a manufactured one.
    """
    out: list[str] = []
    for claim in claims:
        if claims_mod.claim_class(claim) == claims_mod.CLASS_FACT:
            continue
        ok, _reason = claims_mod.interpretation_publishable(claim)
        if not ok:
            continue
        text = _clean(getattr(claim, "text_vi", ""))
        if text:
            out.append(text)
    return _dedupe(out)


def _prose_split(subs) -> tuple[list[str], list[str]]:
    """``(user_facing, method_only)`` for this section's approved prose, a sentence at a time."""
    return user_copy.partition(_approved_prose(subs))


def _not_already_said(candidates: list[str], said: list[str]) -> list[str]:
    """Drop a candidate that repeats something already on the card.

    ``_approved_prose`` reads a subsection's ``interpretation_lines_vi``, and those lines are now
    built *from* the interpretation claims — so the same reading arrives twice: once whole via
    :func:`_licensed_lines`, and once sentence-split via the prose. ``_dedupe`` cannot see it,
    because the two strings differ: one is the full paragraph and the other is its first sentence.

    Prefix containment is the right test rather than equality, and it is asymmetric on purpose: a
    prose sentence that is contained in a licensed line is a fragment of it and adds nothing, while
    a licensed line that happens to contain a shorter prose sentence is still the fuller statement
    and is the one to keep.
    """
    out: list[str] = []
    for text in candidates:
        stripped = _clean(text)
        if any(stripped and stripped in existing for existing in said):
            continue
        out.append(text)
    return out


def _axis(subs) -> str:
    """§8's structural reading: which axis of the chart this section is read on.

    Palace names are Tử Vi vocabulary, not engine vocabulary (§18), so naming them is reading rather
    than methodology. What is dropped is everything countable around them.
    """
    palaces = _relevant_palaces(subs)
    if not palaces:
        return ""
    return "Trên lá số của bạn, phần này nổi rõ ở trục " + " – ".join(palaces[:3]) + "."


def _pointer(subs) -> str:
    return POINTER_WITH_PALACES if _relevant_palaces(subs) else POINTER_PLAIN


def _lead_sentence(text: str) -> str:
    """The one sentence of an approved paragraph that can stand as a card's lead.

    A product interpretation line is written as *trạng thái, then luận giải* — "Thiên Phủ thủ Mệnh.
    Cấu trúc này cho thấy…" — so sentence one is often a label, not a statement about the reader.
    :func:`_takeaway` has always applied that rule to a licensed line; this is the same rule, named,
    so the role split can reuse it instead of growing a second answer to the same question.
    """
    sentences = _sentences(text or "")
    if not sentences:
        return text or ""
    if len(sentences) > 1 and len(sentences[0]) <= 40:
        return sentences[1]
    return sentences[0]


def _takeaway(topic: TopicDef, subs, claims) -> str:
    """§11 — one sentence, **only if a licensed interpretation supports it.**

    The version this replaced always produced a sentence, and with a fact-only ruleset the only
    sentence it could honestly produce was about the pipeline: *"Sự nghiệp được đọc từ cung Mệnh,
    Quan Lộc và Nô Bộc (cùng 2 cung nữa), dựa trên 55 dữ kiện đã duyệt."* That is a correct
    description of how the report was built and it is not a takeaway about the reader, so §11 asks
    for nothing rather than for that. Returning ``""`` is the honest answer while the ruleset is
    fact-only, and the moment an interpretation claim is licensed this starts returning it with no
    further change here.

    **The first sentence is not always the takeaway.** A product interpretation claim is written as
    *trạng thái, then luận giải* — "Âm Nữ — Âm Dương Thuận Lý. Cấu trúc này cho thấy…" — so taking
    sentence one gives a label where a reader expected a statement about themselves. When the
    opening sentence is short enough to be a label and something follows it, the something is the
    takeaway.
    """
    licensed = _licensed_lines(claims)
    if not licensed:
        return ""
    return _lead_sentence(licensed[0])


def _overview(topic: TopicDef, subs, claims, *, pointer: bool = True,
              skip_licensed: bool = False) -> list[str]:
    """§11's READING block: licensed interpretation first, otherwise a short structural reading.

    What changed, and why it is a composition change rather than a rewrite. The previous version
    printed three paragraphs: the engine's approved explanation, a star-and-structure inventory, and
    a sentence about the dependency frame selecting fifteen context facts. The first was good, the
    second was a list, and the third was pipeline mechanics. §4 does not ask for any of them to be
    deleted — it asks for the last two to be **somewhere else**, and :func:`_evidence_block` is
    where they now are.

    So the shape here is §8's, exactly: what this section is about, which axis of the chart it is
    read on, and a promise about where the detail went. The star inventory is not lost by moving it;
    level 3 already lists every star claim under *Sao an tại cung*, in full, with nothing truncated.

    ``skip_licensed`` is set when the card also renders a **Luận giải** block, which carries the same
    licensed lines. Printing them in both places put the identical paragraph twice on one screen, a
    few centimetres apart — §48 is explicit that one fact should not have its full explanation
    repeated in a single view, and two copies of a reading read as a bug rather than as emphasis.
    """
    paragraphs: list[str] = []

    licensed = _licensed_lines(claims)
    if not skip_licensed:
        paragraphs.extend(licensed[:2])

    user_prose, _method = _prose_split(subs)
    already = paragraphs + (licensed if skip_licensed else [])
    paragraphs.extend(_not_already_said(user_prose, already)[:2])

    axis = _axis(subs)
    if axis:
        paragraphs.append(axis)

    if not paragraphs:
        # §30/§67 — never an empty card. A section with nothing else to say still says what it is.
        paragraphs.append(topic.lede)

    paragraphs = _dedupe(paragraphs)[:3]
    if pointer:
        paragraphs.append(_pointer(subs))
    return paragraphs


def _noi_gon(topic: TopicDef, subs, claims, *, structure: tuple[str, ...] = ()) -> list[str]:
    """§12 — the least technical content in the section, not the densest.

    The bar §12 sets is a question: *what should I remember?* Measured against it the previous
    version failed on every card. "Các sao được tính đến: Hồng Loan, Thiên Hình, Thiên Phủ và Thiên
    Tướng." is an inventory, "Phần này dựa trên 55 dữ kiện đã duyệt của lá số." is a row count, and
    a reader remembers neither. Both are still available, one tap down, where a reader who wants
    them is looking for them.

    So the order of preference is licensed interpretation, then whatever plain structural line the
    section itself offers — and **two bullets, not four**, while the ruleset is fact-only. §12 says
    so outright, and it is right: four technical bullets do not become a summary by being short.

    Two candidates that survived the first pass have since been removed, because §12's prohibition
    list names them in as many words:

    * *"Trọng tâm của phần này nằm ở cung Mệnh, Quan Lộc và Nô Bộc."* is a **palace mapping**. It is
      also already the second sentence of the reading directly above it, so it was answering "what
      should I remember?" with a repeat of what the reader had just read.
    * *"Trên lá số có cấu trúc Kình Dương – Đà La tạo thế giáp tại cung Thiên Di (Ngọ) và Địa Không –
      Địa Kiếp tạo thế giáp tại cung Nô Bộc (Tỵ)."* is a **raw star inventory** — the densest string
      on the card, in the block that is meant to be the plainest.

    Which leaves nothing, on every topic, while no interpretation is licensed — and that is the
    honest outcome rather than a hole to fill. §7 forbids manufacturing a pseudo-reading, and a
    softened restatement of the same disclaimer under fourteen headings is the repetition §9 asks to
    remove. The centralised notice and the section's own *Đang đọc ở mức cấu trúc* status already
    tell the reader why the block is absent, and it fills itself the moment doctrine licenses a
    conclusion.

    **The screen is now mechanical, and it is applied here too.** Removing the two candidates above
    by hand fixed the cards that had them; it did not stop the next one arriving. The *Nền tảng lá
    số* card was still opening its plainest block with *"Bệnh tại Nô Bộc. Ở cung đang xét, đây là
    nhịp cần chăm…"* — a state label and a scope phrase, exactly the two shapes §11 names — because
    a licensed line reaches this function whatever it happens to say.
    :func:`user_copy.is_noi_gon_ready` is that list expressed as a test, so the block cannot
    reacquire the problem, and the cap is §11's own two rather than four.
    """
    licensed = _licensed_lines(claims)
    if licensed:
        bullets: list[str] = []
        for line in licensed:
            first = _sentences(line)
            candidate = first[0] if first else line
            if user_copy.is_noi_gon_ready(candidate):
                bullets.append(candidate)
        if bullets:
            return _dedupe(bullets)[:2]

    # A period's own structural line ("Điền Trạch (cung chính của giai đoạn)") is passed in by the
    # caller and is kept: §13 asks for the areas a period activates to stay in the default view.
    bullets = [b for b in structure if b and user_copy.is_user_facing(b)]
    return _dedupe(bullets)[:2]


def _bazi_block(subs) -> tuple[dict, list[str]]:
    """§15 — one compact convention, and ``(block, moved)`` so nothing is destroyed.

    While the two systems are only shown side by side there is exactly one thing to say about that,
    and the previous version said it at paragraph length under every heading: *"Dữ kiện Bát Tự dưới
    đây được chọn theo đúng miền mà khung phụ thuộc khai cho chủ đề này; bộ quy tắc hiện chưa có quy
    tắc liên hệ hai hệ…"*. That is a description of the selection frame and of the ruleset's state —
    correspondence architecture, which §15 says not to explain repeatedly — wrapped around a
    genuinely useful fact.

    So a section with **no licensed correspondence** carries :data:`BAZI_COMPACT_NOTE` and a way in,
    and its selected Bát Tự lines and the long note go down to level 3 with everything else. A
    section that ever gains a real correspondence keeps its lines here, because then the two systems
    are saying something jointly and that is a reading.
    """
    lines: list[str] = []
    note = ""
    verdict = ""
    for sub in subs:
        if sub.cross_check is None:
            continue
        verdict = verdict or sub.cross_check.verdict
        for text_vi in sub.cross_check.bazi_lines_vi:
            lines.append(_clean(text_vi))
        if not note and sub.cross_check.note_vi:
            note = _clean(sub.cross_check.note_vi)
    lines = _fold_repeated_prefix(_dedupe(lines))[:3]

    merged = bool(verdict) and verdict != rel_no_correspondence()
    if merged:
        return {
            "title": "Đối chiếu Bát Tự",
            "lines": lines,
            "note": note or BAZI_COMPACT_NOTE,
            "verdictLabel": vocab.CROSS_CHECK_LABELS.get(verdict, ""),
            "moreLabel": "Xem chi tiết Bát Tự →",
        }, []

    moved = list(lines)
    if note:
        moved.append(note)
    return {
        "title": "Đối chiếu Bát Tự",
        "lines": [],
        "note": BAZI_COMPACT_NOTE,
        "verdictLabel": "",
        "moreLabel": "Xem chi tiết Bát Tự →",
    }, moved


def rel_no_correspondence() -> str:
    """The engine's "not merged" verdict id. Read from the engine, never spelled out here."""
    from . import relevance as rel  # noqa: PLC0415 — module-level import would be a cycle.

    return rel.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE


def _fold_repeated_prefix(lines: list[str]) -> list[str]:
    """Merge ``A: x.`` / ``A: y.`` / ``A: z.`` into ``A: x, y và z.`` Never drops an item."""
    groups: dict[str, list[str]] = {}
    order: list[str] = []
    passthrough: list[str] = []
    for line in lines:
        head, sep, tail = line.rpartition(": ")
        if not sep or not head or len(tail) > 40:
            passthrough.append(line)
            continue
        if head not in groups:
            order.append(head)
            groups[head] = []
        groups[head].append(tail.rstrip("."))
    folded = [f"{head}: {_join_vi(groups[head], limit=len(groups[head]))}."
              if len(groups[head]) > 1 else f"{head}: {groups[head][0]}."
              for head in order]
    return folded + passthrough


def _status_note(subs) -> str:
    """§9 — a subtle status, because the explanation itself is given once at the top.

    "Phần này hiện được trình bày chủ yếu từ cấu trúc lá số." was already short, and printed under
    fourteen sections it was still fourteen disclaimers. The explanation now lives once in
    :data:`CENTRAL_FACT_ONLY_NOTICE`; what is left here is the marker that says *this section is one
    of those*, which is the only per-section information there ever was.
    """
    statuses = {sub.interpretation_status for sub in subs}
    if statuses and statuses <= {composition.INTERPRETATION_FACT_ONLY}:
        return STATUS_STRUCTURAL
    if composition.INTERPRETATION_FACT_ONLY in statuses:
        return STATUS_PARTLY_STRUCTURAL
    return ""


def _activated(subs) -> tuple[list[str], list[str]]:
    """``(areas, moved)`` — the palaces a period touches, and everything that is not a palace.

    §13 keeps "areas structurally activated" in the default decade view, and §14 says the annual
    view must not teach the reader the internal NATAL / DECADE / ANNUAL distinction. Those two
    survive together only if "area" means what it says. The decade section emits *"Điền Trạch (cung
    chính của giai đoạn)"* — a palace, an area, kept. The annual section emits *"Lưu niên (thời điểm
    / kích hoạt): năm 2026, lớp lưu niên 2026"* — a roster of which layer plays which role, which is
    precisely the lecture §14 names, and which is also already said plainly by the card's own decade
    context line.

    The test is therefore "does this bullet name a palace", read from the engine's palace table, and
    not a phrase list. A phrase list would have to be rewritten every time the engine reworded a
    bullet, and would fail open.
    """
    palace_names = tuple(synthesis.PALACE_NAMES_BY_CODE.values())
    kept: list[str] = []
    moved: list[str] = []
    for bullet in _structure_bullets(subs):
        names_palace = any(name and name in bullet for name in palace_names)
        (kept if names_palace and user_copy.is_user_facing(bullet) else moved).append(bullet)
    return kept, moved


def _evidence_block(topic_title: str, subs, claims, *,
                    method_notes: tuple[str, ...] | list[str] = (),
                    deferred: tuple[str, ...] | list[str] = ()) -> dict:
    """§12/§37 — level 3: complete enough to see why the section chose its facts, with no raw ids.

    Three halves now, because the reading makes three different promises. ``facets`` is the palace
    formula's completeness record — proof that each step was *checked*, including the steps that
    found nothing. ``groups`` is the evidence itself, bucketed by the claim kind the engine already
    stamped. ``method`` is the third, and it is what makes §4 truthful: every sentence
    :func:`user_copy.partition` routes out of levels 1 and 2 arrives here verbatim.

    ``deferred`` is the fourth and the newest, and it is what makes §5's *"move the rest to
    evidence"* a promise rather than a deletion. Level 2 now presents one theme and its shadow; the
    approved interpretations that lost the selection are true, were fired by this chart, and are
    listed here under **Các yếu tố bổ sung** in their own words. Without it, "focus the narrative"
    and "throw away five approved readings" would be the same change.
    """
    facet_groups: list[dict] = []
    index: dict[str, dict] = {}
    for sub in subs:
        for key, state in sub.facets_checked.items():
            palace_code, _, facet_id = key.rpartition(".")
            label = vocab.facet_label(facet_id)
            if not label:
                continue
            palace = synthesis.PALACE_NAMES_BY_CODE.get(palace_code, "")
            scope = f"cung {palace}" if palace else "Các bước đã kiểm"
            group = index.get(scope)
            if group is None:
                group = {"scope": scope, "items": []}
                index[scope] = group
                facet_groups.append(group)
            group["items"].append({
                "facet": label,
                "state": vocab.facet_state(state) or "đã kiểm",
            })

    buckets: dict[str, list[str]] = {}
    for claim in claims:
        buckets.setdefault(vocab.kind_group(claim.kind), []).append(_clean(claim.text_vi))

    groups = []
    for title in vocab.kind_group_order():
        lines = _dedupe(buckets.get(title, []))
        if lines:
            groups.append({"title": title, "lines": lines})

    summaries = [_clean(sub.summary.text_vi) for sub in subs if sub.summary]
    notes = _dedupe([n for n in list(method_notes) + summaries if n])
    deferred_lines = _dedupe([_clean(d) for d in list(deferred) if d])

    return {
        "topicTitle": topic_title,
        "title": f"Cơ sở luận giải — {topic_title}",
        "intro": ("Đây là các dữ kiện lá số mà phần trên dựa vào, cùng những bước đã được kiểm. "
                  "Bạn không cần đọc phần này để hiểu nội dung ở trên."),
        "facetsTitle": "Các bước đã kiểm",
        "facets": facet_groups,
        "groups": groups,
        "deferredTitle": "Các yếu tố bổ sung",
        "deferredIntro": ("Những luận giải đã duyệt khác của lá số cho phần này. Chúng đúng nhưng "
                          "không thuộc trục chính ở trên, nên được để ở đây."),
        "deferred": deferred_lines,
        "methodTitle": "Phương pháp & giới hạn của mục này",
        "method": notes,
    }


def _tile(topic: TopicDef, subs, claims) -> dict:
    """§10 — the level-1 card face: what the topic is for, and one approved highlight if there is one.

    The previous face carried two more lines: which palaces the topic reads, and *"55 dữ kiện đã
    duyệt"*. §3 rules both out — a card in a chooser is answering "is this worth opening?", and a
    row count is not an answer to it. §10 allows a highlight instead, and only *"IF available"*: with
    no licensed interpretation there is nothing to highlight, and the card is the topic's purpose and
    its CTA, which is a perfectly good card.
    """
    licensed = _licensed_lines(claims)
    highlight = ""
    if licensed:
        first = _sentences(licensed[0])
        highlight = first[0] if first else licensed[0]
    return {"purpose": topic.lede, "highlight": highlight}


def _product_blocks(topic: TopicDef, chart: dict, claims) -> tuple[dict, dict]:
    """§31's reader blocks for one card, composed by :mod:`topic_narrative`, plus the trace.

    The claim ids are resolved from the card's own claim list rather than recomputed, so a block can
    only be built out of something the card is actually carrying — a synthesis that cited a rule
    this card never adopted would be a reading assembled behind the presentation layer's back.

    What changed here is *which* synthesis fills the blocks. :func:`product_synthesis.synthesize_topic`
    answers "what may this topic say?" and its answer was shipped whole: six strengths, four
    challenges and four lines of advice, deduplicated from every rule that fired and ordered by
    nothing a reader can feel. :func:`topic_narrative.plan_topic` answers "what matters most here?"
    first, and the blocks are the selected theme's two sides. The unselected material is not lost —
    it arrives in the evidence block under *Các yếu tố bổ sung* (see :func:`_evidence_block`).
    """
    if not topic.product_topic:
        return {}, {}
    by_rule: dict[str, tuple[str, ...]] = {}
    for claim in claims:
        rule_id = getattr(claim, "rule_id", "")
        if rule_id:
            by_rule.setdefault(rule_id, ())
            by_rule[rule_id] = by_rule[rule_id] + (claim.claim_id,)
    plan = topic_narrative.plan_topic(chart, topic.product_topic, by_rule)
    if plan.is_empty:
        return {}, {}
    blocks = {
        "luan_giai": list(plan.explanation),
        "mat_thuan": list(plan.strengths),
        "diem_can_luu_y": list(plan.challenges),
        "thuc_hanh": list(plan.practical_expression),
        "summary": plan.thesis,
        "summary_lines": list(plan.summary_bullets),
        "bazi_line": plan.bazi_crosscheck.get("line", ""),
        "bazi_verdict": plan.bazi_crosscheck.get("verdict", ""),
        "deferred": list(plan.deferred_strengths) + list(plan.deferred_challenges),
        "scope_conditions": list(plan.scope_conditions),
    }
    trace = {
        "productTopic": topic.product_topic,
        "primaryTheme": plan.primary_theme,
        "secondaryTheme": plan.secondary_theme_optional,
        "primaryClaimIds": list(plan.primary_claim_ids),
        "secondaryClaimIds": list(plan.secondary_claim_ids),
        "supportingClaimIds": list(plan.supporting_claim_ids),
        "deferredToEvidenceClaimIds": list(plan.deferred_to_evidence_claim_ids),
        "productRuleIds": list(plan.primary_rule_ids) + list(plan.secondary_rule_ids),
        "productClaimIds": list(plan.primary_claim_ids) + list(plan.secondary_claim_ids),
        "deferredRuleIds": list(plan.deferred_rule_ids),
        "genericReadingRisk": plan.generic_reading_risk,
        "crossCheckVerdict": plan.bazi_crosscheck.get("verdict", ""),
        "crossCheckBaziRuleIds": list(plan.bazi_crosscheck.get("baziRuleIds", [])),
        "narrativePolicyRef": plan.policy_ref,
    }
    return blocks, trace


def _role_deferred(topic: TopicDef, blocks: dict) -> list[str]:
    """What :func:`_apply_role` takes off a portrait card, so level 3 still carries it.

    The portrait shows one strength and one watch-out. The rest were selected by the product policy
    for this chart and are not the detail card's material either — they belong to the same topic —
    so they go where every other set-aside line goes: *Các yếu tố bổ sung*. Dropping them outright
    would make the role split lossy, which is the one thing it must not be.
    """
    if not blocks or topic.role != ROLE_PORTRAIT:
        return []
    return list(blocks.get("mat_thuan", [])[1:]) + list(blocks.get("diem_can_luu_y", [])[1:])


def _apply_role(topic: TopicDef, blocks: dict) -> dict:
    """Split one approved synthesis between a portrait card and a detail card (:attr:`TopicDef.role`).

    Nothing here composes, rewrites or reorders a sentence — every line it keeps is the same line
    :func:`_product_blocks` produced, and every line it drops is still rendered, on the other card
    or (for the strengths and challenges beyond the first) in the same card's evidence block. That
    matters more than it looks: a "deduplication" that paraphrased one of the two cards would be the
    presentation layer inventing astrology to satisfy a layout rule.

    The division is the one the two questions already imply. *Bạn là ai* asks "what kind of person
    is this, broadly?", which the thesis answers in one sentence; *Tính cách & năng lực* asks "how
    do they think, decide and work?", which is precisely the explanation, the practical expression
    and the full strength/challenge pair. So the portrait keeps the thesis and one of each, and the
    detail keeps everything else and leads with its own first explanation line.
    """
    if not blocks or not topic.role:
        return blocks
    out = dict(blocks)
    if topic.role == ROLE_PORTRAIT:
        # The portrait's reading body comes from its *own* section — Mệnh, Thân and Phúc Đức — which
        # ``_overview`` supplies once ``luan_giai`` is empty (see its ``skip_licensed`` argument).
        # That is what makes this card a synthesis of the three rather than a second personality
        # analysis: it leads with the broad thesis and then says what the chart's core actually is.
        out["luan_giai"] = []
        out["thuc_hanh"] = []
        out["summary_lines"] = []
        out["mat_thuan"] = list(blocks.get("mat_thuan", []))[:1]
        out["diem_can_luu_y"] = list(blocks.get("diem_can_luu_y", []))[:1]
    elif topic.role == ROLE_DETAIL:
        # Promote the first explanation line to the card's own lead. It is a sentence this card
        # already renders, so nothing new is said and nothing is lost — ``cards.collapse`` tracks
        # what it has already used, so the promoted line is not then repeated as the first line of
        # the short reading. Falling back to the thesis when there is no explanation is deliberate:
        # a card with a lead is better than a card without one, and an identical lead on a chart
        # that produced no detail is an honest tie rather than a manufactured difference.
        explanation = [line for line in blocks.get("luan_giai", []) if line]
        if explanation:
            out["summary"] = _lead_sentence(explanation[0])
    return out


def _build_card(topic: TopicDef, report: dict, ctx) -> tuple[TopicCard, dict]:
    section, subs = _subsections(report, topic.section_id, topic.subsections)
    claims = _claims(ctx, subs)
    _user_prose, method_prose = _prose_split(subs)
    bazi, bazi_moved = _bazi_block(subs)
    structures = _structures(claims)
    blocks, product_trace = _product_blocks(topic, ctx.chart, claims)
    # The evidence block is built from the *whole* plan, before the role narrows it, so a strength
    # the portrait does not show is still one tap away rather than deleted.
    evidence = _evidence_block(topic.title, subs, claims,
                               method_notes=method_prose + bazi_moved
                               + list(blocks.get("scope_conditions", [])),
                               deferred=(list(blocks.get("deferred", ()))
                                         + _role_deferred(topic, blocks)))
    blocks = _apply_role(topic, blocks)
    # §21 — one compact sentence, whichever verdict came back. The block this replaced appended every
    # Bát Tự reading line *and* the verdict *and* its explanation, which on a REINFORCES verdict is a
    # second mini-reading making the point the Tử Vi side had just made at length.
    if blocks.get("bazi_line"):
        bazi = dict(bazi)
        bazi["note"] = blocks["bazi_line"]
        bazi["lines"] = []
    noi_gon = list(blocks.get("summary_lines") or []) or _noi_gon(topic, subs, claims)
    return TopicCard(
        topic_id=topic.topic_id,
        title=topic.title,
        kicker=topic.lede,
        takeaway=(blocks.get("summary") or _takeaway(topic, subs, claims)),
        tile=_tile(topic, subs, claims),
        overview=_overview(topic, subs, claims, skip_licensed=bool(blocks.get("luan_giai"))),
        luan_giai=blocks.get("luan_giai", []),
        mat_thuan=blocks.get("mat_thuan", []),
        diem_can_luu_y=blocks.get("diem_can_luu_y", []),
        thuc_hanh=blocks.get("thuc_hanh", []),
        highlight=(structures[0] if structures else ""),
        noi_gon=noi_gon,
        bazi=bazi,
        status_note=_status_note(subs),
        evidence_available=bool(evidence["groups"] or evidence["facets"]),
        evidence_count=len(evidence["groups"]),
        related=[
            {"id": rid, "label": f"Liên quan: Xem thêm {TOPICS_BY_ID[rid].title} →"}
            for rid in topic.related if rid in TOPICS_BY_ID
        ],
        trace={
            "claimIds": [c.claim_id for c in claims],
            "sourceSectionId": section.section_id,
            "sourceRefs": [s.number for s in subs],
            "evidenceAvailable": bool(evidence["groups"]),
            # §4 — what left levels 1–2 on this card, so the move is auditable rather than asserted.
            "movedToLevel3": len(method_prose) + len(bazi_moved),
            **product_trace,
        },
    ), evidence


def _identity(chart: dict, decades, current, year: int) -> dict:
    """§5 — the first screen's header. Chart display strings only; nothing is computed here."""
    lunar = chart.get("lunar") or {}
    gender = (chart.get("gender") or "").strip()
    facts = [
        {"label": "Mệnh tại", "value": _display(chart.get("menh"), "branchName", "name")},
        {"label": "Thân tại", "value": _display(chart.get("than"), "branchName", "name")},
        {"label": "Bản mệnh", "value": _display(chart.get("banMenh"), "name")},
        {"label": "Cục", "value": _display(chart.get("cucName") or chart.get("cuc"))},
    ]
    lunar_line = ""
    lunar_date = ""
    if lunar.get("day") and lunar.get("month") and lunar.get("year"):
        stamp = (f"{lunar['day']}/{lunar['month']}"
                 + (" (nhuận)" if lunar.get("leap") else "")
                 + f"/{lunar['year']}")
        year_name = f", năm {lunar['yearName']}" if lunar.get("yearName") else ""
        lunar_date = stamp + year_name
        lunar_line = f"Ngày {stamp} âm lịch" + year_name
    # The solar date the reader actually gave us, recovered from the lunar date the chart is cast
    # from. The chart carries only the lunar date — tử vi is cast from it and nothing downstream
    # needed the Gregorian one — so rather than thread the form's input through the engine (which
    # would change the chart dict, and with it every cache key and golden fixture for a display
    # string), it is inverted through the converter that produced it. That also makes the two lines
    # agree by construction: see ``lunar.lunar_to_solar``.
    solar_line = ""
    solar_date = ""
    solar = _solar_of(lunar)
    if solar is not None:
        solar_date = f"{solar.day:02d}/{solar.month:02d}/{solar.year}"
        solar_line = f"Ngày {solar_date} dương lịch"
    return {
        "title": "Lá số của bạn",
        "genderLabel": "Nữ" if gender in ("nữ", "nu", "female") else "Nam",
        # Three shapes for two dates, because the two places that render them want different things
        # and neither should be reformatting the other's string. ``*Line`` names its own calendar and
        # is for anywhere the date stands alone — the V1 header, the PDF, a single-line consumer.
        # ``*Date`` is bare, for a row whose *label* already says which calendar it is, so 0.1 does
        # not read "Ngày sinh (dương lịch): Ngày 06/05/1987 dương lịch".
        "birthLine": " · ".join([line for line in (solar_line, lunar_line) if line]),
        "solarLine": solar_line,
        "lunarLine": lunar_line,
        "solarDate": solar_date,
        "lunarDate": lunar_date,
        "hourLine": _display(chart.get("hourName")),
        "facts": [f for f in facts if f["value"]],
        "currentDecadeLabel": (
            f"{int(current.start_age)}–{int(current.end_age)} tuổi · "
            f"{current.start_year_inclusive}–{current.end_year_inclusive}" if current else ""
        ),
        "viewingYearLabel": str(year),
        "decadeCount": len(decades),
    }


def _solar_of(lunar: dict):
    """The Gregorian date behind a chart's lunar date, or ``None`` when it cannot be recovered.

    Never fatal: a reading whose birth line lost one of its two dates is a smaller reading, while a
    reading that raised on a date conversion is no reading at all.
    """
    try:
        return fr_lunar.lunar_to_solar(int(lunar["day"]), int(lunar["month"]), int(lunar["year"]),
                                       bool(lunar.get("leap")))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def _decade_timeline(report: dict, ctx, decades, current, year: int) -> tuple[dict, dict, dict]:
    """§18–§21, §50–§51 — timeline first, current decade expanded, the rest collapsed.

    Returns ``(timeline, current_detail, details_by_position)``.

    Two things changed here, and they are related:

    **The reading presents :data:`fate_reader.periods.READING_DECADE_LIMIT` đại vận, not all
    twelve.** The cap is applied to what is *presented*, never to what is computed: the engine still
    builds every decade, the audit document still carries all of them, and nothing under this module
    knows the limit exists. So a period that is not shown is absent from the reading, not missing
    from the chart.

    **Every presented decade gets its own reading, not only the current one.** It used to be that
    ``_period_blocks`` — the machinery that turns a period's activated palaces into an approved
    thesis — was run for the current decade and for nothing else, so eleven of the twelve carried a
    frame ("Giai đoạn X chạy trên cung Y") and a pointer where their luận giải belongs. That was
    defensible when a decade nobody is in was one tap behind a timeline tick; it is not what a reader
    tapping a tick is asking for, and it is the thing this change fixes. The blocks are deterministic
    — rule firings, no model call — so doing it for eight costs eight dictionary walks, not eight
    round trips.
    """
    section, subs = _subsections(report, cr.SECTION_DECADE, ())
    by_number = {sub.number: sub for sub in subs}
    entries: list[dict] = []
    current_detail: dict = {}
    details: dict[int, dict] = {}
    presented = periods.presented_decade_positions(decades, current)

    for index, period in enumerate(decades, start=1):
        sub = by_number.get(f"7.{index}")
        if sub is None:
            continue
        if index not in presented:
            continue
        claims = _claims(ctx, [sub])
        is_current = bool(current and period.index == current.index)
        areas, areas_moved = _activated([sub])
        focus = _join_vi(areas, limit=1, count_tail=False) or _join_vi(
            [p for p in _relevant_palaces([sub])], limit=2, count_tail=False)
        if not focus:
            focus = f"cung {period.label}" if period.label else ""
        entry = {
            "id": f"decade-{index}",
            "index": index,
            "ageLabel": f"{int(period.start_age)}–{int(period.end_age)}",
            "yearLabel": f"{period.start_year_inclusive}–{period.end_year_inclusive}",
            "isCurrent": is_current,
            "currentMark": "Hiện tại" if is_current else "",
            "focus": focus,
            "overview": _overview(
                TopicDef(f"decade-{index}",
                         f"Giai đoạn {int(period.start_age)}–{int(period.end_age)} tuổi",
                         "Bối cảnh của mười năm này trên lá số.",
                         cr.SECTION_DECADE, (f"7.{index}",)),
                [sub], claims, pointer=False)[:2],
            "trace": {"claimIds": [c.claim_id for c in claims],
                      "sourceSectionId": section.section_id, "sourceRefs": [sub.number]},
        }
        entries.append(entry)

        # One decade, read the one way — the current one differs by *label and badge*, not by
        # whether it was interpreted at all. Keeping a single construction here is what stops the
        # two drifting apart again: there is no branch in which a decade quietly gets less.
        title = ("Giai đoạn hiện tại" if is_current
                 else f"Đại vận {int(period.start_age)}–{int(period.end_age)} tuổi")
        topic = TopicDef("current-decade" if is_current else f"decade-{index}", title,
                         "Mười năm bạn đang ở trong, và những cung mà cấu trúc giai đoạn này "
                         "chạm tới." if is_current
                         else "Mười năm này trên lá số, và những cung mà cấu trúc giai đoạn này "
                              "chạm tới.",
                         cr.SECTION_DECADE, (f"7.{index}",))
        _user_prose, method_prose = _prose_split([sub])
        bazi, bazi_moved = _bazi_block([sub])
        period_blocks, period_trace = _period_blocks(
            ctx.chart, product_synthesis.PERIOD_DECADE, title, [sub], claims, areas,
            lead_palace=period.label)
        detail = {
            "id": "current-decade" if is_current else f"decade-{index}",
            "index": index,
            "isCurrent": is_current,
            "title": title,
            "ageLabel": f"{int(period.start_age)}–{int(period.end_age)} tuổi",
            "yearLabel": f"{period.start_year_inclusive}–{period.end_year_inclusive}",
            "takeaway": (period_blocks.get("summary")
                         or _takeaway(topic, [sub], claims)),
            "overview": _overview(topic, [sub], claims,
                                  skip_licensed=bool(period_blocks.get("luanGiai"))),
            "luanGiai": period_blocks.get("luanGiai", []),
            "matThuan": period_blocks.get("matThuan", []),
            "diemCanLuuY": period_blocks.get("diemCanLuuY", []),
            "thucHanh": period_blocks.get("thucHanh", []),
            "activatedTitle": "Các lĩnh vực được kích hoạt",
            "activated": areas,
            "noiGon": (list(period_blocks["summary_lines"])
                       if period_blocks.get("summary_lines")
                       else _noi_gon(topic, [sub], claims, structure=tuple(areas[:2]))),
            "bazi": bazi,
            "statusNote": _status_note([sub]),
            "evidenceLabel": "Xem cơ sở đại vận",
            # §13 — the layer mechanics and the ruleset's own limits, kept for level 3.
            "methodNotes": method_prose + areas_moved + bazi_moved,
            "trace": {"claimIds": [c.claim_id for c in claims],
                      "sourceSectionId": section.section_id, "sourceRefs": [sub.number],
                      **period_trace},
        }
        details[index] = detail
        if is_current:
            current_detail = detail

    timeline = {
        "id": "decades",
        "title": "Đại vận",
        "lede": "Các giai đoạn mười năm, giai đoạn hiện tại được mở sẵn.",
        "entries": entries,
        "currentIndex": current.index if current else 0,
        "openLabel": "Xem giai đoạn →",
        # How many đại vận the chart actually has, beside how many are presented. Carried rather
        # than recomputed so a sentence about the span can be truthful about both without the
        # presentation layer having to reach back to the engine — see
        # ``reading_v2.TPL_DECADE_SPAN_LIMITED``.
        "decadeCount": len(decades),
        "presentedCount": len(entries),
    }
    return timeline, current_detail, details


def _period_blocks(chart: dict, period_kind: str, label: str, subs, claims,
                   areas: list[str] | None = None,
                   lead_palace: str = "") -> tuple[dict, dict]:
    """§19/§20/§28/§29 — a period read from the natal meanings of the palaces it activates.

    The palaces come from the section's own activation record, so this never derives a period
    boundary, an age or a date: the engine decides *which* palaces a period touches, and the product
    policy supplies what those palaces mean. A period reading therefore cannot say anything the natal
    reading would not, which is precisely the constraint §29 puts on cross-layer synthesis.

    ``areas`` is the engine's activation list — ``"Điền Trạch (cung chính của giai đoạn)"`` — and the
    palace is the part before the parenthesis. :func:`_relevant_palaces` is the fallback and not the
    primary source, because it reads ``facets_checked``, which the palace sections fill and the
    period sections do not: asking it first returned an empty list for every period and made the
    whole block silently vanish.

    §19 asks a decade for a *period thesis* rather than a list of everything it activates, and that
    is the same problem the topics had one layer up: a decade touching four palaces produced four
    unrelated readings side by side. The activation list keeps its place — it is still rendered in
    full under **Các lĩnh vực được kích hoạt** — but it is no longer the reading.

    ``lead_palace`` is the period's own cung, and it is the *first* entry of ``areas`` because the
    engine writes it there as "X (cung chính của giai đoạn)". It is passed through to
    :func:`fate_reader.topic_narrative.plan_period`, which documents why a period read from an
    unordered palace set returns the same paragraph for every decade sharing a tam phương. Defaulting
    it to the activation list's own first palace keeps the caller from having to know that, and
    leaving it empty (the annual section, which has no governing cung) restores the previous
    behaviour exactly.
    """
    palaces = tuple(dict.fromkeys(
        area.split(" (", 1)[0].strip() for area in (areas or []) if area
    )) or tuple(_relevant_palaces(subs))
    palaces = tuple(p for p in palaces if p in product_interpretation.PALACE_NAMES)
    if not palaces:
        return {}, {}
    by_rule: dict[str, tuple[str, ...]] = {}
    for claim in claims:
        rule_id = getattr(claim, "rule_id", "")
        if rule_id:
            by_rule[rule_id] = by_rule.get(rule_id, ()) + (claim.claim_id,)
    plan = topic_narrative.plan_period(chart, period_kind, palaces, by_rule,
                                       lead_palace=lead_palace)
    if plan.is_empty:
        return {}, {}
    blocks = {
        "luanGiai": list(plan.explanation),
        "matThuan": list(plan.strengths),
        "diemCanLuuY": list(plan.challenges),
        "thucHanh": list(plan.practical_expression),
        "summary": plan.thesis,
        "summary_lines": list(plan.summary_bullets),
        "deferred": list(plan.deferred_strengths) + list(plan.deferred_challenges),
        "scope_conditions": list(plan.scope_conditions),
    }
    trace = {
        "productPeriodKind": period_kind,
        "primaryTheme": plan.primary_theme,
        "secondaryTheme": plan.secondary_theme_optional,
        "productRuleIds": list(plan.primary_rule_ids) + list(plan.secondary_rule_ids),
        "productClaimIds": list(plan.primary_claim_ids) + list(plan.secondary_claim_ids),
        "deferredToEvidenceClaimIds": list(plan.deferred_to_evidence_claim_ids),
        "deferredRuleIds": list(plan.deferred_rule_ids),
        "genericReadingRisk": plan.generic_reading_risk,
        "productPalaces": list(palaces),
        "narrativePolicyRef": plan.policy_ref,
    }
    return blocks, trace


def _annual_palaces(chart: dict) -> list[str]:
    """The natal palace the viewing year lands on, plus its tam hợp — read from the engine.

    The annual section does not publish an activation list the way the decade section does, so
    without this the year card had palaces to interpret on no chart at all and the whole §29 block
    disappeared silently. Both values come from ``luuNien`` and from the natal palace's own
    ``tamHopPalaces``; nothing here computes a position.
    """
    focus = ((chart.get("luuNien") or {}).get("focus") or {})
    name = str(focus.get("natalPalace") or "")
    if not name:
        return []
    out = [name]
    for palace in chart.get("palaces") or []:
        if str(palace.get("name") or "") != name:
            continue
        for entry in palace.get("tamHopPalaces") or []:
            label = str((entry or {}).get("palace") or "")
            if label and label not in out:
                out.append(label)
    return out


def _current_year(report: dict, ctx, current, year: int) -> dict:
    """§22/§14 — a prominent card for the viewing year, and no lecture about layers.

    The engine's annual section opens by teaching the reader the three-layer model: *"Ba lớp dưới
    đây được trình bày tách nhau: nguyên cục là cấu trúc nền, đại vận là bối cảnh, lưu niên là thời
    điểm."* The backend goes on enforcing exactly that; §14's point is that a reader looking up their
    year does not need to be taught the enforcement in order to read it. The card therefore shows the
    year, the decade it sits inside, whatever areas are named, and nothing about how the three layers
    relate — that whole explanation, unaltered, is one control away.
    """
    section, subs = _subsections(report, cr.SECTION_ANNUAL, ())
    if not subs:
        return {}
    sub = subs[0]
    claims = _claims(ctx, [sub])
    topic = TopicDef("current-year", f"Năm {year}", "Thời điểm đang xem trên lá số.",
                     cr.SECTION_ANNUAL, (sub.number,))
    decade_context = (
        f"Nằm trong giai đoạn {int(current.start_age)}–{int(current.end_age)} tuổi "
        f"({current.start_year_inclusive}–{current.end_year_inclusive})" if current else ""
    )
    areas, areas_moved = _activated([sub])
    _user_prose, method_prose = _prose_split([sub])
    bazi, bazi_moved = _bazi_block([sub])
    structure = tuple(areas[:2]) or ((f"Năm {year} {decade_context[0].lower()}{decade_context[1:]}.",)
                                     if decade_context else ())
    period_blocks, period_trace = _period_blocks(
        ctx.chart, product_synthesis.PERIOD_YEAR, f"Năm {year}", [sub], claims,
        areas or _annual_palaces(ctx.chart))
    noi_gon = (list(period_blocks["summary_lines"]) if period_blocks.get("summary_lines")
               else _noi_gon(topic, [sub], claims, structure=structure))
    return {
        "id": "current-year",
        "title": f"Năm {year}",
        "decadeContext": decade_context,
        "takeaway": (period_blocks.get("summary") or _takeaway(topic, [sub], claims)),
        "overview": _overview(topic, [sub], claims,
                              skip_licensed=bool(period_blocks.get("luanGiai"))),
        "luanGiai": period_blocks.get("luanGiai", []),
        "matThuan": period_blocks.get("matThuan", []),
        "diemCanLuuY": period_blocks.get("diemCanLuuY", []),
        "thucHanh": period_blocks.get("thucHanh", []),
        "activatedTitle": "Các lĩnh vực được kích hoạt",
        "activated": areas,
        "noiGon": noi_gon,
        "bazi": bazi,
        "statusNote": _status_note([sub]),
        "moreLabel": f"Xem chi tiết năm {year} →",
        "methodNotes": method_prose + areas_moved + bazi_moved,
        "trace": {"claimIds": [c.claim_id for c in claims],
                  "sourceSectionId": section.section_id, "sourceRefs": [sub.number],
                  **period_trace},
    }


def _core_profile(report: dict, ctx) -> dict:
    """§16 — Mệnh / Thân / Phúc Đức as three short blocks, not a star dump."""
    section, subs = _subsections(report, cr.SECTION_CORE_MENH_THAN_PHUC, ("3.1", "3.2", "3.3"))
    blocks = []
    for sub in subs:
        claims = _claims(ctx, [sub])
        topic = TopicDef(f"core-{sub.number}", _clean(sub.title_vi), "", section.section_id,
                         (sub.number,))
        blocks.append({
            "id": f"core-{sub.number.replace('.', '-')}",
            "title": _clean(sub.title_vi),
            "overview": _overview(topic, [sub], claims, pointer=False)[:2],
            "evidenceLabel": "Xem cơ sở →",
            "trace": {"claimIds": [c.claim_id for c in claims],
                      "sourceSectionId": section.section_id, "sourceRefs": [sub.number]},
        })
    return {"id": "core", "title": "Bạn là ai", "blocks": blocks}


def _foundation_compact(report: dict, ctx, chart: dict) -> dict:
    """§15 — the compact Nền lá số panel, with the technical expansion behind a control.

    The Âm/Dương and Mệnh–Cục rows are the *approved claims* of subsections 2.1 and 2.2, not a
    second reading of the chart: those two sentences are the whole content of those subsections, and
    paraphrasing them here would be a presentation layer quietly restating an astrological fact in
    its own words.
    """
    _, subs = _subsections(report, cr.SECTION_FOUNDATION, ())
    by_number = {sub.number: sub for sub in subs}

    def first_claim(number: str) -> str:
        sub = by_number.get(number)
        if sub is None:
            return ""
        for claim_id in sub.technical_claim_ids:
            claim = ctx.catalogue.by_semantic_id.get(claim_id)
            if claim is not None:
                return _clean(claim.text_vi)
        return ""

    rows = [
        {"label": "Âm / Dương", "value": first_claim("2.1")},
        {"label": "Mệnh – Cục", "value": first_claim("2.2")},
        {"label": "Bản mệnh", "value": _display(chart.get("banMenh"), "name")},
        {"label": "Cục", "value": _display(chart.get("cucName") or chart.get("cuc"))},
        {"label": "Mệnh", "value": _display(chart.get("menh"), "branchName", "name")},
        {"label": "Thân", "value": _display(chart.get("than"), "branchName", "name")},
    ]
    return {
        "id": "foundation-compact",
        "title": "Nền lá số",
        "rows": [r for r in rows if r["value"]],
        "expandLabel": "Xem nền tảng kỹ thuật →",
    }


def _pattern_overview(report: dict, ctx, chart: dict | None = None) -> dict:
    """§17 — natural wording only. Never an ontology type name.

    Reads as a **synthesis**, then as a list. The three tiers below the reading are unchanged and
    still ordered by :data:`_STRUCTURE_TIER`; what changed is that they no longer *open* the section.

    Why the order moved a second time
    =================================

    The first pass fixed an ordering accident: ``claims_for`` sorts by ``(kind, text_vi, claim_id)``,
    so ``DESCRIPTIVE_CONFIGURATION`` led every chart ever produced and a reader met "Kình Dương – Đà
    La tạo thế giáp tại cung Thiên Di" before anything said what the chart is built out of. Putting
    :mod:`architecture` in front of it was right and did not go far enough: the section still opened
    with an **inventory** — which stars hold Mệnh, which hold the trine, where each bộ reaches — and a
    reader finished 1.4 knowing where the stars are and not what the chart is *shaped like*.

    So the section now opens with :mod:`architecture_synthesis`, which answers the three questions
    the brief asks of 1.4 — what the big frame is, how its two sides interact, and where the main
    pull sits — and the placement lines move down to ``architecture``, where they are the **evidence
    for** that reading rather than the reading itself. Nothing was deleted: every sentence 1.4 used
    to open with is still in the payload, still in full, and still reachable.

    Four fields, because they answer four different questions:

    * ``synthesis`` — the reading, as prose, in ``reading``; the record it was derived from rides in
      ``trace`` where ids are allowed to live.
    * ``items`` / ``entries`` — the bare and the explained forms of the whole section in reading
      order, for the collapsed face and the opened body respectively. See :mod:`structure_gloss` for
      what an entry's sentence may say: geometry and place, never a verdict.
    * ``architecture`` — the placement facts, kept whole, now the bottom tier.

    The architecture tier and the synthesis are both additive, and each must fail alone. A chart
    whose synthesis cannot be built keeps its architecture lines, and a chart whose architecture
    cannot be read keeps the structures: 1.4 minus either is 1.4 as it shipped before that tier
    existed, which is the one degradation this section is allowed.
    """
    section, subs = _subsections(report, cr.SECTION_PATTERNS_AND_HIGHLIGHTS, ())
    claims = _claims(ctx, subs)
    structure_entries = _structure_entries(claims)

    arch = None
    arch_lines: tuple[str, ...] = ()
    if chart:
        try:
            arch = architecture.build(chart)
            arch_lines = arch.lines()
        except architecture.BUILD_ERRORS:
            _log.exception("fate_reader: major chart architecture unavailable")
            arch, arch_lines = None, ()

    synthesis = None
    if chart and arch is not None:
        try:
            synthesis = arch_syn.build(chart, arch=arch)
        except arch_syn.BUILD_ERRORS:
            _log.exception("fate_reader: 1.4 architecture synthesis unavailable")
            synthesis = None

    reading_lines = tuple(synthesis.lines()) if synthesis is not None else ()
    # Prepended into the same ``items``/``entries`` the page, the payload and the PDF all read,
    # rather than shipped as a parallel field — one list means the three surfaces cannot start the
    # section with different sentences.
    reading_entries = [{"text": line, "meaning": "", "line": line} for line in reading_lines]
    entries = reading_entries + structure_entries
    items = [entry["text"] for entry in entries]
    return {
        "id": "patterns",
        "title": "Cấu trúc nổi bật",
        "lede": ("Bộ khung lớn của lá số này là gì, hai phía của nó tương tác ra sao, rồi mới tới "
                 "các cấu trúc và thế giáp có mặt."),
        "items": items,
        "entries": entries,
        "reading": list(reading_lines),
        "others": [entry["text"] for entry in structure_entries],
        "architecture": list(arch_lines),
        "architectureTitle": ARCHITECTURE_EVIDENCE_TITLE,
        "note": ("Đây là mô tả cấu trúc có mặt, không phải xếp hạng hơn kém."
                 if items else "Lá số này chưa ghi nhận cấu trúc nổi bật nào đủ cơ sở để nêu."),
        # The synthesis *record* rides in ``trace``, not beside the prose. It carries dimension ids,
        # rule ids and a side key, and ``UserReading.reader_text`` walks everything except ``trace``
        # precisely because that is where ids are allowed to live — put it one level up and the
        # internal-term audit reports ``RESOURCE`` as a string shown to a reader, which it never is.
        "trace": {"claimIds": [c.claim_id for c in claims],
                  "sourceSectionId": section.section_id,
                  "synthesis": synthesis.to_dict() if synthesis is not None else None,
                  "supportingRuleIds": (list(synthesis.supporting_rule_ids)
                                        if synthesis is not None else []),
                  "withheld": list(synthesis.withheld) if synthesis is not None else []},
    }


def _methodology(report: dict, chart: dict) -> dict:
    """§24 — everything audit-shaped, moved out of the reading and into one place."""
    ruleset = chart.get("ruleset") or {}
    status = report.get("status") or {}
    rows = [
        {"label": "Bộ quy tắc", "value": _clean(str(ruleset.get("id") or ruleset.get("name") or ""))},
        {"label": "Phiên bản trình bày", "value": vocab.PRESENTATION_VERSION},
        {"label": "Cách trình bày", "value": "Tổng quan trước, chi tiết kỹ thuật khi bạn mở"},
    ]
    notes = [
        ("Báo cáo kỹ thuật đầy đủ vẫn được giữ nguyên và có thể xem ở chế độ kiểm tra."),
        vocab.status_sentence("NO_DIRECT_CORRESPONDENCE"),
    ]
    completeness = status.get("completeness") or ""
    if completeness:
        sentence = vocab.status_sentence(completeness)
        if sentence:
            notes.append(sentence)
    return {
        "id": "method",
        "title": "Phương pháp & nguồn",
        "lede": "Cơ sở, quy tắc và giới hạn của bản đọc này.",
        "rows": [r for r in rows if r["value"]],
        "notes": _dedupe(notes),
    }


def _mini_card(card_id: str, title: str, eyebrow: str, *, headline_sources, reading_sources,
               strengths=(), watchouts=(), luan_giai=(), noi_gon=(), status_note: str = "",
               evidence_id: str = "", evidence_label: str = "", badge: str = "",
               kicker: str = "", trace: dict | None = None) -> dict:
    """One card in the feed, in the same three-level shape every other card has.

    Written once and reused for the small cards — Mệnh, Thân, Phúc Đức, the four foundation cards and
    each decade — because §10 and §11 are the same instruction applied to different content: *do not
    render this as one long block*. A second card shape would have been a second set of rules about
    what may appear at level 1, and the one thing this rebuild cannot afford is two answers to that.
    """
    collapsed = cards_mod.collapse(
        headline_sources=list(headline_sources or ()),
        reading_sources=list(reading_sources or ()),
        strengths=strengths,
        watchouts=watchouts,
    )
    body = cards_mod.deep(
        luan_giai=list(luan_giai) + [t for t in (reading_sources or ())
                                     if t not in list(luan_giai)],
        mat_thuan=strengths,
        diem_can_luu_y=watchouts,
        noi_gon=noi_gon,
        status_note=status_note,
    )
    return {
        "id": card_id,
        "title": title,
        "eyebrow": eyebrow,
        "badge": badge,
        "kicker": kicker,
        "collapsed": collapsed,
        "deep": body,
        "evidence": {
            "available": bool(evidence_id),
            "id": evidence_id,
            "label": evidence_label or cards_mod.CTA_TECHNICAL,
            "groupCount": 1 if evidence_id else 0,
        },
        "related": [],
        "trace": dict(trace or {}),
    }


def _core_cards(report: dict, ctx) -> list[dict]:
    """§11 — Mệnh, Thân and Phúc Đức as three cards, not one section with three headings."""
    section, subs = _subsections(report, cr.SECTION_CORE_MENH_THAN_PHUC, ("3.1", "3.2", "3.3"))
    out: list[dict] = []
    for sub in subs:
        claims = _claims(ctx, [sub])
        title = _clean(sub.title_vi)
        topic = TopicDef(f"core-{sub.number}", title, "", section.section_id, (sub.number,))
        prose = _overview(topic, [sub], claims, pointer=False)
        licensed = _licensed_lines(claims)
        out.append(_mini_card(
            f"core-{sub.number.replace('.', '-')}", title, "Bản thân",
            headline_sources=(licensed[:1] or prose[:1]),
            reading_sources=(licensed or prose),
            # Both, not one or the other — the licensed reading *and* the structural paragraph. See
            # TopicCard.deep: choosing between them silently drops the structural half.
            luan_giai=_dedupe(list(licensed) + list(prose)),
            evidence_id="identity",
            trace={"claimIds": [c.claim_id for c in claims],
                   "sourceSectionId": section.section_id, "sourceRefs": [sub.number]},
        ))
    return out


def _foundation_cards(report: dict, ctx) -> list[dict]:
    """§10 — Âm Dương, Mệnh & Cục, Tràng Sinh and Tứ Hóa, one card each.

    "Nền lá số" used to be a single block of four labelled rows, which is a table pretending to be a
    reading: every row is a different idea, and the one a reader wants is the one they have to find.
    Each row was already the approved claim of its own subsection, so splitting them is a grouping
    change and nothing more — no row is rewritten, and none is dropped.
    """
    section, subs = _subsections(report, cr.SECTION_FOUNDATION, ("2.1", "2.2", "2.3", "2.4"))
    out: list[dict] = []
    for sub in subs:
        claims = _claims(ctx, [sub])
        title = _clean(sub.title_vi)
        topic = TopicDef(f"found-{sub.number}", title, "", section.section_id, (sub.number,))
        prose = _overview(topic, [sub], claims, pointer=False)
        licensed = _licensed_lines(claims)
        texts = [_clean(c.text_vi) for c in claims if getattr(c, "text_vi", "")]
        out.append(_mini_card(
            f"foundation-{sub.number.replace('.', '-')}", title, "Khám phá thêm",
            headline_sources=(licensed[:1] or texts[:1] or prose[:1]),
            reading_sources=(licensed or texts or prose),
            luan_giai=_dedupe(list(licensed) + list(texts) + list(prose)),
            evidence_id="foundation",
            trace={"claimIds": [c.claim_id for c in claims],
                   "sourceSectionId": section.section_id, "sourceRefs": [sub.number]},
        ))
    return out


def _decade_cards(timeline: dict) -> list[dict]:
    """§23 — each decade is a card, collapsed, with its own two expansions.

    The timeline strip stays: it is how a reader finds a decade. What changes is what sits under it —
    a stack of collapsed decade cards instead of one detail panel that only ever showed whichever
    decade was selected, which made the other eleven invisible unless you knew to click.
    """
    out: list[dict] = []
    for entry in timeline.get("entries", []):
        label = f"{entry.get('ageLabel', '')} tuổi · {entry.get('yearLabel', '')}"
        overview = list(entry.get("overview", []) or [])
        focus = entry.get("focus", "")
        out.append(_mini_card(
            f"decade-{entry.get('index', 0)}", label, "Vận",
            headline_sources=([focus] if focus else overview[:1]),
            reading_sources=overview,
            # The focus line is what the collapsed face leads with, so it belongs to the card's own
            # reading rather than sitting outside it. Keeping it out was a real defect: the level-1
            # headline was then a string that appeared nowhere in the card's level-2 body, which is
            # indistinguishable — to the §29 drift check and to a reader — from prose written here.
            luan_giai=(([focus] + overview) if focus else overview),
            evidence_id="decades",
            badge=entry.get("currentMark", "") if entry.get("isCurrent") else "",
            trace=dict(entry.get("trace", {}) or {}),
        ))
    return out


def _chart_info_card(chart: dict) -> dict:
    """§14 — Cân lượng, Chủ mệnh, Chủ thân and Lai nhân cung, out of the reading feed.

    These four are chart *facts* with no approved interpretation behind them, so §14's second branch
    applies: they are not a reading and must not interrupt one. They are not deleted either — they
    are chart information, and this is the card in *Khám phá thêm* that holds chart information.
    """
    rows = [
        {"label": "Cân lượng", "value": _display(chart.get("canLuong"), "text", "name")},
        {"label": "Chủ mệnh", "value": _display(chart.get("chuMenh"), "name")},
        {"label": "Chủ thân", "value": _display(chart.get("chuThan"), "name")},
        {"label": "Lai nhân cung", "value": _display(chart.get("laiNhanCung"), "name",
                                                     "branchName")},
    ]
    return {
        "id": "chart-info",
        "title": "Thông tin lá số",
        "eyebrow": "Khám phá thêm",
        "badge": "",
        "kicker": "",
        "collapsed": {"headline": "", "shortReading": [], "strengthLabel": "", "strength": "",
                      "watchoutLabel": "", "watchout": "", "cta": "", "words": 0,
                      "sentences": 0, "headlineChars": 0},
        "deep": {},
        "rows": [r for r in rows if r["value"]],
        "evidence": {"available": False, "id": "", "label": "", "groupCount": 0},
        "related": [],
        "trace": {},
    }


#: §22 — the groups a reader scrolls through, in order. Ids only: a card belongs to exactly one
#: section, so it can never be rendered twice, and "which section is this card in?" has one answer
#: on the server rather than one per client.
#: The feed's section order, which is the reading's information architecture.
#:
#: **Bản thân sits after the life sections, not before them**, and that placement is load-bearing.
#: The overview section ends with *Bạn là ai* and this section opens with *Tính cách & năng lực*;
#: with the two adjacent they read as two equally weighted top-level cards asking the same question
#: — which is exactly what they looked like when they also carried identical text. The top flow a
#: reader wants is the one they came for: who they are, then work, money, relationships, family,
#: health, and where they are now. The deeper self-analysis is a place you go next, not a wall you
#: must pass through first.
SECTION_TITLES: tuple[tuple[str, str], ...] = (
    ("overview", "Tổng quan"),
    ("work", "Công việc & tài chính"),
    ("family", "Tình cảm & gia đình"),
    ("life", "Đời sống"),
    ("periods", "Vận"),
    ("self", "Bản thân"),
    ("explore", "Khám phá thêm"),
)

#: §57 — the sections a reading is built from, named for the loading checklist.
#:
#: The checklist that shipped with the loading fix names the two calls a load makes ("Lập lá số",
#: "Dựng bản đọc"). Those describe what the *server* is doing, and two entries is a thin answer to
#: "show me the small items and say which one you are on": for the six or seven seconds the second
#: call takes, one entry is still the only thing moving.
#:
#: So the checklist also names the parts of the reading the reader is going to get, and it takes
#: them from :data:`SECTION_TITLES` — the same table the feed itself is built from, in feed order.
#: They are **contents, not internal stages**, which is what keeps this inside §57 rather than
#: against it: "Công việc & tài chính" is a fact about the product, "resolving the semantic
#: snapshot" would be the engine narrating itself at a reader.
#:
#: It lives here rather than in the client for the same reason everything else in this module does:
#: what a normal user sees has one server-owned answer that a test can read without a browser. A
#: second copy of these titles in JavaScript is also exactly how the checklist and the page it
#: describes drift apart.
def section_plan() -> list[dict]:
    """The reading's sections as the loading checklist consumes them — ``[{"id", "label"}, …]``.

    Served from ``/fate_reader/config`` so the whole list can be shown *before* the first call
    answers. A client that cannot reach ``/config`` simply gets no section entries and falls back to
    the two-call checklist, which is a shorter list rather than a wrong one.
    """
    return [{"id": section_id, "label": title} for section_id, title in SECTION_TITLES]


#: Which section each topic card is filed under. Derived from :attr:`TopicDef.group` where there is
#: one; the period cards and the identity card are placed by hand because neither is a topic.
SECTION_OF_TOPIC: dict[str, str] = {
    "identity": "overview",
    "personality": "self",
    "inner": "self",
    "career": "work",
    "finance": "work",
    "love": "family",
    "family": "family",
    "children": "family",
    "social": "family",
    "property": "life",
    "health": "life",
    "current-decade": "periods",
    "current-year": "periods",
    "patterns": "explore",
    "foundation": "explore",
}


def _overview_block(cards, identity: dict, current_year: dict) -> dict:
    """§5 — TỔNG QUAN. A concise orientation, and no raw star list (§5's explicit prohibition).

    §9's centralised explanation lands here, and this is the only place in the whole reading that is
    allowed to say it. Everywhere else it is a four-word status, because a disclaimer repeated under
    every heading stops being read — which is the failure this replaced, not a stylistic preference.
    """
    titles = [c.title for c in cards]
    return {
        "id": "overview",
        "title": "Tổng quan",
        "takeaway": (
            "Đây là bản đọc lá số của bạn. Hãy bắt đầu từ chủ đề bạn quan tâm nhất — "
            "mỗi chủ đề mở ra phần giải thích riêng, chi tiết kỹ thuật chỉ hiện khi bạn muốn xem."
        ),
        "paragraphs": [
            f"Bản đọc này gồm {len(titles)} chủ đề chính: "
            f"{_join_vi(titles, limit=len(titles), count_tail=False)}.",
            (f"Bạn đang ở giai đoạn {identity.get('currentDecadeLabel', '')} và đang xem năm "
             f"{identity.get('viewingYearLabel', '')}."
             if identity.get("currentDecadeLabel") else ""),
        ],
        "statusNote": CENTRAL_FACT_ONLY_NOTICE,
    }


def _bazi_access(chart: dict) -> dict:
    """The Bát Tự section of the reading — a reading of its own, not a door to a data dump.

    ``POST /api/bazi-reading`` has served a real Bát Tự reading since it shipped, and **no page
    called it**. A reader who opened their reading met the old door and nothing else, so from the
    reader's side an interpretation nobody can navigate to is indistinguishable from one that was
    never written. This block carries :func:`fate_reader.bazi_reading.build`'s cards, in the same
    three-level shape as every other card in the payload.

    **It degrades rather than raises.** A Bát Tự section that failed to build must not take the Tử
    Vi reading with it — the reader would lose a working report to gain nothing — so the failure
    path returns the old door and says plainly that the section is unavailable. That is also why the
    catch is broad: this is presentation of an optional section, and the one outcome that is not
    acceptable here is an exception escaping into a route that was serving fine without it.
    """
    block = {
        "id": bazi_reading.SECTION_ID,
        "title": bazi_reading.SECTION_TITLE,
        "lede": bazi_reading.SECTION_LEDE,
        "note": "",
        "openLabel": "Xem bản luận Bát Tự →",
        "cards": [],
        "cardIds": [],
        "available": False,
    }
    try:
        built = bazi_reading.build(chart)
    except Exception:  # noqa: BLE001 — see the docstring; an optional section may not break a route
        block["note"] = vocab.status_sentence("NO_DIRECT_CORRESPONDENCE")
        return block
    block.update({
        "cards": built.get("cards", []),
        "cardIds": built.get("cardIds", []),
        "available": bool(built.get("cards")),
        "dungThan": built.get("dungThan", {}),
        "policyRefs": built.get("policyRefs", []),
    })
    if not block["available"]:
        block["note"] = vocab.status_sentence("NO_DIRECT_CORRESPONDENCE")
    return block


def build(chart: dict, *, year: int | None = None, decade_index: int | None = None,
          report: dict | None = None) -> UserReading:
    """The ``USER_READING_MODE`` model for one chart.

    ``report`` may be passed when the caller already built the authoritative document — the user and
    audit views are then provably the same document rather than two builds that happen to agree,
    which is what §32 and mutation M9 are about.
    """
    try:
        view_year = int(year) if year not in (None, "") else int(chart.get("viewYear") or 0)
    except (TypeError, ValueError):
        view_year = 0
    if not view_year:
        raise UserReadingError("thiếu năm đang xem")

    doc = report if report is not None else composition.build_report(
        chart, decade_index=decade_index, year=view_year)
    if "_sectionObjects" not in doc or "_context" not in doc:
        raise UserReadingError("báo cáo không phải tài liệu NEW_FRAMEWORK_V1")
    ctx = doc["_context"]

    decades = periods.tuvi_decades(chart)
    current = periods.decade_covering_year(chart, view_year)

    primary_cards: list[TopicCard] = []
    secondary_cards: list[TopicCard] = []
    evidence: dict[str, dict] = {}
    for topic in TOPICS:
        card, block = _build_card(topic, doc, ctx)
        evidence[topic.topic_id] = block
        (primary_cards if topic.primary else secondary_cards).append(card)

    timeline, current_decade, decade_details = _decade_timeline(doc, ctx, decades, current,
                                                                view_year)
    current_year_card = _current_year(doc, ctx, current, view_year)
    identity = _identity(chart, decades, current, view_year)

    # §6 — the eight primary cards, in the brief's order. The two period cards are built from the
    # timeline and the annual section rather than the topic table, because a period is not a topic:
    # which decade is "current" depends on the viewing year, and a static table cannot know it.
    period_cards = []
    if current_decade:
        period_cards.append(TopicCard(
            topic_id="current-decade", title="Giai đoạn hiện tại",
            kicker=f"{current_decade['ageLabel']} · {current_decade['yearLabel']}",
            takeaway=current_decade["takeaway"],
            tile={"purpose": "Mười năm bạn đang ở trong.",
                  "highlight": current_decade["takeaway"]},
            overview=current_decade["overview"][:2],
            highlight=(current_decade["activated"][0] if current_decade["activated"] else ""),
            luan_giai=current_decade.get("luanGiai", []),
            mat_thuan=current_decade.get("matThuan", []),
            diem_can_luu_y=current_decade.get("diemCanLuuY", []),
            thuc_hanh=current_decade.get("thucHanh", []),
            noi_gon=current_decade["noiGon"], bazi=current_decade["bazi"],
            status_note=current_decade["statusNote"], evidence_available=True,
            evidence_count=1, related=[{"id": "decades", "label": "Xem toàn bộ đại vận →"}],
            trace=current_decade["trace"]))
    if current_year_card:
        period_cards.append(TopicCard(
            topic_id="current-year", title=current_year_card["title"],
            kicker=current_year_card["decadeContext"],
            takeaway=current_year_card["takeaway"],
            tile={"purpose": "Thời điểm bạn đang xem.",
                  "highlight": current_year_card["takeaway"]},
            overview=current_year_card["overview"][:2],
            highlight=(current_year_card["activated"][0] if current_year_card["activated"] else ""),
            luan_giai=current_year_card.get("luanGiai", []),
            mat_thuan=current_year_card.get("matThuan", []),
            diem_can_luu_y=current_year_card.get("diemCanLuuY", []),
            thuc_hanh=current_year_card.get("thucHanh", []),
            noi_gon=current_year_card["noiGon"], bazi=current_year_card["bazi"],
            status_note=current_year_card["statusNote"], evidence_available=True,
            evidence_count=1,
            related=[{"id": "current-decade", "label": "Xem giai đoạn hiện tại →"}],
            trace=current_year_card["trace"]))
    primary_cards.extend(period_cards)

    nav = []
    core_profile = _core_profile(doc, ctx)
    for group_id, title, item_ids in NAV_GROUPS:
        items = []
        for item_id in item_ids:
            if item_id in TOPICS_BY_ID:
                items.append({"id": item_id, "title": TOPICS_BY_ID[item_id].title})
            elif item_id == "core":
                # Mệnh, Thân and Phúc Đức. Their titles are the report's own subsection titles, so
                # they are read from the built profile rather than repeated in the nav table.
                items.extend({"id": block["id"], "title": block["title"]}
                             for block in core_profile.get("blocks", []))
            elif item_id == "decades":
                items.append({"id": "decades", "title": "Đại vận"})
            elif item_id == "current-year":
                items.append({"id": "current-year", "title": f"Năm {view_year}"})
            elif item_id == "chart":
                items.append({"id": "chart", "title": "Lá số 12 cung"})
            elif item_id == "bazi":
                items.append({"id": "bazi", "title": "Bát Tự"})
        nav.append({"id": group_id, "title": title, "items": items})

    reading = UserReading(
        semantic_snapshot_id=doc["semanticSnapshotId"],
        provenance_hash=doc["provenanceHash"],
        report_build_id=doc["reportBuildId"],
        framework=doc["framework"],
        identity=identity,
        overview=_overview_block(primary_cards, identity, current_year_card),
        navigation_groups=nav,
        core_profile=core_profile,
        primary_topic_cards=primary_cards,
        secondary_topics=secondary_cards,
        pattern_overview=_pattern_overview(doc, ctx, chart),
        foundation_compact=_foundation_compact(doc, ctx, chart),
        decade_timeline=timeline,
        current_decade=current_decade,
        current_year=current_year_card,
        chart_access={
            "id": "chart", "title": "Lá số 12 cung",
            "lede": "Cách trình bày truyền thống, dành cho người muốn xem trực tiếp.",
            "openLabel": "Xem lá số 12 cung",
        },
        bazi_access=_bazi_access(chart),
        methodology_access=_methodology(doc, chart),
        evidence=evidence,
        decade_details=decade_details,
    )
    reading.evidence["decades"] = _evidence_block(
        "Đại vận", _subsections(doc, cr.SECTION_DECADE, ())[1],
        _claims(ctx, _subsections(doc, cr.SECTION_DECADE, ())[1]))
    reading.evidence["current-decade"] = _decade_evidence(doc, ctx, current)
    reading.evidence["foundation"] = reading.evidence.get("foundation") or _evidence_block(
        "Nền lá số", _subsections(doc, cr.SECTION_FOUNDATION, ())[1],
        _claims(ctx, _subsections(doc, cr.SECTION_FOUNDATION, ())[1]))
    if current_decade.get("methodNotes"):
        reading.evidence["current-decade"]["method"] = _dedupe(
            list(current_decade["methodNotes"])
            + list(reading.evidence["current-decade"].get("method", [])))
    annual_subs = _subsections(doc, cr.SECTION_ANNUAL, ())[1]
    reading.evidence["current-year"] = _evidence_block(
        f"Năm {view_year}", annual_subs, _claims(ctx, annual_subs),
        method_notes=current_year_card.get("methodNotes", ()))
    # The moved sentences have reached level 3; they must not also travel in the level-1/2 payload.
    # ``reader_text`` walks the payload, so leaving them here would make the §17 lint count text the
    # UI never renders — an audit that fails for a reason a reader could not possibly experience.
    #
    # Every presented decade now produces method prose, not just the current one, and each
    # non-current decade's card points at the ``decades`` evidence block — so that is where its
    # method notes go. Dropping them instead would lose §13's layer mechanics for seven decades out
    # of eight, and leaving them on the detail would smuggle level-3 text into a level-2 node.
    other_method: list[str] = []
    for detail in decade_details.values():
        notes = detail.pop("methodNotes", None)
        if notes and detail is not current_decade:
            other_method.extend(notes)
    if other_method:
        reading.evidence["decades"]["method"] = _dedupe(
            list(reading.evidence["decades"].get("method", [])) + other_method)
    current_decade.pop("methodNotes", None)
    current_year_card.pop("methodNotes", None)

    # --- the card feed ---------------------------------------------------------------------------
    #
    # Built last, from the model above, because a feed assembled from anything else would be a second
    # reading. ``sections`` is the whole information architecture — which card is where, in what
    # order — and it is the server's answer, not the client's.
    #
    # ``feed.cards`` carries **only the cards that exist nowhere else**: the three core cards, the
    # four foundation cards, the twelve decade cards and the chart-information card. The topic cards
    # already travel in ``primaryTopicCards`` / ``secondaryTopics`` and each one now carries its own
    # ``collapsed`` and ``deep`` faces, so shipping them twice would put the entire reading in the
    # payload a second time — measurably, it made the user payload larger than the technical report
    # it is supposed to be a small view of.
    topic_dicts = [c.to_dict() for c in primary_cards + secondary_cards]
    extra_cards: list[dict] = []
    extra_cards.extend(_core_cards(doc, ctx))
    extra_cards.extend(_foundation_cards(doc, ctx))
    extra_cards.extend(_decade_cards(timeline))
    extra_cards.append(_chart_info_card(chart))
    feed_cards = topic_dicts + extra_cards

    by_section: dict[str, list[str]] = {sid: [] for sid, _title in SECTION_TITLES}
    for card in feed_cards:
        cid = card["id"]
        if cid.startswith("core-"):
            section_id = "self"
        elif cid.startswith("foundation-"):
            section_id = "explore"
        elif cid.startswith("decade-"):
            section_id = "periods"
        elif cid == "chart-info":
            section_id = "explore"
        else:
            section_id = SECTION_OF_TOPIC.get(cid, "explore")
        card["eyebrow"] = card.get("eyebrow") or dict(SECTION_TITLES).get(section_id, "")
        by_section[section_id].append(cid)

    # §21 — a card in the feed is collapsed. Nothing is open on arrival, and the only thing the
    # server marks is *which* card is worth reading first, never how much of it to show.
    for card in feed_cards:
        if card["id"] in ("current-decade", "current-year") and not card.get("badge"):
            card["badge"] = "Hiện tại"

    reading.feed_cards = feed_cards
    reading.extra_cards = extra_cards
    reading.sections = [
        {"id": sid, "title": title, "cardIds": by_section[sid]}
        for sid, title in SECTION_TITLES if by_section[sid]
    ]

    # §23/§24 — the Bát Tự reading joins the feed as its own section rather than as a second kind of
    # surface. The cards were already built for ``baziAccess``; putting the same objects in
    # ``extra_cards`` and naming them in a section is all the client needs, because the feed renderer
    # looks every card up by id and the nav builds its links from the sections. A new section is
    # data, which is why this is here and not in the JS.
    bazi_cards = (reading.bazi_access or {}).get("cards") or []
    if bazi_cards:
        for card in bazi_cards:
            card["eyebrow"] = card.get("eyebrow") or bazi_reading.SECTION_TITLE
        reading.extra_cards = extra_cards + bazi_cards
        reading.feed_cards = feed_cards + bazi_cards
        reading.sections.append({
            "id": bazi_reading.SECTION_ID, "title": bazi_reading.SECTION_TITLE,
            "cardIds": [c["id"] for c in bazi_cards],
        })

    # §21/M3 — level 3 is not in the level-1 payload, for the Bát Tự cards exactly as for every
    # other card. Each card's basis moves into the evidence store (which never ships) and the card
    # keeps a stub the client turns into one ``/api/user-reading/evidence`` call. Shipping it inline
    # would be smaller on the wire and is still the wrong trade: a panel that is merely hidden costs
    # first paint and still has to be scrolled past in a screen reader.
    for card in bazi_cards:
        basis = card.get("evidence") or {}
        if basis.get("groups"):
            reading.evidence[card["id"]] = {
                "topicTitle": card.get("title", ""),
                "title": basis.get("title", ""),
                "intro": basis.get("intro", ""),
                "facetsTitle": "", "facets": [],
                "groups": basis.get("groups", []),
                "deferredTitle": "", "deferredIntro": "", "deferred": [],
                "methodTitle": basis.get("methodTitle", ""),
                "method": basis.get("method", []),
            }
        card["evidence"] = {"available": bool(basis.get("groups")), "id": card["id"],
                            "label": basis.get("label", "")}
    return reading


def _decade_evidence(doc: dict, ctx, current) -> dict:
    if current is None:
        return {"topicTitle": "Giai đoạn hiện tại", "title": "Cơ sở đại vận",
                "intro": "", "facets": [], "groups": [],
                "methodTitle": "Phương pháp & giới hạn của mục này", "method": []}
    _, subs = _subsections(doc, cr.SECTION_DECADE, (f"7.{current.index}",))
    return _evidence_block("Giai đoạn hiện tại", subs, _claims(ctx, subs))


def audit_identity(chart: dict, *, year: int | None = None,
                   decade_index: int | None = None) -> dict:
    """The identity triple both modes must bind (§32/§41). One place, so a test cannot use two."""
    built = sn.build(chart)
    return {
        "semanticSnapshotId": built.semantic_snapshot_id,
        "provenanceHash": built.provenance_hash,
        "reportBuildId": built.report_build_id,
    }
