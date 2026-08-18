"""Lớp dữ kiện chuẩn (Canonical Fact Layer) — mọi dữ kiện kỹ thuật được tính trước và **khóa lại**.

Why this module exists
----------------------

:mod:`fate_reader.synthesis` already separated *rules* from *output text*. What it did not separate
was **geometry from naming**, and it had no place to put the facts a reading keeps re-deriving in
prose: where a star sits, which branch is flanked by which pair, what a branch is to another branch,
and what each layer calls a given cell. Those four things were being *described* in the brief and
then silently **recomputed** by the narrative model — which is how a reading came to name a relation
the engine never asserted, and to call the same cell by three different palace names in one page.

The fix is the pipeline the rule layer now runs on, and it is one-directional::

    Raw birth data → Canonical calculations → Canonical facts → Rule matching
                   → Approved synthesis → Narrative

This module owns the third step. Everything here is:

**Structured.** A fact is a :class:`CanonicalFact` with a stable ``fact_id``, never a sentence. A
rule cites ``fact_id``; a synthesis record lists the ``fact_id`` s it consumed; the appendix can
therefore say exactly which facts a paragraph rests on.

**Locked.** Facts are computed once per chart, from the engine, and frozen. The narrative model
receives them as a table to *say*, never as inputs to reason from. It may not place a star, may not
name a relation, may not decide which palace is affected, and may not merge two facts — merging is
:func:`fate_reader.synthesis.synthesis_licence`'s decision, taken in code.

**Frame-free where it must be.** This is the part item 5 of the redesign is about, and it is
enforced at construction rather than by convention: a ``star_position``, ``flanked_branch`` or
``branch_relation`` fact that carries a *palace name* raises :class:`GeometryLeak`. Geometry says
``KINH_DA flank branch NGO``; what Ngọ is *called* is a separate ``palace_mapping`` fact, one per
layer, resolved through the single resolver in :func:`fate_reader.synthesis.palace_map`. The old
shape stored the conclusion "Kình Đà giáp bản mệnh" as a fact, which is a geometry fact and a natal
palace name welded together — true on the natal board, wrong the moment the same cell is read in a
đại vận or a lưu niên, and impossible to notice because the sentence never said which board it meant.

The families
------------

======================  ====================================================================
``star_position``       Which branch a star occupies. Natal stars and lưu stars are separate
                        facts (``kind``), because they belong to different boards.
``flanked_branch``      A branch pinched between a known pair (Kình–Đà, Không–Kiếp, …).
                        **Branch only** — no palace name, in any layer.
``palace_mapping``      What one layer calls one branch, from that layer's cycle. The only
                        place a palace *name* is allowed to appear.
``branch_relation``     LIU_HE / LUC_XUNG / TAM_HOP / LUC_HAI / TUONG_HINH / TUONG_PHA /
                        SAME_BRANCH / NO_RELATION between branches, with ``participants`` so a
                        three-branch tam hình is expressible. Named by the engine, never by the
                        model; the one table lives in :mod:`fate_reader.relations`.
``void_position``       Tuần / Triệt on a branch — position only; meaning needs a named rule.
``transformation``      One tứ hóa, with the cycle that produced it, from
                        :func:`fate_reader.synthesis.transformation_records`.
======================  ====================================================================

This module imports :mod:`fate_reader.synthesis` at import time and :mod:`fate_reader.tuvi` lazily,
so the dependency runs one way: ``tuvi → synthesis → canon``. :mod:`fate_reader.synthesis` reaches
back into this module only inside functions.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field

from . import relations, synthesis
from .synthesis import (
    BRANCH_CODES,
    BRANCH_NAMES_VI,
    LAYER_ANNUAL,
    LAYER_DECADE,
    LAYER_NATAL,
    MODULES,
    RULESET_ID,
    VOID_CODES,
)

_log = logging.getLogger(__name__)

# --- Families -------------------------------------------------------------------------------------

FAMILY_STAR_POSITION = "star_position"
FAMILY_FLANKED_BRANCH = "flanked_branch"
FAMILY_PALACE_MAPPING = "palace_mapping"
FAMILY_BRANCH_RELATION = "branch_relation"
FAMILY_VOID_POSITION = "void_position"
FAMILY_TRANSFORMATION = "transformation"

#: Source Locking S2.7 — a **derived** family, not one of the six the snapshot builds. It is a count
#: over ``star_position`` facts of the same board ("how many chính tinh sit in this cung"), so it
#: adds no placement, no rule and no source of its own; it is listed here only so the modules that
#: check what a verdict may rest on can name it. Deliberately kept out of :data:`FAMILIES`: putting
#: it in would make the snapshot builder responsible for producing it, and the whole point is that
#: it is derived from facts the snapshot already holds. See :mod:`fate_reader.palace_state`.
FAMILY_PALACE_MAIN_STAR_STATE = "palace_main_star_state"

FAMILIES = (
    FAMILY_STAR_POSITION,
    FAMILY_FLANKED_BRANCH,
    FAMILY_PALACE_MAPPING,
    FAMILY_BRANCH_RELATION,
    FAMILY_VOID_POSITION,
    FAMILY_TRANSFORMATION,
)

#: The families that describe the *board* rather than a reading of it. A palace name in one of these
#: is the geometry/naming fusion this layer exists to prevent, so it is refused at construction.
GEOMETRY_FAMILIES = (FAMILY_STAR_POSITION, FAMILY_FLANKED_BRANCH, FAMILY_BRANCH_RELATION)

# --- Branch relations: one table, re-exported here as the canonical API ----------------------------
#
# The table itself lives in :mod:`fate_reader.relations`, which imports nothing but the branch names
# so *every* layer can read it without a cycle — that is the whole point: ``tuvi``'s chart grid,
# ``compare``'s con giáp comparison and this fact layer were each carrying their own copy, and only
# this one knew lục hợp and lục hại at all. None of the three knew tương hình or tương phá, which is
# how a reading that wanted to mention a hình had no engine answer to quote and made one up.
#
# ``canon.branch_relation`` stays the name the rules and the appendix cite, so nothing downstream
# has to learn a new import; it is now a re-export rather than a second implementation.

BRANCH_RELATIONS = relations.BRANCH_RELATIONS
BRANCH_RELATION_PRECEDENCE = relations.PRECEDENCE

REL_SAME_BRANCH = relations.REL_SAME_BRANCH
REL_LIU_HE = relations.REL_LIU_HE          # lục hợp — the six binding pairs
REL_LUC_XUNG = relations.REL_LUC_XUNG      # lục xung — six apart, the facing cell
REL_TAM_HOP = relations.REL_TAM_HOP        # tam hợp — the trine, four either side
REL_LUC_HAI = relations.REL_LUC_HAI        # lục hại
REL_TUONG_HINH = relations.REL_TUONG_HINH  # tương hình — tam hình, vô lễ, tự hình
REL_TUONG_PHA = relations.REL_TUONG_PHA    # tương phá
REL_NO_RELATION = relations.REL_NO_RELATION

#: The codes a reading is handed in the locked-fact block. ``SAME_BRANCH`` and ``NO_RELATION`` are
#: true and uninteresting — a table of them would crowd out the relations that carry a claim.
NAMED_BRANCH_RELATIONS = (
    REL_LIU_HE, REL_LUC_XUNG, REL_TAM_HOP, REL_LUC_HAI, REL_TUONG_HINH, REL_TUONG_PHA,
)

#: The canonical relation code between two branches — the **headline**, one name for the pair.
#: Deterministic, symmetric and total. It is a label, not an input: calculating from it discards
#: every other code an overlapping pair carries, so consumers use ``branch_relation_view`` or
#: ``branch_relation_codes`` and act on all of them. This module is the only one allowed the narrow
#: call, because it is what chooses the headline a fact publishes.
branch_relation = relations.relation
#: The whole pairwise answer — headline plus every applicable code and group.
branch_relation_view = relations.view
#: Every group covering two branches, in precedence order — the lossless form.
branch_relations_between = relations.relations_between
#: Every group fully present among a set of branches.
branch_relations_among = relations.relations_among
#: Every group these occurrences form, whole (``COMPLETE``) or in part (``PARTIAL``).
branch_relation_formations = relations.formations
branch_relation_codes = relations.relation_codes
branch_relation_label_vi = relations.relation_label_vi

FORMATION_MEMBERSHIP = relations.FORMATION_MEMBERSHIP
FORMATION_PARTIAL = relations.FORMATION_PARTIAL
FORMATION_COMPLETE = relations.FORMATION_COMPLETE
FORMATION_STATUSES = relations.FORMATION_STATUSES

#: The two geometry generators, re-exported for the same reason as the table: "the branch facing x"
#: and "the two branches trining x" are relation questions, so they are answered in one place.
opposite_branch = relations.opposite
tam_hop_branches = relations.trine_partners


# --- Star vocabulary ------------------------------------------------------------------------------
#
# ``synthesis.STAR_CODES`` is deliberately the narrow set the palace rules match on. The geometry
# layer needs the sát tinh too — Kình Dương and Đà La are the whole of the flank rule — so the
# superset lives here, next to the only thing that uses it. Widening ``synthesis.STAR_CODES`` itself
# would silently change what ``palace_facts`` puts in every existing record.

AUX_STAR_CODES = {
    "Kình Dương": "KINH_DUONG",
    "Đà La": "DA_LA",
    "Hỏa Tinh": "HOA_TINH",
    "Linh Tinh": "LINH_TINH",
    "Địa Không": "DIA_KHONG",
    "Địa Kiếp": "DIA_KIEP",
    "Thiên Khôi": "THIEN_KHOI",
    "Thiên Việt": "THIEN_VIET",
    "Thiên Hình": "THIEN_HINH",
    "Thiên Mã": "THIEN_MA",
    "Hồng Loan": "HONG_LOAN",
    "Đào Hoa": "DAO_HOA",
    "Kiếp Sát": "KIEP_SAT",
    "Thiên Riêu": "THIEN_RIEU",
    # Source Locking S2.7 §5 — canonicalisation, not an astrology change. ``tuvi.py`` has always
    # placed these two deterministically ((Văn Xương + ngày − 1) and (Văn Khúc − ngày + 1)) and they
    # have always appeared on the board; what they lacked was a canonical identity, so no definition
    # was allowed to name them and no claim could cite their position. Adding the two rows gives the
    # fact layer a name for something the engine already knew, and **nothing else**: the placement
    # rule is untouched, no interpretation is attached, no cát/sát class is implied, and no
    # PatternDefinition begins using them (``QUY_TINH_GIAP_MENH`` stays PREREQUISITE_PENDING because
    # building it would be doctrine, which S2.7 forbids).
    "Ân Quang": "AN_QUANG",
    "Thiên Quý": "THIEN_QUY",
}

#: The two codes S2.7 canonicalised, kept as a named tuple so the zero-drift test and the package
#: generator ask the registry rather than repeating a literal.
S27_CANONICALISED_STAR_CODES = ("AN_QUANG", "THIEN_QUY")

#: Every star this layer can name, display name → code.
ALL_STAR_CODES: dict[str, str] = {**synthesis.STAR_CODES, **AUX_STAR_CODES}
ALL_STAR_NAMES: dict[str, str] = {code: name for name, code in ALL_STAR_CODES.items()}

#: Pairs whose flanking is a named configuration. The label is the pair's own code — it names the
#: *pair*, never the palace it happens to pinch on one board.
FLANK_PAIRS = (
    ("KINH_DUONG", "DA_LA", "KINH_DA"),
    ("DIA_KHONG", "DIA_KIEP", "KHONG_KIEP"),
    ("HOA_TINH", "LINH_TINH", "HOA_LINH"),
    ("TA_PHU", "HUU_BAT", "TA_HUU"),
    ("VAN_XUONG", "VAN_KHUC", "XUONG_KHUC"),
    ("THIEN_KHOI", "THIEN_VIET", "KHOI_VIET"),
)

FLANK_LABELS_VI = {
    "KINH_DA": "Kình Dương – Đà La",
    "KHONG_KIEP": "Địa Không – Địa Kiếp",
    "HOA_LINH": "Hỏa Tinh – Linh Tinh",
    "TA_HUU": "Tả Phụ – Hữu Bật",
    "XUONG_KHUC": "Văn Xương – Văn Khúc",
    "KHOI_VIET": "Thiên Khôi – Thiên Việt",
}

KIND_NATAL = "natal"
KIND_LUU = "luu"

#: Where each family's numbers come from, so a fact can be traced without reading this file.
FACT_SOURCES = {
    FAMILY_STAR_POSITION: MODULES["star_placement_source"]["id"],
    FAMILY_FLANKED_BRANCH: MODULES["star_placement_source"]["id"],
    FAMILY_PALACE_MAPPING: MODULES["palace_rotation_source"]["id"],
    FAMILY_BRANCH_RELATION: "FR_BRANCH_RELATION_CANONICAL_v1.0",
    FAMILY_VOID_POSITION: MODULES["void_rule_source"]["id"],
    FAMILY_TRANSFORMATION: MODULES["transformation_mapping_source"]["id"],
}

#: The palace names a geometry fact must never contain. Checked as a set of *values*, so a fact that
#: smuggles one in through a nested detail is caught as surely as one that puts it in ``value``.
_PALACE_NAMES = frozenset(synthesis.PALACE_CODES) | frozenset(synthesis.PALACE_CODES.values())


class GeometryLeak(ValueError):
    """A geometry fact tried to carry a palace name.

    Raised at construction, not audited afterwards, because the fusion it prevents is invisible once
    the value exists: "Kình Đà giáp Mệnh" reads like one fact and is really two, one of which is only
    true on one of the three boards.
    """


@dataclass(frozen=True)
class CanonicalFact:
    """One locked, machine-readable datum. Never a sentence, never a conclusion."""

    family: str
    subject: str
    value: str
    #: ``""`` for frame-free geometry. Only ``palace_mapping`` and ``transformation`` carry a layer.
    layer: str = ""
    detail: dict = field(default_factory=dict)
    source_id: str = ""

    def __post_init__(self) -> None:
        if self.family not in FAMILIES:
            raise ValueError(f"unknown fact family: {self.family!r}")
        if self.family in GEOMETRY_FAMILIES:
            if self.layer:
                raise GeometryLeak(
                    f"{self.family} là dữ kiện hình học của bàn cờ, không thuộc lớp nào: "
                    f"layer={self.layer!r}"
                )
            # Substring, not equality. The first draft compared whole values and let
            # ``"Mệnh nguyên cục"`` through as an anchor reason — a palace name and a layer welded
            # onto a frame-free relation, which is the exact fusion this class exists to refuse.
            for token in _walk_values(self.detail) + [self.subject, self.value]:
                hit = next((name for name in _PALACE_NAMES if name in token), "")
                if hit:
                    raise GeometryLeak(
                        f"{self.family} mang tên cung {hit!r} trong {token!r}. Hình học chỉ được nói "
                        "theo địa chi; tên cung là dữ kiện palace_mapping riêng của từng lớp."
                    )
        object.__setattr__(self, "source_id", self.source_id or FACT_SOURCES.get(self.family, ""))

    @property
    def fact_id(self) -> str:
        """``family:subject=value`` scoped by layer — stable across regenerations of one chart."""
        scope = f"@{self.layer}" if self.layer else ""
        return f"{self.family}:{self.subject}{scope}={self.value}"

    def to_dict(self) -> dict:
        return {
            "factId": self.fact_id,
            "family": self.family,
            "subject": self.subject,
            "value": self.value,
            "layer": self.layer,
            "detail": dict(self.detail),
            "sourceId": self.source_id,
        }


def _walk_values(detail: object) -> list[str]:
    """Every string anywhere in a nested detail — so a leak cannot hide one level down."""
    if isinstance(detail, str):
        return [detail]
    if isinstance(detail, dict):
        out: list[str] = []
        for value in detail.values():
            out.extend(_walk_values(value))
        return out
    if isinstance(detail, (list, tuple)):
        out = []
        for value in detail:
            out.extend(_walk_values(value))
        return out
    return []


def _branch_code(branch: int) -> str:
    return BRANCH_CODES[int(branch) % 12]


def _branch_vi(branch: int) -> str:
    return BRANCH_NAMES_VI[int(branch) % 12]


# --- The families ---------------------------------------------------------------------------------


def star_position_facts(chart: dict) -> list[CanonicalFact]:
    """Where every named star sits, as branches. Natal and lưu stars stay separate facts."""
    out: list[CanonicalFact] = []
    seen: set[tuple[str, str]] = set()
    for palace in chart.get("palaces") or []:
        branch = int(palace.get("branch", -1))
        if branch < 0:
            continue
        for star in palace.get("stars") or []:
            raw = str(star.get("name") or "")
            kind = KIND_LUU if raw.startswith("L.") else KIND_NATAL
            name = raw[2:] if kind == KIND_LUU else raw
            code = ALL_STAR_CODES.get(name)
            if not code:
                continue
            subject = f"LUU_{code}" if kind == KIND_LUU else code
            if (subject, _branch_code(branch)) in seen:
                continue
            seen.add((subject, _branch_code(branch)))
            detail = {
                "star": name,
                "starCode": code,
                "kind": kind,
                "branch": branch,
                "branchVi": _branch_vi(branch),
                "system": "chính tinh" if star.get("kind") == "chính" else "phụ tinh",
            }
            if star.get("bright"):
                detail["brightness"] = str(star["bright"])
            out.append(
                CanonicalFact(
                    family=FAMILY_STAR_POSITION,
                    subject=subject,
                    value=_branch_code(branch),
                    detail=detail,
                )
            )
    return sorted(out, key=lambda f: f.fact_id)


def flank_facts(chart: dict) -> list[CanonicalFact]:
    """Which branch each known pair pinches — geometry, with no palace name anywhere on it.

    A pair flanks branch *b* when one member sits at *b−1* and the other at *b+1*. Both boards are
    computed separately: a lưu Kình Dương flanking with a lưu Đà La is a fact about the year's board
    and must not be mixed with the natal one, which is exactly the sort of quiet cross-board join
    this layer exists to make impossible.
    """
    at: dict[str, set[int]] = {}
    for fact in star_position_facts(chart):
        at.setdefault(fact.subject, set()).add(int(fact.detail["branch"]))

    out: list[CanonicalFact] = []
    for prefix, kind in (("", KIND_NATAL), ("LUU_", KIND_LUU)):
        for first, second, label in FLANK_PAIRS:
            left = at.get(prefix + first) or set()
            right = at.get(prefix + second) or set()
            if not left or not right:
                continue
            for branch in range(12):
                before, after = (branch - 1) % 12, (branch + 1) % 12
                hit = (
                    (before in left and after in right)
                    or (before in right and after in left)
                )
                if not hit:
                    continue
                first_branch = before if before in left else after
                second_branch = after if first_branch == before else before
                out.append(
                    CanonicalFact(
                        family=FAMILY_FLANKED_BRANCH,
                        subject=(prefix + label),
                        value=_branch_code(branch),
                        detail={
                            "pair": label,
                            "pairVi": FLANK_LABELS_VI.get(label, label),
                            "kind": kind,
                            "branch": branch,
                            "branchVi": _branch_vi(branch),
                            "left": {
                                "starCode": first,
                                "star": ALL_STAR_NAMES.get(first, first),
                                "branch": first_branch,
                                "branchVi": _branch_vi(first_branch),
                            },
                            "right": {
                                "starCode": second,
                                "star": ALL_STAR_NAMES.get(second, second),
                                "branch": second_branch,
                                "branchVi": _branch_vi(second_branch),
                            },
                        },
                    )
                )
    return sorted(out, key=lambda f: f.fact_id)


def palace_mapping_facts(chart: dict, period_index: int | None = None) -> list[CanonicalFact]:
    """What each layer calls each branch — the **only** family allowed to carry a palace name.

    Every value comes from :func:`fate_reader.synthesis.palace_map`, so there is still exactly one
    palace resolver in the codebase and this layer merely records its answers as facts a rule can
    cite. The layer scope on the ``fact_id`` is what stops a natal name being quoted for a đại vận.
    """
    out: list[CanonicalFact] = []
    decade = synthesis.current_decade_cycle(chart, period_index)
    annual = synthesis.annual_cycle(chart)
    natal = synthesis.natal_cycle(chart)
    plans: list[tuple[str, str, dict]] = [
        (
            LAYER_NATAL,
            LAYER_NATAL,
            {"cycleId": natal.cycle_id if natal else "", "labelVi": natal.label_vi if natal else ""},
        )
    ]
    if decade is not None:
        plans.append(
            (
                LAYER_DECADE,
                f"{LAYER_DECADE}#{decade.index}",
                {"cycleId": decade.cycle_id, "labelVi": decade.label_vi, "decadeIndex": decade.index},
            )
        )
    if annual is not None:
        plans.append(
            (
                LAYER_ANNUAL,
                f"{LAYER_ANNUAL}:{annual.year}",
                {"cycleId": annual.cycle_id, "labelVi": annual.label_vi, "year": annual.year},
            )
        )

    for layer, scope, meta in plans:
        mapping = synthesis.palace_map(
            chart, layer, meta.get("cycleId") if layer == LAYER_DECADE else None
        )
        if not mapping:
            continue
        for branch, palace in sorted(mapping.items()):
            if not palace:
                continue
            out.append(
                CanonicalFact(
                    family=FAMILY_PALACE_MAPPING,
                    subject=_branch_code(branch),
                    value=palace,
                    layer=scope,
                    detail={
                        "branch": branch,
                        "branchVi": _branch_vi(branch),
                        "palace": palace,
                        "palaceCode": synthesis.PALACE_CODES.get(palace, ""),
                        "layer": layer,
                        "token": synthesis.palace_token(layer, palace, meta.get("year")),
                        **meta,
                    },
                )
            )
    return out


def _anchor_branches(chart: dict, period_index: int | None = None) -> dict[int, list[str]]:
    """The branches worth relating, each with **codes** for why it is one.

    Bounded on purpose. All 66 branch pairs are computable and none of them is interesting on its
    own; a relation matters when it joins two cells the chart has already singled out — a layer's
    Mệnh, the Thân palace, a flanked cell, or a cell carrying a transformation.

    The reasons are codes naming the layer's **anchor branch** (``NATAL_ANCHOR``,
    ``DECADE_ANCHOR#3``) rather than the rendered phrases they obviously want to be ("Mệnh nguyên
    cục"), because a rendered palace name on a frame-free relation is exactly the geometry/naming
    fusion this layer refuses — :class:`CanonicalFact` raises on one, which is how the first draft of
    this function was caught. What makes a branch special here is geometric anyway: it is the cell a
    layer's twelve labels rotate *from*. "Mệnh" is merely the name that ring gives it, and the name
    belongs to :data:`FAMILY_PALACE_MAPPING`. Display goes through :func:`anchor_label`.
    """
    anchors: dict[int, list[str]] = {}

    def add(branch: object, why: str) -> None:
        try:
            value = int(branch)
        except (TypeError, ValueError):
            return
        if 0 <= value <= 11 and why not in anchors.setdefault(value, []):
            anchors[value].append(why)

    add((chart.get("menh") or {}).get("branch"), "NATAL_ANCHOR")
    add((chart.get("than") or {}).get("branch"), "THAN_BRANCH")
    decade = synthesis.current_decade_cycle(chart, period_index)
    if decade is not None:
        add(decade.menh_branch, f"DECADE_ANCHOR#{decade.index}")
    annual = synthesis.annual_cycle(chart)
    if annual is not None:
        add(annual.menh_branch, f"ANNUAL_ANCHOR:{annual.year}")
    for fact in flank_facts(chart):
        add(fact.detail["branch"], f"FLANKED_BY:{fact.subject}")
    for record in synthesis.transformation_records(chart, period_index, all_periods=False):
        star = ALL_STAR_CODES.get(str(record.get("targetStar") or ""), "")
        add(record.get("targetBranch"), f"TRANSFORMATION:{record.get('transformation')}@{star}")
    # The Bát Tự four pillars are anchors too — and leaving them out is what produced "Mùi không có
    # quan hệ với Mão, Tỵ" in a shipped reading. A chi that carries a pillar of the natal Bát Tự is
    # every bit as singled out as a palace's Mệnh, and the branch relation section talks about it by
    # name; with no canonical fact covering the pair, the only thing left to answer the question was
    # the narrative model, which answered it wrongly. Note the same chi may appear on two pillars
    # (this fixture is Mão · Tỵ · Mão · Tỵ) — the *reason codes* are per pillar, and the duplication
    # is preserved separately in :func:`pillar_branches` for group completion.
    for pillar in chart.get("pillars") or []:
        if not isinstance(pillar, dict):
            continue
        label = str(pillar.get("label") or "").strip()
        add(pillar.get("chiIndex"), f"PILLAR:{PILLAR_CODES.get(label, label or '?')}")
    return anchors


#: The four pillars, as codes. Vietnamese labels are display; the fact stores the code.
PILLAR_CODES = {
    "Năm": "YEAR",
    "Tháng": "MONTH",
    "Ngày": "DAY",
    "Giờ": "HOUR",
}

PILLAR_LABELS_VI = {code: label for label, code in PILLAR_CODES.items()}


def pillar_branches(chart: dict) -> list[int]:
    """The four pillar branches **with duplicates kept**, in year/month/day/hour order.

    Multiplicity is the whole point: this fixture is Mão · Tỵ · Mão · Tỵ, and a tam hợp group is
    complete on *distinct* members, so the list a completion check reads must still show that the
    second Mão is a second Mão and not a Mùi.
    """
    out: list[int] = []
    for pillar in (chart or {}).get("pillars") or []:
        if not isinstance(pillar, dict):
            continue
        try:
            value = int(pillar.get("chiIndex"))
        except (TypeError, ValueError):
            continue
        if 0 <= value <= 11:
            out.append(value)
    return out


#: How an anchor code is *shown*. Rendering happens here, at display time, so the fact itself stays
#: frame-free — the palace words below are produced from the resolver's vocabulary, never stored.
ANCHOR_LABELS_VI = {
    "NATAL_ANCHOR": "Mệnh gốc",
    "THAN_BRANCH": "cung Thân",
}


def anchor_label(code: str) -> str:
    """A human phrase for one anchor code — display only, never written back onto a fact."""
    if code in ANCHOR_LABELS_VI:
        return ANCHOR_LABELS_VI[code]
    if code.startswith("DECADE_ANCHOR#"):
        return f"Mệnh của bàn đại vận {code.split('#', 1)[1]}"
    if code.startswith("ANNUAL_ANCHOR:"):
        return f"Lưu Mệnh năm {code.split(':', 1)[1]}"
    if code.startswith("PILLAR:"):
        return f"trụ {PILLAR_LABELS_VI.get(code.split(':', 1)[1], code.split(':', 1)[1])} (Bát Tự)"
    if code.startswith("FLANKED_BY:"):
        pair = code.split(":", 1)[1]
        luu = pair.startswith("LUU_")
        label = pair[4:] if luu else pair
        return ("bị " + FLANK_LABELS_VI.get(label, label) + " giáp") + (" (bàn lưu)" if luu else "")
    if code.startswith("TRANSFORMATION:"):
        body = code.split(":", 1)[1]
        hoa, _, star = body.partition("@")
        return f"{synthesis.HOA_NAMES.get(hoa, hoa)} {ALL_STAR_NAMES.get(star, star)}"
    return code


# --- Layers, on every geometric fact ---------------------------------------------------------------
#
# A branch relation is geometry over *anchors*, and an anchor belongs to a board. Dần–Ngọ–Tuất is a
# valid trine at any time; it is not a valid **conclusion** when Dần is a natal cell, Ngọ is the 2026
# annual Mệnh and Tuất is natal again, because no named rule in this ruleset licenses reading three
# boards as one. That was being decided nowhere, so it was decided by whoever wrote the sentence.
# Now every relation fact carries the layers its participants came from, and a mixed signature is a
# published property of the fact rather than something a reader has to reconstruct.

# The layer codes themselves are ``synthesis``'s, imported above — a second spelling of "NATAL"
# would be exactly the duplicate-source-of-truth this module exists to remove. Only the two the
# relation layer adds are new here.
LAYER_BAZI = "BAZI"
#: A branch singled out by geometry alone (a flanked cell, a transformation target) belongs to the
#: layer of the cycle that put it there; ``UNSCOPED`` is the honest answer when it belongs to none.
LAYER_UNSCOPED = "UNSCOPED"
LAYER_LABELS_VI = {
    LAYER_NATAL: "nguyên cục",
    LAYER_DECADE: "đại vận",
    LAYER_ANNUAL: "lưu niên",
    LAYER_BAZI: "Bát Tự",
    LAYER_UNSCOPED: "không thuộc lớp nào",
}


def anchor_layer(code: str) -> str:
    """Which board an anchor reason code belongs to.

    Deliberately total: an unrecognised code is ``UNSCOPED`` rather than silently natal, because a
    default of "natal" is precisely how a mixed-layer group passes for a same-layer one.
    """
    if code in ("NATAL_ANCHOR", "THAN_BRANCH"):
        return LAYER_NATAL
    if code.startswith("DECADE_ANCHOR#"):
        return LAYER_DECADE
    if code.startswith("ANNUAL_ANCHOR:"):
        return LAYER_ANNUAL
    if code.startswith("PILLAR:"):
        return LAYER_BAZI
    if code.startswith("FLANKED_BY:"):
        return LAYER_ANNUAL if code.split(":", 1)[1].startswith("LUU_") else LAYER_NATAL
    if code.startswith("TRANSFORMATION:"):
        # A transformation's layer is the cycle that produced it, which the reason code does not
        # carry; the fact family for transformations does. Geometry alone cannot scope it.
        return LAYER_UNSCOPED
    return LAYER_UNSCOPED


def _layers_of(reasons) -> list[str]:
    seen: list[str] = []
    for code in reasons or ():
        layer = anchor_layer(code)
        if layer not in seen:
            seen.append(layer)
    return seen or [LAYER_UNSCOPED]


def _layer_signature(reason_sets) -> dict:
    """The layer signature of a relation over several participants.

    ``signature`` is one entry per participant (the layers that participant could be read on);
    ``mixed`` is true when no single layer covers **all** of them. A participant on two boards does
    not make a group mixed — Ngọ being both a natal Thiên Di and the 2026 Lưu Mệnh is what a
    same-layer reading of it relies on.
    """
    per_participant = [_layers_of(reasons) for reasons in reason_sets]
    common = set(per_participant[0]) if per_participant else set()
    for layers in per_participant[1:]:
        common &= set(layers)
    common.discard(LAYER_UNSCOPED)
    return {
        "signature": per_participant,
        "commonLayers": sorted(common),
        "mixed": not common,
    }


def _group_status(groups, context_branches) -> list[dict]:
    """Completion status for every group in ``groups``, over ``context_branches``.

    Pair membership and group completion are two questions (``relations.resolve_pair_relations`` vs
    ``relations.resolve_group_status``); this is how a pair fact carries the answer to the second
    without any consumer being tempted to infer it from the first.
    """
    out: list[dict] = []
    for group in groups:
        match = relations.resolve_group_status(group.group_id, context_branches)
        if match is not None:
            out.append(match.to_dict())
    return out


def branch_relation_facts(chart: dict, period_index: int | None = None) -> list[CanonicalFact]:
    """Every relation the engine asserts between anchor branches, as codes.

    Two shapes, because a relation is not always a pair, and both carry **every** applicable code
    rather than only the headline. Each pair of anchors yields one fact whose ``value`` is the
    dominant code by :data:`BRANCH_RELATION_PRECEDENCE`, with the full list in ``detail["codes"]``
    and the dropped ones in ``detail["alsoCodes"]`` — Tỵ–Thân is published as lục hợp without losing
    that it is also a tương hình and a tương phá, and a consumer that calculates from ``value``
    alone is the defect this shape exists to make visible.

    On top of that, every group the board actually **forms** — whole or in part — yields its own
    fact carrying ``formationStatus`` (``PARTIAL`` / ``COMPLETE``), the ``occurrenceIds`` that formed
    it, how many times it forms, and its directed edges where the doctrine has them. That is what
    separates "Hợi and Mão are both in the Mộc trine" from "this board forms the Mộc trine".

    Every fact additionally carries ``layerSignature`` / ``commonLayers`` / ``mixedLayer`` — which
    boards its participants came from — so the question a consumer used to answer for itself, "are
    these the same board?", is answered here. A group whose members come from three different boards
    is real geometry and is kept, marked ``diagnosticOnly``, and refused for synthesis by
    ``synthesis.MIXED_LAYER_SYNTHESIS``.
    """
    anchors = _anchor_branches(chart, period_index)
    out: list[CanonicalFact] = []
    ordered = sorted(anchors)
    # Occurrences, not the anchor set: a group is complete on distinct members, but the board a
    # completion is measured against must still carry the duplicated pillar chi.
    context = list(ordered) + pillar_branches(chart)

    def _why(branch: int) -> list[str]:
        return list(anchors.get(branch, ()))

    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            pair = branch_relation_view(a, b)
            if pair.primary == REL_NO_RELATION:
                continue
            dominant = next((g for g in pair.groups if g.code == pair.primary), None)
            layers = _layer_signature([_why(a), _why(b)])
            out.append(
                CanonicalFact(
                    family=FAMILY_BRANCH_RELATION,
                    subject=f"{_branch_code(a)}_{_branch_code(b)}",
                    value=pair.primary,
                    detail={
                        "a": a,
                        "b": b,
                        "aVi": _branch_vi(a),
                        "bVi": _branch_vi(b),
                        "aWhy": _why(a),
                        "bWhy": _why(b),
                        "participants": [a, b],
                        "participantsVi": [_branch_vi(a), _branch_vi(b)],
                        "kind": relations.KIND_PAIR,
                        "groupId": dominant.group_id if dominant else "",
                        "variant": dominant.variant if dominant else "",
                        "tableId": relations.RELATION_TABLE_IDS.get(pair.primary, ""),
                        "sourceId": relations.SOURCE_ID,
                        "labelVi": branch_relation_label_vi(pair.primary),
                        "registryVersion": relations.REGISTRY_VERSION,
                        # The lossless part. ``codes`` is what a calculation reads; ``value`` is only
                        # the headline, and for an overlapping pair the two are different.
                        "codes": list(pair.codes),
                        "alsoCodes": list(pair.also_codes),
                        "overlapping": pair.overlapping,
                        "formationStatus": relations.FORMATION_MEMBERSHIP,
                        "groups": [g.to_dict() for g in pair.groups],
                        "directed": bool(dominant and dominant.directed),
                        "directedEdges": [list(e) for e in (dominant.directed_edges if dominant else ())],
                        # How complete each group the pair belongs to actually is, on the board.
                        # This is what lets a sentence say "cùng thuộc nhóm Tam Hợp Hợi–Mão–Mùi,
                        # nhưng chưa đủ bộ vì thiếu Mùi" without a second lookup — and what stops
                        # "đủ bộ" being inferred from pair membership alone.
                        "groupStatus": _group_status(pair.groups, context),
                        "layerSignature": layers["signature"],
                        "commonLayers": layers["commonLayers"],
                        "mixedLayer": layers["mixed"],
                    },
                )
            )

    # An occurrence is a *place a chi actually appears*, which is not the same as a reason it is
    # interesting. ``_anchor_branches`` maps a branch to the several things that make it an anchor —
    # natal Mệnh, a flank, a transformation — and reading that set as a multiset made Ngọ "occur
    # twice" because it was notable twice, publishing a tự hình no classic would recognise. One cell
    # is one occurrence. A chi genuinely repeats across the **bát tự pillars**, so those are the
    # other source, one occurrence per pillar; tự hình therefore needs the chi in two real places.
    occurrences = [
        relations.Occurrence(branch=branch, occurrence_id=f"ANCHOR:{_branch_code(branch)}")
        for branch in ordered
    ]
    for pillar in chart.get("pillars") or []:
        if not isinstance(pillar, dict):
            continue
        chi = pillar.get("chiIndex")
        if isinstance(chi, int) and 0 <= chi < 12:
            label = str(pillar.get("label") or "?")
            occurrences.append(
                relations.Occurrence(branch=chi, occurrence_id=f"PILLAR:{label}")
            )

    for formed in branch_relation_formations(occurrences):
        group = formed.group
        # A completed two-branch group is already published as the pair fact above; only the
        # multi-branch and partial formations say something a pair cannot.
        if group.kind == relations.KIND_PAIR and formed.status == relations.FORMATION_COMPLETE:
            continue
        layers = _layer_signature([_why(b) for b in formed.present])
        detail = formed.to_dict()
        detail["why"] = {_branch_code(b): _why(b) for b in formed.present}
        detail["registryVersion"] = relations.REGISTRY_VERSION
        detail["layerSignature"] = layers["signature"]
        detail["commonLayers"] = layers["commonLayers"]
        # A group whose members come from three different boards is **geometry only**. It is kept,
        # because the geometry is real and an auditor should see it, but it is marked so the
        # synthesis layer refuses it by default (mixed_layer_synthesis = DENY) instead of a sentence
        # quietly reading three boards as one.
        detail["mixedLayer"] = layers["mixed"]
        detail["diagnosticOnly"] = layers["mixed"]
        out.append(
            CanonicalFact(
                family=FAMILY_BRANCH_RELATION,
                subject="_".join(_branch_code(b) for b in group.participants),
                value=group.code,
                detail=detail,
            )
        )
    return out


# --- The Bát Tự pillar context ----------------------------------------------------------------------
#
# The relation facts above are computed between *anchors*, and the four pillars of the natal Bát Tự
# are now among them. But the question a reading actually asks in its Bát Tự section is narrower and
# has its own board: "what is this vận chi to the tứ trụ?" — where the tứ trụ is Mão · Tỵ · Mão · Tỵ
# and the answer must be measured over **those four cells plus the vận chi**, not over every anchor
# on the chart. Ask it over the whole board and Hợi–Mão comes back as a complete Hợi–Mão–Mùi trine
# because a Mùi exists somewhere else entirely; ask it over the pillar context and it is PARTIAL,
# missing Mùi, which is the true statement.
#
# So this is the one API for that question, and the reason "Mùi không có quan hệ với Mão, Tỵ" could
# ship at all is that it did not exist: there was no canonical answer, so the sentence was written
# by whoever was writing sentences.


def pillar_relations(chart: dict, branch: int) -> dict:
    """What one branch is to the four natal pillars — the whole answer, never a single code.

    Returns ``pairs`` (one entry per *distinct* pillar branch, with every code covering it) and
    ``groups`` (each canonical group with a member on this board, with its completion status over
    the tứ trụ **plus** ``branch``). ``isEmpty`` is true only when there is genuinely nothing: it is
    the only thing that licenses the words "không có quan hệ", and it is computed rather than
    inferred from one code failing to match.
    """
    index = relations.branch_index(branch)
    pillars = pillar_branches(chart)
    labels: dict[int, list[str]] = {}
    for pillar in (chart or {}).get("pillars") or []:
        if not isinstance(pillar, dict):
            continue
        value = relations.branch_index(pillar.get("chiIndex"))
        if value is None:
            continue
        label = str(pillar.get("label") or "")
        labels.setdefault(value, []).append(label)

    pairs: list[dict] = []
    if index is not None:
        for other in sorted(set(pillars)):
            groups = relations.resolve_pair_relations(index, other)
            if not groups:
                continue
            codes: list[str] = []
            for group in groups:
                if group.code not in codes:
                    codes.append(group.code)
            pairs.append(
                {
                    "branch": index,
                    "branchVi": _branch_vi(index),
                    "pillarBranch": other,
                    "pillarBranchVi": _branch_vi(other),
                    "pillarLabels": list(labels.get(other, ())),
                    "codes": codes,
                    "dominant": relations.relation(index, other),
                    "groupIds": [g.group_id for g in groups],
                    "labelsVi": [branch_relation_label_vi(code) for code in codes],
                }
            )

    context = pillars + ([index] if index is not None else [])
    groups = [match.to_dict() for match in relations.group_matches(context)]
    return {
        "branch": index,
        "branchVi": _branch_vi(index) if index is not None else "",
        "pillarBranches": pillars,
        "pillarBranchesVi": [_branch_vi(b) for b in pillars],
        "pairs": pairs,
        "groups": groups,
        "isEmpty": not pairs,
        "sourceId": relations.SOURCE_ID,
        "registryVersion": relations.REGISTRY_VERSION,
        "registryHash": relations.registry_hash(),
    }


def pillar_relation_summary(chart: dict, branches) -> dict[int, dict]:
    """:func:`pillar_relations` for several branches at once, keyed by branch index."""
    out: dict[int, dict] = {}
    for branch in branches or ():
        index = relations.branch_index(branch)
        if index is not None and index not in out:
            out[index] = pillar_relations(chart, index)
    return out


def void_facts(chart: dict) -> list[CanonicalFact]:
    """Tuần / Triệt positions. Position only — what they *mean* needs a named rule."""
    out: list[CanonicalFact] = []
    seen: set[str] = set()
    for palace in chart.get("palaces") or []:
        branch = int(palace.get("branch", -1))
        if branch < 0:
            continue
        for star in palace.get("stars") or []:
            name = str(star.get("name") or "")
            code = VOID_CODES.get(name)
            if not code:
                continue
            key = f"{code}@{_branch_code(branch)}"
            if key in seen:
                continue
            seen.add(key)
            out.append(
                CanonicalFact(
                    family=FAMILY_VOID_POSITION,
                    subject=code,
                    value=_branch_code(branch),
                    detail={"void": name, "branch": branch, "branchVi": _branch_vi(branch)},
                )
            )
    return sorted(out, key=lambda f: f.fact_id)


def transformation_facts(chart: dict, period_index: int | None = None,
                         all_periods: bool = False) -> list[CanonicalFact]:
    """Each tứ hóa as a fact, keyed by its source cycle so two cycles never collapse into one.

    ``all_periods`` is what makes the fact layer cover **the report** rather than one decade. The
    exported document renders every đại vận, and each carries its own tứ hóa off its own palace
    stem; with a single ``period_index`` the layer knew 12 transformations while the PDF printed 48,
    so 32 of them appeared in the document with no canonical fact and therefore no approved claim
    behind them. A fact layer that covers less than what is rendered is not a fact layer.
    """
    out: list[CanonicalFact] = []
    seen: set[str] = set()
    for record in synthesis.transformation_records(chart, period_index, all_periods=all_periods):
        star = str(record.get("targetStar") or "")
        code = ALL_STAR_CODES.get(star, star)
        hoa = str(record.get("transformation") or "")
        branch = record.get("targetBranch")
        if branch is None or int(branch) < 0 or not hoa:
            continue
        fact = CanonicalFact(
            family=FAMILY_TRANSFORMATION,
            subject=f"{hoa}@{code}",
            value=_branch_code(int(branch)),
            layer=str(record.get("sourceLayer") or ""),
            detail={
                "star": star,
                "starCode": code,
                "transformation": hoa,
                "transformationVi": record.get("transformationVi"),
                "branch": int(branch),
                "branchVi": _branch_vi(int(branch)),
                "sourceCycleId": record.get("sourceCycleId"),
                "sourceStem": record.get("transformationSourceStem"),
                "palaceStemAtBranch": record.get("palaceStemAtBranch"),
                "periodIndex": record.get("periodIndex"),
            },
        )
        # Two decades can share a palace stem and therefore produce the same tứ hóa. The fact is the
        # same fact; emitting it twice would make the claim layer disagree with itself about how many
        # there are.
        if fact.fact_id in seen:
            continue
        seen.add(fact.fact_id)
        out.append(fact)
    return out


# --- The deterministic transformation renderer ------------------------------------------------------
#
# "Hóa Khoa Cự Môn" was written by pairing a transformation word with a star name that happened to be
# nearby. The pairing is not a writing decision: it is a property of a fact, and this is the only
# function allowed to turn one into words. A narrative that needs the phrase asks for it by fact id
# and gets back exactly what the fact holds — transformation_code + star_id, rendered — so a hóa and
# a star can never be joined by anything other than the fact that joins them.


def transformation_label(fact) -> str:
    """The display name of one transformation fact — ``Hóa Quyền Cự Môn``.

    Takes a :class:`CanonicalFact` or its ``to_dict()``. Built from ``transformation`` and
    ``starCode``, never from ``detail``'s pre-rendered words, so a wrong label in the detail cannot
    survive rendering.
    """
    detail = fact.detail if isinstance(fact, CanonicalFact) else (fact or {}).get("detail") or {}
    hoa = synthesis.HOA_NAMES.get(str(detail.get("transformation") or ""), "")
    star = ALL_STAR_NAMES.get(str(detail.get("starCode") or ""), "")
    return f"{hoa} {star}".strip()


def transformation_label_with_layer(fact) -> str:
    """:func:`transformation_label` plus the cycle it belongs to — ``Hóa Quyền Cự Môn của đại vận``.

    The layer is never optional in prose that names two cycles' hóa in one breath, which is the case
    this fixture is: Cự Môn carries Hóa Kỵ from the natal stem and Hóa Quyền from the 33–42 decade
    stem, so an unqualified "Hóa Quyền Cự Môn" is ambiguous even when it is correct.
    """
    detail = fact.detail if isinstance(fact, CanonicalFact) else (fact or {}).get("detail") or {}
    cycle = str(detail.get("sourceCycleId") or "")
    label = transformation_label(fact)
    if cycle.startswith("NATAL"):
        return f"{label} của nguyên cục"
    if cycle.startswith("DECADE"):
        return f"{label} của đại vận"
    if cycle.startswith("ANNUAL"):
        year = cycle.split(":")[1] if ":" in cycle else ""
        return f"{label} của lưu niên {year}".strip()
    return label


def canonical_facts(chart: dict, period_index: int | None = None,
                    all_periods: bool = False) -> dict:
    """Every canonical fact for one chart, grouped by family and indexed by ``fact_id``.

    This is the value the rule layer matches against and the appendix cites. It is deliberately the
    *only* way downstream code should learn where a star is or what a branch is to another branch —
    a caller that recomputes either has reintroduced the second source of truth.

    ``all_periods`` widens it from one decade to **the whole report**. Palace mappings and branch
    relations are resolved per period as well, because a document that prints twelve đại vận states
    twelve boards' worth of palace names and anchor relations, and a fact layer that only knows one
    of them leaves the other eleven with nothing behind them.
    """
    if not all_periods:
        families = {
            FAMILY_STAR_POSITION: star_position_facts(chart),
            FAMILY_FLANKED_BRANCH: flank_facts(chart),
            FAMILY_PALACE_MAPPING: palace_mapping_facts(chart, period_index),
            FAMILY_BRANCH_RELATION: branch_relation_facts(chart, period_index),
            FAMILY_VOID_POSITION: void_facts(chart),
            FAMILY_TRANSFORMATION: transformation_facts(chart, period_index),
        }
    else:
        scopes = [period_index] + [int(p.get("index")) for p in (chart.get("daiVan") or [])
                                   if p.get("index") is not None]
        per_family: dict[str, dict[str, CanonicalFact]] = {
            name: {} for name in (FAMILY_PALACE_MAPPING, FAMILY_BRANCH_RELATION)
        }
        for scope in scopes:
            for name, builder in ((FAMILY_PALACE_MAPPING, palace_mapping_facts),
                                  (FAMILY_BRANCH_RELATION, branch_relation_facts)):
                for fact in builder(chart, scope):
                    per_family[name].setdefault(fact.fact_id, fact)
        families = {
            FAMILY_STAR_POSITION: star_position_facts(chart),
            FAMILY_FLANKED_BRANCH: flank_facts(chart),
            FAMILY_PALACE_MAPPING: list(per_family[FAMILY_PALACE_MAPPING].values()),
            FAMILY_BRANCH_RELATION: list(per_family[FAMILY_BRANCH_RELATION].values()),
            FAMILY_VOID_POSITION: void_facts(chart),
            FAMILY_TRANSFORMATION: transformation_facts(chart, period_index, all_periods=True),
        }
    index: dict[str, dict] = {}
    for facts in families.values():
        for fact in facts:
            index[fact.fact_id] = fact.to_dict()
    return {
        "rulesetId": RULESET_ID,
        "scope": "REPORT" if all_periods else "PERIOD",
        "families": {name: [f.to_dict() for f in facts] for name, facts in families.items()},
        "index": index,
        "counts": {name: len(facts) for name, facts in families.items()},
        "sources": dict(FACT_SOURCES),
    }


def fact_objects(chart: dict, period_index: int | None = None) -> list[CanonicalFact]:
    """Every fact as a :class:`CanonicalFact`, for code that matches rather than renders."""
    return [
        *star_position_facts(chart),
        *flank_facts(chart),
        *palace_mapping_facts(chart, period_index),
        *branch_relation_facts(chart, period_index),
        *void_facts(chart),
        *transformation_facts(chart, period_index),
    ]


def fact_lines(chart: dict, period_index: int | None = None, limit: int = 14) -> list[str]:
    """The locked-fact block the model reads — a table to *say*, never inputs to reason from.

    Only the families a reading actually leans on are rendered, and each is capped: the point is to
    hand over finished answers for the things a model would otherwise derive, not to paste the board
    into the prompt.
    """
    layer = canonical_facts(chart, period_index)
    lines = [
        "DỮ KIỆN CHUẨN (đã tính sẵn và KHÓA — chép, không được tự tính lại, tự gọi tên quan hệ hay "
        "tự quyết định cung nào bị tác động):",
    ]

    flanks = layer["families"][FAMILY_FLANKED_BRANCH]
    if flanks:
        for fact in flanks[:limit]:
            detail = fact["detail"]
            frames = synthesis.branch_frames_text(chart, detail["branch"], period_index)
            kind = "lưu (bàn năm xem)" if detail["kind"] == KIND_LUU else "nguyên cục"
            lines.append(
                f"    • thế giáp [{kind}]: {detail['pairVi']} giáp địa chi {detail['branchVi']} "
                f"({detail['left']['star']} tại {detail['left']['branchVi']}, "
                f"{detail['right']['star']} tại {detail['right']['branchVi']}) — địa chi đó ở các "
                f"lớp là: {frames}"
            )

    # ``relations`` is the module; the local list is named apart from it deliberately.
    relation_facts = [
        f for f in layer["families"][FAMILY_BRANCH_RELATION]
        if f["value"] in NAMED_BRANCH_RELATIONS
    ]
    # Every anchor pair has a relation and most of them are noise. A relation earns a line when at
    # least one end is a layer's Mệnh or the Thân palace — otherwise the table grows faster than the
    # reading uses it, and a fact block nobody reads is the same as no fact block. A three-branch
    # group (tam hình, tam hợp cục) is load-bearing whenever any of its members is.
    def _why_codes(fact: dict) -> list[str]:
        detail = fact["detail"]
        if "why" in detail:
            return [code for codes in detail["why"].values() for code in codes]
        return list(detail.get("aWhy") or []) + list(detail.get("bWhy") or [])

    def _load_bearing(fact: dict) -> bool:
        why = " ".join(_why_codes(fact))
        return "ANCHOR" in why or "THAN_BRANCH" in why

    # A formation outranks a bare membership: "this board forms a tam hình" is a stronger and rarer
    # statement than "these two branches are in the same trine", and the block is capped, so the
    # order decides what survives the cap.
    _RANK = {
        relations.FORMATION_COMPLETE: 0,
        relations.FORMATION_PARTIAL: 1,
        relations.FORMATION_MEMBERSHIP: 2,
    }

    def _rank(fact: dict) -> int:
        detail = fact["detail"]
        return _RANK.get(detail.get("formationStatus") or detail.get("status") or "", 3)

    relation_facts.sort(key=lambda f: (not _load_bearing(f), _rank(f), f["subject"]))
    if relation_facts:
        for fact in relation_facts[:limit]:
            if not _load_bearing(fact):
                break
            detail = fact["detail"]
            names = " – ".join(detail["participantsVi"])
            also = detail.get("alsoCodes") or []
            tail = f" [đồng thời: {', '.join(also)}]" if also else ""
            # A formation says how much of the group is really there; a pair fact is membership.
            token = detail.get("token") or ""
            status = detail.get("formationStatus") or detail.get("status") or ""
            if token and status != relations.FORMATION_MEMBERSHIP:
                shown = token
                if detail.get("missingVi"):
                    shown += f" (thiếu {', '.join(detail['missingVi'])})"
            else:
                shown = fact["value"]
            if "why" in detail:
                why = "; ".join(
                    ", ".join(anchor_label(code) for code in codes)
                    for codes in detail["why"].values() if codes
                )
            else:
                why = (f"{', '.join(anchor_label(code) for code in detail['aWhy'])} / "
                       f"{', '.join(anchor_label(code) for code in detail['bWhy'])}")
            lines.append(
                f"    • quan hệ địa chi: {names} = {shown}{tail} ({why})"
            )

    lines.append(
        "Tên quan hệ và tên cung trong bảng trên là kết quả của engine. KHÔNG được suy ra quan hệ "
        "khác, KHÔNG được đổi tên cung, và KHÔNG được ghép hai dòng dữ kiện thành một kết luận nếu "
        "phần BẢN GHI TỔNG HỢP không cấp phép."
    )
    return lines


# --- The immutable calculation snapshot -------------------------------------------------------------
#
# The deepest cause of a report contradicting itself is that its sections were never reading the same
# arithmetic. Each one called the calculator again, on its own scope, and any difference between two
# of those calls — a different period index, a different registry version, a cache filled before a
# doctrine edit — became a difference between two paragraphs that no reviewer could attribute to
# anything. So a report computes **once** and every section reads the result.
#
# The snapshot is content-addressed: ``input_hash`` over the birth data, ``snapshot_id`` over the
# whole computed body plus the registry fingerprints. Two sections holding different ``snapshot_id``
# are, by construction, not looking at the same reading — which is a thing a test can assert and a
# reviewer cannot.


SNAPSHOT_VERSION = "FR_SNAPSHOT_v1.0"


def _chart_input_hash(chart: dict) -> str:
    """A stable hash of the birth data a chart was built from — the report's identity of its input."""
    lunar = (chart or {}).get("lunar") or {}
    payload = json.dumps(
        {
            "gender": (chart or {}).get("gender"),
            "viewYear": (chart or {}).get("viewYear"),
            "hourBranch": (chart or {}).get("hourBranch"),
            "lunar": {key: lunar.get(key) for key in sorted(lunar)},
            "pillars": [
                {"label": p.get("label"), "name": p.get("name")}
                for p in (chart or {}).get("pillars") or []
                if isinstance(p, dict)
            ],
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def report_snapshot(chart: dict, period_index: int | None = None) -> dict:
    """One immutable ``ReportCalculationSnapshot`` for a whole report.

    Every section — summary, aspect readings, decade overview, year details, appendix, the PDF chart
    — must be handed **this** object rather than calling the calculator again. ``snapshotId`` is
    derived from the content, so a section built from a different calculation carries a different id
    and the mismatch is detectable rather than merely likely.

    **It is a snapshot of the report, so it covers every period the report renders.** Scoping it to
    one decade was the seam behind the first defect of this round: the document printed 48 tứ hóa and
    the snapshot knew 12, which left 32 technical clauses in the PDF with no canonical fact and
    therefore no approved claim behind them. Pass an explicit ``period_index`` for the narrower
    per-period identity; the default is the whole report.
    """
    facts = canonical_facts(chart, period_index, all_periods=period_index is None)
    status = synthesis.report_status()
    body = {
        "version": SNAPSHOT_VERSION,
        "inputHash": _chart_input_hash(chart),
        "rulesetId": synthesis.RULESET_ID,
        "rulesetVersion": synthesis.RULESET_VERSION,
        "periodIndex": period_index,
        "scope": facts["scope"],
        "relationRegistry": relations.registry_fingerprint(),
        "sourceRegistry": dict(FACT_SOURCES),
        "factCounts": facts["counts"],
        "factIds": sorted(facts["index"]),
    }
    payload = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    snapshot_id = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
    return {
        **body,
        "snapshotId": snapshot_id,
        "sourceRegistryHash": hashlib.sha256(
            json.dumps(FACT_SOURCES, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()[:16],
        "relationRegistryVersion": relations.REGISTRY_VERSION,
        "relationRegistryHash": relations.registry_hash(),
        "canonicalFacts": facts,
        "reportStatus": status,
    }


def provenance(chart: dict, period_index: int | None = None) -> dict:
    """The one provenance block every consumer publishes — snapshot, ruleset, registry hashes.

    §4 of the audit asks that ``/api/chart``, the page, the PDF narrative, the chart image, the
    appendix and the audit artefacts all demonstrably come from the **same** computed body. Before
    this they could only be checked for HTTP 200, because nothing published the snapshot at all: it
    was computed in :func:`report_snapshot` and read by no consumer. Two consumers built from two
    different snapshots would have looked identical from outside and disagreed in the document.

    Deliberately small and free of the facts themselves: it is an identity, not a payload, so
    stamping it on every response costs nothing and a mismatch is one comparison.

    **Phase 3C adds the three identities** (:mod:`fate_reader.snapshot`) alongside the original
    fields. ``snapshotId`` keeps its exact old value and meaning — external consumers hold it — and
    is deprecated in favour of ``semanticSnapshotId``, which covers the seven deterministic layers
    it never did and excludes the source evidence it should never have carried. Publishing both is
    what makes §18's "no silent identity redefinition" true rather than merely intended.

    The unified block degrades to absent rather than failing: a provenance stamp must never be able
    to cost a reader their chart, which is the same rule ``/api/chart`` already applies to this
    whole function.
    """
    snapshot = report_snapshot(chart, period_index)
    stamp = {
        "snapshotId": snapshot["snapshotId"],
        "inputHash": snapshot["inputHash"],
        "rulesetId": snapshot["rulesetId"],
        "rulesetVersion": snapshot["rulesetVersion"],
        "relationRegistryVersion": snapshot["relationRegistryVersion"],
        "relationRegistryHash": snapshot["relationRegistryHash"],
        "sourceRegistryHash": snapshot["sourceRegistryHash"],
        "reportStatus": snapshot["reportStatus"]["status"],
        "mixedLayerSynthesis": snapshot["reportStatus"]["mixedLayerSynthesis"],
    }
    if period_index is not None:
        # The unified snapshot is a snapshot of the whole report (§10), so a per-period stamp names
        # the period it narrowed to and leaves the report-level identity to the report-level call
        # rather than publishing a second, narrower "semantic snapshot" that would be a different
        # thing wearing the same name.
        return stamp
    from . import snapshot as unified  # noqa: PLC0415 — avoids an import cycle at module load

    try:
        stamp.update(unified.identity(chart))
    except Exception:  # noqa: BLE001 — an identity must never cost a reader their chart
        _log.exception("fate_reader: unified semantic snapshot failed")
    return stamp


#: The keys that must be identical across every consumer of one chart. ``reportStatus`` is in the
#: list on purpose: a consumer that quietly rendered an AUDITED badge from a DRAFT body would be a
#: release-gate failure, not a cosmetic one.
#:
#: Phase 3C adds the three identities. ``semanticSnapshotId`` is the one that matters now —
#: ``snapshotId`` is kept and still compared, because a consumer that agreed on the new id while
#: disagreeing on the old one would mean the migration had left two calculators standing.
PROVENANCE_KEYS = (
    "snapshotId", "inputHash", "rulesetId", "rulesetVersion",
    "relationRegistryVersion", "relationRegistryHash", "sourceRegistryHash",
    "reportStatus", "mixedLayerSynthesis",
    "semanticSnapshotId", "snapshotSchemaVersion", "provenanceHash", "reportBuildId",
    "legacySnapshotId", "componentHashes",
)


def snapshot_cache_key(chart: dict, period_index: int | None = None) -> str:
    """The only legitimate cache key for anything derived from a snapshot.

    It embeds the relation registry version **and** hash, so an entry written before a doctrine edit
    cannot be served after one — the requirement that a stale cache be *impossible* rather than
    unlikely.
    """
    return ":".join(
        [
            SNAPSHOT_VERSION,
            _chart_input_hash(chart),
            str(period_index),
            synthesis.RULESET_VERSION,
            relations.REGISTRY_VERSION,
            relations.registry_hash(),
        ]
    )
