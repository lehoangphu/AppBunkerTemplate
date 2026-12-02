"""Prove the birth form can be filled by speaking, end to end, in a real browser.

Run with the system Python (which has Playwright), against a server started with
``FATE_READER_READING_STRUCTURE_V2=1``::

    C:\\Python\\Python311\\python.exe webapp\\tools\\check_fate_reader_v2_birth_voice.py [base_url]

Why this exists
===============

The whole point of the feature is that somebody says their birth date and the boxes fill. Every
part of that can pass its own test while the feature is dead: the parser has unit cases, the
endpoint answers a POST, the recogniser is the shared engine with its own checks — and the control
can still be wired to nothing, hidden behind the wrong capability flag, or writing into inputs that
no longer exist. That is exactly how the chat, the saved profiles, the PDF export and the
comparison were each lost across a cutover with every endpoint still green.

So this drives the real page and asserts the things a route check cannot see:

1. The control is **on the form**, and offered on ``voiceBirth`` — Speech alone. Gating it on the
   chat's ``voice`` (Speech *and* the model) would hide a feature that works without a model, so
   the check reads the flag it is actually gated on.
2. It runs on the shared engine (``static/js/dictation.js``): pressing it mints a Speech token,
   starts recognition, shows the waveform and the live transcript, and pressing it again stops
   cleanly and restores the label.
3. **Speaking really fills the boxes.** A Vietnamese sentence is synthesized with the platform
   Speech pool, handed to Chromium as its microphone, and the form is then read: ngày, tháng and
   năm must hold what was said, and the page must have posted the transcript to
   ``/api/voice/birth``. This is the case that costs something to build and is the only one that
   fails when the feature is broken rather than merely absent.
4. Nothing is **submitted** — the reader reviews what was heard. A misheard digit that cast a chart
   on its own would only be discovered one wrong reading later.
5. A silent dictation does not write anything into the form, and says so.

Case 3 needs Speech configured for TTS as well as recognition. If either is unavailable the case
reports that and is skipped rather than failing, because a deployment without Speech is a supported
state — and case 1 then asserts the control is correctly *absent* instead.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:9002"

REPO = Path(__file__).resolve().parents[2]
WEBAPP = REPO / "webapp"

# What the synthetic speaker says, and what the form must hold afterwards. Digits rather than
# spelled-out numbers: this case is proving the *wiring*, and the spoken-word forms are covered
# exhaustively by the parser's own cases, where they cost a millisecond instead of a TTS round trip.
#
# Deliberately **not** the form's own default date. Speaking the value that is already in the boxes
# would let a completely dead control pass this check — the assertion would be comparing the
# defaults against themselves — which is the exact shape of a test that reports a feature it never
# exercised.
SPOKEN = "Ngày 11 tháng 8 năm 1990."
EXPECTED = {"day": "11", "month": "8", "year": "1990"}

# 16 kHz 16-bit mono PCM RIFF is what Chromium's --use-file-for-fake-audio-capture accepts.
WAV_FORMAT = "riff-16khz-16bit-mono-pcm"
VOICE = "vi-VN-HoaiMyNeural"


def load_repo_env() -> None:
    """Read the repo-root ``.env`` so the pool can be built, exactly as the app does."""
    path = REPO / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def synthesize_prompt() -> Path | None:
    """Speak :data:`SPOKEN` to a WAV Chromium can play as a microphone, or ``None``."""
    load_repo_env()
    sys.path.insert(0, str(WEBAPP))
    try:
        import speech_pool  # noqa: PLC0415 — only needed for this case
    except ImportError as exc:
        print(f"  (cannot import speech_pool: {exc})")
        return None
    if not speech_pool.is_enabled():
        return None
    ssml = (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="vi-VN">'
        f'<voice name="{VOICE}"><prosody rate="-10%">{SPOKEN}</prosody></voice></speak>'
    )
    try:
        audio, resource = speech_pool.synthesize(
            ssml, WAV_FORMAT, user_agent="check-fate-reader-birth-voice")
    except Exception as exc:  # noqa: BLE001 — an unavailable pool is a skip, not a failure
        print(f"  (synthesis failed: {exc})")
        return None
    path = Path(tempfile.gettempdir()) / "fr_birth_voice.wav"
    path.write_bytes(audio)
    print(f"  synthesized {len(audio)} bytes on {resource.name} -> {path}")
    return path


def main() -> int:
    print(f"Fate Reader V2 — birth voice entry, against {BASE}\n")
    wav = synthesize_prompt()

    args = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"]
    if wav:
        # Chromium loops the file, so recognition keeps hearing the sentence for as long as it
        # listens. That is fine — the parse is idempotent and the last word wins.
        args.append(f"--use-file-for-fake-audio-capture={wav}")

    with sync_playwright() as p:
        browser = p.chromium.launch(args=args)
        context = browser.new_context(
            viewport={"width": 390, "height": 844},
            permissions=["microphone"],
        )
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        tokens: list[str] = []
        parses: list[dict] = []
        charts: list[str] = []

        def record(request) -> None:
            if request.url.endswith("/speech/token"):
                tokens.append(request.url)
            elif request.url.endswith("/api/voice/birth"):
                try:
                    parses.append(json.loads(request.post_data or "{}"))
                except ValueError:
                    parses.append({})
            elif request.url.endswith("/api/chart"):
                charts.append(request.url)

        page.on("request", record)

        page.goto(f"{BASE}/fate_reader/", wait_until="domcontentloaded")
        assert page.locator("#frv2-main").count() == 1, (
            "this is not the V2 reading — start the server with FATE_READER_READING_STRUCTURE_V2=1")

        config = page.evaluate("async () => (await (await fetch('/fate_reader/config')).json())")
        voice_birth = bool(config.get("voiceBirth"))

        # -- 1. the control is offered on the right flag ----------------------------------------------
        if not voice_birth:
            assert page.locator("#fru-voice").is_hidden(), (
                "voiceBirth is false but the voice row is on screen — a microphone that cannot "
                "work is worse than an absent one")
            print("SKIPPED: /fate_reader/config reports voiceBirth: false (no Speech resource) — "
                  "the control is correctly absent")
            browser.close()
            print("\nFATE READER BIRTH VOICE CHECKS PASSED (voice not configured)")
            return 0

        page.wait_for_selector("#fru-voice:not([hidden])", timeout=30_000)
        assert page.evaluate("() => typeof window.Dictation === 'object'"), (
            "static/js/dictation.js did not load — the shared engine is missing")
        placement = page.evaluate(
            """() => {
                const form = document.getElementById('fru-form');
                const voice = document.getElementById('fru-voice');
                const day = document.getElementById('fru-day');
                if (!form || !voice || !day) return 'missing';
                if (!form.contains(voice)) return 'not in the form';
                return (voice.compareDocumentPosition(day) & Node.DOCUMENT_POSITION_FOLLOWING)
                    ? 'ok' : 'below the fields';
            }"""
        )
        assert placement == "ok", f"the voice control is misplaced: {placement}"
        bars = page.evaluate("() => document.querySelectorAll('#fru-voice-wave-bars span').length")
        assert bars, "the waveform was never built — dictation.prepare() did not run"
        idle_label = page.evaluate(
            "() => document.getElementById('fru-voice-btn-label').textContent.trim()")
        before = page.evaluate(
            """() => ({
                day: document.getElementById('fru-day').value,
                month: document.getElementById('fru-month').value,
                year: document.getElementById('fru-year').value,
            })"""
        )
        # Structural, not a comment: if the form already holds what is about to be spoken, the fill
        # assertion below is comparing the defaults with themselves and would pass on a dead control.
        assert before != EXPECTED, (
            f"the form's defaults {before} are the date this check speaks — change SPOKEN, or the "
            f"fill case proves nothing")
        print(f"control OK: on the form above Ngày, {bars} waveform bars, button reads “{idle_label}”"
              f"; starting values {before}")

        # -- 2. it listens ----------------------------------------------------------------------------
        page.click("#fru-voice-btn")
        page.wait_for_selector("#fru-voice-btn[aria-pressed='true']", timeout=60_000)
        page.wait_for_selector("#fru-voice-transcript:not([hidden])", timeout=15_000)
        assert tokens, "listening started without minting a Speech token"
        live = page.evaluate(
            """() => ({
                label: document.getElementById('fru-voice-btn-label').textContent.trim(),
                wave: !document.getElementById('fru-voice-wave').hidden,
                listening: document.getElementById('fru-voice-btn')
                    .classList.contains('is-listening'),
            })"""
        )
        assert live["listening"], "the button is not wearing its listening state"
        assert live["wave"], "the waveform is not on screen while listening"
        assert live["label"] != idle_label, "the button label did not change to its stop copy"
        print(f"listening OK: token minted, waveform up, button reads “{live['label']}”")

        # -- 3. speaking fills the boxes --------------------------------------------------------------
        if wav:
            # Give the recogniser long enough to settle a final phrase from the looping file.
            heard = page.wait_for_function(
                """() => {
                    const el = document.getElementById('fru-voice-transcript-final');
                    return el && el.textContent.trim().length > 3 ? el.textContent.trim() : false;
                }""",
                timeout=90_000,
            ).json_value()
            print(f"  recognised: “{heard}”")

        page.click("#fru-voice-btn")
        page.wait_for_selector("#fru-voice-btn[aria-pressed='false']", timeout=60_000)

        if wav:
            # Wait for the POST itself, not for a status line: `onStatus` and the parse write to the
            # same node, so the engine's own "recognition stopped" message satisfies a naive wait on
            # it and the check then reads the form before anything has been filled.
            deadline = 60
            while deadline > 0 and not parses:
                page.wait_for_timeout(500)
                deadline -= 0.5
            assert parses, "the page never posted the transcript to /api/voice/birth"
            assert (parses[-1].get("transcript") or "").strip(), (
                "the page posted an empty transcript — the engine handed it silence")
            page.wait_for_function(
                """() => document.getElementById('fru-voice-status')
                    .textContent.indexOf('Đã điền') !== -1""",
                timeout=60_000,
            )
            fields = page.evaluate(
                """() => ({
                    day: document.getElementById('fru-day').value,
                    month: document.getElementById('fru-month').value,
                    year: document.getElementById('fru-year').value,
                    status: document.getElementById('fru-voice-status').textContent.trim(),
                    screen: document.querySelector('main.fru').getAttribute('data-screen'),
                })"""
            )
            wrong = {key: fields[key] for key, want in EXPECTED.items() if fields[key] != want}
            assert not wrong, (
                f"spoken “{SPOKEN}” but the form holds {wrong} — expected {EXPECTED}. "
                f"Status line was: {fields['status']!r}")
            print(f"fill OK: ngày={fields['day']} tháng={fields['month']} năm={fields['year']} "
                  f"— “{fields['status']}”")

            # -- 4. filled, never submitted ------------------------------------------------------------
            assert not charts, "speaking cast a chart on its own — the reader must review first"
            assert fields["screen"] == "form", (
                f"the page left the form on its own (screen={fields['screen']!r})")
            print("review OK: the boxes are filled and nothing was submitted")
        else:
            # -- 5. silence writes nothing -------------------------------------------------------------
            page.wait_for_timeout(3_000)
            fields = page.evaluate(
                """() => ({
                    day: document.getElementById('fru-day').value,
                    month: document.getElementById('fru-month').value,
                    year: document.getElementById('fru-year').value,
                })"""
            )
            assert not parses, (
                "an empty dictation was posted to /api/voice/birth — the parser must never be "
                "handed silence")
            assert fields == before, (
                f"a silent dictation changed the form: {before} -> {fields}")
            print("SKIPPED (speech synthesis unavailable): could not speak into the page, so the "
                  "fill was not driven. Silence correctly wrote nothing and posted nothing.")

        after = page.evaluate(
            "() => document.getElementById('fru-voice-btn-label').textContent.trim()")
        assert after == idle_label, f"after stopping the button says {after!r}"
        print(f"stop OK: back to “{after}”")

        assert not errors, f"uncaught page errors: {errors}"
        browser.close()

    print("\nFATE READER BIRTH VOICE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
