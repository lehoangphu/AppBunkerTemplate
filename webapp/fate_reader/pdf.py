"""PDF export for Fate Reader — the same picked sections, as a file instead of an email.

The share panel already lets a reader tick which parts of a result they want and mails them; this
module is the other half of that idea. The **client** decides *what* goes in — it reuses the very
same ``collectShareSections()`` picker and ``sectionLines()`` structuring that builds the email body,
so an exported PDF and an emailed reading are the same document in two skins — and posts the result
here as ordered rows. This module only decides how those rows are *drawn*.

Two things are load-bearing:

**A Unicode font must be embedded.** A Tử Vi reading is Vietnamese even in English mode ("Thiên Đồng
(Đắc)"), and PDF's 14 standard fonts are Latin-1 only, so they would silently drop every diacritic.
:data:`FONT_FILES` therefore ships DejaVu Sans (regular + bold, the DejaVu Fonts License — free and
redistributable, ``static/fonts/LICENSE``), which covers all of Latin Extended Additional. The font
is embedded in every document, which is what makes the file self-contained on any device.

**It degrades like every other optional capability.** ``fpdf2`` is imported defensively and the fonts
are checked on disk, so :func:`is_available` is false rather than the app failing to import; the API
reports ``pdf: false``, the panel hides itself and the route answers a clean 503.
"""

from __future__ import annotations

import base64
import binascii
import io
import os
import re

try:  # An optional capability must never break the import of the app around it.
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos
except ImportError:  # pragma: no cover - exercised only where fpdf2 is absent
    FPDF = None
    XPos = YPos = None

_FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "fonts")
FONT_FILES = {
    "": os.path.join(_FONT_DIR, "DejaVuSans.ttf"),
    "B": os.path.join(_FONT_DIR, "DejaVuSans-Bold.ttf"),
}
FONT = "DejaVu"

# The markers the client's sectionLines() puts on a structured row — a "▸" section sub-heading and
# the "▹" detail sub-heading nested under it. They are drawn as styling here, never as glyphs.
HEADING = "\u25b8"
SUBHEADING = "\u25b9"

# Bounds on an untrusted body. Generous enough for the longest full reading (seven aspects + ten đại
# vận periods, each several hundred words) and small enough that no request can exhaust the worker.
MAX_SECTIONS = 40
MAX_LINES = 3000
MAX_LINE_CHARS = 6000
MAX_CHART_BYTES = 8 * 1024 * 1024

ACCENT = (184, 134, 11)
INK = (28, 27, 34)
MUTED = (107, 102, 88)
RULE = (236, 229, 211)
BAND = (250, 246, 236)
NOTE_BG = (250, 243, 224)

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class PdfError(Exception):
    """The document could not be rendered."""


def is_available() -> bool:
    """True when fpdf2 is importable and both font files are on disk."""
    return FPDF is not None and all(os.path.exists(p) for p in FONT_FILES.values())


def _clean(value, limit: int = MAX_LINE_CHARS) -> str:
    """One line of untrusted text, flattened and bounded.

    Control characters are dropped (a stray one is a PDF syntax hazard, not content), NBSP is
    normalised so wrapping works, and any newline becomes a space because a row is one paragraph —
    the client already split the block into rows.
    """
    text = _CONTROL.sub("", str(value if value is not None else ""))
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _decode_chart(value) -> bytes | None:
    """The chart PNG from a ``data:image/...;base64,…`` URL, or None if absent/unusable.

    A malformed or oversized image is dropped silently rather than failing the export: the reader
    asked for their reading, and losing the picture must not lose the document.
    """
    if not isinstance(value, str) or not value.startswith("data:image/"):
        return None
    _, _, payload = value.partition(",")
    if not payload:
        return None
    try:
        raw = base64.b64decode(payload, validate=False)
    except (binascii.Error, ValueError):
        return None
    if not raw or len(raw) > MAX_CHART_BYTES:
        return None
    return raw


def _normalise(doc: dict) -> dict:
    """Validate and bound the request body, returning what :func:`build` will draw."""
    sections = []
    total_lines = 0
    for raw in (doc.get("sections") or [])[:MAX_SECTIONS]:
        if not isinstance(raw, dict):
            continue
        lines = []
        for line in (raw.get("lines") or []):
            if total_lines >= MAX_LINES:
                break
            cleaned = _clean(line)
            if cleaned:
                lines.append(cleaned)
                total_lines += 1
        if lines:
            sections.append({"title": _clean(raw.get("title"), 200), "lines": lines})
    return {
        "title": _clean(doc.get("title"), 200),
        "subtitle": _clean(doc.get("subtitle"), 300),
        "note": _clean(doc.get("note"), 2000),
        "noteLabel": _clean(doc.get("noteLabel"), 60),
        "footer": _clean(doc.get("footer"), 120),
        "chartCaption": _clean(doc.get("chartCaption"), 200),
        "sections": sections,
        "chart": _decode_chart(doc.get("chart")),
    }


class _Doc(FPDF if FPDF is not None else object):
    """An A4 document with a running footer, so a long reading paginates without extra bookkeeping."""

    def __init__(self, footer_text: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self._footer_text = footer_text
        self.set_margins(16, 16, 16)
        self.set_auto_page_break(True, margin=18)
        self.set_creator("Fate Reader")
        self.set_title(footer_text or "Fate Reader")
        for style, path in FONT_FILES.items():
            self.add_font(FONT, style, path)

    def footer(self):
        self.set_y(-13)
        self.set_font(FONT, "", 8)
        self.set_text_color(*MUTED)
        label = self._footer_text or "Fate Reader"
        self.cell(0, 6, f"{label}  ·  {self.page_no()}", align="C")


def build(doc: dict) -> bytes:
    """Render ``doc`` (see :func:`_normalise`) and return the PDF bytes.

    Raises :class:`PdfError` when the export is unavailable or nothing was selected, so the caller
    can answer 503/400 instead of leaking a traceback.
    """
    if not is_available():
        raise PdfError("PDF export is not available")
    data = _normalise(doc)
    if not data["sections"] and data["chart"] is None:
        raise PdfError("nothing to export")

    pdf = _Doc(data["footer"])
    pdf.add_page()

    if data["title"]:
        pdf.set_font(FONT, "B", 19)
        pdf.set_text_color(*ACCENT)
        pdf.multi_cell(0, 8.5, data["title"], new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    if data["subtitle"]:
        pdf.set_font(FONT, "", 10)
        pdf.set_text_color(*MUTED)
        pdf.multi_cell(0, 5.5, data["subtitle"], new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)
    pdf.set_draw_color(*RULE)
    pdf.set_line_width(0.3)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(4)

    if data["note"]:
        _note(pdf, data["noteLabel"], data["note"])

    for section in data["sections"]:
        _section(pdf, section)

    if data["chart"] is not None:
        _chart_page(pdf, data["chart"], data["chartCaption"])

    return bytes(pdf.output())


def _note(pdf, label: str, note: str) -> None:
    """The reader's own message, in a tinted box like the email's."""
    pdf.set_fill_color(*NOTE_BG)
    pdf.set_text_color(*INK)
    if label:
        pdf.set_font(FONT, "B", 10)
        pdf.multi_cell(0, 5.6, label, new_x=XPos.LMARGIN, new_y=YPos.NEXT, fill=True)
    pdf.set_font(FONT, "", 10.5)
    pdf.multi_cell(0, 5.6, note, align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT, fill=True)
    pdf.ln(4)


def _section(pdf, section: dict) -> None:
    """One picked section: its accent-band title, then its rows in the same nesting as the email."""
    if section["title"]:
        # Keep a title with at least a little of its content rather than stranding it on a page end.
        if pdf.get_y() > pdf.h - pdf.b_margin - 34:
            pdf.add_page()
        pdf.ln(2)
        pdf.set_fill_color(*BAND)
        pdf.set_text_color(*ACCENT)
        pdf.set_font(FONT, "B", 13)
        y = pdf.get_y()
        pdf.multi_cell(0, 8, "   " + section["title"], new_x=XPos.LMARGIN, new_y=YPos.NEXT, fill=True)
        pdf.set_draw_color(*ACCENT)
        pdf.set_line_width(1.1)
        pdf.line(pdf.l_margin + 0.5, y + 0.6, pdf.l_margin + 0.5, pdf.get_y() - 0.6)
        pdf.ln(2.5)

    for line in section["lines"]:
        if line.startswith(HEADING):
            pdf.ln(1.5)
            pdf.set_font(FONT, "B", 11.5)
            pdf.set_text_color(*INK)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, 5.8, line[len(HEADING):].strip(), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(0.8)
        elif line.startswith(SUBHEADING):
            pdf.ln(1.2)
            pdf.set_font(FONT, "B", 10.5)
            pdf.set_text_color(*MUTED)
            pdf.set_x(pdf.l_margin + 6)
            pdf.multi_cell(
                pdf.w - pdf.r_margin - pdf.l_margin - 6,
                5.4,
                line[len(SUBHEADING):].strip(),
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
        else:
            _bullet(pdf, line)
    pdf.ln(1.5)


def _bullet(pdf, text: str) -> None:
    """A paragraph as a hanging-indent bullet, so wrapped lines align under the first word."""
    left = pdf.l_margin + 6
    pdf.set_font(FONT, "", 10.5)
    pdf.set_text_color(*INK)
    pdf.set_x(left)
    pdf.cell(4, 5.4, "\u2022")
    pdf.set_x(left + 4)
    pdf.multi_cell(
        pdf.w - pdf.r_margin - left - 4,
        5.4,
        text,
        align="L",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.ln(1.2)


def _chart_page(pdf, png: bytes, caption: str) -> None:
    """The chart board on a page of its own — it is square and unreadable at half width.

    A picture that Pillow cannot decode costs the picture, not the document: the reader asked for
    their reading, so the page is simply left out rather than failing the whole export.
    """
    width = pdf.w - pdf.l_margin - pdf.r_margin
    try:
        image = io.BytesIO(png)
        pdf.add_page()
        if caption:
            pdf.set_font(FONT, "B", 13)
            pdf.set_text_color(*ACCENT)
            pdf.multi_cell(0, 8, caption, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(1)
        pdf.image(image, x=pdf.l_margin, y=pdf.get_y(), w=width)
    except Exception:
        return
