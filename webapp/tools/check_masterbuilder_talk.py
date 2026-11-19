"""Talk to edit must still work now that its recogniser lives in the shared dictation engine.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt`` — same rule as ``tools/check_masterbuilder_paint.py``::

    pip install playwright && playwright install chromium
    python app.py                                   # in another shell, e.g. PORT=9014
    C:\\Python\\Python311\\python.exe webapp\\tools\\check_masterbuilder_talk.py http://127.0.0.1:9014

Why this exists
===============

The recogniser behind "Talk to edit" was moved out of ``masterbuilder.js`` into
``static/js/dictation.js`` so Fate Reader's "Hỏi đáp với AI" box could run on the same engine
instead of growing a second copy of it — the browser-side version of the argument that produced
``speech_pool.py``.

A move like that is exactly the change that looks free and is not: every route still answers, the
page still renders, and the only thing that breaks is a control nobody exercises in CI. So this
check drives the real button and asserts the whole path a user takes, short of the words themselves:

1. the shared engine is loaded and the app built a dictation on it;
2. the control is offered when ``/masterbuilder/config`` reports ``talkToEdit``, and the waveform
   was built by ``prepare()`` before anything is pressed;
3. pressing it mints a Speech token, starts recognition, shows the waveform and the live transcript,
   and re-labels the button to its stop copy;
4. pressing it again stops cleanly, restores the label, and — because Chromium's fake audio device
   says nothing — reports "no speech" **without** calling ``/api/format``. That last assertion is
   the one that catches a half-wired ``onFinal``: an engine that handed an empty transcript to the
   formatter would post it and overwrite the instruction box with nonsense.

Chromium is launched with ``--use-fake-ui-for-media-stream`` and ``--use-fake-device-for-media-stream``
so the microphone is granted without a prompt. If ``/masterbuilder/config`` reports
``talkToEdit: false`` (no Speech resource configured) the check says so and passes: a deployment
without Speech is a supported state, and the control is correctly absent.
"""

from __future__ import annotations

import sys

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:9003"


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(args=[
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
        ])
        context = browser.new_context(
            viewport={"width": 390, "height": 844},
            permissions=["microphone"],
        )
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        tokens: list[str] = []
        formats: list[str] = []

        def record(request) -> None:
            if request.method != "POST":
                return
            if request.url.endswith("/speech/token"):
                tokens.append(request.url)
            elif request.url.endswith("/api/format"):
                formats.append(request.post_data or "")

        page.on("request", record)

        page.goto(f"{BASE}/masterbuilder/", wait_until="domcontentloaded")
        page.wait_for_function("() => !!document.getElementById('mb-talk')", timeout=30_000)

        assert page.evaluate("() => typeof window.Dictation === 'object'"), (
            "static/js/dictation.js did not load — the shared engine is missing")
        print("engine OK: window.Dictation is loaded")

        config = page.evaluate("async () => (await (await fetch('/masterbuilder/config')).json())")
        if not config.get("talkToEdit"):
            print("SKIPPED: /masterbuilder/config reports talkToEdit: false — no Speech resource is "
                  "configured, so the control is correctly absent")
            assert page.locator("#mb-talk-row").is_hidden(), (
                "talkToEdit is false but the Talk to edit row is on screen")
            browser.close()
            print("\nMASTERBUILDER TALK CHECKS PASSED (voice not configured)")
            return 0

        page.wait_for_selector("#mb-talk-row:not([hidden])", timeout=30_000)
        bars = page.evaluate("() => document.querySelectorAll('#mb-talk-wave-bars span').length")
        assert bars, "the waveform was never built — dictation.prepare() did not run"
        idle_label = page.evaluate("() => document.querySelector('.mb-talk-label').textContent.trim()")
        print(f"control OK: offered, {bars} waveform bars built, button reads “{idle_label}”")

        # -- listening ---------------------------------------------------------------------------
        page.click("#mb-talk")
        page.wait_for_selector("#mb-talk[aria-pressed='true']", timeout=60_000)
        page.wait_for_function(
            "() => !document.getElementById('mb-talk-transcript').hidden", timeout=10_000)
        assert tokens, "listening started without minting a Speech token"
        live = page.evaluate(
            """() => ({
                label: document.querySelector('.mb-talk-label').textContent.trim(),
                wave: !document.getElementById('mb-talk-wave').hidden,
                listeningClass: document.getElementById('mb-talk').classList.contains('is-listening'),
                status: document.getElementById('mb-talk-status').textContent.trim(),
            })"""
        )
        assert live["listeningClass"], "the button is not wearing its listening state"
        assert live["wave"], "the waveform is not on screen while listening"
        assert live["label"] != idle_label, "the button label did not change to its stop copy"
        print(f"listening OK: token minted, waveform up, button reads “{live['label']}” — "
              f"“{live['status']}”")

        # -- stopping ----------------------------------------------------------------------------
        page.click("#mb-talk")
        page.wait_for_selector("#mb-talk[aria-pressed='false']", timeout=30_000)
        # `aria-pressed` flips before the recognizer has actually been closed — the engine sets the
        # button state first so the press feels immediate — so wait for the *end* of the stop path.
        page.wait_for_function(
            "() => document.getElementById('mb-talk-transcript').hidden", timeout=60_000)
        after = page.evaluate(
            """() => ({
                label: document.querySelector('.mb-talk-label').textContent.trim(),
                status: document.getElementById('mb-talk-status').textContent.trim(),
                instruction: document.getElementById('mb-instruction').value,
                transcriptHidden: document.getElementById('mb-talk-transcript').hidden,
            })"""
        )
        assert after["label"] == idle_label, f"after stopping the button says {after['label']!r}"
        assert not formats, (
            "an empty dictation was sent to /api/format — the formatter must never be handed silence")
        assert after["instruction"] == "", "stopping a silent dictation wrote into the instruction box"
        assert after["transcriptHidden"], "the transcript panel was left up after a silent dictation"
        print(f"stop OK: back to “{after['label']}”, nothing posted to /api/format, instruction "
              f"untouched — “{after['status']}”")

        assert not errors, f"uncaught page errors: {errors}"
        browser.close()

    print("\nMASTERBUILDER TALK CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
