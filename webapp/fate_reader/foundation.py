"""Nền tảng tổng thể — the foundation facts SECTION 2 rests on, as canonical records.

Phase 1 of the framework refactor. **Additive only.** Nothing here changes an existing algorithm:
every value is either read from a canonical source that already exists, or derived from two of them
by a pure function. The engine's calendar, placement, palace rotation, brightness, tứ hóa, Ten Gods,
strength, relation and period modules are untouched.

Three facts and one aggregate
-----------------------------

``YinYangProfile``      Âm/Dương of the birth year stem × gender → the đại vận direction. It has
                        been computed **three times inline** — in :func:`tuvi._build_dai_van`, in
                        :func:`bazi.build_luck_run` and in the Hỏa/Linh placement — and published
                        nowhere, so nothing could cite it.
``MenhCucRelationFact`` Cục sinh Mệnh / Mệnh sinh Cục / tương hòa / khắc. Both elements are already
                        canonical (``banMenh.element`` and ``elementBalance.cucElement``); the
                        *relation* between them was computed nowhere at all.
``TuViTrangSinhFact``   The cục-keyed twelve-stage ring, per branch, as a fact rather than as twelve
                        stars in twelve palace star lists.
``NatalFoundationContext``  A read model over the three, holding **references**, not copies.

Two rules this module is built to obey
--------------------------------------

**A deterministic fact is not an interpretation.** ``Mộc sinh Hỏa`` is arithmetic over a closed
five-element cycle and is a fact. "Cục sinh Mệnh nên cuộc đời thuận lợi" is doctrine, needs a named
rule and a source, and this module will not produce it. Where the doctrine is not sourced the record
says :data:`STATUS_SOURCE_PENDING` and the section prints the fact with a technical explanation —
which is honest, and is what the ruleset already does for its two unlocked modules.

**Checked-and-absent is not the same as never-checked.** Every facet of the context is a
:class:`ContextFacet` carrying ``PRESENT``, ``ABSENT``, ``NOT_APPLICABLE`` or ``SOURCE_PENDING``. A
missing key never means "no": it means nobody looked, and the difference is the whole reason a
reader can trust a negative statement. Phase 2's ``PalaceReadingContext`` reuses this shape.

The two twelve-stage rings, and why the type matters
----------------------------------------------------

``tuvi.py`` holds **two** twelve-stage cycles that share the words Trường Sinh, Mộc Dục, Lâm Quan,
Đế Vượng…:

* the **cục-keyed** Tử Vi ring (``tuvi._TRANG_SINH_START``), which is what SECTION 2.3 means;
* a **thiên-can-keyed** ring (``tuvi.py`` ≈ line 2108) used by the Bát Tự layer.

They mean different things and must never be interchanged. A string field would not prevent it —
``stage="LAM_QUAN"`` reads correct in both systems — so the stages are two **distinct enum types**,
:class:`TuViTrangSinhStage` and :class:`BaziChangShengStage`, with no common base and no coercion.
Passing a Bát Tự stage to a Tử Vi renderer is a ``TypeError``, not a subtle mis-reading. This mirrors
what :mod:`fate_reader.layers` already does for the two ten-year objects, and for the same reason.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field

from . import canon, synthesis

# --- Status vocabularies ---------------------------------------------------------------------------

#: Checked-but-absent semantics. ``ABSENT`` is an answer; a missing field is not.
STATUS_PRESENT = "PRESENT"
STATUS_ABSENT = "ABSENT"
STATUS_NOT_APPLICABLE = "NOT_APPLICABLE"
STATUS_SOURCE_PENDING = "SOURCE_PENDING"
#: Nobody has looked yet. **Not** the same as :data:`STATUS_ABSENT`, and the difference is the whole
#: value of this vocabulary: "checked, and there is none" is a statement a reader may rely on, while
#: "not evaluated" is a promise that a later phase will answer. Phase 2's ``pattern_matches`` facet
#: is the first user — the Pattern Engine is Phase 3A, so every palace context says so in the only
#: word that means it.
STATUS_NOT_EVALUATED = "NOT_EVALUATED"

FACET_STATUSES = (STATUS_PRESENT, STATUS_ABSENT, STATUS_NOT_APPLICABLE, STATUS_NOT_EVALUATED,
                  STATUS_SOURCE_PENDING)

#: How complete an aggregate is. ``FACT_ONLY`` is the honest state for a facet whose placement is
#: deterministic but whose *meaning* has no sourced rule — which is most of this module today.
COMPLETENESS_COMPLETE = "COMPLETE"
COMPLETENESS_FACT_ONLY = "FACT_ONLY"
COMPLETENESS_SOURCE_PENDING = "SOURCE_PENDING"
COMPLETENESS_NOT_APPLICABLE = "NOT_APPLICABLE"

COMPLETENESS_STATES = (COMPLETENESS_COMPLETE, COMPLETENESS_FACT_ONLY,
                       COMPLETENESS_SOURCE_PENDING, COMPLETENESS_NOT_APPLICABLE)

#: Source ids. The foundation reuses the ruleset's existing module sources rather than minting new
#: ones — the placement it reads is the placement those modules already perform.
SOURCE_PLACEMENT = "FR_AN_SAO_CLASSICAL_v1.0"          # SOURCE_PENDING in the ruleset
SOURCE_PALACE_ROTATION = "FR_PALACE_ROTATION_NGHICH_v1.0"
SOURCE_TRANSFORMATION = "WANG_TINGZHI_ZHONGZHOU_v1.0"
SOURCE_PRODUCT_POLICY = "FR_CROSS_SOURCE_SYNTHESIS_2.1"

#: Derivation rules. These license a *fact*, not a reading: "these two elements stand in this
#: relation" and "this branch carries this stage", nothing more.
RULE_DIRECTION = "RULE_DIRECTION_FROM_YEAR_GENDER_v1"
RULE_MENH_CUC = "RULE_MENH_CUC_RELATION_v1"
RULE_TRANG_SINH = "RULE_TUVI_TRANG_SINH_PLACEMENT_v1"
RULE_VERSION = "1.0"


# --- Enums: no Vietnamese string is ever parsed to reach a decision --------------------------------


class Polarity(enum.Enum):
    """Âm / Dương. An enum because ``"Âm nữ"`` is a *label*, not an input to arithmetic."""

    DUONG = "DUONG"
    AM = "AM"


class Gender(enum.Enum):
    NAM = "NAM"
    NU = "NU"


class Direction(enum.Enum):
    """Which way the đại vận run. Thuận = forward, nghịch = backward."""

    THUAN = "THUAN"
    NGHICH = "NGHICH"


class YinYangProfileCode(enum.Enum):
    """The four classical combinations, named once so nothing has to re-derive them."""

    DUONG_NAM = "DUONG_NAM"
    DUONG_NU = "DUONG_NU"
    AM_NAM = "AM_NAM"
    AM_NU = "AM_NU"


class TuViTrangSinhStage(enum.Enum):
    """The Tử Vi cục-keyed twelve-stage ring.

    **Not interchangeable with** :class:`BaziChangShengStage`. The two share stage names and mean
    different things; keeping them as separate enum types is what makes a mix-up a ``TypeError``
    instead of a plausible-looking sentence.
    """

    TRANG_SINH = "TRANG_SINH"
    MOC_DUC = "MOC_DUC"
    QUAN_DOI = "QUAN_DOI"
    LAM_QUAN = "LAM_QUAN"
    DE_VUONG = "DE_VUONG"
    SUY = "SUY"
    BENH = "BENH"
    TU = "TU"
    MO = "MO"
    TUYET = "TUYET"
    THAI = "THAI"
    DUONG = "DUONG"


class BaziChangShengStage(enum.Enum):
    """The Bát Tự thiên-can-keyed ring. Declared here **only** so the distinction is expressible.

    Nothing in Phase 1 produces one. It exists so a future caller has a type to use and cannot reach
    for the Tử Vi enum by accident.
    """

    TRANG_SINH = "TRANG_SINH"
    MOC_DUC = "MOC_DUC"
    QUAN_DOI = "QUAN_DOI"
    LAM_QUAN = "LAM_QUAN"
    DE_VUONG = "DE_VUONG"
    SUY = "SUY"
    BENH = "BENH"
    TU = "TU"
    MO = "MO"
    TUYET = "TUYET"
    THAI = "THAI"
    DUONG = "DUONG"


#: Display names. Rendering happens here, at the edge; the fact stores the enum.
TUVI_STAGE_VI = {
    TuViTrangSinhStage.TRANG_SINH: "Trường Sinh",
    TuViTrangSinhStage.MOC_DUC: "Mộc Dục",
    TuViTrangSinhStage.QUAN_DOI: "Quan Đới",
    TuViTrangSinhStage.LAM_QUAN: "Lâm Quan",
    TuViTrangSinhStage.DE_VUONG: "Đế Vượng",
    TuViTrangSinhStage.SUY: "Suy",
    TuViTrangSinhStage.BENH: "Bệnh",
    TuViTrangSinhStage.TU: "Tử",
    TuViTrangSinhStage.MO: "Mộ",
    TuViTrangSinhStage.TUYET: "Tuyệt",
    TuViTrangSinhStage.THAI: "Thai",
    TuViTrangSinhStage.DUONG: "Dưỡng",
}

#: The ring in order, matching ``tuvi._TRANG_SINH``. Kept as its own tuple so this module does not
#: depend on the *ordering* of a private list in the chart engine — only on its start branch.
TUVI_STAGE_ORDER = (
    TuViTrangSinhStage.TRANG_SINH, TuViTrangSinhStage.MOC_DUC, TuViTrangSinhStage.QUAN_DOI,
    TuViTrangSinhStage.LAM_QUAN, TuViTrangSinhStage.DE_VUONG, TuViTrangSinhStage.SUY,
    TuViTrangSinhStage.BENH, TuViTrangSinhStage.TU, TuViTrangSinhStage.MO,
    TuViTrangSinhStage.TUYET, TuViTrangSinhStage.THAI, TuViTrangSinhStage.DUONG,
)


# --- 2.1 YinYangProfile ---------------------------------------------------------------------------

#: Đại vận direction: **Dương Nam and Âm Nữ go thuận; Âm Nam and Dương Nữ go nghịch.** This is the
#: rule ``tuvi._build_dai_van`` and ``bazi.build_luck_run`` already apply; Phase 1 publishes it
#: rather than changing it, and a property test asserts the published value equals the one the
#: existing đại vận ordering used.
_DIRECTION = {
    YinYangProfileCode.DUONG_NAM: Direction.THUAN,
    YinYangProfileCode.AM_NU: Direction.THUAN,
    YinYangProfileCode.AM_NAM: Direction.NGHICH,
    YinYangProfileCode.DUONG_NU: Direction.NGHICH,
}


@dataclass(frozen=True)
class YinYangProfile:
    """Âm/Dương of the birth year × gender, and the đại vận direction that follows."""

    year_stem: str
    year_stem_polarity: Polarity
    gender: Gender
    profile_code: YinYangProfileCode
    decade_direction: Direction
    fact_id: str
    direction_rule_id: str = RULE_DIRECTION
    source_id: str = SOURCE_PALACE_ROTATION

    def to_dict(self) -> dict:
        return {
            "factId": self.fact_id,
            "family": "yin_yang_profile",
            "yearStem": self.year_stem,
            "yearStemPolarity": self.year_stem_polarity.value,
            "gender": self.gender.value,
            "profileCode": self.profile_code.value,
            "decadeDirection": self.decade_direction.value,
            "directionRuleId": self.direction_rule_id,
            "ruleVersion": RULE_VERSION,
            "sourceIds": [self.source_id],
        }


def _stem_index(chart: dict) -> int:
    """The birth year's heavenly-stem index, from the canonical pillar — never from a label."""
    for pillar in chart.get("pillars") or ():
        if isinstance(pillar, dict) and pillar.get("label") in ("Năm", "Year"):
            index = pillar.get("canIndex")
            if isinstance(index, int):
                return index
    pillars = chart.get("pillars") or ()
    if pillars and isinstance(pillars[0], dict) and isinstance(pillars[0].get("canIndex"), int):
        return int(pillars[0]["canIndex"])
    return -1


def yin_yang_profile(chart: dict) -> YinYangProfile | None:
    """The chart's :class:`YinYangProfile`, or ``None`` when the year pillar is unavailable.

    Reads ``pillars[Năm].canIndex`` and ``chart["gender"]``. The polarity is the **parity of the stem
    index** — even is Dương — which is arithmetic over the canonical sexagenary cycle, not a reading
    of the Vietnamese label.
    """
    index = _stem_index(chart)
    if index < 0:
        return None
    polarity = Polarity.DUONG if index % 2 == 0 else Polarity.AM
    raw_gender = str(chart.get("gender") or "").strip().lower()
    if raw_gender in ("nam", "male", "m"):
        gender = Gender.NAM
    elif raw_gender in ("nữ", "nu", "female", "f"):
        gender = Gender.NU
    else:
        return None
    code = YinYangProfileCode[f"{polarity.value}_{gender.value}"]
    stem = ""
    for pillar in chart.get("pillars") or ():
        if isinstance(pillar, dict) and pillar.get("label") in ("Năm", "Year"):
            stem = str(pillar.get("can") or "")
            break
    return YinYangProfile(
        year_stem=stem,
        year_stem_polarity=polarity,
        gender=gender,
        profile_code=code,
        decade_direction=_DIRECTION[code],
        fact_id=f"yin_yang_profile:{code.value}={_DIRECTION[code].value}",
    )


# --- 2.2 MenhCucRelationFact ----------------------------------------------------------------------

RELATION_CUC_SINH_MENH = "CUC_SINH_MENH"
RELATION_MENH_SINH_CUC = "MENH_SINH_CUC"
RELATION_TUONG_HOA = "TUONG_HOA"
RELATION_MENH_KHAC_CUC = "MENH_KHAC_CUC"
RELATION_CUC_KHAC_MENH = "CUC_KHAC_MENH"

MENH_CUC_RELATIONS = (RELATION_CUC_SINH_MENH, RELATION_MENH_SINH_CUC, RELATION_TUONG_HOA,
                      RELATION_MENH_KHAC_CUC, RELATION_CUC_KHAC_MENH)

ELEMENTS = ("Kim", "Mộc", "Thủy", "Hỏa", "Thổ")
#: X sinh Y — the generating cycle.
_SINH = {"Mộc": "Hỏa", "Hỏa": "Thổ", "Thổ": "Kim", "Kim": "Thủy", "Thủy": "Mộc"}
#: X khắc Y — the overcoming cycle.
_KHAC = {"Mộc": "Thổ", "Thổ": "Thủy", "Thủy": "Hỏa", "Hỏa": "Kim", "Kim": "Mộc"}

MENH_CUC_LABELS_VI = {
    RELATION_CUC_SINH_MENH: "Cục sinh Mệnh",
    RELATION_MENH_SINH_CUC: "Mệnh sinh Cục",
    RELATION_TUONG_HOA: "Mệnh và Cục tương hòa",
    RELATION_MENH_KHAC_CUC: "Mệnh khắc Cục",
    RELATION_CUC_KHAC_MENH: "Cục khắc Mệnh",
}


@dataclass(frozen=True)
class MenhCucRelationFact:
    """How the Mệnh element and the Cục element stand to each other. A fact, not a verdict."""

    menh_element: str
    cuc_element: str
    relation: str
    fact_id: str
    derivation_rule_id: str = RULE_MENH_CUC
    source_id: str = SOURCE_PLACEMENT

    @property
    def label_vi(self) -> str:
        return MENH_CUC_LABELS_VI.get(self.relation, self.relation)

    def to_dict(self) -> dict:
        return {
            "factId": self.fact_id,
            "family": "menh_cuc_relation",
            "menhElement": self.menh_element,
            "cucElement": self.cuc_element,
            "relation": self.relation,
            "labelVi": self.label_vi,
            "derivationRuleId": self.derivation_rule_id,
            "ruleVersion": RULE_VERSION,
            "sourceIds": [self.source_id],
        }


def element_relation(menh_element: str, cuc_element: str) -> str | None:
    """The relation between two ngũ hành, or ``None`` when either is not an element.

    Pure arithmetic over the two classical cycles. Deliberately total over the 25 ordered pairs and
    deliberately silent about what any of them *means*.
    """
    if menh_element not in ELEMENTS or cuc_element not in ELEMENTS:
        return None
    if menh_element == cuc_element:
        return RELATION_TUONG_HOA
    if _SINH.get(cuc_element) == menh_element:
        return RELATION_CUC_SINH_MENH
    if _SINH.get(menh_element) == cuc_element:
        return RELATION_MENH_SINH_CUC
    if _KHAC.get(menh_element) == cuc_element:
        return RELATION_MENH_KHAC_CUC
    if _KHAC.get(cuc_element) == menh_element:
        return RELATION_CUC_KHAC_MENH
    return RELATION_TUONG_HOA


def menh_cuc_relation(chart: dict) -> MenhCucRelationFact | None:
    """The chart's Mệnh–Cục relation, read from the two elements the engine already publishes."""
    menh_element = str(((chart.get("banMenh") or {}).get("element")) or "")
    cuc_element = str(((chart.get("elementBalance") or {}).get("cucElement")) or "")
    relation = element_relation(menh_element, cuc_element)
    if relation is None:
        return None
    return MenhCucRelationFact(
        menh_element=menh_element,
        cuc_element=cuc_element,
        relation=relation,
        fact_id=f"menh_cuc_relation:{menh_element}_{cuc_element}={relation}",
    )


# --- 2.3 TuViTrangSinhFact ------------------------------------------------------------------------

#: Cục → the branch Trường Sinh sits on. **The single source of this table.** It was declared twice —
#: here and as ``tuvi._TRANG_SINH_START`` — with the same five values, which is one edit away from
#: two rings that disagree; Phase 1 recorded the duplicate as a finding and Phase 2 closed it.
#: :mod:`fate_reader.tuvi` now imports this constant, so the placement the engine performs and the
#: fact this module publishes cannot drift apart. The values are pinned by a frozen oracle.
TRANG_SINH_START = {2: 8, 3: 11, 4: 5, 5: 8, 6: 2}


@dataclass(frozen=True)
class TuViTrangSinhFact:
    """One branch's stage in the Tử Vi cục-keyed ring."""

    branch: int
    stage: TuViTrangSinhStage
    cuc: int
    layer: str
    fact_id: str
    #: Which way the ring ran from the cục's start branch — the life direction, from 2.1.
    direction: Direction = Direction.THUAN
    rule_id: str = RULE_TRANG_SINH
    source_id: str = SOURCE_PLACEMENT
    #: The placement is deterministic; the ring's *doctrine* is not edition-locked, so the fact
    #: carries the ruleset's own status rather than implying more certainty than the source has.
    source_status: str = STATUS_SOURCE_PENDING

    @property
    def stage_vi(self) -> str:
        return TUVI_STAGE_VI[self.stage]

    def to_dict(self) -> dict:
        return {
            "factId": self.fact_id,
            "family": "tuvi_trang_sinh",
            "ring": "TUVI_CUC",
            "branch": self.branch,
            "branchVi": canon._branch_vi(self.branch),  # noqa: SLF001 — display only
            "stage": self.stage.value,
            "stageVi": self.stage_vi,
            "cuc": self.cuc,
            "direction": self.direction.value,
            "layer": self.layer,
            "ruleId": self.rule_id,
            "ruleVersion": RULE_VERSION,
            "sourceIds": [self.source_id],
            "sourceStatus": self.source_status,
        }


def trang_sinh_facts(chart: dict) -> list[TuViTrangSinhFact]:
    """The twelve stages placed on the twelve branches, for this chart's cục **and life direction**.

    The start branch comes from the cục; the ring then runs in the **life direction** — thuận for
    Dương Nam and Âm Nữ, nghịch for the other two — which is what the ruleset means by
    ``trangSinhMethod = 'cuc_fixed_life_direction'``: the *start* is fixed by cục, the *direction* is
    the life direction. So 2.3 rests on 2.1, which is the right dependency and worth stating.

    (The first draft of this function ran the ring forward unconditionally. It matched the fixture —
    Âm Nữ goes thuận — and diverged on five of the eight test charts. The equivalence test against
    the stage stars the engine had already placed is what caught it, which is exactly why that test
    is written against the *old* path rather than against this one.)
    """
    cuc = chart.get("cuc")
    if cuc not in TRANG_SINH_START:
        return []
    profile = yin_yang_profile(chart)
    if profile is None:
        return []
    step = 1 if profile.decade_direction is Direction.THUAN else -1
    start = TRANG_SINH_START[cuc]
    out: list[TuViTrangSinhFact] = []
    for offset, stage in enumerate(TUVI_STAGE_ORDER):
        branch = (start + step * offset) % 12
        out.append(
            TuViTrangSinhFact(
                branch=branch,
                stage=stage,
                cuc=int(cuc),
                direction=profile.decade_direction,
                layer=synthesis.LAYER_NATAL,
                fact_id=f"tuvi_trang_sinh:{canon._branch_code(branch)}={stage.value}",  # noqa: SLF001
            )
        )
    return out


# --- The aggregate --------------------------------------------------------------------------------


@dataclass(frozen=True)
class ContextFacet:
    """One facet of a context: what the engine found, or that it looked and found nothing.

    ``status`` is never omitted and ``fact_ids`` is never a stand-in for it. Phase 2's
    ``PalaceReadingContext`` reuses this shape unchanged.
    """

    name: str
    status: str
    fact_ids: tuple[str, ...] = ()
    note: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "status": self.status,
                "factIds": list(self.fact_ids), "note": self.note}


@dataclass(frozen=True)
class NatalFoundationContext:
    """A read model over the foundation facts. **References only — no canonical value is copied.**

    A second table holding the same values would be a second source of truth, which is the thing the
    whole architecture is arranged to avoid. Everything here is a fact id.
    """

    snapshot_id: str
    yin_yang: ContextFacet
    menh_cuc: ContextFacet
    trang_sinh: ContextFacet
    natal_transformations: ContextFacet
    completeness: str

    @property
    def facets(self) -> tuple[ContextFacet, ...]:
        return (self.yin_yang, self.menh_cuc, self.trang_sinh, self.natal_transformations)

    @property
    def fact_ids(self) -> tuple[str, ...]:
        return tuple(fid for facet in self.facets for fid in facet.fact_ids)

    @property
    def source_ids(self) -> tuple[str, ...]:
        return (SOURCE_PLACEMENT, SOURCE_PALACE_ROTATION, SOURCE_TRANSFORMATION)

    def to_dict(self) -> dict:
        return {
            "snapshotId": self.snapshot_id,
            "facets": [facet.to_dict() for facet in self.facets],
            "factIds": list(self.fact_ids),
            "sourceIds": list(self.source_ids),
            "completeness": self.completeness,
        }


def natal_foundation_context(chart: dict, snapshot_id: str = "") -> NatalFoundationContext:
    """Assemble the foundation context for one chart. Pure composition over the facts above."""
    if not snapshot_id:
        snapshot_id = canon.report_snapshot(chart)["snapshotId"]

    profile = yin_yang_profile(chart)
    yin_yang = ContextFacet(
        name="yin_yang_profile",
        status=STATUS_PRESENT if profile else STATUS_ABSENT,
        fact_ids=(profile.fact_id,) if profile else (),
        note="" if profile else "Không đọc được can năm hoặc giới tính từ dữ liệu chuẩn.",
    )

    relation = menh_cuc_relation(chart)
    menh_cuc = ContextFacet(
        name="menh_cuc_relation",
        status=STATUS_PRESENT if relation else STATUS_ABSENT,
        fact_ids=(relation.fact_id,) if relation else (),
        note="" if relation else "Thiếu hành bản mệnh hoặc hành cục trong dữ liệu chuẩn.",
    )

    stages = trang_sinh_facts(chart)
    trang_sinh = ContextFacet(
        name="tuvi_trang_sinh",
        # The placement is deterministic and present; the ring's doctrine is not edition-locked, and
        # the facet says so rather than implying the whole facet is settled.
        status=STATUS_SOURCE_PENDING if stages else STATUS_ABSENT,
        fact_ids=tuple(fact.fact_id for fact in stages),
        note=("Vị trí xác định được; nguồn của vòng Tràng Sinh chưa khóa theo ấn bản "
              f"({SOURCE_PLACEMENT})." if stages else "Không xác định được cục."),
    )

    transformation_facts = canon.transformation_facts(chart)
    natal = [fact for fact in transformation_facts if fact.layer == synthesis.LAYER_NATAL]
    natal_transformations = ContextFacet(
        name="natal_transformations",
        status=STATUS_PRESENT if natal else STATUS_ABSENT,
        fact_ids=tuple(fact.fact_id for fact in natal),
        note="" if natal else "Không có tứ hóa nguyên cục trong lớp dữ kiện chuẩn.",
    )

    statuses = {facet.status for facet in (yin_yang, menh_cuc, trang_sinh, natal_transformations)}
    if STATUS_SOURCE_PENDING in statuses:
        completeness = COMPLETENESS_SOURCE_PENDING
    elif statuses == {STATUS_PRESENT}:
        # Every facet is present, but no facet yet carries a sourced *interpretation*, so the honest
        # state is FACT_ONLY rather than COMPLETE.
        completeness = COMPLETENESS_FACT_ONLY
    else:
        completeness = COMPLETENESS_FACT_ONLY

    return NatalFoundationContext(
        snapshot_id=snapshot_id,
        yin_yang=yin_yang,
        menh_cuc=menh_cuc,
        trang_sinh=trang_sinh,
        natal_transformations=natal_transformations,
        completeness=completeness,
    )


def foundation_facts(chart: dict) -> dict:
    """Every foundation fact as dicts, keyed by ``fact_id`` — the shape the claim layer consumes."""
    index: dict[str, dict] = {}
    profile = yin_yang_profile(chart)
    if profile:
        index[profile.fact_id] = profile.to_dict()
    relation = menh_cuc_relation(chart)
    if relation:
        index[relation.fact_id] = relation.to_dict()
    for fact in trang_sinh_facts(chart):
        index[fact.fact_id] = fact.to_dict()
    return index
