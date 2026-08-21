"""Drive the real Timer page in headless Chrome and verify the spoken introduction and the sound.

Three behaviours here cannot be checked by reading the code, and all of them are the kind that fail
quietly:

* every timer's **introduction** is read aloud when it starts, *after* the announcement and at a
  slower rate — a broken queue leaves the announcement working and silently drops the guidance;
* every timer plays its **closing sound ten seconds before it ends**, inside the timer rather than
  after it, so the next timer still starts the instant this one runs out — a regression here shows
  up as a chain that is simply a bit longer than it should be, or as a sound nobody hears;
* the sound is **per timer and optional** — `none` really is silent, and a different choice really
  is a different sound;
* the temple bell is a **recording**, and the synthesised voice is still there behind it — the
  fallback is the whole reason the recording is safe to depend on, and it is invisible from the
  code: both paths end in "a bell rang", and only what they *build* tells them apart.

So the page is driven in a real browser. Chrome is spoken to straight over the DevTools protocol
because this machine's npm registry needs credentials, which puts jsdom and Playwright out of
reach; `websockets` is already a dependency of the web app.

Time is *frozen* and moved forward by the test rather than offset from the real clock: the round
trips between steps are worth a second or two, and adding them to the deadline the page is counting
to would make a correct cue look early. The page's own 200 ms repaint interval still runs on real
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

# The cue, and the rate an introduction is read at. Both mirror `static/js/timer.js`; if either
# constant moves there, this test is where the change is meant to be noticed.
CUE_SECONDS = 10
INTRO_RATE = 0.78
# A timer's introduction is **not** capped any more, so what is asserted is the absence of a cap.
# An unset `maxLength` reads back as -1 in Chrome and as 524288 in some engines; both mean "no
# author-set limit", and neither is a number this file should be pinning.
# How many oscillators one strike of each voice builds: two per partial, once per strike. They are
# what tells the sounds apart from the outside — a wrong count means the wrong sound was played.
#
# The temple bell is **played from a recording**, so its own count is what the *fallback* builds:
# a cue that rings with 18 oscillators means the mp3 never arrived and the synthesised voice stood
# in for it. A recorded cue builds one buffer source and no oscillators at all, which is exactly how
# section 4 tells the two apart — and section 16 blocks the fetch to prove the fallback still rings.
TEMPLE_OSCILLATORS = 9 * 2
CHIME_OSCILLATORS = 4 * 2 * 4
# The key the prelude reads to make the recording unreachable, so the fallback can be driven without
# taking the network away from anything else the page fetches.
BLOCK_SAMPLE_KEY = "tm-check-block-sample"

# Three timers, which is the smallest chain that covers every path: one long enough to have a real
# ten-second cue *inside* it and an introduction to be read over, one with the sound turned off, and
# one shorter than the lead time with a different sound.
SEED_CHAIN = [
    {"label": "Ngồi thiền", "seconds": 25, "sound": "temple",
     "intro": "Hít vào thật sâu, thở ra thật chậm."},
    {"label": "Thư giãn", "seconds": 6, "sound": "none", "intro": ""},
    {"label": "Kết thúc", "seconds": 4, "sound": "chime", "intro": ""},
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

  // Timer now speaks with Azure and keeps `speechSynthesis` as the fallback, so without this the
  // stub below would never be reached and every utterance assertion would be a no-op. Reporting
  // `voice: false` is not a fiction invented for the test — it is what the app really does wherever
  // Speech is unconfigured, and the device-voice path is what this file was written to pin down.
  // The Azure path has its own check in `check_timer_voice.py`.
  const realFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    const url = (typeof input === "string") ? input : (input && input.url) || "";
    // The recorded bell, taken away on demand so the synthesised fallback can be driven. Keyed off
    // localStorage rather than a window flag because it has to survive the navigation that arms it —
    // the recording is fetched as the page settles, long before any test statement could run.
    if (url.indexOf("/static/audio/") >= 0
        && window.localStorage.getItem("tm-check-block-sample") === "1") {
      window.__audio.samplesBlocked += 1;
      return Promise.reject(new TypeError("blocked by the test"));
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
  //
  // `buffers` and `stops` now matter as much as `oscillators`, because the temple bell is a
  // recording: it builds one buffer source and no oscillators, where the synthesised fallback builds
  // eighteen oscillators and a strike transient. `decoded` is what makes the recorded path testable
  // without a race — the mp3 is fetched as the page settles and decoded on the first gesture, so a
  // test that advanced the clock straight to the cue would sometimes measure the fallback instead.
  window.__audio = { contexts: 0, oscillators: 0, buffers: 0, stops: 0, decoded: 0,
                     samplesBlocked: 0 };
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
    ctx.createBufferSource = function () {
      window.__audio.buffers += 1;
      const node = buf();
      // Counted here too, or "reset silences a sound that is still ringing" would pass for a
      // synthesised bell and quietly stop meaning anything for a recorded one.
      const stop = node.stop.bind(node);
      node.stop = function (when) { window.__audio.stops += 1; return stop(when); };
      return node;
    };
    const decode = ctx.decodeAudioData.bind(ctx);
    ctx.decodeAudioData = function (bytes, ok, fail) {
      // Chrome answers both ways, so the count is guarded: one decode is one decode.
      let counted = false;
      const mark = function () {
        if (!counted) { counted = true; window.__audio.decoded += 1; }
      };
      const out = decode(bytes, function (b) { mark(); if (ok) { ok(b); } },
                         function (e) { if (fail) { fail(e); } });
      if (out && typeof out.then === "function") { out.then(mark, function () {}); }
      return out;
    };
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
    sounds: Array.prototype.map.call(document.querySelectorAll(".tm-item-sound-select"),
      (s) => ({ value: s.value,
                options: Array.prototype.map.call(s.options, (o) => o.value),
                labels: Array.prototype.map.call(s.options, (o) => o.textContent) })),
    soundLabels: Array.prototype.map.call(document.querySelectorAll(".tm-item-sound-label"),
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


async def wait_for_sample(cdp, tries: int = 60) -> bool:
    """Block until the recorded bell has been decoded, so a cue is measured, not raced.

    The mp3 is fetched as the page settles and decoded on the first gesture — both real-time, while
    the test's clock is frozen. Without this, advancing straight to the cue would sometimes catch the
    synthesised fallback and report a *correct* app as the wrong sound.
    """
    for _ in range(tries):
        state = await cdp.state()
        if state["audio"]["decoded"] >= 1:
            return True
        await asyncio.sleep(0.25)
    return False


async def run(cdp):
    print(f"\n1. {PAGE} loads, and every timer carries an introduction and a sound")
    state = await cdp.state()
    check("no page errors", state["errors"] == [], str(state["errors"]))
    check("three introduction boxes", len(state["intros"]) == 3, str(len(state["intros"])))
    check("the seeded introduction is shown",
          state["intros"][0]["value"] == SEED_CHAIN[0]["intro"], state["intros"][0]["value"])
    check("the field is not capped", state["intros"][0]["maxLength"] in (-1, 524288),
          str(state["intros"][0]["maxLength"]))
    check("it is labelled in Vietnamese", state["introLabels"][0] == "Giới thiệu hẹn giờ này",
          state["introLabels"][0])
    check("the placeholder says it is read slowly",
          "đọc chậm" in state["intros"][0]["placeholder"], state["intros"][0]["placeholder"])
    check("three sound pickers", len(state["sounds"]) == 3, str(len(state["sounds"])))
    check("each timer keeps its own choice",
          [s["value"] for s in state["sounds"]] == ["temple", "none", "chime"],
          str([s["value"] for s in state["sounds"]]))
    check("the sound can be turned off", "none" in state["sounds"][0]["options"],
          str(state["sounds"][0]["options"]))
    check("there are several to choose from", len(state["sounds"][0]["options"]) >= 4,
          str(len(state["sounds"][0]["options"])))
    check("and the temple bell is one of them",
          "Chuông chùa" in state["sounds"][0]["labels"], str(state["sounds"][0]["labels"]))
    check("the picker says when it plays",
          state["soundLabels"][0] == "Âm báo sắp hết giờ", state["soundLabels"][0])
    check("the total is the timers' own total, with nothing added",
          "00:00:35" in state["total"] and "chuông" not in state["total"].lower(), state["total"])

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
    check("the first timer is running", "Bước 1/3" in state["nowLabel"], state["nowLabel"])
    check("and nothing has sounded yet", state["audio"]["oscillators"] == 0,
          str(state["audio"]["oscillators"]))
    check("the recorded bell was decoded on the first gesture", await wait_for_sample(cdp),
          "decodeAudioData never resolved")

    print("\n3. Eleven seconds from the end, the timer is still silent")
    await cdp.advance(14)
    state = await cdp.state()
    check("nothing has sounded", state["audio"]["oscillators"] == 0,
          str(state["audio"]["oscillators"]))
    check("and the run head is not marked closing", "is-closing" not in state["runClass"],
          state["runClass"])
    buffers_before = state["audio"]["buffers"]

    print("\n4. Ten seconds from the end, the recorded temple bell rings inside the timer")
    await cdp.advance(1.5)
    state = await cdp.state()
    check("the recording was played", state["audio"]["buffers"] - buffers_before == 1,
          str(state["audio"]["buffers"] - buffers_before))
    check("and nothing was synthesised to stand in for it",
          state["audio"]["oscillators"] == 0, str(state["audio"]["oscillators"]))
    check("the timer is still the one running", "Bước 1/3" in state["nowLabel"],
          state["nowLabel"])
    check("it is still counting its own seconds down",
          state["nowTime"] in ("00:00:10", "00:00:09"), state["nowTime"])
    check("the run head is marked closing", "is-closing" in state["runClass"], state["runClass"])
    check("the timer still reads as current, not done",
          "is-current" in (state["item0"] or "") and "is-done" not in (state["item0"] or ""),
          state["item0"])
    check("the introduction was not cut off by it", state["spoken"] == spoken,
          "no new utterance at the cue")

    print("\n5. It rings once, not on every repaint")
    await cdp.advance(4)
    state = await cdp.state()
    check("still one bell five seconds later",
          state["audio"]["buffers"] - buffers_before == 1 and state["audio"]["oscillators"] == 0,
          f'{state["audio"]["buffers"] - buffers_before} buffers, '
          f'{state["audio"]["oscillators"]} oscillators')

    print("\n6. The next timer starts the instant this one ends — there is no pause")
    await cdp.advance(5.6)
    state = await cdp.state()
    check("the second timer is running", "Bước 2/3" in state["nowLabel"], state["nowLabel"])
    check("it is announced", len(state["spoken"]) == 3, str(len(state["spoken"])))
    check("with no introduction of its own",
          state["spoken"][2]["rate"] == 1 and "Thư giãn" in state["spoken"][2]["text"],
          state["spoken"][2]["text"])
    check("the finished timer reads as done", "is-done" in (state["item0"] or ""), state["item0"])
    # Six seconds is *under* the ten-second lead, so the new timer is already inside its own closing
    # window the moment it starts. The marker follows the timer that is running, not the sound that
    # was played, which is why it is still on here and was off at the top of the 25-second one.
    check("the marker follows the new timer, which starts inside its own last ten seconds",
          "is-closing" in state["runClass"], state["runClass"])

    print("\n7. A timer whose sound is 'none' is silent, even though it is inside the lead time")
    before = state["audio"]["oscillators"]
    await cdp.advance(1)
    state = await cdp.state()
    check("six seconds is under the ten-second lead", "Bước 2/3" in state["nowLabel"],
          state["nowLabel"])
    check("and it made no sound at all", state["audio"]["oscillators"] == before,
          f'{before} -> {state["audio"]["oscillators"]}')

    print("\n8. A short timer with a sound plays it at its start, and it is a different sound")
    await cdp.advance(5.1)
    state = await cdp.state()
    check("the last timer is running", "Bước 3/3" in state["nowLabel"], state["nowLabel"])
    check("the wind chime played, not the bell",
          state["audio"]["oscillators"] - before == CHIME_OSCILLATORS,
          str(state["audio"]["oscillators"] - before))
    before = state["audio"]["oscillators"]

    print("\n9. The chain ends the moment the last timer does")
    await cdp.advance(4.2)
    state = await cdp.state()
    # The run head no longer ends on a bare status: it shows the closing words the user chose and
    # arranged, which begin with that sentence by default. `is-done` is the fact this section is
    # about; `check_timer_closing.py` owns the wording.
    check("the chain is finished",
          "is-done" in state["runClass"] and state["nowLabel"].startswith("Đã xong toàn bộ chuỗi"),
          f'{state["runClass"]} :: {state["nowLabel"]}')
    check("and offers to run again", state["startLabel"] == "Chạy lại", state["startLabel"])
    check("nothing sounded after the last timer", state["audio"]["oscillators"] == before,
          f'{before} -> {state["audio"]["oscillators"]}')

    print("\n10. A tab asleep through the whole chain lands on no stacked sounds")
    await cdp.js("document.getElementById('tm-reset').click()")
    await cdp.js("window.__spoken = []; window.__audio.oscillators = 0; window.__audio.buffers = 0")
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.3)
    await cdp.advance(120)
    state = await cdp.state()
    check("it ends up done",
          "is-done" in state["runClass"] and state["nowLabel"].startswith("Đã xong toàn bộ chuỗi"),
          f'{state["runClass"]} :: {state["nowLabel"]}')
    check("no sound was stacked on another", state["audio"]["oscillators"] == 0,
          str(state["audio"]["oscillators"]))

    print("\n11. Reset silences a sound that is still ringing")
    await cdp.js("document.getElementById('tm-reset').click()")
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.3)
    await cdp.advance(15.5)
    state = await cdp.state()
    check("the bell is ringing", "is-closing" in state["runClass"], state["runClass"])
    stops_before = state["audio"]["stops"]
    await cdp.js("document.getElementById('tm-reset').click()")
    await asyncio.sleep(0.3)
    state = await cdp.state()
    check("reset stops the ringing nodes", state["audio"]["stops"] > stops_before,
          f'{stops_before} -> {state["audio"]["stops"]}')
    check("and the run head is idle again", state["nowLabel"] == "Chưa chạy", state["nowLabel"])

    print("\n12. The sound can be previewed and changed, and the choice is remembered")
    before = state["audio"]["oscillators"]
    before_buffers = state["audio"]["buffers"]
    await cdp.js("document.querySelectorAll('.tm-item-sound-preview')[0].click()")
    await asyncio.sleep(0.3)
    state = await cdp.state()
    check("preview plays it without running the chain",
          state["audio"]["buffers"] - before_buffers == 1
          and state["audio"]["oscillators"] == before,
          f'{state["audio"]["buffers"] - before_buffers} buffers, '
          f'{state["audio"]["oscillators"] - before} oscillators')
    check("and the chain is still idle", state["nowLabel"] == "Chưa chạy", state["nowLabel"])
    await cdp.js("""(() => {
      const sel = document.querySelectorAll('.tm-item-sound-select')[1];
      sel.value = 'handbell';
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    })()""")
    await asyncio.sleep(0.2)
    stored = await cdp.js("window.localStorage.getItem('timer-chain')")
    check("the choice reaches localStorage", '"handbell"' in (stored or ""), (stored or "")[:200])

    print("\n13. Typing an introduction is remembered across a reload, and so is the sound")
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
    check("with the sound it was given",
          [s["value"] for s in state["sounds"]] == ["temple", "handbell", "chime"],
          str([s["value"] for s in state["sounds"]]))

    print("\n14. English reads the same fields in English")
    await cdp.js("document.querySelector('.tm-lang-btn[data-lang=\\'en\\']').click()")
    await asyncio.sleep(0.3)
    state = await cdp.state()
    check("the field is labelled in English",
          state["introLabels"][0] == "This timer's introduction", state["introLabels"][0])
    check("so is the sound picker", state["soundLabels"][0] == "End-of-timer sound",
          state["soundLabels"][0])
    check("and the sounds themselves", "Temple bell" in state["sounds"][0]["labels"],
          str(state["sounds"][0]["labels"]))
    check("the total says only Total", state["total"].startswith("Total:")
          and "bell" not in state["total"].lower(), state["total"])
    check("no errors anywhere in the run", state["errors"] == [], str(state["errors"]))

    print("\n15. The chain's own introduction still gates the chain (it is a separate feature)")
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
    check("then the first timer starts", "Bước 1/3" in state["nowLabel"], state["nowLabel"])
    check("its own introduction is read after its announcement",
          [item["rate"] for item in state["spoken"]][-2:] == [1, INTRO_RATE],
          json.dumps([item["rate"] for item in state["spoken"]]))
    check("still no errors", state["errors"] == [], str(state["errors"]))

    print("\n16. With the recording unreachable, the synthesised bell still rings")
    # The one thing that makes shipping an audio file safe: a cue that is a slightly different bell
    # is still a cue, while a cue that is silence is the feature gone. A page opened offline, a
    # deploy mid-fetch and a browser that will not decode mp3 all land here, and none of them can be
    # told apart from the outside except by what the page builds.
    await cdp.js(f"window.localStorage.setItem({json.dumps(BLOCK_SAMPLE_KEY)}, '1')")
    await cdp.js("""(() => {
      const box = document.getElementById('tm-intro');
      box.value = '';
      box.dispatchEvent(new Event('input', { bubbles: true }));
    })()""")
    await asyncio.sleep(0.2)
    await cdp.call("Page.navigate", {"url": PAGE})
    await asyncio.sleep(2.5)
    await cdp.js("document.getElementById('tm-start').click()")
    await asyncio.sleep(0.6)
    state = await cdp.state()
    check("the page still loads and runs", "Bước 1/3" in state["nowLabel"], state["nowLabel"])
    before = state["audio"]["oscillators"]
    before_buffers = state["audio"]["buffers"]
    await cdp.advance(15.5)
    state = await cdp.state()
    check("the recording was refused", state["audio"]["samplesBlocked"] >= 1,
          str(state["audio"]["samplesBlocked"]))
    check("nothing was decoded", state["audio"]["decoded"] == 0,
          str(state["audio"]["decoded"]))
    check("and the synthesised bell rang in its place",
          state["audio"]["oscillators"] - before == TEMPLE_OSCILLATORS,
          str(state["audio"]["oscillators"] - before))
    check("with its strike transient", state["audio"]["buffers"] - before_buffers >= 1,
          str(state["audio"]["buffers"] - before_buffers))
    check("the run head is marked closing", "is-closing" in state["runClass"], state["runClass"])
    check("and a missing recording is not an error", state["errors"] == [], str(state["errors"]))
    await cdp.js(f"window.localStorage.removeItem({json.dumps(BLOCK_SAMPLE_KEY)})")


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
