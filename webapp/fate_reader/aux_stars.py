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

**It claims the authority it actually has.** Two separate fields, because they are two separate
questions. ``doctrine`` says whether the star's *semantic field* is settled in the classical
Vietnamese material this ruleset names (:data:`DOCTRINE_LEVELS`). ``authority`` says who wrote the
*sentence* — and for every star here that is :data:`AUTHORITY_PRODUCT`, because this app reduced the
doctrine to a dimension vocabulary and phrased it. Nothing in this file is source-locked: the
placement records in :mod:`fate_reader.sources` are all ``SOURCE_PENDING`` and a placement source
may never license interpretation anyway (``sources.assert_scope``). Pretending otherwise would be
the exact overclaim that module was built to make impossible.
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
REGISTRY_VERSION = "FR_AUX_STAR_REGISTRY_v1.0"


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
    #: Per-axis semantic override. ``None`` means *withhold in this axis* — a real answer, and the
    #: honest one when a star's field has no reading in that domain at all.
    by_axis: dict[str, str | None] = field(default_factory=dict)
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
    authority: str = AUTHORITY_PRODUCT
    #: Selection weight when a palace carries more stars than a block may name. Declared, so the
    #: choice is explainable rather than alphabetical.
    weight: int = 50
    #: Set when the meaning is owned by another module, so this registry defers instead of
    #: publishing a second answer for the same star.
    owner: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        if self.group not in tuvi.AUX_STAR_GROUPS:
            raise RegistryError(f"{self.name}: group {self.group!r} không có trong engine")
        if self.role not in ROLES:
            raise RegistryError(f"{self.name}: role {self.role!r} không hợp lệ")
        if self.status not in STATUSES:
            raise RegistryError(f"{self.name}: status {self.status!r} không hợp lệ")
        if self.doctrine not in DOCTRINE_LEVELS:
            raise RegistryError(f"{self.name}: doctrine {self.doctrine!r} không hợp lệ")
        if self.authority not in AUTHORITIES:
            raise RegistryError(f"{self.name}: authority {self.authority!r} không hợp lệ")
        for dim in self.dimensions:
            if dim not in pi.DIMENSIONS:
                raise RegistryError(f"{self.name}: dimension {dim!r} ngoài từ vựng đã đóng")
        for axis_id in self.by_axis:
            if axis_id not in dp.AXIS_IDS:
                raise RegistryError(f"{self.name}: axis {axis_id!r} không hợp lệ")

        speaks = self.status in SPEAKING_STATUSES and not self.owner
        if speaks:
            if not self.dimensions:
                raise RegistryError(f"{self.name}: INTERPRETABLE mà không khai chiều luận giải")
            if not self.core.strip():
                raise RegistryError(f"{self.name}: INTERPRETABLE mà không có nghĩa nền")
            # Both halves, always. A cát tinh with no cost and a sát tinh with no use are the same
            # error, and the brief names it: doctrine that carries two sides must keep two sides.
            if not self.favourable.strip() or not self.difficult.strip():
                raise RegistryError(f"{self.name}: INTERPRETABLE mà thiếu một trong hai mặt")
            if not self.boundaries:
                raise RegistryError(f"{self.name}: INTERPRETABLE mà không khai giới hạn luận giải")
        if self.status != STATUS_INTERPRETABLE and self.by_axis:
            raise RegistryError(f"{self.name}: chỉ sao INTERPRETABLE mới có chiếu theo trục")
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
        return (self.core, self.favourable, self.difficult, *self.boundaries,
                *(text for text in self.by_axis.values() if text),
                *(text for pair in self.by_state.values() for text in pair),
                self.note)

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
            "boundaries": list(self.boundaries),
            "byAxis": {axis: text for axis, text in self.by_axis.items()},
            "byState": {band: {"favourable": pair[0], "difficult": pair[1]}
                        for band, pair in self.by_state.items()},
            "positionalState": positional.state_of(self.name),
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


def _interpretable(name, group, role, dims, core, favourable, difficult, boundaries,
                   by_axis=None, weight=50, doctrine=DOCTRINE_COMMON, note="",
                   by_state=None) -> AuxStar:
    return AuxStar(name=name, group=group, role=role, status=STATUS_INTERPRETABLE,
                   dimensions=dims, core=core, favourable=favourable, difficult=difficult,
                   boundaries=boundaries, by_axis=dict(by_axis or {}), doctrine=doctrine,
                   weight=weight, note=note, by_state=dict(by_state or {}))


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
        {_HEALTH: "Nền sức khỏe có phần dự trữ: sức bền tích lại được theo thời gian, và hợp bồi "
                  "hơn hợp dồn.",
         _WEALTH: "Tài chính có nền giữ: phần vào được thì ở lại, và cách dùng nghiêng về chắc "
                  "chân hơn là bung ra.",
         _FAMILY: "Quan hệ gần có nền bền: điều đã gây dựng thì giữ được, và ít bị lung lay bởi "
                  "chuyện nhất thời."},
        weight=100),
    _interpretable(
        "Kình Dương", _G_TRO, ROLE_PRESSURE, (_FRICTION, _INITIATIVE),
        "lĩnh vực này có một cạnh sắc: xử lý thẳng và nhanh, kèm chỗ dễ va",
        "có sức cắt: dám bỏ phần thừa và dám nhận phần khó, mức dùng được tới đâu thì tùy vị trí",
        "dễ va chạm và dễ hao vì đi quá thẳng, mức phải bù tới đâu thì tùy vị trí",
        ("Kình Dương là điều kiện va chạm của cách biểu hiện, không suy ra thương tích hay tranh "
         "chấp đã định trước.",),
        {_HEALTH: "Nền sức khỏe có nhịp gắt: dùng sức theo lối dứt điểm, nên chỗ hao thường tới "
                  "nhanh chứ không tới dần.",
         _WEALTH: "Tài chính đi theo lối dứt khoát: vào ra đều nhanh, và quyết định thường đưa ra "
                  "sớm hơn là cân nhắc lâu.",
         _FAMILY: "Quan hệ gần có chỗ dễ va: nói thẳng nên rõ, nhưng chỗ đau thường nằm ngay ở "
                  "chỗ đã nói thẳng."},
        weight=100,
        # Miếu ở tứ mộ, hãm ở tứ chính — hai mức, và tám ô của sao này chia trọn vào đó.
        by_state={
            "STRONG": ("quyết đoán, dám cắt phần thừa và dám chịu phần khó; cạnh sắc ấy nhắm được "
                       "vào đúng chỗ cần cắt",
                       "vì nhắm được nên cũng dễ dùng quá tay, và chỗ va thường nằm ngay chỗ đã cố "
                       "ý đi thẳng"),
            "WEAK": ("chỗ vướng chỉ đúng phần cần rèn, và cách xử lý học được ở đây thường bền hơn",
                     "cạnh sắc khó nhắm nên hay va vào chỗ không định va, và tốn thêm một lượt để "
                     "gỡ"),
        }),
    _interpretable(
        "Đà La", _G_TRO, ROLE_PRESSURE, (_FRICTION, _EFFORT),
        "lĩnh vực này hay bị kéo dài: việc vướng lại ở khúc giữa và tốn thêm một lượt mới xong",
        "chịu được phần dai, ít bỏ dở giữa chừng, mức dùng được tới đâu thì tùy vị trí",
        "dễ chậm và dây dưa, tốn sức cho phần lẽ ra đã xong, mức phải bù tới đâu thì tùy vị trí",
        ("Đà La nói về độ ì và độ vướng, không suy ra một trở ngại cụ thể đã định trước.",),
        {_HEALTH: "Nền sức khỏe có phần trì: cái khó ít khi cấp, nhưng lâu tan và hay quay lại."},
        weight=100,
        by_state={
            "STRONG": ("độ ì thành sức bền: phần dai thì giữ được tới cùng và ít bị lung lay",
                       "vì giữ được nên cũng dễ giữ cả phần đáng bỏ, và chỗ chậm dần thành nếp"),
            "WEAK": ("phần vướng chỉ ra đúng chỗ cần dọn, và cách gỡ đã học thì dùng lại được",
                     "dễ dây dưa ở khúc giữa, nên cùng một phần đó tốn thêm một lượt mới xong"),
        }),
    _interpretable(
        "Văn Xương", _G_TRO, ROLE_SUPPORT, (_KNOW, _EXPRESS),
        "lĩnh vực này đi bằng chữ nghĩa và quy củ: có ghi chép, có thứ tự, có cách trình bày rõ",
        "học nhanh, viết và trình bày mạch lạc, giấy tờ gọn gàng",
        "dễ nặng hình thức, chuộng câu chữ hơn phần thực làm",
        ("Văn Xương nói về nếp học và cách diễn đạt, không suy ra một mức thành tựu cụ thể.",),
        {_HEALTH: None},
        weight=95),
    _interpretable(
        "Văn Khúc", _G_TRO, ROLE_SUPPORT, (_EXPRESS, _KNOW),
        "lĩnh vực này có phần tài hoa: ứng đối linh hoạt và diễn đạt có duyên",
        "nói và trình bày thuyết phục, xoay được tình thế bằng cách diễn đạt",
        "dễ hoa mỹ, dễ nói hay hơn làm và dễ đổi giọng theo người nghe",
        ("Văn Khúc nói về cách diễn đạt và mức linh hoạt, không suy ra một mức thành tựu cụ thể.",),
        {_HEALTH: None},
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
        "lĩnh vực này xoay xở được nhờ người bên cạnh và nhờ cách thu xếp mềm",
        "thu xếp khéo, ít khi rơi vào thế không còn đường nào",
        "dễ nhờ vả thành nếp, và dễ nhận phần thu xếp của người khác thay cho quyết định của mình",
        ("Hữu Bật nói về khả năng được thu xếp giúp, không suy ra một người cụ thể sẽ xuất hiện.",),
        {_HEALTH: "Nền sức khỏe dễ tìm được cách thu xếp lại nhịp sống khi cần."},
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
        "lĩnh vực này có cửa mở bất ngờ: lối đi hay tới từ chỗ không tính trước",
        "gặp may đúng lúc, và xoay được khi cửa chính đóng",
        "dễ trông vào cái tình cờ, nên ít chuẩn bị cho trường hợp nó không tới",
        ("Thiên Việt nói về khả năng có lối mở, không suy ra một cơ hội đã định trước.",),
        {_HEALTH: "Nền sức khỏe hay tìm được cách đổi nhịp đúng lúc, kể cả khi chưa chủ động tìm."},
        weight=90),
    _interpretable(
        "Địa Không", _G_TRO, ROLE_PRESSURE, (_CHANGE, _ATTACH),
        "lĩnh vực này có chỗ trống: điều tưởng nắm chắc lại tuột, và ý nghĩ thường đi trước thực tế",
        "nhìn thoáng, ít bám chấp, dám nghĩ khác và dám bỏ cái đã cũ",
        "dễ hụt, dễ theo ý tưởng mà bỏ phần nền, và dễ mất cái tưởng đã chắc",
        ("Địa Không nói về độ trống và độ hụt của một tính toán, không suy ra mất mát đã định "
         "trước.",),
        {_HEALTH: "Nền sức khỏe có phần hụt: sức tưởng còn thì lại hết trước dự tính.",
         _WEALTH: "Tài chính có chỗ trống: tính toán tưởng chắc lại không thành, và phần dự kiến "
                  "hay lệch so với phần thực nhận.",
         _FAMILY: "Quan hệ gần có chỗ hẫng: điều tưởng đã hiểu nhau lại không như mình nghĩ."},
        weight=100),
    _interpretable(
        "Địa Kiếp", _G_TRO, ROLE_PRESSURE, (_EFFORT, _FRICTION),
        "lĩnh vực này có chỗ hao: phần công sức bỏ ra hay rơi rớt trên đường trước khi tới đích",
        "quen với việc làm lại, nên bền hơn sau mỗi lần hao",
        "dễ hao ngầm, và phần đã tích được dễ vơi đi mà khó chỉ ra vơi ở đâu",
        ("Địa Kiếp là điều kiện hao hụt của cách biểu hiện, không suy ra một biến cố sụp đổ đã "
         "định trước.",
         "Địa Kiếp nói về cái giá phải trả trên đường đi, không kết luận về mức có hay mất của "
         "một người.",),
        {_HEALTH: "Nền sức khỏe hao trước khi thấy: sức đi mất trên đường chứ không mất ở đích.",
         _WEALTH: "Tài chính có chỗ rò: phần làm ra hao bớt trên đường, và chỗ hao thường không "
                  "nằm ở khoản lớn.",
         _FAMILY: "Quan hệ gần tốn phần vun đắp: công bỏ ra hay rơi rớt trước khi thành cái người "
                  "kia nhận được."},
        weight=100),
    _interpretable(
        "Hỏa Tinh", _G_TRO, ROLE_PRESSURE, (_INITIATIVE, _ENERGY),
        "lĩnh vực này bốc theo đợt: khởi rất mạnh rồi hạ nhanh, ít khi giữ đều",
        "dám xông và dứt điểm nhanh, mức dùng được tới đâu thì tùy vị trí",
        "dễ nóng và dễ đứt đoạn, mức phải bù tới đâu thì tùy vị trí",
        ("Hỏa Tinh nói về nhịp bốc và hạ, không suy ra tai nạn hay biến cố cụ thể.",),
        {_HEALTH: "Nền sức khỏe chạy theo đợt: bùng lên rồi hạ, nên phần hồi lại là chỗ cần giữ.",
         _WEALTH: "Tài chính đi theo đợt: được thì được nhanh, và cũng vơi nhanh nếu không có "
                  "nhịp giữ.",
         _FAMILY: "Quan hệ gần dễ nóng: chuyện bùng lên nhanh, và cũng nguội nhanh nếu không ai "
                  "quay lại nói tiếp."},
        weight=100,
        # Ba mức, vì bảng chấm hỏa/linh theo tam hợp cục nên có cả ô bình hòa.
        by_state={
            "STRONG": ("nhịp mạnh ấy mở được thế bí, và cái đà tạo ra thường đủ để đi tiếp",
                       "vì bốc mạnh nên đoạn hạ cũng rõ, và phần chưa kịp nguội dễ va vào lượt kế"),
            "NEUTRAL": ("nhịp bốc vừa phải nên còn chỗ chủ động chọn lúc dùng",
                        "vì không nổi bật nên phải cố ý mới thành đà; để tự nhiên thì tắt sớm"),
            "WEAK": ("vì phải xoay xở nên cách giữ nhịp học được ở đây thường kỹ hơn",
                     "đà lên khó thành, dễ đốt sức ở đoạn đầu rồi hụt đúng đoạn cần"),
        }),
    _interpretable(
        "Linh Tinh", _G_TRO, ROLE_PRESSURE, (_INNER, _FRICTION),
        "lĩnh vực này có chỗ âm ỉ: phần khó ít khi nổ ra mà đọng lại bên trong",
        "chịu được lâu và giữ được bề ngoài yên, mức dùng được tới đâu thì tùy vị trí",
        "dễ tích lại phần chưa nói ra, mức phải bù tới đâu thì tùy vị trí",
        ("Linh Tinh nói về mức đọng lại bên trong, không suy ra một sự việc đã định trước.",),
        {_HEALTH: "Nền sức khỏe giữ phần căng lại bên trong, nên nó hiện ra muộn hơn lúc nó bắt "
                  "đầu.",
         _FAMILY: "Quan hệ gần có phần không nói ra: điều khó đọng lại bên trong nên người kia "
                  "thường biết muộn."},
        weight=100,
        by_state={
            "STRONG": ("phần đọng lại thành sức ngầm: giữ được lâu mà không cần phô ra",
                       "vì giữ được nên cái căng cũng lâu tan, và người ngoài biết muộn hơn"),
            "NEUTRAL": ("mức đọng vừa phải nên còn kịp nói ra trước khi nó thành nếp",
                        "vì không rõ nên dễ bị bỏ qua; phải chủ ý mới thấy phần đang tích"),
            "WEAK": ("chỗ âm ỉ chỉ đúng phần cần nói ra, và một khi đã nói thì gỡ được nhanh",
                     "phần chưa nói ra tích dày hơn, nên cái khó lâu tan và hay trở lại"),
        }),
    _interpretable(
        "Thiên Mã", _G_TRO, ROLE_MODIFIER, (_CHANGE, _ADAPT),
        "lĩnh vực này ưa động: đổi chỗ, đổi việc hoặc đổi nhịp thì thông hơn là ngồi yên",
        "xoay chuyển nhanh, hợp với phần việc phải đi và phải đổi",
        "khó ngồi yên, dễ đứt mạch vì đổi liên tục trước khi phần cũ kịp thành nền",
        ("Thiên Mã nói về nhu cầu dịch chuyển và mức ưa đổi, không suy ra việc xuất ngoại hay "
         "chuyển chỗ ở.",),
        {_HEALTH: "Nền sức khỏe hợp với vận động và đổi nhịp; ngồi yên lâu là chỗ hao của người "
                  "này.",
         _WEALTH: "Tài chính chạy khi có luân chuyển: nguồn vào gắn với việc đi lại và đổi chỗ "
                  "hơn là với việc ngồi một chỗ.",
         _FAMILY: "Quan hệ gần cần khoảng động: gắn bó giữ được khi mỗi bên còn chỗ để đi và để "
                  "đổi."},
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
        {_HEALTH: None,
         _FAMILY: "Quan hệ gần mở bằng thiện cảm: dễ được để ý và dễ bắt đầu, nên phần giữ mới là "
                  "phần phải cố ý.",
         _CAREER: "Công việc có phần được để ý: quan hệ mở nhanh và cửa vào thường tới qua người "
                  "chứ không qua hồ sơ."},
        weight=85),
    _interpretable(
        "Hồng Loan", _G_PHU, ROLE_MODIFIER, (_RELATION, _PHASE),
        "lĩnh vực này có nét vui và nét kết nối, thiên về gắn bó hơn là cạnh tranh",
        "dễ gần, dễ được nhận và giữ được không khí nhẹ",
        "dễ mềm lòng, và dễ nhận phần thiệt để giữ hòa khí",
        ("Hồng Loan nói về sắc thái gắn kết, không suy ra một sự kiện hỷ sự nào.",),
        {_HEALTH: None},
        weight=80),
    _interpretable(
        "Thiên Hỷ", _G_PHU, ROLE_SUPPORT, (_PHASE, _EXPRESS),
        "lĩnh vực này giữ được nét nhẹ: sau chuyện không vui thường hồi lại tương đối nhanh",
        "tinh thần trở lại nhanh và giữ được sắc thái tích cực",
        "dễ bỏ qua phần đang hỏng vì nhìn về phía sáng quá sớm",
        ("Thiên Hỷ nói về khả năng hồi lại về mặt tinh thần, không suy ra một tin vui cụ thể.",),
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
        "biết mình còn thiếu, nên ít khi tự mãn",
        "dễ thấy trống dù đã có, và dễ đánh giá thấp phần mình thực sự nắm",
        ("Thiên Hư nói về khoảng cách giữa vẻ ngoài và phần lõi, không suy ra một thiếu thốn cụ "
         "thể.",),
        weight=70),
    _interpretable(
        "Cô Thần", _G_PHU, ROLE_PRESSURE, (_RELATION, _ATTACH),
        "lĩnh vực này có nét đứng một mình: ít dựa và ít mở ra ngoài",
        "tự lập, chịu được phần việc không ai chia và không cần được đồng tình",
        "dễ xa cách, khó nhận trợ giúp và dễ tự làm cho nặng",
        ("Cô Thần nói về khuynh hướng đứng riêng, không suy ra cảnh sống đơn độc.",),
        {_HEALTH: "Nền sức khỏe thường tự chịu: phần mệt ít được nói ra nên ít được đỡ đúng lúc."},
        weight=75),
    _interpretable(
        "Quả Tú", _G_PHU, ROLE_PRESSURE, (_RELATION, _INNER),
        "lĩnh vực này có nét lặng: giữ trong lòng nhiều hơn là chia ra",
        "kín kẽ, giữ được phần riêng và không dễ bị lay",
        "dễ để phần nặng ở lại bên trong, nên người ngoài không biết đường mà đỡ",
        ("Quả Tú nói về mức giữ kín, không suy ra cảnh sống đơn độc.",),
        {_HEALTH: "Nền sức khỏe giữ phần khó lại bên trong, nên nó được biết tới muộn."},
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
        "phản ứng nhanh khi bị đặt vào thế bất ngờ",
        "dễ trở tay không kịp, và mất thêm vì phải xử lý gấp",
        ("Kiếp Sát nói về độ đột ngột của cái khó, không suy ra tai họa hay biến cố cụ thể.",),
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
                  "chùng."},
        weight=80),
    _interpretable(
        "Thiên Diêu", _G_PHU, ROLE_MODIFIER, (_RELATION, _EXPRESS),
        "lĩnh vực này có nét mềm và khéo, kèm chỗ dễ nghiêng theo cảm tính",
        "tinh ý, đọc được không khí và thu xếp được bằng cách mềm",
        "dễ chiều theo cảm giác lúc đó, và dễ mờ ranh giới giữa khéo và né",
        ("Thiên Diêu nói về sắc thái mềm và mức nhạy cảm, không suy ra một sự việc trong quan hệ.",),
        {_HEALTH: None},
        weight=75),
    _interpretable(
        "Thiên Y", _G_PHU, ROLE_SUPPORT, (_ADAPT, _INNER),
        "lĩnh vực này có chỗ được chăm: phần đang hỏng thường tìm được cách chữa",
        "biết tìm đúng người và đúng cách khi cần được giúp",
        "dễ trông vào việc sẽ có người chữa giúp, nên chậm sửa từ gốc",
        ("Thiên Y nói về khả năng được chăm sóc đúng lúc, không suy ra một kết luận y khoa.",),
        weight=70),
    _interpretable(
        "Thiên Giải", _G_PHU, ROLE_SUPPORT, (_ADAPT, _FRICTION),
        "lĩnh vực này có lối ra: chỗ tắc thường tìm được đường đi tiếp",
        "ít khi bí hẳn, và hay thấy phương án thứ hai",
        "dễ trông vào việc rồi sẽ có lối, nên chậm xử lý phần gốc",
        ("Thiên Giải nói về khả năng tìm được lối ra, không phải một bảo đảm rằng cái khó sẽ hết.",),
        weight=60),
    _interpretable(
        "Địa Giải", _G_PHU, ROLE_SUPPORT, (_ADAPT, _ENV),
        "lĩnh vực này thường có điều kiện bên ngoài nới ra đúng lúc",
        "hoàn cảnh hay dịu đi vào lúc cần nhất",
        "dễ đợi hoàn cảnh đổi thay vì tự đổi cách làm",
        ("Địa Giải nói về khả năng hoàn cảnh nới ra, không phải một bảo đảm cho kết quả.",),
        weight=55),
    _interpretable(
        "Giải Thần", _G_PHU, ROLE_SUPPORT, (_ADAPT, _INNER),
        "lĩnh vực này có chỗ nhẹ đi: phần căng hiếm khi giữ nguyên cường độ lâu",
        "cái khó thường ngắn hơn dự tính, và tinh thần trở lại được",
        "dễ coi nhẹ phần đang khó vì nó vẫn thường qua",
        ("Giải Thần nói về khả năng phần căng dịu xuống, không phải một bảo đảm cho kết quả.",),
        weight=55),
    _interpretable(
        "Tam Thai", _G_PHU, ROLE_MODIFIER, (_EXPRESS, _ENV),
        "lĩnh vực này thường được nâng về mặt vị trí và hình ảnh, hơn mức phần thực đang có",
        "được đặt vào chỗ trang trọng và được nói tới đúng mực",
        "dễ bị đặt cao hơn thực lực, nên phải gồng để theo cho kịp",
        ("Tam Thai nói về mức được nâng đỡ về hình thức, không suy ra chức vị hay danh phận.",),
        weight=55),
    _interpretable(
        "Bát Tọa", _G_PHU, ROLE_MODIFIER, (_STABILITY, _ENV),
        "lĩnh vực này có chỗ ngồi vững, hợp với việc giữ một vị trí lâu dài",
        "bền chỗ, và cái đã đứng được thì khó bị lay",
        "dễ ngại rời chỗ đang yên, kể cả khi chỗ đó đã hết dư địa",
        ("Bát Tọa nói về độ bền chỗ, không suy ra chức vị hay danh phận.",),
        weight=55),
    _interpretable(
        "Ân Quang", _G_PHU, ROLE_SUPPORT, (_ENV, _RELATION),
        "lĩnh vực này dễ được ghi nhận: phần đã làm thường có người nói giúp",
        "công sức được nhìn thấy, và hay có người đứng ra bảo chứng",
        "dễ trông vào việc được ghi nhận, nên hụt hẫng khi phần đó không tới",
        ("Ân Quang nói về khả năng được ghi nhận, không suy ra một sự công nhận đã định trước.",),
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
        weight=60,
        note="Xem ghi chú của Ân Quang: cùng một cặp, cùng một mức thẩm quyền."),
    _interpretable(
        "Thiên Quan", _G_PHU, ROLE_SUPPORT, (_ENV, _KNOW),
        "lĩnh vực này hợp với khuôn khổ chính quy và dễ được đặt vào vai có trách nhiệm",
        "đứng được trong khuôn khổ, và được giao phần cần người đáng tin",
        "dễ nặng gánh trách nhiệm, và khó từ chối phần được giao",
        ("Thiên Quan nói về mức hợp với khuôn khổ, không suy ra chức vị cụ thể.",),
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
        weight=50),
    _interpretable(
        "Phong Cáo", _G_PHU, ROLE_MODIFIER, (_EXPRESS, _ENV),
        "lĩnh vực này có phần được công bố: cái đã làm dễ được nói ra thành lời",
        "phần đóng góp được nêu tên, không bị chìm",
        "dễ nặng về phần được nêu hơn phần thực làm",
        ("Phong Cáo nói về mức được nêu tên, không suy ra chức vị cụ thể.",),
        weight=50),
    _interpretable(
        "Thiên Không", _G_PHU, ROLE_PRESSURE, (_CHANGE, _ATTACH),
        "lĩnh vực này có chỗ hẫng: cái đang chắc có thể đổi nghĩa rất nhanh",
        "buông được cái đã hết vai, và không bám vào phần đã qua",
        "dễ hẫng khi điều tưởng chắc đổi, và dễ mất niềm tin vào phần còn lại",
        ("Thiên Không nói về độ hẫng của một tính toán, không suy ra mất mát đã định trước.",),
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
        weight=70),
    _interpretable(
        "Thiếu Dương", _G_TT, ROLE_SUPPORT, (_INITIATIVE, _PHASE),
        "lĩnh vực này có nét sáng và hướng ra ngoài, hợp với việc mở đầu",
        "khởi việc thuận và giữ được nhịp đi lên",
        "dễ mạnh phần mở mà nhẹ phần giữ",
        ("Thiếu Dương nói về sắc thái mở đầu, không suy ra một kết quả cụ thể.",),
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
        weight=45),
    _interpretable(
        "Quan Phù", _G_TT, ROLE_PRESSURE, (_FRICTION, _ENV),
        "lĩnh vực này hay vướng giấy tờ, quy định và lời ra tiếng vào",
        "quen với thủ tục nên ít khi bị bất ngờ vì quy định",
        "dễ mất thời gian cho phần thủ tục và phần phải giải trình",
        ("Quan Phù nói về mức vướng thủ tục, không suy ra chuyện pháp lý.",),
        weight=55),
    _interpretable(
        "Tử Phù", _G_TT, ROLE_PRESSURE, (_CHANGE, _ATTACH),
        "lĩnh vực này có chỗ phải khép lại: phần cũ cần kết thúc trước khi phần mới mở",
        "dứt được cái đã hết vai và không kéo dài phần đã xong",
        "dễ mất mát khi buông, và dễ tiếc phần vừa khép",
        ("Tử Phù nói về nhịp khép lại của một giai đoạn, không suy ra biến cố.",),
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
        weight=50),
    _interpretable(
        "Lực Sĩ", _G_BS, ROLE_SUPPORT, (_INITIATIVE, _ENERGY),
        "lĩnh vực này có sức làm: chịu được phần việc nặng và phần việc dài",
        "bền sức, gánh được phần người khác ngại",
        "dễ ôm quá phần mình gánh nổi, vì vẫn còn gánh được",
        ("Lực Sĩ nói về mức chịu tải, không suy ra thể trạng.",),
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
        weight=55),
    _interpretable(
        "Tướng Quân", _G_BS, ROLE_SUPPORT, (_INITIATIVE, _SELF),
        "lĩnh vực này có thế chủ động: dám cầm việc và dám đứng mũi",
        "quyết nhanh, cầm được việc khó và kéo được người theo",
        "dễ áp đặt, và dễ tự nhận phần lẽ ra nên chia",
        ("Tướng Quân nói về mức chủ động, không suy ra chức vị.",),
        weight=55),
    _interpretable(
        "Tấu Thư", _G_BS, ROLE_SUPPORT, (_EXPRESS, _KNOW),
        "lĩnh vực này mạnh ở phần trình bày: nói và viết ra thì rõ hơn khi để trong đầu",
        "trình bày thuyết phục, giấy tờ mạch lạc",
        "dễ dừng ở phần trình bày mà nhẹ phần làm",
        ("Tấu Thư nói về mức mạch lạc khi trình bày, không suy ra một kết quả cụ thể.",),
        {_HEALTH: None},
        weight=50),
    _interpretable(
        "Phi Liêm", _G_BS, ROLE_PRESSURE, (_ENV, _RELATION),
        "lĩnh vực này dễ vướng tiếng: chuyện của mình hay được bàn sau lưng",
        "biết giữ ý và ít để lộ phần không cần lộ",
        "dễ mệt vì lời bàn, và dễ phải xử lý phần không do mình gây ra",
        ("Phi Liêm nói về mức dễ bị bàn tán, không suy ra một sự việc cụ thể.",),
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
        weight=60),
    _interpretable(
        "Phục Binh", _G_BS, ROLE_PRESSURE, (_ENV, _ATTENTION),
        "lĩnh vực này có phần ngầm: điều đáng chú ý không nằm ở chỗ nhìn thấy",
        "cảnh giác đúng mức và không tin ngay vào bề mặt",
        "dễ nghi ngờ quá đà, và dễ mệt vì phải đề phòng liên tục",
        ("Phục Binh nói về phần chưa lộ ra của hoàn cảnh, không suy ra việc bị phản bội.",),
        {_FAMILY: "Quan hệ gần có phần chưa nói hết: điều đáng chú ý nằm ở chỗ không được đưa ra, "
                  "chứ không ở chỗ đã đưa ra.",
         _WEALTH: "Tài chính có phần chưa lộ: khoản đáng chú ý thường là khoản không nằm trong "
                  "bảng đang nhìn.",
         _HEALTH: "Nền sức khỏe có phần chưa hiện: dấu hiệu đáng chú ý ít khi là dấu hiệu dễ thấy "
                  "nhất."},
        weight=60),
    _interpretable(
        "Quan Phủ", _G_BS, ROLE_PRESSURE, (_FRICTION, _ENV),
        "lĩnh vực này dễ vướng phép tắc và chuyện phải phân xử đúng sai",
        "rành lệ luật nên ít khi sai phần thủ tục",
        "dễ sa vào tranh đúng sai, và tốn sức cho phần phân bua",
        ("Quan Phủ nói về mức phải phân xử, không suy ra chuyện pháp lý.",),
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
            "boundaries": list(self.boundaries), "dimensions": list(self.dimensions),
            "projectionKind": self.projection_kind, "weight": self.weight,
            "grade": self.grade, "band": self.band, "conditioned": self.conditioned,
        }


def _project(text: str, axis_id: str) -> str:
    """Placeholder voice → this axis's own noun. Empty when the result would leak another domain."""
    if not text:
        return ""
    moved = dp.substitute_noun(text, axis_id)
    return "" if dp.leaks(moved, axis_id) else moved


def for_palace(name: str, palace: str, grade: str = "") -> AuxStarReading | None:
    """The star's reading at one palace, or ``None`` when nothing is licensed there.

    ``None`` is returned for four separate reasons and all four are correct: the star is not in the
    registry, its meaning is owned elsewhere, its status does not speak, or **this axis declines it**
    — either by an explicit ``None`` override or because every dimension it speaks in is one the
    axis contract excludes. Withholding by axis is the mechanism that keeps Đào Hoa out of a health
    reading without keeping it out of the registry.

    ``grade`` is the star's độ sáng word at the branch it sits on, as
    :func:`fate_reader.tuvi.aux_brightness` gives it. It reaches only the two **expression** halves:
    passing it changes *how* the star's tendency is said to come out, never *what* the star means.
    For the four stars :mod:`fate_reader.aux_star_positional` adopts, omitting it falls back to a
    base pair written in explicitly conditional voice — which is the honest reading when the caller
    does not know the position, and is deliberately weaker than what the conditioned pair says.
    """
    star = get(name)
    if star is None or star.owner or star.status not in SPEAKING_STATUSES:
        return None

    axis_id = dp.AXIS_FOR_PALACE.get(palace, "")
    contract = dp.DOMAIN_CONTRACTS.get(axis_id)
    if contract and star.dimensions and \
            set(star.dimensions).issubset(contract.excluded_dimensions):
        return None

    kind = dp.KIND_NOUN
    if axis_id in star.by_axis:
        override = star.by_axis[axis_id]
        if override is None:
            return None
        core = override
        kind = dp.KIND_SEMANTIC
    else:
        core = _project(star.core, axis_id)
    if not core:
        return None

    band = pi.brightness_band(grade) if grade else ""
    pair = star.by_state.get(band) if band else None
    favourable, difficult = pair if pair else (star.favourable, star.difficult)

    from . import product_synthesis as ps  # noqa: PLC0415 — lazy: product_synthesis is heavy.

    return AuxStarReading(
        name=name,
        palace=palace,
        domain=ps.PALACE_FRAME.get(palace, palace),
        axis_id=axis_id,
        role=star.role,
        status=star.status,
        core=core,
        favourable=_project(favourable, axis_id),
        difficult=_project(difficult, axis_id),
        boundaries=star.boundaries,
        dimensions=star.dimensions,
        projection_kind=kind,
        weight=star.weight,
        grade=grade,
        band=band,
        conditioned=pair is not None,
    )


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
    }


def provenance_audit() -> dict:
    """Who is responsible for each meaning, and what is *not* claimed."""
    rows = [REGISTRY[name].provenance() for name in tuvi.AUX_STAR_NAMES if name in REGISTRY]
    by_doctrine: dict[str, int] = {level: 0 for level in DOCTRINE_LEVELS}
    for row in rows:
        by_doctrine[row["doctrine"]] += 1
    return {
        "rows": rows,
        "byDoctrine": by_doctrine,
        "sourceLocked": 0,
        "interpretationScope": INTERPRETATION_SCOPE,
        "reviewStatus": REVIEW_STATUS,
        "note": ("Không mệnh đề luận giải nào ở đây được khóa nguồn: nguồn an sao chỉ cấp phép cho "
                 "phạm vi PLACEMENT, và bộ quy tắc chưa khóa được ấn bản + số trang cho phạm vi "
                 "INTERPRETATION."),
    }


def manifest() -> dict:
    """Everything a review package needs, in one call."""
    return {
        "authority": AUTHORITY,
        "version": REGISTRY_VERSION,
        "inventory": tuvi.star_inventory(),
        "audit": audit(),
        "provenance": provenance_audit(),
        "stars": [REGISTRY[name].to_dict() for name in tuvi.AUX_STAR_NAMES if name in REGISTRY],
    }


# --- Invariants ------------------------------------------------------------------------------------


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

    palaces = list(ps.PALACE_FRAME)
    rendered_by_palace: dict[str, set[str]] = {}
    for name in tuvi.AUX_STAR_NAMES:
        seen: dict[str, str] = {}
        for palace in palaces:
            reading = for_palace(name, palace)
            if reading is None:
                continue
            for text in (reading.core, reading.favourable, reading.difficult):
                if not text:
                    continue
                if text is reading.core and dp.is_placeholder(text):
                    problems.append(f"{name} @ {palace}: còn giọng thay thế sau khi chiếu")
                if dp.leaks(text, reading.axis_id):
                    problems.append(f"{name} @ {palace}: rò từ vựng ngoài trục")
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

    if not rendered_by_palace:
        problems.append("không chiếu được nghĩa nào vào cung nào")
    return problems
