"""One explanatory sentence per notable structure in 1.4 — what the geometry *is*, never what it portends.

Why this exists
===============

*Cấu trúc nổi bật của lá số* listed its structures and said nothing about any of them::

    Kình Dương – Đà La tạo thế giáp tại cung Thiên Di (Ngọ)
    Thiên Khôi – Thiên Việt tạo thế giáp tại cung Phu Thê (Tuất)
    Kình Dương – Đà La giáp địa chi Ngọ

Every one of those lines is an approved claim, and every one of them is unreadable to the person the
reading is for. Each names two stars, a geometry word and a place, and then relies on the reader
already knowing what *giáp* describes and what Thiên Di covers. A reader who knows both did not need
the section; a reader who does not is given a list they cannot enter. So each structure now carries
one sentence saying what its shape means.

What the sentence may say, and what it may not
==============================================

It explains the **geometry** and the **place**, and stops there:

* geometry — what *giáp*, *đồng cung* or *vô chính diệu* actually describes, in ordinary words;
* place — what that palace is *about*, taken verbatim from :data:`product_synthesis.PALACE_FRAME`,
  the product's existing purpose copy, so there is no second answer to "what is Thiên Di".

It never says a structure is good, bad, strong, weak, fortunate or a warning, and it never attaches a
meaning to a star. Those are doctrinal claims: they need a named rule and a source, and this ruleset
has neither for them — which is precisely what 1.4's own note already tells the reader
(*"Đây là mô tả cấu trúc có mặt, không phải xếp hạng hơn kém."*). A gloss that crossed that line
would be the presentation layer inventing astrology, which is the one thing
:mod:`fate_reader.user_reading` exists to make impossible.

Why it is keyed on the claim rather than on the chart
=====================================================

The **kind** of claim picks the sentence and the **palace named in the claim** picks the frame, so
the gloss is a function of the structure, not of the person. Two charts with the same geometry get
the same explanation, and there is nothing in here that can drift chart by chart or grow into a
per-chart reading. That is also why the place is read back out of the claim's own ``text_vi``
instead of being resolved again: re-resolving would be a second, quietly disagreeing answer to a
question the engine has already answered.

A structure whose kind has no sentence gets **no gloss at all** rather than a vague one. An empty
string is honest and renders as the bare structure line, exactly as it did before this module
existed.
"""

from __future__ import annotations

import re

from . import claims as claims_mod
from . import product_synthesis

#: What each palace is about, in the reader's words. Borrowed rather than re-written — a second copy
#: of "what Thiên Di covers" is how a presentation layer starts telling a different story from the
#: reading underneath it.
PALACE_FRAME: dict[str, str] = dict(product_synthesis.PALACE_FRAME)

#: The palace named by a structure claim. Anchored on ``cung`` / ``tại`` because every shape the
#: engine writes puts one of those immediately in front of the name — ``tại cung Thiên Di (Ngọ)``,
#: ``đồng cung tại Thiên Di (Ngọ)``, ``Cung Thiên Di (Ngọ) vô chính diệu``. A bare substring scan
#: would also match a star that happens to share a word, which is a silent wrong answer.
_PALACE_IN_TEXT = re.compile(
    r"(?:cung|tại)\s+(" + "|".join(
        re.escape(name) for name in sorted(PALACE_FRAME, key=len, reverse=True)
    ) + r")(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)

#: ``… giáp địa chi Ngọ`` / ``Tuần tại địa chi Ngọ`` — the branch a fact-level claim names.
_BRANCH_IN_TEXT = re.compile(r"địa chi\s+([\wÀ-ỹ]+)", re.UNICODE)

#: ``tại cung Thiên Di (Ngọ)`` — the branch a palace-level claim carries in parentheses.
_BRANCH_IN_PARENS = re.compile(r"\(([^)]+)\)")

#: Where a named pattern or a star family was found: everything the claim put after ``tại``.
_WHERE_IN_TEXT = re.compile(r"\btại\s+(.+)$", re.UNICODE)

#: ``chỉ có một phần cấu trúc …`` — how :mod:`fate_reader.claims` words an incomplete pattern.
_PARTIAL_PREFIX = "chỉ có một phần"

#: ``A và B đồng cung tại …`` — the descriptive configuration that is not a flank.
_SAME_PALACE_MARKER = "đồng cung"

# --- The sentences ------------------------------------------------------------------------------
#
# One per shape, and each is a *single* sentence on purpose: it is rendered directly after the
# structure it explains, so a second sentence would turn a list into an essay and undo the reason
# 1.4 is a list at all.

FLANK_AT_PALACE = ("Hai sao đứng ở hai cung liền kề hai bên và kẹp cung {palace} vào giữa, tức phần "
                   "lá số nói về {frame}.")
FLANK_AT_PALACE_PLAIN = "Hai sao đứng ở hai cung liền kề hai bên và kẹp cung {palace} vào giữa."
SAME_PALACE = ("Hai sao cùng đóng trong một cung là cung {palace}, tức phần lá số nói về {frame}, "
               "nên chúng luôn đi cùng nhau ở đó.")
SAME_PALACE_PLAIN = ("Hai sao cùng đóng trong một cung là cung {palace}, nên chúng luôn đi cùng "
                     "nhau ở đó.")
FLANK_AT_BRANCH = ("Nói theo địa chi: hai sao đứng ở hai địa chi liền kề và kẹp địa chi {branch} "
                   "vào giữa.")
#: The same flank a palace-level line above already stated. 1.4 lists both because the engine
#: approves both — one keyed on the palace, one on the branch underneath it — and a reader shown the
#: same pair of stars twice with no explanation reasonably concludes the section is repeating itself.
#: Saying so is the difference between a list with six things on it and a list with three.
FLANK_AT_BRANCH_RESTATED = ("Vẫn là thế kẹp ở trên, nói theo địa chi {branch} thay vì theo tên cung "
                            "{palace}.")
PATTERN_COMPLETE = "Những sao mà cấu trúc này đòi hỏi đều có mặt ở {where}."
PATTERN_PARTIAL = ("Cấu trúc này mới có một phần những sao mà nó đòi hỏi, nên chỉ được nêu ở mức "
                   "đang có.")
STAR_FAMILY = "Các sao trong bộ này cùng có mặt ở {where}, nên chúng được đọc như một nhóm."
PALACE_STATE = ("Cung {palace} — phần lá số nói về {frame} — không có chính tinh nào đóng, nên khi "
                "đọc phải mượn sao từ cung đối diện.")
PALACE_STATE_PLAIN = ("Cung {palace} không có chính tinh nào đóng, nên khi đọc phải mượn sao từ "
                      "cung đối diện.")
VOID_AT_BRANCH = "{void} nằm ở địa chi {branch}, nên các sao đóng ở đó luôn được đọc kèm dấu này."

#: Every sentence this module can produce, as a template. Declared so an audit can tell a gloss from
#: prose somebody composed by hand, the same way :data:`fate_reader.reading_v2.STRUCTURAL_SENTENCES`
#: does for the structural sentences.
GLOSS_TEMPLATES: tuple[str, ...] = (
    FLANK_AT_PALACE, FLANK_AT_PALACE_PLAIN, SAME_PALACE, SAME_PALACE_PLAIN, FLANK_AT_BRANCH,
    FLANK_AT_BRANCH_RESTATED, PATTERN_COMPLETE, PATTERN_PARTIAL, STAR_FAMILY, PALACE_STATE,
    PALACE_STATE_PLAIN, VOID_AT_BRANCH,
)


def _palace(text: str) -> str:
    """The palace this claim is about, or ``""`` when it names none."""
    match = _PALACE_IN_TEXT.search(text or "")
    if not match:
        return ""
    found = match.group(1)
    # Matched case-insensitively so ``Cung Thiên Di …`` is caught; returned in the canonical casing
    # so the frame lookup and the rendered sentence cannot disagree with the rest of the reading.
    for name in PALACE_FRAME:
        if name.casefold() == found.casefold():
            return name
    return found


def _branch(text: str) -> str:
    match = _BRANCH_IN_TEXT.search(text or "")
    return match.group(1) if match else ""


def _where(text: str) -> str:
    match = _WHERE_IN_TEXT.search(text or "")
    return match.group(1).strip() if match else ""


def _placed(with_frame: str, without_frame: str, palace: str) -> str:
    """The sentence for ``palace``, degrading to the frameless wording when it has no frame copy."""
    if not palace:
        return ""
    frame = PALACE_FRAME.get(palace, "")
    if frame:
        return with_frame.format(palace=palace, frame=frame)
    return without_frame.format(palace=palace)


def gloss(kind: str, text: str, palace_by_branch: dict[str, str] | None = None) -> str:
    """One explanatory sentence for a structure, or ``""`` when its shape has none.

    ``kind`` is the claim kind and ``text`` is the clause as the reader is shown it — the
    **humanised** ``text_vi``, not the raw one. That distinction is load-bearing: the raw text
    carries branch *codes* on palace-level claims and branch *names* on branch-level ones, so a
    gloss reading the raw form could never tell that ``… (NGO)`` and ``… địa chi Ngọ`` are the same
    place. Humanised, both say ``Ngọ``, which is also what the reader sees.

    Nothing beyond ``kind`` and ``text`` is read, so this cannot reach past the structure into the
    chart and start deciding astrology.

    ``palace_by_branch`` is the one piece of context a single structure cannot see: which branches
    the *palace-level* structures in the same list already covered. It only ever changes the wording
    of a restatement, never whether a structure is reported.
    """
    text = " ".join((text or "").split())
    if not text:
        return ""

    if kind == claims_mod.KIND_DESCRIPTIVE:
        palace = _palace(text)
        if _SAME_PALACE_MARKER in text:
            return _placed(SAME_PALACE, SAME_PALACE_PLAIN, palace)
        return _placed(FLANK_AT_PALACE, FLANK_AT_PALACE_PLAIN, palace)

    if kind == claims_mod.KIND_FLANK:
        branch = _branch(text)
        if not branch:
            return ""
        palace = (palace_by_branch or {}).get(branch, "")
        if palace:
            return FLANK_AT_BRANCH_RESTATED.format(branch=branch, palace=palace)
        return FLANK_AT_BRANCH.format(branch=branch)

    if kind == claims_mod.KIND_PATTERN:
        if text.casefold().startswith(_PARTIAL_PREFIX):
            return PATTERN_PARTIAL
        where = _where(text)
        return PATTERN_COMPLETE.format(where=where) if where else ""

    if kind == claims_mod.KIND_STAR_FAMILY:
        where = _where(text)
        return STAR_FAMILY.format(where=where) if where else ""

    if kind == claims_mod.KIND_PALACE_STATE:
        return _placed(PALACE_STATE, PALACE_STATE_PLAIN, _palace(text))

    if kind == claims_mod.KIND_VOID:
        branch = _branch(text)
        void = text.split(" tại ", 1)[0].strip()
        return VOID_AT_BRANCH.format(void=void, branch=branch) if (branch and void) else ""

    return ""


def palace_by_branch(structures) -> dict[str, str]:
    """``{branch: palace}`` for the palace-level flanks in ``structures``.

    ``structures`` is an iterable of ``(kind, text)`` pairs, ``text`` humanised exactly as
    :func:`gloss` requires. This is what lets the branch-keyed restatement of the same flank say so.
    It reads the branch out of the clause's own parenthesis rather than resolving the palace again,
    for the reason the module docstring gives: a second resolution is a second answer waiting to
    disagree with the first.
    """
    out: dict[str, str] = {}
    for kind, text in structures:
        if kind != claims_mod.KIND_DESCRIPTIVE:
            continue
        text = " ".join((text or "").split())
        if _SAME_PALACE_MARKER in text:
            continue
        match = _BRANCH_IN_PARENS.search(text)
        palace = _palace(text)
        if match and palace:
            out.setdefault(match.group(1).strip(), palace)
    return out


def line(text: str, meaning: str) -> str:
    """The structure and its explanation as the one paragraph a reader is shown.

    Composed here rather than in each consumer so the payload, the page and the PDF cannot end up
    joining the two halves differently — and so the joined string exists in the read model itself,
    which is what lets the "nothing was composed downstream" audits check it.
    """
    head = (text or "").strip().rstrip(".")
    body = (meaning or "").strip()
    if not head:
        return body
    return f"{head}. {body}" if body else f"{head}."


# --- §23: the same flank, said twice -------------------------------------------------------------
#
# The engine approves a flank twice — once keyed on the palace (``… tạo thế giáp tại cung Thiên Di
# (Ngọ)``) and once on the branch underneath it (``… giáp địa chi Ngọ``). Both are canonical and both
# belong in the technical evidence, but they are **one configuration**, and 1.4 listed both: six
# lines for three structures, the second three adding nothing a reader can act on. Level 2 renders it
# once.
#
# ``FLANK_AT_BRANCH_RESTATED`` was the earlier, softer answer — label the duplicate rather than drop
# it. It is kept, because a branch flank whose palace twin is *not* in the same list is still a
# restatement worth wording as one, and that is a different case from a duplicate.

#: ``Kình Dương – Đà La tạo thế giáp tại cung Thiên Di (Ngọ)`` → the stars, before the geometry word.
_STARS_BEFORE_PALACE_FLANK = " tạo thế giáp"
#: ``Kình Dương – Đà La giáp địa chi Ngọ`` → the same stars, before the branch-keyed geometry word.
_STARS_BEFORE_BRANCH_FLANK = " giáp địa chi"


def _stars(text: str, marker: str) -> str:
    head = (text or "").split(marker, 1)[0]
    return " ".join(head.split()).casefold()


def palace_flank_index(structures) -> dict[tuple[str, str], str]:
    """``{(stars, branch): palace}`` for the palace-level flanks in ``structures``.

    Keyed on the **star pair as well as the branch**, unlike :func:`palace_by_branch`. That is the
    whole difference between "word this as a restatement" and "do not render this": two different
    star pairs can flank the same branch, and dropping one of them because the other was already
    listed would be losing a structure rather than deduplicating a representation of one.
    """
    out: dict[tuple[str, str], str] = {}
    for kind, text in structures:
        if kind != claims_mod.KIND_DESCRIPTIVE:
            continue
        text = " ".join((text or "").split())
        if _SAME_PALACE_MARKER in text or _STARS_BEFORE_PALACE_FLANK not in text:
            continue
        match = _BRANCH_IN_PARENS.search(text)
        palace = _palace(text)
        if match and palace:
            key = (_stars(text, _STARS_BEFORE_PALACE_FLANK), match.group(1).strip())
            out.setdefault(key, palace)
    return out


def restates_palace_flank(kind: str, text: str, flank_index: dict[tuple[str, str], str]) -> str:
    """The palace whose flank line already says this, or ``""`` when this line says something new.

    A non-empty answer means ``text`` is the branch-keyed spelling of a configuration the same list
    already stated by palace — the §23 duplication. It is a *representation* duplicate, never a
    semantic one, which is why suppressing it is not a deletion: the dropped clause is still in the
    claim trace, and the surviving line names the identical stars, geometry and place.
    """
    if kind != claims_mod.KIND_FLANK or not flank_index:
        return ""
    text = " ".join((text or "").split())
    branch = _branch(text)
    if not branch or _STARS_BEFORE_BRANCH_FLANK not in text:
        return ""
    return flank_index.get((_stars(text, _STARS_BEFORE_BRANCH_FLANK), branch), "")
