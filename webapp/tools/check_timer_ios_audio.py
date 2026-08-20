"""Timer — prove an iPhone can actually hear the chain.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_timer_ios_audio.py --base-url http://127.0.0.1:8000

Timer's announcements are Azure audio played through a Web Audio ``BufferSource``. On Android that
is simply "audio". On an iPhone it is a specific audio *session*, and two of its behaviours have no
Android equivalent — which is exactly why the app was reported as silent on iOS while the same
chain on Android was fine:

1. **The Ring/Silent switch mutes Web Audio.** WebKit gives a page that only uses the Web Audio API
   the *ambient* session, and ambient audio is silenced by the hardware switch — while a media
   element is not. A phone kept on silent is the normal state of a phone, so this was every
   announcement of every run, not an edge case. ``navigator.audioSession.type = "playback"`` is the
   supported way to say "this page is what the user is listening to".
2. **The session is interrupted, not merely suspended.** Locking the screen — which is how a mat
   timer is used — stops the context, and it does not come back on its own.

Both failures are invisible from inside the page, which is what makes them worth a check rather
than a code reading: a ``BufferSource`` started on a stopped context throws nothing, plays nothing,
and never fires ``onended`` either, so even the app's own watchdog learns nothing. So this file
asserts the two things that turn that silence into sound:

* the playback session is claimed, on the gesture, before anything is played;
* a context that is not running sends the line to the **device** voice instead of into the void —
  and, just as importantly, a context that *is* running still uses Azure, because a fallback that
  fires when it should not would quietly cost every listener the good voice.

``navigator.audioSession`` does not exist in Chromium, so it is stubbed here and the assertion is
that the app sets it. That is the honest limit of this check: it proves the app asks WebKit for the
right session, not that WebKit grants it. Only a real iPhone can say the latter.
"""

from __future__ import annotations

import argparse
import io
import struct
import sys
import time
import wave

from playwright.sync_api import sync_playwright

# Two steps, the first short, so the announcement of the second arrives inside the run — the point
# in a chain where a phone has usually locked and the context has been stopped.
CHAIN = '[{"label": "Bước một", "seconds": 4}, {"label": "Bước hai", "seconds": 90}]'

CLIP_MS = 300

# `speechSynthesis` is stubbed because a headless Chromium has no voices, and because anything it
# records is the *signal* that the device fallback fired. `navigator.audioSession` is stubbed
# because Chromium has none at all: the app must set it, and the recording is what proves it did.
STUB = """
(() => {
  window.__spoken = [];
  const fake = {
    speaking: false,
    pending: false,
    paused: false,
    speak(u) { window.__spoken.push(u.text);
               if (typeof u.onend === "function") { setTimeout(() => u.onend(), 10); } },
    cancel() {},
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

  // --- the audio session Chromium does not have -------------------------------------------------
  window.__sessionTypes = [];
  let sessionType = "auto";
  Object.defineProperty(navigator, "audioSession", {
    configurable: true,
    get() {
      return {
        get type() { return sessionType; },
        set type(value) { sessionType = value; window.__sessionTypes.push(value); },
      };
    },
  });

  // --- an AudioContext that can be interrupted the way iOS interrupts one ------------------------
  // `__ctxState` null means "tell the truth"; setting it stands in for the screen locking, a call
  // arriving, or another app taking the session. iOS is also allowed to leave `resume()` pending
  // for as long as the interruption lasts, and that is reproduced exactly — a promise that never
  // settles is the thing the app must not wait on.
  window.__ctxState = null;
  window.__resumes = 0;
  window.__starts = 0;
  const base = Object.getOwnPropertyDescriptor(window.BaseAudioContext.prototype, "state");
  Object.defineProperty(window.AudioContext.prototype, "state", {
    configurable: true,
    get() { return window.__ctxState || base.get.call(this); },
  });
  const realResume = window.AudioContext.prototype.resume;
  window.AudioContext.prototype.resume = function () {
    window.__resumes += 1;
    if (window.__ctxState && window.__ctxState !== "running") {
      return new Promise(() => {});
    }
    return realResume.call(this);
  };

  // Every buffer the app decoded from `/timer/api/tts`, so a spoken line can be told apart from a
  // synthesised bell further down.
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
  const realStart = window.AudioBufferSourceNode.prototype.start;
  window.AudioBufferSourceNode.prototype.start = function () {
    // Only the *voice* is counted. The closing bell's strike transient is a buffer source too, and
    // a chain short enough to observe is already inside its closing window — so counting every
    // source would measure the bell and call it speech.
    if (this.buffer && decoded.has(this.buffer)) {
      window.__starts += 1;
    }
    return realStart.apply(this, arguments);
  };

  // Visibility is a getter too, so hiding the page has to be faked the same way.
  window.__visibility = "visible";
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    get() { return window.__visibility; },
  });
})();
"""

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def silence(milliseconds: int) -> bytes:
    """A valid 24 kHz mono PCM WAV of exactly this many milliseconds.

    ``decodeAudioData`` sniffs the container and ignores the declared MIME type, so silence in a WAV
    stands in for Azure's MP3 without a binary fixture in the repository.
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

    def __init__(self) -> None:
        self.audio = silence(CLIP_MS)
        self.requests: list[str] = []

    def handle(self, route) -> None:
        self.requests.append(route.request.url)
        route.fulfill(status=200, content_type="audio/mpeg", body=self.audio)


def _force_server_voice(route) -> None:
    # The app only offers the server voice when the server says it has one, and a machine running
    # this check may have no Speech credentials at all.
    response = route.fetch()
    body = response.json()
    body["voice"] = True
    route.fulfill(response=response, json=body)


def open_page(browser, base_url: str, voice: Voice):
    page = browser.new_page()
    page.add_init_script(STUB)
    page.route("**/timer/api/tts*", voice.handle)
    page.route("**/timer/config", _force_server_voice)
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.evaluate(
        """([chain]) => {
            localStorage.setItem("timer-chain", chain);
            localStorage.setItem("timer-intro", "");
        }""",
        [CHAIN],
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    return page


def wait_until(predicate, timeout: float = 15.0, step: float = 0.1) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return False


def spoken(page) -> list:
    return page.evaluate("() => window.__spoken.slice()")


def running(page) -> bool:
    return "is-running" in page.evaluate("() => document.getElementById('tm-run').className")


def test_playback_session_is_claimed(browser, base_url: str) -> None:
    print("\n1. The page asks WebKit for the playback session, so the Ring/Silent switch cannot mute it")
    voice = Voice()
    page = open_page(browser, base_url, voice)

    before = page.evaluate("() => window.__sessionTypes.slice()")
    check("nothing is claimed before a gesture", before == [], str(before))

    page.click("#tm-start")
    claimed = wait_until(lambda: "playback" in page.evaluate("() => window.__sessionTypes"), timeout=5)
    check("the playback session is claimed on the Start click", claimed,
          str(page.evaluate("() => window.__sessionTypes")))

    # Claiming it once per unlock is the intent; claiming it on every tick would be a bug of its own.
    time.sleep(1.5)
    count = page.evaluate("() => window.__sessionTypes.length")
    check("it is not re-set on every frame", count <= 3, f"{count} assignments")
    page.close()


def test_healthy_context_still_uses_azure(browser, base_url: str) -> None:
    print("\n2. A context that is running still speaks with Azure — the fallback is not over-eager")
    voice = Voice()
    page = open_page(browser, base_url, voice)
    page.click("#tm-start")

    played = wait_until(lambda: page.evaluate("() => window.__starts") >= 1, timeout=10)
    check("the Azure audio was played", played, f"{page.evaluate('() => window.__starts')} sources started")
    check("the device voice was not used", spoken(page) == [], str(spoken(page)))
    page.close()


def test_interrupted_context_falls_back(browser, base_url: str) -> None:
    print("\n3. A context iOS has interrupted is spoken by the device, not swallowed")
    voice = Voice()
    page = open_page(browser, base_url, voice)
    page.evaluate("() => { window.__ctxState = 'interrupted'; }")
    page.click("#tm-start")

    check("the chain starts anyway", wait_until(lambda: running(page), timeout=10),
          page.evaluate("() => document.getElementById('tm-run').className"))
    said = wait_until(lambda: len(spoken(page)) >= 1, timeout=10)
    check("the device voice spoke the announcement", said, str(spoken(page)))
    starts = page.evaluate("() => window.__starts")
    check("nothing was played into the stopped context", starts == 0, f"{starts} sources started")

    # The whole failure this file exists for: the *second* timer's announcement, after the phone has
    # been locked for a while, is the one a user actually reports as missing.
    said_again = wait_until(lambda: len(spoken(page)) >= 2, timeout=20)
    check("the next timer in the chain is announced too", said_again, str(spoken(page)))
    page.close()


def test_returning_to_the_page_resumes_it(browser, base_url: str) -> None:
    print("\n4. Coming back from a lock, and a tap, both put the session back")
    voice = Voice()
    page = open_page(browser, base_url, voice)
    page.evaluate("() => { window.__ctxState = 'interrupted'; }")
    page.click("#tm-start")
    check("the chain is running", wait_until(lambda: running(page), timeout=10), "")

    # Read inside the same evaluate as the dispatch: a listener runs synchronously during
    # `dispatchEvent`, whereas anything read in a second call could have been bumped in between by
    # the chain's own next announcement — which would make this a flaky test of an unrelated path.
    hidden_resumes = page.evaluate(
        """() => { window.__resumes = 0; window.__visibility = 'hidden';
                   document.dispatchEvent(new Event('visibilitychange'));
                   return window.__resumes; }"""
    )
    check("hiding the page does not try to resume it", hidden_resumes == 0, f"{hidden_resumes} resumes")

    back = page.evaluate(
        """() => { window.__resumes = 0; window.__visibility = 'visible';
                   document.dispatchEvent(new Event('visibilitychange'));
                   return window.__resumes; }"""
    )
    check("coming back resumes the audio session", back >= 1, f"{back} resumes")

    page.evaluate("() => { window.__resumes = 0; }")
    page.mouse.click(5, 5)
    tapped = wait_until(lambda: page.evaluate("() => window.__resumes") >= 1, timeout=3)
    check("a tap resumes it too", tapped, f"{page.evaluate('() => window.__resumes')} resumes")
    page.close()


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

    print(f"Timer iOS audio — {args.base_url}")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed)
        try:
            test_playback_session_is_claimed(browser, args.base_url)
            test_healthy_context_still_uses_azure(browser, args.base_url)
            test_interrupted_context_falls_back(browser, args.base_url)
            test_returning_to_the_page_resumes_it(browser, args.base_url)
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
