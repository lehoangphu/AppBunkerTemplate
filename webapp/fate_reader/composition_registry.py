"""Phase 4A §2 / Phase 4B §3 — the report's section list, owned by the server and versioned as data.

Why this is a *leaf* module
---------------------------

It imports nothing from :mod:`fate_reader`, on purpose. The composition version has to participate
in ``report_build_id`` (§26, §33), which is computed in :mod:`fate_reader.snapshot`; and the section
builders that consume this registry import ``snapshot``, ``claims`` and ``relevance``. Putting the
registry in the same module as the builders would therefore make ``snapshot`` import a module that
imports ``snapshot``. Keeping the *data* here and the *behaviour* in :mod:`fate_reader.composition`
lets both sides import it directly, with no lazy-import trick and no cycle to reason about.

What the client may decide
--------------------------

Nothing. §2 is explicit: the client does not choose which sections a report has. It asks for a
composition **version**, and the server answers with the section list that version means. So a
request that omits a required section does not produce a shorter report — it produces
:class:`CompositionError`, because a report missing SECTION 3 is not a report with three sections,
it is a broken build that must not be published.

Phase 4A migrates four sections. The rest are declared as ``FUTURE`` so that "not migrated yet" is a
recorded state with a phase attached, rather than an absence somebody has to infer from a missing
key — that inference is exactly how a half-migrated report ships looking complete.

Phase 4B fills the TOPICS slot
------------------------------

The ten topic readings move onto the claim-first pipeline, and §3 says the *server* owns their
structure: a client may not drop a required topic, duplicate one, reorder the semantic structure or
inject one of its own. So the topics are declared here as data too — :data:`TOPIC_SLOTS` — for the
same reason the sections are, and with the same consequence: the list participates in
:func:`registry_hash`, therefore in ``report_build_id`` (Phase 4B §31), so a topic that is added,
removed or reordered moves the build id and nothing else.

Deliberately *not* here: which palaces a topic reads. That is Phase 3D's
:data:`fate_reader.relevance.SECTION_DEPENDENCIES`, and Phase 4B §4 is explicit that there must not
be a second dependency registry. A :class:`TopicSlot` therefore names a relevance section id and
stops — the palace framework is read through that id, never restated beside it.

Phase 4C fills the last three, and empties ``FUTURE``
-----------------------------------------------------

Tổng hợp nguyên cục, đại vận and lưu niên become slots 6, 7 and 8, all ``REQUIRED``. Phase 4C §26
asks for that in as many words — "no FUTURE section remains in NEW_FRAMEWORK composition" — and the
reason is the same one that made ``FUTURE`` worth declaring in Phase 4A. While a slot was future,
"this report is complete" meant "complete for the sections that exist", which is a sentence nobody
can act on. With the list closed it means what it says, and :class:`ReportCompositionStatus` can be
believed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

#: The identity of this registry. ``COMPOSITION_VERSION`` moving is what makes ``report_build_id``
#: move while ``semantic_snapshot_id`` stands still (§26).
COMPOSITION_ID = "FR_REPORT_COMPOSITION"
COMPOSITION_VERSION = "4.0"

#: The composition version string carried in the snapshot identity. Phase 3C shipped ``v1.0``
#: (the old prose pipeline); Phase 4A is ``v2.0``, Phase 4B ``v3.0`` and Phase 4C ``v4.0``. They are
#: deliberately the same shape, so the only thing a diff of two report builds shows is that the
#: composition changed.
COMPOSITION_VERSION_ID = f"{COMPOSITION_ID}_v{COMPOSITION_VERSION}"

NARRATIVE_POLICY_VERSION = "FR_NARRATIVE_POLICY_v4.0"
#: S2.8 bumps this to ``v4.0``. The claim renderer's contract changed: a presentation layer now
#: declares which *claim classes* it may carry, and layer A carries fact-class claims only. No
#: astrology fact and no source moved, so ``semantic_snapshot_id`` and ``provenance_hash`` must
#: stand still while ``report_build_id`` moves — this constant is the designed way to say that.
RENDERER_VERSION = "FR_CLAIM_RENDERER_v4.0"

# --- §21 presentation policy --------------------------------------------------------------------
#
# The presentation pass separates two things that used to be welded together: *what* a subsection
# asserts, and *how much scaffolding is reprinted around it*. Only the second is declared here, and
# it is declared as data on purpose — the audit reads this vocabulary rather than hard-coding its
# own copy, so a marker cannot be excluded from the repetition detector without appearing in the
# published policy first.
#
# Nothing in this block can reach a semantic identity. ``report_build_id`` moves because
# ``RENDERER_VERSION`` moved; ``semantic_snapshot_id`` and ``provenance_hash`` cannot see any of it.

PRESENTATION_POLICY_ID = "FR_REPORT_PRESENTATION"
PRESENTATION_VERSION = "1.0"
PRESENTATION_POLICY_VERSION_ID = f"{PRESENTATION_POLICY_ID}_v{PRESENTATION_VERSION}"

#: The four layer headings, as the reader meets them per subsection. Short by policy: the long form
#: is explained once in the legend, not reprinted under every subsection (§21 USA-01).
PRESENTATION_HEAD_TECHNICAL = "A · Dữ kiện"
PRESENTATION_HEAD_INTERPRETATION = "B · Luận giải"
PRESENTATION_HEAD_BAZI = "C · Bát Tự"
PRESENTATION_HEAD_SUMMARY = "D · Tóm tắt"

#: Layer B when no sourced doctrine licenses an interpretation, and layer C when no cross-system
#: rule licenses a correspondence. Both states are *stated*, never hidden — they are simply stated
#: once in the legend and marked compactly here (§21 USA-04, and §23's "concise convention").
PRESENTATION_MARK_FACT_ONLY = " — chỉ dữ kiện"
PRESENTATION_MARK_SOURCED = " — có nguồn"
PRESENTATION_MARK_NO_CORRESPONDENCE = " — chưa có đối chiếu được cấp phép"

#: §22 — a subsection whose technical layer is a single short line cannot be *simplified* by
#: restating it, so the plain summary refers back to layer A instead. One declared sentence, so a
#: reader meets the same convention everywhere it applies.
PRESENTATION_SUMMARY_REFER_BACK = "Tóm lại: xem dữ kiện ở lớp A."

#: The closed set of lines the renderer is allowed to repeat under every subsection. It is closed,
#: small, and published, and the repetition audit asserts both properties: an exclusion list that
#: can grow silently is not a policy, it is a way to stop measuring.
PRESENTATION_MARKERS_VI = (
    PRESENTATION_HEAD_TECHNICAL,
    PRESENTATION_HEAD_INTERPRETATION + PRESENTATION_MARK_FACT_ONLY,
    PRESENTATION_HEAD_INTERPRETATION + PRESENTATION_MARK_SOURCED,
    PRESENTATION_HEAD_BAZI,
    PRESENTATION_HEAD_BAZI + PRESENTATION_MARK_NO_CORRESPONDENCE,
    PRESENTATION_HEAD_SUMMARY,
    PRESENTATION_SUMMARY_REFER_BACK,
)

#: How many distinct markers the policy may declare. The audit checks this, so widening the
#: exclusion means changing a published ceiling rather than quietly appending a string.
PRESENTATION_MARKER_CEILING = 8

#: The legend, printed exactly once per document, carrying the explanatory copy that used to be
#: repeated under all forty subsections. It is the whole of USA-01's fix: the text still ships, and
#: a reader still meets it — once, where it belongs, instead of forty times where it does not.
PRESENTATION_LEGEND_VI = (
    "Cách đọc báo cáo — mỗi mục con được trình bày theo bốn lớp cố định:",
    f"{PRESENTATION_HEAD_TECHNICAL} — dữ kiện và phân tích kỹ thuật do engine tính ra.",
    f"{PRESENTATION_HEAD_INTERPRETATION} — luận giải Tử Vi. "
    f"\"{PRESENTATION_MARK_FACT_ONLY.strip(' —')}\" nghĩa là bộ quy tắc hiện chưa có quy tắc luận "
    "giải đủ nguồn cho mục đó, nên mục đó chỉ công bố dữ kiện kỹ thuật và không đưa ra nhận định "
    "hay dự đoán sự kiện.",
    f"{PRESENTATION_HEAD_BAZI} — đối chiếu Bát Tự. "
    f"\"{PRESENTATION_MARK_NO_CORRESPONDENCE.strip(' —')}\" nghĩa là NO_DIRECT_CORRESPONDENCE: hai "
    "hệ được trình bày song song, bộ quy tắc hiện chưa có quy tắc đủ nguồn để hợp nhất chúng thành "
    "một kết luận chung. Mọi mục vẫn giữ nguyên ô đối chiếu và kết luận của nó trong dữ liệu.",
    f"{PRESENTATION_HEAD_SUMMARY} — tóm tắt dễ hiểu, chỉ diễn đạt lại các dữ kiện đã nêu ở lớp A; "
    "chi tiết kỹ thuật nằm ở lớp A chứ không được nhắc lại đầy đủ.",
    "Hai hệ dùng hai cách tính tuổi khác nhau nên mốc bắt đầu không trùng nhau; phần năm chồng nhau "
    "chỉ là chồng lấn thời gian, chưa phải là hai hệ nói cùng một điều.",
    "Các cách cục nguyên cục không được ghép với tứ hóa đại vận để tạo thành cách mới; hai lớp "
    "được trình bày tách nhau.",
    "Một dữ kiện có thể được nhiều mục cùng dùng; đó là cùng một claim được nhiều mục viện dẫn, "
    "không phải hai khẳng định khác nhau.",
)


#: Framework name for the new pipeline, so old and new can be generated side by side (§27).
FRAMEWORK_NEW = "NEW_FRAMEWORK_V1"
FRAMEWORK_OLD = "OLD_REPORT"
FRAMEWORKS = (FRAMEWORK_OLD, FRAMEWORK_NEW)

# --- Section states ---------------------------------------------------------------------------

#: Migrated in this phase and required for the report to be complete.
STATE_REQUIRED = "REQUIRED"
#: Migrated and allowed to be absent (nothing is optional in Phase 4A; the state exists so that
#: "optional" is a declared decision rather than a gap in the required list).
STATE_OPTIONAL = "OPTIONAL"
#: Declared, not migrated. Phase 4B/4C owns it. It is *not* part of this composition.
STATE_FUTURE = "FUTURE"

STATES = (STATE_REQUIRED, STATE_OPTIONAL, STATE_FUTURE)


class CompositionError(ValueError):
    """A composition that is not well formed, or a client trying to choose its own sections."""


@dataclass(frozen=True)
class SectionSlot:
    """One slot in the report: which section, in what order, migrated or not."""

    section_id: str
    order: int
    state: str
    title_vi: str
    #: The :mod:`fate_reader.relevance` section ids this slot composes from. A slot may cover more
    #: than one relevance section — FOUNDATION covers the four foundation facets, CORE covers the
    #: three palaces — because relevance is per *dependency*, and a report section is per *reader*.
    relevance_section_ids: tuple[str, ...] = ()
    #: Which phase migrates it, for the ones that are not migrated yet.
    phase: str = "4A"
    note_vi: str = ""

    def __post_init__(self) -> None:
        if self.state not in STATES:
            raise CompositionError(f"{self.section_id}: state {self.state!r} chưa khai")
        if self.state in (STATE_REQUIRED, STATE_OPTIONAL) and not self.relevance_section_ids:
            raise CompositionError(
                f"{self.section_id}: đã migrate mà không khai relevance section nào — "
                f"§3 buộc mọi section phải dựng từ SectionRelevanceSet"
            )
        if self.state is STATE_FUTURE and self.relevance_section_ids:
            # A future slot that already names its relevance sections reads as migrated to anything
            # walking the registry, which is the "looks complete" failure §25 exists to prevent.
            raise CompositionError(
                f"{self.section_id}: slot FUTURE không được khai relevance section"
            )

    def to_dict(self) -> dict:
        return {
            "sectionId": self.section_id,
            "order": self.order,
            "state": self.state,
            "titleVi": self.title_vi,
            "relevanceSectionIds": list(self.relevance_section_ids),
            "phase": self.phase,
            "noteVi": self.note_vi,
        }


# --- Phase 4B §3: the topic list, also owned by the server ---------------------------------------

TOPIC_PERSONALITY = "PERSONALITY"
TOPIC_CAREER = "CAREER"
TOPIC_FINANCE = "FINANCE"
TOPIC_RELATIONSHIP = "RELATIONSHIP"
TOPIC_FAMILY = "FAMILY"
TOPIC_CHILDREN = "CHILDREN"
TOPIC_SOCIAL = "SOCIAL"
TOPIC_PROPERTY = "PROPERTY"
TOPIC_HEALTH = "HEALTH"
TOPIC_INNER_LIFE = "INNER_LIFE"


class TopicError(CompositionError):
    """A topic list that is not well formed, or a client trying to choose its own topics."""


@dataclass(frozen=True)
class TopicSlot:
    """One topic in the report — its stable id, its place, and the relevance section it reads.

    ``topic_id`` is the stable identity §3 asks for and ``title_vi`` is not: the heading is display
    copy and may be rewritten, while the id is what a claim's section role, a
    :class:`~fate_reader.topics.TopicSectionStatus` and an audit trail are keyed on. Renaming a
    heading must therefore never renumber anything, which is only true while the two are separate
    fields.

    ``relevance_section_id`` is a *reference*, and that is the whole of §4. The palaces this topic
    reads live in Phase 3D's dependency registry under that id; restating them here would create the
    second registry §4 forbids, and the two would drift the first time one was edited alone.
    """

    topic_id: str
    order: int
    number: str
    title_vi: str
    relevance_section_id: str
    note_vi: str = ""

    def __post_init__(self) -> None:
        if not self.topic_id:
            raise TopicError("topic không có id")
        if not self.relevance_section_id:
            raise TopicError(
                f"{self.topic_id}: topic không khai relevance section — §4 buộc chủ đề phải đọc "
                f"phụ thuộc từ registry Phase 3D, không tự khai cung"
            )
        if not self.number:
            raise TopicError(f"{self.topic_id}: topic không có số mục")

    def to_dict(self) -> dict:
        return {
            "topicId": self.topic_id,
            "order": self.order,
            "number": self.number,
            "titleVi": self.title_vi,
            "relevanceSectionId": self.relevance_section_id,
            "noteVi": self.note_vi,
        }


#: §1 — the ten topics Phase 4B migrates, in the order the brief lists them. Đại vận, lưu niên and
#: the final period synthesis are **not** here; they stay ``FUTURE`` slots owned by Phase 4C.
TOPIC_SLOTS: tuple[TopicSlot, ...] = (
    TopicSlot(TOPIC_PERSONALITY, 1, "5.1", "Tính cách & năng lực", "TOPIC_PERSONALITY"),
    TopicSlot(TOPIC_CAREER, 2, "5.2", "Sự nghiệp", "TOPIC_CAREER"),
    TopicSlot(TOPIC_FINANCE, 3, "5.3", "Tài chính", "TOPIC_FINANCE"),
    TopicSlot(TOPIC_RELATIONSHIP, 4, "5.4", "Tình cảm", "TOPIC_RELATIONSHIP"),
    TopicSlot(TOPIC_FAMILY, 5, "5.5", "Gia đình", "TOPIC_FAMILY"),
    TopicSlot(TOPIC_CHILDREN, 6, "5.6", "Con cái", "TOPIC_CHILDREN"),
    TopicSlot(TOPIC_SOCIAL, 7, "5.7", "Bạn bè / cộng sự / xã hội", "TOPIC_SOCIAL"),
    TopicSlot(TOPIC_PROPERTY, 8, "5.8", "Nhà cửa & tài sản", "TOPIC_PROPERTY"),
    TopicSlot(TOPIC_HEALTH, 9, "5.9", "Sức khỏe", "TOPIC_HEALTH"),
    TopicSlot(TOPIC_INNER_LIFE, 10, "5.10", "Nội tâm / Phúc Đức", "TOPIC_INNER_LIFE"),
)

TOPIC_IDS: tuple[str, ...] = tuple(slot.topic_id for slot in TOPIC_SLOTS)
TOPIC_RELEVANCE_SECTION_IDS: tuple[str, ...] = tuple(
    slot.relevance_section_id for slot in TOPIC_SLOTS
)


# --- The Phase 4A composition ------------------------------------------------------------------

SECTION_INPUT_AND_STRUCTURE = "INPUT_AND_STRUCTURE"
SECTION_FOUNDATION = "FOUNDATION"
SECTION_CORE_MENH_THAN_PHUC = "CORE_MENH_THAN_PHUC"
SECTION_PATTERNS_AND_HIGHLIGHTS = "PATTERNS_AND_HIGHLIGHTS"
SECTION_TOPICS = "TOPICS"

#: Phase 4C §4 — the last three slots. Nothing is ``FUTURE`` any more, which is §26's requirement
#: and not a tidy-up: a composition that still declared a future section would mean the report has a
#: shape nobody has built, and "the report is complete" could not be said of it.
SECTION_NATAL_SYNTHESIS = "NATAL_SYNTHESIS"
SECTION_DECADE = "DECADE"
SECTION_ANNUAL = "ANNUAL"

SLOTS: tuple[SectionSlot, ...] = (
    SectionSlot(
        section_id=SECTION_INPUT_AND_STRUCTURE,
        order=1,
        state=STATE_REQUIRED,
        title_vi="Dữ liệu lá số & cấu trúc",
        relevance_section_ids=("INPUT_AND_STRUCTURE",),
    ),
    SectionSlot(
        section_id=SECTION_FOUNDATION,
        order=2,
        state=STATE_REQUIRED,
        title_vi="Nền tảng tổng thể",
        relevance_section_ids=(
            "FOUNDATION_YINYANG",
            "FOUNDATION_MENH_CUC",
            "FOUNDATION_TRANG_SINH",
            "FOUNDATION_NATAL_TRANSFORMATIONS",
        ),
    ),
    SectionSlot(
        section_id=SECTION_CORE_MENH_THAN_PHUC,
        order=3,
        state=STATE_REQUIRED,
        title_vi="Mệnh – Thân – Phúc",
        relevance_section_ids=("CORE_MENH", "CORE_THAN", "CORE_PHUC"),
    ),
    SectionSlot(
        section_id=SECTION_PATTERNS_AND_HIGHLIGHTS,
        order=4,
        state=STATE_REQUIRED,
        title_vi="Cách cục & điểm nổi bật",
        relevance_section_ids=("PATTERNS_AND_HIGHLIGHTS",),
    ),
    SectionSlot(
        section_id=SECTION_TOPICS,
        order=5,
        state=STATE_REQUIRED,
        title_vi="Các mục chuyên đề",
        relevance_section_ids=TOPIC_RELEVANCE_SECTION_IDS,
        phase="4B",
        note_vi="Mười chủ đề nguyên cục — tính cách, sự nghiệp, tài chính, tình cảm, gia đình, con "
                "cái, giao tế, điền trạch, sức khỏe, nội tâm. Cấu trúc chủ đề do server sở hữu "
                "(§3); phụ thuộc cung đọc từ registry Phase 3D (§4).",
    ),
    SectionSlot(
        section_id=SECTION_NATAL_SYNTHESIS,
        order=6,
        state=STATE_REQUIRED,
        title_vi="Tổng hợp nguyên cục",
        relevance_section_ids=("NATAL_SYNTHESIS",),
        phase="4C",
        note_vi="Tổng hợp các claim đã duyệt của mục 2–5. Không tính thêm dữ kiện tử vi nào; khi "
                "chưa có quy tắc tổng hợp có tên thì chỉ được biên tập, không được kết luận (§5, §6).",
    ),
    SectionSlot(
        section_id=SECTION_DECADE,
        order=7,
        state=STATE_REQUIRED,
        title_vi="Đại vận",
        relevance_section_ids=("DECADE",),
        phase="4C",
        note_vi="Mỗi đại vận đọc qua một DecadeReadingContext, đúng lớp DECADE#n, có đối chiếu Bát "
                "Tự bắt buộc và tóm tắt riêng (§7–§13).",
    ),
    SectionSlot(
        section_id=SECTION_ANNUAL,
        order=8,
        state=STATE_REQUIRED,
        title_vi="Lưu niên",
        relevance_section_ids=("ANNUAL",),
        phase="4C",
        note_vi="Chỉ năm xem, buộc vào đúng đại vận đang hiệu lực, đúng lớp ANNUAL:yyyy (§14–§20).",
    ),
)


@dataclass(frozen=True)
class ReportCompositionDefinition:
    """§2 — what a report of this version *is*. The client reads it; it never writes it."""

    composition_id: str = COMPOSITION_ID
    version: str = COMPOSITION_VERSION
    narrative_policy_version: str = NARRATIVE_POLICY_VERSION
    renderer_version: str = RENDERER_VERSION
    slots: tuple[SectionSlot, ...] = field(default_factory=lambda: SLOTS)
    topics: tuple[TopicSlot, ...] = field(default_factory=lambda: TOPIC_SLOTS)

    def __post_init__(self) -> None:
        seen: set[str] = set()
        orders: set[int] = set()
        for slot in self.slots:
            if slot.section_id in seen:
                raise CompositionError(f"section id trùng trong composition: {slot.section_id}")
            seen.add(slot.section_id)
            if slot.order in orders:
                raise CompositionError(f"hai section cùng thứ tự {slot.order}")
            orders.add(slot.order)
        if not self.required_sections:
            raise CompositionError("composition không có section bắt buộc nào")
        topic_ids: set[str] = set()
        topic_orders: set[int] = set()
        for topic in self.topics:
            if topic.topic_id in topic_ids:
                raise TopicError(f"topic id trùng trong composition: {topic.topic_id}")
            topic_ids.add(topic.topic_id)
            if topic.order in topic_orders:
                raise TopicError(f"hai chủ đề cùng thứ tự {topic.order}")
            topic_orders.add(topic.order)
        # A TOPICS slot that is migrated must compose from exactly the topics declared here. Letting
        # the two lists disagree is how a topic would be declared and never built — §3's "client
        # cannot drop a required topic" is worth nothing if the server can drop one by omission.
        topics_slot = next((s for s in self.slots if s.section_id == SECTION_TOPICS), None)
        if topics_slot is not None and topics_slot.state is not STATE_FUTURE:
            declared = tuple(t.relevance_section_id for t in self.ordered_topics)
            if tuple(topics_slot.relevance_section_ids) != declared:
                raise TopicError(
                    f"slot TOPICS dựng từ {topics_slot.relevance_section_ids} nhưng registry chủ đề "
                    f"khai {declared} — hai danh sách phải là một"
                )

    @property
    def sections(self) -> tuple[str, ...]:
        """Every section this composition *contains* — migrated ones, in server order."""
        return tuple(
            slot.section_id
            for slot in sorted(self.slots, key=lambda s: s.order)
            if slot.state is not STATE_FUTURE
        )

    @property
    def required_sections(self) -> tuple[str, ...]:
        return tuple(
            slot.section_id
            for slot in sorted(self.slots, key=lambda s: s.order)
            if slot.state == STATE_REQUIRED
        )

    @property
    def optional_sections(self) -> tuple[str, ...]:
        return tuple(
            slot.section_id
            for slot in sorted(self.slots, key=lambda s: s.order)
            if slot.state == STATE_OPTIONAL
        )

    @property
    def future_sections(self) -> tuple[str, ...]:
        return tuple(
            slot.section_id
            for slot in sorted(self.slots, key=lambda s: s.order)
            if slot.state == STATE_FUTURE
        )

    def slot(self, section_id: str) -> SectionSlot:
        for slot in self.slots:
            if slot.section_id == section_id:
                return slot
        raise CompositionError(f"section id không thuộc composition: {section_id!r}")

    def relevance_section_ids(self, section_id: str) -> tuple[str, ...]:
        return self.slot(section_id).relevance_section_ids

    # --- Phase 4B §3: topics ---------------------------------------------------------------------

    @property
    def ordered_topics(self) -> tuple[TopicSlot, ...]:
        return tuple(sorted(self.topics, key=lambda t: t.order))

    @property
    def topic_ids(self) -> tuple[str, ...]:
        return tuple(topic.topic_id for topic in self.ordered_topics)

    def topic(self, topic_id: str) -> TopicSlot:
        for topic in self.topics:
            if topic.topic_id == topic_id:
                return topic
        raise TopicError(f"topic id không thuộc composition: {topic_id!r}")

    def topic_for_relevance(self, relevance_section_id: str) -> TopicSlot:
        for topic in self.topics:
            if topic.relevance_section_id == relevance_section_id:
                return topic
        raise TopicError(f"không có chủ đề nào đọc {relevance_section_id!r}")

    def assert_client_topics(self, requested) -> tuple[str, ...]:
        """§3 — a client may *ask* for topics, and the server still decides.

        Same shape as :meth:`assert_client_selection` and for the same reason: the four things §3
        forbids — dropping a required topic, duplicating one, reordering the semantic structure and
        injecting one of its own — are all errors here, and the return value is the server's order
        regardless of what came in. Reordering is not rejected outright because a *request* for a
        different order is harmless; what matters is that it cannot take effect.
        """
        if requested is None:
            return self.topic_ids
        requested = tuple(requested)
        seen: set[str] = set()
        for topic_id in requested:
            if topic_id in seen:
                raise TopicError(f"topic id lặp lại trong yêu cầu: {topic_id!r}")
            seen.add(topic_id)
            if topic_id not in self.topic_ids:
                raise TopicError(
                    f"topic id không có trong composition {self.version}: {topic_id!r} — "
                    f"§3 cấm client tự thêm chủ đề"
                )
        missing = [t for t in self.topic_ids if t not in seen]
        if missing:
            raise TopicError(
                f"thiếu chủ đề bắt buộc {missing} — client không được bỏ chủ đề (§3)"
            )
        return self.topic_ids

    def assert_client_selection(self, requested) -> tuple[str, ...]:
        """§2 — a client may *ask*, and the server still decides.

        The one thing a client selection can do is fail: an unknown id and a missing required id are
        both errors, and a duplicate is an error too (§33). What it can never do is shorten the
        report, so the return value is the server's own section list regardless of what came in.
        """
        if requested is None:
            return self.sections
        requested = tuple(requested)
        seen: set[str] = set()
        for section_id in requested:
            if section_id in seen:
                raise CompositionError(f"section id lặp lại trong yêu cầu: {section_id!r}")
            seen.add(section_id)
            if section_id not in self.sections:
                raise CompositionError(
                    f"section id không có trong composition {self.version}: {section_id!r}"
                )
        missing = [s for s in self.required_sections if s not in seen]
        if missing:
            raise CompositionError(
                f"thiếu section bắt buộc {missing} — client không được bỏ section bắt buộc (§2)"
            )
        return self.sections

    def to_dict(self) -> dict:
        return {
            "compositionId": self.composition_id,
            "version": self.version,
            "compositionVersionId": COMPOSITION_VERSION_ID,
            "sections": list(self.sections),
            "requiredSections": list(self.required_sections),
            "optionalSections": list(self.optional_sections),
            "futureSections": list(self.future_sections),
            "narrativePolicyVersion": self.narrative_policy_version,
            "rendererVersion": self.renderer_version,
            "slots": [slot.to_dict() for slot in sorted(self.slots, key=lambda s: s.order)],
            "topics": [topic.to_dict() for topic in self.ordered_topics],
            "topicIds": list(self.topic_ids),
        }


#: The one definition. Built at import so a malformed registry fails the process, not a request.
DEFINITION = ReportCompositionDefinition()


def manifest() -> dict:
    return DEFINITION.to_dict()


def registry_hash() -> str:
    """Content address of the composition. Participates in ``report_build_id`` — §26, §33."""
    blob = json.dumps(manifest(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
