"""Đại vận Bát Tự — the luck pillars, a system of its own.

**This module exists because two different quantities were being read as one.** The Tử Vi layer gives
every đại vận a stem: the stem of that palace's branch under Ngũ Hổ Độn, derived from the *year* stem
and fixed by the branch. The Bát Tự layer has its own ten-year run — the đại vận / luck pillars —
derived from the *month pillar*, carrying a full can **and** chi, and advancing along the sexagenary
cycle in step with the solar terms. They share a name in Vietnamese and nothing else.

The reading layer was taking the Tử Vi palace stem and interpreting it against the nhật chủ (thập
thần is a Bát Tự construction), which is a data-type error, not a wording slip. On a 1987 chart it
produced "Can Giáp cùng hành với nhật can Ất" for the 43–52 decade and "Can Ất của vận gặp nhật chủ
Ất" for 53–62, when the real Bát Tự pillars over that stretch are Kỷ Dậu and Canh Tuất — Tài + Sát
then Quan + Tài. Every conclusion drawn from the substituted stem was about a decade that does not
exist.

**Why the bug lived so long.** Ngũ Hổ Độn on a year stem Đinh gives Tý = Nhâm and Sửu = Quý, so the
first two decades of that chart *coincidentally* matched a genuine run (Nhâm Tý, Quý Sửu). The
sequence only breaks at the third element: the app's chain continues Nhâm Dần where the sexagenary
cycle requires Giáp Dần. One step of continuity checking exposes it, which is why
:func:`assert_sexagenary_run` is now an invariant rather than a comment.

Three things this module guarantees:

1. **The two quantities are separate types.** :class:`~fate_reader.layers.ZiWeiPalaceStem` and
   :class:`BaziLuckPillar` are unrelated objects, and every public entry point here refuses a Tử Vi
   palace stem outright (:func:`~fate_reader.layers.reject_ziwei_stem`). The block is at the type
   layer; a naming convention would have been undone by the next edit.
2. **A luck pillar is a full pillar.** ``can`` alone cannot be stored, because two of the events that
   matter most on the 1987 chart are branch events — vận Dậu xung both Mão roots of the Ất day
   master, and vận Canh Tuất pairs Canh hợp Ất in the stem with Tuất hợp Mão in the branch.
3. **The start age comes from the solar terms**, not from the Tử Vi cục. Counting from the birth
   instant to the bounding tiết and converting three days to one year puts the 1987 chart's first
   luck pillar near 10.5, where its Tử Vi đại vận opens at 3. The two systems' decade boundaries do
   not line up and never will, so borrowing a Tử Vi age band for a Bát Tự pillar mislabels the whole
   run.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .layers import BAZI_LAYER, BaziLuckPillar, reject_ziwei_stem
from .lunar import CAN, CHI, jd_from_date, sun_longitude_at

# The twelve *sectional* terms (tiết) that open the Bát Tự months, by the Sun's ecliptic longitude.
# Lập Xuân at 315° opens tháng Dần, and every 30° after it opens the next month. The mid-terms (khí,
# the 30° offsets between them) do not bound a month and are deliberately absent: counting to one of
# those would halve or double the start age.
SECTIONAL_TERMS: tuple[tuple[float, str], ...] = (
    (315.0, "Lập Xuân"),
    (345.0, "Kinh Trập"),
    (15.0, "Thanh Minh"),
    (45.0, "Lập Hạ"),
    (75.0, "Mang Chủng"),
    (105.0, "Tiểu Thử"),
    (135.0, "Lập Thu"),
    (165.0, "Bạch Lộ"),
    (195.0, "Hàn Lộ"),
    (225.0, "Lập Đông"),
    (255.0, "Đại Tuyết"),
    (285.0, "Tiểu Hàn"),
)

# The classical conversion for khởi vận: three days of real time between the birth and the bounding
# tiết stand for one year of life. It is the whole reason the Bát Tự run starts on a fraction of a
# year rather than on a round number like the Tử Vi cục.
DAYS_PER_YEAR_OF_LUCK = 3.0

# Ten pillars is a century of luck — past any age this app reads, and enough that the continuity
# check below has something to check.
PILLAR_COUNT = 10

YEARS_PER_PILLAR = 10

# Phrases that assert one period repeats another. True of Tử Vi, where Ngũ Hổ Độn gives twelve
# palaces only ten stems, so two pairs of đại vận share a tứ hóa set exactly. **Impossible in Bát
# Tự**: the luck pillars are consecutive cells of the sexagenary cycle, so a repeat would need 60
# years of pillars, i.e. 600 years of life. Any such sentence at this layer is a Tử Vi habit that has
# leaked across, which is exactly how the substituted stem arrived in the first place.
_REPEAT_CLAIM_PATTERNS = (
    "trùng tứ hóa",
    "trùng bộ",
    "trùng can",
    "lặp bộ",
    "lặp lại vận",
    "giống hệt vận",
    "cùng bộ với vận",
    "sametuhoaas",
)


class BaziLayerError(TypeError):
    """A Tử Vi quantity reached the Bát Tự layer, or a Bát Tự statement claimed a repeat."""


def _norm_gender(gender: str) -> bool:
    return (gender or "").strip().lower() in ("nam", "male", "m")


def luck_forward(year_can: int, gender: str) -> bool:
    """Direction of the Bát Tự luck run: thuận for dương-năm nam and âm-năm nữ, else nghịch.

    The same yin/yang × gender rule the Tử Vi đại vận use — and the *only* thing the two runs share.
    It decides which side of the birth the bounding tiết is counted to, so it sets both the pillars
    and the start age.
    """
    yang_year = year_can % 2 == 0
    male = _norm_gender(gender)
    return (yang_year and male) or (not yang_year and not male)


def _sexagenary_index(can: int, chi: int) -> int:
    """The 0..59 cell of the sexagenary cycle holding a stem/branch pair."""
    for n in range(60):
        if n % 10 == can and n % 12 == chi:
            return n
    raise ValueError(f"{CAN[can]} {CHI[chi]} is not a valid can-chi pair")


def _delta_deg(jd: float, target: float) -> float:
    """Signed distance in degrees from the Sun's longitude at ``jd`` to ``target`` (−180..180)."""
    return ((sun_longitude_at(jd) - target + 180.0) % 360.0) - 180.0


def _bracket_term(jd: float, target: float, forward: bool) -> float:
    """Julian date of the crossing of ``target`` degrees nearest ``jd`` on the given side.

    Bisection rather than a lookup table: the terms are wanted to the hour (the start age is a
    fraction of a year and a shipped chart is judged on it), and a table would need one row per year
    per term forever. The Sun moves ~0.985°/day, so a 40-day bracket always contains the crossing.
    """
    step = 1.0 if forward else -1.0
    lo = jd
    for _ in range(45):
        hi = lo + step
        if _delta_deg(lo, target) * _delta_deg(hi, target) <= 0:
            break
        lo = hi
    else:  # pragma: no cover — a 45-day walk always crosses a term
        raise ValueError(f"no crossing of {target}° within 45 days of JD {jd}")
    low, high = (lo, hi) if forward else (hi, lo)
    for _ in range(60):
        mid = (low + high) / 2.0
        if _delta_deg(low, target) * _delta_deg(mid, target) <= 0:
            high = mid
        else:
            low = mid
    return (low + high) / 2.0


def bounding_term(jd: float, forward: bool) -> tuple[float, str, float]:
    """The sectional term the khởi vận count runs to.

    Returns ``(jd_of_term, term_name, days_from_birth)`` — the next tiết when the run is thuận, the
    preceding one when it is nghịch. ``days_from_birth`` is always positive: it is an elapsed
    duration, and the direction is already carried by which term was chosen.
    """
    longitude = sun_longitude_at(jd)
    offset = (longitude - 315.0) % 360.0
    if forward:
        target = (315.0 + 30.0 * math.ceil(offset / 30.0)) % 360.0
    else:
        target = (315.0 + 30.0 * math.floor(offset / 30.0)) % 360.0
    name = next((n for deg, n in SECTIONAL_TERMS if abs(deg - target) < 1e-6), "")
    term_jd = _bracket_term(jd, target, forward)
    return term_jd, name, abs(term_jd - jd)


def _gregorian(jd: float) -> tuple[int, int, int, float]:
    """Inverse of :func:`lunar.jd_from_date` — ``(day, month, year, hour)`` for a Julian date (UT)."""
    z = math.floor(jd + 0.5)
    frac = (jd + 0.5) - z
    if z >= 2299161:
        alpha = math.floor((z - 1867216.25) / 36524.25)
        a = z + 1 + alpha - math.floor(alpha / 4)
    else:
        a = z
    b = a + 1524
    c = math.floor((b - 122.1) / 365.25)
    d = math.floor(365.25 * c)
    e = math.floor((b - d) / 30.6001)
    day = int(b - d - math.floor(30.6001 * e))
    month = int(e - 1 if e < 14 else e - 13)
    year = int(c - 4716 if month > 2 else c - 4715)
    return day, month, year, frac * 24.0


@dataclass(frozen=True)
class LuckRun:
    """A whole Bát Tự luck run: its direction, its start age and its pillars.

    Every field a reading may quote about the run lives here, already resolved, because the failure
    this replaces was a reading deriving one of them for itself.
    """

    forward: bool
    start_age: float
    start_days: float
    term_name: str
    term_date: str
    month_pillar: str
    pillars: tuple[BaziLuckPillar, ...]
    birth_year: int

    @property
    def direction_name(self) -> str:
        return "thuận" if self.forward else "nghịch"

    def to_dict(self) -> dict:
        return {
            "layer": BAZI_LAYER,
            "forward": self.forward,
            "direction": self.direction_name,
            "startAge": round(self.start_age, 2),
            "startDays": round(self.start_days, 2),
            "termName": self.term_name,
            "termDate": self.term_date,
            "monthPillar": self.month_pillar,
            "daysPerYear": DAYS_PER_YEAR_OF_LUCK,
            "pillars": [p.to_dict() for p in self.pillars],
        }


def build_luck_run(
    dd: int,
    mm: int,
    yy: int,
    hour: int,
    year_can: int,
    month_can: int,
    month_chi: int,
    gender: str,
) -> LuckRun:
    """The Bát Tự luck pillars for one birth, from the **month pillar** and the solar terms.

    ``month_can``/``month_chi`` are the month pillar of the tứ trụ — the only seed of this run. The
    Tử Vi chart is not consulted anywhere in here, and cannot be: nothing in this module accepts a
    palace, a cục or a :class:`ZiWeiPalaceStem`.
    """
    reject_ziwei_stem(month_can, "month_can")
    reject_ziwei_stem(month_chi, "month_chi")
    forward = luck_forward(year_can, gender)
    birth_jd = jd_from_date(dd, mm, yy) + (float(hour) - 12.0) / 24.0 - 7.0 / 24.0
    term_jd, term_name, days = bounding_term(birth_jd, forward)
    start_age = days / DAYS_PER_YEAR_OF_LUCK

    start = _sexagenary_index(month_can, month_chi)
    step = 1 if forward else -1
    pillars = []
    for i in range(PILLAR_COUNT):
        cell = (start + step * (i + 1)) % 60
        pillars.append(
            BaziLuckPillar(
                index=i + 1,
                can_index=cell % 10,
                chi_index=cell % 12,
                start_age=start_age + i * YEARS_PER_PILLAR,
                end_age=start_age + (i + 1) * YEARS_PER_PILLAR,
                birth_year=yy,
            )
        )
    run = LuckRun(
        forward=forward,
        start_age=start_age,
        start_days=days,
        term_name=term_name,
        term_date=_format_jd(term_jd),
        month_pillar=f"{CAN[month_can]} {CHI[month_chi]}",
        pillars=tuple(pillars),
        birth_year=yy,
    )
    assert_sexagenary_run(run.pillars)
    assert_no_repeat(run.pillars)
    return run


def _format_jd(jd: float) -> str:
    day, month, year, hour = _gregorian(jd + 7.0 / 24.0)  # back to Vietnam civil time for display
    return f"{day:02d}/{month:02d}/{year} {int(hour):02d}h"


def assert_sexagenary_run(pillars: tuple[BaziLuckPillar, ...]) -> None:
    """Every pillar is the next cell of the sexagenary cycle after the one before it.

    This is Test A, kept as an invariant. The substituted Tử Vi stems failed it at the third element
    (Quý Sửu followed by Nhâm Dần, where the cycle requires Giáp Dần) while looking correct for the
    first two, which is precisely the kind of near-miss a spot check misses.
    """
    if len(pillars) < 2:
        return
    step = 1 if pillars[1].cell == (pillars[0].cell + 1) % 60 else -1
    for prev, cur in zip(pillars, pillars[1:]):
        if cur.cell != (prev.cell + step) % 60:
            expected = (prev.cell + step) % 60
            raise BaziLayerError(
                f"chuỗi đại vận Bát Tự gãy ở vận {cur.index}: sau {prev.name} phải là "
                f"{CAN[expected % 10]} {CHI[expected % 12]}, đang là {cur.name}"
            )


def assert_no_repeat(pillars: tuple[BaziLuckPillar, ...]) -> None:
    """No two luck pillars of one life are the same pillar — a life is too short for the cycle."""
    seen = [p.name for p in pillars]
    if len(set(seen)) != len(seen):
        raise BaziLayerError(f"đại vận Bát Tự lặp trong một đời người: {seen}")


def assert_no_repeat_claim(text: str) -> str:
    """Reject a Bát Tự sentence that claims one vận repeats another, and return the text.

    The "two đại vận share a stem, so they share a tứ hóa set" statement is correct at the Tử Vi
    layer and is stated there deliberately. Carried into the Bát Tự layer it is always false, and it
    is the sentence that made the substituted stem look like a finding instead of a bug. Every Bát
    Tự block is passed through here on its way into a prompt, so the claim cannot come back by way
    of an edit somewhere else.
    """
    lowered = (text or "").lower()
    for pattern in _REPEAT_CLAIM_PATTERNS:
        if pattern in lowered:
            raise BaziLayerError(
                f"phát biểu lặp bộ không hợp lệ ở lớp Bát Tự ({pattern!r}): các trụ liên tiếp trong "
                "vòng 60 không lặp trong một đời người"
            )
    return text


def luck_lines(run_dict: dict | None, day_can: str = "") -> list[str]:
    """The Bát Tự luck run as prompt lines — the only shape a reading may quote it in.

    Written here rather than in ``llm.py`` so the layer separation is enforced where the numbers are
    (the text never sees a Tử Vi field), and so the repeat-claim assert covers the block itself.

    ``day_can`` is the nhật can. Given it, each pillar's stem is printed **with its thập thần label
    already resolved** — the label is a determinate function of (day stem, pillar stem), and leaving
    it to the text layer is what put "Kỷ là Chính Tài" on one page of a reading and "Kỷ là Thiên
    Tài" on another. A rendered label cannot disagree with itself.
    """
    if not run_dict:
        return []
    pillars = run_dict.get("pillars") or []
    if not pillars:
        return []
    start_age = float(run_dict.get("startAge", 0.0))
    lines = [
        "ĐẠI VẬN BÁT TỰ (LỚP BÁT TỰ — HỆ ĐỘC LẬP VỚI TỬ VI): khởi từ TRỤ THÁNG "
        f"{run_dict.get('monthPillar', '')}, chiều {run_dict.get('direction', '')}, mỗi vận là MỘT "
        "TRỤ ĐỦ CAN CHI chạy liên tiếp trong lục thập hoa giáp.",
        f"KHỞI VẬN: {format_age(start_age)} tuổi — đếm từ lúc sinh tới tiết {run_dict.get('termName', '')} "
        f"({run_dict.get('termDate', '')}) được {format_age(float(run_dict.get('startDays', 0.0)))} ngày, "
        f"quy đổi {int(run_dict.get('daysPerYear', DAYS_PER_YEAR_OF_LUCK))} ngày = 1 năm. Con số này "
        "tính bằng bảng tiết khí thật cho từng lá số, không phải hằng số.",
    ]
    for pillar in pillars:
        god = _stem_ten_god_label(day_can, pillar.get("can"))
        lines.append(
            f"- Vận Bát Tự {pillar['index']}: {pillar['name']} — {format_age(pillar['startAge'])}"
            f"-{format_age(pillar['endAge'])} tuổi (khoảng {pillar['startYear']}-{pillar['endYear']}), "
            f"can {pillar['can']}{god} + chi {pillar['chi']}"
        )
    lines.append(
        "QUY TẮC PHÂN LỚP BẮT BUỘC: (a) mọi câu luận Bát Tự — thập thần, nhật chủ, sinh khắc, "
        "hợp/xung — chỉ được đọc CAN VÀ CHI của các vận Bát Tự ở trên, TUYỆT ĐỐI không được đọc 'can "
        "cung đại vận' của lớp Tử Vi (can đó suy từ can năm qua Ngũ Hổ Độn và cố định theo địa chi "
        "cung, không phải một trụ vận); (b) mốc tuổi của hai hệ KHÁC NHAU và không bao giờ trùng — "
        f"đại vận Tử Vi của lá số này bắt đầu theo cục, đại vận Bát Tự bắt đầu ở {format_age(start_age)} "
        "tuổi — nên không được mượn nhãn tuổi của Tử Vi gắn cho vận Bát Tự, và ngược lại; (c) mỗi "
        "nhận định Bát Tự phải gọi tên trụ vận đủ can chi cùng khoảng tuổi của chính lớp Bát Tự; "
        "(d) các trụ liên tiếp trong vòng 60 KHÔNG lặp trong một đời người, nên ở lớp Bát Tự không "
        "được nói vận này giống vận kia; (e) chi của vận có hiệu lực ngang can: xung, hợp, hại với "
        "các chi trong tứ trụ đều phải được xét; (f) nhãn thập thần của một can đã được ghi sẵn ở "
        "trên và trong BẢNG THẬP THẦN THEO CAN — phải chép đúng, không được tự gán."
    )
    return [assert_no_repeat_claim(line) for line in lines]


def _stem_ten_god_label(day_can: str, other_can) -> str:
    """`` (Thiên Tài [INDIRECT_WEALTH])`` for a pillar stem, or ``""`` when there is no nhật can.

    The canonical id is printed beside the label for the same reason the table in ``llm.py`` prints
    it: it turns "copy this" into something the model can only copy. A stem that is present but
    cannot be looked up raises ``TenGodLookupError`` rather than quietly losing its label — a Bát
    Tự line with the thập thần silently missing is exactly the gap the text layer used to fill in
    for itself.
    """
    if not day_can or not other_can:
        return ""
    from .tuvi import stem_ten_god_id  # noqa: PLC0415 — lazy, to keep this layer import-light.
    from .ten_gods import label as ten_god_label  # noqa: PLC0415

    ten_god_id = stem_ten_god_id(day_can, str(other_can))
    return f" ({ten_god_label(ten_god_id)} [{ten_god_id}])"


def pillar_for_age(run_dict: dict | None, age: float) -> dict | None:
    """The Bát Tự pillar covering a real age, or None. Ages are this layer's own, never Tử Vi's."""
    for pillar in (run_dict or {}).get("pillars") or []:
        if float(pillar["startAge"]) <= age < float(pillar["endAge"]):
            return pillar
    return None


def pillars_overlapping(run_dict: dict | None, start_age: float, end_age: float) -> list[dict]:
    """Every Bát Tự pillar overlapping an age window — used to caption a Tử Vi đại vận honestly.

    A Tử Vi decade almost always straddles two Bát Tự pillars, and saying so is the point: it is the
    clearest possible demonstration that the two grids do not line up.
    """
    out = []
    for pillar in (run_dict or {}).get("pillars") or []:
        if float(pillar["startAge"]) < end_age and float(pillar["endAge"]) > start_age:
            out.append(pillar)
    return out


def format_age(value: float) -> str:
    """A number for a Vietnamese reader: one decimal, comma separator, no trailing '.0'."""
    value = float(value)
    if abs(value - round(value)) < 0.05:
        return str(int(round(value)))
    return f"{value:.1f}".replace(".", ",")
