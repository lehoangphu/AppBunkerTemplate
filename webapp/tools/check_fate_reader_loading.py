"""Check the Fate Reader reading loads as a *named, moving checklist* — not a bare spinner.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``:

    pip install playwright && playwright install chromium

Run it against a local server with both Fate Reader flags on::

    $env:FATE_READER_USER_READING_UI = "1"
    $env:FATE_READER_NEW_FRAMEWORK   = "1"
    python app.py                       # port 9002
    python tools\\check_fate_reader_loading.py http://localhost:9002

Why this exists
===============

``USER_READING_MODE`` replaced the technical presentation in production, and the new client was
written from scratch — so it did not inherit the named loading-steps list the old one had had for
years (``makeSteps`` in ``fate_reader.js``). A reading sits behind two calls for about ten seconds
on a cold chart, and for all of it the page showed one spinner and one unchanging sentence. That is
the exact defect the steps list was built to remove: a spinner cannot distinguish a build that is
nearly done from one that has not started, so a long wait reads as a hang.

The behaviour is easy to reintroduce a regression into, because everything still *works* without
it — the reading arrives either way, and no test that only checks status codes would notice. So the
checks below assert the things a reader would actually miss:

1.  the checklist appears **before** the first answer, naming every part in the server's plan;
2.  the parts are named after the reading's own contents, never an internal stage (§57);
3.  exactly one part is "being prepared" at a time, and it starts with the chart;
4.  the *same* box survives the switch to the reading screen, so the two fetches stay ticked;
5.  the count climbs to the full plan and the box then goes away;
6.  a level-3 evidence panel gets its own named line instead of a bare sentence.

Exit code is 0 when every check passes, 1 otherwise; findings are printed as JSON either way.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:9002"

#: Anything here appearing in a step label would mean the checklist had started narrating the
#: engine at the reader, which §57 forbids. They are the words a machine-shaped list would use.
FORBIDDEN_IN_LABELS = (
    "composition", "pipeline", "snapshot", "claim", "payload", "endpoint", "api",
    "build_report", "framework", "http", "json",
)

#: Record every state change of every step, rather than polling for them.
#:
#: This is not a stylistic preference — polling gets the answer wrong. The two fetches take seconds,
#: but the section steps that follow them settle in a couple of milliseconds each, so a sampler at
#: any sane interval sees the checklist mid-cascade and then sees it gone, and concludes the load
#: was abandoned half way. The first version of this file did exactly that and reported six steps
#: "left unsettled" on a load that was in fact perfect. A MutationObserver sees every transition
#: whatever the interval, which is also the only way to assert that no two parts were ever claimed
#: to be in progress at the same time.
OBSERVER = """
window.__fruLog = [];
window.__fruNotes = [];
(function () {
  function note(node, state) {
    window.__fruLog.push({
      id: node.getAttribute ? node.getAttribute('data-step') : null,
      state: state,
      inFeed: !!(node.closest && node.closest('#fru-feed')),
      inEvidence: !!(node.closest && node.closest('.fru-evidence-body')),
      label: node.querySelector && node.querySelector('.fru-steps-label')
        ? node.querySelector('.fru-steps-label').textContent : '',
      t: Date.now(),
    });
  }
  function stateOf(node) {
    var m = String(node.className || '').match(/is-([a-z]+)/);
    return m ? m[1] : '';
  }
  function recordNotes() {
    Array.prototype.forEach.call(document.querySelectorAll('.fru-steps-note'), function (n) {
      var value = (n.textContent || '').trim();
      if (value && window.__fruNotes[window.__fruNotes.length - 1] !== value) {
        window.__fruNotes.push(value);
      }
    });
  }
  new MutationObserver(function (muts) {
    recordNotes();
    muts.forEach(function (m) {
      if (m.type === 'attributes' && m.target.classList
          && m.target.classList.contains('fru-steps-item')) {
        note(m.target, stateOf(m.target));
      }
      Array.prototype.forEach.call(m.addedNodes || [], function (n) {
        if (!n.classList) return;
        if (n.classList.contains('fru-steps-item')) note(n, stateOf(n));
        if (n.classList.contains('fru-steps')) {
          window.__fruLog.push({ id: '*box*', state: 'box-added',
                                 inFeed: !!(n.closest && n.closest('#fru-feed')),
                                 inEvidence: !!(n.closest && n.closest('.fru-evidence-body')),
                                 label: '', t: Date.now() });
        }
      });
      Array.prototype.forEach.call(m.removedNodes || [], function (n) {
        if (n.classList && n.classList.contains('fru-steps')) {
          window.__fruLog.push({ id: '*box*', state: 'box-removed', inFeed: false,
                                 inEvidence: false, label: '', t: Date.now() });
        }
      });
    });
  }).observe(document,
             { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] });
})();
"""


def main() -> int:
    findings: list[str] = []
    observed: dict = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.add_init_script(OBSERVER)
        page.goto(f"{BASE}/fate_reader/", wait_until="networkidle")

        plan = page.evaluate(
            "() => fetch('/fate_reader/config').then(r => r.json())"
            "        .then(c => (c.userReading || {}).sectionPlan || [])"
        )
        # The two fetch entries are named by the client (they describe calls, not contents); the
        # section entries come from the server. The full checklist is both.
        plan_ids = ["chart", "reading"] + ["section:" + item["id"] for item in plan]
        observed["planSize"] = len(plan_ids)
        observed["planLabels"] = [item["label"] for item in plan]
        if len(plan) < 3:
            findings.append(f"config section plan is too small to be a checklist: {plan}")

        for item in plan:
            low = item["label"].lower()
            for bad in FORBIDDEN_IN_LABELS:
                if bad in low:
                    findings.append(
                        f"step {item['id']!r} names an internal stage, not a content: {item['label']!r}"
                    )

        # --- drive one real load ------------------------------------------------------------------
        page.fill("#fru-day", "6")
        page.fill("#fru-month", "5")
        page.fill("#fru-year", "1987")
        page.fill("#fru-hour", "10")
        page.select_option("#fru-gender", "nữ")
        page.click("#fru-form button[type=submit]")

        # The checklist must be up, and complete, while the *first* call is still in flight.
        page.wait_for_selector("#fru-loading .fru-steps-item", timeout=15000)
        early = page.evaluate(
            """() => Array.from(document.querySelectorAll('#fru-loading .fru-steps-item')).map(li => ({
                 id: li.getAttribute('data-step'),
                 state: (li.className.match(/is-([a-z]+)/) || [])[1] || '',
               }))"""
        )
        observed["namedUpFront"] = [(i["id"], i["state"]) for i in early]
        if len(early) < len(plan_ids):
            findings.append(
                f"the checklist did not name the whole plan up front: {len(early)} of {len(plan_ids)}"
            )
        running_first = [i["id"] for i in early if i["state"] == "running"]
        if running_first != ["chart"]:
            findings.append(f"the first running step was {running_first}, expected ['chart']")

        page.wait_for_selector("#fru-reading .fru-rc", timeout=120000)
        page.wait_for_function(
            "() => !document.querySelector('#fru-feed .fru-steps')", timeout=120000
        )

        log = page.evaluate("() => window.__fruLog || []")
        observed["transitions"] = len(log)

        # --- replay the log ------------------------------------------------------------------------
        # A step's own id is what files it, not where it was sitting when the observer ran: the
        # evidence panel marks its step ready and *then* replaces its own contents, so by the time
        # the callback fires the node is already detached and `closest()` answers null. Classifying
        # on position lost the one transition that proves level 3 finished.
        main_log = [e for e in log if e.get("id") != "evidence"]
        states: dict[str, str] = {}
        order: list[tuple[str, str]] = []
        max_concurrent_running = 0
        first_done_at: int | None = None
        added_after_first_done: list[str] = []
        moved_to_feed_at: int | None = None
        states_when_moved: dict[str, str] = {}
        box_removed_at: int | None = None
        last_settle_at: int | None = None

        for index, event in enumerate(main_log):
            if event["state"] == "box-added" and event.get("inFeed") and moved_to_feed_at is None:
                moved_to_feed_at = index
                states_when_moved = dict(states)
                continue
            if event["state"] == "box-removed":
                box_removed_at = index
                continue
            step_id = event.get("id")
            if not step_id:
                continue
            if step_id not in states and first_done_at is not None:
                added_after_first_done.append(step_id)
            states[step_id] = event["state"]
            order.append((step_id, event["state"]))
            if event["state"] in ("done", "skipped"):
                if first_done_at is None:
                    first_done_at = index
                last_settle_at = index
            running = [s for s in states.values() if s == "running"]
            max_concurrent_running = max(max_concurrent_running, len(running))

        observed["order"] = order[:40]
        observed["finalStates"] = states
        observed["maxConcurrentRunning"] = max_concurrent_running

        # 1. one thing at a time — a checklist that claims two parts are in progress is a spinner
        #    with extra words.
        if max_concurrent_running > 1:
            findings.append(
                f"{max_concurrent_running} steps reported as being prepared at once"
            )

        # 2. the plan was declared, not discovered as it went.
        if added_after_first_done:
            findings.append(
                f"steps appeared only after work had already finished: {added_after_first_done}"
            )

        # 3. the reading step ran after the chart step was ready.
        seq = [f"{i}:{s}" for i, s in order]
        try:
            chart_done = seq.index("chart:done")
            reading_running = seq.index("reading:running")
        except ValueError:
            findings.append("never observed both 'chart:done' and 'reading:running'")
        else:
            if reading_running < chart_done:
                findings.append("'reading' was reported as being prepared before 'chart' was ready")

        # 4. the same box moved into the feed, carrying its ticks with it.
        if moved_to_feed_at is None:
            findings.append("the checklist never moved into the feed; sections were not reported")
        else:
            carried = {k: v for k, v in states_when_moved.items() if v in ("done", "skipped")}
            observed["ticksCarriedIntoFeed"] = carried
            if "chart" not in carried or "reading" not in carried:
                findings.append(
                    f"the fetch steps were not still ticked after the screen switch: {carried}"
                )

        # 5. every step in the plan settled, and the box went only once they had.
        unsettled = [i for i in plan_ids if states.get(i) not in ("done", "skipped")]
        if unsettled:
            findings.append(f"steps never settled: {unsettled}")
        if box_removed_at is None:
            findings.append("the checklist box was never removed once the reading had landed")
        elif last_settle_at is not None and box_removed_at < last_settle_at:
            findings.append("the checklist was removed while steps were still moving")

        # 6. it said how much was ready, not just which part was moving. Read from the note's own
        #    transitions rather than a final snapshot, because the box is gone by then.
        observed["notes"] = notes_seen = page.evaluate("() => window.__fruNotes || []")
        if not any(note.strip() for note in notes_seen):
            findings.append("the checklist never reported how many parts were ready")
        elif not any("/" in note for note in notes_seen):
            findings.append(f"the readiness count was not a count: {notes_seen}")

        sections = page.eval_on_selector_all(".fru-sec", "els => els.map(e => e.id)")
        observed["sections"] = sections
        if len(sections) < 3:
            findings.append(f"the feed did not render its sections: {sections}")

        # 6. level 3 gets its own named line rather than a bare sentence.
        opened = page.evaluate(
            """() => {
                const t = document.querySelector('.fru-evidence-toggle, .fru-evidence button');
                if (!t) return false;
                t.click();
                return true;
            }"""
        )
        if not opened:
            findings.append("could not find a level-3 evidence toggle to open")
        else:
            # The evidence panel is rewritten with its content once the call lands, which takes the
            # box with it — so wait for the panel to settle and read the step's life out of the log.
            page.wait_for_selector('.fru-evidence-body[data-loaded="true"]',
                                   state="attached", timeout=60000)
            ev = [e for e in page.evaluate("() => window.__fruLog || []")
                  if e.get("id") == "evidence"]
            observed["evidenceTransitions"] = [(e.get("id"), e["state"], e.get("label")) for e in ev]
            if not ev:
                findings.append("the evidence panel showed no named step while it was fetching")
            else:
                labels = [e.get("label") or "" for e in ev]
                if not any(label.strip() for label in labels):
                    findings.append("the evidence step had no name")
                states_seen = {e["state"] for e in ev}
                if "running" not in states_seen:
                    findings.append(f"the evidence step never reported being fetched: {states_seen}")
                if "done" not in states_seen:
                    findings.append(f"the evidence step never reported being ready: {states_seen}")

        browser.close()

    # --- the saved-profile route is on the same checklist ------------------------------------------
    #
    # Driving it needs a signed-in session and a database, which check_fate_reader_user_profiles.py
    # already covers end to end. What is asserted here is the wiring that route regressed from: it
    # is a three-call load and it used to show one bare spinner for all three. A source check is
    # enough to catch it being rewired away, and it costs nothing.
    client = (Path(__file__).resolve().parent.parent
              / "fate_reader" / "static" / "js" / "fate_reader_user.js").read_text(encoding="utf-8")
    start = client.find("function openSavedProfile")
    if start < 0:
        findings.append("openSavedProfile not found in the client")
    else:
        body = client[start:start + 3000]
        for needle, why in (
            ("makeSteps(", "does not build a checklist"),
            ("addSectionSteps(", "does not name the reading's sections"),
            ('renderReading(reading, steps', "does not hand the checklist to the render"),
        ):
            if needle not in body:
                findings.append(f"openSavedProfile {why} ({needle!r} missing)")
        observed["savedProfileWired"] = start >= 0 and "addSectionSteps(" in body

    print(json.dumps({"findings": findings, "observed": observed}, ensure_ascii=False, indent=2))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
