"""Fate Reader — the screenshots the Bát Tự reading is reviewed against (§39).

Eleven images: eight mobile, three desktop. Taken against a real server with the user-reading UI on
— review only, exactly like ``fate_reader_card_ui_screenshots.py``.

    $env:FATE_READER_NEW_FRAMEWORK = "1"
    $env:FATE_READER_USER_READING_UI = "1"
    python webapp\\app.py
    $env:FR_BASE = "http://127.0.0.1:9003"
    python webapp\\tools\\fate_reader_bazi_screenshots.py

It also measures, in the browser, the two things a server-side check cannot see:

* that the collapsed Bát Tự cards really do render **no** strength mechanics (§5). The model can be
  guaranteed clean and a template can still hardcode ``Đắc lệnh``; the server check reads the model,
  this one reads the glass.
* that the Bát Tự section's cards are actually **in the DOM** under their own heading. A card the
  server builds and the client never places passes every payload assertion ever written and is
  invisible to the reader — which is the exact failure the whole Bát Tự card work exists to repair,
  so it deserves a test that can only be satisfied by pixels.
"""

from __future__ import annotations

import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "http://127.0.0.1:9003")
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("FR_BAZI_SHOTS", os.path.join(_REPO, ".bazi_sweep_package", "screenshots"))
os.makedirs(OUT, exist_ok=True)

DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: §5 as the browser can see it — a match means a reader met a strength mechanic without asking.
FAIL_PATTERNS = (
    (r"Đắc lệnh|Đắc địa|Đắc thế|Thấu can|Thông căn", "bazi-mechanics-visible"),
    (r"\bBPR_[A-Z0-9_]+|\bBPX_[A-Z0-9_]+|\bPR_BAZI_[A-Z0-9_]+", "rule-id-visible"),
    (r"FR_BAZI_[A-Z_]+|BAZI_[A-Z_]+_v\d", "ruleset-version-visible"),
    (r"\bPROMINENT\b|\bABSENT_OR_MINIMAL\b", "prominence-constant-visible"),
)

EXPECTED = ("bazi-overview", "bazi-personality", "bazi-career", "bazi-finance",
            "bazi-period", "bazi-year")


def _cast(page) -> None:
    page.goto(BASE + "/fate_reader", wait_until="domcontentloaded")
    page.fill("#fru-day", str(FIXTURE["day"]))
    page.fill("#fru-month", str(FIXTURE["month"]))
    page.fill("#fru-year", str(FIXTURE["year"]))
    page.fill("#fru-hour", str(FIXTURE["hour"]))
    page.select_option("#fru-gender", FIXTURE["gender"])
    page.fill("#fru-view-year", str(FIXTURE["viewYear"]))
    page.click(".fru-submit")
    page.wait_for_selector("#rc-bazi-overview", timeout=180000)
    page.wait_for_timeout(500)


def _shot(page, name: str) -> str:
    page.screenshot(path=os.path.join(OUT, name), full_page=False)
    return name


def _scroll_to(page, card_id: str) -> None:
    page.evaluate("id => { const el = document.getElementById('rc-' + id);"
                  " if (el) el.scrollIntoView({block:'start'}); }", card_id)
    page.wait_for_timeout(350)


def _expand(page, card_id: str) -> None:
    _scroll_to(page, card_id)
    button = page.locator("#rc-" + card_id).locator(".fru-rc-cta").first
    if button.count():
        button.click()
        page.wait_for_timeout(400)


def _open_technical(page, card_id: str) -> None:
    toggle = page.locator("#rc-" + card_id).locator(".fru-rc-cta-tech").first
    if toggle.count():
        toggle.click()
        page.wait_for_timeout(900)


def _collapsed_texts(page) -> dict:
    return page.evaluate(
        """() => {
          const out = {};
          document.querySelectorAll('.fru-rc').forEach(a => {
            const id = a.getAttribute('data-card');
            const parts = [];
            const eyebrow = a.querySelector('.fru-rc-eyebrow');
            if (eyebrow) parts.push(eyebrow.textContent);
            const h = a.querySelector('.fru-rc-headline');
            if (h) parts.push(h.textContent);
            a.querySelectorAll('.fru-rc-short p').forEach(p => parts.push(p.textContent));
            a.querySelectorAll('.fru-rc-signal-text').forEach(p => parts.push(p.textContent));
            out[id] = parts.join(' | ');
          });
          return out;
        }"""
    )


def main() -> int:
    shots = []
    measurements = {}
    failures = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        page = browser.new_page(viewport=MOBILE, device_scale_factor=2)
        _cast(page)

        # §5 — measured before anything is expanded, which is the state a reader arrives in.
        collapsed = _collapsed_texts(page)
        measurements["collapsedCards"] = sorted(collapsed)
        blob = "\n".join(v for k, v in collapsed.items() if k.startswith("bazi"))
        for pattern, name in FAIL_PATTERNS:
            if re.search(pattern, blob):
                failures.append(name)

        _scroll_to(page, "bazi-overview")
        shots.append(_shot(page, "01-mobile-bazi-overview-collapsed.png"))

        _expand(page, "bazi-overview")
        shots.append(_shot(page, "02-mobile-bazi-overview-expanded.png"))

        _open_technical(page, "bazi-overview")
        page.evaluate("() => { const b = document.querySelector('#rc-bazi-overview .fru-evidence');"
                      " if (b) b.scrollIntoView({block:'start'}); }")
        page.wait_for_timeout(400)
        shots.append(_shot(page, "03-mobile-bazi-technical.png"))

        _expand(page, "bazi-personality")
        shots.append(_shot(page, "04-mobile-bazi-personality.png"))

        _expand(page, "bazi-career")
        shots.append(_shot(page, "05-mobile-bazi-career.png"))

        _expand(page, "bazi-period")
        shots.append(_shot(page, "06-mobile-current-luck-pillar.png"))

        _expand(page, "bazi-year")
        shots.append(_shot(page, "07-mobile-viewing-year.png"))

        # The Tử Vi × Bát Tự comparison as a reader meets it — inside a Tử Vi card, not a Bát Tự one.
        _expand(page, "career")
        page.evaluate("() => { const b = document.querySelector('#rc-career .fru-bazi');"
                      " if (b) b.scrollIntoView({block:'center'}); }")
        page.wait_for_timeout(400)
        shots.append(_shot(page, "08-mobile-crosscheck-in-tuvi-card.png"))
        page.close()

        page = browser.new_page(viewport=DESKTOP, device_scale_factor=2)
        _cast(page)
        _scroll_to(page, "bazi-overview")
        shots.append(_shot(page, "09-desktop-bazi-section.png"))

        _expand(page, "bazi-period")
        shots.append(_shot(page, "10-desktop-current-luck-pillar.png"))

        _expand(page, "career")
        page.evaluate("() => { const b = document.querySelector('#rc-career .fru-bazi');"
                      " if (b) b.scrollIntoView({block:'center'}); }")
        page.wait_for_timeout(400)
        shots.append(_shot(page, "11-desktop-crosscheck-in-career.png"))

        measurements["baziCardsInDom"] = page.evaluate(
            "() => Array.from(document.querySelectorAll('.fru-rc'))"
            ".map(a => a.getAttribute('data-card')).filter(id => id && id.indexOf('bazi') === 0)")
        measurements["sectionHeading"] = page.evaluate(
            "() => { const s = document.getElementById('sec-bazi');"
            " const t = s && s.querySelector('.fru-sec-title'); return t ? t.textContent : ''; }")
        page.close()
        browser.close()

    missing = [c for c in EXPECTED if c not in (measurements.get("baziCardsInDom") or [])]
    if missing:
        failures.append("cards-missing:" + ",".join(missing))
    if not measurements.get("sectionHeading"):
        failures.append("section-heading-missing")

    report = {"base": BASE, "out": OUT, "screenshots": shots, "measurements": measurements,
              "failures": failures, "result": "PASS" if not failures else "FAIL"}
    with open(os.path.join(OUT, "screenshots.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)

    print(json.dumps({"screenshots": len(shots), "failures": failures,
                      "baziCardsInDom": measurements.get("baziCardsInDom"),
                      "heading": measurements.get("sectionHeading"), "out": OUT},
                     ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
