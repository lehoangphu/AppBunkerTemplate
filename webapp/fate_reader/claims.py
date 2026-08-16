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
import re
import unicodedata
from dataclasses import dataclass, field

from . import canon, relations, synthesis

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
KIND_TRANSFORMATION = "TRANSFORMATION"
KIND_PALACE = "PALACE_LAYER"
KIND_RELATION = "BRANCH_RELATION"
KIND_PERIOD = "PERIOD_SPAN"
KIND_FLANK = "FLANKED_BRANCH"
KIND_VOID = "VOID_POSITION"
KIND_SYNTHESIS = "SYNTHESIS"

KINDS = (
    KIND_STAR, KIND_TRANSFORMATION, KIND_PALACE, KIND_RELATION,
    KIND_PERIOD, KIND_FLANK, KIND_VOID, KIND_SYNTHESIS,
)

#: Rejection codes owned by this layer. The synthesis validator's codes are reused where they already
#: name the same defect, so an auditor sees one vocabulary rather than two.
VIOLATION_UNLICENSED_SYNTHESIS = synthesis.VIOLATION_UNLICENSED_SYNTHESIS
VIOLATION_CROSS_LAYER = synthesis.VIOLATION_CROSS_LAYER_CANCELLATION
VIOLATION_GROUP_NOT_COMPLETE = synthesis.VIOLATION_GROUP_NOT_COMPLETE
VIOLATION_SEPARATE_READ = "MERGE_REFUSED_SEPARATE_READ"
VIOLATION_UNKNOWN_CLAIM = "UNKNOWN_CLAIM_TOKEN"
VIOLATION_UNTOKENISED_TERM = "UNTOKENISED_TECHNICAL_TERM"
VIOLATION_UNVERIFIED_SOURCE = "SOURCE_NOT_EDITION_LOCKED"

VIOLATION_CODES = (
    VIOLATION_UNLICENSED_SYNTHESIS,
    VIOLATION_CROSS_LAYER,
    VIOLATION_GROUP_NOT_COMPLETE,
    VIOLATION_SEPARATE_READ,
    VIOLATION_UNKNOWN_CLAIM,
    VIOLATION_UNTOKENISED_TERM,
    VIOLATION_UNVERIFIED_SOURCE,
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


def _claim_id(kind: str, key: str) -> str:
    """A content-addressed id: the same fact in two builds gets the same claim id.

    Sequential ids (``claim_0001``) would renumber the whole document when one fact appears, which
    makes two builds impossible to diff — and diffing two builds is the entire point of the artefacts
    this feeds.
    """
    digest = hashlib.sha256(f"{kind}|{key}".encode("utf-8")).hexdigest()[:10]
    return f"c_{digest}"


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
    return ApprovedClaim(
        claim_id=_claim_id(kind, fact_id),
        kind=kind,
        text_vi=text,
        fact_ids=(fact_id,),
        layer_signature=(_layer_signature_of(detail) if detail.get("layerSignature") is not None
                         else {"layers": [fact.get("layer") or canon.LAYER_UNSCOPED],
                               "mixed": False}),
        source_ids=tuple(x for x in [detail.get("sourceId")] if x),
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
                claim_id=_claim_id(KIND_PERIOD, key),
                kind=KIND_PERIOD,
                text_vi=(f"đại vận {record.get('index')} ({record.get('startAge')}–"
                         f"{record.get('endAge')} tuổi)"),
                fact_ids=(f"period:{key}",),
                layer_signature={"layers": [synthesis.LAYER_DECADE]},
                snapshot_id=snapshot_id,
            )
        )
    return out


def _synthesis_claims(chart: dict, period_index: int | None,
                      snapshot_id: str) -> tuple[list[ApprovedClaim], list[RejectedClaim]]:
    """Licensed conclusions become claims; refused ones become rejections with a code and a reason."""
    layer = synthesis.synthesize_chart(chart, period_index)
    approved: list[ApprovedClaim] = []
    rejected: list[RejectedClaim] = []

    for record in layer["records"]:
        facts = tuple(record.get("factIds") or record.get("inputFacts") or ())
        signature = {"layers": [record.get("activeLayer") or canon.LAYER_UNSCOPED],
                     "mixed": False}
        section = str(record.get("activePalace") or "")
        stars = ", ".join(record.get("stars") or [])
        key = f"{record.get('branchCode')}|{record.get('combinationKey') or stars}"
        status = record.get("combinationStatus")

        if status == synthesis.STATUS_SUPPORTED_SYNTHESIS and record.get("narrativeVi"):
            approved.append(
                ApprovedClaim(
                    claim_id=_claim_id(KIND_SYNTHESIS, key),
                    kind=KIND_SYNTHESIS,
                    text_vi=str(record["narrativeVi"]).strip(),
                    fact_ids=facts,
                    rule_id=str(record.get("ruleId") or ""),
                    rule_version=str(record.get("ruleVersion") or ""),
                    source_ids=tuple(x for x in [record.get("sourceId")] if x),
                    layer_signature=signature,
                    section=section,
                    snapshot_id=snapshot_id,
                )
            )
            continue

        # Everything else is a conclusion the engine will not license. It is *rejected*, not merely
        # absent, and the replacement is the separate reading of the same facts.
        replacement = ApprovedClaim(
            claim_id=_claim_id(KIND_SYNTHESIS, key + "|apart"),
            kind=KIND_SYNTHESIS,
            text_vi=" ".join(
                str(line).strip() for line in (record.get("separateReadings") or [])
            ).strip() or f"{stars} tại {section}: đọc rời từng dữ kiện, chưa có quy tắc tổng hợp.",
            fact_ids=facts,
            rule_id=synthesis.NO_SYNTHESIS_RULE,
            layer_signature=signature,
            section=section,
            snapshot_id=snapshot_id,
        )
        approved.append(replacement)
        code = (VIOLATION_SEPARATE_READ if status == synthesis.STATUS_SEPARATE_READ
                else VIOLATION_UNLICENSED_SYNTHESIS)
        rejected.append(
            RejectedClaim(
                claim_id=_claim_id(KIND_SYNTHESIS, key + "|merged"),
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
        key = f"{pair.get('starCode') or star}|{natal.get('value')}|{other.get('value')}"
        layers = [str(natal.get("layer") or ""), str(other.get("layer") or "")]
        rejected.append(
            RejectedClaim(
                claim_id=_claim_id(KIND_SYNTHESIS, key + "|cross"),
                violation_code=VIOLATION_CROSS_LAYER,
                fact_ids=(
                    f"transformation:{natal.get('value')}@{pair.get('starCode')}@{natal.get('layer')}",
                    f"transformation:{other.get('value')}@{pair.get('starCode')}@{other.get('layer')}",
                ),
                layer_signature={"layers": sorted({x for x in layers if x}), "mixed": True},
                reason=(
                    f"{star} mang {synthesis.HOA_NAMES.get(str(natal.get('value')), natal.get('value'))} "
                    f"ở lớp {natal.get('layer')} và "
                    f"{synthesis.HOA_NAMES.get(str(other.get('value')), other.get('value'))} ở lớp "
                    f"{other.get('layer')}. Hai lớp khác nhau không được triệt tiêu hay cộng dồn cho "
                    f"nhau; mixedLayerSynthesis="
                    f"{synthesis.report_status()['mixedLayerSynthesis']}. Đọc rời từng lớp."
                ),
                section=str(natal.get("palace") or other.get("palace") or ""),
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
                claim_id=_claim_id(KIND_RELATION, fact["factId"] + "|complete"),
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
                claim_id=_claim_id("SOURCE", str(pending.get("id"))),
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


@dataclass
class ClaimSet:
    """Every claim for one chart, approved and refused, plus the deterministic renderer."""

    snapshot_id: str
    approved: dict[str, ApprovedClaim]
    rejected: list[RejectedClaim]
    ruleset_id: str = ""
    ruleset_version: str = ""

    def get(self, claim_id: str) -> ApprovedClaim | None:
        return self.approved.get(claim_id)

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
        }


def build(chart: dict, period_index: int | None = None) -> ClaimSet:
    """Every approved and rejected claim for one chart, keyed to one snapshot."""
    snapshot = canon.report_snapshot(chart, period_index)
    snapshot_id = snapshot["snapshotId"]
    facts = snapshot["canonicalFacts"]

    approved: dict[str, ApprovedClaim] = {}
    by_fact: dict[str, str] = {}
    for family in canon.FAMILIES:
        for fact in facts["families"].get(family) or ():
            claim = _fact_claim(fact, snapshot_id)
            if claim is None:
                continue
            approved[claim.claim_id] = claim
            for fact_id in claim.fact_ids:
                by_fact.setdefault(fact_id, claim.claim_id)

    for claim in _period_claims(chart, snapshot_id):
        approved[claim.claim_id] = claim

    synth_ok, synth_no = _synthesis_claims(chart, period_index, snapshot_id)
    for claim in synth_ok:
        approved[claim.claim_id] = claim

    rejected = list(synth_no)
    rejected.extend(_relation_rejections(facts, snapshot_id, by_fact))
    rejected.extend(_source_rejections(snapshot_id))

    return ClaimSet(
        snapshot_id=snapshot_id,
        approved=approved,
        rejected=rejected,
        ruleset_id=snapshot["rulesetId"],
        ruleset_version=snapshot["rulesetVersion"],
    )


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
