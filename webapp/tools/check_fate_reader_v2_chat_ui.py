"""Drive the V2 reading and prove the Hỏi đáp box is there, above the export, and can be spoken into.

Run with the system Python (which has Playwright), against a server with
``FATE_READER_READING_STRUCTURE_V2=1``::

    C:\\Python\\Python311\\python.exe webapp\\tools\\check_fate_reader_v2_chat_ui.py [base_url]

Why this exists
===============

This is the fourth capability to be lost the same way, and the reason is always the same shape: the
endpoint kept working, so every endpoint check kept passing, while the only control that called it
lived on a page nobody is served any more. ``/fate_reader/api/chat`` never broke; the V2 cutover
simply left the reader with no way to ask a question. Saved profiles (#212), the PDF export (#213)
and the comparison (#214) each went the same way, and each got a browser-level check like this one
so it could not happen a third time quietly. This is the chat's.

So it drives the real page in a real browser and asserts what a route check cannot see:

1. The box is **on the reading**, hidden until there is a chart, and sits **before** the export —
   you ask about a reading while it is open and export once you are finished.
2. It is a textarea, at least 16px (the iOS focus-zoom floor is a platform rule), and materially
   taller than the one-line input it replaces.
3. Asking a question really reaches ``/api/chat`` with the chart and the history, and the answer is
   rendered as text — never as markup, because model output is displayed, never executed.
4. The maximise control **moves** the conversation group into the overlay and back, rather than
   rendering a second copy: the same textarea, holding the same text, must be inside it. And once
   it is maximised the conversation is **legible** — every run of text in the overlay is measured
   against the colour actually painted behind it and held to the 4.5:1 WCAG AA floor. That case
   exists because the overlay shipped with its card painted from a token no page defines, so the
   answer rendered correctly and invisibly at 1.02:1; "it is in the DOM" is not "it can be read".
5. The voice control runs on the shared engine (``static/js/dictation.js``): pressing it mints a
   token, starts continuous recognition, shows the waveform and the live transcript, and pressing
   it again stops. Chromium's fake audio device says nothing, so this proves the path up to
   recognition — which is the part that breaks — not the transcription itself.

Case 5 needs a browser that will grant the microphone without a prompt and play a fake device, so
the browser is launched with ``--use-fake-ui-for-media-stream`` and
``--use-fake-device-for-media-stream``. It also needs Speech configured; if ``/fate_reader/config``
reports ``voice: false`` the case reports that and is skipped rather than failing, because a
deployment without Speech is a supported state.
"""

from __future__ import annotations

import json
import sys

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:9002"

QUESTION = "Cung Mệnh của lá số này nói lên điều gì?"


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

        posted: list[dict] = []
        token_calls: list[str] = []

        def record(request) -> None:
            if request.method != "POST":
                return
            if request.url.endswith("/api/chat"):
                try:
                    posted.append(json.loads(request.post_data or "{}"))
                except ValueError:
                    posted.append({})
            elif request.url.endswith("/speech/token"):
                token_calls.append(request.url)

        page.on("request", record)

        page.goto(f"{BASE}/fate_reader/", wait_until="domcontentloaded")
        assert page.locator("#frv2-main").count() == 1, (
            "this is not the V2 reading — start the server with FATE_READER_READING_STRUCTURE_V2=1")

        config = page.evaluate(
            """async () => (await (await fetch('/fate_reader/config')).json())""")
        ai_on = bool(config.get("ai"))
        voice_on = bool(config.get("voice"))
        assert ai_on, "this deployment reports ai: false — the chat is correctly hidden, nothing to check"

        assert not page.locator("#frv2-chat").is_visible(), "chat block visible on the form"
        print("form screen OK: no chat block before a reading exists")

        page.fill("#fru-day", "6")
        page.fill("#fru-month", "5")
        page.fill("#fru-year", "1987")
        page.fill("#fru-hour", "10")
        page.select_option("#fru-gender", "nữ")
        page.click(".fru-submit")

        page.wait_for_selector("#fru-reading:not([hidden])", timeout=180_000)
        page.wait_for_selector("#frv2-chat:not([hidden])", timeout=60_000)
        print("reading rendered, chat block visible")

        # -- 1. placement -----------------------------------------------------------------------------
        placement = page.evaluate(
            """() => {
                const parts = document.getElementById('frv2-parts');
                const chat = document.getElementById('frv2-chat');
                const exp = document.getElementById('frv2-export');
                if (!parts || !chat || !exp) return 'missing';
                const afterReading = !!(parts.compareDocumentPosition(chat)
                    & Node.DOCUMENT_POSITION_FOLLOWING);
                const beforeExport = !!(chat.compareDocumentPosition(exp)
                    & Node.DOCUMENT_POSITION_FOLLOWING);
                return afterReading && beforeExport ? 'ok'
                    : ('afterReading=' + afterReading + ' beforeExport=' + beforeExport);
            }"""
        )
        assert placement == "ok", f"chat is misplaced: {placement}"
        print("placement OK: at the foot of the reading, above the export block")

        # -- 2. the box itself ------------------------------------------------------------------------
        box = page.evaluate(
            """() => {
                const el = document.getElementById('frv2-chat-input');
                const cs = getComputedStyle(el);
                return { tag: el.tagName, size: parseFloat(cs.fontSize), height: el.clientHeight,
                         rows: Number(el.getAttribute('rows') || 0) };
            }"""
        )
        assert box["tag"] == "TEXTAREA", f"the question box is a {box['tag']}, not a textarea"
        assert box["size"] >= 16, f"#frv2-chat-input is {box['size']}px, below the 16px iOS floor"
        assert box["height"] >= 70, f"the box is only {box['height']}px tall — no bigger than a slot"
        print(f"box OK: <textarea rows={box['rows']}>, {box['size']}px, {box['height']}px tall")

        # -- 3. asking a question ---------------------------------------------------------------------
        page.fill("#frv2-chat-input", QUESTION)
        page.click("#frv2-chat-send")
        page.wait_for_function(
            """() => {
                const log = document.getElementById('frv2-chat-log');
                if (!log) return false;
                const answers = log.querySelectorAll('.frv2-chat-msg-ai');
                if (!answers.length) return false;
                const text = answers[answers.length - 1].textContent.trim();
                return text && text !== '…';
            }""",
            timeout=180_000,
        )
        assert posted, "the page never posted to /api/chat"
        sent = posted[-1]
        assert sent.get("question") == QUESTION, f"the page sent a different question: {sent.get('question')!r}"
        assert isinstance(sent.get("chart"), dict) and sent["chart"], "the question carried no chart"
        assert isinstance(sent.get("history"), list), "the question carried no history array"
        rendered = page.evaluate(
            """() => {
                const log = document.getElementById('frv2-chat-log');
                const mine = log.querySelectorAll('.frv2-chat-msg-me');
                const ai = log.querySelectorAll('.frv2-chat-msg-ai');
                const last = ai[ai.length - 1];
                return { mine: mine.length, ai: ai.length,
                         text: last.textContent.trim().slice(0, 120),
                         failed: last.classList.contains('frv2-chat-msg-failed'),
                         paragraphs: last.querySelectorAll('p').length,
                         // `**bold**` is rendered, not shown: an answer that still carries a pair of
                         // markers was pasted in as text instead of being built.
                         markers: (last.textContent.match(/\\*\\*/g) || []).length,
                         // Model output must be text: only the paragraphs and the <strong> runs this
                         // file builds may exist inside an answer.
                         foreign: last.querySelectorAll(':not(p):not(div):not(strong)').length };
            }"""
        )
        assert rendered["mine"] == 1 and rendered["ai"] == 1, f"log has {rendered}"
        # A model that answered with an error is the app degrading correctly, not this check passing.
        assert not rendered["failed"], f"the model did not answer: “{rendered['text']}”"
        assert rendered["paragraphs"] >= 1, "the answer rendered no paragraphs"
        assert rendered["foreign"] == 0, "an answer rendered markup — model output must be text"
        assert rendered["markers"] == 0, "the answer still shows ** markers instead of bold text"
        print(f"chat OK: answered in {rendered['paragraphs']} paragraph(s) — “{rendered['text']}…”")

        # A second question must carry the first turn as context.
        page.fill("#frv2-chat-input", "Còn cung Tài Bạch thì sao?")
        page.click("#frv2-chat-send")
        page.wait_for_function(
            """() => document.querySelectorAll('#frv2-chat-log .frv2-chat-msg-ai').length === 2
                    && document.querySelectorAll('#frv2-chat-log .frv2-chat-msg-ai')[1]
                        .textContent.trim() !== '…'""",
            timeout=180_000,
        )
        history = posted[-1].get("history") or []
        assert len(history) >= 2 and history[0].get("content") == QUESTION, (
            f"the follow-up carried no conversation: {history}")
        print(f"history OK: the follow-up carried {len(history)} earlier turn(s)")

        # -- 4. maximise ------------------------------------------------------------------------------
        page.fill("#frv2-chat-input", "một câu hỏi đang gõ dở")
        page.click("#frv2-chat-expand")
        page.wait_for_selector("#frv2-chat-fs:not([hidden])", timeout=10_000)
        maximised = page.evaluate(
            """() => {
                const body = document.getElementById('frv2-chat-fs-body');
                const group = document.getElementById('frv2-chat-group');
                const inputs = document.querySelectorAll('#frv2-chat-input');
                const el = document.getElementById('frv2-chat-input');
                return { inside: body.contains(group), copies: inputs.length,
                         kept: el.value, height: el.clientHeight,
                         logHeight: document.getElementById('frv2-chat-log').clientHeight };
            }"""
        )
        assert maximised["inside"], "maximising did not move the conversation into the overlay"
        assert maximised["copies"] == 1, (
            f"{maximised['copies']} question boxes exist — the group was cloned, not moved")
        assert maximised["kept"] == "một câu hỏi đang gõ dở", "maximising lost what was being typed"
        print(f"maximise OK: one box, moved, text kept; log grew to {maximised['logHeight']}px")

        # -- 4b. maximised, the answers are legible ----------------------------------------------------
        # Case 4 proves the conversation was *moved* into the overlay. It cannot prove it can be read,
        # and that is exactly how this shipped broken: `.frv2-sheet-card` painted itself from V1's
        # `--fr-bg`, a token no page that loads this stylesheet defines, so it silently took the
        # hard-coded dark fallback while the reading's own `--fru-ink` stayed dark. The answer was
        # rendered, present in the DOM and the right length — and invisible, at 1.02:1.
        #
        # An undefined custom property is not an error, so nothing above would ever have caught it.
        # The only check that can is one that resolves the colours the browser actually used and
        # measures them, which is what this does.
        contrast = page.evaluate(
            """() => {
                const lin = (c) => { c /= 255;
                    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
                const rgb = (s) => s.replace(/rgba?\\(/, '').replace(')', '')
                    .split(',').map((n) => parseFloat(n));
                const lum = ([r, g, b]) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
                const ratio = (a, b) => { const x = lum(a), y = lum(b);
                    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
                // The colour actually behind an element: the nearest ancestor that paints something
                // opaque. A bubble with a transparent background is read against its card, which is
                // the whole point — the AI answer has no background of its own.
                const behind = (el) => {
                    for (let n = el; n; n = n.parentElement) {
                        const c = rgb(getComputedStyle(n).backgroundColor);
                        if (c.length < 4 || c[3] > 0.95) return c.slice(0, 3);
                    }
                    return [255, 255, 255];
                };
                const of = (el) => ratio(rgb(getComputedStyle(el).color).slice(0, 3), behind(el));
                const log = document.getElementById('frv2-chat-log');
                const answers = log.querySelectorAll('.frv2-chat-msg-ai');
                const mine = log.querySelectorAll('.frv2-chat-msg-me');
                return {
                    answer: of(answers[answers.length - 1]),
                    question: of(mine[mine.length - 1]),
                    title: of(document.getElementById('frv2-chat-fs-title')),
                    input: of(document.getElementById('frv2-chat-input')),
                    card: getComputedStyle(
                        document.querySelector('.frv2-chat-fs-card')).backgroundColor,
                };
            }"""
        )
        # 4.5:1 is the WCAG AA floor for body text. The answer is prose the reader is meant to read
        # in full — it is the reason the overlay exists — so it is held to the same bar as the
        # reading itself.
        for what, value in (("the answer", contrast["answer"]),
                            ("the question", contrast["question"]),
                            ("the title", contrast["title"]),
                            ("the question box", contrast["input"])):
            assert value >= 4.5, (
                f"maximised, {what} is {value:.2f}:1 against its background — unreadable. "
                f"The overlay card is {contrast['card']}; check that .frv2-sheet-card is painted "
                f"from the reading's --fru-* tokens and not V1's undefined --fr-* ones.")
        print(f"legibility OK: on a {contrast['card']} card the answer is "
              f"{contrast['answer']:.1f}:1, the question {contrast['question']:.1f}:1, "
              f"the title {contrast['title']:.1f}:1, the box {contrast['input']:.1f}:1")

        page.click("#frv2-chat-fs-close")
        page.wait_for_function(
            "() => document.getElementById('frv2-chat-fs').hidden", timeout=10_000)
        restored = page.evaluate(
            """() => {
                const section = document.getElementById('frv2-chat');
                const group = document.getElementById('frv2-chat-group');
                return { home: section.contains(group),
                         kept: document.getElementById('frv2-chat-input').value };
            }"""
        )
        assert restored["home"], "closing the overlay did not put the conversation back"
        assert restored["kept"] == "một câu hỏi đang gõ dở", "closing lost what was being typed"
        page.fill("#frv2-chat-input", "")
        print("restore OK: the conversation is back in the section, text intact")

        # -- 5. voice ---------------------------------------------------------------------------------
        if not voice_on:
            print("voice SKIPPED: /fate_reader/config reports voice: false (Speech or the model is "
                  "unconfigured) — the control is correctly hidden")
            assert page.locator("#frv2-chat-talk").is_hidden(), (
                "voice is off but the talk button is on screen")
        else:
            assert page.evaluate("() => typeof window.Dictation === 'object'"), (
                "static/js/dictation.js did not load — the shared engine is missing")
            talk = page.locator("#frv2-chat-talk")
            assert talk.is_visible(), "voice is configured but the talk button is hidden"
            assert page.evaluate(
                """() => document.querySelectorAll('#frv2-chat-wave-bars span').length"""), (
                "the waveform was never built — dictation.prepare() did not run")

            talk.click()
            page.wait_for_selector("#frv2-chat-talk[aria-pressed='true']", timeout=60_000)
            page.wait_for_selector("#frv2-chat-transcript:not([hidden])", timeout=10_000)
            assert token_calls, "listening started without minting a Speech token"
            listening = page.evaluate(
                """() => ({
                    label: document.getElementById('frv2-chat-talk-label').textContent.trim(),
                    wave: !document.getElementById('frv2-chat-wave').hidden,
                    bars: document.querySelectorAll('#frv2-chat-wave-bars span').length,
                })"""
            )
            assert listening["label"] == "Dừng", f"the button still says {listening['label']!r}"
            assert listening["wave"], "the waveform is not on screen while listening"
            print(f"voice OK: token minted, listening, {listening['bars']} waveform bars, "
                  f"button reads “{listening['label']}”")

            talk.click()
            page.wait_for_selector("#frv2-chat-talk[aria-pressed='false']", timeout=30_000)
            stopped = page.evaluate(
                """() => document.getElementById('frv2-chat-talk-label').textContent.trim()""")
            assert stopped == "Nói", f"after stopping the button says {stopped!r}"
            print("voice OK: stopped cleanly and returned to “Nói” "
                  "(the fake device says nothing, so no transcript is expected)")

        assert not errors, f"uncaught page errors: {errors}"
        browser.close()

    print("\nALL V2 CHAT UI CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
