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

from . import bazi as bazi_mod
from . import composition
from . import composition_registry as cr
from . import periods
from . import snapshot as sn
from . import synthesis
from . import vocabulary as vocab

MODE_USER = "USER_READING_MODE"
MODE_AUDIT = "AUDIT_TECHNICAL_MODE"
MODES = (MODE_USER, MODE_AUDIT)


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
             primary=True, group="self", related=("personality", "inner")),
    TopicDef("personality", "Tính cách & năng lực",
             "Cách bạn phản ứng, làm việc và dùng năng lực của mình.",
             cr.SECTION_TOPICS, ("5.1",), group="self", related=("identity", "career")),
    TopicDef("inner", "Nội tâm",
             "Đời sống bên trong, nền phúc đức và chỗ dựa tinh thần.",
             cr.SECTION_TOPICS, ("5.10",), group="self", related=("identity", "health")),
    TopicDef("career", "Sự nghiệp",
             "Cách làm việc, môi trường nghề nghiệp và nguồn lực cộng tác.",
             cr.SECTION_TOPICS, ("5.2",), primary=True, group="work",
             related=("finance", "social")),
    TopicDef("finance", "Tài chính",
             "Nguồn tiền, cách giữ tiền và các cung liên quan tới tài sản.",
             cr.SECTION_TOPICS, ("5.3",), primary=True, group="work",
             related=("career", "property")),
    TopicDef("love", "Tình cảm",
             "Quan hệ đôi lứa và cung Phu Thê trên lá số.",
             cr.SECTION_TOPICS, ("5.4",), primary=True, group="family",
             related=("family", "identity")),
    TopicDef("family", "Gia đình",
             "Cha mẹ, anh em và nền gia đạo.",
             cr.SECTION_TOPICS, ("5.5",), primary=True, group="family",
             related=("love", "children")),
    TopicDef("children", "Con cái",
             "Cung Tử Tức và những gì lá số nói về đời sau.",
             cr.SECTION_TOPICS, ("5.6",), group="family", related=("family", "love")),
    TopicDef("social", "Bạn bè / cộng sự",
             "Người đồng hành, cộng sự và môi trường xã hội.",
             cr.SECTION_TOPICS, ("5.7",), group="family", related=("career", "family")),
    TopicDef("property", "Nhà cửa & tài sản",
             "Cung Điền Trạch — nơi ở và tài sản cố định.",
             cr.SECTION_TOPICS, ("5.8",), group="life", related=("finance", "family")),
    TopicDef("health", "Sức khỏe",
             "Cung Tật Ách và những điểm cần giữ gìn.",
             cr.SECTION_TOPICS, ("5.9",), primary=True, group="life",
             related=("inner", "identity")),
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
#: ordering and means nothing to a reader.
NAV_GROUPS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("overview", "Tổng quan", ()),
    ("self", "Bản thân", ("personality", "inner")),
    ("work", "Công việc & tài chính", ("career", "finance")),
    ("family", "Tình cảm & gia đình", ("love", "family", "children", "social")),
    ("life", "Đời sống", ("property", "health")),
    ("periods", "Vận", ("decades", "current-year")),
    ("explore", "Khám phá lá số", ("identity", "patterns", "foundation", "chart", "bazi")),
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


def _join_vi(items: list[str], *, limit: int = 4, noun: str = "mục") -> str:
    """``a, b và c``, truncated honestly. Never silently drops the tail without saying so."""
    picked = items[:limit]
    rest = len(items) - len(picked)
    if not picked:
        return ""
    if len(picked) == 1:
        head = picked[0]
    else:
        head = ", ".join(picked[:-1]) + " và " + picked[-1]
    if rest > 0:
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
    takeaway: str
    #: §6 — what the *tile* says at level 1. The full takeaway is a good sentence and a poor tile:
    #: eight cards each opening "X được đọc từ cung …, dựa trên N dữ kiện" is one sentence printed
    #: eight times, and a grid of near-identical paragraphs is harder to choose from than a grid of
    #: short distinct ones. So the tile carries the topic's purpose and a compact source line, and
    #: the takeaway waits on the detail page where it is the only sentence of its kind.
    tile: dict
    overview: list[str]
    highlight: str
    noi_gon: list[str]
    bazi: dict
    status_note: str
    evidence_available: bool
    evidence_count: int
    related: list[dict]
    #: §28 — retained so "why did the UI say this?" is answerable. Never rendered (§13).
    trace: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.topic_id,
            "title": self.title,
            "kicker": self.kicker,
            "takeaway": self.takeaway,
            "tile": dict(self.tile),
            "overview": list(self.overview),
            "highlight": self.highlight,
            "noiGon": list(self.noi_gon),
            "bazi": dict(self.bazi),
            "statusNote": self.status_note,
            "evidence": {
                "available": self.evidence_available,
                "label": "Xem cơ sở luận giải",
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
    """Every approved claim admitted to these subsections, deduplicated, engine order preserved."""
    out = []
    seen: set[str] = set()
    for sub in subs:
        for claim_id in sub.technical_claim_ids:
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


def _stars(claims, *, limit: int = 6) -> list[str]:
    names: list[str] = []
    for claim in claims:
        if claim.kind != "STAR_POSITION":
            continue
        text = _clean(claim.text_vi)
        name = text.split(" tại ")[0].strip()
        if name and name not in names:
            names.append(name)
    return names[:limit]


def _structures(claims) -> list[str]:
    out: list[str] = []
    for claim in claims:
        if claim.kind not in ("DESCRIPTIVE_CONFIGURATION", "STAR_FAMILY", "PATTERN",
                              "PALACE_STATE", "FLANKED_BRANCH", "VOID_POSITION"):
            continue
        text = _clean(claim.text_vi)
        head = text.split(" — ")[0].strip()
        if head and head not in out:
            out.append(head)
    return out


def _takeaway(topic: TopicDef, subs, claims) -> str:
    """One sentence. A deterministic editorial summary of approved FACT claims (§10) and no more.

    It names the palaces the section reads and how much evidence stands behind it. It deliberately
    does *not* characterise the reader — with the ruleset in its current FACT-only state there is no
    licensed sentence about what any of it means, and manufacturing one to make the card sound
    interesting is exactly what §10 forbids.
    """
    palaces = _relevant_palaces(subs)
    count = len(claims)
    if palaces:
        return (f"{topic.title} được đọc từ cung {_join_vi(palaces, limit=3, noun='cung')}, "
                f"dựa trên {count} dữ kiện đã duyệt trên lá số của bạn.")
    if count:
        return f"{topic.title} được đọc từ {count} dữ kiện đã duyệt trên lá số của bạn."
    return f"{topic.title} — phần này hiện chưa có dữ kiện riêng trên lá số của bạn."


def _overview(topic: TopicDef, subs, claims) -> list[str]:
    """Two to four paragraphs: what the section is about, what stands out, what to read next (§47).

    The first paragraph is the engine's own approved layer-B explanation, which already answers "what
    is this section about?" in the reader's language. The second is a deterministic structural
    sentence built from FACT claims. Neither is three technical claims stapled together, which is the
    failure §47 names.

    §46 is why the conservative structural explanation lands *here* rather than under a heading
    called LUẬN GIẢI: with no licensed interpretation, a block bearing that title and containing only
    "there is no rule yet" is a worse experience than no block at all.
    """
    paragraphs: list[str] = []
    approved = _approved_prose(subs)
    if approved:
        paragraphs.append(approved[0])

    stars = _stars(claims)
    structures = _structures(claims)
    bits: list[str] = []
    if stars:
        bits.append(f"các sao {_join_vi(stars, limit=4, noun='sao')}")
    if structures:
        bits.append(f"cấu trúc {_join_vi(structures, limit=2, noun='cấu trúc')}")
    if bits:
        paragraphs.append("Trên lá số của bạn, phần này nổi lên " + " và ".join(bits) + ".")

    if len(approved) > 1:
        paragraphs.append(approved[1])

    if not paragraphs:
        # §30/§67 — never an empty card. A section with nothing but its own scaffolding still says
        # honestly what it is and what it is standing on.
        paragraphs.append(topic.lede)
    return paragraphs[:4]


def _noi_gon(topic: TopicDef, subs, claims) -> list[str]:
    """Two to four short bullets, each derived from this section's allowed claim set (§11).

    Every bullet is a count or a naming of claims the section already admitted. Nothing here adds an
    inference, which is the whole constraint: "what to remember" has to be a compression of what was
    said, not a conclusion drawn from it.
    """
    bullets: list[str] = []
    palaces = _relevant_palaces(subs)
    if palaces:
        bullets.append(f"Trọng tâm khi đọc phần này là cung "
                       f"{_join_vi(palaces, limit=3, noun='cung')}.")

    stars = _stars(claims, limit=4)
    if stars:
        bullets.append(f"Các sao được tính đến: {_join_vi(stars, limit=4, noun='sao')}.")

    structures = _structures(claims)
    if structures:
        bullets.append(f"Cấu trúc có mặt: {_join_vi(structures, limit=2, noun='cấu trúc')}.")

    summary_texts = [_clean(sub.summary.text_vi) for sub in subs if sub.summary]
    if len(bullets) < 2 and summary_texts:
        first = _sentences(summary_texts[0])
        if first:
            bullets.append(first[0])

    if len(bullets) < 2:
        bullets.append(f"Phần này dựa trên {len(claims)} dữ kiện đã duyệt của lá số.")
    return bullets[:4]


def _bazi_block(subs) -> dict:
    """§14 — a short selection plus one compact explanation. Not the long note, forty times.

    §52 is the reason the note is carried once per card rather than once per subsection: repeating
    the same standing disclaimer under every heading is how the audit voice leaks back into a
    reading.

    §48 is the reason the lines are folded. The engine emits one sentence per selected Bát Tự
    domain — ``Dữ kiện Bát Tự được chọn cho chủ đề này: X.`` three times over, differing only in the
    last word. Printing all three is technically faithful and reads like a stutter, so identical
    prefixes are merged into a single sentence with the domains listed. No domain is dropped and no
    wording is invented: it is the same claim text, said once.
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
    if not note:
        note = vocab.status_sentence("NO_DIRECT_CORRESPONDENCE")
    return {
        "title": "Đối chiếu Bát Tự",
        "lines": lines,
        "note": note,
        "verdictLabel": vocab.CROSS_CHECK_LABELS.get(verdict, ""),
        "moreLabel": "Xem chi tiết Bát Tự →",
    }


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
    """§46 — one small, honest line about how much of this card is structure rather than doctrine."""
    statuses = {sub.interpretation_status for sub in subs}
    if statuses and statuses <= {composition.INTERPRETATION_FACT_ONLY}:
        return "Phần này hiện được trình bày chủ yếu từ cấu trúc lá số."
    if composition.INTERPRETATION_FACT_ONLY in statuses:
        return "Một phần của mục này hiện được trình bày từ cấu trúc lá số."
    return ""


def _evidence_block(topic_title: str, subs, claims) -> dict:
    """§12/§37 — level 3: complete enough to see why the section chose its facts, with no raw ids.

    Two halves, because the engine makes two different guarantees. ``facets`` is the palace formula's
    completeness record — proof that each step was *checked*, including the steps that found nothing.
    ``groups`` is the evidence itself, bucketed by the claim kind the engine already stamped.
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

    return {
        "topicTitle": topic_title,
        "title": f"Cơ sở luận giải — {topic_title}",
        "intro": ("Đây là các dữ kiện lá số mà phần trên dựa vào, cùng những bước đã được kiểm. "
                  "Bạn không cần đọc phần này để hiểu nội dung ở trên."),
        "facetsTitle": "Các bước đã kiểm",
        "facets": facet_groups,
        "groups": groups,
    }


def _tile(topic: TopicDef, subs, claims) -> dict:
    """The level-1 card face: what the topic is for, and where on the chart it is read from."""
    palaces = _relevant_palaces(subs)
    return {
        "purpose": topic.lede,
        "sources": (f"Đọc từ cung {_join_vi(palaces, limit=3, noun='cung')}" if palaces else ""),
        "evidence": (f"{len(claims)} dữ kiện đã duyệt" if claims else ""),
    }


def _build_card(topic: TopicDef, report: dict, ctx) -> TopicCard:
    section, subs = _subsections(report, topic.section_id, topic.subsections)
    claims = _claims(ctx, subs)
    evidence = _evidence_block(topic.title, subs, claims)
    structures = _structures(claims)
    return TopicCard(
        topic_id=topic.topic_id,
        title=topic.title,
        kicker=topic.lede,
        takeaway=_takeaway(topic, subs, claims),
        tile=_tile(topic, subs, claims),
        overview=_overview(topic, subs, claims),
        highlight=(structures[0] if structures else ""),
        noi_gon=_noi_gon(topic, subs, claims),
        bazi=_bazi_block(subs),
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
    birth = ""
    if lunar.get("day") and lunar.get("month") and lunar.get("year"):
        birth = (f"Ngày {lunar['day']}/{lunar['month']}/{lunar['year']} âm lịch"
                 + (f", năm {lunar['yearName']}" if lunar.get("yearName") else ""))
    return {
        "title": "Lá số của bạn",
        "genderLabel": "Nữ" if gender in ("nữ", "nu", "female") else "Nam",
        "birthLine": birth,
        "hourLine": _display(chart.get("hourName")),
        "facts": [f for f in facts if f["value"]],
        "currentDecadeLabel": (
            f"{int(current.start_age)}–{int(current.end_age)} tuổi · "
            f"{current.start_year_inclusive}–{current.end_year_inclusive}" if current else ""
        ),
        "viewingYearLabel": str(year),
        "decadeCount": len(decades),
    }


def _decade_timeline(report: dict, ctx, decades, current, year: int) -> tuple[dict, dict]:
    """§18–§21, §50–§51 — timeline first, current decade expanded, the rest collapsed."""
    section, subs = _subsections(report, cr.SECTION_DECADE, ())
    by_number = {sub.number: sub for sub in subs}
    entries: list[dict] = []
    current_detail: dict = {}

    for index, period in enumerate(decades, start=1):
        sub = by_number.get(f"7.{index}")
        if sub is None:
            continue
        claims = _claims(ctx, [sub])
        is_current = bool(current and period.index == current.index)
        focus = _join_vi(_structure_bullets([sub]), limit=1) or _join_vi(
            [p for p in _relevant_palaces([sub])], limit=2)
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
                [sub], claims)[:2],
            "trace": {"claimIds": [c.claim_id for c in claims],
                      "sourceSectionId": section.section_id, "sourceRefs": [sub.number]},
        }
        entries.append(entry)

        if is_current:
            topic = TopicDef("current-decade", "Giai đoạn hiện tại",
                             "Mười năm bạn đang ở trong.", cr.SECTION_DECADE, (f"7.{index}",))
            current_detail = {
                "id": "current-decade",
                "title": "Giai đoạn hiện tại",
                "ageLabel": f"{int(period.start_age)}–{int(period.end_age)} tuổi",
                "yearLabel": f"{period.start_year_inclusive}–{period.end_year_inclusive}",
                "takeaway": _takeaway(topic, [sub], claims),
                "overview": _overview(topic, [sub], claims),
                "activatedTitle": "Các lĩnh vực được kích hoạt",
                "activated": _structure_bullets([sub]),
                "noiGon": _noi_gon(topic, [sub], claims),
                "bazi": _bazi_block([sub]),
                "statusNote": _status_note([sub]),
                "evidenceLabel": "Xem cơ sở đại vận",
                "trace": {"claimIds": [c.claim_id for c in claims],
                          "sourceSectionId": section.section_id, "sourceRefs": [sub.number]},
            }

    timeline = {
        "id": "decades",
        "title": "Đại vận",
        "lede": "Các giai đoạn mười năm, giai đoạn hiện tại được mở sẵn.",
        "entries": entries,
        "currentIndex": current.index if current else 0,
        "openLabel": "Xem giai đoạn →",
    }
    return timeline, current_detail


def _current_year(report: dict, ctx, current, year: int) -> dict:
    """§22 — a prominent card for the viewing year. Never ``ANNUAL:<year>``."""
    section, subs = _subsections(report, cr.SECTION_ANNUAL, ())
    if not subs:
        return {}
    sub = subs[0]
    claims = _claims(ctx, [sub])
    topic = TopicDef("current-year", f"Năm {year}", "Thời điểm đang xem.",
                     cr.SECTION_ANNUAL, (sub.number,))
    return {
        "id": "current-year",
        "title": f"Năm {year}",
        "decadeContext": (
            f"Nằm trong giai đoạn {int(current.start_age)}–{int(current.end_age)} tuổi "
            f"({current.start_year_inclusive}–{current.end_year_inclusive})" if current else ""
        ),
        "takeaway": _takeaway(topic, [sub], claims),
        "overview": _overview(topic, [sub], claims),
        "activatedTitle": "Các lĩnh vực được kích hoạt",
        "activated": _structure_bullets([sub]),
        "noiGon": _noi_gon(topic, [sub], claims),
        "bazi": _bazi_block([sub]),
        "statusNote": _status_note([sub]),
        "moreLabel": f"Xem chi tiết năm {year} →",
        "trace": {"claimIds": [c.claim_id for c in claims],
                  "sourceSectionId": section.section_id, "sourceRefs": [sub.number]},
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
            "overview": _overview(topic, [sub], claims)[:2],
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


def _pattern_overview(report: dict, ctx) -> dict:
    """§17 — natural wording only. Never an ontology type name."""
    section, subs = _subsections(report, cr.SECTION_PATTERNS_AND_HIGHLIGHTS, ())
    claims = _claims(ctx, subs)
    items = _structures(claims)
    return {
        "id": "patterns",
        "title": "Cấu trúc nổi bật",
        "lede": "Những bộ sao và thế giáp có mặt trên lá số này.",
        "items": items,
        "note": ("Đây là mô tả cấu trúc có mặt, không phải xếp hạng hơn kém."
                 if items else "Lá số này chưa ghi nhận cấu trúc nổi bật nào đủ cơ sở để nêu."),
        "trace": {"claimIds": [c.claim_id for c in claims],
                  "sourceSectionId": section.section_id},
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


def _overview_block(cards, identity: dict, current_year: dict) -> dict:
    """§5 — TỔNG QUAN. A concise orientation, and no raw star list (§5's explicit prohibition)."""
    titles = [c.title for c in cards]
    return {
        "id": "overview",
        "title": "Tổng quan",
        "takeaway": (
            "Đây là bản đọc lá số của bạn. Hãy bắt đầu từ chủ đề bạn quan tâm nhất — "
            "mỗi chủ đề mở ra phần giải thích riêng, chi tiết kỹ thuật chỉ hiện khi bạn muốn xem."
        ),
        "paragraphs": [
            f"Bản đọc này gồm {len(titles)} chủ đề chính: {_join_vi(titles, limit=len(titles))}.",
            (f"Bạn đang ở giai đoạn {identity.get('currentDecadeLabel', '')} và đang xem năm "
             f"{identity.get('viewingYearLabel', '')}."
             if identity.get("currentDecadeLabel") else ""),
        ],
        "statusNote": "Phần nào chưa đủ cơ sở để kết luận sẽ được nói rõ ngay trong phần đó.",
    }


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

    timeline, current_decade = _decade_timeline(doc, ctx, decades, current, view_year)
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
                  "sources": f"{current_decade['ageLabel']} · {current_decade['yearLabel']}",
                  "evidence": ""},
            overview=current_decade["overview"][:2],
            highlight=(current_decade["activated"][0] if current_decade["activated"] else ""),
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
                  "sources": current_year_card["decadeContext"], "evidence": ""},
            overview=current_year_card["overview"][:2],
            highlight=(current_year_card["activated"][0] if current_year_card["activated"] else ""),
            noi_gon=current_year_card["noiGon"], bazi=current_year_card["bazi"],
            status_note=current_year_card["statusNote"], evidence_available=True,
            evidence_count=1,
            related=[{"id": "current-decade", "label": "Xem giai đoạn hiện tại →"}],
            trace=current_year_card["trace"]))
    primary_cards.extend(period_cards)

    nav = []
    for group_id, title, item_ids in NAV_GROUPS:
        items = []
        for item_id in item_ids:
            if item_id in TOPICS_BY_ID:
                items.append({"id": item_id, "title": TOPICS_BY_ID[item_id].title})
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
        core_profile=_core_profile(doc, ctx),
        primary_topic_cards=primary_cards,
        secondary_topics=secondary_cards,
        pattern_overview=_pattern_overview(doc, ctx),
        foundation_compact=_foundation_compact(doc, ctx, chart),
        decade_timeline=timeline,
        current_decade=current_decade,
        current_year=current_year_card,
        chart_access={
            "id": "chart", "title": "Lá số 12 cung",
            "lede": "Cách trình bày truyền thống, dành cho người muốn xem trực tiếp.",
            "openLabel": "Xem lá số 12 cung",
        },
        bazi_access={
            "id": "bazi", "title": "Bát Tự",
            "lede": "Hệ Bát Tự được xem song song với Tử Vi.",
            "note": vocab.status_sentence("NO_DIRECT_CORRESPONDENCE"),
            "openLabel": "Xem chi tiết Bát Tự →",
        },
        methodology_access=_methodology(doc, chart),
        evidence=evidence,
    )
    reading.evidence["decades"] = _evidence_block(
        "Đại vận", _subsections(doc, cr.SECTION_DECADE, ())[1],
        _claims(ctx, _subsections(doc, cr.SECTION_DECADE, ())[1]))
    reading.evidence["current-decade"] = _decade_evidence(doc, ctx, current)
    reading.evidence["current-year"] = _evidence_block(
        f"Năm {view_year}", _subsections(doc, cr.SECTION_ANNUAL, ())[1],
        _claims(ctx, _subsections(doc, cr.SECTION_ANNUAL, ())[1]))
    return reading


def _decade_evidence(doc: dict, ctx, current) -> dict:
    if current is None:
        return {"topicTitle": "Giai đoạn hiện tại", "title": "Cơ sở đại vận",
                "intro": "", "facets": [], "groups": []}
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
