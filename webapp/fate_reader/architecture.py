"""``MajorChartArchitecture`` — which chính tinh system holds each load-bearing seat.

Why this module exists
======================

Section 1.4 *Cấu trúc nổi bật của lá số* was ordered by accident. The claims it renders are sorted
in :func:`composition.CompositionContext.claims_for` by ``(kind, text_vi, claim_id)`` — that is,
**alphabetically by the internal ontology enum name** — so ``DESCRIPTIVE_CONFIGURATION`` leads every
chart ever produced, purely because ``D`` sorts before ``F``, ``P``, ``S`` and ``V``. The reader
therefore met "Kình Dương – Đà La tạo thế giáp tại cung Thiên Di" before anything had told them what
the chart is *built out of*, and the whole-chart chính tinh architecture never appeared at all: the
two ``STAR_FAMILY`` concepts are ``DIAGNOSTIC_ONLY`` (``reportability.CONCEPT_OVERRIDES``) and
``RELEVANCE_POLICY_S27`` does not grant them standing approval.

So 1.4 opened with local detail and never stated the architecture. That is the reported problem.

What this module is, and what it deliberately is not
====================================================

It is a **downstream read model over canonical facts** — the shape :class:`foundation.ContextFacet`
already established — and it is *not* a new detector, a new pattern, or a new doctrine:

* **It recreates no calculation.** Star placement comes from :func:`canon.star_position_facts`, and
  the geometry comes off the chart's own palace objects, which already carry ``tamHopPalaces``,
  ``xungPalace`` and ``branchName``. Nothing here re-derives a trine or an opposition.
* **It mints no name.** System membership is read from :data:`patterns.DEFINITIONS`, the existing
  ``_chinh_tinh_group`` definitions, so a star cannot belong to a set here that it does not belong to
  there. No fourth system is invented for the three chính tinh that the registry leaves unassigned
  (Liêm Trinh, Cự Môn, Thái Dương) — they are reported by name with no system, which is the honest
  answer and a recorded gap.
* **It never says "cách".** The registry is emphatic that a ``STAR_FAMILY`` names nothing
  (``STAR_FAMILY`` + ``target_constraints`` is a fatal ``RegistryV2Error``: *"neo vào là quay lại
  thành cách có tên"*). Every rendering here says **bộ** — a set of stars — and the ontology
  classification of those concepts is untouched.
* **It asserts no meaning.** Same discipline as :mod:`structure_gloss`: geometry and place, never a
  verdict. Which system sits where is a placement fact; what that *implies* is a synthesis question,
  and every synthesis conclusion still needs a named rule under ``FR_CROSS_SOURCE_SYNTHESIS_2.1``.

Position, not presence — the finding that shapes the whole module
=================================================================

``SAT_PHA_THAM_FAMILY``'s registry note records the most important thing S2.5 learned:

    *"Phát hiện quan trọng nhất của S2.5: một phép dò đúng trên MỌI lá số không phải một phép dò."*

Sát Phá Tham are in tam hợp on **every** chart by construction, so "this chart has Sát Phá Tham" is
information-free — and a "major architecture" block that announced it would be exactly the
non-detector that note warns about. What varies per chart, and what a reader actually needs, is
**where each system sits**: which system holds Mệnh, which holds the Mệnh–Quan–Tài trine, what
answers from Thiên Di, and where Thân falls. That is what this read model reports.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import canon, patterns as pt
from .foundation import (
    COMPLETENESS_FACT_ONLY,
    COMPLETENESS_NOT_APPLICABLE,
    ContextFacet,
    STATUS_ABSENT,
    STATUS_PRESENT,
)

#: The chính tinh sets, in the order a reading names them. Membership is **read** from the v1
#: ``_chinh_tinh_group`` definitions rather than retyped, so this module cannot drift from the
#: detector. Only these three exist; see the module docstring on why no fourth is invented.
SYSTEM_IDS: tuple[str, ...] = ("TU_PHU_VU_TUONG", "SAT_PHA_THAM", "CO_NGUYET_DONG_LUONG")

#: Rendered as a **set of stars**, never as a cách. The noun carries the ontology distinction into
#: the Vietnamese, which is the one place a reader could otherwise mistake one for the other.
SYSTEM_NOUN = "bộ"

#: The seats a chart is read from. Mệnh and its trine are the chart's own axis; the opposition is
#: what answers it; Thân is where the second half of life is weighted. Nothing else is claimed to be
#: load-bearing, because nothing else has a sourced rule saying so.
SEAT_MENH = "MENH"
SEAT_TRINE = "MENH_TRINE"
SEAT_OPPOSITION = "OPPOSITION"
SEAT_THAN = "THAN"

RULE_ARCHITECTURE = "RULE_MAJOR_CHART_ARCHITECTURE_PLACEMENT_v1"
RULE_VERSION = "1.0"

#: What :func:`build` may raise on a malformed or partial chart. Declared here, beside the code that
#: can raise it, so both callers catch the same set — a second list maintained at a call site is how
#: one surface degrades and the other 500s on the same chart.
#:
#: The tier is additive, so it must never take its section down with it: 1.4 without its opening
#: paragraph is the section exactly as it shipped before this module existed.
BUILD_ERRORS = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def _system_members() -> dict[str, tuple[str, ...]]:
    """``system id -> star codes``, from the existing definitions. Never a second copy."""
    out: dict[str, tuple[str, ...]] = {}
    for system_id in SYSTEM_IDS:
        definition = pt.DEFINITIONS.get(system_id)
        if definition is None:
            continue
        out[system_id] = tuple(definition.required_stars)
    return out


def _system_names() -> dict[str, str]:
    out: dict[str, str] = {}
    for system_id in SYSTEM_IDS:
        definition = pt.DEFINITIONS.get(system_id)
        if definition is not None:
            out[system_id] = str(getattr(definition, "name_vi", "") or system_id)
    return out


def system_of(star_code: str) -> str:
    """Which declared set a chính tinh belongs to, or ``""`` for the three that belong to none."""
    for system_id, members in _system_members().items():
        if star_code in members:
            return system_id
    return ""


def _star_names() -> dict[str, str]:
    """``code -> Vietnamese name``. Inverted from the canonical table, not retyped."""
    return {code: name for name, code in canon.ALL_STAR_CODES.items()}


def _join_vi(parts) -> str:
    """``a, b và c`` — a Vietnamese list that reads as a sentence rather than as a row.

    Worth doing properly rather than joining on commas: the reading's own lint treats a run of
    delimiter-separated fragments as engine output, and it is not wrong to.
    """
    items = [str(p) for p in parts if str(p)]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " và " + items[-1]


@dataclass(frozen=True)
class Seat:
    """One load-bearing position, and the chính tinh actually sitting on it.

    ``fact_ids`` are references into :func:`canon.star_position_facts`, never copies of the values —
    the same rule :class:`foundation.NatalFoundationContext` follows, and for the same reason: a
    second table holding the same placement is a second source of truth.
    """

    seat: str
    palace_vi: str
    branch_vi: str
    star_codes: tuple[str, ...] = ()
    star_names: tuple[str, ...] = ()
    brightness: tuple[str, ...] = ()
    systems: tuple[str, ...] = ()
    fact_ids: tuple[str, ...] = ()

    @property
    def empty(self) -> bool:
        """No chính tinh here — vô chính diệu. An answer, not a gap."""
        return not self.star_codes

    def to_dict(self) -> dict:
        return {
            "seat": self.seat,
            "palaceVi": self.palace_vi,
            "branchVi": self.branch_vi,
            "starCodes": list(self.star_codes),
            "starNames": list(self.star_names),
            "brightness": list(self.brightness),
            "systems": list(self.systems),
            "factIds": list(self.fact_ids),
        }


@dataclass(frozen=True)
class MajorChartArchitecture:
    """Which chính tinh systems hold the chart's load-bearing seats, and where else they reach.

    ``completeness`` is ``FACT_ONLY`` whenever there is a chart to read, and it is deliberate: every
    statement this model supports is a placement, and no placement carries a sourced *meaning* on
    the current ruleset. Saying ``COMPLETE`` would claim an interpretation layer that does not exist.
    """

    menh: Seat
    trine: tuple[Seat, ...]
    opposition: Seat
    than: Seat
    #: ``system id -> the palaces it occupies``, so a reading can say where a set reaches without
    #: walking the board again.
    reach: tuple[tuple[str, tuple[str, ...]], ...]
    unassigned: ContextFacet
    completeness: str

    def to_dict(self) -> dict:
        return {
            "menh": self.menh.to_dict(),
            "trine": [s.to_dict() for s in self.trine],
            "opposition": self.opposition.to_dict(),
            "than": self.than.to_dict(),
            "reach": {sid: list(palaces) for sid, palaces in self.reach},
            "unassigned": self.unassigned.to_dict(),
            "completeness": self.completeness,
            "ruleId": RULE_ARCHITECTURE,
            "ruleVersion": RULE_VERSION,
        }

    # -- rendering ---------------------------------------------------------------------------------
    #
    # The sentences live here rather than in the presentation layer for the same reason
    # ``_structure_entries`` builds its own ``line``: the page, the payload and the PDF must not be
    # free to assemble the halves differently, and the "nothing is composed downstream" audits have
    # to be able to find the sentence a reader actually sees.

    def lines(self) -> tuple[str, ...]:
        """The architecture, in the order it should be read. Placement only — never a verdict."""
        out: list[str] = []

        if self.menh.empty:
            out.append(
                f"Cung Mệnh ({self.menh.branch_vi}) không có chính tinh nào tọa thủ "
                f"(vô chính diệu), nên trục Mệnh mượn cấu trúc từ các cung hội chiếu.")
        else:
            out.append(f"Cung Mệnh ({self.menh.branch_vi}) do {self._stars_phrase(self.menh)} "
                       f"tọa thủ{self._systems_suffix(self.menh)}.")

        trine_named = [s for s in self.trine if not s.empty]
        if trine_named:
            parts = [f"{s.palace_vi} ({s.branch_vi}) có {self._stars_phrase(s)}"
                     f"{self._systems_suffix(s)}" for s in trine_named]
            out.append("Cùng tam hợp với Mệnh: " + "; ".join(parts) + ".")

        if self.opposition.empty:
            out.append(f"Đối diện qua xung chiếu, cung {self.opposition.palace_vi} "
                       f"({self.opposition.branch_vi}) cũng không có chính tinh.")
        else:
            out.append(f"Đối diện qua xung chiếu là cung {self.opposition.palace_vi} "
                       f"({self.opposition.branch_vi}) với {self._stars_phrase(self.opposition)}"
                       f"{self._systems_suffix(self.opposition)}.")

        if self.than.seat and self.than.palace_vi:
            if self.than.empty:
                out.append(f"Thân cư {self.than.palace_vi} ({self.than.branch_vi}), "
                           f"không có chính tinh tọa thủ.")
            else:
                out.append(f"Thân cư {self.than.palace_vi} ({self.than.branch_vi}) "
                           f"với {self._stars_phrase(self.than)}.")

        # One sentence per set, not one semicolon-joined row for all three. Three or more
        # semicolon-separated groups is precisely the engine's plain-summary shape that
        # ``user_copy.is_technical_list`` exists to keep out of a reader-facing level, and it was
        # right to catch it: the joined form read as a dump of the board rather than as a sentence
        # about the chart.
        names = _system_names()
        for index, (system_id, palaces) in enumerate(self.reach):
            if not palaces:
                continue
            lead = "Trên toàn lá số, " if index == 0 else ""
            noun = SYSTEM_NOUN if index == 0 else SYSTEM_NOUN.capitalize()
            out.append(f"{lead}{noun} {names.get(system_id, system_id)} "
                       f"nằm ở {_join_vi(palaces)}.")

        return tuple(out)

    def axis_line(self, palace_names) -> str:
        """One line of architecture **context** for a 2.x axis — its own palaces only.

        Section 2.x must not restate 1.4. It gets the part of the architecture that lands on the
        palaces it actually reads, and nothing else, so the axis can be written against the chart's
        structure without the overview being pasted underneath it a second time.
        """
        wanted = {str(p) for p in (palace_names or ())}
        if not wanted:
            return ""
        seats = [self.menh, *self.trine, self.opposition, self.than]
        seen: set[str] = set()
        parts: list[str] = []
        for seat in seats:
            if seat.palace_vi not in wanted or seat.palace_vi in seen or seat.empty:
                continue
            seen.add(seat.palace_vi)
            parts.append(f"{seat.palace_vi} có {self._stars_phrase(seat)}")
        if not parts:
            return ""
        return "Theo kiến trúc chung của lá số: " + "; ".join(parts) + "."

    # -- helpers -----------------------------------------------------------------------------------

    @staticmethod
    def _stars_phrase(seat: Seat) -> str:
        bits: list[str] = []
        for index, name in enumerate(seat.star_names):
            bright = seat.brightness[index] if index < len(seat.brightness) else ""
            bits.append(f"{name} {bright}".strip() if bright else name)
        return " – ".join(bits)

    @staticmethod
    def _systems_suffix(seat: Seat) -> str:
        """Name the sets at this seat — and never over-claim a mixed one.

        Three of the fourteen chính tinh (Liêm Trinh, Cự Môn, Thái Dương) belong to no declared set,
        so a seat can legitimately hold one star that is in a set and one that is not. Writing
        "thuộc bộ Cơ Nguyệt Đồng Lương" under *Thái Âm – Thái Dương* would quietly enrol Thái Dương
        in a set the registry never puts it in, which is precisely the kind of invented membership
        this module exists not to do.
        """
        names = _system_names()
        labels = [f"{SYSTEM_NOUN} {names.get(sid, sid)}" for sid in seat.systems]
        if not labels:
            return ""
        assigned = sum(1 for code in seat.star_codes if system_of(code))
        verb = "thuộc" if assigned == len(seat.star_codes) else "có sao thuộc"
        return f" ({verb} " + ", ".join(labels) + ")"


def _palace_index(chart: dict) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for palace in chart.get("palaces") or []:
        try:
            out[int(palace.get("branch", -1))] = palace
        except (TypeError, ValueError):
            continue
    out.pop(-1, None)
    return out


def _seat(chart_facts, palace: dict | None, seat_id: str) -> Seat:
    """Build one seat from the palace object and the canonical placement facts for its branch."""
    if not palace:
        return Seat(seat=seat_id, palace_vi="", branch_vi="")
    branch = int(palace.get("branch", -1))
    names = _star_names()
    codes: list[str] = []
    star_names: list[str] = []
    brightness: list[str] = []
    fact_ids: list[str] = []
    systems: list[str] = []
    for fact in chart_facts:
        detail = fact.detail or {}
        if detail.get("kind") != canon.KIND_NATAL or detail.get("system") != "chính tinh":
            continue
        if int(detail.get("branch", -1)) != branch:
            continue
        code = str(detail.get("starCode") or "")
        if not code or code in codes:
            continue
        codes.append(code)
        star_names.append(str(detail.get("star") or names.get(code, code)))
        brightness.append(str(detail.get("brightness") or ""))
        fact_ids.append(fact.fact_id)
        system_id = system_of(code)
        if system_id and system_id not in systems:
            systems.append(system_id)
    return Seat(
        seat=seat_id,
        palace_vi=str(palace.get("name") or ""),
        branch_vi=str(palace.get("branchName") or ""),
        star_codes=tuple(codes),
        star_names=tuple(star_names),
        brightness=tuple(brightness),
        systems=tuple(systems),
        fact_ids=tuple(fact_ids),
    )


def build(chart: dict) -> MajorChartArchitecture:
    """Read the chart's major architecture. Pure function over ``chart``; nothing is cached.

    Cheap enough not to need a cache of its own — it is one pass over the placement facts already
    built for the snapshot — and staying uncached means it can never disagree with the chart it was
    derived from, which a separately-keyed cache eventually would.
    """
    palaces = _palace_index(chart)
    if not palaces:
        empty = Seat(seat="", palace_vi="", branch_vi="")
        return MajorChartArchitecture(
            menh=empty, trine=(), opposition=empty, than=empty, reach=(),
            unassigned=ContextFacet(name="chinh_tinh_khong_thuoc_bo", status=STATUS_ABSENT),
            completeness=COMPLETENESS_NOT_APPLICABLE,
        )

    facts = canon.star_position_facts(chart)

    menh_branch = int((chart.get("menh") or {}).get("branch", -1))
    than_branch = int((chart.get("than") or {}).get("branch", -1))
    menh_palace = palaces.get(menh_branch)

    # The trine and the opposition are read off the palace the chart already computed them for.
    # Re-deriving them from the branch index would be a second implementation of the board's own
    # geometry, and the two would eventually disagree.
    trine_names = [str(entry.get("branchName") or "")
                   for entry in ((menh_palace or {}).get("tamHopPalaces") or [])]
    by_branch_name = {str(p.get("branchName") or ""): p for p in palaces.values()}
    trine_seats = tuple(_seat(facts, by_branch_name.get(name), SEAT_TRINE)
                        for name in trine_names if by_branch_name.get(name))
    opposition_palace = by_branch_name.get(str((menh_palace or {}).get("xungBranchName") or ""))

    menh = _seat(facts, menh_palace, SEAT_MENH)
    opposition = _seat(facts, opposition_palace, SEAT_OPPOSITION)
    than = _seat(facts, palaces.get(than_branch), SEAT_THAN)

    # Where each set reaches across the whole board — the "and they interact like this" half of the
    # brief, expressed as occupancy rather than as an effect.
    reach: dict[str, list[str]] = {}
    unassigned: list[str] = []
    for branch in sorted(palaces):
        seat = _seat(facts, palaces[branch], "")
        for index, code in enumerate(seat.star_codes):
            system_id = system_of(code)
            label = seat.palace_vi or seat.branch_vi
            if system_id:
                if label not in reach.setdefault(system_id, []):
                    reach[system_id].append(label)
            else:
                name = seat.star_names[index] if index < len(seat.star_names) else code
                entry = f"{name} ({label})"
                if entry not in unassigned:
                    unassigned.append(entry)

    ordered_reach = tuple((sid, tuple(reach.get(sid, ()))) for sid in SYSTEM_IDS if reach.get(sid))

    return MajorChartArchitecture(
        menh=menh,
        trine=trine_seats,
        opposition=opposition,
        than=than,
        reach=ordered_reach,
        unassigned=ContextFacet(
            name="chinh_tinh_khong_thuoc_bo",
            status=STATUS_PRESENT if unassigned else STATUS_ABSENT,
            note=("; ".join(unassigned) if unassigned else
                  "Mọi chính tinh trên lá số này đều thuộc một bộ đã khai báo."),
        ),
        completeness=COMPLETENESS_FACT_ONLY,
    )
