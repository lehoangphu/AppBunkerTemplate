"""§20 — the six screenshots the level 1–2 refinement is reviewed against, plus the visual counts.

Deliberately six rather than the seventeen :mod:`fate_reader_ux_screenshots` takes. That pass was
reviewing a *layout*, so it needed every surface; this one is reviewing *what the copy says* on the
four screens the brief names, and a reviewer asked to check "no methodology prose" against seventeen
images checks it against none of them.

It also re-measures the acceptance targets **in the browser**, which is not redundant with the
server-side pass. The server model is what the lint reads; this is what a reader's eyes land on. The
two agreeing is the point — a field the model carries but the client never renders would pass the
lint and fail a human, and the reverse is how a "clean" model still ships a technical string that
the template hardcoded.

    $env:FATE_READER_NEW_FRAMEWORK = "1"
    $env:FATE_READER_USER_READING_UI = "1"     # review only — production stays OFF (§24)
    python webapp\\app.py                       # on some port
    $env:FR_BASE = "http://127.0.0.1:9007"
    python webapp\\tools\\fate_reader_user_content_screenshots.py
"""

from __future__ import annotations

import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "http://127.0.0.1:9007")
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("FR_SHOTS", os.path.join(_REPO, ".user_content_package", "screenshots"))
os.makedirs(OUT, exist_ok=True)

DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}

#: The reader-visible tells §21 counts, as they appear on a painted page. Kept in step with
#: :data:`fate_reader.user_copy.METHODOLOGY_MARKERS` by the check below, which fails if this list
#: stops being a subset of what the server-side detector looks for — two drifting copies of "what
#: counts as methodology" would let the browser pass while the model fails, or the reverse.
VISUAL_MARKERS = (
    (r"\d+\s*dữ kiện", "approved-fact-count"),
    (r"dữ kiện đã duyệt", "approved-fact-set"),
    (r"cùng\s+\d+\s+[^)]{0,24}nữa", "truncation-count"),
    (r"khung phụ thuộc", "dependency-frame"),
    (r"nhóm bối cảnh", "context-group"),
    (r"bộ quy tắc hiện", "ruleset-status"),
    (r"quy tắc có nguồn", "ruleset-status"),
    (r"\blớp\s+(?:nguyên cục|đại vận|lưu niên)", "layer-mechanics"),
    (r"\b(?:ba|hai)\s+lớp\b", "layer-mechanics"),
)

#: §9 — the one sentence that is allowed to name the ruleset, and only on the overview.
CENTRAL_NOTICE = "Fate Reader chỉ đưa ra những kết luận có đủ cơ sở"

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
    page.wait_for_selector("#fru-reading:not([hidden])", timeout=60000)
    page.wait_for_selector(".fru-card", timeout=60000)
    page.wait_for_timeout(400)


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


def visible_text(page, selector: str) -> list[str]:
    """Every visible leaf string inside ``selector``. What a reader actually reads, not the DOM."""
    return page.evaluate(
        """(sel) => {
      const root = document.querySelector(sel);
      if (!root) return [];
      const visible = (el) => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
      };
      const out = [];
      root.querySelectorAll('p, li, dd, dt, h1, h2, h3, h4, h5, span').forEach((el) => {
        if (!visible(el)) return;
        const t = (el.textContent || '').trim();
        if (t && el.children.length === 0) out.push(t);
      });
      return out;
    }""", selector)


def audit(lines: list[str], *, allow_central: bool) -> dict:
    """The §21 targets, counted over painted text."""
    hits: list[dict] = []
    for line in lines:
        for pattern, marker in VISUAL_MARKERS:
            if re.search(pattern, line, re.IGNORECASE):
                if allow_central and CENTRAL_NOTICE in line:
                    continue
                hits.append({"marker": marker, "text": line[:200]})
    return {
        "visibleLines": len(lines),
        "visibleCharacters": sum(len(t) for t in lines),
        "methodologyHits": hits,
        "methodologyHitCount": len(hits),
        "factCountHits": len([h for h in hits if h["marker"] in
                              ("approved-fact-count", "approved-fact-set", "truncation-count")]),
        "starFactsVisible": len([t for t in lines if " tại địa chi " in t]),
    }


def open_topic(page, title: str) -> None:
    page.click(f".fru-card-title:text-is('{title}') >> xpath=ancestor::button")
    page.wait_for_selector("#fru-pane-topic:not([hidden])", timeout=20000)
    page.wait_for_timeout(300)


def check_markers_are_a_subset() -> list[str]:
    """The browser list must not look for anything the server-side detector does not (see above)."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from fate_reader import user_copy  # noqa: PLC0415 — needs the path set first.

    known = {marker_id for marker_id, _ in user_copy.METHODOLOGY_MARKERS}
    return sorted({marker for _p, marker in VISUAL_MARKERS if marker not in known})


def run() -> int:
    drift = check_markers_are_a_subset()
    metrics["visualMarkersNotInServerDetector"] = drift

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        ctx = browser.new_context(viewport=DESKTOP, device_scale_factor=1, locale="vi-VN")
        page = ctx.new_page()
        cast(page)

        # 01 — overview, desktop. Target: no methodology prose.
        metrics["overviewDesktop"] = audit(
            visible_text(page, "#fru-pane-overview"), allow_central=True)
        metrics["overviewDesktop"]["centralNoticePresent"] = page.evaluate(
            """(needle) => (document.querySelector('#fru-pane-overview')?.textContent || '')
                 .includes(needle)""", CENTRAL_NOTICE)
        shot(page, "01_overview_desktop")

        # 03 — career, default. Target: no fact counts.
        open_topic(page, "Sự nghiệp")
        metrics["careerDefault"] = audit(visible_text(page, "#fru-pane-topic"), allow_central=False)
        metrics["careerDefault"]["technicalPanelsExpanded"] = page.eval_on_selector_all(
            ".fru-evidence-body", "els => els.filter(e => !e.hidden).length")
        metrics["careerNoiGon"] = audit(visible_text(page, "#fru-pane-topic .fru-noigon"),
                                        allow_central=False)
        shot(page, "03_career_default")

        # 04 — career, technical expanded. Target: full evidence still available.
        page.click(".fru-evidence-toggle")
        page.wait_for_selector(".fru-evidence-group", timeout=30000)
        page.wait_for_timeout(500)
        metrics["careerExpanded"] = {
            "evidenceGroups": page.eval_on_selector_all(
                ".fru-evidence-group h4", "els => els.map(e => e.textContent.trim())"),
            "facetRows": page.eval_on_selector_all(".fru-facet", "els => els.length"),
            "methodNotes": page.eval_on_selector_all(
                ".fru-evidence-method li", "els => els.map(e => e.textContent.trim())"),
            "starFactsVisible": len([t for t in visible_text(page, "#fru-pane-topic")
                                     if " tại địa chi " in t]),
        }
        shot(page, "04_career_technical_expanded")

        # 05 — current decade. Target: no engine mechanics.
        page.click("#fru-back")
        page.wait_for_selector("#fru-pane-overview:not([hidden])")
        page.click(".fru-chip:text-is('Đại vận')")
        page.wait_for_selector("#fru-pane-decades:not([hidden])")
        page.wait_for_timeout(400)
        metrics["currentDecade"] = audit(
            visible_text(page, ".fru-decade-detail"), allow_central=False)
        shot(page, "05_current_decade")

        # 06 — current year. Target: no layer lecture.
        page.click("#fru-back")
        page.wait_for_selector("#fru-pane-overview:not([hidden])")
        open_topic(page, "Năm 2026")
        metrics["currentYear"] = audit(visible_text(page, "#fru-pane-topic"), allow_central=False)
        shot(page, "06_current_year")
        ctx.close()

        # 02 — overview, mobile.
        ctx = browser.new_context(viewport=MOBILE, device_scale_factor=2, is_mobile=True,
                                  has_touch=True, locale="vi-VN")
        page = ctx.new_page()
        cast(page)
        metrics["overviewMobile"] = audit(
            visible_text(page, "#fru-pane-overview"), allow_central=True)
        shot(page, "02_overview_mobile")
        ctx.close()
        browser.close()

    surfaces = ("overviewDesktop", "overviewMobile", "careerDefault", "careerNoiGon",
                "currentDecade", "currentYear")
    total = sum(metrics[s]["methodologyHitCount"] for s in surfaces)
    fact_counts = sum(metrics[s]["factCountHits"] for s in surfaces)
    metrics["acceptance"] = {
        "methodologyHitsOnReviewedSurfaces": total,
        "factCountHitsOnReviewedSurfaces": fact_counts,
        "centralNoticeOnOverview": metrics["overviewDesktop"]["centralNoticePresent"],
        "careerTechnicalPanelsExpandedByDefault":
            metrics["careerDefault"]["technicalPanelsExpanded"],
        "evidenceStillCompleteWhenExpanded":
            len(metrics["careerExpanded"]["evidenceGroups"]) >= 4
            and metrics["careerExpanded"]["facetRows"] > 8,
        "methodNotesReachableInLevel3": len(metrics["careerExpanded"]["methodNotes"]),
        "visualMarkerDrift": drift,
        "passed": (total == 0 and fact_counts == 0 and not drift
                   and metrics["overviewDesktop"]["centralNoticePresent"]
                   and metrics["careerDefault"]["technicalPanelsExpanded"] == 0
                   and len(metrics["careerExpanded"]["methodNotes"]) > 0),
    }

    path = os.path.join(os.path.dirname(OUT), "screenshot_acceptance.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)
    print("\nacceptance:", json.dumps(metrics["acceptance"], ensure_ascii=False, indent=1))
    return 0 if metrics["acceptance"]["passed"] else 1


if __name__ == "__main__":
    sys.exit(run())
