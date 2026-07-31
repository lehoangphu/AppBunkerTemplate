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
