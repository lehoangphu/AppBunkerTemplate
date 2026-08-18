"""Phase 3D — the deterministic Relevance Engine.

One question, asked once, with no model anywhere near it:

    "Of everything this chart canonically *is*, which parts does **this section** read from?"

That is a **selection** question, and the whole of this module exists to keep it from quietly
becoming an **interpretation** question. The two look alike from a distance — both end in a shorter
list than they started with — and the difference only shows up in what the shortening was allowed to
consult. Phase 3D may consult **structure**: which cung a section reads, which cells are that cung's
trine, which layer a fact belongs to, which period it is scoped to, which Bát Tự domain a topic
declares. It may **not** consult anything that says whether a fact is *good*, *strong*, *lucky* or
*important* — brightness, tứ hóa polarity, cát/sát, Tuần–Triệt, qualification status or Bát Tự
strength. A Hãm star is exactly as relevant to Mệnh as a Miếu one, because relevance is a statement
about *where a fact sits*, not about what it is worth.

Three things make that rule enforceable rather than aspirational:

1. **There is no number.** :class:`RelevanceRecord` has no score field and cannot be given one. The
   only ordering is the categorical ladder ``PRIMARY → DIRECT → STRUCTURAL_SUPPORT → CONTEXTUAL →
   DIAGNOSTIC``, and every rung is decided by *which facet of which palace* a fact came from.
2. **The engine cannot read an interpretation signal**, and that is checked by
   :func:`interpretation_lint`, which walks this module's own AST looking for the forbidden names.
   A lint rather than a convention, because "we simply do not do that" is not a property a build can
   verify.
3. **Dependencies are data, in one versioned registry** (:data:`SECTION_DEPENDENCIES`), never
   scattered through prompts or templates. Every one of them declares its **authority**, and for the
   topic groupings that authority is ``PRODUCT_POLICY`` or ``FRAMEWORK_POLICY`` — never
   ``TEXTUAL_DOCTRINE``. "The career section reads Mệnh + Quan + Tài + Di + Nô" is a product
   decision about a report, and dressing it as a classical requirement would be a citation of
   something no text says.

What this module is **not**: it creates no astrology. It never places a star, rotates a palace,
derives a tam hợp, matches a pattern, computes a tứ hóa, or touches Bát Tự. Every value it emits is
a *reference* into :class:`fate_reader.snapshot.UnifiedSemanticSnapshot` — a fact id, a claim id, a
palace ref, a period id, or a path into the frozen ``bazi`` block. If a fact is not already in the
snapshot, Phase 3D cannot invent it, and if the snapshot changes, every relevance id changes with it
because ``semantic_snapshot_id`` is part of the hash.

The palace formula is preserved (§7). When a cung is relevant, its **whole**
:class:`fate_reader.palace_context.PalaceReadingContext` is referenced — bản cung, tam hợp, xung,
giáp, tứ hóa, Tuần/Triệt, VCD/mượn sao and pattern references — never resident stars alone. Ranking
happens *within* that context, by facet, which is why a "structural support" record still exists for
the trine rather than the trine being dropped.

Nothing here composes a report. §26 is explicit: no narrative migration, no section reordering, no
PDF change. The only outputs are :class:`SectionRelevanceSet` and the two debug artefacts
:func:`relevance_debug` builds from it.
"""

from __future__ import annotations

import ast
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import canon
from . import claims as fr_claims
from . import palace_context as pc
from . import pattern_registry_v2 as v2
from . import periods as fr_periods
from . import reportability as rp
from . import snapshot as sn
from . import synthesis

# --- Registry identity --------------------------------------------------------------------------

REGISTRY_ID = "FR_SECTION_DEPENDENCY_REGISTRY"
REGISTRY_VERSION = "1.0"
ENGINE_ID = "FR_RELEVANCE_ENGINE"
ENGINE_VERSION = "1.0"

#: §24 — claim ids are still derived from the legacy snapshot id upstream, and Phase 3D does not
#: force the migration. It is recorded here rather than attempted, exactly as §24 permits, because
#: the Relevance Engine must not be blocked by an id rewrite it does not need: every record already
#: binds ``semantic_snapshot_id`` directly, so relevance is in the new universe whatever the claim
#: ids say.
CLAIM_ID_MIGRATION = "CLAIM_IDS_STILL_DERIVED_FROM_LEGACY_SNAPSHOT_ID_RECORDED_FOR_PHASE4"


class RelevanceError(ValueError):
    """A relevance set that could not be assembled from the snapshot."""


class SectionDependencyError(RelevanceError):
    """A section dependency definition that is not well formed."""


class RelevanceLeak(RelevanceError):
    """Something that is not relevance tried to enter the relevance layer."""


# --- §3: canonical section ids ---------------------------------------------------------------------
#
# Machine-readable and stable. A display heading may be rewritten at any time without touching these,
# which is the entire reason they are separate things: a report that renames "Sự nghiệp" must not
# invalidate a relevance set, and a section whose *dependencies* change must not be able to keep its
# id.

SECTION_INPUT_AND_STRUCTURE = "INPUT_AND_STRUCTURE"

SECTION_FOUNDATION_YINYANG = "FOUNDATION_YINYANG"
SECTION_FOUNDATION_MENH_CUC = "FOUNDATION_MENH_CUC"
SECTION_FOUNDATION_TRANG_SINH = "FOUNDATION_TRANG_SINH"
SECTION_FOUNDATION_NATAL_TRANSFORMATIONS = "FOUNDATION_NATAL_TRANSFORMATIONS"

SECTION_CORE_MENH = "CORE_MENH"
SECTION_CORE_THAN = "CORE_THAN"
SECTION_CORE_PHUC = "CORE_PHUC"

SECTION_PATTERNS_AND_HIGHLIGHTS = "PATTERNS_AND_HIGHLIGHTS"

SECTION_TOPIC_PERSONALITY = "TOPIC_PERSONALITY"
SECTION_TOPIC_CAREER = "TOPIC_CAREER"
SECTION_TOPIC_FINANCE = "TOPIC_FINANCE"
SECTION_TOPIC_RELATIONSHIP = "TOPIC_RELATIONSHIP"
SECTION_TOPIC_FAMILY = "TOPIC_FAMILY"
SECTION_TOPIC_CHILDREN = "TOPIC_CHILDREN"
SECTION_TOPIC_SOCIAL = "TOPIC_SOCIAL"
SECTION_TOPIC_PROPERTY = "TOPIC_PROPERTY"
SECTION_TOPIC_HEALTH = "TOPIC_HEALTH"
SECTION_TOPIC_INNER_LIFE = "TOPIC_INNER_LIFE"

SECTION_NATAL_SYNTHESIS = "NATAL_SYNTHESIS"

SECTION_DECADE = "DECADE"
SECTION_ANNUAL = "ANNUAL"

SECTION_BAZI_CROSS_CHECK = "BAZI_CROSS_CHECK"

SECTION_PLAIN_LANGUAGE_SUMMARY = "PLAIN_LANGUAGE_SUMMARY"

SECTION_IDS = (
    SECTION_INPUT_AND_STRUCTURE,
    SECTION_FOUNDATION_YINYANG,
    SECTION_FOUNDATION_MENH_CUC,
    SECTION_FOUNDATION_TRANG_SINH,
    SECTION_FOUNDATION_NATAL_TRANSFORMATIONS,
    SECTION_CORE_MENH,
    SECTION_CORE_THAN,
    SECTION_CORE_PHUC,
    SECTION_PATTERNS_AND_HIGHLIGHTS,
    SECTION_TOPIC_PERSONALITY,
    SECTION_TOPIC_CAREER,
    SECTION_TOPIC_FINANCE,
    SECTION_TOPIC_RELATIONSHIP,
    SECTION_TOPIC_FAMILY,
    SECTION_TOPIC_CHILDREN,
    SECTION_TOPIC_SOCIAL,
    SECTION_TOPIC_PROPERTY,
    SECTION_TOPIC_HEALTH,
    SECTION_TOPIC_INNER_LIFE,
    SECTION_NATAL_SYNTHESIS,
    SECTION_DECADE,
    SECTION_ANNUAL,
    SECTION_BAZI_CROSS_CHECK,
    SECTION_PLAIN_LANGUAGE_SUMMARY,
)

TOPIC_SECTION_IDS = tuple(s for s in SECTION_IDS if s.startswith("TOPIC_"))
FOUNDATION_SECTION_IDS = tuple(s for s in SECTION_IDS if s.startswith("FOUNDATION_"))
CORE_SECTION_IDS = (SECTION_CORE_MENH, SECTION_CORE_THAN, SECTION_CORE_PHUC)


# --- §9: the categorical ladder ----------------------------------------------------------------------
#
# Five rungs, no arithmetic. §9 forbids ``relevance_score = astrology_strength × …`` and forbids a
# 1–10 scale, so ordering is the *position of a fact in the section's structure* and nothing else.

PRIMARY = "PRIMARY"
DIRECT = "DIRECT"
STRUCTURAL_SUPPORT = "STRUCTURAL_SUPPORT"
CONTEXTUAL = "CONTEXTUAL"
DIAGNOSTIC = "DIAGNOSTIC"

RELEVANCE_TYPES = (PRIMARY, DIRECT, STRUCTURAL_SUPPORT, CONTEXTUAL, DIAGNOSTIC)

#: The only ordering in this module. It is a rank over the five names above, not a score over facts,
#: which is what makes "is this more relevant?" answerable and "is this more important?" unaskable.
RELEVANCE_ORDER = {name: rank for rank, name in enumerate(RELEVANCE_TYPES)}


# --- §10: reason codes -------------------------------------------------------------------------------
#
# §10 gives these "e.g.", so the list is extended where the structure genuinely has another shape —
# a supporting palace's own cell is not a *primary* palace, and saying so needs its own code rather
# than a reused one. Every addition is a structural relation, never a judgement.

REASON_PRIMARY_PALACE = "PRIMARY_PALACE"
REASON_SUPPORTING_PALACE = "SUPPORTING_PALACE"
REASON_PALACE_TAM_HOP = "PALACE_TAM_HOP"
REASON_PALACE_OPPOSITION = "PALACE_OPPOSITION"
REASON_PALACE_FLANK = "PALACE_FLANK"
REASON_PALACE_TRANSFORMATION = "PALACE_TRANSFORMATION"
REASON_PALACE_VOID = "PALACE_VOID"
REASON_PALACE_BORROWED_STAR = "PALACE_BORROWED_STAR"
REASON_PATTERN_AFFECTS_PALACE = "PATTERN_AFFECTS_PALACE"
REASON_FOUNDATION_COMPONENT = "FOUNDATION_COMPONENT"
REASON_PERIOD_ACTIVATES_PALACE = "PERIOD_ACTIVATES_PALACE"
REASON_ANNUAL_ACTIVATES_PALACE = "ANNUAL_ACTIVATES_PALACE"
REASON_BAZI_DOMAIN_MATCH = "BAZI_DOMAIN_MATCH"
REASON_INPUT_IDENTITY = "INPUT_IDENTITY"
REASON_PERIOD_SPAN = "PERIOD_SPAN"

REASON_CODES = (
    REASON_PRIMARY_PALACE,
    REASON_SUPPORTING_PALACE,
    REASON_PALACE_TAM_HOP,
    REASON_PALACE_OPPOSITION,
    REASON_PALACE_FLANK,
    REASON_PALACE_TRANSFORMATION,
    REASON_PALACE_VOID,
    REASON_PALACE_BORROWED_STAR,
    REASON_PATTERN_AFFECTS_PALACE,
    REASON_FOUNDATION_COMPONENT,
    REASON_PERIOD_ACTIVATES_PALACE,
    REASON_ANNUAL_ACTIVATES_PALACE,
    REASON_BAZI_DOMAIN_MATCH,
    REASON_INPUT_IDENTITY,
    REASON_PERIOD_SPAN,
)


# --- §22: why something was left out ------------------------------------------------------------------
#
# Every exclusion is explainable. An empty section and a section whose content was refused are
# completely different states, and a set that cannot tell them apart is the one that lets a thin
# report look finished.

EXCLUDED_DIAGNOSTIC_ONLY = "DIAGNOSTIC_ONLY"
EXCLUDED_WRONG_LAYER = "WRONG_LAYER"
EXCLUDED_WRONG_PERIOD = "WRONG_PERIOD"
EXCLUDED_SOURCE_PENDING_ASSERTION = "SOURCE_PENDING_ASSERTION"
EXCLUDED_NOT_IN_SECTION_DEPENDENCY = "NOT_IN_SECTION_DEPENDENCY"
EXCLUDED_NO_RELEVANCE_RULE = "NO_RELEVANCE_RULE"

EXCLUSION_REASONS = (
    EXCLUDED_DIAGNOSTIC_ONLY,
    EXCLUDED_WRONG_LAYER,
    EXCLUDED_WRONG_PERIOD,
    EXCLUDED_SOURCE_PENDING_ASSERTION,
    EXCLUDED_NOT_IN_SECTION_DEPENDENCY,
    EXCLUDED_NO_RELEVANCE_RULE,
)


# --- §23: completeness -------------------------------------------------------------------------------

COMPLETE = "COMPLETE"
PARTIAL_SOURCE_PENDING = "PARTIAL_SOURCE_PENDING"
PARTIAL_UNSUPPORTED = "PARTIAL_UNSUPPORTED"
ERROR = "ERROR"

COMPLETENESS_STATES = (COMPLETE, PARTIAL_SOURCE_PENDING, PARTIAL_UNSUPPORTED, ERROR)


# --- §27: rule authority -----------------------------------------------------------------------------

AUTHORITY_PRODUCT_POLICY = "PRODUCT_POLICY"
AUTHORITY_FRAMEWORK_POLICY = "FRAMEWORK_POLICY"
#: Declared so a rule *could* claim it, and refused by :func:`validate_registry` so none does. A
#: vocabulary that omits the forbidden value cannot express the mistake it is meant to prevent.
AUTHORITY_TEXTUAL_DOCTRINE = "TEXTUAL_DOCTRINE"

AUTHORITIES = (AUTHORITY_PRODUCT_POLICY, AUTHORITY_FRAMEWORK_POLICY, AUTHORITY_TEXTUAL_DOCTRINE)
RELEVANCE_AUTHORITIES = (AUTHORITY_PRODUCT_POLICY, AUTHORITY_FRAMEWORK_POLICY)


# --- Layers and period scope --------------------------------------------------------------------------

LAYER_NATAL = pc.LAYER_NATAL
LAYER_DECADE = pc.LAYER_DECADE
LAYER_ANNUAL = pc.LAYER_ANNUAL
#: Star positions, voids, giáp geometry and branch relations are facts about the board itself and
#: carry no layer in the canonical layer. They are admissible in every section, which is why they
#: need a name rather than an empty string that a comparison could read as "missing".
LAYER_UNSCOPED = "UNSCOPED"
LAYER_BAZI = "BAZI"

LAYERS = (LAYER_NATAL, LAYER_DECADE, LAYER_ANNUAL, LAYER_UNSCOPED, LAYER_BAZI)

PERIOD_SCOPE_NONE = "NONE"
PERIOD_SCOPE_DECADE = "DECADE"
PERIOD_SCOPE_ANNUAL = "ANNUAL"
PERIOD_SCOPES = (PERIOD_SCOPE_NONE, PERIOD_SCOPE_DECADE, PERIOD_SCOPE_ANNUAL)

#: §18. Relevance may put a natal fact and a decade fact in the same section as **two records**; it
#: may never join them into one proposition. There is no synthesis rule in Phase 3D, so the policy is
#: a flat denial and the engine has no code path that could express the join.
MIXED_LAYER_SYNTHESIS = "DENY"


# --- §19: Bát Tự domains ------------------------------------------------------------------------------
#
# A domain is "these Bát Tự facts belong to the same report topic". It is **not** "Bát Tự agrees".
# The four cross-check verdicts stay exactly where Phase 3C left them and Phase 3D never writes one —
# in particular it never promotes ``NO_DIRECT_CORRESPONDENCE`` into a correspondence by selecting
# facts next to each other.

BAZI_DOMAIN_DAY_MASTER = "DAY_MASTER"
BAZI_DOMAIN_OFFICER = "OFFICER"
BAZI_DOMAIN_WEALTH = "WEALTH"
BAZI_DOMAIN_RESOURCE = "RESOURCE"
BAZI_DOMAIN_PEERS = "PEERS"
BAZI_DOMAIN_OUTPUT = "OUTPUT"
BAZI_DOMAIN_LUCK_PERIOD = "LUCK_PERIOD"

BAZI_DOMAINS = (
    BAZI_DOMAIN_DAY_MASTER,
    BAZI_DOMAIN_OFFICER,
    BAZI_DOMAIN_WEALTH,
    BAZI_DOMAIN_RESOURCE,
    BAZI_DOMAIN_PEERS,
    BAZI_DOMAIN_OUTPUT,
    BAZI_DOMAIN_LUCK_PERIOD,
)

#: The four ten-god domains are addressed by the ``groupId`` the Bát Tự layer already publishes on
#: ``bazi.stemTenGods`` — never by their Vietnamese names, which are display strings this module has
#: no business hard-coding.
BAZI_TEN_GOD_GROUP_IDS = {
    BAZI_DOMAIN_OFFICER: "OFFICER",
    BAZI_DOMAIN_WEALTH: "WEALTH",
    BAZI_DOMAIN_RESOURCE: "RESOURCE",
    BAZI_DOMAIN_PEERS: "PEERS",
    BAZI_DOMAIN_OUTPUT: "OUTPUT",
}

CROSS_CHECK_SUPPORTS = "SUPPORTS"
CROSS_CHECK_COMPLEMENTS = "COMPLEMENTS"
CROSS_CHECK_CONTRASTS = "CONTRASTS"
CROSS_CHECK_NO_DIRECT_CORRESPONDENCE = "NO_DIRECT_CORRESPONDENCE"
CROSS_CHECK_RESULTS = (
    CROSS_CHECK_SUPPORTS, CROSS_CHECK_COMPLEMENTS, CROSS_CHECK_CONTRASTS,
    CROSS_CHECK_NO_DIRECT_CORRESPONDENCE,
)


# --- §8/§35: what relevance may never read ------------------------------------------------------------
#
# The names below are the interpretation signals. :func:`interpretation_lint` fails if this module
# reads any of them, and the check suite runs that lint against this file. It is deliberately a lint
# over the source rather than a runtime assertion, because the failure it prevents — "brightness
# nudged the ordering" — produces no exception and no wrong-looking output. It just produces a
# different, worse selection that nobody can tell from a good one.

INTERPRETATION_SIGNALS = frozenset({
    # brightness
    "brightness", "bright", "MIEU", "VUONG", "DAC", "HAM", "miếu", "vượng", "đắc", "hãm",
    # transformation polarity read as good/bad
    "HOA_KY", "HOA_LOC", "HOA_QUYEN", "HOA_KHOA",
    # auspicious/inauspicious scoring
    "cat_sat", "catSat", "cachCucSatTinh", "satTinh", "auspicious",
    # Tuần/Triệt as a quality
    "TUAN", "TRIET",
    # qualification and Bát Tự strength as priority
    "qualification_status", "qualificationStatus", "dayMasterStrength", "tenGodStrength",
    "strength", "QUALIFIED", "WEAKENED",
    # any numeric relevance at all
    "relevance_score", "relevanceScore", "importance", "weight", "priority_score",
})


# --- Relevance rules -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class RelevanceRule:
    """One named, versioned reason a fact may be selected, and who says so (§27).

    ``authority`` is the field that keeps this honest. Every rule here is a decision about *this
    product's report*, so it is ``PRODUCT_POLICY`` or ``FRAMEWORK_POLICY``. None of them is
    ``TEXTUAL_DOCTRINE``, because no classical text prescribes a UX grouping, and citing one for it
    would be a fabricated source in the one layer whose whole job is traceability.
    """

    rule_id: str
    authority: str
    version: str
    description_vi: str

    def __post_init__(self) -> None:
        if self.authority not in RELEVANCE_AUTHORITIES:
            raise SectionDependencyError(
                f"{self.rule_id}: authority {self.authority!r} không hợp lệ — quy tắc liên quan là "
                f"chính sách sản phẩm/khung, không phải học thuyết văn bản"
            )

    def to_dict(self) -> dict:
        return {
            "ruleId": self.rule_id,
            "authority": self.authority,
            "version": self.version,
            "descriptionVi": self.description_vi,
        }


RULE_VERSION = "1.0"

RULE_PRIMARY_PALACE = "RULE_SECTION_PRIMARY_PALACE_v1"
RULE_SUPPORTING_PALACE = "RULE_SECTION_SUPPORTING_PALACE_v1"
RULE_PALACE_FORMULA = "RULE_PALACE_FORMULA_COMPLETE_CONTEXT_v1"
RULE_FOUNDATION_FACET = "RULE_FOUNDATION_FACET_SECTION_MAP_v1"
RULE_ONTOLOGY_ELIGIBILITY = "RULE_ONTOLOGY_TYPE_ELIGIBILITY_v1"
RULE_DECADE_SCOPE = "RULE_DECADE_PERIOD_SCOPE_v1"
RULE_ANNUAL_SCOPE = "RULE_ANNUAL_PERIOD_SCOPE_v1"
RULE_BAZI_DOMAIN = "RULE_BAZI_DOMAIN_MAP_v1"
RULE_INPUT_IDENTITY = "RULE_INPUT_IDENTITY_v1"
RULE_SUMMARY_SUBSET = "RULE_SUMMARY_ALLOWED_SUBSET_v1"

RULES: dict[str, RelevanceRule] = {
    rule.rule_id: rule
    for rule in (
        RelevanceRule(
            RULE_PRIMARY_PALACE, AUTHORITY_PRODUCT_POLICY, RULE_VERSION,
            "Cung chính của một mục được khai trong registry; dữ kiện của bản cung đó là PRIMARY.",
        ),
        RelevanceRule(
            RULE_SUPPORTING_PALACE, AUTHORITY_PRODUCT_POLICY, RULE_VERSION,
            "Cung hỗ trợ của một mục được khai trong registry; dữ kiện của nó là CONTEXTUAL.",
        ),
        RelevanceRule(
            RULE_PALACE_FORMULA, AUTHORITY_FRAMEWORK_POLICY, RULE_VERSION,
            "Cung đã liên quan thì tham chiếu TRỌN VẸN PalaceReadingContext: bản cung → tam hợp → "
            "xung → giáp → tứ hóa → Tuần/Triệt → VCD/mượn sao → cách cục.",
        ),
        RelevanceRule(
            RULE_FOUNDATION_FACET, AUTHORITY_FRAMEWORK_POLICY, RULE_VERSION,
            "Mỗi mục nền tảng ánh xạ thẳng vào đúng một facet của NatalFoundationContext.",
        ),
        RelevanceRule(
            RULE_ONTOLOGY_ELIGIBILITY, AUTHORITY_FRAMEWORK_POLICY, RULE_VERSION,
            "Chỉ loại ontology được khai mới vào được mục; reportability quyết định có ra bản luận.",
        ),
        RelevanceRule(
            RULE_DECADE_SCOPE, AUTHORITY_FRAMEWORK_POLICY, RULE_VERSION,
            "Mục đại vận buộc vào đúng một PeriodRef; không trộn đại vận khác.",
        ),
        RelevanceRule(
            RULE_ANNUAL_SCOPE, AUTHORITY_FRAMEWORK_POLICY, RULE_VERSION,
            "Mục lưu niên buộc vào đúng một năm và đúng đại vận chứa năm đó.",
        ),
        RelevanceRule(
            RULE_BAZI_DOMAIN, AUTHORITY_PRODUCT_POLICY, RULE_VERSION,
            "Ánh xạ chủ đề → miền Bát Tự; chỉ chọn dữ kiện, không kết luận Bát Tự xác nhận Tử Vi.",
        ),
        RelevanceRule(
            RULE_INPUT_IDENTITY, AUTHORITY_FRAMEWORK_POLICY, RULE_VERSION,
            "Mục đầu vào tham chiếu input_identity và danh sách PeriodRef của snapshot.",
        ),
        RelevanceRule(
            RULE_SUMMARY_SUBSET, AUTHORITY_PRODUCT_POLICY, RULE_VERSION,
            "SummaryAllowedClaimSet là tập con của TechnicalRelevantClaimSet, không bao giờ rộng hơn.",
        ),
    )
}


# --- §4: the section dependency registry -------------------------------------------------------------


@dataclass(frozen=True)
class SectionDependencyDefinition:
    """What one section is allowed to read, declared once, in data.

    The alternative — dependencies written into prompts and templates — is how "career reads Quan
    Lộc" ends up stated in four places that drift apart, with no single place to test. Here it is one
    record with a version, and :func:`validate_registry` is executable.
    """

    section_id: str
    primary_palaces: tuple[str, ...] = ()
    supporting_palaces: tuple[str, ...] = ()
    required_foundation_facets: tuple[str, ...] = ()
    allowed_ontology_types: tuple[str, ...] = ()
    allowed_layers: tuple[str, ...] = (LAYER_NATAL, LAYER_UNSCOPED)
    period_scope: str = PERIOD_SCOPE_NONE
    bazi_domains: tuple[str, ...] = ()
    relevance_rules: tuple[str, ...] = ()
    authority: str = AUTHORITY_PRODUCT_POLICY
    version: str = REGISTRY_VERSION
    #: The role the cung **Thân** plays in this section, or ``""`` when it plays none.
    #:
    #: Thân is not one of the twelve cung — it *stands on* one, and which one is a property of the
    #: chart. So it cannot be a palace code in the lists above: writing ``"THAN"`` there would be a
    #: category error that happens to be right on no chart at all. It is declared as a role and
    #: resolved per chart through :attr:`RelevanceContext.than_palace_id`, which is the same reason
    #: :class:`fate_reader.palace_context.PalaceRef` carries four parts rather than a palace name.
    than_role: str = ""
    #: Whether the palaces above are *read* (their whole context is selected) or merely used to
    #: **filter** something else. ``FOUNDATION_TRANG_SINH`` is the filtering case: §14 says it takes
    #: the Tràng Sinh stages standing on Mệnh / Thân / Phúc, which needs those three palaces only to
    #: pick three of the twelve stage facts. Selecting their whole reading contexts as well would
    #: turn a four-line foundation section into three complete palace readings — a section quietly
    #: growing into a different section, which is the failure §28 tests for by name.
    palaces_select_context: bool = True
    #: Set when the framework has *not* defined a mapping and Phase 3D refuses to invent one. §19 is
    #: explicit about relationship domains and about health: an undefined domain is recorded, never
    #: guessed. Carrying the note on the definition is what stops the empty tuple above from reading
    #: like an oversight.
    undefined_bazi_note: str = ""

    def __post_init__(self) -> None:
        if self.section_id not in SECTION_IDS:
            raise SectionDependencyError(f"section id không hợp lệ: {self.section_id!r}")
        if self.authority not in RELEVANCE_AUTHORITIES:
            raise SectionDependencyError(
                f"{self.section_id}: authority {self.authority!r} — phụ thuộc mục là chính sách "
                f"sản phẩm/khung, không được khai là học thuyết văn bản"
            )
        for palace in (*self.primary_palaces, *self.supporting_palaces):
            if palace not in synthesis.PALACE_NAMES_BY_CODE:
                raise SectionDependencyError(f"{self.section_id}: mã cung không hợp lệ {palace!r}")
        overlap = set(self.primary_palaces) & set(self.supporting_palaces)
        if overlap:
            raise SectionDependencyError(
                f"{self.section_id}: {sorted(overlap)} vừa là cung chính vừa là cung hỗ trợ"
            )
        for layer in self.allowed_layers:
            if layer not in LAYERS:
                raise SectionDependencyError(f"{self.section_id}: lớp không hợp lệ {layer!r}")
        if self.period_scope not in PERIOD_SCOPES:
            raise SectionDependencyError(
                f"{self.section_id}: period_scope không hợp lệ {self.period_scope!r}"
            )
        for domain in self.bazi_domains:
            if domain not in BAZI_DOMAINS:
                raise SectionDependencyError(f"{self.section_id}: miền Bát Tự lạ {domain!r}")
        for rule_id in self.relevance_rules:
            if rule_id not in RULES:
                raise SectionDependencyError(f"{self.section_id}: quy tắc chưa khai {rule_id!r}")
        for onto in self.allowed_ontology_types:
            if onto not in v2.ONTOLOGY_TYPES:
                raise SectionDependencyError(f"{self.section_id}: loại ontology lạ {onto!r}")
        if self.than_role and self.than_role not in (PRIMARY, CONTEXTUAL):
            raise SectionDependencyError(
                f"{self.section_id}: vai trò của Thân phải là {PRIMARY!r} hoặc {CONTEXTUAL!r}, "
                f"đang là {self.than_role!r}"
            )

    @property
    def palaces(self) -> tuple[str, ...]:
        return (*self.primary_palaces, *self.supporting_palaces)

    def role_of(self, palace_id: str) -> str:
        if palace_id in self.primary_palaces:
            return PRIMARY
        if palace_id in self.supporting_palaces:
            return CONTEXTUAL
        raise SectionDependencyError(
            f"{self.section_id}: cung {palace_id!r} không nằm trong phụ thuộc của mục"
        )

    def to_dict(self) -> dict:
        return {
            "sectionId": self.section_id,
            "primaryPalaces": list(self.primary_palaces),
            "supportingPalaces": list(self.supporting_palaces),
            "requiredFoundationFacets": list(self.required_foundation_facets),
            "allowedOntologyTypes": list(self.allowed_ontology_types),
            "allowedLayers": list(self.allowed_layers),
            "periodScope": self.period_scope,
            "baziDomains": list(self.bazi_domains),
            "relevanceRules": list(self.relevance_rules),
            "authority": self.authority,
            "version": self.version,
            "thanRole": self.than_role,
            "palacesSelectContext": self.palaces_select_context,
            "undefinedBaziNote": self.undefined_bazi_note,
        }


#: The four V2 ontology types a *narrative* section may select. ``PATTERN_FAMILY`` is absent on
#: purpose (§13: family metadata is diagnostic), and ``STAR_FAMILY`` is absent because S2.7 already
#: made both families ``DIAGNOSTIC_ONLY``; §12 forbids inventing a "report the family when it touches
#: Mệnh" policy here, so they are selected as ``DIAGNOSTIC`` records and stop there.
NARRATIVE_ONTOLOGY_TYPES = (
    v2.NAMED_PATTERN, v2.FLANK_PATTERN, v2.PALACE_STATE, v2.DESCRIPTIVE_CONFIGURATION,
)

_PALACE_RULES = (RULE_PRIMARY_PALACE, RULE_SUPPORTING_PALACE, RULE_PALACE_FORMULA,
                 RULE_ONTOLOGY_ELIGIBILITY)

FOUNDATION_FACET_YIN_YANG = "yin_yang_profile"
FOUNDATION_FACET_MENH_CUC = "menh_cuc_relation"
FOUNDATION_FACET_TRANG_SINH = "tuvi_trang_sinh"
FOUNDATION_FACET_NATAL_TRANSFORMATIONS = "natal_transformations"

#: §14 — Tràng Sinh is not dumped. The twelve stages exist as facts; a *reading* section takes the
#: stages standing on the core palaces and nothing else, and an appendix that wants all twelve asks
#: for them by fact id. Thân is the third core palace and is added per chart (``than_role``).
TRANG_SINH_CORE_PALACES = ("MENH", "PHUC_DUC")


def _section(section_id: str, **kwargs: Any) -> SectionDependencyDefinition:
    return SectionDependencyDefinition(section_id=section_id, **kwargs)


SECTION_DEPENDENCIES: dict[str, SectionDependencyDefinition] = {
    d.section_id: d
    for d in (
        _section(
            SECTION_INPUT_AND_STRUCTURE,
            relevance_rules=(RULE_INPUT_IDENTITY,),
            authority=AUTHORITY_FRAMEWORK_POLICY,
            allowed_layers=(LAYER_NATAL, LAYER_DECADE, LAYER_ANNUAL, LAYER_UNSCOPED, LAYER_BAZI),
        ),
        # -- §14: foundation sections map one-to-one onto Phase 1's facets ---------------------------
        _section(
            SECTION_FOUNDATION_YINYANG,
            required_foundation_facets=(FOUNDATION_FACET_YIN_YANG,),
            relevance_rules=(RULE_FOUNDATION_FACET,),
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        _section(
            SECTION_FOUNDATION_MENH_CUC,
            required_foundation_facets=(FOUNDATION_FACET_MENH_CUC,),
            relevance_rules=(RULE_FOUNDATION_FACET,),
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        _section(
            SECTION_FOUNDATION_TRANG_SINH,
            primary_palaces=TRANG_SINH_CORE_PALACES,
            than_role=PRIMARY,
            palaces_select_context=False,
            required_foundation_facets=(FOUNDATION_FACET_TRANG_SINH,),
            relevance_rules=(RULE_FOUNDATION_FACET,),
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        _section(
            SECTION_FOUNDATION_NATAL_TRANSFORMATIONS,
            required_foundation_facets=(FOUNDATION_FACET_NATAL_TRANSFORMATIONS,),
            relevance_rules=(RULE_FOUNDATION_FACET,),
            authority=AUTHORITY_FRAMEWORK_POLICY,
            # NATAL only. §14 is explicit: no DECADE/ANNUAL leakage into the natal tứ hóa section.
            allowed_layers=(LAYER_NATAL,),
        ),
        # -- §5/§15: Mệnh, Thân, Phúc ------------------------------------------------------------------
        _section(
            SECTION_CORE_MENH,
            primary_palaces=("MENH",),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        _section(
            # The primary palace is resolved at build time: Thân sits on whichever cung holds it.
            # Declaring a fixed palace here would be wrong on every chart but the one it was written
            # for, which is exactly the mistake ``PalaceRef`` exists to make unwritable.
            SECTION_CORE_THAN,
            supporting_palaces=("MENH", "PHUC_DUC"),
            than_role=PRIMARY,
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        _section(
            SECTION_CORE_PHUC,
            primary_palaces=("PHUC_DUC",),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        # -- §13 ---------------------------------------------------------------------------------------
        _section(
            SECTION_PATTERNS_AND_HIGHLIGHTS,
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=(RULE_ONTOLOGY_ELIGIBILITY,),
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        # -- §6: topics. Every one of these is product architecture, not doctrine. ----------------------
        _section(
            SECTION_TOPIC_PERSONALITY,
            primary_palaces=("MENH", "PHUC_DUC"),
            than_role=PRIMARY,
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
        ),
        _section(
            SECTION_TOPIC_CAREER,
            primary_palaces=("MENH", "QUAN_LOC"),
            supporting_palaces=("TAI_BACH", "THIEN_DI", "NO_BOC"),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=(*_PALACE_RULES, RULE_BAZI_DOMAIN),
            allowed_layers=(LAYER_NATAL, LAYER_UNSCOPED, LAYER_BAZI),
            bazi_domains=(BAZI_DOMAIN_OFFICER, BAZI_DOMAIN_WEALTH, BAZI_DOMAIN_LUCK_PERIOD),
        ),
        _section(
            SECTION_TOPIC_FINANCE,
            primary_palaces=("TAI_BACH",),
            supporting_palaces=("MENH", "QUAN_LOC", "DIEN_TRACH", "PHUC_DUC"),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=(*_PALACE_RULES, RULE_BAZI_DOMAIN),
            allowed_layers=(LAYER_NATAL, LAYER_UNSCOPED, LAYER_BAZI),
            bazi_domains=(BAZI_DOMAIN_WEALTH, BAZI_DOMAIN_DAY_MASTER),
        ),
        _section(
            SECTION_TOPIC_RELATIONSHIP,
            primary_palaces=("PHU_THE",),
            supporting_palaces=("MENH", "PHUC_DUC", "TU_TUC"),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
            undefined_bazi_note=(
                "§19: khung chưa định nghĩa miền Bát Tự cho hôn nhân/quan hệ. Không suy diễn "
                "Quan/Sát hay Tài thành 'người phối ngẫu' — ghi lại để duyệt riêng, không đoán."
            ),
        ),
        _section(
            SECTION_TOPIC_FAMILY,
            primary_palaces=("PHU_MAU", "HUYNH_DE"),
            supporting_palaces=("PHUC_DUC", "MENH"),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
        ),
        _section(
            SECTION_TOPIC_CHILDREN,
            primary_palaces=("TU_TUC",),
            supporting_palaces=("MENH", "PHUC_DUC", "PHU_THE"),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
        ),
        _section(
            SECTION_TOPIC_SOCIAL,
            primary_palaces=("NO_BOC",),
            supporting_palaces=("THIEN_DI", "MENH", "QUAN_LOC"),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
        ),
        _section(
            SECTION_TOPIC_PROPERTY,
            primary_palaces=("DIEN_TRACH",),
            supporting_palaces=("TAI_BACH", "QUAN_LOC", "PHUC_DUC"),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
        ),
        _section(
            SECTION_TOPIC_HEALTH,
            primary_palaces=("TAT_ACH",),
            supporting_palaces=("MENH", "PHUC_DUC"),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
            undefined_bazi_note=(
                "§19: KHÔNG dựng tương ứng y học từ Bát Tự. Miền Bát Tự cho sức khỏe để trống có "
                "chủ ý; suy diễn ngũ hành → bệnh lý là điều phase này cấm."
            ),
        ),
        _section(
            SECTION_TOPIC_INNER_LIFE,
            primary_palaces=("PHUC_DUC",),
            supporting_palaces=("MENH", "TAT_ACH"),
            than_role=CONTEXTUAL,
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
        ),
        # -- Natal synthesis: the three core palaces, selected together, never joined ------------------
        _section(
            SECTION_NATAL_SYNTHESIS,
            primary_palaces=("MENH", "PHUC_DUC"),
            supporting_palaces=("QUAN_LOC", "TAI_BACH", "THIEN_DI"),
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            relevance_rules=_PALACE_RULES,
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        # -- §16/§17: periods ---------------------------------------------------------------------------
        _section(
            SECTION_DECADE,
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            allowed_layers=(LAYER_NATAL, LAYER_DECADE, LAYER_UNSCOPED),
            period_scope=PERIOD_SCOPE_DECADE,
            relevance_rules=(RULE_DECADE_SCOPE, RULE_PALACE_FORMULA, RULE_ONTOLOGY_ELIGIBILITY),
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        _section(
            SECTION_ANNUAL,
            allowed_ontology_types=NARRATIVE_ONTOLOGY_TYPES,
            allowed_layers=(LAYER_NATAL, LAYER_DECADE, LAYER_ANNUAL, LAYER_UNSCOPED),
            period_scope=PERIOD_SCOPE_ANNUAL,
            relevance_rules=(RULE_ANNUAL_SCOPE, RULE_DECADE_SCOPE, RULE_PALACE_FORMULA,
                             RULE_ONTOLOGY_ELIGIBILITY),
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        # -- §19/§20 -------------------------------------------------------------------------------------
        _section(
            SECTION_BAZI_CROSS_CHECK,
            allowed_layers=(LAYER_BAZI, LAYER_UNSCOPED),
            bazi_domains=BAZI_DOMAINS,
            relevance_rules=(RULE_BAZI_DOMAIN,),
            authority=AUTHORITY_FRAMEWORK_POLICY,
        ),
        # -- §21: the summary reads claims, never raw facts ------------------------------------------------
        _section(
            SECTION_PLAIN_LANGUAGE_SUMMARY,
            relevance_rules=(RULE_SUMMARY_SUBSET,),
            allowed_layers=(LAYER_NATAL, LAYER_DECADE, LAYER_ANNUAL, LAYER_UNSCOPED, LAYER_BAZI),
        ),
    )
}


def validate_registry() -> None:
    """Every section is declared exactly once, well formed, and by an admissible authority."""
    missing = [s for s in SECTION_IDS if s not in SECTION_DEPENDENCIES]
    if missing:
        raise SectionDependencyError(f"thiếu định nghĩa phụ thuộc cho {missing}")
    extra = [s for s in SECTION_DEPENDENCIES if s not in SECTION_IDS]
    if extra:
        raise SectionDependencyError(f"định nghĩa cho section id không khai: {extra}")
    for definition in SECTION_DEPENDENCIES.values():
        # Re-run the dataclass contract: a definition mutated in place after import (which is how a
        # mutation test poses the question) must still be refused.
        SectionDependencyDefinition(**{
            "section_id": definition.section_id,
            "primary_palaces": tuple(definition.primary_palaces),
            "supporting_palaces": tuple(definition.supporting_palaces),
            "required_foundation_facets": tuple(definition.required_foundation_facets),
            "allowed_ontology_types": tuple(definition.allowed_ontology_types),
            "allowed_layers": tuple(definition.allowed_layers),
            "period_scope": definition.period_scope,
            "bazi_domains": tuple(definition.bazi_domains),
            "relevance_rules": tuple(definition.relevance_rules),
            "authority": definition.authority,
            "version": definition.version,
            "than_role": definition.than_role,
            "palaces_select_context": definition.palaces_select_context,
            "undefined_bazi_note": definition.undefined_bazi_note,
        })
        if definition.period_scope != PERIOD_SCOPE_NONE and (
            LAYER_DECADE not in definition.allowed_layers
        ):
            raise SectionDependencyError(
                f"{definition.section_id}: có period_scope nhưng không cho phép lớp đại vận"
            )
        if definition.bazi_domains and RULE_BAZI_DOMAIN not in definition.relevance_rules:
            raise SectionDependencyError(
                f"{definition.section_id}: khai miền Bát Tự mà không khai quy tắc {RULE_BAZI_DOMAIN}"
            )
        # A section that selects Bát Tự facts must say so in its own layer list. Without this the
        # bazi pass could quietly hand a section a layer its declaration denies — a section whose
        # advertised scope and actual scope disagree, which is the one thing a dependency registry
        # exists to make impossible.
        if definition.bazi_domains and LAYER_BAZI not in definition.allowed_layers:
            raise SectionDependencyError(
                f"{definition.section_id}: khai miền Bát Tự mà không cho phép lớp {LAYER_BAZI}"
            )


def registry_manifest() -> dict:
    return {
        "registryId": REGISTRY_ID,
        "registryVersion": REGISTRY_VERSION,
        "engineId": ENGINE_ID,
        "engineVersion": ENGINE_VERSION,
        "mixedLayerSynthesis": MIXED_LAYER_SYNTHESIS,
        "claimIdMigration": CLAIM_ID_MIGRATION,
        "sections": [SECTION_DEPENDENCIES[s].to_dict() for s in SECTION_IDS],
        "rules": [RULES[r].to_dict() for r in sorted(RULES)],
    }


def registry_hash() -> str:
    blob = json.dumps(registry_manifest(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


# --- §10: the record -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class RelevanceRecord:
    """One selection decision, with everything needed to audit it.

    There is deliberately **no score, weight or rank field**. The class cannot express "this is 0.87
    important" because the only gradation it has is :attr:`relevance_type`, whose five values are
    structural positions rather than magnitudes.
    """

    relevance_id: str
    semantic_snapshot_id: str
    section_id: str
    subject_ref: str
    fact_ids: tuple[str, ...]
    claim_ids: tuple[str, ...]
    relevance_type: str
    reason_code: str
    rule_id: str
    layer_signature: str
    reportability: str
    provenance_hash: str

    def __post_init__(self) -> None:
        if self.relevance_type not in RELEVANCE_TYPES:
            raise RelevanceLeak(
                f"{self.section_id}/{self.subject_ref}: relevance_type {self.relevance_type!r} "
                f"không thuộc thang phân loại {RELEVANCE_TYPES} — §9 cấm mọi thang điểm khác"
            )
        if self.reason_code not in REASON_CODES:
            raise RelevanceError(
                f"{self.section_id}/{self.subject_ref}: reason_code {self.reason_code!r} chưa khai"
            )
        if self.rule_id not in RULES:
            raise RelevanceError(
                f"{self.section_id}/{self.subject_ref}: rule_id {self.rule_id!r} chưa khai"
            )
        if self.reportability and self.reportability not in rp.REPORTABILITIES:
            raise RelevanceError(
                f"{self.section_id}/{self.subject_ref}: reportability {self.reportability!r} lạ"
            )
        if not self.semantic_snapshot_id:
            raise RelevanceError(f"{self.section_id}/{self.subject_ref}: thiếu semantic_snapshot_id")
        if self.reportability == rp.DIAGNOSTIC_ONLY and self.relevance_type != DIAGNOSTIC:
            raise RelevanceLeak(
                f"{self.section_id}/{self.subject_ref}: khái niệm DIAGNOSTIC_ONLY mang "
                f"relevance_type {self.relevance_type!r} — §11 chỉ cho phép DIAGNOSTIC"
            )

    @property
    def order_key(self) -> tuple:
        """Deterministic ordering: category rung, then identity. No astrology anywhere in it."""
        return (RELEVANCE_ORDER[self.relevance_type], self.reason_code, self.subject_ref,
                self.relevance_id)

    def to_dict(self) -> dict:
        return {
            "relevanceId": self.relevance_id,
            "semanticSnapshotId": self.semantic_snapshot_id,
            "sectionId": self.section_id,
            "subjectRef": self.subject_ref,
            "factIds": list(self.fact_ids),
            "claimIds": list(self.claim_ids),
            "relevanceType": self.relevance_type,
            "reasonCode": self.reason_code,
            "ruleId": self.rule_id,
            "layerSignature": self.layer_signature,
            "reportability": self.reportability,
            "provenanceHash": self.provenance_hash,
        }


def _relevance_id(semantic_snapshot_id: str, section_id: str, subject_ref: str, fact_ids,
                  relevance_type: str, reason_code: str, rule_id: str, layer_signature: str) -> str:
    """Content-addressed over the whole decision, so two builds of one chart diff cleanly.

    ``semantic_snapshot_id`` is in the payload, which is what makes a relevance id un-reusable across
    semantic states: the same section of the same-looking chart in a different snapshot is a
    different decision about different facts, and must not share an id with it.
    """
    payload = json.dumps(
        {
            "snapshot": semantic_snapshot_id,
            "section": section_id,
            "subject": subject_ref,
            "facts": sorted(str(f) for f in (fact_ids or ())),
            "type": relevance_type,
            "reason": reason_code,
            "rule": rule_id,
            "layer": layer_signature,
        },
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return f"r_{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:12]}"


# --- §22: the set --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SectionRelevanceSet:
    """Everything one section may read, bucketed by category, with every exclusion explained."""

    semantic_snapshot_id: str
    provenance_hash: str
    section_id: str

    primary_records: tuple[RelevanceRecord, ...] = ()
    direct_records: tuple[RelevanceRecord, ...] = ()
    structural_support_records: tuple[RelevanceRecord, ...] = ()
    contextual_records: tuple[RelevanceRecord, ...] = ()
    diagnostic_records: tuple[RelevanceRecord, ...] = ()
    bazi_records: tuple[RelevanceRecord, ...] = ()

    allowed_claim_ids: tuple[str, ...] = ()
    summary_allowed_claim_ids: tuple[str, ...] = ()

    excluded_claim_ids: tuple[str, ...] = ()
    exclusion_reasons: dict = field(default_factory=dict)

    completeness: str = ERROR
    completeness_detail: tuple[str, ...] = ()
    period_ref: dict = field(default_factory=dict)
    registry_version: str = REGISTRY_VERSION
    registry_hash: str = ""

    def __post_init__(self) -> None:
        if self.section_id not in SECTION_IDS:
            raise RelevanceError(f"section id không hợp lệ: {self.section_id!r}")
        if self.completeness not in COMPLETENESS_STATES:
            raise RelevanceError(f"{self.section_id}: completeness lạ {self.completeness!r}")
        for bucket, expected in (
            (self.primary_records, PRIMARY),
            (self.direct_records, DIRECT),
            (self.structural_support_records, STRUCTURAL_SUPPORT),
            (self.contextual_records, CONTEXTUAL),
            (self.diagnostic_records, DIAGNOSTIC),
        ):
            for record in bucket:
                if record.relevance_type != expected:
                    raise RelevanceError(
                        f"{self.section_id}: bản ghi {record.relevance_id} là "
                        f"{record.relevance_type} nhưng nằm trong nhóm {expected}"
                    )
        for claim_id in self.excluded_claim_ids:
            if claim_id not in self.exclusion_reasons:
                raise RelevanceError(
                    f"{self.section_id}: claim {claim_id} bị loại mà không nêu lý do — §22 buộc "
                    f"mọi loại trừ phải giải thích được"
                )
        for reason in self.exclusion_reasons.values():
            if reason not in EXCLUSION_REASONS:
                raise RelevanceError(f"{self.section_id}: lý do loại trừ lạ {reason!r}")
        overlap = set(self.allowed_claim_ids) & set(self.excluded_claim_ids)
        if overlap:
            raise RelevanceError(
                f"{self.section_id}: {sorted(overlap)} vừa được phép vừa bị loại"
            )
        if not set(self.summary_allowed_claim_ids) <= set(self.allowed_claim_ids):
            raise RelevanceLeak(
                f"{self.section_id}: SummaryAllowedClaimSet không phải tập con của "
                f"TechnicalRelevantClaimSet — §21/§34"
            )

    @property
    def records(self) -> tuple[RelevanceRecord, ...]:
        return (*self.primary_records, *self.direct_records, *self.structural_support_records,
                *self.contextual_records, *self.diagnostic_records, *self.bazi_records)

    @property
    def fact_ids(self) -> tuple[str, ...]:
        seen: dict[str, None] = {}
        for record in self.records:
            for fact_id in record.fact_ids:
                seen.setdefault(fact_id, None)
        return tuple(seen)

    @property
    def narrative_fact_ids(self) -> tuple[str, ...]:
        """Facts a narrative may see: everything except the diagnostic-only bucket (§11)."""
        seen: dict[str, None] = {}
        for record in self.records:
            if record.relevance_type == DIAGNOSTIC:
                continue
            for fact_id in record.fact_ids:
                seen.setdefault(fact_id, None)
        return tuple(seen)

    def records_for(self, relevance_type: str) -> tuple[RelevanceRecord, ...]:
        return tuple(r for r in self.records if r.relevance_type == relevance_type)

    def to_dict(self) -> dict:
        return {
            "semanticSnapshotId": self.semantic_snapshot_id,
            "provenanceHash": self.provenance_hash,
            "sectionId": self.section_id,
            "primaryRecords": [r.to_dict() for r in self.primary_records],
            "directRecords": [r.to_dict() for r in self.direct_records],
            "structuralSupportRecords": [r.to_dict() for r in self.structural_support_records],
            "contextualRecords": [r.to_dict() for r in self.contextual_records],
            "diagnosticRecords": [r.to_dict() for r in self.diagnostic_records],
            "baziRecords": [r.to_dict() for r in self.bazi_records],
            "allowedClaimIds": list(self.allowed_claim_ids),
            "summaryAllowedClaimIds": list(self.summary_allowed_claim_ids),
            "excludedClaimIds": list(self.excluded_claim_ids),
            "exclusionReasons": dict(self.exclusion_reasons),
            "completeness": self.completeness,
            "completenessDetail": list(self.completeness_detail),
            "periodRef": dict(self.period_ref),
            "registryVersion": self.registry_version,
            "registryHash": self.registry_hash,
            "mixedLayerSynthesis": MIXED_LAYER_SYNTHESIS,
        }


def assert_summary_subset(technical_claim_ids, summary_claim_ids) -> None:
    """§34, executable. A summary may only narrow; adding one unselected claim is a hard failure."""
    extra = sorted(set(summary_claim_ids) - set(technical_claim_ids))
    if extra:
        raise RelevanceLeak(
            f"SummaryAllowedClaimSet chứa {extra} không có trong TechnicalRelevantClaimSet — "
            f"tóm tắt không được rộng hơn phần kỹ thuật"
        )


# --- Layer classification ------------------------------------------------------------------------------


def normalise_layer(raw: str) -> str:
    """``''`` → ``UNSCOPED``; ``DECADE#4`` → ``DECADE``; ``ANNUAL:2026`` → ``ANNUAL``."""
    value = str(raw or "").strip()
    if not value:
        return LAYER_UNSCOPED
    head = value.split("#")[0].split(":")[0]
    if head in (LAYER_NATAL, LAYER_DECADE, LAYER_ANNUAL, LAYER_UNSCOPED, LAYER_BAZI):
        return head
    raise RelevanceError(f"không phân loại được lớp {raw!r}")


#: Fact-id prefixes that belong to a layer the canonical index does not carry. Foundation facts and
#: derived palace-state facts are natal by construction; a borrowed-star fact spells its own layer.
_NATAL_FACT_PREFIXES = (
    "yin_yang_profile:", "menh_cuc_relation:", "tuvi_trang_sinh:", "palace_main_star_state:",
)


def fact_layer(fact_id: str, index: dict) -> str:
    """Which layer a fact belongs to — read off the fact, never guessed from where it was used.

    Raises rather than defaulting. A fact whose layer cannot be established is exactly the thing that
    would slip past a layer filter, so the engine refuses to carry it at all.
    """
    fid = str(fact_id or "")
    record = (index or {}).get(fid)
    if record is not None:
        return normalise_layer(record.get("layer"))
    if fid.startswith(_NATAL_FACT_PREFIXES):
        return LAYER_NATAL
    if fid.startswith("borrowed_star:"):
        tail = fid.split("@", 1)[1] if "@" in fid else ""
        return normalise_layer(tail.split("->")[0])
    if fid.startswith("bazi:"):
        return LAYER_BAZI
    raise RelevanceError(f"không xác định được lớp của dữ kiện {fid!r}")


def _period_of_fact(fact_id: str, index: dict) -> str:
    """The cycle id a layered fact came from — ``NATAL:…`` / ``DECADE:4:33-42:Quý`` / ``ANNUAL:2026:…``."""
    record = (index or {}).get(str(fact_id or "")) or {}
    detail = record.get("detail") or {}
    return str(detail.get("sourceCycleId") or detail.get("cycleId") or "")


def _cycle_stem(cycle_id: str) -> str:
    """The palace stem a cycle runs on — the last ``:``-separated part of its own id.

    This exists because :func:`fate_reader.canon.transformation_facts` **deduplicates** decade
    transformations: two đại vận standing on the same palace stem produce byte-identical tứ hóa, and
    emitting the fact twice would make the claim layer disagree with itself about how many there are.
    The consequence is that a decade whose stem repeats an earlier one has *no* fact carrying its own
    cycle id — its transformations live under the first decade that used that stem.

    So scoping a decade section by exact cycle id would hand half the decades an empty tứ hóa list,
    which §23 calls out by name: never silently produce a thin section. Matching on the stem reverses
    the deduplication deterministically, by reading a field the fact already carries. It is not a
    recalculation, and it cannot leak a *different* fact: two decades that match here are two decades
    the fact layer already decided are the same cycle.
    """
    return str(cycle_id or "").rsplit(":", 1)[-1]


# --- The build context -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class RelevanceContext:
    """Everything the engine reads, resolved once, so no rule reaches past the snapshot.

    ``chart`` is here for exactly two lookups the snapshot does not carry — the cung Thân sits on, and
    the viewing year's own board — and for nothing else. Both are values the chart already holds;
    neither is recomputed.
    """

    snapshot: sn.UnifiedSemanticSnapshot
    chart: dict
    claim_set: fr_claims.ClaimSet | None = None

    @property
    def fact_index(self) -> dict:
        return (self.snapshot.canonical_facts or {}).get("index") or {}

    @property
    def contexts(self) -> pc.NatalPalaceContextSet:
        return self.snapshot.palace_context_set

    def context_for(self, palace_id: str) -> pc.PalaceReadingContext | None:
        return (self.contexts.contexts_by_palace_id or {}).get(palace_id)

    @property
    def than_palace_id(self) -> str:
        """The cung Thân stands on, read off the chart's own ``than`` block.

        Returns ``""`` when the chart does not carry it, which the caller turns into an ``ERROR``
        completeness rather than quietly reading Mệnh instead. Substituting a different cung for a
        missing Thân is the failure mode this returns empty to prevent.
        """
        branch = ((self.chart or {}).get("than") or {}).get("branch")
        if branch is None:
            return ""
        try:
            return self.contexts.by_branch(int(branch)).palace_ref.palace_id
        except (pc.PalaceContextError, TypeError, ValueError):
            return ""

    @property
    def view_year(self) -> int | None:
        year = ((self.chart or {}).get("viewYear") or {}).get("year")
        return int(year) if year is not None else None

    def decade_ref(self, index: int | None = None) -> dict:
        """One decade PeriodRef out of the snapshot's own period model.

        ``index`` selects explicitly; omitting it takes the decade covering the viewing year, which
        is the only decade the report treats as current. Either way exactly one is returned — §16
        forbids a section that spans two.
        """
        rows = (self.snapshot.period_refs or {}).get(fr_periods.SYSTEM_TUVI_DECADE) or []
        if index is not None:
            for row in rows:
                if int(row.get("index", -1)) == int(index):
                    return dict(row)
            return {}
        year = self.view_year
        if year is None:
            return {}
        for row in rows:
            start = row.get("startYearInclusive")
            end = row.get("endYearInclusive")
            if start is not None and end is not None and int(start) <= year <= int(end):
                return dict(row)
        return {}

    def bazi_luck_ref(self) -> dict:
        rows = (self.snapshot.period_refs or {}).get(fr_periods.SYSTEM_BAZI_LUCK_PILLAR) or []
        year = self.view_year
        if year is None:
            return {}
        for row in rows:
            start = row.get("startYearInclusive")
            end = row.get("endYearInclusive")
            if start is not None and end is not None and int(start) <= year <= int(end):
                return dict(row)
        return {}


# --- Facet → category, the whole of the ranking ------------------------------------------------------------
#
# §15 in one table. A primary palace's own cell is PRIMARY; the things that happen *to* that cell —
# tứ hóa landing on it, Tuần/Triệt over it, a chính tinh borrowed into it — are DIRECT; the geometry
# that reads *with* it is STRUCTURAL_SUPPORT. A supporting palace contributes the same nine facets at
# CONTEXTUAL, because §7 forbids reducing a relevant cung to its resident stars.
#
# Note what is absent: no facet is promoted or demoted by what it contains. A tứ hóa facet holding
# Hóa Kỵ ranks exactly where one holding Hóa Lộc ranks, and an empty one ranks there too.

_PRIMARY_FACET_TYPES = {
    "self_palace": PRIMARY,
    "transformations": DIRECT,
    "void_modifiers": DIRECT,
    "borrowed_stars": DIRECT,
    "tam_hop": STRUCTURAL_SUPPORT,
    "opposition": STRUCTURAL_SUPPORT,
    "adjacency": STRUCTURAL_SUPPORT,
    "flank_patterns": STRUCTURAL_SUPPORT,
    "pattern_matches": STRUCTURAL_SUPPORT,
}

_FACET_REASONS = {
    "self_palace": REASON_PRIMARY_PALACE,
    "tam_hop": REASON_PALACE_TAM_HOP,
    "opposition": REASON_PALACE_OPPOSITION,
    "adjacency": REASON_PALACE_FLANK,
    "flank_patterns": REASON_PALACE_FLANK,
    "transformations": REASON_PALACE_TRANSFORMATION,
    "void_modifiers": REASON_PALACE_VOID,
    "borrowed_stars": REASON_PALACE_BORROWED_STAR,
    "pattern_matches": REASON_PATTERN_AFFECTS_PALACE,
}


def facet_relevance_type(facet_name: str, role: str) -> str:
    """The category one facet earns in one role. The only ranking decision in the engine."""
    if facet_name not in pc.FACET_NAMES:
        raise RelevanceError(f"facet lạ: {facet_name!r}")
    if role == PRIMARY:
        return _PRIMARY_FACET_TYPES[facet_name]
    if role == CONTEXTUAL:
        return CONTEXTUAL
    raise RelevanceError(f"vai trò cung lạ: {role!r}")


def facet_reason(facet_name: str, role: str) -> str:
    if facet_name == "self_palace" and role == CONTEXTUAL:
        return REASON_SUPPORTING_PALACE
    return _FACET_REASONS[facet_name]


# --- Selecting from one palace ----------------------------------------------------------------------------


def _record(ctx: RelevanceContext, section_id: str, subject_ref: str, fact_ids,
            relevance_type: str, reason_code: str, rule_id: str, layer_signature: str,
            claim_ids=(), reportability: str = "") -> RelevanceRecord:
    snap = ctx.snapshot
    ordered = tuple(sorted({str(f) for f in (fact_ids or ())}))
    return RelevanceRecord(
        relevance_id=_relevance_id(snap.semantic_snapshot_id, section_id, subject_ref, ordered,
                                   relevance_type, reason_code, rule_id, layer_signature),
        semantic_snapshot_id=snap.semantic_snapshot_id,
        section_id=section_id,
        subject_ref=subject_ref,
        fact_ids=ordered,
        claim_ids=tuple(sorted({str(c) for c in (claim_ids or ())})),
        relevance_type=relevance_type,
        reason_code=reason_code,
        rule_id=rule_id,
        layer_signature=layer_signature,
        reportability=reportability,
        provenance_hash=snap.provenance_hash,
    )


@dataclass(frozen=True)
class PeriodScope:
    """The one decade and the one year a section is bound to. Empty means "not period-scoped".

    Four fields, not two, because the canonical layer holds **two different kinds** of period-scoped
    fact and they must be matched differently:

    * ``palace_mapping`` carries an **exact** layer — ``DECADE#4``, ``ANNUAL:2026`` — one row per
      branch per board, never deduplicated. These are matched on the layer string, full stop. Decade
      2 and decade 4 can share a palace stem and still label the twelve branches differently, so a
      stem match here would import a *different board* into the section. That is exactly the
      adjacent-decade leakage §32 forbids, and it is invisible: the fact ids look plausible and the
      palace names are real, just for the wrong decade.
    * ``transformation`` carries a **bare** layer (``DECADE`` / ``ANNUAL``) and is deduplicated by
      cycle, so it is matched on the cycle recorded on the fact — by stem for a decade
      (see :func:`_cycle_stem`) and by year for a lưu niên.

    Decade and year are also kept apart from each other, because a decade running on Bính would
    otherwise swallow the year Bính.
    """

    decade_layer: str = ""
    decade_cycle: str = ""
    annual_layer: str = ""
    annual_cycle: str = ""


def _allowed_facts(ctx: RelevanceContext, definition: SectionDependencyDefinition, fact_ids,
                   scope: PeriodScope | None = None) -> tuple[str, ...]:
    """Drop every fact whose layer this section does not admit, and every fact from another period.

    Layer first, then period. Both are read off the fact itself, so a fact can never be admitted on
    the strength of where it was *used* rather than what it *is* — which is the whole content of
    §31 and §32.
    """
    index = ctx.fact_index
    keep: list[str] = []
    for fact_id in fact_ids or ():
        layer = fact_layer(fact_id, index)
        if layer not in definition.allowed_layers:
            continue
        raw = str(((index.get(str(fact_id)) or {}).get("layer")) or "")
        if scope is not None and layer == LAYER_DECADE and scope.decade_layer:
            if "#" in raw:
                if raw != scope.decade_layer:
                    continue
            else:
                cycle = _period_of_fact(fact_id, index)
                if cycle and _cycle_stem(cycle) != _cycle_stem(scope.decade_cycle):
                    continue
        if scope is not None and layer == LAYER_ANNUAL and scope.annual_layer:
            if ":" in raw:
                if raw != scope.annual_layer:
                    continue
            else:
                cycle = _period_of_fact(fact_id, index)
                if cycle and not cycle.startswith(f"{scope.annual_layer}:"):
                    continue
        keep.append(str(fact_id))
    return tuple(keep)


def _palace_records(ctx: RelevanceContext, definition: SectionDependencyDefinition,
                    palace_id: str, role: str, scope: PeriodScope | None = None
                    ) -> list[RelevanceRecord]:
    """§7 — the complete palace formula for one relevant cung, as nine records.

    All nine facets are emitted even when a facet is empty. That is the point: "we looked at the
    trine and it holds nothing" and "nobody looked at the trine" are different states, and a
    selection layer that only emits what it found cannot tell a downstream reader which one it is.
    Ranking happens *between* the facets, never by dropping one.
    """
    context = ctx.context_for(palace_id)
    if context is None:
        return []
    records: list[RelevanceRecord] = []
    ref_id = context.palace_ref.ref_id
    for facet_name in pc.FACET_NAMES:
        if facet_name == "pattern_matches":
            # Handled by the ontology pass, which knows each concept's reportability. Emitting a
            # single lump record here would put a DIAGNOSTIC_ONLY family in the same bucket as a
            # reportable cách, which §11 and §12 both forbid.
            continue
        facet = context.facet(facet_name)
        records.append(_record(
            ctx, definition.section_id, f"{ref_id}#{facet_name}",
            _allowed_facts(ctx, definition, facet.fact_ids, scope),
            facet_relevance_type(facet_name, role),
            facet_reason(facet_name, role),
            RULE_PALACE_FORMULA if facet_name != "self_palace"
            else (RULE_PRIMARY_PALACE if role == PRIMARY else RULE_SUPPORTING_PALACE),
            context.layer_signature,
        ))
    return records


def _concept_reportability(concept_id: str) -> str:
    try:
        return rp.reportability(concept_id)
    except rp.ReportabilityError:
        # An unregistered concept is not silently promoted. Diagnostic is the safe floor and is what
        # S2.7 already uses for anything it has not ruled on.
        return rp.DIAGNOSTIC_ONLY


def _ontology_records(ctx: RelevanceContext, definition: SectionDependencyDefinition,
                      palace_ids: tuple[str, ...] | None, role_by_palace: dict,
                      scope: PeriodScope | None = None,
                      base_type: str | None = None) -> list[RelevanceRecord]:
    """Pattern matches, star families, descriptive configurations and palace states (§12/§13).

    ``palace_ids`` of ``None`` means "every record on the board", which is what
    ``PATTERNS_AND_HIGHLIGHTS`` asks for; otherwise only records touching one of the section's own
    cung are selected, so a section never silently widens to the whole chart.

    Reportability decides the bucket and nothing else decides it. ``DIAGNOSTIC_ONLY`` — which today
    is both star families, every pattern family and every concept S2.7 has not ruled on — becomes a
    ``DIAGNOSTIC`` record: present for audit, structurally unable to reach ``allowed_claim_ids``.
    §12 is explicit that Phase 3D must not invent a "report the family when it touches Mệnh" policy,
    so there is no code path that could.
    """
    ontology = ctx.snapshot.ontology_set
    if ontology is None:
        return []
    records: list[RelevanceRecord] = []
    wanted = set(palace_ids) if palace_ids is not None else None

    def _touches(refs) -> tuple[str, ...]:
        return tuple(sorted({r.palace_id for r in refs or ()}))

    def _role_for(touched: tuple[str, ...]) -> str:
        if wanted is None:
            return PRIMARY
        roles = [role_by_palace[p] for p in touched if p in role_by_palace]
        return PRIMARY if PRIMARY in roles else CONTEXTUAL

    def _emit(concept_id: str, ontology_type: str, subject: str, fact_ids, refs,
              layer_signature: str) -> None:
        touched = _touches(refs)
        if wanted is not None and not (set(touched) & wanted):
            return
        reportability = _concept_reportability(concept_id)
        eligible = ontology_type in definition.allowed_ontology_types
        # Two independent gates, and either one is enough to make the record diagnostic: S2.7 says
        # the *concept* may not reach a narrative, and the registry says this *section* does not read
        # that ontology type. Neither can be overridden here — §12 forbids Phase 3D inventing a
        # policy that lets a family through, so there is no branch that could.
        relevance_type = (
            DIAGNOSTIC if (reportability == rp.DIAGNOSTIC_ONLY or not eligible)
            else (base_type or facet_relevance_type("pattern_matches", _role_for(touched)))
        )
        records.append(_record(
            ctx, definition.section_id, subject,
            _allowed_facts(ctx, definition, fact_ids, scope),
            DIAGNOSTIC if relevance_type == DIAGNOSTIC else relevance_type,
            REASON_PATTERN_AFFECTS_PALACE,
            RULE_ONTOLOGY_ELIGIBILITY,
            layer_signature,
            reportability=reportability,
        ))

    for match in ontology.pattern_matches:
        concept = v2.CONCEPTS.get(match.pattern_id)
        if concept is None or match.completeness == "ABSENT":
            # An ABSENT pattern points at no cung by construction, so there is nothing to be
            # relevant *to*. It stays in the ontology set as a scanned-and-not-found record.
            continue
        _emit(match.pattern_id, concept.ontology_type, match.pattern_match_id, match.fact_ids,
              match.affected_palace_refs, match.layer_signature)
    for family in ontology.star_families:
        _emit(family.family_id, v2.STAR_FAMILY, family.star_family_match_id,
              family.member_star_fact_ids, family.relevant_palace_refs, family.layer_signature)
    for config in ontology.descriptive_configurations:
        _emit(config.concept_id, v2.DESCRIPTIVE_CONFIGURATION, config.configuration_id,
              config.fact_ids, config.palace_refs, config.layer_signature)
    for state in ontology.palace_states:
        _emit(state.concept_id, v2.PALACE_STATE, state.palace_state_id,
              (state.state_fact_id,) if state.state_fact_id else state.fact_ids,
              (state.palace_ref,), state.layer_signature)
    return records


# --- §14: foundation ----------------------------------------------------------------------------------------


def _foundation_records(ctx: RelevanceContext, definition: SectionDependencyDefinition,
                        palace_ids: tuple[str, ...]) -> tuple[list[RelevanceRecord], list[str]]:
    """One facet of :class:`fate_reader.foundation.NatalFoundationContext`, referenced not copied."""
    context = ctx.snapshot.foundation_context
    records: list[RelevanceRecord] = []
    notes: list[str] = []
    if context is None:
        return records, ["thiếu NatalFoundationContext"]
    by_name = {facet.name: facet for facet in context.facets}
    for facet_name in definition.required_foundation_facets:
        facet = by_name.get(facet_name)
        if facet is None:
            notes.append(f"thiếu facet nền tảng {facet_name}")
            continue
        fact_ids = tuple(facet.fact_ids)
        if facet_name == FOUNDATION_FACET_TRANG_SINH:
            fact_ids = _trang_sinh_for(ctx, palace_ids, fact_ids)
        records.append(_record(
            ctx, definition.section_id, f"foundation:{facet_name}",
            _allowed_facts(ctx, definition, fact_ids),
            PRIMARY, REASON_FOUNDATION_COMPONENT, RULE_FOUNDATION_FACET, LAYER_NATAL,
        ))
        if facet.status == pc.STATUS_SOURCE_PENDING:
            notes.append(f"facet nền tảng {facet_name} còn treo nguồn")
    return records, notes


def _trang_sinh_for(ctx: RelevanceContext, palace_ids: tuple[str, ...],
                    fact_ids: tuple[str, ...]) -> tuple[str, ...]:
    """§14 — the Tràng Sinh stages standing on the section's core palaces, not all twelve.

    The stage facts are keyed by branch code (``tuvi_trang_sinh:HOI=TRANG_SINH``), and a palace's
    branch code is a property of its own :class:`PalaceRef`. So the filter is a join on branch, with
    no re-derivation of where any stage falls.
    """
    wanted = set()
    for palace_id in palace_ids:
        context = ctx.context_for(palace_id)
        if context is not None:
            wanted.add(context.palace_ref.branch_code)
    if not wanted:
        return ()
    return tuple(f for f in fact_ids if f.split(":", 1)[-1].split("=")[0] in wanted)


# --- §19/§20: Bát Tự -----------------------------------------------------------------------------------------


def _resolve_bazi_path(bazi: dict, path: str) -> Any:
    """Walk a dotted path into the frozen ``bazi`` block. Read-only, and it never computes.

    Written generically on purpose: a literal ``bazi["dayMasterStrength"]`` in this module would be
    an interpretation signal appearing in engine code, and :func:`interpretation_lint` would — quite
    correctly — refuse it. The paths live in data, where they are selections rather than decisions.
    """
    node: Any = bazi
    for part in str(path or "").split("."):
        if not part:
            return None
        if part.endswith("]") and "[" in part:
            key, _, raw_index = part.partition("[")
            if key:
                node = (node or {}).get(key) if isinstance(node, dict) else None
            try:
                index = int(raw_index.rstrip("]"))
            except ValueError:
                return None
            if not isinstance(node, list) or not -len(node) <= index < len(node):
                return None
            node = node[index]
            continue
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


#: Which paths into ``snapshot.bazi`` each domain names. Data, not code — see
#: :func:`_resolve_bazi_path` for why that distinction is load-bearing here.
BAZI_DOMAIN_PATHS = {
    BAZI_DOMAIN_DAY_MASTER: ("dayMaster", "dayMasterStrength.verdict", "dayMasterStrength.state",
                             "dayMasterStrength.strengthRuleId"),
    BAZI_DOMAIN_LUCK_PERIOD: ("luckRun.layer", "luckRun.startAge", "luckRun.termName"),
}


def _bazi_records(ctx: RelevanceContext, definition: SectionDependencyDefinition
                  ) -> tuple[list[RelevanceRecord], list[str]]:
    """Select Bát Tự facts by declared domain. Never a verdict, never a recalculation.

    ``BAZI_DOMAIN_MATCH`` says only "these Bát Tự facts belong to the same report topic". It does
    **not** say Bát Tự supports the Tử Vi reading — §19 is emphatic, and the four
    :data:`CROSS_CHECK_RESULTS` stay exactly where Phase 3C left them because nothing here writes
    one. A section with no declared domain selects nothing and says so, rather than reaching for the
    nearest plausible correspondence.
    """
    records: list[RelevanceRecord] = []
    notes: list[str] = []
    bazi = ctx.snapshot.bazi or {}
    if not definition.bazi_domains:
        if definition.undefined_bazi_note:
            notes.append(definition.undefined_bazi_note)
        return records, notes
    stem_ten_gods = bazi.get("stemTenGods") or {}
    group_names: dict[str, str] = {}
    for info in stem_ten_gods.values():
        if isinstance(info, dict) and info.get("groupId"):
            group_names.setdefault(str(info["groupId"]), str(info.get("group") or ""))

    for domain in definition.bazi_domains:
        paths: list[str] = []
        if domain in BAZI_DOMAIN_PATHS:
            paths.extend(BAZI_DOMAIN_PATHS[domain])
        group_id = BAZI_TEN_GOD_GROUP_IDS.get(domain)
        if group_id:
            group_name = group_names.get(group_id, "")
            if group_name:
                paths.extend([f"tenGodCounts.{group_name}", f"tenGodOccurrenceCount.{group_name}"])
        if domain == BAZI_DOMAIN_LUCK_PERIOD:
            luck = ctx.bazi_luck_ref()
            if luck.get("index") is not None:
                paths.append(f"luckRun.pillars[{int(luck['index'])}]")
        resolved = tuple(f"bazi:{p}" for p in paths if _resolve_bazi_path(bazi, p) is not None)
        if not resolved:
            notes.append(f"miền Bát Tự {domain} không giải được dữ kiện nào trong snapshot")
            continue
        records.append(_record(
            ctx, definition.section_id, f"bazi_domain:{domain}", resolved,
            CONTEXTUAL, REASON_BAZI_DOMAIN_MATCH, RULE_BAZI_DOMAIN, LAYER_BAZI,
        ))
    return records, notes


# --- §16/§17: periods ------------------------------------------------------------------------------------------


def _period_palace_id(ctx: RelevanceContext, layer_signature: str, palace_name: str) -> str:
    """Which branch a named cung stands on for one layer, read from ``palace_mapping`` facts.

    This is the whole of "the decade Mệnh palace" and "the annual Mệnh palace": a lookup in the
    canonical layer, which already holds one mapping fact per branch per layer. Nothing is rotated
    here.
    """
    for fact in ctx.fact_index.values():
        if fact.get("family") != "palace_mapping":
            continue
        if str(fact.get("layer")) != layer_signature:
            continue
        if str(fact.get("value")) != palace_name:
            continue
        branch = (fact.get("detail") or {}).get("branch")
        if branch is None:
            continue
        try:
            return ctx.contexts.by_branch(int(branch)).palace_ref.palace_id
        except (pc.PalaceContextError, TypeError, ValueError):
            return ""
    return ""




# --- §11/§18/§31/§32: which claims a section may use ------------------------------------------------------------


def _claim_layers(claim: fr_claims.ApprovedClaim) -> tuple[str, ...]:
    """The raw layer strings a claim declares — ``DECADE#4``, ``ANNUAL:2026``, ``UNSCOPED``…

    Raw, not normalised, because the *exact* one is what answers "is this the decade we are in?".
    Normalising first is precisely how a neighbouring decade's claim becomes indistinguishable from
    this one's.
    """
    signature = claim.layer_signature or {}
    if signature.get("layers") is not None:
        return tuple(str(layer) for layer in signature["layers"])
    out: list[str] = []
    for group in signature.get("signature") or ():
        out.extend(str(layer) for layer in group or ())
    return tuple(out)


def _claim_facts_resolve(claim: fr_claims.ApprovedClaim, selected: set,
                         derived: dict) -> bool:
    """Every fact the claim rests on is in the section, directly or through a derived fact's inputs.

    The derived case is real: ``palace_main_star_state`` is computed from ``star_position`` facts of
    the same cung and is not itself stored in the snapshot, so requiring literal membership would
    throw away every vô chính diệu claim in a section that plainly selected the cung.
    """
    for fact_id in claim.fact_ids:
        if fact_id in selected:
            continue
        inputs = derived.get(fact_id)
        if inputs and set(inputs) <= selected:
            continue
        return False
    return True


def _concept_source_pending(concept_id: str) -> bool:
    concept = v2.CONCEPTS.get(concept_id) if concept_id else None
    if concept is None:
        return False
    return "PENDING" in str(getattr(concept, "source_status", "") or "")


def _claim_admission(ctx: RelevanceContext, definition: SectionDependencyDefinition,
                     selected: set, narrative: set, scope: PeriodScope,
                     primary_direct: set) -> tuple[tuple[str, ...], tuple[str, ...], dict,
                                                   tuple[str, ...]]:
    """Split the claim set into what this section may assert, and what it may not, and why.

    A claim is a *candidate* only if it touches a fact the section selected. Claims about the rest
    of the chart are not "excluded" — they were never in the room, and listing all three hundred of
    them against every section would bury the handful of refusals that actually mean something.
    """
    claim_set = ctx.claim_set
    if claim_set is None:
        return (), (), {}, ()
    derived = claim_set.derived_facts or {}
    allowed: list[str] = []
    excluded: list[str] = []
    reasons: dict[str, str] = {}
    summary: list[str] = []

    for claim in claim_set.approved.values():
        facts = set(claim.fact_ids)
        touches = facts & selected
        if not touches:
            for fact_id in facts:
                inputs = derived.get(fact_id)
                if inputs and set(inputs) & selected:
                    touches = {fact_id}
                    break
        if not touches:
            continue

        reason = ""
        if not _claim_facts_resolve(claim, selected, derived):
            reason = EXCLUDED_NOT_IN_SECTION_DEPENDENCY
        elif not _claim_facts_resolve(claim, narrative, derived):
            # Every fact resolved, but at least one of them only ever appeared in a DIAGNOSTIC
            # record. §11: a diagnostic-only concept may be audited, never asserted.
            reason = EXCLUDED_DIAGNOSTIC_ONLY
        elif claim.reportability == rp.DIAGNOSTIC_ONLY or not claim.may_reach_main_brief:
            reason = EXCLUDED_DIAGNOSTIC_ONLY
        elif _concept_source_pending(claim.concept_id):
            reason = EXCLUDED_SOURCE_PENDING_ASSERTION
        else:
            for raw in _claim_layers(claim):
                if normalise_layer(raw) not in definition.allowed_layers:
                    reason = EXCLUDED_WRONG_LAYER
                    break
                if raw.startswith(f"{LAYER_DECADE}#") and scope.decade_layer:
                    if raw != scope.decade_layer:
                        reason = EXCLUDED_WRONG_PERIOD
                        break
                if raw.startswith(f"{LAYER_ANNUAL}:") and scope.annual_layer:
                    if raw != scope.annual_layer:
                        reason = EXCLUDED_WRONG_PERIOD
                        break

        if reason:
            excluded.append(claim.claim_id)
            reasons[claim.claim_id] = reason
            continue
        allowed.append(claim.claim_id)
        # §21 — the summary contract. A claim reaches the summary-safe set only when every fact it
        # rests on was selected at PRIMARY or DIRECT. It is a strict narrowing of the technical set
        # and never anything else, which is what makes :func:`assert_summary_subset` a real check
        # rather than a restatement.
        if _claim_facts_resolve(claim, primary_direct, derived):
            summary.append(claim.claim_id)

    for rejected in claim_set.rejected:
        if not (set(rejected.fact_ids) & selected):
            continue
        if rejected.claim_id in reasons:
            continue
        excluded.append(rejected.claim_id)
        reasons[rejected.claim_id] = (
            EXCLUDED_SOURCE_PENDING_ASSERTION
            if rejected.violation_code == fr_claims.VIOLATION_PATTERN_SOURCE_PENDING
            else EXCLUDED_NO_RELEVANCE_RULE
        )

    return (tuple(sorted(set(allowed))), tuple(sorted(set(excluded))), reasons,
            tuple(sorted(set(summary))))


# --- §23: completeness -------------------------------------------------------------------------------------------


def _completeness(errors: list[str], unsupported: list[str], pending: list[str]) -> str:
    """The honest verdict, worst first.

    ``ERROR`` beats everything: a section whose *required* dependency did not resolve is not a thin
    section, it is a broken one, and §23 exists so the two can never be confused. Below that,
    ``PARTIAL_UNSUPPORTED`` (something declared produced nothing) outranks ``PARTIAL_SOURCE_PENDING``
    (everything resolved, but rests on a module whose source is still open).
    """
    if errors:
        return ERROR
    if unsupported:
        return PARTIAL_UNSUPPORTED
    if pending:
        return PARTIAL_SOURCE_PENDING
    return COMPLETE


def _context_pending(ctx: RelevanceContext, palace_ids) -> list[str]:
    notes: list[str] = []
    for palace_id in palace_ids:
        context = ctx.context_for(palace_id)
        if context is None:
            continue
        if context.completeness.status == pc.COMPLETENESS_SOURCE_PENDING:
            notes.append(f"context cung {palace_id} còn treo nguồn")
    return notes


# --- Building one section ------------------------------------------------------------------------------------------


def build_section(snapshot: sn.UnifiedSemanticSnapshot, section_id: str, chart: dict, *,
                  claim_set: fr_claims.ClaimSet | None = None,
                  decade_index: int | None = None,
                  year: int | None = None) -> SectionRelevanceSet:
    """The Relevance Engine: one snapshot plus one section id in, one selection out.

    Deterministic and total. The same snapshot and the same section always produce the same set,
    down to the record ids, because every id is a hash over the decision and every decision is a
    lookup in the snapshot. No model is consulted — §25 — and there is no place in this function
    where one could be.
    """
    validate_registry()
    if section_id not in SECTION_DEPENDENCIES:
        raise RelevanceError(f"section id chưa khai: {section_id!r}")
    definition = SECTION_DEPENDENCIES[section_id]
    if claim_set is not None:
        claim_set.assert_bound_to(snapshot.semantic_snapshot_id)
    ctx = RelevanceContext(snapshot=snapshot, chart=chart or {}, claim_set=claim_set)

    records: list[RelevanceRecord] = []
    errors: list[str] = []
    unsupported: list[str] = []
    pending: list[str] = []
    scope = PeriodScope()
    period_ref: dict = {}

    # -- which cung this section reads, and in what role --------------------------------------------------
    role_by_palace: dict[str, str] = {}
    for palace_id in definition.primary_palaces:
        role_by_palace[palace_id] = PRIMARY
    for palace_id in definition.supporting_palaces:
        role_by_palace.setdefault(palace_id, CONTEXTUAL)
    if definition.than_role:
        than_palace = ctx.than_palace_id
        if not than_palace:
            errors.append("không xác định được cung an Thân")
        else:
            # Thân may land on a cung the section already reads. The stronger role wins, so a
            # supporting cung that also carries Thân is read as primary rather than demoting Thân.
            existing = role_by_palace.get(than_palace)
            if existing != PRIMARY:
                role_by_palace[than_palace] = definition.than_role

    if section_id == SECTION_DECADE:
        period_ref = ctx.decade_ref(decade_index)
        if not period_ref:
            errors.append("không có PeriodRef đại vận nào cho năm xem")
        else:
            layer_signature = f"{LAYER_DECADE}#{int(period_ref['index'])}"
            scope = PeriodScope(decade_layer=layer_signature,
                                decade_cycle=_cycle_id_for(ctx, layer_signature))
            menh = _period_palace_id(ctx, layer_signature, "Mệnh")
            if not menh:
                errors.append(f"không tìm được cung Mệnh của {layer_signature}")
            else:
                role_by_palace[menh] = PRIMARY
                for other in _tam_phuong_of(ctx, menh):
                    role_by_palace.setdefault(other, CONTEXTUAL)
            # The pool handed to the filter is *every* decade's palace mapping, not just this
            # decade's. That is deliberate: it makes the period filter load-bearing rather than
            # decorative, so a regression that weakened it would change this record's contents
            # instead of changing nothing. Pre-narrowing the pool would hide exactly the leak §32
            # is about.
            records.append(_record(
                ctx, section_id, f"period:{period_ref['periodId']}",
                _allowed_facts(ctx, definition,
                               _layer_facts(ctx, LAYER_DECADE, canon.FAMILY_PALACE_MAPPING), scope),
                CONTEXTUAL, REASON_PERIOD_ACTIVATES_PALACE, RULE_DECADE_SCOPE, layer_signature,
            ))
            records.append(_record(
                ctx, section_id, f"period_transformations:{period_ref['periodId']}",
                _allowed_facts(ctx, definition,
                               _layer_facts(ctx, LAYER_DECADE, canon.FAMILY_TRANSFORMATION), scope),
                DIRECT, REASON_PALACE_TRANSFORMATION, RULE_DECADE_SCOPE, layer_signature,
            ))

    elif section_id == SECTION_ANNUAL:
        chosen_year = int(year) if year is not None else ctx.view_year
        if chosen_year is None:
            errors.append("không có năm xem để buộc lớp lưu niên")
        else:
            period_ref = ctx.decade_ref(decade_index)
            if not period_ref:
                errors.append("lưu niên phải nằm trong một đại vận, nhưng không tìm được đại vận")
            annual_layer = f"{LAYER_ANNUAL}:{chosen_year}"
            decade_layer = (f"{LAYER_DECADE}#{int(period_ref['index'])}" if period_ref else "")
            scope = PeriodScope(
                decade_layer=decade_layer,
                decade_cycle=_cycle_id_for(ctx, decade_layer) if decade_layer else "",
                annual_layer=annual_layer,
                annual_cycle=_cycle_id_for(ctx, annual_layer),
            )
            menh = _period_palace_id(ctx, annual_layer, "Mệnh")
            if not menh:
                errors.append(f"không tìm được cung Mệnh của {annual_layer}")
            else:
                role_by_palace[menh] = PRIMARY
                for other in _tam_phuong_of(ctx, menh):
                    role_by_palace.setdefault(other, CONTEXTUAL)
            records.append(_record(
                ctx, section_id, f"annual:{chosen_year}",
                _allowed_facts(ctx, definition,
                               _layer_facts(ctx, LAYER_ANNUAL, canon.FAMILY_PALACE_MAPPING), scope),
                CONTEXTUAL, REASON_ANNUAL_ACTIVATES_PALACE, RULE_ANNUAL_SCOPE, annual_layer,
            ))
            records.append(_record(
                ctx, section_id, f"annual_transformations:{chosen_year}",
                _allowed_facts(ctx, definition,
                               _layer_facts(ctx, LAYER_ANNUAL, canon.FAMILY_TRANSFORMATION), scope),
                DIRECT, REASON_PALACE_TRANSFORMATION, RULE_ANNUAL_SCOPE, annual_layer,
            ))
            if decade_layer:
                records.append(_record(
                    ctx, section_id, f"period:{period_ref['periodId']}",
                    _allowed_facts(ctx, definition,
                                   _layer_facts(ctx, LAYER_DECADE, canon.FAMILY_PALACE_MAPPING),
                                   scope),
                    CONTEXTUAL, REASON_PERIOD_ACTIVATES_PALACE, RULE_DECADE_SCOPE, decade_layer,
                ))
            period_ref = {"decade": period_ref, "annualYear": chosen_year,
                          "annualLayer": annual_layer}

    elif section_id == SECTION_INPUT_AND_STRUCTURE:
        records.append(_record(
            ctx, section_id, "input_identity", (), PRIMARY, REASON_INPUT_IDENTITY,
            RULE_INPUT_IDENTITY, LAYER_UNSCOPED,
        ))
        for system, rows in sorted((snapshot.period_refs or {}).items()):
            for row in rows:
                records.append(_record(
                    ctx, section_id, f"period:{row['periodId']}", (), CONTEXTUAL,
                    REASON_PERIOD_SPAN, RULE_INPUT_IDENTITY,
                    LAYER_DECADE if system == fr_periods.SYSTEM_TUVI_DECADE else LAYER_BAZI,
                ))

    elif section_id == SECTION_PLAIN_LANGUAGE_SUMMARY:
        # §21 defines the contract and implements nothing. An empty set with a stated reason is the
        # honest shape: a summary section that quietly selected facts would be exactly the "raw
        # chart facts reach the summary model" leak the contract exists to prevent.
        unsupported.append(
            "§21: mới định nghĩa hợp đồng — SummaryAllowedClaimSet ⊆ TechnicalRelevantClaimSet; "
            "Phase 3D không dựng tóm tắt và không cấp dữ kiện thô cho lớp tóm tắt."
        )

    # -- foundation ---------------------------------------------------------------------------------------
    if definition.required_foundation_facets:
        foundation_records, notes = _foundation_records(
            ctx, definition, tuple(role_by_palace)
        )
        records.extend(foundation_records)
        for note in notes:
            (pending if "treo nguồn" in note else errors).append(note)

    # -- the palaces, whole ---------------------------------------------------------------------------------
    for palace_id in sorted(role_by_palace) if definition.palaces_select_context else ():
        role = role_by_palace[palace_id]
        palace_records = _palace_records(ctx, definition, palace_id, role, scope)
        if not palace_records:
            target = errors if role == PRIMARY else unsupported
            target.append(f"không dựng được PalaceReadingContext cho cung {palace_id}")
            continue
        records.extend(palace_records)
    pending.extend(_context_pending(ctx, role_by_palace))

    # -- ontology ------------------------------------------------------------------------------------------
    if definition.allowed_ontology_types:
        wanted = None if section_id == SECTION_PATTERNS_AND_HIGHLIGHTS else tuple(role_by_palace)
        records.extend(_ontology_records(ctx, definition, wanted, role_by_palace, scope,
                                         base_type=PRIMARY if wanted is None else None))

    # -- Bát Tự ---------------------------------------------------------------------------------------------
    bazi_records, bazi_notes = _bazi_records(ctx, definition)
    for note in bazi_notes:
        (unsupported if "không giải được" in note else pending).append(note)

    # -- claims ----------------------------------------------------------------------------------------------
    selected = {fid for record in records for fid in record.fact_ids}
    selected |= {fid for record in bazi_records for fid in record.fact_ids}
    narrative = {fid for record in records if record.relevance_type != DIAGNOSTIC
                 for fid in record.fact_ids}
    primary_direct = {fid for record in records if record.relevance_type in (PRIMARY, DIRECT)
                      for fid in record.fact_ids}
    allowed_claims, excluded_claims, exclusion_reasons, summary_claims = _claim_admission(
        ctx, definition, selected, narrative, scope, primary_direct
    )
    assert_summary_subset(allowed_claims, summary_claims)

    def _bucket(relevance_type: str) -> tuple[RelevanceRecord, ...]:
        return tuple(sorted((r for r in records if r.relevance_type == relevance_type),
                            key=lambda r: r.order_key))

    return SectionRelevanceSet(
        semantic_snapshot_id=snapshot.semantic_snapshot_id,
        provenance_hash=snapshot.provenance_hash,
        section_id=section_id,
        primary_records=_bucket(PRIMARY),
        direct_records=_bucket(DIRECT),
        structural_support_records=_bucket(STRUCTURAL_SUPPORT),
        contextual_records=_bucket(CONTEXTUAL),
        diagnostic_records=_bucket(DIAGNOSTIC),
        bazi_records=tuple(sorted(bazi_records, key=lambda r: r.order_key)),
        allowed_claim_ids=allowed_claims,
        summary_allowed_claim_ids=summary_claims,
        excluded_claim_ids=excluded_claims,
        exclusion_reasons=exclusion_reasons,
        completeness=_completeness(errors, unsupported, pending),
        completeness_detail=tuple(errors + unsupported + pending),
        period_ref=period_ref,
        registry_hash=registry_hash(),
    )


def _cycle_id_for(ctx: RelevanceContext, layer_signature: str) -> str:
    """The cycle id a layer runs on, read off that layer's own ``palace_mapping`` facts."""
    for fact in ctx.fact_index.values():
        if fact.get("family") == "palace_mapping" and str(fact.get("layer")) == layer_signature:
            return str((fact.get("detail") or {}).get("cycleId") or "")
    return ""


def _layer_facts(ctx: RelevanceContext, layer: str, family: str = "") -> tuple[str, ...]:
    """Every fact whose normalised layer is ``layer`` — the pool a period filter then narrows.

    ``family`` narrows it further. The period records name what they hold (``…_transformations``),
    and a record whose name says tứ hóa while its list also holds twelve palace labels is a small
    lie that a later reader would build on.
    """
    out: list[str] = []
    for fact_id, fact in ctx.fact_index.items():
        if normalise_layer(fact.get("layer")) != layer:
            continue
        if family and str(fact.get("family")) != family:
            continue
        out.append(fact_id)
    return tuple(sorted(out))


def _tam_phuong_of(ctx: RelevanceContext, palace_id: str) -> tuple[str, ...]:
    """The trine and the opposition of one cung, taken from its context's own facets.

    Geometry is never recomputed here: :class:`PalaceReadingContext` already carries the palace refs
    for tam hợp and xung, derived once by Phase 2 under a named rule.
    """
    context = ctx.context_for(palace_id)
    if context is None:
        return ()
    out: dict[str, None] = {}
    for facet_name in ("tam_hop", "opposition"):
        for ref in context.facet(facet_name).palace_refs:
            if ref.palace_id != palace_id:
                out.setdefault(ref.palace_id, None)
    return tuple(out)


def period_palace_id(ctx: RelevanceContext, layer_signature: str, palace_name: str) -> str:
    """Public door onto :func:`_period_palace_id`, for the Phase 4C period sections.

    Exposed rather than reimplemented. "Which cung is the đại vận Mệnh" has exactly one answer and
    it is a lookup in the canonical ``palace_mapping`` facts of that layer; a period module deriving
    it again would be the second palace resolver §5 forbids, and the two would disagree the first
    time one was edited.
    """
    return _period_palace_id(ctx, layer_signature, palace_name)


def layer_facts(ctx: RelevanceContext, layer: str, family: str = "") -> tuple[str, ...]:
    """Public door onto :func:`_layer_facts` — every fact of one normalised layer, one family."""
    return _layer_facts(ctx, layer, family)


def cycle_id_for(ctx: RelevanceContext, layer_signature: str) -> str:
    """Public door onto :func:`_cycle_id_for` — the ``sourceCycleId`` a layer runs on (Phase 4C §9)."""
    return _cycle_id_for(ctx, layer_signature)


def tam_phuong_of(ctx: RelevanceContext, palace_id: str) -> tuple[str, ...]:
    """Public door onto :func:`_tam_phuong_of` — tam hợp + xung, from the palace's own facets."""
    return _tam_phuong_of(ctx, palace_id)


def build_all(snapshot: sn.UnifiedSemanticSnapshot, chart: dict, *,
              claim_set: fr_claims.ClaimSet | None = None,
              decade_index: int | None = None,
              year: int | None = None) -> dict[str, SectionRelevanceSet]:
    """Every declared section of one chart, in registry order."""
    return {
        section_id: build_section(snapshot, section_id, chart, claim_set=claim_set,
                                  decade_index=decade_index, year=year)
        for section_id in SECTION_IDS
    }


# --- §26: debug artefacts, and nothing user-facing ---------------------------------------------------------------


def relevance_debug(sets: dict) -> dict:
    """``relevance_debug.json`` — the whole selection, auditable, and not a report.

    §26 is a hard boundary: Phase 3D does not rewrite the production narrative, reorder a section or
    touch the PDF. This is the only artefact it produces, and it exists so a human can read what the
    engine chose *before* Phase 4 composes anything from it.
    """
    ordered = [sets[s] for s in SECTION_IDS if s in sets]
    first = ordered[0] if ordered else None
    return {
        "engineId": ENGINE_ID,
        "engineVersion": ENGINE_VERSION,
        "registryId": REGISTRY_ID,
        "registryVersion": REGISTRY_VERSION,
        "registryHash": registry_hash(),
        "semanticSnapshotId": first.semantic_snapshot_id if first else "",
        "provenanceHash": first.provenance_hash if first else "",
        "mixedLayerSynthesis": MIXED_LAYER_SYNTHESIS,
        "claimIdMigration": CLAIM_ID_MIGRATION,
        "sections": [s.to_dict() for s in ordered],
        "counts": {
            s.section_id: {
                "primary": len(s.primary_records),
                "direct": len(s.direct_records),
                "structuralSupport": len(s.structural_support_records),
                "contextual": len(s.contextual_records),
                "diagnostic": len(s.diagnostic_records),
                "bazi": len(s.bazi_records),
                "allowedClaims": len(s.allowed_claim_ids),
                "summaryClaims": len(s.summary_allowed_claim_ids),
                "excludedClaims": len(s.excluded_claim_ids),
                "completeness": s.completeness,
            }
            for s in ordered
        },
    }


def relevance_debug_markdown(sets: dict) -> str:
    """``relevance_debug.md`` — the same content, readable. Still not a report."""
    ordered = [sets[s] for s in SECTION_IDS if s in sets]
    first = ordered[0] if ordered else None
    lines = [
        f"# Relevance debug — {ENGINE_ID} {ENGINE_VERSION}",
        "",
        f"- semantic_snapshot_id: `{first.semantic_snapshot_id if first else ''}`",
        f"- provenance_hash: `{first.provenance_hash if first else ''}`",
        f"- registry: `{REGISTRY_ID}@{REGISTRY_VERSION}` (hash `{registry_hash()}`)",
        f"- mixedLayerSynthesis: **{MIXED_LAYER_SYNTHESIS}**",
        "",
        "| section | completeness | primary | direct | support | contextual | diagnostic | bazi | claims |",
        "| ------- | ------------ | ------- | ------ | ------- | ---------- | ---------- | ---- | ------ |",
    ]
    for s in ordered:
        lines.append(
            f"| `{s.section_id}` | {s.completeness} | {len(s.primary_records)} | "
            f"{len(s.direct_records)} | {len(s.structural_support_records)} | "
            f"{len(s.contextual_records)} | {len(s.diagnostic_records)} | "
            f"{len(s.bazi_records)} | {len(s.allowed_claim_ids)} |"
        )
    for s in ordered:
        if not s.completeness_detail and not s.excluded_claim_ids:
            continue
        lines.extend(["", f"## {s.section_id}"])
        for note in s.completeness_detail:
            lines.append(f"- completeness: {note}")
        buckets: dict[str, int] = {}
        for reason in s.exclusion_reasons.values():
            buckets[reason] = buckets.get(reason, 0) + 1
        for reason in sorted(buckets):
            lines.append(f"- loại trừ {reason}: {buckets[reason]} claim")
    return "\n".join(lines) + "\n"


# --- §8/§35: the lint that keeps interpretation out of the selection layer -------------------------------------------


def interpretation_lint(source: str = "", path: str = "") -> list[str]:
    """Fail if relevance code *reads* an interpretation signal. The executable half of §8.

    Scope, stated precisely so it cannot be over-read: this walks identifiers (``x.brightness``,
    ``brightness = …``), subscripts with a literal key (``fact["brightness"]``) and
    ``.get("brightness")`` calls. It deliberately does **not** flag prose in docstrings, or a signal
    name appearing as data — :data:`BAZI_DOMAIN_PATHS` names ``dayMasterStrength`` because §19 lets
    the finance topic *select* the day-master verdict as a Bát Tự fact, and selecting a fact is not
    the same act as consulting it to rank one.

    What it does catch is the failure that has no other symptom: an engine that quietly starts
    reading brightness, tứ hóa polarity, cát/sát, Tuần–Triệt, qualification status or Bát Tự
    strength, and thereby answers "what is important here?" while claiming to answer "what is
    relevant here?". That produces no exception and no visibly wrong output. It just produces a
    different selection, and nobody can tell.
    """
    if not source:
        target = Path(path) if path else Path(__file__)
        source = target.read_text(encoding="utf-8")
    tree = ast.parse(source)
    found: list[str] = []

    def _flag(name: str, node: ast.AST, how: str) -> None:
        if str(name) in INTERPRETATION_SIGNALS:
            found.append(f"dòng {getattr(node, 'lineno', 0)}: {how} {name!r}")

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            _flag(node.attr, node, "đọc thuộc tính")
        elif isinstance(node, ast.Name):
            _flag(node.id, node, "dùng tên")
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
            if isinstance(node.slice.value, str):
                _flag(node.slice.value, node, "tra khóa")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "get" and node.args and isinstance(node.args[0], ast.Constant):
                if isinstance(node.args[0].value, str):
                    _flag(node.args[0].value, node, "gọi .get")
    return found


def assert_no_interpretation(path: str = "") -> None:
    violations = interpretation_lint(path=path)
    if violations:
        raise RelevanceLeak(
            "lớp liên quan đang đọc tín hiệu diễn giải — §8 cấm dùng độ sáng, tứ hóa, cát/sát, "
            f"Tuần–Triệt, định phẩm hay mạnh yếu Bát Tự để tính liên quan: {violations}"
        )


def policy_registry() -> dict:
    """Everything a reviewer needs to see the policy without reading the code."""
    return {
        "engineId": ENGINE_ID,
        "engineVersion": ENGINE_VERSION,
        "relevanceTypes": list(RELEVANCE_TYPES),
        "reasonCodes": list(REASON_CODES),
        "exclusionReasons": list(EXCLUSION_REASONS),
        "completenessStates": list(COMPLETENESS_STATES),
        "authorities": list(RELEVANCE_AUTHORITIES),
        "baziDomains": list(BAZI_DOMAINS),
        "crossCheckResults": list(CROSS_CHECK_RESULTS),
        "mixedLayerSynthesis": MIXED_LAYER_SYNTHESIS,
        "claimIdMigration": CLAIM_ID_MIGRATION,
        "interpretationSignals": sorted(INTERPRETATION_SIGNALS),
        "registryHash": registry_hash(),
    }
