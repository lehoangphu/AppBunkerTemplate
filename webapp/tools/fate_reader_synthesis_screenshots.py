"""Fate Reader — the **§42 screenshots** for the synthesis-priority review, at 390px.

Thirteen mobile views of the reading *after* this pass, plus the corrected chronological PDF, so a
reviewer can see the change rather than read a claim about it:

    1.1 Chân dung tổng thể      1.5 Nhịp cuộc đời
    2.2 Career collapsed        2.2 Career expanded        Quan Lộc expanded
    2.3 Finance expanded        Điền Trạch expanded
    2.4 Relationship expanded   Phu Thê expanded
    2.5 Health expanded
    Current đại vận (collapsed and expanded)               2026

Review only — nothing here is a test, and it does not run in CI. Start a server with the V2 flag on,
then point this at it::

    $env:FATE_READER_NEW_FRAMEWORK = "1"
    $env:FATE_READER_READING_STRUCTURE_V2 = "1"
    $env:PORT = "9012"
    python webapp\\app.py

    $env:FR_BASE = "http://127.0.0.1:9012"
    python webapp\\tools\\fate_reader_synthesis_screenshots.py

It also captures, beside each image, the text the card is actually showing. A screenshot proves a
layout; the captured text is what proves the *reading* changed, and it is what the summary quotes.
"""

from __future__ import annotations

import io
import json
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "http://127.0.0.1:9012")
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("FR_SP_SHOTS",
                     os.path.join(_REPO, ".synthesis_priority_package", "screenshots"))
os.makedirs(OUT, exist_ok=True)

MOBILE = {"width": 390, "height": 844}
FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}


def _cast(page) -> None:
    page.goto(BASE + "/fate_reader/reading-v2", wait_until="domcontentloaded")
    page.fill("#fru-day", str(FIXTURE["day"]))
    page.fill("#fru-month", str(FIXTURE["month"]))
    page.fill("#fru-year", str(FIXTURE["year"]))
    page.fill("#fru-hour", str(FIXTURE["hour"]))
    page.select_option("#fru-gender", FIXTURE["gender"])
    page.fill("#fru-view-year", str(FIXTURE["viewYear"]))
    page.click(".fru-submit")
    page.wait_for_selector("#frv2-card-axis-career", timeout=180000)
    page.wait_for_timeout(500)


def _scroll_to(page, selector: str) -> None:
    page.evaluate("sel => { const el = document.querySelector(sel);"
                  " if (el) el.scrollIntoView({block:'start'}); }", selector)
    page.wait_for_timeout(350)


def _text_of(page, selector: str) -> str:
    return page.evaluate("sel => { const el = document.querySelector(sel);"
                         " return el ? el.innerText : ''; }", selector) or ""


def _shot(page, name: str, selector: str, captured: dict) -> str:
    page.screenshot(path=os.path.join(OUT, name), full_page=False)
    if selector:
        captured[name] = _text_of(page, selector)
    return name


def _open_card(page, card_id: str) -> bool:
    selector = f"#frv2-card-{card_id}"
    if not page.locator(selector).count():
        return False
    _scroll_to(page, selector)
    button = page.locator(selector).locator("> .frv2-cta").first
    if not button.count():
        return False
    button.click()
    page.wait_for_timeout(1000)
    _scroll_to(page, selector)
    return True


def _click_labelled(page, card_id: str, text: str) -> bool:
    button = page.locator(f"#frv2-card-{card_id} .frv2-cta", has_text=text).first
    if not button.count():
        return False
    button.scroll_into_view_if_needed()
    button.click()
    page.wait_for_timeout(1200)
    return True


def main() -> int:
    shots: list[str] = []
    missing: list[str] = []
    captured: dict[str, str] = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport=MOBILE, device_scale_factor=2)
        _cast(page)

        # --- 1.1 and 1.5, the two overview cards this pass changed ---------------------------------
        _scroll_to(page, "#frv2-card-p1-1")
        shots.append(_shot(page, "01-390-1-1-chan-dung-tong-the.png", "#frv2-card-p1-1", captured))

        _scroll_to(page, "#frv2-card-p1-5")
        shots.append(_shot(page, "02-390-1-5-nhip-cuoc-doi.png", "#frv2-card-p1-5", captured))
        if _open_card(page, "p1-5"):
            shots.append(_shot(page, "03-390-1-5-nhip-cuoc-doi-expanded.png",
                               "#frv2-card-p1-5", captured))
        else:
            missing.append("1.5-expand")

        # 1.4, where the duplicated flanks were.
        _scroll_to(page, "#frv2-card-p1-4")
        shots.append(_shot(page, "04-390-1-4-cau-truc-noi-bat.png", "#frv2-card-p1-4", captured))

        # --- 2.2 career, collapsed then expanded, then Quan Lộc ------------------------------------
        _scroll_to(page, "#frv2-card-axis-career")
        shots.append(_shot(page, "05-390-2-2-career-collapsed.png",
                           "#frv2-card-axis-career", captured))
        if _open_card(page, "axis-career"):
            shots.append(_shot(page, "06-390-2-2-career-expanded.png",
                               "#frv2-card-axis-career", captured))
        else:
            missing.append("career-expand")
        if _click_labelled(page, "axis-career", "Chi tiết cung Quan Lộc"):
            shots.append(_shot(page, "07-390-quan-loc-expanded.png",
                               "#frv2-card-axis-career", captured))
        else:
            missing.append("quan-loc-drilldown")

        # --- 2.3 finance, then Điền Trạch ----------------------------------------------------------
        if _open_card(page, "axis-wealth"):
            shots.append(_shot(page, "08-390-2-3-finance-expanded.png",
                               "#frv2-card-axis-wealth", captured))
        else:
            missing.append("wealth-expand")
        if _click_labelled(page, "axis-wealth", "Chi tiết cung Điền Trạch"):
            shots.append(_shot(page, "09-390-dien-trach-expanded.png",
                               "#frv2-card-axis-wealth", captured))
        else:
            missing.append("dien-trach-drilldown")

        # --- 2.4 relationship, then Phu Thê — the canary of this pass ------------------------------
        if _open_card(page, "axis-family"):
            shots.append(_shot(page, "10-390-2-4-relationship-expanded.png",
                               "#frv2-card-axis-family", captured))
        else:
            missing.append("family-expand")
        if _click_labelled(page, "axis-family", "Chi tiết cung Phu Thê"):
            shots.append(_shot(page, "11-390-phu-the-expanded.png",
                               "#frv2-card-axis-family", captured))
        else:
            missing.append("phu-the-drilldown")

        # --- 2.5 health, the VCD non-regression ----------------------------------------------------
        if _open_card(page, "axis-health"):
            shots.append(_shot(page, "12-390-2-5-health-expanded.png",
                               "#frv2-card-axis-health", captured))
        else:
            missing.append("health-expand")

        # --- the current đại vận and 2026 ----------------------------------------------------------
        current_selector = ".frv2-card[id^='frv2-card-period-']:has(.frv2-badge)"
        current = page.locator(current_selector).first
        if current.count():
            _scroll_to(page, current_selector)
            shots.append(_shot(page, "13-390-current-dai-van.png", current_selector, captured))
            cta = current.locator("> .frv2-cta").first
            if cta.count():
                cta.click()
                page.wait_for_timeout(1100)
                _scroll_to(page, current_selector)
                shots.append(_shot(page, "14-390-current-dai-van-expanded.png",
                                   current_selector, captured))
        else:
            missing.append("current-dai-van")

        _scroll_to(page, "#frv2-card-current-year")
        shots.append(_shot(page, "15-390-2026.png", "#frv2-card-current-year", captured))
        if _open_card(page, "current-year"):
            shots.append(_shot(page, "16-390-2026-expanded.png",
                               "#frv2-card-current-year", captured))
        else:
            missing.append("2026-expand")

        browser.close()

    with io.open(os.path.join(OUT, "captured_text.json"), "w",
                 encoding="utf-8", newline="\n") as handle:
        json.dump({"base": BASE, "fixture": FIXTURE, "viewport": MOBILE,
                   "shots": shots, "missing": missing, "text": captured},
                  handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    print(f"{len(shots)} screenshots at {MOBILE['width']}px → {OUT}")
    for name in shots:
        print("  " + name)
    if missing:
        print("\nMISSING (control not found on the page):")
        for name in missing:
            print("  " + name)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
