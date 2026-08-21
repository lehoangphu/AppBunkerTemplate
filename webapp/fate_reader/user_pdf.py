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
    if deep.get("luanGiai"):
        rows.append(SUBHEADING + _text(deep.get("luanGiaiTitle")))
        rows.extend(_rows(deep.get("luanGiai"), PARAGRAPH))
    # The synthesis block, in the same place and the same shape the page gives it: a subheading
    # followed by prose. It is written here rather than left out because the export's whole contract
    # is that it *is* the reading — a block that renders on screen and silently vanishes from the
    # file is the one failure this function's guard exists to catch.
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
    if deep.get("gioiHan"):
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
