"""§61 — the screenshot review package. Real rendered pages, not mock JSON.

Also does the visual assertions §38/§62 ask for while the page is in front of it: counts what is
visible on first load, proves no technical panel is expanded by default, and counts the interactions
needed to reach Career, the current decade and the current year.
"""
import json
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "http://127.0.0.1:9007")
#: Repo root, not ``webapp/``. Everything under ``webapp/`` is zipped and deployed to App Service,
#: so a review package written there would ship a few megabytes of screenshots to production.
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("FR_SHOTS", os.path.join(_REPO, ".ux_package", "screenshots"))
os.makedirs(OUT, exist_ok=True)

DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}

metrics = {}


def cast(page):
    page.goto(f"{BASE}/fate_reader/reading", wait_until="networkidle")
    page.fill("#fru-day", "6")
    page.fill("#fru-month", "5")
    page.fill("#fru-year", "1987")
    page.fill("#fru-hour", "10")
    page.select_option("#fru-gender", "nữ")
    page.fill("#fru-view-year", "2026")
    page.click(".fru-submit")
    page.wait_for_selector("#fru-reading:not([hidden])", timeout=60000)
    page.wait_for_selector(".fru-card", timeout=60000)
    page.wait_for_timeout(400)


def shot(page, name):
    path = os.path.join(OUT, f"{name}.png")
    # A full-page screenshot paints a `position: sticky` element wherever it sat when the capture
    # started, so the header stamps itself across the middle of the image. That is an artefact of
    # the capture, not of the page — neutralising it for the shot is what makes the review package
    # show what a reader actually sees rather than something no one has ever seen.
    page.add_style_tag(content=".fru-head, .fru-nav, .fru-context { position: static !important; }")
    page.wait_for_timeout(120)
    page.screenshot(path=path, full_page=True)
    page.evaluate("""() => {
      const tags = document.querySelectorAll('style');
      const last = tags[tags.length - 1];
      if (last && last.textContent.includes('position: static !important')) last.remove();
    }""")
    print(f"  wrote {name}.png")


def open_topic(page, title):
    page.click(f".fru-card-title:text-is('{title}') >> xpath=ancestor::button")
    page.wait_for_selector("#fru-pane-topic:not([hidden])", timeout=20000)
    page.wait_for_timeout(300)


def measure_first_load(page):
    """§43 — what a reader must process before they find what they came for."""
    return page.evaluate(
        """() => {
      const pane = document.querySelector('#fru-pane-overview');
      const visible = (el) => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
      };
      const textNodes = [];
      pane.querySelectorAll('p, li, dd, dt, h1, h2, h3, span').forEach((el) => {
        if (!visible(el)) return;
        const t = (el.textContent || '').trim();
        if (t && el.children.length === 0) textNodes.push(t);
      });
      const expanded = document.querySelectorAll('[aria-expanded="true"]').length;
      const evidenceOpen = Array.from(document.querySelectorAll('.fru-evidence-body'))
        .filter((e) => !e.hidden).length;
      return {
        visibleLines: textNodes.length,
        visibleChars: textNodes.join(' ').length,
        primaryChoices: document.querySelectorAll('#fru-card-grid .fru-card').length,
        secondaryChoices: document.querySelectorAll('#fru-secondary-grid .fru-chip').length,
        expandedControls: expanded,
        technicalPanelsExpanded: evidenceOpen,
        starFactsVisible: textNodes.filter((t) => / tại địa chi /.test(t)).length,
        text: textNodes,
      };
    }"""
    )


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # ---------- desktop ----------
        ctx = browser.new_context(viewport=DESKTOP, device_scale_factor=1, locale="vi-VN")
        page = ctx.new_page()
        cast(page)

        metrics["firstLoad"] = measure_first_load(page)
        shot(page, "01_overview_desktop")

        open_topic(page, "Bạn là ai")
        shot(page, "02_personality_desktop")

        page.click("#fru-back")
        page.wait_for_selector("#fru-pane-overview:not([hidden])")
        open_topic(page, "Sự nghiệp")
        metrics["clicksToCareer"] = 1
        metrics["careerTechnicalExpandedByDefault"] = page.eval_on_selector_all(
            ".fru-evidence-body", "els => els.filter(e => !e.hidden).length")
        shot(page, "03_career_default_desktop")

        page.click(".fru-evidence-toggle")
        page.wait_for_selector(".fru-evidence-group", timeout=30000)
        page.wait_for_timeout(500)
        shot(page, "04_career_technical_expanded_desktop")
        metrics["evidenceGroupsRendered"] = page.eval_on_selector_all(
            ".fru-evidence-group h4", "els => els.map(e => e.textContent.trim())")
        metrics["evidenceFacetRows"] = page.eval_on_selector_all(".fru-facet", "els => els.length")

        page.click("#fru-back")
        open_topic(page, "Tình cảm")
        shot(page, "05_relationship_desktop")

        page.click("#fru-back")
        page.click(".fru-chip:text-is('Đại vận')")
        page.wait_for_selector("#fru-pane-decades:not([hidden])")
        page.wait_for_timeout(400)
        metrics["clicksToCurrentDecade"] = 1
        metrics["timelineItems"] = page.eval_on_selector_all(".fru-tl-item", "els => els.length")
        metrics["currentDecadeExpandedByDefault"] = page.eval_on_selector_all(
            ".fru-decade-detail[data-now='true']", "els => els.length")
        shot(page, "06_decade_timeline_desktop")
        shot(page, "07_current_decade_desktop")

        page.click("#fru-back")
        open_topic(page, "Năm 2026")
        metrics["clicksToCurrentYear"] = 1
        shot(page, "08_current_year_desktop")

        page.click("#fru-back")
        page.click(".fru-chip:text-is('Lá số 12 cung')")
        page.wait_for_timeout(400)
        shot(page, "09_chart_view_desktop")

        page.click("#fru-back")
        page.click(".fru-chip:text-is('Phương pháp & nguồn')")
        page.wait_for_timeout(400)
        shot(page, "10_method_sources_desktop")

        # Accessibility spot-checks while a real browser is here.
        metrics["a11y"] = page.evaluate(
            """() => {
          const toggles = Array.from(document.querySelectorAll('.fru-evidence-toggle'));
          const tabs = Array.from(document.querySelectorAll('.fru-tl-item'));
          const buttons = Array.from(document.querySelectorAll('button'));
          const small = buttons.filter((b) => {
            const r = b.getBoundingClientRect();
            return r.height > 0 && r.height < 44;
          }).length;
          const inputs = Array.from(document.querySelectorAll('input, select'));
          const smallText = inputs.filter(
            (i) => parseFloat(getComputedStyle(i).fontSize) < 16).length;
          return {
            evidenceTogglesWithAriaExpanded:
              toggles.filter((t) => t.hasAttribute('aria-expanded')).length,
            evidenceToggles: toggles.length,
            timelineTabsWithAriaSelected:
              tabs.filter((t) => t.hasAttribute('aria-selected')).length,
            buttonsUnder44px: small,
            inputsUnder16px: smallText,
          };
        }"""
        )
        ctx.close()

        # ---------- mobile ----------
        ctx = browser.new_context(viewport=MOBILE, device_scale_factor=2, is_mobile=True,
                                  has_touch=True, locale="vi-VN")
        page = ctx.new_page()
        cast(page)
        metrics["firstLoadMobile"] = measure_first_load(page)
        shot(page, "11_overview_mobile")

        page.click("#fru-nav-toggle")
        page.wait_for_timeout(350)
        shot(page, "12_navigation_mobile")
        page.click("#fru-nav-toggle")
        page.wait_for_timeout(250)

        open_topic(page, "Sự nghiệp")
        shot(page, "13_career_mobile")

        page.click(".fru-evidence-toggle")
        page.wait_for_selector(".fru-evidence-group", timeout=30000)
        page.wait_for_timeout(500)
        shot(page, "14_career_technical_mobile")

        page.click("#fru-back")
        page.click(".fru-chip:text-is('Đại vận')")
        page.wait_for_selector("#fru-pane-decades:not([hidden])")
        page.wait_for_timeout(400)
        shot(page, "15_decade_timeline_mobile")
        shot(page, "16_current_decade_mobile")

        page.click("#fru-back")
        open_topic(page, "Năm 2026")
        shot(page, "17_current_year_mobile")

        ctx.close()
        browser.close()

    path = os.path.join(os.path.dirname(OUT), "ux_visual_metrics.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)
    print("\nmetrics:", json.dumps({k: v for k, v in metrics.items()
                                    if k not in ("firstLoad", "firstLoadMobile")},
                                   ensure_ascii=False, indent=1))
    fl = metrics["firstLoad"]
    print("first load (desktop):", json.dumps(
        {k: v for k, v in fl.items() if k != "text"}, ensure_ascii=False))


if __name__ == "__main__":
    run()
