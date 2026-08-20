"""Drive the real Timer page in headless Chrome and verify the closing words.

The feature is "when the whole chain has finished, say the lines the user chose, in the order they
arranged them, and remember that choice". Every part of that fails quietly:

* the **arrangement** not being the order it is said in — the one thing the controls promise;
* the choice **not surviving a reload**, which is what makes a preference worth setting at all;
* the closing line **not reaching the run head**, so the chain ends on the old one-word status;
* the closing line **not being spoken**, which nothing on screen would show;
* an **empty** choice being treated as "not chosen" and quietly restored to the default, which would
  make "say nothing at the end" impossible to express;
* the lines not following the **interface language**, which is the whole reason they are stored as
  ids rather than as sentences.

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
SEPARATOR = " · "
DONE_VI = "Đã xong toàn bộ chuỗi."
WELL_DONE_VI = "Bạn đã làm rất tốt."
SEE_YOU_VI = "Hẹn gặp lại buổi sau."
DONE_EN = "The whole chain is finished."
CUSTOM = "Cảm ơn bạn đã tập cùng tôi."

# Two short timers: the smallest chain that still has to *finish* rather than merely start, which is
# the only moment the closing words exist for.
SEED_CHAIN = [
    {"label": "Một", "seconds": 3, "sound": "none", "intro": ""},
    {"label": "Hai", "seconds": 2, "sound": "none", "intro": ""},
]

PRELUDE = """
(() => {
  // Seeded once, not on every navigation: the reload check has to find what the *page* wrote, and
  // re-seeding would overwrite it and call a working feature broken. `timer-closing` is
  // deliberately never seeded — the default arrangement is part of what is under test.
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
""" % json.dumps(json.dumps(SEED_CHAIN, ensure_ascii=False))

STATE_JS = """
(() => {
  const items = Array.prototype.map.call(
    document.querySelectorAll("#tm-closing-list .tm-closing-item"), (li) => ({
      text: li.querySelector(".tm-closing-text").textContent,
      upDisabled: li.querySelectorAll(".tm-closing-move")[0].disabled,
      downDisabled: li.querySelectorAll(".tm-closing-move")[1].disabled,
    }));
  return JSON.stringify({
    items: items,
    chips: Array.prototype.map.call(document.querySelectorAll(".tm-closing-chip"),
      (b) => b.textContent),
    heading: document.querySelector(".tm-closing-heading").textContent,
    preview: document.getElementById("tm-closing-preview").textContent,
    emptyHidden: document.getElementById("tm-closing-empty").hidden,
    note: document.getElementById("tm-closing-note").textContent,
    nowLabel: document.getElementById("tm-now-label").textContent,
    runClass: document.getElementById("tm-run").className,
    stored: window.localStorage.getItem("timer-closing"),
    spoken: window.__spoken,
    errors: window.__errors,
  });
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

    async def advance(self, seconds):
        await self.js(f"window.__offset += {int(seconds * 1000)}")
        await asyncio.sleep(0.6)

    async def settle_speech(self, timeout=6.0):
        """Wait until nothing new has been spoken for a beat.

        The chunked reader puts a real `INTRO_GAP_MS` between sentences, and the page's clock being
        frozen does not freeze `setTimeout` — so a fixed sleep either flakes or is far longer than it
        needs to be. This polls the stub instead: a closing line of three sentences is finished when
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


async def click_chip(cdp, label):
    await cdp.js(
        "Array.prototype.find.call(document.querySelectorAll('.tm-closing-chip'),"
        f" (b) => b.textContent === {json.dumps(label)}).click()")
    await asyncio.sleep(0.2)


async def run(cdp):
    print(f"\n1. {PAGE} opens with a closing line already in place")
    state = await cdp.state()
    check("no page errors", state["errors"] == [], str(state["errors"]))
    check("the section is there and named", state["heading"] == "Lời kết thúc", state["heading"])
    texts = [item["text"] for item in state["items"]]
    # The ask was to *add* a line to the one the app already ended on, so the default is two.
    check("two lines by default", texts == [DONE_VI, WELL_DONE_VI], json.dumps(texts, ensure_ascii=False))
    check("several more are offered", len(state["chips"]) == 6, str(len(state["chips"])))
    check("including the farewell", SEE_YOU_VI in state["chips"], json.dumps(state["chips"], ensure_ascii=False))
    check("the preview reads the whole line",
          DONE_VI in state["preview"] and WELL_DONE_VI in state["preview"], state["preview"])
    check("the first line cannot move up", state["items"][0]["upDisabled"] is True)
    check("and the last cannot move down", state["items"][-1]["downDisabled"] is True)
    check("the empty note is hidden", state["emptyHidden"] is True)

    print("\n2. Choosing adds a line, and it is remembered without pressing anything")
    await click_chip(cdp, SEE_YOU_VI)
    state = await cdp.state()
    texts = [item["text"] for item in state["items"]]
    check("three lines now", texts == [DONE_VI, WELL_DONE_VI, SEE_YOU_VI],
          json.dumps(texts, ensure_ascii=False))
    check("the choice reached localStorage", "seeYou" in (state["stored"] or ""),
          (state["stored"] or "")[:160])

    print("\n3. Typing your own line adds it too")
    await cdp.js(f"(() => {{ const el = document.getElementById('tm-closing-text');"
                 f" el.value = {json.dumps(CUSTOM)};"
                 f" document.getElementById('tm-closing-add-custom').click(); }})()")
    await asyncio.sleep(0.2)
    state = await cdp.state()
    texts = [item["text"] for item in state["items"]]
    check("your own words are on the end", texts[-1] == CUSTOM, json.dumps(texts, ensure_ascii=False))
    check("and the box is cleared for the next one",
          await cdp.js("document.getElementById('tm-closing-text').value") == "")
    check("stored with its text", '"custom"' in (state["stored"] or "") and "Cảm ơn" in (state["stored"] or ""),
          (state["stored"] or "")[:200])

    print("\n4. An empty line is refused rather than added as a blank")
    await cdp.js("document.getElementById('tm-closing-add-custom').click()")
    await asyncio.sleep(0.2)
    state = await cdp.state()
    check("still four lines", len(state["items"]) == 4, str(len(state["items"])))
    check("and it says why", "Hãy nhập" in state["note"], state["note"])

    print("\n5. Arranging really is the order")
    # Move the farewell from third to second: the arrows are what "sắp đặt" means in the UI.
    await cdp.js("document.querySelectorAll('#tm-closing-list .tm-closing-item')[2]"
                 ".querySelectorAll('.tm-closing-move')[0].click()")
    await asyncio.sleep(0.2)
    state = await cdp.state()
    texts = [item["text"] for item in state["items"]]
    check("the line moved earlier", texts == [DONE_VI, SEE_YOU_VI, WELL_DONE_VI, CUSTOM],
          json.dumps(texts, ensure_ascii=False))
    check("the preview follows the new order",
          state["preview"].index(SEE_YOU_VI) < state["preview"].index(WELL_DONE_VI), state["preview"])

    print("\n6. Removing takes one out")
    await cdp.js("document.querySelectorAll('#tm-closing-list .tm-closing-item')[3]"
                 ".querySelector('.tm-closing-remove').click()")
    await asyncio.sleep(0.2)
    state = await cdp.state()
    texts = [item["text"] for item in state["items"]]
    check("three left, in the arranged order", texts == [DONE_VI, SEE_YOU_VI, WELL_DONE_VI],
          json.dumps(texts, ensure_ascii=False))

    print("\n7. The arrangement survives a reload")
    await cdp.call("Page.navigate", {"url": PAGE})
    await asyncio.sleep(2.5)
    state = await cdp.state()
    texts = [item["text"] for item in state["items"]]
    check("restored exactly as it was", texts == [DONE_VI, SEE_YOU_VI, WELL_DONE_VI],
          json.dumps(texts, ensure_ascii=False))
    check("no page errors", state["errors"] == [], str(state["errors"]))

    print("\n8. When the whole chain ends, the line is shown and spoken")
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.6)
    await cdp.advance(6)
    await cdp.settle_speech()
    state = await cdp.state()
    check("the run is finished", "is-done" in state["runClass"], state["runClass"])
    check("the run head shows the arranged line",
          state["nowLabel"] == SEPARATOR.join([DONE_VI, SEE_YOU_VI, WELL_DONE_VI]), state["nowLabel"])
    said = " ".join(item["text"] for item in state["spoken"])
    check("every chosen line was spoken",
          all(part in said for part in (DONE_VI, SEE_YOU_VI, WELL_DONE_VI)), said[-160:])
    check("in the arranged order",
          said.find(SEE_YOU_VI) != -1 and said.find(SEE_YOU_VI) < said.find(WELL_DONE_VI), said[-160:])
    check("and read at the slower, listened-to pace",
          state["spoken"][-1]["rate"] == INTRO_RATE, str(state["spoken"][-1]["rate"]))
    check("with no middle dot to read out loud", "·" not in said, said[-80:])

    print("\n9. The lines follow the interface language")
    await cdp.js("document.querySelector('.tm-lang-btn[data-lang=\"en\"]').click()")
    await asyncio.sleep(0.3)
    state = await cdp.state()
    texts = [item["text"] for item in state["items"]]
    check("the chosen lines are now English", texts[0] == DONE_EN, json.dumps(texts, ensure_ascii=False))
    check("and so is the finished run head", DONE_EN in state["nowLabel"], state["nowLabel"])
    check("the section is renamed too", state["heading"] == "Closing words", state["heading"])
    await cdp.js("document.querySelector('.tm-lang-btn[data-lang=\"vi\"]').click()")
    await asyncio.sleep(0.3)

    print("\n10. Choosing nothing means nothing is said — and stays chosen")
    for _ in range(3):
        await cdp.js("document.querySelector('#tm-closing-list .tm-closing-remove').click()")
        await asyncio.sleep(0.15)
    state = await cdp.state()
    check("no lines left", state["items"] == [], json.dumps(state["items"], ensure_ascii=False))
    check("it says so", state["emptyHidden"] is False)
    check("an empty choice is stored as empty", (state["stored"] or "").strip() == "[]", state["stored"])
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

    print("\n11. And the empty choice survives a reload rather than reverting")
    await cdp.call("Page.navigate", {"url": PAGE})
    await asyncio.sleep(2.5)
    state = await cdp.state()
    check("still nothing chosen", state["items"] == [], json.dumps(state["items"], ensure_ascii=False))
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
