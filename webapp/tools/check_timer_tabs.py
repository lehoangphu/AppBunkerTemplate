"""Timer — the timers belong to "Chuỗi hẹn giờ" and appear on no other tab.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_timer_tabs.py --base-url http://127.0.0.1:9002

Why this exists rather than a reading of the template
=====================================================

"Của bạn" and "Khám phá" are libraries of **chains**. A card in either names a chain and says how
many steps it has; the steps themselves are the chain tab's business. Both tabs were showing the
timer list anyway, and the markup gave no hint why: a stray ``</section>`` closed
``#tm-panel-chain`` before the list, so ``#tm-list``, its empty state, the total and the closing
words were *siblings* of the panel rather than children. Switching tabs hid the panel exactly as it
was written to, and the timers stayed on screen because nothing was ever hiding them.

That is invisible in a diff and invisible in the JS, which is why this check reads the rendered DOM
instead. It asserts the structural fact — the list is inside the panel — and then the behaviour it
is supposed to produce, because the first can hold while a later `display` rule quietly breaks the
second.

The pinned "＋ Thêm hẹn giờ / Lưu chuỗi" bar is the same bug in the one place a panel cannot reach:
it is ``position: fixed``, so it can never be inside the panel and has to be hidden by hand. Left
on, Add appends a timer to a chain the reader cannot see and Save saves a chain they are not looking
at. It also needs its own ``[hidden]`` rule, because ``display: flex`` beats the browser's
``[hidden] { display: none }`` — a trap this stylesheet has already been caught by twice.

Every check prints PASS/FAIL and the process exits non-zero on any failure.
"""

from __future__ import annotations

import argparse
import sys

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_results: list[tuple[bool, str, str]] = []


def check(number: int, name: str, ok: bool, detail: str = "") -> bool:
    _results.append((bool(ok), f"{number} {name}", detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {number} {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:9002")
    args = parser.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(f"{args.base_url}/timer", wait_until="domcontentloaded")
        page.wait_for_selector("#tm-panel-chain", timeout=60_000)

        # -- 1. the structural fact ----------------------------------------------------------------
        inside = page.evaluate(
            """() => {
                const panel = document.getElementById('tm-panel-chain');
                const ids = ['tm-list', 'tm-empty', 'tm-total'];
                const out = {};
                ids.forEach((id) => {
                    const el = document.getElementById(id);
                    out[id] = !!(el && panel && panel.contains(el));
                });
                const closing = document.querySelector('.tm-closing');
                out['closing'] = !!(closing && panel && panel.contains(closing));
                return out;
            }""")
        check(1, "the chain's own list, empty state, total and closing words live inside its panel",
              all(inside.values()),
              ", ".join(f"{k}={v}" for k, v in inside.items()))

        # -- 2. build a chain, so there is something that could leak --------------------------------
        page.click("#tm-add")
        page.wait_for_timeout(300)
        steps = page.evaluate("() => document.querySelectorAll('#tm-list > li').length")
        check(2, "a timer can be added on the chain tab", steps >= 1, f"{steps} timer(s)")

        def visible(selector: str) -> bool:
            return page.evaluate(
                """(sel) => {
                    const el = document.querySelector(sel);
                    if (!el) return false;
                    const r = el.getBoundingClientRect();
                    return r.width > 0 && r.height > 0
                        && getComputedStyle(el).display !== 'none'
                        && getComputedStyle(el).visibility !== 'hidden';
                }""", selector)

        check(3, "the timers are visible on Chuỗi hẹn giờ", visible("#tm-list"))
        check(4, "so is the pinned add/save bar", visible(".tm-addbar"))

        # -- 3. the behaviour, on both library tabs ------------------------------------------------
        for number, tab, label in ((5, "#tm-tab-yours", "Của bạn"),
                                   (7, "#tm-tab-explore", "Khám phá")):
            page.click(tab)
            page.wait_for_timeout(250)
            check(number, f"no timers on {label}", not visible("#tm-list"),
                  "the timer list is on screen" if visible("#tm-list") else "")
            check(number + 1, f"no chain-building bar on {label}", not visible(".tm-addbar"),
                  "the add/save bar is on screen" if visible(".tm-addbar") else "")

        # -- 4. and it all comes back -------------------------------------------------------------
        page.click("#tm-tab-chain")
        page.wait_for_timeout(250)
        check(9, "returning to Chuỗi hẹn giờ restores the chain and its bar",
              visible("#tm-list") and visible(".tm-addbar"))
        kept = page.evaluate("() => document.querySelectorAll('#tm-list > li').length")
        check(10, "the chain was not lost while the reader was away", kept == steps,
              f"{kept} timer(s), was {steps}")

        check(11, "no page errors throughout", not errors, "; ".join(errors[:2]))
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
