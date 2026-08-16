"""Frozen oracles — expected values written by hand, never read from the registry they check.

§5 of the audit, and the reason it is a separate file: a test that builds its expectation from
``relations.GROUPS`` proves that ``relations.GROUPS`` equals itself. Every table below was typed out
from the doctrine and reviewed by eye, so a wrong edit to the engine fails here instead of quietly
redefining what "correct" means.

The rule for anything in this file: **no import of the module under test at module scope, and no
expectation computed from it.** The comparisons are exact sets, not counts — a count matches when two
rows are swapped, which is the mistake worth catching.

Five oracles:

``BRANCHES``            the twelve địa chi, in order, with their ASCII codes
``RELATION_GROUPS``     all 35 canonical relation groups as ``code:BRANCH_BRANCH`` ids
``TU_HOA``              the tứ hóa table: which four stars each của can transforms
``PALACE_ROTATION``     the twelve palaces in nghịch order from Mệnh
``PERIOD_BOUNDARIES``   the đại vận spans of the audit's own fixture chart
"""

from __future__ import annotations

# --- 1. The twelve earthly branches -----------------------------------------------------------
#
# Index 0 is Tý. Tý and Tỵ collapse to the same ASCII letters, so Tỵ is coded TI — the collision is
# spelled out here as well as in the engine, because a silent collision makes two branches one.

BRANCHES = (
    (0, "Tý", "TY"),
    (1, "Sửu", "SUU"),
    (2, "Dần", "DAN"),
    (3, "Mão", "MAO"),
    (4, "Thìn", "THIN"),
    (5, "Tỵ", "TI"),
    (6, "Ngọ", "NGO"),
    (7, "Mùi", "MUI"),
    (8, "Thân", "THAN"),
    (9, "Dậu", "DAU"),
    (10, "Tuất", "TUAT"),
    (11, "Hợi", "HOI"),
)

# --- 2. The 35 canonical relation groups ------------------------------------------------------
#
# Written as the group ids the engine mints, so the comparison is exact rather than approximate.
# Participants are in ascending branch-index order inside each id, which is the engine's rule for
# building one; getting that wrong here would be a false failure, so each line is annotated with the
# doctrine it comes from.

RELATION_GROUPS = frozenset({
    # Lục xung — the facing cell, six pairs.
    "LUC_XUNG:TY_NGO",        # Tý – Ngọ
    "LUC_XUNG:SUU_MUI",       # Sửu – Mùi
    "LUC_XUNG:DAN_THAN",      # Dần – Thân
    "LUC_XUNG:MAO_DAU",       # Mão – Dậu
    "LUC_XUNG:THIN_TUAT",     # Thìn – Tuất
    "LUC_XUNG:TI_HOI",        # Tỵ – Hợi
    # Lục hợp — the six binding pairs.
    "LIU_HE:TY_SUU",          # Tý – Sửu
    "LIU_HE:DAN_HOI",         # Dần – Hợi
    "LIU_HE:MAO_TUAT",        # Mão – Tuất
    "LIU_HE:THIN_DAU",        # Thìn – Dậu
    "LIU_HE:TI_THAN",         # Tỵ – Thân
    "LIU_HE:NGO_MUI",         # Ngọ – Mùi
    # Tam hợp — the four trines.
    "TAM_HOP:TY_THIN_THAN",   # Thân – Tý – Thìn, thủy cục
    "TAM_HOP:DAN_NGO_TUAT",   # Dần – Ngọ – Tuất, hỏa cục
    "TAM_HOP:SUU_TI_DAU",     # Tỵ – Dậu – Sửu, kim cục
    "TAM_HOP:MAO_MUI_HOI",    # Hợi – Mão – Mùi, mộc cục
    # Lục hại — the six harm pairs.
    "LUC_HAI:TY_MUI",         # Tý – Mùi
    "LUC_HAI:SUU_NGO",        # Sửu – Ngọ
    "LUC_HAI:DAN_TI",         # Dần – Tỵ
    "LUC_HAI:MAO_THIN",       # Mão – Thìn
    "LUC_HAI:THAN_HOI",       # Thân – Hợi
    "LUC_HAI:DAU_TUAT",       # Dậu – Tuất
    # Tương hình — two tam hình triads, one vô lễ pair, four tự hình singletons.
    "TUONG_HINH:DAN_TI_THAN",   # vô ân chi hình
    "TUONG_HINH:SUU_MUI_TUAT",  # trì thế chi hình
    "TUONG_HINH:TY_MAO",        # vô lễ chi hình
    "TUONG_HINH:THIN",          # tự hình
    "TUONG_HINH:NGO",           # tự hình
    "TUONG_HINH:DAU",           # tự hình
    "TUONG_HINH:HOI",           # tự hình
    # Tương phá — the six destruction pairs.
    "TUONG_PHA:TY_DAU",       # Tý – Dậu
    "TUONG_PHA:MAO_NGO",      # Mão – Ngọ
    "TUONG_PHA:TI_THAN",      # Tỵ – Thân
    "TUONG_PHA:DAN_HOI",      # Dần – Hợi
    "TUONG_PHA:SUU_THIN",     # Sửu – Thìn
    "TUONG_PHA:MUI_TUAT",     # Mùi – Tuất
})

#: The directed cycles. Only tương hình has one; everything else is symmetric, and asserting the
#: *absence* of a direction matters as much as asserting its presence.
DIRECTED_GROUPS = {
    "TUONG_HINH:DAN_TI_THAN": ((2, 5), (5, 8), (8, 2)),
    "TUONG_HINH:SUU_MUI_TUAT": ((1, 10), (10, 7), (7, 1)),
    "TUONG_HINH:TY_MAO": ((0, 3), (3, 0)),
    "TUONG_HINH:THIN": ((4, 4),),
    "TUONG_HINH:NGO": ((6, 6),),
    "TUONG_HINH:DAU": ((9, 9),),
    "TUONG_HINH:HOI": ((11, 11),),
}

# --- 3. The tứ hóa table ----------------------------------------------------------------------
#
# Ten heavenly stems, each transforming four stars: Lộc, Quyền, Khoa, Kỵ, in that order. This is the
# table every reading rests on, so it is written out in full rather than sampled.

TU_HOA = {
    "Giáp": ("Liêm Trinh", "Phá Quân", "Vũ Khúc", "Thái Dương"),
    "Ất": ("Thiên Cơ", "Thiên Lương", "Tử Vi", "Thái Âm"),
    "Bính": ("Thiên Đồng", "Thiên Cơ", "Văn Xương", "Liêm Trinh"),
    "Đinh": ("Thái Âm", "Thiên Đồng", "Thiên Cơ", "Cự Môn"),
    "Mậu": ("Tham Lang", "Thái Âm", "Thái Dương", "Thiên Cơ"),
    "Kỷ": ("Vũ Khúc", "Tham Lang", "Thiên Lương", "Văn Khúc"),
    "Canh": ("Thái Dương", "Vũ Khúc", "Thiên Phủ", "Thiên Đồng"),
    "Tân": ("Cự Môn", "Thái Dương", "Văn Khúc", "Văn Xương"),
    "Nhâm": ("Thiên Lương", "Tử Vi", "Thiên Phủ", "Vũ Khúc"),
    "Quý": ("Phá Quân", "Cự Môn", "Thái Âm", "Tham Lang"),
}

#: The alternative school's three contested cells — **Tử Vi Đẩu Số Toàn Tập / Bắc phái**. Only the
#: Khoa column differs, and only for these three stems; every other cell is agreed.
#:
#: This split is why the oracle is school-scoped rather than a single table. The first draft of this
#: file wrote Canh Khoa = Thái Âm (the Bắc phái reading) alongside Nhâm Khoa = Thiên Phủ (the Trung
#: Châu reading) — two schools in one table, which would have failed a correct engine and, worse,
#: would have been "fixed" by changing the engine to match a table that agreed with nobody. A tứ hóa
#: oracle that does not name its school is not an oracle.
TU_HOA_ALT = {
    "Mậu": ("Tham Lang", "Thái Âm", "Hữu Bật", "Thiên Cơ"),
    "Canh": ("Thái Dương", "Vũ Khúc", "Thái Âm", "Thiên Đồng"),
    "Nhâm": ("Thiên Lương", "Tử Vi", "Tả Phụ", "Vũ Khúc"),
}

#: Which school each table above is. The engine must declare the same pair, or it is using a table
#: whose provenance nobody wrote down.
TU_HOA_SCHOOL = "ZHONGZHOU_WANG_TINGZHI_v1.0"
TU_HOA_ALT_SCHOOL = "TOAN_TAP_BAC_PHAI_v1.0"

HOA_ORDER = ("HOA_LOC", "HOA_QUYEN", "HOA_KHOA", "HOA_KY")

# --- 4. Palace rotation -----------------------------------------------------------------------
#
# The twelve palaces run **nghịch** from Mệnh — Huynh Đệ is the Mệnh branch minus one — in every
# layer, and the direction does not depend on âm/dương or on gender. Index i is the palace at
# ``(menh_branch - i) % 12``.

PALACE_ROTATION = (
    "Mệnh",
    "Huynh Đệ",
    "Phu Thê",
    "Tử Tức",
    "Tài Bạch",
    "Tật Ách",
    "Thiên Di",
    "Nô Bộc",
    "Quan Lộc",
    "Điền Trạch",
    "Phúc Đức",
    "Phụ Mẫu",
)

# --- 5. Period boundaries ---------------------------------------------------------------------
#
# The audit's own fixture: nữ, 06/05/1987, giờ Tỵ. Its cục is **Mộc Tam Cục**, and the rule is that
# the first đại vận opens at the cục number and each runs ten years — so the spans are 3–12, 13–22
# and so on. Written as spans because an off-by-one in the boundary is the defect that makes a
# reading talk about the wrong decade.
#
# (The first draft of this file said 2–11, from mis-remembering the chart as Thủy Nhị Cục. It was
# wrong and the comparison caught it, which is the point of writing the expectation by hand: the
# error surfaced as a failure to be reasoned about rather than being absorbed silently.)

PERIOD_FIXTURE = (6, 5, 1987, 10, "nữ", 2026)
PERIOD_CUC = 3
PERIOD_BOUNDARIES = tuple(
    (PERIOD_CUC + 10 * i, PERIOD_CUC + 10 * i + 9) for i in range(12)
)


# --- 6. Mệnh–Cục elemental relation (Phase 1) ---------------------------------------------------
#
# The full 25-pair matrix, written out rather than generated from the two cycles, so a wrong edit to
# either cycle in the engine fails here. Read as MENH_CUC_MATRIX[menh_element][cuc_element].
#
# Derivation, stated so a reviewer can check the table rather than trust it:
#   sinh: Mộc→Hỏa→Thổ→Kim→Thủy→Mộc      khắc: Mộc→Thổ→Thủy→Hỏa→Kim→Mộc
#   cục sinh mệnh  = cuc is the generator of menh
#   mệnh sinh cục  = menh is the generator of cuc
#   mệnh khắc cục  = menh overcomes cuc
#   cục khắc mệnh  = cuc overcomes menh
#   tương hòa      = same element

MENH_CUC_MATRIX = {
    "Kim": {"Kim": "TUONG_HOA",      "Mộc": "MENH_KHAC_CUC",  "Thủy": "MENH_SINH_CUC",
            "Hỏa": "CUC_KHAC_MENH",  "Thổ": "CUC_SINH_MENH"},
    "Mộc": {"Kim": "CUC_KHAC_MENH",  "Mộc": "TUONG_HOA",      "Thủy": "CUC_SINH_MENH",
            "Hỏa": "MENH_SINH_CUC",  "Thổ": "MENH_KHAC_CUC"},
    "Thủy": {"Kim": "CUC_SINH_MENH", "Mộc": "MENH_SINH_CUC",  "Thủy": "TUONG_HOA",
             "Hỏa": "MENH_KHAC_CUC", "Thổ": "CUC_KHAC_MENH"},
    "Hỏa": {"Kim": "MENH_KHAC_CUC",  "Mộc": "CUC_SINH_MENH",  "Thủy": "CUC_KHAC_MENH",
            "Hỏa": "TUONG_HOA",      "Thổ": "MENH_SINH_CUC"},
    "Thổ": {"Kim": "MENH_SINH_CUC",  "Mộc": "CUC_KHAC_MENH",  "Thủy": "MENH_KHAC_CUC",
            "Hỏa": "CUC_SINH_MENH",  "Thổ": "TUONG_HOA"},
}

# --- 7. Đại vận direction (Phase 1) -------------------------------------------------------------
#
# Dương Nam and Âm Nữ go thuận; Âm Nam and Dương Nữ go nghịch. Four rows, written out because the
# rule is short enough that a table is clearer than a formula and harder to get subtly wrong.

DECADE_DIRECTION = {
    ("DUONG", "NAM"): "THUAN",
    ("AM", "NU"): "THUAN",
    ("AM", "NAM"): "NGHICH",
    ("DUONG", "NU"): "NGHICH",
}

# --- 8. Tử Vi Tràng Sinh start branch, by cục (Phase 1) -----------------------------------------
#
# Where Trường Sinh sits for each cục; the remaining eleven stages follow forward from it.
# Thủy Nhị Cục and Thổ Ngũ Cục both start at Thân; Mộc Tam at Hợi; Kim Tứ at Tỵ; Hỏa Lục at Dần.
#
# NOTE: this is the CỤC-keyed Tử Vi ring. The Bát Tự twelve-stage cycle is keyed on the day stem and
# is a different ring with the same stage names; the two must never be compared.

TRANG_SINH_START_BY_CUC = {2: 8, 3: 11, 4: 5, 5: 8, 6: 2}

TRANG_SINH_STAGES = (
    "TRANG_SINH", "MOC_DUC", "QUAN_DOI", "LAM_QUAN", "DE_VUONG", "SUY",
    "BENH", "TU", "MO", "TUYET", "THAI", "DUONG",
)
