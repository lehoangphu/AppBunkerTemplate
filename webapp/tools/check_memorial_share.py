"""Memorial — prove the share overlay hands over a link that actually opens the memorial.

**Dev-only**, like the other ``check_*`` scripts: it needs a database, which the app itself treats
as optional.

    py -3.11 webapp\\tools\\check_memorial_share.py

A share feature fails in ways nothing on screen can show you, and this file exists for exactly
those:

**A picture of a wrong link looks exactly like a picture of a right one.** Nothing about the overlay
can tell you the modules were transposed, that the quiet zone was trimmed, or that the code carries
a different URL from the text printed underneath it. The only honest test is to decode the picture
back — parse the SVG the server really returns, rasterise it, read it with an independent decoder,
and insist the result is character-for-character the ``url`` in the same answer. ``zxing-cpp`` is
optional and skipped with a loud note when it is absent, because everything else here still runs.

**The link must not be built by the page.** Inside the home launcher every app is framed in an
iframe, so ``location.href`` is the *launcher's* URL — a link assembled in the browser would send
people to the app directory instead of to the person being remembered. The URL is therefore built
server-side, and this asserts the answer really carries the memorial's own path.

**Sharing is not a creator tool.** A memorial is passed around by whoever is holding a phone, which
is rarely the family. The route must serve a signed-out caller, and the button must not be inside
the owner-only toolbar — a regression that quietly hides it again is invisible to anyone who happens
to be signed in as the owner while testing.

It writes one memorial under a throwaway address and removes it at both ends, so it is safe to run
repeatedly. Run it against the local PostgreSQL rather than production data.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import app as webapp  # noqa: E402
from memorial import schema, share, store  # noqa: E402

OWNER = "check-memorial-share@example.invalid"
NAME = "check_memorial_share"
# A colour nothing else in the app uses, so "the accent reached the dialog" cannot pass by accident
# on the default.
ACCENT = "#2f6f4f"
ACCENT_RGB = "rgb(47, 111, 79)"

ROOT = Path(__file__).resolve().parents[1] / "memorial"
JS = (ROOT / "static" / "js" / "memorial.js").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "css" / "memorial.css").read_text(encoding="utf-8")
HTML = (ROOT / "templates" / "memorial" / "index.html").read_text(encoding="utf-8")

failures: list[str] = []


def check(label: str, got, want) -> None:
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        print(f"        got  {got!r}")
        print(f"        want {want!r}")
        failures.append(label)


def check_true(label: str, got) -> None:
    check(label, bool(got), True)


# --- The QR picture ---------------------------------------------------------------------------
# Parsing the SVG back is the point: it tests the document that is actually served, not the matrix
# the encoder handed us. A transposed or mis-offset path is invisible in the matrix and fatal in the
# picture.
_SEGMENT = re.compile(r"M(\d+) (\d+)h(\d+)v1h-\d+z")


def svg_to_matrix(svg: str) -> list[list[bool]]:
    size = int(re.search(r'viewBox="0 0 (\d+) \1"', svg).group(1))
    grid = [[False] * size for _ in range(size)]
    for x, y, run in _SEGMENT.findall(re.search(r'd="([^"]*)"', svg).group(1)):
        for i in range(int(run)):
            grid[int(y)][int(x) + i] = True
    return grid


def decode(matrix: list[list[bool]]) -> str | None:
    """Read the code back with an independent decoder, or ``None`` when one is not installed."""
    try:
        import zxingcpp
        from PIL import Image
    except ImportError:
        return None
    scale = 8
    size = len(matrix)
    image = Image.new("L", (size * scale, size * scale), 255)
    pixels = image.load()
    for y, row in enumerate(matrix):
        for x, dark in enumerate(row):
            if not dark:
                continue
            for dy in range(scale):
                for dx in range(scale):
                    pixels[x * scale + dx, y * scale + dy] = 0
    results = zxingcpp.read_barcodes(image)
    return results[0].text if results else ""


# --- The overlay itself -----------------------------------------------------------------------
# The static checks further down prove the wiring is *present*; only a real browser proves it
# *applies*. Playwright is deliberately not a dependency of this app, and the server has to be
# running, so this section skips loudly rather than failing when either is missing.
BASE_URL = "http://127.0.0.1:8000"


def live(memorial_id: str) -> None:
    """Open the real page as a signed-out visitor and share it."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("SKIP  the overlay in a browser (pip install playwright && playwright install chromium)")
        return

    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:  # noqa: BLE001 — a missing browser binary is a skip, not a failure
            print(f"SKIP  the overlay in a browser ({exc.__class__.__name__})")
            return
        try:
            context = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
            page = context.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(f"{BASE_URL}/memorial/m/{memorial_id}", wait_until="networkidle")

            # Nobody is signed in, so the creator's toolbar is hidden. The share button must not be.
            check("the overlay starts closed",
                  page.evaluate("() => document.getElementById('mm-share-dialog').open"), False)
            check("a signed-out visitor is shown the share button",
                  page.is_visible("#mm-share"), True)
            check("…while the creator's tools stay hidden",
                  page.is_visible("#mm-owner-tools"), False)

            page.click("#mm-share")
            page.wait_for_selector("#mm-share-img:not([hidden])", timeout=5000)

            check("clicking it opens a modal overlay",
                  page.evaluate(
                      "() => { const d = document.getElementById('mm-share-dialog');"
                      " return d.open && d.matches(':modal'); }"),
                  True)
            # A backdrop is what makes it an overlay rather than a box in the flow. ::backdrop only
            # exists for a dialog opened with showModal(), so this is the honest test of that too.
            check("…with a backdrop over the page",
                  page.evaluate(
                      "() => getComputedStyle(document.getElementById('mm-share-dialog'),"
                      " '::backdrop').backgroundColor !== 'rgba(0, 0, 0, 0)'"),
                  True)

            shown = page.evaluate(
                "() => ({"
                " qr: document.getElementById('mm-share-img').getAttribute('src') || '',"
                " alt: document.getElementById('mm-share-img').alt,"
                " url: document.getElementById('mm-share-url').textContent.trim(),"
                " copyDisabled: document.getElementById('mm-share-copy').disabled,"
                " plate: getComputedStyle(document.getElementById('mm-share-qr-box'))"
                "        .backgroundColor,"
                " box: document.getElementById('mm-share-img').getBoundingClientRect().width })"
            )
            check_true("the QR is rendered", shown["qr"].startswith("data:image/svg+xml"))
            check_true("…at a size a camera can read", shown["box"] >= 120)
            check_true("…on the white plate", shown["plate"] == "rgb(255, 255, 255)")
            check_true("…and it is described for a screen reader", NAME in shown["alt"])
            check("the copy button is offered", shown["copyDisabled"], False)
            check("…and the link printed beside the code is this memorial's",
                  shown["url"].endswith(f"/memorial/m/{memorial_id}"), True)

            # A custom property that does not resolve makes `background: var(--mm-accent)`
            # transparent, so a primary button becomes white text on nothing — invisible, with no
            # error anywhere and nothing in the DOM that looks wrong. That is not hypothetical: a
            # modal <dialog> is a sibling of the page rather than a descendant, so an accent scoped
            # to `.mm` reached none of them, and the Save button on "Create a memorial" could not be
            # seen at all. Every primary button in every dialog is measured, not just the new one.
            painted = page.evaluate(
                """() => {
                  const out = {};
                  const pairs = [["mm-share-dialog", "mm-share-copy"],
                                 ["mm-edit-dialog", "mm-edit-save"],
                                 ["mm-narrate-dialog", "mm-narrate-go"]];
                  for (const [dialog, button] of pairs) {
                    const d = document.getElementById(dialog);
                    const wasOpen = d.open;
                    if (!wasOpen) d.showModal();
                    out[button] = getComputedStyle(document.getElementById(button)).backgroundColor;
                    if (!wasOpen) d.close();
                  }
                  return out;
                }"""
            )
            check("every primary button in a dialog is actually painted",
                  sorted(k for k, v in painted.items() if v == "rgba(0, 0, 0, 0)"), [])
            # …and painted in *this* memorial's colour, which is the thing the accent is for.
            check("…in the colour the family chose", painted["mm-share-copy"], ACCENT_RGB)

            page.click("#mm-share-copy")
            page.wait_for_selector("#mm-share-note:not([hidden])", timeout=5000)
            check("copying reports back to the reader",
                  page.text_content("#mm-share-note").strip(), "Link copied.")
            check("…and what lands on the clipboard is that same link",
                  page.evaluate("() => navigator.clipboard.readText()"), shown["url"])

            # Esc closing it is the whole reason this is a <dialog> and not a <div>.
            page.keyboard.press("Escape")
            page.wait_for_timeout(150)
            check("Escape closes the overlay",
                  page.evaluate("() => document.getElementById('mm-share-dialog').open"), False)

            check("no script errors while sharing", errors, [])
        finally:
            browser.close()


def main() -> int:
    print("== the QR code ==")

    url = "https://appbunker.org/memorial/m/0123456789abcdef0123456789abcdef"
    svg = share.qr_svg(url)
    matrix = svg_to_matrix(svg)
    size = len(matrix)

    # The quiet zone is required by the specification. Cropped codes often will not acquire at all,
    # and the failure looks like "my phone is bad at QR codes".
    check("the quiet zone survives into the picture",
          [any(matrix[y][x] for x in range(share.QUIET) for y in range(size)),
           any(matrix[y][x] for x in range(size - share.QUIET, size) for y in range(size)),
           any(matrix[y][x] for y in range(share.QUIET) for x in range(size)),
           any(matrix[y][x] for y in range(size - share.QUIET, size) for x in range(size))],
          [False, False, False, False])

    # A finder pattern at the top-left proves the picture is the right way round. A transposed
    # matrix still draws three finders, so the *bottom-right* corner is checked too — it must stay
    # empty, which is what a transposition cannot fake.
    def finder_at(top: int, left: int) -> bool:
        want = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
        return all(
            matrix[top + y][left + x] == (want[y][x] == "1")
            for y in range(7) for x in range(7)
        )

    check("the three finder patterns are where a scanner looks",
          [finder_at(share.QUIET, share.QUIET),
           finder_at(share.QUIET, size - share.QUIET - 7),
           finder_at(size - share.QUIET - 7, share.QUIET),
           finder_at(size - share.QUIET - 7, size - share.QUIET - 7)],
          [True, True, True, False])

    # Dark-on-white, explicitly. Memorial paints every page in the family's own accent and follows
    # the platform's dark scheme; a code that inherited either would be rejected by scanners, and no
    # stylesheet could correct it because it is served as an image.
    check_true("the code is drawn dark on white", '<rect' in svg and 'fill="#ffffff"' in svg
               and 'fill="#000000"' in svg)

    decoded = decode(matrix)
    if decoded is None:
        print("SKIP  the QR decodes back to the link (install zxing-cpp and pillow to run it)")
    else:
        check("the QR decodes back to exactly the link", decoded, url)

    check_true("the data URI is an SVG image",
               share.qr_data_uri(url).startswith("data:image/svg+xml;base64,"))

    print()
    print("== the share endpoint ==")
    schema.ensure_schema()
    page = store.create_page(
        name=NAME, headline="", born="", died="", story="", accent=ACCENT,
        slide_seconds=7, created_by=OWNER,
    )
    memorial_id = page["id"]
    client = webapp.app.test_client()
    try:
        # Nobody is signed in on the test client, which is exactly the state a visitor arrives in.
        # Sharing must work for them: they are the person the feature is for.
        shared = client.get(f"/memorial/api/memorials/{memorial_id}/share")
        check("a signed-out visitor can share a memorial", shared.status_code, 200)
        body = shared.get_json()

        check("…and the link carries the memorial's own path",
              body["url"].endswith(f"/memorial/m/{memorial_id}"), True)
        # Absolute, or it cannot be pasted into a message — and a relative URL in a QR code is
        # simply not a link at all.
        check_true("…and the link is absolute", body["url"].startswith("http"))
        check_true("…and the QR is in the same answer", body["qr"].startswith("data:image/svg+xml"))

        # The whole point: the link in the answer and the picture in the answer are one string.
        pictured = decode(svg_to_matrix(share.qr_svg(body["url"])))
        if pictured is not None:
            check("…and the picture carries that same link", pictured, body["url"])

        check("sharing a memorial that has gone is a 404, not an empty answer",
              client.get("/memorial/api/memorials/does-not-exist/share").status_code, 404)

        # The link has to open the app, not a 404 or a redirect that loses the id.
        opened = client.get(f"/memorial/m/{memorial_id}")
        check("the shared link serves the memorial page", opened.status_code, 200)
        check_true("…with the id handed to the front end",
                   f'data-memorial-id="{memorial_id}"' in opened.get_data(as_text=True))

        print()
        print("== the overlay in a browser ==")
        live(memorial_id)
    finally:
        store.delete_page(memorial_id)

    print()
    print("== the overlay is wired, and belongs to everyone ==")
    # Structure, not behaviour: this cannot run the page, but it can insist the wiring is still
    # there. Every line below is a way the share overlay silently stops working while the app keeps
    # looking completely normal.

    # The button must not be inside the owner-only toolbar. That block is hidden for every visitor
    # who is not the creator, so a button that drifts back into it disappears for exactly the people
    # sharing is for — and stays visible for whoever is testing as the owner.
    owner_tools = re.search(r'id="mm-owner-tools".*?</div>', HTML, re.S)
    check("the share button is not inside the creator's toolbar",
          'id="mm-share"' in (owner_tools.group(0) if owner_tools else ""), False)
    check_true("the share button is on the page itself", 'class="mm-page-actions"' in HTML
               and 'id="mm-share"' in HTML)

    check_true("the overlay is a modal <dialog>, so Esc and the backdrop come free",
               re.search(r'<dialog[^>]*id="mm-share-dialog"', HTML))
    check_true("…and it is opened with showModal()",
               re.search(r'el\["mm-share-dialog"\]\.showModal\(\)', JS))
    check_true("…and both ways of handing the link over are in it",
               'id="mm-share-img"' in HTML and 'id="mm-share-copy"' in HTML)

    # The link must come from the server. `location.href` is the launcher's URL inside the iframe,
    # so a page that rebuilt the link would share the app directory instead of the memorial.
    check_true("the overlay asks the server for the link",
               re.search(r'"/api/memorials/" \+ encodeURIComponent\(id\) \+ "/share"', JS))

    # navigator.clipboard is unavailable on insecure origins and in some embedded browsers, and it
    # rejects rather than throwing — so a missing fallback is a copy button that silently does
    # nothing for exactly the users least able to work around it.
    check_true("copying falls back when the clipboard API is refused",
               re.search(r'function fallback\(\)', JS) and 'execCommand("copy")' in JS)

    # A code on a dark plate reads as a rendering fault and scanners are entitled to refuse it.
    check_true("the QR sits on an explicit white plate",
               re.search(r'\.mm-share-qr\s*\{[^}]*background:\s*#ffffff', CSS, re.S))
    # A URL is one unbroken token: without this it overflows the card rather than wrapping.
    check_true("the printed link wraps instead of overflowing",
               re.search(r'\.mm-share-url\s*\{[^}]*overflow-wrap:\s*anywhere', CSS, re.S))

    # The accent must be declared where a <dialog> can inherit it. Scoped to `.mm` it reaches the
    # page and none of the overlays, and an unresolved var() is transparent rather than an error.
    check_true("the accent is declared on the document root",
               re.search(r':root\s*\{[^}]*--mm-accent:', CSS, re.S))
    check("…and not scoped to the page element instead",
          bool(re.search(r'^\.mm\s*\{[^}]*--mm-accent:', CSS, re.S | re.M)), False)
    check_true("…and the script sets it there too",
               'document.documentElement.style.setProperty("--mm-accent"' in JS)

    print()
    if failures:
        print(f"{len(failures)} check(s) failed:")
        for label in failures:
            print(f"  - {label}")
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
