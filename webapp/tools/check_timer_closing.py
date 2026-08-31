"""Drive the real Timer page in headless Chrome and verify the closing words.

The feature is "when the whole chain has finished, say what is in the box, and remember it". It used
to be a chooser — a row of ready-made lines, an arranged list, arrows, a remove button, a preview —
and is now **one text box**, the same shape as a timer's own "lời hướng dẫn". That change is what
this check is mostly about, because every part of it fails quietly:

* the section still carrying **any** of the old controls, which is the whole of what was asked;
* what is typed **not surviving a reload**, which is what makes a box worth typing in;
* the line **not reaching the run head**, so the chain ends on the old one-word status;
* the line **not being spoken**, which nothing on screen would show;
* an **empty** box being treated as "not set" and quietly restored to the default, which would make
  "say nothing at the end" impossible to express;
* the untouched default **not following the interface language** — it is wording the app wrote, so it
  must, while anything typed is the user's and must not be rewritten under them;
* a chain or a browser copy written by the **old** page losing its ending, which is the one
  compatibility hazard in swapping the chooser for a box.

So the page is driven in a real browser, the same way ``check_timer_bell.py`` does it: over the
DevTools protocol with ``websockets``, which is already a dependency of the web app, with the clock
frozen and moved forward by the test so the round trips between steps cannot make a correct run look
late.

Usage — with the app already serving (``python app.py``):

    python tools\\check_timer_closing.py                 # http://localhost:8000/timer
    python tools\\check_timer_closing.py http://localhost:9017/timer
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

import websockets

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
DEBUG_PORT = int(os.environ.get("TIMER_CLOSING_PORT", "9335"))
PAGE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get(
    "TIMER_BASE_URL", "http://localhost:8000/timer")

# Mirrors `static/js/timer.js`. If either moves there, this is where it is meant to be noticed.
INTRO_RATE = 0.78
# Stored lines are joined into the box with a plain space — each is already a whole sentence, and
# some engines read the middle dot the page used to show out loud as a word.
SEPARATOR = " "
DONE_VI = "Đã xong toàn bộ chuỗi."
WELL_DONE_VI = "Bạn đã làm rất tốt."
SEE_YOU_VI = "Hẹn gặp lại buổi sau."
DONE_EN = "The whole chain is finished."
WELL_DONE_EN = "Well done."
DEFAULT_VI = DONE_VI + SEPARATOR + WELL_DONE_VI
DEFAULT_EN = DONE_EN + SEPARATOR + WELL_DONE_EN
TYPED = "Cảm ơn bạn đã tập cùng tôi. Hẹn gặp lại."
TYPED_EN = "Thank you for practicing with me. See you again."
# What a browser copy written by the *old* page looks like: chosen ids, arranged, with one line of
# the user's own words on the end.
LEGACY = [{"id": "done"}, {"id": "seeYou"}, {"id": "custom", "text": "Cảm ơn bạn."}]
LEGACY_TEXT = SEPARATOR.join([DONE_VI, SEE_YOU_VI, "Cảm ơn bạn."])

# Two short timers: the smallest chain that still has to *finish* rather than merely start, which is
# the only moment the closing words exist for.
SEED_CHAIN = [
    {"label": "Một", "seconds": 3, "sound": "none", "intro": ""},
    {"label": "Hai", "seconds": 2, "sound": "none", "intro": ""},
]

PRELUDE = """
(() => {
  // Seeded once, not on every navigation: the reload checks have to find what the *page* wrote, and
  // re-seeding would overwrite it and call a working feature broken. `timer-closing` is
  // deliberately never seeded here — the default is part of what is under test.
  if (!window.localStorage.getItem("tm-closing-seeded")) {
    window.localStorage.setItem("tm-closing-seeded", "1");
    window.localStorage.setItem("timer-lang", "vi");
    window.localStorage.setItem("timer-chain", %s);
    window.localStorage.setItem("timer-intro", "");
    window.localStorage.removeItem("timer-closing");
  }

  window.__offset = 0;
  const frozen = Date.now();
  Date.now = () => frozen + window.__offset;

  // Report Speech as unconfigured so the device-voice path — the one this stub can observe — is the
  // one taken. That is not a fiction: it is exactly what the app does wherever Speech is unset.
  const realFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    const url = (typeof input === "string") ? input : (input && input.url) || "";
    if (url.indexOf("/timer/api/translate") !== -1) {
      const body = JSON.parse((init && init.body) || "{}");
      const text = body.text === %s ? %s : body.text;
      return Promise.resolve(new Response(JSON.stringify({ text: text }),
        { status: 200, headers: { "Content-Type": "application/json" } }));
    }
    if (url.indexOf("/timer/config") === -1) {
      return realFetch(input, init);
    }
    return realFetch(input, init).then((res) => res.json()).then((body) => {
      body.voice = false;
      return new Response(JSON.stringify(body),
                          { status: 200, headers: { "Content-Type": "application/json" } });
    });
  };

  window.__spoken = [];
  // `speechSynthesis` is a read-only accessor on window, so a plain assignment is silently ignored
  // and the test would measure the real engine instead of the page.
  Object.defineProperty(window, "SpeechSynthesisUtterance", {
    configurable: true,
    writable: true,
    value: function (text) {
      this.text = text; this.rate = 1; this.pitch = 1; this.lang = ""; this.voice = null;
    },
  });
  Object.defineProperty(window, "speechSynthesis", {
    configurable: true,
    value: {
      speaking: false,
      pending: false,
      getVoices() {
        return [{ name: "Microsoft An Vietnamese", lang: "vi-VN", localService: true },
                { name: "Google US English", lang: "en-US", localService: false }];
      },
      speak(u) {
        window.__spoken.push({ text: u.text, rate: u.rate, lang: u.lang });
        // An engine that speaks instantly: `onend` is what drives the chunk sequence, so a stub
        // that never fired it would measure the watchdogs rather than the app.
        window.setTimeout(function () {
          if (typeof u.onend === "function") {
            try { u.onend(); } catch (_e) { /* ignore */ }
          }
        }, 10);
      },
      cancel() {},
      addEventListener() {},
    },
  });

  window.__errors = [];
  window.addEventListener("error", (e) => window.__errors.push(String(e.message)));
})();
""" % (
    json.dumps(json.dumps(SEED_CHAIN, ensure_ascii=False)),
    json.dumps(TYPED, ensure_ascii=False),
    json.dumps(TYPED_EN, ensure_ascii=False),
)

STATE_JS = """
(() => {
  const box = document.getElementById("tm-closing-text");
  const section = document.querySelector(".tm-closing");
  return JSON.stringify({
    tag: box ? box.tagName : null,
    value: box ? box.value : null,
    maxLength: box ? box.maxLength : null,
    placeholder: box ? box.placeholder : null,
    // Everything the chooser used to be. All of it must be gone, not merely hidden — so this counts
    // every control in the section and expects to find the one box.
    controls: section ? section.querySelectorAll("button, input, textarea, ol, ul").length : -1,
    chips: document.querySelectorAll(".tm-closing-chip").length,
    list: !!document.getElementById("tm-closing-list"),
    addCustom: !!document.getElementById("tm-closing-add-custom"),
    preview: !!document.getElementById("tm-closing-preview"),
    heading: document.querySelector(".tm-closing-heading").textContent,
    nowLabel: document.getElementById("tm-now-label").textContent,
    runClass: document.getElementById("tm-run").className,
    stored: window.localStorage.getItem("timer-closing"),
    spoken: window.__spoken,
    errors: window.__errors,
  });
})()
"""

TYPE_JS = """
(() => {
  const box = document.getElementById("tm-closing-text");
  box.value = %s;
  // The page saves on `input`, which is what a keystroke fires — setting `.value` alone does not.
  box.dispatchEvent(new Event("input", { bubbles: true }));
})()
"""


class CDP:
    """The three DevTools calls this needs, and nothing else."""

    def __init__(self, ws):
        self.ws = ws
        self.next_id = 0

    async def call(self, method, params=None):
        self.next_id += 1
        mid = self.next_id
        await self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            message = json.loads(await asyncio.wait_for(self.ws.recv(), timeout=30))
            if message.get("id") == mid:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})

    async def js(self, expression):
        result = await self.call("Runtime.evaluate", {
            "expression": expression, "returnByValue": True, "awaitPromise": True,
        })
        if "exceptionDetails" in result:
            raise RuntimeError(f"page exception: {result['exceptionDetails']}")
        return result["result"].get("value")

    async def state(self):
        return json.loads(await self.js(STATE_JS))

    async def type_closing(self, text):
        await self.js(TYPE_JS % json.dumps(text))
        await asyncio.sleep(0.2)

    async def reload(self):
        await self.call("Page.navigate", {"url": PAGE})
        await asyncio.sleep(2.5)

    async def advance(self, seconds):
        await self.js(f"window.__offset += {int(seconds * 1000)}")
        await asyncio.sleep(0.6)

    async def settle_speech(self, timeout=6.0):
        """Wait until nothing new has been spoken for a beat.

        The chunked reader puts a real `INTRO_GAP_MS` between sentences, and the page's clock being
        frozen does not freeze `setTimeout` — so a fixed sleep either flakes or is far longer than it
        needs to be. This polls the stub instead: a closing line of two sentences is finished when
        the count stops moving.
        """
        deadline = asyncio.get_event_loop().time() + timeout
        last = -1
        while asyncio.get_event_loop().time() < deadline:
            count = await self.js("window.__spoken.length")
            if count == last:
                return
            last = count
            await asyncio.sleep(0.5)


FAILURES: list[str] = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'}  {label}" + (f"   [{detail}]" if detail else ""))
    if not condition:
        FAILURES.append(label)


def find_browser() -> str:
    for path in CHROME_CANDIDATES:
        if os.path.exists(path):
            return path
    raise SystemExit("No Chrome or Edge found; this check needs one of them.")


async def run(cdp):
    print(f"\n1. {PAGE} offers one box and nothing else")
    state = await cdp.state()
    check("no page errors", state["errors"] == [], str(state["errors"]))
    check("the section is there and named", state["heading"] == "Lời kết thúc", state["heading"])
    check("it is a textarea, like a timer's own guidance box", state["tag"] == "TEXTAREA",
          str(state["tag"]))
    check("the section holds exactly one control", state["controls"] == 1, str(state["controls"]))
    check("the chooser's chips are gone", state["chips"] == 0, str(state["chips"]))
    check("and its arranged list", not state["list"])
    check("and its add button", not state["addCustom"])
    check("and its preview line", not state["preview"])
    # One box holds the whole ending now, so it takes a timer introduction's length rather than the
    # single sentence a chosen line used to be.
    check("it holds a whole ending, not one sentence", state["maxLength"] == 500,
          str(state["maxLength"]))
    check("it has something to suggest when empty", bool(state["placeholder"]), state["placeholder"])

    print("\n2. It opens with wording already in it, and that wording is not frozen")
    check("the box says what the app has always said at the end", state["value"] == DEFAULT_VI,
          json.dumps(state["value"], ensure_ascii=False))
    # Nothing of the user's has been typed, so nothing may be stored: storing our own default would
    # freeze it into whichever language happened to be on screen.
    check("nothing is stored until it is edited", state["stored"] in (None, ""), str(state["stored"]))

    print("\n3. The untouched default follows the interface language")
    await cdp.js("document.querySelector('.tm-lang-btn[data-lang=\"en\"]').click()")
    await asyncio.sleep(0.3)
    state = await cdp.state()
    check("the box is now English", state["value"] == DEFAULT_EN,
          json.dumps(state["value"], ensure_ascii=False))
    check("the section is renamed too", state["heading"] == "Closing words", state["heading"])
    await cdp.js("document.querySelector('.tm-lang-btn[data-lang=\"vi\"]').click()")
    await asyncio.sleep(0.3)
    state = await cdp.state()
    check("and back", state["value"] == DEFAULT_VI, json.dumps(state["value"], ensure_ascii=False))

    print("\n4. Typing is kept without pressing anything")
    await cdp.type_closing(TYPED)
    state = await cdp.state()
    check("what was typed reached localStorage", TYPED in (state["stored"] or ""),
          (state["stored"] or "")[:200])
    check("stored as one line of the user's own words",
          json.loads(state["stored"]) == [{
              "id": "custom",
              "text": TYPED,
              "translations": {"vi": TYPED},
          }],
          (state["stored"] or "")[:200])

    print("\n5. Once typed, the language buttons translate it and retain both versions")
    await cdp.js("document.querySelector('.tm-lang-btn[data-lang=\"en\"]').click()")
    await asyncio.sleep(0.6)
    state = await cdp.state()
    check("the user's words are translated", state["value"] == TYPED_EN,
          json.dumps(state["value"], ensure_ascii=False))
    stored = json.loads(state["stored"])
    check("both languages are cached",
          stored[0].get("translations") == {"vi": TYPED, "en": TYPED_EN},
          json.dumps(stored, ensure_ascii=False))
    await cdp.js("document.querySelector('.tm-lang-btn[data-lang=\"vi\"]').click()")
    await asyncio.sleep(0.3)

    print("\n6. It survives a reload")
    await cdp.reload()
    state = await cdp.state()
    check("restored exactly as it was", state["value"] == TYPED,
          json.dumps(state["value"], ensure_ascii=False))
    check("no page errors", state["errors"] == [], str(state["errors"]))

    print("\n7. When the whole chain ends, the line is shown and spoken")
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.6)
    await cdp.advance(6)
    await cdp.settle_speech()
    state = await cdp.state()
    check("the run is finished", "is-done" in state["runClass"], state["runClass"])
    check("the run head shows the line", state["nowLabel"] == TYPED, state["nowLabel"])
    said = " ".join(item["text"] for item in state["spoken"])
    check("and it was spoken", "Cảm ơn bạn đã tập cùng tôi" in said, said[-160:])
    check("read at the slower, listened-to pace", state["spoken"][-1]["rate"] == INTRO_RATE,
          str(state["spoken"][-1]["rate"]))
    check("with no middle dot to read out loud", "·" not in said, said[-80:])

    print("\n8. Editing while a finished run is on screen is visible at once")
    await cdp.type_closing("Xong rồi nhé.")
    state = await cdp.state()
    check("the run head follows the box", state["nowLabel"] == "Xong rồi nhé.", state["nowLabel"])

    print("\n9. An empty box means nothing is said — and stays empty")
    await cdp.type_closing("")
    state = await cdp.state()
    check("an empty box is stored as empty", (state["stored"] or "").strip() == "[]",
          str(state["stored"]))
    # The run head still has to be labelled, so it falls back to the old status — nothing is *said*,
    # which is the choice that was made.
    check("the run head falls back to the plain status",
          state["nowLabel"] == "Đã xong toàn bộ chuỗi", state["nowLabel"])

    await cdp.js("window.__spoken.length = 0")
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.6)
    await cdp.advance(6)
    await cdp.settle_speech()
    state = await cdp.state()
    check("the chain still finishes", "is-done" in state["runClass"], state["runClass"])
    check("and nothing was said at the end",
          not any("xong" in item["text"] for item in state["spoken"]),
          json.dumps([i["text"] for i in state["spoken"]], ensure_ascii=False))

    print("\n10. And the empty box survives a reload rather than reverting to the default")
    await cdp.reload()
    state = await cdp.state()
    check("still empty", state["value"] == "", json.dumps(state["value"], ensure_ascii=False))
    check("no page errors", state["errors"] == [], str(state["errors"]))

    print("\n11. An ending arranged by the old page is carried into the box, not lost")
    # Exactly what the previous version wrote to localStorage — and the same shape the server still
    # stores for every chain saved before this change.
    await cdp.js("window.localStorage.setItem('timer-closing', "
                 f"{json.dumps(json.dumps(LEGACY, ensure_ascii=False))})")
    await cdp.reload()
    state = await cdp.state()
    check("the chosen lines are now one sentence in the box", state["value"] == LEGACY_TEXT,
          json.dumps(state["value"], ensure_ascii=False))
    check("in the order they were arranged in",
          state["value"].index(SEE_YOU_VI) > state["value"].index(DONE_VI), state["value"])
    check("including the words that were typed", "Cảm ơn bạn." in state["value"], state["value"])
    check("no page errors", state["errors"] == [], str(state["errors"]))


async def main() -> int:
    profile = tempfile.mkdtemp(prefix="tm-closing-")
    browser = subprocess.Popen([
        find_browser(), "--headless=new", f"--remote-debugging-port={DEBUG_PORT}",
        f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
        "--disable-gpu", "--mute-audio", "--autoplay-policy=no-user-gesture-required",
        "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        target = None
        for _ in range(60):
            try:
                request = urllib.request.Request(
                    f"http://127.0.0.1:{DEBUG_PORT}/json/new?about:blank", method="PUT")
                target = json.loads(urllib.request.urlopen(request, timeout=5).read())
                break
            except Exception:
                await asyncio.sleep(0.5)
        if not target:
            raise SystemExit("the browser never came up on its debugging port")

        async with websockets.connect(target["webSocketDebuggerUrl"], max_size=None) as ws:
            cdp = CDP(ws)
            await cdp.call("Page.enable")
            await cdp.call("Runtime.enable")
            await cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source": PRELUDE})
            await cdp.call("Page.navigate", {"url": PAGE})
            await asyncio.sleep(2.5)
            await run(cdp)
    finally:
        browser.terminate()
        try:
            browser.wait(timeout=15)
        except Exception:
            browser.kill()
        shutil.rmtree(profile, ignore_errors=True)

    print("\n" + ("ALL CHECKS PASSED" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    # The output is Vietnamese, and a Windows console defaults to cp1252 — which raises rather than
    # mangling, so an encoding slip would abort the run at the first PASS line rather than showing a
    # result. Reconfiguring the stream is what actually works: `PYTHONIOENCODING` is read at
    # interpreter start, so setting it from inside the process is too late to have any effect.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    sys.exit(asyncio.run(main()))
