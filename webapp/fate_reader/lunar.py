"""Solar → lunar date conversion for the Vietnamese calendar.

Tử vi is cast from the **lunar** birth date, so before any chart can be drawn a Gregorian date has to
be turned into its lunar day, month, year and leap flag. This is the well-known Hồ Ngọc Đức algorithm
(astronomical new-moon computation), reimplemented here in pure Python so the app needs no extra
dependency and works offline. It is accurate for the whole range of dates a birth date will ever fall
in.

The only tunable is the timezone: Vietnam is UTC+7, which decides which calendar day a new moon lands
on. Everything downstream (``tuvi.py``) consumes the ``(day, month, year, leap)`` tuple returned by
:func:`solar_to_lunar` plus the year's can/chi from :func:`year_can_chi`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

VIETNAM_TZ = 7.0

CAN = ["Giáp", "Ất", "Bính", "Đinh", "Mậu", "Kỷ", "Canh", "Tân", "Nhâm", "Quý"]
CHI = ["Tý", "Sửu", "Dần", "Mão", "Thìn", "Tỵ", "Ngọ", "Mùi", "Thân", "Dậu", "Tuất", "Hợi"]


@dataclass(frozen=True)
class LunarDate:
    day: int
    month: int
    year: int
    leap: bool


def _jd_from_date(dd: int, mm: int, yy: int) -> int:
    """Julian day number (integer) for a Gregorian date at noon."""
    a = (14 - mm) // 12
    y = yy + 4800 - a
    m = mm + 12 * a - 3
    jd = dd + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
    if jd < 2299161:
        jd = dd + (153 * m + 2) // 5 + 365 * y + y // 4 - 32083
    return jd


def _new_moon(k: int) -> float:
    """Julian date of the k-th new moon since 1900-01-01 (astronomical, TT)."""
    t = k / 1236.85
    t2 = t * t
    t3 = t2 * t
    dr = math.pi / 180
    jd1 = 2415020.75933 + 29.53058868 * k + 0.0001178 * t2 - 0.000000155 * t3
    jd1 += 0.00033 * math.sin((166.56 + 132.87 * t - 0.009173 * t2) * dr)
    m = 359.2242 + 29.10535608 * k - 0.0000333 * t2 - 0.00000347 * t3
    mpr = 306.0253 + 385.81691806 * k + 0.0107306 * t2 + 0.00001236 * t3
    f = 21.2964 + 390.67050646 * k - 0.0016528 * t2 - 0.00000239 * t3
    c1 = (0.1734 - 0.000393 * t) * math.sin(m * dr) + 0.0021 * math.sin(2 * dr * m)
    c1 -= 0.4068 * math.sin(mpr * dr) + 0.0161 * math.sin(dr * 2 * mpr)
    c1 -= 0.0004 * math.sin(dr * 3 * mpr)
    c1 += 0.0104 * math.sin(dr * 2 * f) - 0.0051 * math.sin(dr * (m + mpr))
    c1 -= 0.0074 * math.sin(dr * (m - mpr)) + 0.0004 * math.sin(dr * (2 * f + m))
    c1 -= 0.0004 * math.sin(dr * (2 * f - m)) - 0.0006 * math.sin(dr * (2 * f + mpr))
    c1 += 0.0010 * math.sin(dr * (2 * f - mpr)) + 0.0005 * math.sin(dr * (2 * mpr + m))
    if t < -11:
        deltat = 0.001 + 0.000839 * t + 0.0002261 * t2 - 0.00000845 * t3 - 0.000000081 * t * t3
    else:
        deltat = -0.000278 + 0.000265 * t + 0.000262 * t2
    return jd1 + c1 - deltat


def _sun_longitude(jdn: float) -> float:
    """Ecliptic longitude of the Sun (in 0..2π) at the given Julian date (TT)."""
    t = (jdn - 2451545.0) / 36525
    t2 = t * t
    dr = math.pi / 180
    m = 357.52910 + 35999.05030 * t - 0.0001559 * t2 - 0.00000048 * t * t2
    l0 = 280.46645 + 36000.76983 * t + 0.0003032 * t2
    dl = (1.914600 - 0.004817 * t - 0.000014 * t2) * math.sin(dr * m)
    dl += (0.019993 - 0.000101 * t) * math.sin(dr * 2 * m) + 0.000290 * math.sin(dr * 3 * m)
    lng = l0 + dl
    lng = lng * dr
    lng = lng - 2 * math.pi * math.floor(lng / (2 * math.pi))
    return lng


def _get_new_moon_day(k: int, tz: float) -> int:
    return int(math.floor(_new_moon(k) + 0.5 + tz / 24))


def _get_sun_longitude(day_number: int, tz: float) -> int:
    return int(math.floor(_sun_longitude(day_number - 0.5 - tz / 24) / math.pi * 6))


def _get_lunar_month_11(yy: int, tz: float) -> int:
    off = _jd_from_date(31, 12, yy) - 2415021
    k = int(math.floor(off / 29.530588853))
    nm = _get_new_moon_day(k, tz)
    sun_long = _get_sun_longitude(nm, tz)
    if sun_long >= 9:
        nm = _get_new_moon_day(k - 1, tz)
    return nm


def _get_leap_month_offset(a11: int, tz: float) -> int:
    k = int(math.floor((a11 - 2415021.076998695) / 29.530588853 + 0.5))
    last = 0
    i = 1
    arc = _get_sun_longitude(_get_new_moon_day(k + i, tz), tz)
    while True:
        last = arc
        i += 1
        arc = _get_sun_longitude(_get_new_moon_day(k + i, tz), tz)
        if arc == last or i >= 14:
            break
    return i - 1


def solar_to_lunar(dd: int, mm: int, yy: int, tz: float = VIETNAM_TZ) -> LunarDate:
    """Convert a Gregorian ``(day, month, year)`` to its lunar date for the given timezone."""
    day_number = _jd_from_date(dd, mm, yy)
    k = int(math.floor((day_number - 2415021.076998695) / 29.530588853))
    month_start = _get_new_moon_day(k + 1, tz)
    if month_start > day_number:
        month_start = _get_new_moon_day(k, tz)
    a11 = _get_lunar_month_11(yy, tz)
    b11 = a11
    if a11 >= month_start:
        lunar_year = yy
        a11 = _get_lunar_month_11(yy - 1, tz)
    else:
        lunar_year = yy + 1
        b11 = _get_lunar_month_11(yy + 1, tz)
    lunar_day = day_number - month_start + 1
    diff = int(math.floor((month_start - a11) / 29))
    lunar_leap = False
    lunar_month = diff + 11
    if b11 - a11 > 365:
        leap_month_diff = _get_leap_month_offset(a11, tz)
        if diff >= leap_month_diff:
            lunar_month = diff + 10
            if diff == leap_month_diff:
                lunar_leap = True
    if lunar_month > 12:
        lunar_month = lunar_month - 12
    if lunar_month >= 11 and diff < 4:
        lunar_year -= 1
    return LunarDate(day=lunar_day, month=lunar_month, year=lunar_year, leap=lunar_leap)


def lunar_to_solar(day: int, month: int, year: int, leap: bool = False,
                   tz: float = VIETNAM_TZ) -> "date | None":
    """The Gregorian date of a lunar ``(day, month, year, leap)``, or ``None`` if there is none.

    **Defined as the inverse of :func:`solar_to_lunar`, and computed as one.** The obvious
    alternative — running the new-moon maths the other way round — would be a second implementation
    of the calendar, and the one thing worse than no solar date on the page is a solar date that
    disagrees with the lunar date beside it. Searching guarantees they agree, because the answer is
    accepted only when the converter the whole app already uses maps it back.

    The window is 1 January of ``year`` to 15 March of ``year + 1``. It has to run past the end of
    the lunar year because a lunar date late in month 12 falls in the *next* Gregorian year — lunar
    19/12/1989 is 15 January 1990 — and starting at 1 January is what covers the mirror case, a
    lunar year that opens in late January. Roughly 130 conversions for a typical date, a few
    milliseconds, and it runs once per reading.

    A lunar date that does not exist (a 30th of a 29-day month, or ``leap=True`` for a month that
    was not doubled that year) has no solar date, and gets ``None`` rather than a nearby guess.
    """
    cursor = date(year, 1, 1)
    end = date(year + 1, 3, 15)
    while cursor <= end:
        found = solar_to_lunar(cursor.day, cursor.month, cursor.year, tz)
        if (found.day == day and found.month == month and found.year == year
                and bool(found.leap) == bool(leap)):
            return cursor
        cursor += timedelta(days=1)
    return None


def year_can_chi(lunar_year: int) -> tuple[int, int]:
    """Return ``(can_index, chi_index)`` for a lunar year. 1984 = Giáp Tý = (0, 0)."""
    return (lunar_year + 6) % 10, (lunar_year + 8) % 12


def year_can_chi_name(lunar_year: int) -> str:
    can, chi = year_can_chi(lunar_year)
    return f"{CAN[can]} {CHI[chi]}"


# --- Bát Tự (Four Pillars) helpers --------------------------------------------------------------
#
# The Tứ Trụ / Bát Tự is a *solar* construction, distinct from the lunar date the tử vi chart is cast
# from. The day and hour pillars are exact and deterministic; the month pillar is governed by the
# solar term (tiết khí), which is why it is read off the Sun's ecliptic longitude at the birth
# instant rather than off the lunar month. These pillars drive the honest ngũ hành balance in
# ``tuvi.py`` — the one a reader compares against their own bát tự.


def jd_from_date(dd: int, mm: int, yy: int) -> int:
    """Public wrapper: the integer Julian day number (noon UT) for a Gregorian date."""
    return _jd_from_date(dd, mm, yy)


def day_can_chi(dd: int, mm: int, yy: int) -> tuple[int, int]:
    """Return ``(can_index, chi_index)`` of the day pillar for a Gregorian date.

    The day pillar runs on the unbroken sexagenary cycle keyed to the Julian day number. Verified:
    6/5/1987 → Ất Mão (1, 3).
    """
    jd = _jd_from_date(dd, mm, yy)
    return (jd + 9) % 10, (jd + 1) % 12


def sun_longitude_deg(dd: int, mm: int, yy: int, hour: float = 12.0, tz: float = VIETNAM_TZ) -> float:
    """The Sun's ecliptic longitude in degrees (0–360) at the given local birth instant.

    Used to pick the month pillar's branch, whose boundaries are the twelve sectional solar terms
    (tiết): the birth *hour* matters because a birth can fall on either side of a term that turns
    over mid-morning — as 6/5/1987 does, right at Lập Hạ (45°)."""
    jd_ut = _jd_from_date(dd, mm, yy) + (hour - 12.0) / 24.0 - tz / 24.0
    return math.degrees(_sun_longitude(jd_ut)) % 360.0


def sun_longitude_at(jd: float) -> float:
    """The Sun's ecliptic longitude in degrees (0–360) at a Julian date (UT).

    The same quantity as :func:`sun_longitude_deg`, addressed by Julian date instead of a calendar
    date, so a caller can *solve* for the instant a solar term turns over rather than only sample it
    at a birth. The Bát Tự khởi vận is a count of days to the bounding tiết, and it is read to the
    hour — see :mod:`fate_reader.bazi`.
    """
    return math.degrees(_sun_longitude(jd)) % 360.0

