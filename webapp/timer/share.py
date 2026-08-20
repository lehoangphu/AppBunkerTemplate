"""The share link for a chain, and the QR code that carries it.

Sharing a chain is one URL — ``https://<host>/timer?chain=<id>`` — and two ways to hand it over:
scan it, or paste it. Both need the *same* string, which is the whole reason this module exists
rather than the page building a link out of ``location.origin``. The QR is generated from the URL
the server itself will honour, and the same URL is returned beside it for the copy button, so the
picture and the text can never disagree about where they point.

Three details are load-bearing, and each one is a way a QR code fails while looking perfectly fine:

* **The code is drawn dark-on-white, explicitly.** Timer follows the platform's light/dark scheme,
  and a QR that inherited it would render light-on-dark at night — which scanners are entitled to
  reject and most phones do. It is served as an image, so a stylesheet could not correct it either.
* **The quiet zone is part of the picture.** The four-module margin is required by the spec, not
  decoration: a code cropped to its own modules and placed against a busy background often will not
  acquire at all. It is baked into the ``viewBox`` so no layout can trim it.
* **It is an SVG, sized in modules.** A phone camera is pointed at whatever size the screen gives,
  so the code has to stay crisp at any of them; ``shape-rendering="crispEdges"`` keeps module edges
  from being anti-aliased into grey at small sizes, which is what blurs the finder patterns.

``qrcode`` is a pure-Python encoder with no runtime dependencies of its own — only the encoder is
used, not its image backends, because their SVG factories size the picture in millimetres, which is
meaningless for something scaled by CSS.
"""

from __future__ import annotations

import base64
from urllib.parse import urlencode

import qrcode
from flask import url_for

# The query parameter a shared link carries. The page reads it, loads that chain and then removes it
# from the address bar (see ``timer.md``), so it is only ever seen on arrival.
PARAM = "chain"

# The quiet zone, in modules. Four is the minimum the specification allows.
QUIET = 4

# Error correction level M — about 15% recovery. A share URL is short, so M costs a version or two
# of size and buys tolerance of a screen photographed at an angle or partly shadowed by a finger.
ERROR_CORRECTION = qrcode.constants.ERROR_CORRECT_M

MIME = "image/svg+xml"


def share_url(chain_id: str) -> str:
    """The absolute link that opens ``chain_id``.

    Built with ``_external=True`` so it carries the host the request actually arrived on — which is
    ``https://appbunker.org`` in production only because :mod:`auth` installs ``ProxyFix``; without
    it App Service's TLS-terminating proxy would leave every shared link saying ``http://``.
    """
    return url_for("timer.index", _external=True) + "?" + urlencode({PARAM: chain_id})


def qr_svg(text: str) -> str:
    """``text`` as a QR code, as a standalone SVG document.

    Horizontal runs of dark modules are emitted as a single path segment rather than one rectangle
    each. That is not micro-optimisation: a version-4 code is ~1200 modules, and one element per
    module makes a document several times the size of the page that embeds it.
    """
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
    """The same SVG as a ``data:`` URI, ready for an ``<img src>``.

    Returned inside the share answer rather than served from a second route, so the page makes one
    request and the picture cannot arrive for a different chain than the link beside it. It is an
    image element and not inlined markup on purpose: an ``<img>`` renders SVG in a sandbox with no
    script and no external loads, so nothing about this can become a way into the page.
    """
    encoded = base64.b64encode(qr_svg(text).encode("utf-8")).decode("ascii")
    return f"data:{MIME};base64,{encoded}"
