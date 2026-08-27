"""Timer — prove the Azure voice speaks, gates the chain, and gets out of the way when it fails.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_timer_voice.py --base-url http://127.0.0.1:8000

Timer used to speak with the browser's own ``speechSynthesis``; it now synthesises the
announcements and both introductions on the server with Azure AI Speech and plays them as ordinary
audio, keeping the device voice as a per-utterance fallback. That change is worth a check of its
own, because the two ways it can be wrong are both invisible on a page that looks completely
normal:

* **the chain no longer waits for the voice.** Web Speech ends an utterance with ``onend``; audio
  ends with a ``BufferSource``'s ``ended``. If the new path does not gate on it, the countdown
  starts underneath the introduction and nobody hears the end of their own words.
* **a failing Azure takes the chain with it.** A 502, a dead network or Speech simply not being
  configured must cost the listener the *timbre* of the voice and nothing else. A chain that goes
  quiet is bad; a chain that never starts because a fetch is hanging is an outage.

So both engines are stubbed, for opposite reasons. ``speechSynthesis`` is stubbed because a headless
Chromium has no voices, and because its use here is the *signal* that the fallback fired.
``/timer/api/tts`` is stubbed because the thing under test is the app's sequencing, not Azure's
pronunciation — and because a real synthesis costs a second per chunk and would make "did it wait?"
untestable. The stub answers with a real, decodable WAV of an exact length, so "the chain waits for
the audio" becomes a measurable claim rather than a hopeful one.

``decodeAudioData`` sniffs the container and ignores the declared MIME type, which is why silence in
a WAV can stand in for Azure's MP3 without shipping a binary fixture into the repository.
"""

from __future__ import annotations

import argparse
import io
import struct
import sys
import time
import wave

from playwright.sync_api import sync_playwright

INTRO = (
    "Chào mừng bạn đến với buổi tập hôm nay. Hãy ngồi thoải mái và thở đều.\n"
    "Chúng ta sẽ bắt đầu ngay sau đây."
)

# Long enough that "the chain is still not running" is a real observation rather than a race, short
# enough that the whole file runs in seconds.
CLIP_MS = 700

# The same stub the introduction check uses, and here it is doing a second job: anything it records
# is proof that the *fallback* spoke, so an empty list is how "Azure served every chunk" is stated.
STUB = """
(() => {
  window.__spoken = [];
  window.__cancels = 0;
  const fake = {
    speaking: false,
    pending: false,
    paused: false,
    speak(u) { window.__spoken.push({ text: u.text, rate: u.rate, lang: u.lang });
               if (typeof u.onend === "function") { setTimeout(() => u.onend(), 10); } },
    cancel() { window.__cancels += 1; },
    pause() {}, resume() {},
    getVoices() { return []; },
    addEventListener() {}, removeEventListener() {},
  };
  // `window.speechSynthesis` is a read-only accessor on the Window prototype, so a plain assignment
  // is silently ignored and the page keeps the real (voiceless) engine.
  Object.defineProperty(window, "speechSynthesis", { value: fake, configurable: true });
  Object.defineProperty(window, "SpeechSynthesisUtterance", {
    value: function (text) { this.text = text; this.rate = 1; this.lang = ""; },
    configurable: true,
  });
})();
"""

# Safari/WKWebView can play a decoded buffer to its audible end without delivering the source's
# ``ended`` callback. This shim drops that callback for the first decoded voice buffer only; the
# real audio still plays, so the page has to recover from the AudioContext clock rather than by
# replaying the line through ``speechSynthesis``.
DROP_FIRST_AZURE_END = """
(() => {
  window.__droppedAzureEnds = 0;
  const decoded = new WeakSet();
  const realDecode = window.AudioContext.prototype.decodeAudioData;
  window.AudioContext.prototype.decodeAudioData = function (data, success, error) {
    const onOk = (typeof success === "function")
      ? function (buffer) { decoded.add(buffer); success(buffer); }
      : undefined;
    const out = realDecode.call(this, data, onOk, error);
    if (out && typeof out.then === "function") {
      return out.then(function (buffer) { decoded.add(buffer); return buffer; });
    }
    return out;
  };

  const realCreate = window.AudioContext.prototype.createBufferSource;
  window.AudioContext.prototype.createBufferSource = function () {
    const source = realCreate.call(this);
    let ended = null;
    let drop = false;
    Object.defineProperty(source, "onended", {
      configurable: true,
      get() { return ended; },
      set(handler) { ended = handler; },
    });
    source.addEventListener("ended", function (event) {
      if (drop) {
        window.__droppedAzureEnds += 1;
        return;
      }
      if (typeof ended === "function") {
        ended.call(source, event);
      }
    });
    const realStart = source.start.bind(source);
    source.start = function () {
      if (source.buffer && decoded.has(source.buffer) && window.__droppedAzureEnds === 0) {
        drop = true;
      }
      return realStart.apply(source, arguments);
    };
    return source;
  };
})();
"""

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def silence(milliseconds: int) -> bytes:
    """A valid 24 kHz mono PCM WAV of exactly this many milliseconds.

    Built rather than shipped: a binary fixture in the repository would have to be trusted, whereas
    this is obviously silent and obviously the length it claims.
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
    """The stubbed ``/timer/api/tts``, and the record of what the page asked it for."""

    def __init__(self, *, fail: bool = False, clip_ms: int = CLIP_MS) -> None:
        self.fail = fail
        self.audio = silence(clip_ms)
        self.requests: list[str] = []

    def handle(self, route) -> None:
        self.requests.append(route.request.url)
        if self.fail:
            route.fulfill(status=502, content_type="application/json",
                          body='{"error":"speech_failed"}')
            return
        route.fulfill(status=200, content_type="audio/mpeg", body=self.audio)

    def texts(self) -> list[str]:
        from urllib.parse import parse_qs, urlparse

        return [parse_qs(urlparse(url).query).get("text", [""])[0] for url in self.requests]

    def styles(self) -> list[str]:
        from urllib.parse import parse_qs, urlparse

        return [parse_qs(urlparse(url).query).get("style", [""])[0] for url in self.requests]

    def values(self, key: str) -> list[str]:
        from urllib.parse import parse_qs, urlparse

        return [parse_qs(urlparse(url).query).get(key, [""])[0] for url in self.requests]


def open_page(browser, base_url: str, voice: Voice, *, intro: str = INTRO):
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    config = {"done": False}
    page.add_init_script(STUB)
    page.route("**/timer/api/tts*", voice.handle)
    page.route("**/timer/config", lambda route: _force_server_voice(route, config))
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.evaluate(
        """([intro]) => {
            localStorage.setItem("timer-chain", JSON.stringify([
              {label: "Bước một", seconds: 90},
              {label: "Bước hai", seconds: 30},
            ]));
            localStorage.setItem("timer-intro", intro);
        }""",
        [intro],
    )
    config["done"] = False
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.wait_for_selector("#tm-intro-note", state="attached")
    if not wait_until(lambda: config["done"], timeout=30):
        raise RuntimeError("/timer/config never answered — the Azure assertions would be meaningless")
    page.wait_for_timeout(100)
    return page


def _force_server_voice(route, ready=None) -> None:
    response = route.fetch()
    body = response.json()
    body["voice"] = True
    route.fulfill(response=response, json=body)
    if ready is not None:
        ready["done"] = True


def state(page) -> dict:
    return page.evaluate(
        """() => ({
            classes: document.getElementById("tm-run").className,
            note: document.getElementById("tm-intro-note").textContent,
            spoken: window.__spoken.map((s) => s.text),
        })"""
    )


def running(page) -> bool:
    return "is-running" in state(page)["classes"]


def wait_until(predicate, timeout: float = 20.0, step: float = 0.1) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return False


def close(page) -> None:
    try:
        page.unroute_all(behavior="ignoreErrors")
    except Exception:  # noqa: BLE001 - teardown must never decide the result
        pass
    context = page.context
    page.close()
    context.close()


def test_azure_speaks_and_gates(browser, base_url: str) -> None:
    print("\n1. Azure reads the introduction, and the chain waits for the audio to end")
    voice = Voice()
    page = open_page(browser, base_url, voice)
    page.click("#tm-start")

    # The first request must be in flight almost immediately: the fetch starts inside the Start
    # click, which is the same discipline that used to unlock speech on a phone.
    got_first = wait_until(lambda: len(voice.requests) >= 1, timeout=5)
    check("a request is made for the first sentence", got_first,
          f"{len(voice.requests)} requests")

    s = state(page)
    check("the chain is not running while it is being read", not running(page), s["classes"])
    check("the page says it is reading", "Đang đọc" in s["note"] or "Reading" in s["note"], s["note"])
    check("the device voice was not used", s["spoken"] == [], str(s["spoken"]))

    # The introduction is three sentences over two paragraphs, so several chunks are requested; the
    # exact count is the chunker's business, not this test's. What matters is more than one, and
    # that the next one is fetched while the current is still playing.
    prefetched = wait_until(lambda: len(voice.requests) >= 2, timeout=8)
    check("the next sentence is fetched before the current one ends", prefetched,
          f"{len(voice.requests)} requests")

    started = wait_until(lambda: running(page), timeout=25)
    check("the chain starts once the reading is over", started, state(page)["classes"])
    check("every sentence went to Azure, none to the device voice",
          state(page)["spoken"] == [], str(state(page)["spoken"]))
    check("the introduction was asked for in the reading pace",
          "intro" in voice.styles(), str(voice.styles()))
    check("the step announcement was asked for in the announcing pace",
          "announce" in voice.styles(), str(voice.styles()))
    close(page)


def test_failure_falls_back(browser, base_url: str) -> None:
    print("\n2. Azure failing costs the timbre of the voice and nothing else")
    voice = Voice(fail=True)
    page = open_page(browser, base_url, voice)
    page.click("#tm-start")

    asked = wait_until(lambda: len(voice.requests) >= 1, timeout=5)
    check("Azure was tried", asked, f"{len(voice.requests)} requests")

    spoke = wait_until(lambda: len(state(page)["spoken"]) >= 1, timeout=10)
    check("the device voice took over the sentence Azure refused", spoke,
          str(state(page)["spoken"]))

    started = wait_until(lambda: running(page), timeout=25)
    check("the chain still starts", started, state(page)["classes"])

    # One failure stands the server voice down for a minute, so the rest of the reading must not
    # pay the round trip again — this is what stops a dead Azure adding a fetch to every sentence.
    check("Azure is not retried for every sentence", len(voice.requests) <= 2,
          f"{len(voice.requests)} requests for {len(state(page)['spoken'])} spoken chunks")
    close(page)


def test_no_engine_at_all(browser, base_url: str) -> None:
    print("\n3. No Azure and no device voice: the chain starts immediately and says why")
    voice = Voice(fail=True)
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    config = {"done": False}
    page.add_init_script(
        """(() => {
            Object.defineProperty(window, "speechSynthesis", { value: undefined, configurable: true });
            Object.defineProperty(window, "SpeechSynthesisUtterance", { value: undefined, configurable: true });
            window.__spoken = [];
        })();"""
    )
    page.route("**/timer/api/tts*", voice.handle)
    page.route("**/timer/config", lambda route: _force_server_voice(route, config))
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.evaluate(
        """([intro]) => {
            localStorage.setItem("timer-chain", JSON.stringify([{label: "Bước một", seconds: 90}]));
            localStorage.setItem("timer-intro", intro);
        }""",
        [INTRO],
    )
    config["done"] = False
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    if not wait_until(lambda: config["done"], timeout=30):
        raise RuntimeError("/timer/config never answered — the no-engine path was not exercised")
    page.wait_for_timeout(100)
    page.click("#tm-start")
    started = wait_until(lambda: running(page), timeout=25)
    check("the chain runs anyway", started, state(page)["classes"])
    close(page)


def test_announcement_only(browser, base_url: str) -> None:
    print("\n4. A chain with no introduction still announces its first timer through Azure")
    voice = Voice(clip_ms=200)
    page = open_page(browser, base_url, voice, intro="")
    page.click("#tm-start")
    started = wait_until(lambda: running(page), timeout=10)
    check("the chain starts straight away", started, state(page)["classes"])
    asked = wait_until(lambda: len(voice.requests) >= 1, timeout=8)
    check("the announcement was synthesised", asked, str(voice.texts()))
    check("it used the announcing pace", voice.styles()[:1] == ["announce"], str(voice.styles()))
    check("the device voice was not used", state(page)["spoken"] == [], str(state(page)["spoken"]))
    close(page)


def test_lost_final_ended_advances_with_azure(browser, base_url: str) -> None:
    print("\n5. A lost final Azure ended event advances once without changing voices")
    chain_intro = "Chuẩn bị bắt đầu."
    step_intro = "Hít vào chậm và giữ nhịp thở tự nhiên."
    selected_voice = "vi-VN-HoaiMyNeural"
    voice = Voice(clip_ms=500)
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    config = {"done": False}
    page.add_init_script(STUB)
    page.add_init_script(DROP_FIRST_AZURE_END)
    page.route("**/timer/api/tts*", voice.handle)
    page.route("**/timer/config", lambda route: _force_server_voice(route, config))
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.evaluate(
        """([intro, guidance, selected]) => {
            localStorage.setItem("timer-lang", "vi");
            localStorage.setItem("timer-chain", JSON.stringify([
              {label: "Bước một", seconds: 90, intro: guidance},
            ]));
            localStorage.setItem("timer-intro", intro);
            localStorage.setItem("timer-intro-speed", "1");
            localStorage.setItem("timer-voice-vi", selected);
        }""",
        [chain_intro, step_intro, selected_voice],
    )
    config["done"] = False
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    if not wait_until(lambda: config["done"], timeout=30):
        raise RuntimeError("/timer/config never answered — the Azure assertions would be meaningless")
    page.wait_for_timeout(100)
    page.evaluate(
        """() => {
          const run = document.getElementById("tm-run");
          window.__runningTransitions = 0;
          let running = run.classList.contains("is-running");
          new MutationObserver(function () {
            const next = run.classList.contains("is-running");
            if (next && !running) { window.__runningTransitions += 1; }
            running = next;
          }).observe(run, { attributes: true, attributeFilter: ["class"] });
        }"""
    )
    page.click("#tm-start")

    check("the final Azure completion callback was actually dropped",
          wait_until(lambda: page.evaluate("() => window.__droppedAzureEnds") == 1, timeout=5),
          str(page.evaluate("() => window.__droppedAzureEnds")))
    check("the audible completion advances without waiting for the long watchdog",
          wait_until(lambda: running(page), timeout=6), state(page)["classes"])
    check("the device voice did not replay the completed Azure line",
          state(page)["spoken"] == [], str(state(page)["spoken"]))

    asked_for_guidance = wait_until(lambda: step_intro in voice.texts(), timeout=6)
    check("timer 1 guidance is still requested from Azure", asked_for_guidance,
          str(voice.texts()))
    if asked_for_guidance:
        intro_requests = [
            i for i, text in enumerate(voice.texts()) if text in (chain_intro, step_intro)
        ]
        check("both introductions reached Azure", len(intro_requests) == 2,
              str([voice.texts()[i] for i in intro_requests]))
        if len(intro_requests) == 2:
            check("both introductions keep the selected natural voice",
                  all(voice.values("voice")[i] == selected_voice for i in intro_requests),
                  str([voice.values("voice")[i] for i in intro_requests]))
            check("both introductions keep intro style and the selected speed",
                  all(voice.styles()[i] == "intro" and voice.values("speed")[i] == "1"
                      for i in intro_requests),
                  str([(voice.styles()[i], voice.values("speed")[i]) for i in intro_requests]))
    page.wait_for_timeout(1500)
    check("the chain entered running exactly once after late callbacks settled",
          page.evaluate("() => window.__runningTransitions") == 1,
          str(page.evaluate("() => window.__runningTransitions")))
    close(page)


def test_lost_final_ended_advances_with_azure(browser, base_url: str) -> None:
    print("\n5. A lost final Azure ended event advances once without changing voices")
    chain_intro = "Chuẩn bị bắt đầu."
    step_intro = "Hít vào chậm và giữ nhịp thở tự nhiên."
    selected_voice = "vi-VN-HoaiMyNeural"
    voice = Voice(clip_ms=500)
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    page.add_init_script(STUB)
    page.add_init_script(DROP_FIRST_AZURE_END)
    page.route("**/timer/api/tts*", voice.handle)
    page.route("**/timer/config", _force_server_voice)
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.evaluate(
        """([intro, guidance, selected]) => {
            localStorage.setItem("timer-lang", "vi");
            localStorage.setItem("timer-chain", JSON.stringify([
              {label: "Bước một", seconds: 90, intro: guidance},
            ]));
            localStorage.setItem("timer-intro", intro);
            localStorage.setItem("timer-intro-speed", "1");
            localStorage.setItem("timer-voice-vi", selected);
        }""",
        [chain_intro, step_intro, selected_voice],
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.evaluate(
        """() => {
          const run = document.getElementById("tm-run");
          window.__runningTransitions = 0;
          let running = run.classList.contains("is-running");
          new MutationObserver(function () {
            const next = run.classList.contains("is-running");
            if (next && !running) { window.__runningTransitions += 1; }
            running = next;
          }).observe(run, { attributes: true, attributeFilter: ["class"] });
        }"""
    )
    page.click("#tm-start")

    check("the final Azure completion callback was actually dropped",
          wait_until(lambda: page.evaluate("() => window.__droppedAzureEnds") == 1, timeout=5),
          str(page.evaluate("() => window.__droppedAzureEnds")))
    check("the audible completion advances without waiting for the long watchdog",
          wait_until(lambda: running(page), timeout=6), state(page)["classes"])
    check("the device voice did not replay the completed Azure line",
          state(page)["spoken"] == [], str(state(page)["spoken"]))

    asked_for_guidance = wait_until(lambda: step_intro in voice.texts(), timeout=6)
    check("timer 1 guidance is still requested from Azure", asked_for_guidance,
          str(voice.texts()))
    if asked_for_guidance:
        intro_requests = [
            i for i, text in enumerate(voice.texts()) if text in (chain_intro, step_intro)
        ]
        check("both introductions reached Azure", len(intro_requests) == 2,
              str([voice.texts()[i] for i in intro_requests]))
        if len(intro_requests) == 2:
            check("both introductions keep the selected natural voice",
                  all(voice.values("voice")[i] == selected_voice for i in intro_requests),
                  str([voice.values("voice")[i] for i in intro_requests]))
            check("both introductions keep intro style and the selected speed",
                  all(voice.styles()[i] == "intro" and voice.values("speed")[i] == "1"
                      for i in intro_requests),
                  str([(voice.styles()[i], voice.values("speed")[i]) for i in intro_requests]))
    page.wait_for_timeout(1500)
    check("the chain entered running exactly once after late callbacks settled",
          page.evaluate("() => window.__runningTransitions") == 1,
          str(page.evaluate("() => window.__runningTransitions")))
    page.unroute_all(behavior="ignoreErrors")
    page.close()
    context.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()

    # The app is Vietnamese first, so every label this prints is too. A Windows console defaults to
    # cp1252 and raises on the first `Đ`, which turns a passing check into a traceback that reads
    # like an app failure.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    print(f"Timer server voice — {args.base_url}")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed)
        try:
            test_azure_speaks_and_gates(browser, args.base_url)
            test_failure_falls_back(browser, args.base_url)
            test_no_engine_at_all(browser, args.base_url)
            test_announcement_only(browser, args.base_url)
            test_lost_final_ended_advances_with_azure(browser, args.base_url)
        finally:
            browser.close()

    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILED: " + ", ".join(FAILURES))
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
