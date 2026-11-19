"""The add-task confirmation overlay must let you change the model, and that choice must be filed.

**Dev-only, and local-only.** It drives a real Chromium through Playwright, which is deliberately
*not* in ``webapp/requirements.txt`` — same rule as ``tools/generate_pwa_icons.py`` and Pillow.
Install it only when you want to run the check::

    pip install playwright && playwright install chromium
    # in another shell, with Google auth off so the builder form is not disabled:
    $env:PORT=9014; $env:GOOGLE_CLIENT_ID=""; $env:GOOGLE_CLIENT_SECRET=""; python app.py
    python tools/check_masterbuilder_confirm_model.py http://127.0.0.1:9014

Point it at production and it times out on ``#mb-app`` rather than failing an assertion: signed out,
``masterbuilder/__init__.py`` renders an empty app list and disables the form, so there is no task to
build. That is the page working as intended, not a regression — run it against a local server.

What this pins, and why each part is here:

The confirmation overlay used to print the model as static text taken from Advanced. Advanced is a
collapsed ``<details>``, so in practice nobody opened it and every task went to the queue as "any
available model" — the last screen before Submit showed the routing decision without offering any
way to take it. The overlay now carries a real ``<select>``.

Four properties are load-bearing and each one has failed in a draft of this change:

1. The picker exists on the overlay and offers the live agent models **plus** "any".
2. It opens on whatever Advanced was set to, rather than resetting to "any" — the two pickers are
   one decision, not two.
3. Changing it changes **what is POSTed**. A picker that only repaints is worse than no picker,
   because it says the task was routed somewhere it was not. This is checked against the real
   request body, not against the DOM.
4. Choosing "any available model" **removes** ``payload.model`` rather than sending an empty
   string, and a model whose agent has gone offline is still offered rather than silently dropped
   back to "any".
"""

import json
import sys

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:9014").rstrip("/")

AGENTS = {
    "agents": [
        {"agentId": "a1", "name": "One", "model": "claude-opus-5", "status": "available"},
        {"agentId": "a2", "name": "Two", "model": "gpt-5.6-luna", "status": "available"},
    ],
    "models": ["claude-opus-5", "gpt-5.6-luna"],
}


def fill_task(page, app_name: str, instruction: str) -> None:
    page.select_option("#mb-app", app_name)
    page.fill("#mb-instruction", instruction)


def open_confirm(page) -> None:
    page.click("#mb-add button[type=submit]")
    page.wait_for_selector("#mb-confirm:not([hidden])")


def run() -> int:
    failures: list[str] = []
    posted: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 900, "height": 900})
        page = context.new_page()

        page.route(
            "**/masterbuilder/api/agents",
            lambda route: route.fulfill(
                status=200, content_type="application/json", body=json.dumps(AGENTS)
            ),
        )

        def on_post(route, request):
            posted.append(json.loads(request.post_data or "{}"))
            route.fulfill(
                status=201,
                content_type="application/json",
                body=json.dumps({"task": {"taskId": "x" * 16}}),
            )

        page.route("**/masterbuilder/api/tasks", on_post)

        page.goto(f"{BASE}/masterbuilder/", wait_until="domcontentloaded")
        page.wait_for_selector("#mb-app")
        page.wait_for_timeout(900)  # let loadAgents() land

        app_name = page.eval_on_selector(
            "#mb-app", "el => [...el.options].map(o => o.value).filter(Boolean)[0] || ''"
        )
        if not app_name:
            print("FAIL: the app picker is empty — cannot exercise the builder")
            return 1

        # --- 1. the picker exists, and offers what Advanced offers -------------------------------
        fill_task(page, app_name, "First task.")
        open_confirm(page)

        shape = page.evaluate(
            """() => {
                const sel = document.getElementById('mb-confirm-model');
                if (!sel) return null;
                const card = sel.closest('.mb-overlay-card');
                const r = sel.getBoundingClientRect();
                const cr = card.getBoundingClientRect();
                const cs = getComputedStyle(card);
                return {
                    tag: sel.tagName,
                    values: [...sel.options].map(o => o.value),
                    labels: [...sel.options].map(o => o.textContent.trim()),
                    value: sel.value,
                    // A control that renders off the card is not a control anyone can use, and the
                    // dl this replaced was a single flex row that a full-width field would burst.
                    left: r.left, right: r.right, width: r.width,
                    cardLeft: cr.left + parseFloat(cs.paddingLeft),
                    cardRight: cr.right - parseFloat(cs.paddingRight),
                    fontSize: parseFloat(getComputedStyle(sel).fontSize),
                    labelledBy: !!document.querySelector('label[for="mb-confirm-model"]'),
                };
            }"""
        )
        if not shape:
            print("FAIL: the confirmation overlay has no #mb-confirm-model control at all")
            return 1
        if shape["tag"] != "SELECT":
            failures.append(f"#mb-confirm-model is a <{shape['tag'].lower()}>, not a <select>")
        if shape["values"] != ["", "claude-opus-5", "gpt-5.6-luna"]:
            failures.append(f"picker options are {shape['values']}, expected any + the two models")
        if not shape["labels"][0]:
            failures.append("the 'any available model' option has no label")
        if shape["value"] != "":
            failures.append(f"picker opens on {shape['value']!r} when Advanced was left on any")
        if not shape["labelledBy"]:
            failures.append("the picker has no <label for=mb-confirm-model>")
        # iOS zooms the page on focus for anything under 16px — a platform-wide rule in AGENTS.md.
        if shape["fontSize"] < 16:
            failures.append(f"picker font is {shape['fontSize']}px; iOS needs >= 16px")
        if shape["left"] < shape["cardLeft"] - 0.5 or shape["right"] > shape["cardRight"] + 0.5:
            failures.append(
                f"picker escapes the overlay card ({shape['left']:.1f}..{shape['right']:.1f} "
                f"outside {shape['cardLeft']:.1f}..{shape['cardRight']:.1f})"
            )
        if shape["width"] < 120:
            failures.append(f"picker is only {shape['width']:.0f}px wide — unusable")

        # --- 3. changing it changes what is filed ------------------------------------------------
        page.select_option("#mb-confirm-model", "gpt-5.6-luna")
        page.click("#mb-confirm-submit")
        page.wait_for_timeout(700)
        if not posted:
            failures.append("Submit posted nothing")
        else:
            got = (posted[-1].get("payload") or {}).get("model")
            if got != "gpt-5.6-luna":
                failures.append(f"chose gpt-5.6-luna on the overlay, filed model={got!r}")

        # …and it mirrors back into Advanced, so the choice carries rather than being a one-off.
        mirrored = page.eval_on_selector("#mb-model", "el => el.value")
        if mirrored != "gpt-5.6-luna":
            failures.append(f"Advanced still reads {mirrored!r} after the overlay chose gpt-5.6-luna")

        # --- 2. it opens on whatever Advanced holds ----------------------------------------------
        page.wait_for_timeout(400)
        fill_task(page, app_name, "Second task.")
        open_confirm(page)
        reopened = page.eval_on_selector("#mb-confirm-model", "el => el.value")
        if reopened != "gpt-5.6-luna":
            failures.append(f"overlay reopened on {reopened!r}, not the Advanced choice gpt-5.6-luna")

        # --- 4. "any" removes the key; an offline model is still offered -------------------------
        page.select_option("#mb-confirm-model", "")
        page.click("#mb-confirm-submit")
        page.wait_for_timeout(700)
        payload = posted[-1].get("payload") or {}
        if "model" in payload:
            failures.append(f"'any available model' filed model={payload['model']!r}; expected no key")

        # An explicitly chosen model must survive its agent dropping out of /api/agents. `model` is a
        # routing key: dropping it re-files the task as "any", i.e. a different task, silently.
        page.wait_for_timeout(400)
        page.route(
            "**/masterbuilder/api/agents",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"agents": [], "models": ["gpt-5.6-luna"]}),
            ),
        )
        fill_task(page, app_name, "Third task.")
        # Advanced is a collapsed <details>; a hidden control cannot be driven. That it has to be
        # opened at all is the reason this overlay picker exists.
        page.evaluate("() => { document.getElementById('mb-advanced').open = true; }")
        page.select_option("#mb-model", "claude-opus-5")
        open_confirm(page)
        page.wait_for_timeout(900)  # the refresh openConfirm kicks off lands in here
        survived = page.evaluate(
            """() => {
                const sel = document.getElementById('mb-confirm-model');
                return { value: sel.value, values: [...sel.options].map(o => o.value) };
            }"""
        )
        if survived["value"] != "claude-opus-5":
            failures.append(
                f"a chosen model was dropped to {survived['value']!r} when its agent went offline"
            )
        if "claude-opus-5" not in survived["values"]:
            failures.append("an offline but chosen model is no longer offered in the picker")

        browser.close()

    if failures:
        print("FAILURES:")
        for line in failures:
            print(f"  - {line}")
        return 1
    print("OK: the confirmation overlay picks the model, and files what it shows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
