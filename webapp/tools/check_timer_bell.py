"""Drive the real Timer page in headless Chrome and verify the spoken introduction and the bell.

Two behaviours here cannot be checked by reading the code, and both are the kind that fail quietly:

* every timer's **introduction** is read aloud when it starts, *after* the announcement and at a
  slower rate — a broken queue leaves the announcement working and silently drops the guidance;
* every timer is closed by a **ten-second temple bell**, and the next timer only starts once it has
  rung out — a regression here shows up as a chain that is simply a bit quicker than it should be.

So the page is driven in a real browser. Chrome is spoken to straight over the DevTools protocol
because this machine's npm registry needs credentials, which puts jsdom and Playwright out of
reach; `websockets` is already a dependency of the web app.

Time is *frozen* and moved forward by the test rather than offset from the real clock: the round
trips between steps are worth a second or two, and adding them to the deadline the page is counting
to would make a correct bell look short. The page's own 200 ms repaint interval still runs on real
time, so it is the repaint that walks the chain — exactly as on a phone coming out of a pocket.

Usage — with the app already serving (``python app.py``):

    python tools\\check_timer_bell.py                 # http://localhost:8000/timer
    python tools\\check_timer_bell.py http://localhost:9017/timer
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
DEBUG_PORT = int(os.environ.get("TIMER_CHECK_PORT", "9333"))
PAGE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get(
    "TIMER_BASE_URL", "http://localhost:8000/timer")

# The bell, and the rate an introduction is read at. Both mirror `static/js/timer.js`; if either
# constant moves there, this test is where the change is meant to be noticed.
BELL_SECONDS = 10
INTRO_RATE = 0.78
STEP_INTRO_MAX = 500

# Two timers, the first with an introduction and the second without, so both paths are covered.
SEED_CHAIN = [
    {"label": "Ngồi thiền", "seconds": 5, "intro": "Hít vào thật sâu, thở ra thật chậm."},
    {"label": "Thư giãn", "seconds": 3, "intro": ""},
]

PRELUDE = """
(() => {
  // Seed once, not on every navigation: the reload check has to find what the *page* wrote, and
  // re-seeding here would overwrite it and call a working feature broken.
  if (!window.localStorage.getItem("tm-check-seeded")) {
    window.localStorage.setItem("tm-check-seeded", "1");
    window.localStorage.setItem("timer-lang", "vi");
    window.localStorage.setItem("timer-chain", %s);
    // No chain-level introduction for the first sections: they are about the per-timer one, and a
    // leftover value would put every Start behind a reading.
    window.localStorage.setItem("timer-intro", "");
  }

  window.__offset = 0;
  const frozen = Date.now();
  Date.now = () => frozen + window.__offset;

  window.__spoken = [];
  window.__cancels = 0;
  // `speechSynthesis` is a read-only accessor on window, so a plain assignment is silently ignored
  // and the test would end up measuring the real engine instead of the page.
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
        return [
          { name: "Microsoft An Vietnamese", lang: "vi-VN", localService: true },
          { name: "Microsoft HoaiMy Online (Natural) - Vietnamese", lang: "vi-VN",
            localService: false },
          { name: "Google US English", lang: "en-US", localService: false },
        ];
      },
      speak(u) {
        window.__spoken.push({ text: u.text, rate: u.rate, lang: u.lang,
                               voice: u.voice ? u.voice.name : null });
        // Emulate an engine that speaks instantly. `onend` is what drives the chunk sequence, so a
        // stub that never fired it would leave every reading to its watchdogs and measure those
        // instead of the app.
        window.setTimeout(function () {
          if (typeof u.onend === "function") {
            try { u.onend(); } catch (_e) { /* ignore */ }
          }
        }, 10);
      },
      cancel() { window.__cancels += 1; },
      addEventListener() {},
    },
  });

  // The real Web Audio graph is used, only counted: the bell is judged by what it builds.
  window.__audio = { contexts: 0, oscillators: 0, buffers: 0, stops: 0 };
  const Ctx = window.AudioContext || window.webkitAudioContext;
  window.AudioContext = function () {
    const ctx = new Ctx();
    window.__audio.contexts += 1;
    const osc = ctx.createOscillator.bind(ctx);
    ctx.createOscillator = function () {
      window.__audio.oscillators += 1;
      const node = osc();
      const stop = node.stop.bind(node);
      node.stop = function (when) { window.__audio.stops += 1; return stop(when); };
      return node;
    };
    const buf = ctx.createBufferSource.bind(ctx);
    ctx.createBufferSource = function () { window.__audio.buffers += 1; return buf(); };
    return ctx;
  };
  window.webkitAudioContext = window.AudioContext;

  window.__errors = [];
  window.addEventListener("error", (e) => window.__errors.push(String(e.message)));
})();
""" % json.dumps(json.dumps(SEED_CHAIN, ensure_ascii=False))

STATE_JS = """
(() => {
  const item = (i) => document.querySelectorAll("#tm-list .tm-item")[i];
  const cls = (i) => item(i) ? item(i).className : null;
  return JSON.stringify({
    nowLabel: document.getElementById("tm-now-label").textContent,
    nowTime: document.getElementById("tm-now-time").textContent,
    startLabel: document.querySelector("#tm-start .tm-btn-label").textContent,
    total: document.getElementById("tm-total").textContent,
    runClass: document.getElementById("tm-run").className,
    item0: cls(0),
    item1: cls(1),
    intros: Array.prototype.map.call(document.querySelectorAll(".tm-item-intro-box"),
      (b) => ({ value: b.value, placeholder: b.placeholder, maxLength: b.maxLength })),
    introLabels: Array.prototype.map.call(document.querySelectorAll(".tm-item-intro-label"),
      (s) => s.textContent),
    spoken: window.__spoken,
    audio: window.__audio,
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
        """Move the page's clock forward, then let its own repaint interval walk the chain."""
        await self.js(f"window.__offset += {int(seconds * 1000)}")
        await asyncio.sleep(0.45)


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
    print(f"\n1. {PAGE} loads and every timer carries an introduction field")
    state = await cdp.state()
    check("no page errors", state["errors"] == [], str(state["errors"]))
    check("two introduction boxes", len(state["intros"]) == 2, str(len(state["intros"])))
    check("the seeded introduction is shown",
          state["intros"][0]["value"] == SEED_CHAIN[0]["intro"], state["intros"][0]["value"])
    check("the field is capped at 500", state["intros"][0]["maxLength"] == STEP_INTRO_MAX,
          str(state["intros"][0]["maxLength"]))
    check("it is labelled in Vietnamese", state["introLabels"][0] == "Giới thiệu hẹn giờ này",
          state["introLabels"][0])
    check("the placeholder says it is read slowly",
          "đọc chậm" in state["intros"][0]["placeholder"], state["intros"][0]["placeholder"])
    check("the total names both the timers and the bells",
          "00:00:08" in state["total"] and "00:00:28" in state["total"], state["total"])

    print("\n2. Start speaks the announcement, then the introduction slowly")
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.9)
    state = await cdp.state()
    spoken = state["spoken"]
    check("two utterances queued", len(spoken) == 2, json.dumps(spoken, ensure_ascii=False))
    if len(spoken) < 2:
        return
    check("the announcement is at normal speed",
          spoken[0]["rate"] == 1 and "bắt đầu" in spoken[0]["text"], spoken[0]["text"])
    check("the introduction is the user's own text",
          spoken[1]["text"] == SEED_CHAIN[0]["intro"], spoken[1]["text"])
    check("and it is read slowly", spoken[1]["rate"] == INTRO_RATE, str(spoken[1]["rate"]))
    check("a natural voice was chosen",
          spoken[1]["voice"] == "Microsoft HoaiMy Online (Natural) - Vietnamese",
          str(spoken[1]["voice"]))
    check("spoken in the interface language", spoken[0]["lang"] == "vi-VN", spoken[0]["lang"])
    check("the first timer is running", "Bước 1/2" in state["nowLabel"], state["nowLabel"])

    print("\n3. The timer ends into a ten-second closing bell")
    before = state["audio"]["oscillators"]
    await cdp.advance(5)
    state = await cdp.state()
    check("the run head says it is the closing bell",
          "Chuông kết thúc" in state["nowLabel"], state["nowLabel"])
    check("it counts ten seconds down", state["nowTime"] in ("00:00:10", "00:00:09"),
          state["nowTime"])
    check("the bell phase is marked on the run head", "is-bell" in state["runClass"],
          state["runClass"])
    check("a bell was struck, not a beep", state["audio"]["oscillators"] - before == 14,
          str(state["audio"]["oscillators"] - before))
    check("with a strike transient", state["audio"]["buffers"] >= 1,
          str(state["audio"]["buffers"]))
    check("the finished timer reads as done", "is-done" in (state["item0"] or ""), state["item0"])
    check("nothing is current during the bell",
          "is-current" not in (state["item0"] or "") and "is-current" not in (state["item1"] or ""),
          f'{state["item0"]} | {state["item1"]}')
    check("the introduction was cut off with the timer", state["spoken"] == spoken,
          "no new utterance during the bell")

    print("\n4. The next timer starts only after the bell has rung out")
    await cdp.advance(BELL_SECONDS - 1)
    state = await cdp.state()
    check("still ringing a second before the end", "Chuông kết thúc" in state["nowLabel"],
          state["nowLabel"])
    check("and the next timer has not started", len(state["spoken"]) == 2,
          str(len(state["spoken"])))
    await cdp.advance(1.5)
    state = await cdp.state()
    check("then the second timer starts", "Bước 2/2" in state["nowLabel"], state["nowLabel"])
    check("it is announced", len(state["spoken"]) == 3, str(len(state["spoken"])))
    check("with no introduction of its own",
          state["spoken"][2]["rate"] == 1 and "Thư giãn" in state["spoken"][2]["text"],
          state["spoken"][2]["text"])

    print("\n5. The last timer is closed by a bell too, and then the chain is done")
    before = state["audio"]["oscillators"]
    await cdp.advance(3)
    state = await cdp.state()
    check("the last timer also ends on the bell", "Chuông kết thúc" in state["nowLabel"],
          state["nowLabel"])
    check("a second bell was struck", state["audio"]["oscillators"] - before == 14,
          str(state["audio"]["oscillators"] - before))
    await cdp.advance(BELL_SECONDS + 0.5)
    state = await cdp.state()
    check("the chain finishes after it", state["nowLabel"] == "Đã xong toàn bộ chuỗi",
          state["nowLabel"])
    check("and offers to run again", state["startLabel"] == "Chạy lại", state["startLabel"])

    print("\n6. A tab asleep through the whole chain lands on one bell, not four")
    await cdp.js("document.getElementById('tm-reset').click()")
    await cdp.js("window.__spoken = []; window.__audio.oscillators = 0; window.__audio.buffers = 0")
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.3)
    await cdp.advance(120)
    state = await cdp.state()
    check("it ends up done", state["nowLabel"] == "Đã xong toàn bộ chuỗi", state["nowLabel"])
    check("no bell was stacked on another", state["audio"]["oscillators"] == 0,
          str(state["audio"]["oscillators"]))

    print("\n7. Reset silences a bell that is still ringing")
    await cdp.js("document.getElementById('tm-reset').click()")
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.3)
    await cdp.advance(5)
    state = await cdp.state()
    check("the bell is ringing", "is-bell" in state["runClass"], state["runClass"])
    stops_before = state["audio"]["stops"]
    await cdp.js("document.getElementById('tm-reset').click()")
    await asyncio.sleep(0.3)
    state = await cdp.state()
    check("reset stops the ringing nodes", state["audio"]["stops"] > stops_before,
          f'{stops_before} -> {state["audio"]["stops"]}')
    check("and the run head is idle again", state["nowLabel"] == "Chưa chạy", state["nowLabel"])

    print("\n8. Typing an introduction is remembered across a reload")
    await cdp.js("""(() => {
      const box = document.querySelectorAll('.tm-item-intro-box')[1];
      box.value = 'Nằm xuống và buông lỏng toàn thân.';
      box.dispatchEvent(new Event('input', { bubbles: true }));
    })()""")
    await asyncio.sleep(0.2)
    stored = await cdp.js("window.localStorage.getItem('timer-chain')")
    check("it reaches localStorage", "buông lỏng" in (stored or ""), (stored or "")[:120])
    await cdp.call("Page.navigate", {"url": PAGE})
    await asyncio.sleep(2.0)
    state = await cdp.state()
    check("and comes back on reload",
          state["intros"][1]["value"] == "Nằm xuống và buông lỏng toàn thân.",
          state["intros"][1]["value"])

    print("\n9. English reads the same fields in English")
    await cdp.js("document.querySelector('.tm-lang-btn[data-lang=\\'en\\']').click()")
    await asyncio.sleep(0.3)
    state = await cdp.state()
    check("the field is labelled in English",
          state["introLabels"][0] == "This timer's introduction", state["introLabels"][0])
    check("the total says 'With closing bells'", "With closing bells" in state["total"],
          state["total"])
    check("no errors anywhere in the run", state["errors"] == [], str(state["errors"]))

    print("\n10. The chain's own introduction still gates the chain (it is a separate feature)")
    await cdp.js("document.querySelector('.tm-lang-btn[data-lang=\\'vi\\']').click()")
    await cdp.js("""(() => {
      const box = document.getElementById('tm-intro');
      box.value = 'Chào mừng bạn. Hãy ngồi xuống và thư giãn.';
      box.dispatchEvent(new Event('input', { bubbles: true }));
    })()""")
    await cdp.js("document.getElementById('tm-reset').click()")
    await cdp.js("window.__spoken = []")
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.15)
    state = await cdp.state()
    check("Start reads the chain introduction first", "is-intro" in state["runClass"],
          state["runClass"])
    check("and no timer has been announced yet",
          all("bắt đầu" not in item["text"] for item in state["spoken"]),
          json.dumps(state["spoken"], ensure_ascii=False))
    await asyncio.sleep(1.5)
    state = await cdp.state()
    check("then the first timer starts", "Bước 1/2" in state["nowLabel"], state["nowLabel"])
    check("its own introduction is read after its announcement",
          [item["rate"] for item in state["spoken"]][-2:] == [1, INTRO_RATE],
          json.dumps([item["rate"] for item in state["spoken"]]))
    check("still no errors", state["errors"] == [], str(state["errors"]))


async def main() -> int:
    profile = tempfile.mkdtemp(prefix="tm-check-")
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
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    sys.exit(asyncio.run(main()))
