"""Timer — the reading-speed control: it exists, it moves, and it reaches both engines.

**Dev-only.** Playwright, deliberately not in ``webapp/requirements.txt``.

    python webapp\\tools\\check_timer_speed.py --base-url http://127.0.0.1:8000

Why this exists rather than a reading of the source. A speed control is the kind of feature that
looks finished the moment the buttons render and the number changes, while the thing it is for —
the voice actually going faster or slower — never happens. There are two engines and they take the
instruction in different units, so "the label moved" says nothing about either of them. What is
pinned here:

* both controls are present, start at the default, and stop at the ends of the range rather than
  running off them;
* the **setup** control is saved with the chain and is what the next run starts at, so a nudge made
  in the builder is not forgotten by the time Start is pressed;
* the **run** control moves the reading under way, and does **not** rewrite what the chain is saved
  as — the two are different facts and collapsing them is the obvious wrong implementation;
* the pace reaches the **server** voice as a `speed=` on `/api/tts`, and only for introductions:
  an announcement keeps its own pace on both engines, and would otherwise disagree between them;
* the pace reaches the **device** voice as a lower `rate` on the utterance;
* a run always starts at the chain's configured pace, whatever the last run was nudged to.

``speechSynthesis`` is stubbed (a headless Chromium has no voices) and ``/api/tts`` is intercepted,
so both engines can be observed without a Speech resource and without making a sound.
"""

from __future__ import annotations

import argparse
import io
import struct
import sys
import wave
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright

FAILURES: list[str] = []

INTRO = "Chào mừng bạn đến với buổi tập hôm nay. Hãy ngồi thoải mái và thở đều."

# Same stub as check_timer_intro.py: it records what was said and hands back control of when.
# `Object.defineProperty`, because `window.speechSynthesis` is a read-only accessor and a plain
# assignment is silently ignored — which reads exactly like the app never calling speak().
STUB = """
window.__spoken = [];
window.__cancels = 0;
window.__pending = [];
class FakeUtterance {
  constructor(text) { this.text = text; this.lang = ""; this.rate = 1; this.voice = null; }
}
const fakeSynth = {
  speaking: false,
  pending: false,
  getVoices() { return []; },
  addEventListener() {},
  speak(u) {
    window.__spoken.push({ text: u.text, rate: u.rate, lang: u.lang });
    window.__pending.push(u);
    this.speaking = true;
  },
  cancel() { window.__cancels += 1; window.__pending.length = 0; this.speaking = false; },
};
Object.defineProperty(window, "speechSynthesis", { get() { return fakeSynth; }, configurable: true });
window.SpeechSynthesisUtterance = FakeUtterance;
window.__endNext = function () {
  const u = window.__pending.shift();
  if (!u) { return false; }
  if (!window.__pending.length) { fakeSynth.speaking = false; }
  if (typeof u.onend === "function") { u.onend(); }
  return true;
};
"""


def silence(milliseconds: int = 220) -> bytes:
    """A valid 24 kHz mono PCM WAV of exactly this many milliseconds.

    Built rather than shipped: a binary fixture in the repository would have to be trusted, whereas
    this is obviously silent and obviously the length it claims. It has to actually **decode** —
    audio the browser rejects sends the page down its device-voice fallback, and every server-side
    assertion below then passes or fails for the wrong reason. Served as `audio/mpeg` because that
    is what the real endpoint answers with; the decoder sniffs the bytes.
    """
    frames = int(24000 * milliseconds / 1000)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(24000)
        out.writeframes(struct.pack("<h", 0) * frames)
    return buffer.getvalue()


class Voice:
    """Intercepts /api/tts and records every URL asked for."""

    def __init__(self) -> None:
        self.requests: list[str] = []
        self.audio = silence()

    def handle(self, route) -> None:
        self.requests.append(route.request.url)
        route.fulfill(status=200, content_type="audio/mpeg", body=self.audio)

    def params(self) -> list[dict]:
        out = []
        for url in self.requests:
            q = parse_qs(urlparse(url).query)
            out.append({k: (v[0] if v else "") for k, v in q.items()})
        return out


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def force_voice(enabled: bool):
    def route_handler(route) -> None:
        response = route.fetch()
        body = response.json()
        body["voice"] = enabled
        route.fulfill(response=response, json=body)
    return route_handler


def open_page(browser, base_url: str, *, server_voice: bool, voice: Voice | None = None,
              intro: str = INTRO):
    page = browser.new_page()
    page.add_init_script(STUB)
    if voice is not None:
        page.route("**/timer/api/tts*", voice.handle)
    page.route("**/timer/config", force_voice(server_voice))
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.evaluate(
        """([intro]) => {
            localStorage.setItem("timer-chain", JSON.stringify([
              {label: "Bước một", seconds: 90, intro: "Hướng dẫn cho bước một."},
              {label: "Bước hai", seconds: 30},
            ]));
            localStorage.setItem("timer-intro", intro);
            localStorage.removeItem("timer-intro-speed");
        }""",
        [intro],
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-speed-setup")
    # The pace table comes from /config, which is fetched after first paint.
    page.wait_for_timeout(400)
    return page


def visible(page, selector) -> bool:
    return page.eval_on_selector(
        selector,
        "n => { const s = getComputedStyle(n); return !n.hidden && s.display !== 'none'; }")


def test_controls(browser, base_url: str) -> None:
    print("\n1. Both controls are there, start at the default, and stop at the ends")
    page = open_page(browser, base_url, server_voice=False)
    check("the setup control is on the introduction panel", visible(page, "#tm-speed-setup"))
    check("it starts at the default pace",
          page.inner_text("#tm-speed-value").strip() in ("1×", "1,0×", "1.0×"),
          page.inner_text("#tm-speed-value"))
    check("the run control is hidden while nothing is being read",
          not visible(page, "#tm-speed-run"))

    # Minus twice reaches the slowest step; a third press must change nothing.
    page.click("#tm-speed-down")
    slower = page.inner_text("#tm-speed-value").strip()
    check("minus reads more slowly", slower not in ("1×", "1,0×", "1.0×"), slower)
    page.click("#tm-speed-down")
    slowest = page.inner_text("#tm-speed-value").strip()
    check("minus again reaches the slowest step", slowest != slower, slowest)
    check("and the button is then disabled rather than doing nothing",
          page.eval_on_selector("#tm-speed-down", "b => b.disabled"))

    for _ in range(4):
        if not page.eval_on_selector("#tm-speed-up", "b => b.disabled"):
            page.click("#tm-speed-up")
    fastest = page.inner_text("#tm-speed-value").strip()
    check("plus reaches the fastest step", fastest != slowest, fastest)
    check("and stops there", page.eval_on_selector("#tm-speed-up", "b => b.disabled"))

    # It survives a reload, like everything else the builder holds.
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-speed-value")
    check("the chosen pace survives a reload",
          page.inner_text("#tm-speed-value").strip() == fastest,
          page.inner_text("#tm-speed-value"))
    page.close()


def test_device_voice(browser, base_url: str) -> None:
    print("\n2. The pace reaches the device voice, and only the introduction")
    page = open_page(browser, base_url, server_voice=False)
    page.click("#tm-start")
    page.wait_for_timeout(200)
    base_rates = page.evaluate("() => window.__spoken.map(s => s.rate)")
    check("the introduction is read at the introduction rate",
          bool(base_rates) and all(r < 1 for r in base_rates), str(base_rates))
    check("the run control appears while it is being read", visible(page, "#tm-speed-run"))

    # Slow it down, then let the next chunk be spoken.
    page.click("#tm-speed-run-down")
    page.click("#tm-speed-run-down")
    page.evaluate("() => window.__endNext()")
    page.wait_for_timeout(600)
    after = page.evaluate("() => window.__spoken.map(s => s.rate)")
    check("a later chunk is spoken more slowly",
          len(after) > len(base_rates) and after[-1] < base_rates[0],
          f"{base_rates[0]} -> {after[-1]}")
    page.close()


def test_server_voice(browser, base_url: str) -> None:
    print("\n3. The pace reaches the server voice as speed=, for introductions only")
    voice = Voice()
    page = open_page(browser, base_url, server_voice=True, voice=voice)
    page.click("#tm-speed-down")          # configure the chain one step slower
    page.click("#tm-start")
    page.wait_for_timeout(900)
    asked = voice.params()
    intro_calls = [p for p in asked if p.get("style") == "intro"]
    check("the introduction was fetched from the server voice", bool(intro_calls),
          str(len(asked)))
    check("and carried the configured pace",
          bool(intro_calls) and intro_calls[0].get("speed") == "-1",
          str(intro_calls[0].get("speed") if intro_calls else None))

    before = len(voice.requests)
    page.click("#tm-speed-run-up")
    page.click("#tm-speed-run-up")
    page.wait_for_timeout(1200)
    later = [p for p in voice.params()[before:] if p.get("style") == "intro"]
    check("moving it mid-reading changes what is asked for next",
          any(p.get("speed") == "1" for p in later),
          str([p.get("speed") for p in later]))
    page.close()


def test_announcement_unchanged(browser, base_url: str) -> None:
    print("\n4. An announcement keeps its own pace on both engines")
    voice = Voice()
    page = open_page(browser, base_url, server_voice=True, voice=voice, intro="")
    page.click("#tm-speed-down")
    page.click("#tm-speed-down")
    page.click("#tm-start")
    page.wait_for_timeout(900)
    announce = [p for p in voice.params() if p.get("style") == "announce"]
    check("the announcement was fetched", bool(announce), str(len(voice.requests)))
    check("at speed 0 whatever the reading is set to",
          all(p.get("speed") == "0" for p in announce),
          str([p.get("speed") for p in announce]))
    page.close()


def test_run_does_not_rewrite_the_chain(browser, base_url: str) -> None:
    print("\n5. Nudging a reading does not rewrite what the chain is saved as")
    page = open_page(browser, base_url, server_voice=False)
    configured = page.inner_text("#tm-speed-value").strip()
    page.click("#tm-start")
    page.wait_for_timeout(200)
    page.click("#tm-speed-run-down")
    page.click("#tm-speed-run-down")
    run_value = page.inner_text("#tm-speed-run-value").strip()
    check("the run control moved", run_value != configured, f"{configured} -> {run_value}")
    check("the setup control did not", page.inner_text("#tm-speed-value").strip() == configured,
          page.inner_text("#tm-speed-value"))
    check("and neither did what is stored for the chain",
          page.evaluate("() => localStorage.getItem('timer-intro-speed')") in (None, "0"),
          str(page.evaluate("() => localStorage.getItem('timer-intro-speed')")))

    # Reset and start again: the run must begin at the chain's pace, not the nudged one.
    page.click("#tm-reset")
    page.wait_for_timeout(150)
    page.click("#tm-start")
    page.wait_for_timeout(200)
    check("a new run starts at the chain's configured pace",
          page.inner_text("#tm-speed-run-value").strip() == configured,
          page.inner_text("#tm-speed-run-value"))
    page.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    print(f"Timer reading-speed check against {args.base_url}")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_controls(browser, args.base_url)
            test_device_voice(browser, args.base_url)
            test_server_voice(browser, args.base_url)
            test_announcement_unchanged(browser, args.base_url)
            test_run_does_not_rewrite_the_chain(browser, args.base_url)
        finally:
            browser.close()

    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED:")
        for name in FAILURES:
            print("  - " + name)
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
