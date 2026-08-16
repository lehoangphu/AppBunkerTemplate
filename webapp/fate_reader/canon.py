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

# --- Families -------------------------------------------------------------------------------------

FAMILY_STAR_POSITION = "star_position"
FAMILY_FLANKED_BRANCH = "flanked_branch"
FAMILY_PALACE_MAPPING = "palace_mapping"
FAMILY_BRANCH_RELATION = "branch_relation"
FAMILY_VOID_POSITION = "void_position"
FAMILY_TRANSFORMATION = "transformation"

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
}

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
    return anchors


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
    """
    anchors = _anchor_branches(chart, period_index)
    out: list[CanonicalFact] = []
    ordered = sorted(anchors)

    def _why(branch: int) -> list[str]:
        return list(anchors.get(branch, ()))

    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            pair = branch_relation_view(a, b)
            if pair.primary == REL_NO_RELATION:
                continue
            dominant = next((g for g in pair.groups if g.code == pair.primary), None)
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
                        # The lossless part. ``codes`` is what a calculation reads; ``value`` is only
                        # the headline, and for an overlapping pair the two are different.
                        "codes": list(pair.codes),
                        "alsoCodes": list(pair.also_codes),
                        "overlapping": pair.overlapping,
                        "formationStatus": relations.FORMATION_MEMBERSHIP,
                        "groups": [g.to_dict() for g in pair.groups],
                        "directed": bool(dominant and dominant.directed),
                        "directedEdges": [list(e) for e in (dominant.directed_edges if dominant else ())],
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
        detail = formed.to_dict()
        detail["why"] = {_branch_code(b): _why(b) for b in formed.present}
        out.append(
            CanonicalFact(
                family=FAMILY_BRANCH_RELATION,
                subject="_".join(_branch_code(b) for b in group.participants),
                value=group.code,
                detail=detail,
            )
        )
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


def transformation_facts(chart: dict, period_index: int | None = None) -> list[CanonicalFact]:
    """Each tứ hóa as a fact, keyed by its source cycle so two cycles never collapse into one."""
    out: list[CanonicalFact] = []
    for record in synthesis.transformation_records(chart, period_index, all_periods=False):
        star = str(record.get("targetStar") or "")
        code = ALL_STAR_CODES.get(star, star)
        hoa = str(record.get("transformation") or "")
        branch = record.get("targetBranch")
        if branch is None or int(branch) < 0 or not hoa:
            continue
        out.append(
            CanonicalFact(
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
                },
            )
        )
    return out


# --- The whole layer ------------------------------------------------------------------------------


def canonical_facts(chart: dict, period_index: int | None = None) -> dict:
    """Every canonical fact for one chart, grouped by family and indexed by ``fact_id``.

    This is the value the rule layer matches against and the appendix cites. It is deliberately the
    *only* way downstream code should learn where a star is or what a branch is to another branch —
    a caller that recomputes either has reintroduced the second source of truth.
    """
    families = {
        FAMILY_STAR_POSITION: star_position_facts(chart),
        FAMILY_FLANKED_BRANCH: flank_facts(chart),
        FAMILY_PALACE_MAPPING: palace_mapping_facts(chart, period_index),
        FAMILY_BRANCH_RELATION: branch_relation_facts(chart, period_index),
        FAMILY_VOID_POSITION: void_facts(chart),
        FAMILY_TRANSFORMATION: transformation_facts(chart, period_index),
    }
    index: dict[str, dict] = {}
    for facts in families.values():
        for fact in facts:
            index[fact.fact_id] = fact.to_dict()
    return {
        "rulesetId": RULESET_ID,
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
