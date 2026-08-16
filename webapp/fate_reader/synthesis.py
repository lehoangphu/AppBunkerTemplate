"""Lớp dữ kiện, quy tắc có tên và tổng hợp truy ngược được của Tử Vi — ``FR_VI_HYBRID_VDC_TTL_2.0``.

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

# --- §1 Ruleset identity: a declared hybrid preset, module by module -------------------------------

RULESET_ID = "FR_VI_HYBRID_VDC_TTL_2.0"
RULESET_VERSION = "2.0"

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
        "id": "FR_CROSS_SOURCE_SYNTHESIS_2.0",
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


# --- §5 Named interaction rules: the whitelist ---------------------------------------------------


@dataclass(frozen=True)
class NamedRule:
    """One rule, with the exact conditions it fires on and the exact claims it may not make."""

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
    source_id="FR_CROSS_SOURCE_SYNTHESIS_2.0",
    source_location=SOURCE_PENDING,
    narrative_vi=(
        "Việc nhà cửa, tài sản hoặc thỏa thuận gia đình dễ phát sinh tranh luận và phải sửa hồ sơ "
        "hoặc phương án. Thiên Cơ Hóa Khoa cho đường xử lý qua kế hoạch, dữ liệu và giấy tờ rõ; "
        "Triệt khiến tiến trình khó đi thẳng ngay từ lần đầu."
    ),
)

#: The whole whitelist. Adding an entry is a deliberate act with a source; a combination that is not
#: here returns :data:`NO_SYNTHESIS_RULE` (§12) and is read layer by layer.
RULES: dict[str, NamedRule] = {_CO_CU_MAO.rule_id: _CO_CU_MAO}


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
    """Whether every trigger condition of a rule is satisfied by ``facts`` — all of them, exactly."""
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
        if _conditions_hold(rule.trigger_conditions, facts) and not _excluded(rule, facts):
            return rule
    return None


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


def _layered_narrative(facts: Facts) -> str:
    """§12's fallback prose: each layer read on its own, and the missing rule stated outright."""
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
    """Turn one palace's facts into a record — either a named rule's, or ``NO_SYNTHESIS_RULE``."""
    rule = match_rule(facts)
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
        )

    # No rule: emit the layers separately and say so. This is the branch that must stay boring —
    # every temptation to "just add an if" for an unusual combination ends up here on purpose.
    unresolved = []
    if brightness and transformations:
        unresolved.append("STAR_BASELINE+TRANSFORMATION_EFFECT")
    if facts.void_modifiers:
        unresolved.append("VOID_MODIFIER")
    if len(transformations) > 1:
        unresolved.append("CO_STAR_TRANSFORMATIONS")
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
        result_tags=["undetermined"],
        forbidden_claims=sorted(FORBIDDEN_CLAIMS),
        unresolved_conflicts=unresolved or ["NO_SYNTHESIS_RULE"],
        authority_type=AUTHORITY_PRODUCT_POLICY,
        source_id=MODULES["synthesis_policy"]["id"],
        source_location=SOURCE_PENDING,
        narrative_span_id=_span_id(facts, NO_SYNTHESIS_RULE),
        narrative_vi=_layered_narrative(facts),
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

#: Rule 0 — scalars standing in for cát–hung, intensity, resolution or probability.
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
                           "text": match.group(0)})
            spans.append(match.span())
    for match in _TOKEN_ANNUAL_RE.finditer(sentence):
        claims.append({"layer": LAYER_ANNUAL, "palace": match.group(1),
                       "year": int(match.group(2)), "text": match.group(0)})
        spans.append(match.span())
    for match in _TOKEN_COMPOSITE_RE.finditer(sentence):
        claims.append({"layer": None, "palace": match.group(1), "year": None,
                       "text": match.group(0), "composite": True})
        spans.append(match.span())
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
    """
    violations: list[dict] = []
    sentences = _sentences(text)
    records = transformation_records(chart, period_index, all_periods=True)
    expectations = _decade_expectations(chart)
    annual = annual_cycle(chart)

    for position, sentence in enumerate(sentences):
        flat = _strip_tones(sentence)
        claims, spans = _palace_claims(sentence)
        # A transformation claim: this sentence names a star *and* the hóa it carries.
        matched = [
            record
            for record in records
            if _strip_tones(record["targetStar"]) in flat
            and _strip_tones(record["transformationVi"]) in flat
        ]

        if matched:
            scope = period_index if period_index is not None else _period_in_sentence(
                sentence, expectations
            )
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

        if "khoa giai ky" in flat and not _khoa_giai_ky_allowed(chart):
            violations.append(
                {
                    "code": VIOLATION_AUTO_KHOA_GIAI_KY,
                    "sentenceIndex": position,
                    "sentence": sentence,
                    "message": (
                        "Không có named rule KHOA_GIAI_KY_* cho tổ hợp này, nên không được dùng cụm "
                        "'Khoa giải Kỵ'; phải đọc hai hóa như hai lớp độc lập."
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
        "đúng lớp (nguyên cục / đại vận / lưu niên)."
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
