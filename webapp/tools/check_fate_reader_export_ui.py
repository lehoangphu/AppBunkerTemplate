"""Drive the user reading UI and prove the export block is really there and really works.

Run with the system Python (which has Playwright):
    C:\\Python\\Python311\\python.exe webapp\\tools\\check_fate_reader_export_ui.py [base_url]

The endpoint check next to this one proves the two routes; this proves the *page*, which is what the
reader actually complained about. A route that works behind a panel nobody can see is exactly the
state this task was filed to fix, so the two checks are not redundant.

It clicks "Tạo file PDF" and asserts a real PDF download arrives. It deliberately does not click
"Gửi email": a check that sends mail to somebody every time it runs is a check people stop running.
"""

from __future__ import annotations

import os
import sys

from playwright.sync_api import sync_playwright

# The status lines this prints are Vietnamese, and a Windows console defaults to cp1252 — which
# raises rather than mangling, so a passing check would end in a traceback with every assertion
# already satisfied.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:9002"


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        page.goto(f"{BASE}/fate_reader/", wait_until="domcontentloaded")

        # The doorway must not show the export block: there is no reading to export yet.
        assert not page.locator("#fru-export").is_visible(), "export block visible on the form"
        print("form screen OK: no export block before a reading exists")

        page.fill("#fru-day", "6")
        page.fill("#fru-month", "5")
        page.fill("#fru-year", "1987")
        page.fill("#fru-hour", "10")
        page.select_option("#fru-gender", "nữ")
        page.click(".fru-submit")

        page.wait_for_selector("#fru-reading:not([hidden])", timeout=180_000)
        page.wait_for_selector("#fru-export:not([hidden])", timeout=60_000)
        print("reading rendered, export block visible")

        # It is at the foot of the reading, after the last card — the placement the task asked for.
        order = page.evaluate(
            """() => {
                const feed = document.getElementById('fru-feed');
                const exp = document.getElementById('fru-export');
                if (!feed || !exp) return 'missing';
                return (feed.compareDocumentPosition(exp)
                        & Node.DOCUMENT_POSITION_FOLLOWING) ? 'after' : 'before';
            }"""
        )
        assert order == "after", f"export block is {order} the reading feed"
        print("placement OK: export block comes after the card feed")

        for selector in ("#fru-pdf", "#fru-share", "#fru-pdf-export", "#fru-share-to",
                         "#fru-share-send"):
            assert page.locator(selector).is_visible(), f"{selector} is not visible"
        print("controls OK: PDF export and email send are both on screen")

        # Every text input must be >= 16px or iOS zooms on focus regardless of the locked viewport.
        for selector in ("#fru-share-to", "#fru-share-note", "#fru-pdf-note"):
            size = page.evaluate(
                "(s) => parseFloat(getComputedStyle(document.querySelector(s)).fontSize)", selector
            )
            assert size >= 16, f"{selector} font-size is {size}px, below the 16px iOS floor"
        print("inputs OK: every field is at least 16px")

        # The real thing: generate the PDF and catch the download.
        with page.expect_download(timeout=180_000) as caught:
            page.click("#fru-pdf-export")
        download = caught.value
        path = download.path()
        with open(path, "rb") as handle:
            head = handle.read(5)
        size = os.path.getsize(path)
        assert head.startswith(b"%PDF"), head
        assert download.suggested_filename.endswith(".pdf"), download.suggested_filename
        print(f"PDF OK: downloaded {download.suggested_filename}, {size} bytes")

        status = page.locator("#fru-pdf-status").inner_text()
        assert status.strip(), "the PDF status line said nothing"
        print(f"status OK: {status.strip()!r}")

        # A bad address must be refused in the page, before anything is composed or sent.
        page.fill("#fru-share-to", "not-an-email")
        page.click("#fru-share-send")
        page.wait_for_selector("#fru-share-status:not([hidden])", timeout=10_000)
        share_status = page.locator("#fru-share-status").inner_text()
        assert "email" in share_status.lower(), share_status
        print(f"email validation OK: {share_status.strip()!r}")

        assert not errors, f"uncaught page errors: {errors}"
        browser.close()

    print("\nALL UI CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
