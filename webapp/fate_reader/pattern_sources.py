"""Source Locking S2 — where a **pattern definition** comes from, as opposed to where a star sits.

S1 found a category error, and this module exists to make it impossible rather than to correct it in
prose. Every :class:`~fate_reader.patterns.PatternDefinition` in the shipped registry cites
``FR_AN_SAO_CLASSICAL_v1.0`` — the **star placement** source. That source supports one proposition:

    "Given this birth data, this star sits in this cell."

It does not, and cannot, support the proposition a pattern definition actually makes:

    "These stars, in this geometry, under these positional conditions, are what this named
    structure *is*."

Those are different claims about different things, and a source for the first is not weak evidence
for the second — it is evidence for something else entirely. So sources are **scoped** here
(:data:`SCOPES`), each source declares the scopes it can carry (:data:`SOURCE_SCOPES`), and
:func:`assert_scope` raises :class:`ScopeViolation` when a placement source is offered as a
definition source. The guard runs at import over every record in this module.

**This module changes no detection.** It does not import into the engine's decision path, it holds no
geometry the engine reads, and nothing here can move a ``COMPLETE`` to a ``PARTIAL``. It is a
provenance ledger sitting beside :mod:`fate_reader.patterns`, reading its definitions and recording
what a source does and does not say about each one. When a trustworthy source disagrees with the
engine, the answer is :data:`DEF_ENGINE_SOURCE_MISMATCH` and an exact description of the difference —
never an edit to the engine. Semantic correction is a later phase and needs explicit review.

Three refusals are structural rather than editorial:

* **A status cannot be asserted, only derived.** :func:`definition_status` computes from the evidence
  on file. There is no field to write ``VERIFIED`` into, so no reviewer can raise a status by
  deciding to.
* **``VERIFIED`` needs the whole chain.** Edition, page/section, an exact proposition, a school, a
  ``DIRECT`` support tier, a reviewer who marked it ``VERIFIED`` — and geometry stated explicitly. A
  source that names the star family but not the geometry yields
  :data:`DEF_PARTIALLY_VERIFIED`, permanently, however good the book is.
* **A conflict cannot be resolved by preference.** Two direct sources that disagree give
  :data:`DEF_SOURCE_CONFLICT`, and the recommendation goes to a human.

The intended result of S2 is a small number of verified definitions and an honest map of everything
else. Optimising for the count is the failure mode; see ``s2_summary.md``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from . import patterns as pt, synthesis

# --- Source scope ---------------------------------------------------------------------------------

#: A source supports a proposition of one of these kinds. The whole of S1's finding is that these are
#: not interchangeable, and that the difference is invisible once a source id is copied.
SCOPE_STAR_PLACEMENT = "STAR_PLACEMENT"
SCOPE_PATTERN_DEFINITION = "PATTERN_DEFINITION"
SCOPE_PALACE_ROTATION = "PALACE_ROTATION"
SCOPE_BRANCH_RELATION = "BRANCH_RELATION"
SCOPE_TRANSFORMATION = "TRANSFORMATION"
SCOPE_VOID_RULE = "VOID_RULE"
SCOPE_BRIGHTNESS = "BRIGHTNESS"
SCOPE_QUALIFICATION = "QUALIFICATION"
SCOPE_PRODUCT_POLICY = "PRODUCT_POLICY"

SCOPES = (
    SCOPE_STAR_PLACEMENT,
    SCOPE_PATTERN_DEFINITION,
    SCOPE_PALACE_ROTATION,
    SCOPE_BRANCH_RELATION,
    SCOPE_TRANSFORMATION,
    SCOPE_VOID_RULE,
    SCOPE_BRIGHTNESS,
    SCOPE_QUALIFICATION,
    SCOPE_PRODUCT_POLICY,
)

#: What each known source id is entitled to support. Deliberately narrow: a source absent from this
#: table carries no scope at all, so an unknown id can never satisfy a definition by default.
SOURCE_SCOPES: dict[str, tuple[str, ...]] = {
    synthesis.MODULES["star_placement_source"]["id"]: (SCOPE_STAR_PLACEMENT,),
    synthesis.MODULES["palace_rotation_source"]["id"]: (SCOPE_PALACE_ROTATION,),
    synthesis.MODULES["void_rule_source"]["id"]: (SCOPE_VOID_RULE,),
    synthesis.MODULES["transformation_mapping_source"]["id"]: (SCOPE_TRANSFORMATION,),
    synthesis.MODULES["brightness_source"]["id"]: (SCOPE_BRIGHTNESS,),
    synthesis.MODULES["synthesis_policy"]["id"]: (SCOPE_PRODUCT_POLICY,),
    "FR_BRANCH_RELATION_CANONICAL_v1.0": (SCOPE_BRANCH_RELATION,),
}


class ScopeViolation(ValueError):
    """A source was cited for a proposition it does not support."""


def source_scopes(source_id: str) -> tuple[str, ...]:
    """The scopes ``source_id`` may support — empty for anything not declared."""
    return SOURCE_SCOPES.get(str(source_id), ())


def assert_scope(source_id: str, scope: str) -> None:
    """Raise :class:`ScopeViolation` unless ``source_id`` is declared to carry ``scope``.

    This is the guard S1 asked for. It is deliberately total: an unknown source id fails, because
    "we have not said what this proves" and "this proves anything" must not be the same state.
    """
    if scope not in SCOPES:
        raise ScopeViolation(f"scope không hợp lệ: {scope!r}. Chỉ có {', '.join(SCOPES)}.")
    allowed = source_scopes(source_id)
    if not allowed:
        raise ScopeViolation(
            f"nguồn {source_id!r} chưa khai scope nào — không thể dùng để chứng minh {scope}."
        )
    if scope not in allowed:
        raise ScopeViolation(
            f"nguồn {source_id!r} chỉ chứng minh {', '.join(allowed)}, không chứng minh {scope}. "
            f"Nguồn an sao không phải nguồn định nghĩa cách cục."
        )


# --- Vocabulary -----------------------------------------------------------------------------------

AUDIT_ID = "FR_PATTERN_SOURCE_AUDIT_S2"
AUDIT_VERSION = "1.0"
AUDIT_TRACK = "SOURCE_LOCKING_S2"

#: How strongly one evidence record supports the definition proposition.
SUPPORT_DIRECT = "DIRECT"      # the source states this definition, including its geometry
SUPPORT_PARTIAL = "PARTIAL"    # states part of it — usually the stars but not the geometry
SUPPORT_INDIRECT = "INDIRECT"  # only useful for locating a primary source; never verifies
SUPPORT_NONE = "NONE"
SUPPORT_TIERS = (SUPPORT_DIRECT, SUPPORT_PARTIAL, SUPPORT_INDIRECT, SUPPORT_NONE)

REVIEW_VERIFIED = "VERIFIED"
REVIEW_NEEDS_REVIEW = "NEEDS_REVIEW"
REVIEW_CONFLICT = "CONFLICT"
REVIEW_STATES = (REVIEW_VERIFIED, REVIEW_NEEDS_REVIEW, REVIEW_CONFLICT)

#: Evidence quality of the *record itself*, kept separate from how strongly it supports the claim: a
#: perfectly transcribed forum post is a high-fidelity copy of an uncitable thing.
TIER_PRIMARY = "PRIMARY_TEXT"          # the classical text, section named
TIER_SECONDARY = "SECONDARY_WORK"      # a published book naming its own source
TIER_TERTIARY = "UNATTRIBUTED"         # blog, forum, snippet, AI summary — locating only
TIERS = (TIER_PRIMARY, TIER_SECONDARY, TIER_TERTIARY)

#: Per-pattern definition status. Derived, never written — see :func:`definition_status`.
DEF_VERIFIED = "VERIFIED"
DEF_PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
DEF_SOURCE_PENDING = "SOURCE_PENDING"
DEF_SOURCE_CONFLICT = "SOURCE_CONFLICT"
DEF_ENGINE_SOURCE_MISMATCH = "ENGINE_SOURCE_MISMATCH"
DEF_SOURCE_NOT_FOUND = "SOURCE_NOT_FOUND"
DEF_STATES = (
    DEF_VERIFIED,
    DEF_PARTIALLY_VERIFIED,
    DEF_SOURCE_PENDING,
    DEF_SOURCE_CONFLICT,
    DEF_ENGINE_SOURCE_MISMATCH,
    DEF_SOURCE_NOT_FOUND,
)

#: Field-level comparison between what the engine implements and what a source states.
CMP_MATCH = "MATCH"
CMP_MISMATCH = "MISMATCH"
CMP_UNKNOWN = "UNKNOWN"       # the source does not say — never counted as agreement
CMP_STATES = (CMP_MATCH, CMP_MISMATCH, CMP_UNKNOWN)

OVERALL_MATCH = "MATCH"
OVERALL_PARTIAL_MATCH = "PARTIAL_MATCH"
OVERALL_ENGINE_SOURCE_MISMATCH = "ENGINE_SOURCE_MISMATCH"
OVERALL_SOURCE_CONFLICT = "SOURCE_CONFLICT"
OVERALL_SOURCE_NOT_FOUND = "SOURCE_NOT_FOUND"
OVERALL_STATES = (
    OVERALL_MATCH,
    OVERALL_PARTIAL_MATCH,
    OVERALL_ENGINE_SOURCE_MISMATCH,
    OVERALL_SOURCE_CONFLICT,
    OVERALL_SOURCE_NOT_FOUND,
)

#: Geometry vocabulary for what a *source* says, kept as the engine's names plus the honest
#: ``UNKNOWN`` — so "the book does not state the geometry" is representable and cannot be rounded to
#: whatever the engine happens to do.
GEOM_UNKNOWN = "UNKNOWN"
GEOM_STAR_FAMILY_ONLY = "STAR_FAMILY_ONLY"
SOURCE_GEOMETRIES = pt.GEOMETRY_TYPES + (GEOM_UNKNOWN, GEOM_STAR_FAMILY_ONLY)

#: The classification question §15 asks about vô chính diệu, kept as data rather than an opinion.
CLASS_PATTERN = "PATTERN_DEFINITION"
CLASS_PALACE_STATE = "PALACE_STATE"
CLASS_BOTH = "BOTH"
CLASS_UNRESOLVED = "UNRESOLVED"
CLASSIFICATIONS = (CLASS_PATTERN, CLASS_PALACE_STATE, CLASS_BOTH, CLASS_UNRESOLVED)


# --- Works and editions ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceWork:
    """One bibliographic work, and the scopes a citation of it could support.

    ``scopes`` is what the work *is about*, not what we have checked. A work may be entitled to carry
    ``PATTERN_DEFINITION`` and still verify nothing, because no page has been read.
    """

    source_id: str
    title: str
    author: str
    school: str
    scopes: tuple[str, ...]
    language: str = "vi"
    note: str = ""

    def __post_init__(self) -> None:
        for scope in self.scopes:
            if scope not in SCOPES:
                raise ScopeViolation(f"{self.source_id}: scope không hợp lệ {scope!r}")

    def to_dict(self) -> dict:
        return {
            "sourceId": self.source_id,
            "title": self.title,
            "author": self.author,
            "school": self.school,
            "scopes": list(self.scopes),
            "language": self.language,
            "note": self.note,
        }


EDITION_RECOMMENDED = "RECOMMENDED"
EDITION_ACCEPTABLE = "ACCEPTABLE"
EDITION_NOT_RECOMMENDED = "NOT_RECOMMENDED"
EDITION_INSUFFICIENT = "INSUFFICIENT_METADATA"
EDITION_STATES = (EDITION_RECOMMENDED, EDITION_ACCEPTABLE, EDITION_NOT_RECOMMENDED,
                  EDITION_INSUFFICIENT)


@dataclass(frozen=True)
class EditionCandidate:
    """A printing that a page/section citation could be locked to — or the reasons it cannot be."""

    candidate_id: str
    work: str
    author: str
    publisher: str
    year: str
    edition: str
    provenance_quality: str
    completeness: str
    scan_quality: str
    stable_pagination: str
    availability_for_audit: str
    known_reprint_variation: str
    recommendation: str
    evidence_tier: str
    note: str = ""
    urls: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.recommendation not in EDITION_STATES:
            raise ValueError(f"{self.candidate_id}: recommendation không hợp lệ {self.recommendation!r}")
        if self.evidence_tier not in TIERS:
            raise ValueError(f"{self.candidate_id}: evidence_tier không hợp lệ {self.evidence_tier!r}")

    def to_dict(self) -> dict:
        return {
            "candidateId": self.candidate_id,
            "work": self.work,
            "author": self.author,
            "publisher": self.publisher,
            "year": self.year,
            "edition": self.edition,
            "provenanceQuality": self.provenance_quality,
            "completeness": self.completeness,
            "scanQuality": self.scan_quality,
            "stablePagination": self.stable_pagination,
            "availabilityForAudit": self.availability_for_audit,
            "knownReprintVariation": self.known_reprint_variation,
            "recommendation": self.recommendation,
            "evidenceTier": self.evidence_tier,
            "note": self.note,
            "urls": list(self.urls),
        }


# --- Evidence -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PatternDefinitionEvidence:
    """One source record supporting (or failing to support) one pattern's **definition**.

    The scope check runs in the constructor, so a placement source cannot be recorded here at all —
    the category error is unrepresentable rather than discouraged.
    """

    evidence_id: str
    pattern_id: str
    proposition: str
    source_id: str
    title: str
    author: str
    edition: str
    publisher: str
    publication_year: str
    page_or_section: str
    school: str
    support: str
    evidence_tier: str
    reviewer_status: str
    states_geometry: bool = False
    notes: str = ""
    urls: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.support not in SUPPORT_TIERS:
            raise ValueError(f"{self.evidence_id}: support không hợp lệ {self.support!r}")
        if self.reviewer_status not in REVIEW_STATES:
            raise ValueError(f"{self.evidence_id}: reviewer_status không hợp lệ {self.reviewer_status!r}")
        if self.evidence_tier not in TIERS:
            raise ValueError(f"{self.evidence_id}: evidence_tier không hợp lệ {self.evidence_tier!r}")
        if self.pattern_id not in pt.DEFINITIONS:
            raise ValueError(f"{self.evidence_id}: cách cục không có trong registry: {self.pattern_id!r}")
        assert_scope(self.source_id, SCOPE_PATTERN_DEFINITION)
        if self.reviewer_status == REVIEW_VERIFIED:
            # The whole chain, or it is not verified. Checked here so a reviewer cannot mark a record
            # verified and leave the locating information for later — later is where it never lands.
            missing = [
                name for name, value in (
                    ("edition", self.edition),
                    ("page_or_section", self.page_or_section),
                    ("proposition", self.proposition),
                    ("school", self.school),
                ) if not str(value).strip()
            ]
            if missing:
                raise ValueError(
                    f"{self.evidence_id}: VERIFIED nhưng thiếu {', '.join(missing)} — "
                    f"chuỗi dẫn nguồn phải đủ ấn bản + trang/mục + mệnh đề + trường phái"
                )
            if self.support != SUPPORT_DIRECT:
                raise ValueError(
                    f"{self.evidence_id}: VERIFIED nhưng support={self.support} — chỉ DIRECT mới đủ"
                )
            if self.evidence_tier == TIER_TERTIARY:
                raise ValueError(
                    f"{self.evidence_id}: VERIFIED từ nguồn không rõ xuất xứ — blog/forum/AI summary "
                    f"chỉ dùng để định vị nguồn gốc, không dùng để xác nhận"
                )

    def to_dict(self) -> dict:
        return {
            "evidenceId": self.evidence_id,
            "patternId": self.pattern_id,
            "proposition": self.proposition,
            "sourceId": self.source_id,
            "title": self.title,
            "author": self.author,
            "edition": self.edition,
            "publisher": self.publisher,
            "publicationYear": self.publication_year,
            "pageOrSection": self.page_or_section,
            "school": self.school,
            "support": self.support,
            "evidenceTier": self.evidence_tier,
            "reviewerStatus": self.reviewer_status,
            "statesGeometry": self.states_geometry,
            "notes": self.notes,
            "urls": list(self.urls),
        }


# --- What a source says, and what the engine does -------------------------------------------------


@dataclass(frozen=True)
class SourcedDefinition:
    """The definition as a source states it. Every unknown stays ``UNKNOWN``; nothing is inferred."""

    pattern_id: str
    required_stars: tuple[str, ...] = ()
    geometry: str = GEOM_UNKNOWN
    positional_conditions: tuple[str, ...] = ()
    resident_policy: str = CMP_UNKNOWN
    borrowed_policy: str = CMP_UNKNOWN
    layer_scope: str = CMP_UNKNOWN
    named_forms: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    note: str = ""

    def __post_init__(self) -> None:
        if self.geometry not in SOURCE_GEOMETRIES:
            raise ValueError(f"{self.pattern_id}: geometry nguồn không hợp lệ {self.geometry!r}")

    @property
    def states_geometry(self) -> bool:
        return self.geometry not in (GEOM_UNKNOWN, GEOM_STAR_FAMILY_ONLY)

    def to_dict(self) -> dict:
        return {
            "patternId": self.pattern_id,
            "requiredStars": list(self.required_stars),
            "geometry": self.geometry,
            "statesGeometry": self.states_geometry,
            "positionalConditions": list(self.positional_conditions),
            "residentPolicy": self.resident_policy,
            "borrowedPolicy": self.borrowed_policy,
            "layerScope": self.layer_scope,
            "namedForms": list(self.named_forms),
            "evidenceIds": list(self.evidence_ids),
            "note": self.note,
        }


def engine_definition(pattern_id: str) -> dict:
    """What the engine implements today, read straight off :mod:`fate_reader.patterns`.

    Extracted rather than re-typed, so the comparison can never drift from the shipped registry —
    the failure that would make this whole audit decorative.
    """
    definition = pt.DEFINITIONS[pattern_id]
    return {
        "patternId": definition.pattern_id,
        "version": definition.version,
        "nameVi": definition.name_vi,
        "requiredStars": list(definition.required_stars),
        "requiredStarNames": [pt.canon.ALL_STAR_NAMES[c] for c in definition.required_stars],
        "geometry": definition.geometry_type,
        "geometryMembers": str(definition.required_geometry.get("members") or ""),
        "requiredBranches": list(definition.required_branches),
        "flankPair": definition.flank_pair,
        "residentStarRequirement": definition.resident_star_requirement,
        "borrowedStarPolicy": definition.borrowed_star_policy,
        "layerScope": list(definition.allowed_layers),
        "currentSourceId": definition.source_id,
        "currentSourceScopes": list(source_scopes(definition.source_id)),
        "authority": definition.authority,
        "sourceStatus": definition.source_status,
        "detectionRuleId": definition.detection_rule_id,
        "supported": definition.supported,
        "note": definition.note,
    }


@dataclass(frozen=True)
class PatternDefinitionAudit:
    """One pattern's whole S2 record: what the engine does, what sources say, and the gap."""

    pattern_id: str
    sourced: SourcedDefinition
    evidence: tuple[PatternDefinitionEvidence, ...] = ()
    conflict_note: str = ""
    school_interaction: str = ""
    classification: str = CLASS_PATTERN
    product_decision: str = ""
    proposed_definition: str = ""
    recommended_action: str = ""

    def __post_init__(self) -> None:
        if self.classification not in CLASSIFICATIONS:
            raise ValueError(f"{self.pattern_id}: classification không hợp lệ {self.classification!r}")
        for record in self.evidence:
            if record.pattern_id != self.pattern_id:
                raise ValueError(
                    f"{self.pattern_id}: bằng chứng {record.evidence_id} thuộc cách {record.pattern_id}"
                )

    # -- comparison -------------------------------------------------------------------------------

    def comparison(self) -> dict:
        """Field-by-field, with ``UNKNOWN`` wherever the source is silent."""
        engine = engine_definition(self.pattern_id)
        sourced = self.sourced

        stars = CMP_UNKNOWN
        if sourced.required_stars:
            stars = (CMP_MATCH if tuple(sorted(sourced.required_stars))
                     == tuple(sorted(engine["requiredStars"])) else CMP_MISMATCH)
        geometry = CMP_UNKNOWN
        if sourced.states_geometry:
            geometry = CMP_MATCH if sourced.geometry == engine["geometry"] else CMP_MISMATCH
        positional = CMP_UNKNOWN
        if sourced.positional_conditions:
            engine_positional = bool(engine["requiredBranches"])
            positional = CMP_MATCH if engine_positional else CMP_MISMATCH
        elif sourced.states_geometry:
            # The source states geometry and names no positional condition; the engine agrees only if
            # it does not impose one of its own.
            positional = CMP_MATCH if not engine["requiredBranches"] else CMP_MISMATCH

        fields = {
            "starsMatch": stars,
            "geometryMatch": geometry,
            "positionalConstraintsMatch": positional,
            "residentPolicyMatch": sourced.resident_policy,
            "borrowedPolicyMatch": sourced.borrowed_policy,
            "layerScopeMatch": sourced.layer_scope,
        }
        return {
            "patternId": self.pattern_id,
            "engineDefinition": engine,
            "sourcedDefinition": sourced.to_dict(),
            **fields,
            "overallStatus": self._overall(fields),
        }

    def _overall(self, fields: dict) -> str:
        values = list(fields.values())
        if self.conflict_note:
            return OVERALL_SOURCE_CONFLICT
        if not self.evidence or all(v == CMP_UNKNOWN for v in values):
            return OVERALL_SOURCE_NOT_FOUND
        if CMP_MISMATCH in values:
            return OVERALL_ENGINE_SOURCE_MISMATCH
        if all(v == CMP_MATCH for v in values):
            return OVERALL_MATCH
        return OVERALL_PARTIAL_MATCH

    # -- status -----------------------------------------------------------------------------------

    def status(self) -> str:
        """Derived from the evidence and the comparison. There is no field to override it with."""
        overall = self.comparison()["overallStatus"]
        if overall == OVERALL_SOURCE_CONFLICT:
            return DEF_SOURCE_CONFLICT
        if any(e.reviewer_status == REVIEW_CONFLICT for e in self.evidence):
            return DEF_SOURCE_CONFLICT
        if overall == OVERALL_ENGINE_SOURCE_MISMATCH:
            return DEF_ENGINE_SOURCE_MISMATCH
        if overall == OVERALL_SOURCE_NOT_FOUND:
            if not self.evidence:
                return DEF_SOURCE_NOT_FOUND
            # Evidence that the definition is *not* in the sources searched is a finding, not a gap:
            # "we looked in the primary text and this name is not defined there" is worth more than
            # "nobody has looked yet", and collapsing the two loses the whole value of having looked.
            if all(e.support == SUPPORT_NONE for e in self.evidence):
                return DEF_SOURCE_NOT_FOUND
            return DEF_SOURCE_PENDING
        verified = [
            e for e in self.evidence
            if e.reviewer_status == REVIEW_VERIFIED and e.support == SUPPORT_DIRECT
            and e.states_geometry
        ]
        if verified and overall == OVERALL_MATCH:
            return DEF_VERIFIED
        if any(e.support in (SUPPORT_DIRECT, SUPPORT_PARTIAL) for e in self.evidence):
            return DEF_PARTIALLY_VERIFIED
        return DEF_SOURCE_PENDING

    def to_dict(self) -> dict:
        comparison = self.comparison()
        return {
            "patternId": self.pattern_id,
            "nameVi": pt.DEFINITIONS[self.pattern_id].name_vi,
            "engineSupported": pt.DEFINITIONS[self.pattern_id].supported,
            "status": self.status(),
            "classification": self.classification,
            "comparison": comparison,
            "evidence": [e.to_dict() for e in self.evidence],
            "evidenceCount": len(self.evidence),
            "conflictNote": self.conflict_note,
            "schoolInteraction": self.school_interaction,
            "productDecision": self.product_decision,
            "proposedDefinition": self.proposed_definition,
            "recommendedAction": self.recommended_action,
        }


# --- The scope audit ------------------------------------------------------------------------------


def scope_findings() -> list[dict]:
    """Every shipped definition, and whether the source it cites can carry a definition claim.

    This is S1's finding turned into a list rather than a sentence: for each of the 17 definitions,
    the source id it currently names, the scopes that source actually has, and the verdict.
    """
    findings: list[dict] = []
    for definition in pt.DEFINITION_LIST:
        source_id = definition.source_id
        scopes = source_scopes(source_id)
        if not source_id:
            verdict, detail = "NO_SOURCE", "định nghĩa không trích nguồn nào"
        elif SCOPE_PATTERN_DEFINITION in scopes:
            verdict, detail = "IN_SCOPE", "nguồn có scope định nghĩa cách cục"
        elif scopes:
            verdict, detail = (
                "SCOPE_VIOLATION",
                f"nguồn chỉ chứng minh {', '.join(scopes)} — đây là nguồn {scopes[0]}, "
                f"không phải nguồn định nghĩa cách cục",
            )
        else:
            verdict, detail = "UNDECLARED_SOURCE", "nguồn chưa khai scope nào"
        findings.append({
            "patternId": definition.pattern_id,
            "nameVi": definition.name_vi,
            "engineSupported": definition.supported,
            "currentSourceId": source_id,
            "currentSourceScopes": list(scopes),
            "requiredScope": SCOPE_PATTERN_DEFINITION,
            "verdict": verdict,
            "detail": detail,
        })
    return findings


def scope_violation_count() -> int:
    return sum(1 for f in scope_findings() if f["verdict"] == "SCOPE_VIOLATION")


# --- Registry proposal ----------------------------------------------------------------------------

#: Proposed source ids for pattern *definitions*, scoped ``PATTERN_DEFINITION``. Proposal only: no
#: shipped definition points at these, because repointing a definition's source is a semantic change
#: and S2 does not make those.
PROPOSED_DEFINITION_SOURCES: tuple[SourceWork, ...] = (
    SourceWork(
        source_id="PATTERN_DEFINITION_ZWDS_QUANSHU_v1",
        title="紫微斗數全書 (Tử Vi Đẩu Số Toàn Thư)",
        author="Trần Đoàn 陳希夷 (thác danh); biên tập đời Minh, La Hồng Tiên 羅洪先 (thác danh)",
        school="Tam Hợp phái (三合派) — văn bản gốc chung của mọi phái",
        scopes=(SCOPE_PATTERN_DEFINITION,),
        language="zh",
        note=(
            "Các phú (骨髓賦, 太微賦, 諸星問答論) là nơi tên cách cục thực sự được phát biểu. Cần "
            "khóa theo một bản in cụ thể — xem s2_edition_candidates.json."
        ),
    ),
    SourceWork(
        source_id="PATTERN_DEFINITION_VDTTL_TVDSTB_v1",
        title="Tử Vi Đẩu Số Tân Biên",
        author="Vân Đằng Thái Thứ Lang",
        school="Việt Nam — dòng Thái Thứ Lang",
        scopes=(SCOPE_PATTERN_DEFINITION,),
        note=(
            "Đã là nguồn độ sáng của app (brightness_source). Dùng cùng một tác phẩm cho định nghĩa "
            "cách cục là nhất quán về trường phái, nhưng phải là một citation riêng, đúng scope."
        ),
    ),
    SourceWork(
        source_id="PATTERN_DEFINITION_ZHONGZHOU_v1",
        title="Trung Châu phái — Vương Đình Chi (王亭之)",
        author="Vương Đình Chi",
        school="Trung Châu phái (中州派)",
        scopes=(SCOPE_PATTERN_DEFINITION, SCOPE_TRANSFORMATION),
        language="zh",
        note=(
            "App đã dùng Trung Châu cho tứ hóa. Nếu định nghĩa Lộc–Quyền–Khoa lấy từ phái khác thì "
            "đó là SCHOOL_INTERACTION, phải ghi rõ chứ không hòa lẫn."
        ),
    ),
)

PROPOSED_SOURCE_SCOPES: dict[str, tuple[str, ...]] = {
    work.source_id: work.scopes for work in PROPOSED_DEFINITION_SOURCES
}

# The proposed ids are declared so evidence can cite them; the guard above then permits exactly these
# for PATTERN_DEFINITION and nothing else.
SOURCE_SCOPES.update(PROPOSED_SOURCE_SCOPES)


# --- School interactions --------------------------------------------------------------------------


@dataclass(frozen=True)
class SchoolInteraction:
    """A place where a definition's school and the app's ruleset are not the same tradition."""

    interaction_id: str
    pattern_id: str
    definition_school: str
    app_layer: str
    app_school: str
    detail: str
    resolution: str = "PRODUCT_DECISION_REQUIRED"

    def to_dict(self) -> dict:
        return {
            "interactionId": self.interaction_id,
            "patternId": self.pattern_id,
            "definitionSchool": self.definition_school,
            "appLayer": self.app_layer,
            "appSchool": self.app_school,
            "detail": self.detail,
            "resolution": self.resolution,
        }


# --- Assembly -------------------------------------------------------------------------------------

#: Filled by :mod:`fate_reader.pattern_source_records` — kept in a separate module so this one stays
#: the mechanism and that one stays the findings.
AUDITS: dict[str, PatternDefinitionAudit] = {}
EDITION_CANDIDATES: tuple[EditionCandidate, ...] = ()
SCHOOL_INTERACTIONS: tuple[SchoolInteraction, ...] = ()


def register(audits, editions, interactions) -> None:
    """Install the findings. Called once, at import of the records module."""
    AUDITS.clear()
    for audit in audits:
        if audit.pattern_id in AUDITS:
            raise ValueError(f"cách cục {audit.pattern_id} có hai bản ghi audit")
        AUDITS[audit.pattern_id] = audit
    global EDITION_CANDIDATES, SCHOOL_INTERACTIONS
    EDITION_CANDIDATES = tuple(editions)
    SCHOOL_INTERACTIONS = tuple(interactions)


def audited_pattern_ids() -> tuple[str, ...]:
    return tuple(d.pattern_id for d in pt.DEFINITION_LIST)


def missing_audits() -> tuple[str, ...]:
    """Registry entries with no S2 record. Must be empty — §21 acceptance criterion 1 and 2."""
    return tuple(p for p in audited_pattern_ids() if p not in AUDITS)


def evidence_records() -> list[PatternDefinitionEvidence]:
    return [e for pattern_id in audited_pattern_ids() for e in AUDITS[pattern_id].evidence]


def status_counts() -> dict[str, int]:
    counts = {state: 0 for state in DEF_STATES}
    for pattern_id in audited_pattern_ids():
        counts[AUDITS[pattern_id].status()] += 1
    return counts


def patterns_with_status(status: str) -> list[str]:
    return [p for p in audited_pattern_ids() if AUDITS[p].status() == status]


def summary() -> dict:
    """The whole audit as one dict — what every deliverable is rendered from."""
    supported = set(pt.REGISTRY_MANIFEST.supported_pattern_ids)
    pending = set(pt.REGISTRY_MANIFEST.source_pending_pattern_ids)
    return {
        "auditId": AUDIT_ID,
        "auditVersion": AUDIT_VERSION,
        "track": AUDIT_TRACK,
        "registryId": pt.REGISTRY_ID,
        "registryVersion": pt.REGISTRY_VERSION,
        "registryHash": pt.REGISTRY_MANIFEST.hash,
        "detectionVersion": pt.DETECTION_VERSION,
        "patternCount": len(audited_pattern_ids()),
        "supportedCount": len(supported),
        "sourcePendingCount": len(pending),
        "statusCounts": status_counts(),
        "scopeViolations": scope_violation_count(),
        "evidenceCount": len(evidence_records()),
        "editionCandidates": len(EDITION_CANDIDATES),
        "schoolInteractions": len(SCHOOL_INTERACTIONS),
        "supportedPatterns": {p: AUDITS[p].status() for p in audited_pattern_ids() if p in supported},
        "pendingPatterns": {p: AUDITS[p].status() for p in audited_pattern_ids() if p in pending},
    }


def audit_hash() -> str:
    """Content address of the findings, so a later run can prove what it is comparing against."""
    payload = json.dumps(
        {
            "audits": [AUDITS[p].to_dict() for p in audited_pattern_ids()],
            "editions": [e.to_dict() for e in EDITION_CANDIDATES],
            "interactions": [s.to_dict() for s in SCHOOL_INTERACTIONS],
        },
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


from . import pattern_source_records as _records  # noqa: E402,F401  (installs the findings)
