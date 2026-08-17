"""Source Locking S2.5 — what these concepts actually *are*, before anything is corrected.

S2 asked who says the engine's cách cục are what it says they are, and the answer came back almost
uniformly negative: 10 ``ENGINE_SOURCE_MISMATCH``, 4 ``SOURCE_CONFLICT``, 2 ``SOURCE_NOT_FOUND``,
1 ``SOURCE_PENDING``, 0 ``VERIFIED``. A result that shape is not a citation problem. Page-locking
thirteen definitions that the sources do not support would have produced thirteen well-cited
mistakes.

So this module does not ask *"how do we source the patterns the app already has?"* It asks *"what
are these concepts supposed to be?"* and answers with an **ontology** — because the single thing
S2 found over and over is that the registry has one category, ``PatternDefinition``, doing the work
of at least six:

===========================  =========================================================
``NAMED_PATTERN``            a named doctrinal structure: exact stars, exact geometry,
                             exact conditions
``STAR_FAMILY``              stars with a real structural relationship whose mere
                             presence names nothing
``PALACE_STATE``             a property of a cung (no chính tinh), not a structure
``DESCRIPTIVE_CONFIGURATION``deterministic and worth reporting, but no source calls it
                             a cách
``FLANK_PATTERN``            a named structure where an exact pair flanks an exact
                             target
``TRANSFORMATION_PATTERN``   a pattern whose *definition* contains Lộc/Quyền/Khoa/Kỵ
``PATTERN_FAMILY``           an umbrella name over several distinct named patterns —
                             never detectable as one thing
===========================  =========================================================

Two of those categories are the whole finding. **Sát Phá Tham is a star family**: Vương Đình Chi
states the three *always* meet in tam hợp, so a detector for them fires on every chart and carries
no information. **Vô chính diệu is a palace state that also has a named form**: the classical text
says 命無正曜 — about Mệnh — while the engine flags all twelve cung under one id. Neither is a
citation problem, and neither would have been fixed by finding a better book.

**Nothing here is executed by the engine.** No production module imports this one; a lint in
``check_fate_reader.py`` enforces that, because a shadow evaluator that can reach production is not a
shadow. The V2 registry is a *draft*, the migration map is a *proposal*, and
:func:`shadow_evaluate` exists only to measure what a proposal would cost. S2.6 is where anything
changes, and only after the decisions in :data:`PRODUCT_DECISIONS` come back approved.

One rule shapes every entry here: **one PatternDefinition, one doctrinal variant.** Where sources
disagree the answer is two variants with two schools, never a union — a definition reading "X or Y"
is one that no school teaches and no reader can check.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from . import pattern_sources as ps, patterns as pt, sources as src

DESIGN_ID = "FR_PATTERN_ONTOLOGY_S25"
DESIGN_VERSION = "1.0"
DESIGN_TRACK = "SOURCE_LOCKING_S2.5"
#: Draft only. The shipped registry stays FR_PATTERN_REGISTRY@1.0 and its hash is pinned in tests.
REGISTRY_V2_ID = "FR_PATTERN_REGISTRY@2.0-DRAFT"


# --- Ontology -------------------------------------------------------------------------------------

NAMED_PATTERN = "NAMED_PATTERN"
STAR_FAMILY = "STAR_FAMILY"
PALACE_STATE = "PALACE_STATE"
DESCRIPTIVE_CONFIGURATION = "DESCRIPTIVE_CONFIGURATION"
FLANK_PATTERN = "FLANK_PATTERN"
TRANSFORMATION_PATTERN = "TRANSFORMATION_PATTERN"
PATTERN_FAMILY = "PATTERN_FAMILY"

ONTOLOGY_TYPES = (
    NAMED_PATTERN,
    STAR_FAMILY,
    PALACE_STATE,
    DESCRIPTIVE_CONFIGURATION,
    FLANK_PATTERN,
    TRANSFORMATION_PATTERN,
    PATTERN_FAMILY,
)

#: The contract each category signs. Written out because "which of these is it?" is answerable only
#: if the categories say what they oblige — an ontology whose types are vibes is a rename.
ONTOLOGY_CONTRACTS: dict[str, dict] = {
    NAMED_PATTERN: {
        "definition": (
            "Một cấu trúc CÓ TÊN trong doctrine, với bộ sao chính xác, hình học chính xác và điều "
            "kiện vị trí chính xác."
        ),
        "requires": ("named_in_source", "exact_stars", "exact_geometry", "school"),
        "mayBeAsserted": "Có thể gọi tên trong bản luận khi COMPLETE (định phẩm vẫn là Phase 3B).",
        "test": "Nguồn có gọi cấu trúc này bằng một cái TÊN không? Nếu không, đây không phải mục này.",
    },
    STAR_FAMILY: {
        "definition": (
            "Một nhóm sao có quan hệ cấu trúc thật, nhưng sự tồn tại của chúng KHÔNG tự tạo thành "
            "một cách cục có tên."
        ),
        "requires": ("members", "structural_relation"),
        "mayBeAsserted": "Mô tả được, không được gọi là 'cách'.",
        "test": (
            "Nếu các sao luôn ở quan hệ đó theo cấu tạo của hệ sao, thì phát hiện nó không mang "
            "thông tin — đó là dấu hiệu của star family, không phải cách cục."
        ),
    },
    PALACE_STATE: {
        "definition": "Một thuộc tính của MỘT CUNG, ví dụ cung không có chính tinh tọa thủ.",
        "requires": ("palace_scope",),
        "mayBeAsserted": "Nêu như trạng thái của cung đó, không như một cách cục.",
        "test": "Nó nói về một cung, hay về một cấu trúc trải trên nhiều cung?",
    },
    DESCRIPTIVE_CONFIGURATION: {
        "definition": (
            "Một cấu hình xác định được bằng thuật toán và đáng ghi nhận, nhưng CHƯA có nguồn nào "
            "gọi tên nó là một cách cục."
        ),
        "requires": ("deterministic_geometry",),
        "mayBeAsserted": "Mô tả sự kiện hình học; không được đặt tên cách.",
        "test": "Có tên trong sách không? Không → mục này, chứ không phải NAMED_PATTERN.",
    },
    FLANK_PATTERN: {
        "definition": (
            "Một cấu trúc có tên trong đó một CẶP sao chính xác nằm ở hai cung liền kề hai bên một "
            "CUNG ĐÍCH chính xác."
        ),
        "requires": ("exact_pair", "exact_target_palace", "adjacency"),
        "mayBeAsserted": "Như NAMED_PATTERN.",
        "test": (
            "Nguồn có nêu cung đích không? 'Giáp bất kỳ cung nào' là hình học, không phải cách có tên."
        ),
    },
    TRANSFORMATION_PATTERN: {
        "definition": "Một cách mà Hóa Lộc/Quyền/Khoa/Kỵ là THÀNH PHẦN ĐỊNH NGHĨA, không phải màu sắc.",
        "requires": ("required_transformations", "tu_hoa_school", "target_palace"),
        "mayBeAsserted": "Như NAMED_PATTERN, nhưng phải khai bảng tứ hóa đang chạy.",
        "test": (
            "Bỏ tứ hóa ra thì định nghĩa còn đứng được không? Nếu không, nó thuộc mục này — và Phase "
            "3A hiện CẤM tứ hóa tham gia phán định tồn tại, nên đây là quyết định kiến trúc."
        ),
    },
    PATTERN_FAMILY: {
        "definition": "Một cái ô che nhiều cách có tên khác nhau. KHÔNG BAO GIỜ được detect như một cách.",
        "requires": ("children",),
        "mayBeAsserted": "Chỉ như một nhãn phân loại; không có PatternMatch.",
        "test": "Cái tên này ứng với mấy hình học khác nhau? Nhiều hơn một → mục này.",
    },
}

#: Doctrinal variant lines. The app is a declared Vietnamese hybrid, so all three exist and none is
#: the default: which one a definition follows must be written on the definition.
VARIANT_CLASSICAL = "CLASSICAL_VARIANT"
VARIANT_VIETNAMESE = "VIETNAMESE_VARIANT"
VARIANT_ZHONGZHOU = "ZHONGZHOU_VARIANT"
VARIANTS = (VARIANT_CLASSICAL, VARIANT_VIETNAMESE, VARIANT_ZHONGZHOU)

VARIANT_SCHOOLS = {
    VARIANT_CLASSICAL: "Tam Hợp phái (三合派) — 紫微斗數全書",
    VARIANT_VIETNAMESE: "Việt Nam — Vân Đằng Thái Thứ Lang",
    VARIANT_ZHONGZHOU: "Trung Châu phái (中州派) — Vương Đình Chi",
}

# --- Decisions ------------------------------------------------------------------------------------

ACTION_KEEP = "KEEP"
ACTION_RECLASSIFY = "RECLASSIFY"
ACTION_SPLIT = "SPLIT"
ACTION_RENAME = "RENAME"
ACTION_DEPRECATE = "DEPRECATE"
ACTION_RETIRE = "RETIRE"
ACTIONS = (ACTION_KEEP, ACTION_RECLASSIFY, ACTION_SPLIT, ACTION_RENAME, ACTION_DEPRECATE,
           ACTION_RETIRE)

DECISION_READY = "READY_FOR_APPROVAL"
DECISION_PRODUCT = "PRODUCT_DECISION_REQUIRED"
DECISION_SOURCE_PENDING = "SOURCE_PENDING"
DECISION_SOURCE_CONFLICT = "SOURCE_CONFLICT"
DECISION_RETIRE = "RETIRE_RECOMMENDED"
DECISION_STATES = (DECISION_READY, DECISION_PRODUCT, DECISION_SOURCE_PENDING,
                   DECISION_SOURCE_CONFLICT, DECISION_RETIRE)

CONFIDENCE_HIGH = "HIGH"
CONFIDENCE_MEDIUM = "MEDIUM"
CONFIDENCE_LOW = "LOW"
CONFIDENCE_NONE = "NO_RECOMMENDATION"
CONFIDENCES = (CONFIDENCE_HIGH, CONFIDENCE_MEDIUM, CONFIDENCE_LOW, CONFIDENCE_NONE)


class OntologyError(ValueError):
    """A decision or a draft entry that does not hold together."""


@dataclass(frozen=True)
class ConceptDecision:
    """What one existing concept actually is, and what should happen to it.

    Every concept in the shipped registry gets exactly one of these, including the ones the answer
    is "keep" for. A concept with no decision is the silence this track exists to remove.
    """

    concept_id: str
    ontology_type: str
    action: str
    new_pattern_ids: tuple[str, ...]
    rationale: str
    source_basis: str
    decision_status: str
    requires_product_decision: bool = False
    semantic_change: str = ""
    expected_match_impact: str = ""
    expected_narrative_impact: str = ""

    def __post_init__(self) -> None:
        if self.ontology_type not in ONTOLOGY_TYPES:
            raise OntologyError(f"{self.concept_id}: ontology_type không hợp lệ {self.ontology_type!r}")
        if self.action not in ACTIONS:
            raise OntologyError(f"{self.concept_id}: action không hợp lệ {self.action!r}")
        if self.decision_status not in DECISION_STATES:
            raise OntologyError(f"{self.concept_id}: decision_status không hợp lệ")
        if self.concept_id not in pt.DEFINITIONS:
            raise OntologyError(f"{self.concept_id}: không có trong registry V1")
        if self.action in (ACTION_SPLIT, ACTION_RENAME, ACTION_RECLASSIFY) and not self.new_pattern_ids:
            raise OntologyError(f"{self.concept_id}: {self.action} phải nêu id mới")
        if not self.rationale.strip() or not self.source_basis.strip():
            raise OntologyError(f"{self.concept_id}: quyết định phải nêu lý do và cơ sở nguồn")

    def to_dict(self) -> dict:
        return {
            "conceptId": self.concept_id,
            "nameVi": pt.DEFINITIONS[self.concept_id].name_vi,
            "v1Supported": pt.DEFINITIONS[self.concept_id].supported,
            "v1SourceStatus": ps.AUDITS[self.concept_id].status(),
            "ontologyType": self.ontology_type,
            "action": self.action,
            "newPatternIds": list(self.new_pattern_ids),
            "rationale": self.rationale,
            "sourceBasis": self.source_basis,
            "decisionStatus": self.decision_status,
            "requiresProductDecision": self.requires_product_decision,
            "semanticChange": self.semantic_change,
            "expectedMatchImpact": self.expected_match_impact,
            "expectedNarrativeImpact": self.expected_narrative_impact,
        }


# --- The V2 draft ---------------------------------------------------------------------------------

#: How a proposed definition would be *simulated* against the corpus. Deliberately a tiny vocabulary:
#: a shadow evaluator rich enough to express anything is a second engine, and a second engine is the
#: thing this repository refuses hardest.
SHADOW_NONE = ""                                   # identical to V1 — nothing to simulate
SHADOW_RETIRE = "RETIRE"                           # no longer a pattern at all
SHADOW_TARGET_MENH = "TARGET_PALACE_MENH"          # V1 match, but the target must be Mệnh
SHADOW_MENH_BRANCH = "MENH_BRANCH_IN"              # V1 match, but Mệnh must sit on one of the branches
SHADOW_NOT_EVALUABLE = "NOT_EVALUABLE"             # needs inputs the V1 match does not carry
SHADOW_RULES = (SHADOW_NONE, SHADOW_RETIRE, SHADOW_TARGET_MENH, SHADOW_MENH_BRANCH,
                SHADOW_NOT_EVALUABLE)


@dataclass(frozen=True)
class PatternDefinitionVariant:
    """One proposed V2 entry: **one** doctrinal variant of one concept, never a union of schools."""

    pattern_id: str
    variant_id: str
    ontology_type: str
    display_name_vi: str
    display_name_zh: str = ""
    required_stars: tuple[str, ...] = ()
    required_transformations: tuple[str, ...] = ()
    geometry: str = ""
    target_palace_constraints: tuple[str, ...] = ()
    branch_constraints: tuple[str, ...] = ()
    resident_policy: str = pt.RESIDENT_REQUIRED
    borrowed_policy: str = pt.BORROWED_DIAGNOSTIC
    layer_scope: tuple[str, ...] = ("NATAL",)
    school: str = ""
    source_ids: tuple[str, ...] = ()
    authority: str = ""
    source_status: str = ps.DEF_SOURCE_PENDING
    migration_from_v1: str = ""
    decision_status: str = DECISION_SOURCE_PENDING
    shadow_rule: str = SHADOW_NONE
    shadow_branches: tuple[int, ...] = ()
    expressible_today: bool = True
    blocking_prerequisite: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        if self.ontology_type not in ONTOLOGY_TYPES:
            raise OntologyError(f"{self.pattern_id}: ontology_type không hợp lệ")
        if self.decision_status not in DECISION_STATES:
            raise OntologyError(f"{self.pattern_id}: decision_status không hợp lệ")
        if self.shadow_rule not in SHADOW_RULES:
            raise OntologyError(f"{self.pattern_id}: shadow_rule không hợp lệ {self.shadow_rule!r}")
        if self.ontology_type != PATTERN_FAMILY and self.variant_id not in VARIANTS:
            raise OntologyError(
                f"{self.pattern_id}: mọi định nghĩa phải khai một variant doctrine ({VARIANTS})"
            )
        if self.ontology_type != PATTERN_FAMILY and not self.school:
            raise OntologyError(f"{self.pattern_id}: phải khai trường phái")
        if self.required_transformations and self.ontology_type != TRANSFORMATION_PATTERN:
            raise OntologyError(
                f"{self.pattern_id}: định nghĩa dùng tứ hóa thì phải là TRANSFORMATION_PATTERN"
            )
        if self.shadow_rule == SHADOW_MENH_BRANCH and not self.shadow_branches:
            raise OntologyError(f"{self.pattern_id}: MENH_BRANCH_IN phải nêu chi")
        if not self.expressible_today and not self.blocking_prerequisite:
            raise OntologyError(f"{self.pattern_id}: không dựng được thì phải nói thiếu gì")

    def to_dict(self) -> dict:
        return {
            "patternId": self.pattern_id,
            "variantId": self.variant_id,
            "ontologyType": self.ontology_type,
            "displayNameVi": self.display_name_vi,
            "displayNameZh": self.display_name_zh,
            "requiredStars": list(self.required_stars),
            "requiredTransformations": list(self.required_transformations),
            "geometry": self.geometry,
            "targetPalaceConstraints": list(self.target_palace_constraints),
            "branchConstraints": list(self.branch_constraints),
            "residentPolicy": self.resident_policy,
            "borrowedPolicy": self.borrowed_policy,
            "layerScope": list(self.layer_scope),
            "school": self.school,
            "sourceIds": list(self.source_ids),
            "authority": self.authority,
            "sourceStatus": self.source_status,
            "migrationFromV1": self.migration_from_v1,
            "decisionStatus": self.decision_status,
            "shadowRule": self.shadow_rule,
            "shadowBranches": list(self.shadow_branches),
            "expressibleToday": self.expressible_today,
            "blockingPrerequisite": self.blocking_prerequisite,
            "note": self.note,
        }


@dataclass(frozen=True)
class PatternMigrationDecision:
    """V1 id → V2 ids, with what it costs. One per V1 concept, and the mapping must be total."""

    old_pattern_id: str
    action: str
    new_pattern_ids: tuple[str, ...]
    semantic_change: str
    expected_match_impact: str
    expected_narrative_impact: str
    source_basis: str
    requires_product_decision: bool

    def __post_init__(self) -> None:
        if self.action not in ACTIONS:
            raise OntologyError(f"{self.old_pattern_id}: action không hợp lệ")
        if self.old_pattern_id not in pt.DEFINITIONS:
            raise OntologyError(f"{self.old_pattern_id}: không có trong registry V1")

    def to_dict(self) -> dict:
        return {
            "oldPatternId": self.old_pattern_id,
            "action": self.action,
            "newPatternIds": list(self.new_pattern_ids),
            "semanticChange": self.semantic_change,
            "expectedMatchImpact": self.expected_match_impact,
            "expectedNarrativeImpact": self.expected_narrative_impact,
            "sourceBasis": self.source_basis,
            "requiresProductDecision": self.requires_product_decision,
        }


@dataclass(frozen=True)
class ProductDecision:
    """A question only the owner can settle — with a recommendation, because "you decide" is not one."""

    decision_id: str
    question: str
    options: tuple[str, ...]
    evidence_for_each_option: tuple[str, ...]
    recommended_option: str
    recommendation_reason: str
    confidence: str
    consequences: str
    requires_user_approval: bool = True

    def __post_init__(self) -> None:
        if self.confidence not in CONFIDENCES:
            raise OntologyError(f"{self.decision_id}: confidence không hợp lệ")
        if len(self.options) != len(self.evidence_for_each_option):
            raise OntologyError(f"{self.decision_id}: mỗi lựa chọn phải có bằng chứng riêng")
        if self.confidence == CONFIDENCE_NONE:
            if self.recommended_option:
                raise OntologyError(f"{self.decision_id}: NO_RECOMMENDATION thì không được chọn sẵn")
        elif self.recommended_option not in self.options:
            raise OntologyError(f"{self.decision_id}: khuyến nghị phải là một trong các lựa chọn")

    def to_dict(self) -> dict:
        return {
            "decisionId": self.decision_id,
            "question": self.question,
            "options": list(self.options),
            "evidenceForEachOption": list(self.evidence_for_each_option),
            "recommendedOption": self.recommended_option,
            "recommendationReason": self.recommendation_reason,
            "confidence": self.confidence,
            "consequences": self.consequences,
            "requiresUserApproval": self.requires_user_approval,
        }


# --- Star expressibility --------------------------------------------------------------------------


def star_code(name_vi: str) -> str:
    """The canonical code for a star name, or ``""`` when the fact layer does not carry it."""
    for code, name in pt.canon.ALL_STAR_NAMES.items():
        if name == name_vi:
            return code
    return ""


def expressibility(names: tuple[str, ...]) -> dict:
    """Which of these stars the **canonical fact layer** knows — the real buildability question.

    This corrected a claim S2 made. S2 said the Trung Châu 貴星夾命 variant is unbuildable because the
    app "does not compute 恩光/天貴". It does: ``tuvi.py`` places Ân Quang and Thiên Quý, and they
    appear on the chart as phụ tinh. What is true is narrower and far more fixable — they are not in
    :data:`fate_reader.canon.ALL_STAR_CODES`, so no ``PatternDefinition`` may name them. "Impossible"
    and "one table entry short" are different answers to a product question.
    """
    known = {name: star_code(name) for name in names}
    missing = [name for name, code in known.items() if not code]
    return {
        "stars": known,
        "missingFromCanonicalRegistry": missing,
        "expressible": not missing,
    }


# --- Shadow evaluation ----------------------------------------------------------------------------

TRANSITION_UNCHANGED = "UNCHANGED"
TRANSITION_COMPLETE_TO_PARTIAL = "COMPLETE_TO_PARTIAL"
TRANSITION_COMPLETE_TO_ABSENT = "COMPLETE_TO_ABSENT"
TRANSITION_PARTIAL_TO_COMPLETE = "PARTIAL_TO_COMPLETE"
TRANSITION_NEW_MATCH = "NEW_MATCH"
TRANSITION_RETIRED = "RETIRED"
TRANSITION_NOT_EVALUATED = "NOT_EVALUATED"
TRANSITIONS = (
    TRANSITION_UNCHANGED,
    TRANSITION_COMPLETE_TO_PARTIAL,
    TRANSITION_COMPLETE_TO_ABSENT,
    TRANSITION_PARTIAL_TO_COMPLETE,
    TRANSITION_NEW_MATCH,
    TRANSITION_RETIRED,
    TRANSITION_NOT_EVALUATED,
)


def menh_branch(chart: dict) -> int | None:
    """The branch the natal Mệnh sits on — the anchor almost every proposed V2 definition needs."""
    for palace in (chart or {}).get("palaces") or []:
        if str(palace.get("name") or "") == "Mệnh":
            try:
                return int(palace["branch"])
            except (KeyError, TypeError, ValueError):
                return None
    return None


def _transition(before: str, after: str | None) -> str:
    if after is None:
        return TRANSITION_NOT_EVALUATED
    if after == "RETIRED":
        return TRANSITION_RETIRED
    if before == after:
        return TRANSITION_UNCHANGED
    if before == pt.COMPLETE and after == pt.PARTIAL:
        return TRANSITION_COMPLETE_TO_PARTIAL
    if before == pt.COMPLETE and after == pt.ABSENT:
        return TRANSITION_COMPLETE_TO_ABSENT
    if before == pt.PARTIAL and after == pt.COMPLETE:
        return TRANSITION_PARTIAL_TO_COMPLETE
    if before == pt.ABSENT and after in (pt.COMPLETE, pt.PARTIAL):
        return TRANSITION_NEW_MATCH
    return TRANSITION_UNCHANGED


def shadow_evaluate(chart: dict, pattern_set) -> list[dict]:
    """Simulate the proposed V2 entries against one chart's **existing** V1 matches.

    Read-only in every direction: it takes the production ``NatalPatternSet`` as input, never
    constructs one, never writes one back, and returns plain dicts for the audit package. It exists
    to answer "what would this cost?", which is the one question a design phase may ask of the
    corpus — and §14 is emphatic that the corpus may not be used to *choose* a definition.
    """
    matches = {m.pattern_id: m for m in pattern_set.pattern_matches}
    branch = menh_branch(chart)
    rows: list[dict] = []
    for entry in V2_DRAFT:
        if not entry.migration_from_v1:
            continue
        v1 = matches.get(entry.migration_from_v1)
        before = v1.completeness if v1 is not None else pt.ABSENT
        after: str | None
        detail = ""
        if entry.shadow_rule == SHADOW_RETIRE:
            after = "RETIRED"
            detail = "không còn là cách cục trong V2"
        elif entry.shadow_rule == SHADOW_NOT_EVALUABLE:
            after = None
            detail = entry.blocking_prerequisite or "cần dữ kiện mà PatternMatch V1 không mang"
        elif v1 is None:
            after = None
            detail = "không có PatternMatch V1 tương ứng"
        elif entry.shadow_rule == SHADOW_TARGET_MENH:
            if branch is None:
                after, detail = None, "không xác định được chi của Mệnh"
            else:
                hit = any(int(ref.branch_id) == branch for ref in v1.affected_palace_refs)
                after = before if hit else pt.ABSENT
                detail = ("cung bị giáp/đánh dấu là Mệnh" if hit
                          else "cấu trúc có thật nhưng cung đích không phải Mệnh")
        elif entry.shadow_rule == SHADOW_MENH_BRANCH:
            if branch is None:
                after, detail = None, "không xác định được chi của Mệnh"
            else:
                hit = branch in entry.shadow_branches
                after = before if hit else pt.ABSENT
                detail = (f"Mệnh tại chi {branch} — thỏa điều kiện" if hit
                          else f"Mệnh tại chi {branch}, ngoài điều kiện {list(entry.shadow_branches)}")
        else:
            after = before
            detail = "định nghĩa không đổi phần dò tìm"
        rows.append({
            "patternIdV2": entry.pattern_id,
            "variantId": entry.variant_id,
            "migrationFromV1": entry.migration_from_v1,
            "v1Completeness": before,
            "v2Completeness": after or "",
            "transition": _transition(before, after),
            "detail": detail,
            "decisionStatus": entry.decision_status,
        })
    return rows


# --- Assembly -------------------------------------------------------------------------------------

CONCEPT_DECISIONS: dict[str, ConceptDecision] = {}
V2_DRAFT: tuple[PatternDefinitionVariant, ...] = ()
MIGRATIONS: dict[str, PatternMigrationDecision] = {}
PRODUCT_DECISIONS: tuple[ProductDecision, ...] = ()
EDITION_DECISION: dict = {}
SCHOOL_POLICY: dict = {}
SOURCE_GAPS: tuple[dict, ...] = ()


def register(decisions, draft, migrations, product_decisions, edition, school_policy,
             source_gaps) -> None:
    """Install the design. Called once, at import of the records module."""
    global V2_DRAFT, PRODUCT_DECISIONS, EDITION_DECISION, SCHOOL_POLICY, SOURCE_GAPS
    CONCEPT_DECISIONS.clear()
    for decision in decisions:
        if decision.concept_id in CONCEPT_DECISIONS:
            raise OntologyError(f"{decision.concept_id} có hai quyết định")
        CONCEPT_DECISIONS[decision.concept_id] = decision
    MIGRATIONS.clear()
    for migration in migrations:
        if migration.old_pattern_id in MIGRATIONS:
            raise OntologyError(f"{migration.old_pattern_id} có hai bản ghi migration")
        MIGRATIONS[migration.old_pattern_id] = migration
    V2_DRAFT = tuple(draft)
    PRODUCT_DECISIONS = tuple(product_decisions)
    EDITION_DECISION = dict(edition)
    SCHOOL_POLICY = dict(school_policy)
    SOURCE_GAPS = tuple(source_gaps)


def v1_concept_ids() -> tuple[str, ...]:
    return tuple(d.pattern_id for d in pt.DEFINITION_LIST)


def missing_decisions() -> tuple[str, ...]:
    return tuple(c for c in v1_concept_ids() if c not in CONCEPT_DECISIONS)


def missing_migrations() -> tuple[str, ...]:
    return tuple(c for c in v1_concept_ids() if c not in MIGRATIONS)


def by_ontology() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {kind: [] for kind in ONTOLOGY_TYPES}
    for concept_id in v1_concept_ids():
        out[CONCEPT_DECISIONS[concept_id].ontology_type].append(concept_id)
    return out


def action_counts() -> dict[str, int]:
    counts = {action: 0 for action in ACTIONS}
    for concept_id in v1_concept_ids():
        counts[CONCEPT_DECISIONS[concept_id].action] += 1
    return counts


def summary() -> dict:
    return {
        "designId": DESIGN_ID,
        "designVersion": DESIGN_VERSION,
        "track": DESIGN_TRACK,
        "registryV1": f"{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}",
        "registryV1Hash": pt.REGISTRY_MANIFEST.hash,
        "registryV2Draft": REGISTRY_V2_ID,
        "conceptCount": len(v1_concept_ids()),
        "byOntology": by_ontology(),
        "actionCounts": action_counts(),
        "v2EntryCount": len(V2_DRAFT),
        "v2ByDecisionStatus": {
            state: sum(1 for e in V2_DRAFT if e.decision_status == state) for state in DECISION_STATES
        },
        "productDecisionCount": len(PRODUCT_DECISIONS),
        "noRecommendationCount": sum(1 for d in PRODUCT_DECISIONS
                                     if d.confidence == CONFIDENCE_NONE),
        "editionRecommendation": EDITION_DECISION.get("recommendation"),
    }


def design_hash() -> str:
    payload = json.dumps(
        {
            "decisions": [CONCEPT_DECISIONS[c].to_dict() for c in v1_concept_ids()],
            "draft": [e.to_dict() for e in V2_DRAFT],
            "migrations": [MIGRATIONS[c].to_dict() for c in v1_concept_ids()],
            "productDecisions": [d.to_dict() for d in PRODUCT_DECISIONS],
            "edition": EDITION_DECISION,
        },
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


from . import pattern_ontology_records as _records  # noqa: E402,F401  (installs the design)
