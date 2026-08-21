"""Timer — the running timer is brought on screen as the chain moves through the list.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_timer_autoscroll.py --base-url http://127.0.0.1:9002

Why this exists
===============

The countdown itself never leaves — the run head is ``position: sticky``. The **list** is where a
reader sees *which* timer that is, what it says and what is coming next, and on any chain longer
than a screen the highlight walks off the bottom and stays there. The chain then advances silently
below the fold and following it means scrolling by hand every few minutes, which is the one thing a
hands-free timer exists not to make you do.

That is a property no reading of the markup can settle, because it is about where the page is
scrolled to at a moment in time. So this drives the real page and measures the geometry.

The clock is the interesting part of the harness. Each added timer is a minute long, so a real-time
run of this chain would take ten; instead ``Date.now`` is patched from an init script — before the
app loads, so nothing has captured the original — and the test moves ``window.__offset`` forward one
step at a time. The app's own repaint interval then walks the chain exactly as it would have.

Every check prints PASS/FAIL and the process exits non-zero on any failure.
"""

from __future__ import annotations

import argparse
import sys

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

#: A newly added timer is 60s (``addStep``'s default), so this clears one step and no more. Walking
#: one step per advance is the whole point: a single jump to the end would prove nothing about what
#: the reader sees on the way.
STEP_MS = 61_000

#: Enough timers that the list is certainly taller than a phone screen. Check 2 measures that rather
#: than trusting it, because a chain that fits on screen would pass every later check by accident.
STEPS = 10

CLOCK = """
window.__offset = 0;
const __real = Date.now.bind(Date);
Date.now = function () { return __real() + (window.__offset || 0); };
"""

_results: list[tuple[bool, str, str]] = []


def check(number: int, name: str, ok: bool, detail: str = "") -> bool:
    _results.append((bool(ok), f"{number} {name}", detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {number} {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


CURRENT_JS = """() => {
    const el = document.querySelector('#tm-list > li.is-current');
    if (!el) return null;
    const r = el.getBoundingClientRect();
    const items = Array.from(document.querySelectorAll('#tm-list > li'));
    const head = document.querySelector('.tm-run');
    const bar = document.querySelector('.tm-addbar');
    return {
        index: items.indexOf(el),
        top: r.top,
        bottom: r.bottom,
        viewport: window.innerHeight,
        scrollY: window.scrollY,
        // The two things that eat the ends of the screen, so "on screen" can mean "actually
        // visible" rather than "inside the window and underneath the furniture".
        headBottom: head ? head.getBoundingClientRect().bottom : 0,
        barTop: bar && !bar.hidden ? bar.getBoundingClientRect().top : window.innerHeight,
    };
}"""


def visible(info: dict) -> bool:
    """The *start* of the current timer is in the band between the run head and the pinned bar.

    Its start, not merely some part of it: the label and the countdown are at the top of an item, so
    a timer whose first line is behind the sticky head is not one the reader can see, however much
    of its tail is on screen. A small tolerance absorbs sub-pixel layout and the smooth scroll
    settling.
    """
    if info is None:
        return False
    return (info["top"] >= info["headBottom"] - 4
            and info["top"] <= info["barTop"] - 40)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:9002")
    args = parser.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 720})
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.add_init_script(CLOCK)
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{args.base_url}/timer", wait_until="domcontentloaded")
        page.wait_for_selector("#tm-add", timeout=60_000)
        # Start from an empty chain. `localStorage.clear()` is not enough on its own — a fresh visit
        # is seeded with a starter chain whose timers are minutes long, and inheriting those makes
        # every advance below take an unpredictable number of steps. Removing them by hand leaves a
        # chain built entirely of `addStep`'s 60s default, which is what STEP_MS assumes.
        page.evaluate("() => window.localStorage.clear()")
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("#tm-add", timeout=60_000)
        for _ in range(40):
            removers = page.locator("#tm-list > li .tm-item-actions button")
            if removers.count() == 0:
                break
            removers.first.click()
            page.wait_for_timeout(90)
        left = page.evaluate("() => document.querySelectorAll('#tm-list > li').length")
        check(0, "the chain starts empty, so every timer below is the same length", left == 0,
              f"{left} left over")

        for _ in range(STEPS):
            page.click("#tm-add")
        page.wait_for_timeout(400)
        count = page.evaluate("() => document.querySelectorAll('#tm-list > li').length")
        check(1, "a chain long enough to scroll was built", count == STEPS, f"{count} timers")

        taller = page.evaluate(
            "() => document.documentElement.scrollHeight - window.innerHeight")
        check(2, "the page really is longer than one screen", taller > 400,
              f"{taller}px of scroll")

        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(150)
        page.click("#tm-start")
        page.wait_for_timeout(900)

        first = page.evaluate(CURRENT_JS)
        check(3, "the first timer is on screen when the chain starts",
              first is not None and first["index"] == 0 and visible(first),
              "" if first is None else f"step {first['index']}, top={first['top']:.0f}")

        # Walk the chain. Each advance is one step, and each is asserted on its own: a scroll that
        # happens once and then stops is exactly the regression this is here to catch.
        seen = []
        for expected in range(1, 6):
            page.evaluate(f"() => {{ window.__offset += {STEP_MS}; }}")
            page.wait_for_timeout(900)
            info = page.evaluate(CURRENT_JS)
            seen.append(None if info is None else (info["index"], round(info["scrollY"])))
            ok = info is not None and info["index"] == expected and visible(info)
            check(3 + expected,
                  f"step {expected + 1} is brought on screen when it starts",
                  ok,
                  "no current step" if info is None
                  else f"step {info['index'] + 1}, top={info['top']:.0f}, "
                       f"head={info['headBottom']:.0f}, bar={info['barTop']:.0f}, "
                       f"scrollY={info['scrollY']:.0f}")

        # The page must have *moved* — an item that was in view all along would satisfy every check
        # above on a chain that never scrolled at all.
        scrolls = [s for s in seen if s is not None]
        moved = len({s[1] for s in scrolls}) > 1
        check(9, "the page actually scrolled as the chain advanced", moved,
              f"scrollY: {[s[1] for s in scrolls]}")

        check(10, "no page errors throughout", not errors, "; ".join(errors[:2]))
        browser.close()

    passed = sum(1 for ok, _n, _d in _results if ok)
    print(f"\n{passed}/{len(_results)} checks passed")
    failed = [name for ok, name, _d in _results if not ok]
    if failed:
        print("FAILED: " + "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
