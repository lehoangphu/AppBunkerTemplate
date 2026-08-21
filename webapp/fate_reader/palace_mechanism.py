"""One palace read as a **mechanism**, in the order a reader can follow it.

Why this module exists
======================

:func:`fate_reader.product_synthesis.synthesize_palace` already decides *what* a palace says, and
:mod:`fate_reader.deep_interpretation` already derives *how its factors relate*. What neither of them
does is decide **what job each sentence is doing on the page**, so the drill-down handed the reader
two undifferentiated walls: one paragraph of thesis, then ten sentences of mechanism, interaction,
tension, two-sidedness and technical anchor with nothing separating them.

The cost of that is not length, it is that the reader cannot tell a *structure* from a *modifier*.
Cung Quan Lộc holds Tử Vi (Vượng) – Thiên Tướng (Vượng), and its mechanism paragraph opened "Cơ chế
phía sau: Suy tại Quan Lộc cùng nhấn vào cách giữ sức" — a Tràng Sinh stage standing in front of the
resident structure that defines the domain, with neither of them named. The structure was in the
reading; there was no way to see that it was.

So this module re-partitions the *same* approved material into the sections a reading actually has:

===========================  =====================================================================
Kết luận cung                the one thing worth carrying away
Cơ chế nền                   the resident chính tinh, **named with its brightness**, what it means
                             in *this* palace's domain, and what mechanism that leaves behind
Yếu tố hỗ trợ                what reinforces that mechanism, and what the group changes about it
Yếu tố gây áp lực            what pulls against it — as a condition of expression, never an event
Cách cơ chế này biểu hiện    Tứ Hóa, độ sáng, Tuần/Triệt, Tràng Sinh: *how* it comes out
Bối cảnh ngoài cung          tam hợp / xung chiếu / thế giáp — read **after** the palace itself
Mâu thuẫn chính              only when two substantive sides were actually declared
Khi biểu hiện thuận          / Khi mất cân bằng — the same structure, both ways
Nói gọn                      one composed sentence
Cơ sở luận giải              the technical anchors, last, so terminology never leads
===========================  =====================================================================

What it may say, and what it may not
====================================

**It writes no astrology.** Every line it emits is one of exactly three things, which is the same
contract :mod:`fate_reader.deep_interpretation` holds itself to:

* **approved text** — a rule's ``user_summary_vi`` / ``positive_expression_vi`` /
  ``risk_expression_vi``, projected into the palace's domain by the existing projection layer;
* **a declared template** from :data:`PALACE_TEMPLATES`, published through
  :func:`fate_reader.reading_v2.structural_patterns` so the drift checks assert the complement;
* **a factual label** already computed elsewhere — the resident structure from
  :func:`fate_reader.synthesis_roles.base_structure`, star names from the chart, the architecture
  context line from :mod:`fate_reader.architecture_synthesis`.

Two consequences are worth stating outright, because both were tempting and both are refused.

**A phụ tinh is named, and is not given a meaning.** The brief asks for Thiên Khôi, Địa Kiếp,
Kình Dương and their neighbours to be visible and grouped by the job they do, and they now are —
grouped by the **cát / hung nature** :mod:`fate_reader.star_traits` already publishes and §0.3
already draws on the board. What this module will not do is attach a sentence of meaning to one of
them, because this ruleset has no approved meaning for any minor star: there are placement rules in
:mod:`fate_reader.sources` saying *where* Thiên Khôi goes and nothing anywhere saying what it does.
Writing one here would be the presentation layer inventing doctrine, which is the single thing the
whole V2 pipeline is built to make impossible. :data:`TPL_MINOR_STAR_NOTE` says so on the page rather
than leaving the reader to assume the omission is an oversight.

**A pressure factor is a condition of expression, never an event.** Địa Kiếp does not mean collapse,
a difficult Phu Thê does not mean divorce, and a difficult Tật Ách does not name an illness. The
counterbalance templates below are worded so that the safety rule is carried by the sentence itself
and cannot be lost by a caller rendering it somewhere else.

Why the palace's own frame is the domain
========================================

:mod:`fate_reader.domain_projection` projects a meaning into one of **five axes**, which is the right
granularity for an axis card and too coarse here: Phu Thê and Tử Tức are both ``FAMILY``, so the same
factor reached both palaces in identical words and the drill-downs differed only in their heading.
The templates below take their ``{domain}`` from :data:`fate_reader.product_synthesis.PALACE_FRAME`
instead — twelve distinct nouns, already written, already the answer the palace's own card gives to
"what is this cung about" — so a meaning about *giữ* arrives as "nguồn tiền và cách bạn dùng nguồn
lực" at Tài Bạch and as "sức khỏe, áp lực và chỗ thường hao trước" at Tật Ách. The projection layer
still does the sentence-level work; this only decides which noun frames it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import deep_interpretation as di
from . import domain_projection as dp
from . import product_interpretation as pi
from . import product_synthesis as ps
from . import star_traits
from . import synthesis_roles as sr

AUTHORITY = "FR_PALACE_MECHANISM_v1"

#: Bumped when the *shape* of a palace body changes. Not a semantic identity — the astrology is
#: whatever ``product_synthesis`` and ``deep_interpretation`` already said.
MECHANISM_VERSION = "FR_PALACE_MECHANISM_v1.0"


# --- headings ----------------------------------------------------------------------------------
#
# Declared here and published through :func:`fate_reader.cards.block_titles`, because the drift check
# has to be able to tell a heading from a sentence and does it by membership rather than by counting
# words.

TITLE_VERDICT = "Kết luận cung"
TITLE_CORE = "Cơ chế nền"
TITLE_SUPPORT = "Yếu tố hỗ trợ"
TITLE_PRESSURE = "Yếu tố gây áp lực / đối trọng"
TITLE_EXPRESSION = "Cách cơ chế này biểu hiện"
TITLE_CONTEXT = "Bối cảnh ngoài cung"
TITLE_CONFLICT = "Mâu thuẫn chính"
TITLE_FAVOURABLE = "Khi biểu hiện thuận"
TITLE_IMBALANCED = "Khi mất cân bằng"
TITLE_SUMMARY = "Nói gọn"
TITLE_BASIS = "Cơ sở luận giải"

BLOCK_TITLES: tuple[str, ...] = (
    TITLE_VERDICT, TITLE_CORE, TITLE_SUPPORT, TITLE_PRESSURE, TITLE_EXPRESSION, TITLE_CONTEXT,
    TITLE_CONFLICT, TITLE_FAVOURABLE, TITLE_IMBALANCED, TITLE_SUMMARY, TITLE_BASIS,
)


# --- the declared templates ----------------------------------------------------------------------
#
# Same discipline as :data:`fate_reader.deep_interpretation.DEEP_TEMPLATES`: each carries a fixed,
# recognisable stem so the compiled regex cannot quietly widen into "matches anything".

TPL_VERDICT = "Điều đáng nhớ nhất ở cung {palace}: {claim}"

TPL_CORE_ANCHOR = "Cấu trúc nền của cung này là {structure}."
TPL_CORE_PAIR = ("Hai chính tinh này đóng cùng một cung nên được đọc như một tổ hợp, không phải hai "
                 "phần rời cộng lại.")
TPL_CORE_MEANING = "Đặt vào {domain}, {subject} nói về: {meaning}"
TPL_CORE_SYNTHESIS = ("Vậy cơ chế nền mà cấu trúc này để lại cho {domain} là chiều {theme}, và mọi "
                      "yếu tố bên dưới được đọc so với chiều đó.")
#: §1 of the brief, in terms: a vô chính diệu palace has no resident structure, and a borrowed star
#: is not one. Saying so is the reading; promoting the borrowed star to a tọa thủ core is the
#: regression :func:`fate_reader.synthesis_roles.resident_chinh_tinh` exists to prevent.
TPL_CORE_VCD = ("Cung này vô chính diệu — không có chính tinh nào đóng — nên {domain} được đọc qua "
                "sao mượn và các yếu tố tại chỗ, chứ không có cấu trúc tọa thủ để làm nền.")
#: The vô chính diệu rule's own approved meaning, stated as part of the base rather than as a
#: modifier. It *is* the base for such a palace, and rendering it below under "đi cùng cấu trúc này"
#: pointed at a structure the sentence above had just said does not exist.
TPL_CORE_VCD_MEANING = "Đặt vào {domain}, trạng thái vô chính diệu nói về: {meaning}"
#: §6 — Thân is an embedding, not a competitor. It answers "how much does this area weigh in the
#: life", which is a different question from "what is its mechanism", so neither can win against the
#: other and the two are stated as the two halves they are.
TPL_EMBEDDING = ("{subject} không tranh với cấu trúc nền: cấu trúc nền nói {domain} vận hành ra sao, "
                 "còn yếu tố này nói lĩnh vực đó nặng đến đâu trong cả cuộc đời.")
#: The *other* structural core. Mệnh–Cục is a fact about the whole chart rather than about how much
#: this one area weighs, so it cannot borrow Thân's sentence — doing so told the reader that the
#: Cục said how central this palace is to the life, which it does not say about any palace.
TPL_STRUCTURE_CHART = ("{subject} là dữ kiện cấu trúc của cả lá số: nó đặt nền cho cách cấu trúc "
                       "trên biểu hiện, chứ không phải một nhận định riêng về {domain}.")

TPL_SUPPORT_STARS = "Cát tinh đang có mặt ở cung này: {stars}."
#: Used **only** when a ``REINFORCES`` relation exists, because that relation is defined as "two
#: factors declared the same dimension" — so naming the dimension is restating what the chart
#: declared, not adding to it.
TPL_SUPPORT_SYNTHESIS = ("Đặt cạnh cấu trúc nền, nhóm này củng cố chiều {theme} chứ không đổi hướng "
                         "của cung.")
#: Used for the named stars, which carry a published *nature* and no declared dimension. It says what
#: the classification is and what it conventionally does, and stops there — claiming a cát tinh
#: reinforces a particular dimension would be doctrine this ruleset has not written.
TPL_SUPPORT_NATURE = ("Những sao này được xếp cát theo bảng sao đã công bố, tức phần thường được đọc "
                      "là đỡ cho cấu trúc nền, không phải một chiều luận riêng của cung.")
TPL_PRESSURE_STARS = "Sát tinh đang có mặt ở cung này: {stars}."
TPL_PRESSURE_SYNTHESIS = ("Đặt cạnh cấu trúc nền, nhóm này tạo lực ghì lên chiều {theme}, tức một "
                          "điều kiện biểu hiện chứ không phải một sự việc chắc chắn xảy ra.")
TPL_PRESSURE_NATURE = ("Những sao này được xếp hung theo bảng sao đã công bố, tức phần thường được "
                       "đọc là tạo áp lực lên cấu trúc nền — một điều kiện biểu hiện, không phải "
                       "một sự việc chắc chắn xảy ra.")
#: The honest note about what a named star is and is not being claimed to mean here. It sits in the
#: technical basis rather than beside the names, so the groups read as a reading and the epistemic
#: status is still stated once, in full, where a reader who wants it will look.
TPL_MINOR_STAR_NOTE = ("Bộ quy tắc hiện dùng chưa gán nghĩa riêng cho từng phụ tinh, nên các sao "
                       "trên chỉ được nêu ở mức có mặt và xếp nhóm theo cát/hung đã công bố, không "
                       "suy ra sự việc.")

TPL_MODIFIER_ON_CORE = "{subject} đi cùng cấu trúc này: {meaning}"
#: The same job at a palace that has no resident structure to be "đi cùng". Without it a vô chính
#: diệu palace pointed every modifier at a core the section above had just said is absent.
TPL_MODIFIER_NO_CORE = "{subject} tác động lên cách đọc cung này: {meaning}"
TPL_MODIFIER_NOT_THESIS = ("Những yếu tố trên đổi cách cấu trúc nền biểu hiện; chúng không thay cấu "
                           "trúc nền.")

TPL_CONTEXT_LEAD = "Đọc xong cung từ bên trong, phần ngoài cung bổ sung thêm: {context}"

TPL_SUMMARY_BALANCED = ("Nói gọn: ở {domain}, cơ chế nền nghiêng về {theme}, và phần đáng chú ý nằm "
                        "ở lực ghì đi kèm chứ không ở bản thân chiều đó.")
TPL_SUMMARY_PLAIN = ("Nói gọn: ở {domain}, cơ chế nền nghiêng về {theme} và chưa có lực ghì nào đủ "
                     "mạnh để đổi hướng của cung.")

#: Published so :func:`fate_reader.reading_v2.structural_patterns` can compile them. Completeness is
#: what matters: a template missing from here fails the drift check the first time it renders.
PALACE_TEMPLATES: tuple[str, ...] = (
    TPL_VERDICT,
    TPL_CORE_ANCHOR, TPL_CORE_PAIR, TPL_CORE_MEANING, TPL_CORE_SYNTHESIS, TPL_CORE_VCD,
    TPL_CORE_VCD_MEANING,
    TPL_EMBEDDING, TPL_STRUCTURE_CHART,
    TPL_SUPPORT_STARS, TPL_SUPPORT_SYNTHESIS, TPL_SUPPORT_NATURE,
    TPL_PRESSURE_STARS, TPL_PRESSURE_SYNTHESIS, TPL_PRESSURE_NATURE, TPL_MINOR_STAR_NOTE,
    TPL_MODIFIER_ON_CORE, TPL_MODIFIER_NO_CORE, TPL_MODIFIER_NOT_THESIS,
    TPL_CONTEXT_LEAD,
    TPL_SUMMARY_BALANCED, TPL_SUMMARY_PLAIN,
)


# --- which stars a group may name ------------------------------------------------------------------

#: Star families this module will name. ``lưu`` is excluded on purpose — those are the *viewing
#: year's* flow stars, so naming them in a natal palace mechanism would put a temporary factor inside
#: the permanent structure, which is the timing/identity confusion the roles vocabulary exists to
#: stop. ``chính`` is excluded because a chính tinh is the core and is named there, with its
#: brightness, rather than a second time in a list.
NAMEABLE_KINDS: frozenset = frozenset({"phụ", "vòng"})

#: The vòng Tràng Sinh stage of a palace already reaches the reader as a ``TIMING_MODIFIER`` with its
#: own approved meaning, so listing it again among the minor stars would say the same factor twice
#: under two different jobs.
_TRANG_SINH: frozenset = frozenset(star_traits.TRANG_SINH)

#: At most this many names per group. The brief asks for "chỉ chọn sao có tác động", and a palace
#: routinely carries a dozen — a complete list is an inventory, which is the thing the grouping is
#: meant to replace.
MAX_STARS_PER_GROUP = 5


@dataclass(frozen=True)
class Block:
    """One titled section of the palace body."""

    title: str
    items: tuple[str, ...]
    #: ``"prose"`` renders as paragraphs, ``"list"`` as bullets. The key name is deliberate: the
    #: drift check skips ``kind`` when it walks a payload for prose, so a layout hint cannot be
    #: mistaken for a sentence somebody wrote.
    kind: str = "prose"

    def to_dict(self) -> dict:
        return {"title": self.title, "kind": self.kind, "items": list(self.items)}


@dataclass(frozen=True)
class PalaceMechanism:
    """One palace, partitioned into the sections above. Empty sections are dropped, never padded."""

    palace: str
    domain: str
    base_structure: str
    is_vcd: bool
    blocks: tuple[Block, ...] = ()
    named_support: tuple[str, ...] = ()
    named_pressure: tuple[str, ...] = ()
    authority: str = AUTHORITY
    version: str = MECHANISM_VERSION
    #: Kept for the review package: which role each firing was read under.
    roles: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "palace": self.palace,
            "domain": self.domain,
            "baseStructure": self.base_structure,
            "voChinhDieu": self.is_vcd,
            "blocks": [b.to_dict() for b in self.blocks],
            "namedSupport": list(self.named_support),
            "namedPressure": list(self.named_pressure),
            "authority": self.authority,
            "version": self.version,
        }


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def _dedupe(items) -> tuple[str, ...]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = _clean(item)
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return tuple(out)


def _palace_dict(chart: dict, palace: str) -> dict:
    for entry in chart.get("palaces") or []:
        if str(entry.get("name") or "") == palace:
            return entry
    return {}


def named_stars(chart: dict, palace: str, nature: str,
                table: dict | None = None) -> tuple[str, ...]:
    """The stars resident at ``palace`` whose published nature is ``nature``.

    Reads :mod:`fate_reader.star_traits`, which is the app's one agreed answer to "is this star cát
    or hung" and is already what §0.3 colours the board with. Deriving a second answer here — from a
    list of names written into this module — is exactly how two parts of the same app start
    disagreeing about the same star.
    """
    rows = star_traits.lookup() if table is None else table
    out: list[str] = []
    for star in _palace_dict(chart, palace).get("stars") or []:
        name = _clean(str(star.get("name") or ""))
        if not name or str(star.get("kind") or "") not in NAMEABLE_KINDS:
            continue
        if star_traits.canonical_name(name) in _TRANG_SINH:
            continue
        if star_traits.traits_for(name, rows)[1] != nature:
            continue
        if name not in out:
            out.append(name)
    return tuple(out[:MAX_STARS_PER_GROUP])


def _anchor_rank(structure: str, subject: str) -> int:
    """Where ``subject`` appears in the anchor label, so explanations follow the order just shown."""
    name = _clean(subject)
    if not name or not structure:
        return 1 << 20
    index = structure.find(name)
    return index if index >= 0 else 1 << 20


def _theme(dims: tuple[str, ...], axis_id: str, fallback: str = "") -> str:
    for dim in dims:
        theme = dp.theme_for(dim, axis_id, ps.DIMENSION_THEME)
        if theme:
            return theme
    return fallback


def _relations_of(deep, *kinds: str) -> tuple[str, ...]:
    wanted = set(kinds)
    return _dedupe(r.text for r in (deep.relations if deep else ())
                   if r.relationship_type in wanted)


def _by_role(firings) -> dict:
    buckets: dict[str, list] = {role: [] for role in sr.ROLES}
    for firing in firings:
        buckets[sr.role_for(firing)].append(firing)
    return buckets


def build(chart: dict, palace: str, *, reading=None, deep=None, axis_role: str = "",
          architecture_context: str = "", axis_tensions: tuple[str, ...] = ()) -> PalaceMechanism:
    """Compose one palace's body. ``reading`` / ``deep`` are reused when the caller already built them.

    ``axis_tensions`` are the counterbalances the owning axis is holding. They arrive already
    filtered to the ones this palace declared a dimension of, so they belong under *this* palace's
    conflict heading rather than in a second list underneath the body — a reader who has just been
    shown "Mâu thuẫn chính" and is then shown a differently-titled block of the same kind reasonably
    concludes the two are different things.
    """
    if reading is None:
        reading = ps.synthesize_palace(chart, palace, axis_role=axis_role)
    if deep is None:
        deep = di.for_palace(chart, palace, axis_role=axis_role, reading=reading)

    domain = ps.PALACE_FRAME.get(palace, palace)
    axis_id = dp.AXIS_FOR_PALACE.get(palace, "")
    leads, modifiers = ps.palace_firings(chart, palace)
    roles = _by_role(leads + modifiers)
    dims = reading.dimensions or ()
    theme = _theme(dims, axis_id, fallback=domain)
    vcd = sr.is_vcd(chart, palace)
    table = star_traits.lookup()

    blocks: list[Block] = []

    # -- Kết luận cung ---------------------------------------------------------------------------
    claim = _clean(reading.summary or (reading.summary_lines[0] if reading.summary_lines else ""))
    if claim:
        blocks.append(Block(TITLE_VERDICT, (TPL_VERDICT.format(palace=palace, claim=claim),)))

    # -- Cơ chế nền ------------------------------------------------------------------------------
    core_lines: list[str] = []
    cores = roles[sr.DOMAIN_CORE]
    structure = reading.base_structure or sr.base_structure(chart, palace)
    has_core = bool(cores) and not vcd
    # A vô chính diệu palace's own rule is read as part of the base, not as a modifier on one, so it
    # is claimed here and withheld from the expression block below.
    vcd_firings = [f for f in leads + modifiers
                   if getattr(f, "scope", "") == pi.SCOPE_VO_CHINH_DIEU]
    claimed: set[int] = set()
    if not has_core:
        core_lines.append(TPL_CORE_VCD.format(domain=domain))
        for firing in vcd_firings:
            meaning = ps.palace_meaning(firing, axis_id)
            if meaning and not ps.is_methodology(meaning):
                core_lines.append(TPL_CORE_VCD_MEANING.format(domain=domain, meaning=meaning))
                claimed.add(id(firing))
    else:
        if structure:
            core_lines.append(TPL_CORE_ANCHOR.format(structure=structure))
        if len(cores) > 1:
            core_lines.append(TPL_CORE_PAIR)
        # Read in the order the anchor above just listed them, which is the order they sit on the
        # board. Firing order is scope priority, so without this the anchor said "Vũ Khúc + Thiên
        # Phủ" and the two explanations underneath arrived the other way round.
        for firing in sorted(cores, key=lambda f: _anchor_rank(structure,
                                                              getattr(f, "subject_vi", ""))):
            meaning = ps.palace_meaning(firing, axis_id)
            subject = _clean(getattr(firing, "subject_vi", ""))
            if meaning and subject and not ps.is_methodology(meaning):
                core_lines.append(TPL_CORE_MEANING.format(domain=domain, subject=subject,
                                                          meaning=meaning))
        if theme:
            core_lines.append(TPL_CORE_SYNTHESIS.format(domain=domain, theme=theme))
    for firing in roles[sr.STRUCTURAL_CORE]:
        subject = _clean(getattr(firing, "subject_vi", ""))
        if not subject:
            continue
        template = TPL_EMBEDDING if getattr(firing, "scope", "") == pi.SCOPE_THAN_CU \
            else TPL_STRUCTURE_CHART
        core_lines.append(template.format(subject=subject, domain=domain))
    if core_lines:
        blocks.append(Block(TITLE_CORE, _dedupe(core_lines)))

    # -- Yếu tố hỗ trợ / gây áp lực --------------------------------------------------------------
    #
    # Two populations, and they are kept apart because they license different sentences. A
    # *relation* was derived from two firings that declared the same (or opposed) dimension, so it
    # may name that dimension. A *star* carries a published cát/hung nature and no dimension at all,
    # so it may be grouped and may not be given one.
    support_stars = named_stars(chart, palace, star_traits.CAT, table)
    pressure_stars = named_stars(chart, palace, star_traits.HUNG, table)

    support = list(_relations_of(deep, di.REL_REINFORCES))
    if support and theme:
        support.append(TPL_SUPPORT_SYNTHESIS.format(theme=theme))
    if support_stars:
        support.append(TPL_SUPPORT_STARS.format(stars=", ".join(support_stars)))
        support.append(TPL_SUPPORT_NATURE)
    if support:
        blocks.append(Block(TITLE_SUPPORT, _dedupe(support)))

    pressure = list(_relations_of(deep, di.REL_LIMITS))
    if pressure and theme:
        pressure.append(TPL_PRESSURE_SYNTHESIS.format(theme=theme))
    if pressure_stars:
        pressure.append(TPL_PRESSURE_STARS.format(stars=", ".join(pressure_stars)))
        pressure.append(TPL_PRESSURE_NATURE)
    if pressure:
        blocks.append(Block(TITLE_PRESSURE, _dedupe(pressure)))

    # -- Cách cơ chế này biểu hiện ---------------------------------------------------------------
    #
    # Grouped by the meaning rather than emitted per firing. A brightness rule's summary is a
    # property of the *state*, not of the star, so two chính tinh that are both Miếu/Vượng produce
    # the identical sentence twice under two different names — which reads as the reading repeating
    # itself and is exactly the "same definition at every position" the brief objects to. Naming both
    # subjects on one line says the same thing once and keeps both anchors.
    expression: list[str] = []
    grouped: dict[str, list[str]] = {}
    order: list[str] = []
    for role in (sr.TRANSFORMATION_MODIFIER, sr.EXPRESSION_MODIFIER, sr.TIMING_MODIFIER):
        for firing in roles[role]:
            if id(firing) in claimed:
                continue
            subject = _clean(getattr(firing, "subject_vi", ""))
            meaning = ps.palace_meaning(firing, axis_id)
            if not subject or not meaning or ps.is_methodology(meaning):
                continue
            if meaning not in grouped:
                grouped[meaning] = []
                order.append(meaning)
            if subject not in grouped[meaning]:
                grouped[meaning].append(subject)
    template = TPL_MODIFIER_ON_CORE if has_core else TPL_MODIFIER_NO_CORE
    for meaning in order:
        expression.append(template.format(subject=", ".join(grouped[meaning]), meaning=meaning))
    expression.extend(_relations_of(deep, di.REL_CHANGES_EXPRESSION, di.REL_CONDITIONS))
    if expression:
        if has_core:
            expression.append(TPL_MODIFIER_NOT_THESIS)
        blocks.append(Block(TITLE_EXPRESSION, _dedupe(expression)))

    # -- Bối cảnh ngoài cung ---------------------------------------------------------------------
    context = list(_relations_of(deep, di.REL_REDIRECTS))
    if _clean(architecture_context):
        context.insert(0, TPL_CONTEXT_LEAD.format(context=_clean(architecture_context)))
    if context:
        blocks.append(Block(TITLE_CONTEXT, _dedupe(context)))

    # -- Mâu thuẫn chính -------------------------------------------------------------------------
    # §7 — only when two *substantive independent* sides were declared. A tension record exists only
    # when the chart declared both halves of an opposed pair, and carries the subjects on each side,
    # so "independent" is a property of the record rather than a judgement made here.
    conflict: list[str] = []
    for tension in (deep.tensions if deep else ()):
        if tension.subjects_a and tension.subjects_b:
            conflict.extend(tension.lines)
    conflict.extend(axis_tensions)
    if conflict:
        blocks.append(Block(TITLE_CONFLICT, _dedupe(conflict)))

    # -- Khi biểu hiện thuận / mất cân bằng ------------------------------------------------------
    if reading.strengths:
        blocks.append(Block(TITLE_FAVOURABLE, _dedupe(reading.strengths)[:3], kind="list"))
    if reading.challenges:
        blocks.append(Block(TITLE_IMBALANCED, _dedupe(reading.challenges)[:3], kind="list"))

    # -- Nói gọn ---------------------------------------------------------------------------------
    if theme:
        template = TPL_SUMMARY_BALANCED if (pressure or conflict) else TPL_SUMMARY_PLAIN
        blocks.append(Block(TITLE_SUMMARY, (template.format(domain=domain, theme=theme),)))

    # -- Cơ sở luận giải -------------------------------------------------------------------------
    basis = [a.text for a in (deep.technical_anchors if deep else ())]
    basis.extend(c for c in reading.conditions if not ps.is_methodology(c))
    if support_stars or pressure_stars:
        basis.append(TPL_MINOR_STAR_NOTE)
    if basis:
        blocks.append(Block(TITLE_BASIS, _dedupe(basis)))

    return PalaceMechanism(
        palace=palace, domain=domain, base_structure=structure, is_vcd=vcd,
        blocks=tuple(blocks), named_support=support_stars, named_pressure=pressure_stars,
        roles={role: [f.rule_id for f in firings] for role, firings in roles.items() if firings},
    )


def selftest() -> list[str]:
    """Cheap invariants, for the check suite. Returns a list of problems; empty means healthy."""
    problems: list[str] = []
    for title in BLOCK_TITLES:
        if not title.strip():
            problems.append("empty block title")
    for template in PALACE_TEMPLATES:
        if "{" in template and "}" not in template:
            problems.append(f"malformed template: {template[:40]}")
    if len(set(BLOCK_TITLES)) != len(BLOCK_TITLES):
        problems.append("duplicate block title")
    return problems
