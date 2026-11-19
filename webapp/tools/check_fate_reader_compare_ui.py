"""Drive a real browser and prove the comparison block is on the page, and works.

Run against a local server started with production's flags:

    cd webapp
    $env:FATE_READER_NEW_FRAMEWORK="1"; $env:FATE_READER_READING_STRUCTURE_V2="1"; $env:PORT="9003"
    python app.py
    C:\\Python\\Python311\\python.exe webapp\\tools\\check_fate_reader_compare_ui.py [base_url]

``check_fate_reader_compare.py`` next to this one proves the routes and the markup. This proves the
*rendered* page, which is the half that was actually broken: the routes never stopped working, and
markup that exists but is never unhidden looks exactly the same to a reader as markup that is not
there. So this asserts visibility transitions, not presence — hidden on the doorway, visible at the
foot of the reading, and the right blocks for the right sign-in state.

It signs in by forging the Flask session cookie with ``FLASK_SECRET_KEY`` rather than driving
Google's OAuth, which cannot be automated. The cookie is the same one ``/auth/callback`` sets, so the
server-side path exercised is the real one.

The compare target is seeded over HTTP rather than through the UI, deliberately: a cast is the
expensive thing here (two model calls), and saving is exercised through the button anyway. That
keeps this check to two casts instead of three.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import requests
from flask.sessions import TaggedJSONSerializer
from itsdangerous import URLSafeTimedSerializer
from playwright.sync_api import sync_playwright

WEBAPP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBAPP))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:9003"
USER = {"sub": "check-compare-ui", "email": "ui@example.com", "name": "Người kiểm tra"}
SEEDED_NAME = "Bạn đời (kiểm tra UI)"
SEEDED_BIRTH = {"day": 12, "month": 9, "year": 1990, "hour": 4, "gender": "nam", "viewYear": 2026}
CAST_TIMEOUT_MS = 600_000  # a cast is two model calls; locally, behind a failover, it is minutes


def session_cookie(secret: str) -> str:
    """The exact cookie Flask's SecureCookieSessionInterface writes for ``session['user']``."""
    serializer = URLSafeTimedSerializer(
        secret,
        salt="cookie-session",
        serializer=TaggedJSONSerializer(),
        signer_kwargs={"key_derivation": "hmac", "digest_method": hashlib.sha1},
    )
    return serializer.dumps({"user": USER})


def cast(page) -> None:
    page.fill("#fru-day", "6")
    page.fill("#fru-month", "5")
    page.fill("#fru-year", "1987")
    page.fill("#fru-hour", "10")
    page.select_option("#fru-gender", "nữ")
    page.click(".fru-submit")
    page.wait_for_selector("#fru-reading:not([hidden])", timeout=CAST_TIMEOUT_MS)


def seed_target(cookie: str) -> str:
    """Save one chart for the test user over HTTP, so the picker has something in it."""
    jar = {"session": cookie}
    chart = requests.post(f"{BASE}/fate_reader/api/chart", json=SEEDED_BIRTH, timeout=120).json()
    saved = requests.post(f"{BASE}/fate_reader/api/saved", json={
        "name": SEEDED_NAME, "chart": chart.get("chart") or chart, "birth": SEEDED_BIRTH,
        "lang": "vi",
    }, cookies=jar, timeout=120)
    saved.raise_for_status()
    return saved.json()["id"]


def clear_saved(cookie: str) -> int:
    """Leave the account as it was found — this check saves through the UI as well as seeding."""
    jar = {"session": cookie}
    listed = requests.get(f"{BASE}/fate_reader/api/saved", cookies=jar, timeout=60).json()
    removed = 0
    for item in listed.get("charts", []):
        requests.delete(f"{BASE}/fate_reader/api/saved/{item['id']}", cookies=jar, timeout=60)
        removed += 1
    return removed


def main() -> int:
    from dotenv import load_dotenv  # noqa: PLC0415 — only this script needs it

    load_dotenv(WEBAPP.parent / ".env")
    secret = os.environ.get("FLASK_SECRET_KEY")
    if not secret:
        print("FAIL: FLASK_SECRET_KEY is unset, so the signed-in half cannot be driven")
        return 1
    cookie = session_cookie(secret)

    clear_saved(cookie)
    seeded_id = seed_target(cookie)
    print(f"seeded OK: one compare target ({seeded_id[:8]}…) saved for the test user")

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            # A phone, because that is what these apps are shaped for and where a control that
            # overflows its row stops being tappable.
            context = browser.new_context(viewport={"width": 390, "height": 844})
            errors: list[str] = []

            # --- signed out ----------------------------------------------------------------------
            page = context.new_page()
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(f"{BASE}/fate_reader/", wait_until="domcontentloaded")
            if page.locator("#frv2-match").is_visible():
                print("FAIL: the comparison block is visible on the doorway")
                return 1
            print("doorway OK: no comparison block before there is a reading")

            cast(page)
            page.wait_for_selector("#frv2-match:not([hidden])", timeout=30_000)
            if not page.locator("#frv2-match-signin").is_visible():
                print("FAIL: signed out, the block does not offer sign-in")
                return 1
            if page.locator("#frv2-match-compare").is_visible():
                print("FAIL: signed out, the comparison controls are exposed")
                return 1
            if page.get_attribute("#frv2-match-login", "target") != "_top":
                print("FAIL: the sign-in link would open inside the launcher's iframe")
                return 1
            # At the foot of the reading, after the parts — where a comparison belongs.
            position = page.evaluate(
                """() => {
                    const parts = document.getElementById('frv2-parts');
                    const block = document.getElementById('frv2-match');
                    return parts.compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING
                      ? 'after' : 'before';
                }"""
            )
            if position != "after":
                print(f"FAIL: the block is {position} the reading, not at its foot")
                return 1
            print("signed out OK: sign-in prompt only, target=_top, at the foot of the reading")
            page.close()

            # --- signed in -----------------------------------------------------------------------
            host = BASE.split("//", 1)[1].split(":", 1)[0]
            context.add_cookies([{"name": "session", "value": cookie, "domain": host, "path": "/"}])
            page = context.new_page()
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(f"{BASE}/fate_reader/", wait_until="domcontentloaded")
            cast(page)
            page.wait_for_selector("#fru-save-form:not([hidden])", timeout=30_000)
            page.wait_for_selector("#frv2-match-select:not([hidden])", timeout=30_000)
            options = page.locator("#frv2-match-select option").all_inner_texts()
            if len(options) != 1 or SEEDED_NAME not in options[0]:
                print(f"FAIL: the picker offers {options}, expected only the seeded chart")
                return 1
            print(f"signed in OK: picker holds “{options[0]}”")

            # Save the chart on screen through the saved-profile panel (#212 owns saving), and prove
            # the picker refreshes and does not then offer that profile against itself.
            page.fill("#fru-save-name", "Lá số kiểm tra UI")
            page.click("#fru-save-btn")
            page.wait_for_selector("#fru-save-current:not([hidden])", timeout=60_000)
            saved_name = page.locator("#fru-save-current-name").inner_text()
            after = page.locator("#frv2-match-select option").all_inner_texts()
            if len(after) != 1 or SEEDED_NAME not in after[0]:
                print(f"FAIL: after saving, the picker offers {after} — either it did not refresh, "
                      "or the profile is offered against itself")
                return 1
            print(f"save OK: “{saved_name}”; picker refreshed and self-exclusion holds "
                  f"({len(after)} target)")

            # --- the named checklist ----------------------------------------------------------
            #
            # The comparison used to be one request behind one line of text ("Đang so sánh…") for
            # the whole wait, which is the single spinner the rest of this app was written to
            # remove. It is now two named steps over two requests, so this asserts the checklist
            # names both up front, that the breakdown lands on screen while the model half is still
            # running, and that the box is taken away once the narrative arrives.
            page.click("#frv2-match-btn")
            page.wait_for_selector("#frv2-match-steps .fru-steps-item", timeout=30_000)
            named = page.evaluate(
                """() => [...document.querySelectorAll('#frv2-match-steps .fru-steps-item')]
                     .map((li) => [li.dataset.step,
                                   li.querySelector('.fru-steps-label').textContent,
                                   li.className])"""
            )
            if [n[0] for n in named] != ["compare", "analysis"]:
                print(f"FAIL: the checklist named {named}, expected ['compare', 'analysis']")
                return 1
            if "is-running" not in named[0][2]:
                print(f"FAIL: the first step was not running when the wait began: {named[0]}")
                return 1
            print(f"steps OK: checklist names {[n[1] for n in named]} up front, "
                  "with only the first running")

            page.wait_for_selector("#frv2-match-result:not([hidden])", timeout=300_000)
            verdict = page.locator(".frv2-match-verdict-val").inner_text()
            if not verdict.strip():
                print("FAIL: the comparison rendered with no verdict")
                return 1
            reasons = page.locator(".frv2-match-group li").count()
            print(f"compare OK: verdict “{verdict}”, {reasons} named relationship(s) on screen")

            # The narrative is a second request, so it arrives after the breakdown is readable.
            page.wait_for_selector(".frv2-match-analysis", timeout=300_000)
            page.wait_for_function(
                "() => !document.querySelector('#frv2-match-steps .fru-steps-item')",
                timeout=300_000,
            )
            if not page.locator("#frv2-match-refresh").is_visible():
                print("FAIL: 'Làm mới' stayed hidden after a narrative arrived")
                return 1
            print("analysis OK: narrative arrived as its own step, checklist cleared, "
                  "“Làm mới” offered")

            # Every text control at 16px or larger, or iOS zooms on focus regardless of the
            # platform viewport lock.
            small = page.evaluate(
                """() => [...document.querySelectorAll('#frv2-match input, #frv2-match select')]
                     .map((n) => [n.id, parseFloat(getComputedStyle(n).fontSize)])
                     .filter(([, size]) => size < 16)"""
            )
            if small:
                print(f"FAIL: sub-16px controls would trigger the iOS focus zoom: {small}")
                return 1
            print("inputs OK: every control is at least 16px")

            if errors:
                print(f"FAIL: {len(errors)} page error(s): {errors[:3]}")
                return 1
            browser.close()
    finally:
        print(f"cleanup: removed {clear_saved(cookie)} saved chart(s)")

    print("\nALL UI CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
