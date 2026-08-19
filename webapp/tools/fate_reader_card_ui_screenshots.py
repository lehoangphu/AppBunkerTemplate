"""§30–§31 — the screenshots the card rebuild is reviewed against, and the measurements beside them.

Sixteen images: twelve mobile, four desktop, in the order §30 lists them. They are taken against a
real server with ``FATE_READER_USER_READING_UI=1`` — review only; production stays OFF (§34/§38).

It also measures, in the browser, the things §31 says to fail on. That is not redundant with
``check_fate_reader_user_reading.py``: the server-side pass measures the *model*, and this measures
what a reader's eyes actually land on. A field the model carries but the client never renders would
pass the model check and fail a human; a technical string hardcoded in a template would do the
reverse.

    $env:FATE_READER_NEW_FRAMEWORK = "1"
    $env:FATE_READER_USER_READING_UI = "1"
    python webapp\\app.py
    $env:FR_BASE = "http://127.0.0.1:9012"
    python webapp\\tools\\fate_reader_card_ui_screenshots.py
"""

from __future__ import annotations

import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "http://127.0.0.1:9012")
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("FR_SHOTS", os.path.join(_REPO, ".card_ui_package", "screenshots"))
os.makedirs(OUT, exist_ok=True)

DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}

#: §31's fail conditions that are visible rather than structural. Each is a regex over the *rendered
#: text of the collapsed feed*, so a match means a reader would have met it without asking.
FAIL_PATTERNS = (
    (r"FR_VI_HYBRID|ZHONGZHOU|USER_READING_V", "ruleset-or-version-visible"),
    (r"Đắc lệnh|Thấu can|Thông căn", "bazi-mechanics-visible"),
    (r"\d+\s*dữ kiện|dữ kiện đã duyệt", "fact-count-visible"),
    (r"CƠ SỞ TÍNH TOÁN", "methodology-block-visible"),
    (r"Cân lượng.*Chủ mệnh.*Lai nhân cung", "chart-weights-in-reading-flow"),
)

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}


def _fill(page) -> None:
    page.goto(BASE + "/fate_reader", wait_until="domcontentloaded")
    page.fill("#fru-day", str(FIXTURE["day"]))
    page.fill("#fru-month", str(FIXTURE["month"]))
    page.fill("#fru-year", str(FIXTURE["year"]))
    page.fill("#fru-hour", str(FIXTURE["hour"]))
    page.select_option("#fru-gender", FIXTURE["gender"])
    page.fill("#fru-view-year", str(FIXTURE["viewYear"]))
    page.click(".fru-submit")
    page.wait_for_selector(".fru-rc", timeout=120000)
    page.wait_for_timeout(400)


def _shot(page, name: str) -> str:
    path = os.path.join(OUT, name)
    page.screenshot(path=path)
    return name


def _expand(page, card_id: str, level: int) -> None:
    """Open one card to level 2, then optionally to level 3, the way a reader would.

    Idempotent on purpose. An earlier version clicked unconditionally, so asking for level 3 on a
    card that was already at level 2 *collapsed* it first and then waited forever for a control that
    had just been hidden — a test that opens what it means to open only if it is closed is the one
    that survives being called twice.
    """
    card = page.locator(f"#rc-{card_id}")
    card.scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    cta = card.locator("> .fru-rc-cta").first
    if cta.get_attribute("aria-expanded") != "true":
        cta.click()
        page.wait_for_timeout(300)
    if level >= 3:
        tech = card.locator(".fru-rc-cta-tech").first
        tech.scroll_into_view_if_needed()
        if tech.get_attribute("aria-expanded") != "true":
            tech.click()
        page.wait_for_selector(f"#fru-ev-{card_id}[data-loaded='true']", timeout=60000)
        page.wait_for_timeout(400)
    card.scroll_into_view_if_needed()
    page.wait_for_timeout(200)


def _collapsed_text(page) -> str:
    """Everything a reader can read *without expanding anything*."""
    return page.evaluate(
        """() => {
            const parts = [];
            document.querySelectorAll('.fru-rc').forEach((card) => {
              card.querySelectorAll('.fru-rc-eyebrow, .fru-rc-title, .fru-rc-headline,'
                + ' .fru-rc-short p, .fru-rc-signal-text, .fru-rc-rows dt, .fru-rc-rows dd')
                .forEach((n) => parts.push(n.textContent.trim()));
            });
            return parts.join('\\n');
        }"""
    )


def _measure(page) -> dict:
    return page.evaluate(
        """() => {
            const cards = Array.from(document.querySelectorAll('.fru-rc'));
            const words = (t) => (t || '').trim().split(/\\s+/).filter(Boolean).length;
            const per = cards.map((card) => {
              const bits = card.querySelectorAll('.fru-rc-headline, .fru-rc-short p,'
                + ' .fru-rc-signal-text');
              let n = 0;
              bits.forEach((b) => { n += words(b.textContent); });
              return { id: card.getAttribute('data-card'), words: n,
                       height: Math.round(card.getBoundingClientRect().height) };
            });
            const openTech = document.querySelectorAll('.fru-evidence-body:not([hidden])').length;
            const openDeep = document.querySelectorAll('.fru-rc-deep:not([hidden])').length;
            const secs = Array.from(document.querySelectorAll('.fru-sec-title'))
              .map((n) => n.textContent.trim());
            const first = cards[0] ? cards[0].getBoundingClientRect() : null;
            const second = cards[1] ? cards[1].getBoundingClientRect() : null;
            return {
              cards: per.length,
              collapsedWords: per,
              openDeep: openDeep,
              openTech: openTech,
              sections: secs,
              firstCardBottom: first ? Math.round(first.bottom) : 0,
              secondCardTop: second ? Math.round(second.top) : 0,
              viewport: window.innerHeight,
            };
        }"""
    )


def _first_card_in_view(page) -> dict:
    """§32, measured the way a reader meets it: scroll to the first card and look."""
    page.evaluate(
        """() => {
            const card = document.querySelector('.fru-rc');
            if (card) window.scrollTo({ top: window.scrollY + card.getBoundingClientRect().top - 72,
                                        behavior: 'auto' });
        }"""
    )
    page.wait_for_timeout(350)
    return page.evaluate(
        """() => {
            const cards = Array.from(document.querySelectorAll('.fru-rc'));
            const a = cards[0] ? cards[0].getBoundingClientRect() : null;
            const b = cards[1] ? cards[1].getBoundingClientRect() : null;
            return {
              cardTop: a ? Math.round(a.top) : 0,
              cardBottom: a ? Math.round(a.bottom) : 0,
              nextTop: b ? Math.round(b.top) : 0,
              viewport: window.innerHeight,
              cardVisible: !!a && a.top >= 0 && a.bottom <= window.innerHeight,
              nextVisible: !!b && b.top < window.innerHeight,
            };
        }"""
    )


def main() -> int:
    shots: list[str] = []
    findings: list[dict] = []
    metrics: dict = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # ---- mobile ------------------------------------------------------------------------------
        page = browser.new_page(viewport=MOBILE, device_scale_factor=2)
        _fill(page)

        shots.append(_shot(page, "01-mobile-overview-top.png"))
        metrics["mobileFirstLoad"] = _measure(page)
        metrics["collapsedText"] = _collapsed_text(page)
        metrics["mobileFirstCardInView"] = _first_card_in_view(page)
        shots.append(_shot(page, "01b-mobile-first-card.png"))
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(250)

        page.mouse.wheel(0, 1400)
        page.wait_for_timeout(400)
        shots.append(_shot(page, "02-mobile-overview-scrolled.png"))

        for card_id, collapsed_name, deep_name, tech_name in (
            ("personality", "03-mobile-personality-collapsed.png",
             "04-mobile-personality-expanded.png", "05-mobile-personality-technical.png"),
            ("career", "06-mobile-career-collapsed.png", "07-mobile-career-expanded.png", ""),
        ):
            page.locator(f"#rc-{card_id}").scroll_into_view_if_needed()
            page.wait_for_timeout(250)
            shots.append(_shot(page, collapsed_name))
            _expand(page, card_id, 2)
            shots.append(_shot(page, deep_name))
            if tech_name:
                _expand(page, card_id, 3)
                shots.append(_shot(page, tech_name))
                metrics["technicalReachable"] = page.locator(f"#fru-ev-{card_id}").inner_text()[:400]

        page.locator("#rc-current-decade").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        shots.append(_shot(page, "08-mobile-decade-collapsed.png"))
        _expand(page, "current-decade", 2)
        shots.append(_shot(page, "09-mobile-decade-expanded.png"))

        page.locator("#rc-current-year").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        shots.append(_shot(page, "10-mobile-current-year-collapsed.png"))

        # §13 — the Bát Tự cross-check reads as one sentence at level 2; the mechanics are level 3.
        page.locator("#rc-health").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        shots.append(_shot(page, "11-mobile-bazi-collapsed.png"))
        _expand(page, "health", 3)
        shots.append(_shot(page, "12-mobile-bazi-technical.png"))

        # §15 — where the method and version went.
        page.click("#fru-info")
        page.wait_for_timeout(400)
        shots.append(_shot(page, "13-mobile-method-sheet.png"))
        page.click("#fru-sheet-close")

        page.close()

        # ---- desktop -----------------------------------------------------------------------------
        page = browser.new_page(viewport=DESKTOP)
        _fill(page)
        shots.append(_shot(page, "14-desktop-overview.png"))
        metrics["desktopFirstLoad"] = _measure(page)

        page.locator("#rc-career").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        shots.append(_shot(page, "15-desktop-career-collapsed.png"))
        _expand(page, "career", 2)
        shots.append(_shot(page, "16-desktop-career-expanded.png"))

        page.locator("#sec-periods").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        shots.append(_shot(page, "17-desktop-decade-timeline.png"))
        page.close()
        browser.close()

    # ---- the acceptance read ----------------------------------------------------------------------
    collapsed = metrics.get("collapsedText", "")
    for pattern, name in FAIL_PATTERNS:
        if re.search(pattern, collapsed, re.IGNORECASE | re.DOTALL):
            findings.append({"id": name, "severity": "fail",
                             "detail": f"visible in the collapsed feed: {pattern}"})

    first = metrics.get("mobileFirstLoad", {})
    words = [c["words"] for c in first.get("collapsedWords", [])] or [0]
    heights = [c["height"] for c in first.get("collapsedWords", [])] or [0]
    if max(words) > 220:
        findings.append({"id": "collapsed-card-too-long", "severity": "fail",
                         "detail": f"largest collapsed card renders {max(words)} words"})
    if first.get("openDeep") or first.get("openTech"):
        findings.append({"id": "panel-open-by-default", "severity": "fail",
                         "detail": f"deep={first.get('openDeep')} tech={first.get('openTech')}"})
    # §32 — "do not let one collapsed card consume multiple screens", read as two measurements.
    #
    # The obvious version of this check — is the first card fully on screen at scroll 0 — is the
    # wrong one, and it failed for the wrong reason: at scroll 0 the identity block is above the
    # feed, so it measures how tall the *header* is, not how tall a card is. What §32 is protecting
    # is the card, so the card is what is measured: it must fit a screen with room for the next one
    # to show underneath it.
    room = first.get("viewport", 0) - 100
    if max(heights) > room:
        findings.append({"id": "collapsed-card-consumes-a-screen", "severity": "fail",
                         "detail": f"tallest collapsed card is {max(heights)}px in a "
                                   f"{first.get('viewport')}px viewport"})
    scrolled = metrics.get("mobileFirstCardInView", {})
    if scrolled and not (scrolled.get("cardVisible") and scrolled.get("nextVisible")):
        findings.append({"id": "next-card-not-visible", "severity": "fail",
                         "detail": json.dumps(scrolled, ensure_ascii=False)})

    summary = {
        "base": BASE,
        "screenshots": shots,
        "mobileCards": first.get("cards", 0),
        "mobileCollapsedWordsMax": max(words),
        "mobileCollapsedWordsMean": sum(words) // len(words),
        "mobileTallestCardPx": max([c["height"] for c in first.get("collapsedWords", [])] or [0]),
        "firstCardInView": metrics.get("mobileFirstCardInView", {}),
        "panelsOpenByDefault": (first.get("openDeep", 0), first.get("openTech", 0)),
        "sections": first.get("sections", []),
        "firstCardBottomPx": first.get("firstCardBottom", 0),
        "secondCardTopPx": first.get("secondCardTop", 0),
        "viewportPx": first.get("viewport", 0),
        "technicalReachable": bool(metrics.get("technicalReachable")),
        "findings": findings,
        "verdict": "CARD_READING_UI_READY_FOR_REVIEW" if not findings
                   else "CARD_READING_UI_BLOCKED",
    }
    with open(os.path.join(OUT, "..", "visual_metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)

    print(json.dumps(summary, ensure_ascii=False, indent=2)[:4000])
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
