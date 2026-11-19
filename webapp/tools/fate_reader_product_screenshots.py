"""§43 — the seven review screenshots for ``FR_PRODUCT_INTERPRETATION_POLICY_v1.0``.

Complementary to :mod:`fate_reader_user_content_screenshots`, which shoots the four surfaces the
*copy* refinement was reviewed against. This release is reviewed against a different question — does
each topic now say something about the reader — so it shoots the topics §36 names by hand, at
desktop and at phone width, and asserts on each one that the §31 blocks are actually painted.

That assertion is the point of taking them here rather than trusting the server model. A field the
payload carries and the client never renders passes every server-side check and fails a human
looking at the screen, and this release added four such fields at once.

    $env:FATE_READER_NEW_FRAMEWORK = "1"
    $env:FATE_READER_USER_READING_UI = "1"     # review only — production stays OFF (§42)
    python webapp\\app.py                       # on some port
    $env:FR_BASE = "http://127.0.0.1:9007"
    python webapp\\tools\\fate_reader_product_screenshots.py
"""

from __future__ import annotations

import json
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "http://127.0.0.1:9007")
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("FR_SHOTS",
                     os.path.join(_REPO, ".product_interpretation_v1", "screenshots"))
os.makedirs(OUT, exist_ok=True)

DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}

#: The fixture §36 names.
BIRTH = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: Topic id → file stem. §36's list, plus the two period surfaces.
#:
#: ``current-decade`` is reached through the **Đại vận** pane rather than by a nav entry of its own:
#: which decade is current depends on the viewing year, so the timeline owns it and expands it in
#: place. Naming the real control here rather than inventing one is the difference between a
#: screenshot of the decade reading and a missing file with a plausible-looking name.
TOPICS = (
    ("identity", "10_ban_la_ai", "identity"),
    ("personality", "11_tinh_cach", "personality"),
    ("career", "12_su_nghiep", "career"),
    ("finance", "13_tai_chinh", "finance"),
    ("love", "14_tinh_cam", "love"),
    ("property", "15_nha_cua", "property"),
    ("current-decade", "16_giai_doan_hien_tai", "decades"),
    ("current-year", "17_nam_2026", "current-year"),
)

#: Which pane each control opens into, so the screenshot waits for the right thing to paint.
PANE_FOR = {"decades": "#fru-pane-decades"}

#: The block headings §31 requires. Absence is a failure, not a warning: the whole release is the
#: claim that these blocks now have content.
REQUIRED_HEADINGS = ("Luận giải", "Mặt thuận", "Điểm cần lưu ý")


def _fill_and_open(page) -> None:
    page.goto(f"{BASE}/fate_reader/", wait_until="networkidle")
    page.fill("#fru-day", str(BIRTH["day"]))
    page.fill("#fru-month", str(BIRTH["month"]))
    page.fill("#fru-year", str(BIRTH["year"]))
    page.fill("#fru-hour", str(BIRTH["hour"]))
    page.select_option("#fru-gender", BIRTH["gender"])
    page.fill("#fru-view-year", str(BIRTH["viewYear"]))
    page.click(".fru-submit")
    page.wait_for_selector("#fru-reading:not([hidden])", timeout=120000)
    page.wait_for_selector("#fru-card-grid li", timeout=120000)


def _open_topic(page, topic_id: str) -> bool:
    """Navigate to one topic. ``False`` when the reading has no such card."""
    page.evaluate("id => { if (window.__fruOpen) window.__fruOpen(id); }", topic_id)
    try:
        page.wait_for_selector(f"#fru-pane-topic:not([hidden])", timeout=5000)
        return True
    except Exception:  # noqa: BLE001 — fall back to clicking a nav link
        pass
    link = page.query_selector(f"[data-nav='{topic_id}']") or page.query_selector(
        f"button:has-text('{topic_id}')")
    if link is None:
        return False
    link.click()
    page.wait_for_selector("#fru-pane-topic:not([hidden])", timeout=10000)
    return True


def main() -> int:
    findings: dict = {"shots": [], "missingBlocks": [], "emptyBlocks": []}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for label, viewport in (("desktop", DESKTOP), ("mobile", MOBILE)):
            context = browser.new_context(viewport=viewport, device_scale_factor=1)
            page = context.new_page()
            _fill_and_open(page)

            path = os.path.join(OUT, f"20_overview_{label}.png")
            page.screenshot(path=path, full_page=True)
            findings["shots"].append(os.path.basename(path))

            for topic_id, stem, control in TOPICS:
                # Nav is the only supported way in; a topic with no card is reported, not skipped
                # silently, because "the card is missing" and "the card is empty" are different
                # failures and only one of them is about this release.
                # The nav buttons carry ``data-target`` (see ``navLink`` in fate_reader_user.js).
                target = page.query_selector(f'.fru-nav-link[data-target="{control}"]')
                if target is None:
                    findings["missingBlocks"].append(f"{label}/{topic_id}: no control found")
                    continue
                # On phone width the nav is collapsed, so the link is present but not visible.
                # Dispatching the event exercises the same handler the user's tap would, without
                # requiring the drawer to be open in the screenshot.
                if label == "desktop":
                    target.click()
                else:
                    target.dispatch_event("click")
                page.wait_for_timeout(400)
                path = os.path.join(OUT, f"{stem}_{label}.png")
                page.screenshot(path=path, full_page=True)
                findings["shots"].append(os.path.basename(path))

                pane = PANE_FOR.get(control, "#fru-pane-topic")
                text = page.inner_text(pane)
                for heading in REQUIRED_HEADINGS:
                    if heading.upper() not in text.upper():
                        findings["emptyBlocks"].append(f"{label}/{topic_id}: no {heading!r}")
                back = page.query_selector("#fru-back")
                if back:
                    back.dispatch_event("click")
                    page.wait_for_timeout(250)
            context.close()
        browser.close()

    findings["passed"] = not findings["missingBlocks"] and not findings["emptyBlocks"]
    print(json.dumps(findings, ensure_ascii=False, indent=1))
    with open(os.path.join(OUT, "product_screenshots.json"), "w", encoding="utf-8") as handle:
        json.dump(findings, handle, ensure_ascii=False, indent=1)
    return 0 if findings["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
