"""Approved claims and ``[[CLAIM:id]]`` tokens — a technical clause is engine-authored, never parsed back.

Why this module exists
----------------------

The pipeline the audit asks for is one-directional::

    canonical facts → approved claims → claim tokens → deterministic renderer → narrative

What shipped before it was a *loop*. The engine handed the model a brief, the model wrote prose, and
:func:`fate_reader.synthesis.validate_narrative` then **read the prose back** — tone-stripping,
regex-matching palace names against ``_PALACE_ALT``, resolving a written chi through
``branch_from_text`` — to work out which technical claims the sentence had made and whether they were
true. That loop is the defect, not the regexes: it can only ever be as good as its ability to
re-derive intent from Vietnamese, it deletes correct sentences when it guesses wrong (which is why
``branch_from_text`` refuses the Tý/Tỵ pair outright rather than picking), and every clause it fails
to recognise is a clause that ships unchecked.

A claim token removes the question. The engine renders the technical clause itself, gives it a
``claim_id``, and the model receives **only the token**::

    Năm 2026, [[CLAIM:c0007]], nên nhịp năm có xu hướng quyết liệt hơn.

The renderer substitutes ``c0007`` for its engine-authored text. There is nothing to parse back,
because the model never wrote the technical words: it wrote the connective tissue around them and
chose *where* a claim belongs, which is the job it is actually good at.

**One clause, one claim_id.** A token expands to exactly one approved claim, and that claim carries
its ``fact_ids``, ``rule_id``, ``layer_signature`` and ``source_ids``. So a technical clause in the
finished document traces back through a single hop — not through a regex's opinion of it.

Approved and rejected are both first-class
------------------------------------------

A gate that only publishes what it allows cannot be audited: "no bad sentences" and "no sentences"
look identical from outside. Every candidate claim the engine builds therefore ends up in exactly one
of two lists, and :class:`ClaimSet` carries both:

``approved``   the claim is licensed; it has a token and a rendering.
``rejected``   the claim is refused, with a ``violation_code``, the ``fact_ids`` it would have
               rested on, its ``layer_signature``, a human ``reason`` and the ``section`` it was
               refused in — and, where one exists, the ``replaced_by`` claim that may be said
               instead.

That last field is what makes the two-way test possible: the rejected wording must be **absent** from
the finished report *and* its approved replacement must be **present**. Deleting the whole paragraph
satisfies the first and fails the second.

What is deliberately still parsed
---------------------------------

Reverse parsing is removed from the *claim* path. It is kept, on purpose, as a **defence in depth over
model-authored connective prose**, because the model can still write a technical word of its own
accord and no token layer can stop it from doing so — only detect it. :func:`unclaimed_technical_terms`
is that detector, and it is the one place this module looks at prose. The difference from what it
replaces is that it no longer has to *understand* the sentence: it asks whether a protected term
appears outside a token, which is a question about set membership, not about Vietnamese.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from dataclasses import dataclass, field

from . import (
    canon,
    interpretation,
    patterns,
    pattern_registry_v2 as v2,
    product_interpretation,
    relations,
    sources,
    synthesis,
)

_log = logging.getLogger(__name__)

# --- Tokens ---------------------------------------------------------------------------------------

#: ``[[CLAIM:c0007]]`` — deliberately unlike anything Vietnamese prose contains, so a stray token is
#: a bug that shows up rather than a phrase that reads plausibly.
CLAIM_TOKEN_RE = re.compile(r"\[\[CLAIM:([A-Za-z0-9_]+)\]\]")
CLAIM_TOKEN_FORMAT = "[[CLAIM:{claim_id}]]"


def claim_token(claim_id: str) -> str:
    return CLAIM_TOKEN_FORMAT.format(claim_id=claim_id)


def token_ids(text: str) -> list[str]:
    """Every claim id referenced by ``text``, in order of appearance, with repeats kept."""
    return CLAIM_TOKEN_RE.findall(text or "")


# --- Kinds ----------------------------------------------------------------------------------------
#
# The six things the audit says a narrative model may not write for itself, plus the synthesis
# conclusion. Each is a claim kind, so "the model wrote a palace name" and "the model merged two
# facts" are different failures with different codes.

KIND_STAR = "STAR_POSITION"
KIND_PATTERN = "PATTERN"
KIND_TRANSFORMATION = "TRANSFORMATION"
KIND_PALACE = "PALACE_LAYER"
KIND_RELATION = "BRANCH_RELATION"
KIND_PERIOD = "PERIOD_SPAN"
KIND_FLANK = "FLANKED_BRANCH"
KIND_VOID = "VOID_POSITION"
KIND_SYNTHESIS = "SYNTHESIS"

#: S2.6 — three ontology-typed kinds beside ``PATTERN``. They exist because forcing every V2 concept
#: through ``PatternClaim`` is exactly how a star family came to be published as a cách: one claim
#: kind means one wording template, and one wording template for six different kinds of thing is the
#: defect. Each claim now says what ontology type it speaks for, and no kind may borrow another's
#: template — see :data:`ONTOLOGY_CLAIM_KIND` and :func:`audit_document`.
KIND_STAR_FAMILY = "STAR_FAMILY"
KIND_DESCRIPTIVE = "DESCRIPTIVE_CONFIGURATION"
KIND_PALACE_STATE = "PALACE_STATE"

#: The one kind that is **not** a fact. Every kind above states where something sits or what the
#: engine computed; this one states what a named edition says a configuration *means*. It is a
#: separate kind rather than a flag on an existing one because :data:`KIND_CLASS` is what decides
#: which presentation layer may carry a claim, and an interpretation that could arrive wearing a
#: fact kind is the exact leak :data:`LAYER_ALLOWED_CLASSES` exists to stop.
KIND_INTERPRETATION = "STAR_AT_MENH_INTERPRETATION"

#: The product's own interpretive policy, as opposed to a source-locked proposition. Kept as a
#: **separate kind** from :data:`KIND_INTERPRETATION` even though both are ``CLASS_INTERPRETATION``,
#: because the two answer to different registries and different gates: one must show an edition and
#: a page, the other must show a named ACTIVE policy rule. Merging them would mean a single gate
#: had to guess which question to ask, and the cheap guess — fall through to the provenance check —
#: silently refuses every product rule, which reads exactly like a registry that is switched off.
KIND_PRODUCT_INTERPRETATION = "PRODUCT_INTERPRETATION"

KINDS = (
    KIND_STAR, KIND_TRANSFORMATION, KIND_PALACE, KIND_RELATION,
    KIND_PERIOD, KIND_FLANK, KIND_VOID, KIND_SYNTHESIS, KIND_PATTERN,
    KIND_STAR_FAMILY, KIND_DESCRIPTIVE, KIND_PALACE_STATE, KIND_INTERPRETATION,
    KIND_PRODUCT_INTERPRETATION,
)

#: Which claim kind an ontology type is allowed to be published as. The mapping is total and
#: one-to-one on purpose: a lookup that can fail is a lookup somebody defaults.
ONTOLOGY_CLAIM_KIND = {
    v2.NAMED_PATTERN: KIND_PATTERN,
    v2.FLANK_PATTERN: KIND_PATTERN,
    v2.TRANSFORMATION_PATTERN: KIND_PATTERN,
    v2.STAR_FAMILY: KIND_STAR_FAMILY,
    v2.DESCRIPTIVE_CONFIGURATION: KIND_DESCRIPTIVE,
    v2.PALACE_STATE: KIND_PALACE_STATE,
}

#: Rejection codes owned by this layer. The synthesis validator's codes are reused where they already
#: name the same defect, so an auditor sees one vocabulary rather than two.
VIOLATION_UNLICENSED_SYNTHESIS = synthesis.VIOLATION_UNLICENSED_SYNTHESIS
VIOLATION_CROSS_LAYER = synthesis.VIOLATION_CROSS_LAYER_CANCELLATION
VIOLATION_GROUP_NOT_COMPLETE = synthesis.VIOLATION_GROUP_NOT_COMPLETE
VIOLATION_SEPARATE_READ = "MERGE_REFUSED_SEPARATE_READ"
VIOLATION_UNKNOWN_CLAIM = "UNKNOWN_CLAIM_TOKEN"
VIOLATION_UNTOKENISED_TERM = "UNTOKENISED_TECHNICAL_TERM"
VIOLATION_UNCLAIMED_FACT = "TECHNICAL_FACT_WITHOUT_CLAIM"
VIOLATION_UNVERIFIED_SOURCE = "SOURCE_NOT_EDITION_LOCKED"
VIOLATION_PATTERN_SOURCE_PENDING = "PATTERN_DEFINITION_SOURCE_PENDING"
VIOLATION_PATTERN_UNCLAIMED = "PATTERN_ASSERTION_WITHOUT_CLAIM"
VIOLATION_PATTERN_QUALITY = "PATTERN_QUALITY_WITHOUT_RULE"
#: S2.6 — the document called something a *cách* that the V2 ontology says is not one. This is the
#: defect the whole phase is about, so it gets its own code rather than being folded into
#: "no claim": there **is** a claim, and the sentence borrowed the wrong type's wording.
VIOLATION_ONTOLOGY_TYPE = "ONTOLOGY_TYPE_RENDERED_AS_NAMED_PATTERN"
#: S2.6 — the document used a retired V1 concept name with its old semantics.
VIOLATION_DEPRECATED_CONCEPT = "DEPRECATED_V1_CONCEPT_ASSERTED"
#: S2.7 — the document asserted a concept whose reportability policy is ``DIAGNOSTIC_ONLY``. A
#: separate code because the sentence is otherwise faultless: right type, right wording, real claim.
#: Existence is not importance, and this is the code that says so.
VIOLATION_DIAGNOSTIC_ONLY_ASSERTED = "DIAGNOSTIC_ONLY_CONCEPT_ASSERTED"

#: S2.8 — the three codes of the *claim containment* round. Each names a different point on the same
#: path, because collapsing them is what let the leak through: the audit that reported
#: ``unlicensed_interpretation_count = 0`` was asking only whether a rule existed, and a rule did.
#:
#: An interpretation-class payload published where a reader is told they are reading engine-computed
#: facts. The propositions may each be licensed; the *layer* is the lie.
VIOLATION_INTERPRETATION_IN_FACT_LAYER = "INTERPRETATION_CLAIM_RENDERED_AS_TECHNICAL_FACT"
#: A fact-class claim whose text asserts an effect, consequence or conclusion. This is the contract
#: breach itself — a FACT claim constructor accepted effect-bearing semantic payload.
VIOLATION_EFFECT_IN_FACT_CLAIM = "FACT_CLAIM_CARRIES_EFFECT_PAYLOAD"
#: An interpretation or synthesis asserted while the rule that licenses it rests on a source that is
#: not edition-locked. §20's release policy already said this; nothing was applying it to synthesis.
VIOLATION_INTERPRETATION_SOURCE_PENDING = "INTERPRETATION_ASSERTED_ON_PENDING_SOURCE"
#: A claim built by a producer that is not allowed to build that kind (§8 producer ownership).
VIOLATION_PRODUCER_NOT_OWNER = "PRODUCER_MAY_NOT_BUILD_THIS_CLAIM_KIND"
#: The rule that licenses this conclusion has been retired (:data:`synthesis.RULE_STATUSES`). It is a
#: separate code from the source-pending one on purpose: "the source is not edition-locked" is a fact
#: about the evidence, while "the rule is withdrawn" is a decision about the product, and an auditor
#: reading a refusal is entitled to know which of the two stopped it.
VIOLATION_RULE_RETIRED = "SYNTHESIS_RULE_RETIRED"

#: The exact words that make a `PARTIAL` claim a partial one. A document naming a cách that only has
#: a partial claim behind it must carry this phrase, or it has quietly rendered "some of X is here"
#: as "X is here" — which is the whole difference the completeness vocabulary exists to keep.
PARTIAL_MARKER_VI = "chưa đủ điều kiện để xác nhận thành cách"

VIOLATION_CODES = (
    VIOLATION_UNLICENSED_SYNTHESIS,
    VIOLATION_CROSS_LAYER,
    VIOLATION_GROUP_NOT_COMPLETE,
    VIOLATION_SEPARATE_READ,
    VIOLATION_UNKNOWN_CLAIM,
    VIOLATION_UNTOKENISED_TERM,
    VIOLATION_UNCLAIMED_FACT,
    VIOLATION_UNVERIFIED_SOURCE,
    VIOLATION_PATTERN_SOURCE_PENDING,
    VIOLATION_PATTERN_UNCLAIMED,
    VIOLATION_PATTERN_QUALITY,
    VIOLATION_ONTOLOGY_TYPE,
    VIOLATION_DEPRECATED_CONCEPT,
    VIOLATION_DIAGNOSTIC_ONLY_ASSERTED,
    VIOLATION_INTERPRETATION_IN_FACT_LAYER,
    VIOLATION_EFFECT_IN_FACT_CLAIM,
    VIOLATION_INTERPRETATION_SOURCE_PENDING,
    VIOLATION_PRODUCER_NOT_OWNER,
    VIOLATION_RULE_RETIRED,
)


# --- The records ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class ApprovedClaim:
    """One engine-authored technical clause, with everything needed to trace it."""

    claim_id: str
    kind: str
    text_vi: str
    fact_ids: tuple[str, ...] = ()
    rule_id: str = ""
    rule_version: str = ""
    source_ids: tuple[str, ...] = ()
    layer_signature: dict = field(default_factory=dict)
    section: str = ""
    snapshot_id: str = ""
    #: S2.6 — the V2 ontology type this claim speaks for, and the concept it came from. Empty for the
    #: kinds that predate the ontology (a star position is not an ontology-typed concept). Carrying
    #: it on the claim is what lets the export gate ask "was this rendered as the right kind of
    #: thing?" instead of guessing from the wording.
    ontology_type: str = ""
    concept_id: str = ""
    #: S2.7 §14 — whether the main narrative may see this claim, and why. Carried on the claim
    #: because the alternative is every consumer re-deriving it from the concept id, and one of them
    #: eventually not bothering. ``""`` for the kinds that predate the ontology, which are unaffected:
    #: reportability is a statement about V2 concepts, not about star positions.
    reportability: str = ""
    may_reach_main_brief: bool = True

    @property
    def token(self) -> str:
        return claim_token(self.claim_id)

    def to_dict(self) -> dict:
        return {
            "claimId": self.claim_id,
            "kind": self.kind,
            "token": self.token,
            "textVi": self.text_vi,
            "factIds": list(self.fact_ids),
            "ruleId": self.rule_id,
            "ruleVersion": self.rule_version,
            "sourceIds": list(self.source_ids),
            "layerSignature": self.layer_signature,
            "section": self.section,
            "snapshotId": self.snapshot_id,
            "ontologyType": self.ontology_type,
            "conceptId": self.concept_id,
            "reportability": self.reportability,
            "mayReachMainBrief": self.may_reach_main_brief,
        }


@dataclass(frozen=True)
class RejectedClaim:
    """One candidate the engine refuses, and — where there is one — what may be said instead."""

    claim_id: str
    violation_code: str
    fact_ids: tuple[str, ...]
    layer_signature: dict
    reason: str
    section: str
    #: The claim id whose text is the sanctioned replacement, when the refusal has one. Its presence
    #: in the finished report is half of the two-way test; the rejected wording's absence is the other.
    replaced_by: str = ""
    #: The wording that must not appear. Kept so a test can assert its absence rather than merely
    #: assert that *something* was removed.
    refused_text_vi: str = ""
    snapshot_id: str = ""

    def to_dict(self) -> dict:
        return {
            "claimId": self.claim_id,
            "violationCode": self.violation_code,
            "factIds": list(self.fact_ids),
            "layerSignature": self.layer_signature,
            "reason": self.reason,
            "section": self.section,
            "replacedBy": self.replaced_by,
            "refusedTextVi": self.refused_text_vi,
            "snapshotId": self.snapshot_id,
        }


# --- S2.8: the claim type contract ------------------------------------------------------------------
#
# What went wrong, in one sentence: **a claim was trusted because its inputs were true.**
#
# ``CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN`` produced a perfectly well-formed ``ApprovedClaim``. It named
# a real rule, cited five real canonical facts, and carried five real source ids. Every check asked
# whether those things existed, and they did — so the claim was published into **layer A, the layer
# whose heading tells the reader they are looking at engine-computed facts**, and the final audit
# reported ``unlicensed_interpretation_count = 0`` while the document said, as a technical fact, that
# Triệt makes a process hard to complete first time.
#
# None of the existing checks were wrong. They were all asking about *licensing*, and the sentence
# was licensed. What nothing asked was **what kind of statement it is**, and therefore **which layer
# may carry it**. That question is what this section adds, and it is deliberately answered from
# structure — kind, rule, producer, provenance — rather than from reading Vietnamese. The text lint
# below is defence in depth and is never the primary mechanism (§6).

#: The five things a claim can be. A claim is exactly one of them, decided by :func:`claim_class`.
CLASS_FACT = "FACT"
CLASS_INTERPRETATION = "INTERPRETATION"
CLASS_SYNTHESIS = "SYNTHESIS"
CLASS_EVENT = "EVENT"
CLASS_QUALIFICATION = "QUALIFICATION"

CLASSES = (CLASS_FACT, CLASS_INTERPRETATION, CLASS_SYNTHESIS, CLASS_EVENT, CLASS_QUALIFICATION)

#: What each class must carry to be publishable at all. A class whose requirements are unmet is not a
#: weaker claim, it is a **refused** one — that asymmetry is the whole point of the contract.
CLASS_REQUIREMENTS = {
    CLASS_FACT: ("deterministic state or relationship already present in the canonical facts",),
    CLASS_INTERPRETATION: (
        "interpretation_rule_id",
        "either edition-locked source provenance (source-backed) "
        "or a named ACTIVE product policy rule (product interpretation)",
    ),
    CLASS_SYNTHESIS: ("synthesis_rule_id", "input fact ids", "edition-locked source provenance"),
    CLASS_EVENT: ("event_rule_id",),
    CLASS_QUALIFICATION: ("qualification_effect", "a verified qualification rule"),
}

#: Every claim kind's *base* class. ``KIND_SYNTHESIS`` is the one kind whose class depends on the
#: claim rather than only on the kind — see :func:`claim_class`.
KIND_CLASS = {
    KIND_STAR: CLASS_FACT,
    KIND_PATTERN: CLASS_FACT,
    KIND_TRANSFORMATION: CLASS_FACT,
    KIND_PALACE: CLASS_FACT,
    KIND_RELATION: CLASS_FACT,
    KIND_PERIOD: CLASS_FACT,
    KIND_FLANK: CLASS_FACT,
    KIND_VOID: CLASS_FACT,
    KIND_STAR_FAMILY: CLASS_FACT,
    KIND_DESCRIPTIVE: CLASS_FACT,
    KIND_PALACE_STATE: CLASS_FACT,
    KIND_SYNTHESIS: CLASS_SYNTHESIS,
    KIND_INTERPRETATION: CLASS_INTERPRETATION,
    KIND_PRODUCT_INTERPRETATION: CLASS_INTERPRETATION,
}

#: Kinds minted outside this module — section 1's input echo, the foundation subsections, the period
#: and palace mappings. They are all deterministic echoes of the snapshot and are fact-class; listing
#: them means an unknown kind stays *unknown* rather than defaulting quietly into ``FACT``.
EXTERNAL_FACT_KINDS = (
    "REPORT_INPUT_STRUCTURE",
    "FOUNDATION_YIN_YANG", "FOUNDATION_MENH_CUC", "FOUNDATION_TRANG_SINH",
    "annual_palace_mapping", "decade_palace_mapping", "period_activation",
)


def claim_class(claim: "ApprovedClaim") -> str:
    """Which of :data:`CLASSES` this claim is.

    Only ``KIND_SYNTHESIS`` is conditional, and the condition is one the engine already computes:
    ``NO_SYNTHESIS_RULE`` means *a rule looked at this combination and declined to merge it*, so the
    claim is a juxtaposition of deterministic facts that draws no conclusion. That is a fact, and
    117 of the 118 synthesis claims rendered across the regression corpus are exactly that. A
    synthesis claim naming a **real** rule is the other thing: a conclusion, and conclusions are not
    facts however true their inputs are.
    """
    kind = getattr(claim, "kind", "")
    if kind == KIND_SYNTHESIS:
        rule_id = getattr(claim, "rule_id", "") or ""
        if not rule_id or rule_id == synthesis.NO_SYNTHESIS_RULE:
            return CLASS_FACT
        return CLASS_SYNTHESIS
    if kind in KIND_CLASS:
        return KIND_CLASS[kind]
    if kind in EXTERNAL_FACT_KINDS:
        return CLASS_FACT
    return CLASS_FACT if kind else CLASS_FACT


#: §8 — which claim kinds each producer is allowed to build. A producer that is not listed may build
#: nothing; a producer that is listed may build nothing else. The map is over *module.function*
#: because "the pattern detector" is not a thing the code can check and ``pattern_engine_v2.detect``
#: is.
PRODUCER_OWNERSHIP = {
    "fate_reader.claims._fact_claim": (
        KIND_STAR, KIND_PALACE, KIND_RELATION, KIND_VOID, KIND_FLANK, KIND_TRANSFORMATION),
    "fate_reader.claims._period_claims": (KIND_PERIOD,),
    "fate_reader.claims._synthesis_claims": (KIND_SYNTHESIS,),
    "fate_reader.claims._ontology_claims": (
        KIND_PATTERN, KIND_STAR_FAMILY, KIND_DESCRIPTIVE, KIND_PALACE_STATE),
    "fate_reader.claims._interpretation_claims": (KIND_INTERPRETATION,),
    "fate_reader.claims._product_interpretation_claims": (KIND_PRODUCT_INTERPRETATION,),
    "fate_reader.section1.build": ("REPORT_INPUT_STRUCTURE",),
    "fate_reader.section2.build": (
        "FOUNDATION_YIN_YANG", "FOUNDATION_MENH_CUC", "FOUNDATION_TRANG_SINH"),
    "fate_reader.period_context": ("period_activation", "decade_palace_mapping",
                                   "annual_palace_mapping"),
}

#: The classes each producer may emit, derived from the kinds it owns. Derived rather than declared
#: so the two can never disagree.
PRODUCER_CLASSES = {
    producer: tuple(sorted({
        KIND_CLASS.get(kind, CLASS_FACT) if kind != KIND_SYNTHESIS else CLASS_SYNTHESIS
        for kind in kinds
    }))
    for producer, kinds in PRODUCER_OWNERSHIP.items()
}


class ClaimContractError(RuntimeError):
    """A claim was built that the type contract forbids. Raised, never logged and continued."""


# --- The presentation-layer contract ----------------------------------------------------------------

#: The presentation layer ids, duplicated here as plain strings rather than imported from
#: :mod:`fate_reader.composition`, because composition imports this module. The invariant check in
#: :func:`layer_contract_selftest` asserts the two spellings are identical, so the duplication cannot
#: drift into a second definition.
LAYER_A_TECHNICAL = "A_TECHNICAL"
LAYER_B_INTERPRETATION = "B_INTERPRETATION"
LAYER_C_BAZI = "C_BAZI_CROSS_CHECK"
LAYER_D_SUMMARY = "D_PLAIN_SUMMARY"

#: **Which claim classes each presentation layer may carry.** This is the rule the leak broke, and
#: it is stated once, here, so no producer has to remember it.
#:
#: Layer A is headed *"A · Dữ kiện"* — data. A reader is entitled to treat everything under it as
#: engine-computed fact, which is precisely why an interpretation may not appear there even when it
#: is correct and licensed. Layer D restates layer A, so it inherits A's restriction.
LAYER_ALLOWED_CLASSES = {
    LAYER_A_TECHNICAL: (CLASS_FACT,),
    LAYER_B_INTERPRETATION: (CLASS_FACT, CLASS_INTERPRETATION, CLASS_SYNTHESIS),
    LAYER_C_BAZI: (CLASS_FACT,),
    LAYER_D_SUMMARY: (CLASS_FACT,),
}


def layer_violations(layer: str, claims) -> list[dict]:
    """Every claim in ``claims`` that ``layer`` may not carry.

    Returns records rather than raising, so a caller can report all of them at once — an audit that
    stops at the first violation cannot say how big the problem is.
    """
    allowed = LAYER_ALLOWED_CLASSES.get(layer)
    if allowed is None:
        return []
    out: list[dict] = []
    for claim in claims:
        cls = claim_class(claim)
        if cls in allowed:
            continue
        out.append({
            "code": VIOLATION_INTERPRETATION_IN_FACT_LAYER,
            "claimId": getattr(claim, "claim_id", ""),
            "kind": getattr(claim, "kind", ""),
            "claimClass": cls,
            "layer": layer,
            "allowedClasses": list(allowed),
            "ruleId": getattr(claim, "rule_id", ""),
            "textVi": getattr(claim, "text_vi", "")[:400],
        })
    return out


# --- Claim-level provenance, defined once for the app and the audit ---------------------------------

PROVENANCE_LOCKED = "LOCKED"
PROVENANCE_PENDING = "SOURCE_PENDING"
PROVENANCE_CONFLICT = "CONFLICT"
PROVENANCE_UNSUPPORTED = "UNSUPPORTED"
#: The product policy's own class. It exists because ``UNSUPPORTED`` already means something
#: specific — *nobody approved this* — and a rule in :mod:`fate_reader.product_interpretation` was
#: approved, by a named and versioned product decision rather than by a page number.
#:
#: Without it the two were indistinguishable, and the existing cutover audit reported **41 correct,
#: intended claims** as unlicensed assertions on the very first run after Product Interpretation V1
#: shipped. That is a true sentence in the wrong category, and it is precisely how a real leak comes
#: to be ignored: an audit whose alarm is known to be wrong stops being read.
PROVENANCE_PRODUCT_POLICY = "PRODUCT_POLICY"

#: A **derivation** source is deterministic and carries no edition or page: the user's own birth
#: data, the period engine, the palace rotation. There is no text to verify it against, so it is
#: locked by construction. It is emphatically *not* the same thing as a doctrine source that somebody
#: checked against a printed edition — §11 of the containment brief is about exactly that conflation,
#: and :func:`section_source_status` keeps the two apart in its answer.
SOURCE_USER_BIRTH_DATA = "FR_USER_SUPPLIED_BIRTH_DATA"

#: Review status → provenance class, for a declared doctrine source.
_REVIEW_TO_PROVENANCE = {
    "VERIFIED": PROVENANCE_LOCKED,
    "PARTIALLY_VERIFIED": PROVENANCE_LOCKED,
    "SOURCE_PENDING": PROVENANCE_PENDING,
    "NEEDS_REVIEW": PROVENANCE_PENDING,
    "SOURCE_CONFLICT": PROVENANCE_CONFLICT,
}


def derivation_source_ids() -> frozenset:
    """Source ids that are deterministic derivations rather than doctrine.

    A rule's **own** ``source_id`` is deliberately *not* here. It used to be — the audit added every
    ``synthesis.RULES[*].source_id`` to this set — and that is a rule certifying its own source: a
    conclusion resting on ``FR_CROSS_SOURCE_SYNTHESIS_2.1``, an id declared in no registry, was
    reported ``LOCKED`` because the rule that needed it said it existed. Circular self-certification
    is how the canary's provenance looked clean.
    """
    from . import period_context as pctx  # noqa: PLC0415 — local, to keep the import graph flat.

    out = set(canon.FACT_SOURCES.values())
    out.add(SOURCE_USER_BIRTH_DATA)
    out.add(getattr(pctx, "SOURCE_PERIOD_ENGINE", ""))
    out.add(getattr(v2, "ACTIVE_TU_HOA_SCHOOL", ""))
    out.add(getattr(synthesis, "RULESET_ID", ""))
    out.discard("")
    return frozenset(out)


def source_provenance(source_id: str) -> str:
    """One source id's provenance class."""
    record = sources.SOURCES.get(source_id)
    if record is not None:
        return _REVIEW_TO_PROVENANCE.get(
            getattr(record, "review_status", ""), PROVENANCE_PENDING)
    if source_id in derivation_source_ids():
        return PROVENANCE_LOCKED
    if source_id == product_interpretation.POLICY_ID:
        return PROVENANCE_PRODUCT_POLICY
    return PROVENANCE_UNSUPPORTED


def claim_provenance(claim: "ApprovedClaim") -> dict:
    """A claim's provenance class, worst-of over its sources, plus how it got there.

    ``viaDoctrine`` is the field §11 needs: a claim can be ``LOCKED`` because a printed edition was
    checked, or ``LOCKED`` because it is the user's own birth date. Those are both locked and they
    are not the same sentence to a reader.
    """
    source_ids = tuple(getattr(claim, "source_ids", ()) or ())
    if not source_ids:
        return {"status": PROVENANCE_UNSUPPORTED, "viaDoctrine": False, "viaDerivation": False,
                "sourceIds": [], "unknownSourceIds": []}
    derivation = derivation_source_ids()
    ranked: list[str] = []
    unknown: list[str] = []
    via_doctrine = False
    via_derivation = False
    via_product_policy = False
    for source_id in source_ids:
        record = sources.SOURCES.get(source_id)
        if record is not None:
            via_doctrine = True
            ranked.append(_REVIEW_TO_PROVENANCE.get(
                getattr(record, "review_status", ""), PROVENANCE_PENDING))
            continue
        if source_id in derivation:
            via_derivation = True
            ranked.append(PROVENANCE_LOCKED)
            continue
        if source_id == product_interpretation.POLICY_ID:
            via_product_policy = True
            ranked.append(PROVENANCE_PRODUCT_POLICY)
            continue
        unknown.append(source_id)
    if unknown:
        status = PROVENANCE_UNSUPPORTED
    elif PROVENANCE_CONFLICT in ranked:
        status = PROVENANCE_CONFLICT
    elif PROVENANCE_PENDING in ranked:
        status = PROVENANCE_PENDING
    elif PROVENANCE_PRODUCT_POLICY in ranked:
        # Ranked below LOCKED and above UNSUPPORTED, deliberately. A claim mixing a locked source
        # with the product policy is *not* fully locked, and reporting it as locked would be the
        # quiet upgrade this whole layer exists to prevent.
        status = PROVENANCE_PRODUCT_POLICY
    elif ranked:
        status = PROVENANCE_LOCKED
    else:
        status = PROVENANCE_UNSUPPORTED
    return {"status": status, "viaDoctrine": via_doctrine, "viaDerivation": via_derivation,
            "viaProductPolicy": via_product_policy,
            "sourceIds": list(source_ids), "unknownSourceIds": sorted(unknown)}


#: The three answers :func:`section_source_status` can give, and what each licenses a section to say.
SECTION_SOURCE_ALL_LOCKED_DOCTRINE = "ALL_LOCKED_DOCTRINE"
SECTION_SOURCE_ALL_DETERMINISTIC = "ALL_DETERMINISTIC"
SECTION_SOURCE_MIXED = "MIXED"


def section_source_status(claims) -> dict:
    """§11 — a section's source state, **computed from the claims it actually renders**.

    Nothing here reads a section's completeness, and that is the fix: the old sentence came from
    ``composition.source_status_for(relevance_set)``, which answers a different question (did the
    relevance engine find everything it wanted?) and was then printed as an absolute statement about
    provenance. The two agreed by luck.
    """
    rows = [dict(claim_provenance(claim), claimId=getattr(claim, "claim_id", ""),
                 kind=getattr(claim, "kind", ""))
            for claim in claims]
    statuses = {row["status"] for row in rows}
    if not rows:
        verdict = SECTION_SOURCE_MIXED
    elif statuses == {PROVENANCE_LOCKED}:
        verdict = (SECTION_SOURCE_ALL_DETERMINISTIC
                   if not any(row["viaDoctrine"] for row in rows)
                   else SECTION_SOURCE_ALL_LOCKED_DOCTRINE)
    else:
        verdict = SECTION_SOURCE_MIXED
    return {"verdict": verdict, "byStatus": {s: sum(1 for r in rows if r["status"] == s)
                                             for s in sorted(statuses)},
            "claims": rows}


# --- The semantic lint: defence in depth, never the primary mechanism -------------------------------
#
# §6 is explicit that correctness comes from claim typing and rule ownership, and that a regex is not
# allowed to be the mechanism. It is still worth having, for one reason: the contract above is
# structural, so it cannot catch a *fact-class producer* that writes an effect into its own text. The
# star-position producer emitting "Triệt tại Mão khiến tiến trình khó đi thẳng" would be a genuine
# FACT claim by every structural test, and only its words give it away.
#
# The families are controlled vocabulary, not free-form matching, so a hit says *what kind* of
# forbidden move was made.

EFFECT_FAMILY_CAUSAL = "CAUSAL"
EFFECT_FAMILY_TENDENCY = "TENDENCY"
EFFECT_FAMILY_FACILITATION = "FACILITATION"
EFFECT_FAMILY_OBSTRUCTION = "OBSTRUCTION"
EFFECT_FAMILY_CANCELLATION = "CANCELLATION"
EFFECT_FAMILY_DELAY = "DELAY"
EFFECT_FAMILY_MAGNITUDE = "MAGNITUDE"
EFFECT_FAMILY_VERDICT = "VERDICT"
EFFECT_FAMILY_OUTCOME = "OUTCOME"

#: Phrase families. Every phrase is a *whole-word* Vietnamese fragment; matching is on the
#: accent-preserved lowercase text, because stripping accents merges words that mean different
#: things.
EFFECT_FAMILIES = {
    EFFECT_FAMILY_CAUSAL: (
        "dẫn đến", "khiến", "làm cho", "gây ra", "kéo theo", "do đó", "vì vậy", "cho nên",
        "nên có thể kết luận", "cho thấy sẽ",
    ),
    EFFECT_FAMILY_TENDENCY: (
        "dễ phát sinh", "dễ dẫn", "có xu hướng", "thường xảy ra", "hay gặp",
    ),
    EFFECT_FAMILY_FACILITATION: (
        "đường xử lý", "thuận lợi", "được nâng đỡ", "giúp cho", "hỗ trợ cho", "mở đường",
    ),
    EFFECT_FAMILY_OBSTRUCTION: (
        "bất lợi", "cản trở", "khó đi thẳng", "chịu sức ép", "phải sửa",
        "khó khăn cho", "ngăn trở",
    ),
    EFFECT_FAMILY_CANCELLATION: (
        "hóa giải", "hoá giải", "xóa được", "xoá được", "triệt tiêu", "bù lại được",
    ),
    # Tuần/Triệt → delay is §13's leak shape C and the ``TUAN_TRIET_IS_DELAY`` legacy shortcut, and
    # it is the one effect Vietnamese states without any causal connective at all: *Tuần làm sự việc
    # đến muộn* has no "khiến", no "dẫn đến", nothing for a connective list to catch. It needs its own
    # family or it is invisible to every other one.
    EFFECT_FAMILY_DELAY: (
        "đến muộn", "chậm trễ", "chậm lại", "muộn hơn", "trì hoãn", "trì trệ",
        "gián đoạn", "đứt gãy", "trắc trở", "kéo dài thời gian",
    ),
    EFFECT_FAMILY_MAGNITUDE: ("tăng lên", "giảm đi", "mạnh hơn", "yếu hơn", "tốt hơn", "xấu hơn"),
    EFFECT_FAMILY_VERDICT: ("là tốt", "là xấu", "rất tốt", "rất xấu", "cát lợi", "hung hại"),
    EFFECT_FAMILY_OUTCOME: (
        "giàu có", "nghèo khó", "thành đạt", "thất bại", "phá sản", "ly hôn", "bệnh nặng",
    ),
}

#: A sentence that *denies* a conclusion, or explains that the engine will not draw one, must not be
#: flagged for containing the words of the conclusion it is refusing. This is the negation handling
#: §6 asks for, and without it the framework's own containment copy — which is full of phrases like
#: "không có quy tắc cho phép kết luận …" — becomes the loudest source of false positives in the
#: report.
NEGATION_MARKERS = (
    "không có quy tắc", "chưa có quy tắc", "không được", "không kết luận", "không dự đoán",
    "không khẳng định", "không suy ra", "không coi", "không nói", "không phải là",
    "không đưa ra", "chưa đủ điều kiện", "đọc rời", "đọc tách", "tách nhau", "không xếp hạng",
    "không gán", "không so sánh", "không đối chiếu", "không hợp nhất", "không ghép",
)


def _norm_vi(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", (text or "")).lower().split())


def _sentences_vi(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+", text or "") if s.strip()]


def effect_findings(text_vi: str) -> list[dict]:
    """Every effect-bearing phrase in ``text_vi``, by family, with negated sentences excluded.

    Sentence-scoped on purpose: a paragraph that states a fact and then refuses a conclusion about it
    must not have the refusal launder the fact, nor the fact condemn the refusal.
    """
    out: list[dict] = []
    for sentence in _sentences_vi(text_vi):
        norm = _norm_vi(sentence)
        if any(marker in norm for marker in NEGATION_MARKERS):
            continue
        for family, phrases in EFFECT_FAMILIES.items():
            for phrase in phrases:
                if phrase in norm:
                    out.append({"family": family, "phrase": phrase, "sentence": sentence[:400]})
    return out


def fact_claim_violations(claim: "ApprovedClaim") -> list[dict]:
    """§7 — the fact-class contract, checked over one claim.

    A fact claim may assert only deterministic state already present in the facts. If its text
    carries effect language it has smuggled a conclusion into the layer a reader trusts, and that is
    true whether it arrived through a producer bug or through an approved claim being mistyped.
    """
    if claim_class(claim) != CLASS_FACT:
        return []
    findings = effect_findings(getattr(claim, "text_vi", ""))
    if not findings:
        return []
    return [{
        "code": VIOLATION_EFFECT_IN_FACT_CLAIM,
        "claimId": getattr(claim, "claim_id", ""),
        "kind": getattr(claim, "kind", ""),
        "claimClass": CLASS_FACT,
        "ruleId": getattr(claim, "rule_id", ""),
        "findings": findings,
        "textVi": getattr(claim, "text_vi", "")[:400],
    }]


def interpretation_publishable(claim: "ApprovedClaim") -> tuple[bool, str]:
    """May an interpretation- or synthesis-class claim be asserted at all? ``(ok, reason)``.

    §20's release policy, applied where it was never applied: *a pattern definition or an
    interpretation on a pending source may not be asserted*. A synthesis claim was exempt only
    because the audit resolved its rule's source through the rule itself.

    Two registries are consulted, in order, and the order does not matter — a rule id lives in
    exactly one of them. What matters is that **neither registry may vouch for a rule the other
    owns**: :mod:`fate_reader.interpretation` applies its own status gate as well as the provenance
    gate, because "a human accepted this rule" and "the source has an edition and a page" are
    different questions and a rule needs both answered yes. Falling through to a generic
    ``PROVENANCE_LOCKED`` check would answer only the second.
    """
    cls = claim_class(claim)
    if cls == CLASS_FACT:
        return True, ""
    rule_id = getattr(claim, "rule_id", "") or ""
    if not rule_id:
        return False, f"{cls.lower()} claim carries no rule id"
    if rule_id in interpretation.RULES:
        return interpretation.publishable(rule_id)
    if rule_id in product_interpretation.RULES:
        # A third registry, and the *shortest* gate of the three: a product interpretation rests on
        # a named ACTIVE policy rule rather than on an edition. That is the product decision this
        # release makes, and it is made visible here rather than by quietly widening the provenance
        # check — the two questions stay separate, and each rule is asked only the one its registry
        # can answer.
        return product_interpretation.publishable(rule_id)
    rule = synthesis.RULES.get(rule_id)
    if rule is None:
        return False, f"{rule_id} is in no rule registry"
    status = source_provenance(rule.source_id)
    if status != PROVENANCE_LOCKED:
        return False, (f"{rule_id} rests on {rule.source_id} "
                       f"({status}, source_location={rule.source_location})")
    return True, ""


def claim_contract_violations(claim: "ApprovedClaim") -> list[dict]:
    """Every way one claim breaks the §7 contract. Empty means it may be published."""
    out = list(fact_claim_violations(claim))
    ok, reason = interpretation_publishable(claim)
    if not ok:
        out.append({
            "code": VIOLATION_INTERPRETATION_SOURCE_PENDING,
            "claimId": getattr(claim, "claim_id", ""),
            "kind": getattr(claim, "kind", ""),
            "claimClass": claim_class(claim),
            "ruleId": getattr(claim, "rule_id", ""),
            "reason": reason,
            "textVi": getattr(claim, "text_vi", "")[:400],
        })
    return out


def layer_contract_selftest() -> list[str]:
    """Assert this module's layer ids match :mod:`fate_reader.composition`'s. Empty means they do."""
    from . import composition as comp  # noqa: PLC0415 — test-only, avoids an import cycle at load.

    problems: list[str] = []
    for mine, theirs in ((LAYER_A_TECHNICAL, comp.LAYER_TECHNICAL),
                         (LAYER_B_INTERPRETATION, comp.LAYER_INTERPRETATION),
                         (LAYER_C_BAZI, comp.LAYER_BAZI),
                         (LAYER_D_SUMMARY, comp.LAYER_SUMMARY)):
        if mine != theirs:
            problems.append(f"layer id drift: claims={mine!r} composition={theirs!r}")
    return problems


# --- Building the set -----------------------------------------------------------------------------


def _claim_id(kind: str, key: str = "", *, fact_ids=(), layer_signature=None,
              section: str = "", rule: str = "") -> str:
    """A content-addressed id over the claim's **whole semantic payload**.

    Sequential ids (``claim_0001``) renumber the document when one fact appears, which makes two
    builds impossible to diff. But hashing a short key is not enough either, and that was the third
    defect of this round: cross-layer refusals were keyed on ``star|hóa|hóa`` alone, so the same star
    carrying the same pair of transformations in two different palaces produced **the same id** —
    seven collisions in one fixture, each hiding a distinct refusal from an auditor counting them.

    The identity is therefore the payload an auditor would use to tell two claims apart: type,
    sorted fact ids, layer signature, section, and the rule or violation code. Two claims with the
    same id must be the same claim; two claims that differ anywhere must differ here.
    """
    payload = json.dumps(
        {
            "kind": kind,
            "key": key,
            "factIds": sorted(str(f) for f in (fact_ids or ())),
            "layerSignature": layer_signature or {},
            "section": section,
            "rule": rule,
        },
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return f"c_{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:12]}"


def _fact_source_ids(family: str, detail: dict) -> tuple[str, ...]:
    """Where a fact's authority comes from — scoped to the proposition, not to the whole engine.

    The fifth defect: 119 of 151 approved claims carried ``sourceIds: []`` while
    ``canon.FACT_SOURCES`` knew the source for every family. The claim was reading only
    ``detail["sourceId"]``, which most families never set, so the provenance the snapshot already
    had never reached the claim that needed it. A source is a property of the fact, so it is derived
    here rather than filled in by anyone downstream — least of all a narrative model.

    **Source Locking S1 narrowed it.** ``canon.FACT_SOURCES`` answers per *family*, and for
    ``star_position`` that one answer covered twenty-five different placement rules at once: a claim
    about Lộc Tồn and a claim about Đẩu Quân cited the identical string, so no page could ever be
    checked against either. The scoped registry answers per *star*, so "Kình Dương một cung sau Lộc
    Tồn" now cites the record that makes exactly that assertion. The family answer stays as the
    fallback for anything the inventory does not recognise — losing provenance would be worse than
    carrying a coarse one, and :func:`fate_reader.sources.release_gate` reports the coarse ones as
    unmigrated rather than letting them pass quietly.
    """
    out: list[str] = []

    def add(value: str) -> None:
        if value and value not in out:
            out.append(value)

    if family == canon.FAMILY_STAR_POSITION:
        add(sources.source_for_star(str(detail.get("star") or "")))
    elif family == canon.FAMILY_FLANKED_BRANCH:
        # A flank is two star positions and nothing else, so it inherits both — never a third id of
        # its own, which would be a source for a proposition no book states.
        for side in ("left", "right"):
            star = (detail.get(side) or {}).get("star") if isinstance(detail.get(side), dict) else ""
            add(sources.source_for_star(str(star or "")))
    elif family == canon.FAMILY_VOID_POSITION:
        add(sources.source_for_void(str(detail.get("void") or "")))

    if not out:
        registry = canon.FACT_SOURCES.get(family)
        if registry:
            add(registry)
    own = detail.get("sourceId")
    if own:
        add(str(own))
    return tuple(out)


def _fact_claim(fact: dict, snapshot_id: str) -> ApprovedClaim | None:
    """One canonical fact rendered as a sayable clause, or ``None`` when it is not worth saying."""
    family = fact["family"]
    detail = fact.get("detail") or {}
    fact_id = fact["factId"]

    if family == canon.FAMILY_STAR_POSITION:
        kind, text = KIND_STAR, (
            f"{detail.get('star', '')} tại địa chi {detail.get('branchVi', '')}"
        )
    elif family == canon.FAMILY_FLANKED_BRANCH:
        kind, text = KIND_FLANK, (
            f"{detail.get('pairVi', '')} giáp địa chi {detail.get('branchVi', '')}"
        )
    elif family == canon.FAMILY_PALACE_MAPPING:
        kind, text = KIND_PALACE, str(detail.get("token") or fact.get("value") or "")
    elif family == canon.FAMILY_BRANCH_RELATION:
        names = " – ".join(detail.get("participantsVi") or [])
        token = detail.get("token") or ""
        status = detail.get("formationStatus") or detail.get("status") or ""
        if status and status != relations.FORMATION_MEMBERSHIP and token:
            body = f"{names}: {relations.relation_label_vi(fact['value'])} ({token})"
            if detail.get("missingVi"):
                body += f", còn thiếu {', '.join(detail['missingVi'])}"
        else:
            body = f"{names} ở thế {relations.relation_label_vi(fact['value'])}"
            also = detail.get("alsoCodes") or []
            if also:
                body += (" (đồng thời "
                         + ", ".join(relations.relation_label_vi(code) for code in also) + ")")
        kind, text = KIND_RELATION, body
    elif family == canon.FAMILY_VOID_POSITION:
        kind, text = KIND_VOID, (
            f"{detail.get('void', '')} tại địa chi {detail.get('branchVi', '')}"
        )
    elif family == canon.FAMILY_TRANSFORMATION:
        kind, text = KIND_TRANSFORMATION, canon.transformation_label_with_layer(fact)
    else:
        return None

    text = (text or "").strip()
    if not text:
        return None
    signature = (_layer_signature_of(detail) if detail.get("layerSignature") is not None
                 else {"layers": [fact.get("layer") or canon.LAYER_UNSCOPED], "mixed": False})
    return ApprovedClaim(
        claim_id=_claim_id(kind, fact_id, fact_ids=(fact_id,), layer_signature=signature,
                           section=str(fact.get("layer") or ""), rule=family),
        kind=kind,
        text_vi=text,
        fact_ids=(fact_id,),
        layer_signature=signature,
        source_ids=_fact_source_ids(family, detail),
        snapshot_id=snapshot_id,
    )


def _period_claims(chart: dict, snapshot_id: str) -> list[ApprovedClaim]:
    """Every đại vận boundary as a claim, so a decade span is never written by the model."""
    from . import periods  # noqa: PLC0415 — imported here to keep this module's import graph flat.

    out: list[ApprovedClaim] = []
    for period in periods.tuvi_decades(chart):
        record = period.to_dict()
        key = f"{record.get('index')}:{record.get('startAge')}-{record.get('endAge')}"
        out.append(
            ApprovedClaim(
                claim_id=_claim_id(KIND_PERIOD, key, fact_ids=(f"period:{key}",),
                                   layer_signature={"layers": [synthesis.LAYER_DECADE]},
                                   rule="period_boundary"),
                kind=KIND_PERIOD,
                text_vi=(f"đại vận {record.get('index')} ({record.get('startAge')}–"
                         f"{record.get('endAge')} tuổi)"),
                fact_ids=(f"period:{key}",),
                source_ids=(canon.FACT_SOURCES.get(canon.FAMILY_PALACE_MAPPING, ""),),
                layer_signature={"layers": [synthesis.LAYER_DECADE]},
                snapshot_id=snapshot_id,
            )
        )
    return out


def _synthesis_claims(chart: dict, period_index: int | None, snapshot_id: str,
                      fact_index: dict) -> tuple[list[ApprovedClaim], list[RejectedClaim]]:
    """Licensed conclusions become claims; refused ones become rejections with a code and a reason.

    ``fact_index`` is the snapshot's canonical index. Every fact id a refusal cites is resolved
    against it — the fourth defect of this round was refusals citing ``transformation:HOA_KY@CU_MON@
    NATAL`` strings that were *composed here* and existed in no snapshot, so an auditor reading
    ``rejected_claims.json`` saw eighteen refusals resting on facts the chart does not contain.
    """
    layer = synthesis.synthesize_chart(chart, period_index)
    approved: list[ApprovedClaim] = []
    rejected: list[RejectedClaim] = []

    def _resolve_transformation(star_code: str, hoa: str, layer_name: str) -> str:
        """The real canonical fact id for one transformation, or ``""`` when the snapshot has none."""
        for fact_id, fact in fact_index.items():
            if fact.get("family") != canon.FAMILY_TRANSFORMATION:
                continue
            detail = fact.get("detail") or {}
            if (str(detail.get("starCode")) == str(star_code)
                    and str(detail.get("transformation")) == str(hoa)
                    and str(fact.get("layer") or "") == str(layer_name)):
                return fact_id
        return ""

    for record in layer["records"]:
        facts = tuple(f for f in (record.get("factIds") or record.get("inputFacts") or ())
                      if f in fact_index)
        signature = {"layers": [record.get("activeLayer") or canon.LAYER_UNSCOPED],
                     "mixed": False}
        section = str(record.get("activePalace") or "")
        stars = ", ".join(record.get("stars") or [])
        key = f"{record.get('branchCode')}|{record.get('combinationKey') or stars}"
        status = record.get("combinationStatus")
        # A synthesis rests on its facts, so its provenance is theirs plus the rule's own source.
        fact_sources: list[str] = []
        for fact_id in facts:
            entry = fact_index.get(fact_id) or {}
            for source in _fact_source_ids(entry.get("family", ""), entry.get("detail") or {}):
                if source not in fact_sources:
                    fact_sources.append(source)
        own_source = str(record.get("sourceId") or "")
        sources = list(fact_sources)
        if own_source and own_source not in sources:
            sources.append(own_source)

        if status == synthesis.STATUS_SUPPORTED_SYNTHESIS and record.get("narrativeVi"):
            candidate = ApprovedClaim(
                claim_id=_claim_id(KIND_SYNTHESIS, key, fact_ids=facts,
                                   layer_signature=signature, section=section,
                                   rule=str(record.get("ruleId") or "")),
                kind=KIND_SYNTHESIS,
                text_vi=str(record["narrativeVi"]).strip(),
                fact_ids=facts,
                rule_id=str(record.get("ruleId") or ""),
                rule_version=str(record.get("ruleVersion") or ""),
                source_ids=tuple(sources),
                layer_signature=signature,
                section=section,
                snapshot_id=snapshot_id,
            )
            # S2.8 — the claim layer no longer approves a conclusion merely because a rule fired and
            # its input facts are true. A licensed rule earns the *right to be considered*; the §7
            # contract decides whether the conclusion may be asserted, and an interpretation resting
            # on a source nobody has edition-locked may not be. This is the gate the canary walked
            # through: ``CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN`` names a real rule whose source id
            # ``FR_CROSS_SOURCE_SYNTHESIS_2.1`` is declared in no registry and carries
            # ``source_location=SOURCE_PENDING``, under an authority the rule itself labels a product
            # decision rather than doctrine.
            contract = claim_contract_violations(candidate)
            if not contract and synthesis.rule_is_retired(candidate.rule_id):
                # The backstop, and the reason retirement is a state rather than a note: today this
                # rule's conclusion is refused by the contract above, so this branch is unreachable
                # for it — but "unreachable because something else happens to refuse it" is exactly
                # the ambiguity the retirement removes. A withdrawn rule may not publish on its own
                # authority, whatever the evidence gate later decides.
                #
                # It is appended *only* when the contract found nothing, so a rule that is both
                # retired and contract-refused keeps the refusal code and reason it already had.
                # Retirement is a state change; it is not allowed to reword an existing refusal.
                contract = [{
                    "code": VIOLATION_RULE_RETIRED,
                    "claimId": candidate.claim_id,
                    "kind": candidate.kind,
                    "claimClass": claim_class(candidate),
                    "ruleId": candidate.rule_id,
                    "reason": (
                        f"quy tắc {candidate.rule_id} đã được thu hồi "
                        f"({synthesis.rule_status(candidate.rule_id)}): "
                        + (synthesis.RULES[candidate.rule_id].retirement_reason
                           or "không còn hiệu lực")
                    ),
                    "textVi": candidate.text_vi[:400],
                }]
            if not contract:
                approved.append(candidate)
                continue
            # Fall through to the refusal path, so the facts are still published side by side and the
            # refusal carries a replacement a two-way test can find. §19: the conclusion disappears,
            # the canonical facts do not.
            _log.info("synthesis claim refused by the type contract: %s",
                      json.dumps(contract, ensure_ascii=False, default=str)[:800])
            contract_codes = tuple(dict.fromkeys(item["code"] for item in contract))
        else:
            contract_codes = ()

        # Everything else is a conclusion the engine will not license. It is *rejected*, not merely
        # absent, and the replacement is the separate reading of the same facts.
        #
        # The replacement cites the **facts' own** sources and never the rule's, because its text is
        # ``_separate_reading_list`` — one sentence per fact, drawing no conclusion — whatever the
        # record's status. Inheriting the rule's source was the leak in miniature: three rendered
        # claims that concluded nothing carried ``FR_CROSS_SOURCE_SYNTHESIS_2.1``, an id declared in
        # no registry, and were reported LOCKED only because the audit let a rule vouch for its own
        # source. Provenance that claims more than the sentence does is not a smaller problem than
        # provenance that claims less.
        replacement_sources = tuple(fact_sources)
        replacement = ApprovedClaim(
            claim_id=_claim_id(KIND_SYNTHESIS, key + "|apart", fact_ids=facts,
                               layer_signature=signature, section=section,
                               rule=synthesis.NO_SYNTHESIS_RULE),
            kind=KIND_SYNTHESIS,
            text_vi=" ".join(
                str(line).strip() for line in (record.get("separateReadings") or [])
            ).strip() or f"{stars} tại {section}: đọc rời từng dữ kiện, chưa có quy tắc tổng hợp.",
            fact_ids=facts,
            rule_id=synthesis.NO_SYNTHESIS_RULE,
            source_ids=replacement_sources,
            layer_signature=signature,
            section=section,
            snapshot_id=snapshot_id,
        )
        approved.append(replacement)
        if contract_codes:
            # A conclusion the engine *did* have a rule for, refused by the type contract instead.
            # It gets its own code and its own reason, because "no rule fired" and "a rule fired and
            # the conclusion may still not be asserted" are different facts about the product, and an
            # auditor counting refusals must be able to tell them apart.
            code = contract_codes[0]
            reason = (
                f"Kết luận tổng hợp tại {section or 'cung này'} ({stars or 'tổ hợp'}) có quy tắc "
                f"{record.get('ruleId')} nhưng không được phép khẳng định: "
                + "; ".join(str(item.get("reason") or item.get("code")) for item in contract)
                + ". Các dữ kiện vẫn được công bố rời."
            )
            refused_text = str(record.get("narrativeVi") or "").strip()
        else:
            code = (VIOLATION_SEPARATE_READ if status == synthesis.STATUS_SEPARATE_READ
                    else VIOLATION_UNLICENSED_SYNTHESIS)
            reason = (
                f"Kết luận ghép {len(facts)} dữ kiện tại {section or 'cung này'} "
                f"({stars or 'tổ hợp'}) không có quy tắc tổng hợp được cấp phép "
                f"(combinationStatus={status}). Phải đọc rời từng dữ kiện."
            )
            refused_text = f"{stars} tại {section} nên hợp lại thành một kết luận"
        rejected.append(
            RejectedClaim(
                claim_id=_claim_id(KIND_SYNTHESIS, key + "|merged", fact_ids=facts,
                                   layer_signature=signature, section=section, rule=code),
                violation_code=code,
                fact_ids=facts,
                layer_signature=signature,
                reason=reason,
                section=section,
                replaced_by=replacement.claim_id,
                refused_text_vi=refused_text,
                snapshot_id=snapshot_id,
            )
        )

    # Mixed-layer pairs are refused by policy, not by absence of a rule, so they carry their own code.
    for pair in layer.get("crossLayer") or ():
        natal = pair.get("natal") or {}
        other = pair.get("other") or {}
        star = str(pair.get("star") or "")
        star_code = str(pair.get("starCode") or star)
        # Resolve the two transformations to their **real** canonical fact ids. A refusal that cites
        # a fact id it composed itself is unauditable: the id resolves to nothing, and an auditor
        # cannot tell a refusal about this chart from a synthetic negative test case.
        fact_ids = tuple(
            fid for fid in (
                _resolve_transformation(star_code, natal.get("value"), natal.get("layer")),
                _resolve_transformation(star_code, other.get("value"), other.get("layer")),
            ) if fid
        )
        if len(fact_ids) < 2:
            # Not a refusal about this snapshot. Dropping it is correct: the pair the engine is
            # describing has no canonical transformation behind at least one of its halves, so
            # publishing it would put a claim about facts this chart does not hold into the
            # artefact an auditor reads as the chart's own.
            continue
        layers = [str(natal.get("layer") or ""), str(other.get("layer") or "")]
        signature = {"layers": sorted({x for x in layers if x}), "mixed": True}
        section = str(natal.get("palace") or other.get("palace") or "")
        rejected.append(
            RejectedClaim(
                claim_id=_claim_id(KIND_SYNTHESIS, star_code + "|cross", fact_ids=fact_ids,
                                   layer_signature=signature, section=section,
                                   rule=VIOLATION_CROSS_LAYER),
                violation_code=VIOLATION_CROSS_LAYER,
                fact_ids=fact_ids,
                layer_signature=signature,
                reason=(
                    f"{star} mang {synthesis.HOA_NAMES.get(str(natal.get('value')), natal.get('value'))} "
                    f"ở lớp {natal.get('layer')} và "
                    f"{synthesis.HOA_NAMES.get(str(other.get('value')), other.get('value'))} ở lớp "
                    f"{other.get('layer')}. Hai lớp khác nhau không được triệt tiêu hay cộng dồn cho "
                    f"nhau; mixedLayerSynthesis="
                    f"{synthesis.report_status()['mixedLayerSynthesis']}. Đọc rời từng lớp."
                ),
                section=section,
                refused_text_vi=(
                    f"{star} có {synthesis.HOA_NAMES.get(str(other.get('value')), '')} nên hóa giải "
                    f"{synthesis.HOA_NAMES.get(str(natal.get('value')), '')}"
                ),
                snapshot_id=snapshot_id,
            )
        )
    return approved, rejected


def _layer_signature_of(detail: dict) -> dict:
    """A relation fact's layer signature as a dict, whatever shape the fact stored it in.

    ``canon`` stores the per-participant form (a list of lists) on some facts and the full
    ``{signature, commonLayers, mixed}`` dict on others. A refusal record must always carry a dict,
    because ``layer_signature`` is one of the six fields an auditor filters on and a bare list has
    nowhere to say whether the group was mixed.
    """
    raw = detail.get("layerSignature")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, list):
        common: set = set()
        for index, layers in enumerate(raw):
            layers = set(layers or ())
            common = layers if index == 0 else (common & layers)
        common.discard(canon.LAYER_UNSCOPED)
        return {"signature": raw, "commonLayers": sorted(common), "mixed": not common}
    return {"signature": [], "commonLayers": [], "mixed": False}


def _relation_rejections(facts: dict, snapshot_id: str,
                         by_fact: dict[str, str]) -> list[RejectedClaim]:
    """A partial group is a refused "the trine is formed", with the partial reading as replacement."""
    out: list[RejectedClaim] = []
    for fact in facts["families"][canon.FAMILY_BRANCH_RELATION]:
        detail = fact.get("detail") or {}
        status = detail.get("formationStatus") or detail.get("status")
        if status != relations.FORMATION_PARTIAL:
            continue
        names = " – ".join(detail.get("participantsVi") or [])
        missing = ", ".join(detail.get("missingVi") or [])
        out.append(
            RejectedClaim(
                claim_id=_claim_id(KIND_RELATION, fact["factId"] + "|complete",
                                   fact_ids=(fact["factId"],),
                                   layer_signature=_layer_signature_of(detail),
                                   rule=VIOLATION_GROUP_NOT_COMPLETE),
                violation_code=VIOLATION_GROUP_NOT_COMPLETE,
                fact_ids=(fact["factId"],),
                layer_signature=_layer_signature_of(detail),
                reason=(
                    f"{names} mới là {status} của {detail.get('formationName') or fact['value']}; "
                    f"còn thiếu {missing or 'chi trong nhóm'}, nên không được nói là đã thành bộ."
                ),
                section="",
                replaced_by=by_fact.get(fact["factId"], ""),
                refused_text_vi=f"{names} thành {detail.get('formationName') or fact['value']}",
                snapshot_id=snapshot_id,
            )
        )
    return out


def _source_rejections(snapshot_id: str) -> list[RejectedClaim]:
    """Every module whose source is not edition-and-page locked — the release gate, as claims.

    §6 keeps the report at ``DRAFT_UNVERIFIED_SOURCE`` until these are gone. Emitting them as
    rejected claims means the gate is *auditable from the artefacts* rather than only from a status
    string: an auditor can see exactly which claims are blocking the release.
    """
    status = synthesis.report_status()
    out: list[RejectedClaim] = []
    for pending in status.get("sourcePending") or ():
        out.append(
            RejectedClaim(
                claim_id=_claim_id("SOURCE", str(pending.get("id")),
                                   section=str(pending.get("key") or ""),
                                   rule=VIOLATION_UNVERIFIED_SOURCE),
                violation_code=VIOLATION_UNVERIFIED_SOURCE,
                fact_ids=(),
                layer_signature={"layers": [], "mixed": False},
                reason=(
                    f"{pending.get('name')} ({pending.get('id')}) chưa khóa theo ấn bản và số "
                    f"trang, nên báo cáo giữ trạng thái {status.get('status')}."
                ),
                section=str(pending.get("key") or ""),
                snapshot_id=snapshot_id,
            )
        )
    return out


class ClaimIdCollision(RuntimeError):
    """Two different claims minted the same id — the identity is not derived from enough payload."""


def _semantic_payload(record) -> str:
    """The payload two claims must share to be the same claim, as a canonical string."""
    if isinstance(record, ApprovedClaim):
        body = {
            "kind": record.kind, "textVi": record.text_vi,
            "factIds": sorted(record.fact_ids), "ruleId": record.rule_id,
            "layerSignature": record.layer_signature, "section": record.section,
            "sourceIds": sorted(record.source_ids),
        }
    else:
        body = {
            "violationCode": record.violation_code, "factIds": sorted(record.fact_ids),
            "layerSignature": record.layer_signature, "section": record.section,
            "reason": record.reason, "replacedBy": record.replaced_by,
        }
    return json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _dedupe(records: list) -> list:
    """Collapse records that are the same claim; raise when two differ under one id.

    The engine can legitimately describe the same refusal twice — a cross-layer pair reached from
    either end is one refusal, not two — and publishing it twice inflates the count an auditor
    reads. But an id shared by two *different* payloads is the opposite problem and must never be
    collapsed quietly: it means the identity is derived from too little, which is exactly the defect
    :func:`_claim_id` was rewritten for. So the same payload de-duplicates and a different one is a
    hard failure.
    """
    seen: dict[str, tuple[str, object]] = {}
    out: list = []
    for record in records:
        payload = _semantic_payload(record)
        previous = seen.get(record.claim_id)
        if previous is None:
            seen[record.claim_id] = (payload, record)
            out.append(record)
            continue
        if previous[0] != payload:
            raise ClaimIdCollision(
                f"claim id {record.claim_id} carries two different payloads:\n"
                f"  {previous[0][:200]}\n  {payload[:200]}"
            )
    return out


@dataclass
class ClaimSet:
    """Every claim for one chart, approved and refused, plus the deterministic renderer."""

    snapshot_id: str
    approved: dict[str, ApprovedClaim]
    rejected: list[RejectedClaim]
    ruleset_id: str = ""
    ruleset_version: str = ""
    #: Phase 3C §12 — the unified semantic identity this whole set is bound to.
    #:
    #: ``snapshot_id`` above is the legacy ``canon.report_snapshot`` id and keeps its exact meaning,
    #: because every ``claim_id`` in the set is derived from it and external readers hold those. This
    #: is the binding that actually answers "may this claim be used in this report?" — the invariant
    #: is ``claim_set.semantic_snapshot_id == report.semantic_snapshot_id``, and
    #: :meth:`assert_bound_to` is how a consumer asks rather than assumes. A claim built for one
    #: semantic state cannot be reused in another even when the two share a legacy id, which is
    #: possible precisely because the legacy id never covered seven of the layers.
    semantic_snapshot_id: str = ""
    #: The evidence state the claims' source citations were resolved against (§6).
    provenance_hash: str = ""
    #: S2.7 — facts a claim may cite that the snapshot does not *store* because they are **derived**
    #: from facts it does. Today that is exactly ``palace_main_star_state``: a count of resident
    #: chính tinh in one cung, computed from ``star_position`` facts of the same board. They are
    #: published here rather than waved through in :func:`audit_chain`, so the chain check can do the
    #: stricter thing — verify each derived fact's own inputs are in the snapshot — instead of the
    #: looser one of skipping ids whose prefix it recognises.
    derived_facts: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def get(self, claim_id: str) -> ApprovedClaim | None:
        return self.approved.get(claim_id)

    def assert_bound_to(self, semantic_snapshot_id: str) -> None:
        """§12's invariant, executable: this set may only be rendered into *that* report.

        A hard failure, never a warning. A claim built for snapshot A carries facts that snapshot B
        may not contain at all, so rendering it into B's document produces a technical assertion with
        nothing behind it — which is precisely the class of defect the claim layer exists to make
        impossible, one level up.
        """
        from . import snapshot as unified  # noqa: PLC0415 — avoids an import cycle at module load

        unified.assert_same_snapshot(
            self.semantic_snapshot_id, str(semantic_snapshot_id), "ClaimSet"
        )

    def by_kind(self, kind: str) -> list[ApprovedClaim]:
        return [c for c in self.approved.values() if c.kind == kind]

    # -- rendering ---------------------------------------------------------------------------------

    def render(self, text: str) -> tuple[str, list[RejectedClaim]]:
        """Substitute every ``[[CLAIM:id]]`` for its engine-authored text.

        Deterministic and total: the same text and the same claim set always give the same output.
        An unknown id is **not** silently left in place — a stray token would ship as literal
        ``[[CLAIM:…]]`` — it is removed and reported, so the failure is visible in
        ``rejected_claims.json`` rather than in the reader's PDF.
        """
        problems: list[RejectedClaim] = []

        def _sub(match: re.Match) -> str:
            claim_id = match.group(1)
            claim = self.approved.get(claim_id)
            if claim is None:
                problems.append(
                    RejectedClaim(
                        claim_id=claim_id,
                        violation_code=VIOLATION_UNKNOWN_CLAIM,
                        fact_ids=(),
                        layer_signature={},
                        reason=("Bản luận tham chiếu một claim không có trong tập đã duyệt; "
                                "mọi mệnh đề kỹ thuật phải truy về đúng một claim_id."),
                        section="",
                        snapshot_id=self.snapshot_id,
                    )
                )
                return ""
            return claim.text_vi

        return CLAIM_TOKEN_RE.sub(_sub, text or ""), problems

    def catalogue_lines(self, limit: int | None = None) -> list[str]:
        """The block the model reads: a token and the finished clause it stands for.

        The model's instruction is to *place* these, never to restate them, so the brief shows the
        text only so it can choose the right token — the text it writes is the token.
        """
        lines = [
            "MỆNH ĐỀ KỸ THUẬT ĐÃ DUYỆT — chỉ được chèn bằng token, TUYỆT ĐỐI không viết lại bằng lời:",
        ]
        items = sorted(self.approved.values(), key=lambda c: (c.kind, c.claim_id))
        for claim in items[:limit] if limit else items:
            lines.append(f"    {claim.token} = {claim.text_vi}")
        return lines

    def used_source_ids(self) -> list[str]:
        """Every source id the approved claims actually cite, de-duplicated and sorted.

        This is the input the §13 release gate needs and the one nothing published before: the
        repository knows six modules, but a report cites whichever subset it happens to use.
        """
        seen: set[str] = set()
        for claim in self.approved.values():
            seen.update(sid for sid in claim.source_ids if sid)
        return sorted(seen)

    def release_gate(self) -> dict:
        """The gate computed from what this report cites, not from what the repository contains.

        Kept beside — never instead of — :func:`synthesis.report_status`. The two answer different
        questions and both are worth asking; conflating them is how "two modules pending" became a
        statement nobody could act on, because it never said whether *this* reading depended on
        either of them.
        """
        return sources.release_gate(self.used_source_ids())

    def to_dict(self) -> dict:
        return {
            "snapshotId": self.snapshot_id,
            "rulesetId": self.ruleset_id,
            "rulesetVersion": self.ruleset_version,
            "approved": [c.to_dict() for c in
                         sorted(self.approved.values(), key=lambda c: c.claim_id)],
            "rejected": [r.to_dict() for r in
                         sorted(self.rejected, key=lambda r: (r.violation_code, r.claim_id))],
            "counts": {
                "approved": len(self.approved),
                "rejected": len(self.rejected),
                "byKind": {kind: len(self.by_kind(kind)) for kind in KINDS},
            },
            "releaseGate": self.release_gate(),
        }


def _ontology_claims(chart: dict, snapshot_id: str
                     ) -> tuple[list[ApprovedClaim], list[RejectedClaim], dict[str, tuple[str, ...]]]:
    """S2.6 — the **only** licence to say anything about a V2 concept, typed by what it is.

    Phase 3A.5 established one source of truth for cách cục and this function keeps it. What changed
    is that "cách cục" stopped being one category. The V2 registry says a concept is a named pattern,
    a star family, a descriptive configuration or a palace state, and each gets its **own** claim
    kind and its own wording. That is the whole correction, and it is enforced here rather than asked
    for in a prompt:

    ``PATTERN``                    ``cấu trúc X có đủ …`` — a named structure, and still nothing
                                   about whether that is good.
    ``STAR_FAMILY``                ``Bộ sao X hiện diện …`` — never the word *cách*, because the
                                   members' presence names nothing.
    ``DESCRIPTIVE_CONFIGURATION``  ``A và B đồng cung tại …`` / ``… tạo thế giáp tại cung …`` — the
                                   geometry, stated as geometry.
    ``PALACE_STATE``               ``Cung X vô chính diệu.`` — a property of one cung.

    The completeness vocabulary applies to named patterns **only**. A star family has no partial
    form to report and a palace state is not a structure, so neither carries a completeness at all —
    giving them one would be the category error wearing a new field name.

    Concepts the registry declares but cannot evaluate get a **rejected** claim, exactly as V1's
    source-pending ones did: silence is indistinguishable from "we checked and it is not there".
    """
    from . import pattern_engine_v2 as e2, patterns as pt, reportability as rp  # noqa: PLC0415

    approved: list[ApprovedClaim] = []
    rejected: list[RejectedClaim] = []
    try:
        _, ontology_set = e2.natal_reading_model_v2(chart)
    except (pt.PatternError, KeyError, ValueError, TypeError):
        # A chart the engine cannot read yields no claims, which means nothing may be asserted about
        # it. That is the safe direction: the failure removes permission.
        return ([], [], {})

    # S2.7 — the derivation, published rather than assumed. See :func:`audit_chain`.
    derived_facts = {
        state.fact_id: tuple(state.resident_main_star_fact_ids)
        for state in ontology_set.main_star_states
    }

    layer = {"layers": [synthesis.LAYER_NATAL]}
    section = "cách cục"

    def _where(refs) -> str:
        return ", ".join(f"{ref.palace_name} ({ref.branch_code})" for ref in refs)

    # --- Named patterns ----------------------------------------------------------------------------
    for match in ontology_set.pattern_matches:
        concept = v2.CONCEPTS[match.pattern_id]
        terms = v2.assertion_terms_v2(concept.concept_id)
        if not terms:
            continue
        name = terms[0]
        where = _where(match.affected_palace_refs)
        if match.completeness == pt.COMPLETE:
            text = f"cấu trúc {name} có đủ trên bàn nguyên cục tại {where}"
        elif match.completeness == pt.PARTIAL:
            missing = ", ".join(
                canon.ALL_STAR_NAMES.get(str(item.get("value")), str(item.get("value")))
                for item in match.missing_requirements
                if item.get("kind") in (pt.MISSING_STAR, pt.MISSING_RESIDENT)
            )
            text = (
                f"chỉ có một phần cấu trúc {name} tại {where}, {PARTIAL_MARKER_VI}"
                + (f" (thiếu {missing})" if missing else "")
            )
        else:
            continue
        approved.append(ApprovedClaim(
            claim_id=_claim_id(KIND_PATTERN, match.pattern_match_id, fact_ids=match.fact_ids,
                               layer_signature=layer, section=section,
                               rule=match.detection_rule_id),
            kind=KIND_PATTERN,
            text_vi=text,
            fact_ids=tuple(match.fact_ids),
            rule_id=match.detection_rule_id,
            rule_version=match.pattern_version,
            source_ids=tuple(match.source_ids),
            layer_signature=layer,
            section=section,
            snapshot_id=snapshot_id,
            ontology_type=concept.ontology_type,
            concept_id=concept.concept_id,
            reportability=rp.reportability(concept.concept_id),
            may_reach_main_brief=rp.may_reach_main_brief(concept.concept_id),
        ))

    # --- Star families ------------------------------------------------------------------------------
    for family in ontology_set.star_families:
        concept = v2.CONCEPTS[family.family_id]
        terms = v2.assertion_terms_v2(concept.concept_id)
        if not terms:
            continue
        text = (
            f"Bộ sao {terms[0]} hiện diện trong cấu trúc lá số tại "
            f"{_where(family.relevant_palace_refs)}"
        )
        approved.append(ApprovedClaim(
            claim_id=_claim_id(KIND_STAR_FAMILY, family.star_family_match_id,
                               fact_ids=family.member_star_fact_ids, layer_signature=layer,
                               section=section, rule=family.detection_rule_id),
            kind=KIND_STAR_FAMILY,
            text_vi=text,
            fact_ids=tuple(family.member_star_fact_ids),
            rule_id=family.detection_rule_id,
            rule_version=v2.REGISTRY_VERSION,
            source_ids=tuple(family.source_ids),
            layer_signature=layer,
            section=section,
            snapshot_id=snapshot_id,
            ontology_type=concept.ontology_type,
            concept_id=concept.concept_id,
            reportability=rp.reportability(concept.concept_id),
            may_reach_main_brief=rp.may_reach_main_brief(concept.concept_id),
        ))

    # --- Descriptive configurations --------------------------------------------------------------------
    for config in ontology_set.descriptive_configurations:
        concept = v2.CONCEPTS[config.concept_id]
        terms = v2.assertion_terms_v2(concept.concept_id)
        if not terms:
            continue
        ref = config.target_palace_ref
        place = f"{ref.palace_name} ({ref.branch_code})" if ref else ""
        if config.configuration_type == v2.GEOM_SAME_PALACE:
            names = " và ".join(canon.ALL_STAR_NAMES[c] for c in concept.required_stars)
            text = f"{names} đồng cung tại {place}"
        else:
            text = f"{concept.display_name_vi} tại cung {place}"
        approved.append(ApprovedClaim(
            claim_id=_claim_id(KIND_DESCRIPTIVE, config.configuration_id,
                               fact_ids=config.fact_ids, layer_signature=layer, section=section,
                               rule=config.detection_rule_id),
            kind=KIND_DESCRIPTIVE,
            text_vi=text,
            fact_ids=tuple(config.fact_ids),
            rule_id=config.detection_rule_id,
            rule_version=v2.REGISTRY_VERSION,
            source_ids=tuple(config.source_ids),
            layer_signature=layer,
            section=section,
            snapshot_id=snapshot_id,
            ontology_type=concept.ontology_type,
            concept_id=concept.concept_id,
            reportability=rp.reportability(concept.concept_id),
            may_reach_main_brief=rp.may_reach_main_brief(concept.concept_id),
        ))

    # --- Palace states --------------------------------------------------------------------------------
    for state in ontology_set.palace_states:
        concept = v2.CONCEPTS[state.concept_id]
        ref = state.palace_ref
        text = f"Cung {ref.palace_name} ({ref.branch_code}) vô chính diệu"
        approved.append(ApprovedClaim(
            claim_id=_claim_id(KIND_PALACE_STATE, state.palace_state_id, fact_ids=state.fact_ids,
                               layer_signature=layer, section=section,
                               rule=state.detection_rule_id),
            kind=KIND_PALACE_STATE,
            text_vi=text,
            fact_ids=tuple(state.fact_ids),
            rule_id=state.detection_rule_id,
            rule_version=v2.REGISTRY_VERSION,
            source_ids=tuple(state.source_ids),
            layer_signature=layer,
            section=section,
            snapshot_id=snapshot_id,
            ontology_type=concept.ontology_type,
            concept_id=concept.concept_id,
            reportability=rp.reportability(concept.concept_id),
            may_reach_main_brief=rp.may_reach_main_brief(concept.concept_id),
        ))

    # --- Declared but not evaluated ----------------------------------------------------------------------
    for concept in v2.PENDING_CONCEPTS:
        rejected.append(RejectedClaim(
            claim_id=_claim_id(KIND_PATTERN, f"pending:{concept.concept_id}",
                               layer_signature=layer, section=section),
            violation_code=VIOLATION_PATTERN_SOURCE_PENDING,
            fact_ids=(),
            layer_signature=layer,
            reason=(
                f"Concept {concept.display_name_vi} ({concept.concept_id}) ở trạng thái "
                f"{concept.status} — {concept.blocking_prerequisite} Không được khẳng định lẫn "
                f"phủ nhận."
            ),
            section=section,
            refused_text_vi=concept.display_name_vi,
            snapshot_id=snapshot_id,
        ))

    # --- Retired V1 concepts ------------------------------------------------------------------------------
    # A reclassified concept whose old PatternClaim quietly survived is exactly how the old semantics
    # would come back, so every legacy id is refused **by name**, on the record, with what replaced it.
    for old_id, migration in sorted(v2.LEGACY_MIGRATION.items()):
        if not migration.deprecated_terms:
            continue
        rejected.append(RejectedClaim(
            claim_id=_claim_id(KIND_PATTERN, f"deprecated:{old_id}",
                               layer_signature=layer, section=section),
            violation_code=VIOLATION_DEPRECATED_CONCEPT,
            fact_ids=(),
            layer_signature=layer,
            reason=(
                f"Id V1 {old_id} đã {migration.action} trong {v2.REGISTRY_V2_ID} "
                f"({migration.semantic_change}) — không còn mang ngữ nghĩa cũ và không có đường tới "
                f"bản luận."
            ),
            section=section,
            refused_text_vi=f"cách {pt.DEFINITIONS[old_id].name_vi}",
            snapshot_id=snapshot_id,
        ))
    return (approved, rejected, derived_facts)


def _interpretation_claims(chart: dict, snapshot_id: str) -> list[ApprovedClaim]:
    """The licensed interpretation claims for one chart. Empty is the normal, healthy answer.

    Everything about which rules exist, which of them may publish, and what each one says lives in
    :mod:`fate_reader.interpretation`. This function's whole job is to turn a firing into a claim
    that carries its rule and its source, so the gate in :func:`interpretation_publishable` can be
    asked the same question about it as about any other non-fact claim.

    The claims are built **only** from :func:`interpretation.evaluate`, which already refuses
    unpublishable rules. Checking again here would be belt-and-braces on the wrong belt: the useful
    guard is the one the export path applies to every claim regardless of who produced it, and that
    is :func:`claim_contract_violations`.
    """
    out: list[ApprovedClaim] = []
    for firing in interpretation.evaluate(chart):
        rule = interpretation.RULES[firing.rule_id]
        out.append(ApprovedClaim(
            claim_id=_claim_id(KIND_INTERPRETATION, firing.star_vi,
                               fact_ids=firing.fact_ids, rule=firing.rule_id),
            kind=KIND_INTERPRETATION,
            text_vi=firing.text_vi,
            fact_ids=firing.fact_ids,
            rule_id=firing.rule_id,
            rule_version=rule.rule_version,
            source_ids=(rule.source_id,),
            layer_signature={"layer": synthesis.LAYER_SIGNATURE_NATAL},
            snapshot_id=snapshot_id,
        ))
    return out


def _product_interpretation_claims(chart: dict, snapshot_id: str) -> list[ApprovedClaim]:
    """The product interpretation claims for one chart — the ones that make a topic readable.

    Same shape as :func:`_interpretation_claims` and deliberately so: both are ``CLASS_INTERPRETATION``,
    both land in layer B only, and both are asked the same question by
    :func:`interpretation_publishable`. What differs is only which registry answers.

    ``source_ids`` is empty, and that is the point rather than an omission. A product interpretation
    does not rest on a source, so naming one would be a false citation — and the gate above never
    asks it for one, because it recognises the rule id as belonging to the product registry before
    it reaches any provenance check.

    The claim's text is *trạng thái + luận giải*: the state named, then what the policy holds it to
    mean. The other four parts of the content model (mặt thuận, điểm cần lưu ý, nói gọn, điều kiện)
    are not flattened into the claim — they are structured output, and
    :mod:`fate_reader.product_synthesis` composes them per topic. A claim that concatenated all six
    would render as one enormous sentence in every surface that prints ``text_vi``.
    """
    out: list[ApprovedClaim] = []
    for firing in product_interpretation.evaluate(chart):
        rule = firing.rule
        text = f"{firing.state_vi} {rule.luan_giai_vi}".strip()
        out.append(ApprovedClaim(
            claim_id=_claim_id(KIND_PRODUCT_INTERPRETATION, firing.subject_vi,
                               fact_ids=firing.fact_ids, rule=firing.rule_id),
            kind=KIND_PRODUCT_INTERPRETATION,
            text_vi=text,
            fact_ids=firing.fact_ids,
            rule_id=firing.rule_id,
            rule_version=rule.rule_version,
            # Name what licensed it. This was empty, on the reasoning that the rule id is recognised
            # as belonging to the product registry before any provenance check — which is true of
            # :func:`interpretation_publishable` and false of everything else that reads a claim.
            # ``claim_provenance`` returns ``UNSUPPORTED`` for a claim with no source id at all, so
            # the audit had no way to tell an approved product claim from an unlicensed one.
            source_ids=(product_interpretation.POLICY_ID,),
            layer_signature={"layer": synthesis.LAYER_SIGNATURE_NATAL},
            snapshot_id=snapshot_id,
        ))
    return out


def build(chart: dict, period_index: int | None = None) -> ClaimSet:
    """Every approved and rejected claim for one chart, keyed to one snapshot."""
    snapshot = canon.report_snapshot(chart, period_index)
    snapshot_id = snapshot["snapshotId"]
    facts = snapshot["canonicalFacts"]

    approved_list: list[ApprovedClaim] = []
    by_fact: dict[str, str] = {}
    for family in canon.FAMILIES:
        for fact in facts["families"].get(family) or ():
            claim = _fact_claim(fact, snapshot_id)
            if claim is None:
                continue
            approved_list.append(claim)
            for fact_id in claim.fact_ids:
                by_fact.setdefault(fact_id, claim.claim_id)

    approved_list.extend(_period_claims(chart, snapshot_id))

    synth_ok, synth_no = _synthesis_claims(chart, period_index, snapshot_id, facts["index"])
    approved_list.extend(synth_ok)

    pattern_ok, pattern_no, derived_facts = _ontology_claims(chart, snapshot_id)
    approved_list.extend(pattern_ok)

    approved_list.extend(_interpretation_claims(chart, snapshot_id))
    approved_list.extend(_product_interpretation_claims(chart, snapshot_id))

    rejected = list(synth_no)
    rejected.extend(pattern_no)
    rejected.extend(_relation_rejections(facts, snapshot_id, by_fact))
    rejected.extend(_source_rejections(snapshot_id))

    # Both lists go through the same gate: identical payloads collapse, differing ones raise.
    approved = {claim.claim_id: claim for claim in _dedupe(approved_list)}

    return ClaimSet(
        snapshot_id=snapshot_id,
        approved=approved,
        rejected=_dedupe(rejected),
        ruleset_id=snapshot["rulesetId"],
        ruleset_version=snapshot["rulesetVersion"],
        derived_facts=derived_facts,
        **_unified_binding(chart, period_index),
    )


def _unified_binding(chart: dict, period_index: int | None) -> dict:
    """Phase 3C §12 — the semantic identity and evidence state this claim set is valid for.

    Empty for a per-period set: the unified snapshot is a snapshot of the whole report (§10), so a
    period-scoped set has no report-level semantic identity of its own and must not borrow one — a
    claim carrying an identity it does not actually belong to is worse than a claim carrying none,
    because :meth:`ClaimSet.assert_bound_to` would then pass on it.

    Degrades to empty rather than raising, for the same reason ``canon.provenance`` does: an identity
    must never be able to cost a reader their reading. An empty binding fails
    :meth:`assert_bound_to` loudly, which is the safe direction.
    """
    if period_index is not None:
        return {}
    from . import snapshot as unified  # noqa: PLC0415 — avoids an import cycle at module load

    try:
        built = unified.build(chart)
    except Exception:  # noqa: BLE001
        _log.exception("fate_reader: claim set could not bind to the unified snapshot")
        return {}
    return {
        "semantic_snapshot_id": built.semantic_snapshot_id,
        "provenance_hash": built.provenance_hash,
    }


# --- The one place prose is still inspected -------------------------------------------------------
#
# Kept deliberately, and narrow: it does not try to understand a sentence, only to notice a protected
# term standing outside a token. See the module docstring.


def _flatten(text: str) -> str:
    return unicodedata.normalize("NFC", (text or "")).lower()


def protected_terms(claim_set: ClaimSet, chart: dict) -> tuple[str, ...]:
    """The vocabulary only the engine may emit: hóa names, layer-qualified palace tokens, relations.

    Star names are **not** in the list. A reading names its stars constantly and correctly, and the
    thing that goes wrong is not "Tử Vi" appearing but "Tử Vi hóa Quyền tại Mệnh vận" being asserted
    — which is a transformation claim, a palace-layer claim and a synthesis, each of which is here.
    """
    terms: set[str] = set()
    for name in synthesis.HOA_NAMES.values():
        terms.add(name)
    for claim in claim_set.by_kind(KIND_PALACE):
        terms.add(claim.text_vi)
    for code in relations.BRANCH_RELATIONS:
        label = relations.relation_label_vi(code)
        if label and label != code:
            terms.add(label)
    # S2.6: naming any V2 concept — or any retired V1 one — is an assertion only the engine may
    # license, so every watched phrase joins this list. "Cự Nhật" written by a model is not less of a
    # claim for being unsupported, and "Sát Phá Tham" is not less of one for being a star family.
    terms.update(all_watched_terms())
    return tuple(sorted(t for t in terms if len(t) >= 4))


def unclaimed_technical_terms(text: str, claim_set: ClaimSet, chart: dict) -> list[dict]:
    """Protected terms the model wrote itself, i.e. outside any ``[[CLAIM:…]]`` token.

    Run on the **unrendered** text, before substitution: after substitution the engine's own clauses
    contain these terms legitimately, and telling them apart again would be exactly the reverse
    parsing this module exists to delete.
    """
    stripped = CLAIM_TOKEN_RE.sub(" ", text or "")
    haystack = _flatten(stripped)
    out: list[dict] = []
    for term in protected_terms(claim_set, chart):
        if _flatten(term) in haystack:
            out.append(
                {
                    "code": VIOLATION_UNTOKENISED_TERM,
                    "term": term,
                    "message": (
                        f"Cụm kỹ thuật {term!r} do người viết tự đặt, không nằm trong token "
                        f"[[CLAIM:…]]; mọi mệnh đề kỹ thuật phải truy về đúng một claim_id."
                    ),
                }
            )
    return out


# --- The closed chain: PDF ⊆ APPROVED ⊆ CANONICAL -------------------------------------------------
#
# The first defect of this round was not a wrong sentence — it was a *true* one with nothing behind
# it. The PDF named Hóa Lộc Liêm Trinh, Hóa Khoa Vũ Khúc, Hóa Quyền Phá Quân and Hóa Kỵ Thái Dương
# for future decades, all correct, none of them an approved claim, because the snapshot covered one
# period and the document rendered twelve. A technical clause with no claim behind it is
# indistinguishable from one the model invented, and that is the property the whole pipeline exists
# to provide. So the containment is asserted rather than assumed, over the document that is actually
# rendered.

#: A transformation assertion in prose: a hóa word next to a star name, in either order.
_HOA_ALT = "|".join(re.escape(name) for name in sorted(synthesis.HOA_NAMES.values(), key=len,
                                                       reverse=True))


def _star_alternation() -> str:
    names = sorted(canon.ALL_STAR_NAMES.values(), key=len, reverse=True)
    return "|".join(re.escape(name) for name in names if name)


def document_transformations(text: str) -> set[tuple[str, str]]:
    """Every ``(hóa, star)`` pair a document asserts, as display names.

    Deliberately narrow. This is not a return to reading prose for meaning — it does not ask what a
    sentence *claims*, only which of two closed vocabularies appear adjacent, which is the one
    assertion a reader can check against ``approved_claims.json`` by eye.
    """
    pattern = re.compile(rf"({_HOA_ALT})\s+({_star_alternation()})")
    reverse = re.compile(rf"({_star_alternation()})\s+({_HOA_ALT})")
    body = unicodedata.normalize("NFC", text or "")
    found = {(m.group(1), m.group(2)) for m in pattern.finditer(body)}
    found |= {(m.group(2), m.group(1)) for m in reverse.finditer(body)}
    return found


def approved_transformations(claim_set: ClaimSet) -> set[tuple[str, str]]:
    """The ``(hóa, star)`` pairs the claim set licenses a document to state."""
    out: set[tuple[str, str]] = set()
    for claim in claim_set.by_kind(KIND_TRANSFORMATION):
        for hoa in synthesis.HOA_NAMES.values():
            if hoa in claim.text_vi:
                tail = claim.text_vi.split(hoa, 1)[1].strip()
                star = tail.split(" của ")[0].strip()
                if star:
                    out.add((hoa, star))
    return out


#: Every phrase the export gate watches: V2 concept names plus every retired V1 name. Longest first,
#: so "Không Kiếp giáp Mệnh" is never reported as "Không Kiếp giáp" — the two are different concepts
#: with different ontology types, which is precisely the confusion S2.6 removes.
def all_watched_terms() -> tuple[str, ...]:
    terms = {term for concept_id in v2.ASSERTION_TERMS_V2
             for term in v2.assertion_terms_v2(concept_id)}
    terms.update(v2.DEPRECATED_ASSERTION_TERMS)
    terms.update(patterns.UNSUPPORTED_ASSERTION_TERMS)
    return tuple(sorted(terms, key=lambda t: (-len(t), t)))


def document_patterns(text: str) -> set[str]:
    """Every watched phrase a document contains, longest match first."""
    terms = all_watched_terms()
    if not terms:
        return set()
    matcher = re.compile("|".join(re.escape(term) for term in terms))
    body = unicodedata.normalize("NFC", text or "")
    return {m.group(0) for m in matcher.finditer(body)}


#: The shapes that call something a *cách*. Deliberately narrow and anchored to the term rather than
#: to the sentence: a sentence may legitimately name a real cách and mention a star family in the
#: same breath, and a sentence-wide test would fail that honest sentence while a phrase test does not.
_CACH_BEFORE = re.compile(r"cách(?:\s+cục)?\s*[\"'“”]?\s*$", re.IGNORECASE)
_CACH_AFTER = re.compile(r"^\s*[\"'“”]?\s*(?:này\s+)?(?:là|thành|đắc|hợp|tạo\s+thành)\s+"
                         r"(?:một\s+)?cách", re.IGNORECASE)


def rendered_as_named_pattern(text: str, term: str) -> bool:
    """Whether this document calls ``term`` a cách anywhere.

    Two shapes, both real: ``có cách Sát Phá Tham`` (the word before) and ``Sát Phá Tham là một
    cách`` (the phrase after). Everything else — "Bộ Sát–Phá–Tham hiện diện…" — passes, which is the
    point: S2.6 removes a false *label*, not the ability to mention the stars.
    """
    body = unicodedata.normalize("NFC", text or "")
    needle = unicodedata.normalize("NFC", term)
    start = body.find(needle)
    while start != -1:
        before = body[max(0, start - 24):start]
        after = body[start + len(needle):start + len(needle) + 32]
        if _CACH_BEFORE.search(before) or _CACH_AFTER.match(after):
            return True
        start = body.find(needle, start + 1)
    return False


def approved_patterns(claim_set: ClaimSet) -> dict[str, str]:
    """The cách phrases the claim set licenses, mapped to the completeness that licenses them.

    A `COMPLETE` claim licenses the name outright. A `PARTIAL` claim licenses it **only** inside the
    engine's own partial phrasing — see :func:`audit_document`, which is where that distinction is
    actually enforced. Returning the completeness rather than a bare set is what makes it possible.
    """
    out: dict[str, str] = {}
    for claim in claim_set.by_kind(KIND_PATTERN):
        state = "PARTIAL" if PARTIAL_MARKER_VI in claim.text_vi else "COMPLETE"
        for term in all_watched_terms():
            if term in claim.text_vi and out.get(term) != "COMPLETE":
                out[term] = state
    return out


def licensed_ontology_terms(claim_set: ClaimSet) -> dict[str, str]:
    """The non-pattern phrases the claim set licenses, mapped to their ontology type.

    Keyed by term rather than by concept so the gate can answer the question it actually has — "the
    document said *this phrase*, what is it allowed to be?" — without parsing the sentence for
    meaning, which is the thing this module refuses to do.
    """
    out: dict[str, str] = {}
    for kind in (KIND_STAR_FAMILY, KIND_DESCRIPTIVE, KIND_PALACE_STATE):
        for claim in claim_set.by_kind(kind):
            for term in v2.assertion_terms_v2(claim.concept_id):
                out[term] = claim.ontology_type
    return out

def pattern_quality_violations(text: str) -> list[dict]:
    """A cách named in the same sentence as a word that judges it.

    Phase 3A.5 detects existence and nothing else, so there is no rule anywhere that licenses
    "Sát Phá Tham mạnh" or "cách bị phá" — a qualification vocabulary exists only from Phase 3B.

    Scoped to the **sentence**, not to a character window. A window has to pick a number, and the
    number is always wrong in one direction: "cấu trúc Tử Phủ Vũ Tướng có đủ trên bàn nguyên cục tại
    Mệnh (Tý), Quan Lộc (Thìn), rất mạnh" is a verdict about that cách and sits eighty characters
    away from its name. A sentence that names a cách may not also carry a verdict word; that is a
    rule which can be stated to a writer, which a window never could.

    Matched on word boundaries, because Vietnamese substrings collide viciously: a naive ``"phú" in
    sentence`` fires on "Phúc Đức", which is a palace, and a guard that is wrong about a palace name
    is a guard somebody deletes. The engine's own partial wording is removed first — it contains
    "thành cách" by design, in the clause that says the cách is *not* one.
    """
    body = unicodedata.normalize("NFC", text or "").replace(PARTIAL_MARKER_VI, " ")
    out: list[dict] = []
    for sentence in re.split(r"(?<=[.!?;:])\s+|\n+", body):
        lowered = sentence.lower()
        for term in all_watched_terms():
            if term.lower() not in lowered:
                continue
            for quality in patterns.QUALITY_TERMS:
                if re.search(rf"(?<!\w){re.escape(quality)}(?!\w)", lowered):
                    out.append({
                        "code": VIOLATION_PATTERN_QUALITY,
                        "pattern": term,
                        "quality": quality,
                        "message": (
                            f"Bản luận nói {term!r} là {quality!r}. Phase 3A.5 chỉ xác định cách có "
                            f"tồn tại hay không; chưa có quy tắc nguồn nào cho phép định phẩm "
                            f"mạnh/yếu/tốt/xấu — đó là Phase 3B."
                        ),
                    })
                    break
    return out


def audit_document(sections, claim_set: ClaimSet) -> list[dict]:
    """Every technical assertion in a rendered document with no approved claim behind it.

    ``sections`` is the export document's ``sections`` list (or any iterable of strings). A non-empty
    result is a **BUILD FAIL**: the document is stating a technical fact the claim layer never
    licensed, which is the exact shape of the defect this check was written for.
    """
    if isinstance(sections, dict):
        sections = sections.get("sections") or []
    body: list[str] = []
    for item in sections or ():
        if isinstance(item, dict):
            body.extend(str(line) for line in (item.get("lines") or []))
            body.append(str(item.get("title") or ""))
        else:
            body.append(str(item))
    text = "\n".join(body)

    licensed = approved_transformations(claim_set)
    out: list[dict] = []
    for hoa, star in sorted(document_transformations(text)):
        if (hoa, star) not in licensed:
            out.append({
                "code": VIOLATION_UNCLAIMED_FACT,
                "assertion": f"{hoa} {star}",
                "message": (
                    f"Tài liệu nêu {hoa} {star} nhưng không có approved claim nào tương ứng — "
                    f"mọi mệnh đề kỹ thuật phải sinh từ canonical fact đã có."
                ),
            })

    # S2.6: the same containment, now typed. Three questions, in the order they can be answered:
    # is this term a doctrinal pattern the claims license; is it a non-pattern concept the document
    # has dressed up as a cách; or is it a retired V1 name asserting its old meaning.
    licensed_patterns = approved_patterns(claim_set)
    licensed_ontology = licensed_ontology_terms(claim_set)

    # A palace state is free to be mentioned — the reading describes vô chính diệu constantly and
    # correctly — but never to be labelled a cách. Checked separately from the licensing loop below,
    # because requiring a claim for the phrase would fail every honest reading.
    for term in v2.state_terms_v2():
        if not rendered_as_named_pattern(text, term):
            continue
        concept_id = v2.concept_id_for_term_v2(term)
        out.append({
            "code": VIOLATION_ONTOLOGY_TYPE,
            "assertion": term,
            "patternId": concept_id,
            "ontologyType": v2.PALACE_STATE,
            "message": (
                f"Tài liệu gọi {term!r} là một 'cách'. {v2.REGISTRY_V2_ID} xếp nó là PALACE_STATE — "
                f"một thuộc tính của MỘT cung. Viết 'Cung X vô chính diệu', không viết 'cung X có "
                f"cách vô chính diệu'."
            ),
        })

    for term in sorted(document_patterns(text)):
        concept_id = v2.concept_id_for_term_v2(term)
        concept = v2.CONCEPTS.get(concept_id) if concept_id else None
        ontology_type = concept.ontology_type if concept else ""

        # A non-pattern concept may be named — that is the whole of "keep the information, drop the
        # false label" — but it may never be called a cách.
        if ontology_type in v2.NON_PATTERN_TYPES:
            if term not in licensed_ontology:
                out.append({
                    "code": VIOLATION_PATTERN_UNCLAIMED,
                    "assertion": term,
                    "patternId": concept_id,
                    "ontologyType": ontology_type,
                    "message": (
                        f"Tài liệu nêu {term!r} nhưng không có claim {ONTOLOGY_CLAIM_KIND[ontology_type]} "
                        f"nào cấp phép — mọi mệnh đề kỹ thuật phải truy về đúng một record của engine."
                    ),
                })
                continue
            if rendered_as_named_pattern(text, term):
                out.append({
                    "code": VIOLATION_ONTOLOGY_TYPE,
                    "assertion": term,
                    "patternId": concept_id,
                    "ontologyType": ontology_type,
                    "message": (
                        f"Tài liệu gọi {term!r} là một 'cách', nhưng {v2.REGISTRY_V2_ID} xếp nó là "
                        f"{ontology_type} — chữ 'cách' chỉ được dùng cho concept thuộc "
                        f"{list(v2.DOCTRINAL_PATTERN_TYPES)}. Mô tả được, gọi tên cách thì không."
                    ),
                })
            continue

        # A retired V1 name with no V2 concept behind it: any use asserts the old semantics.
        if concept is None and term in v2.DEPRECATED_ASSERTION_TERMS:
            old_id = v2.DEPRECATED_ASSERTION_TERMS[term]
            migration = v2.LEGACY_MIGRATION[old_id]
            out.append({
                "code": VIOLATION_DEPRECATED_CONCEPT,
                "assertion": term,
                "patternId": old_id,
                "message": (
                    f"Tài liệu dùng tên concept V1 đã {migration.action} ({old_id}). "
                    f"{migration.semantic_change} Id cũ không còn đường tới bản luận "
                    f"(legacy_id_production_reachability = false)."
                ),
            })
            continue

        state = licensed_patterns.get(term)
        if state == "COMPLETE":
            continue
        if state == "PARTIAL":
            if PARTIAL_MARKER_VI in text:
                continue
            out.append({
                "code": VIOLATION_PATTERN_UNCLAIMED,
                "assertion": term,
                "patternId": concept_id,
                "message": (
                    f"Tài liệu gọi tên cách {term!r} như một cách đã thành, nhưng engine chỉ xác "
                    f"nhận một PHẦN cấu trúc. PARTIAL không phải là 'có cách yếu' — phải nói rõ "
                    f"{PARTIAL_MARKER_VI!r}."
                ),
            })
            continue
        pending = concept_id in v2.MANIFEST.pending_concept_ids
        out.append({
            "code": VIOLATION_PATTERN_UNCLAIMED,
            "assertion": term,
            "patternId": concept_id,
            "message": (
                f"Tài liệu gọi tên cách {term!r} nhưng không có PatternClaim nào cấp phép — "
                + ("concept này được khai nhưng chưa dựng được nên không được khẳng định."
                   if pending else
                   "mọi mệnh đề về cách cục phải truy về đúng một pattern_match_id.")
            ),
        })
    out.extend(pattern_quality_violations(text))
    out.extend(reportability_violations(text, claim_set))
    return out


def audit_claim_containment(sections, catalogue) -> list[dict]:
    """S2.8 §9 — the **final** containment gate, over approved claims as the document renders them.

    This is the check whose absence let the canary ship. Everything upstream of it asks whether a
    claim is *licensed*; this asks the two questions licensing cannot answer:

    1. **Is this claim in a layer that may carry its class?** Layer A is headed "A · Dữ kiện" and a
       reader is entitled to read it as engine-computed fact. An interpretation there is a lie about
       what kind of statement it is, and stays one however impeccable its rule.
    2. **Does a fact-class claim's own text assert an effect?** Structural typing cannot see this —
       a star-position producer writing "Triệt tại Mão khiến tiến trình khó đi thẳng" is a genuine
       ``KIND_STAR`` claim by every structural test. Only the words give it away, which is why the
       lint exists and why it is *here*, at the end, rather than being trusted upstream.

    It reads the **catalogue**, not the producers, and that is deliberate: §9 requires the mutations
    to be caught when they are injected as *apparently approved claims*, after construction. A gate
    that re-derived its answer from the producers would agree with them by construction and catch
    nothing.

    ``sections`` is an iterable of ``composition.ReportSection``; ``catalogue`` a
    ``composition.SemanticClaimCatalogue``. A non-empty result is a **BUILD FAIL**.
    """
    out: list[dict] = []
    seen: set[tuple] = set()

    def _check(claim, layer: str, where: str) -> None:
        if claim is None:
            return
        for violation in layer_violations(layer, (claim,)):
            key = (violation["code"], violation["claimId"], layer)
            if key in seen:
                return
            seen.add(key)
            out.append(dict(violation, where=where))
        for violation in claim_contract_violations(claim):
            key = (violation["code"], violation["claimId"], "")
            if key in seen:
                continue
            seen.add(key)
            out.append(dict(violation, where=where, layer=layer))

    for section in sections or ():
        section_id = getattr(section, "section_id", "")
        for sub in getattr(section, "subsections", ()) or ():
            where = f"{section_id}/{getattr(sub, 'number', '')}"
            for claim_id in getattr(sub, "technical_claim_ids", ()) or ():
                _check(catalogue.get(claim_id), LAYER_A_TECHNICAL, where)
            for claim_id in getattr(sub, "interpretation_claim_ids", ()) or ():
                _check(catalogue.get(claim_id), LAYER_B_INTERPRETATION, where)
            summary = getattr(sub, "summary", None)
            for claim_id in (getattr(summary, "claim_ids", ()) or ()) if summary else ():
                _check(catalogue.get(claim_id), LAYER_D_SUMMARY, where)
    return out


def producer_inventory() -> dict:
    """§8 — every claim producer, the kinds it owns and the classes those imply.

    Emitted as data so ``approved_claim_producer_inventory.json`` is generated from the enforced map
    rather than written by hand beside it. A producer that gains a kind gains it here or nowhere.
    """
    return {
        "producers": [
            {
                "producer": producer,
                "allowedKinds": list(kinds),
                "allowedClasses": list(PRODUCER_CLASSES[producer]),
                "mayEmitInterpretation": CLASS_SYNTHESIS in PRODUCER_CLASSES[producer]
                or CLASS_INTERPRETATION in PRODUCER_CLASSES[producer],
            }
            for producer, kinds in sorted(PRODUCER_OWNERSHIP.items())
        ],
        "kindClasses": {kind: KIND_CLASS[kind] for kind in sorted(KIND_CLASS)},
        "externalFactKinds": sorted(EXTERNAL_FACT_KINDS),
        "layerAllowedClasses": {layer: list(classes)
                                for layer, classes in sorted(LAYER_ALLOWED_CLASSES.items())},
        "classRequirements": {cls: list(req) for cls, req in sorted(CLASS_REQUIREMENTS.items())},
        "note": (
            "A producer may not smuggle interpretation into a FACT claim text. Only "
            "fate_reader.claims._synthesis_claims may build a SYNTHESIS-class claim, and only after "
            "claim_contract_violations() clears it."
        ),
    }


def reportability_violations(text: str, claim_set: ClaimSet) -> list[dict]:
    """S2.7 §16 — a ``DIAGNOSTIC_ONLY`` concept asserted in the main narrative.

    This is deliberately a **separate** violation from the S2.6 ones above, because it catches a
    document that did everything else right. "Bộ sao Sát Phá Tham hiện diện tại Mệnh (Tuất)" is
    correctly typed, correctly worded, carries a real claim and names nothing a cách — and it still
    must not be in the reading, because the three stars are in that relation on every chart ever
    cast. Nothing about the *sentence* is wrong; what is wrong is that it is there at all.

    Recording a violation code, rather than silently deleting the line, is §16's other half. A gate
    whose only output is a shorter document teaches nobody anything, and the S2.6 experience is that
    the removals are what a reviewer actually reads.
    """
    from . import reportability as rp  # noqa: PLC0415 — keeps the import graph flat.

    licensed = licensed_ontology_terms(claim_set)
    flat = _flatten(text)
    out: list[dict] = []
    for term, concept_id in sorted(rp.diagnostic_only_terms().items()):
        if _flatten(term) not in flat:
            continue
        concept = v2.CONCEPTS.get(concept_id)
        out.append({
            "code": VIOLATION_DIAGNOSTIC_ONLY_ASSERTED,
            "assertion": term,
            "patternId": concept_id,
            "ontologyType": concept.ontology_type if concept else "",
            "reportability": rp.reportability(concept_id),
            "licensed": term in licensed,
            "message": (
                f"Tài liệu nêu {term!r}. {rp.POLICY_ID} xếp concept này là "
                f"{rp.DIAGNOSTIC_ONLY} — {rp.reason(concept_id)} Bản ghi vẫn tồn tại và vẫn nằm "
                f"trong phụ lục kỹ thuật; nó chỉ không được vào bản luận chính khi chưa có phê "
                f"duyệt liên quan (relevance) rõ ràng."
            ),
        })
    return out


def audit_chain(claim_set: ClaimSet, canonical_index: dict) -> list[str]:
    """``APPROVED_CLAIMS ⊆ CANONICAL_FACTS`` — every claim rests on facts the snapshot holds.

    ``period:`` ids are the one sanctioned exception and are checked separately: a đại vận boundary
    is a canonical calculation that has no fact family of its own, so it is named with a reserved
    prefix rather than allowed to look like a missing fact.

    S2.7 added a second, narrower one, and made it stricter rather than looser. A **derived** fact —
    today only ``palace_main_star_state`` — is not stored in the snapshot because it is computed from
    facts that are. Skipping it by prefix would have been the easy fix and the wrong one: it would
    let any id starting with the right word through. Instead the derivation is published on the claim
    set, and each derived fact must both be declared there **and** have every one of its own inputs
    in the snapshot. A derived fact with a dangling input is reported exactly like a dangling claim.
    """
    problems: list[str] = []
    derived = claim_set.derived_facts or {}

    def _resolve(owner: str, fact_id: str) -> None:
        if fact_id.startswith("period:"):
            return
        if fact_id in canonical_index:
            return
        if fact_id in derived:
            for source_fact_id in derived[fact_id]:
                if source_fact_id not in canonical_index:
                    problems.append(
                        f"{owner} cites derived fact {fact_id}, whose input {source_fact_id} is not "
                        f"in the canonical snapshot"
                    )
            return
        problems.append(
            f"{owner} cites {fact_id}, which is not in the canonical snapshot"
        )

    for claim in claim_set.approved.values():
        for fact_id in claim.fact_ids:
            _resolve(f"approved claim {claim.claim_id} ({claim.kind})", fact_id)
    for record in claim_set.rejected:
        for fact_id in record.fact_ids:
            _resolve(f"rejected claim {record.claim_id} ({record.violation_code})", fact_id)
    return problems
