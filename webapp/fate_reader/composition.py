"""Phase 4A — report composition, owned by the server and assembled claim-first.

What changed, in one sentence
-----------------------------

Sections 1–4 are no longer prose the engine checks afterwards; they are **compositions of approved
claims** that a model is allowed to arrange but not to author.

    UnifiedSemanticSnapshot → SectionRelevanceSet → ApprovedClaims → ReportComposition

Every arrow is a narrowing, and every narrowing is deterministic. The model appears only after the
last one, and only as connective tissue between tokens it cannot alter.

The three things this module refuses to do
------------------------------------------

**It does not calculate astrology.** Not one value in a :class:`ReportSection` is computed here; each
is a reference to a canonical fact carried by an approved claim (§3). A section that needed a number
the snapshot does not have would be a section that cannot be built, and it fails rather than
deriving one.

**It does not let a client choose the report's shape.** The section list is
:mod:`fate_reader.composition_registry`, versioned and server-side (§2). A request may name sections;
the server still answers with its own list, and a missing required section is an error rather than a
shorter document.

**It does not decide whether a claim exists by reading a sentence.** Unknown token is a hard failure
(§4, §34), not a best-effort deletion. The old pipeline's habit of removing offending sentences after
composition is exactly what produced conclusions with their premises deleted, so the order here is
inverted: reject the draft, retry once with the violations named, then fall back to a deterministic
rendering that needs no model at all (§31, §32).

Claim ids move to the semantic snapshot (§5)
--------------------------------------------

Phase 3D recorded that claim ids were still derived upstream from the *legacy* snapshot id, and
deliberately did not fix it. Phase 4A is the right moment, because this is the first phase whose
output is composed of claims rather than of prose.

The migration is a **dual publication**, which §5 permits explicitly. Rewriting
:func:`fate_reader.claims._claim_id` in place would renumber every claim in the legacy pipeline —
the one that still serves nine topic sections and every period reading — for no benefit to them.
Instead each claim admitted to a Phase 4A section is re-issued under a semantic id derived from
``semantic_snapshot_id`` plus the claim's own payload, and :class:`SemanticClaimCatalogue` keeps the
``legacy → semantic`` map so audit history survives the change. New :class:`ReportSection` records
carry **only** semantic ids; the legacy ids remain resolvable, and are never asserted.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from . import claims as fr_claims
from . import composition_registry as cr
from . import progress
from . import relevance as rel
from . import reportability as rp
from . import snapshot as sn

#: §57 — the one build stage that is *not* a composition section, so it is the one label that has to
#: be written rather than taken from the registry.
#:
#: :func:`build_context` resolves the chart into the facts every section is then composed from, and
#: on the reference chart it is the single largest stage before the sections start (~1.1 s of a
#: ~5 s build). Naming it in the reader's terms — the chart's own data being read — rather than in
#: the engine's is §57's rule, and ``check_fate_reader_loading.py`` enforces it against a word list
#: that includes every name this stage has internally.
PROGRESS_CONTEXT_ID = "chart-facts"
PROGRESS_CONTEXT_LABEL = "Đọc dữ kiện lá số"


def section_progress_label(section_id: str) -> str:
    """The reader-facing name of one composition section, for the loading checklist.

    Taken from the slot's own ``title_vi`` so there is no second copy of these titles anywhere: a
    checklist that named a section this composition does not declare would be describing a report
    the server does not build. An unknown id degrades to the id itself rather than raising — a
    progress label may never be the thing that fails a build.
    """
    for slot in cr.SLOTS:
        if slot.section_id == section_id:
            return slot.title_vi
    return section_id

# --- Vocabulary -------------------------------------------------------------------------------
#
# Deliberately re-declared rather than imported from :mod:`fate_reader.section2`: Phase 1's SECTION 2
# module is a *consumer* of this contract, not its owner, and a section module owning the vocabulary
# every other section must speak is how the four sections would drift apart.

#: §6 — the four layers every interpretive subsection supports.
LAYER_TECHNICAL = "A_TECHNICAL"
LAYER_INTERPRETATION = "B_INTERPRETATION"
LAYER_BAZI = "C_BAZI_CROSS_CHECK"
LAYER_SUMMARY = "D_PLAIN_SUMMARY"
LAYERS = (LAYER_TECHNICAL, LAYER_INTERPRETATION, LAYER_BAZI, LAYER_SUMMARY)

LAYER_TITLES_VI = {
    LAYER_TECHNICAL: "Dữ kiện / phân tích kỹ thuật",
    LAYER_INTERPRETATION: "Luận giải Tử Vi",
    LAYER_BAZI: "Đối chiếu Bát Tự",
    LAYER_SUMMARY: "Tóm tắt dễ hiểu",
}

#: §6 — layer B when no sourced doctrine licenses an interpretation.
INTERPRETATION_FACT_ONLY = "FACT_ONLY"
INTERPRETATION_SOURCED = "SOURCED"
INTERPRETATION_STATUSES = (INTERPRETATION_FACT_ONLY, INTERPRETATION_SOURCED)

#: §9, §15, §21 — the cross-check verdicts. ``NO_DIRECT_CORRESPONDENCE`` is the honest default and
#: the only one reachable while :data:`CROSS_SYSTEM_RULES` is empty.
CROSS_CHECK_SUPPORTS = rel.CROSS_CHECK_SUPPORTS
CROSS_CHECK_COMPLEMENTS = rel.CROSS_CHECK_COMPLEMENTS
CROSS_CHECK_CONTRASTS = rel.CROSS_CHECK_CONTRASTS
CROSS_CHECK_NO_DIRECT_CORRESPONDENCE = rel.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE
CROSS_CHECK_RESULTS = rel.CROSS_CHECK_RESULTS

#: Named cross-system rules licensed for Phase 4A. **Empty, and that is a finding rather than a gap.**
#: §21 forbids inventing "Sát Phá Tham corresponds to Seven Killings"; with no registry entry every
#: verdict is ``NO_DIRECT_CORRESPONDENCE``, which is what the reader is told.
CROSS_SYSTEM_RULES: dict[str, str] = {}

#: Named interpretation rules licensed for Phase 4A. Also empty — §8/§13 forbid converting
#: ``CỤC SINH MỆNH`` or ``Phúc Đức`` into meaning without one, so layer B is FACT_ONLY throughout.
INTERPRETATION_RULES: dict[str, str] = {}

#: §14 — named synthesis rules for the Mệnh–Thân–Phúc conclusion, and since Phase 4C for the natal
#: synthesis section and every cross-layer join as well. Empty: with none, a section may place
#: readings side by side and may not create a technical claim of its own.
SYNTHESIS_RULES: dict[str, str] = {}

#: Phase 4C §17 — named rules that would license a *cross-layer* technical conclusion (natal +
#: decade + annual → D). Empty, and separate from :data:`SYNTHESIS_RULES` on purpose: selection
#: across layers is allowed and synthesis across layers is denied by default, so the two permissions
#: must be refusable independently rather than by one flag somebody could set for the wrong reason.
CROSS_LAYER_SYNTHESIS_RULES: dict[str, str] = {}

#: Phase 4C §19 — named rules that would license an *event-level* prediction from period facts
#: (marriage, job loss, illness, …). Empty, and the emptiest of all of them: §19 lists ten events
#: that may not be predicted from a single annual star, hóa or fact, and the honest state of the
#: rule base is that none of them may be predicted from any number of them either.
EVENT_PREDICTION_RULES: dict[str, str] = {}

#: Phase 4C §11 — named PatternDefinitions licensed to complete *across* layers. Empty: the default
#: is same-layer only, so a natal star and a decade transformation never combine into "đại vận hình
#: thành cách X".
PERIOD_PATTERN_RULES: dict[str, str] = {}

#: §24 — how a source status reaches the reader.
SOURCE_VERIFIED = "VERIFIED"
SOURCE_LOCKED = "LOCKED"
SOURCE_FACT_ONLY = "FACT_ONLY"
SOURCE_PENDING = "SOURCE_PENDING"
SOURCE_STATUSES = (SOURCE_VERIFIED, SOURCE_LOCKED, SOURCE_FACT_ONLY, SOURCE_PENDING)

#: §25 — the report's overall verdict. Phase 4C §26 adds ``COMPLETE_FACT_ONLY``: a report whose
#: every section was built, whose sources are all locked, and which nevertheless asserted no
#: interpretation because no licensed rule exists. That is a *finished* report and it used to be
#: indistinguishable from one still waiting on a page reference, which is the distinction §26 asks
#: for and the one a reader actually needs.
STATUS_COMPLETE = "COMPLETE"
STATUS_COMPLETE_FACT_ONLY = "COMPLETE_FACT_ONLY"
STATUS_COMPLETE_WITH_SOURCE_PENDING = "COMPLETE_WITH_SOURCE_PENDING"
STATUS_ERROR = "ERROR"
REPORT_STATUSES = (STATUS_COMPLETE, STATUS_COMPLETE_FACT_ONLY,
                   STATUS_COMPLETE_WITH_SOURCE_PENDING, STATUS_ERROR)

#: §18 — words Section 4 may not use about a pattern while no verified qualification rule exists.
#: Matched on a flattened, lowercased string, so "CÁCH MẠNH" and "cách  mạnh" are the same word.
QUALIFICATION_WORDS_VI = (
    "cách mạnh", "cách yếu", "bị phá", "được nâng", "phú quý", "thành công",
    "đại phát", "hiển đạt", "tốt đẹp", "xấu xa", "hung hiểm",
)

#: Violations this module raises. Named so a test can assert *which* failure happened.
VIOLATION_UNKNOWN_TOKEN = "UNKNOWN_CLAIM_TOKEN"
VIOLATION_TOKEN_NOT_ALLOWED = "CLAIM_TOKEN_NOT_IN_SECTION_RELEVANCE"
VIOLATION_LEGACY_TOKEN = "LEGACY_CLAIM_ID_IN_NEW_SECTION"
VIOLATION_UNCLAIMED_ASSERTION = "TECHNICAL_ASSERTION_WITHOUT_CLAIM"
VIOLATION_QUALIFICATION = "PATTERN_QUALIFICATION_WITHOUT_RULE"
VIOLATION_SUMMARY_LEAK = "SUMMARY_CLAIM_NOT_IN_SECTION"
VIOLATION_SOURCE_PENDING_ASSERTED = "SOURCE_PENDING_ASSERTED"
VIOLATION_CODES = (
    VIOLATION_UNKNOWN_TOKEN, VIOLATION_TOKEN_NOT_ALLOWED, VIOLATION_LEGACY_TOKEN,
    VIOLATION_UNCLAIMED_ASSERTION, VIOLATION_QUALIFICATION, VIOLATION_SUMMARY_LEAK,
    VIOLATION_SOURCE_PENDING_ASSERTED,
)


class CompositionError(cr.CompositionError):
    """A report that cannot be composed. Never downgraded to a warning."""


class UnknownClaimToken(CompositionError):
    """§4/§34 — a token with no approved claim behind it. Hard fail, by design."""


# --- §5: semantic claim ids ---------------------------------------------------------------------

SEMANTIC_CLAIM_PREFIX = "sc_"
#: Phase 4C §3 bumps this: ``section_role`` left the identity, so one proposition is one claim
#: however many sections adopt it. Versioned rather than edited silently, because every claim id in
#: an archived Phase 4A/4B artefact was minted under v1.0 and must stay legible as such.
CLAIM_ID_POLICY_VERSION = "FR_SEMANTIC_CLAIM_ID_v2.0"
CLAIM_ID_POLICY_VERSION_PREVIOUS = "FR_SEMANTIC_CLAIM_ID_v1.0"

#: What Phase 3D recorded, and what this phase replaces it with. Kept as a pair so the migration is
#: legible from the code rather than from a changelog.
CLAIM_ID_MIGRATION_FROM = rel.CLAIM_ID_MIGRATION
CLAIM_ID_MIGRATION_TO = "CLAIM_IDS_DERIVED_FROM_SEMANTIC_SNAPSHOT_ID"


def semantic_claim_id(semantic_snapshot_id: str, kind: str, *, fact_ids=(), rule_id: str = "",
                      layer_signature=None) -> str:
    """§5 — a claim id derived from the semantic payload, not from the legacy snapshot id.

    The inputs are exactly the ones Phase 4C §25 lists, and the two omissions are as deliberate as
    the list.

    The claim's **text** is not in it: two claims saying the same thing about the same facts under
    the same rule are the same claim however they are worded, so a rewording must not renumber the
    document — the property the content-addressed legacy id already had, and losing it in the
    migration would have traded one auditing problem for another.

    The claim's **section** is not in it either, and that is Phase 4C §3. Phase 4A put a section role
    in the payload, which made "the same proposition, adopted by Section 3 and by two topics" into
    three different claims with three different ids — the duplication §3 forbids in as many words,
    and the reason the reverse map could only ever remember one adopter. Adoption is a *relation*
    between a claim and the sections that use it (:class:`ClaimAdoption`), not part of the claim's
    name.
    """
    if not semantic_snapshot_id:
        raise CompositionError("semantic claim id cần semantic_snapshot_id — §5 cấm suy từ id cũ")
    payload = json.dumps(
        {
            "policy": CLAIM_ID_POLICY_VERSION,
            "semanticSnapshotId": semantic_snapshot_id,
            "kind": kind,
            "factIds": sorted(str(f) for f in (fact_ids or ())),
            "ruleId": rule_id or "",
            "layerSignature": layer_signature or {},
        },
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return SEMANTIC_CLAIM_PREFIX + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True)
class ClaimAdoption:
    """Phase 4C §3 — one claim and **every** section that adopted it.

    The record exists because the thing it replaces could not be right. Phase 4B found that a claim
    admitted by several sections was re-issued once per section and the reverse hop kept only the
    first, so a topic asking "which claim was this?" got an answer belonging to whichever section
    happened to adopt it first. Nothing raised: the topic's summary simply came out empty, which
    reads exactly like a chart with nothing to summarise.

    So the direction is inverted. A claim has one id, and ``section_ids`` is a list because a claim
    being used in four places is the *normal* case, not an anomaly to be collapsed.
    """

    semantic_claim_id: str
    section_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {"semanticClaimId": self.semantic_claim_id, "sectionIds": list(self.section_ids)}


@dataclass(frozen=True)
class SemanticClaimCatalogue:
    """Approved claims re-issued under semantic ids, the map back to the legacy ones, and adoption.

    Both id directions are kept because both are asked for. Forward answers "what is this old id
    now?" for an auditor holding a Phase 3 artefact; backward answers "where did this come from?"
    for one reading a Phase 4 report. Dropping either is what breaks audit history (§5).

    Since Phase 4C §3 both maps are genuinely **one-to-one** — a legacy claim is re-issued exactly
    once, however many sections go on to use it — and the many-to-many lives where it belongs, in
    :attr:`adoptions`.
    """

    semantic_snapshot_id: str
    provenance_hash: str
    by_semantic_id: dict[str, fr_claims.ApprovedClaim] = field(default_factory=dict)
    legacy_to_semantic: dict[str, str] = field(default_factory=dict)
    semantic_to_legacy: dict[str, str] = field(default_factory=dict)
    #: §3 — semantic claim id → the section ids that adopted it, in adoption order. A ``list`` per
    #: claim, never a single value: the whole defect being fixed was a container that could only
    #: hold one.
    adoptions: dict[str, list[str]] = field(default_factory=dict)
    #: The same relation read the other way, so a section can resolve *all* the claims it adopted
    #: without scanning every claim in the catalogue.
    adopted_by_section: dict[str, list[str]] = field(default_factory=dict)

    def get(self, claim_id: str) -> fr_claims.ApprovedClaim | None:
        return self.by_semantic_id.get(claim_id)

    def semantic_for(self, legacy_claim_id: str) -> str:
        try:
            return self.legacy_to_semantic[legacy_claim_id]
        except KeyError:
            raise CompositionError(
                f"claim {legacy_claim_id!r} chưa được migrate sang id ngữ nghĩa"
            ) from None

    def semantic_ids_for(self, legacy_claim_ids) -> tuple[str, ...]:
        return tuple(self.semantic_for(cid) for cid in legacy_claim_ids)

    def legacy_for(self, semantic_claim_id: str) -> str:
        """The legacy id behind a semantic one, or ``""`` for a claim a section authored itself.

        Correct for *every* adopter since §3, which is the whole point: this is the lookup Phase 4B
        had to route around by carrying the legacy id alongside each claim, because the map answered
        for the first adopter and silently mis-answered for the rest.
        """
        return self.semantic_to_legacy.get(semantic_claim_id, "")

    # --- §3: adoption is a relation, and it is queryable from both ends -------------------------

    def record_adoption(self, semantic_claim_id: str, section_id: str) -> None:
        """Note that ``section_id`` uses this claim. Idempotent, and never overwrites an earlier one."""
        if not section_id:
            return
        sections = self.adoptions.setdefault(semantic_claim_id, [])
        if section_id not in sections:
            sections.append(section_id)
        claim_ids = self.adopted_by_section.setdefault(section_id, [])
        if semantic_claim_id not in claim_ids:
            claim_ids.append(semantic_claim_id)

    def sections_for(self, semantic_claim_id: str) -> tuple[str, ...]:
        """Every section that adopted this claim — unlimited, unordered by importance."""
        return tuple(self.adoptions.get(semantic_claim_id, ()))

    def claims_adopted_by(self, section_id: str) -> tuple[str, ...]:
        """Every claim this section adopted. §3: a section can always resolve its own membership."""
        return tuple(self.adopted_by_section.get(section_id, ()))

    def is_adopted_by(self, semantic_claim_id: str, section_id: str) -> bool:
        return semantic_claim_id in self.adopted_by_section.get(section_id, ())

    def adoption_records(self) -> tuple[ClaimAdoption, ...]:
        return tuple(
            ClaimAdoption(semantic_claim_id=claim_id, section_ids=tuple(sections))
            for claim_id, sections in sorted(self.adoptions.items())
        )

    def adoption_map(self) -> dict:
        """The relation as data, for the audit appendix and the acceptance checks."""
        records = self.adoption_records()
        shared = [r for r in records if len(r.section_ids) > 1]
        return {
            "policyVersion": CLAIM_ID_POLICY_VERSION,
            "claimCount": len(records),
            "sharedClaimCount": len(shared),
            "maxSectionsPerClaim": max((len(r.section_ids) for r in records), default=0),
            "adoptions": [r.to_dict() for r in records],
        }

    def migration_map(self) -> dict:
        return {
            "policyVersion": CLAIM_ID_POLICY_VERSION,
            "previousPolicyVersion": CLAIM_ID_POLICY_VERSION_PREVIOUS,
            "from": CLAIM_ID_MIGRATION_FROM,
            "to": CLAIM_ID_MIGRATION_TO,
            "semanticSnapshotId": self.semantic_snapshot_id,
            "provenanceHash": self.provenance_hash,
            "count": len(self.legacy_to_semantic),
            "map": dict(sorted(self.legacy_to_semantic.items())),
        }

    def render(self, text: str) -> str:
        """§4 — substitute every token, and **fail** on one that has no claim.

        The legacy renderer deletes an unknown token and records the problem, which is right for a
        pipeline whose output is checked afterwards. It is wrong here: a Phase 4A section is composed
        *of* claims, so a token with nothing behind it means the composition is broken, and shipping
        the sentence minus its technical clause is the "conclusion without premise" defect that the
        render gate already had to be built to catch.
        """
        out: list[str] = []
        last = 0
        for match in fr_claims.CLAIM_TOKEN_RE.finditer(text or ""):
            claim_id = match.group(1)
            claim = self.by_semantic_id.get(claim_id)
            if claim is None:
                if claim_id in self.semantic_to_legacy or claim_id.startswith(SEMANTIC_CLAIM_PREFIX):
                    raise UnknownClaimToken(
                        f"token {claim_id!r} không có claim đã duyệt — §34 buộc FAIL"
                    )
                raise UnknownClaimToken(
                    f"token {claim_id!r} không phải id ngữ nghĩa của Phase 4A "
                    f"(§5: ReportSection chỉ dùng semantic claim id)"
                )
            out.append(text[last:match.start()])
            out.append(claim.text_vi)
            last = match.end()
        out.append(text[last:])
        return "".join(out)


def _section_role(section_id: str, subsection: str, layer: str) -> str:
    """The id of an *adopter* — a section, or a numbered subsection of one, at a given layer.

    Phase 4A used this string inside the claim id, which is what made a shared claim into several
    claims (§3). It survives as what it should always have been: the key of an adoption, so
    "Section 3.1 adopted this" and "topic 5.2 adopted this" are two memberships of one claim rather
    than two claims.
    """
    return f"{section_id}/{subsection}/{layer}" if subsection else f"{section_id}/{layer}"


def migrate_claims(claim_set: fr_claims.ClaimSet,
                   snapshot: sn.UnifiedSemanticSnapshot) -> SemanticClaimCatalogue:
    """Re-issue every approved claim under a semantic id. One claim in, one claim out.

    Phase 4A took a ``roles`` map here — legacy claim id → the *first* section that admitted it —
    and folded that role into the id. Phase 4C §3 deletes the parameter rather than widening it: a
    claim's identity cannot depend on who reads it first, and adoption is recorded separately as the
    many-to-many relation it is.

    Every approved claim is migrated whether or not any section goes on to adopt it. A claim that
    appears in no section today may appear in one tomorrow, and leaving it out of the map would make
    the migration incomplete in a way nothing would notice.
    """
    claim_set.assert_bound_to(snapshot.semantic_snapshot_id)
    by_semantic: dict[str, fr_claims.ApprovedClaim] = {}
    forward: dict[str, str] = {}
    backward: dict[str, str] = {}
    for legacy_id, claim in sorted(claim_set.approved.items()):
        new_id = semantic_claim_id(
            snapshot.semantic_snapshot_id, claim.kind,
            fact_ids=claim.fact_ids, rule_id=claim.rule_id,
            layer_signature=claim.layer_signature,
        )
        if new_id in by_semantic and by_semantic[new_id].text_vi != claim.text_vi:
            raise CompositionError(
                f"va chạm id ngữ nghĩa {new_id}: {backward[new_id]!r} và {legacy_id!r} "
                f"cùng payload nhưng khác nội dung"
            )
        migrated = fr_claims.ApprovedClaim(
            claim_id=new_id,
            kind=claim.kind,
            text_vi=claim.text_vi,
            fact_ids=claim.fact_ids,
            rule_id=claim.rule_id,
            rule_version=claim.rule_version,
            source_ids=claim.source_ids,
            layer_signature=claim.layer_signature,
            section=claim.section,
            snapshot_id=snapshot.semantic_snapshot_id,
            ontology_type=claim.ontology_type,
            concept_id=claim.concept_id,
            reportability=claim.reportability,
            may_reach_main_brief=claim.may_reach_main_brief,
        )
        by_semantic[new_id] = migrated
        forward[legacy_id] = new_id
        backward.setdefault(new_id, legacy_id)
    return SemanticClaimCatalogue(
        semantic_snapshot_id=snapshot.semantic_snapshot_id,
        provenance_hash=snapshot.provenance_hash,
        by_semantic_id=by_semantic,
        legacy_to_semantic=forward,
        semantic_to_legacy=backward,
    )


def _adopter_layer(adopter: str) -> str:
    """The presentation layer an adopter id names, or ``""`` when it names none.

    :func:`_section_role` builds these as ``section/subsection/layer`` or ``section/layer``, so the
    layer is always the last component. Reading it back is what lets :func:`adopt` be the one place
    the layer contract is enforced — every producer already routes through it, and none of them has
    to remember the rule.
    """
    tail = (adopter or "").rsplit("/", 1)[-1]
    return tail if tail in fr_claims.LAYER_ALLOWED_CLASSES else ""


def adopt(catalogue: SemanticClaimCatalogue, claim: fr_claims.ApprovedClaim, *,
          adopter: str) -> fr_claims.ApprovedClaim:
    """Admit a claim into a section, and record the adoption.

    Two kinds of claim come through this door and both leave with the same guarantee.

    A claim the section *authored* — Section 1's structure facts, Section 3's Thân placement, a
    period claim — is minted here, so ``every technical assertion → an approved semantic claim``
    holds for it exactly as for a claim drawn from :func:`fate_reader.claims.build`.

    A claim the section merely *uses* comes back unchanged, under the id it already had, with one
    more entry in :attr:`SemanticClaimCatalogue.adoptions`. That is Phase 4C §3: adopting a claim a
    second time adds a membership, never a duplicate claim.

    **S2.8 — the layer contract is enforced here, and this is the only door.** A section may not
    adopt an interpretation- or synthesis-class claim into layer A, whatever its licence. The check
    lives at adoption rather than in ``Subsection`` because a subsection holds claim *ids* and cannot
    resolve them, and rather than in each producer because "every producer remembers" is precisely
    the assumption the canary disproved: ``topics.build_topic`` put every claim it was handed into
    ``technical_lines_vi`` and had no reason to think otherwise.
    """
    layer = _adopter_layer(adopter)
    if layer:
        violations = fr_claims.layer_violations(layer, (claim,))
        if violations:
            detail = violations[0]
            raise CompositionError(
                f"{adopter}: claim {detail['claimId'] or claim.claim_id} thuộc lớp ngữ nghĩa "
                f"{detail['claimClass']} nhưng được nhận vào lớp trình bày {layer} — lớp này chỉ "
                f"mang {', '.join(detail['allowedClasses'])}. "
                f"(kind={detail['kind']}, ruleId={detail['ruleId'] or '-'})"
            )
    new_id = semantic_claim_id(
        catalogue.semantic_snapshot_id, claim.kind,
        fact_ids=claim.fact_ids, rule_id=claim.rule_id,
        layer_signature=claim.layer_signature,
    )
    existing = catalogue.by_semantic_id.get(new_id)
    if existing is not None and existing.text_vi != claim.text_vi:
        raise CompositionError(
            f"va chạm id ngữ nghĩa {new_id} khi nhận claim của {adopter}: "
            f"cùng dữ kiện/quy tắc/lớp nhưng khác nội dung"
        )
    if existing is not None:
        catalogue.record_adoption(new_id, adopter)
        return existing
    migrated = fr_claims.ApprovedClaim(
        claim_id=new_id, kind=claim.kind, text_vi=claim.text_vi, fact_ids=claim.fact_ids,
        rule_id=claim.rule_id, rule_version=claim.rule_version, source_ids=claim.source_ids,
        layer_signature=claim.layer_signature, section=claim.section,
        snapshot_id=catalogue.semantic_snapshot_id, ontology_type=claim.ontology_type,
        concept_id=claim.concept_id, reportability=claim.reportability,
        may_reach_main_brief=claim.may_reach_main_brief,
    )
    catalogue.by_semantic_id[new_id] = migrated
    if claim.claim_id and claim.claim_id not in catalogue.legacy_to_semantic:
        catalogue.legacy_to_semantic[claim.claim_id] = new_id
        catalogue.semantic_to_legacy.setdefault(new_id, claim.claim_id)
    catalogue.record_adoption(new_id, adopter)
    return migrated


# --- §3, §6: the section records ----------------------------------------------------------------


@dataclass(frozen=True)
class BaziCrossCheck:
    """§9/§15/§21 — layer C. Always present as a slot; often ``NO_DIRECT_CORRESPONDENCE``."""

    subsection: str
    verdict: str
    bazi_fact_ids: tuple[str, ...] = ()
    bazi_lines_vi: tuple[str, ...] = ()
    rule_id: str = ""
    note_vi: str = ""

    def __post_init__(self) -> None:
        if self.verdict not in CROSS_CHECK_RESULTS:
            raise CompositionError(f"cross-check verdict lạ: {self.verdict!r}")
        if self.verdict != CROSS_CHECK_NO_DIRECT_CORRESPONDENCE and not self.rule_id:
            raise CompositionError(
                f"{self.subsection}: kết luận đối chiếu {self.verdict} mà không có quy tắc "
                f"liên hệ hai hệ — §21 cấm tự phát hiện tương ứng"
            )

    def to_dict(self) -> dict:
        return {"subsection": self.subsection, "verdict": self.verdict, "ruleId": self.rule_id,
                "baziFactIds": list(self.bazi_fact_ids),
                "baziLinesVi": list(self.bazi_lines_vi), "noteVi": self.note_vi}


@dataclass(frozen=True)
class PlainSummary:
    """§22 — layer D. Built from approved claim ids, never from the chart."""

    subsection: str
    claim_ids: tuple[str, ...] = ()
    text_vi: str = ""

    def to_dict(self) -> dict:
        return {"subsection": self.subsection, "claimIds": list(self.claim_ids),
                "textVi": self.text_vi}


@dataclass(frozen=True)
class Subsection:
    """§6 — one interpretive subsection with its four layers. Not every layer needs prose."""

    number: str
    title_vi: str
    technical_claim_ids: tuple[str, ...] = ()
    technical_lines_vi: tuple[str, ...] = ()
    interpretation_claim_ids: tuple[str, ...] = ()
    interpretation_status: str = INTERPRETATION_FACT_ONLY
    interpretation_lines_vi: tuple[str, ...] = ()
    cross_check: BaziCrossCheck | None = None
    summary: PlainSummary | None = None
    #: §11 — which facets of the palace formula were *checked*, whatever they found. Completeness is
    #: proved by the check having happened, not by prose describing an absence.
    facets_checked: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.interpretation_status not in INTERPRETATION_STATUSES:
            raise CompositionError(f"{self.number}: interpretation status lạ")
        if self.interpretation_status == INTERPRETATION_SOURCED and not self.interpretation_claim_ids:
            raise CompositionError(
                f"{self.number}: khai SOURCED mà không có claim luận giải nào — §6 cấm"
            )

    @property
    def approved_claim_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((*self.technical_claim_ids, *self.interpretation_claim_ids)))

    def to_dict(self) -> dict:
        return {
            "number": self.number,
            "titleVi": self.title_vi,
            "technicalClaimIds": list(self.technical_claim_ids),
            "technicalLinesVi": list(self.technical_lines_vi),
            "interpretationClaimIds": list(self.interpretation_claim_ids),
            "interpretationStatus": self.interpretation_status,
            "interpretationLinesVi": list(self.interpretation_lines_vi),
            "crossCheck": self.cross_check.to_dict() if self.cross_check else None,
            "summary": self.summary.to_dict() if self.summary else None,
            "facetsChecked": dict(sorted(self.facets_checked.items())),
        }


@dataclass(frozen=True)
class CoreProfileSynthesis:
    """§14 — the Mệnh–Thân–Phúc conclusion, and what it is allowed to be.

    ``output_claim_ids`` is empty whenever ``synthesis_rule_ids`` is, and that is not a degenerate
    case — it is the normal one for Phase 4A. With no named synthesis rule, 3.4 may place the three
    readings side by side; the moment it emits an output claim it has made a technical conclusion,
    which requires a rule that does not exist yet.
    """

    input_claim_ids: tuple[str, ...] = ()
    synthesis_rule_ids: tuple[str, ...] = ()
    output_claim_ids: tuple[str, ...] = ()
    narrative_lines_vi: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.output_claim_ids and not self.synthesis_rule_ids:
            raise CompositionError(
                "CoreProfileSynthesis sinh claim mới mà không có quy tắc tổng hợp có tên — §14"
            )

    def to_dict(self) -> dict:
        return {
            "inputClaimIds": list(self.input_claim_ids),
            "synthesisRuleIds": list(self.synthesis_rule_ids),
            "outputClaimIds": list(self.output_claim_ids),
            "narrativeLinesVi": list(self.narrative_lines_vi),
        }


@dataclass(frozen=True)
class ReportSection:
    """§3 — one composed section, built from a :class:`SectionRelevanceSet` and nothing else."""

    section_id: str
    title_vi: str
    semantic_snapshot_id: str
    provenance_hash: str
    relevance_set_id: str
    technical_claim_ids: tuple[str, ...] = ()
    interpretation_claim_ids: tuple[str, ...] = ()
    bazi_cross_check: BaziCrossCheck | None = None
    summary_claim_ids: tuple[str, ...] = ()
    completeness: str = rel.ERROR
    source_status: str = SOURCE_PENDING
    subsections: tuple[Subsection, ...] = ()
    synthesis: CoreProfileSynthesis | None = None
    #: Assertions the section refused to make, each with the reason. §25 collects them.
    blocked_assertions: tuple[str, ...] = ()
    source_pending_components: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.completeness not in rel.COMPLETENESS_STATES:
            raise CompositionError(f"{self.section_id}: completeness lạ {self.completeness!r}")
        if self.source_status not in SOURCE_STATUSES:
            raise CompositionError(f"{self.section_id}: source status lạ {self.source_status!r}")
        if not self.semantic_snapshot_id:
            raise CompositionError(f"{self.section_id}: thiếu semantic_snapshot_id")
        for claim_id in (*self.technical_claim_ids, *self.interpretation_claim_ids,
                         *self.summary_claim_ids):
            if not claim_id.startswith(SEMANTIC_CLAIM_PREFIX):
                raise CompositionError(
                    f"{self.section_id}: claim id {claim_id!r} không phải id ngữ nghĩa — "
                    f"§5 buộc ReportSection mới dùng semantic claim id"
                )
        leak = set(self.summary_claim_ids) - set(self.technical_claim_ids) - set(
            self.interpretation_claim_ids)
        if leak:
            raise CompositionError(
                f"{self.section_id}: tóm tắt dùng claim ngoài section {sorted(leak)} — §22"
            )

    def to_dict(self) -> dict:
        return {
            "sectionId": self.section_id,
            "titleVi": self.title_vi,
            "semanticSnapshotId": self.semantic_snapshot_id,
            "provenanceHash": self.provenance_hash,
            "relevanceSetId": self.relevance_set_id,
            "technicalClaimIds": list(self.technical_claim_ids),
            "interpretationClaimIds": list(self.interpretation_claim_ids),
            "baziCrossCheck": self.bazi_cross_check.to_dict() if self.bazi_cross_check else None,
            "summaryClaimIds": list(self.summary_claim_ids),
            "completeness": self.completeness,
            "sourceStatus": self.source_status,
            "subsections": [s.to_dict() for s in self.subsections],
            "synthesis": self.synthesis.to_dict() if self.synthesis else None,
            "blockedAssertions": list(self.blocked_assertions),
            "sourcePendingComponents": list(self.source_pending_components),
        }


@dataclass(frozen=True)
class ReportCompositionStatus:
    """§25 — whether the report is complete, and what it withheld."""

    composition_version: str
    required_sections: tuple[str, ...] = ()
    completed_sections: tuple[str, ...] = ()
    incomplete_sections: tuple[str, ...] = ()
    source_pending_components: tuple[str, ...] = ()
    blocked_assertions: tuple[str, ...] = ()
    status: str = STATUS_ERROR

    def __post_init__(self) -> None:
        if self.status not in REPORT_STATUSES:
            raise CompositionError(f"report status lạ: {self.status!r}")

    def to_dict(self) -> dict:
        return {
            "compositionVersion": self.composition_version,
            "requiredSections": list(self.required_sections),
            "completedSections": list(self.completed_sections),
            "incompleteSections": list(self.incomplete_sections),
            "sourcePendingComponents": list(self.source_pending_components),
            "blockedAssertions": list(self.blocked_assertions),
            "status": self.status,
        }


def report_status(sections: "list[ReportSection]",
                  definition: cr.ReportCompositionDefinition | None = None
                  ) -> ReportCompositionStatus:
    """§25/§26 — source-pending alone does not make a report unusable, a missing section does.

    The distinction is the whole point. A report that correctly withheld an unsupported assertion is
    *finished*; a report missing SECTION 3 is broken. Collapsing the two would either publish a
    truncated report as healthy or refuse a perfectly good one for citing a page nobody has locked.

    Phase 4C §26 separates a third case out of the middle. A report can be complete, fully sourced,
    and still assert no interpretation anywhere, because no interpretation rule is licensed. Phase
    4A reported that as ``COMPLETE_WITH_SOURCE_PENDING`` — via the blocked assertions every section
    honestly records — which told a reader to wait for a page reference that was never the problem.
    ``COMPLETE_FACT_ONLY`` says the true thing instead. Blocked assertions are therefore reported
    but no longer *downgrade* the status: a refusal is a finished decision, not an open one.
    """
    definition = definition or cr.DEFINITION
    built = {section.section_id: section for section in sections}
    completed: list[str] = []
    incomplete: list[str] = []
    pending: list[str] = []
    blocked: list[str] = []
    for section_id in definition.required_sections:
        section = built.get(section_id)
        if section is None or section.completeness == rel.ERROR:
            incomplete.append(section_id)
            continue
        completed.append(section_id)
    for section in sections:
        pending.extend(section.source_pending_components)
        blocked.extend(section.blocked_assertions)

    fact_only = any(
        sub.interpretation_status == INTERPRETATION_FACT_ONLY
        for section in sections for sub in section.subsections
    )
    if incomplete:
        status = STATUS_ERROR
    elif pending:
        status = STATUS_COMPLETE_WITH_SOURCE_PENDING
    elif fact_only:
        status = STATUS_COMPLETE_FACT_ONLY
    else:
        status = STATUS_COMPLETE
    return ReportCompositionStatus(
        composition_version=definition.version,
        required_sections=definition.required_sections,
        completed_sections=tuple(completed),
        incomplete_sections=tuple(incomplete),
        source_pending_components=tuple(sorted(set(pending))),
        blocked_assertions=tuple(sorted(set(blocked))),
        status=status,
    )


# --- §24: what a source status means for the reader ---------------------------------------------


def source_status_for_completeness(completeness: str) -> str:
    """§24 — the same mapping, for a section whose completeness is the *worst of several* sets.

    Phase 4B's TOPICS section is composed of ten relevance sets, so there is no single set to hand
    :func:`source_status_for`. Splitting the mapping out rather than re-deriving it in the topics
    module is the difference between one rule and two that agree until someone edits one of them.
    """
    if completeness in (rel.ERROR, rel.PARTIAL_SOURCE_PENDING):
        return SOURCE_PENDING
    if completeness == rel.PARTIAL_UNSUPPORTED:
        return SOURCE_FACT_ONLY
    return SOURCE_LOCKED


def source_status_for(relevance_set: rel.SectionRelevanceSet) -> str:
    """§24 — a status the reader can act on, derived; never a code pasted into the prose."""
    return source_status_for_completeness(relevance_set.completeness)


# --- §4, §31, §34: draft validation and the deterministic fallback ------------------------------


def _flatten(text: str) -> str:
    import unicodedata  # noqa: PLC0415 — only needed on this path
    return " ".join(unicodedata.normalize("NFC", (text or "")).lower().split())


def qualification_violations(text: str) -> list[str]:
    """§18 — Section 4 says what is present and where it acts, never how good it is."""
    flat = _flatten(text)
    return [word for word in QUALIFICATION_WORDS_VI if word in flat]


def validate_draft(text: str, *, catalogue: SemanticClaimCatalogue,
                   allowed_claim_ids, forbid_qualification: bool = False) -> list[dict]:
    """Every reason this draft may not ship, named. Empty list means it may.

    Order matters here: the unknown-token check runs first, because a draft that references a claim
    nobody approved is not a draft with a fixable wording problem — there is no sentence to keep.
    """
    problems: list[dict] = []
    allowed = set(allowed_claim_ids)
    for claim_id in fr_claims.token_ids(text or ""):
        if not claim_id.startswith(SEMANTIC_CLAIM_PREFIX):
            problems.append({"code": VIOLATION_LEGACY_TOKEN, "claimId": claim_id})
            continue
        if catalogue.get(claim_id) is None:
            problems.append({"code": VIOLATION_UNKNOWN_TOKEN, "claimId": claim_id})
            continue
        if claim_id not in allowed:
            problems.append({"code": VIOLATION_TOKEN_NOT_ALLOWED, "claimId": claim_id})
    if forbid_qualification:
        for word in qualification_violations(text):
            problems.append({"code": VIOLATION_QUALIFICATION, "term": word})
    return problems


def compose_narrative(draft_fn, *, catalogue: SemanticClaimCatalogue, allowed_claim_ids,
                      fallback_lines, forbid_qualification: bool = False) -> dict:
    """§31/§32 — reject, retry once with the violations, then render deterministically.

    ``draft_fn(violations) -> str`` is the only place a model may appear in a Phase 4A section, and
    it is optional: pass ``None`` and the section is composed with no model at all, which is what
    :func:`deterministic_section_lines` relies on. A model failure — an exception, an empty draft, a
    second invalid attempt — costs the reader connective prose, never a technically valid report.
    """
    attempts: list[dict] = []
    if draft_fn is not None:
        violations: list[dict] = []
        for attempt in range(2):
            try:
                draft = draft_fn(violations)
            except Exception as exc:  # noqa: BLE001 — a model failure is never fatal here (§32)
                attempts.append({"attempt": attempt + 1, "error": str(exc)})
                break
            violations = validate_draft(
                draft, catalogue=catalogue, allowed_claim_ids=allowed_claim_ids,
                forbid_qualification=forbid_qualification)
            attempts.append({"attempt": attempt + 1, "violations": list(violations)})
            if not violations and (draft or "").strip():
                return {"source": "MODEL", "textVi": catalogue.render(draft),
                        "raw": draft, "attempts": attempts}
    lines = tuple(fallback_lines)
    return {"source": "DETERMINISTIC", "textVi": "\n".join(lines), "raw": "\n".join(lines),
            "attempts": attempts}


class PresentationState:
    """Document-level presentation memory, shared by every section of one rendered document.

    §21's repetition finding is a *document* property, so it cannot be fixed by a function that can
    only see one section. This carries the two things a compact rendering needs to know: whether the
    legend has been emitted, and which explanatory lines have already been printed verbatim.

    What it may suppress is deliberately narrow. Layer A (technical) and layer D (the plain summary)
    are **never** touched, because a technical assertion that stops being rendered is a changed
    report and not a tidier one — the audit reads every technical line back out of the PDF. Only
    layers B and C, which carry standing explanatory copy rather than assertions, are de-duplicated,
    and only after their first occurrence has been printed in full. Nothing is ever dropped that has
    not already been said.
    """

    __slots__ = ("legend_emitted", "seen", "suppressed")

    def __init__(self) -> None:
        self.legend_emitted = False
        self.seen: set[str] = set()
        #: Every suppressed line, with where it was suppressed. §23's presentation diff is built
        #: from this rather than by diffing two renderings and guessing which change was intended.
        self.suppressed: list[dict] = []

    def first_time(self, line: str, *, where: str) -> bool:
        """True the first time this exact line is offered; False, and recorded, afterwards."""
        key = _flatten(line).casefold()
        if not key:
            return False
        if key in self.seen:
            self.suppressed.append({"where": where, "text": line,
                                    "class": "REMOVED_DUPLICATE_TEXT"})
            return False
        self.seen.add(key)
        return True


def presentation_legend() -> list[str]:
    """The standing explanatory copy, once per document (§21).

    Everything here used to be reprinted under each of the forty subsections. It is the same text,
    in the same words — moved, not deleted, which is why the presentation diff classifies it as
    ``COMPACTED_SCAFFOLDING`` and not as removed content.
    """
    return list(cr.PRESENTATION_LEGEND_VI)


def deterministic_section_lines(section: ReportSection,
                                state: "PresentationState | None" = None) -> list[str]:
    """§32 — the whole section, renderable with no model in the process.

    Headings, the technical claims as the engine wrote them, the Bát Tự block and the plain summary.
    It is not a degraded mode that gets fixed later; it is the floor every section has to stand on,
    which is why the composition builds it whether or not a model is ever called.

    The four conceptual slots are unchanged and still appear in this order for every subsection, so
    a reader — and a machine — can always tell a technical fact from an interpretation, a Bát Tự
    cross-check from a plain summary. What changed in the presentation pass is only how much text
    each slot spends saying what it is: the headings are short, and the standing explanation of
    ``FACT_ONLY`` and ``NO_DIRECT_CORRESPONDENCE`` lives in :func:`presentation_legend` instead of
    being reprinted forty times.

    ``state`` is optional so that every existing caller keeps working. Passing one shared across a
    document is what makes the de-duplication document-wide; omitting it de-duplicates within the
    section, which is still correct, just less effective.
    """
    state = state if state is not None else PresentationState()
    lines: list[str] = [f"{section.title_vi}"]
    for sub in section.subsections:
        where = f"{section.section_id}/{sub.number}"
        lines.append(f"{sub.number} {sub.title_vi}")

        # Layer A — never suppressed, never abbreviated. Every technical assertion, every time.
        lines.append(cr.PRESENTATION_HEAD_TECHNICAL)
        lines.extend(f"• {text}" for text in sub.technical_lines_vi)

        # Layer B — the status is on the heading, so an empty layer costs one short line instead of
        # a heading plus a paragraph of disclaimer.
        mark = (cr.PRESENTATION_MARK_SOURCED
                if sub.interpretation_status == INTERPRETATION_SOURCED
                else cr.PRESENTATION_MARK_FACT_ONLY)
        lines.append(f"{cr.PRESENTATION_HEAD_INTERPRETATION}{mark}")
        lines.extend(text for text in sub.interpretation_lines_vi
                     if state.first_time(text, where=f"{where}/B"))

        # Layer C — the slot and its verdict are always rendered. Only the *explanation* of a
        # verdict that has already been explained is dropped.
        if sub.cross_check is not None:
            verdict_mark = (cr.PRESENTATION_MARK_NO_CORRESPONDENCE
                            if sub.cross_check.verdict == CROSS_CHECK_NO_DIRECT_CORRESPONDENCE
                            else f" — {sub.cross_check.verdict} ({sub.cross_check.rule_id})")
            lines.append(f"{cr.PRESENTATION_HEAD_BAZI}{verdict_mark}")
            lines.extend(text for text in sub.cross_check.bazi_lines_vi
                         if state.first_time(text, where=f"{where}/C"))
            if sub.cross_check.note_vi and state.first_time(sub.cross_check.note_vi,
                                                            where=f"{where}/C"):
                lines.append(sub.cross_check.note_vi)

        # Layer D — never suppressed. A summary is short by policy now, not by truncation.
        if sub.summary is not None:
            lines.append(cr.PRESENTATION_HEAD_SUMMARY)
            lines.append(sub.summary.text_vi)
    if section.synthesis is not None:
        # §21 — the natal synthesis narrative is, by construction, the six parts' own layer-B lines
        # concatenated. Rendering both prints the whole block twice, which is the largest single
        # piece of textual duplication in the document and none of it is new content. The parts keep
        # it, attributed to 6.1–6.6 where a reader can act on it; anything genuinely new here (a
        # named synthesis rule's output, when one exists) has not been printed before and survives.
        lines.extend(text for text in section.synthesis.narrative_lines_vi
                     if state.first_time(text, where=f"{section.section_id}/synthesis"))
    return lines


# --- Bát Tự, once, for every section that needs the slot ----------------------------------------


def bazi_cross_check(subsection: str, bazi_set: rel.SectionRelevanceSet, *,
                     lines_vi=()) -> BaziCrossCheck:
    """§9/§15/§21 — the slot is mandatory; the verdict is honest.

    The facts come from Phase 3D's ``BAZI_CROSS_CHECK`` selection and nowhere else, so no section
    can quietly widen what Bát Tự it quotes. With :data:`CROSS_SYSTEM_RULES` empty the verdict is
    always ``NO_DIRECT_CORRESPONDENCE``, and the note says that in the reader's language rather than
    printing the enum (§9).
    """
    rule_id = CROSS_SYSTEM_RULES.get(subsection, "")
    fact_ids: list[str] = []
    for record in bazi_set.bazi_records:
        for fact_id in record.fact_ids:
            if fact_id not in fact_ids:
                fact_ids.append(fact_id)
    note = ("Hai hệ được trình bày song song; bộ quy tắc hiện chưa có quy tắc đủ nguồn để hợp nhất "
            "chúng thành một kết luận chung.")
    return BaziCrossCheck(
        subsection=subsection,
        verdict=(CROSS_CHECK_NO_DIRECT_CORRESPONDENCE if not rule_id
                 else CROSS_CHECK_SUPPORTS),
        bazi_fact_ids=tuple(fact_ids),
        bazi_lines_vi=tuple(lines_vi),
        rule_id=rule_id,
        note_vi=note if not rule_id else "",
    )


def plain_summary(subsection: str, claim_records, *, technical_chars: int = 0) -> PlainSummary:
    """§22 — a paraphrase whose vocabulary is bounded by the claims it was given.

    It receives claim ids and approved text, never the chart, so there is no path by which it could
    reach a star, a hóa, a palace or a pattern its subsection did not already license. The wording is
    deliberately non-committal: a summary may not raise certainty (§22), so it neither adds a modal
    nor removes the engine's.

    **Compression is claim-aware, never a character count.** §21's USA-06 is that a "plain summary"
    which restates every technical line verbatim is longer than the thing it summarises, and so is
    not a summary at all. The fix is to name *whole* claims — never a sentence cut in half — until
    the summary would grow past the technical layer it belongs to, and then to point at layer A for
    the rest. ``claim_ids`` is unchanged either way: which claims the summary rests on is semantics
    and stays exactly as the section approved it, while how many of them are spelled out is
    presentation. That asymmetry is what lets this run without moving the semantic snapshot.

    ``technical_chars`` is the size of the layer being summarised. Zero means "not told", and the
    policy then falls back to naming at most :data:`SUMMARY_SOFT_CLAIM_LIMIT` claims — the old
    behaviour's ceiling, minus the old behaviour's habit of always reaching it.
    """
    records = list(claim_records)
    if not records:
        return PlainSummary(subsection=subsection, claim_ids=(),
                            text_vi="Mục này chưa có dữ kiện đã duyệt để tóm tắt.")
    ids = tuple(record.claim_id for record in records)
    texts = [record.text_vi.rstrip(".") for record in records]

    # A whole claim at a time, while the rendered result still reads as a simplification of the
    # layer above it. `budget` is deliberately a fraction: "shorter than the technical layer" is the
    # floor, and a summary that only just squeaks under it has not simplified anything.
    budget = int(technical_chars * SUMMARY_LENGTH_RATIO) if technical_chars else 0
    named: list[str] = []
    for text in texts[:SUMMARY_SOFT_CLAIM_LIMIT]:
        candidate = named + [text]
        if budget and len(_summary_text(candidate, len(texts))) > budget:
            break
        named.append(text)
    return PlainSummary(subsection=subsection, claim_ids=ids,
                        text_vi=_summary_text(named, len(texts)))


#: How many claims a summary may name before it stops being a summary, when nothing else bounds it.
SUMMARY_SOFT_CLAIM_LIMIT = 6

#: A plain summary aims to be *meaningfully* smaller than the layer it summarises, not merely one
#: character shorter (§21 USA-06). Two-thirds is a presentation constant and nothing reads it but
#: the renderer.
SUMMARY_LENGTH_RATIO = 0.66


def _summary_text(named: list[str], total: int) -> str:
    """The summary sentence for ``named``, saying plainly where the rest of the detail lives.

    ``named`` being empty while ``total`` is not is the case §22 calls "the technical section is
    itself extremely short": the layer above is one short line, so a plain-language restatement of
    it is longer than the thing it restates and simplifies nothing. Pointing at layer A is then the
    honest summary — it refers back rather than repeating, which §22 permits explicitly, and it is
    the one form that is never a truncation of a claim.
    """
    if not named:
        return (cr.PRESENTATION_SUMMARY_REFER_BACK if total
                else "Mục này chưa có dữ kiện đã duyệt để tóm tắt.")
    body = "; ".join(named)
    rest = total - len(named)
    more = "" if rest <= 0 else f"; cùng {rest} dữ kiện nữa nêu đầy đủ ở lớp A"
    return f"Tóm lại, phần này dựa trên các dữ kiện: {body}{more}."


# --- Orchestration ------------------------------------------------------------------------------


@dataclass(frozen=True)
class CompositionContext:
    """Everything a section builder is allowed to read. Note what is *not* here: a model."""

    chart: dict
    snapshot: sn.UnifiedSemanticSnapshot
    claim_set: fr_claims.ClaimSet
    relevance_sets: dict
    catalogue: SemanticClaimCatalogue
    definition: cr.ReportCompositionDefinition

    def relevance(self, section_id: str) -> rel.SectionRelevanceSet:
        try:
            return self.relevance_sets[section_id]
        except KeyError:
            raise CompositionError(f"chưa có SectionRelevanceSet cho {section_id!r}") from None

    def bazi(self) -> rel.SectionRelevanceSet:
        return self.relevance(rel.SECTION_BAZI_CROSS_CHECK)

    def claims_for(self, relevance_set: rel.SectionRelevanceSet, *, summary: bool = False
                   ) -> list[fr_claims.ApprovedClaim]:
        """The section's admitted claims, as semantic records, in a deterministic order.

        Anything the relevance set allowed but that carries a ``DIAGNOSTIC_ONLY`` reportability is
        dropped here as well as there (§20): the engine has two chances to keep a diagnostic concept
        out of a narrative, and it takes both.

        **Fact-class only.** This is the accessor every layer-A builder uses to fill
        ``technical_claim_ids``, so a non-fact claim reaching it is a leak by construction — and it
        is a leak the relevance set cannot prevent, because relevance is decided from *fact ids* and
        a licensed interpretation cites exactly the same facts as the star position it reads. Layer B
        claims are therefore fetched deliberately, by the one builder that owns them
        (:func:`fate_reader.topics._interpretation_claims_for`), and never swept up by proximity.
        """
        ids = relevance_set.summary_allowed_claim_ids if summary else relevance_set.allowed_claim_ids
        out: list[fr_claims.ApprovedClaim] = []
        for legacy_id in ids:
            semantic_id = self.catalogue.legacy_to_semantic.get(legacy_id)
            if semantic_id is None:
                continue
            claim = self.catalogue.by_semantic_id[semantic_id]
            if claim.reportability == rp.DIAGNOSTIC_ONLY or not claim.may_reach_main_brief:
                continue
            if fr_claims.claim_class(claim) != fr_claims.CLASS_FACT:
                continue
            out.append(claim)
        out.sort(key=lambda c: (c.kind, c.text_vi, c.claim_id))
        return out


def build_context(chart: dict, *, claim_set: fr_claims.ClaimSet | None = None,
                  snapshot: sn.UnifiedSemanticSnapshot | None = None,
                  decade_index: int | None = None,
                  year: int | None = None) -> CompositionContext:
    built = snapshot or sn.build(chart)
    claim_set = claim_set or fr_claims.build(chart)
    sets = rel.build_all(built, chart, claim_set=claim_set,
                         decade_index=decade_index, year=year)
    # §3 — no first-adopter role is computed here any more. Migration is identity; adoption is a
    # relation each section records as it admits a claim.
    catalogue = migrate_claims(claim_set, built)
    return CompositionContext(chart=chart, snapshot=built, claim_set=claim_set,
                              relevance_sets=sets, catalogue=catalogue,
                              definition=cr.DEFINITION)


def build_report(chart: dict, *, claim_set: fr_claims.ClaimSet | None = None,
                 snapshot: sn.UnifiedSemanticSnapshot | None = None,
                 requested_sections=None, requested_topics=None,
                 decade_index: int | None = None, year: int | None = None) -> dict:
    """``NEW_FRAMEWORK_V1`` — Sections 1–8, composed. The old pipeline is untouched (§27, 4C §28).

    Section builders are imported here rather than at module load so that each of them may import
    this module for the shared records without a cycle.

    **The two loops below are bracketed by :mod:`fate_reader.progress`**, which is how the loading
    checklist can say which part of a reading it is on instead of sitting on one entry for the whole
    build. It costs a ``ContextVar.get`` when nothing is listening, and the labels are the slots'
    own ``title_vi`` rather than a second copy — a checklist naming a section this composition does
    not declare is exactly what that avoids. See :mod:`fate_reader.progress`.
    """
    from . import annual, decade, natal_synthesis, section1, section3, section4, topics  # noqa: PLC0415 — see docstring
    from . import section2_adapter

    with progress.stage(PROGRESS_CONTEXT_ID, PROGRESS_CONTEXT_LABEL):
        ctx = build_context(chart, claim_set=claim_set, snapshot=snapshot,
                            decade_index=decade_index, year=year)
    order = ctx.definition.assert_client_selection(requested_sections)
    builders = {
        cr.SECTION_INPUT_AND_STRUCTURE: section1.build,
        cr.SECTION_FOUNDATION: section2_adapter.build,
        cr.SECTION_CORE_MENH_THAN_PHUC: section3.build,
        cr.SECTION_PATTERNS_AND_HIGHLIGHTS: section4.build,
        cr.SECTION_TOPICS: lambda c: topics.build(c, requested_topics=requested_topics),
        cr.SECTION_NATAL_SYNTHESIS: natal_synthesis.build,
        cr.SECTION_DECADE: decade.build,
        cr.SECTION_ANNUAL: annual.build,
    }
    sections: list[ReportSection] = []
    for section_id in order:
        build = builders.get(section_id)
        if build is None:
            raise CompositionError(f"composition khai section {section_id!r} mà chưa có builder")
        with progress.stage(section_id, section_progress_label(section_id)):
            sections.append(build(ctx))

    status = report_status(sections, ctx.definition)
    return {
        "framework": cr.FRAMEWORK_NEW,
        "composition": ctx.definition.to_dict(),
        "compositionRegistryHash": cr.registry_hash(),
        "semanticSnapshotId": ctx.snapshot.semantic_snapshot_id,
        "provenanceHash": ctx.snapshot.provenance_hash,
        "reportBuildId": ctx.snapshot.report_build_id,
        "claimIdMigration": ctx.catalogue.migration_map(),
        "claimAdoption": ctx.catalogue.adoption_map(),
        "sections": [section.to_dict() for section in sections],
        "status": status.to_dict(),
        "_sectionObjects": sections,
        "_context": ctx,
    }


def render_lines(report: dict) -> list[str]:
    """The whole report as document lines, with no model involved (§32).

    One :class:`PresentationState` for the whole document: the legend is emitted once at the top and
    the standing explanatory copy underneath it is therefore never reprinted (§21).
    """
    state = PresentationState()
    lines: list[str] = list(presentation_legend())
    state.legend_emitted = True
    for line in lines:
        state.first_time(line, where="LEGEND")
    for section in report["_sectionObjects"]:
        lines.extend(deterministic_section_lines(section, state))
    return lines
