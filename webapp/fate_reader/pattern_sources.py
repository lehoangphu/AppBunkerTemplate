"""Source Locking S2 — where a **pattern definition** comes from, as opposed to where a star sits.

S1 found a category error, and this module exists to make it impossible rather than to correct it in
prose. Every :class:`~fate_reader.patterns.PatternDefinition` in the shipped registry cites
``FR_AN_SAO_CLASSICAL_v1.0`` — the **star placement** source. That source supports one proposition:

    "Given this birth data, this star sits in this cell."

It does not, and cannot, support the proposition a pattern definition actually makes:

    "These stars, in this geometry, under these positional conditions, are what this named
    structure *is*."

Those are different claims about different things, and a source for the first is not weak evidence
for the second — it is evidence for something else entirely. S1 already built the machinery for that
distinction — scoped sources, :func:`~fate_reader.sources.assert_scope`,
:class:`~fate_reader.sources.ScopeViolation` — and drew the line at placement vs interpretation vs
qualification. S2 adds the one scope it was missing, ``PATTERN_DEFINITION``, to **that** module
rather than standing up a second provenance system beside it: two systems would each be checkable
and the pair would not.

The guard runs inside :class:`PatternDefinitionEvidence`'s constructor, so a record citing a
placement source cannot be built at all. Note that the shipped definitions do not even reach the
scope check: they cite ``FR_AN_SAO_CLASSICAL_v1.0``, which S1 split into scoped records and now
refuses outright as a legacy umbrella. The citation fails twice, and repointing it at one of the
scoped placement records would not help — those are ``PLACEMENT``, and a definition is not.

**This module changes no detection.** It does not import into the engine's decision path, it holds no
geometry the engine reads, and nothing here can move a ``COMPLETE`` to a ``PARTIAL``. It is a
provenance ledger sitting beside :mod:`fate_reader.patterns`, reading its definitions and recording
what a source does and does not say about each one. When a trustworthy source disagrees with the
engine, the answer is :data:`DEF_ENGINE_SOURCE_MISMATCH` and an exact description of the difference —
never an edit to the engine. Semantic correction is a later phase and needs explicit review.

Three refusals are structural rather than editorial:

* **A status cannot be asserted, only derived.** :meth:`PatternDefinitionAudit.status` computes from
  the evidence on file. There is no field to write ``VERIFIED`` into, so no reviewer can raise a
  status by deciding to.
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

from . import patterns as pt, sources as src

# --- Source scope ---------------------------------------------------------------------------------
#
# S1 built the scope machinery; S2 adds one scope to it rather than a second machine. That matters
# more than it looks: two provenance systems would each be checkable and the *pair* would not, which
# is the same "second resolver, second answer" failure this codebase refuses everywhere else.

SCOPE_STAR_PLACEMENT = src.SCOPE_PLACEMENT
SCOPE_PATTERN_DEFINITION = src.SCOPE_PATTERN_DEFINITION
SCOPE_INTERPRETATION = src.SCOPE_INTERPRETATION
SCOPE_QUALIFICATION = src.SCOPE_QUALIFICATION
SCOPES = src.SCOPES

#: Same exception S1 raises, so a caller catches one type for both halves of the audit.
ScopeViolation = src.ScopeViolation

#: Support tiers and reviewer states are S1's too. A second spelling of ``DIRECT`` would be a second
#: thing to keep true.
SUPPORT_DIRECT = src.SUPPORT_DIRECT
SUPPORT_PARTIAL = src.SUPPORT_PARTIAL
SUPPORT_INDIRECT = src.SUPPORT_INDIRECT
SUPPORT_NONE = src.SUPPORT_NONE
SUPPORT_TIERS = src.SUPPORTS

REVIEW_VERIFIED = src.REVIEW_VERIFIED
REVIEW_NEEDS_REVIEW = src.REVIEW_NEEDS_REVIEW
REVIEW_CONFLICT = src.REVIEW_CONFLICT
REVIEW_STATES = src.REVIEW_STATUSES

#: Evidence authority of the *record itself*, kept separate from how strongly it supports the claim:
#: a perfectly transcribed forum post is a high-fidelity copy of an uncitable thing. S1's
#: ``LOCKABLE_AUTHORITIES`` is what decides whether a record may ever verify anything.
TIER_PRIMARY = src.AUTHORITY_PRIMARY_TEXT
TIER_EDITION = src.AUTHORITY_PUBLISHED_EDITION
TIER_SECONDARY = src.AUTHORITY_SECONDARY_REFERENCE
TIER_TERTIARY = src.AUTHORITY_LOCATOR
TIERS = src.AUTHORITIES
LOCKABLE_TIERS = src.LOCKABLE_AUTHORITIES


def source_scopes(source_id: str) -> tuple[str, ...]:
    """The scopes ``source_id`` may support — empty for a legacy umbrella or an unknown id."""
    record = PROPOSED_SOURCES.get(str(source_id)) or src.SOURCES.get(str(source_id))
    if record is None:
        return ()
    return src.SCOPE_LICENSES.get(record.scope, ())


def assert_scope(source_id: str, scope: str, what: str = "") -> None:
    """Raise :class:`ScopeViolation` unless ``source_id`` is licensed for ``scope``.

    S2's definition sources are proposals and are deliberately **not** installed into S1's registry
    (that would change a shipped registry hash for a proposal nobody has approved), so they are
    checked here and everything else is delegated to S1 — which already refuses a legacy umbrella id
    for every scope, and a placement record for anything but placement.
    """
    if scope not in SCOPES:
        raise ScopeViolation(f"scope không hợp lệ: {scope!r}. Chỉ có {', '.join(SCOPES)}.")
    record = PROPOSED_SOURCES.get(str(source_id))
    if record is None:
        src.assert_scope(source_id, scope, what)
        return
    if scope not in src.SCOPE_LICENSES[record.scope]:
        where = f" ({what})" if what else ""
        raise ScopeViolation(
            f"nguồn {source_id!r} chỉ chứng minh {record.scope}, không chứng minh {scope}{where}."
        )


# --- Vocabulary -----------------------------------------------------------------------------------

AUDIT_ID = "FR_PATTERN_SOURCE_AUDIT_S2"
AUDIT_VERSION = "1.0"
AUDIT_TRACK = "SOURCE_LOCKING_S2"

#: Per-pattern definition status. Derived, never written — see :meth:`PatternDefinitionAudit.status`.
#: The first four are S1's review vocabulary reused verbatim; the last two are the questions S1 never
#: had to ask, because it was not comparing a source against an implementation.
DEF_VERIFIED = src.REVIEW_VERIFIED
DEF_PARTIALLY_VERIFIED = src.REVIEW_PARTIALLY_VERIFIED
DEF_SOURCE_PENDING = src.REVIEW_SOURCE_PENDING
DEF_SOURCE_CONFLICT = src.REVIEW_CONFLICT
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


# --- Editions -------------------------------------------------------------------------------------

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
            if self.evidence_tier not in LOCKABLE_TIERS:
                raise ValueError(
                    f"{self.evidence_id}: VERIFIED từ nguồn hạng {self.evidence_tier} — chỉ "
                    f"{', '.join(LOCKABLE_TIERS)} mới khóa được; nguồn định vị (blog, forum, "
                    f"snippet, AI summary) chỉ để tìm ra bản gốc"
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

    S1's finding turned into a list rather than a sentence. Note the verdict the thirteen supported
    definitions actually get: ``LEGACY_UMBRELLA``. S1 split ``FR_AN_SAO_CLASSICAL_v1.0`` into scoped
    placement records and refuses the umbrella id for *every* scope — and the registry still cites
    the umbrella. So the citation fails twice over, and it would still fail if it were repointed at
    one of the scoped placement records, because those are ``PLACEMENT`` and a definition is not.
    """
    findings: list[dict] = []
    for definition in pt.DEFINITION_LIST:
        source_id = definition.source_id
        scopes = source_scopes(source_id)
        if not source_id:
            verdict, detail = "NO_SOURCE", "định nghĩa không trích nguồn nào"
        elif source_id in src.LEGACY_MAP:
            verdict, detail = (
                "LEGACY_UMBRELLA",
                f"{source_id} là id gộp đã bị S1 tách và không viện dẫn trực tiếp được cho scope "
                f"nào; các id thay thế ({', '.join(src.LEGACY_MAP[source_id])}) đều là nguồn AN "
                f"SAO, nên chúng cũng không chứng minh được một định nghĩa cách cục",
            )
        elif SCOPE_PATTERN_DEFINITION in scopes:
            verdict, detail = "IN_SCOPE", "nguồn có scope định nghĩa cách cục"
        elif scopes:
            verdict, detail = (
                "SCOPE_VIOLATION",
                f"nguồn chỉ chứng minh {', '.join(scopes)} — không phải nguồn định nghĩa cách cục",
            )
        else:
            verdict, detail = "UNDECLARED_SOURCE", "không có bản ghi nguồn nào mang id này"
        findings.append({
            "patternId": definition.pattern_id,
            "nameVi": definition.name_vi,
            "engineSupported": definition.supported,
            "currentSourceId": source_id,
            "currentSourceScopes": list(scopes),
            "requiredScope": SCOPE_PATTERN_DEFINITION,
            "canLicenseDefinition": verdict == "IN_SCOPE",
            "verdict": verdict,
            "detail": detail,
        })
    return findings


#: Every verdict that means "this citation cannot underwrite a definition". ``NO_SOURCE`` is left
#: out deliberately: a definition with no source at all is a different, already-declared state.
UNLICENSED_VERDICTS = ("LEGACY_UMBRELLA", "SCOPE_VIOLATION", "UNDECLARED_SOURCE")


def scope_violation_count() -> int:
    return sum(1 for f in scope_findings() if f["verdict"] in UNLICENSED_VERDICTS)


def unlicensed_pattern_ids() -> tuple[str, ...]:
    return tuple(f["patternId"] for f in scope_findings() if f["verdict"] in UNLICENSED_VERDICTS)


# --- Registry proposal ----------------------------------------------------------------------------

#: Proposed source ids for pattern *definitions*, as S1 ``SourceRecord``s with the new scope. They
#: are **not** installed into :data:`fate_reader.sources.SOURCES`: that registry is shipped and
#: hashed, and quietly adding three approved-looking ids to it for a proposal nobody has signed off
#: is exactly the kind of drift this track exists to catch. No shipped definition points at them
#: either — repointing a definition's source is a semantic change, and S2 does not make those.
PROPOSED_DEFINITION_SOURCES: tuple[src.SourceRecord, ...] = (
    src.SourceRecord(
        source_id="PATTERN_DEFINITION_ZWDS_QUANSHU_v1",
        scope=SCOPE_PATTERN_DEFINITION,
        proposition=(
            "Cách cục có tên và điều kiện hình học của nó được phát biểu trong các thiên phú của "
            "《紫微斗數全書》 (骨髓賦, 太微賦, 諸星問答論, 論人命入格)."
        ),
        review_status=src.REVIEW_SOURCE_PENDING,
        work_id="WORK_TU_VI_DAU_SO_TOAN_THU",
        table_or_section="卷一 / 卷三",
        note=(
            "Đây là nơi tên cách cục thực sự được định nghĩa, chứ không phải nơi an sao. Chưa khóa "
            "được trang vì chưa chọn ấn bản — xem s2_edition_candidates.json."
        ),
    ),
    src.SourceRecord(
        source_id="PATTERN_DEFINITION_VDTTL_TVDSTB_v1",
        scope=SCOPE_PATTERN_DEFINITION,
        proposition=(
            "Định nghĩa cách cục theo dòng Việt Nam của Vân Đằng Thái Thứ Lang, trong đó 'hội hợp' "
            "là đồng cung HOẶC chiếu lẫn nhau."
        ),
        review_status=src.REVIEW_SOURCE_PENDING,
        work_id="WORK_THAI_THU_LANG_TVDSTB",
        table_or_section="§17, §19 (theo bản scan)",
        note=(
            "Cùng tác phẩm mà app đã dùng làm nguồn ĐỘ SÁNG. Dùng lại nó cho định nghĩa cách cục là "
            "nhất quán về trường phái, nhưng phải là một citation riêng, đúng scope: một bảng độ "
            "sáng không định nghĩa được một cách cục."
        ),
    ),
    src.SourceRecord(
        source_id="PATTERN_DEFINITION_ZHONGZHOU_v1",
        scope=SCOPE_PATTERN_DEFINITION,
        proposition=(
            "Định nghĩa cách cục theo Trung Châu phái (Vương Đình Chi), thường chặt hơn chính văn "
            "và thường neo vào cung Mệnh."
        ),
        review_status=src.REVIEW_SOURCE_PENDING,
        work_id="WORK_WANG_TINGZHI_SO_CAP",
        table_or_section="格局論 5-1 … 5-5, 星曜雜談",
        note=(
            "App đã dùng Trung Châu cho tứ hóa. Nếu định nghĩa Lộc–Quyền–Khoa lấy từ phái khác thì "
            "đó là SCHOOL_INTERACTION, phải ghi rõ chứ không hòa lẫn."
        ),
    ),
)

PROPOSED_SOURCES: dict[str, src.SourceRecord] = {
    record.source_id: record for record in PROPOSED_DEFINITION_SOURCES
}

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
