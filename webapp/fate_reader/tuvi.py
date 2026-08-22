"""Tử Vi Đẩu Số chart engine — casting a basic chart from a lunar birth date.

Given a lunar birth date, an hour branch and a gender, this builds the twelve palaces (cung), places
the fourteen major stars (chính tinh) and the most important auxiliary stars, works out the Ngũ Hành
Cục and the sequence of ten-year major periods (đại vận), and tallies the five-element balance and a
few headline traits. It is a faithful implementation of the classical "an sao" rules, kept
dependency-free and deterministic so the same birth data always yields the same chart.

The numbers are what a reader wants to *verify a chart is theirs* — especially to catch a wrong birth
hour — and what ``llm.py`` feeds to the model to write the interpretations. Nothing here calls out to
a network; interpretation is a separate, optional layer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .bazi import build_luck_run
from .layers import ZIWEI_LAYER, ZiWeiPalaceStem
from . import ten_gods as _ten_gods_table
from . import strength as _strength_rules
from . import provenance as _annual_provenance
from . import relations as _relations
from .lunar import (
    CAN,
    CHI,
    LunarDate,
    day_can_chi,
    solar_to_lunar,
    sun_longitude_deg,
    year_can_chi,
)
# The synthesis layer owns the ruleset identity and the module source table. It imports *this*
# module only lazily (inside functions), so this import cannot become a cycle.
from . import synthesis
# The Cục → Trường Sinh start table lives in the Phase 1 fact module, which publishes it as a fact and
# pins it with a frozen oracle. It was declared in both places with the same five values until Phase 2;
# two copies of one doctrine table are one edit away from a ring that disagrees with the fact citing
# it. ``foundation`` reaches ``synthesis``/``canon`` only, never back here, so this is not a cycle.
from . import foundation as _foundation

# --- Fixed vocabulary -----------------------------------------------------------------------------

# The twelve palaces, laid out going *nghịch* (counter-clockwise, decreasing branch) from Mệnh — the
# only correct direction, independent of gender or âm/dương. From Mệnh you step backwards through the
# branches naming Huynh Đệ, Phu Thê, Tử Tức, Tài Bạch, Tật Ách, Thiên Di, Nô Bộc, Quan Lộc, Điền
# Trạch, Phúc Đức, Phụ Mẫu. Thiên Di always faces Mệnh; Tài Bạch and Quan Lộc form its wealth/career
# trine. (This list previously ran the other way round, which mislabeled 10 of the 12 palaces —
# every palace except Mệnh and its opposite Thiên Di.)
PALACE_NAMES = [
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
]

# --- Quan hệ địa chi: one definition, used everywhere ---------------------------------------------
#
# Two relationships carry almost all of the reasoning in a reading, and they are *different*: a palace
# is **xung chiếu** (facing, opposite) to exactly one other palace — six branches away — and **tam
# hợp** with exactly two, four branches either side. Every chart has exactly six xung pairs and four
# tam hợp triads, no more.
#
# A reading that calls a tam-hợp palace "the facing palace" has not made a wording slip; it has used
# the wrong geometry and every conclusion drawn from it is unsupported. That happened in a shipped
# reading (Điền Trạch at Dần called "the facing palace" of Tật Ách at Ngọ — Dần·Ngọ·Tuất is a trine,
# and the palace facing Ngọ is Tý), so the words are pinned to these two functions and the brief hands
# the model the finished table instead of the arithmetic.
#
# **The arithmetic itself no longer lives here.** It lives once, in :mod:`fate_reader.relations`, and
# these three functions are the tử vi board's *projection* of it. Keeping a second copy here was not
# a duplication anyone would notice going wrong — both said the same thing about xung and tam hợp —
# but it meant this layer could never see lục hợp, lục hại, tương hình or tương phá at all, and a
# relation the engine cannot name is one the narrative names for itself.
def opposite_branch(branch: int) -> int:
    """The branch **xung chiếu** (facing) ``branch`` — always six away, never four."""
    return _relations.opposite(branch)


def tam_hop_branches(branch: int) -> tuple[int, int]:
    """The two branches in **tam hợp** with ``branch`` — four either side, never six."""
    return _relations.trine_partners(branch)


#: The four relationships a reading is allowed to name between two palaces.
REL_SAME = "đồng cung"
REL_TAM_HOP = "tam hợp"
REL_XUNG = "xung chiếu"
REL_NONE = "không liên hệ"

#: The **declared projection** from the canonical code to this board's vocabulary. It is deliberately
#: lossy: a palace only *reaches* another by holding it, trining it or facing it, so lục hợp, lục
#: hại, tương hình and tương phá are real relations that do not put a tứ hóa in touch with Mệnh, and
#: they project to "không liên hệ" here. Lossy is fine; **silent** is not, which is why the mapping
#: is a table rather than a chain of ``if``\ s that quietly omits four codes. The full answer is
#: always available from ``canon.branch_relations_between``.
_REL_FROM_CANONICAL = {
    _relations.REL_SAME_BRANCH: REL_SAME,
    _relations.REL_TAM_HOP: REL_TAM_HOP,
    _relations.REL_LUC_XUNG: REL_XUNG,
    _relations.REL_LIU_HE: REL_NONE,
    _relations.REL_LUC_HAI: REL_NONE,
    _relations.REL_TUONG_HINH: REL_NONE,
    _relations.REL_TUONG_PHA: REL_NONE,
    _relations.REL_NO_RELATION: REL_NONE,
}


def branch_relation(a: int, b: int) -> str:
    """How branch ``a`` stands to branch ``b``: same palace, tam hợp, xung chiếu, or unrelated.

    "Unrelated" is a real answer and the important one. A tứ hóa landing in a palace that neither
    holds, trines nor faces Mệnh does **not** shape the person, and a reading that says it does is
    reasoning by association; :func:`hoa_relations` gates that language on this function.

    The geometry comes from the canonical relation layer and is only *named* here. It reads the
    **whole** code list rather than the headline: for an overlapping pair the headline is one of
    several answers, and a projection that consulted only it would be deciding from two thirds less
    than the engine knows. See :data:`_REL_FROM_CANONICAL` for why this board answers with four words
    and not seven.
    """
    if a is None or b is None or a < 0 or b < 0:
        return REL_NONE
    if int(a) % 12 == int(b) % 12:
        return REL_SAME
    for code in _relations.relation_codes(a, b):
        word = _REL_FROM_CANONICAL.get(code, REL_NONE)
        if word != REL_NONE:
            return word
    return REL_NONE


def layer_palace_name(branch: int, menh_branch: int) -> str:
    """The palace label ``branch`` carries when ``menh_branch`` is that layer's Mệnh.

    **The one function that names a palace, in every layer.** Natal, đại vận (cung hạn) and lưu niên
    all rotate the same twelve labels onto a different Mệnh; the direction is *always* nghịch — Huynh
    Đệ is the Mệnh branch minus one — and it does **not** depend on âm/dương, on gender, or on which
    way the đại vận themselves progress (only that progression is direction-dependent).

    A shipped reading labelled the đại vận heading nghịch and the year lines inside the same section
    thuận, which put ten of the twelve palaces of that decade under the wrong name. Nothing may
    re-derive a palace label; call this.
    """
    return PALACE_NAMES[(menh_branch - branch) % 12]


ELEMENTS = ["Kim", "Mộc", "Thủy", "Hỏa", "Thổ"]

# Element of each of the 60 can-chi pairs (nạp âm), indexed by pair number (0..29). Used to read the
# Ngũ Hành Cục off the Mệnh palace's can-chi.
_NAP_AM = [
    "Kim", "Hỏa", "Mộc", "Thổ", "Kim", "Hỏa", "Thủy", "Thổ", "Kim", "Mộc",
    "Thủy", "Thổ", "Hỏa", "Mộc", "Thủy", "Kim", "Hỏa", "Mộc", "Thổ", "Kim",
    "Hỏa", "Thủy", "Thổ", "Kim", "Mộc", "Thủy", "Thổ", "Mộc", "Thủy", "Thủy",
]

_CUC_BY_ELEMENT = {"Thủy": 2, "Mộc": 3, "Kim": 4, "Thổ": 5, "Hỏa": 6}
_CUC_NAME = {2: "Thủy Nhị Cục", 3: "Mộc Tam Cục", 4: "Kim Tứ Cục", 5: "Thổ Ngũ Cục", 6: "Hỏa Lục Cục"}

# --- Bát Tự (Four Pillars) element vocabulary ---------------------------------------------------
#
# The ngũ hành balance a reader actually recognises is the one from their **bát tự** (Tứ Trụ: the
# can-chi of year, month, day and hour), not a tally of the fourteen chính tinh — those always sum to
# the same five numbers on every chart (Thủy 5, Thổ 3, Kim/Mộc/Hỏa 2), so the old "star nature" table
# reported "nhiều Thủy" for literally everyone. This is what that bug was.

# Ngũ hành of each can (Thiên Can) and the principal khí of each chi (Địa Chi).
_CAN_ELEMENT = ["Mộc", "Mộc", "Hỏa", "Hỏa", "Thổ", "Thổ", "Kim", "Kim", "Thủy", "Thủy"]
_CHI_ELEMENT = ["Thủy", "Thổ", "Mộc", "Mộc", "Thổ", "Hỏa", "Hỏa", "Thổ", "Kim", "Kim", "Thổ", "Thủy"]

# Tàng Can — the hidden stems inside each chi (principal first). The ngũ hành tally counts these so a
# chi contributes all the elements it truly carries: e.g. Tỵ hides Bính (Hỏa), Mậu (Thổ), Canh (Kim).
_TANG_CAN = {
    0: [9], 1: [5, 9, 7], 2: [0, 2, 4], 3: [1], 4: [4, 1, 9], 5: [2, 4, 6],
    6: [3, 5], 7: [5, 3, 1], 8: [6, 8, 4], 9: [7], 10: [4, 7, 3], 11: [8, 0],
}

# Nạp âm poetic name of each of the 60 can-chi (indexed by pair number 0..29) — the "bản mệnh".
_NAP_AM_NAME = [
    "Hải Trung Kim", "Lư Trung Hỏa", "Đại Lâm Mộc", "Lộ Bàng Thổ", "Kiếm Phong Kim",
    "Sơn Đầu Hỏa", "Giản Hạ Thủy", "Thành Đầu Thổ", "Bạch Lạp Kim", "Dương Liễu Mộc",
    "Tuyền Trung Thủy", "Ốc Thượng Thổ", "Tích Lịch Hỏa", "Tùng Bách Mộc", "Trường Lưu Thủy",
    "Sa Trung Kim", "Sơn Hạ Hỏa", "Bình Địa Mộc", "Bích Thượng Thổ", "Kim Bạch Kim",
    "Phú Đăng Hỏa", "Thiên Hà Thủy", "Đại Trạch Thổ", "Thoa Xuyến Kim", "Tang Đố Mộc",
    "Đại Khê Thủy", "Sa Trung Thổ", "Thiên Thượng Hỏa", "Thạch Lựu Mộc", "Đại Hải Thủy",
]

# The twelve sectional solar terms (tiết) that begin the bát tự months, and the branch each starts.
# Lập Xuân at 315° opens tháng Dần; every 30° of the Sun's longitude thereafter opens the next branch.

# The fourteen major stars and their five-element nature (for the balance tally).
_STAR_ELEMENT = {
    "Tử Vi": "Thổ",
    "Thiên Cơ": "Mộc",
    "Thái Dương": "Hỏa",
    "Vũ Khúc": "Kim",
    "Thiên Đồng": "Thủy",
    "Liêm Trinh": "Hỏa",
    "Thiên Phủ": "Thổ",
    "Thái Âm": "Thủy",
    "Tham Lang": "Mộc",
    "Cự Môn": "Thủy",
    "Thiên Tướng": "Thủy",
    "Thiên Lương": "Thổ",
    "Thất Sát": "Kim",
    "Phá Quân": "Thủy",
}

# One-line personality seed per major star, shown next to the Mệnh stars so a reader recognises the
# chart at a glance. Deliberately terse; the model expands on these.
_STAR_TRAIT = {
    "Tử Vi": "uy nghi, lãnh đạo, muốn được tôn trọng",
    "Thiên Cơ": "mưu trí, linh hoạt, hay suy tính",
    "Thái Dương": "hào phóng, quang minh, thích giúp người",
    "Vũ Khúc": "quyết đoán, giỏi tiền tài, cương trực",
    "Thiên Đồng": "ôn hòa, lạc quan, hưởng thụ",
    "Liêm Trinh": "nguyên tắc, đào hoa, nhiều đam mê",
    "Thiên Phủ": "ổn định, bao dung, biết quản lý",
    "Thái Âm": "dịu dàng, tình cảm, giàu trực giác",
    "Tham Lang": "đa tài, ham muốn, giao thiệp rộng",
    "Cự Môn": "khẩu tài, hoài nghi, giỏi phân tích",
    "Thiên Tướng": "trung hậu, chỉn chu, trọng lễ nghĩa",
    "Thiên Lương": "che chở, chính trực, có phúc ấm",
    "Thất Sát": "mạnh mẽ, độc lập, dám xông pha",
    "Phá Quân": "phá cách, đổi mới, thích tự do",
}

# Tứ Hóa: which star each year-stem turns into Lộc / Quyền / Khoa / Kỵ.
#
# **Seven of the ten stems are identical in every transmitted table. Mậu, Canh and Nhâm are not** —
# they are the three the schools have argued over for centuries, and in all three the disagreement is
# about **Hóa Khoa**. (Canh's Hóa Kỵ moves too in some columns — the Bắc phái gives it Thiên Tướng —
# but not in the one disclosed below, which differs from this table on Khoa alone.) That is not a
# detail: a Khoa landing in a different palace moves the "được nâng đỡ / có danh" reading wholesale,
# and a Khoa that lands *with* the same stem's Kỵ changes which two hóa share one palace — a fact to
# be stated, never a licence to write "Khoa giải Kỵ" (that needs a named rule; there is none).
#
# This engine casts under the **Trung Châu — Vương Đình Chi** column, and it must be that column in
# *all three* rows or it is nobody's table. It previously was not: Mậu (Thái Dương Khoa) and Canh
# (Thiên Phủ Khoa) followed Vương Đình Chi while Nhâm carried **Tả Phụ** Khoa from the Tử Vi Đẩu Số
# Toàn Tập / Bắc phái column — a hybrid that no source teaches, declared as "trung_chau" and silently
# contradicting the engine's own Mậu and Canh rows. Nhâm now reads Thiên Phủ, which is what the
# Toàn Thư, the Mân phái and Vương Đình Chi all give, and what Vietnamese chart sites cast today.
#
# The rejected column is kept in :data:`_TU_HOA_ALT` and *disclosed on the chart* rather than
# discarded (see :func:`_hoa_variance`): a reader whose teacher uses Tả Phụ must be able to see, in
# the reading itself, that this one placement is a school choice and exactly what it would change.
_TU_HOA = {
    0: ("Liêm Trinh", "Phá Quân", "Vũ Khúc", "Thái Dương"),
    1: ("Thiên Cơ", "Thiên Lương", "Tử Vi", "Thái Âm"),
    2: ("Thiên Đồng", "Thiên Cơ", "Văn Xương", "Liêm Trinh"),
    3: ("Thái Âm", "Thiên Đồng", "Thiên Cơ", "Cự Môn"),
    4: ("Tham Lang", "Thái Âm", "Thái Dương", "Thiên Cơ"),
    5: ("Vũ Khúc", "Tham Lang", "Thiên Lương", "Văn Khúc"),
    6: ("Thái Dương", "Vũ Khúc", "Thiên Phủ", "Thiên Đồng"),
    7: ("Cự Môn", "Thái Dương", "Văn Khúc", "Văn Xương"),
    8: ("Thiên Lương", "Tử Vi", "Thiên Phủ", "Vũ Khúc"),
    9: ("Phá Quân", "Cự Môn", "Thái Âm", "Tham Lang"),
}

# The contested rows of the other main column — Tử Vi Đẩu Số Toàn Tập / Lục Bân Triệu / Khâm Thiên
# môn, which the Vietnamese Bắc phái chi lưu follow too. Only these three stems differ from
# :data:`_TU_HOA`; the other seven are word-for-word identical, which is why a variance note can only
# ever appear for Mậu, Canh or Nhâm.
_TU_HOA_ALT = {
    4: ("Tham Lang", "Thái Âm", "Hữu Bật", "Thiên Cơ"),      # Mậu: Khoa Hữu Bật, not Thái Dương
    6: ("Thái Dương", "Vũ Khúc", "Thái Âm", "Thiên Đồng"),   # Canh: Khoa Thái Âm, not Thiên Phủ
    8: ("Thiên Lương", "Tử Vi", "Tả Phụ", "Vũ Khúc"),        # Nhâm: Khoa Tả Phụ, not Thiên Phủ
}

TU_HOA_TABLE_ID = "ZHONGZHOU_WANG_TINGZHI_v1.0"
TU_HOA_TABLE_NAME = "Trung Châu — Vương Đình Chi"
TU_HOA_ALT_TABLE_ID = "TOAN_TAP_BAC_PHAI_v1.0"
TU_HOA_ALT_TABLE_NAME = "Tử Vi Đẩu Số Toàn Tập / Bắc phái"

_HOA_LABEL = ("Hóa Lộc", "Hóa Quyền", "Hóa Khoa", "Hóa Kỵ")

# Lộc Tồn position by year stem; Kình Dương = +1, Đà La = -1.
_LOC_TON = {0: 2, 1: 3, 2: 5, 3: 6, 4: 5, 5: 6, 6: 8, 7: 9, 8: 11, 9: 0}

# Thiên Khôi / Thiên Việt by year stem.
_KHOI_VIET = {
    0: (1, 7), 4: (1, 7), 6: (1, 7),
    1: (0, 8), 5: (0, 8),
    2: (11, 9), 3: (11, 9),
    7: (6, 2),
    8: (3, 5), 9: (3, 5),
}

# Hỏa Tinh / Linh Tinh khởi points by the year branch's tam hợp. From these two starting branches the
# pair is counted by the birth-hour branch, and **the direction depends on the person, not just the
# star**: for Dương Nam / Âm Nữ, Hỏa counts thuận and Linh nghịch; for Âm Nam / Dương Nữ both reverse
# (Hỏa nghịch, Linh thuận) — the same life direction that already governs vòng Tràng Sinh, vòng Bác
# Sĩ and the đại vận. This module used to hard-code "Hỏa thuận, Linh nghịch" for everybody, which is
# right for half of all charts and silently wrong for the other half; the reference chart it was
# checked against (Đinh Mão, giờ Tỵ, âm nữ) is an Âm Nữ, so it could never expose the missing case.
# Keyed by year branch.
_HOA_LINH_START = {}
for _chi in (8, 0, 4):   # Thân · Tý · Thìn
    _HOA_LINH_START[_chi] = (2, 10)   # Hỏa Dần, Linh Tuất
for _chi in (2, 6, 10):  # Dần · Ngọ · Tuất
    _HOA_LINH_START[_chi] = (1, 3)    # Hỏa Sửu, Linh Mão
for _chi in (5, 9, 1):   # Tỵ · Dậu · Sửu
    _HOA_LINH_START[_chi] = (3, 10)   # Hỏa Mão, Linh Tuất
for _chi in (11, 3, 7):  # Hợi · Mão · Mùi
    _HOA_LINH_START[_chi] = (9, 10)   # Hỏa Dậu, Linh Tuất

# Thiên Mã always sits on a tứ-Sinh branch (Dần/Thân/Tỵ/Hợi), fixed by the year branch's tam hợp.
_THIEN_MA = {0: 2, 2: 8, 1: 11, 3: 5}  # keyed by (year branch % 4)

# --- Độ sáng (star brightness) --------------------------------------------------------------------
#
# The fourteen chính tinh each shine at one of five grades in each of the twelve branches: Miếu (M) >
# Vượng (V) > Đắc (Đ) > Bình hòa (B) > Hãm (H). Each string is indexed by branch Tý..Hợi.
#
# **This table is pinned to one named source and is not a blend.** It is the Vietnamese column as
# given by **Vân Đằng Thái Thứ Lang** in *Tử Vi Đẩu Số Tân Biên*, declared as ruleset
# ``VI_THAI_THU_LANG_v1.0`` (:data:`BRIGHTNESS_TABLE_ID`). It used to be called "bảng độ sáng phổ
# thông Việt Nam", and *that name was the defect*: it names no author and no book, so no cell could
# be checked against anything, and cells drifted in from the Chinese/Trung Châu column one at a time
# with nothing to catch them.
#
# **The Nhật–Nguyệt row at Sửu is the case that proved it.** An earlier revision reasoned from
# doctrine rather than from the source — the Sun and Moon must be *opposite* on the Sửu/Mùi axis, so
# at Sửu (deep night) Thái Âm is Miếu and Thái Dương Hãm — and wrote that pair in. That pair is the
# **Trung Châu** reading, not Thái Thứ Lang's. The file then declared the Vietnamese table while
# carrying three Chinese cells (Thái Dương Sửu, Thái Âm Sửu, Thái Âm Tý) next to genuinely Vietnamese
# ones (Thiên Cơ Mão = Miếu, Thiên Đồng Hợi = Đắc): internally inconsistent, and impossible for a
# reader to reproduce from any one book. Thái Thứ Lang gives Nhật and Nguyệt **both Đắc at Sửu and
# Mùi** — they sit together on that axis (Nhật Nguyệt đồng cung) — with Thái Âm **Vượng at Tý** and
# **Miếu at Hợi**. Those are the values below.
#
# **Never patch in a cell from another school again.** A grade decides a reading, so one borrowed
# cell silently rewrites the chart while the declared table still says otherwise. A Trung Châu grade
# belongs in a *complete* second preset with its own ruleset id, never in this one: today
# :data:`BRIGHTNESS_ALT_TABLE_ID` names that column for *comparison only* — its cells are disclosed
# per chart and are never read from.
_BR_WORD = {"M": "Miếu", "V": "Vượng", "Đ": "Đắc", "B": "Bình", "H": "Hãm"}

#: The five valid grade codes, brightest first. Anything outside this set is a broken table.
BRIGHTNESS_GRADES = ("M", "V", "Đ", "B", "H")

_BRIGHTNESS = {
    #                Tý Sửu Dần Mão Thìn Tỵ Ngọ Mùi Thân Dậu Tuất Hợi
    "Tử Vi":        "V M M V V V M M V V Đ V".split(),
    "Thiên Cơ":     "M H V M Đ B M H V M Đ B".split(),
    "Thái Dương":   "H Đ V M V V M Đ Đ H H H".split(),
    "Vũ Khúc":      "V M Đ H M B V M Đ H M B".split(),
    "Thiên Đồng":   "V H H M B M H H V V B Đ".split(),
    "Liêm Trinh":   "B V M H V H B V V H V H".split(),
    "Thiên Phủ":    "M M Đ M V Đ V M Đ M M V".split(),
    "Thái Âm":      "V Đ H H H H H Đ V V V M".split(),
    "Tham Lang":    "V M Đ H M H V M Đ H M H".split(),
    "Cự Môn":       "V H M M H Đ V H M M H Đ".split(),
    "Thiên Tướng":  "M M M H V Đ M M M H V Đ".split(),
    "Thiên Lương":  "M V M M M H M V H Đ M H".split(),
    "Thất Sát":     "M M M H M Đ M M M H M Đ".split(),
    "Phá Quân":     "M V Đ H V B M V Đ H Đ B".split(),
}

#: The cells this table is *pinned* on — the ones a future edit must not quietly move back to the
#: Trung Châu column. ``check_fate_reader.py`` asserts every one of them, so the drift that produced
#: this file's mixed Nhật–Nguyệt row cannot recur silently. Keyed (star, branch) → grade code.
BRIGHTNESS_ANCHORS: dict[tuple[str, int], str] = {
    ("Thái Dương", 1): "Đ",   # Sửu — Đắc (TTL), NOT Hãm (Trung Châu)
    ("Thái Dương", 7): "Đ",   # Mùi — Đắc
    ("Thái Âm", 1): "Đ",      # Sửu — Đắc (TTL), NOT Miếu (Trung Châu)
    ("Thái Âm", 7): "Đ",      # Mùi — Đắc
    ("Thái Âm", 0): "V",      # Tý — Vượng (TTL), NOT Miếu (Trung Châu)
    ("Thái Âm", 11): "M",     # Hợi — Miếu (both schools agree)
    ("Thiên Cơ", 3): "M",     # Mão — Miếu (TTL), Vượng in Trung Châu
    ("Thiên Đồng", 11): "Đ",  # Hợi — Đắc (TTL), Miếu in Trung Châu
}


def brightness_table() -> dict[str, tuple[str, ...]]:
    """The whole 14 × 12 độ-sáng table as grade codes, for validation and export.

    Returned as tuples so a caller cannot mutate the engine's table by accident.
    """
    return {star: tuple(codes) for star, codes in _BRIGHTNESS.items()}


def _brightness(name: str, branch: int) -> str:
    """Full độ-sáng word for a chính tinh at a branch, or '' for stars with no brightness grade.

    There is **no fallback**: a chính tinh's grade comes from :data:`_BRIGHTNESS` — the one pinned
    table — or the star is not one that carries a grade. No other school's table is ever consulted.
    """
    code = _BRIGHTNESS.get(name)
    return _BR_WORD[code[branch]] if code else ""


# The engine reads độ sáng from **one** table and tứ hóa from **another**, and that combination is a
# deliberate, named hybrid rather than "the Vietnamese ruleset". Both halves are now pinned to a
# specific author and work, because a table named only by nationality ("bảng phổ thông Việt Nam",
# "bảng Trung Hoa") is not reproducible — Vietnam and China each have several, and that vagueness is
# precisely what let three Trung Châu cells sit inside the Vietnamese brightness table unnoticed.
#
# ``_BRIGHTNESS_ALT_CELLS`` is a **comparison column, never a source**. The engine never reads a
# grade from it; it exists so a chart can *say* where the other school disagrees, the same way the
# contested Nhâm Khoa stem is disclosed. Keyed (star, branch) → the Trung Châu grade.
BRIGHTNESS_TABLE_ID = "VI_THAI_THU_LANG_v1.0"
BRIGHTNESS_TABLE_NAME = "Độ sáng Việt Nam — Vân Đằng Thái Thứ Lang (Tử Vi Đẩu Số Tân Biên)"
BRIGHTNESS_TABLE_SOURCE = {
    "rulesetId": BRIGHTNESS_TABLE_ID,
    "work": "Tử Vi Đẩu Số Tân Biên",
    "author": "Vân Đằng Thái Thứ Lang",
    "family": "Việt Nam",
    # Author and work are pinned; the printed edition and page range are not yet verified against a
    # physical copy. Stated rather than invented — a fabricated page number is worse than a declared
    # gap, because it looks checkable and is not.
    "edition": None,
    "editionStatus": (
        "đã khóa theo tác giả và tác phẩm; CHƯA đối chiếu tới một ấn bản in và số trang cụ thể"
    ),
    "fallback": "none",
    "coverage": "đủ 14 chính tinh × 12 địa chi (14×12 = 168 ô, không ô nào để trống)",
}
BRIGHTNESS_ALT_TABLE_ID = "ZHONGZHOU_WANG_TINGZHI_v1.0"
BRIGHTNESS_ALT_TABLE_NAME = "Trung Châu — Vương Đình Chi"
_BRIGHTNESS_ALT_CELLS: dict[tuple[str, int], str] = {
    ("Thiên Cơ", 3): "V",     # Mão: Miếu ở bảng TTL, Vượng ở Trung Châu
    ("Thiên Cơ", 9): "V",     # Dậu: đối xứng với Mão
    ("Thiên Đồng", 11): "M",  # Hợi: Đắc ở bảng TTL, Miếu ở Trung Châu
    # The three cells that had actually leaked into this table. They are now disclosed as the school
    # difference they always were, instead of being silently used as if they were Vietnamese.
    ("Thái Dương", 1): "H",   # Sửu: Đắc ở bảng TTL, Hãm ở Trung Châu
    ("Thái Âm", 1): "M",      # Sửu: Đắc ở bảng TTL, Miếu ở Trung Châu
    ("Thái Âm", 0): "M",      # Tý: Vượng ở bảng TTL, Miếu ở Trung Châu
}


def brightness_variance(ordered: list[Palace]) -> list[dict]:
    """Chính tinh on *this* chart whose độ sáng is a school choice, with both grades named."""
    out: list[dict] = []
    for palace in ordered:
        for star in palace.stars:
            if star.get("kind") != "chính":
                continue
            alt = _BRIGHTNESS_ALT_CELLS.get((star["name"], palace.branch))
            if not alt:
                continue
            out.append(
                {
                    "star": star["name"],
                    "palace": palace.name,
                    "branchName": CHI[palace.branch],
                    "branch": palace.branch,
                    "grade": _brightness(star["name"], palace.branch),
                    "table": BRIGHTNESS_TABLE_ID,
                    "tableName": BRIGHTNESS_TABLE_NAME,
                    "altGrade": _BR_WORD[alt],
                    "altTable": BRIGHTNESS_ALT_TABLE_ID,
                    "altTableName": BRIGHTNESS_ALT_TABLE_NAME,
                }
            )
    return out


# --- Độ sáng của phụ tinh (auxiliary positional strength) -----------------------------------------
#
# A **second, separate** table, and every part of that sentence is load-bearing.
#
# ``_BRIGHTNESS`` above covers the fourteen chính tinh and says, in terms, that there is no fallback:
# :func:`_brightness` returns ``""`` for anything not in it. That was correct and it was also the
# whole of a real gap. ``docs/aux_star_semantic_provenance_audit.md`` §5.1 and
# ``docs/publication_policy_audit.md`` §6 both landed on the same finding, and it is the opposite of
# the intuitive one:
#
#     Classical doctrine reads Kình Dương, Đà La, Hỏa Tinh and Linh Tinh **very differently by
#     position**. Because the engine had no cell to condition on, :mod:`fate_reader.aux_stars`
#     printed one global meaning — so the ``favourable`` half of four sát tinh was being published
#     **unconditionally** for a proposition doctrine only grants **conditionally**.
#
# That is an over-claim, not an under-claim, and this table is what removes it. It is deliberately
# **not** merged into ``_BRIGHTNESS``: that table is pinned to one author and one work and covers
# 14×12 with no empty cell, and diluting it with a product-chosen auxiliary table would quietly
# downgrade the provenance of the chính tinh grades too. Two tables, two ids, two review statuses.
#
# **Only four stars are in it, and that is the finding rather than a shortfall.** The audit in
# :mod:`fate_reader.aux_star_positional` classifies all ninety: four have a table stable enough to
# adopt, eight have real doctrine that the sources disagree about, and seventy-eight have no
# positional-strength doctrine at all. Adding a fifth star here without moving it through that audit
# is how a product guess becomes indistinguishable from doctrine.
#
# **A grade is not a verdict.** Miếu is not "good" and Hãm is not "bad" — they say how *easily and
# how cleanly* the star's own tendency comes out, which is exactly what ``PR_BRIGHTNESS_*`` already
# says for the chính tinh. :mod:`fate_reader.aux_stars` conditions the ``favourable`` / ``difficult``
# halves on the band and leaves ``core`` — the star's base meaning — untouched.

#: Product-chosen, so it carries its own id and an honest review status. It is **never** ``LOCKED``.
AUX_BRIGHTNESS_TABLE_ID = "FR_AUX_POSITIONAL_STRENGTH_v1.0"
AUX_BRIGHTNESS_TABLE_NAME = "Độ sáng phụ tinh (tứ sát) — bảng do sản phẩm chọn"
AUX_BRIGHTNESS_TABLE_SOURCE = {
    "rulesetId": AUX_BRIGHTNESS_TABLE_ID,
    "family": "Việt Nam",
    "author": None,
    "work": None,
    "editionStatus": (
        "bảng do sản phẩm chọn từ chỗ các nguồn Việt ngữ đồng thuận; CHƯA khóa được tác giả, ấn bản "
        "hay số trang cho bất kỳ ô nào"
    ),
    "reviewStatus": "SOURCE_PENDING",
    "fallback": "none",
    "coverage": (
        "4 sao × chỉ những địa chi sao đó thực sự an tới; Kình Dương và Đà La phủ kín 8/8 ô, "
        "Hỏa Tinh và Linh Tinh phủ kín 12/12 ô"
    ),
    "basis": (
        "Kình Dương và Đà La: tứ mộ (Thìn Tuất Sửu Mùi) sáng, tứ chính/tứ sinh hãm — đây là chỗ các "
        "nguồn Việt ngữ nói giống nhau. Hỏa Tinh và Linh Tinh: phân theo tam hợp cục của địa chi — "
        "hỏa cục (Dần Ngọ Tuất) miếu, mộc cục (Hợi Mão Mùi) đắc vì mộc sinh hỏa, kim cục "
        "(Tỵ Dậu Sửu) bình, thủy cục (Thân Tý Thìn) hãm vì thủy khắc hỏa"
    ),
}

#: ``(star, branch) → grade code``. Codes are :data:`BRIGHTNESS_GRADES`, the same five the chính tinh
#: table uses, so nothing downstream needs a second vocabulary.
_AUX_BRIGHTNESS: dict[tuple[str, int], str] = {}


def _fill_aux(star: str, grades: dict[str, tuple[str, ...]]) -> None:
    for code, branch_names in grades.items():
        for branch_name in branch_names:
            _AUX_BRIGHTNESS[(star, CHI.index(branch_name))] = code


# Kình Dương only ever lands on eight branches (Lộc Tồn + 1, and Lộc Tồn never sits at tứ mộ), and
# Đà La on the complementary eight (Lộc Tồn − 1). The classical split partitions both reachable sets
# **exactly**, with no cell left over and none invented — which is why these two are the strongest
# adoption case of the four. :func:`fate_reader.aux_star_positional.selftest` proves the coverage
# against the engine rather than against this comment.
_fill_aux("Kình Dương", {"M": ("Sửu", "Thìn", "Mùi", "Tuất"),
                         "H": ("Tý", "Mão", "Ngọ", "Dậu")})
_fill_aux("Đà La", {"M": ("Sửu", "Thìn", "Mùi", "Tuất"),
                    "H": ("Dần", "Tỵ", "Thân", "Hợi")})
# Hỏa Tinh and Linh Tinh reach all twelve, and are graded by the branch's tam hợp cục against their
# own element (hỏa). The two ends — hỏa cục miếu, thủy cục hãm — are agreed everywhere; the two
# middle bands are where the schools differ, and that difference is disclosed below rather than
# resolved silently.
for _fire_star in ("Hỏa Tinh", "Linh Tinh"):
    _fill_aux(_fire_star, {"M": ("Dần", "Ngọ", "Tuất"),
                           "Đ": ("Hợi", "Mão", "Mùi"),
                           "B": ("Tỵ", "Dậu", "Sửu"),
                           "H": ("Thân", "Tý", "Thìn")})
del _fire_star

#: The comparison column — **shown, never read**, exactly like :data:`_BRIGHTNESS_ALT_CELLS`. These
#: are the cells a reader would find graded differently in another common Vietnamese reading.
AUX_BRIGHTNESS_ALT_TABLE_ID = "FR_AUX_POSITIONAL_STRENGTH_ALT_v1.0"
AUX_BRIGHTNESS_ALT_TABLE_NAME = "Cách đọc khác (đối chiếu, không dùng)"
_AUX_BRIGHTNESS_ALT_CELLS: dict[tuple[str, int], str] = {}
for _alt_star in ("Kình Dương", "Đà La"):
    for _alt_branch in ("Sửu", "Thìn", "Mùi", "Tuất"):
        # Several readings say đắc địa rather than miếu at tứ mộ. Same direction, one grade apart.
        _AUX_BRIGHTNESS_ALT_CELLS[(_alt_star, CHI.index(_alt_branch))] = "Đ"
for _alt_star in ("Hỏa Tinh", "Linh Tinh"):
    for _alt_branch in ("Tỵ", "Dậu", "Sửu", "Hợi", "Mão", "Mùi"):
        # The two middle cục are given as vượng in readings that grade hỏa/linh on four bands only.
        _AUX_BRIGHTNESS_ALT_CELLS[(_alt_star, CHI.index(_alt_branch))] = "V"
del _alt_star, _alt_branch

#: The stars this table grades, in board order. Read by the audit and by the check tool, so nobody
#: has to infer the adopted set by scanning the cells.
AUX_BRIGHTNESS_STARS: tuple[str, ...] = ("Kình Dương", "Đà La", "Hỏa Tinh", "Linh Tinh")


# --- The second adopted table: Vân Đằng Thái Thứ Lang, for six more phụ tinh ------------------------
#
# ``FR_AUX_POSITIONAL_STRENGTH_v1.0`` above is **product-chosen**: it was assembled from where the
# Vietnamese sources agree, and says so by carrying ``SOURCE_PENDING`` and no author. That was the
# right thing to ship for the four sát tinh and it is the wrong shape to extend, because extending
# a table nobody wrote means every new cell is a fresh product decision.
#
# So the eight stars that were withheld as ``CONTESTED`` are resolved a different way: by naming one
# tradition and reading **its** answer, cell for cell, including where that answer is "this star has
# no positional grade at all". The tradition chosen is the one this engine already uses for the
# fourteen chính tinh — Vân Đằng Thái Thứ Lang, *Tử Vi Đẩu Số Tân Biên* (``VI_THAI_THU_LANG_v1.0``) —
# so the product now grades chính tinh and phụ tinh out of the **same** work instead of two.
#
# Why that resolves what a per-cell vote could not: the disagreements recorded against these stars
# were mostly not disagreements at all.
#
#   * *Thiên Hình "Dần Mão Dậu Tuất" versus "Dần Mão Thân Dậu"* was **two stars' tables conflated**.
#     TTL gives Hình đắc at Dần, Thân, Mão, Dậu (§3.31) and Diêu at Dần, Mão, Dậu, Tuất (§3.32) —
#     the two lists that had been reported as one star's contested cells are simply Hình's and
#     Diêu's, and the answer to "do they share a table" is no.
#   * *Không/Kiếp "Tỵ Hợi" versus "Dần Thân Tỵ Hợi"* — TTL writes the pair as one entry (§3.21) with
#     one list, all four tứ sinh. Same table for both stars; the two-branch version is not his.
#   * *Xương/Khúc "shared table" versus "each by its own ngũ hành"* — TTL writes them as one entry
#     (§3.17) with one six-branch list. The kim-cục table for Xương alone belongs to another school.
#   * *Tả/Hữu* — TTL's entry (§3.19) has **no positional grades whatsoever**; their strength is
#     stated purely relationally ("gặp nhiều sao tốt đẹp: làm cho tốt đẹp thêm"). That is an answer,
#     and the honest way to record it is ``NOT_APPLICABLE``, not a borrowed table.
#
# **TTL grades phụ tinh on two bands, not five.** Every entry in §3 is written "Đắc địa: <branches>"
# followed by "Hãm địa: <what it does then>". He names the đắc branches and leaves hãm as the
# complement rather than enumerating it — so a two-band table is *his* shape, and inventing Miếu,
# Vượng or Bình cells for these stars would be adding precision he did not write. Đắc maps to the
# engine's ``STRONG`` band and Hãm to ``WEAK``, which is exactly the pair
# :mod:`fate_reader.aux_stars` already conditions on.

AUX_BRIGHTNESS_TTL_TABLE_ID = "VI_THAI_THU_LANG_AUX_v1.0"
AUX_BRIGHTNESS_TTL_TABLE_NAME = (
    "Độ sáng phụ tinh — Vân Đằng Thái Thứ Lang (Tử Vi Đẩu Số Tân Biên, §3 Đặc tính các sao)")
AUX_BRIGHTNESS_TTL_TABLE_SOURCE = {
    "rulesetId": AUX_BRIGHTNESS_TTL_TABLE_ID,
    "workId": "WORK_THAI_THU_LANG_TVDSTB",
    "work": "Tử Vi Đẩu Số Tân Biên",
    "author": "Vân Đằng Thái Thứ Lang",
    "family": "Việt Nam",
    "edition": None,
    # Author, work and *section* are locked — the entries were read verbatim. The printed edition
    # and page range are not, for the same reason the chính tinh table says so: a page number quoted
    # without a copy in hand looks checkable and is not.
    "editionStatus": (
        "đã khóa theo tác giả, tác phẩm và số mục (§3.17 Xương/Khúc, §3.19 Tả/Hữu, §3.21 "
        "Kiếp/Không, §3.31 Thiên Hình, §3.32 Thiên Riêu); CHƯA đối chiếu tới một ấn bản in và số "
        "trang cụ thể"
    ),
    "reviewStatus": "PARTIALLY_VERIFIED",
    "fallback": "none",
    "scale": (
        "TTL chấm phụ tinh theo HAI bậc: nêu đích danh các cung đắc địa, còn lại là hãm địa. Bảng "
        "này giữ đúng hai bậc đó và KHÔNG dựng thêm Miếu/Vượng/Bình cho những sao ông không chấm"
    ),
    "coverage": "6 sao × đủ 12 địa chi (cả sáu sao đều an tới cả mười hai cung)",
    "basis": (
        "Địa Không và Địa Kiếp chung một mục, đắc địa ở tứ sinh (Dần, Thân, Tỵ, Hợi). Văn Xương và "
        "Văn Khúc chung một mục, đắc địa ở Thìn, Tuất, Sửu, Mùi, Tỵ, Hợi. Thiên Hình đắc địa ở Dần, "
        "Thân, Mão, Dậu. Thiên Riêu đắc địa ở Dần, Mão, Dậu, Tuất — bảng riêng, không dùng chung "
        "với Thiên Hình. Tả Phụ và Hữu Bật KHÔNG được chấm theo địa chi trong tác phẩm này"
    ),
}

#: ``star → the id of the table that graded it``. Two authorities now grade phụ tinh, and a cell is
#: only as good as the table it came from — so nothing downstream has to guess which one it is
#: reading. The four sát tinh keep the product-chosen table by an explicit product decision.
AUX_BRIGHTNESS_TABLE_FOR_STAR: dict[str, str] = {
    star: AUX_BRIGHTNESS_TABLE_ID for star in AUX_BRIGHTNESS_STARS}

#: TTL's đắc-địa branches, verbatim per entry. Everything else on the star's twelve is hãm, which is
#: the entry's own two-band shape rather than an inference the product added.
_TTL_AUX_DAC: dict[str, tuple[str, ...]] = {
    "Địa Không": ("Dần", "Thân", "Tỵ", "Hợi"),
    "Địa Kiếp": ("Dần", "Thân", "Tỵ", "Hợi"),
    "Văn Xương": ("Thìn", "Tuất", "Sửu", "Mùi", "Tỵ", "Hợi"),
    "Văn Khúc": ("Thìn", "Tuất", "Sửu", "Mùi", "Tỵ", "Hợi"),
    "Thiên Hình": ("Dần", "Thân", "Mão", "Dậu"),
    "Thiên Diêu": ("Dần", "Mão", "Dậu", "Tuất"),
}

for _ttl_star, _ttl_dac in _TTL_AUX_DAC.items():
    _fill_aux(_ttl_star, {"Đ": _ttl_dac,
                          "H": tuple(c for c in CHI if c not in _ttl_dac)})
    AUX_BRIGHTNESS_TABLE_FOR_STAR[_ttl_star] = AUX_BRIGHTNESS_TTL_TABLE_ID
del _ttl_star, _ttl_dac

AUX_BRIGHTNESS_STARS = AUX_BRIGHTNESS_STARS + tuple(_TTL_AUX_DAC)

#: Table id → its source record, so a caller holding a cell can name the authority behind it.
AUX_BRIGHTNESS_TABLES: dict[str, dict] = {
    AUX_BRIGHTNESS_TABLE_ID: AUX_BRIGHTNESS_TABLE_SOURCE,
    AUX_BRIGHTNESS_TTL_TABLE_ID: AUX_BRIGHTNESS_TTL_TABLE_SOURCE,
}
AUX_BRIGHTNESS_TABLE_NAMES: dict[str, str] = {
    AUX_BRIGHTNESS_TABLE_ID: AUX_BRIGHTNESS_TABLE_NAME,
    AUX_BRIGHTNESS_TTL_TABLE_ID: AUX_BRIGHTNESS_TTL_TABLE_NAME,
}


def aux_brightness_table_for(star: str) -> tuple[str, str]:
    """``(table id, table name)`` for the table that grades ``star``; ``("", "")`` when none does."""
    table_id = AUX_BRIGHTNESS_TABLE_FOR_STAR.get(star, "")
    return (table_id, AUX_BRIGHTNESS_TABLE_NAMES.get(table_id, "")) if table_id else ("", "")


# The comparison column for the six TTL stars — **shown, never read**, exactly like the four above.
# Each entry is a cell where another named reading disagrees with TTL, and every one of them is a
# cell TTL actually grades, so the column can never speak about a cell the product does not have.
#
# This is where the losing tables are kept. The rule was one tradition end to end, not a vote, so a
# reading that lost is disclosed rather than blended into the cells.
for _alt_star in ("Địa Không", "Địa Kiếp"):
    # The reading that gives Không/Kiếp đắc địa at Tỵ and Hợi only.
    for _alt_branch in ("Dần", "Thân"):
        _AUX_BRIGHTNESS_ALT_CELLS[(_alt_star, CHI.index(_alt_branch))] = "H"
# Văn Xương graded on kim cục (Tỵ, Dậu, Sửu sáng; Dần, Ngọ, Tuất hãm) — a Trung Châu-shaped table.
# Only the two cells where it actually contradicts TTL are listed; Tỵ, Sửu, Dần and Ngọ agree.
_AUX_BRIGHTNESS_ALT_CELLS[("Văn Xương", CHI.index("Dậu"))] = "Đ"
_AUX_BRIGHTNESS_ALT_CELLS[("Văn Xương", CHI.index("Tuất"))] = "H"
# Văn Khúc graded on thủy cục (Thân, Tý, Thìn) because Khúc is hành thủy. Thìn already agrees.
for _alt_branch in ("Thân", "Tý"):
    _AUX_BRIGHTNESS_ALT_CELLS[("Văn Khúc", CHI.index(_alt_branch))] = "Đ"
# Thiên Hình in the Trung Châu reading: Dần, Mão, Dậu, Tuất — Tuất instead of Thân.
_AUX_BRIGHTNESS_ALT_CELLS[("Thiên Hình", CHI.index("Thân"))] = "H"
_AUX_BRIGHTNESS_ALT_CELLS[("Thiên Hình", CHI.index("Tuất"))] = "Đ"
# Thiên Diêu in the reading that gives it Thiên Hình's list: Dần, Mão, Thân, Dậu.
_AUX_BRIGHTNESS_ALT_CELLS[("Thiên Diêu", CHI.index("Thân"))] = "Đ"
_AUX_BRIGHTNESS_ALT_CELLS[("Thiên Diêu", CHI.index("Tuất"))] = "H"
del _alt_star, _alt_branch


def aux_brightness_table() -> dict[str, dict[str, str]]:
    """The adopted table as ``{star: {branch name: grade word}}``. A copy; callers may not mutate."""
    out: dict[str, dict[str, str]] = {star: {} for star in AUX_BRIGHTNESS_STARS}
    for (star, branch), code in _AUX_BRIGHTNESS.items():
        out[star][CHI[branch]] = _BR_WORD[code]
    return out


def _aux_brightness(name: str, branch: int) -> str:
    """Full độ-sáng word for a phụ tinh at a branch, or ``''`` when this table does not grade it.

    ``''`` is the answer for eighty-six of the ninety auxiliary stars and it is a real answer, not a
    hole: :mod:`fate_reader.aux_star_positional` records, per star, whether the concept is contested
    or simply does not apply. There is **no fallback** here for the same reason there is none for the
    chính tinh — a guessed grade is indistinguishable from a doctrinal one once it is printed.
    """
    code = _AUX_BRIGHTNESS.get((name, branch))
    return _BR_WORD[code] if code else ""


def aux_brightness_variance(ordered: list[Palace]) -> list[dict]:
    """Phụ tinh on *this* chart whose độ sáng another common reading grades differently."""
    out: list[dict] = []
    for palace in ordered:
        for star in palace.stars:
            if star.get("kind") == "chính":
                continue
            alt = _AUX_BRIGHTNESS_ALT_CELLS.get((star["name"], palace.branch))
            if not alt:
                continue
            table_id, table_name = aux_brightness_table_for(star["name"])
            out.append(
                {
                    "star": star["name"],
                    "palace": palace.name,
                    "branchName": CHI[palace.branch],
                    "branch": palace.branch,
                    "grade": _aux_brightness(star["name"], palace.branch),
                    "table": table_id,
                    "tableName": table_name,
                    "altGrade": _BR_WORD[alt],
                    "altTable": AUX_BRIGHTNESS_ALT_TABLE_ID,
                    "altTableName": AUX_BRIGHTNESS_ALT_TABLE_NAME,
                }
            )
    return out


# --- Phụ tinh (minor / auxiliary stars) -----------------------------------------------------------
#
# The dozens of secondary stars a full chart carries. Each formula below is the classical rule,
# validated against tuvi.vn (an Đinh Mão / giờ Tỵ / âm nữ reference chart matches every placement).
# Keys are branch groups (tam hợp / mùa / can) → branch index.

# Đào Hoa, Hoa Cái, Kiếp Sát: by the year branch's tam hợp (four triads).
_TAM_HOP_DAO_HOA = {8: 9, 0: 9, 4: 9, 2: 3, 6: 3, 10: 3, 5: 6, 9: 6, 1: 6, 11: 0, 3: 0, 7: 0}
_TAM_HOP_HOA_CAI = {8: 4, 0: 4, 4: 4, 2: 10, 6: 10, 10: 10, 5: 1, 9: 1, 1: 1, 11: 7, 3: 7, 7: 7}
_TAM_HOP_KIEP_SAT = {8: 5, 0: 5, 4: 5, 2: 11, 6: 11, 10: 11, 5: 2, 9: 2, 1: 2, 11: 8, 3: 8, 7: 8}

# Cô Thần / Quả Tú: by the year branch's season (four seasonal triads).
_MUA_CO_THAN = {2: 5, 3: 5, 4: 5, 5: 8, 6: 8, 7: 8, 8: 11, 9: 11, 10: 11, 11: 2, 0: 2, 1: 2}
_MUA_QUA_TU = {2: 1, 3: 1, 4: 1, 5: 4, 6: 4, 7: 4, 8: 7, 9: 7, 10: 7, 11: 10, 0: 10, 1: 10}

# Phá Toái: by the year branch (Tý/Ngọ/Mão/Dậu → Tỵ; Dần/Thân/Tỵ/Hợi → Dậu; Thìn/Tuất/Sửu/Mùi → Sửu).
_PHA_TOAI = {0: 5, 6: 5, 3: 5, 9: 5, 2: 9, 8: 9, 5: 9, 11: 9, 4: 1, 10: 1, 1: 1, 7: 1}

# By the year stem (Giáp..Quý = 0..9).
_THIEN_TRU = {0: 5, 1: 6, 2: 0, 3: 5, 4: 6, 5: 8, 6: 2, 7: 6, 8: 9, 9: 10}
_THIEN_QUAN = {0: 7, 1: 4, 2: 5, 3: 2, 4: 3, 5: 9, 6: 11, 7: 9, 8: 10, 9: 6}
_THIEN_PHUC = {0: 9, 1: 8, 2: 0, 3: 11, 4: 3, 5: 2, 6: 6, 7: 5, 8: 6, 9: 5}
_LUU_HA = {0: 9, 1: 10, 2: 7, 3: 8, 4: 5, 5: 6, 6: 4, 7: 3, 8: 11, 9: 2}

# Lưu Văn Xương / Lưu Văn Khúc: annual văn tinh by the *viewing* year's stem (Giáp..Quý = 0..9).
_LUU_VAN_XUONG = {0: 5, 1: 6, 2: 8, 3: 9, 4: 8, 5: 9, 6: 11, 7: 0, 8: 2, 9: 3}
_LUU_VAN_KHUC = {0: 9, 1: 8, 2: 6, 3: 5, 4: 6, 5: 5, 6: 3, 7: 2, 8: 0, 9: 11}

# --- Sao chủ Mệnh / chủ Thân ------------------------------------------------------------------------
# Sao chủ Mệnh (命主) is keyed by the branch of the *Mệnh palace* (命宮地支), NOT the birth-year branch;
# sao chủ Thân (身主) is keyed by the birth-year branch (生年地支). Both tables below are indexed by a
# branch 0..11 (Tý..Hợi).
_MENH_CHU = {
    0: "Tham Lang", 1: "Cự Môn", 2: "Lộc Tồn", 3: "Văn Khúc", 4: "Liêm Trinh", 5: "Vũ Khúc",
    6: "Phá Quân", 7: "Vũ Khúc", 8: "Liêm Trinh", 9: "Văn Khúc", 10: "Lộc Tồn", 11: "Cự Môn",
}
# The classical 身主 table is symmetric across the six branch pairs that share a trine axis:
# Tý→Linh Tinh · Ngọ→Hỏa Tinh, then Sửu/Mùi→Thiên Tướng · Dần/Thân→Thiên Lương ·
# Mão/Dậu→Thiên Đồng · Thìn/Tuất→Văn Xương · Tỵ/Hợi→Thiên Cơ. The second half (Mùi..Hợi) must
# mirror the first (Sửu..Tỵ); earlier the four entries Mùi/Thân/Tuất/Hợi were scrambled, so e.g. a
# tuổi Thân (year branch Thân) got Văn Xương instead of the correct Thiên Lương.
_THAN_CHU = {
    0: "Linh Tinh", 1: "Thiên Tướng", 2: "Thiên Lương", 3: "Thiên Đồng", 4: "Văn Xương",
    5: "Thiên Cơ", 6: "Hỏa Tinh", 7: "Thiên Tướng", 8: "Thiên Lương", 9: "Thiên Đồng",
    10: "Văn Xương", 11: "Thiên Cơ",
}

# --- Cân lượng (bone weight) — the traditional Thiệu Tử "cân xương tính số" tables, in lượng --------
# Year weight by the 60 can-chi sexagenary index (0..59), month by lunar month (1..12), day by lunar
# day (1..30), hour by the birth-hour branch (Tý..Hợi). The total is expressed in lượng (1 lượng = 10
# chỉ). Cross-checked: Đinh Mão / tháng 4 / ngày 9 / giờ Tỵ → 0.7 + 0.9 + 0.8 + 1.6 = 4.0 lượng.
_WEIGHT_YEAR = [
    1.2, 0.9, 0.6, 0.7, 1.2, 0.5, 0.9, 0.8, 0.7, 0.8,
    1.5, 0.9, 1.6, 0.8, 0.8, 1.9, 1.2, 0.6, 0.8, 0.7,
    0.5, 1.5, 0.6, 1.6, 1.5, 0.7, 0.9, 1.2, 1.0, 0.7,
    1.5, 0.6, 0.5, 1.4, 1.4, 0.9, 0.7, 0.7, 0.9, 1.2,
    0.8, 0.7, 1.3, 0.5, 1.4, 0.5, 0.9, 1.7, 0.5, 0.7,
    1.2, 0.8, 0.8, 0.6, 1.9, 0.6, 0.8, 1.6, 1.0, 0.6,
]
_WEIGHT_MONTH = [0.6, 0.7, 1.8, 0.9, 0.5, 1.6, 0.9, 1.5, 1.8, 0.8, 0.9, 0.5]
_WEIGHT_DAY = [
    0.5, 1.0, 0.8, 1.5, 1.6, 1.5, 0.8, 1.6, 0.8, 1.6,
    0.9, 1.7, 0.8, 1.7, 1.0, 0.8, 0.9, 1.8, 0.5, 1.5,
    1.0, 0.9, 0.8, 0.9, 1.5, 1.8, 0.7, 0.8, 1.6, 0.6,
]
_WEIGHT_HOUR = [1.6, 0.6, 0.7, 1.0, 0.9, 1.6, 1.0, 0.8, 0.8, 0.9, 0.6, 0.6]


# Triệt Lộ Không Vong covers two branches, fixed by the year stem (paired stems share a value).
_TRIET = {
    0: (8, 9), 5: (8, 9),   # Giáp · Kỷ  → Thân · Dậu
    1: (6, 7), 6: (6, 7),   # Ất · Canh  → Ngọ · Mùi
    2: (4, 5), 7: (4, 5),   # Bính · Tân → Thìn · Tỵ
    3: (2, 3), 8: (2, 3),   # Đinh · Nhâm→ Dần · Mão
    4: (0, 1), 9: (0, 1),   # Mậu · Quý  → Tý · Sửu
}

# Vòng Tràng Sinh — twelve life-stage stars, starting from a branch fixed by the Cục and running in
# the life direction (thuận for dương nam / âm nữ, nghịch otherwise).
_TRANG_SINH = [
    "Trường Sinh", "Mộc Dục", "Quan Đới", "Lâm Quan", "Đế Vượng", "Suy",
    "Bệnh", "Tử", "Mộ", "Tuyệt", "Thai", "Dưỡng",
]
_TRANG_SINH_START = _foundation.TRANG_SINH_START  # Cục → chi khởi Trường Sinh; nguồn duy nhất.

# Vòng Thái Tuế — twelve stars starting on the year branch, always thuận.
_THAI_TUE = [
    "Thái Tuế", "Thiếu Dương", "Tang Môn", "Thiếu Âm", "Quan Phù", "Tử Phù",
    "Tuế Phá", "Long Đức", "Bạch Hổ", "Phúc Đức (TT)", "Điếu Khách", "Trực Phù",
]

# Vòng Bác Sĩ (Lộc Tồn) — twelve stars starting on Lộc Tồn. Its direction follows the life direction
# (Dương Nam / Âm Nữ thuận, Âm Nam / Dương Nữ nghịch) — the *same* rule as vòng Tràng Sinh and đại
# vận, not the year stem alone. (It previously keyed off the year stem's âm/dương, which put it out of
# step with Tràng Sinh: e.g. an âm-year female — Đinh Mão, nữ — got Bác Sĩ running nghịch while her
# Tràng Sinh ran thuận, an internal contradiction. For Đinh Mão / giờ Tỵ, nữ it must run thuận:
# Bác Sĩ Ngọ, Lực Sĩ Mùi, Thanh Long Thân, Tiểu Hao Dậu…)
_BAC_SI = [
    "Bác Sĩ", "Lực Sĩ", "Thanh Long", "Tiểu Hao", "Tướng Quân", "Tấu Thư",
    "Phi Liêm", "Hỷ Thần", "Bệnh Phù", "Đại Hao", "Phục Binh", "Quan Phủ",
]

HOUR_LABELS = [
    "Tý (23–1h)", "Sửu (1–3h)", "Dần (3–5h)", "Mão (5–7h)",
    "Thìn (7–9h)", "Tỵ (9–11h)", "Ngọ (11–13h)", "Mùi (13–15h)",
    "Thân (15–17h)", "Dậu (17–19h)", "Tuất (19–21h)", "Hợi (21–23h)",
]

# --- Ruleset identity & disclosures --------------------------------------------------------------
#
# Tử Vi Đẩu Số has no single universal "an sao" — schools disagree over the Tứ Hóa table, the
# leap-month method, the day boundary and the time basis, so a chart is only reproducible and
# trustworthy if it records *which* rules produced it (see fate_reader.md → "Ruleset & disclosures").
# This descriptor names, in one place, every versioned decision this engine actually makes today. It
# is stamped onto every chart (``Chart.to_dict()["ruleset"]``) and surfaced by ``/config`` so a saved
# chart stays reproducible and the UI can answer "vì sao an sao ở đây?". The values below describe the
# engine's *real* behaviour — do not change a formula without bumping ``version`` here.
#
# **The id is the synthesis ruleset's id, and that is deliberate.** An "an sao" version and an
# interpretation version that drift apart are two half-answers to "which rules produced this
# reading?", and a reader arguing about a sentence needs one string that fixes both. See
# :mod:`fate_reader.synthesis` for the module-by-module source table this id now stands for.
RULESET_ID = synthesis.RULESET_ID

RULESET = {
    "id": RULESET_ID,
    "version": synthesis.RULESET_VERSION,
    # §1 of the refactor: the preset is declared module by module, each with its own source and its
    # own authority level, instead of one prose sentence about "the Vietnamese ruleset". Read from
    # the synthesis module so there is exactly one declaration in the codebase.
    "modules": synthesis.MODULES,
    "synthesisPolicy": synthesis.MODULES["synthesis_policy"]["id"],
    "processingOrder": list(synthesis.PROCESSING_ORDER),
    "processingOrderAuthority": synthesis.PROCESSING_ORDER_AUTHORITY,
    "scalarPolicy": "RULE_0_NO_TU_VI_SCALARS",
    "noRuleBehaviour": synthesis.NO_SYNTHESIS_RULE,
    # Named for what it is. Calling this "phổ thông Việt Nam" implied one Vietnamese source end to
    # end, which it is not: the tứ hóa half is Trung Châu — Vương Đình Chi. A reader who is told
    # "Vietnamese ruleset" and then finds a Trung Châu tứ hóa cannot tell a school choice from a bug.
    "school": "Lai ghép CÓ CHỦ ĐÍCH: độ sáng Việt Nam (Thái Thứ Lang) + tứ hóa Trung Châu (Vương Đình Chi)",
    "sourceFamily": "hybrid (vi_thai_thu_lang + zhongzhou_wang_tingzhi)",
    # The độ sáng half is now pinned to an author and a work (see ``brightnessSource``); the rest of
    # the placements are still only cross-checked against tuvi.vn reference charts. Pinning the whole
    # engine to one printed edition with page-level provenance remains declared, outstanding work.
    "primaryEdition": None,
    "editionStatus": (
        "độ sáng: đã khóa theo Vân Đằng Thái Thứ Lang — Tử Vi Đẩu Số Tân Biên (chưa tới số trang); "
        "phần còn lại: đối chiếu tuvi.vn, chưa cố định theo một ấn bản in cụ thể"
    ),
    # Birth time is taken as the historical civil clock time; no true-solar-time correction is applied
    # and birthplace/longitude is not collected, so the hour branch is the civil hour's branch.
    "timeBasis": "civil",
    # The calendar day rolls at civil midnight; a birth at 23:00–23:59 is giờ Tý but stays on the
    # ending civil day (the "dạ/vãn Tý" convention), so its day/hour can-chi and day-based stars use
    # that day. The 23:00 boundary (early-Tý → next day) is a known alternative that would change the
    # day can-chi and every day-stem/branch star; it is not applied here.
    "dayBoundary": "00:00",
    # Input is a *solar* date, so the lunar month/leap flag is derived astronomically (Hồ Ngọc Đức),
    # not chosen: there is no lunar-input leap-month ambiguity to resolve in this engine.
    "leapMonthMethod": "astronomical (solar input; Hồ Ngọc Đức)",
    # Mậu → Thái Dương Khoa, Canh → Thiên Phủ Khoa, Nhâm → Thiên Phủ Khoa: the three contested stems,
    # all three taken from the Trung Châu — Vương Đình Chi column, which is the only way this is one
    # school's table rather than a hybrid. Nhâm previously carried Tả Phụ Khoa (the Toàn Tập / Bắc
    # phái reading) while Mậu and Canh followed Vương Đình Chi, so the engine contradicted its own
    # declared table on one row in ten. The rejected column is disclosed per chart as
    # ``tuHoaVariance`` rather than hidden. Quan Thư / Quan Ký variants are NOT offered.
    "tuHoaTable": TU_HOA_TABLE_ID,
    "tuHoaTableName": TU_HOA_TABLE_NAME,
    "tuHoaContestedStems": ["Mậu", "Canh", "Nhâm"],
    "tuHoaAltTable": TU_HOA_ALT_TABLE_ID,
    "tuHoaAltTableName": TU_HOA_ALT_TABLE_NAME,
    # The stem a period's tứ hóa is rooted in: the đại vận palace's own stem under Ngũ Hổ Độn — never
    # the stem of the civil year the period opens in, which is a different sequence entirely.
    "daiVanTuHoaRoot": "cung_dai_van_ngu_ho_don",
    # Hỏa Tinh / Linh Tinh: tam-hợp khởi points, counted by the birth hour in the **life direction**
    # (Dương Nam / Âm Nữ → Hỏa thuận, Linh nghịch; Âm Nam / Dương Nữ → the reverse). The Trung Châu
    # variant, where both are counted thuận for everyone, is NOT what this engine does — a reading
    # that quotes it will disagree with these placements for Linh Tinh, and that is a school
    # difference, not an error on either side.
    "hoaLinhMethod": "tam_hop_life_direction",
    # Độ sáng (miếu/vượng/đắc/bình/hãm) is pinned to **one** named source — Vân Đằng Thái Thứ Lang,
    # *Tử Vi Đẩu Số Tân Biên* — and every one of its 168 cells comes from that column. There is no
    # fallback: the engine never reads a grade from another school's table.
    #
    # It used to be declared only as "bảng độ sáng phổ thông Việt Nam", a label naming no author and
    # no book, and under cover of that vagueness three Trung Châu cells (Thái Dương Sửu, Thái Âm Sửu,
    # Thái Âm Tý) sat inside it beside genuinely Vietnamese ones. **The reading was therefore not
    # reproducible from any single source.** Those cells are corrected and are now disclosed as
    # ``brightnessVariance`` — the comparison column, which is shown and never used.
    #
    # **This is a declared hybrid**: Trung Châu for tứ hóa, Thái Thứ Lang for độ sáng. Two pinned
    # rulesets, named separately, so a disagreement can be settled as a school question — never a
    # cell-by-cell blend of the two, which is what was actually shipping.
    "brightnessTable": BRIGHTNESS_TABLE_ID,
    "brightnessTableName": BRIGHTNESS_TABLE_NAME,
    "brightnessSource": BRIGHTNESS_TABLE_SOURCE,
    "brightnessFallback": "none",
    "brightnessAltTable": BRIGHTNESS_ALT_TABLE_ID,
    "brightnessAltTableName": BRIGHTNESS_ALT_TABLE_NAME,
    "brightnessVarianceCoverage": (
        "một phần — chỉ các ô đã đối chiếu được giữa hai bảng, chưa phải toàn bộ 14×12"
    ),
    # Độ sáng của **phụ tinh** is declared apart from ``brightnessTable`` on purpose: merging a
    # SOURCE_PENDING product table into a table pinned to an author and a work would downgrade the
    # provenance of all 168 chính tinh cells to buy four sát tinh a grade. There are now **two**
    # auxiliary tables, and they are declared separately for the same reason — a reader is entitled
    # to know that six of the ten graded stars come out of a named work and four do not.
    "auxBrightnessTable": AUX_BRIGHTNESS_TABLE_ID,
    "auxBrightnessTableName": AUX_BRIGHTNESS_TABLE_NAME,
    "auxBrightnessSource": AUX_BRIGHTNESS_TABLE_SOURCE,
    "auxBrightnessTtlTable": AUX_BRIGHTNESS_TTL_TABLE_ID,
    "auxBrightnessTtlTableName": AUX_BRIGHTNESS_TTL_TABLE_NAME,
    "auxBrightnessTtlSource": AUX_BRIGHTNESS_TTL_TABLE_SOURCE,
    "auxBrightnessTableForStar": dict(AUX_BRIGHTNESS_TABLE_FOR_STAR),
    "auxBrightnessStars": list(AUX_BRIGHTNESS_STARS),
    "auxBrightnessFallback": "none",
    "auxBrightnessAltTable": AUX_BRIGHTNESS_ALT_TABLE_ID,
    "auxBrightnessAltTableName": AUX_BRIGHTNESS_ALT_TABLE_NAME,
    "auxBrightnessCoverage": (
        "10/90 phụ tinh được chấm độ sáng — 4 sao theo bảng do sản phẩm chọn "
        "(FR_AUX_POSITIONAL_STRENGTH_v1.0) và 6 sao theo Vân Đằng Thái Thứ Lang "
        "(VI_THAI_THU_LANG_AUX_v1.0, hai bậc đắc/hãm); 2 sao (Tả Phụ, Hữu Bật) được chính tác phẩm "
        "ấy đọc theo sao đi kèm chứ không theo địa chi nên KHÔNG áp dụng; 78 sao còn lại không có "
        "doctrine độ sáng — xem fate_reader.aux_star_positional"
    ),
    "tableMix": (
        f"tứ hóa {TU_HOA_TABLE_ID} + độ sáng {BRIGHTNESS_TABLE_ID} (lai ghép có khai báo, "
        "không trộn ô giữa hai bảng)"
    ),
    # The twelve palace labels always run nghịch from Mệnh (Huynh Đệ = Mệnh − 1), in every layer:
    # natal, cung hạn of a đại vận and cung of a lưu niên. Only the *progression* of the đại vận
    # themselves is direction-dependent (âm/dương × nam/nữ). See :func:`layer_palace_name`.
    "palaceOrder": "nghich_tu_menh_moi_lop",
    # Đẩu Quân: from the year branch (Thái Tuế), count NGHỊCH to the birth month, then THUẬN to the
    # birth hour — the common Vietnamese rule, i.e. branch = year_chi − (month − 1) + hour_branch.
    "dauQuanMethod": "nghich_thang_thuan_gio",
    "trangSinhMethod": "cuc_fixed_life_direction",
    "enabledModules": ["core"],
    "timezone": {
        "tzid": "Asia/Ho_Chi_Minh",
        "offset": "+07:00",
        "source": "fixed_assumption",
        # UTC+7 is assumed for every birth. It is reliable for modern Vietnamese births but does not
        # model historical civil-time changes (e.g. Vietnam's pre-1968 offsets or wartime zones), so
        # a very old or non-Vietnamese birth may resolve to the wrong lunar day near a new-moon edge.
        "confidence": "cao cho ngày hiện đại; KHÔNG mô hình hoá thay đổi múi giờ lịch sử / DST",
    },
    "disclaimer": "Mang tính văn hoá & tham khảo, không phải dự đoán được khoa học chứng minh.",
    # Short bilingual notes the UI/export can show verbatim.
    "notes": {
        "vi": (
            "Bộ quy tắc FR_VI_HYBRID_VDC_TTL_2.1 (lai ghép CÓ CHỦ ĐÍCH, không phải bộ quy tắc Việt Nam "
            "thuần túy): giờ dân sự (chưa hiệu chỉnh giờ mặt trời thật), ranh giới ngày 00:00 (giờ "
            "Tý 23h vẫn thuộc ngày dương lịch đang xét), tứ hóa ZHONGZHOU_WANG_TINGZHI_v1.0 — Trung "
            "Châu, Vương Đình Chi (Mậu Khoa Thái Dương, Canh Khoa Thiên Phủ, Nhâm Khoa Thiên Phủ; ba "
            "can này các phái bất đồng nên lá số ghi rõ phương án còn lại), độ sáng "
            "VI_THAI_THU_LANG_v1.0 — Vân Đằng Thái Thứ Lang, Tử Vi Đẩu Số Tân Biên (đủ 14×12 ô, "
            "KHÔNG lấy ô từ bảng khác), Hỏa/Linh an theo chiều Dương Nam–Âm Nữ, múi giờ UTC+7 cố "
            "định. Bảng độ sáng đã khóa theo tác giả và tác phẩm, chưa tới số trang của một ấn bản "
            "in cụ thể. Lớp luận giải chạy theo chính sách tổng hợp FR_CROSS_SOURCE_SYNTHESIS_2.1: "
            "mọi kết luận ghép dữ kiện phải có quy tắc có tên, không có thì trả NO_SYNTHESIS_RULE và "
            "đọc rời từng lớp; tuyệt đối không dùng hệ số hay tổng điểm cát–hung."
        ),
        "en": (
            "Ruleset FR_VI_HYBRID_VDC_TTL_2.1 (a DECLARED hybrid, not a pure Vietnamese ruleset): civil "
            "clock time (no true-solar correction), 00:00 day boundary (23:00 giờ Tý stays on the "
            "current civil day), tứ hóa ZHONGZHOU_WANG_TINGZHI_v1.0 — Trung Châu / Vương Đình Chi "
            "(Mậu Khoa Thái Dương, Canh Khoa Thiên Phủ, Nhâm Khoa Thiên Phủ; the schools disagree on "
            "those three stems, so the chart discloses the other reading), brightness "
            "VI_THAI_THU_LANG_v1.0 — Vân Đằng Thái Thứ Lang, Tử Vi Đẩu Số Tân Biên (all 14×12 cells, "
            "with NO cell taken from another table), Hỏa/Linh counted in the Dương Nam–Âm Nữ life "
            "direction, fixed UTC+7. The brightness table is pinned to an author and a work, not yet "
            "to a printed edition and page range. Interpretation runs under synthesis policy "
            "FR_CROSS_SOURCE_SYNTHESIS_2.1: every combined conclusion needs a named rule, an "
            "unmatched combination returns NO_SYNTHESIS_RULE and is read layer by layer, and no "
            "coefficient or total score for cát–hung is ever produced."
        ),
    },
}


def ruleset() -> dict:
    """The versioned ruleset + disclosures this engine casts under (see :data:`RULESET`)."""
    return RULESET


@dataclass
class Palace:
    name: str
    branch: int
    can: int
    stars: list[dict] = field(default_factory=list)

    @property
    def branch_name(self) -> str:
        return CHI[self.branch]

    @property
    def can_name(self) -> ZiWeiPalaceStem:
        """This palace's stem, **typed** as a Tử Vi quantity.

        It reads as the plain string it always was, so the chart JSON, the grid and the PDF are
        unchanged — but it is now a :class:`~fate_reader.layers.ZiWeiPalaceStem`, and the Bát Tự
        layer raises on one. That is the whole repair for a stem that was being interpreted against
        the nhật chủ as though it were a Bát Tự luck pillar.
        """
        return ZiWeiPalaceStem(CAN[self.can], branch=self.branch, year_can=-1)


def hour_branch_from_time(hour: int) -> int:
    """Map a 24h clock hour to its earthly branch. 23:00–00:59 is giờ Tý (0)."""
    return ((hour + 1) // 2) % 12


def _palace_can(branch: int, year_can: int) -> int:
    """Stem of a palace's branch, via Ngũ Hổ Độn from the birth-year stem."""
    dan_stem = {0: 2, 5: 2, 1: 4, 6: 4, 2: 6, 7: 6, 3: 8, 8: 8, 4: 0, 9: 0}[year_can]
    return (dan_stem + ((branch - 2) % 12)) % 10


def _place_tu_vi(cuc: int, day: int) -> int:
    """Position of Tử Vi from the Ngũ Hành Cục and the lunar day (the classic deficit method)."""
    n = day
    while n % cuc != 0:
        n += 1
    quotient = n // cuc
    deficit = n - day
    pos = (quotient - 1) + 2  # count forward from Dần
    if deficit % 2 == 0:
        pos += deficit
    else:
        pos -= deficit
    return pos % 12


def _add_star(palaces: list[Palace], branch: int, name: str, kind: str = "phụ", bright: str = "") -> None:
    star = {"name": name, "kind": kind}
    if bright:
        star["bright"] = bright
    palaces[branch].stars.append(star)


@dataclass
class Chart:
    lunar: LunarDate
    gender: str
    hour_branch: int
    year_can: int
    year_chi: int
    cuc: int
    menh_branch: int
    than_branch: int
    palaces: list[Palace]
    dai_van: list[dict]
    element_balance: dict
    highlights: dict
    pillars: list[dict]
    ban_menh: dict
    can_luong: dict
    menh_chu: str
    than_chu: str
    lai_nhan_cung: str
    view_year: int
    view_can: int
    view_chi: int
    luu_nien: dict
    # The Bát Tự luck run (``bazi_luck_pillar``) — a system of its own, computed from the month
    # pillar and the solar terms. It is NOT the đại vận above: those are Tử Vi palaces whose stems
    # come from Ngũ Hổ Độn. See :mod:`fate_reader.bazi` for why the two must never be read as one.
    bazi_luck: dict = field(default_factory=dict)
    cach_cuc: list[dict] = field(default_factory=list)
    # The Mậu/Canh/Nhâm school choice behind this chart's natal tứ hóa, when there is one to disclose
    # (see :func:`_hoa_variance`). Empty for the other seven stems.
    tu_hoa_variance: list[dict] = field(default_factory=list)
    # The natal four transformations as ONE resolved object — star, natal palace, and how that palace
    # stands to Mệnh and to Quan Lộc. Every sentence about a natal hóa must render from this; the
    # reading that prompted it described the same annual hóa two different ways on two pages because
    # nothing handed it a single source.
    tu_hoa: list[dict] = field(default_factory=list)
    # Caveats where a hóa's plain reading is not its reading under the declared table.
    tu_hoa_caveats: list[str] = field(default_factory=list)
    # Cells where this chart's độ sáng is a school choice rather than a fact.
    brightness_variance: list[dict] = field(default_factory=list)
    # The same, for the four phụ tinh the product-chosen auxiliary table grades.
    aux_brightness_variance: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        dai_van_by_branch = {d["branch"]: d for d in self.dai_van}
        by_branch = {p.branch: p for p in self.palaces}
        data = {
            "lunar": {
                "day": self.lunar.day,
                "month": self.lunar.month,
                "year": self.lunar.year,
                "leap": self.lunar.leap,
                "yearName": f"{CAN[self.year_can]} {CHI[self.year_chi]}",
            },
            "gender": self.gender,
            "hourBranch": self.hour_branch,
            "hourName": HOUR_LABELS[self.hour_branch],
            "cuc": self.cuc,
            "cucName": _CUC_NAME[self.cuc],
            "menh": {"branch": self.menh_branch, "branchName": CHI[self.menh_branch]},
            "than": {"branch": self.than_branch, "branchName": CHI[self.than_branch]},
            "palaces": [
                {
                    "name": p.name,
                    "branch": p.branch,
                    "branchName": p.branch_name,
                    "can": p.can_name,
                    "stars": p.stars,
                    "isThan": p.branch == self.than_branch,
                    # A palace with no chính tinh is "vô chính diệu" and is read through the chính
                    # tinh of the palace facing it (xung chiếu). Phụ tinh do not fill that role, so
                    # this cannot be inferred from the star list alone — state it.
                    "voChinhDieu": not any(s["kind"] == "chính" for s in p.stars),
                    "borrowedFrom": (
                        ""
                        if any(s["kind"] == "chính" for s in p.stars)
                        else CHI[opposite_branch(p.branch)]
                    ),
                    # The finished relationships, so no consumer ever counts branches itself: exactly
                    # one palace faces this one (xung chiếu, six away) and exactly two trine it (tam
                    # hợp, four either side). Calling a trine palace "the facing palace" is a
                    # different claim, not a synonym — see :func:`branch_relation`.
                    "xungPalace": by_branch[opposite_branch(p.branch)].name,
                    "xungBranchName": CHI[opposite_branch(p.branch)],
                    "tamHopPalaces": [
                        {"palace": by_branch[b].name, "branchName": CHI[b]}
                        for b in tam_hop_branches(p.branch)
                    ],
                    "borrowedStars": (
                        []
                        if any(s["kind"] == "chính" for s in p.stars)
                        else [
                            s["name"] + (f" ({s['bright']})" if s.get("bright") else "")
                            for s in by_branch[opposite_branch(p.branch)].stars
                            if s["kind"] == "chính"
                        ]
                    ),
                    "daiHan": (
                        {
                            "index": dai_van_by_branch[p.branch]["index"],
                            "startAge": dai_van_by_branch[p.branch]["startAge"],
                            "endAge": dai_van_by_branch[p.branch]["endAge"],
                        }
                        if p.branch in dai_van_by_branch
                        else None
                    ),
                }
                for p in self.palaces
            ],
            "daiVan": self.dai_van,
            "elementBalance": self.element_balance,
            "highlights": self.highlights,
            "pillars": self.pillars,
            "banMenh": self.ban_menh,
            "canLuong": self.can_luong,
            "menhChu": self.menh_chu,
            "thanChu": self.than_chu,
            "laiNhanCung": self.lai_nhan_cung,
            "viewYear": {
                "year": self.view_year,
                "yearName": f"{CAN[self.view_can]} {CHI[self.view_chi]}",
                "age": self.view_year - self.lunar.year + 1,
            },
            "luuNien": self.luu_nien,
            # The Bát Tự luck pillars. Deliberately NOT nested under "daiVan": a consumer that
            # reaches for chart["daiVan"] gets the Tử Vi periods and nothing else, and a consumer
            # that wants the Bát Tự run has to name it.
            "baziLuck": self.bazi_luck,
            "cachCucSatTinh": self.cach_cuc,
            "tuHoa": self.tu_hoa,
            "tuHoaCaveats": self.tu_hoa_caveats,
            "tuHoaVariance": self.tu_hoa_variance,
            "brightnessVariance": self.brightness_variance,
            "auxBrightnessVariance": self.aux_brightness_variance,
            "palaceRelations": _palace_relations([by_branch[b] for b in range(12)]),
            "ruleset": RULESET,
        }
        # Which years this chart can actually support an annual conclusion for. Only the viewing year
        # has a lưu niên cast, so every other year of every đại vận is decade board plus year pillar
        # — true before this field existed, and known to nothing downstream. The records themselves
        # are recomputed on demand (``provenance.timeline``); the payload carries the summary so the
        # client can render the scope section without a second call.
        summary = _annual_provenance.scope_summary(data)
        data["annualProvenance"] = {
            key: summary[key] for key in ("ruleset", "counts", "years", "fullYears", "span")
        }
        return data


def build_chart(dd: int, mm: int, yy: int, hour: int, gender: str, view_year: int | None = None) -> Chart:
    """Cast a full basic chart from a Gregorian birth date/time and gender ('nam'/'nữ').

    ``view_year`` is the năm xem the annual lưu tinh are cast for (default: the current civil year),
    e.g. 2026 → Bính Ngọ overlays the natal chart.
    """
    lunar = solar_to_lunar(dd, mm, yy)
    year_can, year_chi = year_can_chi(lunar.year)
    hour_branch = hour_branch_from_time(hour)

    menh = (lunar.month + 1 - hour_branch) % 12
    than = (lunar.month + 1 + hour_branch) % 12

    menh_can = _palace_can(menh, year_can)
    pair_index = _sexagenary_index(menh_can, menh) // 2
    cuc = _CUC_BY_ELEMENT[_NAP_AM[pair_index]]

    palaces = [
        Palace(name=PALACE_NAMES[i], branch=(menh - i) % 12, can=_palace_can((menh - i) % 12, year_can))
        for i in range(12)
    ]
    by_branch = {p.branch: p for p in palaces}
    ordered = [by_branch[b] for b in range(12)]  # indexable by branch for star placement

    _place_major_stars(ordered, cuc, lunar.day)
    _place_support_stars(
        ordered, year_can, year_chi, hour_branch, lunar.month, lunar.day, menh, than, cuc, gender
    )

    if view_year is None:
        view_year = date.today().year
    view_can, view_chi = year_can_chi(view_year)
    _place_luu_stars(ordered, view_can, view_chi)

    pillars = _four_pillars(dd, mm, yy, hour, year_can, year_chi)
    ban_menh = _ban_menh(year_can, year_chi)
    cach_cuc = _sat_cach_cuc(ordered, menh, view_chi)
    dai_van = _build_dai_van(palaces, cuc, year_can, gender, cach_cuc)
    # The Bát Tự luck run, seeded from the MONTH PILLAR only. The Tử Vi objects above are not passed
    # in and cannot be: ``bazi`` refuses a ZiWeiPalaceStem at every entry point.
    bazi_luck = build_luck_run(
        dd,
        mm,
        yy,
        hour,
        year_can,
        pillars[1]["canIndex"],
        pillars[1]["chiIndex"],
        gender,
    ).to_dict()
    element_balance = _element_balance(pillars, cuc)
    highlights = _highlights(ordered, menh, than, cuc, element_balance)
    can_luong = _cân_lượng(_sexagenary_index(year_can, year_chi), lunar.month, lunar.day, hour_branch)
    menh_chu = _MENH_CHU[menh]  # sao chủ Mệnh is by the Mệnh palace branch, not the year branch
    than_chu = _THAN_CHU[year_chi]  # sao chủ Thân is by the birth-year branch
    lai_nhan_cung = _lai_nhan_cung(palaces, year_can)
    luu_nien = _luu_nien(ordered, view_can, view_chi, year_can, cach_cuc, menh)
    tu_hoa_variance = _hoa_variance(ordered, year_can)
    # The natal tứ hóa, resolved once and annotated with how each landing palace stands to Mệnh and
    # to Quan Lộc, so no consumer has to re-resolve or re-relate it.
    tu_hoa = hoa_relations(_hoa_placement(ordered, year_can), menh)
    tu_hoa_caveats = _hoa_polarity_notes(ordered, tu_hoa, "bản mệnh")

    return Chart(
        lunar=lunar,
        gender=gender,
        hour_branch=hour_branch,
        year_can=year_can,
        year_chi=year_chi,
        cuc=cuc,
        menh_branch=menh,
        than_branch=than,
        palaces=palaces,
        dai_van=dai_van,
        element_balance=element_balance,
        highlights=highlights,
        pillars=pillars,
        ban_menh=ban_menh,
        can_luong=can_luong,
        menh_chu=menh_chu,
        than_chu=than_chu,
        lai_nhan_cung=lai_nhan_cung,
        view_year=view_year,
        view_can=view_can,
        view_chi=view_chi,
        luu_nien=luu_nien,
        bazi_luck=bazi_luck,
        cach_cuc=cach_cuc,
        tu_hoa_variance=tu_hoa_variance,
        tu_hoa=tu_hoa,
        tu_hoa_caveats=tu_hoa_caveats,
        brightness_variance=brightness_variance(ordered),
        aux_brightness_variance=aux_brightness_variance(ordered),
    )


def _hoa_placement(ordered: list[Palace], can: int) -> list[dict]:
    """Where the four transformations of a **stem** land on this chart.

    One helper for all three layers that need it — natal (birth-year stem), đại vận (the period
    palace's own stem, via Ngũ Hổ Độn) and lưu niên (the viewing year's stem) — so they can never
    drift apart. Returns one entry per hóa in Lộc/Quyền/Khoa/Kỵ order, naming the target star and
    the palace it sits in.
    """
    return _hoa_for_stars(ordered, _TU_HOA[can])


def _hoa_for_stars(ordered: list[Palace], stars: tuple[str, ...]) -> list[dict]:
    """Resolve one Lộc/Quyền/Khoa/Kỵ star quadruple onto the palaces that hold those stars."""
    out = []
    for label, star_name in zip(_HOA_LABEL, stars):
        host = next(
            (p for p in ordered if any(s["name"] == star_name for s in p.stars)),
            None,
        )
        out.append(
            {
                "label": label,
                "star": star_name,
                "palace": host.name if host else "",
                "branchName": CHI[host.branch] if host else "",
                "branch": host.branch if host else -1,
            }
        )
    return out


def _hoa_variance(ordered: list[Palace], can: int) -> list[dict]:
    """The school choice behind a hóa, stated instead of assumed — for Mậu, Canh and Nhâm only.

    Seven stems are agreed by every table, so this returns ``[]`` for them. The other three hinge on
    a choice this engine makes (:data:`_TU_HOA` = Trung Châu / Vương Đình Chi) and a reader's teacher
    may not make, and the difference is never cosmetic: the two candidate stars sit in *different
    palaces*, so the whole "được nâng đỡ / có danh vọng" thread of a reading moves with it.

    The load-bearing case is a **Hóa Khoa landing in the same palace as its own stem's Hóa Kỵ**.
    Under Nhâm that is live in exactly one direction (Thiên Phủ can share a palace with Vũ Khúc Kỵ;
    Tả Phụ elsewhere cannot), so a reading that never names the choice describes a different palace
    layout from the other table and gives no hint that a choice was made. ``resolvesKy`` /
    ``altResolvesKy`` flag *the co-location*, and nothing more: there is **no automatic "Khoa giải
    Kỵ"** in this engine — that conclusion needs a named rule naming both stars, the palace, the
    layer and the contact type, and :mod:`fate_reader.synthesis` ships none, so the two hóa are read
    as independent layers.
    """
    alt_stars = _TU_HOA_ALT.get(can)
    if not alt_stars:
        return []
    active = _hoa_placement(ordered, can)
    alternative = _hoa_for_stars(ordered, alt_stars)
    ky_branch = next((h["branch"] for h in active if h["label"] == "Hóa Kỵ"), -1)
    alt_ky_branch = next((h["branch"] for h in alternative if h["label"] == "Hóa Kỵ"), -1)

    out = []
    for current, other in zip(active, alternative):
        if current["star"] == other["star"]:
            continue
        is_khoa = current["label"] == "Hóa Khoa"
        out.append(
            {
                "label": current["label"],
                "can": CAN[can],
                "table": TU_HOA_TABLE_ID,
                "tableName": TU_HOA_TABLE_NAME,
                "altTable": TU_HOA_ALT_TABLE_ID,
                "altTableName": TU_HOA_ALT_TABLE_NAME,
                "star": current["star"],
                "palace": current["palace"],
                "branchName": current["branchName"],
                "branch": current["branch"],
                "altStar": other["star"],
                "altPalace": other["palace"],
                "altBranchName": other["branchName"],
                "altBranch": other["branch"],
                # Same star in a different palace is impossible here, but the two candidates *can*
                # happen to sit in one palace, in which case the choice changes nothing to read.
                "samePalace": current["branch"] >= 0 and current["branch"] == other["branch"],
                "resolvesKy": bool(is_khoa and current["branch"] >= 0 and current["branch"] == ky_branch),
                "altResolvesKy": bool(is_khoa and other["branch"] >= 0 and other["branch"] == alt_ky_branch),
            }
        )
    return out


def _layer_palace_name(ordered: list[Palace], branch: int, menh_branch: int) -> str:
    """Return the palace name after rotating the twelve-palace labels to a layer's Mệnh.

    Thin wrapper over :func:`layer_palace_name` so every caller — natal, đại vận, lưu niên — goes
    through one rule. ``ordered`` is unused and kept only for call-site symmetry.
    """
    return layer_palace_name(branch, menh_branch)


#: Palaces whose branch a natal hóa must touch before a reading may say it *shapes* the person.
_HOA_ANCHORS = ("Mệnh", "Quan Lộc")


def hoa_relations(hoa: list[dict], menh_branch: int) -> list[dict]:
    """Stamp each hóa with how its palace stands to Mệnh and to Quan Lộc, and gate the big claims.

    A tứ hóa only *shapes* a person or a career if its palace is the one being read, trines it, or
    faces it. A reading built a central thesis on a Hóa Quyền sitting in Nô Bộc at Thìn while Mệnh
    was at Hợi and Quan Lộc at Mão — Thìn neither trines nor faces either, so the hóa reaches them
    through nothing at all. The relationship is pure geometry, so the engine states it and marks
    ``shapesCore`` false when the answer is "không liên hệ"; the brief then forbids "định hình tính
    cách / định hình sự nghiệp" language for those and requires the weaker, true phrasing.
    """
    quan_branch = (menh_branch - PALACE_NAMES.index("Quan Lộc")) % 12
    for item in hoa:
        branch = int(item.get("branch", -1))
        rel_menh = branch_relation(branch, menh_branch)
        rel_quan = branch_relation(branch, quan_branch)
        item["relMenh"] = rel_menh
        item["relQuan"] = rel_quan
        item["shapesCore"] = rel_menh != REL_NONE or rel_quan != REL_NONE
    return hoa


# Thiên Lương is an *ấm tinh* — shelter, oversight, the star of the person who is given the
# responsibility — not a tài tinh. Trung Châu / Vương Đình Chi therefore reads Thiên Lương hóa Lộc as
# a burden rather than a gift: money and favour arrive attached to duty, scrutiny and thị phi. The
# engine declares that table (``TU_HOA_TABLE_ID``), so reading this hóa as plainly fortunate is
# reading it against the very school it says it is using. This does not flip the interpretation on
# its own — the polarity is contested enough to deserve a human's confirmation — but the caveat is
# stated on every layer it appears in, which is the minimum a disclosed school choice requires.
_HOA_POLARITY_CAVEATS: dict[tuple[str, str], str] = {
    ("Hóa Lộc", "Thiên Lương"): (
        "Thiên Lương là ấm tinh (che chở, giám sát, gánh trách nhiệm) chứ không phải tài tinh. Theo "
        "chính bảng đang dùng (Trung Châu — Vương Đình Chi), Thiên Lương hóa Lộc KHÔNG được đọc "
        "thuần may mắn: lộc thường đến kèm trách nhiệm phải gánh, dễ sinh thị phi, mang tiếng, hoặc "
        "được giao việc mà không được trả công tương xứng. Bắt buộc phải nêu caveat này khi luận, "
        "không được trình bày một chiều tích cực; đây là điểm các phái còn tranh luận nên hãy nói rõ "
        "là cách đọc theo phái đang dùng."
    ),
}


def _hoa_polarity_notes(ordered: list[Palace], hoa: list[dict], layer_word: str) -> list[str]:
    """The 'this hóa is not what it looks like' caveats for one layer's four transformations."""
    notes: list[str] = []
    for item in hoa:
        caveat = _HOA_POLARITY_CAVEATS.get((item.get("label", ""), item.get("star", "")))
        if not caveat:
            continue
        branch = int(item.get("branch", -1))
        context = ""
        if branch >= 0:
            bright = _brightness(item.get("star", ""), branch)
            sat = _sat_tinh_at(ordered, branch)
            bits = []
            if bright:
                bits.append(f"{item['star']} tại {CHI[branch]} là {bright}")
            if sat:
                bits.append("cùng cung có " + ", ".join(sat))
            if bits:
                context = " Trên lá số này: " + "; ".join(bits) + "."
        notes.append(f"CỰC TÍNH TỨ HÓA ({layer_word}): {caveat}{context}")
    return notes


def _hoa_overlap_notes(base: list[dict], overlay: list[dict], base_word: str, overlay_word: str) -> list[str]:
    """Notes for a star that carries a hóa in two layers at once — song Lộc, song Kỵ, Lộc-Kỵ.

    These are *coincidences the model would otherwise miss*, so the engine states them. What it must
    not do — and used to — is state the **verdict** that follows from one ("chiết Lộc, được rồi lại
    mất"). A cross-layer interaction is reported as a relation type plus the themes present, and is
    left explicitly unresolved until a named cross-layer rule with a source exists.
    """
    notes = []
    by_star = {h["star"]: h["label"] for h in base if h["star"]}
    for h in overlay:
        other = by_star.get(h["star"])
        if not other:
            continue
        where = f" tại {h['palace']} ({h['branchName']})" if h["palace"] else ""
        if other == h["label"]:
            kind = {"Hóa Lộc": "song Lộc", "Hóa Quyền": "song Quyền",
                    "Hóa Khoa": "song Khoa", "Hóa Kỵ": "song Kỵ"}[h["label"]]
            notes.append(f"{kind} trên {h['star']}{where} ({base_word} và {overlay_word} cùng hóa)")
        elif {other, h["label"]} == {"Hóa Lộc", "Hóa Kỵ"}:
            # Two transformations on one star across two layers is a **relation**, not a verdict.
            # This used to read "chiết Lộc, được rồi lại mất" — a cross-layer conclusion with no
            # named rule and no source behind it, and one that the acceptance criteria name outright.
            # What is defensible is the relation type plus the two themes; see
            # :func:`synthesis.cross_layer_records`.
            notes.append(
                f"{h['star']}{where}: {base_word} {other} gặp {overlay_word} {h['label']} — quan hệ "
                "CROSS_LAYER_SAME_STAR, nhãn: benefit_theme_present + constraint_theme_activated + "
                "interaction_unresolved. Chưa có quy tắc chéo lớp có tên: KHÔNG được nói hóa này xóa "
                "hóa kia, không nói 'được rồi lại mất'."
            )
        else:
            notes.append(
                f"{h['star']}{where} vừa {other} ({base_word}) vừa {h['label']} ({overlay_word})"
            )
    return notes


def _blocked_by(ordered: list[Palace], branch: int) -> str:
    """'Triệt', 'Tuần', 'Triệt và Tuần' or '' for whatever cuts the palace at ``branch``."""
    names = [s["name"] for s in ordered[branch].stars if s["name"] in ("Triệt", "Tuần")]
    return " và ".join(sorted(set(names), reverse=True))


# --- Cách cục (named classical formations) ---------------------------------------------------------
#
# Lục sát — the six malefics every formation below is named off. Their positions are pure geometry, so
# the engine can state the formation outright instead of hoping a language model notices the
# coincidence. It never did: a lưu Kình Dương landing on Ngọ is textbook *Mã đầu đới kiếm* and every
# reading missed it, because nothing in the data said so.
_LUC_SAT = ("Kình Dương", "Đà La", "Hỏa Tinh", "Linh Tinh", "Địa Không", "Địa Kiếp")

# The two layers a formation can be cast in. A lưu formation is built from the viewing year's flowing
# stars, so it only applies for that year and is read lighter than the same formation on the natal
# chart — stated on every entry so a reading cannot present the two as equal.
_LAYER_NATAL = "bản mệnh"
_LAYER_ANNUAL = "lưu niên"


def _has_star(ordered: list[Palace], branch: int, name: str) -> bool:
    return any(s["name"] == name for s in ordered[branch % 12].stars)


def _sat_tinh_at(ordered: list[Palace], branch: int, prefix: str = "") -> list[str]:
    """The lục sát present at a branch, in the natal ('') or lưu ('L.') layer."""
    return [f"{prefix}{n}" for n in _LUC_SAT if _has_star(ordered, branch, f"{prefix}{n}")]


def _sat_cach_cuc(ordered: list[Palace], menh: int, view_chi: int) -> list[dict]:
    """Named **sát tinh** formations on this chart, in both the natal and the lưu-niên layer.

    Distinct from :func:`_cach_cuc`, which groups the *chính tinh* of the Mệnh triad (Sát Phá Tham,
    Cơ Nguyệt Đồng Lương, …). These are the malefic formations, and they answer a different question:
    not what kind of life the chart is built for, but where the pressure lands.
    Only formations that are decided by **position alone** are listed, so each one is a fact about the
    chart rather than an interpretation: *Mã đầu đới kiếm* is Kình Dương sitting on Ngọ, *Kình Đà giáp*
    is a palace with Kình on one side and Đà on the other (which is always the Lộc Tồn palace, since
    Kình is Lộc Tồn +1 and Đà is Lộc Tồn −1), and the two đồng cung pairs are simply both stars in one
    palace.

    Each entry records which layer produced it and how heavily to read it. ``atMenh`` marks a
    formation landing on that layer's own Mệnh — natal Mệnh for the natal layer, Lưu Mệnh for the
    annual one — which is where every one of these is strongest.
    """
    found: list[dict] = []

    def add(name: str, layer: str, branch: int, basis: str, note: str) -> None:
        branch %= 12
        anchor = menh if layer == _LAYER_NATAL else view_chi
        found.append(
            {
                "name": name,
                "layer": layer,
                "branch": branch,
                "branchName": CHI[branch],
                "palace": ordered[branch].name,
                "basis": basis,
                "weight": (
                    "nặng — ứng suốt đời"
                    if layer == _LAYER_NATAL
                    else "nhẹ hơn bản mệnh — dạng lưu, chỉ ứng trong năm xem"
                ),
                "atMenh": branch == anchor,
                "note": note,
            }
        )

    for layer, prefix in ((_LAYER_NATAL, ""), (_LAYER_ANNUAL, "L.")):
        # Mã đầu đới kiếm — "sword at the horse's head": Kình Dương (the blade) on Ngọ (the horse).
        if _has_star(ordered, 6, f"{prefix}Kình Dương"):
            add(
                "Mã đầu đới kiếm",
                layer,
                6,
                f"{prefix}Kình Dương cư Ngọ",
                "Kình Dương (thanh kiếm) đóng tại Ngọ (con ngựa): sức bật mạnh ở nơi có áp lực và "
                "tranh đua — quyết đoán, xông pha, lập được công ở thế khó — nhưng đi kèm rủi ro va "
                "chạm, thương tổn, tai nạn và tranh chấp do nóng vội. Mạnh nhất khi rơi đúng cung "
                "Mệnh của lớp đang luận.",
            )
        # Kình Đà giáp — a palace pinched between Kình Dương and Đà La (always the Lộc Tồn palace).
        for b in range(12):
            if _has_star(ordered, b + 1, f"{prefix}Kình Dương") and _has_star(
                ordered, b - 1, f"{prefix}Đà La"
            ):
                add(
                    "Kình Đà giáp",
                    layer,
                    b,
                    f"{prefix}Kình Dương tại {CHI[(b + 1) % 12]}, {prefix}Đà La tại {CHI[(b - 1) % 12]}",
                    "Cung bị Kình Dương và Đà La kẹp hai bên: việc gì cũng bị ép từ cả hai phía, "
                    "tiến lui đều vướng. Lộc Tồn thủ ở giữa nên vẫn có phần được, nhưng phải trả giá "
                    "bằng phiền toái và trì hoãn.",
                )

    # Không Kiếp / Hỏa Linh đồng cung — natal only; the engine casts no lưu Không, Kiếp, Hỏa or Linh.
    for a, b_, name, note in (
        (
            "Địa Không",
            "Địa Kiếp",
            "Không Kiếp đồng cung",
            "Địa Không và Địa Kiếp cùng một cung: hao tán đột ngột, kế hoạch đang chạy thì đứt, dễ "
            "mất của hoặc mất công sức. Đổi lại là cung thích hợp cho tư duy khác thường, nghiên "
            "cứu, tôn giáo, những việc không đi theo đường thẳng.",
        ),
        (
            "Hỏa Tinh",
            "Linh Tinh",
            "Hỏa Linh đồng cung",
            "Hỏa Tinh và Linh Tinh cùng một cung: nóng vội, bùng lên rồi tắt, dễ sinh chuyện gấp gáp "
            "ngoài dự tính; cần tiết chế phản ứng tức thời.",
        ),
    ):
        for branch in range(12):
            if _has_star(ordered, branch, a) and _has_star(ordered, branch, b_):
                add(name, _LAYER_NATAL, branch, f"{a} và {b_} cùng tại {CHI[branch]}", note)

    return found


def _luu_focus(ordered: list[Palace], view_chi: int, cach_cuc: list[dict]) -> dict:
    """The Lưu Mệnh palace, described in full — the year's centre of gravity.

    The viewing year has its own twelve palaces laid from Lưu Mệnh at the year's branch, and *that*
    palace is what the year is actually about. Before this existed the engine handed over only the
    palace's name, so a reading had no way to know that the year's Mệnh was also carrying Thất Sát,
    Địa Không and a lưu Kình Dương — the tensest cluster on the chart — and it kept surfacing as one
    line under Sức khỏe (the palace's *natal* label was Tật Ách) instead of as the headline of the
    year. Everything needed to lead with it is stated here: the natal stars, the year's own flowing
    stars, both layers of sát tinh, whatever cuts the palace, and any named formation landing on it.
    """
    palace = ordered[view_chi]
    chinh = [
        s["name"] + (f" ({s['bright']})" if s.get("bright") else "")
        for s in palace.stars
        if s["kind"] == "chính"
    ]
    opposite = ordered[opposite_branch(view_chi)]
    natal_sat = _sat_tinh_at(ordered, view_chi)
    luu_sat = _sat_tinh_at(ordered, view_chi, "L.")
    # The other flowing stars, with the sát tinh already listed above filtered out so the two lines
    # do not repeat each other.
    luu_stars = [
        s["name"] for s in palace.stars if s["kind"] == "lưu" and s["name"] not in luu_sat
    ]
    cut = _blocked_by(ordered, view_chi)
    here = [c for c in cach_cuc if c["branch"] == view_chi]

    notes = [
        f"TRỌNG TÂM NĂM XEM: Lưu Mệnh an tại {CHI[view_chi]}, đóng lên cung gốc {palace.name}. "
        "Đây là cung Mệnh của hệ cung theo năm, nên phải luận thành trọng tâm riêng của năm — "
        "KHÔNG được hạ xuống một câu phụ trong mục sức khỏe chỉ vì tên cung nguyên cục là Tật Ách "
        "hay một tên cung khác."
    ]
    total_sat = natal_sat + luu_sat
    if len(total_sat) >= 2:
        notes.append(
            f"Cung Lưu Mệnh tụ {len(total_sat)} sát tinh ({', '.join(total_sat)})"
            + (f" cùng chính tinh {', '.join(chinh)}" if chinh else " và vô chính diệu")
            + " — đây là tổ hợp căng nhất của năm xem, phải nói rõ và nói trước."
        )
    elif total_sat:
        notes.append(
            f"Cung Lưu Mệnh có sát tinh {', '.join(total_sat)} — nêu rõ mức độ, không bỏ qua."
        )
    if cut:
        notes.append(f"Cung Lưu Mệnh đang bị {cut} — phải luận theo cặp, không nói tăng/giảm suông.")
    for item in here:
        # Phase 3A.5: the formation's *name* is a cách assertion and belongs to the Pattern Engine,
        # which builds natal matches only — an annual formation has no match, so nothing licenses
        # naming it. The geometry that triggered it is still worth stating, so the basis stays and
        # the name goes.
        notes.append(
            f"Cung Lưu Mệnh có tổ hợp sát tinh đáng chú ý ({item['layer']}, {item['weight']}): "
            f"{item['basis']}."
        )

    return {
        "branch": view_chi,
        "branchName": CHI[view_chi],
        "natalPalace": palace.name,
        "chinhTinh": chinh,
        "voChinhDieu": not chinh,
        "borrowedFrom": CHI[opposite.branch] if not chinh else "",
        "borrowedStars": (
            [
                s["name"] + (f" ({s['bright']})" if s.get("bright") else "")
                for s in opposite.stars
                if s["kind"] == "chính"
            ]
            if not chinh
            else []
        ),
        "natalSatTinh": natal_sat,
        "luuSatTinh": luu_sat,
        "luuStars": luu_stars,
        "blockedBy": cut,
        "cachCucSatTinh": here,
        "notes": notes,
    }


def _luu_nien(
    ordered: list[Palace],
    view_can: int,
    view_chi: int,
    year_can: int,
    cach_cuc: list[dict],
    menh_branch: int,
) -> dict:
    """The viewing year's own tứ hóa placement plus the coincidences that change its meaning.

    Where the lưu hóa land is already visible as 'L.Hóa …' stars on the palaces, but *what it means
    when two of them meet* is not: a lưu Hóa Lộc landing on Lộc Tồn is song Lộc thủ that palace, and
    a lưu hóa falling into a palace under Triệt/Tuần has to be read as a pair, not as a plain boost.
    """
    hoa = _hoa_placement(ordered, view_can)
    for item in hoa:
        item["palaceByYear"] = _layer_palace_name(ordered, item["branch"], view_chi)
        item["relLuuMenh"] = branch_relation(int(item.get("branch", -1)), view_chi)
    # Related to the NATAL Mệnh/Quan: the gate on "this shapes who you are / your career" is about
    # the natal anchors, not the year's rotated ones. ``relLuuMenh`` above carries the year's own.
    hoa_relations(hoa, menh_branch)
    notes = list(_hoa_overlap_notes(_hoa_placement(ordered, year_can), hoa, "bản mệnh", "lưu niên"))
    notes.extend(_hoa_polarity_notes(ordered, hoa, "lưu niên"))
    loc_ton_branch = _LOC_TON[year_can]
    luu_loc_ton_branch = _LOC_TON[view_can]
    for h in hoa:
        if h["branch"] < 0:
            continue
        if h["label"] == "Hóa Lộc" and h["branch"] == loc_ton_branch:
            notes.append(
                f"Lưu Hóa Lộc {h['star']} gặp Lộc Tồn tại {h['palace']} ({h['branchName']}) "
                "— song Lộc thủ cung này"
            )
        if h["label"] == "Hóa Lộc" and h["branch"] == luu_loc_ton_branch:
            notes.append(
                f"Lưu Hóa Lộc {h['star']} gặp Lưu Lộc Tồn tại {h['palace']} ({h['branchName']})"
            )
        cut = _blocked_by(ordered, h["branch"])
        if cut:
            notes.append(
                f"Lưu {h['label']} {h['star']} rơi vào {h['palace']} ({h['branchName']}) đang có "
                f"{cut} — phải luận theo cặp, không chỉ nói tăng/giảm"
            )
    return {
        "can": CAN[view_can],
        "menhBranch": view_chi,
        "menhPalace": ordered[view_chi].name,
        "focus": _luu_focus(ordered, view_chi, cach_cuc),
        "cachCucSatTinh": [c for c in cach_cuc if c["layer"] == _LAYER_ANNUAL],
        "tuHoa": hoa,
        "tuHoaVariance": _hoa_variance(ordered, view_can),
        "notes": notes,
    }


def _four_pillars(dd: int, mm: int, yy: int, hour: int, year_can: int, year_chi: int) -> list[dict]:
    """The Tứ Trụ / Bát Tự — the can-chi of year, month, day and hour.

    A *solar* construction, separate from the lunar date the tử vi chart is cast from. Day and hour
    are exact; the month is decided by the solar term at the birth instant (not the lunar month), so
    a birth right on a term boundary — 6/5/1987 10:30 sits just past Lập Hạ — lands in the correct
    month (Ất Tỵ, not Giáp Thìn). Verified: 6/5/1987 giờ Tỵ → Đinh Mão / Ất Tỵ / Ất Mão / Tân Tỵ.
    """
    day_can, day_chi = day_can_chi(dd, mm, yy)
    hour_branch = hour_branch_from_time(hour)
    hour_can = (day_can * 2 + hour_branch) % 10  # Ngũ Thử Độn off the day stem

    longitude = sun_longitude_deg(dd, mm, yy, float(hour))
    month_branch = (2 + int(((longitude - 315) % 360) // 30)) % 12  # 315° Lập Xuân opens tháng Dần
    month_can = _palace_can(month_branch, year_can)  # Ngũ Hổ Độn off the year stem

    labels = ["Năm", "Tháng", "Ngày", "Giờ"]
    pairs = [
        (year_can, year_chi),
        (month_can, month_branch),
        (day_can, day_chi),
        (hour_can, hour_branch),
    ]
    return [
        {
            "label": labels[i],
            "can": CAN[c],
            "chi": CHI[ch],
            "name": f"{CAN[c]} {CHI[ch]}",
            "canIndex": c,
            "chiIndex": ch,
        }
        for i, (c, ch) in enumerate(pairs)
    ]


def _ban_menh(year_can: int, year_chi: int) -> dict:
    """Bản mệnh — the nạp âm of the birth year (e.g. Đinh Mão → Lư Trung Hỏa, element Hỏa)."""
    idx = _sexagenary_index(year_can, year_chi) // 2
    return {"name": _NAP_AM_NAME[idx], "element": _NAP_AM[idx]}


def _sexagenary_index(can: int, chi: int) -> int:
    """The 0..59 position in the can-chi cycle for a stem/branch pair."""
    for n in range(60):
        if n % 10 == can and n % 12 == chi:
            return n
    return 0


# The two chính tinh series, as data. Lifted out of the placement loop so the *names* have one
# declaration that both the engine and :mod:`fate_reader.aux_stars` read — an inventory that copies
# the list instead of deriving it is an inventory that can be right today and wrong after one edit,
# and there is no way to notice.
_TU_VI_SERIES: tuple[tuple[str, int], ...] = (
    ("Tử Vi", 0), ("Thiên Cơ", -1), ("Thái Dương", -3), ("Vũ Khúc", -4),
    ("Thiên Đồng", -5), ("Liêm Trinh", -8),
)
_THIEN_PHU_SERIES: tuple[tuple[str, int], ...] = (
    ("Thiên Phủ", 0), ("Thái Âm", 1), ("Tham Lang", 2), ("Cự Môn", 3),
    ("Thiên Tướng", 4), ("Thiên Lương", 5), ("Thất Sát", 6), ("Phá Quân", 10),
)

#: The fourteen, in placement order.
MAJOR_STAR_NAMES: tuple[str, ...] = tuple(
    name for name, _offset in _TU_VI_SERIES + _THIEN_PHU_SERIES)


def _place_major_stars(ordered: list[Palace], cuc: int, day: int) -> None:
    tu_vi = _place_tu_vi(cuc, day)
    thien_phu = (4 - tu_vi) % 12

    # Tử Vi series, counter-clockwise from Tử Vi.
    for name, offset in _TU_VI_SERIES:
        branch = (tu_vi + offset) % 12
        _add_star(ordered, branch, name, "chính", _brightness(name, branch))

    # Thiên Phủ series, clockwise from Thiên Phủ.
    for name, offset in _THIEN_PHU_SERIES:
        branch = (thien_phu + offset) % 12
        _add_star(ordered, branch, name, "chính", _brightness(name, branch))


def _life_forward(year_can: int, gender: str) -> bool:
    """The life direction: thuận (forward) for dương-year males and âm-year females, else nghịch."""
    yang_year = year_can % 2 == 0
    male = gender.strip().lower() in ("nam", "male", "m")
    return (yang_year and male) or (not yang_year and not male)


def _support_star_branches(
    year_can: int,
    year_chi: int,
    hour_branch: int,
    month: int,
    gender: str,
) -> dict[str, int]:
    """``name -> branch`` for the trợ / sát tinh, in placement order.

    Split out of :func:`_place_support_stars` so the *names* are derivable without running a chart.
    Insertion order is the placement order and is load-bearing: a palace lists its stars in the order
    they were added, so re-ordering this dict re-orders the board.
    """
    loc_ton = _LOC_TON[year_can]
    khoi, viet = _KHOI_VIET[year_can]
    # Hỏa Tinh / Linh Tinh: from the tam-hợp khởi points, counted by the birth hour in the life
    # direction — Dương Nam / Âm Nữ count Hỏa thuận and Linh nghịch, Âm Nam / Dương Nữ the reverse.
    hoa_start, linh_start = _HOA_LINH_START[year_chi]
    hoa_step = 1 if _life_forward(year_can, gender) else -1
    return {
        "Lộc Tồn": loc_ton,
        "Kình Dương": (loc_ton + 1) % 12,
        "Đà La": (loc_ton - 1) % 12,
        "Văn Xương": (10 - hour_branch) % 12,
        "Văn Khúc": (4 + hour_branch) % 12,
        "Tả Phụ": (3 + month) % 12,
        "Hữu Bật": (11 - month) % 12,
        "Thiên Khôi": khoi,
        "Thiên Việt": viet,
        # Địa Không / Địa Kiếp: from Hợi, Kiếp thuận and Không nghịch by the birth hour.
        "Địa Kiếp": (11 + hour_branch) % 12,
        "Địa Không": (11 - hour_branch) % 12,
        "Hỏa Tinh": (hoa_start + hoa_step * hour_branch) % 12,
        "Linh Tinh": (linh_start - hoa_step * hour_branch) % 12,
        # Thiên Mã: fixed on a tứ-Sinh branch by the year branch's tam hợp.
        "Thiên Mã": _THIEN_MA[year_chi % 4],
    }


#: The fourteen trợ / sát tinh, in placement order. Derived from the placement function itself with
#: canonical arguments, so it cannot drift from what the engine actually places.
SUPPORT_STAR_NAMES: tuple[str, ...] = tuple(_support_star_branches(0, 0, 0, 1, "nam"))


def _place_support_stars(
    ordered: list[Palace],
    year_can: int,
    year_chi: int,
    hour_branch: int,
    month: int,
    day: int,
    menh: int,
    than: int,
    cuc: int,
    gender: str,
) -> None:
    for name, branch in _support_star_branches(year_can, year_chi, hour_branch, month,
                                               gender).items():
        _add_star(ordered, branch, name, "phụ", _aux_brightness(name, branch))

    _place_minor_stars(ordered, year_can, year_chi, hour_branch, month, day, menh, than)
    _place_vong_stars(ordered, year_can, year_chi, cuc, _LOC_TON[year_can], gender)
    _place_tuan_triet(ordered, year_can, year_chi)

    # Tứ Hóa attach to whichever palace holds their target star.
    for hoa in _hoa_placement(ordered, year_can):
        if hoa["branch"] >= 0:
            _add_star(ordered, hoa["branch"], f"{hoa['label']} ({hoa['star']})", "hóa")


def _minor_star_branches(
    year_can: int,
    year_chi: int,
    hour_branch: int,
    month: int,
    day: int,
    menh: int,
    than: int,
) -> dict[str, int]:
    """``name -> branch`` for the full set of phụ tinh, in placement order.

    Every rule here is the classical "an sao" placement and is cross-checked against a tuvi.vn
    reference chart (Đinh Mão, giờ Tỵ, âm nữ) — Đào Hoa, Hồng Loan, Thiên Khốc/Hư/Hình/Diêu, Tam
    Thai/Bát Tọa, Ân Quang/Thiên Quý, Long Trì/Phượng Các, Cô Thần/Quả Tú, Thiên La/Địa Võng and the
    rest all land where tuvi.vn puts them. ``month`` is 1-based; ``day`` is the lunar day.
    """
    d = day - 1  # zero-based offset used by the day-counted stars

    van_xuong = (10 - hour_branch) % 12
    van_khuc = (4 + hour_branch) % 12
    ta_phu = (3 + month) % 12
    huu_bat = (11 - month) % 12
    loc_ton = _LOC_TON[year_can]

    return {
        "Đào Hoa": _TAM_HOP_DAO_HOA[year_chi],
        "Hồng Loan": (3 - year_chi) % 12,
        "Thiên Hỷ": (9 - year_chi) % 12,
        "Thiên Khốc": (6 - year_chi) % 12,
        "Thiên Hư": (6 + year_chi) % 12,
        "Cô Thần": _MUA_CO_THAN[year_chi],
        "Quả Tú": _MUA_QUA_TU[year_chi],
        "Long Trì": (4 + year_chi) % 12,
        "Phượng Các": (10 - year_chi) % 12,
        "Hoa Cái": _TAM_HOP_HOA_CAI[year_chi],
        "Kiếp Sát": _TAM_HOP_KIEP_SAT[year_chi],
        "Phá Toái": _PHA_TOAI[year_chi],
        "Thiên Đức": (9 + year_chi) % 12,
        "Nguyệt Đức": (5 + year_chi) % 12,
        "Thiên Tài": (menh + year_chi) % 12,
        "Thiên Thọ": (than + year_chi) % 12,
        "Thiên Hình": (9 + (month - 1)) % 12,
        "Thiên Diêu": (1 + (month - 1)) % 12,
        "Thiên Y": (1 + (month - 1)) % 12,
        "Thiên Giải": (8 + (month - 1)) % 12,
        "Địa Giải": (7 + (month - 1)) % 12,
        "Giải Thần": (10 - (month - 1)) % 12,
        "Tam Thai": (ta_phu + d) % 12,
        "Bát Tọa": (huu_bat - d) % 12,
        "Ân Quang": (van_xuong + d - 1) % 12,
        "Thiên Quý": (van_khuc - d + 1) % 12,
        "Thiên Quan": _THIEN_QUAN[year_can],
        "Thiên Phúc": _THIEN_PHUC[year_can],
        "Thiên Trù": _THIEN_TRU[year_can],
        "Lưu Hà": _LUU_HA[year_can],
        "Thai Phụ": (6 + hour_branch) % 12,
        "Phong Cáo": (2 + hour_branch) % 12,
        "Thiên Không": (year_chi + 1) % 12,
        "Đẩu Quân": (year_chi - (month - 1) + hour_branch) % 12,
        "Thiên La": 4,
        "Địa Võng": 10,
        # Thiên Thương always sits on Nô Bộc, Thiên Sứ on Tật Ách (fixed offsets from Mệnh).
        "Thiên Thương": (menh - 7) % 12,
        "Thiên Sứ": (menh - 5) % 12,
        "Quốc Ấn": (loc_ton + 8) % 12,
        "Đường Phù": (loc_ton + 5) % 12,
    }


#: Every phụ tinh beyond the headline trợ / sát tinh, in placement order.
MINOR_STAR_NAMES: tuple[str, ...] = tuple(_minor_star_branches(0, 0, 0, 1, 1, 0, 0))


def _place_minor_stars(
    ordered: list[Palace],
    year_can: int,
    year_chi: int,
    hour_branch: int,
    month: int,
    day: int,
    menh: int,
    than: int,
) -> None:
    for name, branch in _minor_star_branches(year_can, year_chi, hour_branch, month, day,
                                             menh, than).items():
        _add_star(ordered, branch, name, "phụ", _aux_brightness(name, branch))


def _place_luu_stars(
    ordered: list[Palace], view_can: int, view_chi: int
) -> None:
    """Lưu tinh — the annual "flowing" stars for the viewing year, prefixed 'L.' and kind 'lưu'.

    They overlay the natal chart with the year's own Thái Tuế, Lộc Tồn/Kình/Đà, Tứ Hóa, Khôi/Việt,
    Xương/Khúc, Mã, Hồng Loan, Khốc/Hư and the twelve-star Thái Tuế cycle, so a reader can see the
    year (e.g. Bính Ngọ 2026) laid over the birth chart the way tuvi.vn shows it.
    """
    loc_ton = _LOC_TON[view_can]
    khoi, viet = _KHOI_VIET[view_can]
    simple = {
        "L.Lộc Tồn": loc_ton,
        "L.Kình Dương": (loc_ton + 1) % 12,
        "L.Đà La": (loc_ton - 1) % 12,
        "L.Thiên Khôi": khoi,
        "L.Thiên Việt": viet,
        "L.Văn Xương": _LUU_VAN_XUONG[view_can],
        "L.Văn Khúc": _LUU_VAN_KHUC[view_can],
        "L.Thiên Mã": _THIEN_MA[view_chi % 4],
        "L.Hồng Loan": (3 - view_chi) % 12,
        "L.Thiên Hỷ": (9 - view_chi) % 12,
        "L.Thiên Khốc": (6 - view_chi) % 12,
        "L.Thiên Hư": (6 + view_chi) % 12,
        "L.Kiếp Sát": _TAM_HOP_KIEP_SAT[view_chi],
    }
    for name, branch in simple.items():
        _add_star(ordered, branch, name, "lưu")

    # Lưu Tứ Hóa attach to whichever palace holds the viewing year's four transformed stars.
    for hoa in _hoa_placement(ordered, view_can):
        if hoa["branch"] >= 0:
            _add_star(ordered, hoa["branch"], f"L.{hoa['label']} ({hoa['star']})", "lưu")

    # Lưu Thái Tuế cycle — the twelve Thái Tuế stars laid from the viewing year's branch, thuận.
    for i, name in enumerate(_THAI_TUE):
        _add_star(ordered, (view_chi + i) % 12, f"L.{name}", "lưu")


def _cân_lượng(year_index: int, month: int, day: int, hour_branch: int) -> dict:
    """Bone weight (cân xương tính số) in lượng, summed across year, month, day and hour tables."""
    total = round(
        _WEIGHT_YEAR[year_index]
        + _WEIGHT_MONTH[month - 1]
        + _WEIGHT_DAY[day - 1]
        + _WEIGHT_HOUR[hour_branch],
        1,
    )
    luong = int(total)
    chi = int(round((total - luong) * 10))
    if chi:
        text = f"{luong} lượng {chi} chỉ" if luong else f"{chi} chỉ"
    else:
        text = f"{luong} lượng"
    return {"luong": total, "text": text}


def _lai_nhan_cung(palaces: list[Palace], year_can: int) -> str:
    """The 'Lai Nhân' palace: the palace whose Ngũ-Hổ-Độn stem equals the birth-year stem (Trung
    Châu). Prefer a non-Mệnh match when the stem repeats across two branches."""
    matches = [p for p in palaces if p.can == year_can]
    if not matches:
        return ""
    non_menh = [p for p in matches if p.name != "Mệnh"]
    return (non_menh or matches)[0].name


def _place_vong_stars(
    ordered: list[Palace], year_can: int, year_chi: int, cuc: int, loc_ton: int, gender: str
) -> None:
    """Place the three twelve-star cycles: Tràng Sinh, Thái Tuế and Bác Sĩ (Lộc Tồn)."""
    life_step = 1 if _life_forward(year_can, gender) else -1

    ts_start = _TRANG_SINH_START[cuc]
    for i, name in enumerate(_TRANG_SINH):
        _add_star(ordered, (ts_start + life_step * i) % 12, name, "vòng")

    for i, name in enumerate(_THAI_TUE):  # Thái Tuế always runs thuận from the year branch.
        _add_star(ordered, (year_chi + i) % 12, name, "vòng")

    # Vòng Bác Sĩ runs in the life direction (Dương Nam / Âm Nữ thuận), the same as Tràng Sinh above.
    bs_step = life_step
    for i, name in enumerate(_BAC_SI):
        _add_star(ordered, (loc_ton + bs_step * i) % 12, name, "vòng")


def _place_tuan_triet(ordered: list[Palace], year_can: int, year_chi: int) -> None:
    """Tuần Không (from the year's giáp decade) and Triệt Lộ (from the year stem), two branches each."""
    tuan_start = (year_chi - year_can + 10) % 12
    for b in (tuan_start, (tuan_start + 1) % 12):
        _add_star(ordered, b, "Tuần", "tuần")
    for b in _TRIET[year_can]:
        _add_star(ordered, b, "Triệt", "triệt")


# --- The canonical star universe -------------------------------------------------------------------
#
# Everything below is *derived* from the placement code above, never re-typed. That is the whole
# point: :mod:`fate_reader.aux_stars` has to be able to prove it covers every auxiliary star this
# engine really places, and a coverage audit against a hand-copied list proves nothing — it drifts
# silently the first time a star is added here and not there, which is exactly the direction that
# produces no error and no missing output.

#: The twelve vòng Tràng Sinh stages, in cycle order.
TRANG_SINH_NAMES: tuple[str, ...] = tuple(_TRANG_SINH)
#: The twelve vòng Thái Tuế stars, in cycle order.
THAI_TUE_NAMES: tuple[str, ...] = tuple(_THAI_TUE)
#: The twelve vòng Bác Sĩ stars, in cycle order.
BAC_SI_NAMES: tuple[str, ...] = tuple(_BAC_SI)
#: The two voids. Drawn as bars rather than stars, and never auxiliary stars.
VOID_NAMES: tuple[str, ...] = ("Tuần", "Triệt")
#: The four tứ hóa labels. A hóa reaches a palace as ``Hóa Lộc (Thái Âm)``; the label is the identity.
HOA_NAMES: tuple[str, ...] = tuple(_HOA_LABEL)

GROUP_TRO_SAT = "TRO_SAT_TINH"
GROUP_PHU_TINH = "PHU_TINH"
GROUP_VONG_TRANG_SINH = "VONG_TRANG_SINH"
GROUP_VONG_THAI_TUE = "VONG_THAI_TUE"
GROUP_VONG_BAC_SI = "VONG_BAC_SI"

#: Every **auxiliary** star the natal board carries, grouped by the placement family that puts it
#: there. "Auxiliary" here means exactly what it means on the board: not one of the fourteen chính
#: tinh, not a tứ hóa label, not a void bar, and not a lưu (viewing-year) overlay.
AUX_STAR_GROUPS: dict[str, tuple[str, ...]] = {
    GROUP_TRO_SAT: SUPPORT_STAR_NAMES,
    GROUP_PHU_TINH: MINOR_STAR_NAMES,
    GROUP_VONG_TRANG_SINH: TRANG_SINH_NAMES,
    GROUP_VONG_THAI_TUE: THAI_TUE_NAMES,
    GROUP_VONG_BAC_SI: BAC_SI_NAMES,
}

#: Flat, ordered, and the number the coverage audit counts against.
AUX_STAR_NAMES: tuple[str, ...] = tuple(
    name for group in AUX_STAR_GROUPS.values() for name in group)

#: ``star name -> group id``.
AUX_STAR_GROUP_OF: dict[str, str] = {
    name: group_id for group_id, names in AUX_STAR_GROUPS.items() for name in names}


def star_inventory() -> dict:
    """The engine's own answer to "which stars do you place, and how many of each kind?".

    Read by :mod:`fate_reader.aux_stars` and by the check tool, so the inventory a report quotes is
    the engine's, not a description of it.
    """
    return {
        "major": list(MAJOR_STAR_NAMES),
        "auxiliary": list(AUX_STAR_NAMES),
        "auxiliaryGroups": {group: list(names) for group, names in AUX_STAR_GROUPS.items()},
        "hoa": list(HOA_NAMES),
        "voids": list(VOID_NAMES),
        "counts": {
            "major": len(MAJOR_STAR_NAMES),
            "auxiliary": len(AUX_STAR_NAMES),
            "hoa": len(HOA_NAMES),
            "voids": len(VOID_NAMES),
            "total": len(MAJOR_STAR_NAMES) + len(AUX_STAR_NAMES) + len(HOA_NAMES)
                     + len(VOID_NAMES),
            **{group: len(names) for group, names in AUX_STAR_GROUPS.items()},
        },
    }


def _build_dai_van(
    palaces: list[Palace], cuc: int, year_can: int, gender: str, cach_cuc: list[dict]
) -> list[dict]:
    """Ten-year major periods, starting at Mệnh at age = cục, in the yin/yang + gender direction.

    Each period carries **its own stem** — the stem of its palace branch under Ngũ Hổ Độn, which is
    the only correct root for the period's tứ hóa. (The stem of the civil year the period happens to
    open in is *not* it: an interpretation built on that lands the wrong four transformations on the
    wrong palaces for nine periods out of ten.) The four hóa are resolved onto the palaces holding
    their target stars — in **both** layers, natal and đại vận — and any coincidence with the natal
    hóa is stated outright so a reading cannot miss it.

    **Ngũ Hổ Độn gives twelve palaces only ten stems, so exactly two pairs of palaces repeat one.**
    Those two đại vận therefore have *identical* tứ hóa, and when the repeated stem is the birth-year
    stem the set is the natal one as well — such a decade doubles what the chart already says instead
    of adding a new theme. ``sameTuHoaAs`` names the twin so a reading cannot present the two as
    unrelated phases, and the note on a natal-stem match spells out that **all four** hóa double, not
    just the Kỵ that happens to be easiest to notice.
    """
    yang_year = year_can % 2 == 0
    male = gender.strip().lower() in ("nam", "male", "m")
    forward = (yang_year and male) or (not yang_year and not male)
    step = 1 if forward else -1

    ordered = sorted(palaces, key=lambda p: p.branch)
    natal_hoa = _hoa_placement(ordered, year_can)

    menh_branch = palaces[0].branch
    periods = []
    for i in range(12):
        branch = (menh_branch + step * i) % 12
        palace = ordered[branch]
        start = cuc + i * 10
        chinh_tinh = [s["name"] for s in palace.stars if s["kind"] == "chính"]
        opposite = ordered[opposite_branch(branch)]
        borrowed = [s["name"] for s in opposite.stars if s["kind"] == "chính"]
        hoa = _hoa_placement(ordered, palace.can)
        # The second layer: where each hóa lands once the palaces are re-anchored on this period.
        for item in hoa:
            item["palaceByVan"] = (
                _layer_palace_name(ordered, item["branch"], branch) if item.get("branch", -1) >= 0 else ""
            )
        hoa_relations(hoa, menh_branch)
        notes = _hoa_overlap_notes(natal_hoa, hoa, "bản mệnh", "đại vận")
        notes.extend(_hoa_polarity_notes(ordered, hoa, f"đại vận {i + 1}"))
        # Whether this decade repeats the natal set is a *stem* comparison and nothing else. A
        # reading claimed a Giáp period carried "the same Nhâm set as the 14-23 period" — two
        # different stems, two different sets — because it was told the twin's index and left to
        # infer the rest. State the answer, both ways, so there is nothing to infer.
        same_as_natal = palace.can == year_can
        if same_as_natal:
            notes.insert(
                0,
                f"Can cung đại vận ({palace.can_name}) trùng can sinh ({CAN[year_can]}) — TOÀN BỘ tứ "
                "hóa của vận này trùng khít tứ hóa nguyên cục (cả Lộc, Quyền, Khoa lẫn Kỵ đều nhân "
                "đôi). Đây không phải một bộ ảnh hưởng mới, mà là bản chất sẵn có của lá số được "
                "khuếch đại.",
            )
        else:
            notes.insert(
                0,
                f"Can cung đại vận là {palace.can_name}, KHÁC can sinh ({CAN[year_can]}) — bộ tứ hóa "
                "của vận này là một bộ RIÊNG, không trùng bộ nguyên cục.",
            )
        cut = _blocked_by(ordered, branch)
        if cut:
            notes.append(f"Chính cung đại vận có {cut}")
        # A named formation sitting on the period's own Mệnh is the period's headline, so it is
        # attached here rather than left in the chart-wide list for a reader to rediscover. Only the
        # natal layer applies: the lưu formations belong to the viewing year, not to ten years.
        van_cach = [
            c for c in cach_cuc if c["branch"] == branch and c["layer"] == _LAYER_NATAL
        ]
        for item in van_cach:
            # Phase 3A.5: name dropped for the same reason as the annual note — a decade cách has no
            # PatternMatch behind it (Phase 3A builds natal only), so naming it here would be an
            # assertion no claim licenses. The geometry stays.
            notes.append(
                f"Cung Mệnh của đại vận này có tổ hợp sát tinh đáng chú ý ({item['basis']})"
            )
        periods.append(
            {
                "index": i + 1,
                "branch": branch,
                "branchName": CHI[branch],
                "can": palace.can_name,
                "canIndex": palace.can,
                # The stem is a **Tử Vi** quantity: Ngũ Hổ Độn from the year stem, fixed by the
                # branch, and the root of this period's tứ hóa. It is not a Bát Tự luck pillar and
                # must never be read against the nhật chủ — the layer is named on the object, and
                # the value itself is a typed ZiWeiPalaceStem that the Bát Tự layer refuses.
                "stemLayer": ZIWEI_LAYER,
                "palace": palace.name,
                "startAge": start,
                "endAge": start + 9,
                "stars": chinh_tinh,
                "voChinhDieu": not chinh_tinh,
                "borrowedFrom": CHI[opposite.branch] if not chinh_tinh else "",
                "borrowedStars": borrowed if not chinh_tinh else [],
                "tuHoa": hoa,
                "menhBranch": branch,
                "menhPalace": palace.name,
                "sameStemAsNatal": same_as_natal,
                "natalCan": CAN[year_can],
                # The finished twelve cung hạn of this decade, in branch order. One table, computed
                # by :func:`layer_palace_name`, used by every sentence that names a palace inside the
                # period — heading, hóa lines and the year-by-year lines alike. A reading once
                # labelled the heading nghịch and the year lines thuận inside a single section; with
                # the table handed over there is nothing left to derive in either place.
                "hanPalaces": [
                    {
                        "branch": b,
                        "branchName": CHI[b],
                        "hanPalace": layer_palace_name(b, branch),
                        "natalPalace": ordered[b].name,
                    }
                    for b in range(12)
                ],
                "cachCucSatTinh": van_cach,
                "tuHoaNotes": notes,
                "tuHoaVariance": _hoa_variance(ordered, palace.can),
                "sameTuHoaAs": [],
            }
        )

    # Two palaces out of twelve always share a stem under Ngũ Hổ Độn, so two pairs of periods share a
    # tứ hóa set exactly. Link them both ways, and carry the twin's stem and age span with the link:
    # an index on its own is what let a reading name the wrong decade and the wrong stem in one
    # sentence.
    for a in periods:
        twins = [b for b in periods if b is not a and b["canIndex"] == a["canIndex"]]
        a["sameTuHoaAs"] = [b["index"] for b in twins]
        a["sameTuHoaAsDetail"] = [
            {
                "index": b["index"],
                "can": b["can"],
                "startAge": b["startAge"],
                "endAge": b["endAge"],
                "palace": b["palace"],
                "branchName": b["branchName"],
            }
            for b in twins
        ]
    return periods


def _element_balance(pillars: list[dict], cuc: int) -> dict:
    """Tally the five elements across the **bát tự** — the four pillars' stems plus every hidden stem
    (tàng can) inside their branches. This is the person's real ngũ hành, unlike the old star-nature
    count which was identical on every chart. The cục element is reported alongside for context but is
    deliberately kept out of the tally, which is pure Tứ Trụ.

    The tally alone is an **inventory**: it says how many characters of each element the chart holds
    and nothing else. Everything a reader can use — which relation each element is to them, whether
    the day master is actually strong, and which pairs of facts may not be split — comes from the
    thập thần layer added below (``tenGods``, ``tenGodCounts``, ``dayMaster``, ``locks``).

    **The counts and the strengths are separate columns and are named so.** ``counts`` /
    ``elementOccurrenceCount`` and ``tenGodCounts`` / ``tenGodOccurrenceCount`` are tallies;
    ``dayMasterStrength`` and ``tenGodStrength`` are verdicts from
    :mod:`fate_reader.strength`, each stamped with the rule id that produced it. The engine used to
    hold only the first pair and print the second pair's vocabulary — "Tỷ Kiếp vượng … Tài nhược"
    computed from ``4 >= 2 * 2`` — which is a count wearing the clothes of a calculation. It is no
    longer possible to obtain those words from this function without a verdict behind them.
    """
    counts = {e: 0 for e in ELEMENTS}
    for pillar in pillars:
        counts[_CAN_ELEMENT[pillar["canIndex"]]] += 1
        for hidden in _TANG_CAN[pillar["chiIndex"]]:
            counts[_CAN_ELEMENT[hidden]] += 1

    total = sum(counts.values()) or 1
    ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    strongest = ranked[0][0]
    weakest = ranked[-1][0]
    notes = []
    for element, n in ranked:
        share = n / total
        if n == 0:
            notes.append(f"không có {element}")
        elif share >= 0.30:
            notes.append(f"nhiều {element}")
        elif share <= 0.10:
            notes.append(f"thiếu {element}")
    day_can = pillars[2]["canIndex"] if len(pillars) > 2 else 0
    ten_gods = _ten_gods(day_can)
    god_counts: dict[str, int] = {god: 0 for god in TEN_GOD_ORDER}
    for element, n in counts.items():
        god_counts[ten_gods[element]] += n
    day_master = _day_master_state(pillars, ten_gods)
    # The strength layer. Separate from every count above, computed from the seasonal table and the
    # tàng can rather than from the tally, and stamped with the rule id that produced it — see
    # fate_reader.strength for why the two columns may never be collapsed into one.
    day_master_strength = _strength_rules.day_master_strength(
        pillars, counts.get(_CAN_ELEMENT[day_can], 0)
    )
    ten_god_strength = _strength_rules.ten_god_strength(pillars, ten_gods, counts)
    return {
        "counts": counts,
        # The same numbers under the name that says what they are. ``counts`` is kept because the
        # browser, the PDF and the compare view all read it; the explicit name is what new code
        # should use, so no future reader has to guess whether a "count" is a strength.
        "elementOccurrenceCount": dict(counts),
        "strongest": strongest,
        "weakest": weakest,
        "notes": notes,
        "cucElement": {2: "Thủy", 3: "Mộc", 4: "Kim", 5: "Thổ", 6: "Hỏa"}[cuc],
        # The interpretive column. Everything above is an inventory; these are what the counts MEAN
        # for this person, and the reading layers are required to go through them — see _ten_gods.
        "tenGods": ten_gods,
        "tenGodCounts": god_counts,
        "tenGodOccurrenceCount": dict(god_counts),
        # The stem-level column: every thiên can as its precise label seen from this day master.
        # Rendered by the engine so no layer has to derive it, and so the same stem can never be
        # labelled two ways in one document — see ``stem_ten_god``. Each entry carries the
        # language-independent canonical ``id`` alongside the Vietnamese display, and the ruleset it
        # came from is stamped beside it, so a label in a shipped reading can always be traced to a
        # locked version rather than to whoever wrote the sentence.
        "stemTenGods": stem_ten_god_table(day_can),
        "stemTenGodRuleset": {
            "version": _ten_gods_table.RULESET_VERSION,
            "status": _ten_gods_table.RULESET_STATUS,
            "combinations": _ten_gods_table.RULESET_SOURCE["combinations"],
        },
        "dayMaster": day_master,
        # **The strength column — the only source of the words vượng/nhược.** Each verdict carries
        # its gates, its evidence and its ``strengthRuleId``; ``strength.word()`` refuses to render
        # the word for anything that does not.
        "dayMasterStrength": day_master_strength,
        "tenGodStrength": ten_god_strength,
        "strengthRuleset": _strength_rules.ruleset_dict(),
        "locks": _reading_locks(
            counts, ten_gods, god_counts, day_master, ten_god_strength, day_master_strength
        ),
    }


# --- Thập thần: turning the inventory into a status ----------------------------------------------
#
# The element tally above answers exactly one question — how many characters of each element the tứ
# trụ holds — and the interpretation layers were reading it as though it answered a different one:
# which elements are strong, and what that means for this person. "Thủy 0" was rendered as "you have
# no groundwater to recover from", which is a claim about *recovery*; the number only says there is
# no Ấn, i.e. no source that feeds and hands down to you. A person can have no Ấn at all and still
# recover perfectly well, through their own root — which is precisely the chart that exposed this.
#
# The obvious repair — weighting tàng can and pillar position — was considered and **rejected**: it
# needs at least four contested parameters, and on the chart that raised this, Kim and Thổ both come
# from the same two Tỵ, so their ratio swings from 5.5× to 2.07× on the residual-khí weight alone.
# The result would track the parameter set, not the chart.
#
# Thập thần needs no parameter. Given the day stem, each element's relation to it is fixed and
# determinate, and that relation is the thing a reader can actually use. One extra column turns the
# table from meaningless-to-the-reader into readable, which is the highest value-for-cost change
# available here.
TEN_GOD_ORDER = ["Tỷ Kiếp", "Thực Thương", "Tài", "Quan Sát", "Ấn"]

# What each relation is, in one plain line — carried into the prompt so the reading layers describe
# the relation rather than re-inventing it (and so "no Ấn" can never again become "no recovery").
TEN_GOD_MEANING = {
    "Tỷ Kiếp": "chính mình và người ngang hàng — sức tự thân, anh em, đồng nghiệp, người cùng chia phần",
    "Thực Thương": "cái mình làm ra — diễn đạt, sáng tạo, sản phẩm, sức bung ra ngoài",
    "Tài": "cái mình nắm được — tiền bạc, tài sản, thứ mình quản lý",
    "Quan Sát": "cái quản mình — kỷ luật, trách nhiệm, áp lực, khuôn khổ bên ngoài",
    "Ấn": "cái nuôi mình — được truyền lại, được nâng đỡ, học hành, chỗ dựa",
}

# Sinh (generating) and khắc (controlling) cycles, as element → element.
_SINH = {"Mộc": "Hỏa", "Hỏa": "Thổ", "Thổ": "Kim", "Kim": "Thủy", "Thủy": "Mộc"}
_KHAC = {"Mộc": "Thổ", "Thổ": "Thủy", "Thủy": "Hỏa", "Hỏa": "Kim", "Kim": "Mộc"}


# --- Thập thần at the STEM level: the one table, and the only place a label may come from ---------
#
# The grouped column above (``_ten_gods``) is deliberately polarity-free, because an *element tally*
# carries no polarity: "Thổ 2" is two Thổ characters, some yin and some yang, so splitting it into
# Chính Tài / Thiên Tài would invent precision the number does not have.
#
# A **stem** is a different matter. Given the day master, the label of a named stem — the stem of a
# Bát Tự luck pillar, of a year, of a pillar — is fully determinate: same polarity is the thiên/偏
# side, opposite polarity the chính/正 side, and no school places it differently. That determinacy is
# exactly what was missing: nothing rendered these labels, so the text layer wrote them itself, and a
# single shipped reading called Kỷ "Thiên Tài" on two pages and "Chính Tài" on two others — the same
# stem, two labels, in one document. A fact that only exists as prose can disagree with itself.
#
# **The rule now lives in one place and it is not here.** ``ten_gods.py`` holds the locked, versioned
# canonical table (``BAZI_TEN_GODS_CANONICAL_v1.0``): all 100 combinations written out, keyed on a
# language-independent id, verified at import against an independent derivation, with no fallback.
# The functions below are the thin Vietnamese-label view of it that the rest of this module and the
# reading layers already speak. Reimplementing the rule here — which is what this file used to do —
# is precisely how two "single sources of truth" come to disagree, so it does not.

#: The ten precise labels, in the canonical order of the relation they name.
STEM_TEN_GOD_ORDER = tuple(_ten_gods_table.LABELS[i]["vi"] for i in _ten_gods_table.TEN_GOD_IDS)

#: Which grouped relation each precise label belongs to, so the two columns can never drift apart.
STEM_TEN_GOD_GROUP = {
    entry["vi"]: entry["groupVi"] for entry in _ten_gods_table.LABELS.values()
}

#: Alternative names a reading may legitimately use for a precise label. Kept here so the validator
#: accepts a synonym instead of "correcting" a right answer into a different right answer.
STEM_TEN_GOD_ALIASES = {
    "Thiên Quan": "Thất Sát",
    "Kiêu Thần": "Thiên Ấn",
}


def stem_ten_god(day_can: str | int, other_can: str | int) -> str:
    """The precise thập thần label of ``other_can`` seen from ``day_can``.

    A read of the locked canonical table, never a calculation: same polarity → the thiên/偏 side,
    opposite polarity → the chính/正 side. Accepts either a stem name ("Ất") or its index, and
    raises ``ten_gods.TenGodLookupError`` for anything else rather than returning a guess.
    """
    return _ten_gods_table.label(_ten_gods_table.lookup(day_can, other_can))


def stem_ten_god_id(day_can: str | int, other_can: str | int) -> str:
    """The language-independent canonical id — what structured data and prompts should carry."""
    return _ten_gods_table.lookup(day_can, other_can)


def stem_ten_god_table(day_can: str | int) -> dict:
    """All ten stems for one day master as ``{stem: {"id", "label", "group", "groupId"}}``.

    ``id`` is the fact; ``label`` and ``group`` are its Vietnamese display. Both travel together so
    a consumer can render the reader's language without ever keying on it.
    """
    return _ten_gods_table.table_for(day_can)

# Vòng trường sinh of the ten THIÊN CAN (distinct from _TRANG_SINH_START above, which is keyed on the
# Cục for the tử vi board). Yang stems run thuận from their Trường Sinh branch, yin stems nghịch —
# the classic table. It is used for two parameter-free facts only: what stage the day stem stands at
# in the month branch (nguyệt lệnh), and what stage it stands at in each branch it is rooted in.
_CAN_TRUONG_SINH = {
    0: (11, 1), 1: (6, -1),    # Giáp → Hợi thuận · Ất → Ngọ nghịch
    2: (2, 1), 3: (9, -1),     # Bính → Dần thuận · Đinh → Dậu nghịch
    4: (2, 1), 5: (9, -1),     # Mậu → Dần thuận · Kỷ → Dậu nghịch
    6: (5, 1), 7: (0, -1),     # Canh → Tỵ thuận · Tân → Tý nghịch
    8: (8, 1), 9: (3, -1),     # Nhâm → Thân thuận · Quý → Mão nghịch
}

# The stages at which a stem is being held up by the branch it stands on. Used only to say whether
# the month branch supports the day master, which is a statement about the table, not a score.
_STRONG_STAGES = ("Trường Sinh", "Quan Đới", "Lâm Quan", "Đế Vượng")


def _ten_gods(day_can: int) -> dict:
    """Each of the five elements as its relation to the day master — the thập thần column.

    Grouped (Tỷ Kiếp rather than Tỷ Kiên/Kiếp Tài, Tài rather than Chính Tài/Thiên Tài) because the
    element tally does not carry polarity: a count of "Thổ 2" is two Thổ characters, some yin and
    some yang, so splitting the label would be inventing precision the number does not have.
    """
    self_element = _CAN_ELEMENT[day_can]
    return {
        self_element: "Tỷ Kiếp",
        _SINH[self_element]: "Thực Thương",
        _KHAC[self_element]: "Tài",
        # what controls me, and what generates me
        next(e for e, t in _KHAC.items() if t == self_element): "Quan Sát",
        next(e for e, t in _SINH.items() if t == self_element): "Ấn",
    }


def _can_stage(can: int, branch: int) -> str:
    """Where a thiên can stands in the vòng trường sinh of a địa chi (e.g. Ất tại Tỵ → Mộc Dục)."""
    start, direction = _CAN_TRUONG_SINH[can % 10]
    return _TRANG_SINH[((branch - start) * direction) % 12]


def _day_master_state(pillars: list[dict], ten_gods: dict) -> dict:
    """The three parameter-free facts about the day master: who it is, what the month does to it, and
    whether it is rooted.

    All three are read straight off standard tables — no weights, no thresholds — so two readers of
    the same chart get the same answer. Together they are what the counts alone cannot say: whether
    this person's strength is real, and where it comes from when there is no Ấn to supply it.
    """
    if len(pillars) < 3:
        return {}
    day = pillars[2]
    day_can = day["canIndex"]
    element = _CAN_ELEMENT[day_can]
    month_branch = pillars[1]["chiIndex"]
    month_stage = _can_stage(day_can, month_branch)
    month_god = ten_gods[_CHI_ELEMENT[month_branch]]
    month_supports = month_stage in _STRONG_STAGES or month_god in ("Tỷ Kiếp", "Ấn")

    roots = []
    for pillar in pillars:
        if any(_CAN_ELEMENT[hidden] == element for hidden in _TANG_CAN[pillar["chiIndex"]]):
            roots.append(
                {
                    "pillar": pillar["label"],
                    "branch": CHI[pillar["chiIndex"]],
                    "stage": _can_stage(day_can, pillar["chiIndex"]),
                }
            )
    strong_roots = [r for r in roots if r["stage"] in _STRONG_STAGES]

    if roots:
        where = ", ".join(f"{r['branch']} ({r['pillar']}, {r['stage']})" for r in roots)
        root_note = (
            f"Thông căn: {CAN[day_can]} có gốc tại {where} — "
            + ("gốc chắc" if strong_roots else "có gốc nhưng không phải gốc mạnh")
            + "."
        )
        root_short = (
            ("gốc chắc tại " if strong_roots else "có gốc tại ")
            + ", ".join(sorted({r["branch"] for r in roots}))
        )
    else:
        root_note = f"Không thông căn: {CAN[day_can]} không có gốc trong bốn địa chi."
        root_short = "không có gốc trong bốn địa chi"

    return {
        "can": CAN[day_can],
        "element": element,
        "monthBranch": CHI[month_branch],
        "monthStage": month_stage,
        "monthGod": month_god,
        "monthSupports": month_supports,
        "monthNote": (
            f"Nguyệt lệnh {CHI[month_branch]}, {CAN[day_can]} tại đó là {month_stage} — nguyệt lệnh "
            + ("có nâng nhật chủ" if month_supports else "không nâng nhật chủ")
            + "."
        ),
        "roots": roots,
        "rooted": bool(roots),
        "stronglyRooted": bool(strong_roots),
        "rootNote": root_note,
        "rootShort": root_short,
    }


def _reading_locks(
    counts: dict,
    ten_gods: dict,
    god_counts: dict,
    day_master: dict,
    ten_god_strength: dict | None = None,
    day_master_strength: dict | None = None,
) -> list[dict]:
    """The deterministic constraints the interpretation layers must obey on THIS chart.

    Written by the engine rather than left to the prompt, because the failure being fixed was not a
    missing instruction — it was the reading taking the half of a fact that sounded good and dropping
    the other half. Both halves come out of the same tally, so the engine emits them together and the
    reading layers may not use one without the other.

    Each lock also carries **where it may be spoken**. A lock is a constraint on what a section may
    *contradict*, not a line every section must recite — and read as the latter it wrecked a
    reading: "Tỷ Kiếp vượng, Tài nhược, tiền chung phải ghi rõ phần chia" came back more than
    fifteen times, in the health section, the children section and the property section alike, until
    the genuinely per-palace observations were drowned by one repeated sentence. ``say`` names the
    sections where the lock is the subject; ``topic`` is what a *different* section must actually be
    discussing before it may raise it anyway. ``"bazi"`` stands for the element/thập thần layer,
    which is not one of the eleven aspects.

    **A lock that uses a strength word carries the rule id that produced it.** The pair lock below
    used to read ``peers >= wealth * 2``, i.e. it compared two tallies and printed the verdict
    vocabulary — the exact confusion :mod:`fate_reader.strength` exists to end. It now fires off the
    strength verdicts, quotes their gates, and is stamped with ``strengthRuleId``; the assertion at
    the end of this function makes that structural rather than a convention.
    """
    locks: list[dict] = []
    if not day_master:
        return locks
    element_of = {god: element for element, god in ten_gods.items()}
    strengths = ten_god_strength or {}

    if god_counts.get("Ấn", 0) == 0:
        recovery = (
            f"nhật chủ {day_master['can']} thông căn ({day_master['rootShort']}) nên sức hồi có "
            "thật, nhưng đến từ chính mình và người ngang hàng, không đến từ nguồn được truyền lại"
            if day_master.get("rooted")
            else "và nhật chủ cũng không thông căn, nên sức hồi phải tự dựng chứ không có sẵn"
        )
        locks.append(
            {
                "code": "no_an",
                "say": ("bazi", "tong_quan", "phuc_duc", "gia_dinh"),
                "topic": "chỗ dựa, nguồn được truyền lại, sức tự hồi",
                "vi": (
                    f"Không có Ấn ({element_of.get('Ấn', '')} = 0): nghĩa là KHÔNG có nguồn được "
                    f"nuôi, được truyền lại, được nâng đỡ — {recovery}. TUYỆT ĐỐI không được dịch "
                    "thành 'không có sức phục hồi', 'không tự hồi lại được' hay bất kỳ biến thể nào "
                    "của ý đó."
                ),
            }
        )

    # The pair lock. Its condition is now a comparison of two **verdicts**, each with three gates
    # behind it, and it declines to fire at all when the strength layer is unavailable — silence is
    # the correct output when the rule cannot be run, where the old code would still have compared
    # the counts and still have printed the words.
    peers_verdict = strengths.get("Tỷ Kiếp")
    wealth_verdict = strengths.get("Tài")
    if peers_verdict and wealth_verdict:
        gap = peers_verdict["rank"] - wealth_verdict["rank"]
        if peers_verdict["rank"] >= 2 and gap >= 2:
            peers_word = _strength_rules.word(peers_verdict)
            wealth_word = _strength_rules.word(wealth_verdict)
            locks.append(
                {
                    "code": "peers_over_wealth",
                    "say": ("bazi", "tai_bach"),
                    "topic": "tiền chung, hùn hạp, phần chia với người ngang hàng",
                    # The rule id travels with the lock, so a sentence in a shipped reading can be
                    # traced back to the ruleset that licensed its adjective.
                    "strengthRuleId": peers_verdict["strengthRuleId"],
                    "vi": (
                        f"Tỷ Kiếp {peers_word} đi kèm Tài {wealth_word} — phán định của bộ quy tắc "
                        f"{peers_verdict['strengthRuleId']}, KHÔNG suy từ số đếm. "
                        f"Tỷ Kiếp ({element_of.get('Tỷ Kiếp', '')}): "
                        f"{_strength_rules.summary_text(peers_verdict)}. "
                        f"Tài ({element_of.get('Tài', '')}): "
                        f"{_strength_rules.summary_text(wealth_verdict)}. "
                        f"Số đếm chữ đi kèm để tham chiếu, không phải căn cứ: "
                        f"{element_of.get('Tỷ Kiếp', '')} = {god_counts.get('Tỷ Kiếp', 0)}, "
                        f"{element_of.get('Tài', '')} = {god_counts.get('Tài', 0)}. "
                        "Đây là một cách cục có cảnh báo riêng về tiền chung, hùn hạp và phần chia "
                        "với người ngang hàng. HAI VẾ NÀY ĐẾN TỪ CÙNG MỘT DỮ KIỆN — lấy cả hai hoặc "
                        "không lấy vế nào; không được lấy vế 'sức tự thân mạnh' nghe thuận rồi bỏ "
                        "vế còn lại."
                    ),
                }
            )

    if day_master.get("rooted") and not day_master.get("monthSupports"):
        locks.append(
            {
                "code": "rooted_not_seasonal",
                "say": ("bazi", "tong_quan", "suc_khoe"),
                "topic": "sức bền, mùa thuận hay không thuận, sức tự hồi",
                "vi": (
                    f"{day_master['monthNote']} {day_master['rootNote']} Hai điều đó cùng đúng: "
                    "không được nguyệt lệnh nâng KHÔNG phải là yếu, vì gốc vẫn còn. Đọc là một gốc "
                    "chắc trong một mùa không thuận, không phải một thân sắp cạn."
                ),
            }
        )

    # The structural half of the fix: a lock may not use the strength vocabulary unless it names the
    # rule that produced it. Checked here, on the way out, so a future edit that writes "vượng" into
    # a lock string fails immediately instead of shipping another untraceable verdict.
    for lock in locks:
        _assert_strength_traceable(lock["vi"], lock.get("strengthRuleId"), lock["code"])
    return locks


#: The controlled vocabulary. A sentence the engine emits may contain one of these words only when it
#: also names a strength rule id — see :func:`_assert_strength_traceable`.
_STRENGTH_WORDS = ("vượng", "nhược")

#: Words that merely *contain* a strength word without being one. ``Đế Vượng`` is a stage of the vòng
#: trường sinh — the name of a cell in a standard table, not a verdict about anything — and it turns
#: up inside ``monthNote``/``rootNote`` on perfectly ordinary charts. Masked before the scan so the
#: guard fires on the claim and not on the noun.
_STRENGTH_WORD_EXEMPT = ("đế vượng",)


def _assert_strength_traceable(text: str, rule_id: str | None, where: str) -> None:
    """Raise unless a sentence using a strength word also carries the rule that licensed it."""
    lowered = (text or "").lower()
    for exempt in _STRENGTH_WORD_EXEMPT:
        lowered = lowered.replace(exempt, "")
    used = [w for w in _STRENGTH_WORDS if w in lowered]
    if not used:
        return
    if rule_id in _strength_rules.RULE_IDS and str(rule_id) in text:
        return
    raise _strength_rules.StrengthRuleError(
        f"STRENGTH_RULE_ERROR: {where} dùng chữ {'/'.join(used)} mà không kèm strength_rule_id — "
        f"chữ mạnh yếu chỉ được sinh từ {_strength_rules.RULESET_VERSION}, không suy từ số đếm"
    )


# LEGACY — ``patterns.LEGACY_REGRESSION_COMPARISON_ONLY`` since Phase 3A.5.
#
# The classic tam-hợp groupings, read off the Mệnh's own trine (branch, ±4) and its facing palace.
# This was the app's original cách cục detector and it is **no longer a production source**: cách cục
# now come from ``fate_reader.patterns``, which anchors on every axis of the board rather than on
# Mệnh alone, and each one arrives with a PatternClaim behind it. Kept so the Phase 3A.5 package can
# diff the two engines and report where they disagree; where they do, the Pattern Engine wins.
# ``llm._structure_lines`` no longer reads it, and a test asserts these names cannot reach the brief.
_CACH_CUC = {
    "Sát Phá Tham": ("Thất Sát", "Phá Quân", "Tham Lang"),
    "Cơ Nguyệt Đồng Lương": ("Thiên Cơ", "Thái Âm", "Thiên Đồng", "Thiên Lương"),
    "Tử Phủ Vũ Tướng": ("Tử Vi", "Thiên Phủ", "Vũ Khúc", "Thiên Tướng"),
    "Cự Nhật": ("Cự Môn", "Thái Dương"),
}

# Pairs that mean something specific when one sits either side of a palace (giáp cách). Kình Dương
# and Đà La always flank Lộc Tồn, so a Mệnh next to Lộc Tồn is squeezed by both — a hard, load-bearing
# fact about the chart that no star list makes obvious.
_GIAP_PAIRS = (
    ("Kình Dương", "Đà La", "giáp Kình Đà"),
    ("Địa Không", "Địa Kiếp", "giáp Không Kiếp"),
    ("Hỏa Tinh", "Linh Tinh", "giáp Hỏa Linh"),
    ("Tả Phụ", "Hữu Bật", "giáp Tả Hữu"),
    ("Văn Xương", "Văn Khúc", "giáp Xương Khúc"),
    ("Thiên Khôi", "Thiên Việt", "giáp Khôi Việt"),
)

_SAT_TINH = (
    "Kình Dương", "Đà La", "Hỏa Tinh", "Linh Tinh", "Địa Không", "Địa Kiếp", "Thiên Hình",
    "Kiếp Sát", "Thiên Riêu", "Thiên Diêu",
)

# Palaces that face outward: what happens away from the desk, through other people. A natal Hóa Lộc
# or Hóa Quyền sitting in one of them says the chart's results are produced *outside* the org chart —
# partners, counterparties, the world — and that changes what a cách cục conclusion means. Cơ Nguyệt
# Đồng Lương read straight says "thrive inside a system"; with Lộc/Quyền out here, the same stars are
# doing their work in negotiation and alliance, not in a promotion ladder. The engine states the
# placement so the reading weighs it, rather than reciting the cách's stock career advice.
_OUTWARD_PALACES = ("Thiên Di", "Nô Bộc")
_OUTWARD_HOA = ("Hóa Lộc", "Hóa Quyền")

# Read at the Thân palace, which governs the second half of life. The plain sát tinh list is joined
# by Thiên Không and Phá Toái: they are the "it evaporated" / "it broke apart" stars, mild noise in a
# salaried, colleague-shaped life and a real hazard once the same palace is describing partners and
# deals. Naming them here does not change what _SAT_TINH means anywhere else in the chart.
_THAN_RISK_TINH = _SAT_TINH + ("Thiên Không", "Phá Toái")


def _cach_cuc(ordered: list[Palace], menh: int) -> list[dict]:
    """Which classic tam-hợp groupings the Mệnh trine plus its facing palace assemble.

    A star can be in that trine in two different ways, and conflating them is what let a reading
    contradict itself inside one chart. A vô-chính-diệu palace in the trine is read through the chính
    tinh it **borrows** from the palace facing it — the money section duly borrowed Thái Âm to read a
    vô-chính-diệu Tài Bạch — while the cách cục section, counting only stars actually placed in the
    trine, reported the same Thái Âm as simply "missing". Same chart, same palace, present in one
    paragraph and absent in the next.

    Both facts are now stated separately instead of one silently overwriting the other:

    - ``found`` — members actually placed in the trine or its facing palace;
    - ``borrowedOnly`` — members that reach it only on loan, each with the vô-chính-diệu palace that
      borrows it and the palace that lends it;
    - ``missing`` — members that are nowhere in either.

    ``complete`` stays **placed-only**, which is the common school's rule: a borrowed star reads the
    affairs of the palace that borrows it but does not assemble a cách, because a cách wants stars
    genuinely an there rather than light shining across from the opposite palace.
    ``completeWithBorrowed`` records the other reading. Keeping both lets the brief require the
    reading to *say* which rule it is applying, instead of asserting an absence it elsewhere denies.
    """
    branches = [menh, *tam_hop_branches(menh), opposite_branch(menh)]
    placed = {
        s["name"]
        for b in branches
        for s in ordered[b].stars
        if s["kind"] == "chính"
    }
    lent: dict[str, dict] = {}
    for b in branches:
        if any(s["kind"] == "chính" for s in ordered[b].stars):
            continue
        source = opposite_branch(b)
        for s in ordered[source].stars:
            if s["kind"] != "chính" or s["name"] in placed:
                continue
            lent.setdefault(
                s["name"],
                {
                    "star": s["name"],
                    "viaPalace": ordered[b].name,
                    "viaBranch": CHI[b],
                    "fromPalace": ordered[source].name,
                    "fromBranch": CHI[source],
                },
            )
    out = []
    for name, members in _CACH_CUC.items():
        have = [m for m in members if m in placed]
        borrowed = [lent[m] for m in members if m not in placed and m in lent]
        if len(have) + len(borrowed) < 2:
            continue
        out.append(
            {
                "name": name,
                "found": have,
                "borrowedOnly": borrowed,
                "missing": [m for m in members if m not in placed and m not in lent],
                "complete": len(have) == len(members),
                "completeWithBorrowed": len(have) + len(borrowed) == len(members),
            }
        )
    return out


# The four families the fourteen chính tinh fall into. Unlike ``_CACH_CUC``, which asks what the
# *Mệnh trine* assembles, this asks where each family sits **anywhere on the chart** — because a
# complete family occupying one tam hợp is a structural fact about the whole life, and which of the
# two big families is blocked by Tuần/Triệt and which runs clear says more about where results come
# from than any single hóa does.
#
# This was a reported gap: a chart had Sát Phá Tham complete across Tật Ách, Điền Trạch and Huynh Đệ
# with two of those three palaces cut (Triệt on one, Tuần on the other), and Tử Phủ Vũ Tướng Liêm
# complete across Nô Bộc, Tử Tức and Phụ Mẫu with nothing cutting any of them — and no section of the
# reading said so, though it is a far stronger argument for "results arrive through other people"
# than the single hóa the reading actually leaned on.
_CHINH_TINH_FAMILIES = {
    "Sát Phá Tham": ("Thất Sát", "Phá Quân", "Tham Lang"),
    "Tử Phủ Vũ Tướng Liêm": ("Tử Vi", "Thiên Phủ", "Vũ Khúc", "Thiên Tướng", "Liêm Trinh"),
    "Cơ Nguyệt Đồng Lương": ("Thiên Cơ", "Thái Âm", "Thiên Đồng", "Thiên Lương"),
    "Cự Nhật": ("Cự Môn", "Thái Dương"),
}


def _chinh_tinh_families(ordered: list[Palace], menh: int) -> list[dict]:
    """LEGACY — ``patterns.LEGACY_REGRESSION_COMPARISON_ONLY`` since Phase 3A.5. Not production.

    Where each chính-tinh family sits chart-wide, whether it is complete and what cuts it.

    **Its notion of "complete" is the one Phase 3A ruled out**: the member stars are matched anywhere
    on the board, with `sameTrine` reported afterwards as a separate flag rather than required. "The
    stars exist somewhere on this chart" is true of all fourteen chính tinh on every chart, so it
    cannot be what makes a cách — and this fed the LLM brief until the cut-over. `patterns.py`
    publishes it under ``unsupported_named_patterns`` and detects nothing from it. Kept only so the
    Phase 3A.5 package can diff the two and show where they disagreed.
    """
    out: list[dict] = []
    for name, members in _CHINH_TINH_FAMILIES.items():
        found: list[dict] = []
        for star in members:
            host = next((p for p in ordered if any(s["name"] == star for s in p.stars)), None)
            if host is None:
                continue
            found.append(
                {
                    "star": star,
                    "palace": host.name,
                    "branchName": CHI[host.branch],
                    "branch": host.branch,
                    "bright": _brightness(star, host.branch),
                    "blockedBy": _blocked_by(ordered, host.branch),
                    "relMenh": branch_relation(host.branch, menh),
                }
            )
        if not found:
            continue
        branches = sorted({f["branch"] for f in found})
        # Tam hợp triads are exactly the branches sharing a remainder mod 4 (Thân·Tý·Thìn, …).
        same_trine = len({b % 4 for b in branches}) == 1
        out.append(
            {
                "name": name,
                "members": found,
                "complete": len(found) == len(members),
                "missing": [m for m in members if all(f["star"] != m for f in found)],
                "sameTrine": same_trine,
                "branchNames": [CHI[b] for b in branches],
                "blockedPalaces": [
                    f"{f['palace']} ({f['branchName']}) — {f['blockedBy']}"
                    for f in found
                    if f["blockedBy"]
                ],
            }
        )
    return out


def _palace_relations(ordered: list[Palace]) -> list[dict]:
    """The finished xung / tam hợp table for all twelve palaces — computed once, never re-derived."""
    return [
        {
            "palace": p.name,
            "branchName": CHI[p.branch],
            "branch": p.branch,
            "xungPalace": ordered[opposite_branch(p.branch)].name,
            "xungBranchName": CHI[opposite_branch(p.branch)],
            "tamHopPalaces": [
                {"palace": ordered[b].name, "branchName": CHI[b]}
                for b in tam_hop_branches(p.branch)
            ],
        }
        for p in ordered
    ]


def _giap_facts(ordered: list[Palace]) -> list[dict]:
    """Every branch a named pair flanks — **geometry only, with no palace name anywhere in it**.

    This used to be ``_giap_notes(ordered, menh)``: a list of labels computed for the natal Mệnh
    branch alone, stored under ``giapMenh``. Both halves of that were wrong in the same way. It
    baked a *palace* into a fact that is about a *chi*, and it could only ever see one layer.

    The chart that reported it shows exactly what that costs. Kình Dương sits at Mùi and Đà La at
    Tỵ, so the pair flanks **Ngọ** — which is Thiên Di on the natal board, **Lưu Mệnh in 2026**, and
    Mệnh của bàn đại vận for the 63-72 period. Mệnh nguyên cục is at Tý, so ``giapMenh`` came back
    empty and the engine stated *nothing at all* about the single hardest structure on that chart.
    The reading then supplied "Kình Đà giáp bản mệnh" on its own — the right geometry under the
    wrong frame, which is the one thing the narrative layer must never be left to decide.

    So the fact is stored as what it is: which two stars, in which two branches, flank which branch.
    Naming that branch is :func:`synthesis.branch_frames`' job, per layer, at the point of writing.
    Every branch is scanned, not just Mệnh's — a pair flanking Tài Bạch is the same kind of fact and
    was previously invisible.
    """
    out: list[dict] = []
    for branch in range(12):
        before_branch, after_branch = (branch - 1) % 12, (branch + 1) % 12
        before = {s["name"] for s in ordered[before_branch].stars}
        after = {s["name"] for s in ordered[after_branch].stars}
        for first, second, label in _GIAP_PAIRS:
            if not ((first in before and second in after) or (second in before and first in after)):
                continue
            out.append(
                {
                    "pair": label,
                    "stars": [first, second],
                    "branch": branch,
                    "branchName": CHI[branch],
                    "beforeStar": first if first in before else second,
                    "beforeBranchName": CHI[before_branch],
                    "afterStar": second if first in before else first,
                    "afterBranchName": CHI[after_branch],
                    # Lộc Tồn is always flanked by Kình Dương and Đà La, in every chart with no
                    # exception, so this pair on this branch is mechanics rather than a feature of
                    # the person. Stated here so the reading cannot present it as a private burden.
                    "mechanical": "Lộc Tồn" in {s["name"] for s in ordered[branch].stars}
                    and label == "giáp Kình Đà",
                }
            )
    return out


def _highlights(ordered: list[Palace], menh: int, than: int, cuc: int, balance: dict) -> dict:
    menh_palace = next(p for p in ordered if p.branch == menh)
    menh_stars = [s["name"] for s in menh_palace.stars if s["kind"] == "chính"]
    than_palace = next(p for p in ordered if p.branch == than)
    than_stars = [s["name"] for s in than_palace.stars if s["kind"] == "chính"]

    if menh_stars:
        traits = [f"{s}: {_STAR_TRAIT[s]}" for s in menh_stars if s in _STAR_TRAIT]
        summary = "; ".join(traits)
    else:
        # A palace with no major star ("vô chính diệu") borrows from the facing palace.
        summary = "Mệnh vô chính diệu — mượn sao ở cung xung chiếu, tính cách uyển chuyển, đa diện."

    # Thiên Di faces Mệnh for life, so its stars colour the personality as much as Mệnh's own do —
    # a fallen star or a sát tinh there is why an outwardly easy-going Mệnh reads harder inside.
    facing = ordered[opposite_branch(menh)]
    facing_chinh = [
        s["name"] + (f" ({s['bright']})" if s.get("bright") else "")
        for s in facing.stars
        if s["kind"] == "chính"
    ]
    facing_sat = [s["name"] for s in facing.stars if s["name"] in _SAT_TINH]
    menh_sat = [s["name"] for s in menh_palace.stars if s["name"] in _SAT_TINH]

    # Natal Lộc/Quyền sitting in an outward-facing palace — see _OUTWARD_PALACES. Each carries how
    # its palace stands to Mệnh, because the two legs of this argument are not equal: a hóa in Thiên
    # Di faces Mệnh and genuinely shapes the person, while one in Nô Bộc touches neither Mệnh nor
    # Quan Lộc and can only be an indirect route. A reading that leaned on both as if they were the
    # same claim was mixing tam hợp reasoning with phi tinh reasoning.
    outward_hoa = [
        {
            "hoa": s["name"],
            "palace": p.name,
            # The chi as well as its name: a published relation that does not say which branch it
            # was measured from cannot be re-derived, and the timeline audit refuses that.
            "branch": p.branch,
            "branchName": CHI[p.branch],
            "relMenh": branch_relation(p.branch, menh),
            "relQuan": branch_relation(p.branch, (menh - PALACE_NAMES.index("Quan Lộc")) % 12),
        }
        for p in ordered
        if p.name in _OUTWARD_PALACES
        for s in p.stars
        if s["kind"] == "hóa" and s["name"].split(" (")[0] in _OUTWARD_HOA
    ]

    than_sat = [s["name"] for s in than_palace.stars if s["name"] in _THAN_RISK_TINH]

    return {
        "menhStars": menh_stars,
        "menhBranch": CHI[menh],
        "thanStars": than_stars,
        "thanBranch": CHI[than],
        "thanPalace": than_palace.name,
        "thanSatTinh": than_sat,
        "cucName": _CUC_NAME[cuc],
        "elementNote": ", ".join(balance["notes"]) if balance["notes"] else "ngũ hành khá cân bằng",
        "personality": summary,
        "cachCuc": _cach_cuc(ordered, menh),
        "chinhTinhFamilies": _chinh_tinh_families(ordered, menh),
        "outwardHoa": outward_hoa,
        "giapCach": _giap_facts(ordered),
        "menhSatTinh": menh_sat,
        "facingPalace": facing.name,
        "facingBranch": CHI[facing.branch],
        "facingStars": facing_chinh,
        "facingSatTinh": facing_sat,
    }
