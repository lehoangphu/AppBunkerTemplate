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

from . import canon, patterns, pattern_registry_v2 as v2, relations, sources, synthesis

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

KINDS = (
    KIND_STAR, KIND_TRANSFORMATION, KIND_PALACE, KIND_RELATION,
    KIND_PERIOD, KIND_FLANK, KIND_VOID, KIND_SYNTHESIS, KIND_PATTERN,
    KIND_STAR_FAMILY, KIND_DESCRIPTIVE, KIND_PALACE_STATE,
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
        sources: list[str] = []
        for fact_id in facts:
            entry = fact_index.get(fact_id) or {}
            for source in _fact_source_ids(entry.get("family", ""), entry.get("detail") or {}):
                if source not in sources:
                    sources.append(source)
        own_source = str(record.get("sourceId") or "")
        if own_source and own_source not in sources:
            sources.append(own_source)

        if status == synthesis.STATUS_SUPPORTED_SYNTHESIS and record.get("narrativeVi"):
            approved.append(
                ApprovedClaim(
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
            )
            continue

        # Everything else is a conclusion the engine will not license. It is *rejected*, not merely
        # absent, and the replacement is the separate reading of the same facts.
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
            source_ids=tuple(sources),
            layer_signature=signature,
            section=section,
            snapshot_id=snapshot_id,
        )
        approved.append(replacement)
        code = (VIOLATION_SEPARATE_READ if status == synthesis.STATUS_SEPARATE_READ
                else VIOLATION_UNLICENSED_SYNTHESIS)
        rejected.append(
            RejectedClaim(
                claim_id=_claim_id(KIND_SYNTHESIS, key + "|merged", fact_ids=facts,
                                   layer_signature=signature, section=section, rule=code),
                violation_code=code,
                fact_ids=facts,
                layer_signature=signature,
                reason=(
                    f"Kết luận ghép {len(facts)} dữ kiện tại {section or 'cung này'} "
                    f"({stars or 'tổ hợp'}) không có quy tắc tổng hợp được cấp phép "
                    f"(combinationStatus={status}). Phải đọc rời từng dữ kiện."
                ),
                section=section,
                replaced_by=replacement.claim_id,
                refused_text_vi=f"{stars} tại {section} nên hợp lại thành một kết luận",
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
