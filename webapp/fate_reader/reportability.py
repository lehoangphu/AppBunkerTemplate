"""Source Locking S2.7 §10–16 — whether a true fact deserves to be in the report.

Three questions had been collapsed into one, and the collapse is why Sát Phá Tham kept turning up in
readings:

======================  ======================================================================
**existence**           Is it on the board? — Phase 2 and the V2 engine answer this.
**reportability**       Should the main narrative see it? — *this module, and nothing else.*
**interpretation**      Is it good, bad, strong, broken? — Phase 3B, still unbuilt.
======================  ======================================================================

Sát Phá Tham is the case that forced the split. The three stars **always** meet in tam hợp by the
construction of the star system, so the family is present on every chart ever cast. S2.5 correctly
stopped it being called a *cách*; it kept reaching the model anyway, because existing was enough to
be handed over. Nothing about that is a detection bug — the record is right, the classification is
right, and the reading is still noise.

So the policy is a property of the **concept**, decided once here, and never a judgement the model
makes about a chart in front of it:

``ALWAYS_REPORT``       Goes to the main brief unconditionally. **Nothing is on this today**, and it
                        is not a default anyone may fall into — §11 requires an explicit product
                        decision, so the constant exists and the registry is empty of it.
``REPORT_IF_RELEVANT``  Goes to the main brief when a relevance criterion approves it.
``DIAGNOSTIC_ONLY``     Never reaches the main brief. Still detected, still recorded, still in the
                        audit artifacts and the technical appendix.

**There is no relevance engine yet, and this module says so instead of pretending.**
:data:`RELEVANCE_POLICY_S27` is a *standing* approval with an id, covering the concepts that are
already anchored to a location a reader asked about — a named cách anchored to Mệnh, a geometry at a
named cung, the state of a named cung. It deliberately does **not** cover star families, because a
family is board-wide and has no location to be relevant to; §12 says that in as many words, and
until a relevance engine exists ``DIAGNOSTIC_ONLY`` is the safer of the two readings it offers.

Two things this module is not allowed to do, both of which would undo it:

* **It never deletes a fact** (§15). A ``DIAGNOSTIC_ONLY`` concept keeps its record, its claim and
  its place in the audit package. What changes is one boundary — the main LLM brief.
* **It never uses brightness, tứ hóa, Tuần/Triệt or cát/sát** (§13). Those are qualification inputs.
  Reportability answers "should this be shown", not "is this good", and a policy that peeked at
  brightness would be Phase 3B arriving early under a different name.
"""

from __future__ import annotations

from . import pattern_registry_v2 as v2

POLICY_ID = "FR_REPORTABILITY_POLICY_S27"
POLICY_VERSION = "1.0"

ALWAYS_REPORT = "ALWAYS_REPORT"
REPORT_IF_RELEVANT = "REPORT_IF_RELEVANT"
DIAGNOSTIC_ONLY = "DIAGNOSTIC_ONLY"
REPORTABILITIES = (ALWAYS_REPORT, REPORT_IF_RELEVANT, DIAGNOSTIC_ONLY)


class ReportabilityError(ValueError):
    """A concept with no policy, or a policy that is not one of the three. Raised at import."""


#: §11 — the default per ontology type. Every one of these is a decision, including the ones that
#: look obvious, and **none of them is** ``ALWAYS_REPORT``: a default that always shows something is
#: how a structural fact becomes narrative without anyone choosing.
DEFAULT_BY_ONTOLOGY: dict[str, str] = {
    v2.NAMED_PATTERN: REPORT_IF_RELEVANT,
    v2.FLANK_PATTERN: REPORT_IF_RELEVANT,
    v2.DESCRIPTIVE_CONFIGURATION: REPORT_IF_RELEVANT,
    v2.PALACE_STATE: REPORT_IF_RELEVANT,
    # A family is board-wide and names nothing; §12 chooses the safer of the two options §11 allows.
    v2.STAR_FAMILY: DIAGNOSTIC_ONLY,
    # A family label is never detected as anything, so it can never be narrative.
    v2.PATTERN_FAMILY: DIAGNOSTIC_ONLY,
    # Declared, never evaluated in S2.6/S2.7.
    v2.TRANSFORMATION_PATTERN: DIAGNOSTIC_ONLY,
}

#: §11 — a concept the registry cannot evaluate is diagnostic whatever its ontology says. It is not
#: asserted, not denied, and not put in front of a model that is being told not to write it.
PENDING_REPORTABILITY = DIAGNOSTIC_ONLY

#: §12 — the two overrides that are the *point* of this policy, written out rather than left to fall
#: out of the ontology default, because they are the decision a reader would want to see stated.
CONCEPT_OVERRIDES: dict[str, tuple[str, str]] = {
    "SAT_PHA_THAM_FAMILY": (
        DIAGNOSTIC_ONLY,
        "Ba sao VĨNH VIỄN hội tam hợp theo cấu tạo hệ sao, nên bộ này có mặt trên MỌI lá số. Một "
        "mệnh đề đúng với mọi người không phải một phát hiện. S2.7 chưa có relevance engine "
        "(Mệnh / Thân / cung chủ đề / cung đại vận đang hành), nên §12 chọn bản an toàn hơn: giữ "
        "bản ghi, không đưa vào bản luận chính.",
    ),
    "TU_PHU_VU_TUONG_FAMILY": (
        DIAGNOSTIC_ONLY,
        "Cùng lý do, nhẹ hơn một bậc: quan hệ hội hợp của bốn chính tinh là quan hệ giữa các SAO, "
        "không phải một cấu trúc có vị trí, nên không có chỗ nào để 'liên quan'. Chờ relevance "
        "engine rồi xét lại — không xóa bản ghi.",
    ),
}

#: §14 — the standing relevance approval S2.7 ships with, in place of an engine it did not build.
#: It is an id, not an assumption: a consumer can be asked which policy licensed a line, and the
#: answer is checkable. The scope is exactly "concepts that are anchored somewhere a reader can
#: point at", which is why star families are outside it.
RELEVANCE_POLICY_S27 = {
    "policyId": "FR_RELEVANCE_STANDING_APPROVAL_S27",
    "statement": (
        "S2.7 CHƯA xây relevance engine. Cho tới khi có, REPORT_IF_RELEVANT được duyệt sẵn cho các "
        "concept đã NEO vào một vị trí người đọc hỏi tới — cách có tên (neo cung Mệnh), cấu hình mô "
        "tả (neo một cung cụ thể), trạng thái cung (về đúng một cung). Bộ sao KHÔNG được duyệt sẵn "
        "vì nó trải khắp bàn và không có vị trí để 'liên quan'."
    ),
    "approvedOntologyTypes": (v2.NAMED_PATTERN, v2.FLANK_PATTERN, v2.DESCRIPTIVE_CONFIGURATION,
                              v2.PALACE_STATE),
    "relevanceEngineImplemented": False,
    "futureCriteria": ("Mệnh", "Thân", "cung chủ đề của mục", "cung đại vận đang hành"),
    "note": ("Duyệt sẵn là một QUYẾT ĐỊNH được ghi tên, không phải mặc định ngầm. Khi relevance "
             "engine ra đời, chính sách này bị thay chứ không được nới."),
}


def _default_for(concept: v2.ConceptV2) -> str:
    if concept.status in v2.PENDING_STATUSES:
        return PENDING_REPORTABILITY
    default = DEFAULT_BY_ONTOLOGY.get(concept.ontology_type)
    if default is None:  # pragma: no cover — every ontology type is listed above
        raise ReportabilityError(
            f"{concept.concept_id}: ontology {concept.ontology_type} chưa khai reportability"
        )
    return default


def _build() -> dict[str, tuple[str, str]]:
    out: dict[str, tuple[str, str]] = {}
    for concept in v2.CONCEPT_LIST:
        override = CONCEPT_OVERRIDES.get(concept.concept_id)
        if override:
            out[concept.concept_id] = override
        else:
            out[concept.concept_id] = (
                _default_for(concept),
                f"Mặc định của {concept.ontology_type}"
                + (" (concept chưa dựng được nên chỉ dùng để chẩn đoán)"
                   if concept.status in v2.PENDING_STATUSES else ""),
            )
    for concept_id, (policy, _reason) in out.items():
        if policy not in REPORTABILITIES:
            raise ReportabilityError(f"{concept_id}: reportability không hợp lệ {policy!r}")
    return out


#: ``concept_id -> (policy, reason)`` for **every** concept in the V2 registry. §22.A requires the
#: map to be total: a concept with no entry would fall back to somebody's assumption.
REPORTABILITY: dict[str, tuple[str, str]] = _build()

#: Concepts declared ``ALWAYS_REPORT``. Empty, and asserted empty by the S2.7 test — §11 says that
#: level needs an explicit product decision, and no product decision has been taken.
ALWAYS_REPORT_CONCEPT_IDS: tuple[str, ...] = tuple(
    sorted(cid for cid, (policy, _r) in REPORTABILITY.items() if policy == ALWAYS_REPORT)
)


def reportability(concept_id: str) -> str:
    """The policy for one concept. Raises rather than guessing for an unknown id."""
    entry = REPORTABILITY.get(concept_id)
    if entry is None:
        raise ReportabilityError(
            f"{concept_id}: không có chính sách reportability — mọi concept V2 phải có đúng một"
        )
    return entry[0]


def reason(concept_id: str) -> str:
    entry = REPORTABILITY.get(concept_id)
    return entry[1] if entry else ""


def relevance_approved(concept_id: str) -> bool:
    """Whether :data:`RELEVANCE_POLICY_S27` grants this concept its standing approval."""
    concept = v2.CONCEPTS.get(concept_id)
    if concept is None:
        return False
    return concept.ontology_type in RELEVANCE_POLICY_S27["approvedOntologyTypes"]


def may_reach_main_brief(concept_id: str) -> bool:
    """§14 — the one boundary this module moves.

    ``ALWAYS_REPORT`` passes. ``REPORT_IF_RELEVANT`` passes only with an explicit relevance
    approval. ``DIAGNOSTIC_ONLY`` never passes, and never *disappears* either: it keeps its claim,
    its record and its appendix line.
    """
    policy = reportability(concept_id)
    if policy == ALWAYS_REPORT:
        return True
    if policy == DIAGNOSTIC_ONLY:
        return False
    return relevance_approved(concept_id)


def diagnostic_only_concept_ids() -> tuple[str, ...]:
    return tuple(sorted(cid for cid in REPORTABILITY if reportability(cid) == DIAGNOSTIC_ONLY))


def diagnostic_only_terms() -> dict[str, str]:
    """``term -> concept_id`` for every phrase naming a concept the main brief may not assert.

    Read from the registry's own vocabularies, so a synonym added there is covered here with no
    second list to keep in step.
    """
    out: dict[str, str] = {}
    for concept_id in diagnostic_only_concept_ids():
        for term in v2.assertion_terms_v2(concept_id):
            out[term] = concept_id
    return out


def policy_registry() -> dict:
    """The whole policy as data — what ``s27_reportability_registry.json`` is built from."""
    return {
        "policyId": POLICY_ID,
        "policyVersion": POLICY_VERSION,
        "registryV2": v2.REGISTRY_V2_ID,
        "registryV2SemanticHash": v2.MANIFEST.semantic_hash,
        "levels": list(REPORTABILITIES),
        "defaultByOntology": dict(DEFAULT_BY_ONTOLOGY),
        "pendingReportability": PENDING_REPORTABILITY,
        "relevancePolicy": {**RELEVANCE_POLICY_S27,
                            "approvedOntologyTypes": list(
                                RELEVANCE_POLICY_S27["approvedOntologyTypes"]),
                            "futureCriteria": list(RELEVANCE_POLICY_S27["futureCriteria"])},
        "alwaysReportConceptIds": list(ALWAYS_REPORT_CONCEPT_IDS),
        "concepts": [
            {
                "conceptId": concept.concept_id,
                "ontologyType": concept.ontology_type,
                "status": concept.status,
                "reportability": reportability(concept.concept_id),
                "reason": reason(concept.concept_id),
                "relevanceApproved": relevance_approved(concept.concept_id),
                "mayReachMainBrief": may_reach_main_brief(concept.concept_id),
            }
            for concept in v2.CONCEPT_LIST
        ],
    }
