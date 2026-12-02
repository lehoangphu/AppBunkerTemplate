"""Timer — prove the full-screen toggles on both introduction boxes really work.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_timer_fullscreen.py --base-url http://127.0.0.1:8000

Why this exists rather than a reading of the source. "Make the box full screen" is one line of CSS
and several ways of being subtly useless, and none of them show up in the markup:

* the overlay opening **behind** something — the pinned add bar, the sticky run head, or the shared
  sign-in pill, all of which are already positioned and one of which sits at ``z-index: 50``;
* the textarea **not actually filling** the overlay, because a flex item's default
  ``min-height: auto`` stops it shrinking and its own ``min-height`` stops it growing;
* what was typed full screen **not being saved**, because the expanded box was a different element
  from the one the app listens to;
* Exit not restoring the page, or the scroll lock outliving the overlay — the worst failure of the
  set, because the user is then left on a page that cannot scroll and has nothing on top of it;
* the label staying "Full screen" while the box is expanded, or staying in the old language after a
  language switch.

The last one is what the redraw test pins down: every one of the chain's cards is rebuilt whenever
the language changes or a timer is added, which throws away the very textarea the overlay is
wrapped around.
"""

from __future__ import annotations

import argparse
import sys

from playwright.sync_api import sync_playwright

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def open_page(browser, base_url: str):
    page = browser.new_page(viewport={"width": 420, "height": 820})
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-intro-fs")
    page.evaluate(
        """() => {
            localStorage.setItem("timer-chain", JSON.stringify([
              {label: "Bước một", seconds: 90, intro: ""},
              {label: "Bước hai", seconds: 30, intro: ""},
            ]));
            localStorage.setItem("timer-intro", "");
            localStorage.setItem("timer-lang", "vi");
        }"""
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-intro-fs")
    page.wait_for_selector(".tm-item .tm-fs-toggle")
    return page


def overlay_state(page, container: str, box: str, button: str) -> dict:
    return page.evaluate(
        """([containerSel, boxSel, buttonSel]) => {
            const container = document.querySelector(containerSel);
            const box = document.querySelector(boxSel);
            const button = document.querySelector(buttonSel);
            const rect = container.getBoundingClientRect();
            const boxRect = box.getBoundingClientRect();
            const style = getComputedStyle(container);
            const mid = document.elementFromPoint(
              Math.round(boxRect.left + boxRect.width / 2),
              Math.round(boxRect.top + boxRect.height / 2));
            return {
              expanded: container.classList.contains("is-fullscreen"),
              bodyLocked: document.body.classList.contains("tm-fullscreen-open"),
              label: button.textContent,
              pressed: button.getAttribute("aria-pressed"),
              focused: document.activeElement === box,
              zIndex: style.zIndex,
              position: style.position,
              paddingTop: style.paddingTop,
              width: Math.round(rect.width),
              height: Math.round(rect.height),
              boxHeight: Math.round(boxRect.height),
              viewport: [window.innerWidth, window.innerHeight],
              topmostIsBox: mid === box,
              value: box.value,
            };
        }""",
        [container, box, button],
    )


def test_chain_intro(browser, base_url: str) -> None:
    print("\n1. The chain's introduction expands, saves what is typed, and comes back")
    page = open_page(browser, base_url)
    sel = ("#tm-intro-panel", "#tm-intro", "#tm-intro-fs")

    before = overlay_state(page, *sel)
    check("it starts collapsed", not before["expanded"], before["label"])
    check("the button offers full screen", before["label"] == "Toàn màn hình", before["label"])
    check("nothing is scroll-locked", not before["bodyLocked"])

    page.click("#tm-intro-fs")
    s = overlay_state(page, *sel)
    check("the panel is expanded", s["expanded"])
    check("the page behind is scroll-locked", s["bodyLocked"])
    check("the button now says Exit", s["label"] == "Thoát", s["label"])
    check("the button reports itself pressed", s["pressed"] == "true", str(s["pressed"]))
    check("the textarea takes focus", s["focused"])
    check("it is fixed to the viewport", s["position"] == "fixed", s["position"])
    check(
        "it fills the viewport",
        s["width"] == s["viewport"][0] and s["height"] == s["viewport"][1],
        f'{s["width"]}x{s["height"]} vs {s["viewport"]}',
    )
    check(
        "the textarea grows to most of that height",
        s["boxHeight"] > s["viewport"][1] * 0.55,
        f'box {s["boxHeight"]} of {s["viewport"][1]}',
    )
    check(
        "it is above the add bar, the run head and the sign-in pill",
        int(s["zIndex"] or 0) > 50,
        str(s["zIndex"]),
    )
    check("nothing is drawn on top of the textarea", s["topmostIsBox"])

    page.fill("#tm-intro", "Chào mừng bạn đến với buổi tập hôm nay.")
    stored = page.evaluate("() => localStorage.getItem('timer-intro')")
    check("what is typed full screen is saved", "Chào mừng" in (stored or ""), str(stored))

    page.click("#tm-intro-fs")
    after = overlay_state(page, *sel)
    check("Exit collapses it", not after["expanded"])
    check("Exit releases the scroll lock", not after["bodyLocked"])
    check("the button offers full screen again", after["label"] == "Toàn màn hình", after["label"])
    check("the button is no longer pressed", after["pressed"] == "false", str(after["pressed"]))
    check("the text survived", "Chào mừng" in after["value"], after["value"])
    check("focus stayed on the box", after["focused"])
    page.close()


def test_escape_exits(browser, base_url: str) -> None:
    print("\n2. Escape is a way out")
    page = open_page(browser, base_url)
    page.click("#tm-intro-fs")
    check("expanded", overlay_state(page, "#tm-intro-panel", "#tm-intro", "#tm-intro-fs")["expanded"])
    page.keyboard.press("Escape")
    s = overlay_state(page, "#tm-intro-panel", "#tm-intro", "#tm-intro-fs")
    check("Escape collapses it", not s["expanded"])
    check("Escape releases the scroll lock", not s["bodyLocked"])
    check("and the button is relabelled", s["label"] == "Toàn màn hình", s["label"])
    page.close()


def test_step_intro(browser, base_url: str) -> None:
    print("\n3. Each timer's own introduction gets the same toggle")
    page = open_page(browser, base_url)
    sel = (".tm-item:first-child .tm-item-intro",
           ".tm-item:first-child .tm-item-intro-box",
           ".tm-item:first-child .tm-fs-toggle")

    count = page.evaluate("() => document.querySelectorAll('.tm-item .tm-fs-toggle').length")
    check("every timer card has one", count == 2, str(count))
    check(
        "the label points at its own box",
        page.evaluate(
            """() => {
                const label = document.querySelector('.tm-item:first-child .tm-item-intro-label');
                const box = document.querySelector('.tm-item:first-child .tm-item-intro-box');
                return !!box.id && label.getAttribute('for') === box.id;
            }"""
        ),
    )

    page.click(".tm-item:first-child .tm-fs-toggle")
    s = overlay_state(page, *sel)
    check("the card's box is expanded", s["expanded"])
    check("it fills the viewport", s["height"] == s["viewport"][1], f'{s["height"]} vs {s["viewport"][1]}')
    check("the button says Exit", s["label"] == "Thoát", s["label"])
    check("the textarea takes focus", s["focused"])
    check("nothing is drawn on top of it", s["topmostIsBox"])

    page.fill(".tm-item:first-child .tm-item-intro-box", "Hãy thở đều và thả lỏng vai.")
    stored = page.evaluate("() => JSON.parse(localStorage.getItem('timer-chain'))[0].intro")
    check("what is typed full screen is saved to that step", "thở đều" in (stored or ""), str(stored))

    page.click(".tm-item:first-child .tm-fs-toggle")
    after = overlay_state(page, *sel)
    check("Exit collapses it", not after["expanded"])
    check("Exit releases the scroll lock", not after["bodyLocked"])
    check("the text survived", "thở đều" in after["value"], after["value"])
    page.close()


def test_redraw_releases_the_lock(browser, base_url: str) -> None:
    print("\n4. Redrawing the chain under an open overlay does not strand the page")
    page = open_page(browser, base_url)
    page.click(".tm-item:first-child .tm-fs-toggle")
    check("expanded", page.evaluate("() => !!document.querySelector('.tm-item-intro.is-fullscreen')"))
    # A language switch rebuilds every card, which throws away the textarea the overlay is wrapped
    # around. Clicked through the DOM rather than the mouse because the overlay covers the control.
    page.evaluate("() => document.querySelector('.tm-lang-btn[data-lang=\"en\"]').click()")
    stranded = page.evaluate(
        """() => ({
            overlays: document.querySelectorAll('.is-fullscreen').length,
            locked: document.body.classList.contains('tm-fullscreen-open'),
            scrollable: getComputedStyle(document.body).overflow,
        })"""
    )
    check("no overlay is left behind", stranded["overlays"] == 0, str(stranded["overlays"]))
    check("the scroll lock is released", not stranded["locked"])
    check("the page scrolls again", stranded["scrollable"] != "hidden", stranded["scrollable"])
    page.close()


def test_language(browser, base_url: str) -> None:
    print("\n5. The toggles follow the language, expanded or not")
    page = open_page(browser, base_url)
    page.click(".tm-lang-btn[data-lang='en']")
    labels = page.evaluate(
        "() => Array.from(document.querySelectorAll('.tm-fs-toggle')).map((b) => b.textContent)"
    )
    check("all three read Full screen in English", labels == ["Full screen"] * 3, str(labels))

    page.click("#tm-intro-fs")
    check(
        "expanded, it reads Exit",
        page.evaluate("() => document.getElementById('tm-intro-fs').textContent") == "Exit",
        page.evaluate("() => document.getElementById('tm-intro-fs').textContent"),
    )
    # Switching language while expanded must relabel it without collapsing it — the chain's panel is
    # static markup, so nothing redraws it and a stale label would simply stay on screen.
    page.evaluate("() => document.querySelector('.tm-lang-btn[data-lang=\"vi\"]').click()")
    s = overlay_state(page, "#tm-intro-panel", "#tm-intro", "#tm-intro-fs")
    check("it is still expanded", s["expanded"])
    check("and now reads Thoát", s["label"] == "Thoát", s["label"])
    page.close()


def test_safe_area(browser, base_url: str) -> None:
    print("\n6. The overlay keeps clear of the Dynamic Island and the home indicator")
    page = open_page(browser, base_url)
    page.click("#tm-intro-fs")
    # Chromium reports `env(safe-area-inset-*)` as 0 — there is no device to ask — so the tokens are
    # overridden and the surface is measured. That is only possible because the CSS uses
    # `var(--safe-top)` rather than an inline `env()`.
    moved = page.evaluate(
        """() => {
            const panel = document.getElementById("tm-intro-panel");
            const before = getComputedStyle(panel).paddingTop;
            const bottomBefore = getComputedStyle(panel).paddingBottom;
            document.documentElement.style.setProperty("--safe-top", "47px");
            document.documentElement.style.setProperty("--safe-bottom", "34px");
            const after = getComputedStyle(panel).paddingTop;
            const bottomAfter = getComputedStyle(panel).paddingBottom;
            return {
              top: [parseFloat(before), parseFloat(after)],
              bottom: [parseFloat(bottomBefore), parseFloat(bottomAfter)],
            };
        }"""
    )
    check(
        "the top padding grows with the top inset",
        moved["top"][1] - moved["top"][0] > 46,
        str(moved["top"]),
    )
    check(
        "the bottom padding grows with the bottom inset",
        moved["bottom"][1] - moved["bottom"][0] > 33,
        str(moved["bottom"]),
    )
    page.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    # Every label under test is Vietnamese, and a Windows console defaults to cp1252, which cannot
    # encode it — the run would die on the first `ừ` with a traceback that looks nothing like a
    # failing check.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):  # pragma: no cover - a stream that cannot be reconfigured
        pass

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_chain_intro(browser, args.base_url)
            test_escape_exits(browser, args.base_url)
            test_step_intro(browser, args.base_url)
            test_redraw_releases_the_lock(browser, args.base_url)
            test_language(browser, args.base_url)
            test_safe_area(browser, args.base_url)
        finally:
            browser.close()

    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) failed:")
        for name in FAILURES:
            print(f"  - {name}")
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
