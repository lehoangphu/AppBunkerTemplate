"""Phase 4A §2 — the report's section list, owned by the server and versioned as data.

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
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

#: The identity of this registry. ``COMPOSITION_VERSION`` moving is what makes ``report_build_id``
#: move while ``semantic_snapshot_id`` stands still (§26).
COMPOSITION_ID = "FR_REPORT_COMPOSITION"
COMPOSITION_VERSION = "2.0"

#: The composition version string carried in the snapshot identity. Phase 3C shipped ``v1.0``
#: (the old prose pipeline); Phase 4A is ``v2.0``. They are deliberately the same shape, so the only
#: thing a diff of two report builds shows is that the composition changed.
COMPOSITION_VERSION_ID = f"{COMPOSITION_ID}_v{COMPOSITION_VERSION}"

NARRATIVE_POLICY_VERSION = "FR_NARRATIVE_POLICY_v2.0"
RENDERER_VERSION = "FR_CLAIM_RENDERER_v2.0"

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


# --- The Phase 4A composition ------------------------------------------------------------------

SECTION_INPUT_AND_STRUCTURE = "INPUT_AND_STRUCTURE"
SECTION_FOUNDATION = "FOUNDATION"
SECTION_CORE_MENH_THAN_PHUC = "CORE_MENH_THAN_PHUC"
SECTION_PATTERNS_AND_HIGHLIGHTS = "PATTERNS_AND_HIGHLIGHTS"

#: Declared but not migrated — Phase 4B (topics) and 4C (periods). §29, §30.
SECTION_TOPICS = "TOPICS"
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
        state=STATE_FUTURE,
        title_vi="Các mục chuyên đề",
        phase="4B",
        note_vi="Sự nghiệp, tài chính, hôn nhân, gia đạo, con cái, giao tế, điền trạch, sức khỏe, "
                "nội tâm — vẫn chạy trên pipeline cũ cho đến Phase 4B (§29).",
    ),
    SectionSlot(
        section_id=SECTION_DECADE,
        order=6,
        state=STATE_FUTURE,
        title_vi="Đại vận",
        phase="4C",
        note_vi="Engine đại vận không đổi trong Phase 4A (§30).",
    ),
    SectionSlot(
        section_id=SECTION_ANNUAL,
        order=7,
        state=STATE_FUTURE,
        title_vi="Lưu niên",
        phase="4C",
        note_vi="Engine lưu niên không đổi trong Phase 4A (§30).",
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
        }


#: The one definition. Built at import so a malformed registry fails the process, not a request.
DEFINITION = ReportCompositionDefinition()


def manifest() -> dict:
    return DEFINITION.to_dict()


def registry_hash() -> str:
    """Content address of the composition. Participates in ``report_build_id`` — §26, §33."""
    blob = json.dumps(manifest(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
