"""The MasterBuilder loading screen must paint with no assets, animate, clear itself, and be local
on the second load.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt`` — same rule as ``tools/generate_pwa_icons.py`` and Pillow. Install it
only when you want to run the check::

    pip install playwright && playwright install chromium
    python app.py                                   # in another shell, e.g. PORT=9021
    python tools/check_masterbuilder_loading.py http://127.0.0.1:9021

Four claims are made about this screen, and each one is a different way it could quietly stop
being true:

1. **It needs no assets.** Its CSS is inlined in the template, so it must render correctly even
   when ``masterbuilder.css`` never arrives at all. If someone "tidies" it into a stylesheet, the
   screen starts waiting on the very thing it exists to cover, and nothing else would notice —
   the page still looks fine once loaded.
2. **It is actually up while the app is still loading.** Asserted with the app's 109 KB script
   held back, which is exactly the condition it was added for.
3. **It animates, and it goes away.** A letter is measured at two moments and must have moved;
   the overlay must then be gone once the dashboard boots. A loading screen that outlives its app
   is worse than no loading screen.
4. **The second load is local.** After the first visit the page asks the platform service worker
   to keep its boot assets (``static/sw.js``, "App boot assets"), so the reload is done with every
   ``/masterbuilder/static/`` request **aborted at the network**. The page must still be styled and
   still boot — which it can only do from Cache Storage. The same step checks the opt-in is narrow:
   the app's vendored Speech SDK, which was never asked for, must not be in that cache.

Note the service worker needs a secure context; ``http://127.0.0.1`` qualifies, ``http://<lan-ip>``
does not, so run it against the loopback address.
"""

import sys
import time

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:9021").rstrip("/")
APP = f"{BASE}/masterbuilder"

LABEL = "Master Builder Loading"
CSS_URL = "/masterbuilder/static/css/masterbuilder.css"
JS_URL = "/masterbuilder/static/js/masterbuilder.js"
VENDOR_URL = "/masterbuilder/static/vendor/speech.sdk.bundle-min.js"

failures: list[str] = []
notes: list[str] = []


def check(ok: bool, label: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' — ' + detail) if detail else ''}")
    if not ok:
        failures.append(f"{label}{(' — ' + detail) if detail else ''}")


def overlay_state(page) -> dict:
    return page.evaluate(
        """() => {
          const el = document.getElementById('mb-loading');
          if (!el) return {present: false};
          const cs = getComputedStyle(el);
          const box = el.getBoundingClientRect();
          const letters = Array.from(el.querySelectorAll('.mb-loading-ch'));
          const first = letters[0] ? getComputedStyle(letters[0]) : null;
          return {
            present: true,
            hidden: el.hasAttribute('hidden'),
            display: cs.display,
            opacity: parseFloat(cs.opacity),
            position: cs.position,
            zIndex: cs.zIndex,
            width: Math.round(box.width),
            height: Math.round(box.height),
            letters: letters.length,
            text: letters.map((n) => n.textContent).join('').replace(/\\u00a0/g, ' '),
            srText: (el.querySelector('.mb-loading-sr') || {}).textContent || '',
            letterAnimation: first ? first.animationName : null,
            letterTop: letters[3] ? letters[3].getBoundingClientRect().top : null,
          };
        }"""
    )


def run() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 393, "height": 852})
        page = context.new_page()

        # --- 1 + 2. No assets, and up while the app is still loading ------------------------------
        # The stylesheet is refused outright and the script is held back, so whatever is on screen
        # here came from the inlined CSS and nothing else.
        print("\n1/2. paints with no stylesheet, while the app script is still in flight")
        page.route(f"**{CSS_URL}", lambda route: route.abort())
        page.route(f"**{JS_URL}", lambda route: (time.sleep(2.0), route.continue_())[-1])

        page.goto(APP, wait_until="commit")
        page.wait_for_selector("#mb-loading", state="attached", timeout=10_000)
        early = overlay_state(page)

        check(early.get("present"), "the loading screen exists")
        check(not early.get("hidden") and early.get("opacity", 0) > 0.9,
              "it is visible while the app is loading",
              f"hidden={early.get('hidden')} opacity={early.get('opacity')}")
        check(early.get("position") == "fixed" and early.get("width", 0) >= 380
              and early.get("height", 0) >= 800,
              "it covers the viewport with no stylesheet at all",
              f"{early.get('width')}x{early.get('height')} {early.get('position')}")
        check(early.get("text") == LABEL, f"it reads {LABEL!r}", repr(early.get("text")))
        check(early.get("srText", "").strip() == LABEL,
              "it carries the same text as its accessible name", repr(early.get("srText")))
        check(early.get("letters") == len(LABEL),
              "every character is its own animated span", f"{early.get('letters')} spans")

        # --- 3. It animates, then clears --------------------------------------------------------
        print("\n3. the text animates, and the screen clears once the dashboard boots")
        check(bool(early.get("letterAnimation")) and early["letterAnimation"] != "none",
              "the letters carry a running animation", str(early.get("letterAnimation")))

        tops = []
        for _ in range(14):
            state = overlay_state(page)
            if state.get("letterTop") is not None and not state.get("hidden"):
                tops.append(round(state["letterTop"], 2))
            page.wait_for_timeout(80)
        moved = (max(tops) - min(tops)) if len(tops) > 1 else 0
        check(moved > 0.5, "a letter actually moves on screen",
              f"{moved:.2f}px of travel across {len(tops)} samples")

        page.unroute(f"**{JS_URL}")
        page.wait_for_function(
            "() => { const el = document.getElementById('mb-loading');"
            "return el && el.hasAttribute('hidden'); }",
            timeout=20_000,
        )
        check(True, "it clears itself once the app has booted")

        # --- 4. The second load is local --------------------------------------------------------
        print("\n4. boot assets are kept locally, and only the ones the app asked for")
        page.unroute(f"**{CSS_URL}")
        page.goto(APP, wait_until="load")
        page.wait_for_function(
            """() => caches.open('proto-boot-v1')
                 .then((c) => c.keys())
                 .then((k) => k.length >= 2)""",
            timeout=20_000,
        )
        cached = page.evaluate(
            """() => caches.open('proto-boot-v1')
                 .then((c) => c.keys())
                 .then((k) => k.map((r) => new URL(r.url).pathname))"""
        )
        notes.append("cached: " + ", ".join(sorted(cached)))
        check(CSS_URL in cached, "the render-blocking stylesheet is cached", str(cached))
        check(JS_URL in cached, "the dashboard script is cached", str(cached))
        check(VENDOR_URL not in cached,
              "an asset the app never asked for is NOT cached", str(cached))

        # Now cut the network for every per-app asset. Anything that still works is local.
        blocked: list[str] = []

        def deny(route):
            blocked.append(route.request.url)
            route.abort()

        page.route("**/masterbuilder/static/**", deny)
        page.goto(APP, wait_until="load")
        page.wait_for_selector("#mb-loading", state="attached", timeout=10_000)
        page.wait_for_function(
            "() => { const el = document.getElementById('mb-loading');"
            "return el && el.hasAttribute('hidden'); }",
            timeout=20_000,
        )
        # `main.mb`'s max-width is set only by masterbuilder.css, so anything other than the initial
        # `none` proves the stylesheet was served locally. Its value is a `min()` expression, which
        # Chromium reports back verbatim — hence the substring rather than a number.
        styled = page.evaluate(
            "() => { const mb = document.querySelector('main.mb');"
            "return mb ? getComputedStyle(mb).maxWidth : null; }"
        )
        check(bool(styled) and styled != "none" and "704px" in styled,
              "the stylesheet applied with the network cut", f"main.mb max-width={styled!r}")

        # A behaviour only masterbuilder.js can produce: nothing else binds the tab buttons, so if
        # the Queue panel unhides on a click, the 109 KB script really did run from the cache.
        page.click("#mb-tab-queue")
        queue_open = page.evaluate(
            "() => { const el = document.getElementById('mb-panel-queue');"
            "return !!el && !el.hidden; }"
        )
        check(queue_open, "the dashboard script really ran, from cache",
              "clicking Queue opened its panel" if queue_open else "the tab did nothing")

        check(not blocked, "no per-app asset touched the network at all",
              f"{len(blocked)} request(s) reached the network: {blocked[:3]}")

        browser.close()


if __name__ == "__main__":
    print(f"MasterBuilder loading screen — {APP}")
    run()
    for note in notes:
        print(f"\n  note: {note}")
    if failures:
        print(f"\nFAILED ({len(failures)}):")
        for item in failures:
            print(f"  - {item}")
        raise SystemExit(1)
    print("\nAll checks passed.")
