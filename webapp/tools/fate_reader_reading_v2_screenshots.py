"""Fate Reader — the screenshots ``READING_STRUCTURE_V2`` is reviewed against.

Twelve images, nine mobile and three desktop, taken against a real server with the V2 flag on —
review only, exactly like the Bát Tự and card-UI screenshot tools.

    $env:FATE_READER_NEW_FRAMEWORK = "1"
    $env:FATE_READER_READING_STRUCTURE_V2 = "1"
    python webapp\\app.py
    $env:FR_BASE = "http://127.0.0.1:9010"
    python webapp\\tools\\fate_reader_reading_v2_screenshots.py

It also measures, in the browser, the three things a server-side check cannot see:

* **Nothing deep is in the DOM before it is asked for.** The payload check proves the overview
  carries no level-2 body; this proves the *page* does not render one anyway from somewhere else.
  A structure whose whole claim is "we do not send this yet" deserves one test that looks at glass.
* **Every request the page makes.** Network calls are counted per URL, so "one node, one request,
  once" is measured rather than believed — a renderer that re-fetched a node on every toggle would
  pass every payload assertion ever written.
* **The disabled Lưu nguyệt slot is visibly present.** An honest empty state that renders as nothing
  is indistinguishable from a section somebody forgot.
"""

from __future__ import annotations

import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "http://127.0.0.1:9010")
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("FR_V2_SHOTS", os.path.join(_REPO, ".reading_v2_package", "screenshots"))
os.makedirs(OUT, exist_ok=True)

DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: Engine vocabulary a reader must never meet, as the browser can see it.
FAIL_PATTERNS = (
    (r"\bsc_[0-9a-f]{12}\b", "claim-id-visible"),
    (r"FR_[A-Z0-9_]+_v\d", "ruleset-version-visible"),
    (r"NO_DIRECT_CORRESPONDENCE|REINFORCES|COMPLEMENTS|NO_CLEAR_SIGNAL", "verdict-constant-visible"),
    (r"Đắc lệnh|Thấu can|Thông căn", "bazi-mechanics-visible"),
    (r"READING_STRUCTURE_V2|LUU_NGUYET_NOT_READY", "internal-constant-visible"),
)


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
    page.wait_for_timeout(400)


def _shot(page, name: str) -> str:
    page.screenshot(path=os.path.join(OUT, name), full_page=False)
    return name


def _scroll_to(page, selector: str) -> None:
    page.evaluate("sel => { const el = document.querySelector(sel);"
                  " if (el) el.scrollIntoView({block:'start'}); }", selector)
    page.wait_for_timeout(300)


def _open_card(page, card_id: str) -> None:
    selector = f"#frv2-card-{card_id}"
    _scroll_to(page, selector)
    button = page.locator(selector).locator("> .frv2-cta").first
    if button.count():
        button.click()
        page.wait_for_timeout(900)


def _click_labelled(page, card_id: str, text: str) -> bool:
    button = page.locator(f"#frv2-card-{card_id} .frv2-cta", has_text=text).first
    if not button.count():
        return False
    button.scroll_into_view_if_needed()
    button.click()
    page.wait_for_timeout(1200)
    return True


def _select_tick(page, index: int) -> bool:
    """§13 — tap a đại vận on the timeline. One request, one card, replacing the last."""
    tick = page.locator(".frv2-track .frv2-tick").nth(index)
    if not tick.count():
        return False
    tick.scroll_into_view_if_needed()
    tick.locator(".frv2-tick-btn").click()
    page.wait_for_timeout(1200)
    return True


def main() -> int:
    shots: list[str] = []
    measurements: dict = {}
    failures: list[str] = []
    requests: dict[str, int] = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport=MOBILE, device_scale_factor=2)
        page.on("request", lambda r: requests.__setitem__(
            r.url.replace(BASE, ""), requests.get(r.url.replace(BASE, ""), 0) + 1))

        _cast(page)

        # What a reader arrives to: everything collapsed, nothing deep anywhere in the document.
        arrival = page.evaluate("() => document.body.innerText")
        measurements["arrivalChars"] = len(arrival)
        measurements["deepBlocksAtArrival"] = page.evaluate(
            "() => document.querySelectorAll('.frv2-deep').length")
        measurements["cardsAtArrival"] = page.evaluate(
            "() => document.querySelectorAll('.frv2-card').length")
        # §12 — the reset's headline number. One đại vận card on arrival, not twelve.
        measurements["periodCardsAtArrival"] = page.evaluate(
            "() => document.querySelectorAll(\"[id^='frv2-card-period-']\").length")
        measurements["timelineTicks"] = page.evaluate(
            "() => document.querySelectorAll('.frv2-track .frv2-tick').length")
        measurements["sectionRequestsAtArrival"] = sum(
            count for url, count in requests.items() if "/v2/section" in url)
        for pattern, name in FAIL_PATTERNS:
            if re.search(pattern, arrival):
                failures.append(name + "@arrival")

        # -- §25's fourteen mobile views ------------------------------------------------------------
        shots.append(_shot(page, "01-mobile-home-top.png"))
        _scroll_to(page, "#frv2-card-p1-1")
        shots.append(_shot(page, "02-mobile-part-1-overview.png"))
        _scroll_to(page, "#frv2-card-axis-self")
        shots.append(_shot(page, "03-mobile-part-2-five-life-axes.png"))
        _scroll_to(page, "#frv2-card-axis-career")
        shots.append(_shot(page, "04-mobile-career-collapsed.png"))

        _open_card(page, "axis-career")
        shots.append(_shot(page, "05-mobile-career-expanded.png"))
        measurements["sectionRequestsAfterOneOpen"] = sum(
            count for url, count in requests.items() if "/v2/section" in url)

        # §8 — the child palace cards appear only once the axis is open, and only as children.
        _scroll_to(page, "#frv2-card-axis-career .frv2-children")
        shots.append(_shot(page, "06-mobile-career-child-palaces.png"))
        measurements["childPalaceRows"] = page.evaluate(
            "() => document.querySelectorAll('#frv2-card-axis-career .frv2-children"
            " .frv2-disclosure').length")

        if _click_labelled(page, "axis-career", "Chi tiết cung Quan Lộc"):
            shots.append(_shot(page, "07-mobile-quan-loc-expanded.png"))
        else:
            failures.append("palace-drilldown-missing")

        # §9B — the preview sits under the axis; the dive is one more tap.
        _scroll_to(page, "#frv2-card-axis-career .frv2-children:last-of-type")
        shots.append(_shot(page, "08-mobile-bazi-career-preview.png"))
        if _click_labelled(page, "axis-career", "Xem phân tích Bát Tự"):
            shots.append(_shot(page, "09-mobile-bazi-career-expanded.png"))
        else:
            failures.append("bazi-dive-missing")

        if _click_labelled(page, "axis-career", "Xem cơ sở kỹ thuật"):
            shots.append(_shot(page, "10-mobile-technical-evidence.png"))
        else:
            failures.append("technical-basis-missing")

        # A second toggle must not refetch: one node, one request, once.
        before = sum(count for url, count in requests.items() if "/v2/section" in url)
        _open_card(page, "axis-career")
        _open_card(page, "axis-career")
        measurements["refetchOnRetoggle"] = sum(
            count for url, count in requests.items() if "/v2/section" in url) - before

        _scroll_to(page, "#frv2-parts .frv2-timeline")
        shots.append(_shot(page, "11-mobile-part-3-timeline.png"))

        # §13 — select a decade nobody is living in. Exactly one request, and the slot replaces
        # rather than appends, which is the behaviour the "do not expand all decades" rule is about.
        before_select = sum(count for url, count in requests.items() if "/v2/section" in url)
        if _select_tick(page, 0):
            measurements["requestsToSelectADecade"] = sum(
                count for url, count in requests.items() if "/v2/section" in url) - before_select
            _select_tick(page, 1)
            measurements["periodCardsAfterTwoSelections"] = page.evaluate(
                "() => document.querySelectorAll(\"[id^='frv2-card-period-']\").length")
            shots.append(_shot(page, "12a-mobile-selected-decade.png"))
        else:
            failures.append("timeline-tick-not-selectable")

        current = page.locator(".frv2-card[id^='frv2-card-period-']:has(.frv2-badge)").first
        if current.count():
            _scroll_to(page, ".frv2-card[id^='frv2-card-period-']:has(.frv2-badge)")
            shots.append(_shot(page, "12-mobile-current-decade.png"))
            current.locator("> .frv2-cta").first.click()
            page.wait_for_timeout(900)
            shots.append(_shot(page, "12b-mobile-current-decade-expanded.png"))
        else:
            failures.append("current-decade-card-missing")

        _open_card(page, "current-year")
        shots.append(_shot(page, "13-mobile-2026.png"))

        # §18 — method and sources, behind one info control.
        info = page.locator("#frv2-method-open")
        if info.count() and info.is_visible():
            info.scroll_into_view_if_needed()
            page.wait_for_timeout(200)
            info.click()
            page.wait_for_timeout(400)
            shots.append(_shot(page, "14-mobile-method-and-sources.png"))
            measurements["methodSheetText"] = page.evaluate(
                "() => { const el = document.querySelector('#frv2-method-body');"
                " return el ? el.innerText.slice(0, 120) : ''; }")
            page.click("#frv2-method-close")
            page.wait_for_timeout(200)
        else:
            failures.append("method-sheet-missing")

        # §9A — the Bát Tự directory, the second entry point.
        _scroll_to(page, ".frv2-explore")
        shots.append(_shot(page, "14b-mobile-kham-pha-bat-tu.png"))
        measurements["baziExploreRows"] = page.evaluate(
            "() => document.querySelectorAll('.frv2-explore-row').length")

        measurements["luuNguyetVisible"] = page.evaluate(
            "() => { const el = document.querySelector('.frv2-disabled');"
            " return el ? el.innerText.slice(0, 80) : ''; }")

        final_text = page.evaluate("() => document.body.innerText")
        for pattern, name in FAIL_PATTERNS:
            if re.search(pattern, final_text):
                failures.append(name + "@expanded")
        page.close()

        # -- §25's three desktop views ---------------------------------------------------------------
        page = browser.new_page(viewport=DESKTOP, device_scale_factor=2)
        _cast(page)
        shots.append(_shot(page, "15-desktop-navigation-structure.png"))
        _open_card(page, "axis-career")
        shots.append(_shot(page, "16-desktop-career-expanded.png"))
        _scroll_to(page, "#frv2-parts .frv2-timeline")
        shots.append(_shot(page, "17-desktop-part-3-timeline.png"))
        page.close()
        browser.close()

    if measurements.get("deepBlocksAtArrival"):
        failures.append("deep-content-rendered-before-request")
    if measurements.get("sectionRequestsAtArrival"):
        failures.append("node-fetched-before-reader-asked")
    if measurements.get("refetchOnRetoggle"):
        failures.append("node-refetched-on-retoggle")
    if not measurements.get("luuNguyetVisible"):
        failures.append("luu-nguyet-slot-invisible")
    # §12 — this is the acceptance condition of the whole reset, so it fails the run, not a note.
    if measurements.get("periodCardsAtArrival") != 1:
        failures.append("nonselected-decades-rendered-on-arrival")
    if measurements.get("periodCardsAfterTwoSelections") not in (None, 2):
        failures.append("selected-decades-stack-instead-of-replacing")
    if measurements.get("requestsToSelectADecade") not in (None, 1):
        failures.append("selecting-a-decade-is-not-one-request")
    if not measurements.get("baziExploreRows"):
        failures.append("bazi-explore-directory-missing")

    report = {"base": BASE, "out": OUT, "screenshots": shots, "measurements": measurements,
              "requests": requests, "failures": failures,
              "result": "PASS" if not failures else "FAIL"}
    with open(os.path.join(OUT, "screenshots.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)

    print(json.dumps({"screenshots": len(shots), "failures": failures,
                      "measurements": measurements, "out": OUT}, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
