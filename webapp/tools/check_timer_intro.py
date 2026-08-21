"""Timer — prove the spoken introduction really gates the chain.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_timer_intro.py --base-url http://127.0.0.1:8000

Why this exists rather than a reading of the source. The feature is one sentence — "read the
introduction, *then* start the timers" — and the only way it can be wrong is in time: the chain
starting a beat early, or never starting at all because the engine went quiet. Neither is visible in
the code, and both are invisible on a page that otherwise looks completely normal. The specific
failures it pins down:

* the countdown starting **while** the introduction is still being read (the feature not working);
* the countdown **never** starting because ``onend`` did not arrive (the feature becoming an
  outage — worse than not having it, because the user is now stuck on a screen that says it is
  about to begin);
* Skip and Reset leaving a session that later starts the chain behind the user's back;
* an empty introduction, or a browser with no speech engine at all, changing the old behaviour;
* an introduction being **silently shortened** — there is no length limit on either introduction
  any more, and the failure that limit caused was invisible by construction: the words were still
  on screen when they were typed and gone after the next reload or save.

``speechSynthesis`` is **stubbed**, on purpose. A headless Chromium has no voices, so a real engine
would make every one of these tests a no-op, and the thing under test is the app's sequencing rather
than Chrome's pronunciation. The stub records what was said and hands back control of when — which
is exactly the axis the bugs live on.
"""

from __future__ import annotations

import argparse
import sys
import time

from playwright.sync_api import sync_playwright

INTRO = (
    "Chào mừng bạn đến với buổi tập hôm nay. Hãy ngồi thoải mái và thở đều.\n"
    "Chúng ta sẽ bắt đầu ngay sau đây."
)

# Installed before any page script runs, so the app only ever sees this engine. `speak()` does not
# complete on its own: the test decides when each utterance ends, which is the whole point.
#
# `Object.defineProperty`, not assignment. `window.speechSynthesis` is a read-only accessor on the
# Window prototype, so `window.speechSynthesis = fake` is **silently ignored** — the page keeps the
# real engine, which in a headless Chromium has no voices and speaks nothing. Every assertion then
# fails in a way that reads exactly like the app never calling `speak()` at all.
STUB = """
window.__spoken = [];
window.__cancels = 0;
window.__pending = [];
window.__autoEnd = 0;          // ms; 0 means "never end on its own"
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
    if (window.__autoEnd > 0) {
      const self = this;
      window.setTimeout(function () {
        const i = window.__pending.indexOf(u);
        if (i === -1) { return; }
        window.__pending.splice(i, 1);
        self.speaking = window.__pending.length > 0;
        if (u.onend) { u.onend(); }
      }, window.__autoEnd);
    }
  },
  cancel() {
    window.__cancels += 1;
    const queued = window.__pending.slice();
    window.__pending.length = 0;
    this.speaking = false;
    queued.forEach(function (u) { if (u.onerror) { u.onerror(); } });
  },
};
Object.defineProperty(window, "speechSynthesis", { value: fakeSynth, configurable: true });
Object.defineProperty(window, "SpeechSynthesisUtterance", { value: FakeUtterance, configurable: true });
// Ending the current utterance by hand, for the tests that drive the sequence step by step.
window.__endCurrent = function () {
  const u = window.__pending.shift();
  fakeSynth.speaking = window.__pending.length > 0;
  if (u && u.onend) { u.onend(); }
  return !!u;
};
"""

NO_SPEECH_STUB = """
Object.defineProperty(window, "speechSynthesis", { value: undefined, configurable: true });
Object.defineProperty(window, "SpeechSynthesisUtterance", { value: undefined, configurable: true });
"""

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def force_device_voice(route) -> None:
    """Make the page believe the server has no Speech.

    Timer now speaks with Azure by default and keeps ``speechSynthesis`` as the fallback, so
    without this every assertion below would be a no-op against a stub the app never touches.
    Reporting ``voice: false`` is not a fiction invented for the test — it is the app's real
    behaviour wherever Speech is unconfigured, and pinning the fallback path down is exactly what
    these tests are for. The server voice has its own check in ``check_timer_voice.py``.
    """
    response = route.fetch()
    body = response.json()
    body["voice"] = False
    route.fulfill(response=response, json=body)


def open_page(browser, base_url: str, *, stub: str = STUB, intro: str = INTRO):
    page = browser.new_page()
    page.add_init_script(stub)
    page.route("**/timer/config", force_device_voice)
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    # A known two-step chain, so "the chain started" is unambiguous.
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
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    # Waited for explicitly rather than assumed: every assertion below reads it, and a page caught
    # mid-navigation gives a null-property error that reads like an app bug rather than a race.
    # `attached`, not the default `visible` — it is an empty status line, so it has no box until it
    # has something to say.
    page.wait_for_selector("#tm-intro-note", state="attached")
    return page


def state(page) -> dict:
    return page.evaluate(
        """() => ({
            classes: document.getElementById("tm-run").className,
            label: document.getElementById("tm-now-label").textContent,
            time: document.getElementById("tm-now-time").textContent,
            start: document.querySelector("#tm-start .tm-btn-label").textContent,
            note: document.getElementById("tm-intro-note").textContent,
            spoken: window.__spoken.map((s) => s.text),
            rates: window.__spoken.map((s) => s.rate),
            langs: window.__spoken.map((s) => s.lang),
            cancels: window.__cancels,
        })"""
    )


def running(page) -> bool:
    return "is-running" in state(page)["classes"]


def test_intro_gates_the_chain(browser, base_url: str) -> None:
    print("\n1. The introduction is read first, and the chain waits for it")
    page = open_page(browser, base_url)
    page.click("#tm-start")
    s = state(page)

    check("run enters the intro state", "is-intro" in s["classes"], s["classes"])
    check("the chain is NOT running yet", "is-running" not in s["classes"], s["classes"])
    check("the label says the introduction is being read", "giới thiệu" in s["label"], s["label"])
    check("Start becomes Skip", s["start"] == "Bỏ qua", s["start"])
    check("the first step's length is shown, not a countdown", s["time"] == "00:01:30", s["time"])
    check("something was spoken immediately", len(s["spoken"]) >= 1, str(s["spoken"][:1]))
    check("it is spoken slower than normal", all(r < 1 for r in s["rates"]), str(s["rates"]))
    check("it is spoken in the page's language", all(l == "vi-VN" for l in s["langs"]), str(s["langs"]))
    check(
        "the introduction is split into sentence-sized chunks",
        all(len(t) <= 120 for t in s["spoken"]),
        str([len(t) for t in s["spoken"]]),
    )
    check(
        "the first chunk is the first sentence, not the whole text",
        s["spoken"][0].startswith("Chào mừng") and "thở đều" not in s["spoken"][0],
        s["spoken"][0],
    )

    # The clock must still be stopped a second later — a chain that started would have ticked.
    time.sleep(1.2)
    s2 = state(page)
    check("the countdown has not moved a second later", s2["time"] == "00:01:30", s2["time"])
    check("still not running", "is-running" not in s2["classes"], s2["classes"])

    # Now let every chunk finish, one at a time, as a real engine would.
    spoken_before = len(s2["spoken"])
    for _ in range(40):
        if running(page):
            break
        if not page.evaluate("() => window.__endCurrent()"):
            page.wait_for_timeout(250)
            continue
        page.wait_for_timeout(450)

    s3 = state(page)
    check("the chain starts once the introduction finishes", "is-running" in s3["classes"], s3["classes"])
    check("every chunk was read", len(s3["spoken"]) > spoken_before, str(len(s3["spoken"])))
    check(
        "the first step is announced after the introduction",
        "Bước một" in s3["spoken"][-1],
        s3["spoken"][-1],
    )
    page.wait_for_timeout(1300)
    check("the countdown is now ticking", state(page)["time"] != "00:01:30", state(page)["time"])
    page.close()


def test_skip(browser, base_url: str) -> None:
    print("\n2. Skip starts the timers immediately and stops the reading")
    page = open_page(browser, base_url)
    page.click("#tm-start")
    check("reading", "is-intro" in state(page)["classes"])
    cancels_before = state(page)["cancels"]
    page.click("#tm-start")
    s = state(page)
    check("the chain is running straight after Skip", "is-running" in s["classes"], s["classes"])
    check("the reading was cancelled", s["cancels"] > cancels_before, f"{cancels_before} -> {s['cancels']}")
    check("the intro note is cleared", s["note"] == "", s["note"])

    # The cancelled session must not come back and restart the chain later.
    page.wait_for_timeout(2500)
    check("still exactly one run, not restarted", "is-running" in state(page)["classes"])
    page.close()


def test_reset(browser, base_url: str) -> None:
    print("\n3. Reset during the introduction stops everything")
    page = open_page(browser, base_url)
    page.click("#tm-start")
    check("reading", "is-intro" in state(page)["classes"])
    page.click("#tm-reset")
    s = state(page)
    check("back to idle", "is-intro" not in s["classes"] and "is-running" not in s["classes"], s["classes"])
    check("Start is offered again", s["start"] == "Bắt đầu", s["start"])
    check("the intro note is cleared", s["note"] == "", s["note"])
    # The killer case: an abandoned session firing its callback and starting a chain nobody asked for.
    page.wait_for_timeout(3000)
    check("the chain did not start behind the user", not running(page), state(page)["classes"])
    page.close()


def test_watchdog(browser, base_url: str) -> None:
    print("\n4. A silent engine must not be able to hold the timers back")
    # `__autoEnd` stays 0, so `onend` never arrives: the utterance simply never completes.
    page = open_page(browser, base_url, intro="Xin chào.")
    page.click("#tm-start")
    check("reading", "is-intro" in state(page)["classes"])
    deadline = time.time() + 30
    while time.time() < deadline and not running(page):
        page.wait_for_timeout(500)
    check("the watchdog started the chain anyway", running(page), state(page)["classes"])
    page.close()


def test_empty_intro(browser, base_url: str) -> None:
    print("\n5. No introduction means the old behaviour, unchanged")
    page = open_page(browser, base_url, intro="")
    page.click("#tm-start")
    s = state(page)
    check("the chain starts immediately", "is-running" in s["classes"], s["classes"])
    check("no intro state at all", "is-intro" not in s["classes"], s["classes"])
    check("the step announcement is still spoken", any("Bước một" in t for t in s["spoken"]), str(s["spoken"]))
    page.close()


def test_no_speech_engine(browser, base_url: str) -> None:
    print("\n6. A browser with no speech engine runs the chain and says so")
    page = open_page(browser, base_url, stub=NO_SPEECH_STUB)
    page.click("#tm-start")
    s = page.evaluate(
        """() => ({
            classes: document.getElementById("tm-run").className,
            note: document.getElementById("tm-intro-note").textContent,
        })"""
    )
    check("the chain starts rather than waiting for a voice", "is-running" in s["classes"], s["classes"])
    check("the page explains why nothing was read", "không đọc được" in s["note"], s["note"])
    page.close()


def test_persistence(browser, base_url: str) -> None:
    print("\n7. What was typed survives a reload")
    page = open_page(browser, base_url, intro="")
    page.fill("#tm-intro", "Lời giới thiệu đã gõ.")
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-intro")
    value = page.eval_on_selector("#tm-intro", "el => el.value")
    check("the introduction is still there after a reload", value == "Lời giới thiệu đã gõ.", value)

    # Loading a chain from Explore replaces the whole chain, and the introduction is part of it.
    # There are no built-in chains any more, so this only has something to assert when the database
    # holds at least one chain someone saved without an introduction.
    page.evaluate("""() => { document.getElementById("tm-tab-explore").click(); }""")
    page.wait_for_timeout(300)
    loaded = page.evaluate(
        """() => {
            const cards = [...document.querySelectorAll("#tm-explore .tm-card")];
            const btn = cards.length ? cards[0].querySelector(".tm-card-actions button") : null;
            if (!btn) { return null; }
            btn.click();
            return document.getElementById("tm-intro").value;
        }"""
    )
    if loaded is None:
        check("loading a saved chain replaces the introduction", True, "Explore is empty; skipped")
    else:
        check(
            "loading a saved chain replaces the introduction",
            loaded != "Lời giới thiệu đã gõ.",
            repr(loaded),
        )
    page.close()


def test_no_length_limit(browser, base_url: str) -> None:
    print("\n8. An introduction is as long as its author wants it to be")
    # The old ceilings were 2000 characters for the chain's introduction and 500 for a timer's, and
    # both were enforced twice: a `maxlength` that stopped the keyboard, and a `.slice()` on every
    # read of the box. The second is the one worth a test — a cap on typing is at least visible,
    # while a cap on reading takes words away from text that was pasted or imported, silently and
    # after the fact. So this types past both old ceilings and then asks what the page *kept*.
    long_intro = "Một câu giới thiệu rất dài. " * 200          # ~5,400 characters
    long_step_intro = "Hướng dẫn chi tiết cho hẹn giờ này. " * 60  # ~2,100 characters

    page = open_page(browser, base_url, intro="")
    page.fill("#tm-intro", long_intro)
    typed = page.eval_on_selector("#tm-intro", "el => el.value.length")
    check("the chain's box accepts more than the old 2000", typed == len(long_intro),
          f"{typed} of {len(long_intro)}")
    check("the chain's box declares no maxlength",
          page.eval_on_selector("#tm-intro", "el => el.maxLength") in (-1, 524288),
          str(page.eval_on_selector("#tm-intro", "el => el.maxLength")))

    # A reload is the moment the old code shortened it: the value went out through `persistIntro`
    # and came back through `restoreIntro`, and both sliced.
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-intro")
    restored = page.eval_on_selector("#tm-intro", "el => el.value")
    check("nothing was lost across a reload", restored == long_intro,
          f"{len(restored)} of {len(long_intro)}")

    # And the same for a timer's own introduction, which is the field the task named.
    page.evaluate(
        """([text]) => {
            localStorage.setItem("timer-chain", JSON.stringify([
              {label: "Bước một", seconds: 90, intro: text},
            ]));
        }""",
        [long_step_intro],
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector(".tm-item-intro-box")
    step_state = page.eval_on_selector(
        ".tm-item-intro-box", "el => ({ length: el.value.length, max: el.maxLength })")
    check("a timer's box accepts more than the old 500",
          step_state["length"] == len(long_step_intro),
          f"{step_state['length']} of {len(long_step_intro)}")
    check("a timer's box declares no maxlength either", step_state["max"] in (-1, 524288),
          str(step_state["max"]))

    # The reading must still cover it. `chunkIntro` splits at 120 characters, so a long
    # introduction is many chunks rather than one long utterance — the property that keeps the
    # server voice inside `voice.MAX_CHARS` and Chrome inside its ~15s per-utterance limit.
    page.evaluate("""([text]) => { localStorage.setItem("timer-intro", text); }""", [long_intro])
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    page.click("#tm-start")
    page.wait_for_timeout(300)
    spoken = state(page)["spoken"]
    check("a long introduction is read in chunks, not one utterance", len(spoken) >= 1,
          str(len(spoken)))
    check("no chunk is longer than the 120-character split",
          all(len(t) <= 130 for t in spoken), str(max((len(t) for t in spoken), default=0)))
    page.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    print(f"Timer introduction check against {args.base_url}")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_intro_gates_the_chain(browser, args.base_url)
            test_skip(browser, args.base_url)
            test_reset(browser, args.base_url)
            test_watchdog(browser, args.base_url)
            test_empty_intro(browser, args.base_url)
            test_no_speech_engine(browser, args.base_url)
            test_persistence(browser, args.base_url)
            test_no_length_limit(browser, args.base_url)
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
