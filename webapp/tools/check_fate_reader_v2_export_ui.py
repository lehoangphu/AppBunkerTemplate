"""Drive the V2 reading and prove the export is there, at the foot, and sends only what is open.

Run with the system Python (which has Playwright), against a server with
``FATE_READER_READING_STRUCTURE_V2=1``:

    C:\\Python\\Python311\\python.exe webapp\\tools\\check_fate_reader_v2_export_ui.py [base_url]

Why this exists beside ``check_fate_reader_pdf_v2_matches_page.py``
==================================================================

That check proves the *document*: given a set of open nodes, the file is those and nothing else. It
cannot see the half that actually broke. Twice now a capability has been lost without a line of its
code changing — the presentation cutover took the export off the page, and the V2 structure cutover
took it off again — and in both cases every endpoint check kept passing, because a route that works
behind a panel nobody can see still works.

So this drives the real page in a real browser and asserts three things a route check cannot:

1. The control is **on the reading**, at the foot, and hidden before there is a reading to export.
2. What the page *sends* is what is on screen: ``openNodeIds`` is empty with everything collapsed,
   carries an axis once it is opened, and loses it again when the reader collapses it. That last one
   is the whole instruction — a cached node is not a visible node.
3. Tapping the button really produces a PDF, and the opened export is larger than the closed one.
"""

from __future__ import annotations

import json
import os
import sys

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:9002"


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, accept_downloads=True)
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        posted: list[dict] = []

        def record(request) -> None:
            if request.method == "POST" and request.url.endswith("/api/export-pdf"):
                try:
                    posted.append(json.loads(request.post_data or "{}"))
                except ValueError:
                    posted.append({})

        page.on("request", record)

        page.goto(f"{BASE}/fate_reader/", wait_until="domcontentloaded")
        assert page.locator("#frv2-main").count() == 1, (
            "this is not the V2 reading — start the server with FATE_READER_READING_STRUCTURE_V2=1")
        assert not page.locator("#frv2-export").is_visible(), "export block visible on the form"
        print("form screen OK: no export block before a reading exists")

        page.fill("#fru-day", "6")
        page.fill("#fru-month", "5")
        page.fill("#fru-year", "1987")
        page.fill("#fru-hour", "10")
        page.select_option("#fru-gender", "nữ")
        page.click(".fru-submit")

        page.wait_for_selector("#fru-reading:not([hidden])", timeout=180_000)
        page.wait_for_selector("#frv2-export:not([hidden])", timeout=60_000)
        print("reading rendered, export block visible")

        order = page.evaluate(
            """() => {
                const parts = document.getElementById('frv2-parts');
                const exp = document.getElementById('frv2-export');
                if (!parts || !exp) return 'missing';
                return (parts.compareDocumentPosition(exp)
                        & Node.DOCUMENT_POSITION_FOLLOWING) ? 'after' : 'before';
            }"""
        )
        assert order == "after", f"export block is {order} the reading"
        print("placement OK: the export sits at the foot, after the whole reading")

        size = page.evaluate(
            "() => parseFloat(getComputedStyle(document.querySelector('#frv2-pdf-note')).fontSize)")
        assert size >= 16, f"#frv2-pdf-note font-size is {size}px, below the 16px iOS floor"
        print(f"input OK: the note field is {size}px")

        # -- closed ---------------------------------------------------------------------------------
        with page.expect_download(timeout=180_000) as caught:
            page.click("#frv2-pdf-export")
        closed_download = caught.value
        closed_size = os.path.getsize(closed_download.path())
        with open(closed_download.path(), "rb") as handle:
            assert handle.read(5).startswith(b"%PDF"), "the closed export is not a PDF"
        assert posted, "the page never posted to /api/export-pdf"
        assert posted[-1].get("openNodeIds") == [], (
            f"nothing is open but the page claimed {posted[-1].get('openNodeIds')}")
        assert posted[-1].get("sections") == [], "the page posted rows it is not allowed to choose"
        print(f"closed OK: {closed_download.suggested_filename}, {closed_size} bytes, "
              f"openNodeIds=[]")

        # -- opened ---------------------------------------------------------------------------------
        cta = page.locator(".frv2-card-axis .frv2-cta").first
        cta.click()
        page.wait_for_selector(".frv2-card-axis .frv2-card-body[data-loaded='1']", timeout=120_000)
        opened_id = page.evaluate(
            """() => document.querySelector(
                 ".frv2-card-axis .frv2-card-body[data-loaded='1']").dataset.nodeId""")
        assert opened_id, "the opened card did not record its node id"

        with page.expect_download(timeout=180_000) as caught:
            page.click("#frv2-pdf-export")
        opened_download = caught.value
        opened_size = os.path.getsize(opened_download.path())
        sent = posted[-1].get("openNodeIds") or []
        assert sent == [opened_id], f"expected [{opened_id!r}] on screen, page sent {sent}"
        assert opened_size > closed_size, (
            f"opening an axis did not grow the file: {opened_size} vs {closed_size}")
        print(f"opened OK: {opened_size} bytes (+{opened_size - closed_size}), "
              f"openNodeIds={sent}")

        # -- collapsed again --------------------------------------------------------------------------
        # The node is still cached in `state.nodes`; it is no longer on screen. The instruction is
        # about the screen, so it must drop out — this is the assertion that separates the two.
        cta.click()
        page.wait_for_function(
            """() => document.querySelector(
                 ".frv2-card-axis .frv2-card-body[data-loaded='1']").hidden""",
            timeout=10_000)
        with page.expect_download(timeout=180_000) as caught:
            page.click("#frv2-pdf-export")
        reclosed_size = os.path.getsize(caught.value.path())
        sent = posted[-1].get("openNodeIds") or []
        assert sent == [], f"a collapsed card is still being exported: {sent}"
        assert reclosed_size == closed_size, (
            f"collapsing did not return the file to its closed size: {reclosed_size} vs {closed_size}")
        print(f"collapsed OK: back to {reclosed_size} bytes, openNodeIds=[] — a cached node that is "
              f"off screen is out of the file")

        assert not errors, f"uncaught page errors: {errors}"
        browser.close()

    print("\nALL V2 EXPORT UI CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
