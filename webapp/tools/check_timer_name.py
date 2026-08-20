"""Timer — prove the chain name is one self-saving box.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_timer_name.py --base-url http://127.0.0.1:8000

Why this exists rather than a reading of the markup. "One text box that saves itself" is a small
change with several ways of being quietly wrong, and none of them are visible in the template:

* a **second** naming control surviving somewhere — the old heading, the "Tên" label or the purpose
  box — so the panel still asks for two things and the ask was not actually done;
* the empty box showing nothing, or showing a placeholder that does **not** follow the language,
  which is the whole of "show *Chain name* when the field is empty";
* the name being kept only in the page, so closing the tab loses it — the field looks like it saves
  because the value is still on screen right up until the reload that proves it did not;
* saving on every keystroke instead of on blur, which reads the same on screen and is a different
  promise: the ask is that leaving the field is what commits it;
* the save button reading a *stale* name because the box still had focus and its edit was never
  committed — the one failure that writes the wrong thing to the database rather than losing it.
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


def open_page(browser, base_url: str, lang: str = "vi"):
    page = browser.new_page(viewport={"width": 420, "height": 820})
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-save-name")
    page.evaluate(
        """(lang) => {
            localStorage.setItem("timer-chain", JSON.stringify([
              {label: "Bước một", seconds: 90, intro: ""},
            ]));
            localStorage.removeItem("timer-name");
            localStorage.setItem("timer-lang", lang);
        }""",
        lang,
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-save-name")
    return page


def stored_name(page):
    return page.evaluate("() => localStorage.getItem('timer-name')")


def test_one_box_only(browser, base_url: str) -> None:
    print("\n1. The naming UI is a single text box")
    page = open_page(browser, base_url)
    shape = page.evaluate(
        """() => {
            const section = document.querySelector(".tm-name");
            return {
              inputs: section.querySelectorAll("input, textarea, select").length,
              headings: section.querySelectorAll("h1,h2,h3,label").length,
              purposeBox: !!document.getElementById("tm-save-purpose"),
              datalist: !!document.getElementById("tm-purposes"),
              type: document.getElementById("tm-save-name").type,
              fontPx: parseFloat(getComputedStyle(document.getElementById("tm-save-name")).fontSize),
              weight: getComputedStyle(document.getElementById("tm-save-name")).fontWeight,
              // What it has to stand out *from*: the box directly below it, which is the largest of
              // the ordinary fields on the panel.
              introPx: parseFloat(getComputedStyle(document.getElementById("tm-intro")).fontSize),
            };
        }"""
    )
    check("the name section holds exactly one field", shape["inputs"] == 1, str(shape["inputs"]))
    check("it has no heading and no separate label", shape["headings"] == 0, str(shape["headings"]))
    check("the purpose box is gone", not shape["purposeBox"])
    check("and so is its suggestion list", not shape["datalist"])
    check("the field is a plain text box", shape["type"] == "text", shape["type"])
    # A sub-16px input makes iOS zoom the page on focus, which the platform viewport lock cannot
    # prevent — see AGENTS.md. The box is the first thing anyone taps on this panel.
    check("it is at least 16px, so iOS does not zoom on focus", shape["fontPx"] >= 16, str(shape["fontPx"]))
    # The name is what the chain *is*, so it is the loudest thing on the panel rather than the first
    # of a column of identical boxes. Both halves are pinned: a size that is no longer bigger than
    # the field under it, or a weight that quietly reverts to normal, each undo the ask on their own.
    check("it is markedly larger than the ordinary fields", shape["fontPx"] >= shape["introPx"] * 1.25,
          f"{shape['fontPx']} vs {shape['introPx']}")
    check("and it is bold", int(shape["weight"]) >= 700, str(shape["weight"]))
    page.close()


def test_placeholder(browser, base_url: str) -> None:
    print("\n2. An empty box says what it is, in the current language")
    page = open_page(browser, base_url)
    state = page.evaluate(
        """() => {
            const box = document.getElementById("tm-save-name");
            return {value: box.value, placeholder: box.placeholder, aria: box.getAttribute("aria-label")};
        }"""
    )
    check("it starts empty", state["value"] == "", repr(state["value"]))
    check("it reads Tên chuỗi in Vietnamese", state["placeholder"] == "Tên chuỗi", state["placeholder"])
    check("and is labelled for a screen reader too", state["aria"] == "Tên chuỗi", str(state["aria"]))

    page.click(".tm-lang-btn[data-lang='en']")
    after = page.evaluate(
        """() => {
            const box = document.getElementById("tm-save-name");
            return {placeholder: box.placeholder, aria: box.getAttribute("aria-label")};
        }"""
    )
    check("it reads Chain name in English", after["placeholder"] == "Chain name", after["placeholder"])
    check("the label follows too", after["aria"] == "Chain name", str(after["aria"]))
    page.close()


def test_saves_on_leaving(browser, base_url: str) -> None:
    print("\n3. Editing after focusing, and saving on the way out")
    page = open_page(browser, base_url)
    page.click("#tm-save-name")
    focused = page.evaluate("() => document.activeElement === document.getElementById('tm-save-name')")
    check("clicking it gives it focus", focused)

    page.type("#tm-save-name", "  Yoga buổi sáng  ")
    # Not `is None`: hiding the page persists whatever is in the box, so a reload legitimately
    # leaves an empty string behind. What must not be there yet is the name being typed.
    check(
        "the typed name is not stored while the box still has focus",
        (stored_name(page) or "") == "",
        repr(stored_name(page)),
    )

    page.evaluate("() => document.getElementById('tm-save-name').blur()")
    check("leaving the box stores the name", stored_name(page) == "Yoga buổi sáng", str(stored_name(page)))
    check(
        "and the box shows it trimmed",
        page.input_value("#tm-save-name") == "Yoga buổi sáng",
        repr(page.input_value("#tm-save-name")),
    )
    check(
        "it says so",
        page.text_content("#tm-name-note") == "Đã lưu tên.",
        repr(page.text_content("#tm-name-note")),
    )

    # Focusing again clears the confirmation, and leaving an unchanged box does not re-announce it:
    # a message that appears every time focus passes through is noise.
    page.click("#tm-save-name")
    check("focusing again clears the confirmation", page.text_content("#tm-name-note") == "")
    page.evaluate("() => document.getElementById('tm-save-name').blur()")
    check("leaving it unchanged says nothing", page.text_content("#tm-name-note") == "")

    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-save-name")
    check(
        "the name survives a reload",
        page.input_value("#tm-save-name") == "Yoga buổi sáng",
        repr(page.input_value("#tm-save-name")),
    )
    page.close()


def test_enter_commits(browser, base_url: str) -> None:
    print("\n4. Enter is a way out of the box")
    page = open_page(browser, base_url)
    page.click("#tm-save-name")
    page.type("#tm-save-name", "Ngồi thiền")
    page.keyboard.press("Enter")
    check("Enter saves it", stored_name(page) == "Ngồi thiền", str(stored_name(page)))
    check(
        "and releases focus, exactly as a phone's done key does",
        page.evaluate("() => document.activeElement !== document.getElementById('tm-save-name')"),
    )
    page.close()


def test_save_button_reads_the_live_name(browser, base_url: str) -> None:
    print("\n5. Saving the chain commits whatever is in the box first")
    page = open_page(browser, base_url)
    # Signed out, so the request never leaves the page — what is under test is that the click
    # commits the pending edit before it reads the name, not what the server does with it.
    page.click("#tm-save-name")
    page.type("#tm-save-name", "  Chuỗi chưa rời ô  ")
    page.click("#tm-save")
    check("the pending edit is committed", stored_name(page) == "Chuỗi chưa rời ô", str(stored_name(page)))
    check(
        "and the box is normalised",
        page.input_value("#tm-save-name") == "Chuỗi chưa rời ô",
        repr(page.input_value("#tm-save-name")),
    )
    check(
        "an empty name is still refused",
        page.evaluate(
            """() => {
                const box = document.getElementById("tm-save-name");
                box.value = "   ";
                document.getElementById("tm-save").click();
                return document.getElementById("tm-save-note").textContent;
            }"""
        )
        in ("Hãy đặt tên cho chuỗi.", "Hãy đăng nhập để lưu chuỗi."),
    )
    page.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    # Every label under test is Vietnamese, and a Windows console defaults to cp1252, which cannot
    # encode it — the run would die on the first `ê` with a traceback that looks nothing like a
    # failing check.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):  # pragma: no cover - a stream that cannot be reconfigured
        pass

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_one_box_only(browser, args.base_url)
            test_placeholder(browser, args.base_url)
            test_saves_on_leaving(browser, args.base_url)
            test_enter_commits(browser, args.base_url)
            test_save_button_reads_the_live_name(browser, args.base_url)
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
