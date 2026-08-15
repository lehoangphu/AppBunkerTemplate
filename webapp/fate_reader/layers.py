"""The two ten-year objects, as two types that cannot be mistaken for one another.

A Vietnamese reading calls both of these "đại vận", and the app duly stored both as a bare stem
string — at which point nothing in the code could tell them apart, and the Bát Tự reasoning layer
read the Tử Vi one for years without a single error being raised.

- :class:`ZiWeiPalaceStem` — ``ziwei_palace_stem``. The can of a **Tử Vi palace**, derived from the
  birth-year stem through Ngũ Hổ Độn and fixed by the palace's branch. It roots that period's tứ hóa
  and nothing else. Twelve palaces get ten stems, so two pairs of palaces share one — which is why
  the Tử Vi layer legitimately talks about repeated sets.
- :class:`BaziLuckPillar` — ``bazi_luck_pillar``. A **full pillar** of the Bát Tự luck run: can and
  chi together, the next cell of the sexagenary cycle, with an age band that starts on a fraction of
  a year decided by the solar terms.

The separation is enforced at the **type** layer, not by naming: :func:`reject_ziwei_stem` raises on
a :class:`ZiWeiPalaceStem` wherever the Bát Tự layer takes a value, and :class:`BaziLuckPillar`
refuses to be constructed from one. A convention would have been quietly reverted by the next edit
that needed a stem in a hurry; a ``TypeError`` cannot be.
"""

from __future__ import annotations

from dataclasses import dataclass

from .lunar import CAN, CHI

ZIWEI_LAYER = "ziwei_palace_stem"
BAZI_LAYER = "bazi_luck_pillar"


class ZiWeiPalaceStem(str):
    """The can of a Tử Vi palace under Ngũ Hổ Độn. Tử Vi layer only.

    A ``str`` subclass so the chart JSON, the templates and the PDF keep rendering it exactly as
    before, while every Bát Tự entry point can still recognise and refuse it. It carries its own
    provenance, so an error message can say where the value came from instead of naming a field.
    """

    __slots__ = ("branch", "year_can")

    layer = ZIWEI_LAYER

    def __new__(cls, name: str, branch: int = -1, year_can: int = -1) -> "ZiWeiPalaceStem":
        obj = super().__new__(cls, name)
        object.__setattr__(obj, "branch", branch)
        object.__setattr__(obj, "year_can", year_can)
        return obj

    @property
    def provenance(self) -> str:
        return "Ngũ Hổ Độn từ can năm + địa chi cung (đối tượng Tử Vi)"


def reject_ziwei_stem(value: object, where: str = "") -> None:
    """Raise if a Tử Vi palace stem is being handed to the Bát Tự layer.

    Called at every public boundary of ``bazi.py``. The message names both layers, because the whole
    class of bug is someone reasonably assuming the two are the same number.
    """
    if isinstance(value, ZiWeiPalaceStem):
        raise TypeError(
            f"{ZIWEI_LAYER} không được dùng ở lớp Bát Tự"
            + (f" ({where})" if where else "")
            + f": '{value}' là {value.provenance}, không phải một trụ đại vận Bát Tự. "
            f"Lớp Bát Tự chỉ đọc {BAZI_LAYER} (can + chi, khởi từ trụ tháng)."
        )


@dataclass(frozen=True)
class BaziLuckPillar:
    """One ten-year luck pillar of the Bát Tự run — a full can-chi with its own age band.

    ``start_age``/``end_age`` are **real** ages carrying a fraction, and they are this layer's own:
    they come from the solar-term count, never from a Tử Vi cục. Storing the can alone is forbidden
    (see :mod:`fate_reader.bazi`) — the branch carries half the events worth reading.
    """

    index: int
    can_index: int
    chi_index: int
    start_age: float
    end_age: float
    birth_year: int

    layer = BAZI_LAYER

    def __post_init__(self) -> None:
        reject_ziwei_stem(self.can_index, "BaziLuckPillar.can_index")
        if not 0 <= self.can_index < 10 or not 0 <= self.chi_index < 12:
            raise ValueError(f"trụ đại vận Bát Tự không hợp lệ: ({self.can_index}, {self.chi_index})")

    @property
    def can(self) -> str:
        return CAN[self.can_index]

    @property
    def chi(self) -> str:
        return CHI[self.chi_index]

    @property
    def name(self) -> str:
        return f"{self.can} {self.chi}"

    @property
    def cell(self) -> int:
        """This pillar's 0..59 position in the sexagenary cycle."""
        for n in range(60):
            if n % 10 == self.can_index and n % 12 == self.chi_index:
                return n
        raise ValueError(f"{self.name} is not a valid can-chi pair")

    @property
    def start_year(self) -> int:
        return self.birth_year + int(self.start_age)

    @property
    def end_year(self) -> int:
        return self.birth_year + int(self.end_age)

    def to_dict(self) -> dict:
        return {
            "layer": BAZI_LAYER,
            "index": self.index,
            "can": self.can,
            "chi": self.chi,
            "name": self.name,
            "canIndex": self.can_index,
            "chiIndex": self.chi_index,
            "cell": self.cell,
            "startAge": round(self.start_age, 2),
            "endAge": round(self.end_age, 2),
            "startYear": self.start_year,
            "endYear": self.end_year,
        }
