"""Phase 4B — the ten topic readings, composed of claims rather than written as prose.

What this module is
-------------------

Phase 4A moved Sections 1–4 onto the claim-first pipeline and left the topics — sự nghiệp, tài
chính, tình cảm and the rest — on the old prose path. This module moves them, along one arrow:

    UnifiedSemanticSnapshot → SectionRelevanceSet → PalaceReadingContext → ApprovedClaims
    → (licensed interpretation) → Bát Tự cross-check → plain summary → ReportSection

Nothing in that chain is new astrology. §2 freezes every calculation, placement, palace geometry,
Tứ Hóa, PatternMatch, Bát Tự fact and PeriodRef, and this module honours that in the strongest way
available: **it contains no geometry and no selection policy of its own.** Every palace is read off
the :class:`~fate_reader.palace_context.PalaceReadingContext` Phase 2 built, every fact is admitted
by the Phase 3D relevance set, and every sentence about the chart is the text of an approved claim.
The consequence is the one §2 asks to be able to prove: ``semantic_snapshot_id`` and
``provenance_hash`` cannot move, because there is no line here that could move them.

The two rules that shaped the code
----------------------------------

**One palace formula, no exceptions (§5).** CAREER does not get to read Quan Lộc its own way while
FINANCE reads Tài Bạch another. There is exactly one call — the Phase 2 context set — and topics
differ only in *which* contexts they are handed, which is Phase 3D's decision and not this module's.
That is also why :data:`fate_reader.relevance.SECTION_DEPENDENCIES` is read rather than restated:
§4 forbids a second dependency registry, and the surest way not to build one is to have nothing here
that could serve as one.

**Claim-first, with no model in the loop (§7, §34).** A topic is composed entirely without an LLM.
No raw star list is handed to a model with "hãy phân tích"; the model is not called at all. Every
technical line is a claim's own ``text_vi``, so the deterministic rendering §34 demands is not a
fallback that gets exercised when something breaks — it is the only path there is. A model may later
be added through :func:`fate_reader.composition.compose_narrative` as connective tissue, and the
tokens it would be allowed to touch are already bounded.

Why a topic is often short
--------------------------

:data:`fate_reader.composition.INTERPRETATION_RULES` is empty, and §10 forbids inventing the
missing entries — miếu does not mean success, Hóa Lộc does not mean wealth, Triệt does not mean
"late". So layer B is ``FACT_ONLY`` for all ten topics, layer C is
``NO_DIRECT_CORRESPONDENCE`` for all ten, and eight of the ten have no licensed Bát Tự domain at all
(§25). §30 is explicit that this is *complete*, not incomplete: "less prose does not mean
incomplete". A topic that said more today would be saying it without a rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import claims as fr_claims
from . import composition as comp
from . import composition_registry as cr
from . import interpretation
from . import product_interpretation
from . import pattern_engine_v2 as e2
from . import palace_context as pc
from . import relevance as rel

SECTION_ID = cr.SECTION_TOPICS
SECTION_TITLE_VI = "Các mục chuyên đề"

#: §5 — every facet of the standard palace formula, checked for every palace a topic reads. Carried
#: as data exactly as Section 3 carries it: completeness is proved by the check having happened, not
#: by prose describing an absence.
REQUIRED_FACETS = pc.FACET_NAMES

#: §9 — the tiers whose claims reach the main narrative. ``CONTEXTUAL`` claims stay in the topic's
#: licensed claim set (they are selected, auditable and available to the appendix) but are not
#: written out as lines, because "do not dump every fact" is an instruction about the narrative and
#: not a licence to drop a selection Phase 3D made. ``DIAGNOSTIC`` never appears at all — it is
#: dropped by the relevance engine and again by :meth:`CompositionContext.claims_for`.
NARRATIVE_TIERS = (rel.PRIMARY, rel.DIRECT, rel.STRUCTURAL_SUPPORT)

#: §27 — PERSONALITY reads the same three palaces Section 3 already published in full, so writing
#: its technical block out again would be the duplication §27 forbids. It narrows to the primary
#: tier and refers the reader to Section 3 for the rest, which the claim ids it still carries make
#: traceable. The narrowing is Phase 3D's tier, not a judgement about which facts matter — §9
#: reserves that to the engine.
#:
#: One mechanism, not two: an earlier attempt *also* dropped every claim Section 3 had already
#: printed, which on a real chart removed all of them and left the topic with a heading, a pointer
#: and nothing else. Two independent narrowings compose into an empty section, and an empty section
#: is not what "do not duplicate the full technical block" asks for.
NARRATIVE_TIERS_BY_TOPIC: dict[str, tuple[str, ...]] = {
    cr.TOPIC_PERSONALITY: (rel.PRIMARY,),
}

# --- §30: how complete a topic is ----------------------------------------------------------------

TOPIC_COMPLETE = "COMPLETE"
TOPIC_COMPLETE_FACT_ONLY = "COMPLETE_FACT_ONLY"
TOPIC_COMPLETE_WITH_SOURCE_PENDING = "COMPLETE_WITH_SOURCE_PENDING"
TOPIC_ERROR = "ERROR"
TOPIC_STATUSES = (TOPIC_COMPLETE, TOPIC_COMPLETE_FACT_ONLY,
                  TOPIC_COMPLETE_WITH_SOURCE_PENDING, TOPIC_ERROR)

#: §24/§25 — what happened in the mandatory Bát Tự slot. ``EMPTY_DOMAIN`` is a *result*, not a gap:
#: Phase 3D declares no Bát Tự domain for eight of the ten topics, and §25 says that stands.
BAZI_SLOT_SELECTED = "SELECTED"
BAZI_SLOT_EMPTY_DOMAIN = "EMPTY_DOMAIN"
BAZI_SLOT_STATUSES = (BAZI_SLOT_SELECTED, BAZI_SLOT_EMPTY_DOMAIN)

SUMMARY_FROM_CLAIMS = "FROM_APPROVED_CLAIMS"
SUMMARY_EMPTY = "NO_APPROVED_CLAIMS"
SUMMARY_STATUSES = (SUMMARY_FROM_CLAIMS, SUMMARY_EMPTY)


class TopicError(comp.CompositionError):
    """A topic that cannot be composed. Never downgraded to a shorter topic."""


# --- §10, §13–§21: the conclusions a topic is forbidden to reach ---------------------------------
#
# These are recorded rather than merely not-written. A reader cannot tell the difference between
# "the engine had nothing to say" and "the engine refused to say it", and the second is the one that
# matters when someone later asks why the report is quiet about divorce or diagnosis.

#: §10 and §28 — forbidden for every topic, because they are the inferences a narrative drifts into
#: on its own rather than ones a particular topic invites.
BLOCKED_EVERY_TOPIC = (
    "INTERPRETATION_WITHOUT_LICENSED_RULE",
    "BRIGHTNESS_AS_OUTCOME_WITHOUT_RULE",
    "TRANSFORMATION_AS_OUTCOME_WITHOUT_RULE",
    "TUAN_TRIET_AS_DELAY_WITHOUT_RULE",
    "UNLICENSED_MULTI_PALACE_SYNTHESIS",
    "TENDENCY_UPGRADED_TO_CERTAINTY",
)

BLOCKED_BY_TOPIC: dict[str, tuple[str, ...]] = {
    cr.TOPIC_PERSONALITY: ("PERSONALITY_AS_PSYCHOLOGICAL_DIAGNOSIS",),
    cr.TOPIC_CAREER: ("CAREER_AS_EXACT_JOB_TITLE", "CAREER_AS_PREDICTED_PROFESSION"),
    cr.TOPIC_FINANCE: ("FINANCE_HOA_LOC_AS_WEALTH", "FINANCE_HOA_KY_AS_LOSS",
                       "FINANCE_AS_NUMERIC_WEALTH_PREDICTION"),
    cr.TOPIC_RELATIONSHIP: ("RELATIONSHIP_AS_DIVORCE_PREDICTION",
                            "RELATIONSHIP_AS_MARRIAGE_TIMING",
                            "RELATIONSHIP_AS_SPOUSE_APPEARANCE",
                            "RELATIONSHIP_AS_SPOUSE_OCCUPATION",
                            "RELATIONSHIP_AS_FERTILITY_OUTCOME"),
    cr.TOPIC_FAMILY: ("FAMILY_AS_SINGLE_COLLAPSED_SCORE",),
    cr.TOPIC_CHILDREN: ("CHILDREN_AS_EXACT_COUNT", "CHILDREN_AS_SEX",
                        "CHILDREN_AS_FERTILITY_DIAGNOSIS"),
    cr.TOPIC_SOCIAL: ("SOCIAL_AS_GENERIC_FRIENDS",),
    cr.TOPIC_PROPERTY: ("PROPERTY_AS_EXACT_COUNT", "PROPERTY_AS_PURCHASE_EVENT",
                        "PROPERTY_AS_INHERITANCE_EVENT"),
    cr.TOPIC_HEALTH: ("HEALTH_AS_DISEASE_DIAGNOSIS", "HEALTH_AS_LIFESPAN_PREDICTION",
                      "HEALTH_AS_DEATH_PREDICTION", "HEALTH_AS_EXACT_MEDICAL_EVENT",
                      "HEALTH_AS_INVENTED_BAZI_CORRESPONDENCE"),
    cr.TOPIC_INNER_LIFE: ("INNER_LIFE_AS_ANCESTRAL_KARMA",
                          "INNER_LIFE_AS_GUARANTEED_MERIT",
                          "INNER_LIFE_AS_GUARANTEED_RESILIENCE",
                          "INNER_LIFE_AS_MENTAL_HEALTH_DIAGNOSIS"),
}

#: §8 — layer B when no interpretation rule exists, per topic. Each says what the topic *is reading*
#: and what it is declining to conclude, in the reader's language and without an internal code.
FOCUS_VI: dict[str, str] = {
    cr.TOPIC_PERSONALITY: (
        "Mục này đọc Mệnh, cung chứa Thân và Phúc Đức để nói về cách tư duy, cách hành động và năng "
        "lực. Bộ quy tắc hiện chưa có quy tắc có nguồn để chuyển cấu trúc thành kết luận tính cách, "
        "nên phần này dừng ở dữ kiện và không đưa ra chẩn đoán tâm lý nào."),
    cr.TOPIC_CAREER: (
        "Mục này đọc Mệnh và Quan Lộc, có tham chiếu Tài Bạch, Thiên Di và Nô Bộc, để nói về cách "
        "làm việc, môi trường nghề nghiệp, trách nhiệm và nguồn lực cộng tác. Không có quy tắc có "
        "nguồn nào cho phép suy từ một sao ra một nghề cụ thể, nên mục này không gọi tên nghề."),
    cr.TOPIC_FINANCE: (
        "Mục này đọc Tài Bạch, có tham chiếu Mệnh, Quan Lộc, Điền Trạch và Phúc Đức, để nói về "
        "khuynh hướng nguồn lực và tích lũy. Không có quy tắc có nguồn nào cho phép đọc Hóa Lộc "
        "thành giàu hay Hóa Kỵ thành mất tiền, và mục này không đưa ra con số tài sản nào."),
    cr.TOPIC_RELATIONSHIP: (
        "Mục này đọc Phu Thê, có tham chiếu Mệnh, Phúc Đức và Tử Tức. Bộ quy tắc hiện chưa có quy "
        "tắc có nguồn cho các kết luận về ly hôn, thời điểm cưới, ngoại hình hay nghề nghiệp của "
        "người phối ngẫu, nên mục này không nói tới những điều đó."),
    cr.TOPIC_FAMILY: (
        "Mục này đọc Phụ Mẫu và Huynh Đệ, có tham chiếu Phúc Đức và Mệnh. Mỗi cung giữ bản đọc "
        "riêng của nó; bộ quy tắc hiện chưa có quy tắc tổng hợp có tên nên các bản đọc được đặt "
        "cạnh nhau chứ không gộp thành một kết luận chung về gia đạo."),
    cr.TOPIC_CHILDREN: (
        "Mục này đọc Tử Tức, có tham chiếu Mệnh, Phúc Đức và Phu Thê. Bộ quy tắc hiện chưa có quy "
        "tắc có nguồn cho số con, giới tính con hay khả năng sinh sản, và mục này không suy diễn y "
        "khoa."),
    cr.TOPIC_SOCIAL: (
        "Mục này đọc Nô Bộc, có tham chiếu Thiên Di, Mệnh và Quan Lộc, để nói về cộng sự, người "
        "dưới quyền, mạng lưới ngang hàng và môi trường xã hội bên ngoài. Các phân biệt đó chỉ được "
        "giữ ở mức dữ kiện đã duyệt cho phép."),
    cr.TOPIC_PROPERTY: (
        "Mục này đọc Điền Trạch, có tham chiếu Tài Bạch, Quan Lộc và Phúc Đức. Bộ quy tắc hiện chưa "
        "có quy tắc có nguồn cho số bất động sản, việc mua bán cụ thể hay việc thừa kế, nên mục này "
        "không dự đoán những điều đó."),
    cr.TOPIC_HEALTH: (
        "Mục này đọc Tật Ách, có tham chiếu Mệnh và Phúc Đức, và chỉ ở mức khuynh hướng theo truyền "
        "thống luận giải. Đây KHÔNG phải chẩn đoán y khoa: mục này không gọi tên bệnh, không dự "
        "đoán tuổi thọ, không dự đoán biến cố y tế, và không dựng tương ứng Bát Tự nào cho sức khỏe."),
    cr.TOPIC_INNER_LIFE: (
        "Mục này đọc Phúc Đức, có tham chiếu Mệnh, cung chứa Thân và Tật Ách. Các cách hiểu phổ "
        "biến — phúc phần tổ tiên, phúc báo bảo đảm, sức bền tinh thần bảo đảm — đều cần quy tắc có "
        "nguồn; bộ quy tắc hiện chưa có, nên mục này dừng ở dữ kiện và không chẩn đoán tâm lý."),
}

#: §27 — the sentence PERSONALITY uses instead of reprinting Section 3's technical block.
CROSS_REFERENCE_VI = (
    "Cấu trúc Mệnh – Thân – Phúc Đức đã được trình bày đầy đủ ở mục Mệnh – Thân – Phúc; mục này chỉ "
    "nhấn lại các dữ kiện thuộc nhóm trọng tâm và tham chiếu phần còn lại theo cùng những dữ kiện "
    "đã duyệt, không chép lại khối kỹ thuật."
)

#: §25 — the exact wording for a topic whose Bát Tự domain the registry leaves empty on purpose.
EMPTY_BAZI_NOTE_VI = "Ruleset hiện chưa có đối chiếu Bát Tự được cấp phép cho chủ đề này."

#: §24 — the note for a topic that *does* have selected Bát Tự facts. The two systems are shown side
#: by side; with :data:`fate_reader.composition.CROSS_SYSTEM_RULES` empty there is nothing licensed
#: to join them, and the reader is told that rather than shown an enum (§24's last line).
PARALLEL_BAZI_NOTE_VI = (
    "Dữ kiện Bát Tự dưới đây được chọn theo đúng miền mà khung phụ thuộc khai cho chủ đề này; bộ "
    "quy tắc hiện chưa có quy tắc liên hệ hai hệ nên hai bên được trình bày song song, không hợp "
    "nhất thành một kết luận."
)

#: §9 — how the topic reports the tier it selected but did not narrate.
CONTEXTUAL_NOTE_VI = (
    "Ngoài các dữ kiện trên, khung phụ thuộc còn chọn {count} dữ kiện thuộc nhóm bối cảnh cho chủ đề "
    "này; chúng được giữ trong tập dữ kiện đã duyệt của mục và tra được ở phụ lục, nhưng không đưa "
    "vào phần trình bày chính."
)


# --- §6: the topic read model --------------------------------------------------------------------


@dataclass(frozen=True)
class TopicReadingContext:
    """§6 — everything one topic composed from, as references.

    This is a **composition/read model and not a new source of truth for astrology**, which §6 says
    in one line and which the field types enforce in another way: every field is an id or a tuple of
    ids. There is nowhere in this class to put a star, a branch, a transformation or a computed
    value, so a later change cannot quietly turn it into a second place where the chart is decided.
    """

    semantic_snapshot_id: str
    provenance_hash: str
    topic_id: str
    relevance_set_id: str

    primary_palace_context_refs: tuple[str, ...] = ()
    supporting_palace_context_refs: tuple[str, ...] = ()

    foundation_fact_refs: tuple[str, ...] = ()
    ontology_concept_refs: tuple[str, ...] = ()

    technical_claim_ids: tuple[str, ...] = ()
    interpretation_claim_ids: tuple[str, ...] = ()

    bazi_relevance_refs: tuple[str, ...] = ()

    completeness: str = rel.ERROR

    def __post_init__(self) -> None:
        if not self.semantic_snapshot_id:
            raise TopicError(f"{self.topic_id}: TopicReadingContext thiếu semantic_snapshot_id")
        if self.completeness not in rel.COMPLETENESS_STATES:
            raise TopicError(f"{self.topic_id}: completeness lạ {self.completeness!r}")
        overlap = set(self.primary_palace_context_refs) & set(self.supporting_palace_context_refs)
        if overlap:
            raise TopicError(
                f"{self.topic_id}: cung {sorted(overlap)} vừa là chính vừa là hỗ trợ — vai trò của "
                f"một cung trong một chủ đề do Phase 3D quyết định và chỉ có một"
            )
        for claim_id in (*self.technical_claim_ids, *self.interpretation_claim_ids):
            if not claim_id.startswith(comp.SEMANTIC_CLAIM_PREFIX):
                raise TopicError(
                    f"{self.topic_id}: claim id {claim_id!r} không phải id ngữ nghĩa — §7"
                )

    def to_dict(self) -> dict:
        return {
            "semanticSnapshotId": self.semantic_snapshot_id,
            "provenanceHash": self.provenance_hash,
            "topicId": self.topic_id,
            "relevanceSetId": self.relevance_set_id,
            "primaryPalaceContextRefs": list(self.primary_palace_context_refs),
            "supportingPalaceContextRefs": list(self.supporting_palace_context_refs),
            "foundationFactRefs": list(self.foundation_fact_refs),
            "ontologyConceptRefs": list(self.ontology_concept_refs),
            "technicalClaimIds": list(self.technical_claim_ids),
            "interpretationClaimIds": list(self.interpretation_claim_ids),
            "baziRelevanceRefs": list(self.bazi_relevance_refs),
            "completeness": self.completeness,
        }


@dataclass(frozen=True)
class TopicConclusion:
    """§11 — the shape a licensed conclusion may take, and the guard against filling it in.

    Every list is allowed to be empty, and today all of them are, because there is no licensed
    interpretation to draw one from. The ``__post_init__`` is the whole point of the class: a
    strength, risk or condition **must** name the claims it came from, so the schema cannot be
    populated by guesswork wearing the shape of structure.
    """

    topic_id: str
    strengths: tuple[str, ...] = ()
    risks: tuple[str, ...] = ()
    activation_conditions: tuple[str, ...] = ()
    limiting_conditions: tuple[str, ...] = ()
    confidence: str = ""
    claim_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        populated = (self.strengths or self.risks or self.activation_conditions
                     or self.limiting_conditions)
        if populated and not self.claim_ids:
            raise TopicError(
                f"{self.topic_id}: TopicConclusion có nội dung mà không dẫn claim nào — §11 cấm "
                f"lấp schema bằng suy đoán"
            )
        if self.confidence and not self.claim_ids:
            raise TopicError(
                f"{self.topic_id}: TopicConclusion khai độ tin cậy mà không dẫn claim nào"
            )

    @property
    def is_empty(self) -> bool:
        return not (self.strengths or self.risks or self.activation_conditions
                    or self.limiting_conditions or self.claim_ids)

    def to_dict(self) -> dict:
        return {
            "topicId": self.topic_id,
            "strengths": list(self.strengths),
            "risks": list(self.risks),
            "activationConditions": list(self.activation_conditions),
            "limitingConditions": list(self.limiting_conditions),
            "confidence": self.confidence,
            "claimIds": list(self.claim_ids),
        }


@dataclass(frozen=True)
class TopicSectionStatus:
    """§30 — whether a topic is finished, and in which sense.

    The four states are not a severity ladder with prose length on it. ``COMPLETE_FACT_ONLY`` is a
    finished topic that had no interpretation rule to apply; ``ERROR`` is a topic whose primary
    palace did not resolve, which is the one condition that makes a topic unusable. §30's closing
    line — "less prose does not mean incomplete" — is the reason the two are different fields rather
    than one number.

    ``status`` reports the source-pending case ahead of the fact-only one deliberately: whether an
    interpretation rule existed is already carried verbatim by ``interpretation_status``, so letting
    ``status`` repeat it would cost the record its only chance to say something else.
    """

    topic_id: str
    required_dependencies: tuple[str, ...] = ()
    resolved_dependencies: tuple[str, ...] = ()
    technical_complete: bool = False
    interpretation_status: str = comp.INTERPRETATION_FACT_ONLY
    bazi_cross_check_status: str = BAZI_SLOT_EMPTY_DOMAIN
    summary_status: str = SUMMARY_EMPTY
    source_pending_components: tuple[str, ...] = ()
    status: str = TOPIC_ERROR

    def __post_init__(self) -> None:
        if self.status not in TOPIC_STATUSES:
            raise TopicError(f"{self.topic_id}: trạng thái chủ đề lạ {self.status!r}")
        if self.interpretation_status not in comp.INTERPRETATION_STATUSES:
            raise TopicError(f"{self.topic_id}: interpretation status lạ")
        if self.bazi_cross_check_status not in BAZI_SLOT_STATUSES:
            raise TopicError(f"{self.topic_id}: trạng thái đối chiếu Bát Tự lạ")
        if self.summary_status not in SUMMARY_STATUSES:
            raise TopicError(f"{self.topic_id}: trạng thái tóm tắt lạ")
        missing = [d for d in self.required_dependencies if d not in self.resolved_dependencies]
        if missing and self.status != TOPIC_ERROR:
            raise TopicError(
                f"{self.topic_id}: thiếu phụ thuộc {missing} mà trạng thái không phải ERROR — §30"
            )

    def to_dict(self) -> dict:
        return {
            "topicId": self.topic_id,
            "requiredDependencies": list(self.required_dependencies),
            "resolvedDependencies": list(self.resolved_dependencies),
            "technicalComplete": self.technical_complete,
            "interpretationStatus": self.interpretation_status,
            "baziCrossCheckStatus": self.bazi_cross_check_status,
            "summaryStatus": self.summary_status,
            "sourcePendingComponents": list(self.source_pending_components),
            "status": self.status,
        }


@dataclass(frozen=True)
class TopicComposition:
    """One built topic: its read model, its rendered subsection, its status and its conclusion.

    ``legacy_claim_ids`` maps each claim this topic adopted back to the claim id Phase 3D admitted.
    Phase 4B had to *carry* that map because the catalogue could not answer: a claim was re-issued
    once per adopting section and the reverse hop kept only the first adopter, so a topic reading
    ``semantic_to_legacy`` backwards got an answer belonging to whichever section adopted it first
    and silently wrong for everyone else. The bug that produced was invisible — every topic's
    summary quietly came out empty, which reads exactly like a chart with nothing to summarise.

    Phase 4C §3 fixed that at the source: one claim now has one id, and adoption is a many-to-many
    relation. The map is still published here because an audit artefact wants it, but it is now
    *read from* :meth:`fate_reader.composition.SemanticClaimCatalogue.legacy_for` rather than
    threaded through the build to work around it.
    """

    slot: cr.TopicSlot
    reading_context: TopicReadingContext
    subsection: comp.Subsection
    status: TopicSectionStatus
    conclusion: TopicConclusion | None = None
    blocked_assertions: tuple[str, ...] = ()
    legacy_claim_ids: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "topic": self.slot.to_dict(),
            "readingContext": self.reading_context.to_dict(),
            "subsection": self.subsection.to_dict(),
            "status": self.status.to_dict(),
            "conclusion": self.conclusion.to_dict() if self.conclusion else None,
            "blockedAssertions": list(self.blocked_assertions),
            "legacyClaimIds": dict(sorted(self.legacy_claim_ids.items())),
        }


# --- Reading the relevance set, and nothing but the relevance set --------------------------------


def _relevance_set_id(relevance_set: rel.SectionRelevanceSet) -> str:
    """A stable handle for the exact selection this topic read.

    Both halves matter: the section id says *which* selection, the registry hash says *which
    version of the rules* made it. A handle carrying only the first would still look correct after
    the dependency registry changed underneath it, which is the one thing an audit reference must
    not do.
    """
    return f"{relevance_set.section_id}@{relevance_set.registry_hash}"


def _palace_id(subject_ref: str) -> str:
    """The palace a relevance record is about, read out of the subject reference Phase 3D wrote.

    ``NATAL|NATAL:Đinh Mão|QUAN_LOC@THIN#self_palace`` → ``QUAN_LOC``. Parsing rather than
    recomputing is deliberate: the alternative is asking the chart which palace this is, and that is
    a second palace resolver, which §5 forbids in as many words.
    """
    tail = subject_ref.rsplit("|", 1)[-1]
    return tail.split("@", 1)[0]


def _palaces_by_role(relevance_set: rel.SectionRelevanceSet) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Which palaces Phase 3D treated as primary for this topic, and which as support.

    Read from the records rather than from ``SECTION_DEPENDENCIES.primary_palaces`` because the two
    can legitimately differ: ``than_role`` puts Thân's palace into the primary bucket, and which
    cung that is depends on the chart. The records are where that decision actually landed.
    """
    primary: dict[str, None] = {}
    supporting: dict[str, None] = {}
    for record in relevance_set.records:
        if record.relevance_type == rel.DIAGNOSTIC:
            continue
        if "|" not in record.subject_ref:
            continue
        palace_id = _palace_id(record.subject_ref)
        if not palace_id or palace_id.startswith("bazi"):
            continue
        if record.relevance_type == rel.PRIMARY:
            primary.setdefault(palace_id, None)
        else:
            supporting.setdefault(palace_id, None)
    for palace_id in primary:
        supporting.pop(palace_id, None)
    return tuple(primary), tuple(supporting)


def _tier_of(claim: fr_claims.ApprovedClaim, relevance_set: rel.SectionRelevanceSet) -> str:
    """The best relevance tier any record carrying this claim's facts was given.

    §9 puts the ordering in the engine's hands — "LLM không được quyết định fact nào quan trọng" —
    and this is where the engine exercises it. A claim whose facts appear under two records takes
    the stronger tier, because a fact that is primary somewhere in the topic is primary to the
    topic.
    """
    facts = set(claim.fact_ids)
    best = ""
    best_rank = len(rel.RELEVANCE_ORDER) + 1
    for record in relevance_set.records:
        if record.relevance_type == rel.DIAGNOSTIC:
            continue
        if not facts & set(record.fact_ids):
            continue
        rank = rel.RELEVANCE_ORDER[record.relevance_type]
        if rank < best_rank:
            best_rank, best = rank, record.relevance_type
    return best


def _ordered_claims(ctx: comp.CompositionContext, relevance_set: rel.SectionRelevanceSet
                    ) -> list[tuple[str, fr_claims.ApprovedClaim, str]]:
    """The topic's admitted claims, in §9's order, each with its legacy id and its tier.

    The legacy id comes from :meth:`fate_reader.composition.SemanticClaimCatalogue.legacy_for`,
    which since Phase 4C §3 answers correctly for every adopter rather than for the first one.
    """
    out: list[tuple[str, fr_claims.ApprovedClaim, str]] = []
    for claim in ctx.claims_for(relevance_set):
        out.append((ctx.catalogue.legacy_for(claim.claim_id), claim,
                    _tier_of(claim, relevance_set)))
    out.sort(key=lambda triple: (
        rel.RELEVANCE_ORDER.get(triple[2], len(rel.RELEVANCE_ORDER) + 1),
        triple[1].kind, triple[1].text_vi, triple[1].claim_id,
    ))
    return out


def _core_claim_ids(ctx: comp.CompositionContext) -> set[str]:
    """The legacy claim ids Section 3 publishes — §27's yardstick, kept for audit and tests.

    Computed from the relevance sets rather than from a built Section 3, so nothing has to wait for
    another section to exist and the two cannot disagree about what Section 3 contains. It is not
    used to *remove* anything from a topic: see :data:`NARRATIVE_TIERS_BY_TOPIC` for why one
    narrowing is enough.
    """
    ids: set[str] = set()
    for section_id in (rel.SECTION_CORE_MENH, rel.SECTION_CORE_THAN, rel.SECTION_CORE_PHUC):
        try:
            ids.update(ctx.relevance(section_id).allowed_claim_ids)
        except comp.CompositionError:
            continue
    return ids


# --- §24/§25: the mandatory Bát Tự slot ----------------------------------------------------------


def _cross_check(slot: cr.TopicSlot, relevance_set: rel.SectionRelevanceSet
                 ) -> tuple[comp.BaziCrossCheck, str]:
    """The slot every topic must carry, filled only from Phase 3D's own selection.

    The facts come from ``relevance_set.bazi_records`` and from nowhere else, so a topic cannot
    widen what Bát Tự it quotes and cannot recalculate any of it (§24). With
    :data:`fate_reader.composition.CROSS_SYSTEM_RULES` empty the verdict is always
    ``NO_DIRECT_CORRESPONDENCE`` — :class:`fate_reader.composition.BaziCrossCheck` refuses any other
    verdict without a named rule, so "cannot become SUPPORTS without a rule" is a property of the
    type rather than of this function's good behaviour.

    A topic whose dependency declares no Bát Tự domain gets the empty-domain rendering §25 asks for,
    which **counts as complete**. Inventing a correspondence for HEALTH or RELATIONSHIP is precisely
    what the registry's deliberate silence is protecting against.
    """
    records = tuple(sorted(relevance_set.bazi_records, key=lambda r: r.order_key))
    if not records:
        return (
            comp.BaziCrossCheck(
                subsection=slot.number,
                verdict=comp.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE,
                bazi_fact_ids=(),
                bazi_lines_vi=(),
                rule_id="",
                note_vi=EMPTY_BAZI_NOTE_VI,
            ),
            BAZI_SLOT_EMPTY_DOMAIN,
        )
    fact_ids: list[str] = []
    lines: list[str] = []
    for record in records:
        subject = record.subject_ref.split(":", 1)[-1]
        lines.append(f"Dữ kiện Bát Tự được chọn cho chủ đề này: {subject}.")
        for fact_id in record.fact_ids:
            if fact_id not in fact_ids:
                fact_ids.append(fact_id)
    return (
        comp.BaziCrossCheck(
            subsection=slot.number,
            verdict=comp.CROSS_CHECK_NO_DIRECT_CORRESPONDENCE,
            bazi_fact_ids=tuple(fact_ids),
            bazi_lines_vi=tuple(lines),
            rule_id="",
            note_vi=PARALLEL_BAZI_NOTE_VI,
        ),
        BAZI_SLOT_SELECTED,
    )


# --- §23: no qualification through topic prose ---------------------------------------------------


def assert_no_qualification(topic_id: str, lines) -> None:
    """§23 — a topic narrative may not carry the qualification adjectives Phase 3B has no rule for.

    Checked over the topic's *own* prose only: the claim texts are engine-authored and already gated
    upstream, and re-checking them here would move the gate to the wrong place while making a
    legitimate claim wording able to fail a topic.
    """
    for line in lines:
        found = comp.qualification_violations(line)
        if found:
            raise TopicError(
                f"{topic_id}: văn chủ đề mang chữ định phẩm {found} — §23 cấm đi vòng qua hạ tầng "
                f"định phẩm của Phase 3B"
            )


# --- Building one topic ---------------------------------------------------------------------------


def _facets_checked(context_set: pc.NatalPalaceContextSet, palace_ids) -> dict:
    """§5/§37 — every facet of every palace this topic reads, with what the check found."""
    out: dict[str, str] = {}
    for palace_id in palace_ids:
        context = context_set.contexts_by_palace_id.get(palace_id)
        if context is None:
            continue
        for name in REQUIRED_FACETS:
            out[f"{palace_id}.{name}"] = context.facet(name).status
    return out


def _palace_context_refs(context_set: pc.NatalPalaceContextSet, palace_ids) -> tuple[str, ...]:
    """Context ids, not palace names — §5's single formula is a single object per palace."""
    refs: list[str] = []
    for palace_id in palace_ids:
        context = context_set.contexts_by_palace_id.get(palace_id)
        if context is not None and context.context_id not in refs:
            refs.append(context.context_id)
    return tuple(refs)


def _interpretation_claims_for(ctx: comp.CompositionContext,
                               topic_id: str) -> list[fr_claims.ApprovedClaim]:
    """The licensed interpretation claims this topic may carry, from the chart's own claim set.

    Two conditions, and both are needed. The rule must declare this topic (§18 — a rule states which
    topics its proposition supports, and a topic never helps itself to a rule that did not name it),
    and the claim must be one the claim set actually built, so a rule that fires in the registry but
    produced no claim cannot become a sentence here.

    Returns ``[]`` for every topic in a ruleset with no licensed rules, which is the state the whole
    product was in before this existed and the state it must degrade back to cleanly.
    """
    wanted = {f.rule_id for f in interpretation.firings_for_topic(ctx.chart, topic_id)}
    if not wanted:
        return []
    out: list[fr_claims.ApprovedClaim] = []
    for claim in ctx.catalogue.by_semantic_id.values():
        if getattr(claim, "rule_id", "") in wanted and claim.kind == fr_claims.KIND_INTERPRETATION:
            out.append(claim)
    return sorted(out, key=lambda c: c.rule_id)


def _product_claims_for(ctx: comp.CompositionContext,
                        topic_id: str) -> list[fr_claims.ApprovedClaim]:
    """The product interpretation claims this topic may carry.

    The same two conditions as :func:`_interpretation_claims_for`, with one difference that matters:
    a topic's product firings include **modifiers** admitted through the firing they modify
    (:func:`product_interpretation.firings_for_topic`), so a brightness or Triệt reading reaches the
    reader attached to the tendency it qualifies rather than as a free-standing remark about the
    chart's machinery.

    Matching is on ``(rule_id, fact_ids)`` rather than on ``rule_id`` alone, because one product rule
    legitimately fires several times on one chart — ``PR_TRIET_v1`` sits on two palaces, and
    ``PR_BRIGHTNESS_STRONG_v1`` on two stars. Keying on the rule alone would admit a Triệt reading
    scoped to Phúc Đức into a topic that only Điền Trạch's Triệt was relevant to.
    """
    firings = product_interpretation.firings_for_topic(ctx.chart, topic_id)
    if not firings:
        return []
    wanted = {(f.rule_id, tuple(sorted(f.fact_ids))) for f in firings}
    out: list[fr_claims.ApprovedClaim] = []
    for claim in ctx.catalogue.by_semantic_id.values():
        if claim.kind != fr_claims.KIND_PRODUCT_INTERPRETATION:
            continue
        key = (getattr(claim, "rule_id", ""), tuple(sorted(claim.fact_ids)))
        if key in wanted:
            out.append(claim)
    return sorted(out, key=lambda c: (product_interpretation.reading_order(c.rule_id),
                                      c.rule_id, c.claim_id))


def build_topic(ctx: comp.CompositionContext, slot: cr.TopicSlot,
                context_set: pc.NatalPalaceContextSet) -> TopicComposition:
    """One topic, composed. No model is called and no astrology is computed."""
    relevance_set = ctx.relevance(slot.relevance_section_id)
    definition = rel.SECTION_DEPENDENCIES[slot.relevance_section_id]
    primary_palaces, supporting_palaces = _palaces_by_role(relevance_set)

    # §30 — a missing primary palace is the one failure that makes a topic unusable. It is checked
    # against the resolved contexts, not against the declaration, because a declaration that names a
    # palace no context exists for is exactly the case this is meant to catch.
    resolved = tuple(p for p in (*primary_palaces, *supporting_palaces)
                     if p in context_set.contexts_by_palace_id)
    required = tuple(dict.fromkeys(primary_palaces))
    missing_primary = [p for p in required if p not in context_set.contexts_by_palace_id]
    topic_error = bool(missing_primary) or not required

    pairs = _ordered_claims(ctx, relevance_set)
    adopter = comp._section_role(SECTION_ID, slot.number, comp.LAYER_TECHNICAL)  # noqa: SLF001
    migrated: list[fr_claims.ApprovedClaim] = []
    tiers: dict[str, str] = {}
    legacy_of: dict[str, str] = {}
    for legacy_id, claim, tier in pairs:
        adopted = comp.adopt(ctx.catalogue, claim, adopter=adopter)
        migrated.append(adopted)
        tiers[adopted.claim_id] = tier
        legacy_of[adopted.claim_id] = legacy_id

    narrative_tiers = NARRATIVE_TIERS_BY_TOPIC.get(slot.topic_id, NARRATIVE_TIERS)
    narrated = [c for c in migrated if tiers.get(c.claim_id) in narrative_tiers]

    withheld = len(migrated) - len(narrated)

    # §19 — the licensed interpretation this topic may carry, if the ruleset has any for it. It is
    # adopted into layer B and never into layer A: an interpretation is not a datum, and
    # ``claims.LAYER_ALLOWED_CLASSES`` refuses it there. The topic "lights up" from claims rather
    # than from hard-coded prose, so a topic with no licensed rule stays exactly as it was.
    interp_adopter = comp._section_role(  # noqa: SLF001
        SECTION_ID, slot.number, comp.LAYER_INTERPRETATION)
    interp_claims: list[fr_claims.ApprovedClaim] = []
    for claim in _interpretation_claims_for(ctx, slot.topic_id):
        interp_claims.append(comp.adopt(ctx.catalogue, claim, adopter=interp_adopter))
    # The product policy's own claims, adopted into the same layer and by the same route. They are
    # kept as a separate list only so the composition can report the two authorities apart; nothing
    # downstream treats them differently, because both are CLASS_INTERPRETATION and layer B is what
    # decides who may carry them.
    product_claims: list[fr_claims.ApprovedClaim] = []
    for claim in _product_claims_for(ctx, slot.topic_id):
        product_claims.append(comp.adopt(ctx.catalogue, claim, adopter=interp_adopter))

    layer_b_claims = interp_claims + product_claims

    interpretation_lines: list[str] = [FOCUS_VI[slot.topic_id]]
    if slot.topic_id == cr.TOPIC_PERSONALITY:
        interpretation_lines.append(CROSS_REFERENCE_VI)
    if withheld:
        interpretation_lines.append(CONTEXTUAL_NOTE_VI.format(count=withheld))
    interpretation_lines.extend(c.text_vi for c in layer_b_claims)

    interpretation_status = (comp.INTERPRETATION_SOURCED if layer_b_claims
                             else comp.INTERPRETATION_FACT_ONLY)

    cross_check, bazi_status = _cross_check(slot, relevance_set)

    # §3 — section-specific adoption membership decides what this topic may summarise: a claim this
    # topic adopted, whose legacy id Phase 3D admitted to the summary subset. Both halves are
    # required, and neither is a fallback.
    summary_allowed = set(relevance_set.summary_allowed_claim_ids)
    summary_claims = [
        claim for claim in migrated
        if ctx.catalogue.is_adopted_by(claim.claim_id, adopter)
        and ctx.catalogue.legacy_for(claim.claim_id) in summary_allowed
    ]
    summary = comp.plain_summary(slot.number, summary_claims,
                                 technical_chars=sum(len(c.text_vi) for c in narrated))
    summary_status = SUMMARY_FROM_CLAIMS if summary_claims else SUMMARY_EMPTY

    assert_no_qualification(
        slot.topic_id,
        (*interpretation_lines, cross_check.note_vi, summary.text_vi),
    )

    subsection = comp.Subsection(
        number=slot.number,
        title_vi=slot.title_vi,
        technical_claim_ids=tuple(c.claim_id for c in migrated),
        technical_lines_vi=tuple(c.text_vi for c in narrated),
        interpretation_claim_ids=tuple(c.claim_id for c in layer_b_claims),
        interpretation_status=interpretation_status,
        interpretation_lines_vi=tuple(interpretation_lines),
        cross_check=cross_check,
        summary=summary,
        facets_checked=_facets_checked(context_set, (*primary_palaces, *supporting_palaces)),
    )

    pending = tuple(relevance_set.completeness_detail)
    if topic_error:
        status_value = TOPIC_ERROR
    elif pending:
        status_value = TOPIC_COMPLETE_WITH_SOURCE_PENDING
    elif comp.INTERPRETATION_RULES.get(slot.topic_id):
        status_value = TOPIC_COMPLETE
    else:
        status_value = TOPIC_COMPLETE_FACT_ONLY

    status = TopicSectionStatus(
        topic_id=slot.topic_id,
        required_dependencies=required,
        resolved_dependencies=tuple(dict.fromkeys(resolved)),
        technical_complete=bool(migrated) and not topic_error,
        interpretation_status=interpretation_status,
        bazi_cross_check_status=bazi_status,
        summary_status=summary_status,
        source_pending_components=pending,
        status=status_value,
    )

    reading_context = TopicReadingContext(
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        topic_id=slot.topic_id,
        relevance_set_id=_relevance_set_id(relevance_set),
        primary_palace_context_refs=_palace_context_refs(context_set, primary_palaces),
        supporting_palace_context_refs=_palace_context_refs(context_set, supporting_palaces),
        foundation_fact_refs=tuple(
            fact_id
            for record in relevance_set.records
            if record.rule_id == rel.RULE_FOUNDATION_FACET
            for fact_id in record.fact_ids
        ),
        ontology_concept_refs=tuple(dict.fromkeys(
            claim.concept_id for claim in migrated if claim.concept_id)),
        technical_claim_ids=tuple(c.claim_id for c in migrated),
        interpretation_claim_ids=tuple(c.claim_id for c in layer_b_claims),
        bazi_relevance_refs=tuple(r.relevance_id for r in relevance_set.bazi_records),
        completeness=relevance_set.completeness,
    )

    # §11 — with no licensed interpretation there is nothing to conclude, and an empty conclusion
    # object would only be a schema waiting to be filled. It is built when, and only when, an
    # interpretation claim exists to carry it.
    conclusion = None

    blocked = (*BLOCKED_EVERY_TOPIC, *BLOCKED_BY_TOPIC.get(slot.topic_id, ()))
    if bazi_status == BAZI_SLOT_EMPTY_DOMAIN:
        blocked = (*blocked, f"BAZI_DOMAIN_EMPTY_KEPT_EMPTY:{slot.topic_id}")
    if definition.undefined_bazi_note:
        blocked = (*blocked, f"BAZI_DOMAIN_UNDEFINED_BY_REGISTRY:{slot.topic_id}")

    return TopicComposition(
        slot=slot,
        reading_context=reading_context,
        subsection=subsection,
        status=status,
        conclusion=conclusion,
        blocked_assertions=blocked,
        legacy_claim_ids=dict(legacy_of),
    )


# --- Building the section --------------------------------------------------------------------------


def build_topics(ctx: comp.CompositionContext, *, requested_topics=None) -> list[TopicComposition]:
    """All ten topics, in the server's order. ``requested_topics`` may ask; it cannot decide (§3)."""
    order = ctx.definition.assert_client_topics(requested_topics)
    context_set, _ontology = e2.natal_reading_model_v2(ctx.chart, ctx.snapshot.semantic_snapshot_id)
    return [
        build_topic(ctx, ctx.definition.topic(topic_id), context_set)
        for topic_id in order
    ]


def build(ctx: comp.CompositionContext, *, requested_topics=None) -> comp.ReportSection:
    """§1 — the TOPICS section of ``NEW_FRAMEWORK_V1``.

    Đại vận, lưu niên and the final period synthesis are **not** built here and no ``PeriodRef`` is
    read or written (§35). Phase 4B topic readings are natal/core; the time layers are Phase 4C's,
    and a topic that quietly reached for a decade would be the migration this phase said it was not
    doing.
    """
    topics = build_topics(ctx, requested_topics=requested_topics)

    technical: list[str] = []
    summary_ids: list[str] = []
    pending: list[str] = []
    blocked: list[str] = []
    completeness = rel.COMPLETE

    for topic in topics:
        technical.extend(topic.subsection.technical_claim_ids)
        if topic.subsection.summary is not None:
            summary_ids.extend(topic.subsection.summary.claim_ids)
        pending.extend(topic.status.source_pending_components)
        blocked.extend(topic.blocked_assertions)
        state = ctx.relevance(topic.slot.relevance_section_id).completeness
        if rel.COMPLETENESS_STATES.index(state) > rel.COMPLETENESS_STATES.index(completeness):
            completeness = state
        if topic.status.status == TOPIC_ERROR:
            completeness = rel.ERROR

    return comp.ReportSection(
        section_id=SECTION_ID,
        title_vi=SECTION_TITLE_VI,
        semantic_snapshot_id=ctx.snapshot.semantic_snapshot_id,
        provenance_hash=ctx.snapshot.provenance_hash,
        relevance_set_id="+".join(t.slot.relevance_section_id for t in topics),
        technical_claim_ids=tuple(dict.fromkeys(technical)),
        interpretation_claim_ids=(),
        bazi_cross_check=topics[0].subsection.cross_check if topics else None,
        summary_claim_ids=tuple(dict.fromkeys(summary_ids)),
        completeness=completeness,
        source_status=comp.source_status_for_completeness(completeness),
        subsections=tuple(topic.subsection for topic in topics),
        synthesis=None,
        blocked_assertions=tuple(dict.fromkeys(blocked)),
        source_pending_components=tuple(sorted(set(pending))),
    )


def topic_manifest(ctx: comp.CompositionContext, *, requested_topics=None) -> dict:
    """The §6/§30 read models as data, for the audit appendix and the package tool."""
    topics = build_topics(ctx, requested_topics=requested_topics)
    return {
        "compositionVersion": ctx.definition.version,
        "topicIds": list(ctx.definition.topic_ids),
        "topics": [topic.to_dict() for topic in topics],
    }
