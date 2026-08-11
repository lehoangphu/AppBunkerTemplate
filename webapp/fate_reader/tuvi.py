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

from .lunar import (
    CAN,
    CHI,
    LunarDate,
    day_can_chi,
    solar_to_lunar,
    sun_longitude_deg,
    year_can_chi,
)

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
_TU_HOA = {
    0: ("Liêm Trinh", "Phá Quân", "Vũ Khúc", "Thái Dương"),
    1: ("Thiên Cơ", "Thiên Lương", "Tử Vi", "Thái Âm"),
    2: ("Thiên Đồng", "Thiên Cơ", "Văn Xương", "Liêm Trinh"),
    3: ("Thái Âm", "Thiên Đồng", "Thiên Cơ", "Cự Môn"),
    4: ("Tham Lang", "Thái Âm", "Thái Dương", "Thiên Cơ"),
    5: ("Vũ Khúc", "Tham Lang", "Thiên Lương", "Văn Khúc"),
    6: ("Thái Dương", "Vũ Khúc", "Thiên Phủ", "Thiên Đồng"),
    7: ("Cự Môn", "Thái Dương", "Văn Khúc", "Văn Xương"),
    8: ("Thiên Lương", "Tử Vi", "Tả Phụ", "Vũ Khúc"),
    9: ("Phá Quân", "Cự Môn", "Thái Âm", "Tham Lang"),
}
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

# Hỏa Tinh / Linh Tinh khởi points by the year branch's tam hợp. Hỏa counts thuận (forward) and Linh
# counts nghịch (backward) from these by the birth-hour branch — the pairing tuvi.vn uses. Keyed by
# year branch.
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
_TRANG_SINH_START = {2: 8, 5: 8, 3: 11, 4: 5, 6: 2}  # Thủy/Thổ→Thân, Mộc→Hợi, Kim→Tỵ, Hỏa→Dần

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
RULESET_ID = "FR_VI_CORE_1.0"

RULESET = {
    "id": RULESET_ID,
    "version": "1.0",
    "school": "CORE / Tam Hợp (phổ thông Việt Nam)",
    # No single printed edition is pinned line-by-line yet; the placements are cross-checked against
    # tuvi.vn reference charts. Pinning a specific edition (e.g. Tử Vi Đẩu Số Tân Biên — Vân Đằng Thái
    # Thứ Lang) with page-level provenance is a declared, outstanding piece of work.
    "primaryEdition": None,
    "editionStatus": "unpinned — đối chiếu tuvi.vn (chưa cố định theo một ấn bản in cụ thể)",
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
    # Canh → Thái Dương Lộc, Vũ Khúc Quyền, Thiên Phủ Khoa, Thiên Đồng Kỵ — the Trung Châu variant.
    # Mậu/Nhâm follow the same transmitted table. Quan Thư / Quan Ký variants are NOT offered yet.
    "tuHoaTable": "trung_chau",
    "hoaLinhMethod": "tam_hop_tuvivn",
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
            "Bộ quy tắc FR_VI_CORE_1.0: giờ dân sự (chưa hiệu chỉnh giờ mặt trời thật), ranh giới "
            "ngày 00:00 (giờ Tý 23h vẫn thuộc ngày dương lịch đang xét), bảng Tứ Hóa Trung Châu, múi "
            "giờ UTC+7 cố định. Chưa cố định theo một ấn bản in cụ thể."
        ),
        "en": (
            "Ruleset FR_VI_CORE_1.0: civil clock time (no true-solar correction), 00:00 day boundary "
            "(23:00 giờ Tý stays on the current civil day), Trung Châu Tứ Hóa table, fixed UTC+7. Not "
            "yet pinned to a specific printed edition."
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
    def can_name(self) -> str:
        return CAN[self.can]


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


def _add_star(palaces: list[Palace], branch: int, name: str, kind: str = "phụ") -> None:
    palaces[branch].stars.append({"name": name, "kind": kind})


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

    def to_dict(self) -> dict:
        return {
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
                }
                for p in self.palaces
            ],
            "daiVan": self.dai_van,
            "elementBalance": self.element_balance,
            "highlights": self.highlights,
            "pillars": self.pillars,
            "banMenh": self.ban_menh,
            "ruleset": RULESET,
        }


def build_chart(dd: int, mm: int, yy: int, hour: int, gender: str) -> Chart:
    """Cast a full basic chart from a Gregorian birth date/time and gender ('nam'/'nữ')."""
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
    _place_support_stars(ordered, year_can, year_chi, hour_branch, lunar.month, cuc, gender)

    pillars = _four_pillars(dd, mm, yy, hour, year_can, year_chi)
    ban_menh = _ban_menh(year_can, year_chi)
    dai_van = _build_dai_van(palaces, cuc, year_can, gender)
    element_balance = _element_balance(pillars, cuc)
    highlights = _highlights(ordered, menh, than, cuc, element_balance)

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
    )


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


def _place_major_stars(ordered: list[Palace], cuc: int, day: int) -> None:
    tu_vi = _place_tu_vi(cuc, day)
    thien_phu = (4 - tu_vi) % 12

    # Tử Vi series, counter-clockwise from Tử Vi.
    for name, offset in [
        ("Tử Vi", 0), ("Thiên Cơ", -1), ("Thái Dương", -3), ("Vũ Khúc", -4),
        ("Thiên Đồng", -5), ("Liêm Trinh", -8),
    ]:
        _add_star(ordered, (tu_vi + offset) % 12, name, "chính")

    # Thiên Phủ series, clockwise from Thiên Phủ.
    for name, offset in [
        ("Thiên Phủ", 0), ("Thái Âm", 1), ("Tham Lang", 2), ("Cự Môn", 3),
        ("Thiên Tướng", 4), ("Thiên Lương", 5), ("Thất Sát", 6), ("Phá Quân", 10),
    ]:
        _add_star(ordered, (thien_phu + offset) % 12, name, "chính")


def _life_forward(year_can: int, gender: str) -> bool:
    """The life direction: thuận (forward) for dương-year males and âm-year females, else nghịch."""
    yang_year = year_can % 2 == 0
    male = gender.strip().lower() in ("nam", "male", "m")
    return (yang_year and male) or (not yang_year and not male)


def _place_support_stars(
    ordered: list[Palace],
    year_can: int,
    year_chi: int,
    hour_branch: int,
    month: int,
    cuc: int,
    gender: str,
) -> None:
    loc_ton = _LOC_TON[year_can]
    _add_star(ordered, loc_ton, "Lộc Tồn")
    _add_star(ordered, (loc_ton + 1) % 12, "Kình Dương")
    _add_star(ordered, (loc_ton - 1) % 12, "Đà La")

    _add_star(ordered, (10 - hour_branch) % 12, "Văn Xương")
    _add_star(ordered, (4 + hour_branch) % 12, "Văn Khúc")

    _add_star(ordered, (3 + month) % 12, "Tả Phụ")
    _add_star(ordered, (11 - month) % 12, "Hữu Bật")

    khoi, viet = _KHOI_VIET[year_can]
    _add_star(ordered, khoi, "Thiên Khôi")
    _add_star(ordered, viet, "Thiên Việt")

    # Địa Không / Địa Kiếp: from Hợi, Kiếp thuận and Không nghịch by the birth hour.
    _add_star(ordered, (11 + hour_branch) % 12, "Địa Kiếp")
    _add_star(ordered, (11 - hour_branch) % 12, "Địa Không")

    # Hỏa Tinh / Linh Tinh: from tam-hợp khởi points, Hỏa thuận and Linh nghịch by the birth hour.
    hoa_start, linh_start = _HOA_LINH_START[year_chi]
    _add_star(ordered, (hoa_start + hour_branch) % 12, "Hỏa Tinh")
    _add_star(ordered, (linh_start - hour_branch) % 12, "Linh Tinh")

    # Thiên Mã: fixed on a tứ-Sinh branch by the year branch's tam hợp.
    _add_star(ordered, _THIEN_MA[year_chi % 4], "Thiên Mã")

    _place_vong_stars(ordered, year_can, year_chi, cuc, loc_ton, gender)
    _place_tuan_triet(ordered, year_can, year_chi)

    # Tứ Hóa attach to whichever palace holds their target star.
    targets = _TU_HOA[year_can]
    for label, star_name in zip(_HOA_LABEL, targets):
        for palace in ordered:
            if any(s["name"] == star_name for s in palace.stars):
                _add_star(ordered, palace.branch, f"{label} ({star_name})", "hóa")
                break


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


def _build_dai_van(palaces: list[Palace], cuc: int, year_can: int, gender: str) -> list[dict]:
    """Ten-year major periods, starting at Mệnh at age = cục, in the yin/yang + gender direction."""
    yang_year = year_can % 2 == 0
    male = gender.strip().lower() in ("nam", "male", "m")
    forward = (yang_year and male) or (not yang_year and not male)
    step = 1 if forward else -1

    menh_branch = palaces[0].branch
    periods = []
    for i in range(12):
        branch = (menh_branch + step * i) % 12
        palace = next(p for p in palaces if p.branch == branch)
        start = cuc + i * 10
        periods.append(
            {
                "index": i + 1,
                "branch": branch,
                "branchName": CHI[branch],
                "palace": palace.name,
                "startAge": start,
                "endAge": start + 9,
                "stars": [s["name"] for s in palace.stars if s["kind"] == "chính"],
            }
        )
    return periods


def _element_balance(pillars: list[dict], cuc: int) -> dict:
    """Tally the five elements across the **bát tự** — the four pillars' stems plus every hidden stem
    (tàng can) inside their branches. This is the person's real ngũ hành, unlike the old star-nature
    count which was identical on every chart. The cục element is reported alongside for context but is
    deliberately kept out of the tally, which is pure Tứ Trụ.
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
    return {
        "counts": counts,
        "strongest": strongest,
        "weakest": weakest,
        "notes": notes,
        "cucElement": {2: "Thủy", 3: "Mộc", 4: "Kim", 5: "Thổ", 6: "Hỏa"}[cuc],
    }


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

    return {
        "menhStars": menh_stars,
        "menhBranch": CHI[menh],
        "thanStars": than_stars,
        "thanBranch": CHI[than],
        "cucName": _CUC_NAME[cuc],
        "elementNote": ", ".join(balance["notes"]) if balance["notes"] else "ngũ hành khá cân bằng",
        "personality": summary,
    }
