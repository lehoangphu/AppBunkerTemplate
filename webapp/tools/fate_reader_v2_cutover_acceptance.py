"""Fate Reader — READING_STRUCTURE_V2 **visual cutover** acceptance, against the NORMAL user route.

The distinction this file exists for: every existing V2 tool casts against ``/fate_reader/reading-v2``,
the review-only URL. That proves the V2 renderer works and proves *nothing* about what a reader gets,
which is exactly the gap the cutover task names. So this one opens ``/fate_reader/`` — the address a
reader actually types — and classifies the old layout's characteristics as REMOVED or STILL PRESENT
from the served DOM.

    $env:FR_BASE = "http://127.0.0.1:9010"
    python webapp\\tools\\fate_reader_v2_cutover_acceptance.py
"""

from __future__ import annotations

import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "http://127.0.0.1:9010")
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("FR_V2_CUTOVER_OUT",
                     os.path.join(_REPO, ".reading_v2_cutover", "screenshots"))
os.makedirs(OUT, exist_ok=True)

MOBILE = {"width": 390, "height": 844}
FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: §4 of the task — top-level cards of the old feed that must not survive as siblings. Matched as a
#: whole card *title*, never as a substring of the running text: "Sự nghiệp" legitimately appears
#: inside V2's axis title "Sự nghiệp và xã hội", and a substring test would fail a correct page.
OLD_TOP_LEVEL_TITLES = (
    "Bạn là ai", "Sự nghiệp", "Tài chính", "Tình cảm", "Gia đình", "Con cái",
    "Bạn bè / cộng sự", "Bạn bè", "Nhà cửa", "Nội tâm", "Tính cách & năng lực",
    "Mệnh", "Thân", "Phúc Đức", "Âm Dương", "Mệnh–Cục", "Mệnh-Cục", "Tràng Sinh", "Tứ Hóa",
)

#: §10 — the old section groups from the user's screenshots.
OLD_GROUP_TITLES = ("Tổng quan", "Công việc & tài chính", "Công việc & Tài chính",
                    "Tình cảm & gia đình", "Tình cảm & Gia đình", "Đời sống", "Vận",
                    "Bản thân", "Khám phá thêm")

CAREER_CHILDREN = ("Quan Lộc", "Thiên Di", "Nô Bộc")
FAMILY_CHILDREN = ("Phu Thê", "Tử Tức", "Phụ Mẫu", "Huynh Đệ")


def _cast(page) -> None:
    page.goto(BASE + "/fate_reader/", wait_until="domcontentloaded")
    page.fill("#fru-day", str(FIXTURE["day"]))
    page.fill("#fru-month", str(FIXTURE["month"]))
    page.fill("#fru-year", str(FIXTURE["year"]))
    page.fill("#fru-hour", str(FIXTURE["hour"]))
    page.select_option("#fru-gender", FIXTURE["gender"])
    page.fill("#fru-view-year", str(FIXTURE["viewYear"]))
    page.click(".fru-submit")
    page.wait_for_selector("#frv2-card-axis-career", timeout=300000)
    page.wait_for_timeout(600)


def _shot(page, name: str, shots: list) -> None:
    page.screenshot(path=os.path.join(OUT, name), full_page=False)
    shots.append(name)


def _scroll_to(page, selector: str) -> None:
    page.evaluate("sel => { const el = document.querySelector(sel);"
                  " if (el) el.scrollIntoView({block:'start'}); }", selector)
    page.wait_for_timeout(350)


def _open_card(page, card_id: str) -> bool:
    selector = f"#frv2-card-{card_id}"
    _scroll_to(page, selector)
    button = page.locator(selector).locator("> .frv2-cta").first
    if not button.count():
        return False
    button.click()
    page.wait_for_timeout(1500)
    return True


def _click_labelled(page, card_id: str, text: str) -> bool:
    button = page.locator(f"#frv2-card-{card_id} .frv2-cta", has_text=text).first
    if not button.count():
        return False
    button.scroll_into_view_if_needed()
    button.click()
    page.wait_for_timeout(1500)
    return True


def _top_level_titles(page) -> list:
    """Titles of cards that sit in the **main feed**, i.e. not nested inside another card."""
    return page.evaluate(
        "() => Array.from(document.querySelectorAll('#frv2-parts .frv2-card'))"
        "  .filter(c => !c.parentElement.closest('.frv2-card'))"
        "  .map(c => { const t = c.querySelector('.frv2-card-title');"
        "              return t ? t.innerText.trim() : ''; })")


def main() -> int:
    shots: list = []
    m: dict = {}
    failures: list = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport=MOBILE, device_scale_factor=2)
        requests: dict = {}
        page.on("request", lambda r: requests.__setitem__(
            r.url.replace(BASE, ""), requests.get(r.url.replace(BASE, ""), 0) + 1))

        # -- The served structure, read from the page the reader opens ---------------------------
        page.goto(BASE + "/fate_reader/", wait_until="domcontentloaded")
        html = page.content()
        m["normalRouteTemplate"] = "user_reading_v2" if "frv2" in html else "user_reading_v1"
        m["normalRouteScript"] = ("fate_reader_v2.js" if "fate_reader_v2.js" in html
                                  else "fate_reader_user.js")
        m["normalUserRouteUsesV2"] = ("frv2" in html and "fate_reader_v2.js" in html)

        _cast(page)

        arrival = page.evaluate("() => document.body.innerText")
        top_titles = _top_level_titles(page)
        m["topLevelCardTitlesAtArrival"] = top_titles

        # §3 — the parts the reader must be able to see.
        m["partTitles"] = page.evaluate(
            "() => Array.from(document.querySelectorAll('.frv2-part-title'))"
            "  .map(h => h.innerText.replace(/\\s+/g,' ').trim())")
        m["khoi0Present"] = page.evaluate(
            "() => !!document.querySelector('#frv2-khoi0')")

        m["part1CardCount"] = page.evaluate(
            "() => document.querySelectorAll(\"[id^='frv2-card-p1-']\").length")
        m["part2LifeAxisCount"] = page.evaluate(
            "() => document.querySelectorAll(\"[id^='frv2-card-axis-']\").length")
        m["part2AxisTitles"] = page.evaluate(
            "() => Array.from(document.querySelectorAll(\"[id^='frv2-card-axis-']\"))"
            "  .map(c => { const t = c.querySelector('.frv2-card-title');"
            "              return t ? t.innerText.trim() : ''; })")
        m["periodCardsAtArrival"] = page.evaluate(
            "() => document.querySelectorAll(\"[id^='frv2-card-period-']\").length")
        m["timelineTicks"] = page.evaluate(
            "() => document.querySelectorAll('.frv2-track .frv2-tick').length")
        m["timelinePresent"] = page.evaluate(
            "() => !!document.querySelector('.frv2-timeline')")
        m["deepBlocksAtArrival"] = page.evaluate(
            "() => document.querySelectorAll('.frv2-deep').length")
        m["sectionRequestsAtArrival"] = sum(
            c for u, c in requests.items() if "/v2/section" in u)

        # §7 — the timeline must come before the decade cards in document order.
        m["timelineBeforePeriodCards"] = page.evaluate(
            "() => { const t = document.querySelector('.frv2-timeline');"
            "        const p = document.querySelector(\"[id^='frv2-card-period-']\");"
            "        if (!t || !p) return null;"
            "        return !!(t.compareDocumentPosition(p) & Node.DOCUMENT_POSITION_FOLLOWING); }")

        # §8 — Part 3 numbering: 3.0 timeline, 3.1 Đại vận with 3.1.n children, 3.2 Lưu niên,
        # 3.3 Lưu nguyệt. Read from the rendered eyebrow/number chips rather than from the payload,
        # because the requirement is about what a reader can see.
        m["part3Numbers"] = page.evaluate(
            "() => { const part = Array.from(document.querySelectorAll('.frv2-part'))"
            "   .find(p => /Đại vận và thời điểm/.test(p.querySelector('.frv2-part-title')"
            "     ? p.querySelector('.frv2-part-title').innerText : ''));"
            "  if (!part) return [];"
            "  return Array.from(part.querySelectorAll('.frv2-num, .frv2-eyebrow'))"
            "   .map(n => n.innerText.replace(/\\s+/g,' ').trim()).filter(Boolean); }")
        m["part3TimelineFirst"] = m["timelineBeforePeriodCards"]
        m["nonCurrentPeriodsLoadedInitially"] = max(0, m["periodCardsAtArrival"] - 1)

        # -- §10 classification -------------------------------------------------------------------
        old_present = [t for t in OLD_TOP_LEVEL_TITLES if t in top_titles]
        m["oldTopLevelCardsRemaining"] = old_present
        m["oldGroupHeadingsRemaining"] = [
            g for g in OLD_GROUP_TITLES
            if g in m["partTitles"] or re.search(rf"^{re.escape(g)}$", arrival, re.M)]

        # Career / relationship children must NOT be in the main feed at arrival.
        m["careerChildrenInMainFeed"] = [t for t in CAREER_CHILDREN if t in top_titles]
        m["relationshipChildrenInMainFeed"] = [t for t in FAMILY_CHILDREN if t in top_titles]

        # -- Screenshots --------------------------------------------------------------------------
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(300)
        _shot(page, "01-top-of-v2-reading.png", shots)

        _scroll_to(page, "#frv2-card-p1-1")
        _shot(page, "02-part-1-six-cards.png", shots)

        _scroll_to(page, "#frv2-card-axis-self")
        _shot(page, "03-part-2-five-life-axes.png", shots)

        _scroll_to(page, "#frv2-card-axis-career")
        _shot(page, "04-career-collapsed.png", shots)

        if not _open_card(page, "axis-career"):
            failures.append("career-axis-not-openable")
        _shot(page, "05-career-expanded.png", shots)

        m["careerChildRows"] = page.evaluate(
            "() => Array.from(document.querySelectorAll('#frv2-card-axis-career .frv2-children"
            " .frv2-disclosure')).map(d => { const b = d.querySelector('.frv2-cta');"
            "   return b ? b.innerText.replace(/\\s+/g,' ').trim() : ''; })")
        m["careerChildCardsNested"] = all(
            any(name in row for row in m["careerChildRows"]) for name in CAREER_CHILDREN)
        _scroll_to(page, "#frv2-card-axis-career .frv2-children")
        _shot(page, "06-career-child-cards.png", shots)

        if _click_labelled(page, "axis-career", "Chi tiết cung Quan Lộc"):
            _shot(page, "07-quan-loc-opened.png", shots)
        else:
            failures.append("quan-loc-drilldown-missing")

        # §6 — the relationship axis.
        _scroll_to(page, "#frv2-card-axis-family")
        _shot(page, "08-relationship-collapsed.png", shots)
        if not _open_card(page, "axis-family"):
            failures.append("relationship-axis-not-openable")
        m["relationshipChildRows"] = page.evaluate(
            "() => Array.from(document.querySelectorAll('#frv2-card-axis-family .frv2-children"
            " .frv2-disclosure')).map(d => { const b = d.querySelector('.frv2-cta');"
            "   return b ? b.innerText.replace(/\\s+/g,' ').trim() : ''; })")
        m["relationshipChildCardsNested"] = all(
            any(name in row for row in m["relationshipChildRows"]) for name in FAMILY_CHILDREN)
        _scroll_to(page, "#frv2-card-axis-family .frv2-children")
        _shot(page, "09-relationship-expanded.png", shots)

        # §7 — depth. Opening an axis must not also open its palaces, its Bát Tự dive and its
        # technical basis. Each of those is a further tap, so an open axis has open *disclosures*
        # of its own and zero open children: the "one giant expanded card" the task forbids would
        # show up here as a non-zero count.
        m["openChildBodiesAfterAxisOpen"] = page.evaluate(
            "() => document.querySelectorAll('#frv2-card-axis-family .frv2-children"
            " .frv2-disclosure-body:not([hidden])').length")
        m["relationshipDrilldownsAreSeparate"] = (
            m["openChildBodiesAfterAxisOpen"] == 0 and len(m["relationshipChildRows"]) >= 5)

        # §8 — Part 3.
        _scroll_to(page, "#frv2-parts .frv2-timeline")
        _shot(page, "10-part-3-timeline.png", shots)

        current = page.locator(".frv2-card[id^='frv2-card-period-']:has(.frv2-badge)").first
        if current.count():
            _scroll_to(page, ".frv2-card[id^='frv2-card-period-']:has(.frv2-badge)")
            _shot(page, "11-current-dai-van.png", shots)
        else:
            failures.append("current-decade-card-missing")

        if _open_card(page, "current-year"):
            _shot(page, "12-2026-luu-nien.png", shots)
        else:
            failures.append("current-year-card-missing")

        final_text = page.evaluate("() => document.body.innerText")
        m["finalTopLevelCardTitles"] = _top_level_titles(page)
        m["oldTopLevelCardsRemainingAfterOpening"] = [
            t for t in OLD_TOP_LEVEL_TITLES if t in m["finalTopLevelCardTitles"]]
        if re.search(r"READING_STRUCTURE_V2|LUU_NGUYET_NOT_READY|FR_[A-Z0-9_]+_v\d", final_text):
            failures.append("internal-constant-visible")

        browser.close()

    verdict_ok = (
        m["normalUserRouteUsesV2"]
        and not m["oldTopLevelCardsRemaining"]
        and not m["oldTopLevelCardsRemainingAfterOpening"]
        and not m["careerChildrenInMainFeed"]
        and not m["relationshipChildrenInMainFeed"]
        and m["part1CardCount"] == 6
        and m["part2LifeAxisCount"] == 5
        and m["careerChildCardsNested"]
        and m["relationshipChildCardsNested"]
        and m["relationshipDrilldownsAreSeparate"]
        and m["timelinePresent"]
        and m["timelineBeforePeriodCards"] is True
        and m["periodCardsAtArrival"] <= 1
        and m["deepBlocksAtArrival"] == 0
        and m["sectionRequestsAtArrival"] == 0
        and not failures
    )
    out = {
        "verdict": ("READING_STRUCTURE_V2_VISUAL_CUTOVER_COMPLETE" if verdict_ok
                    else "READING_STRUCTURE_V2_VISUAL_CUTOVER_FAILED"),
        "base": BASE,
        "route": "/fate_reader/",
        "viewport": MOBILE,
        "fixture": FIXTURE,
        "screenshots": shots,
        "screenshotDir": OUT,
        "failures": failures,
        "measurements": m,
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    with open(os.path.join(os.path.dirname(OUT), "cutover_acceptance.json"), "w",
              encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    return 0 if verdict_ok else 1


if __name__ == "__main__":
    sys.exit(main())
