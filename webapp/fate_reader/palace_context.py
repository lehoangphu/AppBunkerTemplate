"""Phase 2 — one deterministic read model for reading a palace: :class:`PalaceReadingContext`.

Every part of the reading that talks about a cung follows the same order:

    BẢN CUNG → TAM HỢP → XUNG CHIẾU → GIÁP CUNG → TỨ HÓA → TUẦN/TRIỆT
    → VÔ CHÍNH DIỆU / MƯỢN SAO → CÁCH CỤC → TỔNG HỢP

Before this module that order lived in prose — in a prompt, in a template, in the head of whoever
wrote the section — so two sections could read the same cung from different ingredients and neither
could be shown to be wrong. This module makes the ingredient list a **data structure**, assembled
once per palace, so Phase 3A's pattern engine and every later reader start from the same board.

What it is, and what it deliberately is not
-------------------------------------------

::

    CANONICAL FACTS  →  PalaceContextBuilder  →  PalaceReadingContext

It is a **read model**. It holds fact *ids* and geometry, never a copy of a canonical value:

* no star table, no brightness table, no relation table;
* no tứ hóa is recalculated — :func:`fate_reader.canon.transformation_facts` is the only source;
* no palace name is invented — every one comes from ``synthesis.palace_map`` through
  :func:`fate_reader.canon.palace_mapping_facts`;
* no prose is read as input and none is produced.

A second table holding the same numbers is a second source of truth, which is the failure the whole
canonical-fact architecture exists to prevent. So a facet answers "which facts are you resting on",
and the caller resolves them against the snapshot's canonical index (:func:`resolve`).

Checked-and-absent is not never-checked
---------------------------------------

Every facet is a :class:`PalaceFacet` — a Phase 1 :class:`fate_reader.foundation.ContextFacet` with
a provenance and a set of palace references — and it always carries one of five statuses:

===================  ==============================================================================
``PRESENT``          Looked, and found. ``fact_ids`` says what.
``ABSENT``           **Looked, and there is none.** A real answer, and the reason this vocabulary
                     exists: "no thế giáp here" is a statement a reader may rely on.
``NOT_APPLICABLE``   The question does not arise — borrowed stars on a palace that has its own
                     chính tinh.
``NOT_EVALUATED``    **Nobody looked yet.** Phase 2 leaves exactly one facet here: ``pattern_matches``,
                     because the Pattern Engine is Phase 3A. It must never be read as ``ABSENT``.
``SOURCE_PENDING``   Deterministic placement whose *doctrine* is not edition-locked.
===================  ==============================================================================

A missing key never means "no". Constructing a facet without a status raises, so the difference
cannot be lost by accident.

Layers are scoped, not assumed
------------------------------

:func:`build_palace_context` takes an explicit :class:`LayerScope`. A transformation belonging to a
đại vận or a lưu niên cannot enter a natal context, because the builder filters on the fact's own
``layer`` **and** its ``sourceCycleId`` — not on the branch it happens to land on. Phase 2 builds
natal contexts only, but nothing here is hard-coded to natal: the same builder takes
``DECADE#n`` / ``ANNUAL:yyyy`` scopes, which is what Phase 5/6 will need.

Two geometries share a name, so they are two types
--------------------------------------------------

"Tam hợp" means the Tử Vi palace trine (four either side of a cell) **and** the Bát Tự branch
grouping with its MEMBERSHIP / PARTIAL / COMPLETE states. They are not the same question, and the
completion logic of the second must never decide the first: a palace's trine partners exist whether
or not anything stands in them. :class:`PalaceTamHopGeometry` and :class:`BaziBranchTamHop` are
therefore separate types with no coercion, exactly as :mod:`fate_reader.foundation` keeps the two
twelve-stage rings apart, and :func:`reject_bazi_tam_hop` refuses one where the other belongs.

The snapshot is referenced, not extended
----------------------------------------

Contexts carry the report's current ``snapshot_id`` and are **not** folded into its hash. Phase 1's
foundation facts are not folded in either, so the migration is one job, recorded here as
:data:`MIGRATION_REQUIREMENT` and deliberately left for a phase that can do it in one move.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import canon, foundation, relations, synthesis

# --- Vocabularies ---------------------------------------------------------------------------------

#: Reused from Phase 1 unchanged — the same five words mean the same five things everywhere.
STATUS_PRESENT = foundation.STATUS_PRESENT
STATUS_ABSENT = foundation.STATUS_ABSENT
STATUS_NOT_APPLICABLE = foundation.STATUS_NOT_APPLICABLE
STATUS_NOT_EVALUATED = foundation.STATUS_NOT_EVALUATED
STATUS_SOURCE_PENDING = foundation.STATUS_SOURCE_PENDING

FACET_STATUSES = foundation.FACET_STATUSES

#: Whether the *doctrine* behind a facet's facts is locked to an edition. Orthogonal to the facet's
#: status: a Tuần position is ``PRESENT`` and its meaning is still ``SOURCE_PENDING``.
PROVENANCE_LOCKED = "LOCKED"
PROVENANCE_SOURCE_PENDING = "SOURCE_PENDING"
PROVENANCES = (PROVENANCE_LOCKED, PROVENANCE_SOURCE_PENDING)

#: Overall completeness of one context.
COMPLETE_FOR_PHASE2 = "COMPLETE_FOR_PHASE2"
COMPLETENESS_SOURCE_PENDING = "SOURCE_PENDING"
COMPLETENESS_INCOMPLETE = "INCOMPLETE"
COMPLETENESS_ERROR = "ERROR"

COMPLETENESS_STATES = (COMPLETE_FOR_PHASE2, COMPLETENESS_SOURCE_PENDING,
                       COMPLETENESS_INCOMPLETE, COMPLETENESS_ERROR)

LAYER_NATAL = synthesis.LAYER_NATAL
LAYER_DECADE = synthesis.LAYER_DECADE
LAYER_ANNUAL = synthesis.LAYER_ANNUAL
LAYER_TYPES = (LAYER_NATAL, LAYER_DECADE, LAYER_ANNUAL)

#: Which board a layer reads its stars off. A đại vận **relabels** the natal board — it does not
#: re-place stars — while a lưu niên carries its own ``L.`` board. Getting this wrong is how a natal
#: pair ends up flanking an annual cell, which is the cross-layer join §18 of the ruleset denies.
BOARD_BY_LAYER = {
    LAYER_NATAL: canon.KIND_NATAL,
    LAYER_DECADE: canon.KIND_NATAL,
    LAYER_ANNUAL: canon.KIND_LUU,
}

#: The names of the nine facets, in reading order. Declared as data so a consumer can iterate them
#: without knowing the class, and so a facet cannot be quietly dropped.
FACET_NAMES = (
    "self_palace", "tam_hop", "opposition", "adjacency", "flank_patterns",
    "transformations", "void_modifiers", "borrowed_stars", "pattern_matches",
)

#: The eight facets Phase 2 is required to evaluate. ``pattern_matches`` is deliberately not one.
REQUIRED_FACETS = FACET_NAMES[:-1]

#: Derivation rules. Each licenses a **fact** — "these two cells are this cell's trine", "this
#: palace has no chính tinh so it reads the facing cell's" — never a reading of one.
RULE_TAM_HOP = "RULE_PALACE_TAM_HOP_GEOMETRY_v1"
RULE_OPPOSITION = "RULE_PALACE_OPPOSITION_GEOMETRY_v1"
RULE_ADJACENCY = "RULE_PALACE_ADJACENCY_GEOMETRY_v1"
RULE_FLANK = "RULE_PALACE_FLANK_PATTERN_v1"
RULE_BORROW = "RULE_VCD_BORROW_FROM_OPPOSITION_v1"
RULE_VERSION = "1.0"

#: Recorded, not performed. Phase 1's foundation facts and Phase 2's contexts both sit outside the
#: canonical snapshot hash; folding them in is one migration and must happen before any report
#: composition treats these contexts as authoritative.
MIGRATION_REQUIREMENT = "UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_COMPOSITION"

#: Which ruleset module each facet's facts come from — used to decide provenance, so a facet cannot
#: claim more certainty than the module it rests on.
_FACET_MODULES = {
    "self_palace": ("palace_rotation_source", "star_placement_source", "brightness_source"),
    "tam_hop": ("palace_rotation_source", "star_placement_source"),
    "opposition": ("palace_rotation_source", "star_placement_source"),
    "adjacency": ("palace_rotation_source",),
    "flank_patterns": ("star_placement_source",),
    "transformations": ("transformation_mapping_source",),
    "void_modifiers": ("void_rule_source",),
    "borrowed_stars": ("star_placement_source", "palace_rotation_source"),
    "pattern_matches": (),
}


class PalaceContextError(ValueError):
    """A context that could not be assembled from canonical facts."""


class LayerLeak(PalaceContextError):
    """A fact from one layer tried to enter another layer's context.

    Raised rather than filtered when the *caller* is the one mixing layers — asking for a natal
    context with a decade scope. A silently corrected mismatch is how the whole class of cross-layer
    bug survives review.
    """


class FacetStatusError(PalaceContextError):
    """A facet was built without a status, or with one outside the vocabulary.

    ``None``/``""`` is refused explicitly: the single most valuable distinction this layer carries is
    "checked and absent" versus "never checked", and a missing status silently reads as the first.
    """


# --- The two tam hợp, as two types ------------------------------------------------------------------


class PalaceTamHopGeometry(str):
    """The Tử Vi palace trine: the two cells four either side. Pure geometry of the board.

    It exists for every cell of every chart, occupied or not, and has no PARTIAL/COMPLETE state —
    that idea belongs to :class:`BaziBranchTamHop` and means something else entirely.
    """

    __slots__ = ()

    def __new__(cls) -> "PalaceTamHopGeometry":
        return super().__new__(cls, "PALACE_TAM_HOP_GEOMETRY")


class BaziBranchTamHop(str):
    """The Bát Tự branch grouping, with its membership states. **Never** a palace geometry.

    Declared here only so the distinction is expressible and a mix-up is a ``TypeError``. Nothing in
    this module produces one; :mod:`fate_reader.relations` owns the real thing.
    """

    __slots__ = ()

    def __new__(cls) -> "BaziBranchTamHop":
        return super().__new__(cls, "BAZI_BRANCH_TAM_HOP")


PALACE_TAM_HOP = PalaceTamHopGeometry()
BAZI_TAM_HOP = BaziBranchTamHop()


def reject_bazi_tam_hop(value: object, where: str = "") -> None:
    """Raise if a Bát Tự branch tam hợp is being used as palace geometry.

    Called wherever a geometry type is accepted. The message names both, because the whole class of
    bug is someone reasonably assuming one Vietnamese phrase means one thing.
    """
    if isinstance(value, BaziBranchTamHop):
        raise TypeError(
            f"{BAZI_TAM_HOP} không phải hình học tam hợp cung Tử Vi"
            + (f" ({where})" if where else "")
            + f": tam hợp cung là {PALACE_TAM_HOP} — hai cung cách bốn, luôn tồn tại, không có "
            "trạng thái PARTIAL/COMPLETE của quan hệ địa chi Bát Tự."
        )


# --- Layer scope ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LayerScope:
    """Which board a context is being read on — declared by the caller, never inferred.

    ``layer_instance_id`` is the cycle id the engine already publishes (``NATAL:Đinh Mão``,
    ``DECADE:…#4``, ``ANNUAL:2026``), so a scope and a transformation fact are comparable without a
    translation table. ``signature`` is the same string :func:`fate_reader.canon.palace_mapping_facts`
    scopes its facts by, which is what lets a palace name be looked up rather than derived twice.
    """

    layer_type: str
    layer_instance_id: str
    signature: str
    period_index: int | None = None
    year: int | None = None

    def __post_init__(self) -> None:
        if self.layer_type not in LAYER_TYPES:
            raise PalaceContextError(f"lớp không hợp lệ: {self.layer_type!r}")

    @property
    def board(self) -> str:
        return BOARD_BY_LAYER[self.layer_type]

    def to_dict(self) -> dict:
        return {
            "layerType": self.layer_type,
            "layerInstanceId": self.layer_instance_id,
            "signature": self.signature,
            "periodIndex": self.period_index,
            "year": self.year,
        }


def natal_scope(chart: dict) -> LayerScope:
    """The natal board's scope. ``signature`` is ``NATAL``, matching the canonical fact layer."""
    cycle = synthesis.natal_cycle(chart)
    if cycle is None:
        raise PalaceContextError("lá số không có nguyên cục (thiếu cung Mệnh)")
    return LayerScope(
        layer_type=LAYER_NATAL,
        layer_instance_id=cycle.cycle_id,
        signature=synthesis.LAYER_NATAL,
    )


def decade_scope(chart: dict, period_index: int | None = None) -> LayerScope:
    """One đại vận's scope — future-compatible, unused by Phase 2 and deliberately not hard-coded out."""
    cycle = synthesis.current_decade_cycle(chart, period_index)
    if cycle is None:
        raise PalaceContextError("lá số không có đại vận nào đang được báo cáo")
    return LayerScope(
        layer_type=LAYER_DECADE,
        layer_instance_id=cycle.cycle_id,
        signature=f"{LAYER_DECADE}#{cycle.index}",
        period_index=cycle.index,
    )


def annual_scope(chart: dict) -> LayerScope:
    """One lưu niên's scope."""
    cycle = synthesis.annual_cycle(chart)
    if cycle is None:
        raise PalaceContextError("lá số không có lưu niên")
    return LayerScope(
        layer_type=LAYER_ANNUAL,
        layer_instance_id=cycle.cycle_id,
        signature=f"{LAYER_ANNUAL}:{cycle.year}",
        year=cycle.year,
    )


# --- References -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PalaceRef:
    """One cung on one board: ``(layer, layer instance, palace, branch)``.

    A palace name alone is not a reference — Sửu is Phụ Mẫu on the natal board and Phu Thê on the
    đại vận 4 board of the same chart, and a shipped reading once took the role from one frame and
    the suffix from the other. Carrying all four parts is what makes that unwritable.
    """

    layer_type: str
    layer_instance_id: str
    palace_id: str
    branch_id: int
    palace_name: str = ""

    def __post_init__(self) -> None:
        if self.layer_type not in LAYER_TYPES:
            raise PalaceContextError(f"lớp không hợp lệ: {self.layer_type!r}")
        if not 0 <= int(self.branch_id) <= 11:
            raise PalaceContextError(f"địa chi không hợp lệ: {self.branch_id!r}")
        if self.palace_id not in synthesis.PALACE_NAMES_BY_CODE:
            raise PalaceContextError(f"mã cung không hợp lệ: {self.palace_id!r}")

    @property
    def branch_code(self) -> str:
        return synthesis.BRANCH_CODES[int(self.branch_id)]

    @property
    def branch_vi(self) -> str:
        return synthesis.BRANCH_NAMES_VI[int(self.branch_id)]

    @property
    def layer_signature(self) -> str:
        """``NATAL`` / ``DECADE#4`` / ``ANNUAL:2026`` — the canonical fact scope this ref lives in."""
        if self.layer_type == LAYER_NATAL:
            return LAYER_NATAL
        if self.layer_type == LAYER_DECADE:
            tail = self.layer_instance_id.split("#")[-1] if "#" in self.layer_instance_id else ""
            return f"{LAYER_DECADE}#{tail}" if tail else LAYER_DECADE
        tail = self.layer_instance_id.split(":")[-1] if ":" in self.layer_instance_id else ""
        return f"{LAYER_ANNUAL}:{tail}" if tail else LAYER_ANNUAL

    @property
    def ref_id(self) -> str:
        return f"{self.layer_type}|{self.layer_instance_id}|{self.palace_id}@{self.branch_code}"

    def to_dict(self) -> dict:
        return {
            "refId": self.ref_id,
            "layerType": self.layer_type,
            "layerInstanceId": self.layer_instance_id,
            "layerSignature": self.layer_signature,
            "palaceId": self.palace_id,
            "palaceName": self.palace_name,
            "branchId": int(self.branch_id),
            "branchCode": self.branch_code,
            "branchVi": self.branch_vi,
        }


@dataclass(frozen=True)
class BorrowedStarFact:
    """A chính tinh read at a cung that does not hold it — the vô chính diệu loan.

    It is **not** a resident star and must never be counted as one. The engine's own rule (see
    ``tuvi._cach_cuc``) is that a borrowed star reads the affairs of the palace that borrows it but
    does not assemble a cách; keeping the two lists apart at the type level is what lets Phase 3A
    honour that without re-deriving it.
    """

    source_palace_ref: PalaceRef
    target_palace_ref: PalaceRef
    star_fact_id: str
    layer: str
    borrow_rule_id: str = RULE_BORROW
    source_id: str = foundation.SOURCE_PLACEMENT

    @property
    def fact_id(self) -> str:
        return (
            f"borrowed_star:{self.star_fact_id}"
            f"@{self.layer}->{self.target_palace_ref.branch_code}"
        )

    def to_dict(self) -> dict:
        return {
            "factId": self.fact_id,
            "family": "borrowed_star",
            "starFactId": self.star_fact_id,
            "sourcePalaceRef": self.source_palace_ref.to_dict(),
            "targetPalaceRef": self.target_palace_ref.to_dict(),
            "layer": self.layer,
            "borrowRuleId": self.borrow_rule_id,
            "ruleVersion": RULE_VERSION,
            "sourceIds": [self.source_id],
        }


# --- Facets -----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PalaceFacet(foundation.ContextFacet):
    """One facet of a palace context — Phase 1's :class:`ContextFacet` plus what a cung needs.

    Reuse is the point: the status vocabulary, the "a missing key is not a no" rule and the
    ``to_dict`` shape are Phase 1's, unchanged, so a consumer that already reads a foundation facet
    reads these too.
    """

    provenance: str = PROVENANCE_LOCKED
    palace_refs: tuple[PalaceRef, ...] = ()
    detail: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status not in FACET_STATUSES:
            raise FacetStatusError(
                f"facet {self.name!r} mang status {self.status!r}. Phải là một trong "
                f"{FACET_STATUSES} — thiếu status KHÔNG được hiểu là {STATUS_ABSENT}."
            )
        if self.provenance not in PROVENANCES:
            raise FacetStatusError(f"facet {self.name!r} mang provenance {self.provenance!r}")
        if self.status in (STATUS_ABSENT, STATUS_NOT_APPLICABLE, STATUS_NOT_EVALUATED) and self.fact_ids:
            raise FacetStatusError(
                f"facet {self.name!r} nói {self.status} nhưng vẫn mang {len(self.fact_ids)} fact id"
            )

    @property
    def checked(self) -> bool:
        """Whether anybody looked. Only :data:`STATUS_NOT_EVALUATED` means no."""
        return self.status != STATUS_NOT_EVALUATED

    def to_dict(self) -> dict:
        base = super().to_dict()
        base.update(
            {
                "provenance": self.provenance,
                "palaceRefs": [ref.to_dict() for ref in self.palace_refs],
                "detail": dict(self.detail),
            }
        )
        return base


@dataclass(frozen=True)
class PalaceContextCompleteness:
    """Which facets were evaluated, one flag each, plus the overall verdict.

    ``patterns_checked`` is ``False`` for the whole of Phase 2 and that is the correct value — the
    Pattern Engine does not exist yet. It becomes ``True`` in Phase 3A, at which point
    ``pattern_matches`` may finally say ``ABSENT``.
    """

    self_checked: bool
    tam_hop_checked: bool
    opposition_checked: bool
    adjacency_checked: bool
    flank_checked: bool
    transformations_checked: bool
    void_checked: bool
    borrowed_stars_checked: bool
    patterns_checked: bool
    status: str = COMPLETENESS_INCOMPLETE

    def __post_init__(self) -> None:
        if self.status not in COMPLETENESS_STATES:
            raise PalaceContextError(f"trạng thái completeness không hợp lệ: {self.status!r}")

    @property
    def required_checked(self) -> bool:
        return all(
            (self.self_checked, self.tam_hop_checked, self.opposition_checked,
             self.adjacency_checked, self.flank_checked, self.transformations_checked,
             self.void_checked, self.borrowed_stars_checked)
        )

    def to_dict(self) -> dict:
        return {
            "selfChecked": self.self_checked,
            "tamHopChecked": self.tam_hop_checked,
            "oppositionChecked": self.opposition_checked,
            "adjacencyChecked": self.adjacency_checked,
            "flankChecked": self.flank_checked,
            "transformationsChecked": self.transformations_checked,
            "voidChecked": self.void_checked,
            "borrowedStarsChecked": self.borrowed_stars_checked,
            "patternsChecked": self.patterns_checked,
            "status": self.status,
        }


def overall_status(completeness: PalaceContextCompleteness, provenances) -> str:
    """The honest verdict for one context.

    ``COMPLETE_FOR_PHASE2`` requires **both** that every required facet was evaluated and that no
    facet rests on a module whose source is still open. Today ``star_placement_source`` and
    ``void_rule_source`` are ``SOURCE_PENDING`` in the ruleset, so every context is
    ``SOURCE_PENDING`` — which is the same thing the release gate already says about the report.
    """
    if not completeness.required_checked:
        return COMPLETENESS_INCOMPLETE
    if PROVENANCE_SOURCE_PENDING in set(provenances):
        return COMPLETENESS_SOURCE_PENDING
    return COMPLETE_FOR_PHASE2


# --- The context ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PalaceReadingContext:
    """Everything one cung is read from, on one board, as references to canonical facts."""

    context_id: str
    snapshot_id: str
    palace_ref: PalaceRef
    layer_signature: str
    self_palace: PalaceFacet
    tam_hop: PalaceFacet
    opposition: PalaceFacet
    adjacency: PalaceFacet
    flank_patterns: PalaceFacet
    transformations: PalaceFacet
    void_modifiers: PalaceFacet
    borrowed_stars: PalaceFacet
    pattern_matches: PalaceFacet
    completeness: PalaceContextCompleteness
    resident_star_fact_ids: tuple[str, ...] = ()
    borrowed_star_facts: tuple[BorrowedStarFact, ...] = ()
    source_ids: tuple[str, ...] = ()

    @property
    def facets(self) -> tuple[PalaceFacet, ...]:
        return tuple(getattr(self, name) for name in FACET_NAMES)

    @property
    def fact_ids(self) -> tuple[str, ...]:
        seen: dict[str, None] = {}
        for facet in self.facets:
            for fact_id in facet.fact_ids:
                seen.setdefault(fact_id, None)
        return tuple(seen)

    def facet(self, name: str) -> PalaceFacet:
        if name not in FACET_NAMES:
            raise PalaceContextError(f"facet không tồn tại: {name!r}")
        return getattr(self, name)

    def to_dict(self) -> dict:
        return {
            "contextId": self.context_id,
            "snapshotId": self.snapshot_id,
            "palaceRef": self.palace_ref.to_dict(),
            "layerSignature": self.layer_signature,
            "facets": {name: self.facet(name).to_dict() for name in FACET_NAMES},
            "residentStarFactIds": list(self.resident_star_fact_ids),
            "borrowedStars": [fact.to_dict() for fact in self.borrowed_star_facts],
            "factIds": list(self.fact_ids),
            "sourceIds": list(self.source_ids),
            "completeness": self.completeness.to_dict(),
            "migrationRequirement": MIGRATION_REQUIREMENT,
        }


@dataclass(frozen=True)
class NatalPalaceContextSet:
    """All twelve natal palace contexts of one chart. Exactly twelve, exactly once each."""

    snapshot_id: str
    layer_signature: str
    contexts_by_palace_id: dict[str, PalaceReadingContext]

    def __post_init__(self) -> None:
        if len(self.contexts_by_palace_id) != 12:
            raise PalaceContextError(
                f"phải có đúng 12 cung, đang có {len(self.contexts_by_palace_id)}"
            )
        branches = {ctx.palace_ref.branch_id for ctx in self.contexts_by_palace_id.values()}
        if len(branches) != 12:
            raise PalaceContextError(f"12 cung phải nằm trên 12 địa chi khác nhau, đang là {branches}")

    def by_branch(self, branch: int) -> PalaceReadingContext:
        for context in self.contexts_by_palace_id.values():
            if context.palace_ref.branch_id == int(branch):
                return context
        raise PalaceContextError(f"không có context cho chi {branch}")

    def to_dict(self) -> dict:
        return {
            "snapshotId": self.snapshot_id,
            "layerSignature": self.layer_signature,
            "palaceCount": len(self.contexts_by_palace_id),
            "contextsByPalaceId": {
                palace_id: context.to_dict()
                for palace_id, context in sorted(self.contexts_by_palace_id.items())
            },
            "migrationRequirement": MIGRATION_REQUIREMENT,
        }


# --- The builder --------------------------------------------------------------------------------------


def _provenance(facet_name: str) -> str:
    """``SOURCE_PENDING`` if any module this facet rests on is still open, else ``LOCKED``."""
    for key in _FACET_MODULES.get(facet_name, ()):  # pragma: no branch — tiny loop
        module = synthesis.MODULES.get(key) or {}
        if module.get("status") == synthesis.AUTHORITY_SOURCE_PENDING:
            return PROVENANCE_SOURCE_PENDING
    return PROVENANCE_LOCKED


def _source_ids(facet_name: str) -> tuple[str, ...]:
    return tuple(
        str((synthesis.MODULES.get(key) or {}).get("id", ""))
        for key in _FACET_MODULES.get(facet_name, ())
        if (synthesis.MODULES.get(key) or {}).get("id")
    )


class PalaceContextBuilder:
    """Assembles palace contexts for one chart from the canonical fact layer.

    Built once per chart and reused across the twelve palaces, because the fact layer is the
    expensive part and recomputing it per palace would be twelve chances for two contexts of one
    chart to disagree.

    The five fact lists are plain attributes on purpose: a mutation test injects a wrong fact into
    one of them and asserts the builder refuses it. A test that has to monkey-patch a module to say
    that is testing the patch.
    """

    def __init__(self, chart: dict, snapshot_id: str = "") -> None:
        self.chart = chart
        self.snapshot_id = snapshot_id or canon.report_snapshot(chart)["snapshotId"]
        self.stars = list(canon.star_position_facts(chart))
        self.flanks = list(canon.flank_facts(chart))
        self.voids = list(canon.void_facts(chart))
        self.transformations = list(canon.transformation_facts(chart, None, all_periods=True))
        mappings: dict[str, canon.CanonicalFact] = {}
        scopes: list[int | None] = [None]
        scopes.extend(
            int(period["index"])
            for period in (chart.get("daiVan") or [])
            if period.get("index") is not None
        )
        for scope in scopes:
            for fact in canon.palace_mapping_facts(chart, scope):
                mappings.setdefault(fact.fact_id, fact)
        self.mappings = list(mappings.values())
        self.vo_chinh_dieu = dict(synthesis.vo_chinh_dieu_sources(chart))

    # -- lookups -------------------------------------------------------------------------------------

    def palace_ref(self, branch: int, scope: LayerScope) -> PalaceRef:
        """The :class:`PalaceRef` for one cell on one board — the name comes from the fact layer."""
        fact = self.mapping_fact(branch, scope)
        if fact is None:
            raise PalaceContextError(
                f"không có palace_mapping cho chi {branch} ở lớp {scope.signature}"
            )
        name = fact.value
        palace_id = synthesis.PALACE_CODES.get(name, "")
        if not palace_id:
            raise PalaceContextError(f"tên cung không nằm trong registry: {name!r}")
        return PalaceRef(
            layer_type=scope.layer_type,
            layer_instance_id=scope.layer_instance_id,
            palace_id=palace_id,
            branch_id=int(branch),
            palace_name=name,
        )

    def mapping_fact(self, branch: int, scope: LayerScope):
        code = synthesis.BRANCH_CODES[int(branch) % 12]
        for fact in self.mappings:
            if fact.subject == code and fact.layer == scope.signature:
                return fact
        return None

    def stars_at(self, branch: int, scope: LayerScope) -> list:
        board = scope.board
        return sorted(
            (
                fact
                for fact in self.stars
                if int(fact.detail.get("branch", -1)) == int(branch)
                and str(fact.detail.get("kind")) == board
            ),
            key=lambda fact: fact.fact_id,
        )

    def flanks_at(self, branch: int, scope: LayerScope) -> list:
        board = scope.board
        return sorted(
            (
                fact
                for fact in self.flanks
                if int(fact.detail.get("branch", -1)) == int(branch)
                and str(fact.detail.get("kind")) == board
            ),
            key=lambda fact: fact.fact_id,
        )

    def voids_at(self, branch: int) -> list:
        return sorted(
            (fact for fact in self.voids if int(fact.detail.get("branch", -1)) == int(branch)),
            key=lambda fact: fact.fact_id,
        )

    def transformations_at(self, branch: int, scope: LayerScope) -> list:
        """Transformations standing on one cell **that belong to this scope**.

        Filtered on the fact's own ``layer`` *and* its ``sourceCycleId``, never on the branch alone.
        A lưu niên Hóa Kỵ and a natal Hóa Kỵ can land on the same cell of the same chart; reading the
        first into a natal context is the cross-layer leak this whole layer exists to prevent.
        """
        out = []
        for fact in self.transformations:
            if int(fact.detail.get("branch", -1)) != int(branch):
                continue
            if fact.layer != scope.layer_type:
                continue
            cycle = str(fact.detail.get("sourceCycleId") or "")
            if scope.layer_instance_id and cycle and cycle != scope.layer_instance_id:
                continue
            out.append(fact)
        return sorted(out, key=lambda fact: fact.fact_id)

    # -- facets ---------------------------------------------------------------------------------------

    def _star_partition(self, facts) -> dict:
        """Which of a cell's star facts are chính tinh, and which carry a brightness grade.

        Ids only. The grade itself stays in the canonical fact — repeating it here would be the
        second brightness table this architecture refuses to have.
        """
        chinh = tuple(
            fact.fact_id for fact in facts if str(fact.detail.get("system")) == "chính tinh"
        )
        bright = tuple(fact.fact_id for fact in facts if fact.detail.get("brightness"))
        return {
            "chinhTinhFactIds": list(chinh),
            "phuTinhFactIds": [f.fact_id for f in facts if f.fact_id not in set(chinh)],
            "brightnessFactIds": list(bright),
        }

    def _self_facet(self, ref: PalaceRef, scope: LayerScope) -> tuple[PalaceFacet, tuple[str, ...]]:
        mapping = self.mapping_fact(ref.branch_id, scope)
        stars = self.stars_at(ref.branch_id, scope)
        voids = self.voids_at(ref.branch_id)
        hoa = self.transformations_at(ref.branch_id, scope)
        resident = tuple(fact.fact_id for fact in stars)
        fact_ids = tuple(
            [mapping.fact_id] + list(resident) + [f.fact_id for f in hoa] + [f.fact_id for f in voids]
        )
        detail = {
            "branchId": ref.branch_id,
            "branchCode": ref.branch_code,
            "board": scope.board,
            "palaceMappingFactId": mapping.fact_id,
            "residentStarFactIds": list(resident),
            "transformationFactIds": [f.fact_id for f in hoa],
            "voidFactIds": [f.fact_id for f in voids],
            **self._star_partition(stars),
        }
        return (
            PalaceFacet(
                name="self_palace",
                status=STATUS_PRESENT,
                fact_ids=fact_ids,
                provenance=_provenance("self_palace"),
                palace_refs=(ref,),
                detail=detail,
            ),
            resident,
        )

    def _geometry_facet(self, name: str, ref: PalaceRef, scope: LayerScope,
                        branches, rule_id: str, extra: dict | None = None) -> PalaceFacet:
        """One of the three pure-geometry facets: trine, opposition, adjacency.

        The partner cells always exist, so the facet is always ``PRESENT``; what varies is what
        stands in them, which is why the fact ids are the partners' stars and this scope's
        transformations rather than a verdict.
        """
        refs = tuple(self.palace_ref(branch, scope) for branch in branches)
        fact_ids: list[str] = []
        for partner in refs:
            mapping = self.mapping_fact(partner.branch_id, scope)
            if mapping is not None:
                fact_ids.append(mapping.fact_id)
            fact_ids.extend(fact.fact_id for fact in self.stars_at(partner.branch_id, scope))
            fact_ids.extend(
                fact.fact_id for fact in self.transformations_at(partner.branch_id, scope)
            )
        detail = {
            "ruleId": rule_id,
            "ruleVersion": RULE_VERSION,
            "branchIds": [partner.branch_id for partner in refs],
            **(extra or {}),
        }
        return PalaceFacet(
            name=name,
            status=STATUS_PRESENT,
            fact_ids=tuple(fact_ids),
            provenance=_provenance(name),
            palace_refs=refs,
            detail=detail,
        )

    def _flank_facet(self, ref: PalaceRef, scope: LayerScope) -> PalaceFacet:
        """Named flanking configurations pinching this cell — **on this board only**.

        Adjacency is not a thế giáp: two cells always sit either side of a cung, and a giáp exists
        only when a named pair stands in them. ``ABSENT`` here therefore means "checked, and no
        named pair flanks this cung", which is a statement a reader may rely on.
        """
        left = (int(ref.branch_id) - 1) % 12
        right = (int(ref.branch_id) + 1) % 12
        facts = self.flanks_at(ref.branch_id, scope)
        detail = {
            "ruleId": RULE_FLANK,
            "ruleVersion": RULE_VERSION,
            "board": scope.board,
            "leftBranchId": left,
            "rightBranchId": right,
            "pairs": sorted({str(fact.detail.get("pair") or "") for fact in facts}),
        }
        if not facts:
            return PalaceFacet(
                name="flank_patterns",
                status=STATUS_ABSENT,
                provenance=_provenance("flank_patterns"),
                palace_refs=(ref,),
                detail={**detail, "note": "Đã kiểm tra: không có cặp sao nào tạo thế giáp cho cung này."},
            )
        return PalaceFacet(
            name="flank_patterns",
            status=STATUS_PRESENT,
            fact_ids=tuple(fact.fact_id for fact in facts),
            provenance=_provenance("flank_patterns"),
            palace_refs=(ref,),
            detail=detail,
        )

    def _transformation_facet(self, ref: PalaceRef, scope: LayerScope) -> PalaceFacet:
        facts = self.transformations_at(ref.branch_id, scope)
        detail = {
            "layerType": scope.layer_type,
            "layerInstanceId": scope.layer_instance_id,
            "transformations": [
                {
                    "factId": fact.fact_id,
                    "transformation": str(fact.detail.get("transformation") or ""),
                    "starCode": str(fact.detail.get("starCode") or ""),
                    "layer": fact.layer,
                    "sourceCycleId": str(fact.detail.get("sourceCycleId") or ""),
                    "sourceId": fact.source_id,
                }
                for fact in facts
            ],
        }
        if not facts:
            return PalaceFacet(
                name="transformations",
                status=STATUS_ABSENT,
                provenance=_provenance("transformations"),
                palace_refs=(ref,),
                detail={**detail, "note": "Đã kiểm tra: lớp này không có tứ hóa nào tọa thủ cung."},
            )
        return PalaceFacet(
            name="transformations",
            status=STATUS_PRESENT,
            fact_ids=tuple(fact.fact_id for fact in facts),
            provenance=_provenance("transformations"),
            palace_refs=(ref,),
            detail=detail,
        )

    def _void_facet(self, ref: PalaceRef, scope: LayerScope) -> PalaceFacet:
        """Tuần / Triệt covering this cell. **Position only** — no meaning is produced here.

        The placement is deterministic; the doctrine is not edition-locked, so the facet is
        ``PRESENT`` with ``provenance = SOURCE_PENDING`` rather than pretending to either more or
        less than the ruleset actually has. Nothing about "làm chậm", "giảm", "hóa giải" or "xóa Hóa
        Kỵ" is expressible here, and that is deliberate: those need a named rule and a source.
        """
        facts = self.voids_at(ref.branch_id)
        detail = {
            "layerType": scope.layer_type,
            "voids": [
                {"factId": fact.fact_id, "void": fact.subject, "sourceId": fact.source_id}
                for fact in facts
            ],
            "interpretation": None,
        }
        if not facts:
            return PalaceFacet(
                name="void_modifiers",
                status=STATUS_ABSENT,
                provenance=_provenance("void_modifiers"),
                palace_refs=(ref,),
                detail={**detail, "note": "Đã kiểm tra: không có Tuần/Triệt trên cung này."},
            )
        return PalaceFacet(
            name="void_modifiers",
            status=STATUS_PRESENT,
            fact_ids=tuple(fact.fact_id for fact in facts),
            provenance=_provenance("void_modifiers"),
            palace_refs=(ref,),
            detail=detail,
        )

    def _borrowed_facet(self, ref: PalaceRef, scope: LayerScope
                        ) -> tuple[PalaceFacet, tuple[BorrowedStarFact, ...]]:
        """Vô chính diệu and the loan that follows it.

        The detection is the engine's own (``synthesis.vo_chinh_dieu_sources`` over the chart's
        ``voChinhDieu`` flags), not a second resolver: a palace with no chính tinh reads the facing
        cell's. ``NOT_APPLICABLE`` — not ``ABSENT`` — is the right answer for a palace that has its
        own chính tinh, because the question does not arise there.
        """
        source_branch = self.vo_chinh_dieu.get(int(ref.branch_id))
        if source_branch is None:
            return (
                PalaceFacet(
                    name="borrowed_stars",
                    status=STATUS_NOT_APPLICABLE,
                    provenance=_provenance("borrowed_stars"),
                    palace_refs=(ref,),
                    detail={
                        "voChinhDieu": False,
                        "borrowRuleId": RULE_BORROW,
                        "note": "Cung có chính tinh tọa thủ nên không đặt ra chuyện mượn sao.",
                    },
                ),
                (),
            )
        source_ref = self.palace_ref(source_branch, scope)
        borrowed = tuple(
            BorrowedStarFact(
                source_palace_ref=source_ref,
                target_palace_ref=ref,
                star_fact_id=fact.fact_id,
                layer=scope.layer_type,
            )
            for fact in self.stars_at(source_branch, scope)
            if str(fact.detail.get("system")) == "chính tinh"
        )
        detail = {
            "voChinhDieu": True,
            "borrowRuleId": RULE_BORROW,
            "ruleVersion": RULE_VERSION,
            "sourceBranchId": int(source_branch),
            "borrowedStarFactIds": [fact.fact_id for fact in borrowed],
            "starFactIds": [fact.star_fact_id for fact in borrowed],
        }
        if not borrowed:
            return (
                PalaceFacet(
                    name="borrowed_stars",
                    status=STATUS_ABSENT,
                    provenance=_provenance("borrowed_stars"),
                    palace_refs=(ref, source_ref),
                    detail={**detail,
                            "note": "Cung vô chính diệu nhưng cung xung chiếu cũng không có chính tinh."},
                ),
                (),
            )
        return (
            PalaceFacet(
                name="borrowed_stars",
                status=STATUS_PRESENT,
                fact_ids=tuple(fact.fact_id for fact in borrowed),
                provenance=_provenance("borrowed_stars"),
                palace_refs=(ref, source_ref),
                detail=detail,
            ),
            borrowed,
        )

    def _pattern_facet(self, ref: PalaceRef) -> PalaceFacet:
        """Cách cục. Phase 2 does not scan for them, and says so in the only word that means it.

        ``NOT_EVALUATED`` is not ``ABSENT``. Writing ``ABSENT`` here would tell every later reader
        that this chart was checked for cách cục and has none, which would be false for every chart.
        """
        return PalaceFacet(
            name="pattern_matches",
            status=STATUS_NOT_EVALUATED,
            provenance=PROVENANCE_LOCKED,
            palace_refs=(ref,),
            detail={
                "patternsChecked": False,
                "note": "Pattern Engine thuộc Phase 3A; Phase 2 không quét cách cục.",
            },
        )

    # -- assembly ------------------------------------------------------------------------------------

    def build(self, palace_ref: PalaceRef, layer_scope: LayerScope) -> PalaceReadingContext:
        """One :class:`PalaceReadingContext`. ``layer_scope`` is explicit and is enforced."""
        if palace_ref.layer_type != layer_scope.layer_type:
            raise LayerLeak(
                f"cung thuộc lớp {palace_ref.layer_type} nhưng scope là {layer_scope.layer_type}"
            )
        if palace_ref.layer_instance_id != layer_scope.layer_instance_id:
            raise LayerLeak(
                f"cung thuộc {palace_ref.layer_instance_id!r} nhưng scope là "
                f"{layer_scope.layer_instance_id!r}"
            )

        branch = int(palace_ref.branch_id)
        self_palace, resident = self._self_facet(palace_ref, layer_scope)
        tam_hop = self._geometry_facet(
            "tam_hop", palace_ref, layer_scope, relations.trine_partners(branch), RULE_TAM_HOP,
            {"geometryType": str(PALACE_TAM_HOP)},
        )
        opposition = self._geometry_facet(
            "opposition", palace_ref, layer_scope, (relations.opposite(branch),), RULE_OPPOSITION,
        )
        adjacency = self._geometry_facet(
            "adjacency", palace_ref, layer_scope,
            ((branch - 1) % 12, (branch + 1) % 12), RULE_ADJACENCY,
        )
        flank = self._flank_facet(palace_ref, layer_scope)
        transformations = self._transformation_facet(palace_ref, layer_scope)
        voids = self._void_facet(palace_ref, layer_scope)
        borrowed_facet, borrowed = self._borrowed_facet(palace_ref, layer_scope)
        patterns = self._pattern_facet(palace_ref)

        facets = (self_palace, tam_hop, opposition, adjacency, flank, transformations, voids,
                  borrowed_facet, patterns)
        checked = {
            "self_checked": self_palace.checked,
            "tam_hop_checked": tam_hop.checked,
            "opposition_checked": opposition.checked,
            "adjacency_checked": adjacency.checked,
            "flank_checked": flank.checked,
            "transformations_checked": transformations.checked,
            "void_checked": voids.checked,
            "borrowed_stars_checked": borrowed_facet.checked,
            "patterns_checked": False,
        }
        completeness = PalaceContextCompleteness(
            **checked,
            status=overall_status(
                PalaceContextCompleteness(**checked), [facet.provenance for facet in facets]
            ),
        )

        source_ids: list[str] = []
        for facet in facets:
            for source_id in _source_ids(facet.name):
                if source_id not in source_ids:
                    source_ids.append(source_id)

        return PalaceReadingContext(
            context_id=(
                f"palace_context:{self.snapshot_id}:{layer_scope.signature}:"
                f"{palace_ref.palace_id}@{palace_ref.branch_code}"
            ),
            snapshot_id=self.snapshot_id,
            palace_ref=palace_ref,
            layer_signature=layer_scope.signature,
            self_palace=self_palace,
            tam_hop=tam_hop,
            opposition=opposition,
            adjacency=adjacency,
            flank_patterns=flank,
            transformations=transformations,
            void_modifiers=voids,
            borrowed_stars=borrowed_facet,
            pattern_matches=patterns,
            completeness=completeness,
            resident_star_fact_ids=resident,
            borrowed_star_facts=borrowed,
            source_ids=tuple(source_ids),
        )

    def build_at(self, branch: int, layer_scope: LayerScope) -> PalaceReadingContext:
        """The context for whichever cung sits on ``branch`` on this board."""
        return self.build(self.palace_ref(branch, layer_scope), layer_scope)

    def natal_set(self) -> NatalPalaceContextSet:
        """All twelve natal contexts — built for every cung, not only the ones a section uses."""
        scope = natal_scope(self.chart)
        contexts: dict[str, PalaceReadingContext] = {}
        for branch in range(12):
            context = self.build_at(branch, scope)
            palace_id = context.palace_ref.palace_id
            if palace_id in contexts:
                raise PalaceContextError(f"cung {palace_id} xuất hiện hai lần trên bàn nguyên cục")
            contexts[palace_id] = context
        return NatalPalaceContextSet(
            snapshot_id=self.snapshot_id,
            layer_signature=scope.signature,
            contexts_by_palace_id=contexts,
        )


# --- Module-level entry points ------------------------------------------------------------------------


def build_palace_context(chart: dict, palace_ref: PalaceRef, layer_scope: LayerScope,
                         snapshot_id: str = "") -> PalaceReadingContext:
    """One palace context, for callers that want a single cung.

    Prefer :func:`natal_palace_contexts` for a whole board: it builds the fact layer once.
    """
    return PalaceContextBuilder(chart, snapshot_id).build(palace_ref, layer_scope)


def natal_palace_contexts(chart: dict, snapshot_id: str = "") -> NatalPalaceContextSet:
    """The twelve natal palace contexts of one chart."""
    return PalaceContextBuilder(chart, snapshot_id).natal_set()


def resolve(fact_ids, index: dict) -> list[dict]:
    """Resolve fact ids against a canonical index — the read model's only accessor for values.

    ``index`` is ``canon.canonical_facts(chart, …)["index"]``. Unknown ids are returned as explicit
    ``{"factId": …, "missing": True}`` rather than dropped, because a silently shortened list is how
    a context that has lost a fact goes on looking complete.
    """
    out: list[dict] = []
    for fact_id in fact_ids:
        found = index.get(fact_id)
        out.append(dict(found) if found else {"factId": fact_id, "missing": True})
    return out


def coverage(context_set: NatalPalaceContextSet) -> dict:
    """Facet-status coverage over a whole board — what Phase 2's acceptance report is built from."""
    facets: dict[str, dict[str, int]] = {name: {} for name in FACET_NAMES}
    unexpected: list[str] = []
    for palace_id, context in sorted(context_set.contexts_by_palace_id.items()):
        for name in FACET_NAMES:
            facet = context.facet(name)
            facets[name][facet.status] = facets[name].get(facet.status, 0) + 1
            if name in REQUIRED_FACETS and not facet.checked:
                unexpected.append(f"{palace_id}.{name}")
    return {
        "palace_count": len(context_set.contexts_by_palace_id),
        "facets": facets,
        "missing_contexts": [
            code
            for code in sorted(synthesis.PALACE_NAMES_BY_CODE)
            if code not in context_set.contexts_by_palace_id
        ],
        "unexpected_unchecked_facets": sorted(unexpected),
    }
