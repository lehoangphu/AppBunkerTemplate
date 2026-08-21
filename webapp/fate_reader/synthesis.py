"""Lớp dữ kiện, quy tắc có tên và tổng hợp truy ngược được của Tử Vi — ``FR_VI_HYBRID_VDC_TTL_2.1``.

This module is the refactor the reading engine needed: **data, school rules, synthesis rules and
output text are four different things**, and until now they were one thing — a prose template that
re-derived facts while it wrote them. Everything a reading concludes must now be reproducible from a
record, and that record must name the rule, the source and the authority level behind it.

What lives here, and why each part exists
-----------------------------------------

``MODULES``
    Which named source each *module* of the ruleset comes from (star placement, độ sáng, tứ hóa,
    Tuần/Triệt, palace rotation, synthesis policy). The engine is a **declared hybrid preset**, not a
    pure school, and it says so. A module with no verified source is ``SOURCE_PENDING`` — never
    filled in from another table, and never filled in by a language model.

``Facts`` / :func:`palace_facts` / :class:`Proposition`
    Machine-readable propositions computed **before** any sentence is written: star, branch, the
    palace in *each* layer (natal / đại vận / lưu niên kept in separate fields, never one
    ``palace_name``), độ sáng with its source, tứ hóa with its layer and source, co-stars, other
    transformations in the same palace, and void modifiers.

:data:`RULES`
    The **whitelist** of named interaction rules. Each carries ``rule_id``, ``rule_version``,
    ``trigger_conditions``, ``excluded_conditions``, ``input_facts``, ``result_tags``,
    ``forbidden_claims``, ``authority_type``, ``source_id`` and ``source_location``. A combination
    with no rule does **not** get an ad-hoc ``if``; it gets :data:`NO_SYNTHESIS_RULE` and the layers
    are read independently.

:func:`synthesize` / :class:`SynthesisRecord`
    One record per synthesis decision, carrying every field in the traceability contract plus a
    ``narrative_span_id``, so changing a rule can find every sentence that depended on it.

:func:`validate_narrative`
    The gate on generated prose. It rejects the specific failures this refactor exists to stop:
    a hóa attributed to the wrong palace of the wrong layer ("Hóa Quyền Tử Vi vào Mệnh vận" when the
    đại vận palace is Phúc Đức), invented cát–hung scalars, an automatic "Khoa giải Kỵ", an automatic
    career conclusion from Cự Môn Hóa Kỵ, and absolute loss/no-loss claims read off độ sáng.

What was **deleted** and must not come back
-------------------------------------------

See :data:`REMOVED_RULES`. In short: the generic "4 Hóa × 4 độ sáng" matrix, the assumption that only
Hóa Kỵ interacts with độ sáng, Tuần/Triệt "owning" a palace for one school, automatic Khoa giải Kỵ,
and the cross-layer verdicts ("chiết Lộc — được rồi lại mất") that were asserted with no rule behind
them. Each is replaced by an explicit record, not by softer wording.

**Rule 0 — no Tử Vi scalars.** Nothing here produces a coefficient, a total, a percentage or a
probability for cát–hung, intensity, resolution or event likelihood. Semantic enums only
(:data:`RESULT_TAGS`). Numbers are still fine for dates, ages, versions and ids.

This module imports nothing from :mod:`fate_reader.tuvi` at import time (only lazily, inside
functions), so the chart engine can attach synthesis records without an import cycle.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

from . import provenance
from . import relations
from dataclasses import dataclass, field

# --- §11 Authority levels -------------------------------------------------------------------------
#
# Every emitted claim declares how much weight it is entitled to. A product decision wearing the
# clothes of doctrine is the failure this enum exists to make impossible.

AUTHORITY_TEXTUAL_DOCTRINE = "TEXTUAL_DOCTRINE"
AUTHORITY_SOURCE_SPECIFIC_INFERENCE = "SOURCE_SPECIFIC_INFERENCE"
AUTHORITY_CROSS_SOURCE_SYNTHESIS = "CROSS_SOURCE_SYNTHESIS"
AUTHORITY_CROSS_SOURCE_PRODUCT_SYNTHESIS = "CROSS_SOURCE_PRODUCT_SYNTHESIS"
AUTHORITY_PRODUCT_POLICY = "PRODUCT_POLICY"
AUTHORITY_NARRATIVE_TEMPLATE = "NARRATIVE_TEMPLATE"
AUTHORITY_SOURCE_PENDING = "SOURCE_PENDING"
AUTHORITY_UNSUPPORTED = "UNSUPPORTED"

AUTHORITY_TYPES = (
    AUTHORITY_TEXTUAL_DOCTRINE,
    AUTHORITY_SOURCE_SPECIFIC_INFERENCE,
    AUTHORITY_CROSS_SOURCE_SYNTHESIS,
    AUTHORITY_CROSS_SOURCE_PRODUCT_SYNTHESIS,
    AUTHORITY_PRODUCT_POLICY,
    AUTHORITY_NARRATIVE_TEMPLATE,
    AUTHORITY_SOURCE_PENDING,
    AUTHORITY_UNSUPPORTED,
)

#: What the engine emits when a combination has no named rule (§4, §12).
NO_SYNTHESIS_RULE = "NO_SYNTHESIS_RULE"
#: What a module emits when its source has not been verified (§1).
SOURCE_PENDING = "SOURCE_PENDING"

# --- §16 Mixed-layer synthesis is denied by default -------------------------------------------------
#
# Dần–Ngọ–Tuất is a valid trine wherever you find it. It is *not* a valid conclusion when Dần is a
# natal cell, Ngọ is the 2026 annual Mệnh and Tuất is natal again — that is three boards read as one,
# and a shipped reading drew a marriage conclusion from exactly that. Nothing refused it because
# nothing was asking: the geometry was true, so the sentence looked supported.
#
# The policy is therefore stated, defaulted to DENY, and every rule declares the layer signatures it
# will fire on. A cross-layer reading is still possible — but only through a rule that names itself,
# cites a source and carries its own tests, never as a side effect of geometry being true.

POLICY_DENY = "DENY"
POLICY_ALLOW = "ALLOW"

#: The default, and the only value in this ruleset. A rule that wants otherwise says so by declaring
#: a mixed ``allowed_layer_signature``.
MIXED_LAYER_SYNTHESIS = POLICY_DENY

#: The layer vocabulary a rule's ``allowed_layer_signature`` is written in — the same codes
#: :func:`fate_reader.canon.anchor_layer` publishes, so a signature and a fact are comparable
#: without a translation table.
LAYER_SIGNATURE_NATAL = "NATAL"
LAYER_SIGNATURE_DECADE = "DECADE"
LAYER_SIGNATURE_ANNUAL = "ANNUAL"
LAYER_SIGNATURE_BAZI = "BAZI"
LAYER_SIGNATURE_ANY = "ANY"

#: What a rule matcher returns when the facts are right and the boards are not. Distinct from
#: ``NO_SYNTHESIS_RULE``: there *is* a rule, and it refused.
LAYER_MISMATCH = "LAYER_MISMATCH"


def layer_signature_allows(signature, common_layers) -> bool:
    """Whether a rule declaring ``signature`` may fire on facts whose common layers are given.

    ``common_layers`` is empty exactly when no single board covers every participant — the mixed
    case — so the default policy is expressed as "a rule with no explicit mixed signature needs a
    non-empty intersection".
    """
    declared = [str(item) for item in signature or ()]
    if LAYER_SIGNATURE_ANY in declared:
        return True
    if not common_layers:
        # Mixed facts. Only a rule that explicitly declares more than one distinct layer in its
        # signature is a cross-layer rule; anything else is refused by MIXED_LAYER_SYNTHESIS.
        return MIXED_LAYER_SYNTHESIS == POLICY_ALLOW or len(set(declared)) > 1
    if not declared:
        return True
    return bool(set(declared) & set(common_layers))


# --- §17 The release gate: AUDITED requires every source locked ------------------------------------

#: A build whose canonical sources are all locked. The only status that may claim an audit is done.
REPORT_STATUS_AUDITED = "AUDITED"
#: A build that is correct as far as it goes but still carries a module with no verified source.
REPORT_STATUS_DRAFT_UNVERIFIED_SOURCE = "DRAFT_UNVERIFIED_SOURCE"


def source_pending_modules() -> list[dict]:
    """Every module whose source is still ``SOURCE_PENDING``, with why.

    Named rather than counted, because "2 pending" tells an operator nothing about what to go and
    verify — and because inventing an author and a page number to clear the count is the failure
    this gate exists to make visible instead of tempting.
    """
    return [
        {"key": key, "id": value["id"], "name": value["name"], "note": value.get("note", "")}
        for key, value in MODULES.items()
        if value.get("status") == AUTHORITY_SOURCE_PENDING
    ]


def report_status() -> dict:
    """The build's release status, and the reason when it is not ``AUDITED``.

    ``AUDITED`` iff ``SOURCE_PENDING.count == 0``. There is no override: a reading may still be
    generated and read while sources are open — it simply may not call itself audited.
    """
    pending = source_pending_modules()
    return {
        "status": REPORT_STATUS_AUDITED if not pending else REPORT_STATUS_DRAFT_UNVERIFIED_SOURCE,
        "sourcePendingCount": len(pending),
        "sourcePending": pending,
        "rulesetId": RULESET_ID,
        "rulesetVersion": RULESET_VERSION,
        "mixedLayerSynthesis": MIXED_LAYER_SYNTHESIS,
        "noteVi": (
            "Bản luận đã khóa đủ nguồn cho mọi module."
            if not pending
            else (
                "Còn module chưa khóa được nguồn, nên bản luận mang trạng thái "
                f"{REPORT_STATUS_DRAFT_UNVERIFIED_SOURCE} và KHÔNG được tuyên bố là đã audit xong: "
                + ", ".join(item["id"] for item in pending)
            )
        ),
    }

# --- §1 Ruleset identity: a declared hybrid preset, module by module -------------------------------

RULESET_ID = "FR_VI_HYBRID_VDC_TTL_2.1"
RULESET_VERSION = "2.1"

#: Every module names its own source. ``status`` is the authority the module itself carries — not the
#: authority of a conclusion drawn from it, which is decided per rule.
MODULES: dict[str, dict] = {
    "star_placement_source": {
        "id": "FR_AN_SAO_CLASSICAL_v1.0",
        "name": "An sao cổ điển, đối chiếu lá số tham chiếu tuvi.vn",
        "status": AUTHORITY_SOURCE_PENDING,
        "note": (
            "Công thức an sao là cổ điển và đã đối chiếu với lá số tham chiếu, nhưng CHƯA khóa theo "
            "một ấn bản in với số trang cụ thể."
        ),
    },
    "brightness_source": {
        "id": "VAN_DANG_THAI_THU_LANG_TU_VI_DAU_SO_TAN_BIEN",
        "name": "Độ sáng Việt Nam — Vân Đằng Thái Thứ Lang, Tử Vi Đẩu Số Tân Biên",
        "status": AUTHORITY_TEXTUAL_DOCTRINE,
        "note": (
            "Đủ 14 chính tinh × 12 địa chi (168 ô), không lấy ô từ bảng khác. Ấn bản/số trang: "
            "chưa đối chiếu."
        ),
    },
    "transformation_mapping_source": {
        "id": "WANG_TINGZHI_ZHONGZHOU_v1.0",
        "name": "Tứ Hóa Trung Châu — Vương Đình Chi",
        "status": AUTHORITY_TEXTUAL_DOCTRINE,
        "note": "Mậu Khoa Thái Dương, Canh Khoa Thiên Phủ, Nhâm Khoa Thiên Phủ; cột còn lại được công bố.",
    },
    "void_rule_source": {
        "id": "FR_TUAN_TRIET_MODIFIER_v2.0",
        "name": "Tuần / Triệt — modifier, chưa khóa nguồn",
        "status": AUTHORITY_SOURCE_PENDING,
        "note": (
            "Vị trí Tuần/Triệt theo công thức cổ điển; Ý NGHĨA của chúng chỉ được phát dưới dạng "
            "modifier độc lập, không mặc định là 'chậm', và không quyết định trường phái nào 'sở "
            "hữu' cung."
        ),
    },
    "palace_rotation_source": {
        "id": "FR_PALACE_ROTATION_NGHICH_v1.0",
        "name": "An mười hai cung nghịch từ Mệnh, áp dụng cho mọi lớp",
        "status": AUTHORITY_TEXTUAL_DOCTRINE,
        "note": "Nguyên cục, đại vận và lưu niên đều xoay nhãn cung nghịch từ Mệnh của lớp đó.",
    },
    "synthesis_policy": {
        "id": "FR_CROSS_SOURCE_SYNTHESIS_2.1",
        "name": "Chính sách tổng hợp chéo nguồn của sản phẩm",
        "status": AUTHORITY_PRODUCT_POLICY,
        "note": (
            "Thứ tự xử lý và mọi quyết định ghép dữ kiện là CHÍNH SÁCH SẢN PHẨM, không phải quy tắc "
            "kinh điển."
        ),
    },
}

#: §6 — the pipeline order. Declared as product policy, never as doctrine.
PROCESSING_ORDER = (
    "star_baseline",
    "brightness_fact",
    "transformation_fact",
    "layer_relation",
    "co_star_interaction",
    "void_modifier",
    "synthesis",
)
PROCESSING_ORDER_AUTHORITY = AUTHORITY_PRODUCT_POLICY

#: The fixed pipeline of the redesigned rule layer, stated as data because it is a **contract**, not
#: an implementation detail: each stage may read only what the stage before it produced, and the
#: narrative stage may read only approved synthesis. Nothing downstream may reach back — a narrative
#: that recomputes a fact, names a relation, or joins two facts has skipped a stage, and every guard
#: in this module exists to make one of those skips impossible rather than merely discouraged.
PIPELINE = (
    "raw_birth_data",
    "canonical_calculations",
    "canonical_facts",
    "rule_matching",
    "approved_synthesis",
    "narrative",
)


def ruleset() -> dict:
    """The v2 synthesis ruleset descriptor — id, version, modules and declared policy."""
    return {
        "rulesetId": RULESET_ID,
        "version": RULESET_VERSION,
        "modules": MODULES,
        "synthesisPolicy": MODULES["synthesis_policy"]["id"],
        "processingOrder": list(PROCESSING_ORDER),
        "processingOrderAuthority": PROCESSING_ORDER_AUTHORITY,
        "scalarPolicy": "RULE_0_NO_TU_VI_SCALARS",
        "noRuleBehaviour": NO_SYNTHESIS_RULE,
        "namedRules": sorted(RULES),
        "removedRules": [r["rule_id"] for r in REMOVED_RULES],
        # The redesigned rule layer, declared: the fixed pipeline, the finite conclusion vocabulary,
        # and every combination whose state has been decided once rather than per paragraph.
        "pipeline": list(PIPELINE),
        "combinationStatuses": list(COMBINATION_STATUSES),
        "combinations": {key: combination_state(key) for key in sorted(COMBINATIONS)},
        "conclusions": dict(CONCLUSIONS),
        "outputTypes": list(OUTPUT_TYPES),
    }


# --- §3 Result vocabulary: finite semantic enums, never magnitudes --------------------------------

RESULT_TAGS = frozenset(
    {
        # general
        "initiative",
        "visibility",
        "authority",
        "friction",
        "obstruction",
        "delay",
        "rework",
        "instability",
        "retention",
        "loss_risk",
        "resolution_path",
        "non_linear_manifestation",
        "undetermined",
        # named-rule specific
        "planning_capacity",
        "verbal_or_document_friction",
        "revision_required",
        "negotiation_required",
        "resolution_through_records_and_evidence",
        # cross-layer, unresolved
        "benefit_theme_present",
        "constraint_theme_activated",
        "interaction_unresolved",
        # geometry and layer resolution (canonical fact layer)
        "coordination",
        "layer_scoped_reading",
        # void modifiers (§6)
        "attenuation",
        "reversal",
        "pattern_invalidation",
    }
)

#: Claims no record may ever carry. They are checked against generated prose too (§5, §7).
FORBIDDEN_CLAIMS = frozenset(
    {
        "guaranteed_financial_loss",
        "guaranteed_no_loss",
        "automatic_legal_or_sales_career",
        "hoa_khoa_completely_cancels_hoa_ky",
        "triet_always_means_only_delay",
        "brightness_derived_verdict",
        "cross_layer_cancellation",
        "tu_vi_scalar_score",
    }
)

#: §6 — the only effects a Tuần/Triệt record may carry, and only when a named rule says so.
VOID_EFFECTS = ("delay", "obstruction", "attenuation", "reversal", "non_linear_manifestation",
                "pattern_invalidation")

# --- §4 What a rule produces, what it licenses, and where it stops ---------------------------------
#
# A rule used to be "conditions → prose". That is not enough to stop a narrative model reasoning past
# it: prose does not say what *kind* of claim the rule authorises, and a reader of the code could not
# tell an authorised conclusion from an elaboration the model added. Three fields close that gap, and
# every rule owes all three.

#: What kind of statement the rule is entitled to produce.
OUTPUT_PALACE_GEOMETRY = "PALACE_GEOMETRY_EFFECT"
OUTPUT_TRANSFORMATION_EFFECT = "TRANSFORMATION_EFFECT"
OUTPUT_BRANCH_RELATION = "BRANCH_RELATION_EFFECT"
OUTPUT_PALACE_RESOLUTION = "PALACE_LAYER_RESOLUTION"
OUTPUT_SEPARATE_READ = "SEPARATE_READ_DIRECTIVE"

OUTPUT_TYPES = (
    OUTPUT_PALACE_GEOMETRY,
    OUTPUT_TRANSFORMATION_EFFECT,
    OUTPUT_BRANCH_RELATION,
    OUTPUT_PALACE_RESOLUTION,
    OUTPUT_SEPARATE_READ,
)

#: The finite set of conclusions a rule may license, each with the gloss the appendix prints. A
#: conclusion outside this vocabulary cannot be licensed at all, which is the point: the model is
#: never choosing *what kind of thing* to say, only how to say the one it was handed.
CONCLUSIONS: dict[str, str] = {
    "state_fact_only": "chỉ được nêu dữ kiện, không rút kết luận",
    "read_layers_separately": "đọc từng lớp/từng dữ kiện độc lập, không gộp",
    "pressure_from_both_sides": "chịu sức ép từ hai phía do thế giáp",
    "requires_layer_qualified_palace": "phải gọi tên cung kèm nhãn lớp của chính lớp đó",
    "relation_named_by_engine": "chỉ gọi tên quan hệ đúng như engine đã tính",
    "coordination_between_branches": "hai địa chi có quan hệ phối hợp (lục hợp)",
    "planning_and_documentation_path": "đường xử lý qua kế hoạch, dữ liệu và giấy tờ",
    "revision_and_negotiation": "phải sửa phương án, thương lượng lại",
    "non_linear_progress": "tiến trình không đi thẳng ngay từ lần đầu",
}

#: Named exceptions, in the same spirit: a rule states where it stops in words a reviewer can read,
#: alongside the machine form in ``excluded_conditions``.
EXCEPTIONS: dict[str, str] = {
    "not_when_conflicting_void_present": "không áp khi có modifier xung khắc cùng cung",
    "not_across_boards": "không áp cho thế giáp trộn giữa bàn nguyên cục và bàn lưu",
    "not_for_other_layers": "không áp cho lớp khác lớp đã khai",
    "not_for_other_palaces": "không áp cho cung khác cung đã khai",
    "no_school_transfer": "không mượn kết luận của trường phái khác cho tổ hợp này",
    "no_cancellation_language": "không được nói hóa này xóa/hóa giải hóa kia",
}

# --- §4 The canonical state of a combination ------------------------------------------------------
#
# The failure this closes: the same combination read one way in one section and another way in the
# next — "Khoa giải Kỵ" here, "hai lớp độc lập" three paragraphs later. Both readings exist in the
# literature; what cannot exist is a product that picks one per paragraph. Every combination the
# engine can meet therefore has exactly one canonical state, and a SCHOOL_DEPENDENT one records
# which school this ruleset follows, with its source and version, so the choice is auditable rather
# than emergent.

STATUS_SUPPORTED_SYNTHESIS = "SUPPORTED_SYNTHESIS"
STATUS_SEPARATE_READ = "SEPARATE_READ"
STATUS_SCHOOL_DEPENDENT = "SCHOOL_DEPENDENT"
STATUS_NO_RULE = "NO_RULE"

COMBINATION_STATUSES = (
    STATUS_SUPPORTED_SYNTHESIS,
    STATUS_SEPARATE_READ,
    STATUS_SCHOOL_DEPENDENT,
    STATUS_NO_RULE,
)

# --- §8 Relation types between two facts ---------------------------------------------------------

REL_SAME_LAYER_SAME_STAR = "SAME_LAYER_SAME_STAR"
REL_SAME_LAYER_SAME_PALACE = "SAME_LAYER_SAME_PALACE"
REL_CROSS_LAYER_SAME_STAR = "CROSS_LAYER_SAME_STAR"
REL_CROSS_LAYER_SAME_PALACE = "CROSS_LAYER_SAME_PALACE"
REL_CROSS_LAYER_OPPOSITION = "CROSS_LAYER_OPPOSITION"
REL_CROSS_LAYER_TRINE = "CROSS_LAYER_TRINE"
REL_NO_CONTACT = "NO_CONTACT"

RELATION_TYPES = (
    REL_SAME_LAYER_SAME_STAR,
    REL_SAME_LAYER_SAME_PALACE,
    REL_CROSS_LAYER_SAME_STAR,
    REL_CROSS_LAYER_SAME_PALACE,
    REL_CROSS_LAYER_OPPOSITION,
    REL_CROSS_LAYER_TRINE,
    REL_NO_CONTACT,
)

LAYER_NATAL = "NATAL"
LAYER_DECADE = "DECADE"
LAYER_ANNUAL = "ANNUAL"
LAYERS = (LAYER_NATAL, LAYER_DECADE, LAYER_ANNUAL)

LAYER_WORD_VI = {LAYER_NATAL: "nguyên cục", LAYER_DECADE: "đại vận", LAYER_ANNUAL: "lưu niên"}

# --- Codes: one ASCII vocabulary, so a rule can be written and matched exactly ---------------------
#
# Rules are keyed on codes rather than on display names: a rule written against "Cự Môn" would be
# silently dead the day a caller passes an untoned or translated name.

STAR_CODES = {
    "Tử Vi": "TU_VI",
    "Thiên Cơ": "THIEN_CO",
    "Thái Dương": "THAI_DUONG",
    "Vũ Khúc": "VU_KHUC",
    "Thiên Đồng": "THIEN_DONG",
    "Liêm Trinh": "LIEM_TRINH",
    "Thiên Phủ": "THIEN_PHU",
    "Thái Âm": "THAI_AM",
    "Tham Lang": "THAM_LANG",
    "Cự Môn": "CU_MON",
    "Thiên Tướng": "THIEN_TUONG",
    "Thiên Lương": "THIEN_LUONG",
    "Thất Sát": "THAT_SAT",
    "Phá Quân": "PHA_QUAN",
    "Tả Phụ": "TA_PHU",
    "Hữu Bật": "HUU_BAT",
    "Văn Xương": "VAN_XUONG",
    "Văn Khúc": "VAN_KHUC",
    "Lộc Tồn": "LOC_TON",
}
STAR_NAMES = {code: name for name, code in STAR_CODES.items()}

PALACE_CODES = {
    "Mệnh": "MENH",
    "Huynh Đệ": "HUYNH_DE",
    "Phu Thê": "PHU_THE",
    "Tử Tức": "TU_TUC",
    "Tài Bạch": "TAI_BACH",
    "Tật Ách": "TAT_ACH",
    "Thiên Di": "THIEN_DI",
    "Nô Bộc": "NO_BOC",
    "Quan Lộc": "QUAN_LOC",
    "Điền Trạch": "DIEN_TRACH",
    "Phúc Đức": "PHUC_DUC",
    "Phụ Mẫu": "PHU_MAU",
}
PALACE_NAMES_BY_CODE = {code: name for name, code in PALACE_CODES.items()}

#: Tý and Tỵ collapse to the same ASCII letters, so Tỵ is coded ``TI`` — stated here because a silent
#: collision would make two different branches match one rule.
BRANCH_CODES = ("TY", "SUU", "DAN", "MAO", "THIN", "TI", "NGO", "MUI", "THAN", "DAU", "TUAT", "HOI")

BRIGHTNESS_CODES = {
    "Miếu": "MIEU",
    "Vượng": "VUONG",
    "Đắc": "DAC",
    "Bình": "BINH",
    "Bình hòa": "BINH",
    "Hãm": "HAM",
}

HOA_CODES = {
    "Hóa Lộc": "HOA_LOC",
    "Hóa Quyền": "HOA_QUYEN",
    "Hóa Khoa": "HOA_KHOA",
    "Hóa Kỵ": "HOA_KY",
}
HOA_NAMES = {code: name for name, code in HOA_CODES.items()}

VOID_CODES = {"Tuần": "TUAN", "Triệt": "TRIET"}

#: The twelve địa chi, in engine order. A branch is the one frame-free way to point at a cell of the
#: board: it is the same cell whatever layer is being read, which is exactly why every palace name is
#: derived *from* it rather than stored beside it.
BRANCH_NAMES_VI = ("Tý", "Sửu", "Dần", "Mão", "Thìn", "Tỵ", "Ngọ", "Mùi", "Thân", "Dậu", "Tuất", "Hợi")


def _strip_tones(text: str) -> str:
    """Lowercase, tone-stripped text — for tolerant *matching only*, never for output."""
    lowered = unicodedata.normalize("NFD", str(text or "").lower())
    lowered = "".join(ch for ch in lowered if unicodedata.category(ch) != "Mn")
    return lowered.replace("đ", "d")


# --- §2, §9 Facts: propositions with one palace field per layer ------------------------------------


@dataclass
class Proposition:
    """One machine-readable fact about one star, before any prose exists.

    The four palace fields are deliberately separate (§9). A single ``palace_name`` is what let a
    reading say a đại vận Hóa Quyền landed "vào Mệnh vận" when the decade palace was Phúc Đức: the
    two labels are different answers to different questions, and collapsing them makes the mistake
    unrepresentable rather than merely unlikely.
    """

    star: str
    star_code: str
    star_system: str            # "chính tinh" | "phụ tinh" | "trung tinh"
    branch: int
    branch_code: str
    natal_palace: str
    decade_palace: str
    annual_palace: str
    active_palace: str
    active_layer: str
    brightness: dict | None = None          # {"value", "source"}
    transformation: dict | None = None      # {"value", "layer", "source"}
    co_stars: list[str] = field(default_factory=list)
    other_transformations: list[dict] = field(default_factory=list)
    void_modifiers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "star": self.star,
            "starCode": self.star_code,
            "starSystem": self.star_system,
            "branch": self.branch,
            "branchCode": self.branch_code,
            "natalPalace": self.natal_palace,
            "decadePalace": self.decade_palace,
            "annualPalace": self.annual_palace,
            "activePalace": self.active_palace,
            "activeLayer": self.active_layer,
            "brightness": self.brightness,
            "transformation": self.transformation,
            "coStars": list(self.co_stars),
            "otherTransformations": list(self.other_transformations),
            "voidModifiers": list(self.void_modifiers),
        }


@dataclass
class Facts:
    """Every fact about one palace, in one layer — what a named rule is matched against."""

    branch: int
    branch_code: str
    natal_palace: str
    decade_palace: str
    annual_palace: str
    active_palace: str
    active_layer: str
    #: Which đại vận ``decade_palace`` was rotated for. A decade palace name is meaningless without
    #: it — the same branch is a different palace in every one of the twelve periods.
    decade_index: int = -1
    #: star code → {"name", "brightness", "transformation", "transformation_layer", "system"}
    stars: dict[str, dict] = field(default_factory=dict)
    void_modifiers: list[str] = field(default_factory=list)

    @property
    def active_palace_code(self) -> str:
        return PALACE_CODES.get(self.active_palace, "")

    def propositions(self) -> list[Proposition]:
        out: list[Proposition] = []
        for code, star in self.stars.items():
            others = [
                {
                    "star": other["name"],
                    "starCode": other_code,
                    "value": other["transformation"],
                    "layer": other.get("transformation_layer") or self.active_layer,
                }
                for other_code, other in self.stars.items()
                if other_code != code and other.get("transformation")
            ]
            out.append(
                Proposition(
                    star=star["name"],
                    star_code=code,
                    star_system=star.get("system") or "chính tinh",
                    branch=self.branch,
                    branch_code=self.branch_code,
                    natal_palace=self.natal_palace,
                    decade_palace=self.decade_palace,
                    annual_palace=self.annual_palace,
                    active_palace=self.active_palace,
                    active_layer=self.active_layer,
                    brightness=(
                        {"value": star["brightness"], "source": MODULES["brightness_source"]["id"]}
                        if star.get("brightness")
                        else None
                    ),
                    transformation=(
                        {
                            "value": star["transformation"],
                            "layer": star.get("transformation_layer") or self.active_layer,
                            "source": MODULES["transformation_mapping_source"]["id"],
                        }
                        if star.get("transformation")
                        else None
                    ),
                    co_stars=[
                        other["name"] for other_code, other in self.stars.items() if other_code != code
                    ],
                    other_transformations=others,
                    void_modifiers=list(self.void_modifiers),
                )
            )
        return out

    def to_dict(self) -> dict:
        return {
            "branch": self.branch,
            "branchCode": self.branch_code,
            "natalPalace": self.natal_palace,
            "decadePalace": self.decade_palace,
            "decadeIndex": self.decade_index,
            "annualPalace": self.annual_palace,
            "activePalace": self.active_palace,
            "activeLayer": self.active_layer,
            "stars": {
                code: {
                    "name": star["name"],
                    "brightness": star.get("brightness") or "",
                    "transformation": star.get("transformation") or "",
                    "transformationLayer": star.get("transformation_layer") or "",
                }
                for code, star in self.stars.items()
            },
            "voidModifiers": list(self.void_modifiers),
        }


def _palace_rotation(branch: int, menh_branch: int) -> str:
    """The palace label ``branch`` carries when ``menh_branch`` is that layer's Mệnh.

    Lazily delegates to :func:`tuvi.layer_palace_name` so there is exactly one rotation rule in the
    codebase (``palace_rotation_source``), and no import cycle.
    """
    from .tuvi import layer_palace_name  # noqa: PLC0415 — lazy, to keep this module cycle-free.

    if branch < 0 or menh_branch < 0:
        return ""
    return layer_palace_name(branch, menh_branch)


# --- Cycles and palace maps: a palace name is DERIVED, never stored as free text ------------------
#
# A palace name is not a property of a star — it is a **function of a layer's cycle and a branch**:
# ``palace = palace_map[layer][branch]``. Storing a "report palace" or an "active palace" as a free
# value is what let a sentence carry a name that belonged to another layer, and no amount of careful
# wording fixes a field that can hold the wrong answer. Everything below therefore derives.
#
# A *cycle* is the thing whose stem produced a set of transformations: the birth year (natal), one
# đại vận (a palace stem under Ngũ Hổ Độn), or one lưu niên. Two cycles can share a stem — a Nhâm đại
# vận and a Nhâm year both send Hóa Quyền to Tử Vi — and they are still **two different facts about
# two different stretches of life**. `source_cycle_id` is what keeps them apart; merging on
# (star, transformation, stem) silently collapses them into one.


@dataclass(frozen=True)
class Cycle:
    """One transformation source: which layer, which run of it, and the stem that drives it."""

    layer: str
    cycle_id: str
    #: The stem whose tứ hóa table produced this cycle's transformations. **Not** the stem of the
    #: palace a star happens to sit in — see ``palace_stem_at_branch`` on a record.
    source_stem: str
    #: This cycle's Mệnh branch — the anchor its twelve palace labels rotate from.
    menh_branch: int
    label_vi: str
    index: int | None = None       # đại vận number
    start_age: int | None = None
    end_age: int | None = None
    year: int | None = None        # lưu niên civil year

    def to_dict(self) -> dict:
        return {
            "layer": self.layer,
            "cycleId": self.cycle_id,
            "sourceStem": self.source_stem,
            "menhBranch": self.menh_branch,
            "labelVi": self.label_vi,
            "index": self.index,
            "startAge": self.start_age,
            "endAge": self.end_age,
            "year": self.year,
        }


def natal_cycle(chart: dict) -> Cycle | None:
    """The birth-year cycle — the natal tứ hóa's source."""
    menh = int((chart.get("menh") or {}).get("branch", -1))
    if menh < 0:
        return None
    lunar = chart.get("lunar") or {}
    year_name = str(lunar.get("yearName") or "")
    stem = year_name.split(" ")[0] if year_name else ""
    return Cycle(
        layer=LAYER_NATAL,
        cycle_id=f"NATAL:{year_name or '?'}",
        source_stem=stem,
        menh_branch=menh,
        label_vi=f"nguyên cục (can sinh {stem or '?'})",
    )


def decade_cycles(chart: dict) -> list[Cycle]:
    """Every đại vận as its own cycle — twelve of them, each with its own stem and its own Mệnh."""
    out: list[Cycle] = []
    for period in chart.get("daiVan") or []:
        index = int(period.get("index", -1))
        stem = str(period.get("can") or "")
        start = period.get("startAge")
        end = period.get("endAge")
        out.append(
            Cycle(
                layer=LAYER_DECADE,
                cycle_id=f"DECADE:{index}:{start}-{end}:{stem}",
                source_stem=stem,
                menh_branch=int(period.get("branch", -1)),
                label_vi=f"đại vận {index} ({start}-{end} tuổi, can {stem})",
                index=index,
                start_age=int(start) if start is not None else None,
                end_age=int(end) if end is not None else None,
            )
        )
    return out


def annual_cycle(chart: dict) -> Cycle | None:
    """The viewing year's cycle.

    **Only the year the chart was cast for.** A sentence about any other year is not resolvable from
    this chart, and the validator says so rather than letting an unverified annual palace through —
    that is the whole of §6: no annual palace may be asserted before the resolver confirms it.
    """
    luu = chart.get("luuNien") or {}
    view = chart.get("viewYear") or {}
    menh = luu.get("menhBranch")
    if menh is None or str(menh) == "":
        return None
    stem = str(luu.get("can") or "")
    year = view.get("year")
    return Cycle(
        layer=LAYER_ANNUAL,
        cycle_id=f"ANNUAL:{year}:{stem}",
        source_stem=stem,
        menh_branch=int(menh),
        label_vi=f"lưu niên {year} ({view.get('yearName', '')}, can {stem})",
        year=int(year) if year is not None else None,
    )


def cycles(chart: dict) -> list[Cycle]:
    """Every transformation source on this chart: natal, all twelve đại vận, and the viewing year."""
    out: list[Cycle] = []
    natal = natal_cycle(chart)
    if natal:
        out.append(natal)
    out.extend(decade_cycles(chart))
    annual = annual_cycle(chart)
    if annual:
        out.append(annual)
    return out


def cycle_by_id(chart: dict, cycle_id: str) -> Cycle | None:
    return next((c for c in cycles(chart) if c.cycle_id == cycle_id), None)


def current_decade_cycle(chart: dict, period_index: int | None = None) -> Cycle | None:
    """The đại vận a report is about: the one asked for, else the one the reader is living."""
    periods = decade_cycles(chart)
    if not periods:
        return None
    if period_index is not None:
        found = next((c for c in periods if c.index == int(period_index)), None)
        if found:
            return found
    try:
        age = int((chart.get("viewYear") or {}).get("age") or 0)
    except (TypeError, ValueError):
        age = 0
    return next(
        (
            c
            for c in periods
            if c.start_age is not None and c.end_age is not None and c.start_age <= age <= c.end_age
        ),
        periods[0],
    )


def palace_map(chart: dict, layer: str, cycle_id: str | None = None,
               period_index: int | None = None) -> dict[int, str]:
    """``{branch: palace}`` for one layer's cycle — the single source of every palace name.

    Nothing may name a palace any other way. ``derive_palace`` is the one-value form of this.
    """
    if layer == LAYER_NATAL:
        cycle = natal_cycle(chart)
    elif layer == LAYER_ANNUAL:
        cycle = annual_cycle(chart)
    else:
        cycle = (
            cycle_by_id(chart, cycle_id)
            if cycle_id
            else current_decade_cycle(chart, period_index)
        )
    if cycle is None or cycle.menh_branch < 0:
        return {}
    return {branch: _palace_rotation(branch, cycle.menh_branch) for branch in range(12)}


def derive_palace(chart: dict, layer: str, branch: int, cycle_id: str | None = None,
                  period_index: int | None = None) -> str:
    """``palace_map[layer][branch]`` — the only sanctioned way to obtain a palace name."""
    return palace_map(chart, layer, cycle_id, period_index).get(int(branch), "")


# --- §5 Palace tokens: three labels, and nothing else ---------------------------------------------
#
# A palace name may never stand bare in a sentence that makes a transformation claim, and a fused
# layer name ("Mệnh vận") is banned outright: it reads like a palace but is really a palace plus a
# layer, which is exactly the ambiguity that let a đại vận palace be reported as a natal one. Every
# palace reaches prose through one of these three tokens, rendered here rather than by the model.

TOKEN_NATAL = "{palace} gốc"
TOKEN_DECADE = "{palace} của bàn đại vận"
TOKEN_ANNUAL = "Lưu {palace} năm {year}"


def palace_token(layer: str, palace: str, year: int | None = None) -> str:
    """The canonical, layer-qualified way to say a palace name."""
    if not palace:
        return ""
    if layer == LAYER_NATAL:
        return TOKEN_NATAL.format(palace=palace)
    if layer == LAYER_DECADE:
        return TOKEN_DECADE.format(palace=palace)
    if layer == LAYER_ANNUAL:
        return TOKEN_ANNUAL.format(palace=palace, year=year if year is not None else "?")
    return palace


# --- A cung has no name — it has a chi and a role per frame ---------------------------------------
#
# The 2027 defect was not a wrong star, a wrong borrow or a wrong source: every fact underneath the
# sentence was right. It said "mượn Thái Dương, Thái Âm từ **Phu Thê gốc**" about a chart where Sửu
# is Phụ Mẫu on the natal board and Phu Thê on the đại vận 4 board. One cell, two true names, and the
# sentence took the role from one frame and the suffix from the other. Nothing in the data was wrong,
# so nothing in the data could catch it.
#
# The repair is the one recommended by the review and it is structural: **a palace reference is a
# pair (chi, frame), never a bare name**. The renderer prints every frame a chi wears, so the model
# is never left to attach a suffix itself, and :func:`validate_narrative` checks the pair rather than
# the name. A relabel is then a one-word deterministic fix — the conclusion drawn from the fact
# ("gắn với thỏa thuận và phối hợp thân cận") stands, because the fact it rests on never changed.


def branch_frames(chart: dict, branch: int, period_index: int | None = None) -> list[dict]:
    """Every frame's role for one chi: ``[{layer, palace, token, label}]``, natal → decade → annual.

    This is :func:`derive_palace` for all three layers at once. A caller that has a branch and wants
    to *say* something about it must go through here, so a role and its frame can never be separated.
    """
    out: list[dict] = []
    branch = int(branch)
    if branch < 0 or branch > 11:
        return out

    natal = derive_palace(chart, LAYER_NATAL, branch)
    if natal:
        out.append({"layer": LAYER_NATAL, "palace": natal,
                    "token": palace_token(LAYER_NATAL, natal), "label": "nguyên cục"})

    decade = current_decade_cycle(chart, period_index)
    if decade is not None:
        name = derive_palace(chart, LAYER_DECADE, branch, decade.cycle_id)
        if name:
            out.append({"layer": LAYER_DECADE, "palace": name,
                        "token": palace_token(LAYER_DECADE, name), "label": decade.label_vi})

    annual = annual_cycle(chart)
    if annual is not None:
        name = derive_palace(chart, LAYER_ANNUAL, branch)
        if name:
            out.append({"layer": LAYER_ANNUAL, "palace": name,
                        "token": palace_token(LAYER_ANNUAL, name, annual.year),
                        "label": annual.label_vi})
    return out


def branch_frames_text(chart: dict, branch: int, period_index: int | None = None) -> str:
    """``Sửu (Phụ Mẫu gốc; Phu Thê của bàn đại vận; Lưu Quan Lộc năm 2026)`` — for a brief line."""
    frames = branch_frames(chart, branch, period_index)
    if not frames:
        return BRANCH_NAMES_VI[int(branch)] if 0 <= int(branch) <= 11 else ""
    return f"{BRANCH_NAMES_VI[int(branch)]} (" + "; ".join(f["token"] for f in frames) + ")"


def vo_chinh_dieu_sources(chart: dict) -> dict[int, int]:
    """``{branch: facing branch}`` for every palace with no chính tinh — where its stars come from.

    Frame-free on purpose: whether a cell holds a major star is a property of the board, not of the
    layer being read, so the borrow source is the same in every frame. Only the *name* of the source
    changes with the frame, which is precisely the thing that has to be labelled.
    """
    out: dict[int, int] = {}
    for palace in chart.get("palaces") or []:
        if not palace.get("voChinhDieu"):
            continue
        try:
            branch = int(palace.get("branch", -1))
        except (TypeError, ValueError):
            continue
        if 0 <= branch <= 11:
            out[branch] = relations.opposite(branch)
    return out


def _hoa_by_branch(items) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for item in items or []:
        branch = int(item.get("branch", -1))
        if branch < 0:
            continue
        out.setdefault(branch, []).append(item)
    return out


# --- §3, §4 Transformation records: one per (cycle, hóa), never merged ---------------------------


def _palace_stems(chart: dict) -> dict[int, str]:
    """``{branch: palace stem}`` — the stem the palace itself carries under Ngũ Hổ Độn.

    Deliberately a different lookup from a cycle's ``source_stem``. They were one field before, and
    that is a category error: a đại vận's stem *is* its palace's stem, which makes the two look
    interchangeable until a natal or annual transformation lands in that palace and the record claims
    the palace's stem produced it.
    """
    return {
        int(palace.get("branch", -1)): str(palace.get("can") or "")
        for palace in chart.get("palaces") or []
        if int(palace.get("branch", -1)) >= 0
    }


def _cycle_hoa(chart: dict, cycle: Cycle) -> list[dict]:
    """The four transformations of one cycle, as the chart engine resolved them."""
    if cycle.layer == LAYER_NATAL:
        return list(chart.get("tuHoa") or [])
    if cycle.layer == LAYER_ANNUAL:
        return list((chart.get("luuNien") or {}).get("tuHoa") or [])
    for period in chart.get("daiVan") or []:
        if int(period.get("index", -1)) == int(cycle.index or -1):
            return list(period.get("tuHoa") or [])
    return []


def transformation_records(
    chart: dict,
    period_index: int | None = None,
    focus_layer: str | None = None,
    all_periods: bool = False,
) -> list[dict]:
    """Every transformation on this chart as a record that knows where it came from.

    Each record carries ``sourceLayer`` **and** ``sourceCycleId``, so two transformations that look
    identical — a Nhâm đại vận and a Nhâm year both sending Hóa Quyền to Tử Vi — stay two records
    about two different stretches of life. Merging on (star, transformation, stem) is what made them
    one, and a merged record cannot say which decade a sentence is about.

    Every palace name on the record is **derived** (``palace_map[layer][branch]``) and is accompanied
    by its canonical token, so prose never has to build a label. ``focusLayer`` is chosen by the
    calling section — never by the model — and ``emittedPalaceToken`` is the token that section is
    allowed to use.
    """
    stems = _palace_stems(chart)
    natal_map = palace_map(chart, LAYER_NATAL)
    annual_map = palace_map(chart, LAYER_ANNUAL)
    annual = annual_cycle(chart)
    reported = current_decade_cycle(chart, period_index)

    wanted: list[Cycle] = []
    natal = natal_cycle(chart)
    if natal:
        wanted.append(natal)
    if all_periods:
        wanted.extend(decade_cycles(chart))
    elif reported:
        wanted.append(reported)
    if annual:
        wanted.append(annual)

    out: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for cycle in wanted:
        # The decade map a record reports is *its own* cycle for a đại vận transformation, and the
        # reported decade for anything else — a natal hóa still has a decade palace, but only inside
        # a named đại vận, so the record says which one.
        map_cycle = cycle if cycle.layer == LAYER_DECADE else reported
        decade_map = palace_map(
            chart, LAYER_DECADE, map_cycle.cycle_id if map_cycle else None
        )
        for item in _cycle_hoa(chart, cycle):
            star = str(item.get("star") or "")
            label = str(item.get("label") or "")
            branch = int(item.get("branch", -1))
            if not star or not label or branch < 0:
                continue
            key = (cycle.cycle_id, label, star)
            if key in seen:
                continue
            seen.add(key)
            natal_palace = natal_map.get(branch, "")
            decade_palace = decade_map.get(branch, "")
            annual_palace = annual_map.get(branch, "")
            tokens = {
                LAYER_NATAL: palace_token(LAYER_NATAL, natal_palace),
                LAYER_DECADE: palace_token(LAYER_DECADE, decade_palace),
                LAYER_ANNUAL: palace_token(
                    LAYER_ANNUAL, annual_palace, annual.year if annual else None
                ),
            }
            focus = focus_layer or cycle.layer
            out.append(
                {
                    "recordId": f"{cycle.cycle_id}|{HOA_CODES.get(label, label)}|{STAR_CODES.get(star, star)}",
                    "sourceLayer": cycle.layer,
                    "sourceCycleId": cycle.cycle_id,
                    "sourceCycleLabel": cycle.label_vi,
                    # The stem whose tứ hóa table produced this transformation…
                    "transformationSourceStem": cycle.source_stem,
                    # …and the stem of the palace the target star sits in. Two different quantities.
                    "palaceStemAtBranch": stems.get(branch, ""),
                    "transformation": HOA_CODES.get(label, label),
                    "transformationVi": label,
                    "targetStar": star,
                    "targetStarCode": STAR_CODES.get(star, ""),
                    "targetBranch": branch,
                    "targetBranchCode": BRANCH_CODES[branch] if 0 <= branch < 12 else "",
                    "targetBranchVi": str(item.get("branchName") or ""),
                    "natalPalace": natal_palace,
                    "decadePalace": decade_palace,
                    "decadeCycleId": map_cycle.cycle_id if map_cycle else "",
                    "decadeCycleLabel": map_cycle.label_vi if map_cycle else "",
                    "annualPalace": annual_palace,
                    "annualYear": annual.year if annual else None,
                    "annualCycleId": annual.cycle_id if annual else "",
                    "focusLayer": focus,
                    "emittedPalaceToken": tokens.get(focus, ""),
                    "palaceTokens": tokens,
                    "transformationSource": MODULES["transformation_mapping_source"]["id"],
                    "palaceRotationSource": MODULES["palace_rotation_source"]["id"],
                }
            )
    return out


def provenance_trace(
    chart: dict, period_index: int | None = None, focus_layer: str | None = None,
    all_periods: bool = False,
) -> list[dict]:
    """§1 — the audit table: every transformation span, with the whole chain that produced it.

    One row per narrative span that may name a tứ hóa and a palace. It is the artefact to read
    *before* changing anything: if a sentence is wrong, the row it came from says which cycle, which
    stem, which branch and which layer map produced each name.
    """
    rows: list[dict] = []
    for record in transformation_records(chart, period_index, focus_layer, all_periods):
        rows.append(
            {
                "sourceLayer": record["sourceLayer"],
                "sourceCycleId": record["sourceCycleId"],
                "sourceStem": record["transformationSourceStem"],
                "palaceStemAtBranch": record["palaceStemAtBranch"],
                "targetStar": record["targetStar"],
                "targetBranch": record["targetBranchCode"],
                "targetBranchVi": record["targetBranchVi"],
                "transformation": record["transformation"],
                "natalPalace": record["natalPalace"],
                "decadePalace": record["decadePalace"],
                "decadeCycleId": record["decadeCycleId"],
                "annualPalace": record["annualPalace"],
                "annualYear": record["annualYear"],
                "focusLayer": record["focusLayer"],
                "emittedPalaceToken": record["emittedPalaceToken"],
                "narrativeSpanId": "span_"
                + hashlib.sha1(record["recordId"].encode("utf-8")).hexdigest()[:12],
            }
        )
    return rows


def palace_facts(chart: dict, layer: str = LAYER_NATAL, period_index: int | None = None) -> list[Facts]:
    """Build the :class:`Facts` of every palace of one layer, from a chart dict.

    ``layer`` selects which layer's tứ hóa is the *active* transformation set and which palace label
    is the *active* one. The other two layers' palace labels are still filled in on every fact — that
    is the whole point of §9: a record always knows all three names, so a sentence can be checked
    against the one it claims to be using.
    """
    palaces = chart.get("palaces") or []
    if not palaces:
        return []
    # Palace names are derived from the layer maps — never read off a stored "palace" field, and
    # never rotated ad hoc here. One map per layer, one lookup per branch.
    natal_map = palace_map(chart, LAYER_NATAL)
    annual_map = palace_map(chart, LAYER_ANNUAL)
    decade_cycle = current_decade_cycle(chart, period_index)
    decade_map = palace_map(chart, LAYER_DECADE, decade_cycle.cycle_id if decade_cycle else None)
    decade_index = decade_cycle.index if decade_cycle and decade_cycle.index is not None else -1

    period = None
    if decade_cycle is not None:
        period = next(
            (
                p
                for p in chart.get("daiVan") or []
                if int(p.get("index", -1)) == int(decade_cycle.index or -1)
            ),
            None,
        )
    luu = chart.get("luuNien") or {}

    if layer == LAYER_DECADE and period is not None:
        active_hoa = _hoa_by_branch(period.get("tuHoa"))
    elif layer == LAYER_ANNUAL:
        active_hoa = _hoa_by_branch(luu.get("tuHoa"))
    else:
        active_hoa = _hoa_by_branch(chart.get("tuHoa"))

    out: list[Facts] = []
    for palace in palaces:
        branch = int(palace.get("branch", -1))
        if branch < 0:
            continue
        natal_palace = natal_map.get(branch, "")
        decade_palace = decade_map.get(branch, "")
        annual_palace = annual_map.get(branch, "")
        active_palace = {
            LAYER_NATAL: natal_palace,
            LAYER_DECADE: decade_palace,
            LAYER_ANNUAL: annual_palace,
        }.get(layer, natal_palace)

        hoa_here = {item.get("star"): item for item in active_hoa.get(branch, [])}
        stars: dict[str, dict] = {}
        voids: list[str] = []
        for star in palace.get("stars") or []:
            name = str(star.get("name") or "")
            if name in VOID_CODES:
                voids.append(VOID_CODES[name])
                continue
            code = STAR_CODES.get(name)
            if not code:
                continue
            hoa = hoa_here.get(name)
            stars[code] = {
                "name": name,
                "system": "chính tinh" if star.get("kind") == "chính" else "phụ tinh",
                "brightness": BRIGHTNESS_CODES.get(str(star.get("bright") or ""), ""),
                "transformation": HOA_CODES.get(str(hoa.get("label") or ""), "") if hoa else "",
                "transformation_layer": layer if hoa else "",
            }
        out.append(
            Facts(
                branch=branch,
                branch_code=BRANCH_CODES[branch],
                natal_palace=natal_palace,
                decade_palace=decade_palace,
                decade_index=decade_index,
                annual_palace=annual_palace,
                active_palace=active_palace,
                active_layer=layer,
                stars=stars,
                void_modifiers=sorted(set(voids)),
            )
        )
    return out


# --- §5.0 The lifecycle state of a named rule ----------------------------------------------------
#
# A rule used to have exactly one state: present in :data:`RULES`, therefore live. That was enough
# while every registered rule could publish, and stopped being enough the moment one could not: a
# rule whose conclusion the §7 claim contract refuses on every chart is *permanently*
# unpublishable, yet the registry still described it exactly like a rule that publishes every day.
# Nothing in the data said which of the two you were looking at, so the answer lived only in the
# refusal path — which is the same silent ambiguity this codebase removes everywhere else.
#
# A rule therefore declares its own state. Retirement is **declarative and additive**: the rule
# keeps its id, its version, its conditions, its input facts, its provenance and its fixture, and
# :func:`match_rule` still matches it, so canonical facts, records and pattern matches are
# untouched. What changes is that the state is now written down, and :mod:`fate_reader.claims`
# treats a retired rule as unable to license a published conclusion **on its own authority**,
# independently of whatever else happens to refuse it.

#: A rule that may license a conclusion, subject to every other gate.
RULE_STATUS_ACTIVE = "ACTIVE"
#: Withdrawn for good. Kept for history, never published again.
RULE_STATUS_RETIRED = "RETIRED"
#: Withdrawn until an edition-locked source is registered for its proposition. Same effect as
#: ``RETIRED`` today; different intent, and the difference is worth recording rather than losing.
RULE_STATUS_DISABLED_PENDING_DOCTRINE = "DISABLED_PENDING_DOCTRINE"

RULE_STATUSES = (
    RULE_STATUS_ACTIVE,
    RULE_STATUS_RETIRED,
    RULE_STATUS_DISABLED_PENDING_DOCTRINE,
)

#: The states in which a rule may never license a published conclusion.
RULE_STATUSES_UNPUBLISHABLE = (RULE_STATUS_RETIRED, RULE_STATUS_DISABLED_PENDING_DOCTRINE)


# --- §5 Named interaction rules: the whitelist ---------------------------------------------------


@dataclass(frozen=True)
class NamedRule:
    """One rule, with the exact conditions it fires on and the exact claims it may not make.

    Beyond conditions and prose, a rule declares three things the old shape left implicit:
    ``output_type`` (what kind of statement it is entitled to produce), ``allowed_conclusions`` (the
    finite whitelist of conclusions drawn from :data:`CONCLUSIONS` it licenses) and ``exceptions``
    (where it stops, in words, from :data:`EXCEPTIONS`). ``combination_status`` is the canonical
    state of the combination it governs — the field that makes "Khoa giải Kỵ here, two layers there"
    unrepresentable.
    """

    rule_id: str
    rule_version: str
    trigger_conditions: dict
    excluded_conditions: dict
    input_facts: tuple[str, ...]
    result_tags: tuple[str, ...]
    forbidden_claims: tuple[str, ...]
    authority_type: str
    source_id: str
    source_location: str
    narrative_vi: str
    #: What kind of statement this rule may produce (:data:`OUTPUT_TYPES`).
    output_type: str = OUTPUT_TRANSFORMATION_EFFECT
    #: The whitelist of conclusions it licenses (:data:`CONCLUSIONS`).
    allowed_conclusions: tuple[str, ...] = ()
    #: Where it stops, in reviewable words (:data:`EXCEPTIONS`).
    exceptions: tuple[str, ...] = ()
    #: The canonical state of the combination this rule governs (:data:`COMBINATION_STATUSES`).
    combination_status: str = STATUS_SUPPORTED_SYNTHESIS
    #: Which canonical fact families it consumes (:mod:`fate_reader.canon` family names).
    input_families: tuple[str, ...] = ()
    #: For a SCHOOL_DEPENDENT combination: which school this ruleset follows, and why.
    school_choice: str = ""
    #: A short title for the appendix — reader-facing, carries no rule id.
    title_vi: str = ""
    #: The lifecycle state of the rule itself (:data:`RULE_STATUSES`). ``ACTIVE`` unless it has been
    #: retired, in which case the next two fields say why and when.
    rule_status: str = RULE_STATUS_ACTIVE
    #: Why it was retired, in the words a reviewer needs. Empty while ``ACTIVE``.
    retirement_reason: str = ""
    #: The date the state changed, ISO ``YYYY-MM-DD``. Empty while ``ACTIVE``.
    retired_at: str = ""

    @property
    def publishable(self) -> bool:
        """Whether this rule's state permits it to license a published conclusion at all."""
        return self.rule_status not in RULE_STATUSES_UNPUBLISHABLE

    def to_dict(self) -> dict:
        return {
            "ruleId": self.rule_id,
            "ruleVersion": self.rule_version,
            "triggerConditions": self.trigger_conditions,
            "excludedConditions": self.excluded_conditions,
            "inputFacts": list(self.input_facts),
            "resultTags": list(self.result_tags),
            "forbiddenClaims": list(self.forbidden_claims),
            "authorityType": self.authority_type,
            "sourceId": self.source_id,
            "sourceLocation": self.source_location,
            "narrativeVi": self.narrative_vi,
            "outputType": self.output_type,
            "allowedConclusions": list(self.allowed_conclusions),
            "exceptions": list(self.exceptions),
            "combinationStatus": self.combination_status,
            "inputFamilies": list(self.input_families),
            "schoolChoice": self.school_choice,
            "titleVi": self.title_vi,
            "ruleStatus": self.rule_status,
            "retirementReason": self.retirement_reason,
            "retiredAt": self.retired_at,
        }


_CO_CU_MAO = NamedRule(
    rule_id="CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN",
    rule_version="1.0",
    trigger_conditions={
        "palace": "DIEN_TRACH",
        "layer": LAYER_NATAL,
        "branch": "MAO",
        "stars": {
            "THIEN_CO": {"brightness": "MIEU", "transformation": "HOA_KHOA"},
            "CU_MON": {"brightness": "MIEU", "transformation": "HOA_KY"},
        },
        "void": {"TRIET": True},
    },
    excluded_conditions={
        # A different palace, layer or branch is a different case and must get its own rule — the
        # whole reason the old engine over-generalised was that it had none of these.
        "void": {"TUAN": True},
    },
    input_facts=(
        "THIEN_CO@MAO:MIEU:HOA_KHOA",
        "CU_MON@MAO:MIEU:HOA_KY",
        "DIEN_TRACH",
        "NATAL",
        "TRIET",
    ),
    result_tags=(
        "planning_capacity",
        "verbal_or_document_friction",
        "revision_required",
        "negotiation_required",
        "resolution_through_records_and_evidence",
        "non_linear_manifestation",
    ),
    forbidden_claims=(
        "guaranteed_financial_loss",
        "guaranteed_no_loss",
        "automatic_legal_or_sales_career",
        "hoa_khoa_completely_cancels_hoa_ky",
        "triet_always_means_only_delay",
    ),
    # Combining a Vietnamese brightness table with a Trung Châu tứ hóa table is a **product**
    # decision. It is labelled as such, and is deliberately NOT labelled TEXTUAL_DOCTRINE.
    authority_type=AUTHORITY_CROSS_SOURCE_PRODUCT_SYNTHESIS,
    source_id="FR_CROSS_SOURCE_SYNTHESIS_2.1",
    source_location=SOURCE_PENDING,
    narrative_vi=(
        "Việc nhà cửa, tài sản hoặc thỏa thuận gia đình dễ phát sinh tranh luận và phải sửa hồ sơ "
        "hoặc phương án. Thiên Cơ Hóa Khoa cho đường xử lý qua kế hoạch, dữ liệu và giấy tờ rõ; "
        "Triệt khiến tiến trình khó đi thẳng ngay từ lần đầu."
    ),
    output_type=OUTPUT_TRANSFORMATION_EFFECT,
    allowed_conclusions=(
        "planning_and_documentation_path",
        "revision_and_negotiation",
        "non_linear_progress",
    ),
    exceptions=(
        "not_when_conflicting_void_present",
        "not_for_other_palaces",
        "not_for_other_layers",
        "no_cancellation_language",
    ),
    combination_status=STATUS_SUPPORTED_SYNTHESIS,
    input_families=("transformation", "void_position", "palace_mapping"),
    title_vi="Cơ – Cự tại Mão, Khoa và Kỵ cùng cung Điền Trạch có Triệt",
    # Retired 2026-08-18. The rule is real, its input facts are real and its conditions are exact —
    # what it lacks is an edition-locked source for the *effect* it proposes, so the §7 claim
    # contract has refused its conclusion on every chart since S2.8. Leaving it ``ACTIVE`` while it
    # could never publish described it as something it was not; this says so in the data instead.
    # Nothing else about it moves: id, version, conditions, facts, provenance and fixture all stay.
    rule_status=RULE_STATUS_DISABLED_PENDING_DOCTRINE,
    retirement_reason=(
        "No edition-locked doctrinal support for the effect/synthesis proposition."
    ),
    retired_at="2026-08-18",
)


# --- Geometry rules: matched against canonical facts, never against a palace's star list -----------
#
# These three consume :mod:`fate_reader.canon` facts. They are in the same registry as the palace
# rules — there is exactly one registry — and are kept apart from ``match_rule`` by ``output_type``,
# because they are not answers to "what is in this palace".

_KINH_DA_FLANK = NamedRule(
    rule_id="RULE_KINH_DA_FLANK_PALACE_v1",
    rule_version="1.0",
    trigger_conditions={"factFamily": "flanked_branch", "pair": "KINH_DA", "sameBoard": True},
    excluded_conditions={"mixedBoards": True},
    input_facts=("flanked_branch:KINH_DA", "star_position:KINH_DUONG", "star_position:DA_LA"),
    result_tags=("friction", "obstruction"),
    forbidden_claims=("guaranteed_financial_loss", "brightness_derived_verdict", "tu_vi_scalar_score"),
    authority_type=AUTHORITY_TEXTUAL_DOCTRINE,
    source_id="VAN_DANG_THAI_THU_LANG_TU_VI_DAU_SO_TAN_BIEN",
    source_location=SOURCE_PENDING,
    narrative_vi=(
        "Địa chi này bị Kình Dương và Đà La kẹp hai bên, nên việc gì đi qua đó cũng chịu sức ép từ "
        "cả hai phía và ít khi được thuận cả đôi đường."
    ),
    output_type=OUTPUT_PALACE_GEOMETRY,
    allowed_conclusions=("pressure_from_both_sides", "requires_layer_qualified_palace"),
    exceptions=("not_across_boards", "no_cancellation_language"),
    combination_status=STATUS_SUPPORTED_SYNTHESIS,
    input_families=("flanked_branch", "star_position"),
    title_vi="Thế giáp Kình Dương – Đà La quanh một địa chi",
)

_PALACE_LAYER_RESOLUTION = NamedRule(
    rule_id="RULE_PALACE_LAYER_RESOLUTION_v1",
    rule_version="1.0",
    trigger_conditions={"factFamily": "palace_mapping"},
    excluded_conditions={},
    input_facts=("palace_mapping:NATAL", "palace_mapping:DECADE", "palace_mapping:ANNUAL"),
    result_tags=("layer_scoped_reading",),
    forbidden_claims=("cross_layer_cancellation",),
    authority_type=AUTHORITY_TEXTUAL_DOCTRINE,
    source_id="FR_PALACE_ROTATION_NGHICH_v1.0",
    source_location=SOURCE_PENDING,
    narrative_vi=(
        "Một địa chi mang tên cung khác nhau ở từng lớp, nên mỗi câu phải nói rõ đang đọc lớp nào "
        "trước khi gọi tên cung."
    ),
    output_type=OUTPUT_PALACE_RESOLUTION,
    allowed_conclusions=("requires_layer_qualified_palace", "state_fact_only"),
    exceptions=("not_for_other_layers",),
    combination_status=STATUS_SUPPORTED_SYNTHESIS,
    input_families=("palace_mapping",),
    title_vi="Một địa chi, mỗi lớp một tên cung",
)

_BRANCH_LIU_HE = NamedRule(
    rule_id="RULE_BRANCH_LIU_HE_v1",
    rule_version="1.0",
    trigger_conditions={"factFamily": "branch_relation", "relation": "LIU_HE"},
    excluded_conditions={},
    input_facts=("branch_relation:LIU_HE",),
    result_tags=("coordination",),
    forbidden_claims=("tu_vi_scalar_score", "guaranteed_no_loss"),
    authority_type=AUTHORITY_TEXTUAL_DOCTRINE,
    source_id="FR_BRANCH_RELATION_CANONICAL_v1.0",
    source_location=SOURCE_PENDING,
    narrative_vi=(
        "Hai địa chi này ở thế lục hợp, thiên về phối hợp và ràng buộc lẫn nhau hơn là đối đầu."
    ),
    output_type=OUTPUT_BRANCH_RELATION,
    allowed_conclusions=("coordination_between_branches", "relation_named_by_engine"),
    exceptions=("no_school_transfer",),
    combination_status=STATUS_SUPPORTED_SYNTHESIS,
    input_families=("branch_relation",),
    title_vi="Quan hệ lục hợp giữa hai địa chi",
)

# --- The two contested combinations, decided once ---------------------------------------------------
#
# Both of these were being read two different ways inside one document. They now carry a rule whose
# whole content is "read these apart", so the *absence* of a merge is itself a named, sourced decision
# rather than a gap someone will fill with an ``if`` next time.

_HUA_KE_HUA_JI_SAME_PALACE = NamedRule(
    rule_id="RULE_HUA_KE_HUA_JI_SAME_PALACE_v1",
    rule_version="1.0",
    trigger_conditions={
        "sameCell": True,
        "transformations": ("HOA_KHOA", "HOA_KY"),
    },
    excluded_conditions={},
    input_facts=("transformation:HOA_KHOA", "transformation:HOA_KY"),
    result_tags=("interaction_unresolved", "constraint_theme_activated"),
    forbidden_claims=(
        "hoa_khoa_completely_cancels_hoa_ky",
        "guaranteed_no_loss",
        "cross_layer_cancellation",
    ),
    authority_type=AUTHORITY_PRODUCT_POLICY,
    source_id="FR_CROSS_SOURCE_SYNTHESIS_2.1",
    source_location=SOURCE_PENDING,
    narrative_vi=(
        "Hóa Khoa và Hóa Kỵ cùng ở một chỗ là hai lớp ảnh hưởng riêng: một bên cho đường xử lý bằng "
        "danh tiếng, giấy tờ và người giúp; một bên là ràng buộc phải giải quyết. Bản luận này đọc "
        "hai lớp đó tách nhau, không coi Khoa xóa được Kỵ."
    ),
    output_type=OUTPUT_SEPARATE_READ,
    allowed_conclusions=("read_layers_separately", "state_fact_only"),
    exceptions=("no_school_transfer", "no_cancellation_language"),
    combination_status=STATUS_SCHOOL_DEPENDENT,
    input_families=("transformation", "palace_mapping"),
    school_choice=(
        "Có phái đọc “Khoa giải Kỵ”, có phái đọc hai lớp độc lập. Preset này chọn ĐỌC ĐỘC LẬP và áp "
        "dụng nhất quán ở mọi mục, vì kết luận hóa giải không tái lập được giữa các nguồn đang dùng."
    ),
    title_vi="Hóa Khoa và Hóa Kỵ cùng một cung",
)

_PHU_QUAN_TUAN_SEPARATE_READ = NamedRule(
    rule_id="RULE_PHU_QUAN_TUAN_SEPARATE_READ_v1",
    rule_version="1.0",
    trigger_conditions={"sameCell": True, "stars": ("PHA_QUAN",), "voids": ("TUAN",)},
    excluded_conditions={},
    input_facts=("star_position:PHA_QUAN", "void_position:TUAN"),
    result_tags=("interaction_unresolved", "instability"),
    forbidden_claims=("triet_always_means_only_delay", "tu_vi_scalar_score"),
    authority_type=AUTHORITY_PRODUCT_POLICY,
    source_id="FR_TUAN_TRIET_INTERPRETATION_v1.0",
    source_location=SOURCE_PENDING,
    narrative_vi=(
        "Cung có Phá Quân thiên về thay đổi và tái cấu trúc. Cung đó đồng thời có Tuần, là một lớp "
        "ảnh hưởng riêng. Hai điều này được đọc tách nhau."
    ),
    output_type=OUTPUT_SEPARATE_READ,
    allowed_conclusions=("read_layers_separately", "state_fact_only"),
    exceptions=("no_school_transfer", "no_cancellation_language"),
    combination_status=STATUS_SEPARATE_READ,
    input_families=("star_position", "void_position"),
    title_vi="Phá Quân cùng cung với Tuần",
)

#: The whole whitelist. Adding an entry is a deliberate act with a source; a combination that is not
#: here returns :data:`NO_SYNTHESIS_RULE` (§12) and is read layer by layer.
#:
#: **A retired rule stays in here.** Deleting it would take its id, its provenance and its fixture
#: with it, and an id that no longer resolves cannot be audited — the historical claims, records and
#: refusals that name it would point at nothing. Retirement is a state (:data:`RULE_STATUSES`), not
#: a deletion.
RULES: dict[str, NamedRule] = {
    rule.rule_id: rule
    for rule in (
        _CO_CU_MAO,
        _KINH_DA_FLANK,
        _PALACE_LAYER_RESOLUTION,
        _BRANCH_LIU_HE,
        _HUA_KE_HUA_JI_SAME_PALACE,
        _PHU_QUAN_TUAN_SEPARATE_READ,
    )
}


#: The migration record for every rule whose state has changed. This is the audit history the
#: retirement must not lose: what the rule was before, what it is now, why, and what was
#: deliberately left alone. It is data rather than a comment so a package or a report can print it.
RULE_RETIREMENTS: tuple[dict, ...] = (
    {
        "migrationId": "FR_RULE_RETIREMENT_2026_08_18_01",
        "ruleId": "CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN",
        "ruleVersion": "1.0",
        "fromStatus": RULE_STATUS_ACTIVE,
        "toStatus": RULE_STATUS_DISABLED_PENDING_DOCTRINE,
        "reason": "No edition-locked doctrinal support for the effect/synthesis proposition.",
        "decidedAt": "2026-08-18",
        "priorAuthorityType": AUTHORITY_CROSS_SOURCE_PRODUCT_SYNTHESIS,
        "priorSourceId": "FR_CROSS_SOURCE_SYNTHESIS_2.1",
        "priorSourceLocation": SOURCE_PENDING,
        "priorCombinationStatus": STATUS_SUPPORTED_SYNTHESIS,
        "combinationKey": "THIEN_CO_KHOA+CU_MON_KY@MAO_DIEN_TRACH_TRIET",
        "regressionFixture": "6/5/1987 10:00 nữ — the S2.8 canary chart",
        # What was deliberately *not* touched, so a later reader can tell an omission from a choice.
        "preserved": (
            "rule id", "rule version", "trigger and excluded conditions", "input facts",
            "result tags", "forbidden claims", "prior provenance (authority, source id, location)",
            "combination entry", "regression fixture", "match behaviour",
        ),
        "semanticEffect": (
            "None. The conclusion was already refused on every chart by the §7 claim contract "
            "(INTERPRETATION_ASSERTED_ON_PENDING_SOURCE); retirement records the state and adds an "
            "independent publication gate that does not depend on that refusal continuing to fire."
        ),
    },
)


def rule_status(rule_id: str) -> str:
    """The declared state of a rule. An unknown id is ``ACTIVE`` — it licenses nothing anyway."""
    rule = RULES.get(str(rule_id or ""))
    return rule.rule_status if rule is not None else RULE_STATUS_ACTIVE


def rule_is_retired(rule_id: str) -> bool:
    """Whether this rule's declared state forbids it licensing a published conclusion."""
    return rule_status(rule_id) in RULE_STATUSES_UNPUBLISHABLE


def retired_rules() -> dict[str, dict]:
    """Every retired rule, with the reason and date — for a package, a report or an audit."""
    return {
        rule_id: {
            "ruleId": rule_id,
            "ruleStatus": rule.rule_status,
            "retirementReason": rule.retirement_reason,
            "retiredAt": rule.retired_at,
        }
        for rule_id, rule in RULES.items()
        if rule.rule_status in RULE_STATUSES_UNPUBLISHABLE
    }


def retirement_record(rule_id: str) -> dict:
    """The migration record for one retired rule, or ``{}`` if it was never retired."""
    for record in RULE_RETIREMENTS:
        if record["ruleId"] == str(rule_id or ""):
            return dict(record)
    return {}

#: Which rules :func:`match_rule` may return. The others are matched against canonical facts by
#: :func:`fate_reader.canon`-fed matchers, so a palace's star list can never fire a geometry rule.
_FACTS_MATCHED_OUTPUTS = (OUTPUT_TRANSFORMATION_EFFECT,)

#: The condition keys :func:`_conditions_hold` understands. Anything else fails the match closed —
#: a rule whose conditions this matcher cannot read must never be treated as satisfied.
_KNOWN_CONDITION_KEYS = frozenset({"layer", "palace", "branch", "stars", "void"})


def _star_matches(spec: dict, star: dict | None) -> bool:
    if star is None:
        return False
    for key, wanted in spec.items():
        if key == "brightness" and star.get("brightness") != wanted:
            return False
        if key == "transformation" and star.get("transformation") != wanted:
            return False
    return True


def _conditions_hold(rule_conditions: dict, facts: Facts) -> bool:
    """Whether every trigger condition of a rule is satisfied by ``facts`` — all of them, exactly.

    **Fails closed on a condition it does not understand.** A geometry rule's conditions
    (``factFamily``, ``pair``, ``relation``) are meaningless here, and silently ignoring them would
    make such a rule fire on every palace in the chart — the precise over-generalisation the named
    registry exists to prevent.
    """
    if set(rule_conditions) - _KNOWN_CONDITION_KEYS:
        return False
    if "layer" in rule_conditions and facts.active_layer != rule_conditions["layer"]:
        return False
    if "palace" in rule_conditions and facts.active_palace_code != rule_conditions["palace"]:
        return False
    if "branch" in rule_conditions and facts.branch_code != rule_conditions["branch"]:
        return False
    for code, spec in (rule_conditions.get("stars") or {}).items():
        if not _star_matches(spec, facts.stars.get(code)):
            return False
    for void, wanted in (rule_conditions.get("void") or {}).items():
        present = void in facts.void_modifiers
        if bool(wanted) != present:
            return False
    return True


def _excluded(rule: NamedRule, facts: Facts) -> bool:
    """Whether any excluded condition is present. Excluded conditions are OR — any one blocks."""
    excluded = rule.excluded_conditions or {}
    if excluded.get("layer") and facts.active_layer == excluded["layer"]:
        return True
    if excluded.get("palace") and facts.active_palace_code == excluded["palace"]:
        return True
    if excluded.get("branch") and facts.branch_code == excluded["branch"]:
        return True
    for void, wanted in (excluded.get("void") or {}).items():
        if bool(wanted) and void in facts.void_modifiers:
            return True
    for code, spec in (excluded.get("stars") or {}).items():
        if _star_matches(spec, facts.stars.get(code)):
            return True
    return False


def match_rule(facts: Facts) -> NamedRule | None:
    """The one named rule these facts fire, or ``None`` — never a "close enough" match."""
    for rule in RULES.values():
        if rule.output_type not in _FACTS_MATCHED_OUTPUTS:
            continue
        if _conditions_hold(rule.trigger_conditions, facts) and not _excluded(rule, facts):
            return rule
    return None


# --- §4 Canonical combination states, and the licence that enforces them --------------------------
#
# ``COMBINATIONS`` is the answer to "what does this ruleset do when these things meet?", asked once
# and answered once. A combination is keyed on canonical codes, never on prose, and every entry
# names the rule that carries the decision. ``SCHOOL_DEPENDENT`` entries additionally record the
# school this ruleset follows and why — a decision with a source, not a default.

COMBINATIONS: dict[str, dict] = {
    "HOA_KHOA+HOA_KY@SAME_CELL": {
        "status": STATUS_SCHOOL_DEPENDENT,
        "decision": STATUS_SEPARATE_READ,
        "rule_id": "RULE_HUA_KE_HUA_JI_SAME_PALACE_v1",
        "label_vi": "Hóa Khoa gặp Hóa Kỵ cùng một cung",
    },
    "PHA_QUAN+TUAN@SAME_CELL": {
        "status": STATUS_SEPARATE_READ,
        "decision": STATUS_SEPARATE_READ,
        "rule_id": "RULE_PHU_QUAN_TUAN_SEPARATE_READ_v1",
        "label_vi": "Phá Quân cùng cung với Tuần",
    },
    "KINH_DUONG+DA_LA@FLANK": {
        "status": STATUS_SUPPORTED_SYNTHESIS,
        "decision": STATUS_SUPPORTED_SYNTHESIS,
        "rule_id": "RULE_KINH_DA_FLANK_PALACE_v1",
        "label_vi": "Kình Dương và Đà La giáp một địa chi",
    },
    "BRANCH+BRANCH@LIU_HE": {
        "status": STATUS_SUPPORTED_SYNTHESIS,
        "decision": STATUS_SUPPORTED_SYNTHESIS,
        "rule_id": "RULE_BRANCH_LIU_HE_v1",
        "label_vi": "Hai địa chi ở thế lục hợp",
    },
    "BRANCH+LAYER@PALACE_NAME": {
        "status": STATUS_SUPPORTED_SYNTHESIS,
        "decision": STATUS_SUPPORTED_SYNTHESIS,
        "rule_id": "RULE_PALACE_LAYER_RESOLUTION_v1",
        "label_vi": "Gọi tên cung của một địa chi theo từng lớp",
    },
    "THIEN_CO_KHOA+CU_MON_KY@MAO_DIEN_TRACH_TRIET": {
        "status": STATUS_SUPPORTED_SYNTHESIS,
        "decision": STATUS_SUPPORTED_SYNTHESIS,
        "rule_id": "CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN",
        "label_vi": "Cơ – Cự tại Mão, Khoa và Kỵ trong Điền Trạch có Triệt",
    },
}

#: What the engine answers for a combination nobody has ruled on. Stated as data so the "no rule"
#: path is a first-class state rather than a missing key.
UNKNOWN_COMBINATION = {
    "status": STATUS_NO_RULE,
    "decision": STATUS_SEPARATE_READ,
    "rule_id": NO_SYNTHESIS_RULE,
    "label_vi": "tổ hợp chưa có quy tắc được dẫn nguồn",
}


def combination_key(left: str, right: str, context: str) -> str:
    """``LEFT+RIGHT@CONTEXT`` with the two sides ordered, so one combination has one key."""
    first, second = sorted((str(left or ""), str(right or "")))
    return f"{first}+{second}@{str(context or '')}"


def combination_state(key: str) -> dict:
    """The canonical state of one combination — never an ad-hoc answer, never ``None``.

    The returned dict always carries ``status``, ``decision``, ``rule_id``, ``label_vi`` and the
    ruleset that decided, so a caller can print the decision without looking anything else up.
    """
    entry = COMBINATIONS.get(key) or UNKNOWN_COMBINATION
    rule = RULES.get(entry["rule_id"])
    return {
        **entry,
        "key": key,
        "rulesetId": RULESET_ID,
        "rulesetVersion": RULESET_VERSION,
        "ruleVersion": rule.rule_version if rule else "-",
        "sourceId": rule.source_id if rule else MODULES["synthesis_policy"]["id"],
        "authorityType": rule.authority_type if rule else AUTHORITY_PRODUCT_POLICY,
        "schoolChoice": rule.school_choice if rule else "",
        "allowedConclusions": list(rule.allowed_conclusions) if rule else ["read_layers_separately"],
    }


@dataclass(frozen=True)
class SynthesisLicence:
    """Whether two or more facts may be joined into one conclusion, and on whose authority.

    This is item 3 of the redesign and the reason it is a dataclass rather than a prompt line: the
    prompt already said "do not merge without a rule", and prose in a prompt is advice. A licence is
    checked in :func:`synthesize`, reported on every record, and audited by
    :func:`audit_synthesis` — so an unlicensed merge cannot reach the narrative layer at all.
    """

    granted: bool
    status: str
    combination_key: str
    rule_id: str
    fact_ids: tuple[str, ...]
    allowed_conclusions: tuple[str, ...]
    reason_vi: str
    ruleset_id: str = RULESET_ID

    def to_dict(self) -> dict:
        return {
            "granted": self.granted,
            "status": self.status,
            "combinationKey": self.combination_key,
            "ruleId": self.rule_id,
            "factIds": list(self.fact_ids),
            "allowedConclusions": list(self.allowed_conclusions),
            "reasonVi": self.reason_vi,
            "rulesetId": self.ruleset_id,
        }


#: The single fact case. A conclusion resting on one fact needs no synthesis rule — it is a reading
#: of that fact, and the fact's own source already stands behind it.
SINGLE_FACT = "SINGLE_FACT"


def synthesis_licence(
    fact_ids: "list[str] | tuple[str, ...]",
    combination: str = "",
    rule_id: str = "",
) -> SynthesisLicence:
    """May a conclusion be drawn from these facts, and under which rule?

    The contract, in one place:

    - **Fewer than two facts** → granted, ``SINGLE_FACT``. Nothing was joined.
    - **Two or more** → granted only when a named rule governs the combination *and* its
      ``combination_status`` is :data:`STATUS_SUPPORTED_SYNTHESIS`. A ``SEPARATE_READ`` or
      ``SCHOOL_DEPENDENT``-resolved-to-separate combination is **refused**, with the facts handed
      back to be read one at a time; ``NO_RULE`` is refused for the same reason and says so.
    """
    facts = tuple(dict.fromkeys(str(f) for f in fact_ids if f))
    if len(facts) < 2:
        return SynthesisLicence(
            granted=True,
            status=SINGLE_FACT,
            combination_key=combination,
            rule_id=rule_id or SINGLE_FACT,
            fact_ids=facts,
            allowed_conclusions=("state_fact_only",),
            reason_vi="Kết luận chỉ dựa trên một dữ kiện, không có phép ghép nào xảy ra.",
        )

    state = combination_state(combination) if combination else dict(UNKNOWN_COMBINATION, key="")
    rule = RULES.get(rule_id or state.get("rule_id") or "")
    if rule is not None and rule.combination_status == STATUS_SUPPORTED_SYNTHESIS:
        return SynthesisLicence(
            granted=True,
            status=STATUS_SUPPORTED_SYNTHESIS,
            combination_key=state.get("key", combination),
            rule_id=rule.rule_id,
            fact_ids=facts,
            allowed_conclusions=tuple(rule.allowed_conclusions),
            reason_vi=f"Có quy tắc tổng hợp được dẫn nguồn cho tổ hợp này ({rule.title_vi or rule.rule_id}).",
        )

    if rule is not None:
        decision = state.get("decision", STATUS_SEPARATE_READ)
        return SynthesisLicence(
            granted=False,
            status=rule.combination_status,
            combination_key=state.get("key", combination),
            rule_id=rule.rule_id,
            fact_ids=facts,
            allowed_conclusions=tuple(rule.allowed_conclusions) or ("read_layers_separately",),
            reason_vi=(
                "Tổ hợp này đã được quyết định là "
                + ("đọc rời từng dữ kiện" if decision == STATUS_SEPARATE_READ else decision)
                + ", nên không được ghép thành một kết luận."
            ),
        )

    return SynthesisLicence(
        granted=False,
        status=STATUS_NO_RULE,
        combination_key=state.get("key", combination),
        rule_id=NO_SYNTHESIS_RULE,
        fact_ids=facts,
        allowed_conclusions=("read_layers_separately",),
        reason_vi=(
            "Chưa có quy tắc tổng hợp được dẫn nguồn cho tổ hợp này, nên các dữ kiện được đọc riêng."
        ),
    )


def audit_synthesis(records: "list[dict]") -> list[dict]:
    """Every record whose conclusion is not covered by the licence it claims.

    Cheap to run and run everywhere: the export gate, the synthesis endpoint and the invariant check
    all call it, so an unlicensed merge is caught wherever it is produced rather than only where it
    was expected.
    """
    out: list[dict] = []
    for record in records:
        licence = record.get("synthesisLicence") or {}
        fact_ids = licence.get("factIds") or record.get("factIds") or []
        merged = len(fact_ids) > 1
        named = record.get("ruleId") not in (NO_SYNTHESIS_RULE, "", None)
        if merged and named and not licence.get("granted"):
            out.append(
                {
                    "code": VIOLATION_UNLICENSED_SYNTHESIS,
                    "ruleId": record.get("ruleId"),
                    "narrativeSpanId": record.get("narrativeSpanId"),
                    "factIds": list(fact_ids),
                    "message": (
                        "Bản ghi ghép nhiều dữ kiện nhưng giấy phép tổng hợp không được cấp: "
                        f"{licence.get('reasonVi') or 'không có lý do'}"
                    ),
                }
            )
        if named and not licence:
            out.append(
                {
                    "code": VIOLATION_UNLICENSED_SYNTHESIS,
                    "ruleId": record.get("ruleId"),
                    "narrativeSpanId": record.get("narrativeSpanId"),
                    "factIds": list(fact_ids),
                    "message": "Bản ghi có rule_id nhưng không mang giấy phép tổng hợp nào.",
                }
            )
    return out


# --- §10 Synthesis records: everything a sentence must be traceable to ----------------------------


@dataclass
class SynthesisRecord:
    """One synthesis decision, with the whole provenance chain attached."""

    rule_id: str
    rule_version: str
    ruleset_id: str
    stars: list[str]
    star_systems: list[str]
    branch: int
    branch_code: str
    natal_palace: str
    decade_palace: str
    annual_palace: str
    active_palace: str
    active_layer: str
    #: The đại vận ``decade_palace`` belongs to. Without it a decade palace name is unresolvable.
    decade_index: int
    brightness_values: dict
    brightness_source: str
    transformations: dict
    transformation_layer: str
    transformation_source: str
    co_stars: list[str]
    void_modifiers: list[str]
    relation_type: str
    input_facts: list[str]
    result_tags: list[str]
    forbidden_claims: list[str]
    unresolved_conflicts: list[str]
    authority_type: str
    source_id: str
    source_location: str
    narrative_span_id: str
    narrative_vi: str
    #: The canonical facts this record rests on, by ``fact_id``. Empty is legal only for a record
    #: built from a palace's own star list before the canonical layer existed.
    fact_ids: list[str] = field(default_factory=list)
    #: The combination this record is an answer to, and the state the ruleset assigns it.
    combination_key: str = ""
    combination_status: str = STATUS_NO_RULE
    #: The licence, as data. ``granted`` false means the layers below **must** be read apart.
    synthesis_licence: dict = field(default_factory=dict)
    #: One sentence per fact, for the un-licensed case. The narrative layer renders these instead of
    #: a merged conclusion, which is what makes the refusal visible rather than merely intended.
    separate_readings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ruleId": self.rule_id,
            "ruleVersion": self.rule_version,
            "rulesetId": self.ruleset_id,
            "stars": list(self.stars),
            "starSystems": list(self.star_systems),
            "branch": self.branch,
            "branchCode": self.branch_code,
            "natalPalace": self.natal_palace,
            "decadePalace": self.decade_palace,
            "annualPalace": self.annual_palace,
            "activePalace": self.active_palace,
            "activeLayer": self.active_layer,
            "decadeIndex": self.decade_index,
            "brightnessValues": dict(self.brightness_values),
            "brightnessSource": self.brightness_source,
            "transformations": dict(self.transformations),
            "transformationLayer": self.transformation_layer,
            "transformationSource": self.transformation_source,
            "coStars": list(self.co_stars),
            "voidModifiers": list(self.void_modifiers),
            "relationType": self.relation_type,
            "inputFacts": list(self.input_facts),
            "resultTags": list(self.result_tags),
            "forbiddenClaims": list(self.forbidden_claims),
            "unresolvedConflicts": list(self.unresolved_conflicts),
            "authorityType": self.authority_type,
            "sourceId": self.source_id,
            "sourceLocation": self.source_location,
            "narrativeSpanId": self.narrative_span_id,
            "narrativeVi": self.narrative_vi,
            "factIds": list(self.fact_ids),
            "combinationKey": self.combination_key,
            "combinationStatus": self.combination_status,
            "synthesisLicence": dict(self.synthesis_licence),
            "separateReadings": list(self.separate_readings),
        }


def _span_id(facts: Facts, rule_id: str) -> str:
    """A stable id for the narrative span this record owns.

    Derived from the facts and the rule, so regenerating the same chart produces the same id and a
    rule change can find every sentence that depended on the old one.
    """
    payload = "|".join(
        [
            rule_id,
            facts.active_layer,
            facts.branch_code,
            facts.active_palace,
            ",".join(
                f"{code}:{star.get('brightness', '')}:{star.get('transformation', '')}"
                for code, star in sorted(facts.stars.items())
            ),
            ",".join(facts.void_modifiers),
        ]
    )
    return "span_" + hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]


def _separate_reading_list(facts: Facts) -> list[str]:
    """One sentence per fact — what a refused licence produces instead of a merged conclusion."""
    bits: list[str] = []
    for code, star in sorted(facts.stars.items()):
        name = star["name"]
        if star.get("brightness"):
            bits.append(
                f"{name} tại {facts.branch_code} có trạng thái "
                f"{_brightness_word(star['brightness'])} theo bảng độ sáng đang dùng."
            )
        if star.get("transformation"):
            bits.append(
                f"{name} nhận {HOA_NAMES.get(star['transformation'], star['transformation'])} ở lớp "
                f"{LAYER_WORD_VI.get(star.get('transformation_layer') or facts.active_layer, '')}."
            )
    for void in facts.void_modifiers:
        bits.append(f"Cung đồng thời có modifier {void}.")
    return bits


def _fact_ids(facts: Facts) -> list[str]:
    """The canonical ``fact_id`` s underneath one palace's facts.

    Written in :mod:`fate_reader.canon`'s grammar rather than by importing it, so the synthesis layer
    keeps its one-way dependency. The two spellings are asserted identical by the invariant checks —
    two spellings of one id would break every trace, silently.
    """
    ids: list[str] = []
    for code, star in sorted(facts.stars.items()):
        ids.append(f"star_position:{code}={facts.branch_code}")
        if star.get("transformation"):
            layer = star.get("transformation_layer") or facts.active_layer
            ids.append(
                f"transformation:{star['transformation']}@{code}@{layer}={facts.branch_code}"
            )
    for void in facts.void_modifiers:
        ids.append(f"void_position:{void}={facts.branch_code}")
    return ids


def _combination_for(facts: Facts, rule: NamedRule | None) -> str:
    """The canonical combination key these facts pose a question about.

    A rule that fired names its own combination. Otherwise the key is derived from what actually
    coincides in the cell — two transformations, or a star with a void modifier — so the contested
    pairs land on their entry in :data:`COMBINATIONS` instead of falling through to "no rule".
    """
    if rule is not None:
        for key, entry in COMBINATIONS.items():
            if entry["rule_id"] == rule.rule_id:
                return key
    hoa = sorted(
        {star["transformation"] for star in facts.stars.values() if star.get("transformation")}
    )
    if len(hoa) >= 2:
        return combination_key(hoa[0], hoa[1], "SAME_CELL")
    if facts.void_modifiers:
        for code in sorted(facts.stars):
            key = combination_key(code, facts.void_modifiers[0], "SAME_CELL")
            if key in COMBINATIONS:
                return key
    return ""


def _layered_narrative(facts: Facts) -> str:
    """§12's fallback prose: each layer read on its own, and the missing rule stated outright."""
    bits = _separate_reading_list(facts)
    bits.append(
        "Ruleset hiện chưa có quy tắc tổng hợp được dẫn nguồn cho toàn bộ tổ hợp này, nên các lớp "
        "được đọc độc lập."
    )
    return " ".join(bits)


def _brightness_word(code: str) -> str:
    for word, value in BRIGHTNESS_CODES.items():
        if value == code:
            return word
    return code


def synthesize(facts: Facts, relation_type: str = REL_SAME_LAYER_SAME_PALACE) -> SynthesisRecord:
    """Turn one palace's facts into a record — either a named rule's, or ``NO_SYNTHESIS_RULE``.

    Every record carries the canonical facts it rests on, the state the ruleset assigns their
    combination, and the licence that state produced. A refused licence also carries
    ``separate_readings`` — one sentence per fact — so the refusal is something the reading *does*,
    not something the prompt merely asks for.
    """
    rule = match_rule(facts)
    fact_ids = _fact_ids(facts)
    combination = _combination_for(facts, rule)
    licence = synthesis_licence(fact_ids, combination, rule.rule_id if rule else "")
    brightness = {
        star["name"]: star["brightness"] for star in facts.stars.values() if star.get("brightness")
    }
    transformations = {
        star["name"]: star["transformation"]
        for star in facts.stars.values()
        if star.get("transformation")
    }
    star_names = [star["name"] for star in facts.stars.values()]
    systems = [star.get("system") or "" for star in facts.stars.values()]
    input_facts = [
        f"{code}@{facts.branch_code}:{star.get('brightness') or '-'}:{star.get('transformation') or '-'}"
        for code, star in sorted(facts.stars.items())
    ] + [facts.active_palace_code or "-", facts.active_layer, *facts.void_modifiers]

    if rule is not None:
        return SynthesisRecord(
            rule_id=rule.rule_id,
            rule_version=rule.rule_version,
            ruleset_id=RULESET_ID,
            stars=star_names,
            star_systems=systems,
            branch=facts.branch,
            branch_code=facts.branch_code,
            natal_palace=facts.natal_palace,
            decade_palace=facts.decade_palace,
            annual_palace=facts.annual_palace,
            active_palace=facts.active_palace,
            active_layer=facts.active_layer,
            decade_index=facts.decade_index,
            brightness_values=brightness,
            brightness_source=MODULES["brightness_source"]["id"],
            transformations=transformations,
            transformation_layer=facts.active_layer,
            transformation_source=MODULES["transformation_mapping_source"]["id"],
            co_stars=star_names,
            void_modifiers=list(facts.void_modifiers),
            relation_type=relation_type,
            input_facts=list(rule.input_facts),
            result_tags=list(rule.result_tags),
            forbidden_claims=list(rule.forbidden_claims),
            unresolved_conflicts=[],
            authority_type=rule.authority_type,
            source_id=rule.source_id,
            source_location=rule.source_location,
            narrative_span_id=_span_id(facts, rule.rule_id),
            narrative_vi=rule.narrative_vi,
            fact_ids=fact_ids,
            combination_key=licence.combination_key,
            combination_status=licence.status,
            synthesis_licence=licence.to_dict(),
            # S2.8 — always computed, never conditional on the licence. A granted licence used to
            # mean an empty list, on the reasoning that a merged conclusion needs no fallback. That
            # held only while "licensed" and "publishable" were the same question. They are not:
            # :func:`fate_reader.claims.claim_contract_violations` can refuse a licensed conclusion
            # for resting on a source nobody has edition-locked, and when it does, the reading still
            # owes the reader the facts. An empty list there produced the wrong sentence — "chưa có
            # quy tắc tổng hợp", no synthesis rule yet — about a combination that had one.
            separate_readings=_separate_reading_list(facts),
        )

    # No synthesis rule fired: emit the layers separately and say so. This is the branch that must
    # stay boring — every temptation to "just add an if" for an unusual combination ends up here on
    # purpose. What *has* changed is that a contested combination is no longer silent about itself:
    # when the ruleset has decided to read one apart (Khoa với Kỵ, Phá Quân với Tuần), the directive
    # rule's own words are used, so the reader is told the decision instead of being told a rule is
    # missing when in fact one exists and says "do not merge".
    directive = None if licence.granted else RULES.get(licence.rule_id)
    unresolved = []
    if brightness and transformations:
        unresolved.append("STAR_BASELINE+TRANSFORMATION_EFFECT")
    if facts.void_modifiers:
        unresolved.append("VOID_MODIFIER")
    if len(transformations) > 1:
        unresolved.append("CO_STAR_TRANSFORMATIONS")
    if directive is not None:
        unresolved.append(licence.status)
    return SynthesisRecord(
        rule_id=NO_SYNTHESIS_RULE,
        rule_version="-",
        ruleset_id=RULESET_ID,
        stars=star_names,
        star_systems=systems,
        branch=facts.branch,
        branch_code=facts.branch_code,
        natal_palace=facts.natal_palace,
        decade_palace=facts.decade_palace,
        annual_palace=facts.annual_palace,
        active_palace=facts.active_palace,
        active_layer=facts.active_layer,
        decade_index=facts.decade_index,
        brightness_values=brightness,
        brightness_source=MODULES["brightness_source"]["id"],
        transformations=transformations,
        transformation_layer=facts.active_layer,
        transformation_source=MODULES["transformation_mapping_source"]["id"],
        co_stars=star_names,
        void_modifiers=list(facts.void_modifiers),
        relation_type=relation_type,
        input_facts=input_facts,
        result_tags=list(directive.result_tags) if directive is not None else ["undetermined"],
        forbidden_claims=(
            sorted(set(directive.forbidden_claims) | FORBIDDEN_CLAIMS)
            if directive is not None
            else sorted(FORBIDDEN_CLAIMS)
        ),
        unresolved_conflicts=unresolved or ["NO_SYNTHESIS_RULE"],
        authority_type=(
            directive.authority_type if directive is not None else AUTHORITY_PRODUCT_POLICY
        ),
        source_id=(
            directive.source_id if directive is not None else MODULES["synthesis_policy"]["id"]
        ),
        source_location=SOURCE_PENDING,
        narrative_span_id=_span_id(facts, NO_SYNTHESIS_RULE),
        narrative_vi=(
            " ".join([*_separate_reading_list(facts), directive.narrative_vi])
            if directive is not None
            else _layered_narrative(facts)
        ),
        fact_ids=fact_ids,
        combination_key=licence.combination_key,
        combination_status=licence.status,
        synthesis_licence=licence.to_dict(),
        separate_readings=_separate_reading_list(facts),
    )


# --- §8 Cross-layer relations ---------------------------------------------------------------------


def relation_between(a: Proposition, b: Proposition) -> str:
    """The relation type between two facts — the only way a cross-layer claim may be made."""
    same_layer = a.active_layer == b.active_layer
    if a.star_code == b.star_code:
        return REL_SAME_LAYER_SAME_STAR if same_layer else REL_CROSS_LAYER_SAME_STAR
    if a.branch == b.branch:
        return REL_SAME_LAYER_SAME_PALACE if same_layer else REL_CROSS_LAYER_SAME_PALACE
    if same_layer:
        return REL_NO_CONTACT
    diff = (a.branch - b.branch) % 12
    if diff == 6:
        return REL_CROSS_LAYER_OPPOSITION
    if diff in (4, 8):
        return REL_CROSS_LAYER_TRINE
    return REL_NO_CONTACT


def cross_layer_records(chart: dict, period_index: int | None = None) -> list[dict]:
    """Every star carrying a transformation in more than one layer, typed and left unresolved.

    The engine used to print a verdict here — "chiết Lộc, được rồi lại mất". That sentence has no
    rule and no source behind it: it is a cross-layer *conclusion* drawn from the mere coincidence of
    two transformations on one star. What is defensible is the relation type plus the two themes,
    which is what this emits (§8). A named cross-layer rule may say more; there is none yet.
    """
    natal = {
        item.get("star"): item for item in chart.get("tuHoa") or [] if item.get("star")
    }
    layers: list[tuple[str, dict]] = []
    for candidate in chart.get("daiVan") or []:
        if period_index is not None and int(candidate.get("index", -1)) != int(period_index):
            continue
        layers.append((LAYER_DECADE, {i.get("star"): i for i in candidate.get("tuHoa") or []}))
    luu = chart.get("luuNien") or {}
    if luu.get("tuHoa"):
        layers.append((LAYER_ANNUAL, {i.get("star"): i for i in luu.get("tuHoa") or []}))

    out: list[dict] = []
    for layer, table in layers:
        for star, item in table.items():
            base = natal.get(star)
            if not base:
                continue
            base_hoa = HOA_CODES.get(str(base.get("label") or ""), "")
            other_hoa = HOA_CODES.get(str(item.get("label") or ""), "")
            if not base_hoa or not other_hoa:
                continue
            tags = ["interaction_unresolved"]
            if "HOA_LOC" in (base_hoa, other_hoa):
                tags.insert(0, "benefit_theme_present")
            if "HOA_KY" in (base_hoa, other_hoa):
                tags.insert(0, "constraint_theme_activated")
            out.append(
                {
                    "ruleId": NO_SYNTHESIS_RULE,
                    "rulesetId": RULESET_ID,
                    "star": star,
                    "starCode": STAR_CODES.get(star, ""),
                    "relationType": REL_CROSS_LAYER_SAME_STAR,
                    "natal": {
                        "value": base_hoa,
                        "layer": LAYER_NATAL,
                        "palace": base.get("palace", ""),
                        "branch": base.get("branch", -1),
                    },
                    "other": {
                        "value": other_hoa,
                        "layer": layer,
                        "palace": item.get("palace", ""),
                        "layerPalace": item.get("palaceByVan") or item.get("palaceByYear") or "",
                        "branch": item.get("branch", -1),
                    },
                    "resultTags": tags,
                    "forbiddenClaims": [
                        "cross_layer_cancellation",
                        "guaranteed_financial_loss",
                        "guaranteed_no_loss",
                    ],
                    "authorityType": AUTHORITY_PRODUCT_POLICY,
                    "sourceId": MODULES["synthesis_policy"]["id"],
                    "sourceLocation": SOURCE_PENDING,
                    "unresolvedConflicts": ["NO_CROSS_LAYER_RULE"],
                }
            )
    return out


# --- §14 What was removed, so the dependency report can say what changed ---------------------------

REMOVED_RULES: list[dict] = [
    {
        "rule_id": "LEGACY_HOA_X_BRIGHTNESS_MATRIX",
        "what": "Ma trận chung '4 Hóa × 4 độ sáng' (Kỵ+Miếu = nhẹ, Kỵ+Hãm = mất mát…)",
        "why": "Không có nguồn; suy ra dấu cát–hung chỉ từ cấp độ sáng.",
        "replacement": "Named rule bắt buộc, nếu không có thì NO_SYNTHESIS_RULE.",
    },
    {
        "rule_id": "LEGACY_ONLY_KY_MEETS_BRIGHTNESS",
        "what": "Giả định chỉ Hóa Kỵ mới tương tác với độ sáng; Lộc/Quyền/Khoa luôn giữ nguyên dấu.",
        "why": "Bất đối xứng không có căn cứ.",
        "replacement": "Cả bốn Hóa chỉ tổng hợp với độ sáng qua named rule.",
    },
    {
        "rule_id": "LEGACY_VOID_OWNS_SCHOOL",
        "what": "Cung có Tuần/Triệt thì luận theo phía Việt Nam.",
        "why": "Không module nào 'sở hữu' một cung.",
        "replacement": "Tuần/Triệt là modifier độc lập, hiệu ứng lấy từ VOID_EFFECTS qua named rule.",
    },
    {
        "rule_id": "LEGACY_VOID_MEANS_DELAY",
        "what": "Mặc định mọi Tuần/Triệt = 'tác dụng phát ra chậm'.",
        "why": "Một nghĩa duy nhất áp cho mọi trường hợp.",
        "replacement": "Modifier record; 'delay' chỉ là một trong sáu hiệu ứng được phép.",
    },
    {
        "rule_id": "LEGACY_AUTO_KHOA_GIAI_KY",
        "what": "Hóa Khoa đồng cung Hóa Kỵ ⇒ 'Khoa giải Kỵ', đoạn luận nhẹ hẳn đi.",
        "why": "Áp tự động cho mọi trường hợp đồng cung, và bị hiểu thành 'xóa Kỵ'.",
        "replacement": "Chỉ được dùng khi có named rule KHOA_GIAI_KY_* mô tả đúng sao/cung/lớp; hiện chưa có.",
    },
    {
        "rule_id": "LEGACY_CROSS_LAYER_VERDICT",
        "what": "'Chiết Lộc — được rồi lại mất' cho Lộc nguyên cục gặp Kỵ đại vận.",
        "why": "Kết luận chéo lớp không có relation type và không có rule.",
        "replacement": "cross_layer_records(): CROSS_LAYER_SAME_STAR + benefit/constraint + interaction_unresolved.",
    },
    {
        "rule_id": "LEGACY_CU_MON_KY_CAREER",
        "what": "Cự Môn Hóa Kỵ miếu địa ⇒ nghề nói, dạy, tư vấn, pháp lý, bán hàng.",
        "why": "Kết luận nghề nghiệp phát ra ngoài cung nghề nghiệp và không có nguồn.",
        "replacement": "Cấm tuyệt đối (forbidden claim automatic_legal_or_sales_career).",
    },
    {
        "rule_id": "LEGACY_SINGLE_PALACE_FIELD",
        "what": "Một trường palace_name dùng chung cho mọi lớp.",
        "why": "Sinh ra câu 'Hóa Quyền Tử Vi vào Mệnh vận' khi cung đại vận là Phúc Đức.",
        "replacement": "natal_palace / decade_palace / annual_palace tách riêng + validator.",
    },
]


# --- §9, Rule 0, §7 The validator ------------------------------------------------------------------

VIOLATION_LAYER_PALACE = "LAYER_PALACE_MISMATCH"
#: §5 — a palace name with no layer label, or a fused one ("Mệnh vận").
VIOLATION_PALACE_TOKEN = "PALACE_TOKEN_UNQUALIFIED"
#: §6 — an annual palace for a year this chart was not cast for, so no resolver has confirmed it.
VIOLATION_ANNUAL_UNRESOLVED = "ANNUAL_PALACE_UNRESOLVED"
#: §2 — the section controller picks the layer; a claim that ignores it is the model choosing.
VIOLATION_FOCUS_LAYER = "FOCUS_LAYER_NOT_REPORTED"
VIOLATION_SCALAR = "TU_VI_SCALAR"
VIOLATION_AUTO_KHOA_GIAI_KY = "AUTOMATIC_KHOA_GIAI_KY"
VIOLATION_ABSOLUTE_CLAIM = "ABSOLUTE_CLAIM"
VIOLATION_AUTO_CAREER = "AUTOMATIC_CAREER_CLAIM"
VIOLATION_CROSS_LAYER_CANCELLATION = "CROSS_LAYER_CANCELLATION"
#: §7 — a thập thần label that contradicts the engine's stem table (Kỷ as Chính Tài on a Ất chart).
VIOLATION_TEN_GOD_LABEL = "TEN_GOD_LABEL_MISMATCH"
#: §7 — a palace role taken from one frame and given the suffix of another ("Phu Thê gốc" for a chi
#: that is Phụ Mẫu on the natal board and Phu Thê only on the đại vận board).
VIOLATION_PALACE_FRAME = "PALACE_FRAME_MISMATCH"
#: §3 — two layers joined by a conclusion verb with no named rule licensing the join.
VIOLATION_UNLICENSED_SYNTHESIS = "UNLICENSED_SYNTHESIS"
#: §8 — the same fact rendered two different ways in one document.
VIOLATION_INTERNAL_INCONSISTENCY = "INTERNAL_INCONSISTENCY"
#: §7 (geometry half) — a flanking structure given a palace the layer resolver does not give for the
#: flanked chi, or given "Mệnh" with no frame at all.
VIOLATION_GIAP_FRAME = "GIAP_PALACE_FRAME_MISMATCH"

#: The stars that make up a named giáp pair. A sentence only counts as a flanking claim when "giáp"
#: is followed by one of them (or by the word "cách"), which is what keeps the heavenly stem **Giáp**
#: — "đại vận can Giáp", "năm Giáp Tý" — out of this check entirely.
_GIAP_STARS = (
    "K[ìi]nh D[ưu][ơo]ng", "K[ìi]nh", "Đ[àa] La", "Đ[àa]", "Đ[ịi]a Kh[ôo]ng", "Kh[ôo]ng Ki[ếe]p",
    "Đ[ịi]a Ki[ếe]p", "H[ỏo]a Linh", "H[ỏo]a Tinh", "Linh Tinh", "T[ảa] H[ữu]u", "T[ảa] Ph[ụu]",
    "H[ữu]u B[ậa]t", "X[ưu][ơo]ng Kh[úu]c", "V[ăa]n X[ưu][ơo]ng", "V[ăa]n Kh[úu]c",
    "Kh[ôo]i Vi[ệe]t", "Thi[êe]n Kh[ôo]i", "Thi[êe]n Vi[ệe]t",
)
_GIAP_CLAIM_RE = re.compile(
    r"(?:gi[áa]p\s+(?:c[áa]ch|" + "|".join(_GIAP_STARS) + r")\b)"
    r"|(?:\b(?:" + "|".join(_GIAP_STARS) + r")\s+(?:v[àa]\s+\S+\s+)?gi[áa]p\b)",
    re.I,
)
#: "giáp bản mệnh" / "giáp bổn mạng" — a claim about **Mệnh nguyên cục** specifically.
_GIAP_NATAL_MENH_RE = re.compile(r"\b(b[ảa]n\s+m[ệe]nh|b[ổo]n\s+m[ệe]nh|b[ổo]n\s+m[ạa]ng)\b", re.I)
#: A layer word that qualifies a bare "Mệnh".
_GIAP_LAYER_WORD_RE = re.compile(
    r"\b(g[ốo]c|nguy[êe]n c[ụu]c|đ[ạa]i v[ậa]n|ti[ểe]u v[ậa]n|l[ưu]u|n[ăa]m\s+\d{4})\b", re.I
)


def giap_branches(chart: dict) -> list[dict]:
    """The flanking geometry the engine computed: ``highlights.giapCach``, or ``[]``.

    Read through here rather than reached into, so a caller cannot start treating a flanking fact as
    though it named a palace — it deliberately does not (see ``tuvi._giap_facts``).
    """
    facts = ((chart or {}).get("highlights") or {}).get("giapCach")
    return [f for f in facts or [] if isinstance(f, dict) and "branch" in f]


def _giap_violations(
    sentence: str, position: int, chart: dict, period_index: int | None = None
) -> list[dict]:
    """§7 for flanking structures: the palace comes from the resolver, and it wears its layer.

    "Kình Đà giáp bản mệnh" was written by a reading of a chart whose Mệnh nguyên cục is at Tý while
    the pair flanks Ngọ. Ngọ genuinely *is* a Mệnh — Lưu Mệnh in 2026, and Mệnh của bàn đại vận at
    63-72 — so the sentence is not a hallucination, it is a **frame** error, and the only thing that
    can settle it is the layer resolver. The rule is therefore not "do not say Mệnh": it is that
    whatever palace the sentence gives the flanked chi must be a name `branch_frames` returns for
    that chi **in the frames this section is entitled to**, and a bare "Mệnh" must say which board it
    is the Mệnh of.

    ``period_index`` is the decade the section is reporting, exactly as for every other check here.
    Widening it to all twelve decades would put all twelve palace names in the allowed set — which
    is every palace there is, and no check at all.
    """
    facts = giap_branches(chart)
    if not facts or not _GIAP_CLAIM_RE.search(sentence):
        return []
    allowed: set[str] = set()
    natal_menh = False
    for fact in facts:
        for frame in branch_frames(chart, int(fact["branch"]), period_index):
            allowed.add(frame["palace"])
            if frame["layer"] == LAYER_NATAL and frame["palace"] == "Mệnh":
                natal_menh = True

    if _GIAP_NATAL_MENH_RE.search(sentence) and not natal_menh:
        where = ", ".join(
            f"{f['branchName']} → " + branch_frames_text(chart, int(f["branch"])) for f in facts
        )
        return [
            {
                "code": VIOLATION_GIAP_FRAME,
                "sentenceIndex": position,
                "sentence": sentence,
                "message": (
                    "Thế giáp trên lá số này KHÔNG kẹp Mệnh nguyên cục. Hình học là theo CHI, tên "
                    f"cung phải lấy từ palace-layer resolver: {where}. Nếu muốn nói Mệnh thì phải "
                    "ghi rõ là Mệnh đại vận hay Lưu Mệnh của đúng lớp đang luận."
                ),
            }
        ]

    named = {name for name in PALACE_CODES if name in sentence}
    unknown = {name for name in named if name not in allowed}
    if unknown:
        return [
            {
                "code": VIOLATION_GIAP_FRAME,
                "sentenceIndex": position,
                "sentence": sentence,
                "message": (
                    f"Câu nói về thế giáp gán cung {', '.join(sorted(unknown))}, nhưng palace-layer "
                    "resolver không trả tên đó cho chi bị giáp ở bất kỳ lớp nào "
                    f"({', '.join(sorted(allowed))}). Chỉ được dùng tên cung do resolver trả về."
                ),
            }
        ]
    if "Mệnh" in named and not _GIAP_LAYER_WORD_RE.search(sentence):
        return [
            {
                "code": VIOLATION_GIAP_FRAME,
                "sentenceIndex": position,
                "sentence": sentence,
                "message": (
                    "Chi bị giáp là Mệnh ở ít nhất một lớp, nhưng câu này không nói lớp nào. Phải "
                    "ghi rõ Mệnh nguyên cục / Mệnh đại vận / Lưu Mệnh năm <năm>."
                ),
            }
        ]
    return []


# --- §18 A flanking pair belongs to one board, and so does what it flanks ---------------------------
#
# This chart carries **two** Kình–Đà flanks and they are not the same fact:
#
#   NATAL   Đà La tại Tỵ, Kình Dương tại Mùi  → flanks Ngọ  → natal Thiên Di
#   ANNUAL  L.Đà La tại Thìn, L.Kình tại Ngọ  → flanks Tỵ   → the 2026 annual cell at Tỵ
#
# Ngọ *is* the 2026 Lưu Mệnh, so "Lưu Mệnh 2026 bị Kình–Đà giáp" reads as true and passed the frame
# check above — which allows any palace name the resolver returns for the flanked chi **on any
# layer**. That is the hole: it never asked whether the flanking stars and the palace being named
# were on the same board. They are not. The annual pair flanks Tỵ, not Ngọ, and borrowing the natal
# pair to complete the annual one is the mixed-layer synthesis the ruleset denies.
#
# The invariant is the one the audit states: left_star.layer == target_palace.layer == right_star.layer.

VIOLATION_GIAP_LAYER = "GIAP_LAYER_MISMATCH"

#: A sentence that ties a flank to the annual board — "lưu", "năm 2026", "Lưu Mệnh".
_GIAP_ANNUAL_RE = re.compile(r"(l[ưu]u\s|\bn[ăa]m\s+\d{4}|\bL\.)", re.I)


def giap_facts_by_layer(chart: dict) -> dict[str, list[dict]]:
    """The flanking facts of ``chart``, split by the board their two stars stand on.

    ``natal`` and ``luu`` are the two keys ``tuvi._giap_facts`` already distinguishes with its
    ``kind``; this is that distinction promoted to the thing a rule matches on.
    """
    out: dict[str, list[dict]] = {"natal": [], "luu": []}
    for fact in giap_branches(chart):
        kind = "luu" if str(fact.get("layer") or "").strip() in ("lưu niên", "luu") else "natal"
        if str(fact.get("kind") or "") in ("natal", "luu"):
            kind = str(fact["kind"])
        out.setdefault(kind, []).append(fact)
    return out


def _giap_layer_violations(sentence: str, position: int, chart: dict) -> list[dict]:
    """A flanking claim scoped to the annual board must name the chi the **annual** pair flanks."""
    if not _GIAP_CLAIM_RE.search(sentence) or not _GIAP_ANNUAL_RE.search(sentence):
        return []
    by_layer = giap_facts_by_layer(chart)
    annual = by_layer.get("luu") or []
    natal = by_layer.get("natal") or []
    if not annual and not natal:
        return []
    annual_branches = {int(f["branch"]) for f in annual if "branch" in f}
    natal_only = {int(f["branch"]) for f in natal if "branch" in f} - annual_branches
    if not natal_only:
        return []
    named = {
        index
        for index, name in enumerate(BRANCH_NAMES_VI)
        if re.search(rf"\b{name}\b", sentence)
    }
    wrong = named & natal_only
    if not wrong:
        return []
    return [
        {
            "code": VIOLATION_GIAP_LAYER,
            "sentenceIndex": position,
            "sentence": sentence,
            "message": (
                "Câu này nói về thế giáp của lớp lưu niên nhưng gán vào chi "
                + ", ".join(BRANCH_NAMES_VI[b] for b in sorted(wrong))
                + " — đó là chi bị cặp NGUYÊN CỤC giáp. Cặp lưu giáp chi "
                + (", ".join(BRANCH_NAMES_VI[b] for b in sorted(annual_branches)) or "(không có)")
                + ". Sao trái, cung đích và sao phải phải cùng một lớp; không được mượn sao nguyên "
                "cục để hoàn thành cặp lưu niên hay ngược lại (LAYER_MISMATCH)."
            ),
        }
    ]


# --- §19 A relation the engine holds may not be denied, and a group may not be completed early ------
#
# Two sentences shipped that no fact supported: "Mùi hoặc Thân không có quan hệ với Mão, Tỵ" — when
# Mùi–Mão is a tam hợp member and Thân–Tỵ is a lục hợp — and "thế hội ba chi" for a board carrying
# Hợi + Mão + Mão, where the trine is two distinct members out of three. Both are now answerable
# from ``canon.pillar_relations``, so both are checkable.

VIOLATION_FALSE_NO_RELATION = "FALSE_NO_RELATION"
VIOLATION_GROUP_NOT_COMPLETE = "RELATION_GROUP_NOT_COMPLETE"

#: "không có quan hệ", "không liên hệ gì", "chẳng có quan hệ" — a denial of relation.
_NO_RELATION_RE = re.compile(
    r"kh[ôo]ng\s+(?:c[óo]\s+)?(?:quan\s+h[ệe]|li[êe]n\s+h[ệe]|t[ưu][ơo]ng\s+t[áa]c)", re.I
)
#: "đủ bộ", "hội đủ", "thế hội ba chi", "tam hợp đầy đủ" — a claim that a group is complete.
_GROUP_COMPLETE_RE = re.compile(
    r"(đ[ủu]\s+b[ộo]|h[ộo]i\s+đ[ủu]|th[ếe]\s+h[ộo]i\s+ba\s+chi|"
    r"tam\s+h[ợo]p\s+(?:đ[ầa]y\s+đ[ủu]|tr[ọo]n\s+b[ộo]))",
    re.I,
)


def _branches_named(sentence: str) -> set[int]:
    return {
        index
        for index, name in enumerate(BRANCH_NAMES_VI)
        if re.search(rf"\b{name}\b", sentence)
    }


def _relation_violations(sentence: str, position: int, chart: dict) -> list[dict]:
    """§19 — a denied relation that exists, and a completed group that is not."""
    from . import canon  # noqa: PLC0415  (the fact layer depends on this module)

    out: list[dict] = []
    named = _branches_named(sentence)
    if not named:
        return out

    if _NO_RELATION_RE.search(sentence):
        pillars = set(canon.pillar_branches(chart))
        for branch in sorted(named - pillars):
            answer = canon.pillar_relations(chart, branch)
            if answer["isEmpty"]:
                continue
            how = "; ".join(
                f"{p['branchVi']}–{p['pillarBranchVi']}: {', '.join(p['labelsVi'])}"
                for p in answer["pairs"]
            )
            out.append(
                {
                    "code": VIOLATION_FALSE_NO_RELATION,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "branch": branch,
                    "message": (
                        f"Câu này nói {BRANCH_NAMES_VI[branch]} không có quan hệ với tứ trụ, nhưng "
                        f"bộ quan hệ chuẩn không rỗng: {how}. Chỉ được nói 'không có quan hệ' khi "
                        "resolver trả về tập rỗng, không được suy ra từ việc một mã cụ thể không khớp."
                    ),
                }
            )

    if _GROUP_COMPLETE_RE.search(sentence):
        pillars = canon.pillar_branches(chart)
        context = list(pillars) + sorted(named)
        for match in _relation_module().group_matches(context, codes=(_relation_module().REL_TAM_HOP,)):
            members = set(match.group.participants)
            if not members & named:
                continue
            if match.is_complete:
                continue
            out.append(
                {
                    "code": VIOLATION_GROUP_NOT_COMPLETE,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "groupId": match.group_id,
                    "message": (
                        f"Câu này tuyên bố đủ bộ, nhưng nhóm {match.group_id} mới ở trạng thái "
                        f"{match.completion_status}: có "
                        + ", ".join(BRANCH_NAMES_VI[b] for b in match.present_distinct)
                        + ", thiếu "
                        + ", ".join(BRANCH_NAMES_VI[b] for b in match.missing)
                        + ". Chi lặp chỉ làm tăng multiplicity, không thay thế thành viên còn thiếu; "
                        "chỉ dùng cụm 'đủ bộ' khi completion_status == COMPLETE."
                    ),
                }
            )
    return out


def _relation_module():
    from . import relations as _relations  # noqa: PLC0415

    return _relations


# --- §20 A hóa is a pair the snapshot holds, and a period's years come from its PeriodRef -----------
#
# "Hóa Khoa Cự Môn" is not a typo of "Hóa Quyền Cự Môn": it is what you get when a sentence pairs a
# transformation code with a star by proximity rather than by fact. This board carries Hóa Khoa
# Thiên Cơ, Hóa Kỵ Cự Môn (nguyên cục) and Hóa Quyền Cự Môn (đại vận Quý), all three at Mão — so
# every word in "Hóa Khoa Cự Môn" is present on the chart and only the *pairing* is invented. The
# check is therefore on the pair, against the transformation facts of the snapshot.

VIOLATION_TRANSFORMATION_PAIR = "TRANSFORMATION_PAIR_NOT_A_FACT"
VIOLATION_PERIOD_SPAN = "PERIOD_SPAN_MISMATCH"

_HOA_PAIR_RE = re.compile(
    r"H[óo]a\s+(L[ộo]c|Quy[ềe]n|Khoa|K[ỵy])\s+([A-ZĐ][^\s,;.:]*(?:\s+[A-ZĐ][^\s,;.:]*){0,2})"
)


def transformation_pairs(chart: dict, period_index: int | None = None) -> set[tuple[str, str]]:
    """Every ``(hóa, star)`` pair the chart actually holds, across every cycle.

    ``all_periods=True`` on purpose: a sentence about the 33–42 đại vận is entitled to name that
    decade's hóa even when the reading is scoped elsewhere. What it is never entitled to do is name
    a pair no cycle produced.
    """
    out: set[tuple[str, str]] = set()
    for record in transformation_records(chart, period_index, all_periods=True):
        hoa = HOA_NAMES.get(str(record.get("transformation") or ""), "")
        star = str(record.get("targetStar") or "")
        if hoa and star:
            out.add((_strip_tones(hoa), _strip_tones(star)))
    return out


def _transformation_pair_violations(
    sentence: str, position: int, chart: dict, period_index: int | None = None
) -> list[dict]:
    """§20 — a "Hóa X <sao>" phrase that is not a transformation fact of this chart."""
    pairs = transformation_pairs(chart, period_index)
    if not pairs:
        return []
    stars = {_strip_tones(name) for name in STAR_CODES}
    out: list[dict] = []
    for hoa, tail in _HOA_PAIR_RE.findall(sentence):
        flat_tail = _strip_tones(tail)
        # The star is the longest known star name the phrase starts with, so "Hóa Quyền Cự Môn của
        # đại vận" resolves to Cự Môn and "Hóa Lộc tại Sửu" resolves to nothing at all.
        star = ""
        for candidate in sorted(stars, key=len, reverse=True):
            if flat_tail.startswith(candidate):
                star = candidate
                break
        if not star:
            continue
        key = (_strip_tones(f"Hóa {hoa}"), star)
        if key in pairs:
            continue
        held = sorted(
            f"{h} {s}" for h, s in pairs if s == star
        )
        out.append(
            {
                "code": VIOLATION_TRANSFORMATION_PAIR,
                "sentenceIndex": position,
                "sentence": sentence,
                "message": (
                    f"'Hóa {hoa} {tail.strip()}' không phải là một dữ kiện tứ hóa của lá số này. "
                    + (
                        f"Sao đó chỉ mang: {', '.join(held)}. "
                        if held
                        else "Sao đó không mang hóa nào trên lá số này. "
                    )
                    + "Nhãn hiển thị phải do renderer sinh từ transformation_code + star_id của "
                    "chính dữ kiện, không được ghép lại từ hai danh sách."
                ),
            }
        )
    return out


# --- §21 A labelled palace sits on the branch its own board gives it -------------------------------
#
# "Mệnh gốc tại Tỵ" and "rời khỏi Mệnh gốc tại Tỵ" both shipped on a chart whose natal Mệnh is at
# **Tý**. Tỵ is the natal Nô Bộc, and it is also the Mệnh of the 53–62 đại vận — so the sentence is
# a layer error wearing the right words, and the thing that makes it plausible is that Tý and Tỵ
# differ by one diacritic and collapse to the same ASCII letters. (They do not collapse in the
# engine: ``relations._BRANCH_CODES`` gives Tý = ``TY`` and Tỵ = ``TI``, which is asserted by the
# audit.)
#
# So a sentence that pins a labelled palace to a named chi is checked against that layer's own
# anchor: natal palaces against the natal ring, decade palaces against that decade's ring.

VIOLATION_ANCHOR_BRANCH = "ANCHOR_BRANCH_MISMATCH"

#: "<cung> gốc tại <chi>", "<cung> nguyên cục tại <chi>" — a natal palace pinned to a branch.
_NATAL_AT_BRANCH_RE = re.compile(
    r"(" + "|".join(re.escape(name) for name in PALACE_CODES) + r")"
    r"\s+(?:g[ốo]c|nguy[êe]n\s+c[ụu]c)\s+(?:t[ạa]i|[ởo])\s+"
    r"(" + "|".join(BRANCH_NAMES_VI) + r")\b"
)
#: "Mệnh (của bàn) đại vận [<a>–<b> tuổi] tại <chi>". The age span is captured, because a sentence
#: about the 53–62 đại vận must be checked against *that* board and not against whichever decade the
#: reader is currently living.
_DECADE_AT_BRANCH_RE = re.compile(
    r"(" + "|".join(re.escape(name) for name in PALACE_CODES) + r")"
    r"\s+(?:c[ủu]a\s+b[àa]n\s+)?đ[ạa]i\s+v[ậa]n\s*(?:(\d{1,3})\s*[–\-—]\s*(\d{1,3})(?:\s*tu[ổo]i)?)?\s*"
    r"(?:t[ạa]i|[ởo])\s+(" + "|".join(BRANCH_NAMES_VI) + r")\b"
)


def natal_palace_branches(chart: dict) -> dict[str, int]:
    """``{palace name: branch}`` for the natal ring — read off the chart, never recomputed."""
    out: dict[str, int] = {}
    for palace in (chart or {}).get("palaces") or []:
        name = str(palace.get("name") or "")
        try:
            branch = int(palace.get("branch"))
        except (TypeError, ValueError):
            continue
        if name and name not in out:
            out[name] = branch
    return out


def _anchor_branch_violations(
    sentence: str, position: int, chart: dict, period_index: int | None = None
) -> list[dict]:
    """§21 — a natal or decade palace named with a chi that layer does not put it on."""
    out: list[dict] = []
    natal = natal_palace_branches(chart)
    for palace, branch_name in _NATAL_AT_BRANCH_RE.findall(sentence):
        expected = natal.get(palace)
        if expected is None:
            continue
        actual = branch_from_text(branch_name)
        if actual < 0 or actual == expected:
            continue
        holder = next((name for name, b in natal.items() if b == actual), "")
        out.append(
            {
                "code": VIOLATION_ANCHOR_BRANCH,
                "sentenceIndex": position,
                "sentence": sentence,
                "message": (
                    f"{palace} gốc của lá số này ở {BRANCH_NAMES_VI[expected]}, không phải "
                    f"{branch_name}."
                    + (f" {branch_name} là {holder} gốc." if holder else "")
                    + " Cung phải đi kèm lớp của nó (PalaceRef: layer + palace + branch); không "
                    "được truyền riêng tên cung, địa chi và lớp rồi ghép lại."
                ),
            }
        )

    for palace, start_age, end_age, branch_name in _DECADE_AT_BRANCH_RE.findall(sentence):
        if palace != "Mệnh":
            continue
        actual = branch_from_text(branch_name)
        if actual < 0:
            continue
        expected_branch = None
        expected_label = ""
        if start_age and end_age:
            # The sentence names its own decade, so resolve that one rather than the current one.
            for cycle in decade_cycles(chart):
                if int(cycle.start_age) == int(start_age) and int(cycle.end_age) == int(end_age):
                    expected_branch = int(cycle.menh_branch)
                    expected_label = f"{start_age}–{end_age} tuổi"
                    break
            if expected_branch is None:
                continue
        else:
            decade = current_decade_cycle(chart, period_index)
            if decade is None:
                continue
            expected_branch = int(decade.menh_branch)
            expected_label = str(decade.index)
        if actual == expected_branch:
            continue
        out.append(
            {
                "code": VIOLATION_ANCHOR_BRANCH,
                "sentenceIndex": position,
                "sentence": sentence,
                "message": (
                    f"Mệnh của bàn đại vận {expected_label} ở "
                    f"{BRANCH_NAMES_VI[expected_branch]}, không phải {branch_name}."
                ),
            }
        )
    return out


def _period_span_violations(sentence: str, position: int, chart: dict) -> list[dict]:
    """§20 — an age span printed with civil years that its :class:`PeriodRef` does not have."""
    from . import periods as _periods  # noqa: PLC0415

    ages = re.search(r"\b(\d{1,3})\s*[–\-—]\s*(\d{1,3})\s*tu[ổo]i", sentence)
    if not ages:
        return []
    span = re.search(r"\b((?:19|20|21)\d{2})\s*[–\-—]\s*((?:19|20|21)\d{2})\b", sentence)
    if not span:
        return []
    period = _periods.decade_for_ages(chart, int(ages.group(1)), int(ages.group(2)))
    if period is None:
        return []
    start, end = int(span.group(1)), int(span.group(2))
    if (start, end) == (period.start_year_inclusive, period.end_year_inclusive):
        return []
    return [
        {
            "code": VIOLATION_PERIOD_SPAN,
            "sentenceIndex": position,
            "sentence": sentence,
            "periodId": period.period_id,
            "message": (
                f"{ages.group(1)}–{ages.group(2)} tuổi của {period.label_vi} là "
                f"{period.start_year_inclusive}–{period.end_year_inclusive}, không phải "
                f"{start}–{end}. Mốc năm phải đọc từ PeriodRef, không được template tự tính "
                "birth_year + age, và không được trộn thang tuổi mụ với thang tuổi thập phân của "
                "trụ đại vận Bát Tự."
            ),
        }
    ]


#: §6 (annual half) — a year written as a complete lưu niên when the engine holds no lưu niên for it.
VIOLATION_ANNUAL_PROVENANCE = "ANNUAL_PROVENANCE_UPGRADE"

#: A four-digit year in prose, and the claims that only a fully cast lưu niên may carry: the annual
#: board's own Mệnh, an annual transformation, or a ranking of one year against the others.
_YEAR_IN_TEXT_RE = re.compile(r"\b(19|20|21)\d{2}\b")
_FULL_ANNUAL_CLAIM_RE = re.compile(
    r"(l[ưu]u\s+m[ệe]nh|l[ưu]u\s+t[ứu]\s+h[óo]a|t[ứu]\s+h[óo]a\s+l[ưu]u\s+ni[êe]n|"
    r"l[ưu]u\s+(?:L[ộo]c|Quy[ềe]n|Khoa|K[ỵy])|h[óo]a\s+(?:L[ộo]c|Quy[ềe]n|Khoa|K[ỵy])\s+l[ưu]u|"
    r"l[ưu]u\s+h[óo]a\s+(?:L[ộo]c|Quy[ềe]n|Khoa|K[ỵy])|"
    r"l[ưu]u\s+(?:K[ìi]nh|Đ[àa]|Th[áa]i\s+Tu[ếe])|"
    r"n[ăa]m\s+(?:t[ốo]t|x[ấa]u)\s+nh[ấa]t|"
    r"n[ăa]m\s+(?:đ[ẹe]p|n[ặa]ng)\s+nh[ấa]t|"
    r"annual\s+m[ệe]nh|annual\s+transformation)",
    re.I,
)


def _annual_provenance_violations(sentence: str, position: int, chart: dict) -> list[dict]:
    """§6 — a year may only be written as a complete lưu niên if the engine actually cast one.

    This engine casts a lưu niên for **one** year: the year the chart was cast for. A đại vận detail
    nonetheless writes a line for every year of the decade, in the same voice, and a reader cannot
    tell the fully cast year from the seventy-nine that are a year pillar plus a decade board. The
    report that raised it was careful about which failure that is, and so is this: those lines are
    not wrong, they are *not annual readings*, and presenting them as one is the defect.

    So a sentence that names a year and then makes a claim only a lưu niên can support — the annual
    Mệnh, an annual transformation, an annual malefic, or a ranking of years against each other — is
    rejected unless every year it names is ``FULL_ANNUAL_TUVI``. Ranking is included deliberately:
    "the best year of this decade" is a comparative annual verdict, and it is exactly what cannot be
    supported by boards that were never cast.
    """
    if not _FULL_ANNUAL_CLAIM_RE.search(sentence):
        return []
    years = {int(m.group(0)) for m in _YEAR_IN_TEXT_RE.finditer(sentence)}
    if not years:
        return []
    weak = []
    for year in sorted(years):
        record = provenance.annual_claim(chart, year)
        if not provenance.may_present_as_full(record):
            weak.append((year, record))
    if not weak:
        return []
    year, record = weak[0]
    missing = ", ".join(record.get("missingFacts") or []) or "không rõ"
    return [
        {
            "code": VIOLATION_ANNUAL_PROVENANCE,
            "sentenceIndex": position,
            "sentence": sentence,
            "year": year,
            "provenanceType": record.get("provenanceType"),
            "claimId": record.get("claimId"),
            "message": (
                f"Năm {year} chỉ đạt {record.get('provenanceType')} — engine chưa an lưu niên cho "
                f"năm này (thiếu: {missing}), nên không được viết như một kết luận lưu niên đầy đủ "
                "và không được xếp hạng với các năm khác. Chỉ được đọc theo can chi năm và bàn đại "
                f"vận, và nói rõ đang xét trong bối cảnh đó. Ruleset {provenance.RULESET_ID} không "
                "cho phép nâng cấp provenance."
            ),
        }
    ]


_SCALAR_PATTERNS = (
    (re.compile(r"\b\d{1,3}\s*/\s*100\b"), "tổng điểm dạng x/100"),
    (re.compile(r"\bnet\s*score\b", re.I), "net score"),
    (re.compile(r"\bh[ệe]\s*s[ốo]\b", re.I), "hệ số"),
    (re.compile(r"\bt[ổo]ng\s*đi[ểe]m\b", re.I), "tổng điểm"),
    (re.compile(r"\bđi[ểe]m\s*(c[áa]t|h[ưu]ng|v[ậa]n h[ạa]n|s[ốo])\b", re.I), "điểm cát–hung"),
    (re.compile(r"[×x]\s*0[.,]\d"), "hệ số nhân"),
    (re.compile(r"\b\d{1,3}\s*%\s*(kh[ảa] n[ăa]ng|x[áa]c su[ấa]t|h[óo]a gi[ảa]i)", re.I), "phần trăm"),
)

_ABSOLUTE_PATTERNS = (
    re.compile(r"ch[ắa]c ch[ắa]n\s+(s[ẽe]\s+)?(hao h[ụu]t|m[ấa]t|th[ấa]t tho[áa]t|thua l[ỗo]|ph[áa] s[ảa]n)", re.I),
    re.compile(r"ch[ắa]c ch[ắa]n\s+kh[ôo]ng\s+(hao h[ụu]t|m[ấa]t|th[ấa]t tho[áa]t)", re.I),
    re.compile(r"đ[ưu][ợo]c r[ồo]i\s+(ch[ắa]c ch[ắa]n\s+)?(l[ạa]i\s+)?m[ấa]t", re.I),
)

_CANCELLATION_PATTERNS = (
    re.compile(r"(x[óo]a|tri[ệe]t ti[êe]u|h[óo]a gi[ảa]i ho[àa]n to[àa]n)\s+(h[óo]a\s+)?k[ỵy]", re.I),
    re.compile(r"k[ỵy]\s+x[óo]a\s+(h[óo]a\s+)?l[ộo]c", re.I),
    re.compile(r"l[ộo]c\s+th[ắa]ng\s+k[ỵy]", re.I),
)

_CAREER_WORDS = ("nghề nói", "nghề tư vấn", "nghề pháp lý", "bán hàng", "luật sư", "nghề dạy",
                 "nghề giáo", "diễn thuyết")

_LAYER_PALACE_RE = re.compile(
    r"(?:vào|t[ạa]i|[ởo]|l[àa])?\s*(?:cung\s+)?"
    r"(M[ệe]nh|Huynh Đ[ệe]|Phu Th[êe]|T[ửu] T[ứu]c|T[àa]i B[ạa]ch|T[ậa]t [ÁA]ch|Thi[êe]n Di|"
    r"N[ôo] B[ộo]c|Quan L[ộo]c|Đi[ềe]n Tr[ạa]ch|Ph[úu]c Đ[ứu]c|Ph[ụu] M[ẫa]u)\s+"
    r"(v[ậa]n|h[ạa]n)\b",
    re.I,
)

_PALACE_ALT = (
    r"M[ệe]nh|Huynh Đ[ệe]|Phu Th[êe]|T[ửu] T[ứu]c|T[àa]i B[ạa]ch|T[ậa]t [ÁA]ch|Thi[êe]n Di|"
    r"N[ôo] B[ộo]c|Quan L[ộo]c|Đi[ềe]n Tr[ạa]ch|Ph[úu]c Đ[ứu]c|Ph[ụu] M[ẫa]u"
)

#: §5 — the three sanctioned ways to say a palace, and nothing else. A palace name may not stand
#: bare in a transformation claim, because a bare name silently inherits whatever layer the reader
#: assumes; and a fused label ("Mệnh vận") is a palace *and* a layer pretending to be one word.
_TOKEN_NATAL_RE = re.compile(rf"(?:cung\s+)?g[ốo]c\s+(?:cung\s+)?({_PALACE_ALT})\b", re.I)
_TOKEN_NATAL_SUFFIX_RE = re.compile(rf"({_PALACE_ALT})\s+(?:cung\s+)?g[ốo]c\b", re.I)
_TOKEN_DECADE_RE = re.compile(
    rf"({_PALACE_ALT})\s+c[ủu]a\s+b[àa]n\s+đ[ạa]i\s+v[ậa]n\b", re.I
)
_TOKEN_ANNUAL_RE = re.compile(rf"L[ưu]u\s+({_PALACE_ALT})\s+n[ăa]m\s+((?:19|20|21)\d{{2}})\b", re.I)
#: The banned fused form.
_TOKEN_COMPOSITE_RE = re.compile(rf"({_PALACE_ALT})\s+(v[ậa]n|h[ạa]n)\b", re.I)
#: Any palace mention at all — used to find the ones that carry no layer label.
_PALACE_ANY_RE = re.compile(rf"({_PALACE_ALT})", re.I)

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?;:])\s+|\n+")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT.split(str(text or "")) if s.strip()]


def _palace_claims(sentence: str) -> tuple[list[dict], list[tuple[int, int]]]:
    """Every layer-qualified palace token in a sentence, plus the spans they occupy.

    The spans are what makes the "bare palace" check possible: whatever palace mention is left over
    after the sanctioned tokens (and the banned fused form) are accounted for is a name with no layer
    on it.
    """
    claims: list[dict] = []
    spans: list[tuple[int, int]] = []
    for pattern, layer in (
        (_TOKEN_NATAL_RE, LAYER_NATAL),
        (_TOKEN_NATAL_SUFFIX_RE, LAYER_NATAL),
        (_TOKEN_DECADE_RE, LAYER_DECADE),
    ):
        for match in pattern.finditer(sentence):
            claims.append({"layer": layer, "palace": match.group(1), "year": None,
                           "text": match.group(0), "start": match.start(), "end": match.end()})
            spans.append(match.span())
    for match in _TOKEN_ANNUAL_RE.finditer(sentence):
        claims.append({"layer": LAYER_ANNUAL, "palace": match.group(1),
                       "year": int(match.group(2)), "text": match.group(0),
                       "start": match.start(), "end": match.end()})
        spans.append(match.span())
    for match in _TOKEN_COMPOSITE_RE.finditer(sentence):
        claims.append({"layer": None, "palace": match.group(1), "year": None,
                       "text": match.group(0), "composite": True,
                       "start": match.start(), "end": match.end()})
        spans.append(match.span())
    claims.sort(key=lambda claim: claim["start"])
    return claims, spans


def _bare_palaces(sentence: str, spans: list[tuple[int, int]]) -> list[str]:
    """Palace names in a sentence that no sanctioned token accounts for."""
    bare: list[str] = []
    for match in _PALACE_ANY_RE.finditer(sentence):
        start, end = match.span()
        if any(start >= s and end <= e for s, e in spans):
            continue
        bare.append(match.group(1))
    return bare


# --- §7 The three fact families a sentence may state, and how each is checked ----------------------
#
# Everything below exists because a fact that reaches the reader as *prose the model typed* can be
# wrong in a way no amount of correct data prevents, and can be wrong **differently on two pages of
# one document**. A shipped reading called Kỷ "Thiên Tài" on pages 20 and 33 and "Chính Tài" on 29
# and 31; called Sửu "Phu Thê gốc" in one sentence and (correctly) "Phụ Mẫu gốc, tức Phu Thê của bàn
# đại vận" in another; and answered the same Khoa+Kỵ combination with "Khoa giải Kỵ" on page 2 and
# with the no-rule fallback on page 21. Same engine, same chart, same file.
#
# So each family is pinned to a value the engine can produce on demand:
#
#   • a **thập thần label** is ``tuvi.stem_ten_god(day stem, that stem)`` and nothing else;
#   • a **palace reference** is ``(chi, frame)`` and is checked as a pair, never as a name;
#   • a **joined conclusion** ("X giải Y") must come from a fired named rule, or it may not be said.
#
# ``repair_facts`` fixes the first two deterministically where the right answer is unambiguous —
# a label swap keeps the sentence and its reasoning, which dropping it does not — and the validator
# reports whatever repair could not settle.

_CAN_ALT = r"Gi[áa]p|[ẤA]t|B[íi]nh|Đinh|M[ậa]u|K[ỷy]|Canh|T[âa]n|Nh[âa]m|Qu[ýy]"
_BRANCH_ALT = r"T[ýy]|S[ửu]u|D[ầa]n|M[ãa]o|Th[ìi]n|T[ỵy]|Ng[ọo]|M[ùu]i|Th[âa]n|D[ậa]u|Tu[ấa]t|H[ợo]i"
#: Every precise thập thần label, plus the two synonyms a reading may legitimately use.
_TEN_GOD_ALT = (
    r"T[ỷy] Ki[êe]n|Ki[ếe]p T[àa]i|Th[ựu]c Th[ầa]n|Th[ưu][ơo]ng Quan|Thi[êe]n T[àa]i|"
    r"Ch[íi]nh T[àa]i|Th[ấa]t S[áa]t|Thi[êe]n Quan|Ch[íi]nh Quan|Thi[êe]n [ẤA]n|Ki[êe]u Th[ầa]n|"
    r"Ch[íi]nh [ẤA]n"
)

#: "can Kỷ là Thiên Tài", "Kỷ Dậu = Chính Tài", "can Kỷ (Thiên Tài)". Deliberately one-directional
#: and deliberately copula-only: "Thất Sát" and "Thiên Tài" are also names on this board, and a bare
#: dash would read "can Kỷ + chi Dậu — Thất Sát" (a true statement about the chi's hidden stem) as a
#: claim about the can, then "repair" it into a false one. A label is only read as a thập thần claim
#: when a thiên can introduces it *and* says it is one.
_TEN_GOD_CLAIM_RE = re.compile(
    rf"\b(?:can\s+)?({_CAN_ALT})\b(?:\s+(?:{_BRANCH_ALT})\b)?\s*"
    rf"(?:l[àa]|=|,\s*t[ứu]c(?:\s+l[àa])?|thu[ộo]c|mang|gi[ữu] vai|đ[óo]ng vai|\()\s*"
    rf"(?:th[ậa]p\s+th[ầa]n\s*(?:l[àa]\s*)?)?\(?({_TEN_GOD_ALT})\b\)?",
    re.I,
)

#: A chi named as the *place* something sits — the anchor a palace claim in the same sentence is
#: about. "Thân" is excluded on purpose: "cung Thân" is the Body palace as often as it is the branch
#: Thân, and a validator that guesses between them would delete correct sentences. ``chi`` is
#: accepted as an introducer as well as ``cung`` so the self-evidencing borrow form — "mượn … từ chi
#: Sửu, tức Phụ Mẫu gốc" — anchors like any other; it cannot collide with ``chiếu`` or ``chi phối``,
#: which are not a whitespace-then-branch away.
_BRANCH_ANCHOR_RE = re.compile(
    r"\b(?:t[ạa]i|[ởo]|t[ừu]|c[ủu]a|cung|chi)\s+(?:(?:cung|chi)\s+)?"
    r"(T[ýy]|S[ửu]u|D[ầa]n|M[ãa]o|Th[ìi]n|T[ỵy]|Ng[ọo]|M[ùu]i|D[ậa]u|Tu[ấa]t|H[ợo]i)\b",
    re.I,
)
#: The borrow clause of a vô chính diệu palace: everything after this is about the *lending* cell.
_BORROW_RE = re.compile(r"m[ưu][ợo]n\b[^.;]{0,120}?\bt[ừu]\b", re.I)

#: A verb that joins two layers into one conclusion. §3: none of these may be said without a rule.
_SYNTHESIS_VERB_RE = re.compile(
    r"\b(h[óo]a\s+gi[ảa]i|gi[ảa]i\s+đ[ưu][ợo]c|gi[ảa]i|c[ứu]u\s+gi[ảa]i|c[ứu]u|tri[ệe]t\s+ti[êe]u|"
    r"x[óo]a|l[àa]m\s+nh[ẹe]|gi[ảa]m\s+nh[ẹe]|nh[ẹe]\s+đi|kh[ửu]|kh[ắa]c\s+ch[ếe]|ch[ếe]\s+đ[ưu][ợo]c|"
    r"khu[ếe]ch\s+đ[ạa]i|b[ùu]\s+l[ạa]i|b[ùu]\s+đ[ắa]p|trung\s+h[òo]a|c[âa]n\s+b[ằa]ng|"
    r"[áa]t\s+đ[ưu][ợo]c|th[ắa]ng\s+đ[ưu][ợo]c|đ[ỡo]\s+đ[ưu][ợo]c)\b",
    re.I,
)
#: A negated verb is the policy being *stated*, not broken — "Khoa không giải được Kỵ" is correct.
_NEGATION_RE = re.compile(r"(kh[ôo]ng|ch[ưu]a|ch[ẳa]ng|kh[ôo]ng\s+th[ểe]|kh[ôo]ng\s+đ[ưu][ợo]c)\s*$", re.I)
#: A hóa named either in full or as the bare capitalised transformation word.
#:
#: The two exclusions are not cosmetic. **Quan Lộc** is a palace and **Lộc Tồn** is a star, and both
#: contain the bare word *Lộc* — so without them the pattern reports a second transformation that the
#: sentence never named. Measured before the exclusions existed: "Triệt giải Hóa Kỵ tại Quan Lộc" was
#: *refused*, which looked like the guard working and was in fact the guard reading the palace name as
#: Hóa Lộc. Drop the palace and the same sentence passed, because only one real hóa was left. A false
#: positive that happens to refuse the right sentence is the worst kind: it hides the false negative
#: underneath it, and the coverage gap it masked is what
#: :mod:`fate_reader.causal_guard` now closes properly.
_HOA_MENTION_RE = re.compile(
    r"(?<!Quan\s)(?:H[óo]a\s+)?\b(L[ộo]c|Quy[ềe]n|Khoa|K[ỵy])\b(?!\s+T[ồo]n)")

#: The fallback every unlicensed join must collapse to, quoted in the error so the fix is one edit.
NO_RULE_FALLBACK_VI = "hai lớp được đọc độc lập, chưa có quy tắc tổng hợp cho tổ hợp này"

#: The only result tags that license one layer to be spoken of as acting on another. A rule that
#: merely *mentions* two hóa does not license "X giải Y" — the one named rule in this ruleset covers
#: Hóa Khoa and Hóa Kỵ together and forbids the cancellation claim in the same breath, which is
#: exactly the distinction: it licenses a conclusion **about** the pair, not a conclusion that one
#: resolves the other. Only an effect tag says that, and today no rule carries one for a hóa pair.
SYNTHESIS_LICENCE_TAGS = frozenset({"attenuation", "reversal", "pattern_invalidation"})
#: A rule that forbids the cancellation claim can never license a join, whatever else it carries.
_CANCELLATION_FORBIDDEN = frozenset(
    {"hoa_khoa_completely_cancels_hoa_ky", "cross_layer_cancellation"}
)


def ten_god_map(chart: dict) -> dict[str, dict]:
    """``{stem: {"id", "label", "group", "groupId"}}`` for this chart's day master.

    Read from the chart when the engine put it there, and derived from the day pillar when it did
    not, so a chart cast before this field existed is still checkable.

    A chart with **no day stem at all** yields an empty map — there is genuinely nothing to check
    against. A day stem that exists but cannot be looked up is a different thing entirely, and
    ``TenGodLookupError`` is allowed to propagate: silently returning ``{}`` there would switch the
    whole thập thần validator off for the document, which is the one failure mode this family of
    checks exists to prevent.
    """
    balance = chart.get("elementBalance") or {}
    table = balance.get("stemTenGods")
    if isinstance(table, dict) and table:
        return table
    day_can = ((balance.get("dayMaster") or {}).get("can")) or ""
    if not day_can:
        pillars = chart.get("pillars") or []
        day_can = str(pillars[2].get("can")) if len(pillars) > 2 else ""
    if not day_can:
        return {}
    from .tuvi import stem_ten_god_table  # noqa: PLC0415 — lazy, to keep this module cycle-free.

    return stem_ten_god_table(day_can)


def _ten_god_expected(table: dict, can: str) -> dict | None:
    """The engine's entry for a stem, matched tone-insensitively so "Ky" finds "Kỷ"."""
    if not table:
        return None
    wanted = _strip_tones(can)
    for stem, entry in table.items():
        if _strip_tones(stem) == wanted and isinstance(entry, dict):
            return entry
    return None


def _ten_god_accepted(claimed: str, entry: dict) -> bool:
    """Whether a written label is one of the right answers for a stem.

    The grouped name is accepted as well as the precise one: "Kỷ là Tài" says less than "Thiên Tài"
    but says nothing false, and a validator that "corrects" a true sentence into a different true
    sentence trains no one.
    """
    from .tuvi import STEM_TEN_GOD_ALIASES  # noqa: PLC0415 — lazy, to keep this module cycle-free.

    written = _strip_tones(claimed)
    canonical = _strip_tones(
        STEM_TEN_GOD_ALIASES.get(claimed.title(), claimed)
    )
    for alias, target in STEM_TEN_GOD_ALIASES.items():
        if _strip_tones(alias) == written:
            canonical = _strip_tones(target)
    return canonical in {_strip_tones(entry.get("label", "")), _strip_tones(entry.get("group", ""))}


def _ten_god_violations(sentence: str, position: int, table: dict) -> list[dict]:
    """§7 — every thập thần label in a sentence, checked against the engine's stem table."""
    out: list[dict] = []
    if not table:
        return out
    for match in _TEN_GOD_CLAIM_RE.finditer(sentence):
        can, claimed = match.group(1), match.group(2)
        entry = _ten_god_expected(table, can)
        if not entry or _ten_god_accepted(claimed, entry):
            continue
        out.append(
            {
                "code": VIOLATION_TEN_GOD_LABEL,
                "sentenceIndex": position,
                "sentence": sentence,
                "token": match.group(0),
                "can": can,
                "claimed": claimed,
                "expected": entry.get("label", ""),
                "message": (
                    f"Nhãn thập thần sai: can {can} nhìn từ nhật can là "
                    f"{entry.get('label', '')} (nhóm {entry.get('group', '')}), không phải "
                    f"{claimed}. Nhãn này do bảng thập thần của engine chốt — phải chép đúng, "
                    "không được tự gán, và không được ghi khác nhau ở hai chỗ trong cùng một bản."
                ),
            }
        )
    return out


def _frame_expectations(chart: dict, branch: int, period_index: int | None) -> dict[str, dict]:
    """``{layer: {palace, token, alternatives}}`` for one chi — what a palace claim is checked against.

    ``alternatives`` is what makes an unscoped sentence safe. The decade role of a chi depends on
    *which* đại vận is being written about, so when the period cannot be resolved from the caller or
    from the sentence, every đại vận's role for that cell is accepted and the claim is marked
    ``ambiguous`` — it is then never repaired and effectively never rejected, which is the same
    refusal-to-guess the layer check has always made. Guessing here would rewrite a correct sentence
    about đại vận 7 into a sentence about the decade the reader happens to be living.
    """
    frames = {
        frame["layer"]: {**frame, "alternatives": {_strip_tones(frame["palace"])}}
        for frame in branch_frames(chart, branch, period_index)
    }
    if period_index is None and LAYER_DECADE in frames:
        names = {
            _strip_tones(name)
            for name in (
                derive_palace(chart, LAYER_DECADE, branch, cycle.cycle_id)
                for cycle in decade_cycles(chart)
            )
            if name
        }
        if names:
            frames[LAYER_DECADE]["alternatives"] = names
            frames[LAYER_DECADE]["ambiguous"] = True
    return frames


def _frame_violation(
    sentence: str,
    position: int,
    claim: dict,
    branch: int,
    frames: dict[str, dict],
    why: str,
) -> dict | None:
    """One palace claim about a known chi, checked as a (chi, frame) pair.

    Returns ``None`` when the claim is right, or when the frame it names cannot be pinned to one
    cycle. When it is wrong *and the same name is right in another, unambiguous frame*, the record
    carries ``repairTo`` — that is the mixed-frame defect, and its fix is one label, not a rewritten
    sentence.
    """
    layer = claim.get("layer")
    if layer is None or layer not in frames:
        return None
    expected = frames[layer]
    if _strip_tones(claim["palace"]) in expected["alternatives"]:
        return None
    elsewhere = [
        frame
        for name, frame in frames.items()
        if name != layer
        and not frame.get("ambiguous")
        and _strip_tones(frame["palace"]) == _strip_tones(claim["palace"])
    ]
    record = {
        "code": VIOLATION_PALACE_FRAME,
        "sentenceIndex": position,
        "sentence": sentence,
        "token": claim["text"],
        "branch": BRANCH_NAMES_VI[branch],
        "layer": layer,
        "claimed": claim["palace"],
        "expected": expected["palace"],
        "expectedToken": expected["token"],
        "frames": [f["token"] for f in frames.values()],
    }
    if elsewhere and not expected.get("ambiguous"):
        record["repairTo"] = elsewhere[0]["token"]
        record["message"] = (
            f"Trộn hệ quy chiếu: cung {BRANCH_NAMES_VI[branch]} {why} là "
            f"{expected['token']}, còn “{claim['palace']}” là vai của chính cung đó ở khung khác "
            f"({elsewhere[0]['token']}). Phải viết “{expected['token']}” hoặc "
            f"“{elsewhere[0]['token']}” — không được lấy vai của khung này gắn hậu tố của khung "
            "kia. Nội dung luận không đổi, chỉ nhãn khung."
        )
    else:
        record["message"] = (
            f"Cung {BRANCH_NAMES_VI[branch]} {why} là {expected['token']}, không phải "
            f"“{claim['text']}”. Mọi tên cung phải suy từ cặp (chi, khung), không được đặt tên rời."
        )
    return record


#: Tý and Tỵ both strip to ``ty``. Every tone-insensitive lookup of a branch name is therefore
#: ambiguous between two *different cells six apart*, and resolving one by scanning
#: :data:`BRANCH_NAMES_VI` for the first tone-equal entry silently answers "Tý" for every Tỵ. That
#: is not hypothetical: it is why a correct "Nô Bộc gốc tại Tỵ" was checked against the palace at
#: **Tý**, found to be Mệnh, and reported as a frame error whose suggested repair was the sentence
#: that shipped — "Mệnh gốc tại Tỵ".
_TONE_AMBIGUOUS_BRANCHES = frozenset(
    {
        flat
        for flat in (_strip_tones(name) for name in BRANCH_NAMES_VI)
        if [_strip_tones(n) for n in BRANCH_NAMES_VI].count(flat) > 1
    }
)


def branch_from_text(text: str) -> int:
    """The branch index a written chi denotes — exact spelling first, and never a guess.

    An exact match always wins. A tone-stripped match is accepted only when it is *unambiguous*;
    for the Tý/Tỵ pair it is not, so this returns ``-1`` rather than picking one. A caller that
    cannot tell which cell is meant must do nothing, because acting on the wrong cell here rewrites
    a correct sentence into a wrong one.
    """
    value = (text or "").strip()
    if value in BRANCH_NAMES_VI:
        return BRANCH_NAMES_VI.index(value)
    flat = _strip_tones(value)
    if flat in _TONE_AMBIGUOUS_BRANCHES:
        return -1
    for index, name in enumerate(BRANCH_NAMES_VI):
        if _strip_tones(name) == flat:
            return index
    return -1


def _claim_branch(chart: dict, claim: dict, scope: int | None) -> int:
    """The chi a palace token denotes — :func:`derive_palace` run backwards, and never a guess.

    A palace token carries its own frame, so the cell it names is derivable: rotate that frame's
    board and find the branch wearing the name. Returns ``-1`` whenever the answer is not unique —
    a composite token with no layer, an annual token for a year this chart cannot resolve, or a
    đại vận token with no period in scope, where the same role sits on a different chi in every
    decade. Acting on a guessed cell here would rewrite a correct sentence into a wrong one, which
    is the failure this whole family of checks exists to prevent.
    """
    layer = claim.get("layer")
    wanted = _strip_tones(claim.get("palace") or "")
    if not layer or not wanted:
        return -1
    if layer == LAYER_DECADE:
        # No period in scope means no board to rotate — every decade names this role differently.
        cycle = current_decade_cycle(chart, scope) if scope is not None else None
        if cycle is None:
            return -1
        mapping = palace_map(chart, LAYER_DECADE, cycle.cycle_id)
    elif layer == LAYER_ANNUAL:
        annual = annual_cycle(chart)
        year = claim.get("year")
        if annual is None or (year is not None and annual.year != year):
            return -1
        mapping = palace_map(chart, LAYER_ANNUAL)
    else:
        mapping = palace_map(chart, LAYER_NATAL)
    hits = [branch for branch, name in mapping.items() if _strip_tones(name) == wanted]
    return hits[0] if len(hits) == 1 else -1


def _lender_chinh_tinh(chart: dict, branch: int) -> set[str]:
    """The chính tinh actually standing on one cell, tone-stripped — what a borrow clause lends."""
    for palace in chart.get("palaces") or []:
        try:
            if int(palace.get("branch", -1)) != branch:
                continue
        except (TypeError, ValueError):
            continue
        return {
            _strip_tones(str(star.get("name") or ""))
            for star in palace.get("stars") or []
            if star.get("kind") == "chính" and star.get("name")
        }
    return set()


def _is_star_borrow(sentence: str, chart: dict, source: int) -> bool:
    """Whether "mượn … từ" in this sentence is the vô-chính-diệu borrow and not a figure of speech.

    A chi anchor is itself the evidence, but a clause anchored only by a palace token has none, and
    "Tử Tức gốc … phải mượn kinh nghiệm từ Phụ Mẫu gốc" is ordinary prose about a palace that
    happens to be vô chính diệu. Two signals are accepted, either alone: the sentence says **vô
    chính diệu**, or it names a chính tinh the lending cell genuinely holds. A metaphor carries
    neither, so it is left alone — the standing rule being that deleting a correct sentence is the
    worse failure.
    """
    flat = _strip_tones(sentence)
    if "vo chinh dieu" in flat:
        return True
    return any(star and star in flat for star in _lender_chinh_tinh(chart, source))


def _palace_frame_violations(
    sentence: str,
    position: int,
    chart: dict,
    claims: list[dict],
    borrow_sources: dict[int, int],
    scope: int | None,
) -> list[dict]:
    """§7 — palace claims anchored to a cell the sentence itself pins down, including borrow claims.

    Only three anchors are trusted, and deliberately only three, because a wrong flag deletes a
    correct sentence:

    1. a **borrow clause** — "cung Mùi vô chính diệu … mượn … từ X" — where the lending cell is the
       chi facing the vô chính diệu palace and the engine knows both, so X is checkable outright;
    2. the **same borrow clause introduced by a palace token** — "Tật Ách gốc vô chính diệu …
       mượn … từ X" — where the borrower is resolved back to its chi before the same check runs,
       and only when the clause is demonstrably a star borrow (see :func:`_is_star_borrow`);
    3. a palace token **apposed to a chi**: "tại cung Sửu, tức Phụ Mẫu gốc", "Phụ Mẫu gốc tại Sửu".

    Anything looser is refused on purpose. "Mệnh gốc tại Tý, chiếu sang Thiên Di gốc" names one chi
    and two palaces, and only the first is about that cell — a validator that assumed otherwise
    would delete a perfectly correct sentence, which is a worse outcome than the defect it hunts.

    **Anchor 2 is the one that was missing, and its absence is a whole defect class, not an edge
    case.** The borrow check was reached only through a chi the sentence was under no obligation to
    contain, while the house style writes palaces as tokens: "Tật Ách gốc vô chính diệu, mượn Thái
    Dương (Đắc) và Thái Âm (Đắc) từ Phụ Mẫu gốc" names no chi at all, so the lender went unchecked.
    The *identical* false claim was caught as "Cung Mùi … từ Phu Thê gốc" and missed as "Tật Ách gốc
    … từ Phu Thê gốc" — the check was keyed on the phrasing rather than on the claim. That is also
    why the sentence could not be verified where it stood: a reader had to re-derive Mùi → xung
    chiếu Sửu → Sửu là Phụ Mẫu by hand to know whether to believe it.
    """
    out: list[dict] = []
    if not claims:
        return out

    anchors: list[tuple[int, int, int]] = []  # (branch, start, end)
    for match in _BRANCH_ANCHOR_RE.finditer(sentence):
        index = branch_from_text(match.group(1))
        if index >= 0:
            anchors.append((index, match.start(), match.end()))

    borrow = _BORROW_RE.search(sentence)
    if borrow:
        lending = {borrow_sources[b] for b, _, _ in anchors if b in borrow_sources}
        if not lending:
            # No chi names the borrower, so read it off the palace token that introduces the clause
            # — the nearest one *before* "mượn … từ", which is the cell doing the borrowing. It is
            # used only when it resolves to a single chi that the engine agrees is vô chính diệu;
            # anything else leaves the clause unchecked exactly as before rather than guessed at.
            preceding = [
                claim for claim in claims
                if claim.get("end") is not None and claim["end"] <= borrow.start()
            ]
            if preceding:
                borrower = _claim_branch(chart, preceding[-1], scope)
                if borrower in borrow_sources and _is_star_borrow(
                    sentence, chart, borrow_sources[borrower]
                ):
                    lending = {borrow_sources[borrower]}
        if len(lending) == 1:
            source = lending.pop()
            frames = _frame_expectations(chart, source, scope)
            after = [claim for claim in claims if claim.get("start", 0) >= borrow.end()]
            if after:
                found = _frame_violation(
                    sentence, position, after[0], source, frames,
                    "cho mượn sao (xung chiếu của cung vô chính diệu đã nêu)",
                )
                if found:
                    out.append(found)
                    return out

    for claim in claims:
        for branch, start, end in anchors:
            if claim.get("start") is None:
                continue
            if end <= claim["start"] and _apposed(sentence[end:claim["start"]]):
                pass
            elif claim["end"] <= start and _apposed(sentence[claim["end"]:start]):
                pass
            else:
                continue
            found = _frame_violation(
                sentence, position, claim, branch,
                _frame_expectations(chart, branch, scope), "trong câu này",
            )
            if found:
                out.append(found)
            break
    return out


#: What may stand between a chi and a palace token for the two to be about the same cell. Anything
#: else — "chiếu sang", "xung với", a verb, another clause — means the token is about somewhere else.
_APPOSED_RE = re.compile(r"^[\s,;()–—-]*(?:t[ứu]c\s*(?:l[àa])?|l[àa]|hay|ho[ặa]c|=)?[\s,;()–—-]*$", re.I)


def _apposed(between: str) -> bool:
    """Whether a chi and a palace token sit in apposition, i.e. name the same cell."""
    return bool(_APPOSED_RE.match(between or ""))


def _hoa_mentions(sentence: str) -> list[tuple[int, str]]:
    """``[(position, "Khoa"), …]`` — each transformation the sentence names, in order."""
    out: list[tuple[int, str]] = []
    for match in _HOA_MENTION_RE.finditer(sentence):
        out.append((match.start(), _strip_tones(match.group(1))))
    return out


def licensed_hoa_pairs(chart: dict) -> set[frozenset]:
    """Which pairs of hóa a **fired named rule** allows a reading to combine into one conclusion.

    A rule that fired is a licence with a name, a source and a span behind it; anything else is the
    model deciding on its own that one transformation resolves another. There is no rule teaching
    "Khoa giải Kỵ" in this ruleset today, which is why the phrase is refused — not because the
    doctrine does not exist, but because a doctrine that is not in the ruleset cannot be applied
    consistently across a document, and inconsistency is exactly what shipped.
    """
    pairs: set[frozenset] = set()
    for record in chart_records(chart):
        if record.get("ruleId") in (NO_SYNTHESIS_RULE, "", None):
            continue
        tags = {str(tag).lower() for tag in record.get("resultTags") or []}
        forbidden = {str(claim).lower() for claim in record.get("forbiddenClaims") or []}
        if not (tags & SYNTHESIS_LICENCE_TAGS) or (forbidden & _CANCELLATION_FORBIDDEN):
            continue
        names = {
            _strip_tones(HOA_NAMES.get(code, code)).replace("hoa ", "")
            for code in (record.get("transformations") or {}).values()
            if code
        }
        names = {n for n in names if n}
        for first in names:
            for second in names:
                if first != second:
                    pairs.add(frozenset((first, second)))
    return pairs


def _synthesis_violations(
    sentence: str, position: int, licensed: set[frozenset], chart: dict | None = None
) -> list[dict]:
    """§3 — a conclusion verb joining two factors needs a named rule; otherwise only the fallback.

    Two passes over the same sentence, because they answer the same question about different
    subjects and neither subsumes the other:

    1. the **hóa** pass below, which is the original one and stays exactly as it was;
    2. :mod:`fate_reader.causal_guard`, which asks it of **every factor the engine places** — the
       lục sát, Tuần/Triệt, Lộc Tồn, the vòng Trường Sinh stages and the chính tinh.

    The second exists because the first could only ever see four subjects. "Hóa Khoa giải Hóa Kỵ"
    was refused and "Triệt giải Hóa Kỵ", "Tuần khắc chế Hóa Kỵ" and "Dưỡng kìm Địa Không" were all
    allowed — not by a decision, but because the sentence named one hóa or none, so the pass returned
    before it reached its verb list. Same contract, same verbs, same fallback; the subject vocabulary
    is what was missing.
    """
    out: list[dict] = []
    from . import causal_guard  # noqa: PLC0415 — lazy: causal_guard reads back from this module.

    for claim in causal_guard.violations(sentence, chart):
        out.append(
            {
                "code": VIOLATION_UNLICENSED_SYNTHESIS,
                "sentenceIndex": position,
                "sentence": sentence,
                "verb": claim.verb,
                "message": (
                    f"Câu này nói {claim.subject_a} “{claim.verb}” {claim.subject_b} — đó là một "
                    f"khẳng định NHÂN QUẢ ({claim.family}), không phải tổng hợp nghĩa. Hai yếu tố "
                    "cùng tác động lên một lĩnh vực thì được mô tả song song, tăng cường nhau, mâu "
                    "thuẫn nhau hoặc đặt điều kiện cho nhau mà không cần quy tắc riêng; nhưng nói "
                    "bên này giải/cứu/chế/phá/làm mạnh/làm yếu/triệt tiêu/đổi bản chất bên kia thì "
                    f"phải có quy tắc tương tác có tên trong ruleset {RULESET_ID}. Chưa có quy tắc "
                    f"cho cặp này, nên chỉ được nêu hai nghĩa cùng tồn tại ({NO_RULE_FALLBACK_VI})."
                ),
            }
        )
    mentions = _hoa_mentions(sentence)
    if len(mentions) < 2:
        return out
    for verb in _SYNTHESIS_VERB_RE.finditer(sentence):
        if _NEGATION_RE.search(sentence[max(0, verb.start() - 24):verb.start()]):
            continue
        before = {name for pos, name in mentions if pos < verb.start()}
        after = {name for pos, name in mentions if pos >= verb.end()}
        joined = {frozenset((a, b)) for a in before for b in after if a != b}
        unlicensed = joined - licensed
        if not unlicensed:
            continue
        pair = sorted(sorted(p) for p in unlicensed)[0]
        out.append(
            {
                "code": VIOLATION_UNLICENSED_SYNTHESIS,
                "sentenceIndex": position,
                "sentence": sentence,
                "verb": verb.group(0),
                "pair": [p.title() for p in pair],
                "message": (
                    f"Câu này nối hai lớp dữ kiện bằng động từ kết luận “{verb.group(0)}” "
                    f"({' + '.join(p.title() for p in pair)}) mà không có quy tắc có tên nào trong "
                    f"ruleset {RULESET_ID} cho phép. Khi không có quy tắc, chỉ được viết đúng một "
                    f"câu chuẩn: {NO_RULE_FALLBACK_VI}. Nếu muốn dùng thuyết này thì phải đặt thành "
                    "quy tắc có tên và áp dụng nhất quán ở mọi mục, không được lúc dùng lúc không."
                ),
            }
        )
        break
    # One sentence, one report. "Hóa Khoa giải Hóa Kỵ" is seen by both passes — it is a hóa pair and
    # a factor pair — and reporting it twice would make the correction prompt repeat itself and the
    # violation counts double for no new information.
    seen: set[tuple] = set()
    unique: list[dict] = []
    for violation in out:
        key = (violation["code"], violation["sentenceIndex"], violation["verb"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(violation)
    return unique


def validate_narrative(
    text: str,
    chart: dict,
    period_index: int | None = None,
    focus_layer: str | None = None,
) -> list[dict]:
    """Every rule violation in a generated reading, as records a caller can act on.

    This is the gate the acceptance criteria describe. It only fires when a sentence makes a
    **transformation claim** — it names a star and its hóa — so ordinary prose about a palace is
    never touched, and it is unforgiving about the things that must never ship again.

    Two separate questions are asked of every palace a transformation claim names:

    1. **Is it labelled?** (§5) A bare palace name, or a fused "Mệnh vận", is rejected on sight.
       The only sanctioned forms are ``<cung> gốc``, ``<cung> của bàn đại vận`` and
       ``Lưu <cung> năm <year>``.
    2. **Is it the right palace for that label's layer?** Each token is checked against
       ``palace_map[layer][branch]`` for the cycle that produced the transformation — never against
       a stored palace field.

    ``period_index`` scopes the decade check to the đại vận being written about. Without it the
    period is resolved from the sentence's own age span or years, and if that fails a palace is only
    rejected when it is wrong for *every* candidate period. ``focus_layer`` is the layer the calling
    section is reporting; when given, a transformation claim that names palaces must name the focus
    layer's palace at least once, because choosing the layer is the section's job, not the model's.

    Three further families are checked on **every** sentence, not only on transformation claims,
    because that restriction is precisely how they escaped: a thập thần label, a borrow clause and a
    "Khoa giải Kỵ" verdict can all be written without naming a star and its hóa together.
    """
    violations: list[dict] = []
    sentences = _sentences(text)
    records = transformation_records(chart, period_index, all_periods=True)
    expectations = _decade_expectations(chart)
    annual = annual_cycle(chart)
    ten_gods = ten_god_map(chart)
    borrow_sources = vo_chinh_dieu_sources(chart)
    licensed = licensed_hoa_pairs(chart)

    for position, sentence in enumerate(sentences):
        flat = _strip_tones(sentence)
        claims, spans = _palace_claims(sentence)
        scope = period_index if period_index is not None else _period_in_sentence(
            sentence, expectations
        )
        # A transformation claim: this sentence names a star *and* the hóa it carries.
        matched = [
            record
            for record in records
            if _strip_tones(record["targetStar"]) in flat
            and _strip_tones(record["transformationVi"]) in flat
        ]

        violations.extend(_ten_god_violations(sentence, position, ten_gods))
        violations.extend(_giap_violations(sentence, position, chart, scope))
        violations.extend(_giap_layer_violations(sentence, position, chart))
        violations.extend(_annual_provenance_violations(sentence, position, chart))
        violations.extend(_relation_violations(sentence, position, chart))
        violations.extend(_anchor_branch_violations(sentence, position, chart, scope))
        violations.extend(_transformation_pair_violations(sentence, position, chart, period_index))
        violations.extend(_period_span_violations(sentence, position, chart))
        violations.extend(
            _palace_frame_violations(sentence, position, chart, claims, borrow_sources, scope)
        )
        # The literal phrase keeps its own code — it is the defect with a name — and the general
        # check stands down for that sentence so one mistake is reported once.
        literal_khoa_ky = "khoa giai ky" in flat and not _khoa_giai_ky_allowed(chart)
        if not literal_khoa_ky:
            violations.extend(_synthesis_violations(sentence, position, licensed, chart))

        if matched:
            violations.extend(
                _palace_label_violations(sentence, position, claims, spans)
            )
            violations.extend(
                _palace_layer_violations(sentence, position, claims, matched, scope, annual)
            )
            if focus_layer and claims and not any(
                claim.get("layer") == focus_layer for claim in claims
            ):
                violations.append(
                    {
                        "code": VIOLATION_FOCUS_LAYER,
                        "sentenceIndex": position,
                        "sentence": sentence,
                        "focusLayer": focus_layer,
                        "message": (
                            f"Mục này đang báo cáo lớp {focus_layer}; câu có tên cung thì phải nêu "
                            f"nhãn của chính lớp đó ({_focus_hint(focus_layer, annual)}). Lớp do "
                            "section controller chọn, không phải do người viết chọn."
                        ),
                    }
                )

        for pattern, what in _SCALAR_PATTERNS:
            if pattern.search(sentence):
                violations.append(
                    {
                        "code": VIOLATION_SCALAR,
                        "sentenceIndex": position,
                        "sentence": sentence,
                        "message": f"Rule 0: không được dùng {what} để biểu diễn cát–hung hay cường độ.",
                    }
                )
                break

        if literal_khoa_ky:
            violations.append(
                {
                    "code": VIOLATION_AUTO_KHOA_GIAI_KY,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "message": (
                        "Không có named rule KHOA_GIAI_KY_* cho tổ hợp này, nên không được dùng cụm "
                        f"'Khoa giải Kỵ'; phải đọc hai hóa như hai lớp độc lập ({NO_RULE_FALLBACK_VI}). "
                        "Nếu muốn dùng thuyết 'Khoa năng giải Kỵ' thì phải đặt thành quy tắc có tên "
                        "trong ruleset và áp dụng nhất quán ở mọi mục, không được lúc dùng lúc không."
                    ),
                }
            )

        if any(pattern.search(sentence) for pattern in _ABSOLUTE_PATTERNS):
            violations.append(
                {
                    "code": VIOLATION_ABSOLUTE_CLAIM,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "message": "Không được kết luận chắc chắn hao hụt / chắc chắn không hao hụt.",
                }
            )

        if any(pattern.search(sentence) for pattern in _CANCELLATION_PATTERNS):
            violations.append(
                {
                    "code": VIOLATION_CROSS_LAYER_CANCELLATION,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "message": (
                        "Không được nói một hóa xóa/thắng hóa kia; tương tác chéo lớp phải có "
                        "relation type và named rule."
                    ),
                }
            )

        if "cu mon" in flat and "ky" in flat and any(
            _strip_tones(word) in flat for word in _CAREER_WORDS
        ):
            violations.append(
                {
                    "code": VIOLATION_AUTO_CAREER,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "message": (
                        "Cự Môn Hóa Kỵ không được tự động chuyển thành nghề nói / tư vấn / pháp lý / "
                        "bán hàng — kết luận nghề nghiệp chỉ phát từ cung nghề nghiệp và một rule có nguồn."
                    ),
                }
            )

    return violations


def _focus_hint(layer: str, annual: Cycle | None) -> str:
    """The canonical token shape for a layer, quoted back in an error message."""
    if layer == LAYER_NATAL:
        return "“<cung> gốc”"
    if layer == LAYER_DECADE:
        return "“<cung> của bàn đại vận”"
    year = annual.year if annual and annual.year else "<năm>"
    return f"“Lưu <cung> năm {year}”"


def _palace_label_violations(
    sentence: str, position: int, claims: list[dict], spans: list[tuple[int, int]]
) -> list[dict]:
    """§5 — a palace in a transformation claim must wear one of the three sanctioned labels."""
    out: list[dict] = []
    for claim in claims:
        if claim.get("composite"):
            out.append(
                {
                    "code": VIOLATION_PALACE_TOKEN,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "token": claim["text"],
                    "message": (
                        f"“{claim['text']}” là cụm ghép lớp và bị cấm. Dùng đúng một trong ba nhãn: "
                        f"“{claim['palace']} gốc”, “{claim['palace']} của bàn đại vận”, hoặc "
                        f"“Lưu {claim['palace']} năm <năm>”."
                    ),
                }
            )
    for bare in _bare_palaces(sentence, spans):
        out.append(
            {
                "code": VIOLATION_PALACE_TOKEN,
                "sentenceIndex": position,
                "sentence": sentence,
                "token": bare,
                "message": (
                    f"Tên cung “{bare}” đứng trần trong một câu có tứ hóa. Mọi tên cung phải kèm "
                    f"nhãn lớp: “{bare} gốc”, “{bare} của bàn đại vận”, hoặc “Lưu {bare} năm <năm>”."
                ),
            }
        )
    return out


def _palace_layer_violations(
    sentence: str,
    position: int,
    claims: list[dict],
    matched: list[dict],
    scope: int | None,
    annual: Cycle | None,
) -> list[dict]:
    """Each labelled palace is checked against ``palace_map`` for the layer its label names.

    The decade check is scoped to the đại vận the sentence is about; when that cannot be resolved, a
    palace is rejected only if it is wrong for every candidate period, and the message says which
    periods were considered rather than pretending to know which was meant.
    """
    out: list[dict] = []
    for claim in claims:
        layer = claim.get("layer")
        if layer is None:
            continue  # composite tokens are handled as a label violation, not a mapping one
        claimed = _strip_tones(claim["palace"])

        if layer == LAYER_ANNUAL:
            year = claim.get("year")
            if annual is None or annual.year is None or int(year) != int(annual.year):
                out.append(
                    {
                        "code": VIOLATION_ANNUAL_UNRESOLVED,
                        "sentenceIndex": position,
                        "sentence": sentence,
                        "token": claim["text"],
                        "claimedYear": year,
                        "chartYear": annual.year if annual else None,
                        "message": (
                            f"Lá số này chỉ an lưu niên cho năm {annual.year if annual else '?'}, "
                            f"nên cung lưu niên năm {year} CHƯA được resolver xác nhận và không "
                            "được khẳng định. An lại lá số cho năm đó rồi mới nói."
                        ),
                    }
                )
                continue
            expected = {_strip_tones(record["annualPalace"]) for record in matched}
            if expected and claimed not in expected:
                sample = matched[0]
                out.append(
                    {
                        "code": VIOLATION_LAYER_PALACE,
                        "sentenceIndex": position,
                        "sentence": sentence,
                        "layer": LAYER_ANNUAL,
                        "token": claim["text"],
                        "star": sample["targetStar"],
                        "transformation": sample["transformationVi"],
                        "expected": sorted({record["annualPalace"] for record in matched}),
                        "message": (
                            f"{sample['transformationVi']} {sample['targetStar']} tại "
                            f"{sample['targetBranchVi']} rơi vào "
                            f"{palace_token(LAYER_ANNUAL, sample['annualPalace'], annual.year)}, "
                            f"không phải cung đã nêu."
                        ),
                    }
                )
            continue

        if layer == LAYER_NATAL:
            expected = {_strip_tones(record["natalPalace"]) for record in matched}
            if expected and claimed not in expected:
                sample = matched[0]
                out.append(
                    {
                        "code": VIOLATION_LAYER_PALACE,
                        "sentenceIndex": position,
                        "sentence": sentence,
                        "layer": LAYER_NATAL,
                        "token": claim["text"],
                        "star": sample["targetStar"],
                        "transformation": sample["transformationVi"],
                        "expected": sorted({record["natalPalace"] for record in matched}),
                        "message": (
                            f"{sample['transformationVi']} {sample['targetStar']} tại "
                            f"{sample['targetBranchVi']} đứng ở "
                            f"{palace_token(LAYER_NATAL, sample['natalPalace'])}, không phải cung đã nêu."
                        ),
                    }
                )
            continue

        # LAYER_DECADE
        scoped = [
            record
            for record in matched
            if scope is None or _decade_index_of(record) == scope
        ]
        if not scoped:
            scoped = matched
        expected = {_strip_tones(record["decadePalace"]) for record in scoped}
        if expected and claimed not in expected:
            sample = scoped[0]
            names = sorted(
                {
                    f"{record['decadePalace']} ({record['decadeCycleLabel'] or record['sourceCycleLabel']})"
                    for record in scoped
                }
            )
            out.append(
                {
                    "code": VIOLATION_LAYER_PALACE,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "layer": LAYER_DECADE,
                    "token": claim["text"],
                    "star": sample["targetStar"],
                    "transformation": sample["transformationVi"],
                    "periodIndex": scope,
                    "expected": names,
                    "message": (
                        f"{sample['transformationVi']} {sample['targetStar']} tại "
                        f"{sample['targetBranchVi']} nằm ở "
                        f"{palace_token(LAYER_DECADE, sample['decadePalace'])}, chồng lên "
                        f"{palace_token(LAYER_NATAL, sample['natalPalace'])} — không phải cung đã nêu."
                        if scope is not None
                        else (
                            f"{sample['transformationVi']} {sample['targetStar']} không nằm ở cung "
                            f"đã nêu trong bất kỳ đại vận nào; các cung đúng: {', '.join(names)}."
                        )
                    ),
                }
            )
    return out


def _decade_index_of(record: dict) -> int | None:
    """The đại vận number a record's decade palace belongs to, read off its cycle id."""
    cycle_id = record.get("decadeCycleId") or ""
    parts = cycle_id.split(":")
    if len(parts) >= 2 and parts[0] == "DECADE":
        try:
            return int(parts[1])
        except ValueError:
            return None
    return None


def _decade_expectations(chart: dict) -> list[dict]:
    """For every đại vận, each hóa's star, label and the palace it *actually* occupies in that layer."""
    birth_year = 0
    try:
        birth_year = int((chart.get("lunar") or {}).get("year") or 0)
    except (TypeError, ValueError):
        birth_year = 0
    out: list[dict] = []
    for period in chart.get("daiVan") or []:
        try:
            start_age = int(period.get("startAge"))
            end_age = int(period.get("endAge"))
        except (TypeError, ValueError):
            start_age = end_age = -1
        # Âm age: age 1 falls on the birth year, so the period covers birth_year + age − 1.
        years = (
            list(range(birth_year + start_age - 1, birth_year + end_age))
            if birth_year and start_age >= 0
            else []
        )
        for item in period.get("tuHoa") or []:
            star = str(item.get("star") or "")
            label = str(item.get("label") or "")
            if not star or not label:
                continue
            out.append(
                {
                    "index": int(period.get("index", 0)),
                    "startAge": start_age,
                    "endAge": end_age,
                    "years": years,
                    "star": star,
                    "label": label,
                    "decadePalace": str(item.get("palaceByVan") or ""),
                    "natalPalace": str(item.get("palace") or ""),
                    "branchName": str(item.get("branchName") or ""),
                }
            )
    return out


_AGE_SPAN_RE = re.compile(r"\b(\d{1,3})\s*[-–—]\s*(\d{1,3})\s*tu[ổo]i", re.I)
_YEAR_RE = re.compile(r"\b(19|20|21)\d{2}\b")


def _period_in_sentence(sentence: str, expectations: list[dict]) -> int | None:
    """Which đại vận a sentence is talking about, from its age span or the years it names.

    Without this, "Hóa Quyền Tử Vi vào Mệnh vận" could not be judged: the same star carries the same
    transformation in more than one period, each with a different decade palace, so the validator
    would have to guess which one the sentence meant. It never guesses — it resolves the period, or
    it only rejects a palace that is wrong for *every* candidate.
    """
    span = _AGE_SPAN_RE.search(sentence)
    if span:
        start, end = int(span.group(1)), int(span.group(2))
        for exp in expectations:
            if exp["startAge"] == start and exp["endAge"] == end:
                return exp["index"]
    years = {int(match.group(0)) for match in _YEAR_RE.finditer(sentence)}
    if years:
        hits = {exp["index"] for exp in expectations if years & set(exp["years"])}
        if len(hits) == 1:
            return hits.pop()
    return None


def _khoa_giai_ky_allowed(chart: dict) -> bool:
    """Whether any fired named rule permits the phrase. There is no such rule today — by design."""
    for record in chart_records(chart):
        if record.get("ruleId") == NO_SYNTHESIS_RULE:
            continue
        if "khoa_giai_ky" in [tag.lower() for tag in record.get("resultTags") or []]:
            return True
    return False


#: The English half of §3, for copy the engine ships in English. The Vietnamese
#: :data:`_SYNTHESIS_VERB_RE` never matched an English sentence, so an English UI string could assert
#: in plain words ("cushioned", "cancels out") exactly what the Vietnamese one is refused for.
_SYNTHESIS_VERB_EN_RE = re.compile(
    r"\b(resolv\w*|cancel\w*|neutralis\w*|neutraliz\w*|offset\w*|cushion\w*|soften\w*|"
    r"mitigat\w*|amplif\w*|counteract\w*|compensat\w*|lighten\w*|temper(?:s|ed|ing)?|"
    r"outweigh\w*|undo(?:es|ne)?)\b",
    re.I,
)
#: A hóa named in the English board's vocabulary, which is what the English UI strings use.
_HOA_MENTION_EN_RE = re.compile(
    r"Transformation\s+of\s+(Status|Obstruction|Wealth|Power|Prosperity|Authority)", re.I
)
#: A negation **in the same clause** as the claim. Wider than :data:`_NEGATION_RE`, which is anchored
#: to the word immediately before the verb: static copy states the policy at a distance ("this
#: ruleset has no named rule for Khoa giải Kỵ"), and that sentence is the policy, not a breach of it.
#: Clause-scoped rather than sentence-scoped on purpose — "Hóa Khoa không đứng ở đó, nhưng Hóa Kỵ
#: được làm nhẹ đi" negates the first clause and asserts the synthesis in the second.
_STATIC_NEGATION_RE = re.compile(
    r"\b(kh[ôo]ng|ch[ưu]a|ch[ẳa]ng|no|not|never|without|refus\w*|forbid\w*)\b", re.I
)
_CLAUSE_SPLIT_RE = re.compile(r"[,;:—–]| nh[ưu]ng | song | tuy nhi[êe]n |\bbut\b|\bwhile\b", re.I)


def _clause_around(sentence: str, position: int) -> str:
    """The clause ``position`` falls in, so a negation is only read as negating its own claim."""
    start, end = 0, len(sentence)
    for match in _CLAUSE_SPLIT_RE.finditer(sentence):
        if match.end() <= position:
            start = match.end()
        elif match.start() > position:
            end = match.start()
            break
    return sentence[start:end]


def validate_static_copy(text: str, chart: dict | None = None) -> list[dict]:
    """Every unlicensed synthesis claim in copy the **engine itself** writes.

    :func:`validate_narrative` guards what the *model* writes. It never sees a UI label, a summary
    card, a card's export line or any other string shipped in the app — and that is where the
    contradiction this exists to stop actually shipped: the summary card asserted "Hóa Khoa đồng
    cung Hóa Kỵ — Khoa giải Kỵ, cung đó phải luận nhẹ đi" on page 2 of a reader's document while the
    validated reading, on the same pair of hóa in the same palace, correctly reported
    ``NO_SYNTHESIS_RULE`` on page 21. Both statements came from this app; only one of them was ever
    checked, so the stricter rule was enforced on the layer that could be regenerated and not on the
    layer that was hard-coded.

    The rule is the same one, applied to a different author: a conclusion verb joining two hóa needs
    a fired named rule. Static copy is held to it with **nothing licensed by default** (``chart``
    omitted means no rule has fired, which is the only honest assumption for a string that is
    written before any chart exists), and in both languages, since the engine ships English copy that
    the Vietnamese verb list cannot see. A clause that *negates* the doctrine — "this ruleset has no
    named rule for Khoa giải Kỵ" — is the policy being stated, not broken, and passes.

    It is also deliberately **stricter than the narrative check on word order**. There, a verb counts
    as joining two hóa only when one is named on each side of it, which keeps a legitimate piece of
    advice ("Hóa Lộc ở Tài Bạch, Hóa Kỵ ở Điền Trạch — cần cân bằng chi tiêu") out of the results.
    Static copy has no such excuse: it is written by us, there are a few hundred strings of it, and
    the passive order — "Hóa Khoa đồng cung nên Hóa Kỵ **được làm nhẹ đi**" — is the natural
    Vietnamese phrasing of exactly the claim being refused. Here two mentions anywhere in the clause
    plus an un-negated conclusion verb is enough.
    """
    licensed = licensed_hoa_pairs(chart) if chart else set()
    violations: list[dict] = []
    from . import causal_guard  # noqa: PLC0415 — lazy: causal_guard reads back from this module.

    for position, sentence in enumerate(_sentences(text)):
        # The same §3 contract over **every** factor the engine places, not only the four hóa. Held
        # in ``strict`` mode here for the reason the docstring gives: this is copy we wrote, and the
        # passive order is the natural Vietnamese phrasing of exactly the claim being refused.
        for claim in causal_guard.violations(sentence, chart, strict=True):
            violations.append(
                {
                    "code": VIOLATION_UNLICENSED_SYNTHESIS,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "verb": claim.verb,
                    "message": (
                        f"Copy do engine viết nói {claim.subject_a} “{claim.verb}” "
                        f"{claim.subject_b} — khẳng định NHÂN QUẢ ({claim.family}) cần một quy tắc "
                        f"tương tác có tên trong ruleset {RULESET_ID}. Chỉ được nêu hai nghĩa cùng "
                        f"tồn tại ({NO_RULE_FALLBACK_VI})."
                    ),
                }
            )
        flat = _strip_tones(sentence)
        literal = flat.find("khoa giai ky")
        if literal >= 0 and not (chart and _khoa_giai_ky_allowed(chart)):
            if not _STATIC_NEGATION_RE.search(_clause_around(sentence, literal)):
                violations.append(
                    {
                        "code": VIOLATION_AUTO_KHOA_GIAI_KY,
                        "sentenceIndex": position,
                        "sentence": sentence,
                        "message": (
                            "Copy do engine viết (nhãn UI, thẻ tóm tắt, dòng xuất bản) cũng là một "
                            "khẳng định trong tài liệu của người đọc, nên chịu đúng §3: không có "
                            "named rule KHOA_GIAI_KY_* thì không được dùng cụm 'Khoa giải Kỵ'. Chỉ "
                            f"được nêu dữ kiện đồng cung và trạng thái {NO_SYNTHESIS_RULE} "
                            f"({NO_RULE_FALLBACK_VI})."
                        ),
                    }
                )
                continue
        for verb_re, mention_re, message in (
            (
                _SYNTHESIS_VERB_RE,
                _HOA_MENTION_RE,
                "Copy do engine viết nối hai hóa bằng động từ kết luận “{verb}” mà không có quy tắc "
                f"có tên nào trong ruleset {RULESET_ID} cho phép. Chỉ được nêu dữ kiện đồng cung và "
                f"trạng thái {NO_SYNTHESIS_RULE} ({NO_RULE_FALLBACK_VI}).",
            ),
            (
                _SYNTHESIS_VERB_EN_RE,
                _HOA_MENTION_EN_RE,
                "English copy joins two transformations with “{verb}” and no named rule in ruleset "
                f"{RULESET_ID} licenses it. State the co-location as a fact and the "
                f"{NO_SYNTHESIS_RULE} status instead.",
            ),
        ):
            hit = None
            for verb in verb_re.finditer(sentence):
                if _STATIC_NEGATION_RE.search(_clause_around(sentence, verb.start())):
                    continue
                # The two hóa are counted across the whole sentence, not the verb's clause: "…shares
                # a palace with the Transformation of Obstruction, so that palace is cushioned" puts
                # the subject in one clause and the verdict in the next, which is ordinary prose.
                # Only the *negation* is clause-scoped, because that is what it must attach to.
                if len({m.group(0).lower() for m in mention_re.finditer(sentence)}) >= 2:
                    hit = verb
                    break
            if hit is None:
                continue
            violations.append(
                {
                    "code": VIOLATION_UNLICENSED_SYNTHESIS,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "verb": hit.group(0),
                    "message": message.format(verb=hit.group(0)),
                }
            )
    # One sentence, one report — see :func:`_synthesis_violations`. A hóa pair is also a factor pair,
    # so both passes see it and only one of them should say so.
    seen: set[tuple] = set()
    unique: list[dict] = []
    for violation in violations:
        key = (violation.get("code"), violation.get("sentenceIndex"), violation.get("verb"))
        if key in seen:
            continue
        seen.add(key)
        unique.append(violation)
    return unique


def correction_prompt(violations: list[dict]) -> str:
    """The exact violations, quoted back to the model as a hard correction instruction.

    Regeneration only helps if the model is told *which sentence* and *what the right answer is* —
    a generic "be careful with palace names" produces the same mistake in a different sentence.
    """
    if not violations:
        return ""
    lines = [
        "\n\nSỬA LỖI BẮT BUỘC — bản trả lời trước VI PHẠM ruleset "
        f"{RULESET_ID} và đã bị validator từ chối. Viết lại toàn bộ, sửa đúng các câu sau và không "
        "được lặp lại lỗi ở câu khác:",
    ]
    for violation in violations:
        lines.append(
            f"  • [{violation.get('code', '')}] Câu bị từ chối: \"{violation.get('sentence', '')}\" "
            f"→ {violation.get('message', '')}"
        )
    lines.append(
        "  • Nhắc lại: không hệ số/tổng điểm cát–hung; không 'Khoa giải Kỵ' khi không có quy tắc có "
        "tên; không kết luận chắc chắn hao hụt hay chắc chắn không hao hụt; mỗi tên cung phải kèm "
        "đúng lớp (nguyên cục / đại vận / lưu niên); nhãn thập thần của một can phải chép đúng bảng "
        "thập thần trong dữ liệu; và mọi câu nối hai lớp bằng động từ kết luận (giải, triệt tiêu, "
        f"làm nhẹ, khuếch đại, bù) mà không có quy tắc có tên thì chỉ được viết: {NO_RULE_FALLBACK_VI}."
    )
    return "\n".join(lines)


def strip_violations(text: str, violations: list[dict]) -> str:
    """Drop the offending sentences, keeping the rest of the reading **and its shape**.

    Used as the last resort after a regeneration attempt: a reading that quietly keeps a rejected
    sentence is exactly what this refactor exists to prevent, and a missing sentence is recoverable
    while a wrong palace name is not.

    The line breaks are part of what survives. Joining the kept sentences with a space — which is
    what this did — flattened the whole reading into one paragraph, and the client renders the
    closing "Nói gọn" / "Nói bằng hình ảnh" panel by finding its label *at the start of a line*. So a
    single dropped sentence silently cost the section its paragraphs and its tinted conclusion box,
    the two things a reader navigates by.
    """
    if not violations:
        return text
    drop = {int(v.get("sentenceIndex", -1)) for v in violations}
    out: list[str] = []
    index = 0
    pos = 0
    for match in _SENTENCE_SPLIT.finditer(text):
        sentence = text[pos:match.start()]
        separator = match.group(0)
        pos = match.end()
        if not sentence.strip():
            out.append(separator)
            continue
        if index not in drop:
            out.append(sentence)
            out.append(separator)
        elif "\n" in separator:
            # The sentence goes; the paragraph break it ended does not.
            out.append(separator)
        index += 1
    tail = text[pos:]
    if tail.strip() and index not in drop:
        out.append(tail)
    kept = "".join(out)
    kept = re.sub(r"[ \t]{2,}", " ", kept)
    kept = re.sub(r"\n{3,}", "\n\n", kept)
    return kept.strip()


# --- Repair before rejection: a wrong label is one word, not a wrong sentence ----------------------
#
# Dropping a sentence is the right answer for a claim that should never have been made. It is the
# wrong answer for a claim that is **right except for one token** — and both defects this pass exists
# for are of that second kind. "Kỷ là Chính Tài" is the correct observation about the correct stem
# with the wrong label on it; "mượn Thái Dương, Thái Âm từ Phu Thê gốc" borrows the right stars from
# the right cell and takes the role from one frame with the suffix of the other. In both, everything
# the sentence goes on to conclude still stands. Deleting them costs the reader real content to fix
# a word, and the earlier review said so outright: the repair is the label, not the reasoning.
#
# So the deterministic repair runs first, and only what it cannot settle goes to the validator. It
# repairs exactly two things, both of which have a single provable right answer:
#
#   • a thập thần label that disagrees with the engine's stem table;
#   • a palace role that is right in one frame and wearing another frame's suffix.
#
# It never invents, never removes and never reorders. A palace name that is wrong in *every* frame is
# not repaired — there is no single right answer to swap in — and goes to the validator as before.


def repair_facts(
    text: str, chart: dict, period_index: int | None = None
) -> tuple[str, list[dict]]:
    """Rewrite the fact tokens whose right answer the engine knows. Returns ``(text, repairs)``."""
    if not text:
        return text, []
    ten_gods = ten_god_map(chart)
    borrow_sources = vo_chinh_dieu_sources(chart)
    expectations = _decade_expectations(chart)
    repairs: list[dict] = []
    out = text

    for sentence in _sentences(text):
        if sentence not in out:
            continue
        fixed = sentence
        scope = period_index if period_index is not None else _period_in_sentence(
            sentence, expectations
        )

        # 1. Thập thần labels — replaced right to left so earlier spans keep their offsets.
        for match in reversed(list(_TEN_GOD_CLAIM_RE.finditer(fixed))):
            entry = _ten_god_expected(ten_gods, match.group(1))
            if not entry or _ten_god_accepted(match.group(2), entry):
                continue
            start, end = match.span(2)
            repairs.append(
                {
                    "kind": VIOLATION_TEN_GOD_LABEL,
                    "from": match.group(2),
                    "to": entry.get("label", ""),
                    "sentence": sentence,
                }
            )
            fixed = fixed[:start] + entry.get("label", "") + fixed[end:]

        # 2. Frame suffixes — only where the same role is right in another frame.
        claims, _ = _palace_claims(fixed)
        frame_hits = _palace_frame_violations(fixed, 0, chart, claims, borrow_sources, scope)
        for hit in reversed(frame_hits):
            target = hit.get("repairTo")
            if not target:
                continue
            token = hit.get("token") or ""
            index = fixed.rfind(token)
            if index < 0:
                continue
            repairs.append(
                {"kind": VIOLATION_PALACE_FRAME, "from": token, "to": target, "sentence": sentence}
            )
            fixed = fixed[:index] + target + fixed[index + len(token):]

        if fixed != sentence:
            out = out.replace(sentence, fixed, 1)
    return out, repairs


# --- One document, one answer per fact -------------------------------------------------------------
#
# Each section of a reading is generated on its own, so every check above sees one section at a time
# and can only ask "is this sentence true?". The defect the review found is a different question:
# pages 20 and 33 said Kỷ is Thiên Tài, pages 29 and 31 said Chính Tài, and **every one of those
# sentences was internally well-formed**. The contradiction only exists at the document, and only the
# document can see it.
#
# This is the cheapest check of the lot and it catches all three reported defects on its own, without
# knowing any astrology: extract each fact as a normalised ``(subject, value)`` pair, and require the
# same subject to carry the same value everywhere. With a chart it also says *which* of the two
# readings is the right one; without a chart it still reports the disagreement.


def extract_facts(text: str) -> list[dict]:
    """The checkable facts a piece of prose asserts, as ``{kind, subject, value, sentence}``."""
    facts: list[dict] = []
    for sentence in _sentences(text):
        for match in _TEN_GOD_CLAIM_RE.finditer(sentence):
            facts.append(
                {
                    "kind": "TEN_GOD",
                    "subject": f"can {match.group(1)}",
                    "value": match.group(2).title(),
                    "sentence": sentence,
                }
            )
        for pattern, layer, label in (
            (_TOKEN_NATAL_RE, LAYER_NATAL, "nguyên cục"),
            (_TOKEN_NATAL_SUFFIX_RE, LAYER_NATAL, "nguyên cục"),
            (_TOKEN_DECADE_RE, LAYER_DECADE, "đại vận"),
        ):
            for match in pattern.finditer(sentence):
                anchor = _BRANCH_ANCHOR_RE.search(sentence)
                if not anchor:
                    continue
                facts.append(
                    {
                        "kind": "PALACE_FRAME",
                        "subject": f"chi {anchor.group(1)} ({label})",
                        "value": match.group(1).title(),
                        "sentence": sentence,
                    }
                )
        mentions = _hoa_mentions(sentence)
        if len(mentions) >= 2:
            for verb in _SYNTHESIS_VERB_RE.finditer(sentence):
                negated = bool(_NEGATION_RE.search(sentence[max(0, verb.start() - 24):verb.start()]))
                before = [name for pos, name in mentions if pos < verb.start()]
                after = [name for pos, name in mentions if pos >= verb.end()]
                if not before or not after or before[-1] == after[0]:
                    continue
                facts.append(
                    {
                        "kind": "SYNTHESIS",
                        "subject": "+".join(sorted({before[-1], after[0]})),
                        "value": "độc lập" if negated else "có tổng hợp",
                        "sentence": sentence,
                    }
                )
                break
    return facts


def validate_document(
    sections, chart: dict | None = None, period_index: int | None = None
) -> list[dict]:
    """Every fact a whole reading states twice with two different answers.

    ``sections`` is ``{title: text}`` or a list of ``{title, text}`` / plain strings — whatever shape
    the caller assembles its document in. With ``chart``, each disagreement also reports which value
    the engine actually licenses, so a reviewer is not left to arbitrate between two sentences.
    """
    if isinstance(sections, dict):
        items = [(str(title), str(text or "")) for title, text in sections.items()]
    else:
        items = []
        for index, raw in enumerate(sections or []):
            if isinstance(raw, dict):
                items.append((str(raw.get("title") or f"mục {index + 1}"), str(raw.get("text") or "")))
            else:
                items.append((f"mục {index + 1}", str(raw or "")))

    seen: dict[tuple[str, str], dict] = {}
    violations: list[dict] = []
    ten_gods = ten_god_map(chart or {})
    for title, text in items:
        for fact in extract_facts(text):
            key = (fact["kind"], fact["subject"])
            first = seen.get(key)
            if first is None:
                seen[key] = {**fact, "section": title}
                continue
            if _strip_tones(first["value"]) == _strip_tones(fact["value"]):
                continue
            engine = ""
            if fact["kind"] == "TEN_GOD" and ten_gods:
                entry = _ten_god_expected(ten_gods, fact["subject"].replace("can ", ""))
                engine = (entry or {}).get("label", "")
            violations.append(
                {
                    "code": VIOLATION_INTERNAL_INCONSISTENCY,
                    "kind": fact["kind"],
                    "subject": fact["subject"],
                    "first": {"section": first["section"], "value": first["value"],
                              "sentence": first["sentence"]},
                    "second": {"section": title, "value": fact["value"],
                               "sentence": fact["sentence"]},
                    "engine": engine,
                    "message": (
                        f"Cùng một dữ kiện ({fact['subject']}) được ghi hai kiểu trong một bản đọc: "
                        f"“{first['value']}” ở {first['section']} và “{fact['value']}” ở {title}"
                        + (f"; theo engine phải là “{engine}”." if engine else ".")
                    ),
                }
            )
    return violations


def repair_document(sections, chart: dict, period_index: int | None = None):
    """``repair_facts`` over a whole document, keeping its shape. Returns ``(sections, repairs)``."""
    repairs: list[dict] = []
    if isinstance(sections, dict):
        out_map = {}
        for title, text in sections.items():
            fixed, done = repair_facts(str(text or ""), chart, period_index)
            out_map[title] = fixed
            repairs.extend({**item, "section": str(title)} for item in done)
        return out_map, repairs
    out_list = []
    for index, raw in enumerate(sections or []):
        if isinstance(raw, dict):
            fixed, done = repair_facts(str(raw.get("text") or ""), chart, period_index)
            out_list.append({**raw, "text": fixed})
            repairs.extend(
                {**item, "section": str(raw.get("title") or f"mục {index + 1}")} for item in done
            )
        else:
            fixed, done = repair_facts(str(raw or ""), chart, period_index)
            out_list.append(fixed)
            repairs.extend({**item, "section": f"mục {index + 1}"} for item in done)
    return out_list, repairs


# --- Internal ids never reach the reader ----------------------------------------------------------
#
# The brief hands the model this layer's own vocabulary — rule ids, span ids, authority types, the
# ruleset id — because a record that cannot be named cannot be traced. The model then quotes them
# back: shipped readings carried "(NO_SYNTHESIS_RULE)" and "CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN" in
# the middle of ordinary prose, and one page carried a *mistyped* one ("TRIET_DIÊN") — which is
# worse than the id itself, because a reader has no way to tell a typo'd internal code from a term
# of the subject and will assume the fault is theirs.
#
# The ids are not removed from the data: ``/api/synthesis``, the records above and the dependency
# report all keep them, which is where a QA reader wants them. This scrubber is the last thing that
# touches *prose* on its way to a human, and it is deliberately deterministic — a prompt asking the
# model not to quote an id it has just been shown is a request, not a guarantee.

#: A span id as :func:`_span_id` mints it.
_SPAN_ID_RE = re.compile(r"^span_[0-9a-fA-F]{6,}$")

#: A candidate identifier: two or more word-ish parts joined by underscores. The underscore is
#: required, so ordinary prose ("vận 3.Sau") can never match, and the trailing ``.0`` of the ruleset
#: id is allowed to ride along.
_ID_TOKEN_RE = re.compile(r"[0-9A-Za-zÀ-ỹ]+(?:_[0-9A-Za-zÀ-ỹ.]+)+")

#: Lower-case field names from the record schema. They are not all-caps, so they need naming.
_INTERNAL_FIELD_NAMES = frozenset(
    {
        "rule_id", "ruleset_id", "rule_version", "span_id", "narrative_span_id", "authority_type",
        "result_tags", "forbidden_claims", "input_facts", "relation_type", "active_layer",
        "source_id", "source_location", "unresolved_conflicts", "star_systems", "source_cycle_id",
    }
)

#: Words left dangling once the id they introduced is gone ("theo quy tắc X" → "theo quy tắc").
_DANGLING_LEAD_RE = re.compile(
    r"(?:\b(?:theo|per|under)\s+)?\b(?:quy\s+tắc|mã(?:\s+quy\s+tắc)?|bản\s+ghi|rule|record|span)\b"
    r"\s*(?=[,.;:)\]]|$)",
    re.I,
)

_BRACKET_RE = re.compile(r"\s*[(\[]([^()\[\]]*)[)\]]")


def _is_internal_id(token: str) -> bool:
    """Whether ``token`` is one of this layer's identifiers rather than a word of the reading."""
    core = token.strip(".")
    if not core:
        return False
    if _SPAN_ID_RE.match(core):
        return True
    if core.lower() in _INTERNAL_FIELD_NAMES:
        return True
    letters = [c for c in core if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters)


def _drop_ids(fragment: str) -> str:
    return _ID_TOKEN_RE.sub(lambda m: "" if _is_internal_id(m.group(0)) else m.group(0), fragment)


def _has_content(fragment: str) -> bool:
    return any(c.isalnum() for c in fragment)


def _tidy(text: str) -> str:
    """Close the holes a removed id leaves — orphan brackets, doubled punctuation, empty lines."""
    out_lines: list[str] = []
    for line in text.split("\n"):
        line = _DANGLING_LEAD_RE.sub("", line)
        line = re.sub(r"[(\[]\s*[)\]]", "", line)
        line = re.sub(r"[ \t]{2,}", " ", line)
        line = re.sub(r"\s+([,.;:!?%])", r"\1", line)
        line = re.sub(r"([,;:])\s*(?=[,.;:])", "", line)
        line = re.sub(r"[—–-]\s*(?=[,.;:]|$)", "", line)
        line = re.sub(r"^\s*[—–,;:]\s*", "", line)
        line = re.sub(r"\s+$", "", line)
        if line.strip() and not _has_content(line):
            continue
        out_lines.append(line)
    # A line the scrubber emptied is dropped, but a blank line the model wrote is a paragraph break
    # and must survive, so only *newly* empty lines go.
    return "\n".join(out_lines).strip()


def strip_internal_ids(text: str) -> str:
    """Remove this layer's identifiers from prose meant for a reader.

    A bracketed aside that held nothing but an id ("(NO_SYNTHESIS_RULE)") is removed whole, because
    the empty brackets it would otherwise leave read as a rendering fault. An id in running prose is
    removed in place and the punctuation closed up around it.
    """
    if not text or "_" not in text:
        return text

    def _bracket(match: re.Match) -> str:
        inner = _drop_ids(match.group(1))
        if not _has_content(inner):
            return ""
        return " (" + inner.strip(" ,;:—–") + ")"

    return _tidy(_drop_ids(_BRACKET_RE.sub(_bracket, text)))


# --- Public composition ---------------------------------------------------------------------------


def chart_records(chart: dict, period_index: int | None = None) -> list[dict]:
    """Synthesis records for the natal layer, the annual layer and (optionally) one đại vận.

    Bounded on purpose: only palaces that actually carry a transformation or a void modifier produce
    a record, so a chart gains a handful of records rather than 36.
    """
    records: list[dict] = []
    layers: list[tuple[str, int | None]] = [(LAYER_NATAL, None), (LAYER_ANNUAL, None)]
    if period_index is not None:
        layers.insert(1, (LAYER_DECADE, period_index))
    for layer, index in layers:
        for facts in palace_facts(chart, layer, index):
            if not facts.stars:
                continue
            interesting = facts.void_modifiers or any(
                star.get("transformation") for star in facts.stars.values()
            )
            if not interesting:
                continue
            records.append(synthesize(facts).to_dict())
    return records


def synthesize_chart(chart: dict, period_index: int | None = None) -> dict:
    """The whole v2 layer for one chart: ruleset, records, cross-layer relations and open gaps."""
    records = chart_records(chart, period_index)
    cross = cross_layer_records(chart, period_index)
    unresolved = [r for r in records if r["ruleId"] == NO_SYNTHESIS_RULE]
    return {
        "ruleset": ruleset(),
        "records": records,
        "crossLayer": cross,
        "noSynthesisRule": [
            {
                "activeLayer": r["activeLayer"],
                "activePalace": r["activePalace"],
                "branchCode": r["branchCode"],
                "stars": r["stars"],
                "transformations": r["transformations"],
                "voidModifiers": r["voidModifiers"],
                "narrativeSpanId": r["narrativeSpanId"],
            }
            for r in unresolved
        ],
        "counts": {
            "records": len(records),
            "named": len(records) - len(unresolved),
            "noSynthesisRule": len(unresolved),
            "crossLayer": len(cross),
        },
    }


# --- §15 The reader-facing basis: "Cơ sở luận giải & quy tắc áp dụng" ------------------------------


#: The one heading this appendix ships under, in both surfaces, so a reader who learns it on the web
#: recognises it in the PDF.
BASIS_TITLE_VI = "Cơ sở luận giải & quy tắc áp dụng"
BASIS_TITLE_EN = "Basis of interpretation & rules applied"


def reading_basis(chart: dict, period_index: int | None = None) -> dict:
    """Everything the appendix needs: which rules were applied, on what, and from where.

    This exists because of a real tension in the brief. Provenance has to be *available* — a reading
    nobody can audit is a reading nobody can correct — but a rule id inside a sentence is noise to
    every reader who is not auditing, and the previous shape had the model suppressing ids in prose
    with no place to put them instead. So they go here: computed on the server from the same records
    the reading was rendered from, presented once, collapsed by default on the web and as an appendix
    in the PDF. The narrative body stays free of engine vocabulary; the trail stays one click away.
    """
    layer = synthesize_chart(chart, period_index)
    records = layer["records"]

    applied: dict[str, dict] = {}

    def note(rule_id: str, why: str) -> None:
        rule = RULES.get(rule_id)
        if rule is None:
            return
        entry = applied.setdefault(
            rule_id,
            {
                "ruleId": rule.rule_id,
                "ruleVersion": rule.rule_version,
                "titleVi": rule.title_vi or rule.rule_id,
                "outputType": rule.output_type,
                "combinationStatus": rule.combination_status,
                "authorityType": rule.authority_type,
                "sourceId": rule.source_id,
                "sourceLocation": rule.source_location,
                "allowedConclusions": [
                    CONCLUSIONS.get(code, code) for code in rule.allowed_conclusions
                ],
                "exceptions": [EXCEPTIONS.get(code, code) for code in rule.exceptions],
                "schoolChoice": rule.school_choice,
                "appliedTo": [],
            },
        )
        if why and why not in entry["appliedTo"]:
            entry["appliedTo"].append(why)

    for record in records:
        where = f"{record['activePalace']} ({record['branchCode']}), lớp {record['activeLayer']}"
        if record["ruleId"] not in (NO_SYNTHESIS_RULE, "", None):
            note(record["ruleId"], where)
        licence = record.get("synthesisLicence") or {}
        if licence.get("ruleId") and licence["ruleId"] not in (NO_SYNTHESIS_RULE, SINGLE_FACT):
            note(licence["ruleId"], where)

    # The two geometry rules are applied to the board itself rather than to a palace record, so they
    # are read off the canonical fact layer. Imported here rather than at module scope: the fact layer
    # depends on this module, and the dependency must keep running one way.
    from . import canon  # noqa: PLC0415

    facts = canon.canonical_facts(chart, period_index)
    for fact in facts["families"][canon.FAMILY_FLANKED_BRANCH]:
        if fact["detail"]["pair"] == "KINH_DA":
            note("RULE_KINH_DA_FLANK_PALACE_v1", f"địa chi {fact['detail']['branchVi']}")
    for fact in facts["families"][canon.FAMILY_BRANCH_RELATION]:
        # ``codes``, not ``value``: for an overlapping pair the headline is one of several answers,
        # and a rule that matched only the headline would never fire on a lục hợp published under a
        # code that outranks it.
        if canon.REL_LIU_HE in (fact["detail"].get("codes") or [fact["value"]]):
            # ``participantsVi`` rather than a/b: a relation may have one, two or three members.
            note("RULE_BRANCH_LIU_HE_v1", " – ".join(fact["detail"]["participantsVi"]))
    if facts["families"][canon.FAMILY_PALACE_MAPPING]:
        note("RULE_PALACE_LAYER_RESOLUTION_v1", "mọi tên cung trong bản luận")

    open_combinations = sorted(
        {
            record.get("combinationKey", "")
            for record in records
            if record.get("combinationStatus") == STATUS_NO_RULE and record.get("combinationKey")
        }
    )

    # --- The two halves, kept apart on purpose ---------------------------------------------------
    #
    # An appendix that lists "Lục Hợp: Tý–Sửu, Dần–Hợi, Mão–Tuất, Tỵ–Thân, Ngọ–Mùi" under a heading
    # promising the rule is not missing Thìn–Dậu from the registry — the registry has all six. It is
    # printing the pairs this chart happened to **match** under a caption that reads like a
    # definition. One list cannot be both, so there are now two, and each says which it is:
    #
    #   ruleDefinitions   — full applicability, chart-independent, every group in the registry.
    #   relationMatches   — what is actually on this board, each with its fact id and completion.
    from . import relations as _relations  # noqa: PLC0415

    matched_relations = [
        {
            "factId": fact["factId"],
            "code": fact["value"],
            "groupId": fact["detail"].get("groupId", ""),
            "participantsVi": fact["detail"].get("participantsVi", []),
            "labelVi": fact["detail"].get("labelVi", ""),
            "mixedLayer": bool(fact["detail"].get("mixedLayer")),
            "commonLayers": fact["detail"].get("commonLayers", []),
            "diagnosticOnly": bool(fact["detail"].get("diagnosticOnly")),
            "groupStatus": fact["detail"].get("groupStatus", []),
        }
        for fact in facts["families"][canon.FAMILY_BRANCH_RELATION]
    ]
    by_code: dict[str, list[dict]] = {}
    for group in _relations.registry_manifest():
        by_code.setdefault(group["code"], []).append(group)
    rule_definitions = [
        {
            "code": code,
            "labelVi": _relations.relation_label_vi(code),
            "declaredCount": _relations.GROUP_COUNTS.get(code, len(groups)),
            "actualCount": len(groups),
            "groups": [
                {
                    "groupId": item["groupId"],
                    "participantsVi": item["participantsVi"],
                    "variant": item["variant"],
                    "kind": item["kind"],
                }
                for item in groups
            ],
        }
        for code, groups in by_code.items()
    ]

    return {
        "titleVi": BASIS_TITLE_VI,
        "titleEn": BASIS_TITLE_EN,
        # §4 — the appendix is a consumer too, and the loudest one: it is what a reader quotes back
        # months later. It must name the snapshot it was built from, not just the ruleset.
        "provenance": canon.provenance(chart, period_index),
        "rulesetId": RULESET_ID,
        "rulesetVersion": RULESET_VERSION,
        "pipeline": list(PIPELINE),
        "rules": [applied[key] for key in sorted(applied)],
        "modules": [
            {"key": key, "id": value["id"], "name": value["name"], "status": value["status"]}
            for key, value in MODULES.items()
        ],
        "factSources": dict(canon.FACT_SOURCES),
        "factCounts": dict(facts["counts"]),
        # A — the registry, in full, whatever this chart matched.
        "relationRegistry": _relations.registry_fingerprint(),
        "ruleDefinitions": rule_definitions,
        # B — what this snapshot actually used, each traceable to a fact id.
        "relationMatches": matched_relations,
        # C — the release gate. A reading may ship while a source is open; it may not call itself
        # audited while one is.
        "reportStatus": report_status(),
        "combinations": [
            combination_state(key)
            for key in sorted(COMBINATIONS)
            if COMBINATIONS[key]["rule_id"] in applied
        ],
        "openCombinations": open_combinations,
        "noRuleCount": layer["counts"]["noSynthesisRule"],
        "audit": audit_synthesis(records),
        "noteVi": (
            "Bản luận chỉ diễn đạt những kết luận đã được engine cấp phép. Mỗi quy tắc dưới đây có "
            "mã, phiên bản và nguồn; tổ hợp nào chưa có quy tắc được dẫn nguồn thì các dữ kiện được "
            "đọc riêng chứ không ghép lại. Phần định nghĩa quy tắc liệt kê TOÀN BỘ phạm vi áp dụng "
            "của quy tắc, còn phần đối chiếu chỉ liệt kê những gì thực sự khớp trên lá số này — hai "
            "danh sách không được trộn vào nhau."
        ),
    }


def dependency_report(chart: dict, period_index: int | None = None) -> dict:
    """§14 — what the old ruleset would have said, what the new one says, and what was dropped.

    Carries the §1 provenance trace as well: one row per transformation span with the cycle, the
    stems, the branch and every layer's derived palace, which is what an audit reads *before*
    changing anything.
    """
    layer = synthesize_chart(chart, period_index)
    return {
        "rulesetId": RULESET_ID,
        "version": RULESET_VERSION,
        "removedRules": REMOVED_RULES,
        "modules": MODULES,
        "cycles": [c.to_dict() for c in cycles(chart)],
        "provenanceTrace": provenance_trace(chart, period_index, all_periods=True),
        "transformationRecords": transformation_records(chart, period_index, all_periods=True),
        "spans": [
            {
                "narrativeSpanId": r["narrativeSpanId"],
                "ruleId": r["ruleId"],
                "ruleVersion": r["ruleVersion"],
                "activeLayer": r["activeLayer"],
                "activePalace": r["activePalace"],
                "natalPalace": r["natalPalace"],
                "decadePalace": r["decadePalace"],
                "annualPalace": r["annualPalace"],
                "stars": r["stars"],
                "resultTags": r["resultTags"],
                "authorityType": r["authorityType"],
                "narrativeVi": r["narrativeVi"],
            }
            for r in layer["records"]
        ],
        "crossLayer": layer["crossLayer"],
        "openCombinations": layer["noSynthesisRule"],
        "counts": layer["counts"],
    }


# --- The brief the model reads --------------------------------------------------------------------


def brief_lines(
    chart: dict,
    period_index: int | None = None,
    focus_layer: str | None = None,
    all_periods: bool = False,
) -> list[str]:
    """The synthesis layer, written into the chart brief as constraints and records.

    Everything here is engine-computed. The model's job is to *say* these records in Vietnamese, not
    to combine them — combining is what produced the conclusions nobody could trace.

    ``focus_layer`` is chosen by the calling section, never by the model, and decides which
    pre-rendered palace token every sentence of that section must use. Handing over the finished
    token is the point: a model that is given a palace name and a layer will eventually staple them
    together itself, and "Mệnh vận" is what that looks like.
    """
    layer = synthesize_chart(chart, period_index)
    modules = "; ".join(
        f"{key} = {value['id']} [{value['status']}]" for key, value in MODULES.items()
    )
    lines = [
        f"BỘ QUY TẮC TỔNG HỢP: {RULESET_ID} (v{RULESET_VERSION}). Đây là PRESET LAI GHÉP CÓ CHỦ ĐÍCH, "
        "không phải một hệ thuần phái. Nguồn từng module: " + modules + ".",
        "THỨ TỰ XỬ LÝ (authority_type = PRODUCT_POLICY, KHÔNG phải quy tắc kinh điển): "
        + " → ".join(PROCESSING_ORDER)
        + ".",
        "RULE 0 — CẤM MỌI HỆ SỐ TỬ VI: không hệ số, không tổng điểm, không phần trăm, không xác suất "
        "cho cát–hung, cường độ, tỷ lệ hóa giải hay tổng điểm vận hạn. Chỉ dùng mô tả ngữ nghĩa.",
        "CẤM ma trận chung '4 Hóa × 4 độ sáng'. Không được đổi dấu kết luận chỉ vì Miếu/Vượng/Đắc/Hãm, "
        "và KHÔNG được cho rằng chỉ Hóa Kỵ mới tương tác với độ sáng.",
        "TUẦN/TRIỆT là MODIFIER độc lập, không 'sở hữu' cung và không mặc định nghĩa là 'chậm'. Hiệu "
        "ứng chỉ được lấy trong: " + ", ".join(VOID_EFFECTS) + ", và chỉ khi có named rule.",
        "KHÔNG tự động 'Khoa giải Kỵ'. Nếu không có named rule KHOA_GIAI_KY_* thì phải đọc Khoa và Kỵ "
        "như hai lớp độc lập, và tuyệt đối không nói Khoa xóa Kỵ hay bảo đảm không tổn thất.",
        "NHÃN TÊN CUNG — CHỈ CÓ BA DẠNG HỢP LỆ, và bảng dưới đây đã ghi sẵn nhãn cho từng hóa: "
        "“<cung> gốc” (bàn nguyên cục), “<cung> của bàn đại vận”, “Lưu <cung> năm <năm>”. "
        "CẤM tên cung đứng trần trong câu có tứ hóa, và CẤM mọi cụm ghép lớp kiểu “Mệnh vận”, "
        "“Phúc Đức vận”, “Tài Bạch hạn”. Chép nguyên nhãn trong bảng, KHÔNG tự ghép tên cung với "
        "tên lớp và KHÔNG tự an lại cung.",
        "CẤM khẳng định cung lưu niên của một năm mà lá số này chưa an (lá số chỉ an một năm xem). "
        "Muốn nói về năm khác thì phải an lại lá số cho năm đó.",
        # The ids below exist so a claim can be traced back to the record that licensed it. They are
        # engine vocabulary, not reading vocabulary: a reader who meets "NO_SYNTHESIS_RULE" mid
        # sentence — or worse, a mistyped one — cannot tell it from a term of the subject.
        "MÃ NỘI BỘ — TUYỆT ĐỐI KHÔNG XUẤT HIỆN TRONG BẢN LUẬN: mọi mã trong ngoặc vuông dưới đây "
        "(rule_id kiểu " + NO_SYNTHESIS_RULE + ", tên quy tắc viết HOA_CÓ_GẠCH_DƯỚI, mã span_…, "
        "authority_type, tên lớp NATAL/DECADE/ANNUAL, mã bộ quy tắc " + RULESET_ID + ") chỉ dùng để "
        "truy vết trong dữ liệu. Không được chép, không được nhắc, không được để trong ngoặc, kể cả "
        "khi muốn nói là chưa có quy tắc — khi đó hãy viết bằng lời thường: “chưa có quy tắc tổng "
        "hợp được dẫn nguồn cho tổ hợp này, nên các lớp được đọc riêng”.",
    ]
    if focus_layer:
        lines.append(
            f"LỚP BÁO CÁO CỦA MỤC NÀY (do hệ thống chọn, KHÔNG được tự đổi): {focus_layer}. Mọi câu "
            f"có tên cung trong mục này phải nêu nhãn {_focus_hint(focus_layer, annual_cycle(chart))} "
            "ít nhất một lần; các lớp khác chỉ được nhắc kèm, đúng nhãn của chúng."
        )
    records = transformation_records(chart, period_index, focus_layer, all_periods)
    if records:
        lines.append(
            "BẢNG TỨ HÓA THEO NGUỒN (mỗi dòng là MỘT record riêng — hai hóa giống nhau nhưng khác "
            "source_cycle_id là hai chuyện khác nhau, không được gộp; nhãn cung đã render sẵn, chỉ "
            "việc chép):"
        )
        for record in records:
            lines.append(
                f"    • [{record['sourceCycleId']}] {record['transformationVi']} "
                f"{record['targetStar']} tại {record['targetBranchVi']} "
                f"(can nguồn hóa: {record['transformationSourceStem']}; can của cung: "
                f"{record['palaceStemAtBranch']}) → "
                f"{record['palaceTokens'][LAYER_NATAL]} · {record['palaceTokens'][LAYER_DECADE]} "
                f"({record['decadeCycleLabel']}) · {record['palaceTokens'][LAYER_ANNUAL]}"
                + (
                    f" · NHÃN PHẢI DÙNG Ở MỤC NÀY: {record['emittedPalaceToken']}"
                    if record["emittedPalaceToken"]
                    else ""
                )
            )
    if layer["records"]:
        lines.append(
            "BẢN GHI TỔNG HỢP (đã tính sẵn — mỗi kết luận tổng hợp PHẢI render từ một bản ghi ở đây, "
            "kèm rule_id; không có bản ghi thì không được tự ghép):"
        )
        for record in layer["records"]:
            stars = ", ".join(record["stars"]) or "không có chính tinh"
            hoa = ", ".join(f"{k} {HOA_NAMES.get(v, v)}" for k, v in record["transformations"].items())
            void = ", ".join(record["voidModifiers"]) or "không"
            lines.append(
                f"    • [{record['ruleId']}] lớp {record['activeLayer']} · cung {record['activePalace']} "
                f"({record['branchCode']}) · sao: {stars} · hóa: {hoa or 'không'} · modifier: {void} "
                f"· nhãn: {', '.join(record['resultTags'])} · thẩm quyền: {record['authorityType']} "
                f"· span {record['narrativeSpanId']}"
            )
            if record["ruleId"] == NO_SYNTHESIS_RULE:
                lines.append(f"        → BẮT BUỘC đọc rời từng lớp: {record['narrativeVi']}")
            else:
                lines.append(f"        → Câu được phép (có thể diễn đạt lại, giữ nguyên nội dung): {record['narrativeVi']}")
                lines.append(
                    "        → CẤM: " + ", ".join(record["forbiddenClaims"])
                )
    for cross in layer["crossLayer"]:
        lines.append(
            f"    • [{cross['relationType']}] {cross['star']}: "
            f"{HOA_NAMES.get(cross['natal']['value'], cross['natal']['value'])} (nguyên cục, cung "
            f"{cross['natal']['palace']}) gặp "
            f"{HOA_NAMES.get(cross['other']['value'], cross['other']['value'])} (lớp "
            f"{cross['other']['layer']}, cung theo lớp {cross['other']['layerPalace'] or cross['other']['palace']}) "
            f"— nhãn: {', '.join(cross['resultTags'])}. Chưa có named cross-layer rule: KHÔNG được nói "
            "hóa này xóa hóa kia, không nói 'được rồi lại mất'."
        )
    return lines
