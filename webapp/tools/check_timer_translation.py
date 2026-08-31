"""Timer — prove saved Vietnamese text translates when loaded in English.

**Dev-only.** Run against a local app with Playwright installed:

    python webapp\\tools\\check_timer_translation.py --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import sys
import time

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


CHAIN = {
    "id": "vietnamese-chain",
    "name": "Buổi sáng",
    "purpose": "",
    "intro": "Hãy ngồi thoải mái.",
    "introTranslations": {},
    "language": "vi",
    "closing": [{"id": "custom", "text": "Cảm ơn bạn đã thực hành."}],
    "introSpeed": 0,
    "steps": [{
        "label": "Hít thở",
        "intro": "Hít vào thật chậm.",
        "translations": {},
        "sound": "temple",
        "seconds": 60,
    }],
    "owner": "author",
    "loads": 0,
    "mine": False,
    "starred": False,
    "createdAt": None,
    "updatedAt": None,
}

TRANSLATIONS = {
    "Hãy ngồi thoải mái.": "Sit comfortably.",
    "Hít thở": "Breathe",
    "Hít vào thật chậm.": "Breathe in slowly.",
    "Cảm ơn bạn đã thực hành.": "Thank you for practicing.",
}


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    return ok


def run_case(browser, base_url: str, *, legacy: bool) -> bool:
    chain = dict(CHAIN)
    if legacy:
        # Real pre-language rows serialize the new column as null until the migration has run, and
        # can already contain Vietnamese-only per-field caches from an earlier language switch.
        chain["language"] = None
        chain["steps"] = [{
            **CHAIN["steps"][0],
            "translations": {
                "label": {"vi": CHAIN["steps"][0]["label"]},
                "intro": {},
            },
        }]

    context = browser.new_context(service_workers="block")
    page = context.new_page()
    requests: list[dict] = []

    page.add_init_script("localStorage.setItem('timer-lang', 'en')")
    page.route("**/timer/config", lambda route: route.fulfill(json={
        "persists": True, "signIn": True, "signedIn": False, "translation": True,
        "maxSteps": 60, "maxSeconds": 86399, "maxIntro": 100000,
        "maxStepIntro": 100000, "closingPhrases": [], "maxClosingParts": 8,
        "maxClosingText": 500, "voice": False, "voiceMaxChars": 600,
        "voiceResources": [],
    }))
    page.route("**/timer/api/chains/explore*", lambda route: route.fulfill(
        json={"chains": [chain], "sort": "latest"}))
    page.route("**/timer/api/chains/*/load", lambda route: route.fulfill(
        json={"chainId": CHAIN["id"], "loads": 1}))

    def translate(route) -> None:
        body = route.request.post_data_json
        requests.append(body)
        # Let an edit's debounce expire while a legacy chain is being restored. The stale callback
        # must not label the newly loaded Vietnamese closing as English or suppress its translation.
        if legacy and body["text"] == CHAIN["intro"]:
            time.sleep(0.7)
        route.fulfill(json={"text": TRANSLATIONS[body["text"]]})

    page.route("**/timer/api/translate-intro", translate)
    page.route("**/timer/api/translate", translate)
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.click("#tm-tab-explore")
    page.wait_for_selector("#tm-explore .tm-card")
    if legacy:
        page.evaluate("""() => {
          const box = document.querySelector("#tm-closing-text");
          box.value = "An English edit that belongs to the previous chain.";
          box.dispatchEvent(new Event("input", { bubbles: true }));
        }""")
    page.click("#tm-explore .tm-card button:text-is('Load')")
    page.wait_for_function(
        """() => document.querySelector("#tm-intro").value === "Sit comfortably."
          && document.querySelector(".tm-item-label").value === "Breathe"
          && document.querySelector(".tm-item-intro-box").value === "Breathe in slowly."
          && document.querySelector("#tm-closing-text").value === "Thank you for practicing."
        """
    )

    values = page.evaluate("""() => ({
      lang: document.documentElement.lang,
      intro: document.querySelector("#tm-intro").value,
      label: document.querySelector(".tm-item-label").value,
      stepIntro: document.querySelector(".tm-item-intro-box").value,
      closing: document.querySelector("#tm-closing-text").value,
    })""")
    expected_requests = {
        (text, "vi", "en") for text in TRANSLATIONS
    }
    actual_requests = {
        (body.get("text"), body.get("source"), body.get("target")) for body in requests
    }
    label = "legacy chain" if legacy else "language-tagged chain"
    ok = check(f"{label}: English is selected", values["lang"] == "en", str(values))
    ok &= check(f"{label}: all authored text is translated", values == {
        "lang": "en",
        "intro": "Sit comfortably.",
        "label": "Breathe",
        "stepIntro": "Breathe in slowly.",
        "closing": "Thank you for practicing.",
    }, str(values))
    ok &= check(f"{label}: Vietnamese was sent as the source",
                actual_requests == expected_requests, str(requests))
    context.close()
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        ok = run_case(browser, args.base_url, legacy=False)
        ok &= run_case(browser, args.base_url, legacy=True)
        browser.close()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
