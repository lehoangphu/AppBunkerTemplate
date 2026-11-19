"""Timer — prove a shared link opens the chain, and that a borrowed chain cannot be edited.

**Dev-only**, like the other ``check_timer_*`` scripts: it needs a database, which the app itself
treats as optional.

    py -3.11 webapp\\tools\\check_timer_share.py

Two features meet here, and both fail in ways a screenshot cannot show.

**The QR code.** A picture of a wrong link looks exactly like a picture of a right one. Nothing on
the page can tell you the modules were transposed, that the quiet zone was trimmed, or that the URL
the code carries is not the URL printed underneath it — the only honest test is to *decode the
picture back*. That is what this does: it parses the SVG the server actually returns, rasterises it
and reads it with an independent decoder, then insists the text is character-for-character the URL
in the same answer. The decoder (``zxing-cpp``) is optional and skipped with a loud note when it is
not installed, because the rest of the file is still worth running without it.

**Read-only.** Whether somebody else's chain may be edited was always enforced on the server — every
write carries the owner in its WHERE clause — and was never *shown*. That half is client-side, so it
is checked here as structure: the page cannot be proven correct from Python, but it can be proven to
still contain the wiring, and a regression that silently makes a borrowed chain editable again is
exactly the kind that ships unnoticed.

It writes one chain under a throwaway address and removes it at both ends, so it is safe to run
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
from timer import schema, share, store  # noqa: E402

OWNER = "check-timer-share@example.invalid"
CHAIN_NAME = "check_timer_share"
STEPS = [{"label": "One", "intro": "", "sound": "temple", "seconds": 60}]

ROOT = Path(__file__).resolve().parents[1] / "timer"
JS = (ROOT / "static" / "js" / "timer.js").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "css" / "timer.css").read_text(encoding="utf-8")
HTML = (ROOT / "templates" / "timer" / "index.html").read_text(encoding="utf-8")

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


# --- The QR picture -------------------------------------------------------------------------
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


# --- The page itself ------------------------------------------------------------------------
# The static checks further down prove the wiring is *present*; only a real browser proves it
# *applies*. Playwright is deliberately not a dependency of this app, and the server has to be
# running, so this section skips loudly rather than failing when either is missing.
BASE_URL = "http://127.0.0.1:8000"


def live(chain_id: str) -> None:
    """Drive the real page against a chain owned by somebody else."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("SKIP  the page itself (pip install playwright && playwright install chromium)")
        return

    print()
    print("== the page, in a real browser ==")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 420, "height": 900})
            # Straight in on the shared link — the arrival this whole feature exists for.
            page.goto(f"{BASE_URL}/timer?{share.PARAM}={chain_id}", wait_until="domcontentloaded")
            page.wait_for_selector("#tm-borrowed:not([hidden])", timeout=15000)

            state = page.evaluate(
                """() => ({
                    banner: !document.getElementById("tm-borrowed").hidden,
                    root: document.querySelector(".tm").classList.contains("is-readonly"),
                    name: document.getElementById("tm-save-name").readOnly,
                    intro: document.getElementById("tm-intro").readOnly,
                    closing: document.getElementById("tm-closing-text").readOnly,
                    label: document.querySelector(".tm-item-label").readOnly,
                    stepIntro: document.querySelector(".tm-item-intro-box").readOnly,
                    sound: document.querySelector(".tm-item-sound-select").disabled,
                    dials: getComputedStyle(document.querySelector(".tm-dial-steps")).display,
                    addBar: getComputedStyle(document.querySelector(".tm-addbar")).display,
                    // The save button lives inside that bar now, so "is it on screen" is the only
                    // honest question — `getComputedStyle().display` on a child of a hidden parent
                    // still reports the child's own value.
                    save: document.getElementById("tm-save").getClientRects().length > 0,
                    // A read-only box must not still be drawn as a box.
                    border: getComputedStyle(document.getElementById("tm-save-name")).borderTopColor,
                    // The parameter is cleaned from the address bar once the chain is open.
                    search: location.search,
                    steps: document.querySelectorAll(".tm-item").length,
                })"""
            )
            check("a shared link opens read-only, with the banner",
                  [state["banner"], state["root"]], [True, True])
            check("every box is read-only",
                  [state["name"], state["intro"], state["closing"],
                   state["label"], state["stepIntro"], state["sound"]],
                  [True, True, True, True, True, True])
            check("the dials, the add bar and Save are gone",
                  [state["dials"], state["addBar"], state["save"]], ["none", "none", False])
            check("a read-only box has no border", state["border"], "rgba(0, 0, 0, 0)")
            check("the link is cleaned out of the address bar", state["search"], "")
            check("the chain itself did arrive", state["steps"], len(STEPS))

            # Typing into it must change nothing — the strongest single statement this file makes.
            page.click("#tm-save-name")
            page.keyboard.type("hijacked")
            check("typing into a borrowed chain changes nothing",
                  page.input_value("#tm-save-name"), CHAIN_NAME)

            # The way out: the reader takes their own copy, and the panel comes back to life.
            page.click("#tm-borrowed-copy")
            after = page.evaluate(
                """() => ({
                    banner: !document.getElementById("tm-borrowed").hidden,
                    name: document.getElementById("tm-save-name").readOnly,
                    dials: getComputedStyle(document.querySelector(".tm-dial-steps")).display,
                    save: document.getElementById("tm-save").getClientRects().length > 0,
                })"""
            )
            check("a copy is editable again",
                  [after["banner"], after["name"], after["dials"], after["save"]],
                  [False, False, "flex", True])
            page.click("#tm-save-name")
            page.keyboard.type("!")
            # Where the caret lands after a click is the browser's business; that the keystroke
            # arrived at all is the claim.
            check("…and now typing does reach it",
                  "!" in page.input_value("#tm-save-name"), True)

            # The QR dialog, opened from a card in Explore.
            page.goto(f"{BASE_URL}/timer", wait_until="domcontentloaded")
            page.click("#tm-tab-explore")
            page.wait_for_selector("#tm-explore .tm-share-btn", timeout=15000)
            page.click("#tm-explore .tm-card .tm-share-btn")
            page.wait_for_selector("#tm-share-img:not([hidden])", timeout=15000)
            dialog = page.evaluate(
                """() => ({
                    open: !document.getElementById("tm-share").hidden,
                    src: (document.getElementById("tm-share-img").getAttribute("src") || "").slice(0, 26),
                    url: document.getElementById("tm-share-url").textContent,
                    // `naturalWidth` is the proof the SVG actually decoded: a broken data URI leaves
                    // the element in the layout at zero, which no screenshot would show either.
                    painted: document.getElementById("tm-share-img").naturalWidth > 0,
                })"""
            )
            check("the share dialog opens with a QR the browser could actually draw",
                  [dialog["open"], dialog["src"], dialog["painted"]],
                  [True, "data:image/svg+xml;base64,", True])
            check("…and the link under it is a share link",
                  f"?{share.PARAM}=" in dialog["url"], True)

            # Only a browser proves the blur *applies*. The rule lives inside an `@supports`, so a
            # typo in the condition leaves the dialog merely dimmed, which is exactly what it looked
            # like before the blur existed — nothing else on the page changes to give it away.
            backdrop = page.evaluate(
                """() => {
                    const style = getComputedStyle(document.getElementById("tm-share"));
                    return {
                        blur: style.backdropFilter || style.webkitBackdropFilter || "",
                        background: style.backgroundColor,
                    };
                }"""
            )
            check("the page behind the dialog is blurred, not only dimmed",
                  "blur(" in backdrop["blur"], True)
            check("…and the dim is lightened where the blur does the separating",
                  backdrop["background"], "rgba(0, 0, 0, 0.4)")

            page.keyboard.press("Escape")
            check("Escape closes it",
                  page.evaluate("() => document.getElementById('tm-share').hidden"), True)
        finally:
            browser.close()


def main() -> int:
    print("== the share link and its QR code ==")

    # The parameter is spelled in two files, and a drift makes every shared link open the app with
    # nothing loaded and no error anywhere — the exact silence this check exists for.
    js_param = re.search(r'const SHARE_PARAM = "([^"]+)"', JS)
    check("the page and the server agree on the query parameter",
          js_param.group(1) if js_param else None, share.PARAM)

    url = "https://appbunker.org/timer?chain=0123456789abcdef0123456789abcdef"
    svg = share.qr_svg(url)
    matrix = svg_to_matrix(svg)

    # The quiet zone is required by the specification. Cropped codes often will not acquire at all,
    # and the failure looks like "my phone is bad at QR codes".
    size = len(matrix)
    check("the quiet zone survives into the picture",
          [any(matrix[y][x] for x in range(share.QUIET) for y in range(size)),
           any(matrix[y][x] for x in range(size - share.QUIET, size) for y in range(size)),
           any(matrix[y][x] for y in range(share.QUIET) for x in range(size)),
           any(matrix[y][x] for y in range(size - share.QUIET, size) for x in range(size))],
          [False, False, False, False])

    # A finder pattern at the top-left proves the picture is the right way round. A transposed matrix
    # still draws three finders, so this is checked at the *top-right* corner too, which is where a
    # transposition moves the one that belongs at the bottom-left.
    def finder_at(top: int, left: int) -> bool:
        want = [
            "1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111",
        ]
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

    decoded = decode(matrix)
    if decoded is None:
        print("SKIP  the QR decodes back to the link (install zxing-cpp and pillow to run it)")
    else:
        check("the QR decodes back to exactly the link", decoded, url)

    check_true("the data URI is an SVG image", share.qr_data_uri(url).startswith("data:image/svg+xml;base64,"))

    print()
    print("== the endpoints ==")
    schema.ensure_schema()
    chain = store.save_chain(OWNER, CHAIN_NAME, "check", STEPS, "", [])
    chain_id = chain["id"]
    client = webapp.app.test_client()
    try:
        # Explore is a *static* segment on the same path as the new dynamic one. Werkzeug prefers the
        # static rule, but a route added in the wrong order is a one-character way to break the
        # busiest list in the app, so it is asserted rather than assumed.
        check("explore is not shadowed by the new chain route",
              client.get("/timer/api/chains/explore").status_code, 200)

        got = client.get(f"/timer/api/chains/{chain_id}")
        check("a chain can be read by id", got.status_code, 200)
        check("…and it is the right one", got.get_json()["chain"]["name"], CHAIN_NAME)
        # Nobody is signed in on the test client, which is exactly the state a shared link arrives
        # in: it must resolve, and it must not claim the chain belongs to the reader.
        check("…and a signed-out reader is not its owner", got.get_json()["chain"]["mine"], False)

        check("an unknown chain is a 404, not an empty answer",
              client.get("/timer/api/chains/does-not-exist").status_code, 404)

        shared = client.get(f"/timer/api/chains/{chain_id}/share")
        check("the share answer is 200", shared.status_code, 200)
        body = shared.get_json()
        check("…and its link carries the chain id",
              body["url"].endswith(f"?{share.PARAM}={chain_id}"), True)
        check("…and the QR is in the same answer", body["qr"].startswith("data:image/svg+xml"), True)

        # The whole point: the link in the answer and the picture in the answer are the same string.
        pictured = decode(svg_to_matrix(share.qr_svg(body["url"])))
        if pictured is not None:
            check("…and the picture carries that same link", pictured, body["url"])

        check("sharing a chain that has gone is a 404",
              client.get("/timer/api/chains/does-not-exist/share").status_code, 404)

        # The link has to open the app, not a 404 or a redirect that loses the parameter.
        page = client.get(f"/timer/?{share.PARAM}={chain_id}")
        check("the shared link serves the app", page.status_code, 200)

        live(chain_id)
    finally:
        store.delete_chain(OWNER, chain_id)

    print()
    print("== somebody else's chain is read-only on screen ==")
    # Structure, not behaviour: this cannot run the page, but it can insist the wiring is still
    # there. Every line below is a way the read-only state silently stops applying while the app
    # keeps looking completely normal.
    check_true("the editing lock includes the read-only state",
               re.search(r"function isLocked\(\)[^}]*isReadOnly\(\)", JS, re.S))
    for name, pattern in [
        ("the chain's name", r"saveName\.readOnly = ro"),
        ("the chain's introduction", r"introEl\.readOnly = ro"),
        ("the closing words", r"closingTextEl\.readOnly = ro"),
        ("a timer's label", r"label\.readOnly = isReadOnly\(\)"),
        ("a timer's introduction", r"introBox\.readOnly = isReadOnly\(\)"),
        ("a timer's sound", r"soundSelect\.disabled = isReadOnly\(\)"),
        ("the +/- buttons", r"minus\.disabled = isReadOnly\(\)"),
        ("the remove button", r"remove\.hidden = isReadOnly\(\)"),
        ("add", r"addBtn\.disabled = ro"),
        ("save", r"saveBtn\.disabled = ro"),
    ]:
        check_true(f"read-only reaches {name}", re.search(pattern, JS))

    check_true("saving refuses a borrowed chain even without its button",
               re.search(r"if \(isReadOnly\(\)\) \{\s*\n\s*note\(saveNote", JS))
    check_true("the borrowed state is remembered across a reload",
               "SOURCE_KEY" in JS and "restoreSource()" in JS)
    check_true("there is a way out: a copy the reader owns", "function takeCopy()" in JS)

    check_true("a read-only box is drawn as text, not as a field",
               re.search(r"\.tm\.is-readonly[^{]*\.tm-input[^{]*\{[^}]*border-color: transparent", CSS, re.S))
    check_true("the save button is gone with the bar while the chain is not yours",
               re.search(r"\.tm\.is-readonly \.tm-addbar[^{]*\{[^}]*display: none", CSS, re.S)
               and re.search(r'class="tm-addbar"[^>]*>\s*<div class="tm-addbar-inner">', HTML, re.S)
               and 'id="tm-save"' in HTML)
    check_true("the banner and the dialog survive being `hidden`",
               ".tm-borrowed[hidden]" in CSS and ".tm-share[hidden]" in CSS)
    check_true("the page has the banner and the share dialog",
               'id="tm-borrowed"' in HTML and 'id="tm-share"' in HTML)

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
