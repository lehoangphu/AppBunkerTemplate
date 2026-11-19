"""The loading screen must paint before the app stylesheet arrives, and must never trap the user.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt`` — same rule as ``tools/check_masterbuilder_layout.py``. Install it only
when you want to run the check::

    pip install playwright && playwright install chromium
    python app.py                                   # in another shell, e.g. PORT=9003
    python tools/check_masterbuilder_paint.py http://127.0.0.1:9003

This is the *second* half of the loading-screen job, and it exists because the first half looked
finished and was not. The screen itself was added with its CSS and markup inlined, precisely so it
would depend on no other asset — and reopening the app was still a blank couple of seconds.

The reason is one property of the platform, not of the screen: ``masterbuilder.css`` was linked as
an ordinary render-blocking stylesheet, and a render-blocking stylesheet blocks first paint for the
**whole document**. The inlined screen was in the DOM, fully styled, and unpaintable — the browser
had nowhere to draw it until 33 KB of app stylesheet arrived. Caching that stylesheet after the
first load (which the boot cache does) shortens the wait but does not remove it, because the paint
is still gated on it, now via a service worker that must itself boot first.

So the stylesheet is fetched without blocking rendering, and this check pins the two things that
follow from it:

  1. first contentful paint beats the stylesheet, i.e. the screen is on glass while the app's CSS
     is still in flight;
  2. the screen is only lifted once that stylesheet has genuinely applied — it sets ``--mb-css`` —
     because uncovering earlier would reveal the unstyled page it exists to hide.

Waiting on the stylesheet creates one new way to fail: a stylesheet that never arrives would leave
the screen up forever. The last case blocks it outright and asserts the 12 s failsafe still frees
the app. A loading screen must never be able to become the outage.
"""

import sys
import time

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:9003").rstrip("/")
URL = f"{BASE}/masterbuilder"

# Long enough that a stylesheet-blocked first paint is unmistakable rather than a timing argument.
CSS_DELAY_SECONDS = 2.0
# The page's own failsafe is 12 s; allow for it plus the exit animation.
FAILSAFE_WAIT_MS = 16_000

failures: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        failures.append(message)


def timings(page):
    return page.evaluate(
        """() => {
          const fcp = performance.getEntriesByType('paint')
            .find(p => p.name === 'first-contentful-paint');
          const css = performance.getEntriesByType('resource')
            .find(r => r.name.includes('masterbuilder.css'));
          return {
            fcp: fcp ? fcp.startTime : null,
            cssEnd: css ? css.responseEnd : null,
            blocking: css ? (css.renderBlockingStatus || 'unknown') : null,
          };
        }"""
    )


def run(playwright):
    browser = playwright.chromium.launch()

    # --- 1. A slow stylesheet must not hold up the loading screen ---------------------------------
    context = browser.new_context()
    page = context.new_page()
    page.route(
        "**/masterbuilder/static/css/masterbuilder.css*",
        lambda route: (time.sleep(CSS_DELAY_SECONDS), route.continue_())[-1],
    )
    page.goto(URL, wait_until="commit")

    # The stylesheet is still two seconds out. The loading screen has to be on screen already —
    # this is precisely the window the user spent looking at a blank app.
    page.wait_for_selector("#mb-loading", state="visible", timeout=1500)
    loading = page.locator("#mb-loading")
    box = loading.bounding_box()
    viewport = page.viewport_size
    check(
        box is not None
        and box["width"] >= viewport["width"] - 1
        and box["height"] >= viewport["height"] - 1,
        "the loading screen does not cover the viewport, so the unstyled page shows through",
    )
    check(
        page.locator("#mb-loading .mb-loading-ch").count() > 0,
        "the loading screen's animated wordmark did not render",
    )

    page.wait_for_load_state("load")
    seen = timings(page)
    check(
        seen["blocking"] != "blocking",
        f"masterbuilder.css is still render-blocking ({seen['blocking']}) — "
        "nothing can paint before it arrives, including the loading screen",
    )
    check(
        seen["fcp"] is not None and seen["cssEnd"] is not None and seen["fcp"] < seen["cssEnd"],
        f"first paint ({seen['fcp']}ms) did not beat the stylesheet ({seen['cssEnd']}ms)",
    )

    # …and the screen must not lift until the stylesheet has actually applied.
    page.wait_for_selector("#mb-loading[hidden]", state="attached", timeout=10_000)
    check(
        page.evaluate(
            "() => getComputedStyle(document.documentElement)"
            ".getPropertyValue('--mb-css').trim() === '1'"
        ),
        "the app stylesheet never applied, so the screen was lifted over an unstyled page",
    )
    check(
        page.locator(".mb-tabs").is_visible(),
        "the app itself is not visible after the loading screen was dismissed",
    )
    gap_ms = round(seen["cssEnd"] - seen["fcp"])
    context.close()

    # --- 2. A stylesheet that never arrives must not trap the user --------------------------------
    context = browser.new_context()
    page = context.new_page()
    page.route("**/masterbuilder/static/css/masterbuilder.css*", lambda route: route.abort())
    page.goto(URL, wait_until="commit")
    page.wait_for_selector("#mb-loading", state="visible", timeout=1500)
    page.wait_for_selector("#mb-loading[hidden]", state="attached", timeout=FAILSAFE_WAIT_MS)
    check(
        page.locator(".mb-tabs").count() == 1,
        "the app is unreachable after the stylesheet failed to load",
    )
    context.close()

    browser.close()
    return gap_ms


with sync_playwright() as playwright:
    gap = run(playwright)

if failures:
    print("FAIL")
    for failure in failures:
        print(f"  - {failure}")
    raise SystemExit(1)

print(
    f"OK - the loading screen is on screen {gap}ms before the app stylesheet, "
    "lifts only once it has applied, and releases the app even when it never arrives"
)
