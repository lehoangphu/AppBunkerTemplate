"""Canonical Earthly Branch Relations — quan hệ địa chi, decided here and **nowhere else**.

Why this module exists
----------------------

A địa chi relation is the single most re-derived thing in a tử vi reading: "Tỵ hợp Thân", "Mão xung
Dậu", "Tý hình Mão". Before this module the answer existed in **three** places — :mod:`canon` had a
code table (lục hợp / lục xung / tam hợp / lục hại), :mod:`tuvi` had its own arithmetic in Vietnamese
display words, and :mod:`compare` had a third set of frozensets for the con giáp comparison — and
none of them knew about **tương hình** or **tương phá** at all. Three tables cannot disagree quietly
for long, and a relation the engine has no answer for is precisely the gap a narrative model fills in
by itself, which is the failure the whole canonical fact pipeline exists to remove.

So: one table, one precedence, one API. Everything above reads from here and *projects* the canonical
code into whatever vocabulary it shows; nothing recomputes the geometry.

The relations
-------------

======================  ==========================================================================
``LIU_HE``   lục hợp    Six binding pairs: Tý–Sửu, Dần–Hợi, Mão–Tuất, Thìn–Dậu, Tỵ–Thân, Ngọ–Mùi.
``LUC_XUNG`` lục xung   The facing cell — always six away.
``TAM_HOP``  tam hợp    The four trines (Thân–Tý–Thìn, Dần–Ngọ–Tuất, Tỵ–Dậu–Sửu, Hợi–Mão–Mùi).
``LUC_HAI``  lục hại    Six harm pairs: Tý–Mùi, Sửu–Ngọ, Dần–Tỵ, Mão–Thìn, Thân–Hợi, Dậu–Tuất.
``TUONG_HINH`` tương hình  Two tam hình triads (Dần–Tỵ–Thân vô ân, Sửu–Tuất–Mùi trì thế), the
                        Tý–Mão vô lễ pair, and the four tự hình branches (Thìn, Ngọ, Dậu, Hợi).
``TUONG_PHA`` tương phá Six destruction pairs: Tý–Dậu, Mão–Ngọ, Tỵ–Thân, Dần–Hợi, Sửu–Thìn, Mùi–Tuất.
``SAME_BRANCH``         The same cell.
``NO_RELATION``         A real answer, and the important one — not an invitation to find something.
======================  ==========================================================================

``participants``, not "the pair"
--------------------------------

A relation is **not** necessarily a symmetric pair, and modelling it as one is what kept tương hình
out of the engine: tam hình has *three* members and tự hình has *one*. Every group here is therefore
a :class:`BranchRelation` with a ``participants`` tuple of one, two or three branches, and the
pairwise question (:func:`relation`) is answered *from* those groups rather than the other way round.
Adding a school that reads, say, a four-branch cục needs a row in :data:`GROUPS`, not a refactor.

Membership, partial, complete — three different claims
------------------------------------------------------

"Hợi and Mão are both in the Mộc trine" and "this chart forms the Mộc trine" are **not the same
statement**, and collapsing them is how a two-of-three becomes a full tam hợp in prose. The layer
therefore answers at two levels:

``MEMBERSHIP``  A pairwise fact about the table: these two branches belong to this group.
                :func:`relations_between` / :func:`view`.
``PARTIAL``     Some but not all of a group's branches are actually on the board.
``COMPLETE``    Every one of them is. For **tự hình** that means two *independent occurrences* of the
                same branch — one Thìn is not a tự hình, two Thìn in two pillars is.

The last two are :func:`formations`, which is evaluated against **occurrences** rather than a set of
branches, because "how many times" and "from which pillar" are real questions: an occurrence carries
an ``occurrence_id`` (which pillar, which anchor, which palace produced it), so a formation can say
what it was formed from and how many times it forms. :meth:`RelationFormation.token` is the name the
pins use — ``TAM_HOP_PARTIAL``, ``TAM_HOP_COMPLETE``, ``TAM_HINH_COMPLETE``, ``TU_HINH_COMPLETE``.

Direction
---------

Most of the table is symmetric, but tương hình is not: the classical vô ân cycle runs Dần → Tỵ →
Thân → Dần, trì thế runs Sửu → Tuất → Mùi → Sửu, and vô lễ is the mutual Tý ↔ Mão. A group therefore
carries :attr:`BranchRelation.directed_edges`, empty where the doctrine has no direction, so a
ruleset that reads "Dần hình Tỵ" differently from "Tỵ hình Dần" has the edge to read and one that
does not can ignore it.

One dominant code, by declared precedence
-----------------------------------------

Several groups can cover the same two branches — Tỵ–Thân is lục hợp **and** tương hình **and** tương
phá — so "the relation between a and b" is only well defined once precedence is declared. It is
:data:`PRECEDENCE`, in one place, and it is *stated* rather than emergent from the order of a chain
of ``if``\\ s:

    ``SAME_BRANCH`` → ``LUC_XUNG`` → ``LIU_HE`` → ``TAM_HOP`` → ``LUC_HAI`` → ``TUONG_HINH``
    → ``TUONG_PHA`` → ``NO_RELATION``

Binding beats breaking: a pair that binds *and* damages is read as the binding, with the damage still
recoverable from :func:`relations_between`, which returns **every** group covering the two. Nothing is
lost by the precedence; it only decides which single code the fact layer publishes as the headline.

**A consumer must not calculate from that headline alone.** :func:`relation` answers "what is this
pair called"; it is not the input to a decision, because for an overlapping pair it discards two
thirds of the truth — reading Tỵ–Thân as a plain lục hợp loses the hình and the phá entirely, which
is exactly the bug this note exists to prevent. Consumers call :func:`view` or
:func:`relation_codes` and act on **all** applicable codes; ``check_fate_reader`` lints for the
narrow call outside this module and :mod:`fate_reader.canon`, which uses it only to choose the
headline it publishes.

``SAME_BRANCH`` outranks tự hình for the same reason: two things on one cell is the geometry a
reading needs first, and the self-punishment is still there in :func:`relations_between`.

This module imports nothing from the package except the branch names, so *any* layer can read it
without a cycle. :mod:`fate_reader.canon` re-exports it as the canonical fact layer's public API.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from .lunar import CHI

# --- Codes ----------------------------------------------------------------------------------------

REL_SAME_BRANCH = "SAME_BRANCH"
REL_LIU_HE = "LIU_HE"            # lục hợp
REL_LUC_XUNG = "LUC_XUNG"        # lục xung
REL_TAM_HOP = "TAM_HOP"          # tam hợp
REL_LUC_HAI = "LUC_HAI"          # lục hại
REL_TUONG_HINH = "TUONG_HINH"    # tương hình (tam hình, vô lễ, tự hình)
REL_TUONG_PHA = "TUONG_PHA"      # tương phá
REL_NO_RELATION = "NO_RELATION"

#: Every code the engine may publish. A value outside this tuple is a bug, not a school.
BRANCH_RELATIONS = (
    REL_SAME_BRANCH,
    REL_LIU_HE,
    REL_LUC_XUNG,
    REL_TAM_HOP,
    REL_LUC_HAI,
    REL_TUONG_HINH,
    REL_TUONG_PHA,
    REL_NO_RELATION,
)

#: Which code wins when several cover the same two branches. Declared, not emergent — see the module
#: docstring. ``SAME_BRANCH`` and ``NO_RELATION`` are not groups, so they bracket the list.
PRECEDENCE = (
    REL_LUC_XUNG,
    REL_LIU_HE,
    REL_TAM_HOP,
    REL_LUC_HAI,
    REL_TUONG_HINH,
    REL_TUONG_PHA,
)

#: How a code is *shown*. Display only — a fact stores the code, never the phrase.
RELATION_LABELS_VI = {
    REL_SAME_BRANCH: "đồng chi",
    REL_LIU_HE: "lục hợp",
    REL_LUC_XUNG: "lục xung",
    REL_TAM_HOP: "tam hợp",
    REL_LUC_HAI: "lục hại",
    REL_TUONG_HINH: "tương hình",
    REL_TUONG_PHA: "tương phá",
    REL_NO_RELATION: "không quan hệ",
}

RELATION_LABELS_EN = {
    REL_SAME_BRANCH: "same branch",
    REL_LIU_HE: "six harmony",
    REL_LUC_XUNG: "six clash",
    REL_TAM_HOP: "trine",
    REL_LUC_HAI: "six harm",
    REL_TUONG_HINH: "punishment",
    REL_TUONG_PHA: "destruction",
    REL_NO_RELATION: "no relation",
}

#: The classical table each code is read off. This is *classification* provenance — which table said
#: so — and is deliberately not a :class:`fate_reader.synthesis.NamedRule` id: naming a relation and
#: interpreting one are two different acts, and only the second is doctrine.
RELATION_TABLE_IDS = {
    REL_SAME_BRANCH: "BRANCH_TABLE_SAME_v1",
    REL_LIU_HE: "BRANCH_TABLE_LIU_HE_v1",
    REL_LUC_XUNG: "BRANCH_TABLE_LUC_XUNG_v1",
    REL_TAM_HOP: "BRANCH_TABLE_TAM_HOP_v1",
    REL_LUC_HAI: "BRANCH_TABLE_LUC_HAI_v1",
    REL_TUONG_HINH: "BRANCH_TABLE_TUONG_HINH_v1",
    REL_TUONG_PHA: "BRANCH_TABLE_TUONG_PHA_v1",
    REL_NO_RELATION: "BRANCH_TABLE_NONE_v1",
}

#: The one source every table above is read from, shared with ``RULE_BRANCH_LIU_HE_v1``.
SOURCE_ID = "FR_BRANCH_RELATION_CANONICAL_v1.0"

#: How many branches take part. ``SELF`` is a single branch with itself (tự hình); ``TRIAD`` is a
#: three-branch group that only fires when **all three** are present.
KIND_SELF = "SELF"
KIND_PAIR = "PAIR"
KIND_TRIAD = "TRIAD"

#: How much of a group is actually on the board. ``MEMBERSHIP`` is a fact about the *table* — these
#: branches belong to this group — and is what a pairwise question answers. ``PARTIAL`` and
#: ``COMPLETE`` are facts about a *chart*, and only :func:`formations` can decide them, because they
#: depend on which branches (and how many times) actually occur.
FORMATION_MEMBERSHIP = "MEMBERSHIP"
FORMATION_PARTIAL = "PARTIAL"
FORMATION_COMPLETE = "COMPLETE"

FORMATION_STATUSES = (FORMATION_MEMBERSHIP, FORMATION_PARTIAL, FORMATION_COMPLETE)

#: The doctrine's own name for a formation, which is not always the code: a three-branch tương hình
#: is a **tam hình** and a one-branch one is a **tự hình**, and a reading that calls either of them
#: plain "tương hình" has lost the distinction the classics draw. Used to build the formation token
#: (``TAM_HOP_PARTIAL``, ``TAM_HINH_COMPLETE``, ``TU_HINH_COMPLETE``).
FORMATION_NAMES = {
    (REL_TUONG_HINH, KIND_TRIAD): "TAM_HINH",
    (REL_TUONG_HINH, KIND_SELF): "TU_HINH",
}

#: ASCII spellings, matching ``synthesis.BRANCH_CODES`` (Tý → ``TY``, Tỵ → ``TI``: the two collapse
#: to the same letters, so the collision is broken here rather than silently).
_BRANCH_CODES = ("TY", "SUU", "DAN", "MAO", "THIN", "TI", "NGO", "MUI", "THAN", "DAU", "TUAT", "HOI")


def branch_index(branch: int | None) -> int | None:
    """``branch`` normalised to 0–11, or ``None`` when it is not a branch at all."""
    if branch is None:
        return None
    try:
        value = int(branch)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    return value % 12


def branch_code(branch: int) -> str:
    """The ASCII code for a branch — ``TY``, ``SUU``, … ``HOI``."""
    index = branch_index(branch)
    return _BRANCH_CODES[index] if index is not None else ""


def branch_vi(branch: int) -> str:
    """The Vietnamese name for a branch — Tý, Sửu, … Hợi."""
    index = branch_index(branch)
    return CHI[index] if index is not None else ""


def relation_label_vi(code: str) -> str:
    return RELATION_LABELS_VI.get(code, code)


def relation_label_en(code: str) -> str:
    return RELATION_LABELS_EN.get(code, code)


# --- The groups -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class BranchRelation:
    """One canonical relation group: a code over one, two or three branches.

    ``participants`` is always sorted, so a group has exactly one identity however it was reached.
    ``directed_edges`` is empty for the symmetric codes and carries the classical cycle for tương
    hình, so a ruleset that distinguishes "Dần hình Tỵ" from "Tỵ hình Dần" has an edge to read.
    """

    code: str
    participants: tuple[int, ...]
    kind: str
    #: Which sub-doctrine inside the code this group is — ``VO_AN``, ``TU_HINH``, … Empty when the
    #: code has only one form. Never a palace name: this layer is geometry, not naming.
    variant: str = ""
    #: ``(from, to)`` branch pairs where the doctrine gives the relation a direction.
    directed_edges: tuple[tuple[int, int], ...] = ()

    @property
    def group_id(self) -> str:
        """Stable identity, e.g. ``TUONG_HINH:DAN_TI_THAN``. Citable from a fact or an appendix."""
        return f"{self.code}:{'_'.join(branch_code(b) for b in self.participants)}"

    @property
    def table_id(self) -> str:
        return RELATION_TABLE_IDS.get(self.code, "")

    @property
    def label_vi(self) -> str:
        return relation_label_vi(self.code)

    @property
    def directed(self) -> bool:
        return bool(self.directed_edges)

    @property
    def formation_name(self) -> str:
        """The doctrine's name for this group's formation — ``TAM_HINH``, ``TU_HINH``, ``TAM_HOP``…"""
        return FORMATION_NAMES.get((self.code, self.kind), self.code)

    def token(self, status: str) -> str:
        """``TAM_HOP_PARTIAL``, ``TAM_HINH_COMPLETE``, … — the name a pinned test uses."""
        return f"{self.formation_name}_{status}"

    def covers(self, *branches: int) -> bool:
        """Whether these branch **positions** all take part in this group.

        Two positions on the same branch are two occurrences of it, so ``covers(4, 4)`` is asking
        about tự hình and must not answer with the pair groups Thìn merely belongs to — that is what
        made ``relations_between(4, 4)`` report Thìn as lục xung with Tuất.
        """
        wanted = {branch_index(b) for b in branches}
        if None in wanted or not wanted:
            return False
        members = set(self.participants)
        if len(wanted) == 1:
            # One distinct branch across every position: only a self-group can be meant, and only
            # when at least two positions were given.
            return self.kind == KIND_SELF and wanted == members and len(branches) > 1
        return self.kind != KIND_SELF and wanted <= members

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "kind": self.kind,
            "variant": self.variant,
            "groupId": self.group_id,
            "tableId": self.table_id,
            "sourceId": SOURCE_ID,
            "participants": list(self.participants),
            "participantsVi": [branch_vi(b) for b in self.participants],
            "participantsCode": [branch_code(b) for b in self.participants],
            "labelVi": self.label_vi,
            "formationName": self.formation_name,
            "directed": self.directed,
            "directedEdges": [list(edge) for edge in self.directed_edges],
        }


def _group(code: str, participants: tuple[int, ...], variant: str = "",
           directed_edges: tuple[tuple[int, int], ...] = ()) -> BranchRelation:
    ordered = tuple(sorted({b % 12 for b in participants}))
    kind = KIND_SELF if len(ordered) == 1 else (KIND_PAIR if len(ordered) == 2 else KIND_TRIAD)
    return BranchRelation(code=code, participants=ordered, kind=kind, variant=variant,
                          directed_edges=directed_edges)


#: Tý–Sửu, Dần–Hợi, Mão–Tuất, Thìn–Dậu, Tỵ–Thân, Ngọ–Mùi.
_LIU_HE = tuple(_group(REL_LIU_HE, pair) for pair in
                ((0, 1), (2, 11), (3, 10), (4, 9), (5, 8), (6, 7)))

#: The facing cell, six away — six pairs, generated so the table cannot drift from the arithmetic.
_LUC_XUNG = tuple(_group(REL_LUC_XUNG, (a, a + 6)) for a in range(6))

#: Thân–Tý–Thìn (Thủy cục), Dần–Ngọ–Tuất (Hỏa), Tỵ–Dậu–Sửu (Kim), Hợi–Mão–Mùi (Mộc).
_TAM_HOP = (
    _group(REL_TAM_HOP, (8, 0, 4), "THUY_CUC"),
    _group(REL_TAM_HOP, (2, 6, 10), "HOA_CUC"),
    _group(REL_TAM_HOP, (5, 9, 1), "KIM_CUC"),
    _group(REL_TAM_HOP, (11, 3, 7), "MOC_CUC"),
)

#: Tý–Mùi, Sửu–Ngọ, Dần–Tỵ, Mão–Thìn, Thân–Hợi, Dậu–Tuất.
_LUC_HAI = tuple(_group(REL_LUC_HAI, pair) for pair in
                 ((0, 7), (1, 6), (2, 5), (3, 4), (8, 11), (9, 10)))

#: Tương hình in its three classical forms. Note this is the one code with a ``TRIAD`` *and* a
#: ``SELF`` form, which is exactly why ``participants`` is a tuple rather than a pair — and the one
#: code with a **direction**: the classics run vô ân as a cycle Dần → Tỵ → Thân → Dần rather than as
#: three symmetric pairs, and trì thế likewise. Vô lễ is mutual, and is written as both edges so a
#: caller never has to know which codes are cycles and which are not.
_TUONG_HINH = (
    _group(REL_TUONG_HINH, (2, 5, 8), "VO_AN",      # Dần – Tỵ – Thân, vô ân chi hình
           ((2, 5), (5, 8), (8, 2))),
    _group(REL_TUONG_HINH, (1, 10, 7), "TRI_THE",   # Sửu – Tuất – Mùi, trì thế chi hình
           ((1, 10), (10, 7), (7, 1))),
    _group(REL_TUONG_HINH, (0, 3), "VO_LE",         # Tý – Mão, vô lễ chi hình (mutual)
           ((0, 3), (3, 0))),
    _group(REL_TUONG_HINH, (4,), "TU_HINH", ((4, 4),)),    # Thìn tự hình
    _group(REL_TUONG_HINH, (6,), "TU_HINH", ((6, 6),)),    # Ngọ tự hình
    _group(REL_TUONG_HINH, (9,), "TU_HINH", ((9, 9),)),    # Dậu tự hình
    _group(REL_TUONG_HINH, (11,), "TU_HINH", ((11, 11),)),  # Hợi tự hình
)

#: Tý–Dậu, Mão–Ngọ, Tỵ–Thân, Dần–Hợi, Sửu–Thìn, Mùi–Tuất.
_TUONG_PHA = tuple(_group(REL_TUONG_PHA, pair) for pair in
                   ((0, 9), (3, 6), (5, 8), (2, 11), (1, 4), (7, 10)))

#: **The** table. Every canonical relation group in the engine, in precedence order.
GROUPS: tuple[BranchRelation, ...] = (
    *_LUC_XUNG, *_LIU_HE, *_TAM_HOP, *_LUC_HAI, *_TUONG_HINH, *_TUONG_PHA,
)

_GROUPS_BY_CODE: dict[str, tuple[BranchRelation, ...]] = {
    code: tuple(g for g in GROUPS if g.code == code) for code in PRECEDENCE
}


def groups_for(code: str) -> tuple[BranchRelation, ...]:
    """Every canonical group carrying ``code``."""
    return _GROUPS_BY_CODE.get(code, ())


# --- The questions --------------------------------------------------------------------------------


def relations_between(a: int, b: int) -> tuple[BranchRelation, ...]:
    """**Every** canonical group covering both branch positions, in precedence order.

    This is the lossless answer: Tỵ–Thân comes back as lục hợp *and* tương hình *and* tương phá, so a
    caller that needs the whole picture never has to consult a second table to find the rest.
    """
    ia, ib = branch_index(a), branch_index(b)
    if ia is None or ib is None:
        return ()
    return tuple(group for group in GROUPS if group.covers(ia, ib))


def relation_codes(a: int, b: int) -> tuple[str, ...]:
    """Every code covering the two branches, in precedence order, de-duplicated.

    **This, not :func:`relation`, is what a calculation reads.**
    """
    seen: list[str] = []
    for group in relations_between(a, b):
        if group.code not in seen:
            seen.append(group.code)
    return tuple(seen)


def relation(a: int, b: int) -> str:
    """The **headline** relation code between two branches — one name for the pair.

    Deterministic, symmetric and total: every pair has exactly one code and ``NO_RELATION`` is a real
    answer. When several groups cover the pair, :data:`PRECEDENCE` decides which one is published.

    It is a *label*, not an input. Calculating from it silently discards every other code the pair
    carries — Tỵ–Thân reads as a plain lục hợp and the hình and the phá vanish — so a consumer uses
    :func:`view` or :func:`relation_codes` instead, and the check suite lints for calls to this from
    outside the canonical layer.
    """
    ia, ib = branch_index(a), branch_index(b)
    if ia is None or ib is None:
        return REL_NO_RELATION
    if ia == ib:
        return REL_SAME_BRANCH
    codes = relation_codes(ia, ib)
    return codes[0] if codes else REL_NO_RELATION


@dataclass(frozen=True)
class RelationView:
    """The whole pairwise answer: the headline **and** everything it does not say."""

    a: int
    b: int
    primary: str
    codes: tuple[str, ...]
    groups: tuple[BranchRelation, ...]

    @property
    def also_codes(self) -> tuple[str, ...]:
        """The codes the headline drops — empty for an ordinary pair, two long for Tỵ–Thân."""
        return tuple(code for code in self.codes if code != self.primary)

    @property
    def overlapping(self) -> bool:
        return len(self.codes) > 1

    def to_dict(self) -> dict:
        return {
            "a": self.a,
            "b": self.b,
            "aVi": branch_vi(self.a),
            "bVi": branch_vi(self.b),
            "primary": self.primary,
            "codes": list(self.codes),
            "alsoCodes": list(self.also_codes),
            "groups": [g.to_dict() for g in self.groups],
        }


def view(a: int, b: int) -> RelationView:
    """The consumer-facing pairwise API — the headline plus every applicable code and group."""
    ia, ib = branch_index(a), branch_index(b)
    if ia is None or ib is None:
        return RelationView(a=-1, b=-1, primary=REL_NO_RELATION, codes=(), groups=())
    groups = relations_between(ia, ib)
    codes = relation_codes(ia, ib)
    primary = REL_SAME_BRANCH if ia == ib else (codes[0] if codes else REL_NO_RELATION)
    return RelationView(a=ia, b=ib, primary=primary, codes=codes, groups=groups)


# --- Occurrences and formations -------------------------------------------------------------------


@dataclass(frozen=True)
class Occurrence:
    """One branch, once, from somewhere nameable.

    ``occurrence_id`` says *which* pillar / anchor / palace put the branch on the board. It is what
    makes "two Thìn" distinguishable from "one Thìn counted twice", which is the whole of the tự hình
    rule, and what lets a formation report what it was formed from.
    """

    branch: int
    occurrence_id: str = ""

    def to_dict(self) -> dict:
        return {"branch": self.branch, "branchVi": branch_vi(self.branch),
                "occurrenceId": self.occurrence_id}


def normalise_occurrences(items) -> tuple[Occurrence, ...]:
    """Accept branches, ``(branch, id)`` pairs, dicts or :class:`Occurrence` — return occurrences.

    A bare branch still works, so the simple question ("these branches are on the board") needs no
    ceremony; it just gets an anonymous occurrence id.
    """
    out: list[Occurrence] = []
    for index, item in enumerate(items or ()):
        if isinstance(item, Occurrence):
            branch, identity = item.branch, item.occurrence_id
        elif isinstance(item, dict):
            branch, identity = item.get("branch"), str(item.get("occurrenceId")
                                                       or item.get("occurrence_id") or "")
        elif isinstance(item, (tuple, list)) and len(item) == 2:
            branch, identity = item[0], str(item[1])
        else:
            branch, identity = item, ""
        normalised = branch_index(branch)
        if normalised is None:
            continue
        out.append(Occurrence(branch=normalised, occurrence_id=identity or f"#{index}"))
    return tuple(out)


@dataclass(frozen=True)
class RelationFormation:
    """One group evaluated against a chart: how much of it is there, and from where."""

    group: BranchRelation
    status: str
    present: tuple[int, ...]
    missing: tuple[int, ...]
    #: branch → the occurrence ids that put it on the board.
    occurrences: tuple[tuple[int, tuple[str, ...]], ...] = ()
    #: How many times the whole formation forms — two Thìn form one tự hình, four form two.
    count: int = 0

    @property
    def token(self) -> str:
        """``TAM_HOP_PARTIAL`` / ``TAM_HOP_COMPLETE`` / ``TAM_HINH_COMPLETE`` / ``TU_HINH_COMPLETE``."""
        return self.group.token(self.status)

    @property
    def occurrence_ids(self) -> tuple[str, ...]:
        return tuple(identity for _, ids in self.occurrences for identity in ids)

    def to_dict(self) -> dict:
        return {
            "code": self.group.code,
            "groupId": self.group.group_id,
            "variant": self.group.variant,
            "kind": self.group.kind,
            "formationName": self.group.formation_name,
            "status": self.status,
            "token": self.token,
            "participants": list(self.group.participants),
            "participantsVi": [branch_vi(b) for b in self.group.participants],
            "present": list(self.present),
            "presentVi": [branch_vi(b) for b in self.present],
            "missing": list(self.missing),
            "missingVi": [branch_vi(b) for b in self.missing],
            "occurrences": {branch_code(b): list(ids) for b, ids in self.occurrences},
            "occurrenceIds": list(self.occurrence_ids),
            "count": self.count,
            "directed": self.group.directed,
            "directedEdges": [list(edge) for edge in self.group.directed_edges],
            "tableId": self.group.table_id,
            "sourceId": SOURCE_ID,
        }


def formation_for(group: BranchRelation, occurrences) -> RelationFormation | None:
    """How much of ``group`` the given occurrences form, or ``None`` when they form none of it.

    ``COMPLETE`` needs every participant present. ``PARTIAL`` needs at least two of them, which is
    why it can only ever apply to a triad — a two-branch group is all or nothing. A self-group needs
    **two independent occurrences** of its branch, so one Thìn reports nothing at all.
    """
    items = normalise_occurrences(occurrences)
    by_branch: dict[int, list[str]] = {}
    for item in items:
        by_branch.setdefault(item.branch, []).append(item.occurrence_id)

    members = group.participants
    if group.kind == KIND_SELF:
        ids = tuple(by_branch.get(members[0], ()))
        if len(ids) < 2:
            return None
        return RelationFormation(
            group=group,
            status=FORMATION_COMPLETE,
            present=members,
            missing=(),
            occurrences=((members[0], ids),),
            count=len(ids) // 2,
        )

    present = tuple(b for b in members if by_branch.get(b))
    if len(present) < 2:
        return None
    status = FORMATION_COMPLETE if len(present) == len(members) else FORMATION_PARTIAL
    occurrences_out = tuple((b, tuple(by_branch[b])) for b in present)
    count = min(len(by_branch[b]) for b in present) if status == FORMATION_COMPLETE else 0
    return RelationFormation(
        group=group,
        status=status,
        present=present,
        missing=tuple(b for b in members if b not in present),
        occurrences=occurrences_out,
        count=count,
    )


def formations(occurrences) -> tuple[RelationFormation, ...]:
    """Every group these occurrences form, whole or in part, in precedence order.

    This is the board-level question, and the only one that can tell a two-of-three from a trine:
    ``formations([Hợi, Mão])`` is ``TAM_HOP_PARTIAL`` and ``formations([Hợi, Mão, Mùi])`` is
    ``TAM_HOP_COMPLETE``.
    """
    items = normalise_occurrences(occurrences)
    out: list[RelationFormation] = []
    for group in GROUPS:
        formed = formation_for(group, items)
        if formed is not None:
            out.append(formed)
    return tuple(out)


def relations_among(branches) -> tuple[BranchRelation, ...]:
    """Every group **fully present** in ``branches`` — the completed formations only.

    Kept as the narrow form of :func:`formations` for callers that only want "what is formed here".
    """
    return tuple(f.group for f in formations(branches) if f.status == FORMATION_COMPLETE)


# --- Geometry generators --------------------------------------------------------------------------
#
# The relation tables above answer "what is a to b"; these answer "which branch is x to a". They are
# generated from the same six/four step, so a table and a generator cannot drift apart.


def opposite(branch: int) -> int:
    """The branch **xung chiếu** (facing) ``branch`` — always six away, never four."""
    index = branch_index(branch)
    return (index + 6) % 12 if index is not None else -1


def trine_partners(branch: int) -> tuple[int, int]:
    """The two branches in **tam hợp** with ``branch`` — four either side, never six."""
    index = branch_index(branch)
    if index is None:
        return (-1, -1)
    return (index + 4) % 12, (index + 8) % 12


def liu_he_partner(branch: int) -> int:
    """The one branch in **lục hợp** with ``branch``."""
    index = branch_index(branch)
    if index is None:
        return -1
    for group in _LIU_HE:
        if index in group.participants:
            other = [b for b in group.participants if b != index]
            return other[0]
    return -1


# --- The registry contract ------------------------------------------------------------------------
#
# The table above is the doctrine; this part is the *contract* over it. An appendix that lists five
# lục hợp pairs and a registry that holds six cannot both be right, and the way that shipped was a
# report which printed the groups it had **matched** under a heading promising the whole rule. So the
# registry now states its own shape, versions it, and hashes it — a consumer can assert the count it
# expects, and a cache keyed on the hash cannot survive a doctrine edit.

#: The declared size of every code in :data:`GROUPS`. Asserted by the audit; a change here is a
#: doctrine change and must come with a :data:`REGISTRY_VERSION` bump and a note saying why.
GROUP_COUNTS = {
    REL_LIU_HE: 6,
    REL_LUC_XUNG: 6,
    REL_TAM_HOP: 4,
    REL_LUC_HAI: 6,
    REL_TUONG_HINH: 7,
    REL_TUONG_PHA: 6,
}

#: 6 + 6 + 4 + 6 + 7 + 6. Stated once so a missing group is a failed assertion, not a short list.
GROUP_TOTAL = 35

#: Bumped whenever a group is added, removed or re-coded. Caches and snapshots carry it.
REGISTRY_VERSION = "1.0"

#: The registry's identity string — what a cache key and a snapshot record.
REGISTRY_ID = f"{SOURCE_ID}@{REGISTRY_VERSION}"


def registry_manifest() -> list[dict]:
    """**Every** canonical group, whether or not it is on any board — the rule *definition*.

    This is the half of the appendix that must never be filtered by what a particular chart matched.
    :func:`fate_reader.synthesis.reading_basis` publishes it beside the matches, and the two are
    labelled differently on purpose.
    """
    return [group.to_dict() for group in GROUPS]


def registry_hash() -> str:
    """A content hash over the whole table — codes, participants, kinds and variants.

    Any edit to the doctrine changes this string, which is what makes a stale cache detectable
    instead of merely unlikely.
    """
    payload = json.dumps(
        [
            [group.code, list(group.participants), group.kind, group.variant]
            for group in GROUPS
        ],
        ensure_ascii=False,
        sort_keys=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def registry_fingerprint() -> dict:
    """Version + hash + counts, the block a snapshot or a cache key embeds."""
    return {
        "sourceId": SOURCE_ID,
        "registryId": REGISTRY_ID,
        "version": REGISTRY_VERSION,
        "hash": registry_hash(),
        "total": len(GROUPS),
        "counts": {code: len(groups_for(code)) for code in PRECEDENCE},
    }


# --- Pair membership vs group completion ------------------------------------------------------------
#
# These are two different questions and conflating them is what let "Hợi + Mão + Mão" be read as a
# complete Hợi–Mão–Mùi trine. A *pair* asks whether two branches share a group; *completion* asks
# whether a group's members are all on a given board. A duplicated branch raises multiplicity and
# nothing else — two Mão do not stand in for Mùi — so completion is decided on the **distinct** set.

#: A group whose members are all present.
COMPLETION_COMPLETE = "COMPLETE"
#: At least one member present, at least one missing.
COMPLETION_PARTIAL = "PARTIAL"
#: No member present.
COMPLETION_NONE = "NONE"


@dataclass(frozen=True)
class RelationGroupMatch:
    """How much of one canonical group is standing on a board.

    ``multiplicity`` counts occurrences (a branch listed twice counts twice) and is reporting only —
    :attr:`completion_status` is decided by ``set(group_members) <= set(present_distinct)`` and by
    nothing else. ``participant_occurrences >= 3`` is the test this type exists to make unwritable.
    """

    group: BranchRelation
    present_distinct: tuple[int, ...]
    multiplicity: dict[int, int]
    missing: tuple[int, ...]
    completion_status: str

    @property
    def relation_code(self) -> str:
        return self.group.code

    @property
    def group_id(self) -> str:
        return self.group.group_id

    @property
    def is_complete(self) -> bool:
        return self.completion_status == COMPLETION_COMPLETE

    def to_dict(self) -> dict:
        return {
            "relationCode": self.group.code,
            "groupId": self.group.group_id,
            "variant": self.group.variant,
            "kind": self.group.kind,
            "groupMembers": list(self.group.participants),
            "groupMembersVi": [branch_vi(b) for b in self.group.participants],
            "presentDistinct": list(self.present_distinct),
            "presentDistinctVi": [branch_vi(b) for b in self.present_distinct],
            "multiplicity": {branch_code(b): n for b, n in sorted(self.multiplicity.items())},
            "missing": list(self.missing),
            "missingVi": [branch_vi(b) for b in self.missing],
            "completionStatus": self.completion_status,
            "sourceId": SOURCE_ID,
            "registryVersion": REGISTRY_VERSION,
        }


def _occurrences(context_branches) -> dict[int, int]:
    counts: dict[int, int] = {}
    for branch in context_branches or ():
        index = branch_index(branch)
        if index is not None:
            counts[index] = counts.get(index, 0) + 1
    return counts


def group_by_id(group_id: str) -> BranchRelation | None:
    """One canonical group by its :attr:`BranchRelation.group_id`."""
    for group in GROUPS:
        if group.group_id == group_id:
            return group
    return None


def resolve_group_status(group_id: str, context_branches) -> RelationGroupMatch | None:
    """How complete ``group_id`` is over ``context_branches`` — the group-level question, **total**.

    Returns ``None`` for an unknown group id rather than guessing.

    The COMPLETE/PARTIAL decision is :func:`formation_for`'s, not a second implementation of it —
    there is one completion algorithm in this module and this delegates to it. What this adds is
    *totality*: ``formation_for`` deliberately reports nothing for a group with fewer than two
    members on the board, because "nothing is forming here" is the right answer for a fact layer,
    whereas a consumer asking "may I write đủ bộ?" needs an answer for **every** group — including
    ``NONE`` and the one-member ``PARTIAL``. Multiplicity is carried for reporting only; it never
    decides completion.
    """
    group = group_by_id(group_id)
    if group is None:
        return None
    counts = _occurrences(context_branches)
    members = tuple(group.participants)
    formed = formation_for(group, list(context_branches or ()))
    if formed is not None:
        status, present, missing = formed.status, formed.present, formed.missing
    else:
        # Below the threshold a formation reports: nothing here, or a single member.
        present = tuple(b for b in members if counts.get(b, 0) > 0)
        if group.kind == KIND_SELF:
            missing = () if counts.get(members[0], 0) >= 2 else members
        else:
            missing = tuple(b for b in members if counts.get(b, 0) == 0)
        status = COMPLETION_PARTIAL if present else COMPLETION_NONE
    return RelationGroupMatch(
        group=group,
        present_distinct=tuple(present),
        multiplicity={b: counts.get(b, 0) for b in members},
        missing=tuple(missing),
        completion_status=status,
    )


def resolve_pair_relations(a: int, b: int) -> tuple[BranchRelation, ...]:
    """Every group covering ``a`` and ``b`` — the pair-level question, lossless.

    The named half of :func:`relations_between`; both exist so a caller has to say which of the two
    questions it is asking. ``resolve_pair_relations`` never says anything about whether a trine is
    complete — that is :func:`resolve_group_status`.
    """
    return relations_between(a, b)


def group_matches(context_branches, codes=None) -> tuple[RelationGroupMatch, ...]:
    """Every group with at least one member on the board, each with its completion status.

    This is what a report shows when it wants to say "Hợi và Mão cùng thuộc nhóm Tam Hợp
    Hợi–Mão–Mùi, nhưng chưa đủ bộ vì thiếu Mùi" — the pair membership and the missing member come
    from one object, so the two halves of the sentence cannot disagree.
    """
    wanted = set(codes) if codes else None
    out: list[RelationGroupMatch] = []
    for group in GROUPS:
        if wanted is not None and group.code not in wanted:
            continue
        match = resolve_group_status(group.group_id, context_branches)
        if match is not None and match.completion_status != COMPLETION_NONE:
            out.append(match)
    return tuple(out)
