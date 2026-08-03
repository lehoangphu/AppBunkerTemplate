"""Split a book's text into narration blocks.

A block is the app's atom: one TTS request, one prefetch unit, one seek step and one saved
position. That makes the size a real trade-off, not a detail.

* Too large and seeking is coarse, the first sound takes longer, and a paused block loses more work.
* Too small and every jump costs another round trip, and prosody suffers because the engine cannot
  see the end of the sentence it is reading.

``TARGET_CHARS`` of roughly a paragraph reads for about a minute, which is a comfortable step for
"jump back" and short enough that the first block starts playing quickly.

The one rule that is not negotiable: **never split mid-sentence.** A block boundary becomes an
audible pause, so it has to land where a reader would pause anyway.
"""

from __future__ import annotations

import re

TARGET_CHARS = 900
# Past this a single block is worth splitting even mid-paragraph, to bound TTS latency and cost.
MAX_CHARS = 1600
# A tail shorter than this is merged into the previous block instead of becoming its own.
MIN_TAIL_CHARS = 120

# Split after ., !, ? or an ellipsis, optionally followed by a closing quote or bracket, when
# whitespace follows. Written as two fixed-width alternatives because Python's `re` refuses a
# variable-width look-behind.
_SENTENCE_END = re.compile(
    r"(?<=[.!?\u2026])\s+|(?<=[.!?\u2026][\"'\u201d\u2019)\]])\s+"
)
_PARAGRAPH = re.compile(r"\n\s*\n")


def _sentences(paragraph: str) -> list[str]:
    parts = [part.strip() for part in _SENTENCE_END.split(paragraph) if part.strip()]
    return parts or ([paragraph.strip()] if paragraph.strip() else [])


def _split_long(sentence: str) -> list[str]:
    """Break a sentence that is longer than ``MAX_CHARS`` on the nearest safe punctuation.

    Only reached by pathological input — a page with no sentence punctuation at all, which does
    happen in scraped text. Falls back to a hard character split so this can never loop forever.
    """
    out: list[str] = []
    remaining = sentence.strip()
    while len(remaining) > MAX_CHARS:
        window = remaining[:MAX_CHARS]
        cut = max(window.rfind("; "), window.rfind(", "), window.rfind(" — "), window.rfind(": "))
        if cut < MAX_CHARS // 2:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = MAX_CHARS
        out.append(remaining[: cut + 1].strip())
        remaining = remaining[cut + 1 :].strip()
    if remaining:
        out.append(remaining)
    return out


def split(text: str, target: int = TARGET_CHARS) -> list[str]:
    """Split ``text`` into narration blocks of roughly ``target`` characters.

    Sentences are packed into a block until adding the next one would overshoot the target, so
    blocks end on a sentence and paragraphs are preferred as boundaries.
    """
    text = (text or "").strip()
    if not text:
        return []

    target = max(200, min(target, MAX_CHARS))
    out: list[str] = []
    current: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal size
        if current:
            out.append(" ".join(current).strip())
            current.clear()
            size = 0

    for paragraph in _PARAGRAPH.split(text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue

        for sentence in _sentences(paragraph):
            pieces = _split_long(sentence) if len(sentence) > MAX_CHARS else [sentence]
            for piece in pieces:
                # Adding this sentence would overshoot, so close the block first — the boundary
                # lands between sentences rather than inside one.
                if size and size + len(piece) + 1 > target:
                    flush()
                current.append(piece)
                size += len(piece) + 1

        # A paragraph end is the most natural pause available; take it once the block has body.
        if size >= target * 0.6:
            flush()

    flush()

    # A stray few words at the end read better appended to the previous block than alone.
    if len(out) > 1 and len(out[-1]) < MIN_TAIL_CHARS and len(out[-2]) + len(out[-1]) <= MAX_CHARS:
        out[-2] = f"{out[-2]} {out[-1]}".strip()
        out.pop()

    return [block for block in out if block]


# When a book carries no structure of its own, the reader still needs somewhere to jump to. Roughly
# this many evenly spaced marks give a usable "outline" without pretending to be a contents page.
OUTLINE_SECTIONS = 10
# A book shorter than this is one sitting — an outline would be noise.
MIN_BLOCKS_FOR_OUTLINE = 20
# How much of a block's opening to use as its generated label.
OUTLINE_LABEL_CHARS = 60


def split_sections(
    sections: list[dict], target: int = TARGET_CHARS
) -> tuple[list[str], list[dict]]:
    """Split a book that has chapters into blocks, and report where each chapter starts.

    Returns ``(blocks, chapters)`` where ``chapters`` is ``[{"title", "start_idx"}]``. Each section
    is split **independently**, so no block ever straddles a chapter boundary — otherwise jumping to
    a chapter would start mid-sentence in the previous one, and the narration would read the end of
    one chapter into the beginning of the next.

    Passing a single untitled section is identical to calling :func:`split` on its text.
    """
    blocks: list[str] = []
    chapters: list[dict] = []

    for section in sections or []:
        part = split(section.get("text") or "", target)
        if not part:
            continue
        chapters.append({"title": (section.get("title") or "").strip(), "start_idx": len(blocks)})
        blocks.extend(part)

    # One unnamed run of text is just a book, not a table of contents.
    if len(chapters) <= 1 and not any(chapter["title"] for chapter in chapters):
        return blocks, []

    return blocks, chapters


def outline(blocks: list[str], count: int = OUTLINE_SECTIONS) -> list[dict]:
    """Generate evenly spaced marks for a book with no chapters of its own.

    The label is the opening words of the block the mark lands on. It is not a chapter title and the
    UI says so — but it is enough to recognise a place you have already been, which is the whole job
    of a contents list in an audiobook.
    """
    total = len(blocks)
    if total < MIN_BLOCKS_FOR_OUTLINE:
        return []

    count = max(2, min(count, total))
    step = total / count
    marks: list[dict] = []
    for position in range(count):
        start = int(position * step)
        if marks and start <= marks[-1]["start_idx"]:
            continue
        marks.append({"title": _opening_words(blocks[start]), "start_idx": start})
    return marks


def _opening_words(block: str) -> str:
    text = re.sub(r"\s+", " ", (block or "").strip())
    if len(text) <= OUTLINE_LABEL_CHARS:
        return text
    cut = text.rfind(" ", 0, OUTLINE_LABEL_CHARS)
    return f"{text[: cut if cut > 20 else OUTLINE_LABEL_CHARS].rstrip()}\u2026"


# Recovering a contents list from stored text ---------------------------------
#
# Books uploaded before the app extracted chapters have no chapter rows and no source file left to
# re-read — only their blocks. Their headings are still in there, but flattened into the prose:
# "…the ice was black. 3 Red Coast I Ye Wenjie heard a loud roar." So the heading itself is easy to
# spot and impossible to spot *reliably* — endnote markers look identical.
#
# What separates them is the sequence. Chapter numbers climb once through the book; endnote markers
# interleave. So every candidate is collected and then the longest run whose numbers strictly
# ascend is kept, which picks the chapters out of the noise without needing to judge any single one.

# A chapter number is small — past this it is a year, a page reference or a quantity.
RECOVER_MAX_NUMBER = 199
# Consecutive chapters may skip (an unnumbered interlude), but not by much.
RECOVER_MAX_STEP = 6
# Fewer than this is not a contents list, it is a coincidence.
RECOVER_MIN_CHAPTERS = 4
# How many words of the following text to keep as the title.
RECOVER_TITLE_WORDS = 8
# Candidate density is a property of the stored text, not of this code: layout-heavy PDF prose and
# numbered lists can produce them by the hundred thousand. A real contents list is a few dozen, so
# past this the text is not a book with chapters and the scan gives up rather than eating memory.
RECOVER_MAX_CANDIDATES = 50_000

# A number that begins a heading: at the very start, after a sentence ends, or after an all-caps run
# (a part title — "PART I SILENT SPRING 1 The Madness Years" is one flattened line).
#
# The uppercase class is built from Unicode rather than written as ``A-Z``, and that is the whole
# reason this scan works on a Vietnamese book. ``Đ Ư Ơ Á Ạ Ế`` are capital letters that no ASCII
# range contains, so ``[A-Z]`` sees a chapter heading like "1 Đường Về Nhà" as ordinary prose and the
# book silently ends up with an invented outline instead of its own contents. Deriving the class from
# ``str.isupper`` costs one loop at import and is correct for every alphabet at once.
_UPPERCASE = "".join(chr(point) for point in range(0x20, 0x2C00) if chr(point).isupper())
_UPPER_CLASS = re.escape(_UPPERCASE)

_RECOVER_HEADING = re.compile(
    r"(?:^|(?<=[.!?\u2026])\s|(?<=[.!?\u2026][\"'\u201d\u2019)\]])\s|(?<=[" + _UPPER_CLASS + r"]{2})\s)"
    r"(\d{1,3})\s+([" + _UPPER_CLASS + r"\u201c\"'][^\n]{0,120})"
)
# Short words a title may contain without them ending it.
_TITLE_JOINERS = frozenset(
    "a an and as at but by for from in into of on or the to with over under after before"
    " between against through".split()
)
# A title that ends on one of these has run into the first sentence of the chapter.
_TITLE_TRAILERS = frozenset("the a an and but then it he she they we i there this that".split())


def _recovered_title(tail: str) -> str:
    """Take the heading words out of ``tail``, the text that follows a chapter number.

    The heading and the chapter's first sentence are one run of words with nothing between them, so
    the only signal left is capitalisation: keep words while they look like a title and stop at the
    first ordinary lower-case word, or at the first digits — a title rarely carries a number, but
    "China, 1967" is exactly how a chapter's opening line starts. It over-reads by a word or two on
    some chapters, which is why the UI never claims these are the publisher's own titles.
    """
    words = re.sub(r"\s+", " ", tail.strip()).split(" ")
    kept: list[str] = []
    for word in words[:RECOVER_TITLE_WORDS]:
        bare = word.strip("\u201c\u201d\"'()[]").rstrip(",;:.")
        if not bare or bare[0].isdigit():
            break
        if kept and bare[0].islower() and bare.lower() not in _TITLE_JOINERS:
            break
        kept.append(word.rstrip(",;:"))
    while kept and kept[-1].strip(".,;:").lower() in _TITLE_TRAILERS:
        kept.pop()
    return " ".join(kept).strip(" .,;:\u2014-")


def _drop_crammed(marks: list[dict]) -> list[dict]:
    """Drop marks packed far more tightly than the rest of the run.

    Back matter is where this earns its keep: four endnote markers in the last four blocks climb
    just like chapter numbers do and are indistinguishable one at a time, but a real chapter is
    never one block long when its neighbours are twenty-five.
    """
    if len(marks) < 3:
        return marks
    gaps = sorted(
        marks[i]["start_idx"] - marks[i - 1]["start_idx"] for i in range(1, len(marks))
    )
    floor = max(1, gaps[len(gaps) // 2] // 5)

    out = [marks[0]]
    for mark in marks[1:]:
        if mark["start_idx"] - out[-1]["start_idx"] >= floor:
            out.append(mark)
    return out



def recover_chapters(texts: list[str]) -> list[dict]:
    """Recover a table of contents from a book that was stored without one.

    Returns ``[{"title", "start_idx"}]``, or ``[]`` when the text carries no numbered headings —
    the caller falls back to :func:`outline`. Marks land on the block the heading sits in, which is
    where the chapter begins to within one block.
    """
    candidates: list[tuple[int, int, str]] = []  # (block idx, chapter number, title)
    for idx, text in enumerate(texts or []):
        for match in _RECOVER_HEADING.finditer(text or ""):
            number = int(match.group(1))
            if not 1 <= number <= RECOVER_MAX_NUMBER:
                continue
            title = _recovered_title(match.group(2))
            if title:
                candidates.append((idx, number, title))
        if len(candidates) > RECOVER_MAX_CANDIDATES:
            return []

    if len(candidates) < RECOVER_MIN_CHAPTERS:
        return []

    # Longest run whose block index and chapter number both strictly ascend, numbers stepping by no
    # more than RECOVER_MAX_STEP.
    #
    # The obvious "compare every pair" version is quadratic, and the number of candidates is a
    # property of the book's text rather than anything this code controls — a few tens of thousands
    # is reachable, and that is minutes of CPU inside a web request. Instead, note that a valid
    # predecessor must carry one of only RECOVER_MAX_STEP possible chapter numbers, so it is enough
    # to keep the best chain ending at each *number*. Candidates arrive in block order and the table
    # is merged only at block boundaries, which is what enforces "strictly earlier block".
    best_len = [1] * len(candidates)
    previous = [-1] * len(candidates)
    best_by_number: dict[int, tuple[int, int]] = {}  # number -> (chain length, candidate index)

    start = 0
    while start < len(candidates):
        stop = start
        while stop < len(candidates) and candidates[stop][0] == candidates[start][0]:
            stop += 1

        for i in range(start, stop):
            number_i = candidates[i][1]
            for step in range(1, RECOVER_MAX_STEP + 1):
                found = best_by_number.get(number_i - step)
                if found and found[0] + 1 > best_len[i]:
                    best_len[i], previous[i] = found[0] + 1, found[1]

        for i in range(start, stop):
            number_i = candidates[i][1]
            found = best_by_number.get(number_i)
            if not found or best_len[i] > found[0]:
                best_by_number[number_i] = (best_len[i], i)

        start = stop

    end = max(range(len(candidates)), key=lambda i: best_len[i])
    if best_len[end] < RECOVER_MIN_CHAPTERS:
        return []

    chain: list[int] = []
    while end != -1:
        chain.append(end)
        end = previous[end]
    chain.reverse()

    marks = _drop_crammed(
        [
            {"title": candidates[i][2], "start_idx": candidates[i][0], "number": candidates[i][1]}
            for i in chain
        ]
    )
    # Pruning back matter can take the run below the floor, and a two-entry "Contents" is worse than
    # the honest generated outline the caller falls back to.
    return marks if len(marks) >= RECOVER_MIN_CHAPTERS else []

