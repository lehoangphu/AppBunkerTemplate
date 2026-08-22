"""The interpretation registry for **every auxiliary star the engine actually places**.

Why this module exists
======================

:mod:`fate_reader.palace_mechanism` shipped with a sentence it had to print on almost every palace::

    Bộ quy tắc hiện dùng chưa gán nghĩa riêng cho từng phụ tinh, nên các sao trên chỉ được nêu ở
    mức có mặt và xếp nhóm theo cát/hung đã công bố, không suy ra sự việc.

That was honest and it was a hole. The engine places **90 auxiliary stars** on every natal board
(:func:`fate_reader.tuvi.star_inventory`), and exactly twelve of them — the vòng Tràng Sinh — had an
approved meaning anywhere in the app. The other seventy-eight reached the reader as a *name in a
list*, sorted into two columns by the cát/hung table in :mod:`fate_reader.star_traits` and given
nothing else. A reader looking at Kình Dương at Tật Ách was told the star is there, told it is
classed hung, and told the ruleset declines to say more.

This module closes that, and the shape of it is the whole argument:

**One registry, not a corpus.** Every star gets *one* atomic core meaning written in the placeholder
voice ("lĩnh vực này"), plus the dimensions it speaks in. The twelve palace readings are then
**derived** — by :mod:`fate_reader.domain_projection`'s existing noun substitution, by the axis
overrides declared here where the generic reading is genuinely wrong, and by the palace's own frame
noun. Nobody hand-writes twelve sentences per star: that is ninety stars × twelve palaces = 1,080
paragraphs to keep true, and a corpus that size is a corpus that rots.

**A role, not a verdict.** ``cát`` and ``hung`` are a *display* split — which column of the board a
name sits in — and reading them as good and bad is the flattening the brief refuses. A star's
:data:`ROLES` entry says what job it does in a reading: it supports, it presses, it modifies how the
core comes out, or it is context that describes the board rather than the person. Thiên Mã is cát
and is not support; Thiên Hình is hung and is a real discipline; Thiên Thương is hung and says
nothing about *this* chart at all (see below).

**Both sides, where doctrine has both.** :class:`AuxStar` carries ``favourable`` and ``difficult``
and the constructor refuses an ``INTERPRETABLE`` star that declares only one. A cát tinh with no
cost and a sát tinh with no use are the two halves of the same error.

**Boundaries are data, not tone.** Every interpretable star declares, in terms, the inferences it
does **not** license — ``Phục Binh`` is not betrayal, ``Địa Kiếp`` is not collapse, ``Đào Hoa`` is
not an affair, ``Thiên Mã`` is not emigration. They are rendered, not merely stored, because a
boundary a reader never sees is a boundary the reader supplies themselves, wrongly.

**Withholding is a status, not a silence.** Four statuses (:data:`STATUSES`) and every one of the
ninety carries exactly one, so :func:`audit` can prove **100 % coverage** without proving that every
star was given a meaning. Six stars are deliberately withheld and each says why:

============  ==================  =============================================================
Thiên Thọ     PRODUCT_DECISION    doctrine reads it as span of life; this product does not read
                                  span of life at all, so the gap is a decision, not a gap.
Thiên Tài     SOURCE_PENDING      placed relative to cung Mệnh; the Vietnamese sources this
                                  ruleset is locked to do not agree on what it means.
Lưu Hà        SOURCE_PENDING      no settled reading in the named work.
Đường Phù     SOURCE_PENDING      no settled reading in the named work.
Đẩu Quân      SOURCE_PENDING      the *placement* is already declared a school split
                                  (``FR_AN_DAU_QUAN_v1.0`` is NEEDS_REVIEW); interpreting a rule
                                  whose position is contested would compound the guess.
Thiên Thương  CONTEXT_ONLY        and Thiên Sứ, Thiên La, Địa Võng — see the next paragraph.
============  ==================  =============================================================

**Four stars are structurally uninformative and saying so is the finding.** Thiên Thương is placed
at ``(menh - 7) % 12`` and Thiên Sứ at ``(menh - 5) % 12``, so on *every chart ever built* Thiên
Thương lands on Nô Bộc and Thiên Sứ on Tật Ách. Thiên La and Địa Võng are nailed to Thìn and Tuất.
None of the four can distinguish one chart from another, so a per-palace meaning for them would be a
sentence that is true of everybody — the most expensive kind of wrong, because it reads as insight.
They are ``CONTEXT_ONLY``: named, explained as a property of the board, and never given a personal
reading.

What this module may not do
===========================

**It writes no causal interaction.** A rendered line names one star and speaks about the palace's
domain. It never says one star acts on another — no ``hóa giải``, no ``chế``, no ``làm mạnh`` — and
:func:`selftest` proves it by running every rendered line for every star at every palace through
:func:`fate_reader.causal_guard.claims` in strict mode. The distinction
:mod:`fate_reader.causal_guard` exists to keep — compositional synthesis is free, doctrinal
interaction needs a named rule — is preserved exactly: this adds ninety *meanings* and zero pairwise
rules.

**It never competes with the core.** No role in :data:`ROLES` is a core role. An auxiliary star
reaches a palace body under support, pressure, expression or context, and
:mod:`fate_reader.palace_mechanism` reads the resident chính tinh first regardless. That ordering is
the brief's, and it is enforced by construction rather than by convention.

**It claims the authority it actually has.** Three separate fields, because they are three separate
questions. ``doctrine`` says whether the star's *semantic field* is settled in the classical
Vietnamese material this ruleset names (:data:`DOCTRINE_LEVELS`). ``fidelity`` says **how far the
published sentence stands from that field** (:data:`FIDELITY_LEVELS`). ``authority`` says who wrote
the *sentence* — and for every star here that is :data:`AUTHORITY_PRODUCT`, because this app reduced
the doctrine to a dimension vocabulary and phrased it. Nothing in this file is source-locked: the
placement records in :mod:`fate_reader.sources` are all ``SOURCE_PENDING`` and a placement source
may never license interpretation anyway (``sources.assert_scope``). Pretending otherwise would be
the exact overclaim that module was built to make impossible.

What v1.1 changed, and why
==========================

``FR_AUX_STAR_PROVENANCE_AUDIT_v1`` measured this registry rather than describing it, and three of
its numbers were the whole finding. They are repeated here because each one is now a rule:

**1. Two thirds of every auxiliary reading had never been projected.** ``core`` is written in the
placeholder voice and was substituted per axis; ``favourable`` and ``difficult`` carry no
placeholder, so the projection ran over them and changed nothing — measured, 69/69 stars printed
*byte-identical* expressions on all five axes. Worse, an axis override replaced ``core`` and left the
two generic expressions in place, so **Địa Kiếp @ Tật Ách** — hand-written for health — still printed
a favourable side nobody had ever read as a sentence about health. So :class:`AxisReading` now lets an
axis override **all three** fields, and an override that supplies only a core **withholds** the two
expressions rather than passing the generic pair through. Withholding is the honest third option and
it is the one the audit asked for.

**2. Noun substitution is not a licence.** ``Quan Phù`` means *quan phi, vướng cửa quan*, which is
faithful; substituting the health axis's noun into it printed *"Nền sức khỏe hay vướng giấy tờ, quy
định và lời ra tiếng vào"*, which is not a sentence anyone can read. Nothing was locally wrong —
doctrine, core and the leak guard all behaved exactly as written — because **the thing being projected
was a noun and not a proposition**. The leak guard could not catch it either: it is a 30-phrase
vocabulary blocklist, and 45 of 45 noun-projected health cores passed it. :attr:`AuxStar.native_axes`
is the missing permission: a star that declares which axes its proposition natively speaks about may
only reach the others through a **written** ``by_axis`` reading, and is silent otherwise.

**3. "Both sides, always" was manufacturing the sentences it was meant to prevent.** Six of the
eleven ungrounded clauses the audit found sat in the ``favourable`` of a sát tinh, because
``__post_init__`` refused an ``INTERPRETABLE`` star that declared only one side and the sources give
a sát tinh only one. The constraint's intent is right — a cát tinh with no cost and a sát tinh with
no use are the same error — so it is kept as a *default* and made escapable exactly once, by naming
the reason: a one-sided star must fill :attr:`AuxStar.one_sided_reason`. Silence you have to justify
in writing is a different thing from silence you can fall into.

**What v1.1 deliberately did not do.** No star was added or removed (coverage stays 90/90), no
Đại vận / Lưu niên was opened, no pairwise interaction rule was written, and **no miếu/hãm condition
was introduced** — see :data:`BRIGHTNESS_DATA_UNAVAILABLE`, which stated that limit as data rather
than leaving it as an unwritten gap. ``ROLES`` stays **global**: the five places where the sources
genuinely read a star differently by palace are expressed through ``by_axis``, which already existed
for exactly that, rather than by giving role five per-axis variants it has not earned.

**What v1.2 then did.** It supplied the missing half. ``FR_AUX_POSITIONAL_STRENGTH_v1.0`` in
:mod:`fate_reader.tuvi` grades the four stars §5.1 named, so the condition v1.1 could only *declare*
can now be *stated*: :attr:`AuxStar.by_state` carries the conditioned expression halves, and Kình
Dương's and Đà La's favourable side — withheld in v1.1 precisely because it could not be qualified —
is published wherever the chart says which branch the star sits on, and stays withheld where it does
not. ``core`` is never conditioned, both halves are required of every band, and nothing here decides
whether a grade is good or bad.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import aux_star_positional as positional
from . import domain_projection as dp
from . import product_interpretation as pi
from . import sources
from . import star_traits
from . import tuvi

AUTHORITY = "FR_AUX_STAR_REGISTRY_v1"

#: Bumped when the *content* of the registry changes — a meaning, a role, a status, a boundary.
REGISTRY_VERSION = "FR_AUX_STAR_REGISTRY_v1.1"

#: The audit this version answers. Named so a reader of a changed sentence can find out why.
ANSWERS_AUDIT = "FR_AUX_STAR_PROVENANCE_AUDIT_v1"


# --- Coverage status: every auxiliary star carries exactly one -------------------------------------

#: A meaning exists and may be read into a palace.
STATUS_INTERPRETABLE = "INTERPRETABLE"
#: The star is real and reportable, but says something about the *board* rather than about the
#: person — so it is named and framed, never given a personal reading.
STATUS_CONTEXT_ONLY = "CONTEXT_ONLY"
#: The doctrine this ruleset is locked to does not settle what the star means. Not a failure, a state.
STATUS_SOURCE_PENDING = "SOURCE_PENDING"
#: Doctrine exists and the product declines to read it. A decision, and it has to be visible as one.
STATUS_PRODUCT_DECISION_REQUIRED = "PRODUCT_DECISION_REQUIRED"

STATUSES: tuple[str, ...] = (STATUS_INTERPRETABLE, STATUS_CONTEXT_ONLY, STATUS_SOURCE_PENDING,
                             STATUS_PRODUCT_DECISION_REQUIRED)

#: The statuses that put a meaning in front of a reader. Everything else is named and explained.
SPEAKING_STATUSES: frozenset = frozenset({STATUS_INTERPRETABLE})


# --- Functional role: the job the star does, which is not its cát/hung column ------------------------

ROLE_SUPPORT = "SUPPORT"
ROLE_PRESSURE = "PRESSURE"
ROLE_MODIFIER = "MODIFIER"
ROLE_CONTEXT = "CONTEXT"

ROLES: tuple[str, ...] = (ROLE_SUPPORT, ROLE_PRESSURE, ROLE_MODIFIER, ROLE_CONTEXT)

#: Where a role's meaning belongs in the palace body, so the reading order is declared here rather
#: than decided by whoever renders it. It is the brief's order:
#: DOMAIN CORE → auxiliary support / pressure → tứ hóa & modifiers → external context → synthesis.
ROLE_READING_ORDER: dict[str, int] = {
    ROLE_SUPPORT: 0, ROLE_PRESSURE: 1, ROLE_MODIFIER: 2, ROLE_CONTEXT: 3,
}

#: The published cát/hung nature a role is consistent with. ``None`` means the role makes no claim
#: about the column — which is the point of having a role at all: Thiên Mã is cát and is a modifier,
#: Thiên Diêu is hung and is a modifier, and neither is a support or a pressure.
ROLE_REQUIRES_NATURE: dict[str, str | None] = {
    ROLE_SUPPORT: star_traits.CAT,
    ROLE_PRESSURE: star_traits.HUNG,
    ROLE_MODIFIER: None,
    ROLE_CONTEXT: None,
}


# --- Provenance: two questions, two fields -----------------------------------------------------------

#: The star's semantic field is uncontested across the classical Vietnamese material.
DOCTRINE_COMMON = "DOCTRINE_COMMON"
#: Sources disagree, or the engine has already declared this star a school split.
DOCTRINE_CONTESTED = "DOCTRINE_CONTESTED"
#: Nothing settled to build on.
DOCTRINE_NONE = "DOCTRINE_NONE"

DOCTRINE_LEVELS: tuple[str, ...] = (DOCTRINE_COMMON, DOCTRINE_CONTESTED, DOCTRINE_NONE)


# --- Semantic fidelity: the distance between the sentence printed and what the source says ---------
#
# ``doctrine`` and ``fidelity`` answer two different questions and the audit found the gap between
# them the hard way: every one of the 69 speaking stars declared ``DOCTRINE_COMMON``, so the field
# discriminated nothing — it was a constant wearing the costume of data — while two stars carried a
# ``note`` saying in terms that their meaning was product interpretation. Only one of the two was
# machine-readable, and it was the wrong one.
#
# These four labels are the audit's own scale, kept byte-identical to it so the registry and the tool
# that judges it cannot drift apart on spelling. They are **not** a quality ranking: a good
# ``PRODUCT_ABSTRACTION_FROM_SOURCE`` is worth more than a timid ``SOURCE_SUPPORTED_SEMANTIC``. They
# say only what can be defended by pointing at a book, and what cannot.

#: The sentence **restates** a semantic field the classical Vietnamese material states in equivalent
#: words. The voice changed; the claim did not.
FIDELITY_SOURCE_SUPPORTED = "SOURCE_SUPPORTED_SEMANTIC"
#: The source speaks at the level of *event or outcome*; the product lifted it to *mechanism or
#: dimension*. Traceable to the source — but **the lift is the product's**, and that is where meaning
#: quietly widens.
FIDELITY_PRODUCT_ABSTRACTION = "PRODUCT_ABSTRACTION_FROM_SOURCE"
#: A reasonable sentence the product thought of. The source is silent on the field being asserted,
#: says something markedly narrower, or — twice here — was *deliberately declined* at an earlier stage.
FIDELITY_PRODUCT_INTERPRETATION = "PRODUCT_INTERPRETATION_ONLY"
#: The named source does not settle the content, and a meaning is nevertheless being published on
#: that base. Distinct from :data:`STATUS_SOURCE_PENDING`, which withholds the meaning outright.
FIDELITY_SOURCE_PENDING = "SOURCE_PENDING"

FIDELITY_LEVELS: tuple[str, ...] = (FIDELITY_SOURCE_SUPPORTED, FIDELITY_PRODUCT_ABSTRACTION,
                                    FIDELITY_PRODUCT_INTERPRETATION, FIDELITY_SOURCE_PENDING)


# --- Gender: the one doctrinal condition the engine has the data to apply ---------------------------
#
# The sources read **Cô Thần chiefly for a male chart and Quả Tú chiefly for a female one**, and the
# registry published both as unconditional global pressure. Unlike miếu/hãm below, nothing technical
# stood in the way — gender is an input to every chart — so this was the only doctrinal condition
# dropped for no reason at all.

GENDER_MALE = "nam"
GENDER_FEMALE = "nữ"
GENDERS: tuple[str, ...] = (GENDER_MALE, GENDER_FEMALE)

_GENDER_ALIASES: dict[str, str] = {
    "nam": GENDER_MALE, "male": GENDER_MALE, "m": GENDER_MALE, "trai": GENDER_MALE,
    "nữ": GENDER_FEMALE, "nu": GENDER_FEMALE, "female": GENDER_FEMALE, "f": GENDER_FEMALE,
    "gái": GENDER_FEMALE, "gai": GENDER_FEMALE,
}


def normalise_gender(value: str) -> str:
    """The chart's gender as this module names it, or ``""`` when it is unknown or unrecognised.

    Unknown is a real state and it is not the same as "does not match": a caller with no chart in
    hand (the audit tool, the selftest) must still see every star, so a gender condition is applied
    only when a gender is actually known. Silence bought by an absent input is the worst kind.
    """
    return _GENDER_ALIASES.get((value or "").strip().casefold(), "")


# --- Miếu / hãm: a named data limit, deliberately not filled in -------------------------------------

#: What the auxiliary brightness condition rests on, stated so its authority is visible rather than
#: assumed. The sources read **Kình Dương, Đà La, Hỏa Tinh and Linh Tinh** very differently by
#: position — miếu at tứ mộ for Kình–Đà, at Dần Ngọ Tuất for Hỏa–Linh — and lean on the favourable
#: face at miếu, on the harmful one at hãm.
#:
#: v1.1 could not act on that: the engine's brightness table (``tuvi.BRIGHTNESS_TABLE_ID``) held
#: **the fourteen chính tinh only**, so the registry spoke one global meaning and *said* that it did.
#: v1.2 supplies ``tuvi.AUX_BRIGHTNESS_TABLE_ID`` for exactly these four. That table is deliberately
#: **``SOURCE_PENDING`` and never ``LOCKED``**, and it is a separate table from the chính tinh one so
#: that adopting it cannot quietly lower the provenance of the 168 cells already pinned to a named
#: work. The condition is now stated; the authority behind it is still stated as what it is.
BRIGHTNESS_DATA_AVAILABLE = (
    "Nguồn đọc Kình Dương, Đà La, Hỏa Tinh và Linh Tinh nặng nhẹ khác nhau theo miếu/hãm. Bảng độ "
    "sáng phụ tinh của sản phẩm (SOURCE_PENDING, không khóa nguồn) chấm bốn sao này, nên registry "
    "điều kiện hóa hai vế biểu hiện theo vị trí — nghĩa nền thì không đổi theo vị trí.")

#: Kept under its old name so nothing that cites the v1.1 limit silently loses its referent. It
#: describes the state the registry was in, and is no longer what the registry does.
BRIGHTNESS_DATA_UNAVAILABLE = (
    "Nguồn đọc Kình Dương, Đà La, Hỏa Tinh và Linh Tinh nặng nhẹ khác nhau theo miếu/hãm. Bảng độ "
    "sáng của engine chỉ có cho chính tinh, nên registry này không điều kiện hóa theo vị trí và "
    "phát ngôn một nghĩa chung — đây là hạn chế dữ liệu đã khai, không phải một lựa chọn luận giải.")

#: The boundary line the four brightness-conditioned stars carry when the caller does **not** know
#: the position, so a reader of the sentence sees the limit at the same time as the sentence rather
#: than in a document they will never open.
BRIGHTNESS_BOUNDARY = ("Nguồn đọc sao này nặng nhẹ khác nhau theo miếu hãm; lá số ở đây chưa cho "
                       "biết vị trí, nên câu này nói ở mức chung cho mọi vị trí.")

#: The same boundary once the position **is** known and the sentence was conditioned on it. It is a
#: separate constant rather than a rewrite because both states are real and they say opposite
#: things: leaving the unconditional wording in a conditioned paragraph tells the reader the grade
#: could not be applied, in the one sentence that just applied it.
BRIGHTNESS_BOUNDARY_GRADED = (
    "Mức sáng ở đây nói về cách biểu hiện mạnh hay khó, không phải tốt hay xấu, và không suy ra một "
    "sự việc đã định trước.")

#: The four the sources condition on brightness. Named as data so :func:`selftest` can prove each one
#: actually carries the boundary — a limitation that is documented in a docstring and absent from the
#: rendered text is a limitation the reader never learns about.
BRIGHTNESS_CONDITIONED: frozenset = frozenset({"Kình Dương", "Đà La", "Hỏa Tinh", "Linh Tinh"})

#: Who wrote the sentence. Every meaning in this file is the app's own phrasing of a doctrinal field,
#: so this is the only value used — and it is a field rather than a constant so a future
#: source-locked meaning can say so without the reader having to know the file's history.
AUTHORITY_PRODUCT = pi.AUTHORITY_PRODUCT_INTERPRETATION
#: A statement about the board's geometry, not an interpretation. Used by ``CONTEXT_ONLY`` stars.
AUTHORITY_ENGINE_FACT = "ENGINE_FACT"

AUTHORITIES: tuple[str, ...] = (AUTHORITY_PRODUCT, AUTHORITY_ENGINE_FACT)

#: The work every doctrinal field here is attributed to. It is the same work the placement records
#: name, and it is named for attribution only: no page is pinned, so nothing here is source-locked.
DOCTRINE_WORK_ID = "WORK_THAI_THU_LANG_TVDSTB"

#: Interpretation is a scope of its own and no placement record may license it. Carried so a reader
#: of a registry entry can see *which* rule refuses the shortcut rather than being told it exists.
INTERPRETATION_SCOPE = sources.SCOPE_INTERPRETATION
#: The review status every doctrinal attribution here honestly holds: the work is named, the page is
#: not, and the scope would be wrong even if it were.
REVIEW_STATUS = sources.REVIEW_SOURCE_PENDING


class RegistryError(ValueError):
    """An entry that claims more than its fields support."""


@dataclass(frozen=True)
class AxisReading:
    """One axis's own reading of a star — **all three fields**, not just the core.

    The v1 registry let ``by_axis`` replace ``core`` only, and the audit measured what that produced:
    34 axis overrides, every one of them leaving the two generic expressions to walk into the domain
    untouched. **Địa Kiếp @ Tật Ách** was written by hand for the health axis and still printed
    *"quen với việc làm lại, nên bền hơn sau mỗi lần hao"* — a sentence nobody had ever read as a
    sentence about health, under a heading that said it was one.

    So an override carries what it has and no more. ``favourable`` and ``difficult`` left empty are
    **withheld in that axis**, not inherited: if the generic core was wrong enough here to need
    rewriting, the generic expressions are not automatically right.
    """

    core: str
    favourable: str = ""
    difficult: str = ""

    def texts(self) -> tuple[str, ...]:
        return tuple(t for t in (self.core, self.favourable, self.difficult) if t)


def _as_axis_reading(value: "AxisReading | str | None") -> "AxisReading | None":
    """Accept the plain-string shorthand for a core-only override, normalise to one type."""
    if value is None:
        return None
    if isinstance(value, AxisReading):
        return value
    return AxisReading(core=value)


@dataclass(frozen=True)
class AuxStar:
    """One auxiliary star, as data.

    ``core``, ``favourable`` and ``difficult`` are written in the **placeholder voice** — they say
    "lĩnh vực này" and let :func:`fate_reader.domain_projection.substitute_noun` name the domain.
    That is what makes one entry serve twelve palaces without twelve entries, and it is why
    :func:`selftest` insists on the placeholder being present: a sentence that names a domain here
    has hard-coded one palace's reading into every palace.
    """

    name: str
    group: str
    role: str
    status: str
    #: ``pi.DIM_*`` ids, from the closed vocabulary. Never empty for an interpretable star: the
    #: dimensions are what let the axis contract decide the star has nothing to say here.
    dimensions: tuple[str, ...] = ()
    core: str = ""
    favourable: str = ""
    difficult: str = ""
    #: The inferences this star does **not** license, in terms. Rendered, not merely stored.
    boundaries: tuple[str, ...] = ()
    #: Per-axis semantic override, as an :class:`AxisReading` (a bare ``str`` is accepted as a
    #: core-only shorthand). ``None`` means *withhold in this axis* — a real answer, and the honest
    #: one when a star's field has no reading in that domain at all.
    by_axis: dict[str, "AxisReading | str | None"] = field(default_factory=dict)
    #: **The semantic permission for domain projection.** The axes whose domain this star's base
    #: proposition natively speaks about. Empty means the proposition is genuinely domain-neutral and
    #: swapping the noun is enough. Non-empty is a *closed list*: in any other axis the proposition
    #: may not be carried across by noun substitution alone — that axis must supply its own written
    #: ``by_axis`` reading, or the star is silent there.
    #:
    #: This exists because the audit proved the previous guard could not do the job. ``dp.leaks`` is a
    #: 30-phrase vocabulary blocklist, and **45 of 45** cores noun-projected into the health axis
    #: passed it: a proposition belonging wholly to another domain gets through as long as it avoids
    #: thirty nouns. A permission is checked before the substitution rather than after it, so it
    #: cannot be evaded by phrasing.
    native_axes: tuple[str, ...] = ()
    #: The chart gender the doctrinal reading is stated for. Empty means both, which is every star
    #: but two. Applied only when the caller actually knows the chart's gender.
    gender: str = ""
    #: Why only one expression side is published. Required when one is missing, and refused when both
    #: are present — a one-sided star must say which half the source declined to give it.
    one_sided_reason: str = ""
    #: Per-**positional-state** override of the two expression halves, keyed by the brightness band
    #: (:data:`fate_reader.product_interpretation.BRIGHTNESS_BANDS`) → ``(favourable, difficult)``.
    #:
    #: Only the four stars :mod:`fate_reader.aux_star_positional` adopts carry this, and it exists
    #: to remove an over-claim rather than to add detail: doctrine grants Kình Dương's *"quyết
    #: đoán, dám cắt phần thừa"* **conditionally on position**, and until there was a table this
    #: registry printed it unconditionally on every chart.
    #:
    #: ``core`` is deliberately **not** conditioned. The star's base meaning is the same star at
    #: every branch; what moves is how cleanly and at what cost that meaning comes out. Conditioning
    #: the core would make Kình Dương at Thìn a different star from Kình Dương at Tý, which is not
    #: what a độ sáng grade says.
    by_state: dict[str, tuple[str, str]] = field(default_factory=dict)
    doctrine: str = DOCTRINE_COMMON
    #: How far the published sentence stands from what the named source states. Required of every
    #: star that speaks, so the honest answer is a value rather than an omission.
    fidelity: str = ""
    authority: str = AUTHORITY_PRODUCT
    #: Selection weight when a palace carries more stars than a block may name. Declared, so the
    #: choice is explainable rather than alphabetical.
    weight: int = 50
    #: Set when the meaning is owned by another module, so this registry defers instead of
    #: publishing a second answer for the same star.
    owner: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "by_axis",
                           {axis: _as_axis_reading(value) for axis, value in self.by_axis.items()})
        if self.group not in tuvi.AUX_STAR_GROUPS:
            raise RegistryError(f"{self.name}: group {self.group!r} không có trong engine")
        if self.role not in ROLES:
            raise RegistryError(f"{self.name}: role {self.role!r} không hợp lệ")
        if self.status not in STATUSES:
            raise RegistryError(f"{self.name}: status {self.status!r} không hợp lệ")
        if self.doctrine not in DOCTRINE_LEVELS:
            raise RegistryError(f"{self.name}: doctrine {self.doctrine!r} không hợp lệ")
        if self.fidelity and self.fidelity not in FIDELITY_LEVELS:
            raise RegistryError(f"{self.name}: fidelity {self.fidelity!r} không hợp lệ")
        if self.gender and self.gender not in GENDERS:
            raise RegistryError(f"{self.name}: giới tính {self.gender!r} không hợp lệ")
        if self.authority not in AUTHORITIES:
            raise RegistryError(f"{self.name}: authority {self.authority!r} không hợp lệ")
        for dim in self.dimensions:
            if dim not in pi.DIMENSIONS:
                raise RegistryError(f"{self.name}: dimension {dim!r} ngoài từ vựng đã đóng")
        for axis_id in self.by_axis:
            if axis_id not in dp.AXIS_IDS:
                raise RegistryError(f"{self.name}: axis {axis_id!r} không hợp lệ")
        for axis_id in self.native_axes:
            if axis_id not in dp.AXIS_IDS:
                raise RegistryError(f"{self.name}: trục bản địa {axis_id!r} không hợp lệ")

        speaks = self.status in SPEAKING_STATUSES and not self.owner
        if speaks:
            if not self.dimensions:
                raise RegistryError(f"{self.name}: INTERPRETABLE mà không khai chiều luận giải")
            if not self.core.strip():
                raise RegistryError(f"{self.name}: INTERPRETABLE mà không có nghĩa nền")
            # Both halves are still the default, and the reason is unchanged: a cát tinh with no cost
            # and a sát tinh with no use are the same error. What changed is that the rule may now be
            # escaped **in writing**. The audit found six of its eleven ungrounded clauses sitting in
            # the favourable of a sát tinh, and named the cause: doctrine often gives such a star one
            # face, and a constructor that refused one face was applying structural pressure to
            # invent the other. A registry that forces a sentence is not stricter than one that
            # allows a justified silence — it is louder about the same gap.
            if not self.favourable.strip() and not self.difficult.strip():
                raise RegistryError(f"{self.name}: INTERPRETABLE mà không có mặt biểu hiện nào")
            one_sided = not (self.favourable.strip() and self.difficult.strip())
            if one_sided and not self.one_sided_reason.strip():
                raise RegistryError(
                    f"{self.name}: chỉ khai một mặt biểu hiện mà không nói vì sao nguồn không cấp "
                    f"mặt kia")
            if not one_sided and self.one_sided_reason.strip():
                raise RegistryError(f"{self.name}: khai đủ hai mặt mà vẫn giải thích một mặt")
            if not self.boundaries:
                raise RegistryError(f"{self.name}: INTERPRETABLE mà không khai giới hạn luận giải")
            if not self.fidelity:
                raise RegistryError(f"{self.name}: INTERPRETABLE mà không khai mức trung thực nguồn")
            # The one implication that must hold between the two provenance fields, and the whole
            # reason ``doctrine`` is worth carrying: you cannot claim to be *restating* a semantic
            # field that the sources have not settled.
            if self.fidelity == FIDELITY_SOURCE_SUPPORTED and self.doctrine != DOCTRINE_COMMON:
                raise RegistryError(
                    f"{self.name}: {FIDELITY_SOURCE_SUPPORTED} đòi doctrine {DOCTRINE_COMMON}, "
                    f"đang là {self.doctrine}")
            if self.fidelity == FIDELITY_SOURCE_PENDING and self.doctrine == DOCTRINE_COMMON:
                raise RegistryError(
                    f"{self.name}: công bố nghĩa trên nền chưa ngã ngũ thì không được khai "
                    f"{DOCTRINE_COMMON}")
        elif self.fidelity:
            raise RegistryError(f"{self.name}: sao không phát ngôn thì không khai mức trung thực")
        if self.status != STATUS_INTERPRETABLE and self.by_axis:
            raise RegistryError(f"{self.name}: chỉ sao INTERPRETABLE mới có chiếu theo trục")
        if self.status != STATUS_INTERPRETABLE and self.native_axes:
            raise RegistryError(f"{self.name}: chỉ sao INTERPRETABLE mới khai trục bản địa")
        if self.by_state:
            if self.status != STATUS_INTERPRETABLE or self.owner:
                raise RegistryError(f"{self.name}: chỉ sao INTERPRETABLE mới điều kiện theo vị trí")
            for band, pair in self.by_state.items():
                if band not in pi.BRIGHTNESS_BANDS:
                    raise RegistryError(f"{self.name}: mức sáng {band!r} ngoài từ vựng đã có")
                if len(pair) != 2 or not all(str(text).strip() for text in pair):
                    # The same rule as the unconditional pair, for the same reason: a band that
                    # names only the use or only the cost is the half-reading this registry refuses.
                    raise RegistryError(f"{self.name}: mức sáng {band} thiếu một trong hai mặt")
        if self.status == STATUS_CONTEXT_ONLY and self.role != ROLE_CONTEXT:
            raise RegistryError(f"{self.name}: CONTEXT_ONLY phải mang vai trò CONTEXT")
        # A permission list that already contains every axis permits nothing — it reads like a
        # decision and is a no-op, which is exactly the shape of ``doctrine`` before this version.
        if self.native_axes and set(self.native_axes) >= set(dp.AXIS_IDS):
            raise RegistryError(f"{self.name}: khai đủ mọi trục bản địa thì không cấp phép gì cả")

        required_nature = ROLE_REQUIRES_NATURE.get(self.role)
        if required_nature is not None:
            nature = star_traits.CATALOG.get(self.name, ("", star_traits.TRUNG_TINH))[1]
            if nature != required_nature:
                raise RegistryError(
                    f"{self.name}: vai trò {self.role} đòi bảng sao xếp {required_nature}, "
                    f"đang là {nature}")

        for text in self.all_text():
            bad_abs = [w for w in pi.FORBIDDEN_ABSOLUTES if w in text.lower()]
            bad_sub = [w for w in pi.FORBIDDEN_SUBJECTS if w in text.lower()]
            if bad_abs:
                raise RegistryError(f"{self.name}: ngôn ngữ tuyệt đối bị cấm: {sorted(set(bad_abs))}")
            if bad_sub:
                raise RegistryError(f"{self.name}: chủ đề bị cấm: {sorted(set(bad_sub))}")

    def all_text(self) -> tuple[str, ...]:
        """Every string this entry can put in front of a reader."""
        return (*self.unconditional_text(),
                *(text for pair in self.by_state.values() for text in pair))

    def unconditional_text(self) -> tuple[str, ...]:
        """Every string this entry can publish **without knowing the star's position**.

        The distinction is not cosmetic and it is the whole of :data:`RETIRED_CLAUSES`. The
        provenance audit's §5.1 finding against Kình Dương, Đà La, Hỏa Tinh and Linh Tinh was not
        *"this clause is ungrounded"* — it was *"this clause is printed **vô điều kiện** for a
        proposition the sources grant **có điều kiện**"*. A clause retracted for missing its
        condition is permitted again the moment the condition can be stated, and only then, so the
        regression guard reads this surface and never :attr:`by_state`.
        """
        return (self.core, self.favourable, self.difficult, *self.boundaries,
                *(text for reading in self.by_axis.values() if reading is not None
                  for text in reading.texts()),
                self.one_sided_reason, self.note)

    @property
    def one_sided(self) -> bool:
        """True when the sources gave this star one face and the registry declined to invent the other."""
        return bool(self.core) and not (self.favourable.strip() and self.difficult.strip())

    def speaks_for_gender(self, gender: str) -> bool:
        """Whether this star's reading is stated for ``gender``.

        An unknown gender never silences anything: the condition is doctrine's, and applying it on
        the strength of an absent input would withhold a meaning for a reason nobody chose.
        """
        if not self.gender:
            return True
        known = normalise_gender(gender)
        return not known or known == self.gender

    @property
    def nature(self) -> str:
        """The published cát/hung column, from the one table that owns that answer."""
        return star_traits.CATALOG.get(self.name, ("", star_traits.TRUNG_TINH))[1]

    @property
    def placement_source_id(self) -> str:
        """The engine's own placement record for this star — provenance for *where*, not *what*."""
        kind = "vòng" if self.group.startswith("VONG_") else "phụ"
        return sources.source_for_star(self.name, kind)

    def provenance(self) -> dict:
        """Who is responsible for this meaning, stated so it cannot be read as source-locked."""
        return {
            "star": self.name,
            "doctrine": self.doctrine,
            "doctrineWorkId": DOCTRINE_WORK_ID if self.doctrine != DOCTRINE_NONE else "",
            "fidelity": self.fidelity,
            "authority": self.authority,
            "interpretationScope": INTERPRETATION_SCOPE,
            "reviewStatus": REVIEW_STATUS,
            "placementSourceId": self.placement_source_id,
            "sourceLocked": False,
            "owner": self.owner,
        }

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "group": self.group,
            "role": self.role,
            "status": self.status,
            "nature": self.nature,
            "dimensions": list(self.dimensions),
            "core": self.core,
            "favourable": self.favourable,
            "difficult": self.difficult,
            "oneSidedReason": self.one_sided_reason,
            "boundaries": list(self.boundaries),
            "byAxis": {axis: (None if reading is None else
                              {"core": reading.core, "favourable": reading.favourable,
                               "difficult": reading.difficult})
                       for axis, reading in self.by_axis.items()},
            "byState": {band: {"favourable": pair[0], "difficult": pair[1]}
                        for band, pair in self.by_state.items()},
            "positionalState": positional.state_of(self.name),
            "nativeAxes": list(self.native_axes),
            "gender": self.gender,
            "weight": self.weight,
            "owner": self.owner,
            "note": self.note,
            "provenance": self.provenance(),
        }


# --- Shorthand for the closed dimension vocabulary --------------------------------------------------

_ADAPT = pi.DIM_ADAPTATION
_ATTACH = pi.DIM_ATTACHMENT
_ATTENTION = pi.DIM_ATTENTION_FOCUS
_CHANGE = pi.DIM_CHANGE
_DECISION = pi.DIM_DECISION_STYLE
_DEVELOP = pi.DIM_DEVELOPMENT_STYLE
_EFFORT = pi.DIM_EFFORT_COST
_ENERGY = pi.DIM_ENERGY_MANAGEMENT
_ENV = pi.DIM_ENVIRONMENT
_EXPRESS = pi.DIM_EXPRESSION_MODE
_FRICTION = pi.DIM_FRICTION
_INITIATIVE = pi.DIM_INITIATIVE
_INNER = pi.DIM_INNER_STABILITY
_KNOW = pi.DIM_KNOWLEDGE
_PHASE = pi.DIM_LIFE_PHASE_TONE
_RELATION = pi.DIM_RELATIONAL_STYLE
_RESOURCE = pi.DIM_RESOURCE
_SELF = pi.DIM_SELF_DIRECTION
_STABILITY = pi.DIM_STABILITY
_WORK = pi.DIM_WORKING_STYLE

_SELF_AXIS = dp.AXIS_SELF
_CAREER = dp.AXIS_CAREER
_WEALTH = dp.AXIS_WEALTH
_FAMILY = dp.AXIS_FAMILY
_HEALTH = dp.AXIS_HEALTH

_G_TRO = tuvi.GROUP_TRO_SAT
_G_PHU = tuvi.GROUP_PHU_TINH
_G_TS = tuvi.GROUP_VONG_TRANG_SINH
_G_TT = tuvi.GROUP_VONG_THAI_TUE
_G_BS = tuvi.GROUP_VONG_BAC_SI

_SS = FIDELITY_SOURCE_SUPPORTED
_PA = FIDELITY_PRODUCT_ABSTRACTION
_PI = FIDELITY_PRODUCT_INTERPRETATION
_SP = FIDELITY_SOURCE_PENDING

#: The permission list for a star whose base proposition is about standing, paperwork, rank or what
#: is said about a person. Every one of these read as nonsense once the health noun was substituted
#: in — *"Nền sức khỏe hay vướng giấy tờ, quy định và lời ra tiếng vào"* — and the leak guard passed
#: all of them, because the sentence never used a forbidden noun. It never had to.
_NOT_HEALTH: tuple[str, ...] = (_SELF_AXIS, _CAREER, _WEALTH, _FAMILY)


def _interpretable(name, group, role, dims, core, favourable, difficult, boundaries,
                   by_axis=None, weight=50, doctrine=DOCTRINE_COMMON, note="",
                   fidelity=FIDELITY_PRODUCT_ABSTRACTION, native_axes=(), gender="",
                   one_sided_reason="", by_state=None) -> AuxStar:
    return AuxStar(name=name, group=group, role=role, status=STATUS_INTERPRETABLE,
                   dimensions=dims, core=core, favourable=favourable, difficult=difficult,
                   boundaries=boundaries, by_axis=dict(by_axis or {}), doctrine=doctrine,
                   fidelity=fidelity, native_axes=tuple(native_axes), gender=gender,
                   one_sided_reason=one_sided_reason, weight=weight, note=note,
                   by_state=dict(by_state or {}))


def _withheld(name, group, status, note, role=ROLE_CONTEXT, doctrine=DOCTRINE_NONE,
              authority=AUTHORITY_PRODUCT) -> AuxStar:
    return AuxStar(name=name, group=group, role=role, status=status, doctrine=doctrine,
                   authority=authority, note=note, weight=10)


def _deferred(name, group, owner, note) -> AuxStar:
    """A star whose meaning another module already owns. Covered, and deliberately silent here."""
    return AuxStar(name=name, group=group, role=ROLE_MODIFIER, status=STATUS_INTERPRETABLE,
                   owner=owner, note=note, weight=40)


# --- A. Trợ tinh và sát tinh — the fourteen the board leads with -------------------------------------

_TRO_SAT: tuple[AuxStar, ...] = (
    _interpretable(
        "Lộc Tồn", _G_TRO, ROLE_SUPPORT, (_RESOURCE, _STABILITY),
        "lĩnh vực này có nền để dành: phần tích được thường giữ lại được, và nghiêng về giữ chắc "
        "hơn là mở nhanh",
        "biết đủ, có phần dự phòng, ít khi rơi vào cảnh trắng tay ở phần này",
        "dễ giữ quá kỹ, chậm mở rộng và ngại chia phần cho người khác",
        ("Lộc Tồn nói về nền giữ và mức dự phòng, không suy ra một mức của cải cụ thể.",),
        {_HEALTH: AxisReading(
             "Nền sức khỏe có phần dự trữ: sức bền tích lại được theo thời gian, và hợp bồi hơn "
             "hợp dồn.",
             "hồi lại đều, và hiếm khi cạn hẳn phần nền",
             "dễ giữ nhịp quá đều, nên phần đẩy lên khi cần thì chậm"),
         _WEALTH: AxisReading(
             "Tài chính có nền giữ: phần vào được thì ở lại, và cách dùng nghiêng về chắc chân hơn "
             "là bung ra.",
             "có phần để dành, và ít khi rơi vào thế trắng tay",
             "dễ giữ quá kỹ, nên phần mở rộng bị chậm"),
         _FAMILY: AxisReading(
             "Quan hệ gần có nền bền: điều đã gây dựng thì giữ được, và ít bị lung lay bởi chuyện "
             "nhất thời.",
             "giữ được người đã thân, và không dễ đổi chỗ đứng",
             "dễ giữ phần mình quá chặt, nên chậm mở cho người mới"),
         # §9's first by-palace exception, expressed where it belongs. At Mệnh the sources put the
         # cô độc / bảo thủ half in the same breath as the lộc, which is a pressure component inside
         # a SUPPORT star. That is an argument for a per-axis *reading*, not for a per-axis role.
         _SELF_AXIS: AxisReading(
             "Đời sống bên trong có nền để dành: giữ chắc phần đã có, và nghiêng về đứng một mình "
             "hơn là dựa vào số đông",
             "biết đủ, và giữ được phần riêng khi bên ngoài đổi",
             "dễ giữ quá kỹ, và dễ khép lại phần đáng lẽ nên chia")},
        fidelity=_SS,
        weight=100),
    _interpretable(
        "Kình Dương", _G_TRO, ROLE_PRESSURE, (_FRICTION, _INITIATIVE),
        "lĩnh vực này có một cạnh sắc: xử lý thẳng và nhanh, kèm chỗ dễ va",
        "",
        "dễ va chạm, dễ làm tổn hao vì đi quá thẳng và quá nhanh",
        ("Kình Dương là điều kiện va chạm của cách biểu hiện, không suy ra thương tích hay tranh "
         "chấp đã định trước.",
         BRIGHTNESS_BOUNDARY),
        {_HEALTH: AxisReading(
             "Nền sức khỏe có nhịp gắt: dùng sức theo lối dứt điểm, nên chỗ hao thường tới nhanh "
             "chứ không tới dần.",
             difficult="dễ đẩy quá mức trong một đợt, và phần hồi lại bị bỏ qua"),
         _WEALTH: AxisReading(
             "Tài chính đi theo lối dứt khoát: vào ra đều nhanh, và quyết định thường đưa ra sớm "
             "hơn là cân nhắc lâu.",
             difficult="dễ quyết trước khi đủ dữ kiện, và phần sửa lại thường tốn hơn phần ban đầu"),
         _FAMILY: AxisReading(
             "Quan hệ gần có chỗ dễ va: nói thẳng nên rõ, nhưng chỗ đau thường nằm ngay ở chỗ đã "
             "nói thẳng.",
             difficult="dễ để lại vết ở chỗ vừa nói rõ, và phần hàn lại cần lâu hơn phần nói")},
        one_sided_reason=(
            "Nguồn có cấp cho Kình Dương nét quyết đoán, nhưng cấp theo điều kiện miếu/hãm. Khi lá "
            "số không cho biết vị trí, vế thuận ở đây sẽ là một mệnh đề có điều kiện đang được phát "
            "ngôn vô điều kiện; registry giữ nó lại thay vì làm thế."),
        # Miếu ở tứ mộ, hãm ở tứ chính — hai mức, và tám ô của sao này chia trọn vào đó. Đây chính
        # là điều kiện mà ``one_sided_reason`` ở trên nói tới: khi biết vị trí thì vế thuận được
        # phát ngôn *kèm* điều kiện, chứ không phải được phát ngôn vô điều kiện.
        by_state={
            "STRONG": ("quyết đoán, dám cắt phần thừa và dám chịu phần khó; cạnh sắc ấy nhắm được "
                       "vào đúng chỗ cần cắt",
                       "vì nhắm được nên cũng dễ dùng quá tay, và chỗ va thường nằm ngay chỗ đã cố "
                       "ý đi thẳng"),
            "WEAK": ("chỗ vướng chỉ đúng phần cần rèn, và cách xử lý học được ở đây thường bền hơn",
                     "cạnh sắc khó nhắm nên hay va vào chỗ không định va, và tốn thêm một lượt để "
                     "gỡ"),
        },
        weight=100),
    _interpretable(
        "Đà La", _G_TRO, ROLE_PRESSURE, (_FRICTION, _EFFORT),
        "lĩnh vực này hay bị kéo dài: việc vướng lại ở khúc giữa và tốn thêm một lượt mới xong",
        "",
        "dễ chậm, dễ dây dưa và tốn sức cho phần lẽ ra đã xong",
        ("Đà La nói về độ ì và độ vướng, không suy ra một trở ngại cụ thể đã định trước.",
         BRIGHTNESS_BOUNDARY),
        {_HEALTH: AxisReading(
             "Nền sức khỏe có phần trì: cái khó ít khi cấp, nhưng lâu tan và hay quay lại.",
             difficult="dễ để một chỗ vướng kéo dài tới mức thành nếp")},
        one_sided_reason=(
            "Nguồn đọc Đà La ở trì trệ, dây dưa và ám hại ngầm, và chỉ cấp mặt thuận theo điều kiện "
            "miếu/hãm. Khi lá số không cho biết vị trí, registry giữ vế thuận lại."),
        by_state={
            "STRONG": ("độ ì thành sức bền: phần dai thì giữ được tới cùng và ít bị lung lay",
                       "vì giữ được nên cũng dễ giữ cả phần đáng bỏ, và chỗ chậm dần thành nếp"),
            "WEAK": ("phần vướng chỉ ra đúng chỗ cần dọn, và cách gỡ đã học thì dùng lại được",
                     "dễ dây dưa ở khúc giữa, nên cùng một phần đó tốn thêm một lượt mới xong"),
        },
        fidelity=_SS,
        weight=100),
    _interpretable(
        "Văn Xương", _G_TRO, ROLE_SUPPORT, (_KNOW, _EXPRESS),
        "lĩnh vực này đi bằng chữ nghĩa và quy củ: có ghi chép, có thứ tự, có cách trình bày rõ",
        "học nhanh, viết và trình bày mạch lạc, giấy tờ gọn gàng",
        "dễ nặng hình thức, chuộng câu chữ hơn phần thực làm",
        ("Văn Xương nói về nếp học và cách diễn đạt, không suy ra một mức thành tựu cụ thể.",),
        {_HEALTH: None,
         # The wealth axis had the noun right and the two expressions wrong: *"Tài chính đi bằng
         # chữ nghĩa và quy củ… **học nhanh**, viết và trình bày mạch lạc"*. Learning speed is not a
         # statement about money, and it was printed under a heading that said it was. Three fields,
         # written together, so the axis reads as one sentence rather than a core plus two visitors.
         _WEALTH: AxisReading(
             "Tài chính đi bằng giấy tờ và quy củ: có ghi chép, có thứ tự, và phần cần chứng minh "
             "thì chứng minh được",
             "sổ sách rõ ràng, nên phần phải giải trình ít khi thành việc khó",
             "dễ nặng phần ghi chép và thủ tục hơn phần quyết định")},
        # Đắc ở Thìn, Tuất, Sửu, Mùi, Tỵ, Hợi; hãm ở sáu ô còn lại — hai bậc, đúng như mục §3.17 của
        # tác phẩm được chọn viết. Nghĩa nền không đổi: cả hai bậc vẫn là "nếp học và cách diễn đạt".
        by_state={
            "STRONG": ("học vào nhanh và trình bày ra mạch lạc, nên phần cần nói cho rõ thì nói "
                       "được rõ",
                       "vì diễn đạt trôi nên dễ tin là đã xong ở chỗ mới chỉ vừa nói xong"),
            "WEAK": ("phải viết lại nhiều lượt nên cái hiểu ở lại lâu hơn, và nếp ghi chép thành "
                     "thói quen thật chứ không phải hình thức",
                     "chữ nghĩa dễ thành phần trình bày, và phần trình bày dễ lấn phần thực làm"),
        },
        fidelity=_SS,
        weight=95),
    _interpretable(
        "Văn Khúc", _G_TRO, ROLE_SUPPORT, (_EXPRESS, _KNOW),
        "lĩnh vực này có phần tài hoa: ứng đối linh hoạt và diễn đạt có duyên",
        "nói và trình bày thuyết phục, xoay được tình thế bằng cách diễn đạt",
        "dễ hoa mỹ, dễ nói hay hơn làm và dễ đổi giọng theo người nghe",
        ("Văn Khúc nói về cách diễn đạt và mức linh hoạt, không suy ra một mức thành tựu cụ thể.",),
        {_HEALTH: None},
        # Cùng mục §3.17 với Văn Xương nên cùng bảng — đó là câu trả lời của tác phẩm cho câu hỏi
        # "chung bảng hay chấm riêng theo ngũ hành", chứ không phải một lựa chọn của sản phẩm.
        by_state={
            "STRONG": ("ứng đối nhanh và đúng lúc, xoay được tình thế bằng cách nói",
                       "vì xoay được nên dễ xoay cả chỗ đáng nói thẳng, và lời dễ đi trước việc"),
            "WEAK": ("không dựa được vào cách nói nên phải dựa vào phần đã làm, và phần ấy chắc hơn",
                     "dễ nói hay hơn làm, và dễ đổi giọng theo người nghe tới mức mất giọng của "
                     "chính mình"),
        },
        fidelity=_SS,
        weight=95),
    _interpretable(
        "Tả Phụ", _G_TRO, ROLE_SUPPORT, (_RELATION, _RESOURCE),
        "lĩnh vực này thường có người đứng bên cạnh gánh bớt một phần việc",
        "dễ nhận được trợ giúp đúng lúc và đúng chỗ",
        "dễ quen dựa, chậm tự đứng một mình khi người bên cạnh vắng",
        ("Tả Phụ nói về khả năng có người đỡ, không suy ra một người cụ thể sẽ xuất hiện.",),
        {_HEALTH: "Nền sức khỏe có chỗ nương: phần chăm sóc từ bên ngoài thường tới đúng lúc."},
        weight=95),
    _interpretable(
        "Hữu Bật", _G_TRO, ROLE_SUPPORT, (_RELATION, _ADAPT),
        "lĩnh vực này thường xoay xở được nhờ có người bên cạnh đỡ một tay",
        "ít khi rơi vào thế không còn ai đỡ",
        "dễ quen được đỡ, nên phần tự quyết hay bị nhường lại cho người khác",
        ("Hữu Bật nói về khả năng được đỡ một tay, không suy ra một người cụ thể sẽ xuất hiện.",),
        {_HEALTH: "Nền sức khỏe có chỗ đỡ: lúc cần sắp lại nhịp sống thì thường có người cùng làm."},
        # Tả Phụ and Hữu Bật are **one** semantic field in the sources — phụ tá, trợ lực — and the
        # differentiator "nhờ cách thu xếp mềm" was the product's, not doctrine's. Two entries that
        # read alike is the honest outcome here: Xương/Khúc are the one pair the sources really do
        # split (văn bài vs khẩu tài), and the product splits them correctly, which is what shows
        # this was a habit rather than a reading.
        weight=95),
    _interpretable(
        "Thiên Khôi", _G_TRO, ROLE_SUPPORT, (_ENV, _KNOW),
        "lĩnh vực này hay gặp trợ duyên từ bên trên: người đi trước hoặc cơ hội tới đúng lúc",
        "được nâng đỡ, và cái khó thường có người chỉ đường",
        "dễ trông vào trợ duyên, nên chậm xây phần nền của chính mình",
        ("Thiên Khôi nói về khả năng gặp trợ duyên, không suy ra một cơ hội đã định trước.",),
        {_HEALTH: "Nền sức khỏe thường được nhắc và được nhắc sớm, trước khi phần hao thành nếp."},
        weight=90),
    _interpretable(
        "Thiên Việt", _G_TRO, ROLE_SUPPORT, (_ENV, _ADAPT),
        "lĩnh vực này hay gặp trợ duyên ở phần kín: người đỡ thường tới lặng lẽ hơn là ồn ào",
        "được đỡ đúng lúc mà ít phải mở lời",
        "dễ trông vào phần được đỡ, nên chậm dựng phần nền của chính mình",
        ("Thiên Việt nói về khả năng gặp trợ duyên, không suy ra một cơ hội đã định trước.",),
        {_HEALTH: "Nền sức khỏe hay được nhắc từ phía kín: phần cần chú ý thường tới qua người bên "
                  "cạnh trước khi tự mình thấy."},
        # Nguồn phân biệt Khôi/Việt theo dương quý – âm quý (ngày – đêm), không theo "chủ đích vs
        # bất ngờ". "Cửa mở bất ngờ / gặp may đúng lúc" là một trường nghĩa khác do sản phẩm đặt ra;
        # cặp này giữ đúng một trường nghĩa quý nhân, khác nhau ở chỗ hiển và kín.
        weight=90),
    _interpretable(
        "Địa Không", _G_TRO, ROLE_PRESSURE, (_CHANGE, _ATTACH),
        "lĩnh vực này có chỗ trống: điều tưởng nắm chắc lại tuột, và ý nghĩ thường đi trước thực tế",
        "",
        "dễ hụt, dễ theo ý tưởng mà bỏ phần nền, và dễ mất cái tưởng đã chắc",
        ("Địa Không nói về độ trống và độ hụt của một tính toán, không suy ra mất mát đã định "
         "trước.",),
        {_HEALTH: AxisReading(
             "Nền sức khỏe có phần hụt: sức tưởng còn thì lại hết trước dự tính.",
             difficult="dễ tính sai phần còn lại, nên nghỉ muộn hơn lúc đáng nghỉ"),
         _WEALTH: AxisReading(
             "Tài chính có chỗ trống: tính toán tưởng chắc lại không thành, và phần dự kiến hay "
             "lệch so với phần thực nhận.",
             difficult="dễ dựng kế hoạch trên phần chưa cầm, nên hụt ở đúng chỗ đã tin"),
         _FAMILY: AxisReading(
             "Quan hệ gần có chỗ hẫng: điều tưởng đã hiểu nhau lại không như mình nghĩ.",
             difficult="dễ tin là đã nói rõ trong khi phần quan trọng chưa từng được nói")},
        one_sided_reason=(
            "Vế thuận cũ đọc chữ 空 theo nghĩa buông chấp của nhà Phật. Trong Tử Vi, Địa Không là "
            "hư không và mưu sự bất thành, và nguồn không cấp cho sao này một mặt thuận **ở mức "
            "toàn cục** — nó chỉ cấp theo điều kiện đắc địa. Khi lá số không cho biết vị trí, vế "
            "thuận ở đây sẽ là một mệnh đề có điều kiện đang được phát ngôn vô điều kiện; registry "
            "giữ nó lại thay vì làm thế."),
        # Đúng cái điều kiện mà ``one_sided_reason`` vừa nêu. Mục §3.21 của tác phẩm được chọn cho
        # Không/Kiếp đắc địa ở tứ sinh và đọc mức ấy là "hoạnh phát, hoạnh phá" — được thì được
        # nhanh, mất cũng nhanh. Đó là lý do vế thuận ở bậc STRONG luôn đi kèm cái giá của nó ngay
        # trong vế nghịch, chứ không phải một lời chúc.
        by_state={
            "STRONG": ("chỗ trống thành chỗ xoay: dám rời lối cũ nên mở được đường mà cách chắc "
                       "chân không mở ra",
                       "mở nhanh thì cũng sập nhanh, và phần vừa dựng dễ mất ngay ở chỗ vừa được"),
            "WEAK": ("chỗ hụt lặp lại chỉ đúng phần đang dựng trên nền chưa có, và một khi nhận ra "
                     "thì ít khi dựng lại y như cũ",
                     "dễ hụt ở đúng chỗ đã tin là chắc, nên phần dựng lại tốn hơn phần ban đầu"),
        },
        weight=100),
    _interpretable(
        "Địa Kiếp", _G_TRO, ROLE_PRESSURE, (_EFFORT, _FRICTION),
        "lĩnh vực này có chỗ hao: phần công sức bỏ ra hay rơi rớt trên đường trước khi tới đích",
        "",
        "dễ hao ngầm, và phần đã tích được dễ vơi đi mà khó chỉ ra vơi ở đâu",
        ("Địa Kiếp là điều kiện hao hụt của cách biểu hiện, không suy ra một biến cố sụp đổ đã "
         "định trước.",
         "Địa Kiếp nói về cái giá phải trả trên đường đi, không kết luận về mức có hay mất của "
         "một người.",),
        {_HEALTH: AxisReading(
             "Nền sức khỏe hao trước khi thấy: sức đi mất trên đường chứ không mất ở đích.",
             difficult="dễ mệt mà không chỉ ra được mệt vì đâu, nên phần bù thường tới muộn"),
         _WEALTH: AxisReading(
             "Tài chính có chỗ rò: phần làm ra hao bớt trên đường, và chỗ hao thường không nằm ở "
             "khoản lớn.",
             difficult="dễ bỏ qua phần rò vì mỗi lần đều nhỏ, cho tới lúc cộng lại"),
         _FAMILY: AxisReading(
             "Quan hệ gần tốn phần vun đắp: công bỏ ra hay rơi rớt trước khi thành cái người kia "
             "nhận được.",
             difficult="dễ thấy mình đã cố nhiều mà phần bên kia nhận được lại ít")},
        one_sided_reason=(
            "Nguồn đọc Địa Kiếp ở kiếp đoạt, hao tán, mất trên đường. Vế thuận cũ là khung phục "
            "hồi do sản phẩm đọc thêm, và nó là câu từng được in nguyên văn ở cả năm trục — kể cả "
            "trục sức khoẻ, nơi sao này đã có một nghĩa nền viết riêng. Nguồn có cấp cho sao này "
            "một mặt thuận, nhưng chỉ theo điều kiện đắc địa, nên vế thuận vẫn bị giữ lại khi lá "
            "số không cho biết vị trí."),
        # Cùng mục §3.21 với Địa Không nên cùng bảng và cùng cách đọc "hoạnh phát, hoạnh phá".
        by_state={
            "STRONG": ("phần hao được tính vào từ đầu, nên vẫn dám làm cái tốn và làm cho tới nơi",
                       "vì dám tốn nên cũng dễ tốn quá tay, và phần được thường đi cùng phần mất "
                       "trong cùng một lượt"),
            "WEAK": ("chỗ rò lộ ra ở đâu thì vá được ở đó, và cách vá đã học thì dùng lại được",
                     "hao ngầm và đều, nên tới lúc thấy thì đã hao suốt một quãng dài"),
        },
        weight=100),
    _interpretable(
        "Hỏa Tinh", _G_TRO, ROLE_PRESSURE, (_INITIATIVE, _ENERGY),
        "lĩnh vực này bốc theo đợt: khởi rất mạnh rồi hạ nhanh, ít khi giữ đều",
        "dám xông, dứt điểm nhanh và mở được thế bí bằng một nhịp mạnh",
        "dễ nóng, dễ đứt đoạn và dễ đốt hết sức ở đoạn đầu",
        ("Hỏa Tinh nói về nhịp bốc và hạ, không suy ra tai nạn hay biến cố cụ thể.",
         BRIGHTNESS_BOUNDARY),
        {_HEALTH: AxisReading(
             "Nền sức khỏe chạy theo đợt: bùng lên rồi hạ, nên phần hồi lại là chỗ cần giữ.",
             "có sức bật rõ khi cần dồn một đợt",
             "dễ đốt hết phần dự trữ ở đoạn đầu, nên đoạn sau hụt"),
         _WEALTH: AxisReading(
             "Tài chính đi theo đợt: được thì được nhanh, và cũng vơi nhanh nếu không có nhịp giữ.",
             "mở được thế bí bằng một nhịp dứt điểm",
             "dễ vơi nhanh vì phần giữ không theo kịp phần vào"),
         _FAMILY: AxisReading(
             "Quan hệ gần dễ nóng: chuyện bùng lên nhanh, và cũng nguội nhanh nếu không ai quay "
             "lại nói tiếp.",
             "nói ra ngay nên ít chuyện tồn đọng lâu",
             "dễ để một lần nóng làm hỏng phần đã dựng lâu")},
        # Ba mức, vì bảng chấm hỏa/linh theo tam hợp cục nên có cả ô bình hòa.
        by_state={
            "STRONG": ("nhịp mạnh ấy mở được thế bí, và cái đà tạo ra thường đủ để đi tiếp",
                       "vì bốc mạnh nên đoạn hạ cũng rõ, và phần chưa kịp nguội dễ va vào lượt kế"),
            "NEUTRAL": ("nhịp bốc vừa phải nên còn chỗ chủ động chọn lúc dùng",
                        "vì không nổi bật nên phải cố ý mới thành đà; để tự nhiên thì tắt sớm"),
            "WEAK": ("vì phải xoay xở nên cách giữ nhịp học được ở đây thường kỹ hơn",
                     "đà lên khó thành, dễ đốt sức ở đoạn đầu rồi hụt đúng đoạn cần"),
        },
        fidelity=_SS,
        weight=100),
    _interpretable(
        "Linh Tinh", _G_TRO, ROLE_PRESSURE, (_INNER, _FRICTION),
        "lĩnh vực này có chỗ âm ỉ: phần khó ít khi nổ ra mà đọng lại bên trong",
        "chịu được lâu, và giữ được bề ngoài yên khi bên trong đang căng",
        "dễ tích lại phần chưa nói ra, nên cái khó lâu tan và hay trở lại",
        ("Linh Tinh nói về mức đọng lại bên trong, không suy ra một sự việc đã định trước.",
         BRIGHTNESS_BOUNDARY),
        {_HEALTH: AxisReading(
             "Nền sức khỏe giữ phần căng lại bên trong, nên nó hiện ra muộn hơn lúc nó bắt đầu.",
             "chịu tải được lâu mà bề ngoài vẫn giữ được yên",
             "dễ biết muộn, vì dấu hiệu chỉ hiện khi phần tích đã đủ dày"),
         _FAMILY: AxisReading(
             "Quan hệ gần có phần không nói ra: điều khó đọng lại bên trong nên người kia thường "
             "biết muộn.",
             "giữ được hòa khí trong lúc bên trong đang căng",
             "dễ để phần chưa nói tích lại tới mức khó gỡ bằng một lần nói")},
        by_state={
            "STRONG": ("phần đọng lại thành sức ngầm: giữ được lâu mà không cần phô ra",
                       "vì giữ được nên cái căng cũng lâu tan, và người ngoài biết muộn hơn"),
            "NEUTRAL": ("mức đọng vừa phải nên còn kịp nói ra trước khi nó thành nếp",
                        "vì không rõ nên dễ bị bỏ qua; phải chủ ý mới thấy phần đang tích"),
            "WEAK": ("chỗ âm ỉ chỉ đúng phần cần nói ra, và một khi đã nói thì gỡ được nhanh",
                     "phần chưa nói ra tích dày hơn, nên cái khó lâu tan và hay trở lại"),
        },
        fidelity=_SS,
        weight=100),
    _interpretable(
        "Thiên Mã", _G_TRO, ROLE_MODIFIER, (_CHANGE, _ADAPT),
        "lĩnh vực này ưa động: đổi môi trường, đổi việc hoặc đổi nhịp thì thông hơn là ngồi yên",
        "xoay chuyển nhanh, hợp với phần việc phải đi và phải đổi",
        "khó ngồi yên, dễ đứt mạch vì đổi liên tục trước khi phần cũ kịp thành nền",
        ("Thiên Mã nói về nhu cầu dịch chuyển và mức ưa đổi, không suy ra việc xuất ngoại hay "
         "chuyển chỗ ở.",),
        # Bỏ vế cụ thể nhất của nguồn (xuất ngoại, chuyển chỗ ở) là quyết định đúng và được giữ.
        # Cái đã sửa là mâu thuẫn diễn đạt: core nói "đổi chỗ" trong khi boundary phủ định "chuyển
        # chỗ ở", nên hai câu cãi nhau ngay trước mắt người đọc kỹ. "Đổi môi trường" nói đúng điều
        # core vẫn luôn định nói, và không đụng vào nghĩa.
        {_HEALTH: AxisReading(
             "Nền sức khỏe hợp với vận động và đổi nhịp; ngồi yên lâu là chỗ hao của người này.",
             "hồi lại nhanh khi được đổi nhịp thay vì được nghỉ hẳn",
             "dễ đổi nhịp liên tục tới mức không đoạn nào đủ dài để thành nền"),
         _WEALTH: AxisReading(
             "Tài chính chạy khi có luân chuyển: nguồn vào gắn với việc đi lại và đổi môi trường "
             "hơn là với việc ngồi một chỗ.",
             "xoay được nhanh khi một hướng tắc",
             "dễ đứt mạch vì đổi hướng trước khi hướng cũ kịp trả phần"),
         _FAMILY: AxisReading(
             "Quan hệ gần cần khoảng động: gắn bó giữ được khi mỗi bên còn chỗ để đi và để đổi.",
             "ít bám chặt, nên người kia còn khoảng thở",
             "dễ để khoảng cách thành nếp, và phần quay lại thì chậm")},
        weight=90),
)


# --- B. Phụ tinh — the forty a complete board carries ------------------------------------------------

_PHU_TINH: tuple[AuxStar, ...] = (
    _interpretable(
        "Đào Hoa", _G_PHU, ROLE_MODIFIER, (_RELATION, _EXPRESS),
        "lĩnh vực này có sức hút: dễ được để ý và dễ mở đường bằng thiện cảm",
        "tạo thiện cảm nhanh, mở quan hệ dễ và được nhớ mặt",
        "dễ bị cuốn theo cảm tình, và khó giữ ranh giới khi được chiều",
        ("Đào Hoa nói về sức hút và mức được chú ý, không suy ra một sự việc tình cảm nào.",),
        {_FAMILY: AxisReading(
             "Quan hệ gần mở bằng thiện cảm: dễ được để ý và dễ bắt đầu, nên phần giữ mới là phần "
             "phải cố ý.",
             "mở đầu nhẹ, và người kia dễ nhận",
             "dễ dừng ở phần mở, nên phần giữ lâu bị bỏ trống"),
         # Câu cũ — "cửa vào thường tới qua người chứ không qua hồ sơ" — là một mệnh đề về cơ chế
         # tuyển dụng, không phải về sức hút. Nguồn nói duyên và sức hút; phần suy ra cách người ta
         # được nhận việc là của sản phẩm.
         _CAREER: AxisReading(
             "Công việc có phần được để ý: thiện cảm mở đường nhanh, nên phần giữ nhịp mới là phần "
             "phải cố ý.",
             "được nhớ mặt, và phần hợp tác thường mở ra dễ",
             "dễ được để ý hơn phần việc đã làm, nên phần thực làm dễ bị nói tới sau")},
        # Sức hút và mức được chú ý không có cách đọc riêng ở nền sức khoẻ hay ở tài chính, và thay
        # danh từ vào thì ra "Tài chính có sức hút" — một câu, không phải một nghĩa.
        native_axes=(_SELF_AXIS, _CAREER, _FAMILY),
        fidelity=_SS,
        weight=85),
    _interpretable(
        "Hồng Loan", _G_PHU, ROLE_MODIFIER, (_RELATION, _PHASE),
        "lĩnh vực này có nét vui và nét kết nối, thiên về gắn bó hơn là cạnh tranh",
        "dễ gần, dễ được nhận và giữ được không khí nhẹ",
        "dễ mềm lòng, và dễ nhận phần thiệt để giữ hòa khí",
        ("Hồng Loan nói về sắc thái gắn kết, không suy ra một sự kiện hỷ sự nào.",),
        native_axes=(_SELF_AXIS, _CAREER, _FAMILY),
        weight=80),
    _interpretable(
        "Thiên Hỷ", _G_PHU, ROLE_SUPPORT, (_PHASE, _EXPRESS),
        "lĩnh vực này giữ được nét nhẹ: sau chuyện không vui thường hồi lại tương đối nhanh",
        "tinh thần trở lại nhanh và giữ được sắc thái tích cực",
        "dễ bỏ qua phần đang hỏng vì nhìn về phía sáng quá sớm",
        ("Thiên Hỷ nói về khả năng hồi lại về mặt tinh thần, không suy ra một tin vui cụ thể.",),
        fidelity=_PI,
        weight=70),
    _interpretable(
        "Thiên Khốc", _G_PHU, ROLE_PRESSURE, (_INNER, _EXPRESS),
        "lĩnh vực này hay mang sắc thái nặng lòng: điều chưa xong đọng lại lâu hơn mức cần",
        "nhạy với phần mất mát nên biết giữ gìn cái đang có",
        "dễ nhìn về phía thiếu, và nói ra thì thành than nhiều hơn thành việc",
        ("Thiên Khốc nói về sắc thái cảm xúc của cung, không suy ra tang sự hay biến cố.",),
        weight=70),
    _interpretable(
        "Thiên Hư", _G_PHU, ROLE_PRESSURE, (_STABILITY, _INNER),
        "lĩnh vực này có chỗ rỗng: nhìn bên ngoài thì đủ mà phần lõi chưa chắc",
        "",
        "dễ thấy trống dù đã có, và dễ đánh giá thấp phần mình thực sự nắm",
        ("Thiên Hư nói về khoảng cách giữa vẻ ngoài và phần lõi, không suy ra một thiếu thốn cụ "
         "thể.",),
        one_sided_reason=(
            "Nguồn đọc Thiên Hư ở hư hao, trống rỗng, không thực. Vế thuận cũ là một suy luận đạo "
            "đức của sản phẩm rút ra từ đó, không phải một mặt thuận mà nguồn cấp."),
        weight=70),
    _interpretable(
        "Cô Thần", _G_PHU, ROLE_PRESSURE, (_RELATION, _ATTACH),
        "lĩnh vực này có nét đứng một mình: ít dựa và ít mở ra ngoài",
        "tự lập, chịu được phần việc không ai chia và không cần được đồng tình",
        "dễ xa cách, khó nhận trợ giúp và dễ tự làm cho nặng",
        ("Cô Thần nói về khuynh hướng đứng riêng, không suy ra cảnh sống đơn độc.",),
        {_HEALTH: "Nền sức khỏe thường tự chịu: phần mệt ít được nói ra nên ít được đỡ đúng lúc."},
        # Nguồn Việt ngữ luận Cô Thần chủ yếu cho nam mệnh. Đây là điều kiện doctrine duy nhất từng
        # bị bỏ mà không có lý do kỹ thuật: giới tính là input của mọi lá số, khác hẳn miếu/hãm.
        gender=GENDER_MALE,
        weight=75),
    _interpretable(
        "Quả Tú", _G_PHU, ROLE_PRESSURE, (_RELATION, _INNER),
        "lĩnh vực này có nét lặng: giữ trong lòng nhiều hơn là chia ra",
        "kín kẽ, giữ được phần riêng và không dễ bị lay",
        "dễ để phần nặng ở lại bên trong, nên người ngoài không biết đường mà đỡ",
        ("Quả Tú nói về mức giữ kín, không suy ra cảnh sống đơn độc.",),
        {_HEALTH: "Nền sức khỏe giữ phần khó lại bên trong, nên nó được biết tới muộn."},
        # Đối xứng với Cô Thần: nguồn luận Quả Tú chủ yếu cho nữ mệnh.
        gender=GENDER_FEMALE,
        # "Giữ trong lòng nhiều hơn là chia ra" thay danh từ vào trục tài chính thành "Tài chính có
        # nét lặng: giữ trong lòng nhiều hơn là chia ra", một câu không nói gì về tài chính.
        native_axes=(_SELF_AXIS, _CAREER, _FAMILY),
        weight=75),
    _interpretable(
        "Long Trì", _G_PHU, ROLE_SUPPORT, (_EXPRESS, _ENV),
        "lĩnh vực này có nét nề nếp và đàng hoàng, dễ được nhìn nhận đúng mực",
        "giữ được thể diện và cách hành xử có chừng mực",
        "dễ nặng về giữ hình ảnh, nên chậm nói ra phần đang khó",
        ("Long Trì nói về nếp hành xử, không suy ra một mức được công nhận cụ thể.",),
        weight=60),
    _interpretable(
        "Phượng Các", _G_PHU, ROLE_SUPPORT, (_EXPRESS, _KNOW),
        "lĩnh vực này có phần chỉn chu về hình thức và có gu riêng khá rõ",
        "làm gì cũng gọn mắt, và cái đã làm thường coi được",
        "dễ cầu toàn về bề ngoài, và dễ tốn thêm cho phần không đổi được kết quả",
        ("Phượng Các nói về mức chỉn chu, không suy ra một mức được công nhận cụ thể.",),
        weight=60),
    _interpretable(
        "Hoa Cái", _G_PHU, ROLE_MODIFIER, (_EXPRESS, _ATTENTION),
        "lĩnh vực này có nét nổi trội và hơi cách biệt, thiên về chiều sâu riêng hơn là hòa vào số "
        "đông",
        "có bản sắc riêng và giữ được phần độc lập trong cách nghĩ",
        "dễ tách khỏi số đông, và dễ bị hiểu là khó gần",
        ("Hoa Cái nói về mức khác biệt trong cách thể hiện, không suy ra tài năng hay địa vị.",),
        weight=60),
    _interpretable(
        "Kiếp Sát", _G_PHU, ROLE_PRESSURE, (_FRICTION, _EFFORT),
        "lĩnh vực này có chỗ bị cắt ngang: cái khó thường tới đột ngột hơn là báo trước",
        "",
        "dễ trở tay không kịp, và mất thêm vì phải xử lý gấp",
        ("Kiếp Sát nói về độ đột ngột của cái khó, không suy ra tai họa hay biến cố cụ thể.",),
        one_sided_reason=(
            "Nguồn đọc Kiếp Sát ở tai ương tới đột ngột và bị cướp đoạt. Vế thuận cũ không có "
            "trong nguồn — nó là mặt thuận được viết ra để lấp một ô trống mà ràng buộc cũ bắt "
            "phải lấp."),
        weight=75),
    _interpretable(
        "Phá Toái", _G_PHU, ROLE_PRESSURE, (_STABILITY, _FRICTION),
        "lĩnh vực này hay vụn: một việc dễ tách ra thành nhiều mảnh nhỏ phải xử lý riêng",
        "chịu được việc lắt nhắt và để ý được chi tiết",
        "dễ tốn sức cho phần vụn, và khó giữ được một mạch liền",
        ("Phá Toái nói về độ vụn của việc, không suy ra đổ vỡ.",),
        weight=65),
    _interpretable(
        "Thiên Đức", _G_PHU, ROLE_SUPPORT, (_INNER, _ENV),
        "lĩnh vực này có phần được che: chỗ khó thường bớt gay hơn mức đáng lẽ",
        "gặp cái khó ở mức chịu được, và hay có đường lui",
        "dễ chủ quan vì phần khó lâu nay vẫn nhẹ hơn dự tính",
        ("Thiên Đức nói về nền đỡ sẵn có, không phải một bảo đảm cho kết quả.",),
        fidelity=_SS,
        weight=65),
    _interpretable(
        "Nguyệt Đức", _G_PHU, ROLE_SUPPORT, (_INNER, _RELATION),
        "lĩnh vực này có nét hiền và có chỗ nương khi cần",
        "được người khác nương tay, và giữ được hòa khí trong lúc căng",
        "dễ nhận phần thiệt, và chậm đòi phần đáng có",
        ("Nguyệt Đức nói về nền đỡ sẵn có, không phải một bảo đảm cho kết quả.",),
        weight=65),
    _withheld(
        "Thiên Tài", _G_PHU, STATUS_SOURCE_PENDING,
        "An theo cung Mệnh cộng chi năm sinh. Các nguồn Việt ngữ mà bộ quy tắc này nêu tên không "
        "thống nhất về nội dung luận giải của sao, nên chưa đủ căn cứ để gán nghĩa.",
        doctrine=DOCTRINE_CONTESTED),
    _withheld(
        "Thiên Thọ", _G_PHU, STATUS_PRODUCT_DECISION_REQUIRED,
        "Doctrine đọc sao này theo hướng độ dài đời người. Sản phẩm không đọc chủ đề đó ở bất kỳ "
        "đâu, nên đây là một quyết định của sản phẩm chứ không phải thiếu nguồn.",
        doctrine=DOCTRINE_COMMON),
    _interpretable(
        "Thiên Hình", _G_PHU, ROLE_PRESSURE, (_FRICTION, _DECISION),
        "lĩnh vực này có kỷ luật cứng và ranh giới rõ, kèm chỗ dễ căng vì ranh giới đó",
        "nghiêm, giữ nguyên tắc và hợp với phần việc cần đúng chuẩn",
        "dễ khắt khe với mình và với người, nên chỗ va thường là chỗ nguyên tắc",
        ("Thiên Hình nói về độ nghiêm và chỗ căng, không suy ra chuyện pháp lý hay thương tật.",),
        {_HEALTH: "Nền sức khỏe chịu tải theo lối siết: giữ kỷ luật tốt, nhưng ít cho mình khoảng "
                  "chùng.",
         # §9 lần thứ hai, và là ví dụ rõ nhất cho câu trả lời "role giữ toàn cục". Ở Quan Lộc nguồn
         # đọc Thiên Hình là LỢI cho nghề luật – y – quân, tức vai thực tế nghiêng về SUPPORT. Điều
         # đó diễn đạt được trọn vẹn bằng một nghĩa theo trục; đổi role theo miền thì phải đụng vào
         # ROLE_READING_ORDER và vào khẳng định "không vai phụ tinh nào là vai lõi", để đổi lấy đúng
         # một sắc thái mà by_axis đã nói được.
         _CAREER: AxisReading(
             "Công việc có kỷ luật cứng và ranh giới rõ, hợp với phần việc phải theo chuẩn và phải "
             "phân định đúng sai",
             "giữ được chuẩn khi việc đòi chuẩn, và không ngại phần phải nói rõ đúng sai",
             "dễ siết chặt phần quy trình, nên chỗ va trong việc thường là chỗ nguyên tắc chứ "
             "không phải chỗ năng lực")},
        # Đắc ở Dần, Thân, Mão, Dậu — mục §3.31 của tác phẩm được chọn, đọc mức ấy là "dũng mãnh,
        # có oai phong". Bảng kia (Dần, Mão, Dậu, Tuất) là của dòng Trung Châu và nằm ở cột đối
        # chiếu. Nghĩa nền không đổi ở cả hai bậc: vẫn là độ nghiêm và chỗ căng.
        by_state={
            "STRONG": ("nghiêm mà có uy: ranh giới đặt ra thì giữ được, và phần phải phân định "
                       "đúng sai thì phân định được",
                       "uy ấy dễ thành sắc, nên chỗ va thường là chỗ nguyên tắc chứ không phải "
                       "chỗ bất đồng thật"),
            "WEAK": ("chỗ căng lặp lại chỉ đúng ranh giới còn đang thiếu, và ranh giới dựng sau "
                     "thường sát hơn ranh giới dựng đầu",
                     "dễ siết mình trước rồi mới siết người, và phần siết ấy ít khi đổi được điều "
                     "đang làm mình căng"),
        },
        fidelity=_SS,
        weight=80),
    _interpretable(
        "Thiên Diêu", _G_PHU, ROLE_MODIFIER, (_RELATION, _EXPRESS),
        "lĩnh vực này có nét mềm và khéo, kèm chỗ dễ nghiêng theo cảm tính",
        "tinh ý, đọc được không khí và thu xếp được bằng cách mềm",
        "dễ chiều theo cảm giác lúc đó, và dễ mờ ranh giới giữa khéo và né",
        ("Thiên Diêu nói về sắc thái mềm và mức nhạy cảm, không suy ra một sự việc trong quan hệ.",),
        {_HEALTH: None},
        # Đắc ở Dần, Mão, Dậu, Tuất — **bảng riêng**, không dùng chung với Thiên Hình. Mục §3.32 đọc
        # mức đắc bằng hình ảnh "sen mọc trong bùn": ở giữa chỗ dễ nhoè mà vẫn không nhoè. Bậc hãm
        # trong nguồn được viết bằng ngôn ngữ luân lý mà sản phẩm không phát ngôn; ở đây nó được đọc
        # lại đúng phần cơ chế — ranh giới mờ đi — chứ không đọc thành một phán xét về con người.
        by_state={
            "STRONG": ("mềm mà không mất mình: ở giữa chỗ dễ nhoè vẫn giữ được ranh giới của "
                       "riêng mình",
                       "vì đọc được không khí nên cũng dễ chiều theo nó, và phần chiều ấy khó "
                       "thấy từ bên trong"),
            "WEAK": ("chỗ nhoè lộ ra tới đâu thì cũng lộ ra đúng ranh giới cần đặt lại tới đó",
                     "dễ nghiêng theo cảm giác lúc đó, nên ranh giới giữa khéo và né mờ dần"),
        },
        weight=75),
    _interpretable(
        "Thiên Y", _G_PHU, ROLE_SUPPORT, (_ADAPT, _INNER),
        "lĩnh vực này có chỗ được chăm: phần đang hỏng thường tìm được cách chữa",
        "biết tìm đúng người và đúng cách khi cần được giúp",
        "dễ trông vào việc sẽ có người chữa giúp, nên chậm sửa từ gốc",
        ("Thiên Y nói về khả năng được chăm sóc đúng lúc, không suy ra một kết luận y khoa.",),
        fidelity=_SS,
        weight=70),
    _interpretable(
        "Thiên Giải", _G_PHU, ROLE_SUPPORT, (_ADAPT, _FRICTION),
        "lĩnh vực này có lối ra: chỗ tắc thường tìm được đường đi tiếp",
        "ít khi bí hẳn, và hay thấy phương án thứ hai",
        "dễ trông vào việc rồi sẽ có lối, nên chậm xử lý phần gốc",
        ("Thiên Giải nói về khả năng tìm được lối ra, không phải một bảo đảm rằng cái khó sẽ hết.",),
        fidelity=_SS,
        weight=60),
    _interpretable(
        "Địa Giải", _G_PHU, ROLE_SUPPORT, (_ADAPT, _ENV),
        "lĩnh vực này thường có điều kiện bên ngoài nới ra đúng lúc",
        "hoàn cảnh hay dịu đi vào lúc cần nhất",
        "dễ đợi hoàn cảnh đổi thay vì tự đổi cách làm",
        ("Địa Giải nói về khả năng hoàn cảnh nới ra, không phải một bảo đảm cho kết quả.",),
        fidelity=_SS,
        weight=55),
    _interpretable(
        "Giải Thần", _G_PHU, ROLE_SUPPORT, (_ADAPT, _INNER),
        "lĩnh vực này có chỗ nhẹ đi: phần căng hiếm khi giữ nguyên cường độ lâu",
        "cái khó thường ngắn hơn dự tính, và tinh thần trở lại được",
        "dễ coi nhẹ phần đang khó vì nó vẫn thường qua",
        ("Giải Thần nói về khả năng phần căng dịu xuống, không phải một bảo đảm cho kết quả.",),
        fidelity=_SS,
        weight=55),
    _interpretable(
        "Tam Thai", _G_PHU, ROLE_MODIFIER, (_EXPRESS, _ENV),
        "lĩnh vực này thường được nâng về mặt vị trí và hình ảnh",
        "được đặt vào chỗ trang trọng và được nói tới đúng mực",
        "dễ nặng phần hình thức, nên phần thực làm hay được nói tới sau",
        ("Tam Thai nói về mức được nâng đỡ về hình thức, không suy ra chức vị hay danh phận.",),
        # Nguồn nói Tam Thai (cùng Bát Tọa) LÀM TĂNG vẻ quý hiển. Sản phẩm nói "nâng HƠN MỨC PHẦN
        # THỰC ĐANG CÓ" rồi rút thêm một hệ quả tâm lý ("phải gồng để theo cho kịp") — hai mệnh đề
        # mới chồng lên một trừu tượng hoá, và vì Tam Thai là MODIFIER toàn cục, chúng xuất hiện ở
        # mọi cung sao này rơi vào. Câu ở đây dừng lại đúng chỗ nguồn dừng.
        native_axes=_NOT_HEALTH,
        weight=55),
    _interpretable(
        "Bát Tọa", _G_PHU, ROLE_MODIFIER, (_STABILITY, _ENV),
        "lĩnh vực này có chỗ ngồi vững, hợp với việc giữ một vị trí lâu dài",
        "bền chỗ, và cái đã đứng được thì khó bị lay",
        "dễ ngại rời chỗ đang yên, kể cả khi chỗ đó đã hết dư địa",
        ("Bát Tọa nói về độ bền chỗ, không suy ra chức vị hay danh phận.",),
        native_axes=_NOT_HEALTH,
        weight=55),
    _interpretable(
        "Ân Quang", _G_PHU, ROLE_SUPPORT, (_ENV, _RELATION),
        "lĩnh vực này dễ được ghi nhận: phần đã làm thường có người nói giúp",
        "công sức được nhìn thấy, và hay có người đứng ra bảo chứng",
        "dễ trông vào việc được ghi nhận, nên hụt hẫng khi phần đó không tới",
        ("Ân Quang nói về khả năng được ghi nhận, không suy ra một sự công nhận đã định trước.",),
        # Registry tự khai điều này trong ``note`` và trường ``doctrine`` lại nói ngược lại — chỉ một
        # trong hai được máy đọc, và đó là cái sai. v1.1 để hai trường nói cùng một câu.
        doctrine=DOCTRINE_NONE, fidelity=_PI,
        weight=60,
        note="S2.7 chỉ chuẩn hóa tên mã cho Ân Quang / Thiên Quý và cố ý không gán nghĩa. Nghĩa ở "
             "đây được thêm sau, và được đánh dấu là product interpretation chứ không phải doctrine "
             "đã khóa nguồn."),
    _interpretable(
        "Thiên Quý", _G_PHU, ROLE_SUPPORT, (_ENV, _RELATION),
        "lĩnh vực này hay có người đứng ra đỡ khi cần, thường là người có tiếng nói",
        "được người có vị thế giúp một tay đúng lúc",
        "dễ quen được đỡ, nên phần tự lo bị chậm lại",
        ("Thiên Quý nói về khả năng có người đỡ, không suy ra một người cụ thể sẽ xuất hiện.",),
        doctrine=DOCTRINE_NONE, fidelity=_PI,
        weight=60,
        note="Xem ghi chú của Ân Quang: cùng một cặp, cùng một mức thẩm quyền."),
    _interpretable(
        "Thiên Quan", _G_PHU, ROLE_SUPPORT, (_ENV, _KNOW),
        "lĩnh vực này hợp với khuôn khổ chính quy và dễ được đặt vào vai có trách nhiệm",
        "đứng được trong khuôn khổ, và được giao phần cần người đáng tin",
        "dễ nặng gánh trách nhiệm, và khó từ chối phần được giao",
        ("Thiên Quan nói về mức hợp với khuôn khổ, không suy ra chức vị cụ thể.",),
        native_axes=_NOT_HEALTH,
        weight=55),
    _interpretable(
        "Thiên Phúc", _G_PHU, ROLE_SUPPORT, (_INNER, _RESOURCE),
        "lĩnh vực này có phần dày ngầm: chỗ thiếu thường có đường xoay không tính trước",
        "ít khi rơi vào thế cùng đường, và hay có phương án bất ngờ",
        "dễ ỷ vào phần may sẵn có, nên chuẩn bị mỏng hơn mức nên có",
        ("Thiên Phúc nói về nền dày sẵn có, không phải một bảo đảm cho kết quả.",),
        weight=55),
    _interpretable(
        "Thiên Trù", _G_PHU, ROLE_SUPPORT, (_RESOURCE, _ENV),
        "lĩnh vực này có phần đủ ăn đủ dùng: cái cần dùng thường xoay được",
        "ít khi thiếu phần cơ bản, và biết cách tự lo cho mình",
        "dễ dừng ở mức đủ, nên phần vươn lên bị chậm",
        ("Thiên Trù nói về mức xoay xở cái cần dùng, không suy ra một mức của cải cụ thể.",),
        # "Nền sức khỏe có phần đủ ăn đủ dùng" và "Quan hệ gần có phần đủ ăn đủ dùng" là hai câu
        # đúng ngữ pháp và rỗng nghĩa. Lộc ăn là mệnh đề của nguồn lực, không của hai miền kia.
        native_axes=(_SELF_AXIS, _CAREER, _WEALTH),
        fidelity=_SS,
        weight=55),
    _withheld(
        "Lưu Hà", _G_PHU, STATUS_SOURCE_PENDING,
        "An theo can năm sinh. Không có nội dung luận giải nào đủ ổn định trong nguồn mà bộ quy "
        "tắc này nêu tên, nên sao được nêu ở mức có mặt và dừng ở đó.",
        doctrine=DOCTRINE_NONE),
    _interpretable(
        "Thai Phụ", _G_PHU, ROLE_MODIFIER, (_KNOW, _EXPRESS),
        "lĩnh vực này có chỗ dựa về danh phận: tiếng nói của mình được đặt đúng chỗ hơn",
        "lời nói có trọng lượng, và phần đề đạt dễ tới đúng người",
        "dễ nặng về hình thức xưng danh hơn phần nội dung",
        ("Thai Phụ nói về mức được đặt đúng chỗ, không suy ra chức vị cụ thể.",),
        native_axes=_NOT_HEALTH,
        weight=50),
    _interpretable(
        "Phong Cáo", _G_PHU, ROLE_MODIFIER, (_EXPRESS, _ENV),
        "lĩnh vực này có phần được công bố: cái đã làm dễ được nói ra thành lời",
        "phần đóng góp được nêu tên, không bị chìm",
        "dễ nặng về phần được nêu hơn phần thực làm",
        ("Phong Cáo nói về mức được nêu tên, không suy ra chức vị cụ thể.",),
        native_axes=_NOT_HEALTH,
        weight=50),
    _interpretable(
        "Thiên Không", _G_PHU, ROLE_PRESSURE, (_CHANGE, _ATTACH),
        "lĩnh vực này có chỗ hẫng: cái đang chắc có thể đổi nghĩa rất nhanh",
        "buông được cái đã hết vai, và không bám vào phần đã qua",
        "dễ hẫng khi điều tưởng chắc đổi, và dễ mất niềm tin vào phần còn lại",
        ("Thiên Không nói về độ hẫng của một tính toán, không suy ra mất mát đã định trước.",),
        # Nguồn chia hai hướng cho Thiên Không — "hư không, thành bại chớp nhoáng" và "hư ảo, xảo
        # trá" — và vị trí an cũng có dị bản. Đây là sao duy nhất trong 69 sao đang công bố nghĩa
        # trên một nền chưa ngã ngũ, nên nó không được khai DOCTRINE_COMMON như trước.
        doctrine=DOCTRINE_CONTESTED, fidelity=_SP,
        weight=70),
    _withheld(
        "Đẩu Quân", _G_PHU, STATUS_SOURCE_PENDING,
        "Bản thân cách an đã được ruleset khai là điểm phân phái (FR_AN_DAU_QUAN_v1.0 ở trạng thái "
        "NEEDS_REVIEW). Gán nghĩa cho một sao mà vị trí còn đang tranh luận là chồng thêm một lớp "
        "phỏng đoán lên một lớp phỏng đoán.",
        doctrine=DOCTRINE_CONTESTED),
    _withheld(
        "Thiên La", _G_PHU, STATUS_CONTEXT_ONLY,
        "Cố định tại Thìn trên mọi lá số, nên không phân biệt được lá số này với lá số khác. Là dữ "
        "kiện của bàn cờ (cặp Thiên La – Địa Võng), không phải một nhận định về người.",
        authority=AUTHORITY_ENGINE_FACT, doctrine=DOCTRINE_COMMON),
    _withheld(
        "Địa Võng", _G_PHU, STATUS_CONTEXT_ONLY,
        "Cố định tại Tuất trên mọi lá số. Cùng lý do với Thiên La: dữ kiện bàn cờ, không phải nhận "
        "định về người.",
        authority=AUTHORITY_ENGINE_FACT, doctrine=DOCTRINE_COMMON),
    _withheld(
        "Thiên Thương", _G_PHU, STATUS_CONTEXT_ONLY,
        "An tại (Mệnh − 7), tức LUÔN rơi vào cung Nô Bộc trên mọi lá số. Một nghĩa riêng cho sao "
        "này sẽ đúng với tất cả mọi người, nên nó được nêu như dữ kiện vị trí chứ không được luận.",
        authority=AUTHORITY_ENGINE_FACT, doctrine=DOCTRINE_COMMON),
    _withheld(
        "Thiên Sứ", _G_PHU, STATUS_CONTEXT_ONLY,
        "An tại (Mệnh − 5), tức LUÔN rơi vào cung Tật Ách trên mọi lá số. Cùng lý do với Thiên "
        "Thương.",
        authority=AUTHORITY_ENGINE_FACT, doctrine=DOCTRINE_COMMON),
    _interpretable(
        "Quốc Ấn", _G_PHU, ROLE_SUPPORT, (_SELF, _ENV),
        "lĩnh vực này có phần danh chính: tiếng nói có trọng lượng và vai giữ được",
        "nói ra thì được nghe, và giữ được phần trách nhiệm đã nhận",
        "dễ nặng về giữ vai, nên chậm đổi khi vai đó đã hết phù hợp",
        ("Quốc Ấn nói về mức chính danh, không suy ra chức vị cụ thể.",),
        native_axes=_NOT_HEALTH,
        fidelity=_SS,
        weight=55),
    _withheld(
        "Đường Phù", _G_PHU, STATUS_SOURCE_PENDING,
        "An theo Lộc Tồn. Nội dung luận giải khác nhau giữa các nguồn và không có bản nào được bộ "
        "quy tắc này khóa, nên sao dừng ở mức có mặt.",
        doctrine=DOCTRINE_CONTESTED),
)


# --- C. Vòng Tràng Sinh — already owned, and deliberately silent here ---------------------------------
#
# The twelve stages reach a reader as ``TRANG_SINH_STAGE`` firings with their own approved meaning,
# their own both-sided expressions and their own domain projections. Writing a second meaning here
# would give the same star two answers, which is worse than none: the reader has no way to tell which
# one the app believes. They are covered — the registry says so, and says who owns it.

_TRANG_SINH: tuple[AuxStar, ...] = tuple(
    _deferred(name, _G_TS, "product_interpretation.TRANG_SINH_RULES",
              "Nghĩa của mười hai giai đoạn vòng Tràng Sinh do product_interpretation sở hữu và "
              "đã được chiếu theo trục; registry này cố ý không viết bản thứ hai.")
    for name in tuvi.TRANG_SINH_NAMES
)


# --- D. Vòng Thái Tuế -------------------------------------------------------------------------------

_THAI_TUE: tuple[AuxStar, ...] = (
    _interpretable(
        "Thái Tuế", _G_TT, ROLE_MODIFIER, (_EXPRESS, _FRICTION),
        "lĩnh vực này gắn với chính danh: hay phải đứng ra nói và phải nhận phần trách nhiệm",
        "dám lên tiếng đúng chỗ và giữ được lẽ phải của mình",
        "dễ vướng lời qua tiếng lại, và dễ bị đặt vào thế phải phân bua",
        ("Thái Tuế nói về mức phải đối diện và lên tiếng, không suy ra chuyện pháp lý.",),
        fidelity=_SS,
        weight=70),
    _interpretable(
        "Thiếu Dương", _G_TT, ROLE_SUPPORT, (_INITIATIVE, _PHASE),
        "lĩnh vực này có nét sáng và hướng ra ngoài, hợp với việc mở đầu",
        "khởi việc thuận và giữ được nhịp đi lên",
        "dễ mạnh phần mở mà nhẹ phần giữ",
        ("Thiếu Dương nói về sắc thái mở đầu, không suy ra một kết quả cụ thể.",),
        # Nguồn Việt ngữ hầu như không gán nội dung riêng cho Thiếu Dương / Thiếu Âm ở mức bản mệnh.
        # Nghĩa đang in là của sản phẩm, và trường doctrine phải nói đúng điều đó.
        doctrine=DOCTRINE_NONE, fidelity=_PI,
        weight=45),
    _interpretable(
        "Tang Môn", _G_TT, ROLE_PRESSURE, (_INNER, _PHASE),
        "lĩnh vực này có sắc thái nặng: chuyện buồn đọng lâu hơn mức cần",
        "biết trân trọng cái đang có vì đã thấy phần mất",
        "dễ trĩu xuống và khó dứt khỏi chuyện đã qua",
        ("Tang Môn nói về sắc thái mất mát, không suy ra tang sự.",),
        weight=60),
    _interpretable(
        "Thiếu Âm", _G_TT, ROLE_SUPPORT, (_STABILITY, _INNER),
        "lĩnh vực này đi kín và chậm: tiến từng bước nhỏ hơn là bật lên",
        "bền, kín kẽ và ít bị để ý khi chưa cần",
        "dễ chậm và dễ bị bỏ qua khi phần công không được nêu",
        ("Thiếu Âm nói về nhịp đi kín, không suy ra một kết quả cụ thể.",),
        doctrine=DOCTRINE_NONE, fidelity=_PI,
        weight=45),
    _interpretable(
        "Quan Phù", _G_TT, ROLE_PRESSURE, (_FRICTION, _ENV),
        "lĩnh vực này hay vướng giấy tờ, quy định và lời ra tiếng vào",
        "quen với thủ tục nên ít khi bị bất ngờ vì quy định",
        "dễ mất thời gian cho phần thủ tục và phần phải giải trình",
        ("Quan Phù nói về mức vướng thủ tục, không suy ra chuyện pháp lý.",),
        # Đây là ví dụ trung tâm của audit, và nó không có bước nào sai cục bộ: doctrine đúng, nghĩa
        # nền đúng, phép thay danh từ chạy đúng thiết kế, guard rò từ vựng trả về rỗng đúng như nó
        # được viết — và câu in ra là *"Nền sức khỏe hay vướng giấy tờ, quy định và lời ra tiếng
        # vào"*. Thứ được chiếu là một danh từ chứ không phải một mệnh đề, nên chỗ chặn phải nằm ở
        # quyền chiếu, không ở từ vựng.
        native_axes=_NOT_HEALTH,
        fidelity=_SS,
        weight=55),
    _interpretable(
        "Tử Phù", _G_TT, ROLE_PRESSURE, (_CHANGE, _ATTACH),
        "lĩnh vực này có chỗ phải khép lại: phần cũ cần kết thúc trước khi phần mới mở",
        "dứt được cái đã hết vai và không kéo dài phần đã xong",
        "dễ mất mát khi buông, và dễ tiếc phần vừa khép",
        ("Tử Phù nói về nhịp khép lại của một giai đoạn, không suy ra biến cố.",),
        doctrine=DOCTRINE_CONTESTED, fidelity=_PI,
        weight=55),
    _interpretable(
        "Tuế Phá", _G_TT, ROLE_PRESSURE, (_ENV, _FRICTION),
        "lĩnh vực này hay lệch pha với bên ngoài: nhịp của mình và nhịp chung không khớp",
        "không chạy theo đám đông, nên giữ được hướng riêng",
        "dễ nghịch nhịp, và tốn thêm sức để hòa vào chỗ đang chạy khác mình",
        ("Tuế Phá nói về độ lệch nhịp với bên ngoài, không suy ra đổ vỡ.",),
        weight=55),
    _interpretable(
        "Long Đức", _G_TT, ROLE_SUPPORT, (_INNER, _ENV),
        "lĩnh vực này có nền đỡ: chỗ khó thường gặp điều lành hơn dự tính",
        "hay gặp phần thuận vào lúc cần",
        "dễ chủ quan vì phần khó lâu nay vẫn nhẹ đi",
        ("Long Đức nói về nền đỡ sẵn có, không phải một bảo đảm cho kết quả.",),
        fidelity=_SS,
        weight=45),
    _interpretable(
        "Bạch Hổ", _G_TT, ROLE_PRESSURE, (_FRICTION, _INITIATIVE),
        "lĩnh vực này có nét gắt: việc tới thường nhanh, mạnh và ít báo trước",
        "đối mặt được với chuyện gắt và ra tay dứt khoát",
        "dễ va mạnh, và cái giá của một lần va thường không nhỏ",
        ("Bạch Hổ nói về cường độ của việc, không suy ra tai nạn hay thương tật.",),
        {_HEALTH: "Nền sức khỏe chịu tải theo lối gắt: phần hao tới nhanh và rõ chứ không âm ỉ."},
        weight=65),
    _interpretable(
        "Phúc Đức (TT)", _G_TT, ROLE_SUPPORT, (_INNER, _RESOURCE),
        "lĩnh vực này có phần phúc dày: chỗ khó thường có người đỡ hoặc có đường lui",
        "ít khi cùng đường, và hay được giúp mà không phải xin",
        "dễ quen với phần được đỡ, nên phần tự lo mỏng hơn nên có",
        ("Phúc Đức (TT) nói về nền phúc sẵn có, không phải một bảo đảm cho kết quả.",),
        fidelity=_SS,
        weight=45),
    _interpretable(
        "Điếu Khách", _G_TT, ROLE_PRESSURE, (_RELATION, _ENV),
        "lĩnh vực này hay bị kéo vào chuyện của người khác và lời bàn từ bên ngoài",
        "nắm được không khí xung quanh và biết chuyện sớm",
        "dễ mất sức vì việc không phải của mình, và dễ vướng tiếng",
        ("Điếu Khách nói về mức bị kéo vào chuyện bên ngoài, không suy ra biến cố.",),
        weight=45),
    _interpretable(
        "Trực Phù", _G_TT, ROLE_PRESSURE, (_ENV, _EXPRESS),
        "lĩnh vực này hay bị soi: phần mình làm dễ bị đặt vào chỗ phải trả lời",
        "làm gì cũng rõ ràng vì biết có người nhìn",
        "dễ căng vì bị để ý, và khó có khoảng riêng để thử",
        ("Trực Phù nói về mức bị để ý, không suy ra chuyện pháp lý.",),
        doctrine=DOCTRINE_CONTESTED, fidelity=_PI,
        native_axes=_NOT_HEALTH,
        weight=45),
)


# --- E. Vòng Bác Sĩ ---------------------------------------------------------------------------------

_BAC_SI: tuple[AuxStar, ...] = (
    _interpretable(
        "Bác Sĩ", _G_BS, ROLE_SUPPORT, (_KNOW, _WORK),
        "lĩnh vực này có bài bản: cách làm dựa trên hiểu biết hơn là dựa vào cảm giác",
        "làm có phương pháp và giải thích được vì sao làm thế",
        "dễ nặng lý thuyết và chậm khi tình thế đòi quyết nhanh",
        ("Bác Sĩ nói về mức bài bản trong cách làm, không suy ra nghề nghiệp.",),
        {_HEALTH: None},
        fidelity=_SS,
        weight=50),
    _interpretable(
        "Lực Sĩ", _G_BS, ROLE_SUPPORT, (_INITIATIVE, _ENERGY),
        "lĩnh vực này có sức làm: chịu được phần việc nặng và phần việc dài",
        "bền sức, gánh được phần người khác ngại",
        "dễ ôm quá phần mình gánh nổi, vì vẫn còn gánh được",
        ("Lực Sĩ nói về mức chịu tải, không suy ra thể trạng.",),
        fidelity=_SS,
        weight=50),
    _interpretable(
        "Thanh Long", _G_BS, ROLE_SUPPORT, (_PHASE, _INITIATIVE),
        "lĩnh vực này đang có đà: việc mở ra thuận hơn là khép lại",
        "khởi sắc, và cái đang làm dễ có thêm đường",
        "dễ mở rộng quá nhịp mình giữ được",
        ("Thanh Long nói về sắc thái đang lên, không suy ra một kết quả cụ thể.",),
        weight=50),
    _interpretable(
        "Tiểu Hao", _G_BS, ROLE_PRESSURE, (_RESOURCE, _EFFORT),
        "lĩnh vực này hao vặt: rơi rớt từng ít một và khó thấy khi nhìn từng lần",
        "quen với việc phải bù đều, nên ít khi hụt đột ngột",
        "dễ chảy dần mà không ai để ý, cho tới lúc cộng lại thì đã nhiều",
        ("Tiểu Hao nói về mức hao nhỏ và đều, không suy ra thiệt hại đã định trước.",),
        fidelity=_SS,
        weight=55),
    _interpretable(
        "Tướng Quân", _G_BS, ROLE_SUPPORT, (_INITIATIVE, _SELF),
        "lĩnh vực này có thế chủ động: dám cầm việc và dám đứng mũi",
        "quyết nhanh, cầm được việc khó và kéo được người theo",
        "dễ áp đặt, và dễ tự nhận phần lẽ ra nên chia",
        ("Tướng Quân nói về mức chủ động, không suy ra chức vị.",),
        fidelity=_SS,
        weight=55),
    _interpretable(
        "Tấu Thư", _G_BS, ROLE_SUPPORT, (_EXPRESS, _KNOW),
        "lĩnh vực này mạnh ở phần trình bày: nói và viết ra thì rõ hơn khi để trong đầu",
        "trình bày thuyết phục, giấy tờ mạch lạc",
        "dễ dừng ở phần trình bày mà nhẹ phần làm",
        ("Tấu Thư nói về mức mạch lạc khi trình bày, không suy ra một kết quả cụ thể.",),
        {_HEALTH: None},
        fidelity=_SS,
        weight=50),
    _interpretable(
        "Phi Liêm", _G_BS, ROLE_PRESSURE, (_ENV, _RELATION),
        "lĩnh vực này dễ vướng tiếng: chuyện của mình hay được bàn sau lưng",
        "biết giữ ý và ít để lộ phần không cần lộ",
        "dễ mệt vì lời bàn, và dễ phải xử lý phần không do mình gây ra",
        ("Phi Liêm nói về mức dễ bị bàn tán, không suy ra một sự việc cụ thể.",),
        native_axes=_NOT_HEALTH,
        fidelity=_SS,
        weight=45),
    _interpretable(
        "Hỷ Thần", _G_BS, ROLE_SUPPORT, (_PHASE, _INNER),
        "lĩnh vực này giữ được nét vui và dễ có tin lành hơn dự tính",
        "tinh thần nhẹ, và cái khó ít khi kéo tâm trạng xuống lâu",
        "dễ lạc quan sớm, nên phần chuẩn bị cho tình huống xấu bị mỏng",
        ("Hỷ Thần nói về sắc thái tinh thần, không suy ra một tin vui cụ thể.",),
        weight=45),
    _interpretable(
        "Bệnh Phù", _G_BS, ROLE_PRESSURE, (_ENERGY, _STABILITY),
        "lĩnh vực này có chỗ yếu lặp lại: cùng một điểm hay trở lại thay vì hỏng chỗ mới",
        "biết rõ chỗ yếu của mình nên phòng được đúng chỗ",
        "dễ mòn vì cùng một chỗ, và dễ quen tới mức không xử lý nữa",
        ("Bệnh Phù nói về chỗ yếu lặp lại, không suy ra một kết luận y khoa.",),
        weight=60),
    _interpretable(
        "Đại Hao", _G_BS, ROLE_PRESSURE, (_RESOURCE, _CHANGE),
        "lĩnh vực này hao theo đợt: mất nhiều trong một lần, thường đi kèm một lần đổi lớn",
        "dám trả giá lớn cho một lần đổi đáng đổi",
        "dễ mất phần đã tích trong một nhịp, và cần lâu để gây lại",
        ("Đại Hao nói về mức hao theo đợt, không suy ra mất mát đã định trước.",),
        fidelity=_SS,
        weight=60),
    _interpretable(
        "Phục Binh", _G_BS, ROLE_PRESSURE, (_ENV, _ATTENTION),
        "lĩnh vực này có phần ngầm: điều đáng chú ý không nằm ở chỗ nhìn thấy",
        "cảnh giác đúng mức và không tin ngay vào bề mặt",
        "dễ nghi ngờ quá đà, và dễ mệt vì phải đề phòng liên tục",
        ("Phục Binh nói về phần chưa lộ ra của hoàn cảnh, không suy ra việc bị phản bội.",),
        {_FAMILY: "Quan hệ gần có phần chưa nói hết: điều đáng chú ý nằm ở chỗ không được đưa ra, "
                  "chứ không ở chỗ đã đưa ra.",
         # Câu cũ ở trục tài chính — "khoản đáng chú ý thường là khoản không nằm trong bảng đang
         # nhìn" — là một phát biểu về kế toán, và nó đi xa hơn cả nghĩa nền: nguồn nói về MỘT NGƯỜI
         # ngầm hãm hại, nghĩa nền đã chuyển sang tính chất thông tin của hoàn cảnh, và override này
         # đi thêm một bước nữa. Không nguồn nào cấp bước đó, nên trục này im lặng.
         _WEALTH: None,
         _HEALTH: "Nền sức khỏe có phần chưa hiện: dấu hiệu đáng chú ý ít khi là dấu hiệu dễ thấy "
                  "nhất."},
        weight=60),
    _interpretable(
        "Quan Phủ", _G_BS, ROLE_PRESSURE, (_FRICTION, _ENV),
        "lĩnh vực này dễ vướng phép tắc và chuyện phải phân xử đúng sai",
        "rành lệ luật nên ít khi sai phần thủ tục",
        "dễ sa vào tranh đúng sai, và tốn sức cho phần phân bua",
        ("Quan Phủ nói về mức phải phân xử, không suy ra chuyện pháp lý.",),
        native_axes=_NOT_HEALTH,
        fidelity=_SS,
        weight=50),
)


# --- The registry ------------------------------------------------------------------------------------

_ALL: tuple[AuxStar, ...] = _TRO_SAT + _PHU_TINH + _TRANG_SINH + _THAI_TUE + _BAC_SI

REGISTRY: dict[str, AuxStar] = {star.name: star for star in _ALL}


def get(name: str) -> AuxStar | None:
    """The entry for a star as the engine names it. ``L.`` and hóa compounds normalise onto the key."""
    return REGISTRY.get(star_traits.canonical_name(name))


# --- Projection: one meaning, twelve palaces ----------------------------------------------------------


@dataclass(frozen=True)
class AuxStarReading:
    """One auxiliary star read into one palace. Nothing here is composed at render time."""

    name: str
    palace: str
    domain: str
    axis_id: str
    role: str
    status: str
    core: str
    favourable: str = ""
    difficult: str = ""
    boundaries: tuple[str, ...] = ()
    dimensions: tuple[str, ...] = ()
    #: ``semantic`` when an axis override answered, ``noun`` when the placeholder was substituted.
    projection_kind: str = dp.KIND_NOUN
    #: Why fewer than two expression sides are present, in one line. Empty when both are.
    expression_note: str = ""
    weight: int = 50
    #: The độ sáng word this reading was conditioned on (``Miếu`` … ``Hãm``), or ``""``.
    grade: str = ""
    #: The band that word falls in (``STRONG`` / ``NEUTRAL`` / ``WEAK``), or ``""``.
    band: str = ""
    #: True when the two expression halves came from :attr:`AuxStar.by_state` rather than the base
    #: pair. Reported so a reader — and a reviewer — can tell a conditioned line from a global one.
    conditioned: bool = False

    def to_dict(self) -> dict:
        return {
            "name": self.name, "palace": self.palace, "domain": self.domain,
            "axisId": self.axis_id, "role": self.role, "status": self.status,
            "core": self.core, "favourable": self.favourable, "difficult": self.difficult,
            "expressionNote": self.expression_note,
            "boundaries": list(self.boundaries), "dimensions": list(self.dimensions),
            "projectionKind": self.projection_kind, "weight": self.weight,
            "grade": self.grade, "band": self.band, "conditioned": self.conditioned,
        }


# --- Why a star says nothing here. Six answers, and they are not interchangeable. -------------------

SILENCE_NONE = ""
#: The engine places it but this registry has never heard of it. An audit failure, not a decision.
SILENCE_NOT_REGISTERED = "NOT_REGISTERED"
#: Another module owns the meaning, so publishing one here would give the star two answers.
SILENCE_OWNED_ELSEWHERE = "OWNED_ELSEWHERE"
#: The status withholds the meaning everywhere, and the entry's ``note`` says why.
SILENCE_STATUS = "STATUS"
#: The sources state this star's reading for the other gender.
SILENCE_GENDER = "GENDER"
#: Every dimension it speaks in is one this axis's contract excludes.
SILENCE_DIMENSIONS = "DIMENSIONS"
#: The axis declares ``by_axis[axis] = None`` — the field has no reading in this domain.
SILENCE_AXIS_DECLINED = "AXIS_DECLINED"
#: **The new one.** The proposition is not native to this axis and no written reading was supplied,
#: so there is nothing to project. Substituting the noun would have produced a sentence, which is the
#: whole problem: a sentence is not a meaning.
SILENCE_NO_PERMISSION = "NO_SEMANTIC_PERMISSION"
#: The projected sentence carried another domain's vocabulary.
SILENCE_LEAKED = "LEAKED"

SILENCE_REASONS: tuple[str, ...] = (
    SILENCE_NOT_REGISTERED, SILENCE_OWNED_ELSEWHERE, SILENCE_STATUS, SILENCE_GENDER,
    SILENCE_DIMENSIONS, SILENCE_AXIS_DECLINED, SILENCE_NO_PERMISSION, SILENCE_LEAKED)

#: What an axis override that rewrote only the core says about the two expressions it did not rewrite.
EXPRESSION_NOTE_NOT_REREAD = ("Hai vế biểu hiện của sao này chưa được đọc lại cho miền đang xét, "
                              "nên phần đó được giữ lại thay vì chiếu thẳng.")


def _project(text: str, axis_id: str, palace: str = "") -> str:
    """Placeholder voice → this domain's own noun. Empty when the result would leak another domain.

    ``palace`` is passed because an auxiliary reading always knows which palace it is being read
    into, and three palaces are misnamed by their axis noun — see
    :data:`fate_reader.domain_projection.PALACE_SUBJECT`. Without it a rendered line named two
    different domains in one sentence: *"Hữu Bật đặt vào nhà cửa, chỗ ở và tài sản giữ lâu: Tài
    chính thường xoay xở được…"*.
    """
    if not text:
        return ""
    moved = dp.substitute_noun(text, axis_id, palace)
    return "" if dp.leaks(moved, axis_id) else moved


_MISSING = object()


def _resolve(name: str, palace: str, gender: str = "",
             grade: str = "") -> tuple["AuxStarReading | None", str]:
    """``(reading, silence reason)``. Exactly one of the two is meaningful.

    Kept as one function on purpose: :func:`for_palace` and :func:`silence_reason` must never be able
    to disagree about *why* a star is quiet, and two implementations of the same ladder is how they
    would. The renderer asks the second question so it can say "the sources read Cô Thần for a male
    chart" instead of "no licensed reading for this domain", which is true of neither.

    ``grade`` is the star's độ sáng word at the branch it sits on, as
    :func:`fate_reader.tuvi.aux_brightness` gives it. It reaches only the two **expression** halves:
    passing it changes *how* the star's tendency is said to come out, never *what* the star means.

    The precedence between a positional half and a written domain half is the load-bearing decision
    here, and it runs **written domain half > positional half > projected generic half**. A written
    ``by_axis`` half is the star's tendency *re-read for this domain* by hand; a positional half is
    the same tendency conditioned on strength but still generic. Letting the grade overwrite the
    domain sentence would trade a domain-correct line for a projected one, which is the exact defect
    the ``native_axes`` permission exists to stop — so the grade fills what the ladder left empty and
    never displaces what somebody wrote.

    That ordering is also what finally publishes Kình Dương's and Đà La's favourable half. Both were
    withheld (see their ``one_sided_reason``) precisely because doctrine grants it *conditionally on
    miếu/hãm* and the engine had a độ sáng table for chính tinh only. It now has one for these four,
    so the half is published exactly where the condition can be stated — and stays withheld where the
    caller does not know the position.
    """
    star = get(name)
    if star is None:
        return None, SILENCE_NOT_REGISTERED
    if star.owner:
        return None, SILENCE_OWNED_ELSEWHERE
    if star.status not in SPEAKING_STATUSES:
        return None, SILENCE_STATUS
    if not star.speaks_for_gender(gender):
        return None, SILENCE_GENDER

    axis_id = dp.AXIS_FOR_PALACE.get(palace, "")
    contract = dp.DOMAIN_CONTRACTS.get(axis_id)
    if contract and star.dimensions and \
            set(star.dimensions).issubset(contract.excluded_dimensions):
        return None, SILENCE_DIMENSIONS

    override = star.by_axis.get(axis_id, _MISSING)
    if override is None:
        return None, SILENCE_AXIS_DECLINED

    note = ""
    if override is not _MISSING:
        # A written reading. It carries what it carries: an override that rewrote only the core
        # withholds the two expressions rather than letting the generic pair inherit a domain nobody
        # re-read them for.
        #
        # The one thing done to it is narrowing its domain noun to the palace's, for the three
        # palaces their axis misnames — see :data:`fate_reader.domain_projection.PALACE_SUBJECT`.
        # Without it a reading written for the wealth axis reached Điền Trạch still opening "Tài
        # chính…", which is exactly the two-domains-in-one-sentence defect that table was added to
        # remove; it had only ever been applied to the *projected* half of the corpus.
        #
        # ``substitute_noun`` is called rather than ``_project`` on purpose: the leak filter must
        # not run here. A written reading is curated text, and blanking it on a vocabulary match
        # would trade a domain-correct sentence for silence — the opposite of what this ladder is
        # for, and a regression the ``by_axis`` permission exists to prevent.
        kind = dp.KIND_SEMANTIC
        core = dp.substitute_noun(override.core, axis_id, palace)
        favourable = dp.substitute_noun(override.favourable, axis_id, palace)
        difficult = dp.substitute_noun(override.difficult, axis_id, palace)
        if not (favourable and difficult):
            note = (star.one_sided_reason if (star.one_sided and (favourable or difficult))
                    else EXPRESSION_NOTE_NOT_REREAD)
    else:
        # No written reading, so the base proposition has to carry itself. It may only do that in an
        # axis it is native to — this is the permission the noun substitution never asked for.
        if star.native_axes and axis_id not in star.native_axes:
            return None, SILENCE_NO_PERMISSION
        kind = dp.KIND_NOUN
        core = _project(star.core, axis_id, palace)
        favourable = _project(star.favourable, axis_id, palace)
        difficult = _project(star.difficult, axis_id, palace)
        if star.one_sided:
            note = star.one_sided_reason
    if not core:
        return None, SILENCE_LEAKED

    band = pi.brightness_band(grade) if grade else ""
    pair = star.by_state.get(band) if band else None
    conditioned = False
    if pair:
        # Precedence, per the docstring: a *written domain* half stands; a *projected generic* half
        # gives way. Both are "non-empty text in the slot", so the distinction is which branch of the
        # ladder above produced it — `kind` records exactly that. Getting this backwards is not a
        # small error: keeping the generic half would leave Miếu and Hãm printing the *same* cost
        # sentence, i.e. a grade that visibly changes nothing, which is worse than not naming it.
        domain_written = kind == dp.KIND_SEMANTIC
        moved = (_project(pair[0], axis_id, palace), _project(pair[1], axis_id, palace))
        if moved[0] and not (domain_written and favourable):
            favourable, conditioned = moved[0], True
        if moved[1] and not (domain_written and difficult):
            difficult, conditioned = moved[1], True
    if grade:
        # Keyed on whether the position is *known*, not on whether the halves moved. The two differ
        # for Hỏa Tinh and Linh Tinh in an axis whose expression halves are hand-written, where the
        # domain sentence rightly wins and `conditioned` stays False — and keying on that printed
        # "lá số ở đây chưa cho biết vị trí" on a chart that plainly does. The unconditional caveat is
        # about the *chart*, so it is false the moment the chart has a grade, whichever sentence ends
        # up carrying it.
        boundaries = tuple(BRIGHTNESS_BOUNDARY_GRADED if b == BRIGHTNESS_BOUNDARY else b
                           for b in star.boundaries)
    else:
        boundaries = star.boundaries

    from . import product_synthesis as ps  # noqa: PLC0415 — lazy: product_synthesis is heavy.

    return AuxStarReading(
        name=name,
        palace=palace,
        domain=ps.PALACE_FRAME.get(palace, palace),
        axis_id=axis_id,
        role=star.role,
        status=star.status,
        core=core,
        favourable=favourable,
        difficult=difficult,
        boundaries=boundaries,
        dimensions=star.dimensions,
        projection_kind=kind,
        expression_note=note if not (favourable and difficult) else "",
        weight=star.weight,
        grade=grade,
        band=band,
        conditioned=conditioned,
    ), SILENCE_NONE


def for_palace(name: str, palace: str, gender: str = "",
               grade: str = "") -> AuxStarReading | None:
    """The star's reading at one palace, or ``None`` when nothing is licensed there.

    ``None`` is returned for eight separate reasons and every one of them is correct; they are named
    in :data:`SILENCE_REASONS` and :func:`silence_reason` will tell you which one applied. The two
    added in v1.1 are the interesting ones. :data:`SILENCE_GENDER` is doctrine's own condition on
    Cô Thần and Quả Tú, finally applied because the engine has always had the input. And
    :data:`SILENCE_NO_PERMISSION` is the answer to the audit's central finding: **a proposition does
    not become a meaning in another domain by having its noun swapped.** A star that declares
    ``native_axes`` may reach the rest only through a written ``by_axis`` reading, and where none
    exists the honest output is nothing at all.
    """
    return _resolve(name, palace, gender, grade)[0]


def silence_reason(name: str, palace: str, gender: str = "") -> str:
    """Why this star says nothing at this palace. ``""`` when it does speak."""
    return _resolve(name, palace, gender)[1]


def role_of(name: str, fallback_nature: str = "") -> str:
    """Which block a star belongs in. Falls back to the published nature for anything unregistered."""
    star = get(name)
    if star is not None:
        return star.role
    if fallback_nature == star_traits.CAT:
        return ROLE_SUPPORT
    if fallback_nature == star_traits.HUNG:
        return ROLE_PRESSURE
    return ROLE_CONTEXT


def withheld_reason(name: str) -> str:
    """Why this star carries no meaning, in one line. Empty when it does carry one."""
    star = get(name)
    if star is None:
        return ""
    if star.owner:
        return ""
    if star.status in SPEAKING_STATUSES:
        return ""
    return star.note


# --- The coverage audit --------------------------------------------------------------------------------


def audit() -> dict:
    """Coverage of the engine's auxiliary universe. ``complete`` is the number that matters.

    Deliberately computed against :func:`fate_reader.tuvi.star_inventory` rather than against this
    module's own keys: an audit that asks the registry what the registry covers can only ever
    answer 100 %.
    """
    engine = tuvi.AUX_STAR_NAMES
    missing = [name for name in engine if name not in REGISTRY]
    extra = [name for name in REGISTRY if name not in set(engine)]

    by_status: dict[str, list[str]] = {status: [] for status in STATUSES}
    by_role: dict[str, list[str]] = {role: [] for role in ROLES}
    by_group: dict[str, dict[str, int]] = {}
    for name in engine:
        star = REGISTRY.get(name)
        if star is None:
            continue
        by_status[star.status].append(name)
        by_role[star.role].append(name)
        group = by_group.setdefault(star.group, {status: 0 for status in STATUSES})
        group[star.status] += 1

    speaking = [name for name in engine
                if (s := REGISTRY.get(name)) is not None
                and s.status in SPEAKING_STATUSES and not s.owner]
    deferred = [name for name in engine
                if (s := REGISTRY.get(name)) is not None and s.owner]
    withheld = [name for name in engine
                if (s := REGISTRY.get(name)) is not None and s.status not in SPEAKING_STATUSES]

    return {
        "authority": AUTHORITY,
        "version": REGISTRY_VERSION,
        "answersAudit": ANSWERS_AUDIT,
        "engineAuxiliaryCount": len(engine),
        "registered": len(engine) - len(missing),
        "missing": missing,
        "extra": extra,
        "complete": not missing and not extra,
        "byStatus": {status: sorted(names) for status, names in by_status.items()},
        "byStatusCount": {status: len(names) for status, names in by_status.items()},
        "byRoleCount": {role: len(names) for role, names in by_role.items()},
        "byGroup": by_group,
        "meaningInThisRegistry": len(speaking),
        "meaningOwnedElsewhere": len(deferred),
        "withheld": [{"star": name, "status": REGISTRY[name].status,
                      "reason": REGISTRY[name].note} for name in withheld],
        "declaredLimitations": [
            {"id": "BRIGHTNESS_NOT_AVAILABLE_FOR_AUX",
             "stars": sorted(BRIGHTNESS_CONDITIONED),
             "reason": BRIGHTNESS_DATA_UNAVAILABLE},
        ],
    }


def projection_audit() -> dict:
    """What the semantic permission and the two expression sides actually do, per axis.

    This is the number the v1 audit had to compute from outside, and the reason it is now computed
    here: the registry is the thing that knows, and a measurement kept next to the data cannot
    quietly stop matching it.
    """
    from . import product_synthesis as ps  # noqa: PLC0415

    palace_for_axis = {}
    for palace, axis_id in dp.AXIS_FOR_PALACE.items():
        palace_for_axis.setdefault(axis_id, palace)

    speaking = [REGISTRY[name] for name in tuvi.AUX_STAR_NAMES
                if (s := REGISTRY.get(name)) is not None
                and s.status in SPEAKING_STATUSES and not s.owner]

    invariant = 0
    by_reason: dict[str, int] = {reason: 0 for reason in SILENCE_REASONS}
    override_rewrites_expressions = 0
    override_total = 0
    for star in speaking:
        readings = []
        for axis_id, palace in palace_for_axis.items():
            reading, reason = _resolve(star.name, palace)
            if reading is None:
                by_reason[reason] = by_reason.get(reason, 0) + 1
            else:
                readings.append(reading)
        if len(readings) > 1 and len({r.favourable for r in readings}) <= 1 \
                and len({r.difficult for r in readings}) <= 1:
            invariant += 1
        for reading in star.by_axis.values():
            if reading is None:
                continue
            override_total += 1
            if reading.favourable or reading.difficult:
                override_rewrites_expressions += 1

    return {
        "speaking": len(speaking),
        "palacesKnown": len(ps.PALACE_FRAME),
        "starsWithSemanticPermission": sum(1 for s in speaking if s.native_axes),
        "starsWithGenderCondition": sum(1 for s in speaking if s.gender),
        "oneSidedStars": sorted(s.name for s in speaking if s.one_sided),
        "expressionsDomainInvariant": invariant,
        "axisOverrides": override_total,
        "axisOverridesRewritingExpressions": override_rewrites_expressions,
        "silenceByReason": by_reason,
    }


def provenance_audit() -> dict:
    """Who is responsible for each meaning, and what is *not* claimed."""
    rows = [REGISTRY[name].provenance() for name in tuvi.AUX_STAR_NAMES if name in REGISTRY]
    by_doctrine: dict[str, int] = {level: 0 for level in DOCTRINE_LEVELS}
    for row in rows:
        by_doctrine[row["doctrine"]] += 1
    by_fidelity: dict[str, int] = {level: 0 for level in FIDELITY_LEVELS}
    for row in rows:
        if row["fidelity"]:
            by_fidelity[row["fidelity"]] += 1
    return {
        "rows": rows,
        "byDoctrine": by_doctrine,
        "byFidelity": by_fidelity,
        "sourceLocked": 0,
        "interpretationScope": INTERPRETATION_SCOPE,
        "reviewStatus": REVIEW_STATUS,
        "note": ("Không mệnh đề luận giải nào ở đây được khóa nguồn: nguồn an sao chỉ cấp phép cho "
                 "phạm vi PLACEMENT, và bộ quy tắc chưa khóa được ấn bản + số trang cho phạm vi "
                 "INTERPRETATION. Trường fidelity nói khoảng cách giữa câu đang in và điều nguồn "
                 "nói; nó không phải thang chất lượng."),
    }


def manifest() -> dict:
    """Everything a review package needs, in one call."""
    return {
        "authority": AUTHORITY,
        "version": REGISTRY_VERSION,
        "answersAudit": ANSWERS_AUDIT,
        "inventory": tuvi.star_inventory(),
        "audit": audit(),
        "provenance": provenance_audit(),
        "projection": projection_audit(),
        "stars": [REGISTRY[name].to_dict() for name in tuvi.AUX_STAR_NAMES if name in REGISTRY],
    }


# --- Invariants ------------------------------------------------------------------------------------

#: The eleven clauses ``FR_AUX_STAR_PROVENANCE_AUDIT_v1`` named as product interpretation without
#: sufficient grounding, as the fragment that identified each. They are kept **as a regression
#: guard**, not as history: every one was a reasonable sentence, which is exactly why a later edit
#: would put it back without noticing. A finding that is only recorded in a document is a finding
#: with nothing standing behind it.
#:
#: The guard reads :meth:`AuxStar.unconditional_text`, not :meth:`AuxStar.all_text`, and the reason
#: is the audit's own wording. Two different findings are collapsed in this list. Most entries are
#: clauses with **no doctrinal basis at all** (Địa Không's *"nhìn thoáng, ít bám chấp"* re-reads 空
#: as Buddhist non-attachment, which Tử Vi does not say) — those may never come back in any form.
#: But the four brightness-conditioned stars were faulted under §5.1 for something else entirely:
#: the clause is *"in vô điều kiện cho một mệnh đề mà nguồn chỉ cấp có điều kiện"*. For those, the
#: condition — not the clause — is what was missing, so publishing the clause inside
#: :attr:`AuxStar.by_state` is the audit's prescribed repair rather than a regression, and
#: :func:`selftest` checks that it is only ever done for a star whose độ sáng table was adopted.
RETIRED_CLAUSES: tuple[tuple[str, str], ...] = (
    ("Địa Không", "nhìn thoáng, ít bám chấp"),
    ("Địa Kiếp", "bền hơn sau mỗi lần hao"),
    ("Kình Dương", "dám cắt phần thừa"),
    ("Đà La", "chịu được việc dai"),
    ("Kiếp Sát", "phản ứng nhanh khi bị đặt vào thế bất ngờ"),
    ("Thiên Hư", "ít khi tự mãn"),
    ("Đào Hoa", "không qua hồ sơ"),
    ("Phục Binh", "không nằm trong bảng đang nhìn"),
    ("Tam Thai", "hơn mức phần thực đang có"),
    ("Thiên Việt", "cửa mở bất ngờ"),
    ("Hữu Bật", "cách thu xếp mềm"),
)


def selftest() -> list[str]:
    """Cheap invariants, for the check suite. Returns a list of problems; empty means healthy."""
    from . import causal_guard as cg  # noqa: PLC0415 — only the audit path needs it
    from . import product_synthesis as ps  # noqa: PLC0415

    problems: list[str] = []

    report = audit()
    if report["missing"]:
        problems.append(f"phụ tinh chưa có trạng thái: {report['missing']}")
    if report["extra"]:
        problems.append(f"registry có sao engine không an: {report['extra']}")

    for star_name, fragment in RETIRED_CLAUSES:
        entry = REGISTRY.get(star_name)
        if entry is None:
            problems.append(f"{star_name}: mệnh đề đã rút mà sao không còn trong registry")
            continue
        if any(fragment in text.casefold() for text in entry.unconditional_text() if text):
            problems.append(
                f"{star_name}: mệnh đề đã rút theo audit quay lại: {fragment!r}")
        # …and the one place it *may* come back: conditioned on a position the engine can actually
        # read. Without this second half the narrowing above would be a hole rather than a rule —
        # any retired clause could return simply by being moved into ``by_state``.
        if any(fragment in text.casefold()
               for pair in entry.by_state.values() for text in pair if text) \
                and not positional.is_adopted(star_name):
            problems.append(
                f"{star_name}: mệnh đề đã rút quay lại theo vị trí mà audit chưa nhận bảng độ sáng: "
                f"{fragment!r}")

    for name in BRIGHTNESS_CONDITIONED:
        entry = REGISTRY.get(name)
        if entry is None or BRIGHTNESS_BOUNDARY not in entry.boundaries:
            problems.append(f"{name}: sao có điều kiện miếu/hãm mà không khai giới hạn dữ liệu")

    for name, star in REGISTRY.items():
        # The core is the sentence that names the domain, so it is the one that must be written in
        # the placeholder voice. ``favourable`` / ``difficult`` are fragments about how the tendency
        # comes out — the same shape as a ProductRule's expressions — and they inherit their domain
        # from the core line they are rendered under. Demanding a placeholder in them produced 118
        # false positives on correct entries, which is the shape of a check nobody keeps.
        if star.core and not dp.is_placeholder(star.core):
            problems.append(f"{name}: nghĩa nền không viết ở giọng thay thế: {star.core[:48]}")
        # An expression is rendered in every axis the star is not withheld from, so it may not carry
        # another domain's nouns even though it names no domain of its own.
        for text in (star.favourable, star.difficult):
            for axis_id in dp.AXIS_IDS:
                if text and dp.leaks(text, axis_id):
                    problems.append(f"{name}: mặt biểu hiện rò từ vựng {axis_id}: {text[:48]}")
        # A conditioned pair is rendered exactly where the base pair is, so it obeys exactly the
        # same rules — and one more: the bands it declares must be the bands the adopted table can
        # actually produce for this star. A band that can never fire is an unreachable sentence
        # nobody will ever find wrong, and a band that fires with nothing written falls silently
        # back to the unconditional text this whole change exists to stop printing.
        for band, pair in star.by_state.items():
            for text in pair:
                for axis_id in dp.AXIS_IDS:
                    if dp.leaks(text, axis_id):
                        problems.append(
                            f"{name} [{band}]: mặt biểu hiện rò từ vựng {axis_id}: {text[:48]}")
        if star.by_state and not positional.is_adopted(name):
            problems.append(f"{name}: điều kiện theo vị trí nhưng audit chưa nhận sao này")
        want_bands = {pi.brightness_band(word)
                      for word in tuvi.aux_brightness_table().get(name, {}).values()}
        want_bands.discard("")
        if want_bands != set(star.by_state):
            problems.append(
                f"{name}: mức sáng khai {sorted(star.by_state)} lệch bảng {sorted(want_bands)}")
        # A boundary is rendered verbatim in every axis, so it may not carry any domain's vocabulary.
        for boundary in star.boundaries:
            if dp.is_placeholder(boundary):
                problems.append(f"{name}: giới hạn không được viết ở giọng thay thế")
            for axis_id in dp.AXIS_IDS:
                if dp.leaks(boundary, axis_id):
                    problems.append(f"{name}: giới hạn rò từ vựng {axis_id}: {boundary[:48]}")
        # An axis reading is written *for* one axis, so all three of its fields answer to that axis
        # and to no other. v1 only ever checked the core, because only the core existed.
        for axis_id, reading in star.by_axis.items():
            if reading is None:
                continue
            for text in reading.texts():
                if dp.is_placeholder(text):
                    problems.append(f"{name} @ {axis_id}: nghĩa theo trục còn giọng thay thế")
                if dp.leaks(text, axis_id):
                    problems.append(f"{name} @ {axis_id}: nghĩa theo trục rò từ vựng: {text[:48]}")
        # A permission that names an axis the star also writes a reading for is not wrong, but a
        # permission that names *nothing reachable* is: the star would be silent everywhere.
        if star.native_axes and not (set(star.native_axes) | set(star.by_axis)):
            problems.append(f"{name}: khai trục bản địa mà không còn trục nào nói được")

    palaces = list(ps.PALACE_FRAME)
    rendered_by_palace: dict[str, set[str]] = {}
    for name in tuvi.AUX_STAR_NAMES:
        seen: dict[str, str] = {}
        entry = REGISTRY.get(name)
        for palace in palaces:
            reading, reason = _resolve(name, palace)
            if reading is None:
                if reason not in SILENCE_REASONS:
                    problems.append(f"{name} @ {palace}: im lặng không có lý do đã khai")
                continue
            # The permission, checked as an outcome rather than as an intention: a star that
            # declared its native axes may never be reached in another one by substitution alone.
            if entry is not None and entry.native_axes \
                    and reading.projection_kind == dp.KIND_NOUN \
                    and reading.axis_id not in entry.native_axes:
                problems.append(f"{name} @ {palace}: chiếu bằng thay danh từ vào trục chưa cấp phép")
            for text in (reading.core, reading.favourable, reading.difficult):
                if not text:
                    continue
                if text is reading.core and dp.is_placeholder(text):
                    problems.append(f"{name} @ {palace}: còn giọng thay thế sau khi chiếu")
                if dp.leaks(text, reading.axis_id):
                    problems.append(f"{name} @ {palace}: rò từ vựng ngoài trục")
            # A reading that shows fewer than two sides has to say why, or the missing half reads as
            # an omission rather than as the refusal it is.
            if not (reading.favourable and reading.difficult) and not reading.expression_note:
                problems.append(f"{name} @ {palace}: thiếu mặt biểu hiện mà không nói vì sao")
            line = f"{name} — {reading.domain}: {reading.core}"
            rendered_by_palace.setdefault(palace, set()).add(line)
            # One star must not read identically at two palaces on different axes: that is the
            # "same sentence at every position" defect this registry exists to avoid.
            for other_palace, other_core in seen.items():
                if other_core == reading.core and \
                        dp.AXIS_FOR_PALACE.get(other_palace) != reading.axis_id:
                    problems.append(
                        f"{name}: cùng một câu ở {other_palace} và {palace} khác trục")
            seen[palace] = reading.core
            # No line this registry produces may claim one factor acted on another.
            if cg.claims(line, strict=True):
                problems.append(f"{name} @ {palace}: câu mang tương tác nhân quả")
            for boundary in reading.boundaries:
                if cg.claims(f"{name}. {boundary}", strict=True):
                    problems.append(f"{name}: giới hạn mang tương tác nhân quả")

    # Doctrine used to be a constant wearing the costume of data: 69/69 speaking stars declared
    # DOCTRINE_COMMON while two of them carried a note saying the opposite. A field that cannot
    # separate anything is worse than an absent one, because it reads as an answer.
    levels = {star.doctrine for star in REGISTRY.values()
              if star.status in SPEAKING_STATUSES and not star.owner}
    if len(levels) < 2:
        problems.append(f"doctrine không phân biệt được gì trong tập đang phát ngôn: {levels}")

    # The gender condition has to be *applied*, not merely declared, and the only honest proof is
    # that the same star answers differently for the two charts the sources distinguish.
    for name in (star.name for star in REGISTRY.values() if star.gender):
        spoken = {gender: for_palace(name, "Mệnh", gender) is not None
                  for gender in GENDERS}
        if spoken[GENDER_MALE] == spoken[GENDER_FEMALE]:
            problems.append(f"{name}: khai điều kiện giới tính mà đọc ra như nhau cho cả hai")
        if for_palace(name, "Mệnh") is None:
            problems.append(f"{name}: im lặng khi chưa biết giới tính, đáng lẽ phải nói")

    if not rendered_by_palace:
        problems.append("không chiếu được nghĩa nào vào cung nào")
    return problems
