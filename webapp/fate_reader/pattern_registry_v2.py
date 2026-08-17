"""Source Locking S2.6 — ``FR_PATTERN_REGISTRY@2.0``, the corrected pattern ontology in production.

S2.5 asked what the engine's seventeen concepts actually *are* and answered with an ontology: one
category, ``PatternDefinition``, had been doing the work of seven. S2.6 is where that answer becomes
code. Nine doctrine decisions came back approved, and this module is their registry.

**V1 is not mutated.** :mod:`fate_reader.patterns` still holds ``FR_PATTERN_REGISTRY@1.0``, its
manifest hash still pins to the frozen value, and its engine still runs — it is kept reachable for
migration and regression comparison, and *only* for that. What changed is who is authoritative: no
V1 id may reach production narrative any more, and :data:`LEGACY_MIGRATION` says so for each of the
seventeen with ``production_reachable = False``.

The correction in one table:

=============================  ==============================================================
``STAR_FAMILY``                Tử Phủ Vũ Tướng and Sát Phá Tham stop being cách. The three
                               Sát–Phá–Tham stars *always* meet in tam hợp by the construction
                               of the star system, so a detector for them fired on every chart
                               ever cast and carried no information.
``DESCRIPTIVE_CONFIGURATION``  Không Kiếp / Hỏa Linh đồng cung, and the six any-palace flank
                               geometries. Still detected, exactly as before; simply no longer
                               called a *cách*, because no source names them one.
``FLANK_PATTERN``              The named form is 夾**命**. Five pairs get a Mệnh-anchored named
                               concept; the same geometry at any other palace stays descriptive.
``PALACE_STATE``               Vô chính diệu is a property of a cung. The named 命無正曜 is a
                               separate concept with a **new** id — the old one is deprecated,
                               never silently redefined.
``TRANSFORMATION_PATTERN``     Declared, never evaluated. 羊陀夾忌 needs Hóa Kỵ in its own
                               definition and Phase 3A forbids tứ hóa in existence verdicts;
                               that is an architecture decision, not a missing parameter.
``PATTERN_FAMILY``             Cự Nhật, Nhật Nguyệt, Phủ Tướng, Tam kỳ gia hội. Umbrella names
                               over several distinct structures — never detectable as one thing.
=============================  ==============================================================

Three rules hold the file together, and each is enforced at construction rather than by review:

1. **One concept, one doctrinal variant.** A definition reading "X or Y" is one no school teaches
   and no reader can check, so :class:`ConceptV2` refuses a concept without a declared variant and
   school.
2. **A named flank form must name its target.** ``FLANK_PATTERN`` with ``status = ACTIVE`` must
   constrain the target palace to Mệnh; "giáp bất kỳ cung" is geometry, not a cách.
3. **A transformation pattern runs the chart's own tứ hóa table or it does not run.** See
   :data:`TU_HOA_SCHOOL_POLICY`: a definition whose school differs from
   ``foundation.SOURCE_TRANSFORMATION`` may not be ACTIVE. There is no fallback, because the same
   geometry matches *different charts* under a different table.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from . import canon, foundation, palace_context as pc, patterns as pt

REGISTRY_ID = "FR_PATTERN_REGISTRY"
REGISTRY_VERSION = "2.0"
REGISTRY_V2_ID = f"{REGISTRY_ID}@{REGISTRY_VERSION}"
DETECTION_VERSION_V2 = "FR_PATTERN_DETECTION_v2.0"
TRACK = "SOURCE_LOCKING_S2.6"

# --- Ontology --------------------------------------------------------------------------------------

NAMED_PATTERN = "NAMED_PATTERN"
STAR_FAMILY = "STAR_FAMILY"
PALACE_STATE = "PALACE_STATE"
DESCRIPTIVE_CONFIGURATION = "DESCRIPTIVE_CONFIGURATION"
FLANK_PATTERN = "FLANK_PATTERN"
TRANSFORMATION_PATTERN = "TRANSFORMATION_PATTERN"
PATTERN_FAMILY = "PATTERN_FAMILY"

ONTOLOGY_TYPES = (
    NAMED_PATTERN,
    STAR_FAMILY,
    PALACE_STATE,
    DESCRIPTIVE_CONFIGURATION,
    FLANK_PATTERN,
    TRANSFORMATION_PATTERN,
    PATTERN_FAMILY,
)

#: The ontology types a reading may name with the word "cách". Everything else gets its own wording,
#: and :mod:`fate_reader.claims` refuses to borrow one type's template for another.
DOCTRINAL_PATTERN_TYPES = (NAMED_PATTERN, FLANK_PATTERN, TRANSFORMATION_PATTERN)

#: Types that produce a record of their own rather than a ``PatternMatch``.
NON_PATTERN_TYPES = (STAR_FAMILY, DESCRIPTIVE_CONFIGURATION, PALACE_STATE)

# --- Doctrinal variants ----------------------------------------------------------------------------

VARIANT_CLASSICAL = "CLASSICAL_VARIANT"
VARIANT_VIETNAMESE = "VIETNAMESE_VARIANT"
VARIANT_ZHONGZHOU = "ZHONGZHOU_VARIANT"
VARIANTS = (VARIANT_CLASSICAL, VARIANT_VIETNAMESE, VARIANT_ZHONGZHOU)

VARIANT_SCHOOLS = {
    VARIANT_CLASSICAL: "Tam Hợp phái (三合派) — 紫微斗數全書",
    VARIANT_VIETNAMESE: "Việt Nam — Vân Đằng Thái Thứ Lang",
    VARIANT_ZHONGZHOU: "Trung Châu phái (中州派) — Vương Đình Chi",
}

# --- Status ----------------------------------------------------------------------------------------

#: Evaluated on every chart.
STATUS_ACTIVE = "ACTIVE"
#: Declared, never evaluated: the definition is not deterministic enough to build without inventing
#: doctrine. Reported, not guessed at.
STATUS_SOURCE_PENDING = "SOURCE_PENDING"
#: Declared, never evaluated: building it needs an architectural decision this phase did not take.
STATUS_ARCHITECTURE_PENDING = "ARCHITECTURE_PENDING"
#: Declared, never evaluated: one concrete, named thing is missing from a lower layer.
STATUS_PREREQUISITE_PENDING = "PREREQUISITE_PENDING"
#: A label only. Families are never detectable, by definition.
STATUS_METADATA_ONLY = "METADATA_ONLY"

STATUSES = (STATUS_ACTIVE, STATUS_SOURCE_PENDING, STATUS_ARCHITECTURE_PENDING,
            STATUS_PREREQUISITE_PENDING, STATUS_METADATA_ONLY)
PENDING_STATUSES = (STATUS_SOURCE_PENDING, STATUS_ARCHITECTURE_PENDING,
                    STATUS_PREREQUISITE_PENDING)

# --- Geometry ----------------------------------------------------------------------------------------

#: The four cells of a target palace's tam phương tứ chính: itself, its two trine partners and its
#: opposite. V1 scanned this shape on **every** axis of the board with no anchor; the approved
#: correction keeps the shape and anchors it, which is why the constant names the anchor.
GEOM_TARGET_TRINE_OPPOSITION = "TARGET_TRINE_WITH_OPPOSITION"
GEOM_SAME_PALACE = pt.GEOM_SAME_PALACE
GEOM_FLANK = pt.GEOM_FLANK
GEOM_PALACE_STATE = pt.GEOM_PALACE_STATE
GEOM_FIXED_BRANCH = pt.GEOM_FIXED_BRANCH
GEOM_BOARD_TRINE = "BOARD_TRINE"          # star families: a relation, not a located structure
GEOMETRIES = (GEOM_TARGET_TRINE_OPPOSITION, GEOM_SAME_PALACE, GEOM_FLANK, GEOM_PALACE_STATE,
              GEOM_FIXED_BRANCH, GEOM_BOARD_TRINE, "")

#: Target palaces a concept may anchor to. Only one is used in S2.6, and that is the finding.
TARGET_MENH = "MENH"
TARGETS = (TARGET_MENH,)

#: Branch indices, Tý=0 … Hợi=11, matching ``synthesis.BRANCH_CODES``.
DAN, NGO, THAN = 2, 6, 8


class RegistryV2Error(ValueError):
    """A V2 concept that does not hold together. Raised at import, never swallowed."""


# --- The tứ hóa school policy --------------------------------------------------------------------

#: D9, approved. The policy exists **now**, before any transformation pattern is built, because its
#: whole purpose is to make an incompatible mix impossible later. 全書 卷二 gives can Canh as
#: 太陽祿·武曲權·太陰科·天同忌 while this engine casts Canh Khoa Thiên Phủ; the same geometry therefore
#: matches different charts depending on which table is running, and a definition that does not say
#: which one it means is not a definition.
ACTIVE_TU_HOA_SCHOOL = foundation.SOURCE_TRANSFORMATION

TU_HOA_SCHOOL_POLICY = {
    "policyId": "TRANSFORMATION_PATTERN_MUST_USE_ACTIVE_TU_HOA_SCHOOL",
    "statement": (
        "Một TRANSFORMATION_PATTERN chỉ được đánh giá bằng bảng tứ hóa đang chạy của lá số. Định "
        "nghĩa đến từ trường phái khác phải khai SCHOOL_INTERACTION_REQUIRED và KHÔNG được ACTIVE "
        "cho tới khi có quyết định. Không có đường fallback."
    ),
    "activeTuHoaSchool": ACTIVE_TU_HOA_SCHOOL,
    "enforcedAt": "ConceptV2.__post_init__ — một định nghĩa lệch bảng không dựng được, không phải "
                  "bị bỏ qua lúc chạy.",
    "implementedInS26": False,
    "note": "S2.6 khai chính sách và không dựng transformation pattern nào.",
}


# --- The concept ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ConceptV2:
    """One V2 concept: one ontology type, one doctrinal variant, one school.

    Every field in §3 of the S2.6 brief is here, and the validation is the point of the class. A
    ``STAR_FAMILY`` that quietly acquired a target constraint, a ``PATTERN_FAMILY`` that became
    detectable, a named giáp form with no target — each of those is the V1 defect coming back, and
    each is refused at construction rather than caught by review.
    """

    concept_id: str
    ontology_type: str
    variant_id: str
    display_name_vi: str
    display_name_zh: str = ""
    required_stars: tuple[str, ...] = ()
    required_transformations: tuple[str, ...] = ()
    geometry: str = ""
    target_constraints: tuple[str, ...] = ()
    branch_constraints: tuple[int, ...] = ()
    resident_policy: str = pt.RESIDENT_REQUIRED
    borrowed_policy: str = pt.BORROWED_DIAGNOSTIC
    layer_scope: tuple[str, ...] = (pc.LAYER_NATAL,)
    school: str = ""
    source_status: str = ""
    source_ids: tuple[str, ...] = ()
    migration_from_v1: tuple[str, ...] = ()
    status: str = STATUS_SOURCE_PENDING
    tu_hoa_school: str = ""
    detection_rule_id: str = ""
    structural_relation: str = ""
    blocking_prerequisite: str = ""
    note: str = ""
    children: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.ontology_type not in ONTOLOGY_TYPES:
            raise RegistryV2Error(f"{self.concept_id}: ontology_type không hợp lệ {self.ontology_type!r}")
        if self.status not in STATUSES:
            raise RegistryV2Error(f"{self.concept_id}: status không hợp lệ {self.status!r}")
        if self.geometry not in GEOMETRIES:
            raise RegistryV2Error(f"{self.concept_id}: geometry không hợp lệ {self.geometry!r}")
        if self.resident_policy not in pt.RESIDENT_REQUIREMENTS:
            raise RegistryV2Error(f"{self.concept_id}: resident_policy không hợp lệ")
        if self.borrowed_policy not in pt.BORROWED_POLICIES:
            raise RegistryV2Error(f"{self.concept_id}: borrowed_policy không hợp lệ")
        if not self.layer_scope:
            raise RegistryV2Error(f"{self.concept_id}: phải khai layer_scope")
        for layer in self.layer_scope:
            if layer not in (pc.LAYER_NATAL, pc.LAYER_DECADE, pc.LAYER_ANNUAL):
                raise RegistryV2Error(f"{self.concept_id}: lớp không hợp lệ {layer!r}")
        for code in self.required_stars:
            if code not in canon.ALL_STAR_NAMES:
                raise RegistryV2Error(
                    f"{self.concept_id}: sao {code!r} không có trong bảng sao chuẩn — "
                    f"một định nghĩa không được nêu tên sao mà lớp dữ kiện chuẩn không biết"
                )
        for target in self.target_constraints:
            if target not in TARGETS:
                raise RegistryV2Error(f"{self.concept_id}: cung đích không hợp lệ {target!r}")
        for branch in self.branch_constraints:
            if not 0 <= int(branch) <= 11:
                raise RegistryV2Error(f"{self.concept_id}: chi không hợp lệ {branch!r}")

        # One concept, one variant, one school — never a union.
        if self.ontology_type != PATTERN_FAMILY:
            if self.variant_id not in VARIANTS:
                raise RegistryV2Error(
                    f"{self.concept_id}: phải khai đúng một biến thể doctrine ({VARIANTS})"
                )
            if not self.school:
                raise RegistryV2Error(f"{self.concept_id}: phải khai trường phái")
            schools = [s for s in VARIANT_SCHOOLS.values() if s and s in self.school]
            if len(schools) > 1:
                raise RegistryV2Error(
                    f"{self.concept_id}: một định nghĩa mang hai trường phái — hợp nhất là cách một "
                    f"bất đồng biến mất mà không được giải quyết"
                )
        else:
            if self.status != STATUS_METADATA_ONLY:
                raise RegistryV2Error(
                    f"{self.concept_id}: PATTERN_FAMILY không bao giờ được dò như một cách"
                )
            if len(self.children) < 2:
                raise RegistryV2Error(f"{self.concept_id}: một họ phải nêu các cách con")

        # Tứ hóa is either a defining component — and then the concept says so and declares its
        # table — or it is colour, and belongs to Phase 3B.
        if self.required_transformations:
            if self.ontology_type != TRANSFORMATION_PATTERN:
                raise RegistryV2Error(
                    f"{self.concept_id}: định nghĩa dùng tứ hóa thì phải là TRANSFORMATION_PATTERN"
                )
            if not self.tu_hoa_school:
                raise RegistryV2Error(f"{self.concept_id}: TRANSFORMATION_PATTERN phải khai bảng tứ hóa")
        if self.ontology_type == TRANSFORMATION_PATTERN:
            if not self.required_transformations:
                raise RegistryV2Error(f"{self.concept_id}: TRANSFORMATION_PATTERN mà không nêu hóa nào")
            if self.tu_hoa_school != ACTIVE_TU_HOA_SCHOOL and self.status == STATUS_ACTIVE:
                raise RegistryV2Error(
                    f"{self.concept_id}: bảng tứ hóa {self.tu_hoa_school!r} khác bảng đang chạy "
                    f"{ACTIVE_TU_HOA_SCHOOL!r} — {TU_HOA_SCHOOL_POLICY['policyId']} cấm chạy hai bảng"
                )
            if self.status == STATUS_ACTIVE:
                raise RegistryV2Error(
                    f"{self.concept_id}: S2.6 không dựng transformation pattern nào"
                )

        # A named flank form names its target. "Giáp bất kỳ cung" is geometry, not a cách.
        if self.ontology_type in (NAMED_PATTERN, FLANK_PATTERN) and self.status == STATUS_ACTIVE:
            if self.geometry == GEOM_FLANK and TARGET_MENH not in self.target_constraints:
                raise RegistryV2Error(
                    f"{self.concept_id}: giáp cách có tên phải neo cung đích = Mệnh"
                )
            if not self.target_constraints:
                raise RegistryV2Error(
                    f"{self.concept_id}: cách có tên phải neo cung đích — V1 hỏng đúng ở chỗ này"
                )
        # Descriptive configurations and star families are the *unanchored* halves. If one acquires a
        # target it has silently become a named pattern again.
        if self.ontology_type in (STAR_FAMILY, DESCRIPTIVE_CONFIGURATION) and self.target_constraints:
            raise RegistryV2Error(
                f"{self.concept_id}: {self.ontology_type} không được neo cung đích — neo vào là "
                f"quay lại thành cách có tên"
            )
        if self.ontology_type == STAR_FAMILY and not self.structural_relation:
            raise RegistryV2Error(f"{self.concept_id}: STAR_FAMILY phải nêu quan hệ cấu trúc")
        if self.status in PENDING_STATUSES and not self.blocking_prerequisite:
            raise RegistryV2Error(f"{self.concept_id}: chưa dựng được thì phải nói rõ thiếu gì")
        for old in self.migration_from_v1:
            if old not in pt.DEFINITIONS:
                raise RegistryV2Error(f"{self.concept_id}: {old!r} không có trong registry V1")
        if self.concept_id in pt.DEFINITIONS:
            raise RegistryV2Error(
                f"{self.concept_id}: tái dùng id V1 — ngữ nghĩa đã đổi thì id phải đổi"
            )

    @property
    def detectable(self) -> bool:
        return self.status == STATUS_ACTIVE

    @property
    def may_be_called_cach(self) -> bool:
        """Whether a reading may put the word 'cách' in front of this concept's name."""
        return self.ontology_type in DOCTRINAL_PATTERN_TYPES

    def to_dict(self) -> dict:
        return {
            "conceptId": self.concept_id,
            "ontologyType": self.ontology_type,
            "variantId": self.variant_id,
            "displayNameVi": self.display_name_vi,
            "displayNameZh": self.display_name_zh,
            "requiredStars": list(self.required_stars),
            "requiredStarNames": [canon.ALL_STAR_NAMES[c] for c in self.required_stars],
            "requiredTransformations": list(self.required_transformations),
            "geometry": self.geometry,
            "targetConstraints": list(self.target_constraints),
            "branchConstraints": list(self.branch_constraints),
            "residentPolicy": self.resident_policy,
            "borrowedPolicy": self.borrowed_policy,
            "layerScope": list(self.layer_scope),
            "school": self.school,
            "sourceStatus": self.source_status,
            "sourceIds": list(self.source_ids),
            "migrationFromV1": list(self.migration_from_v1),
            "status": self.status,
            "tuHoaSchool": self.tu_hoa_school,
            "detectionRuleId": self.detection_rule_id,
            "structuralRelation": self.structural_relation,
            "blockingPrerequisite": self.blocking_prerequisite,
            "children": list(self.children),
            "note": self.note,
        }


# --- Sources ------------------------------------------------------------------------------------------

_ZWDS = "PATTERN_DEFINITION_ZWDS_QUANSHU_v1"
_VDTTL = "PATTERN_DEFINITION_VDTTL_TVDSTB_v1"
_ZHONGZHOU = "PATTERN_DEFINITION_ZHONGZHOU_v1"

#: 心一堂 2017 facsimile, adopted as the primary classical witness for pattern definitions — and
#: **not** automatically VERIFIED: nothing here is verified until somebody opens the right page.
PRIMARY_CLASSICAL_PATTERN_WITNESS = {
    "witnessId": "ZWDS_XINYITANG_2017_FACSIMILE",
    "work": "紫微斗數全書（明末清初木刻真本）【原彩色本】",
    "publisher": "心一堂",
    "year": "2017-03-01",
    "isbn": "9789888266944",
    "role": "PRIMARY_CLASSICAL_PATTERN_WITNESS",
    "pageLocked": False,
    "note": "Chưa page-locked, nên mọi mệnh đề trích từ nó vẫn là SOURCE_PENDING. S2.6 không khóa trang.",
}

SOURCE_STATUS_PENDING = "SOURCE_PENDING"
SOURCE_STATUS_NOT_FOUND = "SOURCE_NOT_FOUND"

_S_CLASSICAL = VARIANT_SCHOOLS[VARIANT_CLASSICAL]
_S_VN = VARIANT_SCHOOLS[VARIANT_VIETNAMESE]
_S_ZZ = VARIANT_SCHOOLS[VARIANT_ZHONGZHOU]

RULE_MENH_FRAME = "RULE_PATTERN_V2_MENH_FRAME_v1"
RULE_MENH_FLANK = "RULE_PATTERN_V2_MENH_FLANK_v1"
RULE_MENH_STATE = "RULE_PATTERN_V2_MENH_PALACE_STATE_v1"
RULE_STAR_FAMILY = "RULE_V2_STAR_FAMILY_v1"
RULE_DESCRIPTIVE_CONJUNCTION = "RULE_V2_DESCRIPTIVE_CONJUNCTION_v1"
RULE_DESCRIPTIVE_FLANK = "RULE_V2_DESCRIPTIVE_FLANK_v1"
RULE_PALACE_STATE = "RULE_V2_PALACE_STATE_v1"

# --- S2.7 §8: geometry derivation rules -----------------------------------------------------------
#
# A descriptive configuration is derived from its input facts **plus a geometry rule**, and until
# S2.7 the second half was unnamed — the record carried a detection rule id and a placement source,
# neither of which states the geometry. These are the missing ids. They are module constants rather
# than concept fields on purpose: naming the derivation does not change what any concept *is*, so the
# registry's semantic definition, and therefore detection, is untouched.

#: Two named stars stand in the same cung on the same board.
RULE_GEOMETRY_SAME_PALACE = "RULE_V2_GEOMETRY_SAME_PALACE_v1"
#: A named pair stands one cung either side of a target cung (branch − 1 and branch + 1).
RULE_GEOMETRY_ADJACENCY_FLANK = "RULE_V2_GEOMETRY_ADJACENCY_FLANK_v1"
#: Every input fact belongs to the same layer as the configuration. Stated separately because a
#: geometry assembled across boards is the defect this repository has already paid for twice.
RULE_SAME_LAYER = "RULE_V2_SAME_LAYER_v1"

GEOMETRY_DERIVATION_RULES = (RULE_GEOMETRY_SAME_PALACE, RULE_GEOMETRY_ADJACENCY_FLANK,
                             RULE_SAME_LAYER)


def _v1_stars(pattern_id: str) -> tuple[str, ...]:
    return pt.DEFINITIONS[pattern_id].required_stars


# --- The six flank pairs ------------------------------------------------------------------------------

#: ``(v1_id, pair_code, 中文, whether the named Mệnh form ships in S2.6, why not)``.
#:
#: Kình–Đà is the one that does not ship, and it is not an oversight. The named form in the classical
#: text is 羊陀夾**忌** — it requires Hóa Kỵ at the target palace, which makes it a transformation
#: pattern, and Phase 3A forbids tứ hóa from participating in an existence verdict. That is an
#: architecture question (D6), so the geometry stays descriptive and the named form waits.
_FLANK_PAIRS = (
    ("GIAP_KINH_DA", "KINH_DA", "羊陀夾忌", False,
     "Cách có tên đòi Hóa Kỵ tại cung đích → TRANSFORMATION_PATTERN. Phase 3A cấm tứ hóa tham gia "
     "phán định tồn tại, nên bản có tên chờ kiến trúc transformation-pattern (D6)."),
    ("GIAP_KHONG_KIEP", "KHONG_KIEP", "空劫夾命", True, ""),
    ("GIAP_HOA_LINH", "HOA_LINH", "火鈴夾命", True, ""),
    ("GIAP_TA_HUU", "TA_HUU", "左右夾命", True, ""),
    ("GIAP_XUONG_KHUC", "XUONG_KHUC", "昌曲夾命", True, ""),
    ("GIAP_KHOI_VIET", "KHOI_VIET", "魁鉞夾命", True, ""),
)


def _flank_concepts() -> list[ConceptV2]:
    out: list[ConceptV2] = []
    for v1_id, pair, zh, named, why in _FLANK_PAIRS:
        label = canon.FLANK_LABELS_VI[pair]
        if named:
            out.append(ConceptV2(
                concept_id=f"{v1_id}_MENH",
                ontology_type=FLANK_PATTERN,
                variant_id=VARIANT_CLASSICAL,
                display_name_vi=f"{label} giáp Mệnh",
                display_name_zh=zh,
                required_stars=_v1_stars(v1_id),
                geometry=GEOM_FLANK,
                target_constraints=(TARGET_MENH,),
                resident_policy=pt.RESIDENT_REQUIRED,
                school=_S_CLASSICAL,
                source_status=SOURCE_STATUS_PENDING,
                source_ids=(_ZWDS,),
                migration_from_v1=(v1_id,),
                status=STATUS_ACTIVE,
                detection_rule_id=RULE_MENH_FLANK,
                note=("Hình học giáp không đổi một dòng — vẫn là dữ kiện giáp chuẩn của Phase 2. "
                      "Cái được thêm là cung đích: chính văn nói 夾命, engine V1 đánh dấu mọi cung."),
            ))
        out.append(ConceptV2(
            concept_id=f"{v1_id}_CONFIG",
            ontology_type=DESCRIPTIVE_CONFIGURATION,
            variant_id=VARIANT_CLASSICAL,
            display_name_vi=f"{label} tạo thế giáp",
            required_stars=_v1_stars(v1_id),
            geometry=GEOM_FLANK,
            resident_policy=pt.RESIDENT_REQUIRED,
            school=_S_CLASSICAL,
            source_status=SOURCE_STATUS_NOT_FOUND,
            migration_from_v1=(v1_id,),
            status=STATUS_ACTIVE,
            detection_rule_id=RULE_DESCRIPTIVE_FLANK,
            note=("Chính là phép dò V1, giữ nguyên, thôi gọi là 'cách'. Không nguồn nào đặt tên cho "
                  "'giáp một cung bất kỳ'."
                  + (f" {why}" if why else "")),
        ))
    return out


# --- The registry ---------------------------------------------------------------------------------------

CONCEPT_LIST: tuple[ConceptV2, ...] = (
    # --- Named patterns that ship ------------------------------------------------------------------
    ConceptV2(
        concept_id="CO_NGUYET_DONG_LUONG_MENH_DAN_THAN",
        ontology_type=NAMED_PATTERN,
        variant_id=VARIANT_CLASSICAL,
        display_name_vi="Cơ Nguyệt Đồng Lương (Mệnh tại Dần/Thân)",
        display_name_zh="機月同梁作吏人",
        required_stars=_v1_stars("CO_NGUYET_DONG_LUONG"),
        geometry=GEOM_TARGET_TRINE_OPPOSITION,
        target_constraints=(TARGET_MENH,),
        branch_constraints=(DAN, THAN),
        resident_policy=pt.RESIDENT_REQUIRED,
        school=_S_CLASSICAL,
        source_status=SOURCE_STATUS_PENDING,
        source_ids=(_ZWDS, _ZHONGZHOU),
        migration_from_v1=("CO_NGUYET_DONG_LUONG",),
        status=STATUS_ACTIVE,
        detection_rule_id=RULE_MENH_FRAME,
        note=("「機月同梁作吏人，命在寅申方論」. V1 mất đúng mệnh đề làm nên cách: nó quét tam hợp + "
              "xung chiếu trên MỌI trục của bàn và không đòi Mệnh ở đâu cả. V2 giữ nguyên hình dạng "
              "khung ấy nhưng neo vào tam phương tứ chính CỦA MỆNH và đòi Mệnh tại Dần hoặc Thân."),
    ),
    ConceptV2(
        concept_id="MENH_VO_CHINH_DIEU",
        ontology_type=NAMED_PATTERN,
        variant_id=VARIANT_CLASSICAL,
        display_name_vi="Mệnh vô chính diệu",
        display_name_zh="命無正曜",
        geometry=GEOM_PALACE_STATE,
        target_constraints=(TARGET_MENH,),
        resident_policy=pt.RESIDENT_NOT_APPLICABLE,
        school=_S_CLASSICAL,
        source_status=SOURCE_STATUS_PENDING,
        source_ids=(_ZWDS, _ZHONGZHOU),
        migration_from_v1=("VO_CHINH_DIEU",),
        status=STATUS_ACTIVE,
        detection_rule_id=RULE_MENH_STATE,
        note=("Id MỚI. V1 gắn một id cho cả mười hai cung; chính văn nói 命無正曜 — về Mệnh. Sao mượn "
              "từ cung xung chiếu vẫn là thủ tục LUẬN GIẢI, không phải điều kiện hình thành."),
    ),
    # --- Star families -------------------------------------------------------------------------------
    ConceptV2(
        concept_id="TU_PHU_VU_TUONG_FAMILY",
        ontology_type=STAR_FAMILY,
        variant_id=VARIANT_VIETNAMESE,
        display_name_vi="Bộ sao Tử – Phủ – Vũ – Tướng",
        display_name_zh="紫府武相",
        required_stars=_v1_stars("TU_PHU_VU_TUONG"),
        geometry=GEOM_BOARD_TRINE,
        structural_relation="Bốn chính tinh có quan hệ hội hợp (đồng cung HOẶC chiếu) theo Vân Đằng",
        resident_policy=pt.RESIDENT_REQUIRED,
        school=_S_VN,
        source_status=SOURCE_STATUS_PENDING,
        source_ids=(_VDTTL,),
        migration_from_v1=("TU_PHU_VU_TUONG",),
        status=STATUS_ACTIVE,
        detection_rule_id=RULE_STAR_FAMILY,
        note=("Không có hợp thành 紫府武相 trong 全書, và nguồn Việt duy nhất định nghĩa 'hội hợp' là "
              "đồng cung HOẶC chiếu — một quan hệ họ hàng giữa các sao, không phải một hình học."),
    ),
    ConceptV2(
        concept_id="SAT_PHA_THAM_FAMILY",
        ontology_type=STAR_FAMILY,
        variant_id=VARIANT_ZHONGZHOU,
        display_name_vi="Bộ sao Sát – Phá – Tham",
        display_name_zh="殺破狼",
        required_stars=_v1_stars("SAT_PHA_THAM"),
        geometry=GEOM_BOARD_TRINE,
        structural_relation="Ba chính tinh VĨNH VIỄN hội chiếu nhau ở tam hợp theo cấu tạo hệ sao",
        resident_policy=pt.RESIDENT_REQUIRED,
        school=_S_ZZ,
        source_status=SOURCE_STATUS_PENDING,
        source_ids=(_ZHONGZHOU,),
        migration_from_v1=("SAT_PHA_THAM",),
        status=STATUS_ACTIVE,
        detection_rule_id=RULE_STAR_FAMILY,
        note=("Phát hiện quan trọng nhất của S2.5: một phép dò đúng trên MỌI lá số không phải một "
              "phép dò. Bộ ba vẫn được ghi nhận — nhưng như một bộ sao, không phải một cách."),
    ),
    # --- Descriptive conjunctions ---------------------------------------------------------------------
    ConceptV2(
        concept_id="KHONG_KIEP_DONG_CUNG_CONFIG",
        ontology_type=DESCRIPTIVE_CONFIGURATION,
        variant_id=VARIANT_CLASSICAL,
        display_name_vi="Không – Kiếp đồng cung",
        required_stars=_v1_stars("KHONG_KIEP_DONG_CUNG"),
        geometry=GEOM_SAME_PALACE,
        resident_policy=pt.RESIDENT_REQUIRED,
        school=_S_CLASSICAL,
        source_status=SOURCE_STATUS_NOT_FOUND,
        migration_from_v1=("KHONG_KIEP_DONG_CUNG",),
        status=STATUS_ACTIVE,
        detection_rule_id=RULE_DESCRIPTIVE_CONJUNCTION,
        note=("Không tìm thấy tên cách 空劫同宮格 trong chính văn; thứ tìm được là LUẬT AN SAO. Phép "
              "dò giữ nguyên, chữ 'cách' bỏ đi."),
    ),
    ConceptV2(
        concept_id="HOA_LINH_DONG_CUNG_CONFIG",
        ontology_type=DESCRIPTIVE_CONFIGURATION,
        variant_id=VARIANT_CLASSICAL,
        display_name_vi="Hỏa – Linh đồng cung",
        required_stars=_v1_stars("HOA_LINH_DONG_CUNG"),
        geometry=GEOM_SAME_PALACE,
        resident_policy=pt.RESIDENT_REQUIRED,
        school=_S_CLASSICAL,
        source_status=SOURCE_STATUS_NOT_FOUND,
        migration_from_v1=("HOA_LINH_DONG_CUNG",),
        status=STATUS_ACTIVE,
        detection_rule_id=RULE_DESCRIPTIVE_CONJUNCTION,
        note=("「火鈴相遇」 không xác định là đồng cung, và cách CÓ TÊN của cặp này là 火鈴夾命 — một "
              "hình học khác hẳn, đã có concept riêng."),
    ),
    # --- Palace state ---------------------------------------------------------------------------------
    ConceptV2(
        concept_id="PALACE_VO_CHINH_DIEU",
        ontology_type=PALACE_STATE,
        variant_id=VARIANT_CLASSICAL,
        display_name_vi="Vô chính diệu",
        display_name_zh="無正曜",
        geometry=GEOM_PALACE_STATE,
        resident_policy=pt.RESIDENT_NOT_APPLICABLE,
        school=_S_CLASSICAL,
        source_status=SOURCE_STATUS_PENDING,
        source_ids=(_ZWDS,),
        migration_from_v1=("VO_CHINH_DIEU",),
        status=STATUS_ACTIVE,
        detection_rule_id=RULE_PALACE_STATE,
        note=("Trạng thái của MỘT CUNG. Đọc thẳng dữ kiện vô chính diệu của Phase 2 — không có "
              "resolver thứ hai, và nó không cần một PatternMatch để tồn tại."),
    ),
)

CONCEPT_LIST += tuple(_flank_concepts())

CONCEPT_LIST += (
    # --- Declared, never evaluated ---------------------------------------------------------------------
    ConceptV2(
        concept_id="GIAP_KINH_DA_HOA_KY_MENH",
        ontology_type=TRANSFORMATION_PATTERN,
        variant_id=VARIANT_CLASSICAL,
        display_name_vi="Kình – Đà giáp Hóa Kỵ tại Mệnh",
        display_name_zh="羊陀夾忌",
        required_stars=_v1_stars("GIAP_KINH_DA"),
        required_transformations=("HOA_KY",),
        geometry=GEOM_FLANK,
        target_constraints=(TARGET_MENH,),
        school=_S_CLASSICAL,
        source_status=SOURCE_STATUS_PENDING,
        source_ids=(_ZWDS,),
        migration_from_v1=("GIAP_KINH_DA",),
        status=STATUS_ARCHITECTURE_PENDING,
        tu_hoa_school=ACTIVE_TU_HOA_SCHOOL,
        blocking_prerequisite=(
            "「羊陀夾忌為敗局」 đòi Hóa Kỵ tại cung đích, tức tứ hóa là THÀNH PHẦN ĐỊNH NGHĨA. Phase "
            "3A cấm tứ hóa tham gia phán định tồn tại, và S2.6 KHÔNG nới quy tắc đó — nới ra là mở "
            "lại đúng cánh cửa Phase 3A đã đóng. Cần một lớp được phép thấy tứ hóa ở giai đoạn sau."
        ),
        note="D6: bản có tên chờ kiến trúc; hình học bất kỳ cung vẫn được mô tả qua GIAP_KINH_DA_CONFIG.",
    ),
    ConceptV2(
        concept_id="QUY_TINH_GIAP_MENH",
        ontology_type=FLANK_PATTERN,
        variant_id=VARIANT_ZHONGZHOU,
        display_name_vi="Quý tinh giáp Mệnh",
        display_name_zh="貴星夾命",
        required_stars=_v1_stars("GIAP_KHOI_VIET"),
        geometry=GEOM_FLANK,
        target_constraints=(TARGET_MENH,),
        school=_S_ZZ,
        source_status=SOURCE_STATUS_PENDING,
        source_ids=(_ZHONGZHOU,),
        migration_from_v1=("GIAP_KHOI_VIET",),
        status=STATUS_PREREQUISITE_PENDING,
        blocking_prerequisite=(
            "Bản Trung Châu đòi thêm Ân Quang và Thiên Quý TỌA THỦ Mệnh. S2.7 đã canonicalize hai "
            "sao ấy (AN_QUANG, THIEN_QUY có trong canon.ALL_STAR_CODES và sinh dữ kiện star_position "
            "chuẩn), nên NỬA ĐẦU của prerequisite — lớp dữ kiện không gọi tên được hai sao — đã "
            "xong. Cái còn lại KHÔNG phải hạ tầng mà là học thuyết: viết định nghĩa đòi hai sao ấy "
            "tọa thủ Mệnh là THÊM một mệnh đề doctrine, và S2.7 §17 cấm đổi doctrine. Concept giữ "
            "PREREQUISITE_PENDING cho tới khi có phase được phép chọn."
        ),
        note=("Bản chính văn 魁鉞夾命 (không đòi Ân Quang/Thiên Quý) VẪN chạy như GIAP_KHOI_VIET_MENH. "
              "Đây là bản chặt hơn của Trung Châu, giữ riêng — không hợp nhất hai bản."),
    ),
    ConceptV2(
        concept_id="MA_DAU_DOI_KIEM_VIETNAMESE",
        ontology_type=NAMED_PATTERN,
        variant_id=VARIANT_VIETNAMESE,
        display_name_vi="Mã đầu đới kiếm (Vân Đằng)",
        display_name_zh="馬頭帶劍",
        required_stars=_v1_stars("MA_DAU_DOI_KIEM") + ("THIEN_HINH", "THIEN_MA"),
        geometry=GEOM_FIXED_BRANCH,
        target_constraints=(TARGET_MENH,),
        branch_constraints=(NGO,),
        school=_S_VN,
        source_status=SOURCE_STATUS_PENDING,
        source_ids=(_VDTTL,),
        migration_from_v1=("MA_DAU_DOI_KIEM",),
        status=STATUS_SOURCE_PENDING,
        blocking_prerequisite=(
            "D4 chọn VIETNAMESE_VARIANT, và biến thể đó ĐÃ được chọn ở đây. Nhưng §9 chỉ cho "
            "productionize khi định nghĩa đủ tất định, và bản ghi S2.5 còn để ngỏ ba chỗ mà ba cách "
            "đọc cho ba tập khớp khác nhau: (1) 'hội chiếu' của Thiên Hình và Thiên Mã là tam hợp "
            "(3 cung), tam phương tứ chính (4 cung), hay tính cả đồng cung; (2) hai sao phải cùng "
            "hội về MỘT cung đích hay chỉ cần mỗi sao hội về cung đích đó; (3) cung đích là Mệnh, "
            "hay Mệnh HOẶC Quan Lộc — bản ghi S2.5 viết 'Mệnh hoặc Quan Lộc' còn nguyên tắc neo "
            "cung đích của §6 chỉ nói tới Mệnh. Chọn một trong ba là THÊM học thuyết, nên concept "
            "này giữ SOURCE_PENDING và được báo cáo như blocker thay vì đoán."
        ),
        note=("V1 dò bản RỘNG NHẤT (chỉ 'Kình Dương cư Ngọ', không neo cung đích, không đòi Hình/Mã) "
              "— đó là hợp của ba trường phái, tức không theo trường phái nào. Bản V1 dừng chạy; bản "
              "Việt Nam chờ ba câu trả lời ở trên."),
    ),
    ConceptV2(
        concept_id="SAT_PHA_THAM_HOI_MENH",
        ontology_type=NAMED_PATTERN,
        variant_id=VARIANT_ZHONGZHOU,
        display_name_vi="Sát Phá Tham hội Mệnh",
        display_name_zh="殺破狼格",
        required_stars=_v1_stars("SAT_PHA_THAM"),
        geometry=GEOM_TARGET_TRINE_OPPOSITION,
        target_constraints=(TARGET_MENH,),
        school=_S_ZZ,
        source_status=SOURCE_STATUS_PENDING,
        migration_from_v1=("SAT_PHA_THAM",),
        status=STATUS_SOURCE_PENDING,
        blocking_prerequisite=(
            "Bản neo Mệnh là phiên bản DUY NHẤT của bộ ba mang thông tin, nhưng mới chỉ thấy ở nguồn "
            "hạng ba — không có sách nào phát biểu nó. Dựng vội chỉ để giữ lại cái tên là đúng thứ "
            "S2.5 phản đối."
        ),
        note="D2: bộ ba thành STAR_FAMILY; bản neo Mệnh chờ nguồn sách.",
    ),
    # --- Families: labels, never detectors ---------------------------------------------------------------
    ConceptV2(
        concept_id="CU_NHAT_FAMILY",
        ontology_type=PATTERN_FAMILY,
        variant_id="",
        display_name_vi="Cự Nhật (họ cách)",
        display_name_zh="巨日",
        migration_from_v1=("CU_NHAT",),
        status=STATUS_METADATA_ONLY,
        children=("CU_NHAT_DONG_CUNG_CLASSICAL", "CU_NHAT_DONG_CUNG_ZHONGZHOU", "CU_NHAT_CUNG_CHIEU"),
        note=("Một tên phủ ít nhất hai cấu trúc: đồng cung tại Dần/Thân, và 拱照. §10 giữ họ này "
              "PENDING — không khẳng định và cũng không phủ nhận cách con nào."),
    ),
    ConceptV2(
        concept_id="NHAT_NGUYET_FAMILY",
        ontology_type=PATTERN_FAMILY,
        variant_id="",
        display_name_vi="Nhật Nguyệt (họ cách)",
        display_name_zh="日月",
        migration_from_v1=("NHAT_NGUYET",),
        status=STATUS_METADATA_ONLY,
        children=("NHAT_NGUYET_PHAN_BOI", "NHAT_NGUYET_CHIEU_BICH"),
        note=("D8: giữ PATTERN_FAMILY only. Bảy cấu trúc có tên riêng với hình học khác nhau và đôi "
              "khi mâu thuẫn; gộp thành một vị từ là sai ngay từ định danh. S2.6 chưa dựng cách con nào."),
    ),
    ConceptV2(
        concept_id="PHU_TUONG_FAMILY",
        ontology_type=PATTERN_FAMILY,
        variant_id="",
        display_name_vi="Phủ Tướng (họ cách)",
        display_name_zh="府相",
        migration_from_v1=("PHU_TUONG",),
        status=STATUS_METADATA_ONLY,
        children=("PHU_TUONG_TRIEU_VIEN_CLASSICAL", "PHU_TUONG_TRIEU_VIEN_ZHONGZHOU",
                  "PHU_TUONG_TRIEU_VIEN_VIETNAMESE"),
        note=("'Phủ Tướng' trần trụi không phải cách — chính văn gọi hai sao là 'thần của áo cơm'. "
              "Cách có tên là 府相朝垣, và ba nguồn cho ba hình học. §10 giữ pending."),
    ),
    ConceptV2(
        concept_id="TAM_KY_GIA_HOI_FAMILY",
        ontology_type=PATTERN_FAMILY,
        variant_id="",
        display_name_vi="Tam kỳ gia hội (họ cách)",
        display_name_zh="三奇加會",
        migration_from_v1=("LOC_QUYEN_KHOA",),
        status=STATUS_METADATA_ONLY,
        children=("TAM_KY_GIA_HOI_CLASSICAL", "TAM_KY_GIA_HOI_ZHONGZHOU", "TAM_KY_GIA_HOI_VIETNAMESE"),
        note=("Tên thật của cách mà V1 gọi là 'Lộc Quyền Khoa'. Các cách con đều là "
              "TRANSFORMATION_PATTERN, nên §11 và D9 giữ chúng ngoài S2.6 hoàn toàn."),
    ),
)

CONCEPTS: dict[str, ConceptV2] = {c.concept_id: c for c in CONCEPT_LIST}
if len(CONCEPTS) != len(CONCEPT_LIST):
    raise RegistryV2Error("registry V2 có concept_id trùng nhau")

ACTIVE_CONCEPTS: tuple[ConceptV2, ...] = tuple(c for c in CONCEPT_LIST if c.detectable)
PENDING_CONCEPTS: tuple[ConceptV2, ...] = tuple(c for c in CONCEPT_LIST
                                                if c.status in PENDING_STATUSES)
FAMILY_CONCEPTS: tuple[ConceptV2, ...] = tuple(c for c in CONCEPT_LIST
                                               if c.ontology_type == PATTERN_FAMILY)


def by_ontology() -> dict[str, tuple[str, ...]]:
    return {
        kind: tuple(c.concept_id for c in CONCEPT_LIST if c.ontology_type == kind)
        for kind in ONTOLOGY_TYPES
    }


# --- Legacy migration ------------------------------------------------------------------------------------

ACTION_KEEP = "KEEP"
ACTION_RECLASSIFY = "RECLASSIFY"
ACTION_SPLIT = "SPLIT"
ACTION_RENAME = "RENAME"
ACTION_DEPRECATE = "DEPRECATE"
ACTION_RETIRE = "RETIRE"
ACTIONS = (ACTION_KEEP, ACTION_RECLASSIFY, ACTION_SPLIT, ACTION_RENAME, ACTION_DEPRECATE,
           ACTION_RETIRE)


@dataclass(frozen=True)
class LegacyMigration:
    """What happened to one V1 id — and, crucially, that it can no longer reach production.

    ``production_reachable`` is ``False`` for every entry, and that is not a formality. A legacy id
    that stays authoritative "for compatibility" is exactly how a reclassified concept keeps
    asserting its old semantics: the narrative still says "cách Sát Phá Tham" because something still
    licenses it. If an API consumer needs the old id, it gets **deprecation metadata**, never the old
    meaning.
    """

    old_concept_id: str
    action: str
    new_concept_ids: tuple[str, ...]
    semantic_change: str
    expected_match_impact: str
    expected_narrative_impact: str
    decision_id: str
    production_reachable: bool = False
    deprecated_terms: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.action not in ACTIONS:
            raise RegistryV2Error(f"{self.old_concept_id}: action không hợp lệ {self.action!r}")
        if self.old_concept_id not in pt.DEFINITIONS:
            raise RegistryV2Error(f"{self.old_concept_id}: không có trong registry V1")
        if self.production_reachable:
            raise RegistryV2Error(
                f"{self.old_concept_id}: id V1 không được còn đường tới sản phẩm sau S2.6"
            )
        for new_id in self.new_concept_ids:
            if new_id not in CONCEPTS:
                raise RegistryV2Error(f"{self.old_concept_id}: id V2 không tồn tại: {new_id!r}")
        if self.action in (ACTION_SPLIT, ACTION_RENAME, ACTION_RECLASSIFY) and not self.new_concept_ids:
            raise RegistryV2Error(f"{self.old_concept_id}: {self.action} phải nêu id mới")

    def to_dict(self) -> dict:
        return {
            "oldConceptId": self.old_concept_id,
            "oldNameVi": pt.DEFINITIONS[self.old_concept_id].name_vi,
            "action": self.action,
            "newConceptIds": list(self.new_concept_ids),
            "semanticChange": self.semantic_change,
            "expectedMatchImpact": self.expected_match_impact,
            "expectedNarrativeImpact": self.expected_narrative_impact,
            "decisionId": self.decision_id,
            "legacyIdProductionReachability": self.production_reachable,
            "deprecatedTerms": list(self.deprecated_terms),
        }


def _flank_migrations() -> list[LegacyMigration]:
    out: list[LegacyMigration] = []
    for v1_id, pair, _zh, named, why in _FLANK_PAIRS:
        label = canon.FLANK_LABELS_VI[pair]
        new_ids = ((f"{v1_id}_MENH",) if named else ()) + (f"{v1_id}_CONFIG",)
        if v1_id == "GIAP_KINH_DA":
            new_ids += ("GIAP_KINH_DA_HOA_KY_MENH",)
        if v1_id == "GIAP_KHOI_VIET":
            new_ids += ("QUY_TINH_GIAP_MENH",)
        out.append(LegacyMigration(
            old_concept_id=v1_id,
            action=ACTION_SPLIT,
            new_concept_ids=new_ids,
            semantic_change=(
                "Tách làm hai: bản CÓ TÊN neo cung đích = Mệnh, và hình học 'giáp bất kỳ cung' "
                "thành cấu hình mô tả." + (f" {why}" if why else "")
            ),
            expected_match_impact=(
                "COMPLETE_TO_ABSENT cho bản có tên ở mọi lá số mà cung bị giáp không phải Mệnh; "
                "hình học mô tả không đổi một dòng."
            ),
            expected_narrative_impact=(
                f"'{label} giáp cung X là cách' → '{label} tạo thế giáp tại cung X'. Tên cách chỉ "
                f"còn khi đúng Mệnh bị giáp."
            ),
            decision_id="D6" if v1_id == "GIAP_KINH_DA" else "D5",
            deprecated_terms=pt.assertion_terms(v1_id),
        ))
    return out


LEGACY_MIGRATION_LIST: tuple[LegacyMigration, ...] = (
    LegacyMigration(
        old_concept_id="TU_PHU_VU_TUONG",
        action=ACTION_RECLASSIFY,
        new_concept_ids=("TU_PHU_VU_TUONG_FAMILY",),
        semantic_change="NAMED_PATTERN → STAR_FAMILY. Mô tả được, không được gọi là 'cách'.",
        expected_match_impact="RETIRED — không còn PatternMatch; thay bằng StarFamilyMatch.",
        expected_narrative_impact=(
            "'Lá số có cách Tử Phủ Vũ Tướng' → 'Bộ sao Tử–Phủ–Vũ–Tướng hiện diện trong cấu trúc…'"
        ),
        decision_id="D1",
        deprecated_terms=pt.assertion_terms("TU_PHU_VU_TUONG"),
    ),
    LegacyMigration(
        old_concept_id="SAT_PHA_THAM",
        action=ACTION_RECLASSIFY,
        new_concept_ids=("SAT_PHA_THAM_FAMILY", "SAT_PHA_THAM_HOI_MENH"),
        semantic_change=(
            "NAMED_PATTERN → STAR_FAMILY. Bản neo Mệnh tách ra thành concept riêng và treo nguồn."
        ),
        expected_match_impact="RETIRED — không còn PatternMatch; thay bằng StarFamilyMatch.",
        expected_narrative_impact="'Lá số có cách Sát Phá Tham' → 'Bộ Sát–Phá–Tham hiện diện…'",
        decision_id="D2",
        deprecated_terms=pt.assertion_terms("SAT_PHA_THAM"),
    ),
    LegacyMigration(
        old_concept_id="CO_NGUYET_DONG_LUONG",
        action=ACTION_RENAME,
        new_concept_ids=("CO_NGUYET_DONG_LUONG_MENH_DAN_THAN",),
        semantic_change=(
            "Vẫn là NAMED_PATTERN, nhưng khung được neo vào tam phương tứ chính CỦA MỆNH và thêm "
            "ràng buộc Mệnh tại Dần/Thân. Bản 'mọi trục' của V1 không được giữ để tương thích."
        ),
        expected_match_impact="COMPLETE_TO_ABSENT trên mọi lá số có Mệnh ngoài Dần/Thân.",
        expected_narrative_impact="Cách xuất hiện ít hơn nhiều, và khi xuất hiện thì đúng nguồn.",
        decision_id="S2.5 §8 (READY)",
        deprecated_terms=(),
    ),
    LegacyMigration(
        old_concept_id="KHONG_KIEP_DONG_CUNG",
        action=ACTION_RECLASSIFY,
        new_concept_ids=("KHONG_KIEP_DONG_CUNG_CONFIG",),
        semantic_change="NAMED_PATTERN → DESCRIPTIVE_CONFIGURATION. Giữ phép dò, bỏ chữ 'cách'.",
        expected_match_impact="RETIRED khỏi pattern engine; thay bằng DescriptiveConfiguration.",
        expected_narrative_impact=(
            "'Có cách Không Kiếp đồng cung' → 'Không và Kiếp đồng cung tại cung X'."
        ),
        decision_id="D3",
        deprecated_terms=pt.assertion_terms("KHONG_KIEP_DONG_CUNG"),
    ),
    LegacyMigration(
        old_concept_id="HOA_LINH_DONG_CUNG",
        action=ACTION_RECLASSIFY,
        new_concept_ids=("HOA_LINH_DONG_CUNG_CONFIG",),
        semantic_change="NAMED_PATTERN → DESCRIPTIVE_CONFIGURATION. Giữ phép dò, bỏ chữ 'cách'.",
        expected_match_impact="RETIRED khỏi pattern engine; thay bằng DescriptiveConfiguration.",
        expected_narrative_impact="'Có cách Hỏa Linh đồng cung' → 'Hỏa và Linh đồng cung tại cung X'.",
        decision_id="D3",
        deprecated_terms=pt.assertion_terms("HOA_LINH_DONG_CUNG"),
    ),
    LegacyMigration(
        old_concept_id="MA_DAU_DOI_KIEM",
        action=ACTION_DEPRECATE,
        new_concept_ids=("MA_DAU_DOI_KIEM_VIETNAMESE",),
        semantic_change=(
            "Bản V1 là HỢP của ba trường phái (chỉ 'Kình Dương cư Ngọ'), tức không theo trường phái "
            "nào. D4 chọn VIETNAMESE_VARIANT, nhưng định nghĩa còn ba chỗ chưa tất định nên bản Việt "
            "Nam giữ SOURCE_PENDING; bản V1 ngừng chạy."
        ),
        expected_match_impact="COMPLETE_TO_ABSENT ở mọi lá số V1 từng khớp — không bản nào thay thế trong S2.6.",
        expected_narrative_impact="Tên cách này biến mất khỏi bản luận cho tới khi định nghĩa được chốt.",
        decision_id="D4",
        deprecated_terms=pt.assertion_terms("MA_DAU_DOI_KIEM"),
    ),
    LegacyMigration(
        old_concept_id="VO_CHINH_DIEU",
        action=ACTION_SPLIT,
        new_concept_ids=("PALACE_VO_CHINH_DIEU", "MENH_VO_CHINH_DIEU"),
        semantic_change=(
            "Một id mang hai nghĩa tách thành hai id: trạng thái cung (mọi cung) và cách có tên "
            "(chỉ Mệnh). Id cũ DEPRECATED — không đổi nghĩa im lặng."
        ),
        expected_match_impact=(
            "PatternMatch V1 (mọi cung vô chính diệu) biến mất; MENH_VO_CHINH_DIEU chỉ COMPLETE khi "
            "chính cung Mệnh vô chính diệu; các cung khác chuyển sang lớp palace state."
        ),
        expected_narrative_impact="'Cung X có cách Vô Chính Diệu' → 'Cung X vô chính diệu'.",
        decision_id="D7",
        deprecated_terms=(),
    ),
    LegacyMigration(
        old_concept_id="CU_NHAT",
        action=ACTION_RECLASSIFY,
        new_concept_ids=("CU_NHAT_FAMILY",),
        semantic_change="SOURCE_PENDING pattern → PATTERN_FAMILY, không bao giờ dò được như một cách.",
        expected_match_impact="Không đổi: V1 chưa từng dò cách này (source pending).",
        expected_narrative_impact="Không đổi: tên này đã bị cổng xuất bản từ chối từ Phase 3A.5.",
        decision_id="§10",
        deprecated_terms=pt.assertion_terms("CU_NHAT"),
    ),
    LegacyMigration(
        old_concept_id="NHAT_NGUYET",
        action=ACTION_RECLASSIFY,
        new_concept_ids=("NHAT_NGUYET_FAMILY",),
        semantic_change="SOURCE_PENDING pattern → PATTERN_FAMILY; các cách con chưa dựng.",
        expected_match_impact="Không đổi: V1 chưa từng dò cách này.",
        expected_narrative_impact="Không đổi.",
        decision_id="D8",
        deprecated_terms=pt.assertion_terms("NHAT_NGUYET"),
    ),
    LegacyMigration(
        old_concept_id="PHU_TUONG",
        action=ACTION_RECLASSIFY,
        new_concept_ids=("PHU_TUONG_FAMILY",),
        semantic_change="SOURCE_PENDING pattern → PATTERN_FAMILY; 府相朝垣 có ba biến thể, chưa chọn.",
        expected_match_impact="Không đổi: V1 chưa từng dò cách này.",
        expected_narrative_impact="Không đổi.",
        decision_id="§10",
        deprecated_terms=pt.assertion_terms("PHU_TUONG"),
    ),
    LegacyMigration(
        old_concept_id="LOC_QUYEN_KHOA",
        action=ACTION_RENAME,
        new_concept_ids=("TAM_KY_GIA_HOI_FAMILY",),
        semantic_change=(
            "Đổi tên theo cách có tên thật (三奇加會) và hạ xuống họ cách: mọi cách con là "
            "TRANSFORMATION_PATTERN, mà S2.6 không dựng transformation pattern nào."
        ),
        expected_match_impact="Không đổi: V1 chưa từng dò cách này.",
        expected_narrative_impact="Không đổi.",
        decision_id="D9 / §11",
        deprecated_terms=pt.assertion_terms("LOC_QUYEN_KHOA"),
    ),
)

LEGACY_MIGRATION_LIST += tuple(_flank_migrations())

LEGACY_MIGRATION: dict[str, LegacyMigration] = {
    m.old_concept_id: m for m in LEGACY_MIGRATION_LIST
}
if len(LEGACY_MIGRATION) != len(LEGACY_MIGRATION_LIST):
    raise RegistryV2Error("một id V1 có hai bản ghi migration")

_missing = [pid for pid in pt.DEFINITIONS if pid not in LEGACY_MIGRATION]
if _missing:
    raise RegistryV2Error(f"migration map phải phủ hết registry V1; còn thiếu {_missing}")

#: Every phrase that asserted a V1 concept and may no longer be used with its old meaning. The export
#: gate reads this, so "the document still says cách Sát Phá Tham" is a decidable question.
DEPRECATED_ASSERTION_TERMS: dict[str, str] = {
    term: migration.old_concept_id
    for migration in LEGACY_MIGRATION_LIST
    for term in migration.deprecated_terms
}


def legacy_id_production_reachability(old_concept_id: str) -> bool:
    """Always ``False`` after S2.6. Kept as a function so a caller asks rather than assumes."""
    return LEGACY_MIGRATION[old_concept_id].production_reachable


def deprecation_metadata(old_concept_id: str) -> dict:
    """What a legacy API consumer gets instead of the old semantics."""
    migration = LEGACY_MIGRATION[old_concept_id]
    return {
        "conceptId": old_concept_id,
        "status": "DEPRECATED",
        "registry": REGISTRY_V2_ID,
        "supersededBy": list(migration.new_concept_ids),
        "action": migration.action,
        "semanticChange": migration.semantic_change,
        "legacyIdProductionReachability": False,
        "note": ("Id V1 không còn mang ngữ nghĩa cũ. Consumer nhận metadata deprecation, "
                 "không nhận kết quả dò theo định nghĩa cũ."),
    }


# --- The manifest ------------------------------------------------------------------------------------

#: S2.7 §17 — the fields that decide **what a concept matches**. Everything else on a ``ConceptV2``
#: is metadata: display names, notes, the prose blocking a pending concept, the source ids. The split
#: exists because S2.7 changes metadata (a blocking prerequisite that stopped being true) and must be
#: able to prove it changed *nothing else*. ``MANIFEST.hash`` still covers the whole concept, so it
#: moves when metadata moves — that is what makes it a metadata hash. ``MANIFEST.semantic_hash``
#: covers only this list, and it is the one pinned by the S2.7 acceptance test.
SEMANTIC_FIELDS = (
    "conceptId", "ontologyType", "variantId", "requiredStars", "requiredTransformations",
    "geometry", "targetConstraints", "branchConstraints", "residentPolicy", "borrowedPolicy",
    "layerScope", "status", "tuHoaSchool", "detectionRuleId", "structuralRelation", "children",
)


def semantic_dict(concept: ConceptV2) -> dict:
    """The detection-bearing half of a concept. Same shape for every ontology type."""
    full = concept.to_dict()
    return {name: full[name] for name in SEMANTIC_FIELDS}


@dataclass(frozen=True)
class RegistryV2Manifest:
    """What V2 evaluates, what it declares and will not evaluate, and what it merely labels."""

    registry_id: str
    version: str
    active_concept_ids: tuple[str, ...]
    pending_concept_ids: tuple[str, ...]
    family_concept_ids: tuple[str, ...]
    v1_registry_id: str
    v1_registry_hash: str

    @property
    def hash(self) -> str:
        payload = json.dumps(
            {
                "registryId": self.registry_id,
                "version": self.version,
                "active": list(self.active_concept_ids),
                "pending": list(self.pending_concept_ids),
                "families": list(self.family_concept_ids),
                "concepts": [CONCEPTS[c].to_dict() for c in
                             (*self.active_concept_ids, *self.pending_concept_ids,
                              *self.family_concept_ids)],
                "migration": [LEGACY_MIGRATION[c].to_dict() for c in sorted(LEGACY_MIGRATION)],
                "tuHoaPolicy": TU_HOA_SCHOOL_POLICY,
            },
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    @property
    def semantic_hash(self) -> str:
        """What this registry **detects**, with every piece of metadata removed.

        Reportability, provenance metadata, notes and blocking prose are all deliberately outside it,
        so a phase that only changes how a concept is *described* or *published* can prove it by this
        number staying still. Adding a concept, changing a required star, moving a status or
        retargeting a geometry all move it, which is the point.
        """
        payload = json.dumps(
            {
                "registryId": self.registry_id,
                "version": self.version,
                "concepts": [semantic_dict(CONCEPTS[c]) for c in sorted(CONCEPTS)],
            },
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def to_dict(self) -> dict:
        return {
            "registryId": self.registry_id,
            "version": self.version,
            "registryV2Id": REGISTRY_V2_ID,
            "activeConceptIds": list(self.active_concept_ids),
            "pendingConceptIds": list(self.pending_concept_ids),
            "familyConceptIds": list(self.family_concept_ids),
            "v1RegistryId": self.v1_registry_id,
            "v1RegistryHash": self.v1_registry_hash,
            "hash": self.hash,
            "semanticHash": self.semantic_hash,
        }


MANIFEST = RegistryV2Manifest(
    registry_id=REGISTRY_ID,
    version=REGISTRY_VERSION,
    active_concept_ids=tuple(c.concept_id for c in ACTIVE_CONCEPTS),
    pending_concept_ids=tuple(c.concept_id for c in PENDING_CONCEPTS),
    family_concept_ids=tuple(c.concept_id for c in FAMILY_CONCEPTS),
    v1_registry_id=f"{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}",
    v1_registry_hash=pt.REGISTRY_MANIFEST.hash,
)


# --- Prose vocabulary ----------------------------------------------------------------------------------

#: Every phrase that names a V2 concept in a reading, per concept id. Kept out of :class:`ConceptV2`
#: for the same reason V1 kept it out of ``PatternDefinition``: these are facts about how a concept is
#: *named*, not part of what it *is*, and the manifest hash should not move when a synonym is added.
ASSERTION_TERMS_V2: dict[str, tuple[str, ...]] = {
    "CO_NGUYET_DONG_LUONG_MENH_DAN_THAN": ("Cơ Nguyệt Đồng Lương",),
    "MENH_VO_CHINH_DIEU": ("Mệnh vô chính diệu",),
    "GIAP_KHONG_KIEP_MENH": ("Không Kiếp giáp Mệnh", "giáp Không Kiếp tại Mệnh"),
    "GIAP_HOA_LINH_MENH": ("Hỏa Linh giáp Mệnh", "giáp Hỏa Linh tại Mệnh"),
    "GIAP_TA_HUU_MENH": ("Tả Hữu giáp Mệnh", "giáp Tả Hữu tại Mệnh"),
    "GIAP_XUONG_KHUC_MENH": ("Xương Khúc giáp Mệnh", "giáp Xương Khúc tại Mệnh"),
    "GIAP_KHOI_VIET_MENH": ("Khôi Việt giáp Mệnh", "giáp Khôi Việt tại Mệnh"),
    "TU_PHU_VU_TUONG_FAMILY": ("Tử Phủ Vũ Tướng", "Tử–Phủ–Vũ–Tướng"),
    "SAT_PHA_THAM_FAMILY": ("Sát Phá Tham", "Sát–Phá–Tham"),
    "KHONG_KIEP_DONG_CUNG_CONFIG": ("Không Kiếp đồng cung",),
    "HOA_LINH_DONG_CUNG_CONFIG": ("Hỏa Linh đồng cung",),
    "GIAP_KINH_DA_CONFIG": ("Kình Đà giáp", "giáp Kình Đà"),
    "GIAP_KHONG_KIEP_CONFIG": ("Không Kiếp giáp", "giáp Không Kiếp"),
    "GIAP_HOA_LINH_CONFIG": ("Hỏa Linh giáp", "giáp Hỏa Linh"),
    "GIAP_TA_HUU_CONFIG": ("Tả Hữu giáp", "giáp Tả Hữu"),
    "GIAP_XUONG_KHUC_CONFIG": ("Xương Khúc giáp", "giáp Xương Khúc"),
    "GIAP_KHOI_VIET_CONFIG": ("Khôi Việt giáp", "giáp Khôi Việt"),
}

#: Palace-state phrases: describable freely, but never as a *cách*.
#:
#: Deliberately **separate** from :data:`ASSERTION_TERMS_V2`, and for the reason V1 kept vô chính
#: diệu out of its assertion terms entirely: a reading says "cung này vô chính diệu nên mượn sao cung
#: xung chiếu" constantly and correctly, licensed by Phase 2's borrow clause. Requiring a claim for
#: the phrase would fail every honest reading. What S2.6 adds is narrower and is the actual defect —
#: "cung X có **cách** Vô Chính Diệu" — so the gate checks the label, not the mention.
STATE_TERMS_V2: dict[str, tuple[str, ...]] = {
    "PALACE_VO_CHINH_DIEU": ("vô chính diệu",),
}


def state_terms_v2() -> tuple[str, ...]:
    return tuple(sorted({term for terms in STATE_TERMS_V2.values() for term in terms},
                        key=lambda t: (-len(t), t)))


def assertion_terms_v2(concept_id: str) -> tuple[str, ...]:
    return ASSERTION_TERMS_V2.get(concept_id, ()) or STATE_TERMS_V2.get(concept_id, ())


def concept_id_for_term_v2(term: str) -> str:
    """Longest match first, so 'Không Kiếp giáp Mệnh' is never read as 'Không Kiếp giáp'."""
    best = ""
    for concept_id, terms in (*ASSERTION_TERMS_V2.items(), *STATE_TERMS_V2.items()):
        for candidate in terms:
            if candidate == term and (not best or len(candidate) > len(best)):
                best = concept_id
    return best


def ontology_type_for_term(term: str) -> str:
    concept_id = concept_id_for_term_v2(term)
    return CONCEPTS[concept_id].ontology_type if concept_id else ""


def summary() -> dict:
    return {
        "registryV2": REGISTRY_V2_ID,
        "registryV2Hash": MANIFEST.hash,
        "registryV1": f"{pt.REGISTRY_ID}@{pt.REGISTRY_VERSION}",
        "registryV1Hash": pt.REGISTRY_MANIFEST.hash,
        "track": TRACK,
        "conceptCount": len(CONCEPT_LIST),
        "activeCount": len(ACTIVE_CONCEPTS),
        "pendingCount": len(PENDING_CONCEPTS),
        "familyCount": len(FAMILY_CONCEPTS),
        "byOntology": {k: list(v) for k, v in by_ontology().items()},
        "legacyConceptCount": len(LEGACY_MIGRATION),
        "legacyProductionReachable": [
            c for c in LEGACY_MIGRATION if LEGACY_MIGRATION[c].production_reachable
        ],
        "activeTuHoaSchool": ACTIVE_TU_HOA_SCHOOL,
    }
