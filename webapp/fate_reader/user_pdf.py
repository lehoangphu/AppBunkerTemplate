"""The exported PDF, composed from **the reading the reader is looking at**.

Why this module exists
======================

The export used to be composed somewhere else entirely. ``/api/export-pdf`` asked
:func:`fate_reader.authority.build_authoritative_report` for the technical report — Sections 1–8,
``INPUT_AND_STRUCTURE`` through ``ANNUAL`` — and drew that, while the page in front of the reader
renders :mod:`fate_reader.user_reading`: seven card sections, each card a headline, a strength, a
watch-out and a deep reading. Both documents are built from the same chart and the same claims, so
nothing was *wrong* in the sense of being untrue; they were simply **two different documents**, and
the one you could download was not the one you had just read. A reader who exported their reading
got a report they had never seen, with different headings in a different order, and could not find
the paragraph they wanted to keep.

That is the defect this module removes, and the rule it exists to enforce is a single sentence:

    **What the page renders is what the file contains — same content, same order, same structure.**

So this module is deliberately dull. It reads :meth:`fate_reader.user_reading.UserReading.user_payload`
— the exact object the browser is handed — and walks it in the order
``fate_reader_user.js`` paints it:

======================================  ================================================
``renderIdentity`` + ``#fru-ov-takeaway``  identity facts, the "now" chips, the opening line
``renderFeed`` → ``renderFeedSection``     each section title, then its cards by ``cardIds``
``renderCard``                             eyebrow → title → rows → headline → signals → deep
``#fru-ov-status``                         the closing status line under the feed
``renderMethodSheet``                      Phương pháp & nguồn, the sheet behind ⓘ
======================================  ================================================

Three consequences of "the same, not similar" that are easy to get wrong
=======================================================================

**A card is exported open.** On screen a card arrives collapsed and swaps its short reading for the
deep one when the reader taps; the two are alternatives, never both — ``.fru-rc[data-level="2"]``
hides ``.fru-rc-short`` and ``.fru-rc-signals`` outright. A file has no tap, so every card is written
in its *opened* state: headline, then the deep body. The short reading and the two signal rows are
written only for a card that has no deep body to swap to. Writing both would put the same sentences
on the page twice — the strength *is* the first line of Mặt thuận — which is precisely what
``cards.deep``'s docstring says the client must not do.

**Nothing is added that the page does not show.** ``overview.paragraphs`` is in the payload and is
rendered nowhere, so it is not exported; the level-3 evidence panels are a separate request the file
cannot make, so they are not invented here. A PDF that is a superset of the page fails this module's
rule in the same way a subset does — the reader asked for *what they saw*.

**Prose stays prose.** The page renders Luận giải as paragraphs and Mặt thuận / Điểm cần lưu ý /
Trong thực tế / Nói gọn as lists, so the rows carry :data:`fate_reader.pdf.PARAGRAPH` and plain
bullets respectively, and Nói gọn opens the tinted panel it is drawn in on screen. Structure is half
of "the same document"; a reading whose every line is a bullet is not the reading that was read.

The same rule under ``READING_STRUCTURE_V2``
============================================

V2 made the rule harder to keep rather than changing it. Its page ships level 1 only and fetches
every deep reading, palace, Bát Tự dive, đại vận and technical basis on demand, so "what the page
renders" is now a *moving* set — and the second half of the owner's instruction is about exactly
that: **what has not been loaded onto the screen is not exported.** :func:`build_document_v2` takes
the overview payload plus the nodes the reader actually has open and writes only those, with each
opened card swapping its collapsed face for its deep reading precisely as the page does. See the
comment block above :data:`KIND_PALACE` for why the browser sends ids and never content.
"""

from __future__ import annotations

from . import pdf

#: Row prefixes, re-exported so a caller never has to know the marker characters themselves.
HEADING = pdf.HEADING
SUBHEADING = pdf.SUBHEADING
LEAD = pdf.LEAD
PARAGRAPH = pdf.PARAGRAPH
PANEL = pdf.PANEL
PANEL_HEAD = pdf.PANEL_HEAD
PANEL_LINE = pdf.PANEL_LINE
PANEL_ITEM = pdf.PANEL_ITEM

#: The identity block's own heading. The page labels it with a screen-reader-only ``<h2>`` ("Thông
#: tin lá số") because the facts sit directly under the visible header; a file has no header, so the
#: same words become the visible band. It is the page's own string, not a new one.
IDENTITY_TITLE = "Thông tin lá số"

#: Prefixes the page puts on the two "now" chips (``renderIdentity``).
CHIP_DECADE = "Đại vận hiện tại: "
CHIP_YEAR = "Năm đang xem: "

#: The sub-heading the ruleset stamp sits under, at the end of the method sheet.
STAMP_TITLE = "Bộ quy tắc đã dùng"


def _text(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def _rows(items, mark: str) -> list[str]:
    """``items`` as marked rows, blanks dropped. One helper because every block is this shape."""
    out = []
    for item in items or ():
        clean = _text(item)
        if clean:
            out.append(mark + clean)
    return out


def _labelled(items) -> list[str]:
    """A ``label / value`` table (identity facts, chart-information rows, method rows) as bullets.

    The page draws these as a ``<dl>`` grid. A file has no two-column grid worth building for four
    rows, so the pair is joined with a colon — which is what the grid reads as anyway.
    """
    out = []
    for item in items or ():
        if not isinstance(item, dict):
            continue
        label, value = _text(item.get("label")), _text(item.get("value"))
        if not value:
            continue
        out.append(f"{label}: {value}" if label else value)
    return out


def _signal(label: str, value: str) -> list[str]:
    """One of the two labelled signal rows — Điểm mạnh, Cần lưu ý.

    Label and text are separate rows, as they are separate elements on screen. The label is a
    sub-heading rather than an inline prefix so that a strength and a watch-out are still telling
    apart at a glance, which ``fate_reader_user.css`` says is most of their value.
    """
    value = _text(value)
    if not value:
        return []
    rows = []
    label = _text(label)
    if label:
        rows.append(SUBHEADING + label)
    rows.append(PARAGRAPH + value)
    return rows


def _panel(title: str, items) -> list[str]:
    """Nói gọn — the tinted closing box, in the tinted closing box.

    ``.fru-noigon`` is an accent-soft panel with an accent left rule, and :mod:`fate_reader.pdf`
    already draws exactly that shape for the ``◆`` row. Rendering it as one more list would say it
    adds to the card, when what it does is restate it.
    """
    items = [_text(i) for i in (items or ())]
    items = [i for i in items if i]
    if not items:
        return []
    return [PANEL + (_text(title) or "Nói gọn")] + [PANEL_ITEM + i for i in items]


def _deep_rows(deep: dict, *, gioi_han: bool = True) -> list[str]:
    """A ``cards.deep`` body as rows, block for block in the order the page paints it.

    Shared by the V1 card writer and the V2 node writer, because both pages render the same object
    with the same renderer shape — ``renderCard``'s deep half and ``renderDeepBody``. One writer
    means a block that is prose on one page cannot become a bullet list in the other's file.

    ``gioi_han`` is the one genuine difference and it is not cosmetic: ``fate_reader_user.js``
    renders ``gioiHan``, ``fate_reader_v2.js`` does not. Exporting it on V2 would put a block in the
    file that the reader never saw, which fails this module's rule in the same direction as dropping
    one.
    """
    deep = deep or {}
    rows: list[str] = []
    # A body that carries an ordered ``blocks`` list is written from that, exactly as
    # ``renderDeepBody`` draws it, and its flat keys are skipped. Writing both would put every
    # sentence in the file twice — and this module's whole rule is that the file shows what the
    # reader saw, neither more nor less.
    if deep.get("blocks"):
        for block in deep.get("blocks") or ():
            items = (block or {}).get("items") or []
            if not items:
                continue
            if block.get("title"):
                rows.append(SUBHEADING + _text(block.get("title")))
            rows.extend(_rows(items, PARAGRAPH if block.get("kind") != "list" else ""))
        if deep.get("statusNote"):
            rows.append(PARAGRAPH + _text(deep.get("statusNote")))
        return rows
    if deep.get("luanGiai"):
        rows.append(SUBHEADING + _text(deep.get("luanGiaiTitle")))
        rows.extend(_rows(deep.get("luanGiai"), PARAGRAPH))
    if deep.get("chieuSau"):
        rows.append(SUBHEADING + _text(deep.get("chieuSauTitle")))
        rows.extend(_rows(deep.get("chieuSau"), PARAGRAPH))
    for title_key, body_key in (("matThuanTitle", "matThuan"),
                                ("diemCanLuuYTitle", "diemCanLuuY"),
                                ("thucHanhTitle", "thucHanh")):
        if deep.get(body_key):
            rows.append(SUBHEADING + _text(deep.get(title_key)))
            rows.extend(_rows(deep.get(body_key), ""))
    rows.extend(_panel(deep.get("noiGonTitle"), deep.get("noiGon")))
    if gioi_han and deep.get("gioiHan"):
        rows.append(SUBHEADING + _text(deep.get("gioiHanTitle")))
        rows.extend(_rows(deep.get("gioiHan"), ""))

    bazi = deep.get("bazi") or {}
    if bazi.get("note") or bazi.get("lines"):
        rows.append(SUBHEADING + _text(bazi.get("title")))
        if bazi.get("note"):
            rows.append(PARAGRAPH + _text(bazi.get("note")))
        rows.extend(_rows(bazi.get("lines"), ""))

    if deep.get("statusNote"):
        rows.append(PARAGRAPH + _text(deep.get("statusNote")))
    return rows


def _card_rows(card: dict, *, section_title: str = "") -> list[str]:
    """One card, in the order ``renderCard`` builds it, in its opened state."""
    card = card or {}
    rows: list[str] = []

    eyebrow = _text(card.get("eyebrow"))
    # The eyebrow tells a scrolling reader which section they are in. Under a printed section band
    # it is the band repeated, so it is written only when it says something the band does not.
    if eyebrow and eyebrow != _text(section_title):
        rows.append(SUBHEADING + eyebrow)

    title = _text(card.get("title"))
    badge = _text(card.get("badge"))
    if title:
        rows.append(HEADING + (f"{title} · {badge}" if badge else title))

    # The chart-information card is a table of facts with no levels at all (``renderCard`` returns
    # early on it), so it ends here exactly as it does on the page.
    if card.get("rows"):
        rows.extend(_labelled(card.get("rows")))
        return rows

    collapsed = card.get("collapsed") or {}
    deep = card.get("deep") or {}
    has_deep = any(deep.get(key) for key in
                   ("luanGiai", "chieuSau", "matThuan", "diemCanLuuY", "thucHanh", "noiGon",
                    "gioiHan")) \
        or bool((deep.get("bazi") or {}).get("note")) \
        or bool((deep.get("bazi") or {}).get("lines"))

    headline = _text(collapsed.get("headline"))
    if headline:
        rows.append(LEAD + headline)

    # Level 1's short reading and its two signal rows are what the page shows *instead of* the deep
    # body — ``.fru-rc[data-level="2"]`` hides both — so they are written only when there is no deep
    # body to open. Writing them anyway is not a harmless extra: the strength is the first item of
    # Mặt thuận and the watch-out the first of Điểm cần lưu ý, so the card would state each of them
    # twice under two different labels, which reads as the reading repeating itself.
    if not has_deep:
        rows.extend(_rows(collapsed.get("shortReading"), PARAGRAPH))
        rows.extend(_signal(collapsed.get("strengthLabel"), collapsed.get("strength")))
        rows.extend(_signal(collapsed.get("watchoutLabel"), collapsed.get("watchout")))
        return rows

    # The deep body, block for block in ``renderCard``'s order. Luận giải is prose; the other three
    # are lists on the page and stay lists here.
    rows.extend(_deep_rows(deep))
    return rows


def _timeline_rows(timeline: dict) -> list[str]:
    """The đại vận strip that opens the Vận section — a row of buttons on screen, a line here."""
    timeline = timeline or {}
    entries = []
    for entry in timeline.get("entries") or ():
        if not isinstance(entry, dict):
            continue
        label = " · ".join(p for p in (_text(entry.get("ageLabel")),
                                       _text(entry.get("yearLabel"))) if p)
        mark = _text(entry.get("currentMark"))
        if label:
            entries.append(f"{label} ({mark})" if mark else label)
    if not entries:
        return []
    rows = []
    title = _text(timeline.get("title"))
    if title:
        rows.append(SUBHEADING + title)
    rows.append(PARAGRAPH + " — ".join(entries))
    return rows


def _identity_section(payload: dict) -> dict:
    """The header block: the facts grid, the two "now" chips, then the opening line."""
    identity = payload.get("identity") or {}
    overview = payload.get("overview") or {}
    lines = _labelled(identity.get("facts"))
    if _text(identity.get("currentDecadeLabel")):
        lines.append(CHIP_DECADE + _text(identity.get("currentDecadeLabel")))
    if _text(identity.get("viewingYearLabel")):
        lines.append(CHIP_YEAR + _text(identity.get("viewingYearLabel")))
    if _text(overview.get("takeaway")):
        lines.append(PARAGRAPH + _text(overview.get("takeaway")))
    return {"title": IDENTITY_TITLE, "lines": lines}


def _method_section(payload: dict) -> dict:
    """Phương pháp & nguồn — the sheet behind ⓘ, in the order ``renderMethodSheet`` builds it.

    The ruleset stamp lands here rather than on the cover. It is the one thing in this document that
    the page does not render verbatim, and it stays for the reason :mod:`fate_reader.pdf` gives: an
    exported reading is the artefact people argue over months later, and a grade can only be defended
    if the file says which tables produced it. Putting it under the method heading is what makes it
    honest rather than intrusive — that is exactly where the page keeps ruleset ids, and it is no
    longer the first two hundred words a reader meets.
    """
    method = payload.get("methodologyAccess") or {}
    lines: list[str] = []
    if _text(method.get("lede")):
        lines.append(PARAGRAPH + _text(method.get("lede")))
    lines.extend(_labelled(method.get("rows")))
    lines.extend(_rows(method.get("notes"), ""))
    bazi = payload.get("baziAccess") or {}
    if _text(bazi.get("note")):
        lines.append(SUBHEADING + _text(bazi.get("title")))
        if _text(bazi.get("lede")):
            lines.append(PARAGRAPH + _text(bazi.get("lede")))
        lines.append(PARAGRAPH + _text(bazi.get("note")))
    try:
        stamp = pdf.ruleset_stamp()
    except Exception:  # noqa: BLE001 — provenance must never cost the reader their reading
        stamp = ""
    if stamp:
        lines.append(SUBHEADING + STAMP_TITLE)
        lines.extend(PARAGRAPH + _text(part) for part in stamp.split("\n") if _text(part))
    return {"title": _text(method.get("title")) or "Phương pháp & nguồn", "lines": lines}


def subtitle(payload: dict) -> str:
    """The page's own sub-header — ``genderLabel · birthLine · hourLine`` (``renderIdentity``)."""
    identity = (payload or {}).get("identity") or {}
    return " · ".join(p for p in (_text(identity.get("genderLabel")),
                                  _text(identity.get("birthLine")),
                                  _text(identity.get("hourLine"))) if p)


def sections(payload: dict) -> list[dict]:
    """Every ``{title, lines}`` block the page shows, in the order it shows them."""
    payload = payload or {}
    cards_by_id: dict[str, dict] = {}
    for card in (payload.get("primaryTopicCards") or []):
        cards_by_id[card.get("id")] = card
    for card in (payload.get("secondaryTopics") or []):
        cards_by_id[card.get("id")] = card
    feed = payload.get("feed") or {}
    for card in (feed.get("cards") or []):
        cards_by_id[card.get("id")] = card

    out = [_identity_section(payload)]

    for section in feed.get("sections") or []:
        title = _text(section.get("title"))
        lines: list[str] = []
        # §23 — the timeline stays, and it opens the section exactly as ``renderFeedSection`` does.
        if section.get("id") == "periods":
            lines.extend(_timeline_rows(payload.get("decadeTimeline")))
        for card_id in section.get("cardIds") or []:
            card = cards_by_id.get(card_id)
            if card:
                lines.extend(_card_rows(card, section_title=title))
        if lines:
            out.append({"title": title, "lines": lines})

    # The closing status line, under the feed, where ``#fru-ov-status`` puts it. No band, because it
    # has no heading on the page either.
    status = _text((payload.get("overview") or {}).get("statusNote"))
    if status:
        out.append({"title": "", "lines": [PARAGRAPH + status]})

    method = _method_section(payload)
    if method["lines"]:
        out.append(method)

    return [section for section in out if section["lines"]]


def build_document(payload: dict, base: dict | None = None) -> dict:
    """The body for :func:`fate_reader.pdf.build`, from the reading the browser was handed.

    ``base`` is the request's presentation envelope — the reader's own note, the chart image, the
    caption. Its ``sections`` are replaced rather than merged, for the same reason
    ``_render_report_pdf`` discards posted rows: the document's *contents* are the server's answer,
    and a browser that could add rows to it could put anything in a confidential file.
    """
    document = dict(base or {})
    document.pop("sections", None)
    document["title"] = _text(document.get("title")) or _text(
        (payload.get("identity") or {}).get("title")) or "Lá số của bạn"
    document["subtitle"] = subtitle(payload) or _text(document.get("subtitle"))
    document["sections"] = sections(payload)
    # The cover is the reading, not the ruleset. The stamp is carried at the end instead, under the
    # method heading — see :func:`_method_section`.
    document["stamp"] = False
    return document


# --- READING_STRUCTURE_V2 ---------------------------------------------------------------------------
#
# V2 is the same rule under a structure that makes it harder to keep: the page no longer *has* the
# whole reading. ``/api/user-reading/v2`` ships level 1 only — Khối 0, six collapsed Part 1 cards,
# five collapsed axes, the timeline — and every deep reading, palace drill-down, Bát Tự dive, đại vận
# and technical basis is a separate request made only when the reader taps for it.
#
# So "the file is the page" acquires a second half, and it is the half the owner asked for: **a node
# the reader never opened is not on their screen, and must not be in their file.** Exporting the
# whole reading would be as wrong as exporting the technical report was — it would hand back a
# document they had never seen, just a longer one.
#
# The browser therefore tells the server *which* nodes are open, and nothing else. It sends ids; the
# server rebuilds the reading from ``chartData`` and composes the text itself, so the rule that made
# ``_render_report_pdf`` discard posted rows still holds — a browser that could post content could
# put anything in a confidential file. An id that does not resolve is skipped in silence rather than
# failing the export: a stale id is the reader's page being slightly ahead of ours, not an error
# worth taking their document away for.

#: Node kinds, spelled here rather than imported from :mod:`fate_reader.reading_v2`, so composing a
#: document never drags the whole reading engine into a module that only formats one.
KIND_PALACE = "palace"
KIND_BAZI = "bazi"
KIND_PERIOD_CARD = "period-card"

#: Khối 0's three sub-blocks are numbered on screen (0.1, 0.2, 0.3) and the file keeps the numbers:
#: they are how a reader refers to a part of their own chart.
KHOI_0_TITLE = "Thông tin lá số"


def _numbered(number, title) -> str:
    """``0.1 Dữ liệu sinh`` — the page prints the number beside the title, so the file does too."""
    return " ".join(p for p in (_text(number), _text(title)) if p)


def _number_key(number) -> tuple[int, ...]:
    """``"3.1.10"`` → ``(3, 1, 10)``, so section numbers sort as numbers rather than as strings.

    Sorting the strings would put ``3.1.10`` between ``3.1.1`` and ``3.1.2``, which for §34's
    chronological đại vận ordering means the tenth decade lands in the reader's twenties. A segment
    that is not a number sorts last within its level rather than raising: a malformed number is a
    presentation fault, and losing the whole export over one is worse than one card out of place.
    """
    out: list[int] = []
    for part in _text(number).split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(10 ** 6)
    return tuple(out)


def _khoi_0_section(khoi0: dict) -> dict:
    """Khối 0 as ``renderKhoi0`` paints it: birth facts, the structure rows, the twelve palaces.

    The palace board lives inside a ``<details>`` on screen. It is written here anyway, because it
    arrives with the overview and is on the page — the disclosure is a way of folding content the
    reader already has, not a request they have not made. Only a *lazily fetched* node is absent
    from a file when it is absent from the screen.

    0.3 is written from ``chart.board`` when the payload carries one, because that is what the page
    now draws: the đại vận age, the ``ĐV.``/vòng/``LN.`` strip and the thiên bàn are all on screen,
    and a file that showed the older flat list would be a different 0.3 from the page — the exact
    defect :mod:`fate_reader.user_pdf` exists to prevent, one section down. The flat list stays as
    the fallback so a payload built before the board still exports.
    """
    khoi0 = khoi0 or {}
    lines: list[str] = []

    birth = khoi0.get("birth") or {}
    if any(birth.get(k) for k in ("genderLabel", "birthLine", "hourLine", "viewingYearLabel")):
        lines.append(SUBHEADING + _numbered(birth.get("number"), birth.get("title")))
        lines.extend(_labelled([
            {"label": "Giới tính", "value": birth.get("genderLabel")},
            {"label": "Ngày sinh", "value": birth.get("birthLine")},
            {"label": "Giờ sinh", "value": birth.get("hourLine")},
            {"label": "Năm đang xem", "value": birth.get("viewingYearLabel")},
        ]))
        if _text(birth.get("confidenceNote")):
            lines.append(PARAGRAPH + _text(birth.get("confidenceNote")))

    configuration = khoi0.get("configuration") or {}
    if configuration.get("steps"):
        lines.append(SUBHEADING + _numbered(configuration.get("number"), configuration.get("title")))
        if _text(configuration.get("summary")):
            lines.append(PARAGRAPH + _text(configuration.get("summary")))
        lines.extend(_labelled(configuration.get("steps")))

    structure = khoi0.get("structure") or {}
    if structure.get("rows"):
        lines.append(SUBHEADING + _numbered(structure.get("number"), structure.get("title")))
        lines.extend(_labelled(structure.get("rows")))

    chart = khoi0.get("chart") or {}
    board = chart.get("board") or {}
    if board.get("cells"):
        lines.append(SUBHEADING + _numbered(chart.get("number"), chart.get("title")))
        centre = board.get("centre") or {}
        if _text(centre.get("title")):
            lines.append(SUBHEADING + _text(centre.get("title")))
        lines.extend(_labelled(centre.get("rows")))
        lines.extend(_board_rows(board.get("cells")))
    elif chart.get("palaces"):
        lines.append(SUBHEADING + _numbered(chart.get("number"), chart.get("title")))
        for palace in chart.get("palaces") or ():
            if not isinstance(palace, dict):
                continue
            head = " ".join(p for p in (_text(palace.get("name")),
                                        _text(palace.get("can")),
                                        _text(palace.get("branch"))) if p)
            stars = ", ".join(_text(s) for s in
                              list(palace.get("mainStars") or []) + list(palace.get("supportStars")
                                                                         or []) if _text(s))
            lines.append(f"{head}: {stars}" if stars else head)

    return {"title": KHOI_0_TITLE, "lines": lines}


def _board_rows(cells) -> list[str]:
    """The lá số as text — one bullet per palace, in the order the board reads round the ring.

    A file has no 4×4 grid worth drawing, and faking one in a fixed-width column would be less
    legible than the sentence it replaces. What must not be lost is the *information* each cell
    carries, so every label on the board is written: can-chi, palace, đại vận age, its ordinal, the
    branch element, Thân, Triệt/Tuần, the chính tinh with their brightness, the rest of the stars,
    and the ``ĐV.`` / vòng Tràng Sinh / ``LN.`` strip.

    The stars are written as the **two columns the page draws** — cát then hung, each labelled —
    rather than as one run in kind order. A file that merged them would answer "is this a good
    palace?" differently from the screen, which is the one thing this module exists to prevent.
    """
    rows: list[str] = []
    for cell in cells or ():
        if not isinstance(cell, dict):
            continue
        head = [p for p in (_text(cell.get("canChi")), _text(cell.get("name"))) if p]
        if cell.get("isThan"):
            head.append("<THÂN>")
        if cell.get("startAge") not in (None, ""):
            head.append(f"· {cell['startAge']}")
        for key in ("ordinalLabel", "element"):
            if _text(cell.get(key)):
                head.append(f"· {_text(cell[key])}")
        for mark in cell.get("marks") or ():
            if _text(mark):
                head.append(f"· {_text(mark)}")
        rows.append(SUBHEADING + " ".join(head))

        main = []
        for star in cell.get("mainStars") or ():
            if not isinstance(star, dict) or not _text(star.get("name")):
                continue
            code = _text(star.get("brightCode"))
            main.append(f"{_text(star['name'])} ({code})" if code else _text(star["name"]))
        if main:
            rows.append(", ".join(main))
        elif cell.get("voChinhDieu"):
            borrowed = _text(cell.get("borrowedFrom"))
            rows.append(f"Vô chính diệu · mượn {borrowed}" if borrowed else "Vô chính diệu")

        # `goodStars`/`badStars` are what the board draws. The by-kind lists are the fallback for a
        # payload built before the columns existed, so an older saved reading still exports.
        columns = [("Cát", cell.get("goodStars")), ("Hung", cell.get("badStars"))]
        if not any(names for _, names in columns):
            columns = [("", [star for key in ("hoaStars", "supportStars", "cycleStars", "luuStars")
                             for star in (cell.get(key) or ())])]
        for label, stars in columns:
            names = [_text(star["name"]) for star in (stars or ())
                     if isinstance(star, dict) and _text(star.get("name"))]
            if names:
                rows.append(f"{label}: {', '.join(names)}" if label else ", ".join(names))

        strip = [_text(cell.get(k)) for k in ("daiVanLabel", "cycleLabel", "luuNienLabel")]
        strip = [s for s in strip if s]
        if strip:
            rows.append(" · ".join(strip))
    return rows


def _evidence_rows(payload: dict) -> list[str]:
    """One level-3 technical basis panel, as ``evidenceControl`` renders it.

    Level 3 is in the file only when the reader opened it. That is a change from V1, where the
    evidence panels were deliberately left out — there, they were a request the file could not make;
    here they are a request the reader has already made, and leaving them out would drop content
    from their screen.
    """
    payload = payload or {}
    rows: list[str] = []
    title = _text(payload.get("title")) or _text(payload.get("topicTitle"))
    if title:
        rows.append(SUBHEADING + title)
    if _text(payload.get("intro")):
        rows.append(PARAGRAPH + _text(payload.get("intro")))
    for group in payload.get("groups") or ():
        if not isinstance(group, dict):
            continue
        if _text(group.get("title")):
            rows.append(SUBHEADING + _text(group.get("title")))
        rows.extend(_rows(group.get("lines") or group.get("items"), ""))
    if payload.get("method"):
        rows.append(SUBHEADING + _text(payload.get("methodTitle")))
        rows.extend(_rows(payload.get("method"), ""))
    return rows


class _Open:
    """What the reader has open, and the only thing the browser is allowed to choose.

    ``nodes`` and ``evidence`` are resolved payloads keyed by id, already filtered to this reading —
    the caller looks each id up on the rebuilt reading, so an id the browser invented resolves to
    nothing and simply never arrives here.

    ``taken`` exists because the same node is reachable by more than one route: a Bát Tự node hangs
    under its axis *and* under the §9A directory, and a palace under whichever axis owns it. It is
    written once, where the page first shows it, so a reader who explored both ways gets one copy
    rather than a file that repeats itself.
    """

    def __init__(self, nodes: dict | None = None, evidence: dict | None = None):
        self.nodes = dict(nodes or {})
        self.evidence = dict(evidence or {})
        self.taken: set[str] = set()

    def take(self, node_id: str) -> dict | None:
        node_id = _text(node_id)
        if not node_id or node_id in self.taken:
            return None
        node = self.nodes.get(node_id)
        if node is None:
            return None
        self.taken.add(node_id)
        return node


def _node_rows(node: dict, open_state: _Open) -> list[str]:
    """One opened node, in the order ``renderNode`` paints it — children nested underneath it."""
    node = node or {}
    kind = _text(node.get("kind"))

    if kind == KIND_PERIOD_CARD:
        # §13 — a đại vận picked off the timeline arrives as a whole collapsed card in the slot.
        return _v2_card_rows(node.get("card") or {}, open_state)

    rows: list[str] = []
    if kind == KIND_PALACE:
        if _text(node.get("title")):
            rows.append(SUBHEADING + _text(node.get("title")))
        if _text(node.get("about")):
            rows.append(PARAGRAPH + _text(node.get("about")))
        rows.extend(_deep_rows(node.get("body"), gioi_han=False))
        # Both are already inside an ordered body — the tension under "Mâu thuẫn chính", the
        # conditions under "Cơ sở luận giải" — and ``renderPalaceNode`` stops drawing them for
        # exactly that reason. Writing them here anyway would put in the file a heading the reader
        # never saw, holding lines they had already read.
        ordered = bool(((node.get("body") or {}).get("blocks")))
        if not ordered and node.get("tensions"):
            rows.append(SUBHEADING + _text(node.get("tensionsTitle")))
            rows.extend(_rows(node.get("tensions"), ""))
        if not ordered:
            rows.extend(_rows(node.get("conditions"), ""))
        return rows

    if kind == KIND_BAZI:
        for block in node.get("blocks") or ():
            if not isinstance(block, dict):
                continue
            if _text(block.get("title")):
                rows.append(SUBHEADING + _text(block.get("title")))
            if _text(block.get("eyebrow")):
                rows.append(PARAGRAPH + _text(block.get("eyebrow")))
            rows.extend(_deep_rows(block.get("deep"), gioi_han=False))
        if node.get("comparisons"):
            rows.append(SUBHEADING + _text(node.get("comparisonTitle")))
            for row in node.get("comparisons") or ():
                if not isinstance(row, dict):
                    continue
                badge, explanation = _text(row.get("badge")), _text(row.get("explanation"))
                if badge or explanation:
                    rows.append(PARAGRAPH + " · ".join(p for p in (badge, explanation) if p))
                rows.extend(_rows(row.get("baziLines"), ""))
        if _text(node.get("note")):
            rows.append(PARAGRAPH + _text(node.get("note")))
        return rows

    # Every other node kind — an axis, an overview card's reading, a đại vận, the year.
    # The period's own argument and the year's place inside its đại vận come **before** the body,
    # exactly as the page renders them: the body is the natal evidence, these are what it is
    # evidence for, and a PDF that reversed them would be a different document from the screen.
    for title_key, body_key in (("projectionTitle", "projection"),
                                ("yearLayerTitle", "yearLayer")):
        if node.get(body_key):
            rows.append(SUBHEADING + _text(node.get(title_key)))
            rows.extend(_rows(node.get(body_key), ""))
    rows.extend(_deep_rows(node.get("body"), gioi_han=False))
    configuration = node.get("configuration") or {}
    if configuration.get("steps"):
        rows.append(SUBHEADING + _numbered(configuration.get("number"), configuration.get("title")))
        if _text(configuration.get("summary")):
            rows.append(PARAGRAPH + _text(configuration.get("summary")))
        rows.extend(_labelled(configuration.get("steps")))
    if _text(node.get("architectureContext")):
        rows.append(SUBHEADING + _text(node.get("architectureContextTitle")))
        rows.append(PARAGRAPH + _text(node.get("architectureContext")))
    for title_key, body_key in (("layersTitle", "layers"),
                                ("transitionTitle", "transition"),
                                ("tensionsTitle", "tensions"),
                                ("activatedTitle", "activated"),
                                ("evidenceTitle", "architecture")):
        if node.get(body_key):
            rows.append(SUBHEADING + _text(node.get(title_key)))
            rows.extend(_rows(node.get(body_key), ""))

    # The three onward routes. Each is a closed button on screen until it is tapped, so the label is
    # written only when the node behind it is open — a row saying "Chi tiết cung Mệnh" with nothing
    # under it would promise the file has a section it does not.
    for child in node.get("palaces") or ():
        if not isinstance(child, dict):
            continue
        opened = open_state.take(child.get("nodeId"))
        if opened is not None:
            rows.append(SUBHEADING + (_text(child.get("label")) or _text(child.get("title"))))
            if _text(child.get("role")):
                rows.append(PARAGRAPH + _text(child.get("role")))
            rows.extend(_node_rows(opened, open_state))

    bazi = node.get("bazi") or {}
    if bazi.get("available"):
        # The axis's Bát Tự conclusion is level 2 — it is drawn as soon as the axis is open, above
        # the CTA — so it travels with the axis, and only the dive behind the CTA is conditional.
        badge = _text(bazi.get("badge"))
        title = _text(bazi.get("title"))
        if title:
            rows.append(SUBHEADING + (f"{title} · {badge}" if badge else title))
        rows.extend(_rows(bazi.get("conclusion"), PARAGRAPH))
        opened = open_state.take(bazi.get("nodeId"))
        if opened is not None:
            rows.extend(_node_rows(opened, open_state))

    evidence = node.get("evidence") or {}
    if evidence.get("available"):
        for topic_id in evidence.get("topicIds") or ():
            payload = open_state.evidence.get(_text(topic_id))
            if payload:
                rows.extend(_evidence_rows(payload))
    return rows


def _v2_card_rows(card: dict, open_state: _Open) -> list[str]:
    """One V2 card, exactly as ``renderCard`` has it *at this moment*.

    The card is written open or closed to match the screen, and that is the whole feature. A card
    whose detail node has been fetched shows its deep reading **instead of** its collapsed face —
    ``face.hidden = true`` — so the file does the same; a card the reader left alone contributes its
    face and nothing more.
    """
    card = card or {}
    rows: list[str] = []

    eyebrow = " · ".join(p for p in (_text(card.get("number")), _text(card.get("eyebrow"))) if p)
    if eyebrow:
        rows.append(SUBHEADING + eyebrow)
    title, badge = _text(card.get("title")), _text(card.get("badge"))
    if title:
        rows.append(HEADING + (f"{title} · {badge}" if badge else title))

    detail = card.get("detail") or {}
    opened = open_state.take(detail.get("nodeId")) if detail.get("available") else None
    if opened is not None:
        rows.extend(_node_rows(opened, open_state))
        return rows

    collapsed = card.get("collapsed") or {}
    if _text(collapsed.get("headline")):
        rows.append(LEAD + _text(collapsed.get("headline")))
    rows.extend(_rows(collapsed.get("shortReading"), PARAGRAPH))
    rows.extend(_signal(collapsed.get("strengthLabel"), collapsed.get("strength")))
    rows.extend(_signal(collapsed.get("watchoutLabel"), collapsed.get("watchout")))
    return rows


def _v2_timeline_rows(timeline: dict) -> list[str]:
    """The đại vận track — a row of ticks on screen, one line here, same ages and years."""
    timeline = timeline or {}
    entries = []
    for entry in timeline.get("entries") or ():
        if not isinstance(entry, dict):
            continue
        label = " · ".join(p for p in (f"{_text(entry.get('ageLabel'))} tuổi"
                                       if _text(entry.get("ageLabel")) else "",
                                       _text(entry.get("yearLabel"))) if p)
        if not label:
            continue
        mark = _text(entry.get("currentMark")) if entry.get("isCurrent") else ""
        entries.append(f"{label} ({mark})" if mark else label)
    if not entries:
        return []
    rows = [SUBHEADING + _numbered(timeline.get("number"), timeline.get("title"))]
    if _text(timeline.get("lede")):
        rows.append(PARAGRAPH + _text(timeline.get("lede")))
    # 3.0's own reading, in the same place the page puts it — above the ticks. It is the section's
    # only interpretation, so a file that carried the ticks and dropped it would export the
    # navigation and leave the reading behind.
    if timeline.get("trajectory"):
        rows.append(SUBHEADING + _text(timeline.get("trajectoryTitle")))
        rows.extend(_rows(timeline.get("trajectory"), ""))
    rows.append(PARAGRAPH + " — ".join(entries))
    return rows


def _v2_method_section(method: dict) -> dict:
    """Phương pháp & nguồn, as ``renderMethod`` fills the sheet, with the ruleset stamp at the end.

    The sheet is closed on arrival, but its contents come down with the overview and are written
    into the page — it is folded, not unfetched — so it is exported for the same reason Khối 0's
    palace grid is. The stamp lands here rather than on the cover, exactly as it does for V1.
    """
    method = method or {}
    lines: list[str] = []
    if _text(method.get("lede")):
        lines.append(PARAGRAPH + _text(method.get("lede")))
    lines.extend(_labelled(method.get("rows")))
    lines.extend(_rows(method.get("notes"), ""))
    try:
        stamp = pdf.ruleset_stamp()
    except Exception:  # noqa: BLE001 — provenance must never cost the reader their reading
        stamp = ""
    if stamp:
        lines.append(SUBHEADING + STAMP_TITLE)
        lines.extend(PARAGRAPH + _text(part) for part in stamp.split("\n") if _text(part))
    return {"title": _text(method.get("title")) or "Phương pháp & nguồn", "lines": lines}


def subtitle_v2(overview: dict) -> str:
    """The page's own sub-header — ``birthLine · hourLine · genderLabel`` (``renderReading``)."""
    birth = ((overview or {}).get("khoi0") or {}).get("birth") or {}
    return " · ".join(p for p in (_text(birth.get("birthLine")),
                                  _text(birth.get("hourLine")),
                                  _text(birth.get("genderLabel"))) if p)


def sections_v2(overview: dict, *, nodes: dict | None = None,
                evidence: dict | None = None) -> list[dict]:
    """Every ``{title, lines}`` block the V2 page is showing, in the order it shows them."""
    overview = overview or {}
    open_state = _Open(nodes, evidence)

    out = [_khoi_0_section(overview.get("khoi0"))]

    for part in overview.get("parts") or ():
        if not isinstance(part, dict):
            continue
        lines: list[str] = []
        if part.get("timeline"):
            lines.extend(_v2_timeline_rows(part.get("timeline")))
        periods = part.get("periods") or {}
        cards = [c for c in (part.get("cards") or []) if isinstance(c, dict)]

        # §34 — deterministic chronological ordering for the export.
        #
        # The page is a timeline the reader taps, so it hands the arrival payload the đại vận they
        # are *in* plus the year, and every other decade arrives as a ``period-card`` node opened off
        # the track. Flattened in payload order that produced "current đại vận → 2026 → 13–22 tuổi":
        # the section jumped from the present to the year and then back into the reader's teens,
        # which is confusing on a page you cannot tap. Lazy loading on the page is untouched — this
        # is the *export*, where the only sensible order is the order the decades happen in.
        #
        # Sorting is on the section number rather than on a date, because the number is what the
        # heading, the eyebrow and the navigation already agree on; deriving a second ordering from
        # start years would be a second answer to "which decade comes first".
        decade_rows: list[tuple[tuple[int, ...], list[str]]] = []
        other_cards: list[dict] = []
        for card in cards:
            if str(card.get("number") or "").startswith("3.1."):
                decade_rows.append((_number_key(card.get("number")),
                                    _v2_card_rows(card, open_state)))
            else:
                other_cards.append(card)
        if part.get("timeline"):
            for node_id, node in list(open_state.nodes.items()):
                if _text(node.get("kind")) != KIND_PERIOD_CARD:
                    continue
                taken = open_state.take(node_id)
                if taken is None:
                    continue
                number = ((taken.get("card") or {}).get("number")
                          if isinstance(taken.get("card"), dict) else "")
                decade_rows.append((_number_key(number), _node_rows(taken, open_state)))

        # §3.1 — the đại vận group heading is rendered once, above its numbered children, so a card
        # eyebrow reading "3.1.4 · Đại vận" never names a section that appears nowhere.
        if periods and decade_rows:
            lines.append(SUBHEADING + _numbered(periods.get("number"), periods.get("title")))
        for _key, rows in sorted(decade_rows, key=lambda pair: pair[0]):
            lines.extend(rows)
        # Then 3.2 and anything else this part carries, in their own numbered order, so Lưu niên
        # follows the whole of Đại vận instead of interrupting it.
        for card in sorted(other_cards, key=lambda c: _number_key(c.get("number"))):
            lines.extend(_v2_card_rows(card, open_state))
        luu_nguyet = part.get("luuNguyet") or {}
        if _text(luu_nguyet.get("title")):
            lines.append(SUBHEADING + _numbered(luu_nguyet.get("number"),
                                                luu_nguyet.get("title")))
            if _text(luu_nguyet.get("note")):
                lines.append(PARAGRAPH + _text(luu_nguyet.get("note")))
        if lines:
            out.append({"title": _numbered(part.get("number"), part.get("title")), "lines": lines})

    explore = overview.get("baziExplore") or {}
    entries = [e for e in (explore.get("entries") or []) if isinstance(e, dict)]
    if entries:
        lines = []
        if _text(explore.get("lede")):
            lines.append(PARAGRAPH + _text(explore.get("lede")))
        for entry in entries:
            head = " · ".join(p for p in (_text(entry.get("number")),
                                          _text(entry.get("title"))) if p)
            badge = _text(entry.get("badge"))
            if head:
                lines.append(SUBHEADING + (f"{head} · {badge}" if badge else head))
            opened = open_state.take(entry.get("nodeId"))
            if opened is not None:
                lines.extend(_node_rows(opened, open_state))
        if lines:
            out.append({"title": _text(explore.get("title")) or "Khám phá Bát Tự", "lines": lines})

    method = _v2_method_section(overview.get("method"))
    if method["lines"]:
        out.append(method)

    return [section for section in out if section["lines"]]


def build_document_v2(overview: dict, base: dict | None = None, *, nodes: dict | None = None,
                      evidence: dict | None = None) -> dict:
    """The body for :func:`fate_reader.pdf.build`, from the V2 reading as the reader has it open.

    ``base`` is the request's presentation envelope — the reader's own note, the chart image, the
    caption — and its ``sections`` are replaced rather than merged, for the same reason V1's are.
    """
    document = dict(base or {})
    document.pop("sections", None)
    document["title"] = _text(document.get("title")) or "Lá số của bạn"
    document["subtitle"] = subtitle_v2(overview) or _text(document.get("subtitle"))
    document["sections"] = sections_v2(overview, nodes=nodes, evidence=evidence)
    document["stamp"] = False
    return document
