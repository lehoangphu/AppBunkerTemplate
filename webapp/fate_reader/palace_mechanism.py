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

**A phụ tinh is named, grouped by the job it does, and given a meaning.** This is the part that
changed. The module shipped saying the opposite — it named Thiên Khôi, Địa Kiếp and Kình Dương,
sorted them into the cát/hung columns :mod:`fate_reader.star_traits` publishes, and printed
:data:`TPL_MINOR_STAR_NOTE` to say the ruleset had no meaning for any of them. That was true and it
covered **78 of the engine's 90 auxiliary stars**. :mod:`fate_reader.aux_stars` now holds one
approved meaning per star, already projected into the palace's own axis, so this module renders it
the same way it renders a rule's ``user_summary_vi``: it chooses *where* the line goes and writes no
astrology of its own. The note survives, reworded, and now names only the stars still withheld —
because a blanket disclaimer over stars that do carry a meaning tells the reader to discount the
paragraph they just read.

Two consequences of that are worth stating, because both were tempting and both are refused.

**A star's job is not its column.** ``cát`` and ``hung`` decide which side of the cell §0.3 draws a
name on; they do not decide what the star does in a reading. :func:`stars_by_role` therefore groups
by :mod:`fate_reader.aux_stars`'s declared role — Thiên Mã is cát and is a modifier, Thiên Diêu is
hung and is a modifier, Thiên Thương is hung and is a fact about the board — while the two name
lists keep reading from the published nature, so the board and the body never disagree about a
column. No role is a core role, so a phụ tinh cannot reach the block that defines the domain.

**A pressure factor is a condition of expression, never an event.** Địa Kiếp does not mean collapse,
a difficult Phu Thê does not mean divorce, and a difficult Tật Ách does not name an illness. The
counterbalance templates below are worded so that the safety rule is carried by the sentence itself
and cannot be lost by a caller rendering it somewhere else — and every star's own boundaries
(*Phục Binh is not betrayal, Đào Hoa is not an affair, Thiên Mã is not emigration*) are rendered into
the technical basis rather than left in the registry where a reader would never meet them.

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

from . import aux_stars as ax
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

# --- phụ tinh: the registry's four lines -----------------------------------------------------------
#
# Every one of these renders text :mod:`fate_reader.aux_stars` already approved and already projected
# into this palace's axis. This module chooses *where* the line goes and nothing else — the same
# contract it holds for a rule's ``user_summary_vi``.

#: One auxiliary star, read into this palace's own domain noun. The domain is repeated per star on
#: purpose: it is what stops the same star reading identically at Tài Bạch and at Tật Ách, which is
#: the defect a single shared meaning would have reintroduced.
TPL_AUX_MEANING = "{star} đặt vào {domain}: {meaning}"
#: The two sides, together, for the stars a block leads with. Kept as one line rather than two
#: blocks: a benefic with no cost and a malefic with no use are the same error, and separating them
#: is how one half gets dropped by a caller rendering only the part it liked.
TPL_AUX_BOTH_SIDES = "Khi biểu hiện thuận, {star} nghiêng về {favourable}; khi lệch, {difficult}."
#: One side, and the reason the other is absent. This is the rendering half of the registry's
#: ``one_sided_reason``, and it exists because the alternative is worse than either: a star that
#: prints only its difficult side with no explanation reads as a paragraph someone forgot to finish,
#: and a star that prints a manufactured favourable side reads as doctrine. Six of the eleven
#: ungrounded clauses the provenance audit found were manufactured favourable sides of sát tinh, and
#: they were manufactured because the old registry refused an entry that declared only one.
TPL_AUX_ONE_SIDE_FAVOURABLE = "Khi biểu hiện thuận, {star} nghiêng về {favourable}."
TPL_AUX_ONE_SIDE_DIFFICULT = "Khi lệch, {star} nghiêng về {difficult}."
TPL_AUX_ONE_SIDE_REASON = "Chỉ nêu một mặt của {star}: {reason}"
#: The same line for a star the auxiliary độ sáng table grades, with the grade named.
#:
#: The grade is said out loud rather than folded silently into the wording, for the reason the whole
#: change exists: this pair used to be printed unconditionally for a proposition doctrine grants
#: only conditionally, and a reader who cannot see the condition has no way to tell a conditioned
#: reading from a global one. The §25 caveat travels **in the same sentence** as the grade — not in
#: a footnote — because "Hãm" read on its own is exactly the flattening this app refuses, and a
#: caveat one line away is a caveat the eye skips.
TPL_AUX_BOTH_SIDES_STATE = (
    "Ở vị trí này, {star} ở mức {grade} — mức sáng nói về cách biểu hiện, không phải tốt hay xấu. "
    "Khi biểu hiện thuận, {star} nghiêng về {favourable}; khi lệch, {difficult}.")
#: What a named star does **not** license. Rendered rather than merely stored, because a boundary the
#: reader never sees is a boundary the reader supplies themselves.
#:
#: The stem deliberately avoids the word *luận giải*. ``giải`` is a ``RESOLVES`` verb in
#: :data:`fate_reader.causal_guard.CAUSAL_VERBS`, and a boundary sentence already contains two things
#: the guard reads as factors — the star's own name and the stage **Suy** hiding inside the phrase
#: *không suy ra* — so the innocuous heading "Giới hạn luận giải" turned every one of 375 rendered
#: boundaries into a causal claim in strict mode. Found by the check tool, not by reading.
TPL_AUX_BOUNDARY = "Giới hạn của cách đọc này: {boundary}"
#: A star whose position is identical on every chart. Saying so is the reading; giving it a personal
#: meaning would be a sentence true of everybody.
TPL_AUX_BOARD_FACT = "{star} là dữ kiện cố định của bàn cờ chứ không phải nhận định riêng: {reason}"
#: The honest note about what a named star is and is not being claimed to mean here. It sits in the
#: technical basis rather than beside the names, so the groups read as a reading and the epistemic
#: status is still stated once, in full, where a reader who wants it will look.
#:
#: It used to cover **every** phụ tinh, because the ruleset had no meaning for any of them. It now
#: covers only the ones still withheld, and names them — a blanket disclaimer over stars that *do*
#: carry a meaning would tell the reader to discount the paragraph they just read.
TPL_MINOR_STAR_NOTE = ("Bộ quy tắc chưa gán nghĩa riêng cho: {stars} — các sao này đã có quy tắc an "
                       "sao nhưng chưa có căn cứ luận giải được duyệt, nên chỉ được nêu ở mức có "
                       "mặt, không suy ra sự việc.")
#: A different kind of nothing, and collapsing the two would be the defect this whole registry is
#: about. These stars **do** carry an approved meaning — it simply has no licensed reading in *this*
#: palace's domain, which is why Văn Xương says nothing at Tật Ách and Đào Hoa says nothing there
#: either. Naming them tells the reader the omission was decided rather than forgotten.
TPL_AUX_NOT_IN_DOMAIN = ("Có nghĩa riêng nhưng chưa có cách đọc được cấp phép cho {domain}: "
                         "{stars}.")
#: A third kind of nothing, and the reason it is not folded into the one above: a star withheld here
#: by doctrine's own gender condition is not a star whose meaning fails to reach this domain. Cô Thần
#: is read chiefly for a male chart and Quả Tú for a female one, and reporting either as "no licensed
#: reading for this domain" would be untrue in the one way a reader could check.
TPL_AUX_NOT_FOR_GENDER = ("Nguồn luận các sao sau cho mệnh khác giới với lá số này, nên chúng không "
                          "được đọc ở đây: {stars}.")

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
    TPL_AUX_MEANING, TPL_AUX_BOTH_SIDES, TPL_AUX_BOTH_SIDES_STATE, TPL_AUX_BOUNDARY,
    TPL_AUX_BOARD_FACT,
    TPL_AUX_ONE_SIDE_FAVOURABLE, TPL_AUX_ONE_SIDE_DIFFICULT, TPL_AUX_ONE_SIDE_REASON,
    TPL_AUX_NOT_IN_DOMAIN, TPL_AUX_NOT_FOR_GENDER,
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

#: At most this many *meanings* per group, and it is a smaller number than the names on purpose. A
#: palace can hold eight benefics; eight paragraphs about them would bury the resident structure the
#: whole body is ordered to lead with. The names still all appear — a reader sees the full group and
#: reads the ones that carry the most weight.
MAX_AUX_MEANINGS_PER_GROUP = 3

#: How many of those also get their two-sided line. One sentence per star is a reading; three is a
#: page about phụ tinh sitting where the palace's own thesis should be.
MAX_AUX_BOTH_SIDES = 2

#: How many boundaries reach the technical basis. Every star's boundaries are in the registry and in
#: the review package; the body carries the ones belonging to the stars it actually spoke about.
MAX_AUX_BOUNDARIES = 4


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
    #: Auxiliary stars read as modifiers or as board context rather than as support or pressure.
    #: Carried separately because the cát/hung columns cannot express either job, and a caller that
    #: wants "which stars did this palace actually speak about" needs all four lists.
    named_modifier: tuple[str, ...] = ()
    named_context: tuple[str, ...] = ()
    #: Stars present at this palace that the registry deliberately withholds a meaning for. Named,
    #: so "we have nothing to say about this one" is reportable instead of merely absent.
    aux_withheld: tuple[str, ...] = ()
    #: Stars that *do* carry a meaning which this palace's axis declines. A different answer from
    #: the one above, and reported separately for the same reason it is worded separately.
    aux_not_in_domain: tuple[str, ...] = ()
    #: Stars withheld here by doctrine's own gender condition — Cô Thần for a male chart, Quả Tú for
    #: a female one. A third answer, because "the sources read this for the other chart" and "this
    #: domain has no reading for it" are different sentences and only one of them is true.
    aux_not_for_gender: tuple[str, ...] = ()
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
            "namedModifier": list(self.named_modifier),
            "namedContext": list(self.named_context),
            "auxWithheld": list(self.aux_withheld),
            "auxNotInDomain": list(self.aux_not_in_domain),
            "auxNotForGender": list(self.aux_not_for_gender),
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


def resident_aux_stars(chart: dict, palace: str) -> tuple[str, ...]:
    """Every auxiliary star resident at ``palace``, in board order, minus the ones read elsewhere."""
    out: list[str] = []
    for star in _palace_dict(chart, palace).get("stars") or []:
        name = _clean(str(star.get("name") or ""))
        if not name or str(star.get("kind") or "") not in NAMEABLE_KINDS:
            continue
        if star_traits.canonical_name(name) in _TRANG_SINH:
            continue
        if name not in out:
            out.append(name)
    return tuple(out)


def named_stars(chart: dict, palace: str, nature: str,
                table: dict | None = None) -> tuple[str, ...]:
    """The stars resident at ``palace`` whose published nature is ``nature``.

    Reads :mod:`fate_reader.star_traits`, which is the app's one agreed answer to "is this star cát
    or hung" and is already what §0.3 colours the board with. Deriving a second answer here — from a
    list of names written into this module — is exactly how two parts of the same app start
    disagreeing about the same star.
    """
    rows = star_traits.lookup() if table is None else table
    out = [name for name in resident_aux_stars(chart, palace)
           if star_traits.traits_for(name, rows)[1] == nature]
    return tuple(out[:MAX_STARS_PER_GROUP])


def stars_by_role(chart: dict, palace: str,
                  table: dict | None = None) -> dict[str, tuple[str, ...]]:
    """The palace's auxiliary stars, grouped by the **job** they do rather than by their column.

    This is the distinction the registry exists for and it is worth stating plainly: ``cát`` and
    ``hung`` are a *display* split — which side of the cell a name is drawn on — and reading them as
    good and bad is the flattening this work was asked to remove. Thiên Mã is cát and modifies how a
    palace comes out rather than supporting it; Thiên Diêu is hung and does the same; Thiên Thương is
    hung and describes the board rather than the person.

    Anything the registry does not know falls back to its published nature, so a star added to the
    engine tomorrow is grouped sensibly rather than dropped — and :func:`fate_reader.aux_stars.audit`
    fails loudly in the same build, which is the half that gets it fixed.
    """
    rows = star_traits.lookup() if table is None else table
    grouped: dict[str, list[str]] = {role: [] for role in ax.ROLES}
    for name in resident_aux_stars(chart, palace):
        role = ax.role_of(name, star_traits.traits_for(name, rows)[1])
        grouped[role].append(name)
    return {role: tuple(names[:MAX_STARS_PER_GROUP]) for role, names in grouped.items()}


def _gender_of(chart: dict) -> str:
    """The chart's gender, normalised, or ``""``.

    Read here rather than plumbed through every caller because the registry's gender condition is a
    property of the *chart*, and a palace body already holds one. An unrecognised or absent value
    means "unknown", which the registry treats as "do not apply the condition" — the alternative
    would withhold a meaning on the strength of a missing input.
    """
    return ax.normalise_gender(str(chart.get("gender", "") or ""))


def aux_star_grades(chart: dict, palace: str) -> dict[str, str]:
    """``{star name: độ sáng word}`` for the auxiliary stars at ``palace`` that carry one.

    Almost always empty, and that is correct: :mod:`fate_reader.aux_star_positional` grades four of
    the engine's ninety auxiliary stars, because those are the four whose doctrine is both real and
    agreed. Read off the chart the engine built rather than recomputed here — the grade is a fact
    about the board, and a second derivation of it is a second answer waiting to disagree.
    """
    out: dict[str, str] = {}
    for star in _palace_dict(chart, palace).get("stars") or []:
        name = _clean(str(star.get("name") or ""))
        grade = str(star.get("bright") or "")
        if name and grade and str(star.get("kind") or "") != "chính":
            out[name] = grade
    return out


def _aux_lines(chart: dict, palace: str, names, *, with_both_sides: bool = True
               ) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...],
                          tuple[str, ...]]:
    """``(meaning lines, boundary lines, withheld, not-in-domain, not-for-gender)``.

    The last three are three kinds of silence and they are kept apart deliberately. *Withheld* means
    the registry has no approved meaning for the star at all; *not in domain* means it has one and
    this palace's axis declines it — either because the axis said so outright or because the star's
    proposition is not native here and nobody wrote a reading for it; *not for gender* means the
    sources state the reading for the other chart. Reporting them as one number would say "we know
    nothing about Văn Xương" when what is true is "we know what Văn Xương means and it says nothing
    about health".

    Ordered by the registry's declared weight so the choice of which three stars get a paragraph is
    explainable — "these carry the most" — rather than "these happened to be first on the board".
    """
    gender = _gender_of(chart)
    readings = []
    withheld: list[str] = []
    not_in_domain: list[str] = []
    not_for_gender: list[str] = []
    grades = aux_star_grades(chart, palace)
    for name in names:
        reading, reason = ax._resolve(name, palace, gender,  # noqa: SLF001 — the paired accessor
                                      grades.get(name, ""))
        if reading is not None:
            readings.append(reading)
            continue
        entry = ax.get(name)
        if entry is None or entry.owner:
            continue
        if reason == ax.SILENCE_GENDER:
            not_for_gender.append(name)
        elif entry.status in ax.SPEAKING_STATUSES:
            not_in_domain.append(name)
        elif entry.status != ax.STATUS_CONTEXT_ONLY:
            # A CONTEXT_ONLY star is not silent — it is spoken about under "Bối cảnh ngoài cung"
            # as a property of the board, so listing it here would report it as a gap twice.
            withheld.append(name)
    readings.sort(key=lambda r: (-r.weight, r.name))

    meanings: list[str] = []
    boundaries: list[str] = []
    for index, reading in enumerate(readings[:MAX_AUX_MEANINGS_PER_GROUP]):
        meanings.append(TPL_AUX_MEANING.format(star=reading.name, domain=reading.domain,
                                               meaning=reading.core))
        if with_both_sides and index < MAX_AUX_BOTH_SIDES:
            meanings.extend(_expression_lines(reading))
        for boundary in reading.boundaries:
            boundaries.append(TPL_AUX_BOUNDARY.format(boundary=boundary))
    return (tuple(meanings), tuple(boundaries), tuple(withheld), tuple(not_in_domain),
            tuple(not_for_gender))


def _expression_lines(reading) -> list[str]:
    """The expression side(s) of one reading, plus the reason when only one of them exists.

    The reason is not decoration. A reader shown one face of a sát tinh and no explanation will
    supply the missing half themselves, which is the failure mode the registry declined to prevent
    by writing the half in — so the explanation is what makes withholding a statement rather than
    a hole.
    """
    if reading.favourable and reading.difficult:
        template = TPL_AUX_BOTH_SIDES_STATE if reading.conditioned else TPL_AUX_BOTH_SIDES
        return [template.format(star=reading.name, grade=reading.grade,
                                favourable=reading.favourable,
                                difficult=reading.difficult)]
    lines: list[str] = []
    if reading.favourable:
        lines.append(TPL_AUX_ONE_SIDE_FAVOURABLE.format(star=reading.name,
                                                        favourable=reading.favourable))
    elif reading.difficult:
        lines.append(TPL_AUX_ONE_SIDE_DIFFICULT.format(star=reading.name,
                                                       difficult=reading.difficult))
    if lines and reading.expression_note:
        lines.append(TPL_AUX_ONE_SIDE_REASON.format(star=reading.name,
                                                    reason=reading.expression_note))
    return lines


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
    # Three populations now, and they are kept apart because they license different sentences. A
    # *relation* was derived from two firings that declared the same (or opposed) dimension, so it
    # may name that dimension. A *star name* carries a published cát/hung nature and may be grouped
    # by it. A *star meaning* comes from :mod:`fate_reader.aux_stars`, already projected into this
    # palace's axis — so it may say what the star means here, and may not say it acts on anything.
    by_role = stars_by_role(chart, palace, table)
    support_stars = named_stars(chart, palace, star_traits.CAT, table)
    pressure_stars = named_stars(chart, palace, star_traits.HUNG, table)
    aux_boundaries: list[str] = []
    aux_withheld: list[str] = []
    aux_not_in_domain: list[str] = []
    aux_not_for_gender: list[str] = []

    support = list(_relations_of(deep, di.REL_REINFORCES))
    if support and theme:
        support.append(TPL_SUPPORT_SYNTHESIS.format(theme=theme))
    if support_stars:
        support.append(TPL_SUPPORT_STARS.format(stars=", ".join(support_stars)))
        support.append(TPL_SUPPORT_NATURE)
    meanings, boundaries, withheld, absent, other_gender = _aux_lines(
        chart, palace, by_role[ax.ROLE_SUPPORT])
    support.extend(meanings)
    aux_boundaries.extend(boundaries)
    aux_withheld.extend(withheld)
    aux_not_in_domain.extend(absent)
    aux_not_for_gender.extend(other_gender)
    if support:
        blocks.append(Block(TITLE_SUPPORT, _dedupe(support)))

    pressure = list(_relations_of(deep, di.REL_LIMITS))
    if pressure and theme:
        pressure.append(TPL_PRESSURE_SYNTHESIS.format(theme=theme))
    if pressure_stars:
        pressure.append(TPL_PRESSURE_STARS.format(stars=", ".join(pressure_stars)))
        pressure.append(TPL_PRESSURE_NATURE)
    meanings, boundaries, withheld, absent, other_gender = _aux_lines(
        chart, palace, by_role[ax.ROLE_PRESSURE])
    pressure.extend(meanings)
    aux_boundaries.extend(boundaries)
    aux_withheld.extend(withheld)
    aux_not_in_domain.extend(absent)
    aux_not_for_gender.extend(other_gender)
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
    # Layer 3 derives more relationships than Layer 4 should tell. A REL_CHANGES_EXPRESSION relation
    # restates the modifier's *own* meaning with the pair named — "Cự Môn (Vượng) làm Thai ra ngoài
    # theo kiểu khác — Thiên hướng của sao biểu hiện thẳng và rõ" — directly under the line that just
    # said the same thing about Cự Môn. Two headings, one insight, and the reader has to work out
    # they are the same. Drop the relation when its payload is a meaning this block already carries;
    # keep it whenever it says something the block has not.
    expression.extend(line for line in _relations_of(deep, di.REL_CHANGES_EXPRESSION,
                                                     di.REL_CONDITIONS)
                      if not any(meaning and meaning in line for meaning in order))
    # An auxiliary MODIFIER reads *after* the tứ hóa and the brightness, because it changes how the
    # core comes out and the tứ hóa is the stronger statement of the same kind. It never reaches the
    # core block, which is what "a phụ tinh does not compete with a chính tinh" means in code rather
    # than in a comment.
    modifier_meanings, boundaries, withheld, absent, other_gender = _aux_lines(
        chart, palace, by_role[ax.ROLE_MODIFIER])
    expression.extend(modifier_meanings)
    aux_boundaries.extend(boundaries)
    aux_withheld.extend(withheld)
    aux_not_in_domain.extend(absent)
    aux_not_for_gender.extend(other_gender)
    if expression:
        if has_core:
            expression.append(TPL_MODIFIER_NOT_THESIS)
        blocks.append(Block(TITLE_EXPRESSION, _dedupe(expression)))

    # -- Bối cảnh ngoài cung ---------------------------------------------------------------------
    context = list(_relations_of(deep, di.REL_REDIRECTS))
    if _clean(architecture_context):
        context.insert(0, TPL_CONTEXT_LEAD.format(context=_clean(architecture_context)))
    # Four stars sit on the same branch on every chart ever built — Thiên Thương on Nô Bộc, Thiên Sứ
    # on Tật Ách, Thiên La on Thìn, Địa Võng on Tuất. A personal meaning for any of them would be a
    # sentence true of everybody, so they are stated as what they are: a property of the board.
    for name in by_role[ax.ROLE_CONTEXT]:
        entry = ax.get(name)
        if entry is None or entry.status != ax.STATUS_CONTEXT_ONLY or not entry.note:
            continue
        context.append(TPL_AUX_BOARD_FACT.format(star=name, reason=entry.note))
    # A star whose meaning is *withheld* also arrives in the CONTEXT group, because a withheld entry
    # has no support/pressure job to be sorted into. Running the same collector over it is what stops
    # Thiên Tài, Thiên Thọ, Lưu Hà, Đẩu Quân and Đường Phù from being silently dropped — which they
    # were, in the first build of this, on all 96 palace bodies. "No star may be forgotten" has to
    # hold at the palace as well as in the audit.
    _, _, withheld, absent, other_gender = _aux_lines(chart, palace, by_role[ax.ROLE_CONTEXT])
    aux_withheld.extend(withheld)
    aux_not_in_domain.extend(absent)
    aux_not_for_gender.extend(other_gender)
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
    basis.extend(_dedupe(aux_boundaries)[:MAX_AUX_BOUNDARIES])
    if aux_withheld:
        basis.append(TPL_MINOR_STAR_NOTE.format(stars=", ".join(_dedupe(aux_withheld))))
    if aux_not_in_domain:
        basis.append(TPL_AUX_NOT_IN_DOMAIN.format(domain=domain,
                                                  stars=", ".join(_dedupe(aux_not_in_domain))))
    if aux_not_for_gender:
        basis.append(TPL_AUX_NOT_FOR_GENDER.format(stars=", ".join(_dedupe(aux_not_for_gender))))
    if basis:
        blocks.append(Block(TITLE_BASIS, _dedupe(basis)))

    return PalaceMechanism(
        palace=palace, domain=domain, base_structure=structure, is_vcd=vcd,
        blocks=tuple(blocks), named_support=support_stars, named_pressure=pressure_stars,
        named_modifier=by_role[ax.ROLE_MODIFIER], named_context=by_role[ax.ROLE_CONTEXT],
        aux_withheld=_dedupe(aux_withheld), aux_not_in_domain=_dedupe(aux_not_in_domain),
        aux_not_for_gender=_dedupe(aux_not_for_gender),
        roles={role: [f.rule_id for f in firings] for role, firings in roles.items() if firings},
    )


def selftest() -> list[str]:
    """Cheap invariants, for the check suite. Returns a list of problems; empty means healthy."""
    from . import causal_guard as cg  # noqa: PLC0415 — only the audit path needs it
    from . import tuvi  # noqa: PLC0415 — only the audit path needs the độ sáng table

    problems: list[str] = []
    for title in BLOCK_TITLES:
        if not title.strip():
            problems.append("empty block title")
    for template in PALACE_TEMPLATES:
        if "{" in template and "}" not in template:
            problems.append(f"malformed template: {template[:40]}")
    if len(set(BLOCK_TITLES)) != len(BLOCK_TITLES):
        problems.append("duplicate block title")
    # No auxiliary role may be a core role: a phụ tinh that could reach the "Cơ chế nền" block would
    # be competing with the resident chính tinh, which is the one thing the body's order forbids.
    for role in ax.ROLES:
        if role in sr.CORE_ROLES:
            problems.append(f"aux role {role} trùng với vai trò lõi")
    problems.extend(ax.selftest())

    # The causal scan belongs here rather than in the registry, and that is not a detail. A meaning
    # is safe or unsafe *as rendered*, and the stem is part of what is rendered: the heading "Giới
    # hạn luận giải" contains ``giải``, a RESOLVES verb, and turned every boundary into a causal
    # claim while the registry's own scan — which did not know the stem — reported clean.
    for name, entry in ax.REGISTRY.items():
        # Every band the star can be read at, not just the unconditional one: a conditioned pair is
        # rendered under a *different* stem (TPL_AUX_BOTH_SIDES_STATE), and this whole block exists
        # because a stem the scan did not know about is how 375 boundaries went unchecked once.
        grades = [""] + sorted(tuvi.aux_brightness_table().get(name, {}).values())
        for palace in ps.PALACE_FRAME:
            for gender in ("", *ax.GENDERS):
                for grade in grades:
                    reading = ax.for_palace(name, palace, gender, grade)
                    if reading is None:
                        continue
                    lines = [TPL_AUX_MEANING.format(star=name, domain=reading.domain,
                                                    meaning=reading.core)]
                    lines.extend(_expression_lines(reading))
                    lines.extend(TPL_AUX_BOUNDARY.format(boundary=b) for b in reading.boundaries)
                    for line in lines:
                        if cg.claims(line, strict=True):
                            problems.append(
                                f"{name} @ {palace} [{grade or 'không mức'}]: "
                                f"câu đã dựng mang tương tác nhân quả")
        if entry.status == ax.STATUS_CONTEXT_ONLY and entry.note:
            line = TPL_AUX_BOARD_FACT.format(star=name, reason=entry.note)
            if cg.claims(line, strict=True):
                problems.append(f"{name}: dòng dữ kiện bàn cờ mang tương tác nhân quả")
    # The gender-withheld line is rendered from names only, but it is still a rendered line and the
    # stem is part of what the guard reads — the lesson the boundary heading taught this module.
    if cg.claims(TPL_AUX_NOT_FOR_GENDER.format(stars="Cô Thần, Quả Tú"), strict=True):
        problems.append("dòng loại trừ theo giới tính mang tương tác nhân quả")
    return problems
