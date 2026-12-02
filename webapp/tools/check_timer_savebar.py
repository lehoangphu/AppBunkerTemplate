"""Timer — prove "Lưu chuỗi" sits beside "Thêm hẹn giờ" in the pinned bar and never scrolls away.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_timer_savebar.py --base-url http://127.0.0.1:9002

Why this exists rather than a reading of the template. Save used to close the chain panel — under
the timer list, under the closing words — so on any chain worth saving it was below the fold and
finishing meant scrolling past the whole chain to find the button. "Put it in the bar next to Add
and fix it there" is one line to ask for and has several ways of being quietly wrong, none of them
visible in the markup:

* the button being *in* the bar but on its own line, so the bar is two rows tall and eats the screen
  on a phone — the ask is explicitly "to the right of" Add;
* the bar not actually being fixed, which looks identical until the page is long enough to scroll;
* the two labels not fitting side by side on a narrow phone, so one of them wraps and the bar grows
  — a fixed bar that changes height moves the thing it was pinned to keep still;
* the room reserved under the bar no longer matching it, which traps the last timer of a chain (and
  the closing words) permanently underneath;
* the save *status* being left behind where the button used to be. It is the only thing that says
  "Đã lưu" or why a save was refused, and a message that needs scrolling to reach is a message that
  reads as no response at all.

Every check below is geometry read from a real layout, not a string in a file.
"""

from __future__ import annotations

import argparse
import sys

from playwright.sync_api import sync_playwright

FAILURES: list[str] = []

# Long enough that the chain cannot fit on one screen — the whole point of pinning the button.
LONG_CHAIN = [{"label": f"Bước {i + 1}", "seconds": 120, "intro": ""} for i in range(12)]


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def open_page(browser, base_url: str, width: int = 420, lang: str = "vi"):
    page = browser.new_page(viewport={"width": width, "height": 820})
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-save-name")
    page.evaluate(
        """([chain, lang]) => {
            localStorage.setItem("timer-chain", JSON.stringify(chain));
            localStorage.setItem("timer-lang", lang);
        }""",
        [LONG_CHAIN, lang],
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-save")
    page.wait_for_selector(".tm-item")
    return page


def geometry(page):
    return page.evaluate(
        """() => {
            const add  = document.getElementById("tm-add").getBoundingClientRect();
            const save = document.getElementById("tm-save").getBoundingClientRect();
            const bar  = document.querySelector(".tm-addbar").getBoundingClientRect();
            return {
              add:  {x: add.x,  y: add.y,  w: add.width,  h: add.height,  right: add.right,  bottom: add.bottom},
              save: {x: save.x, y: save.y, w: save.width, h: save.height, right: save.right, bottom: save.bottom},
              bar:  {y: bar.y, h: bar.height, bottom: bar.bottom},
              inBar: document.querySelector(".tm-addbar").contains(document.getElementById("tm-save")),
              position: getComputedStyle(document.querySelector(".tm-addbar")).position,
              viewport: {w: window.innerWidth, h: window.innerHeight},
              scrollY: window.scrollY,
              docHeight: document.documentElement.scrollHeight,
            };
        }"""
    )


def test_side_by_side(browser, base_url: str) -> None:
    print("\n1. Save sits in the pinned bar, to the right of Add")
    page = open_page(browser, base_url)
    g = geometry(page)

    check("the save button is inside the pinned bar", g["inBar"] is True)
    check("the bar is fixed", g["position"] == "fixed", g["position"])
    # "Beside", not "under": the two share a row, so their vertical extents overlap.
    same_row = g["save"]["y"] < g["add"]["bottom"] and g["add"]["y"] < g["save"]["bottom"]
    check("they share one row", same_row,
          f"add y={g['add']['y']:.0f}..{g['add']['bottom']:.0f} save y={g['save']['y']:.0f}..{g['save']['bottom']:.0f}")
    check("Save is to the right of Add", g["save"]["x"] >= g["add"]["right"] - 0.5,
          f"add.right={g['add']['right']:.0f} save.x={g['save']['x']:.0f}")
    # One row of buttons plus the bar's own padding. Two rows would be ~2x this and is the failure
    # the "beside" wording exists to rule out.
    check("the bar is a single row", g["bar"]["h"] <= g["add"]["h"] + 40,
          f"bar={g['bar']['h']:.0f}px button={g['add']['h']:.0f}px")
    check("neither button overflows the screen",
          g["add"]["x"] >= -0.5 and g["save"]["right"] <= g["viewport"]["w"] + 0.5,
          f"{g['add']['x']:.0f}..{g['save']['right']:.0f} of {g['viewport']['w']}")
    check("both keep a 44px touch target",
          g["add"]["h"] >= 43.5 and g["save"]["h"] >= 43.5,
          f"add={g['add']['h']:.0f} save={g['save']['h']:.0f}")
    page.close()


def test_always_visible(browser, base_url: str) -> None:
    print("\n2. It is on screen at the top of a long chain, and still there at the bottom")
    page = open_page(browser, base_url)
    g = geometry(page)
    check("the page really is longer than one screen",
          g["docHeight"] > g["viewport"]["h"] + 100,
          f"doc={g['docHeight']} viewport={g['viewport']['h']}")
    check("Save is on screen without scrolling at all",
          0 <= g["save"]["y"] and g["save"]["bottom"] <= g["viewport"]["h"] + 0.5,
          f"y={g['save']['y']:.0f}..{g['save']['bottom']:.0f}")

    page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(150)
    after = geometry(page)
    check("the page did scroll", after["scrollY"] > 100, f"scrollY={after['scrollY']:.0f}")
    check("Save is still on screen at the foot of the chain",
          after["save"]["bottom"] <= after["viewport"]["h"] + 0.5 and after["save"]["y"] >= 0,
          f"y={after['save']['y']:.0f}..{after['save']['bottom']:.0f}")
    check("…and it has not moved",
          abs(after["save"]["y"] - g["save"]["y"]) < 1.0,
          f"{g['save']['y']:.0f} -> {after['save']['y']:.0f}")
    check("the bar is still pinned to the bottom edge",
          abs(after["bar"]["bottom"] - after["viewport"]["h"]) < 1.0,
          f"bar.bottom={after['bar']['bottom']:.0f} viewport={after['viewport']['h']}")

    # Nothing may be trapped underneath it. The last thing on the panel is the closing words.
    trapped = page.evaluate(
        """() => {
            const bar  = document.querySelector(".tm-addbar").getBoundingClientRect();
            const last = document.querySelector(".tm-closing").getBoundingClientRect();
            return {lastBottom: last.bottom, barTop: bar.y};
        }"""
    )
    check("nothing is trapped under the bar at the foot of the page",
          trapped["lastBottom"] <= trapped["barTop"] + 0.5,
          f"content ends {trapped['lastBottom']:.0f}, bar starts {trapped['barTop']:.0f}")
    page.close()


def test_note_travels_with_it(browser, base_url: str) -> None:
    print("\n3. The save status came with the button")
    page = open_page(browser, base_url)
    empty = page.evaluate(
        """() => {
            const n = document.getElementById("tm-save-note");
            return {
              inBar: document.querySelector(".tm-addbar").contains(n),
              text: n.textContent,
              display: getComputedStyle(n).display,
            };
        }"""
    )
    check("the note lives in the bar too", empty["inBar"] is True)
    check("an empty note takes no room", empty["display"] == "none" and empty["text"] == "",
          empty["display"])

    before = geometry(page)
    # Not signed in locally, so this is the refusal path — which is exactly the message that used to
    # be written to a line of text below the fold.
    page.click("#tm-save")
    page.wait_for_timeout(200)
    spoke = page.evaluate(
        """() => {
            const n = document.getElementById("tm-save-note");
            const r = n.getBoundingClientRect();
            return {text: n.textContent.trim(), y: r.y, bottom: r.bottom,
                    h: window.innerHeight, live: n.getAttribute("aria-live")};
        }"""
    )
    check("pressing Save says something", len(spoke["text"]) > 0, spoke["text"])
    check("…and it is on screen where the button is",
          0 <= spoke["y"] and spoke["bottom"] <= spoke["h"] + 0.5,
          f"y={spoke['y']:.0f}..{spoke['bottom']:.0f} of {spoke['h']}")
    check("…and it is announced", spoke["live"] == "polite", str(spoke["live"]))

    after = geometry(page)
    check("the buttons stay on screen when the note appears",
          after["save"]["bottom"] <= after["viewport"]["h"] + 0.5 and after["save"]["y"] >= 0,
          f"y={after['save']['y']:.0f}..{after['save']['bottom']:.0f}")
    # The bar is anchored by its bottom edge, so a message grows it *upwards* and the row does not
    # move. That matters more than it sounds: the note lands the moment Save is pressed, and a
    # button that jumps out from under the finger that just pressed it is a misfire waiting to
    # happen — on the retry the user makes because they think the first tap missed.
    check("the buttons do not move under the finger that just pressed them",
          abs(after["save"]["y"] - before["save"]["y"]) < 1.0
          and abs(after["add"]["y"] - before["add"]["y"]) < 1.0,
          f"save {before['save']['y']:.0f} -> {after['save']['y']:.0f}")
    check("the note opened above the row, inside the bar",
          spoke["bottom"] <= after["save"]["y"] + 0.5,
          f"note ends {spoke['bottom']:.0f}, buttons start {after['save']['y']:.0f}")

    # The bar is now taller than it was when the room under it was reserved. Reserving for the short
    # state traps the foot of the chain precisely when a message is on screen telling the user
    # something is wrong with it.
    page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(150)
    room = page.evaluate(
        """() => {
            const bar  = document.querySelector(".tm-addbar").getBoundingClientRect();
            const last = document.querySelector(".tm-closing").getBoundingClientRect();
            return {lastBottom: last.bottom, barTop: bar.y, barH: bar.height};
        }"""
    )
    check("the room reserved under the bar covers it with a message showing",
          room["lastBottom"] <= room["barTop"] + 0.5,
          f"content ends {room['lastBottom']:.0f}, bar ({room['barH']:.0f}px) starts {room['barTop']:.0f}")
    page.close()


def test_narrow_phone(browser, base_url: str) -> None:
    print("\n4. Both labels fit side by side on the narrowest phone, in both languages")
    for lang in ("vi", "en"):
        page = open_page(browser, base_url, width=320, lang=lang)
        g = geometry(page)
        wrapped = page.evaluate(
            """() => {
                const one = (el) => el.getClientRects().length;
                return {
                  add: one(document.getElementById("tm-add")),
                  save: one(document.getElementById("tm-save")),
                  addScroll: document.getElementById("tm-add").scrollWidth,
                  addClient: document.getElementById("tm-add").clientWidth,
                  saveScroll: document.getElementById("tm-save").scrollWidth,
                  saveClient: document.getElementById("tm-save").clientWidth,
                };
            }"""
        )
        check(f"[{lang}] they still share one row at 320px",
              g["save"]["y"] < g["add"]["bottom"] and g["add"]["y"] < g["save"]["bottom"],
              f"add y={g['add']['y']:.0f} save y={g['save']['y']:.0f}")
        check(f"[{lang}] the bar is still one row at 320px",
              g["bar"]["h"] <= g["add"]["h"] + 40, f"{g['bar']['h']:.0f}px")
        check(f"[{lang}] neither label is clipped",
              wrapped["addScroll"] <= wrapped["addClient"] + 1
              and wrapped["saveScroll"] <= wrapped["saveClient"] + 1,
              f"add {wrapped['addScroll']}/{wrapped['addClient']} save {wrapped['saveScroll']}/{wrapped['saveClient']}")
        check(f"[{lang}] nothing runs off the right edge",
              g["save"]["right"] <= g["viewport"]["w"] + 0.5,
              f"{g['save']['right']:.0f} of {g['viewport']['w']}")
        page.close()


def test_old_place_is_empty(browser, base_url: str) -> None:
    print("\n5. The old save block at the foot of the panel is gone")
    page = open_page(browser, base_url)
    left = page.evaluate(
        """() => ({
            oldBlocks: document.querySelectorAll(".tm-save, .tm-save-actions").length,
            saveButtons: document.querySelectorAll("#tm-save, .tm-btn-save").length,
            inChainPanel: document.getElementById("tm-panel-chain")
                            .contains(document.getElementById("tm-save")),
        })"""
    )
    check("no leftover save block in the chain panel", left["oldBlocks"] == 0, str(left["oldBlocks"]))
    check("there is exactly one save button", left["saveButtons"] == 1, str(left["saveButtons"]))
    check("and it is no longer inside the scrolling panel", left["inChainPanel"] is False)
    page.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:9002")
    args = parser.parse_args()

    # The messages this file quotes back are Vietnamese, and a Windows console is cp1252 by default.
    # Without this the script dies inside `print` on a *passing* check, which reads as a failure of
    # the thing being tested.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):  # pragma: no cover - a stream that cannot be reconfigured
        pass

    print(f"Timer save bar checks against {args.base_url}")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_side_by_side(browser, args.base_url)
            test_always_visible(browser, args.base_url)
            test_note_travels_with_it(browser, args.base_url)
            test_narrow_phone(browser, args.base_url)
            test_old_place_is_empty(browser, args.base_url)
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
