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

``SAME_BRANCH`` outranks tự hình for the same reason: two things on one cell is the geometry a
reading needs first, and the self-punishment is still there in :func:`relations_between`.

This module imports nothing from the package except the branch names, so *any* layer can read it
without a cycle. :mod:`fate_reader.canon` re-exports it as the canonical fact layer's public API.
"""

from __future__ import annotations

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
    """

    code: str
    participants: tuple[int, ...]
    kind: str
    #: Which sub-doctrine inside the code this group is — ``VO_AN``, ``TU_HINH``, … Empty when the
    #: code has only one form. Never a palace name: this layer is geometry, not naming.
    variant: str = ""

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

    def covers(self, *branches: int) -> bool:
        """Whether every one of ``branches`` takes part in this group."""
        members = set(self.participants)
        wanted = {branch_index(b) for b in branches}
        if None in wanted:
            return False
        if self.kind == KIND_SELF:
            # Tự hình is one branch standing on itself, so it answers only for that branch alone.
            return wanted == members
        return wanted <= members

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
        }


def _group(code: str, participants: tuple[int, ...], variant: str = "") -> BranchRelation:
    ordered = tuple(sorted({b % 12 for b in participants}))
    kind = KIND_SELF if len(ordered) == 1 else (KIND_PAIR if len(ordered) == 2 else KIND_TRIAD)
    return BranchRelation(code=code, participants=ordered, kind=kind, variant=variant)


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
#: ``SELF`` form, which is exactly why ``participants`` is a tuple rather than a pair.
_TUONG_HINH = (
    _group(REL_TUONG_HINH, (2, 5, 8), "VO_AN"),     # Dần – Tỵ – Thân, vô ân chi hình
    _group(REL_TUONG_HINH, (1, 10, 7), "TRI_THE"),  # Sửu – Tuất – Mùi, trì thế chi hình
    _group(REL_TUONG_HINH, (0, 3), "VO_LE"),        # Tý – Mão, vô lễ chi hình
    _group(REL_TUONG_HINH, (4,), "TU_HINH"),        # Thìn tự hình
    _group(REL_TUONG_HINH, (6,), "TU_HINH"),        # Ngọ tự hình
    _group(REL_TUONG_HINH, (9,), "TU_HINH"),        # Dậu tự hình
    _group(REL_TUONG_HINH, (11,), "TU_HINH"),       # Hợi tự hình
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
    """**Every** canonical group covering both branches, in precedence order.

    This is the lossless answer: Tỵ–Thân comes back as lục hợp *and* tương hình *and* tương phá, so a
    caller that needs the whole picture never has to consult a second table to find the rest.
    """
    ia, ib = branch_index(a), branch_index(b)
    if ia is None or ib is None:
        return ()
    return tuple(group for group in GROUPS if group.covers(ia, ib))


def relation_codes(a: int, b: int) -> tuple[str, ...]:
    """Every code covering the two branches, in precedence order, de-duplicated."""
    seen: list[str] = []
    for group in relations_between(a, b):
        if group.code not in seen:
            seen.append(group.code)
    return tuple(seen)


def relation(a: int, b: int) -> str:
    """The canonical relation code between two branches — the engine's single answer.

    Deterministic, symmetric and total: every pair has exactly one code and ``NO_RELATION`` is a real
    answer. When several groups cover the pair, :data:`PRECEDENCE` decides which one is published;
    the others stay available through :func:`relations_between`.
    """
    ia, ib = branch_index(a), branch_index(b)
    if ia is None or ib is None:
        return REL_NO_RELATION
    if ia == ib:
        return REL_SAME_BRANCH
    codes = relation_codes(ia, ib)
    return codes[0] if codes else REL_NO_RELATION


def relations_among(branches) -> tuple[BranchRelation, ...]:
    """Every group **fully present** in ``branches`` — the multi-branch question.

    A tam hình or a tam hợp cục is only formed when all three of its branches are on the board, which
    a pairwise call can never tell you. Tự hình fires when the same branch appears twice, so this
    takes an iterable rather than a set.
    """
    seen: list[int] = []
    for branch in branches or ():
        index = branch_index(branch)
        if index is not None:
            seen.append(index)
    present = set(seen)
    repeated = {b for b in present if seen.count(b) > 1}
    out: list[BranchRelation] = []
    for group in GROUPS:
        members = set(group.participants)
        if group.kind == KIND_SELF:
            if members <= repeated:
                out.append(group)
        elif members <= present:
            out.append(group)
    return tuple(out)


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
