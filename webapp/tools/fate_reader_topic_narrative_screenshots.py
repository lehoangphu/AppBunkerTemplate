"""§34 — the ten screenshots the topic narrative pass is reviewed against.

The point of a screenshot in this pass is different from the layout passes that came before it. The
question is not "does it fit" — it is **"does this read as one idea?"**, which is only answerable by
looking at a whole card at once. So the set is the six topic surfaces §27 asks a human to review,
plus the two periods, plus the three mobile views where a long card turns into scrolling.

It also re-measures the narrative caps **in the browser**. The server model is what the audit reads;
this is what a reader's eyes land on, and the two agreeing is the point: a block the model caps at
three and the template renders from a different field would pass the audit and fail a human.

    $env:FATE_READER_NEW_FRAMEWORK = "1"
    $env:FATE_READER_USER_READING_UI = "1"     # review only — production stays OFF (§33)
    python webapp\\app.py
    $env:FR_BASE = "http://127.0.0.1:9011"
    python webapp\\tools\\fate_reader_topic_narrative_screenshots.py
"""

from __future__ import annotations

import json
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "http://127.0.0.1:9011")
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("FR_SHOTS", os.path.join(_REPO, ".topic_narrative_pass", "screenshots"))
os.makedirs(OUT, exist_ok=True)

DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}

#: §27's review list, by the card title a reader clicks.
TOPICS = ("Bạn là ai", "Sự nghiệp", "Tài chính", "Tình cảm")

metrics: dict = {}


def cast(page) -> None:
    page.goto(f"{BASE}/fate_reader/reading", wait_until="networkidle")
    page.fill("#fru-day", "6")
    page.fill("#fru-month", "5")
    page.fill("#fru-year", "1987")
    page.fill("#fru-hour", "10")
    page.select_option("#fru-gender", "nữ")
    page.fill("#fru-view-year", "2026")
    page.click(".fru-submit")
    page.wait_for_selector("#fru-reading:not([hidden])", timeout=90000)
    page.wait_for_selector(".fru-card", timeout=90000)
    page.wait_for_timeout(500)


def shot(page, name: str) -> None:
    path = os.path.join(OUT, f"{name}.png")
    # A full-page screenshot paints a `position: sticky` element wherever it sat when the capture
    # started, so the header stamps itself across the middle of the image.
    page.add_style_tag(content=".fru-head, .fru-nav, .fru-context { position: static !important; }")
    page.wait_for_timeout(120)
    page.screenshot(path=path, full_page=True)
    page.evaluate("""() => {
      const tags = document.querySelectorAll('style');
      const last = tags[tags.length - 1];
      if (last && last.textContent.includes('position: static !important')) last.remove();
    }""")
    print(f"  wrote {name}.png")


def block_counts(page) -> dict:
    """What the reader actually sees, per block, on the open topic pane."""
    return page.evaluate("""() => {
      const pane = document.querySelector('#fru-pane-topic');
      if (!pane) return {};
      const count = (cls) => {
        const box = pane.querySelector('.' + cls);
        if (!box || box.hidden) return 0;
        return box.querySelectorAll('li, p').length;
      };
      const text = (cls) => {
        const box = pane.querySelector('.' + cls);
        return box && !box.hidden ? (box.textContent || '').trim() : '';
      };
      return {
        matThuan: count('fru-matthuan'),
        diemCanLuuY: count('fru-luuy'),
        thucHanh: count('fru-thuchanh'),
        noiGon: count('fru-noigon'),
        luanGiai: count('fru-luangiai'),
        takeaway: text('fru-takeaway').slice(0, 240),
        thucHanhHeading: (pane.querySelector('.fru-thuchanh h3, .fru-thuchanh h4')
                          || {}).textContent || '',
      };
    }""")


def open_topic(page, title: str) -> None:
    page.click(f".fru-card-title:text-is('{title}') >> xpath=ancestor::button")
    page.wait_for_selector("#fru-pane-topic:not([hidden])", timeout=30000)
    page.wait_for_timeout(350)


def back_to_overview(page) -> None:
    page.click("#fru-back")
    page.wait_for_selector("#fru-pane-overview:not([hidden])", timeout=30000)
    page.wait_for_timeout(250)


def run() -> int:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        ctx = browser.new_context(viewport=DESKTOP, device_scale_factor=1, locale="vi-VN")
        page = ctx.new_page()
        cast(page)

        shot(page, "01_overview_desktop")

        for index, title in enumerate(TOPICS, start=2):
            open_topic(page, title)
            metrics[title] = block_counts(page)
            slug = {"Bạn là ai": "personality", "Sự nghiệp": "career",
                    "Tài chính": "finance", "Tình cảm": "relationship"}[title]
            shot(page, f"{index:02d}_{slug}_desktop")
            back_to_overview(page)

        for index, title in ((6, "Giai đoạn hiện tại"), (7, "Năm 2026")):
            open_topic(page, title)
            metrics[title] = block_counts(page)
            slug = "current_decade" if index == 6 else "current_year"
            shot(page, f"{index:02d}_{slug}_desktop")
            back_to_overview(page)

        ctx.close()

        ctx = browser.new_context(viewport=MOBILE, device_scale_factor=2, locale="vi-VN",
                                  is_mobile=True, has_touch=True)
        page = ctx.new_page()
        cast(page)
        shot(page, "08_overview_mobile")
        open_topic(page, "Sự nghiệp")
        shot(page, "09_career_mobile")
        back_to_overview(page)
        open_topic(page, "Giai đoạn hiện tại")
        shot(page, "10_current_decade_mobile")
        ctx.close()

        browser.close()

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from fate_reader import topic_narrative as tn  # noqa: PLC0415 — needs the path set first.

    over = {title: row for title, row in metrics.items()
            if row.get("matThuan", 0) > tn.MAX_STRENGTHS
            or row.get("diemCanLuuY", 0) > tn.MAX_CHALLENGES
            or row.get("thucHanh", 0) > tn.MAX_PRACTICAL
            or row.get("noiGon", 0) > tn.MAX_SUMMARY_BULLETS}
    metrics["capsExceededInBrowser"] = over
    metrics["caps"] = {"strengths": tn.MAX_STRENGTHS, "challenges": tn.MAX_CHALLENGES,
                       "practical": tn.MAX_PRACTICAL, "summary": tn.MAX_SUMMARY_BULLETS}

    path = os.path.join(OUT, "screenshot_metrics.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(metrics, handle, ensure_ascii=False, indent=2)
    print(f"  wrote screenshot_metrics.json")
    print(f"\n{'OK' if not over else 'CAPS EXCEEDED: ' + str(list(over))}")
    return 0 if not over else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(run())
