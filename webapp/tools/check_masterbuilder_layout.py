"""The queue pager must stay inside its card, at every page count and every phone viewport.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt`` — same rule as ``tools/generate_pwa_icons.py`` and Pillow. Install it
only when you want to run the check::

    pip install playwright && playwright install chromium
    python app.py                                   # in another shell, e.g. PORT=9014
    python tools/check_masterbuilder_layout.py http://127.0.0.1:9014

The bug this exists for: `renderPager` drew one button per page. `.mb-pager` is a flex row and
`.mb-tablewrap` is a flex item whose automatic minimum size is its content's, so at 28 pages the
buttons ran to **x = −223px** on an iPhone 15 Pro in landscape — off the left of the screen and
straight across the card border — while the pager element itself still measured a tidy 662px inside
a 704px card. That last detail is the trap: the flex *container* keeps its parent's width and lets
its children spill, so anything that measures the container sees nothing wrong. This measures the
controls.

It also pins the second half of the same defect family: `.mb` is a shrink-to-fit flex item that took
its max-content width, so on a 360px phone the whole app laid out at 596px and the page scrolled
sideways at *any* page count.
"""

import json
import sys

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:9014").rstrip("/")

# The viewports that matter: the reported one first. iPhone 15 Pro landscape and portrait, and a
# small Android portrait, all at DPR 3 the way a phone actually renders.
VIEWPORTS = [
    ("iPhone 15 Pro landscape", 852, 393),
    ("iPhone 15 Pro portrait", 393, 852),
    ("small Android portrait", 360, 800),
]

# Page counts: 1 (pager hidden), 3 (every page shown), 28 (the reported chart), 400 (paranoia).
PAGE_COUNTS = [1, 3, 28, 400]

MAX_CONTROLS = 7  # first, gap, current-1, current, current+1, gap, last


def board(pages: int, page: int) -> dict:
    item = {
        "taskId": "aaaaaaaabbbbbbbb",
        "title": "Fate Reader",
        "createdAt": "2026-08-10T09:00:00+00:00",
        "claimedAt": "2026-08-10T09:04:12+00:00",
        "completedAt": "2026-08-10T09:41:32+00:00",
        "payload": {
            "app": "Fate Reader",
            "instruction": "Audit and refactor the canonical engine.",
            "owner": "vy@doventures.vc",
            "taskTitle": "Audit and Refactor Fate Reader Canonical Engine",
        },
        "costUsd": 26.24,
        "costMeasured": True,
        "creditsUsed": 2623.73,
        "model": "claude-opus-5",
    }
    table = {"items": [item] * 5, "total": pages * 5, "page": page, "pages": pages, "perPage": 5}
    return {
        "counts": {"ready": pages * 5, "running": 2, "completed": pages * 5},
        "pending": dict(table),
        "running": dict(table),
        "completed": dict(table),
    }


def run() -> int:
    failures: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for label, width, height in VIEWPORTS:
            for pages in PAGE_COUNTS:
                # Middle page: the widest window, with a gap on both sides.
                page_no = max(1, pages // 2)
                context = browser.new_context(
                    viewport={"width": width, "height": height}, device_scale_factor=3
                )
                page = context.new_page()

                def handler(route, request, pages=pages, page_no=page_no):
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(board(pages, page_no)),
                    )

                page.route("**/masterbuilder/api/board*", handler)
                page.goto(f"{BASE}/masterbuilder/", wait_until="domcontentloaded")
                page.click("#mb-tab-queue")
                page.wait_for_selector("#mb-panel-queue:not([hidden])")
                page.wait_for_timeout(1200)

                for boardname in ("pending", "running", "completed"):
                    box = page.evaluate(
                        """(name) => {
                            const pager = document.querySelector('[data-pager="' + name + '"]');
                            const wrap = pager.closest('.mb-tablewrap');
                            const card = pager.closest('.mb-card');
                            const cs = getComputedStyle(card);
                            const cr = card.getBoundingClientRect();
                            // Measure the CONTROLS, not the pager box. A flex container keeps its
                            // parent's width and lets its children spill out of it, so the
                            // container's own rect says nothing at all about the overflow — which
                            // is exactly how this shipped: the pager measured 662px wide inside a
                            // 704px card while its buttons ran to −223px, straight off the screen.
                            const kids = [...pager.children];
                            const rects = kids.map((k) => k.getBoundingClientRect());
                            return {
                                controls: pager.querySelectorAll('.mb-page').length,
                                gaps: pager.querySelectorAll('.mb-page-gap').length,
                                pagerLeft: rects.length ? Math.min(...rects.map((r) => r.left)) : cr.left,
                                pagerRight: rects.length ? Math.max(...rects.map((r) => r.right)) : cr.right,
                                cardLeft: cr.left + parseFloat(cs.paddingLeft),
                                cardRight: cr.right - parseFloat(cs.paddingRight),
                                wrapScroll: wrap.scrollWidth, wrapClient: wrap.clientWidth,
                                docScroll: document.documentElement.scrollWidth,
                                docClient: document.documentElement.clientWidth,
                            };
                        }""",
                        boardname,
                    )
                    where = f"{label} @ {pages} pages / {boardname}"
                    # Half a pixel of slack for sub-pixel rounding at DPR 3.
                    if box["controls"]:
                        if box["pagerLeft"] < box["cardLeft"] - 0.5:
                            failures.append(
                                f"{where}: pager escapes the card on the left "
                                f"({box['pagerLeft']:.1f} < {box['cardLeft']:.1f})"
                            )
                        if box["pagerRight"] > box["cardRight"] + 0.5:
                            failures.append(
                                f"{where}: pager escapes the card on the right "
                                f"({box['pagerRight']:.1f} > {box['cardRight']:.1f})"
                            )
                    if box["wrapScroll"] > box["wrapClient"] + 0.5:
                        failures.append(
                            f"{where}: table wrapper overflows its own box "
                            f"({box['wrapScroll']} > {box['wrapClient']})"
                        )
                    if box["docScroll"] > box["docClient"] + 0.5:
                        failures.append(
                            f"{where}: page scrolls sideways "
                            f"({box['docScroll']} > {box['docClient']})"
                        )
                    expected = 0 if pages <= 1 else min(pages, MAX_CONTROLS)
                    if box["controls"] > expected:
                        failures.append(
                            f"{where}: {box['controls']} page buttons, at most {expected} allowed"
                        )
                    if pages <= 1 and box["controls"]:
                        failures.append(f"{where}: pager drawn for a single page")
                    if pages == 3 and box["controls"] != 3:
                        failures.append(
                            f"{where}: {box['controls']} buttons — every page must show when few"
                        )
                    if pages == 28 and box["gaps"] != 2:
                        failures.append(
                            f"{where}: {box['gaps']} gap markers, expected 2 in the middle"
                        )
                context.close()
        browser.close()

    if failures:
        print("FAIL")
        for line in failures:
            print("  -", line)
        return 1
    print(
        f"OK — pager stays inside its card at {len(VIEWPORTS)} viewports × "
        f"{len(PAGE_COUNTS)} page counts × 3 boards, controls bounded at {MAX_CONTROLS}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
