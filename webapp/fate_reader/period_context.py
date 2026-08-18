"""Phase 4C — the period read models, and the three refusals that shape them.

What this module is
-------------------

A **read model**. :class:`DecadeReadingContext` and :class:`AnnualReadingContext` are the đại vận
and lưu niên equivalents of Phase 4B's :class:`fate_reader.topics.TopicReadingContext`: one object
per period, carrying references to things that already exist, so a section can be composed from
approved claims instead of from the chart.

Not one astrology value is computed here (§2, §7, §14). Every field is a reference — a
``PeriodRef`` the snapshot already published, a ``PalaceReadingContext`` Phase 2 already built,
canonical fact ids Phase 3D already selected. A period calculator would be a second source of
truth for boundaries that :mod:`fate_reader.periods` already owns, and the shipped contradiction
that module's docstring describes is what two of those look like.

The three refusals
------------------

**Layer identity is typed, never textual** (§9). A decade is ``DECADE#n`` plus a ``PeriodRef`` plus
the ``sourceCycleId`` the mapping facts were minted under — never a Vietnamese palace name and
never a branch. Phase 3D already found adjacent-decade leakage matched by branch text: two decades
ten years apart legitimately sit on the same chi, so "same branch" identifies nothing.
:meth:`LayerBinding.owns_fact` is therefore the only admission test, and it compares the fact's own
``layer`` field to this binding's signature.

**A natal board is not a decade board** (§10). Tử Vi reads a decade *over* the natal chart, so the
stars under a decade palace are natal residents that the decade activates. Calling them decade
residents is the error that turns "Kình Dương sits at Ngọ in the natal chart" into "the decade has
Kình Dương", and it is one rename away at all times. So the four things §10 asks to keep apart are
four different record types here — :data:`FACT_ROLES` — and a natal fact reached by a period is
recorded as :data:`ROLE_DECADE_ACTIVATES_NATAL`, never as a resident.

**Activation is a record, not a sentence** (§18). "Cung này được kích hoạt" is a technical
assertion; §18 says it may only be said where a :class:`LayerActivation` exists, minted by the
engine under a named rule, and never by a model. So activation is data with a rule id on it, and
the renderer can only quote what the data says.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import bazi as fr_bazi  # noqa: F401 — imported for the layer guard it installs
from . import canon
from . import claims as fr_claims
from . import composition as comp
from . import lunar
from . import palace_context as pc  # noqa: F401 — the context type these read models reference
from . import periods as pr
from . import relevance as rel
from . import snapshot as sn

# --- Vocabulary ---------------------------------------------------------------------------------

#: §25 — the rule under which a period fact becomes a claim. Named, versioned, and *technical*:
#: nothing here licenses an interpretation.
RULE_PERIOD_FACT = "FR_RULE_PERIOD_FACT_v1"
RULE_PERIOD_ACTIVATION = "FR_RULE_PERIOD_ACTIVATION_v1"
RULE_PERIOD_VERSION = "1.0"
SOURCE_PERIOD_ENGINE = "FR_PERIOD_ENGINE"

KIND_DECADE_MAPPING = "decade_palace_mapping"
KIND_DECADE_TRANSFORMATION = "decade_transformation"
KIND_ANNUAL_MAPPING = "annual_palace_mapping"
KIND_ANNUAL_TRANSFORMATION = "annual_transformation"
KIND_PERIOD_ACTIVATION = "period_activation"
KIND_BAZI_PERIOD = "bazi_period_span"

#: §10 — the four things a period fact can be, kept apart by type rather than by wording.
ROLE_NATAL_RESIDENT = "NATAL_RESIDENT_FACT"
ROLE_PERIOD_MAPPING = "PERIOD_MAPPING_FACT"
ROLE_PERIOD_TRANSFORMATION = "PERIOD_TRANSFORMATION_FACT"
ROLE_ACTIVATES_NATAL = "PERIOD_ACTIVATES_NATAL_PALACE"
FACT_ROLES = (ROLE_NATAL_RESIDENT, ROLE_PERIOD_MAPPING, ROLE_PERIOD_TRANSFORMATION,
              ROLE_ACTIVATES_NATAL)

#: §18 — activation types. ``STRUCTURAL_OVERLAY`` is the only one the engine can mint today: a
#: period palace standing on a natal palace is a structural fact. Anything stronger ("this year
#: triggers that palace") needs a rule, and there is none.
ACTIVATION_STRUCTURAL_OVERLAY = "STRUCTURAL_OVERLAY"
ACTIVATION_TAM_PHUONG = "STRUCTURAL_TAM_PHUONG_TU_CHINH"
ACTIVATION_TRANSFORMATION = "PERIOD_TRANSFORMATION_ON_NATAL_PALACE"
ACTIVATION_TYPES = (ACTIVATION_STRUCTURAL_OVERLAY, ACTIVATION_TAM_PHUONG,
                    ACTIVATION_TRANSFORMATION)

#: §13/§20 — the cross-system verdict a period may reach with no rule. Exactly one.
CROSS_CHECK_NONE = rel.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE

#: §8/§15 — the reading order, as ids, so "was step 6 checked?" is answerable from the record rather
#: than from the prose. §8 is explicit that a step may not be skipped because the narrative would be
#: shorter, and a completeness map is how that becomes checkable instead of aspirational.
DECADE_STEPS = (
    "1_DECADE_MENH",
    "2_NATAL_PALACE_UNDER_DECADE_MENH",
    "3_DECADE_MENH_PALACE_CONTEXT",
    "4_DECADE_TAM_PHUONG_TU_CHINH",
    "5_DECADE_TRANSFORMATIONS",
    "6_DECADE_MODIFIERS",
    "7_PATTERN_REFERENCES_SAME_LAYER",
    "8_ACTIVATED_NATAL_PALACES",
    "9_THEMES_FROM_LICENSED_CLAIMS",
    "10_BAZI_PERIOD_CROSS_CHECK",
    "11_PLAIN_SUMMARY",
)

ANNUAL_STEPS = (
    "1_YEAR_INSIDE_ACTIVE_DECADE",
    "2_LUU_MENH",
    "3_ANNUAL_PALACE_CONTEXT",
    "4_ANNUAL_TAM_PHUONG_TU_CHINH",
    "5_ANNUAL_TRANSFORMATIONS",
    "6_ANNUAL_STAR_FACTS",
    "7_ACTIVATED_NATAL_PALACES",
    "8_DECADE_OVERLAP",
    "9_PATTERN_REFERENCES_SAME_LAYER",
    "10_OPPORTUNITIES_ONLY_IF_LICENSED",
    "11_BAZI_YEAR_CROSS_CHECK",
    "12_PLAIN_SUMMARY",
)

#: A step's outcome. ``CHECKED_NONE_FOUND`` and ``NOT_CHECKED`` are different answers and only one
#: of them may appear in a finished section — the same distinction Phase 2 drew between ``ABSENT``
#: and ``NOT_EVALUATED``.
STEP_CHECKED = "CHECKED"
STEP_CHECKED_NONE_FOUND = "CHECKED_NONE_FOUND"
STEP_NOT_CHECKED = "NOT_CHECKED"
STEP_UNLICENSED = "CHECKED_WITHHELD_UNLICENSED"
STEP_STATES = (STEP_CHECKED, STEP_CHECKED_NONE_FOUND, STEP_NOT_CHECKED, STEP_UNLICENSED)


class PeriodContextError(comp.CompositionError):
    """A period read model that cannot be built, or one asked to cross a layer."""


# --- §9: typed layer identity --------------------------------------------------------------------


@dataclass(frozen=True)
class LayerBinding:
    """The identity of one time layer, as four things that must all agree.

    A fact belongs to this layer when its own ``layer`` field equals :attr:`signature`. Nothing else
    counts — not the branch, not the Vietnamese palace name, not the stem. That is §9, and it is
    the guard Phase 3D added after adjacent-decade leakage: ``DECADE#2`` and ``DECADE#4`` can sit on
    the same chi with the same can, so any test that reads the text of a period rather than its
    identity will admit one into the other and produce a reading that is confidently about the
    wrong ten years.
    """

    layer_type: str
    signature: str
    period_ref: pr.PeriodRef | None = None
    source_cycle_id: str = ""
    year: int | None = None

    def __post_init__(self) -> None:
        if self.layer_type not in (rel.LAYER_DECADE, rel.LAYER_ANNUAL):
            raise PeriodContextError(f"lớp thời gian không hợp lệ: {self.layer_type!r}")
        if not self.signature:
            raise PeriodContextError("lớp thời gian phải có chữ ký định danh (DECADE#n / ANNUAL:yyyy)")
        if self.layer_type == rel.LAYER_DECADE and not self.signature.startswith(
                f"{rel.LAYER_DECADE}#"):
            raise PeriodContextError(f"chữ ký đại vận sai dạng: {self.signature!r}")
        if self.layer_type == rel.LAYER_ANNUAL and not self.signature.startswith(
                f"{rel.LAYER_ANNUAL}:"):
            raise PeriodContextError(f"chữ ký lưu niên sai dạng: {self.signature!r}")

    @property
    def layer_instance_id(self) -> str:
        """The identity a claim carries — signature plus the cycle it was minted on."""
        return f"{self.signature}@{self.source_cycle_id}" if self.source_cycle_id else self.signature

    def owns_fact(self, fact: dict) -> bool:
        """§9 — the one admission test. Typed identity, never text."""
        return str((fact or {}).get("layer") or "") == self.signature

    def layer_signature(self) -> dict:
        """The claim-level layer signature. ``mixed`` is False: a period claim is single-layer.

        A claim that genuinely spanned two layers would be a cross-layer synthesis, which §17 denies
        by default — so there is no path here that produces ``mixed: True``, and the absence is the
        point rather than an oversight.
        """
        return {
            "layers": [self.layer_type],
            "mixed": False,
            "signature": self.signature,
            "layerInstanceId": self.layer_instance_id,
        }

    def to_dict(self) -> dict:
        return {
            "layerType": self.layer_type,
            "signature": self.signature,
            "layerInstanceId": self.layer_instance_id,
            "sourceCycleId": self.source_cycle_id,
            "year": self.year,
            "periodRef": self.period_ref.to_dict() if self.period_ref else None,
        }


# --- §18: activation is a record ------------------------------------------------------------------


@dataclass(frozen=True)
class LayerActivation:
    """§18 — "cung này được kích hoạt", as data, with the rule that licensed saying it.

    No model decides an activation, and no prose may claim one that has no record here. The type
    carries ``fact_ids`` because an activation with no facts behind it is an assertion about the
    chart that nothing supports — the exact shape of the orphan assertions §37 counts.
    """

    source_layer: str
    source_ref: str
    target_natal_palace_ref: str
    activation_type: str
    fact_ids: tuple[str, ...] = ()
    rule_id: str = RULE_PERIOD_ACTIVATION

    def __post_init__(self) -> None:
        if self.activation_type not in ACTIVATION_TYPES:
            raise PeriodContextError(f"loại kích hoạt chưa khai: {self.activation_type!r}")
        if not self.rule_id:
            raise PeriodContextError(
                f"kích hoạt {self.target_natal_palace_ref} không có quy tắc — §18 cấm"
            )
        if not self.target_natal_palace_ref:
            raise PeriodContextError("kích hoạt không nói rõ cung nguyên cục nào")

    @property
    def activation_id(self) -> str:
        return f"{self.source_ref}->{self.target_natal_palace_ref}:{self.activation_type}"

    def to_dict(self) -> dict:
        return {
            "activationId": self.activation_id,
            "sourceLayer": self.source_layer,
            "sourceRef": self.source_ref,
            "targetNatalPalaceRef": self.target_natal_palace_ref,
            "activationType": self.activation_type,
            "factIds": list(self.fact_ids),
            "ruleId": self.rule_id,
        }


# --- §13/§20: the Bát Tự cross-check, on two clocks that stay two ---------------------------------


@dataclass(frozen=True)
class BaziPeriodCrossCheck:
    """§13 — the Tử Vi span and the Bát Tự span, side by side, overlap recorded, nothing merged.

    Three properties are load-bearing and each was a real defect before :mod:`fate_reader.periods`
    existed.

    The two spans keep their own boundaries. A Tử Vi đại vận is ten whole ages on the âm-age clock;
    a Bát Tự luck pillar starts on a fraction of a year off the solar terms. §13 says do not force
    one onto the other, and the reason is not tidiness: rounding the Bát Tự start to the Tử Vi one
    silently moves a pillar by up to a year for every reader.

    Overlap is computed and is **not** agreement. ``overlap_years`` says the two objects share civil
    years, which is arithmetic; :attr:`verdict` stays ``NO_DIRECT_CORRESPONDENCE`` because saying
    they support each other needs a cross-system rule and :data:`fate_reader.composition.CROSS_SYSTEM_RULES`
    is empty. §13 spells this out — "Overlap ≠ SUPPORTS" — because the inference is so natural that
    it will be made by anybody reading two adjacent numbers.

    A period with no Bát Tự counterpart gets an honest empty block rather than the nearest pillar.
    """

    tuvi_period: pr.PeriodRef
    bazi_periods: tuple[pr.PeriodRef, ...] = ()
    verdict: str = CROSS_CHECK_NONE
    rule_id: str = ""
    overlap_years: tuple[int, ...] = ()
    lines_vi: tuple[str, ...] = ()
    note_vi: str = ""

    def __post_init__(self) -> None:
        if self.verdict != CROSS_CHECK_NONE and not self.rule_id:
            raise PeriodContextError(
                f"đối chiếu Bát Tự kết luận {self.verdict} mà không có quy tắc liên hệ hai hệ — §13"
            )
        for period in self.bazi_periods:
            if period.system != pr.SYSTEM_BAZI_LUCK_PILLAR:
                raise PeriodContextError(
                    f"ô đối chiếu Bát Tự nhận {period.system} — §13 buộc hai hệ tách riêng"
                )
        if self.tuvi_period.system != pr.SYSTEM_TUVI_DECADE:
            raise PeriodContextError("ô đối chiếu Bát Tự phải đối chiếu với một đại vận Tử Vi")

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "ruleId": self.rule_id,
            "tuviPeriod": self.tuvi_period.to_dict(),
            "baziPeriods": [p.to_dict() for p in self.bazi_periods],
            "overlapYears": list(self.overlap_years),
            "linesVi": list(self.lines_vi),
            "noteVi": self.note_vi,
        }


def bazi_periods_of(snapshot: sn.UnifiedSemanticSnapshot) -> tuple[pr.PeriodRef, ...]:
    """Every Bát Tự luck pillar the snapshot published, rebuilt as canonical periods.

    Read from ``snapshot.period_refs`` rather than from the chart: the snapshot is what the report's
    identity was computed over, so a pillar taken from anywhere else could differ from the one the
    build id covers without anything noticing.
    """
    rows = (snapshot.period_refs or {}).get(pr.SYSTEM_BAZI_LUCK_PILLAR) or []
    out: list[pr.PeriodRef] = []
    for row in rows:
        out.append(pr.PeriodRef(
            system=pr.SYSTEM_BAZI_LUCK_PILLAR,
            age_system=pr.AGE_DECIMAL,
            birth_year=int(row.get("startYearInclusive", 0)) - int(row.get("startAge", 0) or 0),
            start_age=float(row.get("startAge", 0) or 0),
            end_age=float(row.get("endAge", 0) or 0),
            index=int(row.get("index", 0) or 0),
        ))
    return tuple(out)


def _bazi_pillar_name(snapshot: sn.UnifiedSemanticSnapshot, index: int) -> str:
    """The can-chi of one luck pillar, from the snapshot's Bát Tự state. Never recalculated.

    The indices are read straight out of ``snapshot.bazi`` and turned into names through the same
    :data:`fate_reader.lunar.CAN` / :data:`fate_reader.lunar.CHI` tables the rest of the app uses —
    both halves, always. :mod:`fate_reader.layers` exists because storing the can alone once let a
    Tử Vi palace stem pass for a Bát Tự pillar, and a pillar printed without its chi is the same
    loss of half the object.
    """
    for pillar in ((snapshot.bazi or {}).get("luckRun") or {}).get("pillars") or []:
        if int(pillar.get("index", -1)) == int(index):
            can = pillar.get("canIndex")
            chi = pillar.get("chiIndex")
            if can is None or chi is None:
                return ""
            return f"{lunar.CAN[int(can)]} {lunar.CHI[int(chi)]}"
    return ""


def bazi_cross_check(tuvi_period: pr.PeriodRef,
                     snapshot: sn.UnifiedSemanticSnapshot) -> BaziPeriodCrossCheck:
    """§13 — mandatory for every decade, and honest about what it found."""
    overlapping: list[pr.PeriodRef] = []
    overlap_years: list[int] = []
    tuvi_years = set(tuvi_period.years)
    for pillar in bazi_periods_of(snapshot):
        shared = sorted(tuvi_years & set(pillar.years))
        if shared:
            overlapping.append(pillar)
            overlap_years.extend(shared)

    lines: list[str] = [f"Tử Vi: {tuvi_period.span_vi()}."]
    for pillar in overlapping:
        name = _bazi_pillar_name(snapshot, pillar.index)
        label = f" ({name})" if name else ""
        lines.append(f"Bát Tự: {pillar.span_vi()}{label}.")
    if not overlapping:
        lines.append("Bát Tự: không có trụ đại vận nào phủ lên khoảng năm này.")
        note = ("Vận trình Bát Tự chạy trên mốc tiết khí riêng nên không có trụ nào trùng khoảng "
                "năm của đại vận này; hai hệ được để nguyên, không hệ nào bị kéo theo hệ kia.")
    else:
        note = ("Hai hệ dùng hai cách tính tuổi khác nhau nên mốc bắt đầu không trùng nhau; phần "
                "năm chồng nhau chỉ là chồng lấn thời gian, chưa phải là hai hệ xác nhận lẫn nhau "
                "— bộ quy tắc hiện chưa có quy tắc liên hệ hai hệ.")
    return BaziPeriodCrossCheck(
        tuvi_period=tuvi_period,
        bazi_periods=tuple(overlapping),
        verdict=CROSS_CHECK_NONE,
        rule_id="",
        overlap_years=tuple(sorted(set(overlap_years))),
        lines_vi=tuple(lines),
        note_vi=note,
    )


# --- The read models -------------------------------------------------------------------------------


@dataclass(frozen=True)
class DecadeReadingContext:
    """§7 — one đại vận, as references. Read model only; no period calculator lives here."""

    semantic_snapshot_id: str
    provenance_hash: str
    period_ref: pr.PeriodRef
    binding: LayerBinding
    decade_menh_palace_ref: str = ""
    natal_palace_under_decade_menh: str = ""
    palace_context_refs: tuple[str, ...] = ()
    transformation_fact_refs: tuple[str, ...] = ()
    modifier_fact_refs: tuple[str, ...] = ()
    activated_natal_palace_refs: tuple[str, ...] = ()
    activations: tuple[LayerActivation, ...] = ()
    ontology_concept_refs: tuple[str, ...] = ()
    technical_claim_ids: tuple[str, ...] = ()
    interpretation_claim_ids: tuple[str, ...] = ()
    bazi_period_refs: tuple[str, ...] = ()
    completeness: str = rel.ERROR
    steps: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "semanticSnapshotId": self.semantic_snapshot_id,
            "provenanceHash": self.provenance_hash,
            "periodRef": self.period_ref.to_dict(),
            "layer": self.binding.to_dict(),
            "decadeMenhPalaceRef": self.decade_menh_palace_ref,
            "natalPalaceUnderDecadeMenh": self.natal_palace_under_decade_menh,
            "palaceContextRefs": list(self.palace_context_refs),
            "transformationFactRefs": list(self.transformation_fact_refs),
            "modifierFactRefs": list(self.modifier_fact_refs),
            "activatedNatalPalaceRefs": list(self.activated_natal_palace_refs),
            "activations": [a.to_dict() for a in self.activations],
            "ontologyConceptRefs": list(self.ontology_concept_refs),
            "technicalClaimIds": list(self.technical_claim_ids),
            "interpretationClaimIds": list(self.interpretation_claim_ids),
            "baziPeriodRefs": list(self.bazi_period_refs),
            "completeness": self.completeness,
            "steps": dict(sorted(self.steps.items())),
        }


@dataclass(frozen=True)
class AnnualReadingContext:
    """§14 — one lưu niên, as references, bound to the decade that contains it.

    ``active_decade_period_ref`` is not decoration. §16 requires an annual fact's identity to bind
    year *and* active decade *and* annual layer, so an annual reading that could not name its decade
    would be a reading nobody can place — and 2026 and 2027 would become interchangeable, which is
    precisely the leak the section exists to prevent.
    """

    semantic_snapshot_id: str
    provenance_hash: str
    year: int
    active_decade_period_ref: pr.PeriodRef | None
    binding: LayerBinding
    annual_menh_palace_ref: str = ""
    palace_context_refs: tuple[str, ...] = ()
    annual_transformation_fact_refs: tuple[str, ...] = ()
    annual_star_fact_refs: tuple[str, ...] = ()
    activated_natal_palace_refs: tuple[str, ...] = ()
    decade_overlap_refs: tuple[str, ...] = ()
    activations: tuple[LayerActivation, ...] = ()
    ontology_concept_refs: tuple[str, ...] = ()
    technical_claim_ids: tuple[str, ...] = ()
    interpretation_claim_ids: tuple[str, ...] = ()
    bazi_year_fact_refs: tuple[str, ...] = ()
    completeness: str = rel.ERROR
    steps: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "semanticSnapshotId": self.semantic_snapshot_id,
            "provenanceHash": self.provenance_hash,
            "year": self.year,
            "activeDecadePeriodRef": (self.active_decade_period_ref.to_dict()
                                      if self.active_decade_period_ref else None),
            "layer": self.binding.to_dict(),
            "annualMenhPalaceRef": self.annual_menh_palace_ref,
            "palaceContextRefs": list(self.palace_context_refs),
            "annualTransformationFactRefs": list(self.annual_transformation_fact_refs),
            "annualStarFactRefs": list(self.annual_star_fact_refs),
            "activatedNatalPalaceRefs": list(self.activated_natal_palace_refs),
            "decadeOverlapRefs": list(self.decade_overlap_refs),
            "activations": [a.to_dict() for a in self.activations],
            "ontologyConceptRefs": list(self.ontology_concept_refs),
            "technicalClaimIds": list(self.technical_claim_ids),
            "interpretationClaimIds": list(self.interpretation_claim_ids),
            "baziYearFactRefs": list(self.bazi_year_fact_refs),
            "completeness": self.completeness,
            "steps": dict(sorted(self.steps.items())),
        }


# --- Building the bindings and the facts they own --------------------------------------------------


def relevance_context(ctx: comp.CompositionContext) -> rel.RelevanceContext:
    """The Phase 3D context, so period modules read facts through the engine that selected them."""
    return rel.RelevanceContext(snapshot=ctx.snapshot, chart=ctx.chart, claim_set=ctx.claim_set)


def decade_binding(ctx: comp.CompositionContext, rctx: rel.RelevanceContext,
                   period: pr.PeriodRef) -> LayerBinding:
    signature = f"{rel.LAYER_DECADE}#{int(period.index)}"
    return LayerBinding(
        layer_type=rel.LAYER_DECADE,
        signature=signature,
        period_ref=period,
        source_cycle_id=rel.cycle_id_for(rctx, signature),
    )


def annual_binding(ctx: comp.CompositionContext, rctx: rel.RelevanceContext,
                   year: int, decade: pr.PeriodRef | None) -> LayerBinding:
    signature = f"{rel.LAYER_ANNUAL}:{int(year)}"
    return LayerBinding(
        layer_type=rel.LAYER_ANNUAL,
        signature=signature,
        period_ref=decade,
        source_cycle_id=rel.cycle_id_for(rctx, signature),
        year=int(year),
    )


def facts_of_layer(rctx: rel.RelevanceContext, binding: LayerBinding,
                   family: str = "") -> tuple[str, ...]:
    """Every canonical fact this layer owns, by typed identity (§9).

    Note what is *not* offered: a "facts near this branch" or "facts of this stem" selector. Those
    are the queries that leak, so they do not exist to be called.
    """
    out: list[str] = []
    for fact_id, fact in rctx.fact_index.items():
        if not binding.owns_fact(fact):
            continue
        if family and str(fact.get("family")) != family:
            continue
        out.append(fact_id)
    return tuple(sorted(out))


def mapping_facts_for_palace(rctx: rel.RelevanceContext, binding: LayerBinding,
                             palace_id: str) -> tuple[str, ...]:
    """The layer's own ``palace_mapping`` facts that land on this natal cung's branch.

    An activation must cite the facts that *justify it*, and only those. The first draft of this
    module handed every activation the same first two mapping facts of the layer, which was wrong
    twice over: an auditor following a claim about Quan Lộc arrived at a fact about a different
    cung, and — because a semantic claim id is derived from its facts — three activations citing
    one fact set collapsed into one claim id with three different sentences, which the catalogue
    correctly refused as a collision. The collision was the cheap symptom; the miscitation was the
    defect, and §37's "every assertion resolves to fact → rule → layer" is what it would have
    broken.
    """
    context = rctx.context_for(palace_id)
    if context is None:
        return ()
    branch = int(context.palace_ref.branch_id)
    out: list[str] = []
    for fact_id, fact in rctx.fact_index.items():
        if not binding.owns_fact(fact):
            continue
        if str(fact.get("family")) != canon.FAMILY_PALACE_MAPPING:
            continue
        if int((fact.get("detail") or {}).get("branch", -1)) != branch:
            continue
        out.append(fact_id)
    return tuple(sorted(out))


def decade_periods(ctx: comp.CompositionContext) -> tuple[pr.PeriodRef, ...]:
    """Every đại vận the product may render, from the snapshot's own registry (§22).

    §22 forbids generating only the active decade when the product shows several, and forbids
    hand-coded current-decade logic. So the list is the registry's, in order, and the current one is
    identified rather than treated differently.
    """
    rows = (ctx.snapshot.period_refs or {}).get(pr.SYSTEM_TUVI_DECADE) or []
    out: list[pr.PeriodRef] = []
    for row in rows:
        out.append(pr.PeriodRef(
            system=pr.SYSTEM_TUVI_DECADE,
            age_system=pr.AGE_TUOI_MU,
            birth_year=pr.birth_year_of(ctx.chart),
            start_age=int(row.get("startAge", 0) or 0),
            end_age=int(row.get("endAge", 0) or 0),
            index=int(row.get("index", 0) or 0),
            label=str(row.get("label", "") or ""),
        ))
    return tuple(sorted(out, key=lambda p: (p.index, p.start_age)))


def view_year(ctx: comp.CompositionContext) -> int | None:
    year = ((ctx.chart or {}).get("viewYear") or {}).get("year")
    return int(year) if year is not None else None


def active_decade(ctx: comp.CompositionContext) -> pr.PeriodRef | None:
    """The đại vận containing the viewing year — identified, never given special engine treatment."""
    year = view_year(ctx)
    if year is None:
        return None
    for period in decade_periods(ctx):
        if period.covers_year(year):
            return period
    return None


# --- §24/§25: a period fact becomes a claim before it becomes a sentence ---------------------------


def period_claim(catalogue: comp.SemanticClaimCatalogue, *, kind: str, text_vi: str,
                 fact_ids, binding: LayerBinding, adopter: str,
                 rule_id: str = RULE_PERIOD_FACT) -> fr_claims.ApprovedClaim:
    """§24/§25 — mint one period claim with a semantic id, and adopt it.

    §25 lists what the id must include: the semantic snapshot, the period/year, the layer signature,
    the facts, the rule and the kind. All six are here — the period and the layer arrive inside
    ``layer_signature``, which is what makes ``DECADE#2`` and ``DECADE#4`` different claims even
    when they carry the same stems.

    ``fact_ids`` is required and empty is refused. A period assertion with no canonical fact behind
    it is exactly the orphan §37 counts, and the cheapest place to make it impossible is here, where
    the claim is created, rather than in a scan of the finished PDF.
    """
    facts = tuple(dict.fromkeys(fact_ids))
    if not facts:
        raise PeriodContextError(
            f"claim giai đoạn {kind} không dẫn dữ kiện nào — §24 buộc mọi khẳng định kỹ thuật "
            f"phải có dữ kiện chuẩn tắc đỡ"
        )
    return comp.adopt(
        catalogue,
        fr_claims.ApprovedClaim(
            claim_id="",
            kind=kind,
            text_vi=text_vi,
            fact_ids=facts,
            rule_id=rule_id,
            rule_version=RULE_PERIOD_VERSION,
            source_ids=(SOURCE_PERIOD_ENGINE,),
            layer_signature=binding.layer_signature(),
            section=binding.signature,
        ),
        adopter=adopter,
    )


def fact_text(rctx: rel.RelevanceContext, fact_id: str) -> str:
    """One canonical fact as the engine's own sentence — subject, value, and its layer named.

    The layer is printed because §10 says a decade mapping is not a natal resident and §16 says an
    annual fact belongs to one year; a line that omitted its layer would be true of the chart and
    unattributable to a period, which is how a decade sentence ends up quoted under another decade.
    """
    fact = rctx.fact_index.get(fact_id) or {}
    subject = str(fact.get("subject") or "")
    value = str(fact.get("value") or "")
    layer = str(fact.get("layer") or "")
    family = str(fact.get("family") or "")
    if family == canon.FAMILY_PALACE_MAPPING:
        return f"[{layer}] cung {value} an tại {subject.rsplit(':', 1)[-1]}"
    if family == canon.FAMILY_TRANSFORMATION:
        return f"[{layer}] {subject.rsplit(':', 1)[-1]} hóa {value}"
    return f"[{layer}] {subject.rsplit(':', 1)[-1]}: {value}"
