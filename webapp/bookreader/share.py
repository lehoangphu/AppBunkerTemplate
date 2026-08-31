"""Canonical book share links and their QR-code representation."""

from __future__ import annotations

import base64
from urllib.parse import urlencode

import qrcode
from flask import url_for


PARAM = "book"
QUIET = 4
ERROR_CORRECTION = qrcode.constants.ERROR_CORRECT_M
MIME = "image/svg+xml"


def share_url(book_id: str) -> str:
    """Return the absolute Book Reader URL that opens ``book_id``."""
    return url_for("bookreader.index", _external=True).rstrip("/") + "?" + urlencode({PARAM: book_id})


def qr_svg(text: str) -> str:
    """Encode ``text`` as a crisp, black-on-white SVG QR code."""
    code = qrcode.QRCode(error_correction=ERROR_CORRECTION, border=0)
    code.add_data(text)
    code.make(fit=True)
    matrix = code.get_matrix()
    size = len(matrix) + 2 * QUIET

    segments: list[str] = []
    for y, row in enumerate(matrix):
        x = 0
        while x < len(row):
            if not row[x]:
                x += 1
                continue
            run = 1
            while x + run < len(row) and row[x + run]:
                run += 1
            segments.append(f"M{x + QUIET} {y + QUIET}h{run}v1h-{run}z")
            x += run

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        'shape-rendering="crispEdges">'
        f'<rect width="{size}" height="{size}" fill="#ffffff"/>'
        f'<path fill="#000000" d="{"".join(segments)}"/>'
        "</svg>"
    )


def qr_data_uri(text: str) -> str:
    """Return ``text`` as an SVG image data URI safe for an ``<img>``."""
    encoded = base64.b64encode(qr_svg(text).encode("utf-8")).decode("ascii")
    return f"data:{MIME};base64,{encoded}"
