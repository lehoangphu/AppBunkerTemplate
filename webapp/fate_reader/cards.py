"""Progressive-disclosure **cards** — the projection a normal reader actually sees.

One major idea = one card, and every card has exactly three disclosure levels:

===========  ==========================================================================
Level 1      title, headline, 2–4 sentences, one strength, one watch-out, one CTA
Level 2      the deep reading — Luận giải, Mặt thuận, Điểm cần lưu ý, Trong thực tế,
             Nói gọn, and the compact Bát Tự cross-check
Level 3      the technical basis — palaces, stars, brightness, Tứ Hóa, Tuần/Triệt,
             patterns, Bát Tự mechanics. Fetched, never shipped with the overview.
===========  ==========================================================================

Why this module exists at all
============================

:mod:`fate_reader.user_reading` already built a three-level *model*. What it did not have was a
**level-1 face with a budget**. Every card carried its whole level-2 body — four kinds of block,
each as long as the policy had approved — and the client rendered all of it the moment the card
opened. The result reads as a report: technical calculation, prose, methodology, more calculation,
straight down a phone screen. The fix is not to write shorter content, which would change what the
product says; it is to **select** what the collapsed face shows and hold everything else one tap
away.

So the two rules this module is built on:

* **It selects; it never writes.** Every string leaving here is a sentence that already existed in an
  approved block, unmodified. There is no summariser, no truncation mid-sentence and no rewording —
  a collapsed card that paraphrased its own deep reading would be a second interpretation layer
  hiding inside a presentation layer, and :mod:`user_reading`'s docstring is emphatic about why that
  is not allowed.
* **The budget is enforced by dropping whole sentences from the end**, never by shrinking type or
  by cutting one in half. "Show less" is the instruction; "fit more" is the failure mode it replaces.

What may not appear on a collapsed face
=======================================

Two filters, and both are about the same thing — the collapsed card speaks about the reader:

* :func:`user_copy.is_user_facing` keeps engine methodology out. It is the same classifier the level
  1–2 lint runs, so a sentence that would fail the lint can never be *selected* in the first place;
  the guarantee is structural rather than tested after the fact.
* :data:`REPORT_LANGUAGE` keeps the *navigational* sentences out — the pointer that promises where
  the detail went, the central fact-only notice, and anything naming a ruleset or a version. Each
  of those is honest and each has a home; none of them is what a reader opened a card to read.
"""

from __future__ import annotations

import re

from . import user_copy

#: §26 — the visible size of a collapsed card. Counted over every string the card renders at level 1
#: (headline + short reading + strength + watch-out), because that is what a thumb has to scroll
#: past, not what any one block contains.
COLLAPSED_MAX_WORDS = 220

#: What the collapsed face aims for. Sentences are dropped from the end of the short reading until
#: the card fits, so this is a target rather than a limit — a single approved sentence longer than
#: this is kept whole and reported, never cut.
#:
#: It sits far below :data:`COLLAPSED_MAX_WORDS` because the two numbers answer different questions.
#: 220 is the policy ceiling §26 states; this is what actually **fits a phone**. Measured on a
#: 390×844 viewport, a 122-word collapsed card rendered 784px tall — most of a screen for one card,
#: which is exactly what §32 forbids. At this budget the same card is roughly half a screen, so a
#: reader always meets the next card without scrolling twice.
COLLAPSED_TARGET_WORDS = 95

#: §4/§31 — "approximately 2–4 sentences", and "no more than ~4 sentences before the first CTA".
#: The headline is one of those four, so the short reading gets three. Strength and watch-out are
#: not counted here: they are labelled one-line rows, read as a glance rather than as prose, and
#: §16 asks for exactly that visual difference.
SHORT_READING_MAX_SENTENCES = 2

#: §26 — one strength, one watch-out. The rest live at level 2, where a reader asked for them.
COLLAPSED_STRENGTHS = 1
COLLAPSED_WATCHOUTS = 1

#: Reported, not enforced. A headline is one **approved** sentence, so an over-long one is a
#: property of the content the task explicitly froze (§1), not something presentation may fix by
#: cutting it. Measuring it is how that stays visible instead of becoming invisible.
HEADLINE_TARGET_CHARS = 140

CTA_DEEP = "Xem luận giải chi tiết"
CTA_TECHNICAL = "Xem cơ sở Tử Vi"
LABEL_STRENGTH = "Điểm mạnh"
LABEL_WATCHOUT = "Cần lưu ý"

#: §25 — report language. These sentences are not wrong and are not deleted; they are simply not
#: what a collapsed card is for. Each still renders in its own place: the pointer and the method
#: notes at level 3, the central notice once at the top of the reading, the ruleset rows on the
#: method sheet.
REPORT_LANGUAGE: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE | re.UNICODE)
    for pattern in (
        r"dữ kiện",
        r"đã duyệt",
        r"bộ quy tắc",
        r"quy tắc có nguồn",
        r"phiên bản",
        r"\bruleset\b",
        r"\bclaim\b",
        r"\blayer\b",
        r"\bsource\b",
        r"\bcanonical\b",
        r"phần này đọc",
        r"được trình bày trong phần",
        r"chế độ kiểm tra",
    )
)


def is_card_language(text: str) -> bool:
    """May this sentence stand on a **collapsed** card?

    Stricter than :func:`user_copy.is_user_facing` on purpose: that one asks "is this about the
    engine?", which is a question about honesty. This one asks "is this about the reader?", which is
    a question about what a card is for, and a sentence can pass the first and fail the second.
    """
    norm = " ".join((text or "").split())
    if not norm:
        return False
    if not user_copy.is_user_facing(norm):
        return False
    return not any(pattern.search(norm) for pattern in REPORT_LANGUAGE)


def _words(text: str) -> int:
    return len((text or "").split())


def _key(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def _pick_sentences(sources, *, said: set[str], limit: int) -> list[str]:
    """Whole approved sentences, in source order, filtered and deduplicated. Never rewritten."""
    out: list[str] = []
    for block in sources or ():
        for sentence in user_copy.sentences(block):
            if len(out) >= limit:
                return out
            clean = " ".join(sentence.split())
            key = _key(clean)
            if not key or key in said:
                continue
            if not is_card_language(clean):
                continue
            said.add(key)
            out.append(clean)
    return out


def _first(items, *, said: set[str]) -> str:
    for item in items or ():
        clean = " ".join((item or "").split())
        key = _key(clean)
        if not key or key in said or not is_card_language(clean):
            continue
        said.add(key)
        return clean
    return ""


def collapse(*, headline_sources, reading_sources, strengths=(), watchouts=(),
             cta: str = CTA_DEEP) -> dict:
    """Build one card's **level 1** face.

    ``headline_sources`` and ``reading_sources`` are lists of approved blocks, in preference order.
    Everything returned is a verbatim sentence from one of them.
    """
    said: set[str] = set()

    headline = ""
    for candidate in headline_sources or ():
        picked = _pick_sentences([candidate], said=said, limit=1)
        if picked:
            headline = picked[0]
            break

    short = _pick_sentences(reading_sources, said=said, limit=SHORT_READING_MAX_SENTENCES)
    strength = _first(strengths, said=said) if COLLAPSED_STRENGTHS else ""
    watchout = _first(watchouts, said=said) if COLLAPSED_WATCHOUTS else ""

    # §26 — "do not fill the card because more approved content exists". Whole sentences leave from
    # the end of the short reading until the visible card fits; the headline, the strength and the
    # watch-out are never dropped, because those three *are* the card.
    fixed = _words(headline) + _words(strength) + _words(watchout)
    while len(short) > 1 and fixed + sum(_words(s) for s in short) > COLLAPSED_TARGET_WORDS:
        short.pop()

    visible = [t for t in [headline] + short + [strength, watchout] if t]
    return {
        "headline": headline,
        "shortReading": short,
        "strengthLabel": LABEL_STRENGTH if strength else "",
        "strength": strength,
        "watchoutLabel": LABEL_WATCHOUT if watchout else "",
        "watchout": watchout,
        "cta": cta,
        "words": sum(_words(t) for t in visible),
        "sentences": len(short) + (1 if headline else 0),
        "headlineChars": len(headline),
    }


def deep(*, luan_giai=(), mat_thuan=(), diem_can_luu_y=(), thuc_hanh=(), noi_gon=(),
         chieu_sau=(), chieu_sau_title: str = "",
         bazi=None, status_note: str = "", cta: str = CTA_TECHNICAL) -> dict:
    """Build one card's **level 2** body — the deep reading, whole.

    Nothing is subtracted here, and an earlier version of this function that subtracted the
    collapsed face is why: on a card whose approved reading is a single four-sentence paragraph, the
    collapsed face consumed all four and the *expanded* card had nothing left in it. A reader who
    taps "Xem luận giải chi tiết" and is shown less than they were already reading is being told the
    control is broken.

    Non-repetition is the client's job instead, and it is the easy half: expanding swaps the short
    reading for this block rather than stacking one on the other, so the same sentences are never on
    screen twice and level 2 is always the complete reading.
    """
    bazi = dict(bazi or {})

    def keep(items):
        out = []
        seen: set[str] = set()
        for item in items or ():
            clean = " ".join((item or "").split())
            if not clean or _key(clean) in seen:
                continue
            seen.add(_key(clean))
            out.append(clean)
        return out

    return {
        "luanGiaiTitle": "Luận giải sâu",
        "luanGiai": keep(luan_giai),
        # The synthesis behind the thesis — why the tendency arises, what interacts with what, which
        # two valid pulls disagree, when each side shows, and how the same structure matures.
        #
        # A **separate block**, not more paragraphs in ``luanGiai``, and the separation is load
        # bearing in two directions. The reading's own guard (checks 23/25) says an axis thesis is at
        # most two paragraphs, precisely so integration can never decay back into one paragraph per
        # factor; appending the deep pass there would have forced that guard to be relaxed to a
        # number large enough to let the old failure back in. And the two blocks answer different
        # questions — "what does this say" and "why does it say it" — so a reader can stop after the
        # first without having been given a truncated version of the second.
        # ``chieu_sau_title`` overrides it for the one card whose second block is not a mechanism:
        # 1.4's is the list of local configurations that sit *under* its synthesis, and printing
        # "Cơ chế, tương tác và mâu thuẫn" over a run of thế giáp told the reader they were about to
        # read an explanation and then handed them an inventory. A heading that describes the block
        # below it is not decoration — it is the only thing that says which of the two they are in.
        "chieuSauTitle": chieu_sau_title or "Cơ chế, tương tác và mâu thuẫn",
        "chieuSau": keep(chieu_sau),
        "matThuanTitle": "Mặt thuận",
        "matThuan": keep(mat_thuan),
        "diemCanLuuYTitle": "Điểm cần lưu ý",
        "diemCanLuuY": keep(diem_can_luu_y),
        "thucHanhTitle": "Trong thực tế",
        "thucHanh": keep(thuc_hanh),
        "noiGonTitle": "Nói gọn",
        "noiGon": keep(noi_gon),
        "bazi": {
            "title": "Đối chiếu Bát Tự",
            "note": bazi.get("note", ""),
            "lines": list(bazi.get("lines", []) or []),
            "moreLabel": "Xem Bát Tự chi tiết",
        },
        "statusNote": status_note,
        "cta": cta,
    }


def sections(blocks, *, cta: str = CTA_TECHNICAL, status_note: str = "", **flat) -> dict:
    """A card body that is an **ordered list of titled sections**, plus the flat legacy view.

    :func:`deep` answers "here are the six blocks every card has". That is right for a card whose
    body is one reading, and wrong for the palace drill-down, whose whole point is that its sentences
    do *different jobs* and must be labelled with which — a fixed six-block shape can only render
    those as one undifferentiated "Cơ chế, tương tác và mâu thuẫn".

    So ``blocks`` is the render order and the finer headings, and ``flat`` still populates the
    original keys. Both are kept deliberately: the legacy keys are what ``user_reading``'s PDF, the
    review packages and the layout audit read (``luanGiai`` in particular is the audit's definition
    of "primary interpretation content"), and quietly emptying them would not fix those readers, it
    would make them silently report a palace as having no content. Nothing is shown twice — the page
    and the PDF render ``blocks`` when it is present and ignore the flat keys.
    """
    body = deep(cta=cta, status_note=status_note, **flat)
    body["blocks"] = [b if isinstance(b, dict) else b.to_dict() for b in (blocks or ())]
    return body


def block_titles(*extra: str) -> tuple[str, ...]:
    """Every heading a card body can print. Not a reading — a label.

    Published because the "no invented prose" audits have to tell a *heading* from a *sentence*, and
    the way they used to was a word count: anything of five words or fewer was assumed to be a label.
    That is a guess dressed as a rule, and it failed the first time a heading needed six words
    ("Các cấu trúc đáng chú ý khác") — reporting a label from this module as prose the presentation
    layer had invented, which is both wrong and exactly backwards, since a title that has to be short
    enough to slip past a check is a title chosen by the check rather than by what it labels.

    ``extra`` takes the per-card overrides a caller passed to :func:`deep`, so a heading is declared
    where it is written rather than copied into the audit.
    """
    from . import palace_mechanism  # noqa: PLC0415 — only the audit path needs it

    fixed = ("Luận giải sâu", "Cơ chế, tương tác và mâu thuẫn", "Mặt thuận", "Điểm cần lưu ý",
             "Trong thực tế", "Nói gọn", "Đối chiếu Bát Tự", "Xem Bát Tự chi tiết")
    return tuple(dict.fromkeys(fixed + palace_mechanism.BLOCK_TITLES + tuple(t for t in extra if t)))


def metrics(card: dict) -> dict:
    """What §31/§35 measure on one card. Read by the check suite and by the report package."""
    collapsed = card.get("collapsed") or {}
    body = card.get("deep") or {}
    return {
        "id": card.get("id", ""),
        "title": card.get("title", ""),
        "collapsedWords": int(collapsed.get("words", 0)),
        "collapsedSentences": int(collapsed.get("sentences", 0)),
        "headlineChars": int(collapsed.get("headlineChars", 0)),
        "hasStrength": bool(collapsed.get("strength")),
        "hasWatchout": bool(collapsed.get("watchout")),
        "deepParagraphs": len(body.get("luanGiai", []) or []),
        "deepWords": sum(_words(t) for t in (body.get("luanGiai", []) or [])),
        "evidenceAvailable": bool((card.get("evidence") or {}).get("available")),
        "withinPolicy": int(collapsed.get("words", 0)) <= COLLAPSED_MAX_WORDS,
    }


def collapsed_text(card: dict) -> list[str]:
    """Every string a collapsed card renders. What the "no ids / no methodology" audit reads."""
    collapsed = card.get("collapsed") or {}
    out = [card.get("title", ""), card.get("eyebrow", ""), collapsed.get("headline", ""),
           collapsed.get("strength", ""), collapsed.get("watchout", "")]
    out.extend(collapsed.get("shortReading", []) or [])
    return [t for t in out if t]
