"""The one place a period's years are decided — :class:`PeriodRef`.

Why this module exists
----------------------

A shipped reading carried both "23–32 tuổi, khoảng 2010–2020" and "23–32 tuổi: 2009–2018" for the
same đại vận, eleven years in one and ten in the other. Neither sentence was wrong on its own terms:
one template had added the age to the birth year, another had subtracted the customary one, and a
third had rounded a Bát Tự decimal age. Three consumers, three arithmetics, one contradiction — and
no type that could be asked which was right.

So the arithmetic moves here, once, and it comes with the thing that makes the two systems
distinguishable at a glance:

- ``TUVI_DECADE`` runs on **tuổi mụ** (âm age: age 1 *is* the birth year), so its civil span is
  ``birth_year + age - 1``. Ten ages, ten years, always.
- ``BAZI_LUCK_PILLAR`` runs on **decimal age** off the solar terms, so it starts on a fraction of a
  year and its civil span is ``birth_year + floor(age)``. It is a different object with a different
  clock and must never be printed into the same range as the Tử Vi one.

Both invariants are checked in :meth:`PeriodRef.__post_init__`, so a period that spans eleven years
cannot be constructed at all — which is the only way to stop it being *rendered*.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Tử Vi đại vận. Ten whole ages on the âm-age clock.
SYSTEM_TUVI_DECADE = "TUVI_DECADE"
#: Bát Tự luck pillar. A decimal age band off the solar terms.
SYSTEM_BAZI_LUCK_PILLAR = "BAZI_LUCK_PILLAR"

SYSTEMS = (SYSTEM_TUVI_DECADE, SYSTEM_BAZI_LUCK_PILLAR)

#: Âm age — age 1 falls on the birth year. The Tử Vi clock.
AGE_TUOI_MU = "TUOI_MU"
#: Real age carrying a fraction. The Bát Tự clock.
AGE_DECIMAL = "DECIMAL_AGE"

#: How each system is named in prose, so two spans in one paragraph are never ambiguous.
SYSTEM_LABELS_VI = {
    SYSTEM_TUVI_DECADE: "đại vận Tử Vi",
    SYSTEM_BAZI_LUCK_PILLAR: "trụ đại vận Bát Tự",
}

SYSTEM_LABELS_EN = {
    SYSTEM_TUVI_DECADE: "Tử Vi decade",
    SYSTEM_BAZI_LUCK_PILLAR: "Bazi luck pillar",
}

#: A Tử Vi đại vận is ten ages and ten years. Stated, so the check reads as doctrine not as a magic
#: number.
TUVI_DECADE_LENGTH = 10

#: How many đại vận a **reading** presents. A product decision, not a chart fact.
#:
#: The engine still computes every period a chart has — twelve of them, one per palace — and nothing
#: below :mod:`fate_reader.user_reading` knows this number exists. What it bounds is how far forward
#: the đại vận section reads: the eight it presents run to roughly age eighty, and the periods past
#: that were being rendered because they exist rather than because anyone asked for them.
#:
#: It lives here, beside the period arithmetic, so the cap is one number with one home rather than a
#: slice repeated in the timeline, the cards and the section numbering — the same reason this module
#: exists at all.
READING_DECADE_LIMIT = 8


class PeriodError(ValueError):
    """A period whose ages and years disagree — refused at construction."""


@dataclass(frozen=True)
class PeriodRef:
    """One period, with its clock declared and its civil years derived rather than stored.

    ``start_year_inclusive`` / ``end_year_inclusive`` are computed from the birth year and the ages,
    so no consumer can supply its own. The pair of invariants the shipped contradiction violated —
    ten ages, ten years — is asserted here for :data:`SYSTEM_TUVI_DECADE`.
    """

    system: str
    age_system: str
    birth_year: int
    start_age: float
    end_age: float
    #: Which đại vận this is, 1-based, or ``0`` when the period is not numbered.
    index: int = 0
    #: The palace or pillar the period sits on, for display only.
    label: str = ""

    def __post_init__(self) -> None:
        if self.system not in SYSTEMS:
            raise PeriodError(f"hệ đại vận không hợp lệ: {self.system!r}")
        if self.age_system not in (AGE_TUOI_MU, AGE_DECIMAL):
            raise PeriodError(f"hệ tuổi không hợp lệ: {self.age_system!r}")
        if self.system == SYSTEM_TUVI_DECADE:
            if self.age_system != AGE_TUOI_MU:
                raise PeriodError(
                    f"{SYSTEM_TUVI_DECADE} phải dùng {AGE_TUOI_MU}, đang là {self.age_system}"
                )
            ages = int(self.end_age) - int(self.start_age) + 1
            years = self.end_year_inclusive - self.start_year_inclusive + 1
            if ages != TUVI_DECADE_LENGTH or years != TUVI_DECADE_LENGTH:
                raise PeriodError(
                    f"đại vận Tử Vi {int(self.start_age)}–{int(self.end_age)} tuổi phải phủ đúng "
                    f"{TUVI_DECADE_LENGTH} tuổi và {TUVI_DECADE_LENGTH} năm, đang là {ages} tuổi / "
                    f"{years} năm ({self.start_year_inclusive}–{self.end_year_inclusive})"
                )
        elif self.age_system != AGE_DECIMAL:
            raise PeriodError(
                f"{SYSTEM_BAZI_LUCK_PILLAR} phải dùng {AGE_DECIMAL}, đang là {self.age_system}"
            )

    # --- the derived civil years ------------------------------------------------------------------

    @property
    def start_year_inclusive(self) -> int:
        if self.age_system == AGE_TUOI_MU:
            return self.birth_year + int(self.start_age) - 1
        return self.birth_year + int(self.start_age)

    @property
    def end_year_inclusive(self) -> int:
        if self.age_system == AGE_TUOI_MU:
            return self.birth_year + int(self.end_age) - 1
        return self.birth_year + int(self.end_age)

    @property
    def years(self) -> tuple[int, ...]:
        return tuple(range(self.start_year_inclusive, self.end_year_inclusive + 1))

    @property
    def period_id(self) -> str:
        """Stable identity — citable from a claim trace."""
        return (
            f"{self.system}:{self.index}:{int(self.start_age)}-{int(self.end_age)}"
            f":{self.start_year_inclusive}-{self.end_year_inclusive}"
        )

    @property
    def label_vi(self) -> str:
        return SYSTEM_LABELS_VI.get(self.system, self.system)

    def covers_year(self, year: int) -> bool:
        return self.start_year_inclusive <= int(year) <= self.end_year_inclusive

    def year_for_age(self, age: int) -> int:
        """The civil year of one age inside this period, on this period's own clock."""
        if not int(self.start_age) <= int(age) <= int(self.end_age):
            raise PeriodError(
                f"tuổi {age} nằm ngoài {int(self.start_age)}–{int(self.end_age)} của {self.period_id}"
            )
        if self.age_system == AGE_TUOI_MU:
            return self.birth_year + int(age) - 1
        return self.birth_year + int(age)

    def span_vi(self) -> str:
        """The one phrasing of this span, naming its system — "đại vận Tử Vi 23–32 tuổi: 2009–2018"."""
        return (
            f"{self.label_vi} {int(self.start_age)}–{int(self.end_age)} tuổi: "
            f"{self.start_year_inclusive}–{self.end_year_inclusive}"
        )

    def to_dict(self) -> dict:
        return {
            "periodId": self.period_id,
            "system": self.system,
            "ageSystem": self.age_system,
            "index": self.index,
            "label": self.label,
            "startAge": self.start_age,
            "endAge": self.end_age,
            "startYearInclusive": self.start_year_inclusive,
            "endYearInclusive": self.end_year_inclusive,
            "spanVi": self.span_vi(),
        }


# --- Builders -----------------------------------------------------------------------------------
#
# Every consumer goes through one of these two, so "which clock is this?" is answered by the call
# site rather than by whichever arithmetic the template happened to inline.


def birth_year_of(chart: dict) -> int:
    """The chart's solar birth year, however the chart spells it."""
    lunar = (chart or {}).get("lunar") or {}
    for key in ("solarYear", "year", "duongLichYear"):
        value = lunar.get(key)
        if isinstance(value, int):
            return value
    value = (chart or {}).get("birthYear")
    return int(value) if isinstance(value, int) else 0


def tuvi_decade(chart: dict, period: dict) -> PeriodRef:
    """The :class:`PeriodRef` for one Tử Vi đại vận entry of ``chart["daiVan"]``."""
    return PeriodRef(
        system=SYSTEM_TUVI_DECADE,
        age_system=AGE_TUOI_MU,
        birth_year=birth_year_of(chart),
        start_age=int(period["startAge"]),
        end_age=int(period["endAge"]),
        index=int(period.get("index", 0) or 0),
        label=str(period.get("palace", "") or ""),
    )


def tuvi_decades(chart: dict) -> list[PeriodRef]:
    """Every đại vận of ``chart``, as canonical periods."""
    return [tuvi_decade(chart, p) for p in (chart or {}).get("daiVan") or []]


def bazi_luck(chart: dict, pillar: dict) -> PeriodRef:
    """The :class:`PeriodRef` for one Bát Tự luck pillar — a *different* system, on purpose."""
    return PeriodRef(
        system=SYSTEM_BAZI_LUCK_PILLAR,
        age_system=AGE_DECIMAL,
        birth_year=birth_year_of(chart),
        start_age=float(pillar.get("startAge", 0) or 0),
        end_age=float(pillar.get("endAge", 0) or 0),
        index=int(pillar.get("index", 0) or 0),
        label=str(pillar.get("name", "") or ""),
    )


def decade_covering_year(chart: dict, year: int) -> PeriodRef | None:
    """The Tử Vi đại vận containing ``year``, or ``None``."""
    for period in tuvi_decades(chart):
        if period.covers_year(year):
            return period
    return None


def decade_for_ages(chart: dict, start_age: int, end_age: int) -> PeriodRef | None:
    """The Tử Vi đại vận with exactly this age span — how a sentence's span is resolved."""
    for period in tuvi_decades(chart):
        if int(period.start_age) == int(start_age) and int(period.end_age) == int(end_age):
            return period
    return None


def presented_decade_positions(decades, current: PeriodRef | None = None,
                               limit: int = READING_DECADE_LIMIT) -> set[int]:
    """The 1-based positions of the đại vận a reading presents — :data:`READING_DECADE_LIMIT` of them.

    Positions, not :class:`PeriodRef` objects, because that is what every consumer already counts
    with: the timeline numbers its entries ``3.1.1…3.1.n`` by position and the decade section
    publishes its subsections as ``7.{position}``. Handing back refs would make each caller re-derive
    the position it was about to filter on, which is how two of them end up disagreeing.

    **The current đại vận is always kept, even when it falls past the limit.** A reading whose
    "giai đoạn hiện tại" is missing is not a shorter reading, it is a broken one: the current period
    card, the year's decade layer and the transition block are all resolved through it, and a reader
    old enough to be past the eighth period is exactly the reader who would find out. Trimming the
    far future must not be able to trim the present.
    """
    ordered = list(decades)
    kept = set(range(1, min(len(ordered), max(0, int(limit))) + 1))
    if current is not None:
        for position, period in enumerate(ordered, start=1):
            if period.index == current.index:
                kept.add(position)
                break
    return kept
