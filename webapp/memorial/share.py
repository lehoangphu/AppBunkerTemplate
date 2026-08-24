"""The share link for a memorial, and the QR code that carries it.

Sharing a memorial is one URL — ``https://<host>/memorial/m/<id>`` — and two ways to hand it over:
scan it from someone else's screen, or paste it into a message. Both need the **same** string, which
is why this module exists rather than the page assembling a link out of ``location.origin``. The QR
is drawn from the URL the server itself will honour, and that same URL is returned beside it for the
copy button, so the picture and the text can never disagree about where they point.

That matters more here than it looks. A memorial is shared at a funeral, on a phone held out to
somebody, and the person scanning it has no way to check what they got. A code that is subtly wrong
does not fail loudly — it opens the wrong page, or nothing, in front of a grieving family.

Three details are load-bearing, and each is a way a QR code fails while looking perfectly fine:

* **The code is drawn dark-on-white, explicitly.** Memorial follows the platform's light/dark scheme
  and paints every page in the family's own accent colour. A QR that inherited either would render
  light-on-dark at night — which scanners are entitled to reject, and most phones do. It is served
  as an image, so no stylesheet could correct it afterwards.
* **The quiet zone is part of the picture.** The four-module margin is required by the specification,
  not decoration: a code cropped to its own modules often will not acquire at all. It is baked into
  the ``viewBox`` so no layout can trim it.
* **It is an SVG, sized in modules.** The overlay scales the code to whatever the screen gives, so it
  has to stay crisp at any size; ``shape-rendering="crispEdges"`` stops module edges being
  anti-aliased into grey, which is what blurs the finder patterns at small sizes.

``qrcode`` is a pure-Python encoder already in ``requirements.txt`` (Timer shares chains the same
way) with no runtime dependencies of its own. Only the encoder is used, not its image backends,
whose SVG factories size the picture in millimetres — meaningless for something scaled by CSS.

This deliberately does not import :mod:`timer.share`. Apps own everything inside their own folder
(``AGENTS.md``), and a cross-app import would make a change to Timer's link format able to break
Memorial's. The two share a technique, not a module.
"""

from __future__ import annotations

import base64

import qrcode
from flask import url_for

# The quiet zone, in modules. Four is the minimum the specification allows.
QUIET = 4

# Error correction level M — about 15% recovery. A memorial URL is short, so M costs a version or
# two of size and buys tolerance of a screen photographed at an angle or half-shadowed by a finger,
# which is exactly how this code will usually be scanned.
ERROR_CORRECTION = qrcode.constants.ERROR_CORRECT_M

MIME = "image/svg+xml"


def share_url(memorial_id: str) -> str:
    """The absolute link that opens ``memorial_id``.

    Built with ``_external=True`` so it carries the host the request actually arrived on — which is
    ``https://appbunker.org`` in production only because :mod:`auth` installs ``ProxyFix``. Without
    it, App Service's TLS-terminating proxy would leave every shared link saying ``http://``, and a
    link a family sends out cannot be quietly wrong.
    """
    return url_for("memorial.memorial_page", memorial_id=memorial_id, _external=True)


def qr_svg(text: str) -> str:
    """``text`` as a QR code, as a standalone SVG document.

    Horizontal runs of dark modules are emitted as one path segment rather than a rectangle each.
    That is not micro-optimisation: a version-4 code is ~1200 modules, and one element per module
    makes a document several times the size of the answer that carries it.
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

    Returned inside the share answer rather than served from a second route, so the overlay makes
    one request and the picture cannot arrive for a different memorial than the link beside it. It
    is an image element and not inlined markup on purpose: an ``<img>`` renders SVG sandboxed, with
    no script and no external loads, so nothing about this can become a way into the page.
    """
    encoded = base64.b64encode(qr_svg(text).encode("utf-8")).decode("ascii")
    return f"data:{MIME};base64,{encoded}"
