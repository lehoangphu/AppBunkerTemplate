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
import hashlib
import io
from pathlib import Path
import struct
import sys
import time
import wave

from playwright.sync_api import sync_playwright

# Two steps, the first short, so the announcement of the second arrives inside the run — the point
# in a chain where a phone has usually locked and the context has been stopped.
CHAIN = '[{"label": "Bước một", "seconds": 4}, {"label": "Bước hai", "seconds": 90}]'

# Leave enough real-time room for Playwright to observe start and dispatch an interruption before
# production's 150 ms end tolerance. A 300 ms clip made that assertion depend on scheduler luck.
CLIP_MS = 1200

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
  window.__ctxTime = null;
  window.__resumes = 0;
  window.__starts = 0;
  window.__lastVoiceContext = null;
  const base = Object.getOwnPropertyDescriptor(window.BaseAudioContext.prototype, "state");
  Object.defineProperty(window.AudioContext.prototype, "state", {
    configurable: true,
    get() { return window.__ctxState || base.get.call(this); },
  });
  const baseTime = Object.getOwnPropertyDescriptor(window.BaseAudioContext.prototype, "currentTime");
  Object.defineProperty(window.AudioContext.prototype, "currentTime", {
    configurable: true,
    get() { return window.__ctxTime === null ? baseTime.get.call(this) : window.__ctxTime; },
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
      window.__lastVoiceContext = this.context;
    }
    return realStart.apply(this, arguments);
  };

  // The first decoded voice source can be made to lose its `ended` callback while its context is
  // interrupted. This reproduces the WKWebView failure that used to leave the page in intro until
  // the long generic watchdog fired.
  window.__dropNextVoiceEnd = false;
  window.__droppedVoiceEnds = 0;
  const realCreateBufferSource = window.AudioContext.prototype.createBufferSource;
  window.AudioContext.prototype.createBufferSource = function () {
    const source = realCreateBufferSource.call(this);
    let ended = null;
    let drop = false;
    Object.defineProperty(source, "onended", {
      configurable: true,
      get() { return ended; },
      set(handler) { ended = handler; },
    });
    source.addEventListener("ended", function (event) {
      if (drop) {
        window.__droppedVoiceEnds += 1;
        return;
      }
      if (typeof ended === "function") {
        ended.call(source, event);
      }
    });
    const start = source.start.bind(source);
    source.start = function () {
      if (window.__dropNextVoiceEnd && source.buffer && decoded.has(source.buffer)) {
        drop = true;
        window.__dropNextVoiceEnd = false;
      }
      return start.apply(source, arguments);
    };
    return source;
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


class Config:
    """The stubbed ``/timer/config``, and a record of when the page has actually been told.

    ``done`` matters more than it looks. The app only offers the server voice once this response
    has landed, and clicking Start before then **correctly** falls back to the device voice — which
    against a real deployment turns "the fallback is not over-eager" into a coin toss that reads as
    an app bug. Localhost hides it entirely by answering too fast to lose the race.
    """

    def __init__(self) -> None:
        self.done = False

    def handle(self, route) -> None:
        # The app only offers the server voice when the server says it has one, and a machine
        # running this check may have no Speech credentials at all.
        response = route.fetch()
        body = response.json()
        body["voice"] = True
        route.fulfill(response=response, json=body)
        self.done = True


class Diagnostics:
    """Installed-runtime trace points emitted by the page, kept off the test database."""

    def __init__(self) -> None:
        self.points: list[dict] = []

    def handle(self, route) -> None:
        self.points.append(route.request.post_data_json)
        route.fulfill(status=204, body="")


def open_page(
    browser,
    base_url: str,
    voice: Voice,
    config: Config,
    *,
    need_voice: bool = True,
    intro: str = "",
    diagnostics: Diagnostics | None = None,
):
    # `service_workers="block"` is load-bearing, not tidiness. The app registers a root-scoped
    # service worker on `load`, so from the reload onward the page is controlled by it — and a
    # request that goes through a service worker is **not** seen by `page.route`. The stubs then
    # silently stop firing: `/timer/config` never reaches the handler, the page never learns it has
    # a server voice, and the check either hangs or "proves" a fallback that was only ever a
    # missing stub. It is intermittent, because it is a race between the worker taking control and
    # the reload, which is why it showed up against a deployment and never on localhost.
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    page.add_init_script(STUB)
    if diagnostics is not None:
        page.add_init_script(
            """Object.defineProperty(navigator, "standalone", {
                 configurable: true, value: true
               });"""
        )
        page.route("**/timer/api/intro-diagnostics", diagnostics.handle)
    page.route("**/timer/api/tts*", voice.handle)
    page.route("**/timer/config", config.handle)
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.evaluate(
        """([chain, intro]) => {
            localStorage.setItem("timer-chain", chain);
            localStorage.setItem("timer-intro", intro);
        }""",
        [CHAIN, intro],
    )
    config.done = False
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    # Only the two tests that tell Azure and the device apart depend on this. Waiting for it in the
    # others would make them fail on a slow round trip for a reason they do not care about, and a
    # check that fails for reasons it is not about is a check people learn to re-run rather than read.
    if need_voice:
        if not wait_until(lambda: config.done, timeout=30):
            raise RuntimeError("/timer/config never answered — nothing below would mean anything")
        # The response has landed; the page parses it on the next microtask.
        page.wait_for_timeout(100)
    return page


def wait_until(predicate, timeout: float = 15.0, step: float = 0.1) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return False


def close(page) -> None:
    """Drop the routes before the page, or a request still in flight at close time raises a
    ``TargetClosedError`` *after* the last PASS line. It is only a teardown artefact, but a stack
    trace under a green run is how a green run stops being believed. The context goes too, since
    each page gets its own."""
    try:
        page.unroute_all(behavior="ignoreErrors")
    except Exception:  # noqa: BLE001 - teardown must never decide the result
        pass
    context = page.context
    page.close()
    try:
        context.close()
    except Exception:  # noqa: BLE001
        pass


def spoken(page) -> list:
    return page.evaluate("() => window.__spoken.slice()")


def running(page) -> bool:
    return "is-running" in page.evaluate("() => document.getElementById('tm-run').className")


def expected_asset_version() -> str:
    root = Path(__file__).resolve().parents[1] / "timer"
    digest = hashlib.sha256()
    for relative in ("static/css/timer.css", "static/js/timer.js"):
        digest.update(relative.encode("ascii"))
        digest.update(b"\0")
        digest.update((root / relative).read_text(encoding="utf-8").encode("utf-8"))
    return digest.hexdigest()[:12]


def test_installed_cache_cannot_serve_old_runtime(browser, base_url: str) -> None:
    print("\n1. An installed app cannot reuse an old unversioned Timer runtime")
    context = browser.new_context()
    page = context.new_page()
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    controlled = page.evaluate(
        """async () => {
          await navigator.serviceWorker.ready;
          if (!navigator.serviceWorker.controller) {
            await new Promise((resolve) => navigator.serviceWorker.addEventListener(
              "controllerchange", resolve, { once: true }));
          }
          const cache = await caches.open("proto-boot-v1");
          await cache.put("/timer/static/js/timer.js", new Response(
            "window.__staleTimerAsset = true;",
            { headers: { "Content-Type": "application/javascript" } }));
          return !!navigator.serviceWorker.controller;
        }"""
    )
    check("the installed-page service worker controls the reload", controlled)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")

    version = expected_asset_version()
    script_src = page.locator('script[src*="/timer/static/js/timer.js"]').get_attribute("src") or ""
    style_href = page.locator('link[href*="/timer/static/css/timer.css"]').get_attribute("href") or ""
    check("Timer JavaScript has a content-addressed URL",
          script_src.endswith("?v=" + version), script_src)
    check("Timer CSS has the same content-addressed URL",
          style_href.endswith("?v=" + version), style_href)
    check("a stale unversioned boot-cache entry was not executed",
          not page.evaluate("() => !!window.__staleTimerAsset"))

    page.evaluate(
        """async () => {
          const cache = await caches.open("proto-boot-v1");
          await cache.delete("/timer/static/js/timer.js");
        }"""
    )
    close(page)


def test_playback_session_is_claimed(browser, base_url: str) -> None:
    print("\n2. The page asks WebKit for the playback session, so the Ring/Silent switch cannot mute it")
    voice = Voice()
    config = Config()
    page = open_page(browser, base_url, voice, config, need_voice=False)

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
    close(page)


def test_healthy_context_still_uses_azure(browser, base_url: str) -> None:
    print("\n3. A context that is running still speaks with Azure — the fallback is not over-eager")
    voice = Voice()
    config = Config()
    page = open_page(browser, base_url, voice, config)
    page.click("#tm-start")

    played = wait_until(lambda: page.evaluate("() => window.__starts") >= 1, timeout=10)
    check("the Azure audio was played", played, f"{page.evaluate('() => window.__starts')} sources started")
    check("the device voice was not used", spoken(page) == [], str(spoken(page)))
    close(page)


def test_interrupted_context_falls_back(browser, base_url: str) -> None:
    print("\n4. A context iOS has interrupted is spoken by the device, not swallowed")
    voice = Voice()
    config = Config()
    page = open_page(browser, base_url, voice, config)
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
    close(page)


def test_returning_to_the_page_resumes_it(browser, base_url: str) -> None:
    print("\n5. Coming back from a lock, and a tap, both put the session back")
    voice = Voice()
    config = Config()
    page = open_page(browser, base_url, voice, config, need_voice=False)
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
    close(page)


def test_interrupted_started_clip_falls_back_bounded(browser, base_url: str) -> None:
    print("\n6. A started clip interrupted without ended falls back promptly and cannot stall")
    intro = "Chuẩn bị bắt đầu."
    voice = Voice()
    config = Config()
    page = open_page(browser, base_url, voice, config, intro=intro)
    page.evaluate("() => { window.__dropNextVoiceEnd = true; }")
    page.click("#tm-start")

    started = wait_until(lambda: page.evaluate("() => window.__starts") >= 1, timeout=5)
    check("the Azure introduction started", started,
          f"{page.evaluate('() => window.__starts')} sources started")
    if started:
        page.evaluate(
            """() => {
              window.__ctxTime = 0;
              window.__ctxState = "interrupted";
              window.__lastVoiceContext.dispatchEvent(new Event("statechange"));
            }"""
        )

    fell_back = wait_until(lambda: intro in spoken(page), timeout=5)
    check("the interrupted line falls back to the device voice within five seconds",
          fell_back, str(spoken(page)))
    check("the chain advances instead of remaining in intro",
          wait_until(lambda: running(page), timeout=5),
          page.evaluate("() => document.getElementById('tm-run').className"))
    check("the lost Azure completion was exercised",
          page.evaluate("() => window.__droppedVoiceEnds") == 1,
          str(page.evaluate("() => window.__droppedVoiceEnds")))
    close(page)


def test_finished_clip_with_stopped_clock_stays_azure(browser, base_url: str) -> None:
    print("\n7. An audibly finished clip stays Azure when an installed WebKit clock stops at its end")
    intro = "Chuẩn bị bắt đầu."
    voice = Voice()
    config = Config()
    diagnostics = Diagnostics()
    page = open_page(browser, base_url, voice, config, intro=intro, diagnostics=diagnostics)
    page.evaluate("() => { window.__dropNextVoiceEnd = true; }")
    page.click("#tm-start")

    started = wait_until(lambda: page.evaluate("() => window.__starts") >= 1, timeout=5)
    check("the Azure introduction started", started,
          f"{page.evaluate('() => window.__starts')} sources started")
    if started:
        page.wait_for_timeout(CLIP_MS + 100)
        page.evaluate(
            """() => {
              window.__ctxTime = 0;
              window.__ctxState = "suspended";
              window.__lastVoiceContext.dispatchEvent(new Event("statechange"));
              window.__ctxState = null;
            }"""
        )

    check("the finished Azure line advances without device replay",
          wait_until(lambda: running(page), timeout=5),
          page.evaluate("() => document.getElementById('tm-run').className"))
    check("the device voice was not used", spoken(page) == [], str(spoken(page)))
    check("the lost completion event was exercised",
          page.evaluate("() => window.__droppedVoiceEnds") == 1,
          str(page.evaluate("() => window.__droppedVoiceEnds")))
    traced = wait_until(
        lambda: any(point.get("stage") == "first_timer_dispatched" for point in diagnostics.points),
        timeout=5,
    )
    check("the installed run emitted through the first-timer dispatch", traced,
          str([point.get("stage") for point in diagnostics.points]))
    if traced:
        stages = [point.get("stage") for point in diagnostics.points]
        required = [
            "run_start",
            "intro_session_start",
            "chunk_start",
            "azure_started",
            "azure_complete",
            "chunk_advance",
            "intro_session_finish",
            "intro_callback",
            "chain_started",
            "first_timer_dispatched",
        ]
        check("the trace covers every handoff decision",
              all(stage in stages for stage in required), str(stages))
        check("one opaque trace id correlates every point",
              len({point.get("trace") for point in diagnostics.points}) == 1)
        check("sequence numbers recover order despite concurrent requests",
              sorted(point.get("seq") for point in diagnostics.points)
              == list(range(len(diagnostics.points))))
        check("no spoken text or timer label leaves the page",
              all("text" not in point and "label" not in point for point in diagnostics.points))
    page.evaluate("() => { window.__ctxTime = null; }")
    close(page)


def test_long_trace_reserves_final_handoff(browser, base_url: str) -> None:
    print("\n8. A long introduction cannot consume the diagnostic handoff reserve")
    voice = Voice()
    voice.audio = silence(100)
    config = Config()
    diagnostics = Diagnostics()
    intro = "Một. Hai. Ba. Bốn. Năm. Sáu. Bảy. Tám."
    page = open_page(browser, base_url, voice, config, intro=intro, diagnostics=diagnostics)
    page.click("#tm-start")
    page.wait_for_timeout(7000)

    traced = wait_until(
        lambda: any(point.get("stage") == "first_timer_dispatched" for point in diagnostics.points),
        timeout=15,
    )
    stages = [point.get("stage") for point in diagnostics.points]
    check("the trace reaches the first timer after exhausting ordinary slots", traced, str(stages))
    check("the bounded trace keeps all terminal decisions",
          all(stage in stages for stage in [
              "intro_session_finish", "intro_callback", "chain_started", "first_timer_dispatched",
          ]),
          str(stages[-8:]))
    check("the complete trace stays within its 48-point ceiling",
          len(diagnostics.points) <= 48, str(len(diagnostics.points)))
    close(page)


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
            test_installed_cache_cannot_serve_old_runtime(browser, args.base_url)
            test_playback_session_is_claimed(browser, args.base_url)
            test_healthy_context_still_uses_azure(browser, args.base_url)
            test_interrupted_context_falls_back(browser, args.base_url)
            test_returning_to_the_page_resumes_it(browser, args.base_url)
            test_interrupted_started_clip_falls_back_bounded(browser, args.base_url)
            test_finished_clip_with_stopped_clock_stays_azure(browser, args.base_url)
            test_long_trace_reserves_final_handoff(browser, args.base_url)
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
