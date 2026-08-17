"""Phase 3A — the Pattern Engine: does a cách cục **exist** on this chart, structurally?

That question, and only that question. Whether the cách is strong, broken, lucky, or worth a
sentence of the reading is Phase 3B's, and this module is built so it cannot answer it by accident:

- :class:`PatternMatch` refuses to be constructed with any ``qualification_status`` other than
  ``NOT_EVALUATED``. Not "should not" — :class:`PatternQualificationLeak` is raised.
- a match may only rest on facts from the two families that describe **where things are**
  (``star_position`` and ``flanked_branch``). A brightness grade, a Tuần/Triệt, a Hóa Kỵ cannot
  reach a completeness verdict, because :func:`_check_fact_families` rejects the fact id outright.

Both of those are the same rule from two directions: **detection is not qualification**. The reason
it is enforced rather than documented is that the merge is invisible once made — a cách that reads
``PARTIAL`` because a Hóa Kỵ sits on it looks exactly like a cách that is genuinely missing a star,
and no later reader can tell which happened.

Three more invariants, each a way the engine could quietly lie:

**One chart, one match.** The engine runs at chart level over the whole
:class:`~fate_reader.palace_context.NatalPalaceContextSet`, never per cung. A multi-palace cách is
one :class:`PatternMatch` that several palaces reference by id, never three palaces each holding
their own copy to disagree with later. ``pattern_match_id`` carries the pattern id and the snapshot,
so a duplicate is a collision rather than a second opinion.

**A borrowed star is not a resident one.** Phase 2 already separated them at the type layer; this
module honours it by default (:data:`BORROWED_DIAGNOSTIC` — recorded, never counted). A definition
that genuinely allows a borrowed star must say :data:`BORROWED_ALLOWED` out loud and carry a source
for it. Nothing in the shipped registry does.

**Geometry is typed, and it is the palace's.** Members come from
:func:`~fate_reader.relations.trine_partners` and :func:`~fate_reader.relations.opposite` — the Tử Vi
palace trine, not the Bát Tự branch grouping with its MEMBERSHIP/PARTIAL/COMPLETE states. "All the
stars appear somewhere on the chart" is not a cách and cannot become one here: every candidate frame
is an explicit set of branches.

Flank cách cục and vô chính diệu are **not re-detected**. They read the canonical flank facts and
Phase 2's VCD facts respectively, because a second resolver is a second answer, and the second
answer is the one nobody tests.

What the engine does **not** support, it says so in :data:`REGISTRY_MANIFEST` rather than in silence:
``ABSENT`` means "scanned the supported registry and found nothing", never "Tử Vi has no cách cục".
:data:`NatalPatternSet.registry_coverage_status` is what keeps those two apart.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace

from . import canon, palace_context as pc, relations, synthesis

# --- Vocabulary -----------------------------------------------------------------------------------

DETECTION_VERSION = "FR_PATTERN_DETECTION_v1.0"
REGISTRY_ID = "FR_PATTERN_REGISTRY"
REGISTRY_VERSION = "1.0"

#: Structural completeness. Nothing here is a judgement — see the module docstring.
COMPLETE = "COMPLETE"
PARTIAL = "PARTIAL"
ABSENT = "ABSENT"
COMPLETENESS_STATES = (COMPLETE, PARTIAL, ABSENT)

#: The only value Phase 3A may write. Phase 3B owns the rest of this vocabulary.
QUALIFICATION_NOT_EVALUATED = "NOT_EVALUATED"

#: Words that mean "we judged it". Writing any of them here is the Phase 3A/3B merge, so the
#: constructor raises on them by name rather than trusting a review to notice.
FORBIDDEN_QUALIFICATIONS = frozenset(
    {"QUALIFIED", "WEAKENED", "STRONG", "GOOD", "BAD", "BROKEN", "AUSPICIOUS", "INAUSPICIOUS"}
)

#: A definition either has enough source to decide existence, or it does not get evaluated.
SOURCE_LOCKED = "LOCKED"
SOURCE_PENDING = "SOURCE_PENDING"
SOURCE_STATES = (SOURCE_LOCKED, SOURCE_PENDING)

#: Where a definition's *detection* rule comes from. Detection authority is not qualification
#: authority: knowing four stars sit in one trine is not knowing what that is worth.
AUTHORITY_ENGINE_FORMALIZED = "ENGINE_FORMALIZED"
AUTHORITY_CANONICAL_FACT_LAYER = "CANONICAL_FACT_LAYER"
AUTHORITY_SOURCE_PENDING = "SOURCE_PENDING"
AUTHORITIES = (AUTHORITY_ENGINE_FORMALIZED, AUTHORITY_CANONICAL_FACT_LAYER, AUTHORITY_SOURCE_PENDING)

#: Borrowed-star policy. The default is the strict one, and it is the default *by omission* too.
BORROWED_DIAGNOSTIC = "DIAGNOSTIC"
BORROWED_ALLOWED = "ALLOWED"
BORROWED_POLICIES = (BORROWED_DIAGNOSTIC, BORROWED_ALLOWED)

RESIDENT_REQUIRED = "RESIDENT_REQUIRED"
RESIDENT_NOT_APPLICABLE = "NOT_APPLICABLE"
RESIDENT_REQUIREMENTS = (RESIDENT_REQUIRED, RESIDENT_NOT_APPLICABLE)

#: Typed palace geometry. Every one of these is a set of branches computed from
#: :mod:`fate_reader.relations`; none of them is "somewhere on the chart".
GEOM_SAME_PALACE = "SAME_PALACE"
GEOM_PALACE_TRINE = "PALACE_TRINE"
GEOM_PALACE_TRINE_WITH_OPPOSITION = "PALACE_TRINE_WITH_OPPOSITION"
GEOM_OPPOSITION = "OPPOSITION"
GEOM_FIXED_BRANCH = "FIXED_BRANCH"
GEOM_FLANK = "FLANK"
GEOM_PALACE_STATE = "PALACE_STATE"
GEOMETRY_TYPES = (
    GEOM_SAME_PALACE,
    GEOM_PALACE_TRINE,
    GEOM_PALACE_TRINE_WITH_OPPOSITION,
    GEOM_OPPOSITION,
    GEOM_FIXED_BRANCH,
    GEOM_FLANK,
    GEOM_PALACE_STATE,
)

DETECTION_EVALUATED = "EVALUATED"

#: Registry coverage. ``COMPLETE_FOR_SUPPORTED_REGISTRY`` is the strongest thing this phase may say,
#: and it is still not "this chart has no cách cục".
COVERAGE_COMPLETE = "COMPLETE_FOR_SUPPORTED_REGISTRY"
COVERAGE_SOURCE_PENDING = "SOURCE_PENDING"
COVERAGE_ERROR = "ERROR"

#: A completeness verdict may only rest on **where things are**. Brightness, Tuần/Triệt and tứ hóa
#: are ingredients for Phase 3B; a fact id from either of those families reaching a match is the
#: merge this phase exists to prevent, so it raises.
#:
#: S2.7 added ``palace_main_star_state``, and it belongs here for the same reason the other two do:
#: it says *where things are* and nothing else — a count of resident chính tinh in one cung, derived
#: from ``star_position`` facts of the same board. It carries no brightness, no void and no tứ hóa,
#: and it is what lets 命無正曜 prove itself with a fact about cung Mệnh instead of a loan from the
#: cung facing it.
ALLOWED_FACT_FAMILIES = (canon.FAMILY_STAR_POSITION, canon.FAMILY_FLANKED_BRANCH,
                         canon.FAMILY_PALACE_MAIN_STAR_STATE)

MISSING_STAR = "STAR"
MISSING_GEOMETRY = "GEOMETRY"
MISSING_RESIDENT = "RESIDENT"


class PatternError(ValueError):
    """A pattern set that could not be assembled, or a registry that does not hold together."""


class PatternQualificationLeak(PatternError):
    """Phase 3B's vocabulary reached a Phase 3A structure."""


class PatternGeometryLeak(PatternError):
    """A match rested on something other than typed palace geometry, or on a qualifying fact."""


# --- The definition -------------------------------------------------------------------------------


@dataclass(frozen=True)
class PatternDefinition:
    """One cách cục, defined precisely enough that two engines would agree on whether it is there.

    ``source_status`` is the gate. ``SOURCE_PENDING`` definitions are declared, published in the
    manifest and never evaluated — the alternative is inventing a definition from the pattern's
    name, which is how a plausible-sounding cách acquires a detector nobody can check.
    """

    pattern_id: str
    version: str
    name_vi: str
    required_stars: tuple[str, ...]
    required_geometry: dict
    resident_star_requirement: str
    borrowed_star_policy: str
    allowed_layers: tuple[str, ...]
    source_id: str
    authority: str
    source_status: str
    detection_rule_id: str
    required_branches: tuple[int, ...] = ()
    flank_pair: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        if self.source_status not in SOURCE_STATES:
            raise PatternError(f"{self.pattern_id}: source_status không hợp lệ: {self.source_status!r}")
        if self.authority not in AUTHORITIES:
            raise PatternError(f"{self.pattern_id}: authority không hợp lệ: {self.authority!r}")
        if self.borrowed_star_policy not in BORROWED_POLICIES:
            raise PatternError(
                f"{self.pattern_id}: borrowed_star_policy không hợp lệ: {self.borrowed_star_policy!r}"
            )
        if self.resident_star_requirement not in RESIDENT_REQUIREMENTS:
            raise PatternError(
                f"{self.pattern_id}: resident_star_requirement không hợp lệ: "
                f"{self.resident_star_requirement!r}"
            )
        geometry_type = str(self.required_geometry.get("type") or "")
        if geometry_type not in GEOMETRY_TYPES:
            raise PatternError(f"{self.pattern_id}: geometry không hợp lệ: {geometry_type!r}")
        if not self.allowed_layers:
            raise PatternError(f"{self.pattern_id}: phải khai allowed_layers")
        for layer in self.allowed_layers:
            if layer not in (pc.LAYER_NATAL, pc.LAYER_DECADE, pc.LAYER_ANNUAL):
                raise PatternError(f"{self.pattern_id}: lớp không hợp lệ: {layer!r}")
        for code in self.required_stars:
            if code not in canon.ALL_STAR_NAMES:
                raise PatternError(f"{self.pattern_id}: sao không nằm trong registry: {code!r}")
        if self.borrowed_star_policy == BORROWED_ALLOWED and self.source_status != SOURCE_LOCKED:
            raise PatternError(
                f"{self.pattern_id}: cho phép sao mượn thì phải có nguồn khóa cho chính luật đó"
            )

    @property
    def supported(self) -> bool:
        """Whether the engine may evaluate it. Source status alone decides — never convenience."""
        return self.source_status == SOURCE_LOCKED

    @property
    def geometry_type(self) -> str:
        return str(self.required_geometry.get("type") or "")

    def to_dict(self) -> dict:
        return {
            "patternId": self.pattern_id,
            "version": self.version,
            "nameVi": self.name_vi,
            "requiredStars": list(self.required_stars),
            "requiredStarNames": [canon.ALL_STAR_NAMES[c] for c in self.required_stars],
            "requiredGeometry": dict(self.required_geometry),
            "requiredBranches": list(self.required_branches),
            "flankPair": self.flank_pair,
            "residentStarRequirement": self.resident_star_requirement,
            "borrowedStarPolicy": self.borrowed_star_policy,
            "allowedLayers": list(self.allowed_layers),
            "sourceId": self.source_id,
            "authority": self.authority,
            "sourceStatus": self.source_status,
            "detectionRuleId": self.detection_rule_id,
            "supported": self.supported,
            "note": self.note,
        }


# --- The match ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PatternMatch:
    """One pattern, scanned once, on one chart, on one layer.

    Every field is either what the definition asked for or what the board actually holds, so an
    auditor can see the subtraction rather than being handed its result.
    """

    pattern_match_id: str
    pattern_id: str
    pattern_version: str
    layer_signature: str
    required_stars: tuple[str, ...]
    actual_star_fact_ids: tuple[str, ...]
    required_geometry: dict
    actual_geometry: dict
    resident_star_fact_ids: tuple[str, ...]
    borrowed_star_fact_ids: tuple[str, ...]
    affected_palace_refs: tuple[pc.PalaceRef, ...]
    completeness: str
    missing_requirements: tuple[dict, ...]
    fact_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    detection_rule_id: str
    detection_status: str = DETECTION_EVALUATED
    qualification_status: str = QUALIFICATION_NOT_EVALUATED

    def __post_init__(self) -> None:
        if self.qualification_status != QUALIFICATION_NOT_EVALUATED:
            raise PatternQualificationLeak(
                f"{self.pattern_id}: qualification_status={self.qualification_status!r}. "
                f"Phase 3A chỉ được ghi {QUALIFICATION_NOT_EVALUATED} — "
                f"{sorted(FORBIDDEN_QUALIFICATIONS)} thuộc Phase 3B."
            )
        if self.completeness not in COMPLETENESS_STATES:
            raise PatternError(f"{self.pattern_id}: completeness không hợp lệ: {self.completeness!r}")
        if self.completeness == COMPLETE and self.missing_requirements:
            raise PatternError(
                f"{self.pattern_id}: COMPLETE nhưng vẫn thiếu {len(self.missing_requirements)} thành phần"
            )
        if self.completeness != COMPLETE and not self.missing_requirements:
            raise PatternError(
                f"{self.pattern_id}: {self.completeness} nhưng không nói thiếu gì — "
                f"missing_requirements phải chính xác"
            )
        if self.completeness == ABSENT and self.affected_palace_refs:
            raise PatternError(f"{self.pattern_id}: ABSENT nhưng vẫn chỉ vào cung")
        _check_fact_families(self.pattern_id, self.fact_ids)
        _check_fact_families(self.pattern_id, self.actual_star_fact_ids)
        for fact_id in self.resident_star_fact_ids:
            if fact_id in self.borrowed_star_fact_ids:
                raise PatternError(
                    f"{self.pattern_id}: {fact_id} vừa là sao tọa thủ vừa là sao mượn"
                )

    def to_dict(self) -> dict:
        return {
            "patternMatchId": self.pattern_match_id,
            "patternId": self.pattern_id,
            "patternVersion": self.pattern_version,
            "layerSignature": self.layer_signature,
            "requiredStars": list(self.required_stars),
            "actualStarFactIds": list(self.actual_star_fact_ids),
            "requiredGeometry": dict(self.required_geometry),
            "actualGeometry": dict(self.actual_geometry),
            "residentStarFactIds": list(self.resident_star_fact_ids),
            "borrowedStarFactIds": list(self.borrowed_star_fact_ids),
            "affectedPalaceRefs": [ref.to_dict() for ref in self.affected_palace_refs],
            "completeness": self.completeness,
            "missingRequirements": [dict(item) for item in self.missing_requirements],
            "factIds": list(self.fact_ids),
            "sourceIds": list(self.source_ids),
            "detectionRuleId": self.detection_rule_id,
            "detectionStatus": self.detection_status,
            "qualificationStatus": self.qualification_status,
        }


def _check_fact_families(pattern_id: str, fact_ids) -> None:
    """No completeness verdict may rest on a fact that grades, voids or transforms.

    ``void_position`` and ``transformation`` facts are exactly the Phase 3B ingredients, and a
    brightness grade travels inside a ``star_position`` fact's detail — which this module reads the
    id of and never the value of.
    """
    for fact_id in fact_ids:
        family = str(fact_id).split(":", 1)[0]
        if family not in ALLOWED_FACT_FAMILIES:
            raise PatternGeometryLeak(
                f"{pattern_id}: dữ kiện {fact_id!r} thuộc họ {family!r}. Phase 3A chỉ được dựa trên "
                f"{ALLOWED_FACT_FAMILIES} — độ sáng / Tuần Triệt / tứ hóa là phần định phẩm của 3B."
            )


# --- The set --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PatternRegistryManifest:
    """What the engine scanned for, and what it knowingly did not. Scope may not be hidden."""

    registry_id: str
    version: str
    supported_pattern_ids: tuple[str, ...]
    source_pending_pattern_ids: tuple[str, ...]
    unsupported_named_patterns: tuple[str, ...]

    @property
    def hash(self) -> str:
        payload = json.dumps(
            {
                "registryId": self.registry_id,
                "version": self.version,
                "supported": list(self.supported_pattern_ids),
                "sourcePending": list(self.source_pending_pattern_ids),
                "unsupported": list(self.unsupported_named_patterns),
                "definitions": [DEFINITIONS[p].to_dict() for p in self.supported_pattern_ids],
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def to_dict(self) -> dict:
        return {
            "registryId": self.registry_id,
            "version": self.version,
            "supportedPatternIds": list(self.supported_pattern_ids),
            "sourcePendingPatternIds": list(self.source_pending_pattern_ids),
            "unsupportedNamedPatterns": list(self.unsupported_named_patterns),
            "hash": self.hash,
        }


@dataclass(frozen=True)
class NatalPatternSet:
    """Every pattern match for one chart's natal board — the single source of truth for cách cục."""

    snapshot_id: str
    layer_signature: str
    pattern_matches: tuple[PatternMatch, ...]
    detection_version: str
    registry_coverage_status: str
    manifest: PatternRegistryManifest
    source_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        seen: set[str] = set()
        for match in self.pattern_matches:
            if match.pattern_id in seen:
                raise PatternError(
                    f"cách cục {match.pattern_id} có hai PatternMatch trên cùng một lá số — "
                    f"một cách nhiều cung vẫn chỉ được có một match"
                )
            seen.add(match.pattern_id)
            if match.layer_signature != self.layer_signature:
                raise PatternError(
                    f"{match.pattern_id}: match ở lớp {match.layer_signature} "
                    f"nằm trong bộ lớp {self.layer_signature}"
                )

    @property
    def by_id(self) -> dict[str, PatternMatch]:
        return {match.pattern_match_id: match for match in self.pattern_matches}

    def matches_for_branch(self, branch: int) -> tuple[PatternMatch, ...]:
        """Every match that names this cell among its affected palaces."""
        return tuple(
            match
            for match in self.pattern_matches
            if any(int(ref.branch_id) == int(branch) for ref in match.affected_palace_refs)
        )

    def to_dict(self) -> dict:
        return {
            "snapshotId": self.snapshot_id,
            "layerSignature": self.layer_signature,
            "detectionVersion": self.detection_version,
            "registryCoverageStatus": self.registry_coverage_status,
            "manifest": self.manifest.to_dict(),
            "patternMatches": [match.to_dict() for match in self.pattern_matches],
            "sourceIds": list(self.source_ids),
            "counts": {
                state: sum(1 for m in self.pattern_matches if m.completeness == state)
                for state in COMPLETENESS_STATES
            },
        }


# --- Geometry -------------------------------------------------------------------------------------


def trine_axes() -> tuple[tuple[int, ...], ...]:
    """The four Tử Vi palace trines, derived — not listed.

    Built from :func:`relations.trine_partners`, so if the palace trine ever changes this follows it.
    Deliberately **not** :func:`relations.formations`: that is the Bát Tự branch grouping, which
    answers a different question with the same Vietnamese words.
    """
    axes: set[tuple[int, ...]] = set()
    for branch in range(12):
        axes.add(tuple(sorted((branch, *relations.trine_partners(branch)))))
    return tuple(sorted(axes))


def trine_opposition_axes() -> tuple[tuple[int, ...], ...]:
    """Each trine plus its facing trine — the six cells a cung actually hội chiếu with."""
    axes: set[tuple[int, ...]] = set()
    for axis in trine_axes():
        axes.add(tuple(sorted(set(axis) | {relations.opposite(b) for b in axis})))
    return tuple(sorted(axes))


def _axis_id(kind: str, branches) -> str:
    return f"{kind}:" + "|".join(synthesis.BRANCH_CODES[b % 12] for b in sorted(branches))


def candidate_frames(definition: PatternDefinition) -> tuple[tuple[str, tuple[int, ...]], ...]:
    """The branch sets this definition could be satisfied in, as ``(axis_id, branches)``.

    A frame is always an explicit set of cells. There is no frame meaning "the whole chart", which
    is what stops "these stars exist somewhere" from ever reading as a cách.
    """
    geometry = definition.geometry_type
    if geometry == GEOM_PALACE_TRINE:
        return tuple((_axis_id("TRINE", axis), axis) for axis in trine_axes())
    if geometry == GEOM_PALACE_TRINE_WITH_OPPOSITION:
        return tuple((_axis_id("TRINE_OPP", axis), axis) for axis in trine_opposition_axes())
    if geometry == GEOM_SAME_PALACE:
        return tuple((_axis_id("PALACE", (b,)), (b,)) for b in range(12))
    if geometry == GEOM_OPPOSITION:
        return tuple(
            (_axis_id("OPPOSITION", (b, relations.opposite(b))), tuple(sorted((b, relations.opposite(b)))))
            for b in range(6)
        )
    if geometry == GEOM_FIXED_BRANCH:
        branches = tuple(sorted(definition.required_branches))
        return ((_axis_id("FIXED", branches), branches),)
    return ()


# --- The registry ---------------------------------------------------------------------------------

_SRC_STAR = canon.FACT_SOURCES[canon.FAMILY_STAR_POSITION]
_SRC_FLANK = canon.FACT_SOURCES[canon.FAMILY_FLANKED_BRANCH]
_SRC_PALACE = canon.FACT_SOURCES[canon.FAMILY_PALACE_MAPPING]

RULE_CHINH_TINH_GROUP = "RULE_PATTERN_CHINH_TINH_GROUP_v1"
RULE_SAME_PALACE_PAIR = "RULE_PATTERN_SAME_PALACE_PAIR_v1"
RULE_FIXED_BRANCH = "RULE_PATTERN_FIXED_BRANCH_v1"
RULE_FLANK_PATTERN = "RULE_PATTERN_FLANK_v1"
RULE_VCD_PATTERN = "RULE_PATTERN_VO_CHINH_DIEU_v1"


def _chinh_tinh_group(pattern_id: str, name_vi: str, stars: tuple[str, ...], note: str
                      ) -> PatternDefinition:
    return PatternDefinition(
        pattern_id=pattern_id,
        version="1.0",
        name_vi=name_vi,
        required_stars=stars,
        required_geometry={
            "type": GEOM_PALACE_TRINE_WITH_OPPOSITION,
            "geometryType": str(pc.PALACE_TAM_HOP),
            "members": "tam hợp + xung chiếu (6 cung), mọi trục trên bàn",
        },
        resident_star_requirement=RESIDENT_REQUIRED,
        borrowed_star_policy=BORROWED_DIAGNOSTIC,
        allowed_layers=(pc.LAYER_NATAL,),
        source_id=_SRC_STAR,
        authority=AUTHORITY_ENGINE_FORMALIZED,
        source_status=SOURCE_LOCKED,
        detection_rule_id=RULE_CHINH_TINH_GROUP,
        note=note,
    )


def _same_palace_pair(pattern_id: str, name_vi: str, stars: tuple[str, ...], note: str
                      ) -> PatternDefinition:
    return PatternDefinition(
        pattern_id=pattern_id,
        version="1.0",
        name_vi=name_vi,
        required_stars=stars,
        required_geometry={"type": GEOM_SAME_PALACE, "members": "cùng một cung"},
        resident_star_requirement=RESIDENT_REQUIRED,
        borrowed_star_policy=BORROWED_DIAGNOSTIC,
        allowed_layers=(pc.LAYER_NATAL,),
        source_id=_SRC_STAR,
        authority=AUTHORITY_ENGINE_FORMALIZED,
        source_status=SOURCE_LOCKED,
        detection_rule_id=RULE_SAME_PALACE_PAIR,
        note=note,
    )


def _flank(pattern_id: str, pair: str, stars: tuple[str, ...]) -> PatternDefinition:
    return PatternDefinition(
        pattern_id=pattern_id,
        version="1.0",
        name_vi=f"Giáp {canon.FLANK_LABELS_VI[pair]}",
        required_stars=stars,
        required_geometry={"type": GEOM_FLANK, "members": "hai cung liền kề giáp một cung"},
        resident_star_requirement=RESIDENT_REQUIRED,
        borrowed_star_policy=BORROWED_DIAGNOSTIC,
        allowed_layers=(pc.LAYER_NATAL,),
        source_id=_SRC_FLANK,
        authority=AUTHORITY_CANONICAL_FACT_LAYER,
        source_status=SOURCE_LOCKED,
        detection_rule_id=RULE_FLANK_PATTERN,
        flank_pair=pair,
        note="Đọc thẳng dữ kiện giáp chuẩn của Phase 2; không tính lại hình học giáp.",
    )


def _source_pending(pattern_id: str, name_vi: str, note: str,
                    stars: tuple[str, ...] = ()) -> PatternDefinition:
    return PatternDefinition(
        pattern_id=pattern_id,
        version="0.1",
        name_vi=name_vi,
        required_stars=stars,
        required_geometry={"type": GEOM_PALACE_TRINE_WITH_OPPOSITION, "members": "chưa khóa"},
        resident_star_requirement=RESIDENT_REQUIRED,
        borrowed_star_policy=BORROWED_DIAGNOSTIC,
        allowed_layers=(pc.LAYER_NATAL,),
        source_id="",
        authority=AUTHORITY_SOURCE_PENDING,
        source_status=SOURCE_PENDING,
        detection_rule_id="",
        note=note,
    )


#: Every definition the app knows about, supported or not. Ordered so the manifest hash is stable.
DEFINITION_LIST: tuple[PatternDefinition, ...] = (
    _chinh_tinh_group(
        "TU_PHU_VU_TUONG", "Tử Phủ Vũ Tướng",
        ("TU_VI", "THIEN_PHU", "VU_KHUC", "THIEN_TUONG"),
        "Bộ bốn chính tinh, hình thức hóa từ tuvi._CACH_CUC — cùng thành viên, nhưng hình học là "
        "trục tam hợp + xung chiếu của cả bàn thay vì chỉ trục của Mệnh.",
    ),
    _chinh_tinh_group(
        "SAT_PHA_THAM", "Sát Phá Tham",
        ("THAT_SAT", "PHA_QUAN", "THAM_LANG"),
        "Bộ ba chính tinh, hình thức hóa từ tuvi._CACH_CUC.",
    ),
    _chinh_tinh_group(
        "CO_NGUYET_DONG_LUONG", "Cơ Nguyệt Đồng Lương",
        ("THIEN_CO", "THAI_AM", "THIEN_DONG", "THIEN_LUONG"),
        "Bộ bốn chính tinh, hình thức hóa từ tuvi._CACH_CUC.",
    ),
    _same_palace_pair(
        "KHONG_KIEP_DONG_CUNG", "Không Kiếp đồng cung", ("DIA_KHONG", "DIA_KIEP"),
        "Hình thức hóa từ tuvi._sat_cach_cuc: hai sao cùng một chi trên bàn nguyên cục.",
    ),
    _same_palace_pair(
        "HOA_LINH_DONG_CUNG", "Hỏa Linh đồng cung", ("HOA_TINH", "LINH_TINH"),
        "Hình thức hóa từ tuvi._sat_cach_cuc: hai sao cùng một chi trên bàn nguyên cục.",
    ),
    PatternDefinition(
        pattern_id="MA_DAU_DOI_KIEM",
        version="1.0",
        name_vi="Mã đầu đới kiếm",
        required_stars=("KINH_DUONG",),
        required_geometry={"type": GEOM_FIXED_BRANCH, "members": "Kình Dương cư Ngọ"},
        resident_star_requirement=RESIDENT_REQUIRED,
        borrowed_star_policy=BORROWED_DIAGNOSTIC,
        allowed_layers=(pc.LAYER_NATAL,),
        source_id=_SRC_STAR,
        authority=AUTHORITY_ENGINE_FORMALIZED,
        source_status=SOURCE_LOCKED,
        detection_rule_id=RULE_FIXED_BRANCH,
        required_branches=(6,),
        note="Hình thức hóa từ tuvi._sat_cach_cuc, lớp nguyên cục. Chi Ngọ là điều kiện tồn tại.",
    ),
    _flank("GIAP_KINH_DA", "KINH_DA", ("KINH_DUONG", "DA_LA")),
    _flank("GIAP_KHONG_KIEP", "KHONG_KIEP", ("DIA_KHONG", "DIA_KIEP")),
    _flank("GIAP_HOA_LINH", "HOA_LINH", ("HOA_TINH", "LINH_TINH")),
    _flank("GIAP_TA_HUU", "TA_HUU", ("TA_PHU", "HUU_BAT")),
    _flank("GIAP_XUONG_KHUC", "XUONG_KHUC", ("VAN_XUONG", "VAN_KHUC")),
    _flank("GIAP_KHOI_VIET", "KHOI_VIET", ("THIEN_KHOI", "THIEN_VIET")),
    PatternDefinition(
        pattern_id="VO_CHINH_DIEU",
        version="1.0",
        name_vi="Vô chính diệu",
        required_stars=(),
        required_geometry={"type": GEOM_PALACE_STATE, "members": "cung không có chính tinh tọa thủ"},
        resident_star_requirement=RESIDENT_NOT_APPLICABLE,
        borrowed_star_policy=BORROWED_DIAGNOSTIC,
        allowed_layers=(pc.LAYER_NATAL,),
        source_id=_SRC_STAR,
        authority=AUTHORITY_CANONICAL_FACT_LAYER,
        source_status=SOURCE_LOCKED,
        detection_rule_id=RULE_VCD_PATTERN,
        note="Đọc thẳng dữ kiện vô chính diệu của Phase 2; không viết resolver thứ hai. "
             "Sao mượn được ghi làm chẩn đoán, không hoàn thành cách nào.",
    ),
    _source_pending(
        "CU_NHAT", "Cự Nhật",
        "Hai cách hiện thực trong app không đồng ý với nhau (bộ tam hợp của Mệnh so với cả bàn), "
        "và điều kiện vị trí cổ điển (Dần/Thân) chưa được khóa nguồn ở bất kỳ đâu trong registry.",
        ("CU_MON", "THAI_DUONG"),
    ),
    _source_pending(
        "NHAT_NGUYET", "Nhật Nguyệt",
        "Chỉ xuất hiện trong văn nói và trong bảng độ sáng; không có định nghĩa hình học nào trong "
        "registry để suy ra điều kiện tồn tại.",
        ("THAI_DUONG", "THAI_AM"),
    ),
    _source_pending(
        "PHU_TUONG", "Phủ Tướng",
        "Không có định nghĩa nào trong codebase lẫn registry. Suy từ tên cách là chính điều Phase 3A "
        "cấm.",
        ("THIEN_PHU", "THIEN_TUONG"),
    ),
    _source_pending(
        "LOC_QUYEN_KHOA", "Lộc Quyền Khoa",
        "Chưa khóa: cần nói rõ lớp nào, tọa thủ hay hội chiếu, hình học gì, và có bắt buộc đủ cả ba "
        "hay không. Ba hóa xuất hiện đâu đó trên bàn không phải là một cách.",
    ),
)

DEFINITIONS: dict[str, PatternDefinition] = {d.pattern_id: d for d in DEFINITION_LIST}
if len(DEFINITIONS) != len(DEFINITION_LIST):
    raise PatternError("registry cách cục có pattern_id trùng nhau")

#: Named cách the engine deliberately does not scan, and why. Published so scope is never implied.
UNSUPPORTED_NAMED_PATTERNS: tuple[str, ...] = (
    "Tử Phủ Vũ Tướng Liêm — tuvi._CHINH_TINH_FAMILIES quét cả bàn không ràng buộc hình học cung; "
    "'các sao đều xuất hiện đâu đó' không phải một cách và không được đưa vào registry.",
    "Kình Đà giáp (lớp lưu niên) — tuvi._sat_cach_cuc dựng cả lớp lưu; Phase 3A chỉ dựng NATAL, "
    "mỗi lớp phải có match riêng.",
    "Mã đầu đới kiếm (lớp lưu niên) — cùng lý do trên.",
)

REGISTRY_MANIFEST = PatternRegistryManifest(
    registry_id=REGISTRY_ID,
    version=REGISTRY_VERSION,
    supported_pattern_ids=tuple(d.pattern_id for d in DEFINITION_LIST if d.supported),
    source_pending_pattern_ids=tuple(d.pattern_id for d in DEFINITION_LIST if not d.supported),
    unsupported_named_patterns=UNSUPPORTED_NAMED_PATTERNS,
)


def registry_coverage_status() -> str:
    """``SOURCE_PENDING`` while any declared cách cannot be evaluated. Never rounded up."""
    if REGISTRY_MANIFEST.source_pending_pattern_ids:
        return COVERAGE_SOURCE_PENDING
    return COVERAGE_COMPLETE


# --- The engine -----------------------------------------------------------------------------------


class PatternEngine:
    """Scans one chart's natal board once, against the supported registry.

    Constructed from the :class:`~fate_reader.palace_context.NatalPalaceContextSet`, so it can only
    see what Phase 2 already decided: which star facts are resident, which are borrowed, which cells
    are flanked, which palaces are vô chính diệu. It has no access to the chart's star placement and
    therefore cannot develop a second opinion about it.
    """

    def __init__(self, context_set: pc.NatalPalaceContextSet, index: dict) -> None:
        self.context_set = context_set
        self.index = index
        self.layer_signature = context_set.layer_signature
        self.snapshot_id = context_set.snapshot_id
        if self.layer_signature != pc.LAYER_NATAL:
            raise PatternError(
                f"Phase 3A chỉ dựng cách cục lớp {pc.LAYER_NATAL}, nhận {self.layer_signature!r}"
            )
        self.by_branch: dict[int, pc.PalaceReadingContext] = {}
        for context in context_set.contexts_by_palace_id.values():
            branch = int(context.palace_ref.branch_id)
            if branch in self.by_branch:
                raise PatternError(f"hai cung cùng đứng trên chi {branch}")
            self.by_branch[branch] = context
        if len(self.by_branch) != 12:
            raise PatternError(f"bàn nguyên cục phải đủ 12 cung, có {len(self.by_branch)}")
        self.resident_codes = {b: self._codes(c.resident_star_fact_ids) for b, c in self.by_branch.items()}
        self.resident_ids = {
            b: {code: fid for fid, code in self._pairs(c.resident_star_fact_ids)}
            for b, c in self.by_branch.items()
        }
        self.borrowed_ids = {
            b: {code: fid for fid, code in self._pairs(
                tuple(f.star_fact_id for f in c.borrowed_star_facts))}
            for b, c in self.by_branch.items()
        }

    # -- fact reading ------------------------------------------------------------------------------

    def _pairs(self, fact_ids) -> tuple[tuple[str, str], ...]:
        """``(fact_id, star_code)`` for each id, read from the canonical index and nowhere else."""
        out: list[tuple[str, str]] = []
        for resolved, fact_id in zip(pc.resolve(fact_ids, self.index), fact_ids):
            if resolved.get("missing"):
                raise PatternError(f"dữ kiện sao không có trong snapshot hiện hành: {fact_id}")
            code = str((resolved.get("detail") or {}).get("starCode") or "")
            if not code:
                raise PatternError(f"dữ kiện sao không mang starCode: {fact_id}")
            out.append((fact_id, code))
        return tuple(out)

    def _codes(self, fact_ids) -> dict[str, str]:
        return {code: fid for fid, code in self._pairs(fact_ids)}

    def _ref(self, branch: int) -> pc.PalaceRef:
        return self.by_branch[int(branch)].palace_ref

    # -- detection ---------------------------------------------------------------------------------

    def scan(self) -> NatalPatternSet:
        matches: list[PatternMatch] = []
        source_ids: list[str] = []
        for definition in DEFINITION_LIST:
            if not definition.supported:
                continue
            if self.layer_signature not in definition.allowed_layers:
                continue
            match = self._detect(definition)
            matches.append(match)
            for source_id in match.source_ids:
                if source_id not in source_ids:
                    source_ids.append(source_id)
        return NatalPatternSet(
            snapshot_id=self.snapshot_id,
            layer_signature=self.layer_signature,
            pattern_matches=tuple(matches),
            detection_version=DETECTION_VERSION,
            registry_coverage_status=registry_coverage_status(),
            manifest=REGISTRY_MANIFEST,
            source_ids=tuple(source_ids),
        )

    def _detect(self, definition: PatternDefinition) -> PatternMatch:
        geometry = definition.geometry_type
        if geometry == GEOM_FLANK:
            return self._detect_flank(definition)
        if geometry == GEOM_PALACE_STATE:
            return self._detect_vcd(definition)
        return self._detect_star_frame(definition)

    def _match_id(self, definition: PatternDefinition) -> str:
        return (
            f"pattern_match:{self.snapshot_id}:{self.layer_signature}:{definition.pattern_id}"
        )

    def _absent(self, definition: PatternDefinition, reason: str, missing) -> PatternMatch:
        return PatternMatch(
            pattern_match_id=self._match_id(definition),
            pattern_id=definition.pattern_id,
            pattern_version=definition.version,
            layer_signature=self.layer_signature,
            required_stars=definition.required_stars,
            actual_star_fact_ids=(),
            required_geometry=dict(definition.required_geometry),
            actual_geometry={"type": definition.geometry_type, "axisId": "", "branchIds": [],
                             "note": reason},
            resident_star_fact_ids=(),
            borrowed_star_fact_ids=(),
            affected_palace_refs=(),
            completeness=ABSENT,
            missing_requirements=tuple(missing),
            fact_ids=(),
            source_ids=(definition.source_id,) if definition.source_id else (),
            detection_rule_id=definition.detection_rule_id,
        )

    def _detect_star_frame(self, definition: PatternDefinition) -> PatternMatch:
        """Same-palace, trine, trine+opposition and fixed-branch cách, on one shared rule.

        A required star counts only where it is **resident inside the frame**. Being resident
        elsewhere on the board does not count, and neither does being borrowed into the frame — that
        is the whole difference between a cách and a list of stars the chart happens to contain.
        """
        best: tuple | None = None
        for axis_id, branches in candidate_frames(definition):
            found: dict[str, str] = {}
            for branch in branches:
                for code in definition.required_stars:
                    if code in self.resident_ids.get(branch, {}) and code not in found:
                        found[code] = self.resident_ids[branch][code]
            score = len(found)
            if score == 0:
                continue
            if best is None or score > best[0]:
                best = (score, axis_id, branches, found)
        if best is None:
            missing = [
                {"kind": MISSING_STAR, "value": code,
                 "reason": "không có sao nào của cách tọa thủ trong bất kỳ khung hình học nào"}
                for code in definition.required_stars
            ]
            return self._absent(definition, "không có khung nào chứa sao của cách", missing)

        _, axis_id, branches, found = best
        missing = [
            {"kind": MISSING_STAR, "value": code,
             "reason": f"không tọa thủ trong khung {axis_id}"}
            for code in definition.required_stars
            if code not in found
        ]
        borrowed_here: dict[str, str] = {}
        for branch in branches:
            for code, fact_id in self.borrowed_ids.get(branch, {}).items():
                if code in definition.required_stars and code not in found:
                    borrowed_here.setdefault(code, fact_id)
        if borrowed_here and definition.borrowed_star_policy == BORROWED_DIAGNOSTIC:
            for code in sorted(borrowed_here):
                missing.append({
                    "kind": MISSING_RESIDENT, "value": code,
                    "reason": "chỉ có mặt như sao mượn; borrowed_star_policy=DIAGNOSTIC nên không "
                              "hoàn thành cách",
                })
        occupied = sorted(
            {branch for branch in branches
             for code in found
             if self.resident_ids.get(branch, {}).get(code) == found[code]}
        )
        resident_ids = tuple(found[code] for code in definition.required_stars if code in found)
        completeness = COMPLETE if not missing else PARTIAL
        return PatternMatch(
            pattern_match_id=self._match_id(definition),
            pattern_id=definition.pattern_id,
            pattern_version=definition.version,
            layer_signature=self.layer_signature,
            required_stars=definition.required_stars,
            actual_star_fact_ids=resident_ids,
            required_geometry=dict(definition.required_geometry),
            actual_geometry={
                "type": definition.geometry_type,
                "axisId": axis_id,
                "branchIds": list(branches),
                "branchCodes": [synthesis.BRANCH_CODES[b % 12] for b in branches],
                "starBranches": {
                    code: synthesis.BRANCH_CODES[b % 12]
                    for code in sorted(found)
                    for b in branches
                    if self.resident_ids.get(b, {}).get(code) == found[code]
                },
            },
            resident_star_fact_ids=resident_ids,
            borrowed_star_fact_ids=tuple(borrowed_here[c] for c in sorted(borrowed_here)),
            affected_palace_refs=tuple(self._ref(b) for b in occupied),
            completeness=completeness,
            missing_requirements=tuple(missing),
            fact_ids=resident_ids,
            source_ids=(definition.source_id,),
            detection_rule_id=definition.detection_rule_id,
        )

    def _detect_flank(self, definition: PatternDefinition) -> PatternMatch:
        """Giáp cách, read from Phase 2's flank facet — never recomputed from two star positions."""
        hits: list[tuple[int, tuple[str, ...]]] = []
        for branch, context in sorted(self.by_branch.items()):
            facet = context.flank_patterns
            if facet.status != pc.STATUS_PRESENT:
                continue
            if definition.flank_pair not in set(facet.detail.get("pairs") or ()):
                continue
            ids = tuple(
                fact_id for fact_id in facet.fact_ids
                if str((self.index.get(fact_id) or {}).get("subject") or "") == definition.flank_pair
            )
            if not ids:
                raise PatternError(
                    f"{definition.pattern_id}: cung {branch} khai có {definition.flank_pair} nhưng "
                    f"không mang dữ kiện giáp chuẩn nào"
                )
            hits.append((branch, ids))
        if not hits:
            missing = [{"kind": MISSING_GEOMETRY, "value": GEOM_FLANK,
                        "reason": f"không có dữ kiện giáp chuẩn {definition.flank_pair} nào trên bàn "
                                  f"nguyên cục"}]
            return self._absent(definition, "không có thế giáp chuẩn", missing)
        fact_ids = tuple(sorted({fid for _, ids in hits for fid in ids}))
        return PatternMatch(
            pattern_match_id=self._match_id(definition),
            pattern_id=definition.pattern_id,
            pattern_version=definition.version,
            layer_signature=self.layer_signature,
            required_stars=definition.required_stars,
            actual_star_fact_ids=(),
            required_geometry=dict(definition.required_geometry),
            actual_geometry={
                "type": GEOM_FLANK,
                "axisId": _axis_id("FLANK", [b for b, _ in hits]),
                "branchIds": [b for b, _ in hits],
                "branchCodes": [synthesis.BRANCH_CODES[b % 12] for b, _ in hits],
                "flankPair": definition.flank_pair,
                "flankFactIds": list(fact_ids),
            },
            resident_star_fact_ids=(),
            borrowed_star_fact_ids=(),
            affected_palace_refs=tuple(self._ref(b) for b, _ in hits),
            completeness=COMPLETE,
            missing_requirements=(),
            fact_ids=fact_ids,
            source_ids=(definition.source_id,),
            detection_rule_id=definition.detection_rule_id,
        )

    def _detect_vcd(self, definition: PatternDefinition) -> PatternMatch:
        """Vô chính diệu, read from Phase 2's borrowed-stars facet. One resolver, not two."""
        palaces: list[int] = []
        borrowed: list[str] = []
        for branch, context in sorted(self.by_branch.items()):
            if not context.borrowed_stars.detail.get("voChinhDieu"):
                continue
            palaces.append(branch)
            borrowed.extend(fact.star_fact_id for fact in context.borrowed_star_facts)
        if not palaces:
            missing = [{"kind": MISSING_GEOMETRY, "value": GEOM_PALACE_STATE,
                        "reason": "mọi cung trên bàn nguyên cục đều có chính tinh tọa thủ"}]
            return self._absent(definition, "không có cung vô chính diệu", missing)
        return PatternMatch(
            pattern_match_id=self._match_id(definition),
            pattern_id=definition.pattern_id,
            pattern_version=definition.version,
            layer_signature=self.layer_signature,
            required_stars=(),
            actual_star_fact_ids=(),
            required_geometry=dict(definition.required_geometry),
            actual_geometry={
                "type": GEOM_PALACE_STATE,
                "axisId": _axis_id("VCD", palaces),
                "branchIds": list(palaces),
                "branchCodes": [synthesis.BRANCH_CODES[b % 12] for b in palaces],
            },
            resident_star_fact_ids=(),
            borrowed_star_fact_ids=tuple(sorted(set(borrowed))),
            affected_palace_refs=tuple(self._ref(b) for b in palaces),
            completeness=COMPLETE,
            missing_requirements=(),
            fact_ids=tuple(sorted(set(borrowed))),
            source_ids=(definition.source_id,),
            detection_rule_id=definition.detection_rule_id,
        )


# --- Wiring the matches back onto the contexts ------------------------------------------------------


def _pattern_facet(context: pc.PalaceReadingContext, pattern_set: NatalPatternSet) -> pc.PalaceFacet:
    """This cung's ``pattern_matches`` facet, after the scan.

    ``ABSENT`` here means the **supported** registry was scanned and nothing referenced this cung —
    it is not a claim about Tử Vi. The facet carries ``registryCoverageStatus`` and the
    source-pending ids precisely so that the shorter reading cannot be taken.
    """
    branch = int(context.palace_ref.branch_id)
    related = pattern_set.matches_for_branch(branch)
    resident_codes = set()
    for fact_id in context.resident_star_fact_ids:
        subject = str(fact_id).split(":", 1)[-1].split("=", 1)[0]
        resident_codes.add(subject[5:] if subject.startswith("LUU_") else subject)
    pending_here = tuple(
        pattern_id
        for pattern_id in REGISTRY_MANIFEST.source_pending_pattern_ids
        if set(DEFINITIONS[pattern_id].required_stars) & resident_codes
    )
    detail = {
        "patternsChecked": True,
        "detectionVersion": pattern_set.detection_version,
        "registryId": REGISTRY_MANIFEST.registry_id,
        "registryVersion": REGISTRY_MANIFEST.version,
        "registryHash": REGISTRY_MANIFEST.hash,
        "registryCoverageStatus": pattern_set.registry_coverage_status,
        "patternMatchIds": [match.pattern_match_id for match in related],
        "patternIds": [match.pattern_id for match in related],
        "completeness": {match.pattern_id: match.completeness for match in related},
        "scannedPatternIds": list(REGISTRY_MANIFEST.supported_pattern_ids),
        "sourcePendingPatternIds": list(REGISTRY_MANIFEST.source_pending_pattern_ids),
        "relevantSourcePendingPatternIds": list(pending_here),
    }
    provenance = (
        pc.PROVENANCE_SOURCE_PENDING
        if pattern_set.registry_coverage_status == COVERAGE_SOURCE_PENDING
        else pc.PROVENANCE_LOCKED
    )
    if related:
        return pc.PalaceFacet(
            name="pattern_matches",
            status=pc.STATUS_PRESENT,
            fact_ids=tuple(sorted({fid for match in related for fid in match.fact_ids})),
            provenance=provenance,
            palace_refs=(context.palace_ref,),
            detail=detail,
        )
    if pending_here:
        return pc.PalaceFacet(
            name="pattern_matches",
            status=pc.STATUS_SOURCE_PENDING,
            provenance=provenance,
            palace_refs=(context.palace_ref,),
            detail={**detail,
                    "note": "Không khớp cách nào trong registry được hỗ trợ, nhưng cung này có sao "
                            "thuộc một định nghĩa chưa khóa nguồn."},
        )
    return pc.PalaceFacet(
        name="pattern_matches",
        status=pc.STATUS_ABSENT,
        provenance=provenance,
        palace_refs=(context.palace_ref,),
        detail={**detail,
                "note": "Đã quét toàn bộ registry được hỗ trợ và không khớp cách nào. Đây KHÔNG "
                        "phải là 'lá số không có cách cục nào'."},
    )


def with_pattern_matches(context_set: pc.NatalPalaceContextSet, pattern_set: NatalPatternSet
                         ) -> pc.NatalPalaceContextSet:
    """The same twelve contexts, now referencing chart-level matches by id.

    Returns a **new** set. Phase 2's builder is untouched, so its output still says
    ``NOT_EVALUATED`` — which stays the truth for anyone who only ran Phase 2 — and this is the
    value Phase 3A's consumers read.
    """
    if context_set.snapshot_id != pattern_set.snapshot_id:
        raise PatternError(
            f"bộ cách cục thuộc snapshot {pattern_set.snapshot_id} nhưng bàn cung thuộc "
            f"{context_set.snapshot_id}"
        )
    if context_set.layer_signature != pattern_set.layer_signature:
        raise PatternError(
            f"bộ cách cục ở lớp {pattern_set.layer_signature} nhưng bàn cung ở "
            f"{context_set.layer_signature}"
        )
    contexts: dict[str, pc.PalaceReadingContext] = {}
    for palace_id, context in context_set.contexts_by_palace_id.items():
        facet = _pattern_facet(context, pattern_set)
        checked = {
            "self_checked": context.completeness.self_checked,
            "tam_hop_checked": context.completeness.tam_hop_checked,
            "opposition_checked": context.completeness.opposition_checked,
            "adjacency_checked": context.completeness.adjacency_checked,
            "flank_checked": context.completeness.flank_checked,
            "transformations_checked": context.completeness.transformations_checked,
            "void_checked": context.completeness.void_checked,
            "borrowed_stars_checked": context.completeness.borrowed_stars_checked,
            "patterns_checked": facet.checked,
        }
        facets = [context.facet(name) for name in pc.FACET_NAMES if name != "pattern_matches"]
        facets.append(facet)
        completeness = pc.PalaceContextCompleteness(
            **checked,
            status=pc.overall_status(
                pc.PalaceContextCompleteness(**checked), [f.provenance for f in facets]
            ),
        )
        contexts[palace_id] = replace(
            context, pattern_matches=facet, completeness=completeness
        )
    return pc.NatalPalaceContextSet(
        snapshot_id=context_set.snapshot_id,
        layer_signature=context_set.layer_signature,
        contexts_by_palace_id=contexts,
    )


# --- Module-level entry points ----------------------------------------------------------------------


def natal_pattern_set(chart: dict, context_set: pc.NatalPalaceContextSet | None = None,
                      index: dict | None = None, snapshot_id: str = "") -> NatalPatternSet:
    """Every cách cục on one chart's natal board, scanned once."""
    if context_set is None:
        context_set = pc.natal_palace_contexts(chart, snapshot_id)
    if index is None:
        index = canon.canonical_facts(chart, None, all_periods=True)["index"]
    return PatternEngine(context_set, index).scan()


def natal_reading_model(chart: dict, snapshot_id: str = ""
                        ) -> tuple[pc.NatalPalaceContextSet, NatalPatternSet]:
    """Phase 3A's whole output: twelve contexts that reference one chart-level pattern set.

    This is the pair a Phase 3B consumer should ask for. Building them separately is allowed, but
    building them separately and then forgetting to join them is how a context is read while it
    still says ``NOT_EVALUATED``.
    """
    context_set = pc.natal_palace_contexts(chart, snapshot_id)
    index = canon.canonical_facts(chart, None, all_periods=True)["index"]
    pattern_set = PatternEngine(context_set, index).scan()
    return with_pattern_matches(context_set, pattern_set), pattern_set


def coverage(pattern_set: NatalPatternSet) -> dict:
    """Completeness coverage over one chart — what the Phase 3A acceptance report is built from."""
    by_state: dict[str, list[str]] = {state: [] for state in COMPLETENESS_STATES}
    for match in pattern_set.pattern_matches:
        by_state[match.completeness].append(match.pattern_id)
    scanned = {match.pattern_id for match in pattern_set.pattern_matches}
    return {
        "detectionVersion": pattern_set.detection_version,
        "registryCoverageStatus": pattern_set.registry_coverage_status,
        "registryHash": REGISTRY_MANIFEST.hash,
        "matchCount": len(pattern_set.pattern_matches),
        "byCompleteness": {state: sorted(ids) for state, ids in by_state.items()},
        "unscannedSupportedPatternIds": sorted(
            set(REGISTRY_MANIFEST.supported_pattern_ids) - scanned
        ),
        "sourcePendingPatternIds": list(REGISTRY_MANIFEST.source_pending_pattern_ids),
        "qualificationStatuses": sorted(
            {match.qualification_status for match in pattern_set.pattern_matches}
        ),
    }

# --- Phase 3A.5: the prose vocabulary these patterns own ---------------------------------------------
#
# Deliberately **not** a field on :class:`PatternDefinition`. The registry manifest hash is part of
# Phase 3A's accepted contract, and it is computed over the definitions' own serialisation; adding a
# field would move it and make an unrelated migration look like a doctrine change. These are prose
# facts about how a cách is *named*, not part of what it *is*.

#: Every phrase that ASSERTS a cách, per pattern id — including the spellings the legacy detectors and
#: the old narrative used, because those are the ones that actually appear in generated text.
#:
#: ``VO_CHINH_DIEU`` is deliberately absent. "Vô chính diệu" is a palace **state** the reading
#: describes constantly and correctly through Phase 2's borrow clause ("cung này không có chính tinh
#: nên mượn sao cung xung chiếu"), not a claim that a named cách is present. Protecting it would fail
#: every existing reading for saying something true and already licensed elsewhere.
ASSERTION_TERMS: dict[str, tuple[str, ...]] = {
    "TU_PHU_VU_TUONG": ("Tử Phủ Vũ Tướng",),
    "SAT_PHA_THAM": ("Sát Phá Tham",),
    "CO_NGUYET_DONG_LUONG": ("Cơ Nguyệt Đồng Lương",),
    "KHONG_KIEP_DONG_CUNG": ("Không Kiếp đồng cung",),
    "HOA_LINH_DONG_CUNG": ("Hỏa Linh đồng cung",),
    "MA_DAU_DOI_KIEM": ("Mã đầu đới kiếm",),
    "GIAP_KINH_DA": ("giáp Kình Đà", "Kình Đà giáp"),
    "GIAP_KHONG_KIEP": ("giáp Không Kiếp", "Không Kiếp giáp"),
    "GIAP_HOA_LINH": ("giáp Hỏa Linh", "Hỏa Linh giáp"),
    "GIAP_TA_HUU": ("giáp Tả Hữu", "Tả Hữu giáp"),
    "GIAP_XUONG_KHUC": ("giáp Xương Khúc", "Xương Khúc giáp"),
    "GIAP_KHOI_VIET": ("giáp Khôi Việt", "Khôi Việt giáp"),
    "CU_NHAT": ("Cự Nhật",),
    "NHAT_NGUYET": ("Nhật Nguyệt",),
    "PHU_TUONG": ("Phủ Tướng",),
    "LOC_QUYEN_KHOA": ("Lộc Quyền Khoa", "Lộc–Quyền–Khoa", "Lộc - Quyền - Khoa"),
}

#: Named cách the engine does not support at all, but whose names still must not be asserted — the
#: legacy whole-board family detector calls this one, and nothing licenses it.
UNSUPPORTED_ASSERTION_TERMS: tuple[str, ...] = ("Tử Phủ Vũ Tướng Liêm",)


def assertion_terms(pattern_id: str) -> tuple[str, ...]:
    """The phrases that assert one cách. Empty means the name is not a cách assertion (VCD)."""
    return ASSERTION_TERMS.get(pattern_id, ())


def all_assertion_terms() -> tuple[str, ...]:
    """Every phrase whose appearance in a reading claims that a cách cục is present.

    Longest first, so a matcher that consumes greedily cannot report "Cự Nhật" for a sentence that
    said "Tử Phủ Vũ Tướng Liêm".
    """
    terms = {term for pattern_id in DEFINITIONS for term in assertion_terms(pattern_id)}
    terms.update(UNSUPPORTED_ASSERTION_TERMS)
    return tuple(sorted(terms, key=lambda t: (-len(t), t)))


def pattern_id_for_term(term: str) -> str:
    """Which pattern a phrase asserts, or ``""`` for a named cách the registry does not support."""
    for pattern_id in DEFINITIONS:
        if term in assertion_terms(pattern_id):
            return pattern_id
    return ""


#: Words that turn "this structure is present" into "this structure is good/strong/ruined". Phase 3A.5
#: may not say any of them about a cách, because no qualification rule exists to license one — that is
#: the whole of Phase 3B. Kept as a list of plain words so the check is auditable by eye.
#:
#: Deliberately **not** here: ``quý``, ``phú``, ``vượng``, ``hãm``, ``suy``, ``cát``, ``hung``. Each is
#: a legitimate word of another layer — a thiên can, a brightness grade, a strength verdict — and each
#: would fire on text that says nothing about a cách at all. A guard that cries wolf on "năm Quý Mão"
#: gets switched off, and then it guards nothing.
QUALITY_TERMS: tuple[str, ...] = (
    "mạnh", "yếu", "đẹp", "xấu", "tốt", "kém", "hỏng", "giàu", "nghèo",
    "bị phá", "phá cách", "phá vỡ", "thành cách", "đắc cách", "hợp cách",
    "quyền lực", "thành công", "thất bại",
)

#: How far past a cách's name a quality word still counts as being said *about* it. Retained for
#: callers that want the old windowed behaviour; :func:`claims.pattern_quality_violations` scopes to
#: the sentence instead, because a window has to pick a number and the number is always wrong in one
#: direction — a verdict at the end of a long clause is still a verdict about the cách that opened it.
QUALITY_WINDOW = 60

#: What a legacy detector is allowed to be after the cut-over. Production reachability must be false
#: for all three; the difference is only how long each is expected to survive.
LEGACY_DIAGNOSTIC_ONLY = "LEGACY_DIAGNOSTIC_ONLY"
LEGACY_REGRESSION_COMPARISON_ONLY = "REGRESSION_COMPARISON_ONLY"
LEGACY_DEPRECATED_NO_PRODUCTION_CONSUMERS = "DEPRECATED_NO_PRODUCTION_CONSUMERS"
LEGACY_STATUSES = (
    LEGACY_DIAGNOSTIC_ONLY,
    LEGACY_REGRESSION_COMPARISON_ONLY,
    LEGACY_DEPRECATED_NO_PRODUCTION_CONSUMERS,
)
