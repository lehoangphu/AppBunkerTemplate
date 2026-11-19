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
import re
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
window.__fruSubLog = [];
(function () {
  function boxOf(node) {
    return node.closest ? node.closest('.fru-steps') : null;
  }
  function parentIdOf(node) {
    var box = boxOf(node) || node;
    return (box.parentElement && box.parentElement.id) || '';
  }
  function note(node, state) {
    window.__fruLog.push({
      id: node.getAttribute ? node.getAttribute('data-step') : null,
      state: state,
      inFeed: !!(node.closest && node.closest('#fru-feed')),
      inEvidence: !!(node.closest && node.closest('.fru-evidence-body')),
      parentId: parentIdOf(node),
      label: node.querySelector && node.querySelector('.fru-steps-label')
        ? node.querySelector('.fru-steps-label').textContent : '',
      t: Date.now(),
    });
  }
  // The stages *inside* one step (§57's second pass). Logged separately and by their own attribute,
  // because the whole point of putting them inside the entry is that nothing walking the checklist
  // can mistake one for a part of the load.
  function subnote(node, state) {
    window.__fruSubLog.push({
      id: node.getAttribute ? node.getAttribute('data-substep') : null,
      state: state,
      label: node.querySelector && node.querySelector('.fru-steps-sublabel')
        ? node.querySelector('.fru-steps-sublabel').textContent : '',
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
      if (m.type === 'attributes' && m.target.classList
          && m.target.classList.contains('fru-steps-substep')) {
        subnote(m.target, stateOf(m.target));
      }
      Array.prototype.forEach.call(m.addedNodes || [], function (n) {
        if (!n.classList) return;
        if (n.classList.contains('fru-steps-item')) note(n, stateOf(n));
        if (n.classList.contains('fru-steps-substep')) subnote(n, stateOf(n));
        if (n.classList.contains('fru-steps')) {
          window.__fruLog.push({ id: '*box*', state: 'box-added',
                                 inFeed: !!(n.closest && n.closest('#fru-feed')),
                                 inEvidence: !!(n.closest && n.closest('.fru-evidence-body')),
                                 parentId: (n.parentElement && n.parentElement.id) || '',
                                 label: '', t: Date.now() });
        }
      });
      Array.prototype.forEach.call(m.removedNodes || [], function (n) {
        if (n.classList && n.classList.contains('fru-steps')) {
          window.__fruLog.push({ id: '*box*', state: 'box-removed', inFeed: false,
                                 inEvidence: false, parentId: '', label: '', t: Date.now() });
        }
        if (n.classList && n.classList.contains('fru-steps-sub')) {
          window.__fruSubLog.push({ id: '*sublist*', state: 'removed', label: '', t: Date.now() });
        }
      });
    });
  }).observe(document,
             { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] });
})();
"""

#: The two reading structures this page can be served as, and where each keeps the things the
#: checklist is asserted against.
#:
#: One file rather than two, because there is one behaviour here — "a load is a named, moving
#: checklist" — and it is the *served* structure that has to have it. ``READING_STRUCTURE_V2`` is
#: authoritative in production, so a V1-only check guards a page no reader is given: this file went
#: green against a page nobody was served for the whole time V2 shipped with a bare spinner.
STRUCTURES = {
    "READING_STRUCTURE_V1": {
        "planPath": "(c.userReading || {}).sectionPlan || []",
        # V1's reading is one call whose insides nothing reports, so there is no build plan to
        # assert. `null` here says "this structure does not claim to have one" rather than leaving
        # a missing key to read as a failure.
        "buildPlanPath": None,
        # Where the checklist box is re-parented to once the fetches are done.
        "readingHostId": "fru-feed",
        # Something only a rendered reading has, so "the reading arrived" is not a guess.
        "readingReady": "#fru-reading .fru-rc",
        "sections": ".fru-sec",
        # Level 3 hangs off the feed directly in V1: one control, no level-2 step in between.
        "openDetail": None,
        "openEvidence": "() => { const t = document.querySelector("
                        "'.fru-evidence-toggle, .fru-evidence button');"
                        " if (!t) return false; t.click(); return true; }",
        "evidenceLoaded": '.fru-evidence-body[data-loaded="true"]',
        "evidenceStepPrefix": "evidence",
    },
    "READING_STRUCTURE_V2": {
        "planPath": "(c.readingStructure || {}).sectionPlan || []",
        "buildPlanPath": "(c.readingStructure || {}).buildPlan || []",
        "readingHostId": "frv2-main",
        "readingReady": "#fru-reading .frv2-card",
        "sections": ".frv2-part",
        # V2 is lazy all the way down, so the technical basis only exists once a card's level-2
        # reading has been opened — which is the *other* click the reader complained about, and is
        # therefore asserted on the way past rather than skipped over.
        "openDetail": "() => { const b = document.querySelector('.frv2-card-axis > .frv2-cta');"
                      " if (!b) return false; b.click(); return true; }",
        "openEvidence": "() => { const t = document.querySelector('.frv2-cta-tech');"
                        " if (!t) return false; t.click(); return true; }",
        # A đại vận that is *not* the current one, because the current decade is already on the page
        # and is deliberately never fetched.
        "openPeriod": "() => { const b = document.querySelector("
                      "'.frv2-tick:not(.is-current) .frv2-tick-btn');"
                      " if (!b) return false; b.click(); return true; }",
        "evidenceLoaded": '.frv2-disclosure-body[data-loaded="1"]',
        "evidenceStepPrefix": "evidence:",
    },
}


def main() -> int:
    findings: list[str] = []
    observed: dict = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.add_init_script(OBSERVER)
        page.goto(f"{BASE}/fate_reader/", wait_until="networkidle")

        # Which structure this deployment actually serves. Asserting the served one is the whole
        # point; guarding the other would be guarding a page nobody is given.
        structure = page.evaluate(
            "() => fetch('/fate_reader/config').then(r => r.json())"
            "        .then(c => (c.readingStructure || {}).structure || 'READING_STRUCTURE_V1')"
        )
        observed["structure"] = structure
        sel = STRUCTURES.get(structure)
        if sel is None:
            print(json.dumps({"findings": [f"unknown reading structure {structure!r}"],
                              "observed": observed}, ensure_ascii=False, indent=2))
            browser.close()
            return 1

        plan = page.evaluate(
            "() => fetch('/fate_reader/config').then(r => r.json())"
            f"        .then(c => {sel['planPath']})"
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

        # The stages *inside* `Dựng bản đọc`. `sectionPlan` names what the reader is about to be
        # shown; this names what is being worked out while they wait for it, and the reader who
        # prompted it asked for exactly this: the build step sat still for the five to eight seconds
        # it takes and then produced everything at once.
        build_plan = []
        if sel.get("buildPlanPath"):
            build_plan = page.evaluate(
                "() => fetch('/fate_reader/config').then(r => r.json())"
                f"        .then(c => {sel['buildPlanPath']})"
            ) or []
            observed["buildPlanSize"] = len(build_plan)
            observed["buildPlanLabels"] = [item["label"] for item in build_plan]
            if len(build_plan) < 6:
                findings.append(
                    f"the build step is not broken down: buildPlan has {len(build_plan)} stage(s)"
                )
            for item in build_plan:
                low = item["label"].lower()
                for bad in FORBIDDEN_IN_LABELS:
                    if bad in low:
                        findings.append(
                            f"build stage {item['id']!r} narrates the engine: {item['label']!r}"
                        )

        # --- drive one real load ------------------------------------------------------------------
        #
        # **A chart the server has never seen**, and that is load-bearing rather than incidental.
        # The server keeps one built reading per (chart, year) per process, so a fixed birth date
        # makes this file assert the build exactly once: every later run in the same process is
        # answered from memory, honestly reports no build stages at all, and would read as a broken
        # build rather than as a cache hit. A first load is also the only state in which there are
        # stages to watch, and it is the state a real reader is in.
        #
        # The clock drives it, so two runs never ask the same question: the birth year cycles every
        # 50 minutes and the day cycles under it, giving a period of about 23 hours.
        tick = int(time.time()) // 60
        birth = {"day": str(1 + (tick // 50) % 28), "month": "5",
                 "year": str(1950 + tick % 50), "hour": "10"}
        observed["birth"] = birth
        page.fill("#fru-day", birth["day"])
        page.fill("#fru-month", birth["month"])
        page.fill("#fru-year", birth["year"])
        page.fill("#fru-hour", birth["hour"])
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

        host = sel["readingHostId"]
        page.wait_for_selector(sel["readingReady"], timeout=120000)
        page.wait_for_function(
            f"() => !document.querySelector('#{host} > .fru-steps')", timeout=120000
        )

        log = page.evaluate("() => window.__fruLog || []")
        observed["transitions"] = len(log)

        # --- replay the log ------------------------------------------------------------------------
        # A step's own id is what files it, not where it was sitting when the observer ran: a panel
        # marks its step ready and *then* replaces its own contents, so by the time the callback
        # fires the node is already detached and `closest()` answers null. Classifying on position
        # lost the one transition that proves a lazily-loaded panel finished.
        main_log = [e for e in log if e.get("id") == "*box*" or e.get("id") in plan_ids]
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
            in_reading = event.get("inFeed") or event.get("parentId") == host
            if event["state"] == "box-added" and in_reading and moved_to_feed_at is None:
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

        # 6b. the build step said where it had got to, *while it was getting there*.
        #
        # This is the assertion the whole §57 second pass exists for, and it is deliberately about
        # timing rather than about content. A server that reported its stages only after finishing
        # would produce a perfect-looking list that ticked eleven times in one frame — indisputably
        # a checklist, and indistinguishable to a reader from the motionless entry it replaced. So
        # what is checked is the spread: the stages have to have landed *across* the build.
        if build_plan:
            sub_log = page.evaluate("() => window.__fruSubLog || []")
            observed["buildTransitions"] = len(sub_log)
            declared = {e["id"] for e in sub_log if e.get("id") and e.get("state") == "waiting"}
            ran = [e for e in sub_log if e.get("state") == "running"]
            done = [e for e in sub_log if e.get("state") == "done"]
            observed["buildStagesRun"] = len({e["id"] for e in ran})
            observed["buildStagesDone"] = len({e["id"] for e in done})

            missing = [item["id"] for item in build_plan if item["id"] not in declared]
            if missing:
                findings.append(
                    f"the build stages were not all named before the build ran: {missing}"
                )
            if len({e["id"] for e in done}) < len(build_plan):
                findings.append(
                    f"only {len({e['id'] for e in done})} of {len(build_plan)} build stages settled"
                )
            # Never two stages claimed to be running at once, one level down as well as up.
            sub_state: dict = {}
            max_sub_running = 0
            for event in sub_log:
                if not event.get("id") or event["id"] == "*sublist*":
                    continue
                sub_state[event["id"]] = event["state"]
                max_sub_running = max(
                    max_sub_running, len([s for s in sub_state.values() if s == "running"]))
            observed["maxConcurrentBuildStages"] = max_sub_running
            if max_sub_running > 1:
                findings.append(f"{max_sub_running} build stages reported as running at once")

            if len(done) >= 2:
                spread = done[-1]["t"] - done[0]["t"]
                observed["buildStageSpreadMs"] = spread
                if spread < 250:
                    findings.append(
                        f"the build stages all arrived at once ({spread} ms apart) — "
                        "reported after the build rather than during it"
                    )
            reading_done = next((e["t"] for e in log
                                 if e.get("id") == "reading" and e["state"] == "done"), None)
            if reading_done is not None and done:
                if done[0]["t"] >= reading_done:
                    findings.append(
                        "the first build stage settled only after the reading had already arrived"
                    )
            # Once the entry has settled its inside is history; leaving it behind would follow the
            # box into the reading, where the reader is being shown their reading and not how it
            # was made.
            if not any(e.get("id") == "*sublist*" for e in sub_log):
                findings.append("the build stages were left on screen after the build finished")

        sections = page.eval_on_selector_all(sel["sections"], "els => els.length")
        observed["sections"] = sections
        if sections < 3:
            findings.append(f"the reading did not render its sections: {sections}")

        # 7. a detail click is named too — the other half of the complaint. V2 is lazy all the way
        #    down, so this is also what makes the technical basis below reachable.
        if sel["openDetail"]:
            if not page.evaluate(sel["openDetail"]):
                findings.append("could not find a level-2 detail control to open")
            else:
                page.wait_for_selector('.frv2-card-body[data-loaded="1"]',
                                       state="attached", timeout=60000)
                node_events = [e for e in page.evaluate("() => window.__fruLog || []")
                               if e.get("id") == "node"]
                observed["detailTransitions"] = [(e["state"], e.get("label")) for e in node_events]
                if not node_events:
                    findings.append("opening a card's detail showed no named step while it fetched")
                else:
                    seen = {e["state"] for e in node_events}
                    if "running" not in seen:
                        findings.append(f"the detail step never reported being fetched: {seen}")
                    if "done" not in seen:
                        findings.append(f"the detail step never reported being ready: {seen}")
                    if not any((e.get("label") or "").strip() for e in node_events):
                        findings.append("the detail step had no name")

        # 8. level 3 gets its own named line rather than a bare sentence.
        opened = page.evaluate(sel["openEvidence"])
        if not opened:
            findings.append("could not find a level-3 evidence toggle to open")
        else:
            # The evidence panel is rewritten with its content once the call lands, which takes the
            # box with it — so wait for the panel to settle and read the step's life out of the log.
            page.wait_for_selector(sel["evidenceLoaded"], state="attached", timeout=60000)
            ev = [e for e in page.evaluate("() => window.__fruLog || []")
                  if str(e.get("id") or "").startswith(sel["evidenceStepPrefix"])]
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

        # 9. a đại vận tick is a detail click too, and it renders into its own slot.
        if sel.get("openPeriod"):
            if not page.evaluate(sel["openPeriod"]):
                findings.append("could not find a đại vận tick to open")
            else:
                page.wait_for_selector(".frv2-period-slot .frv2-card",
                                       state="attached", timeout=60000)
                period_events = [e for e in page.evaluate("() => window.__fruLog || []")
                                 if e.get("id") == "node"
                                 and "đại vận" in (e.get("label") or "").lower()]
                observed["periodTransitions"] = [(e["state"], e.get("label")) for e in period_events]
                seen = {e["state"] for e in period_events}
                if "running" not in seen or "done" not in seen:
                    findings.append(f"the đại vận step did not run and settle: {seen or 'none'}")

        browser.close()

    # --- the saved-profile route is on the same checklist ------------------------------------------
    #
    # Both clients now have that doorway: V1 always did, and V2 got it back after READING_STRUCTURE_V2
    # shipped without it. Driving either needs a signed-in session and a database, which
    # check_fate_reader_user_profiles.py already covers end to end. What is asserted here is the
    # wiring that route regressed from: it is a three-call load and it used to show one bare spinner
    # for all three. A source check is enough to catch it being rewired away, and it costs nothing.
    #
    # It is deliberately **not** pinned to one client. That is the mistake
    # check_fate_reader_user_profiles.py made — it named the layout it was written against, kept
    # passing honestly, and guarded a page no reader was being served. The render needle differs per
    # client only because the two spell the payload differently; the property is identical.
    for name, render_needle in (
        ("fate_reader_user.js", "renderReading(reading, steps"),
        ("fate_reader_v2.js", "renderReading(payload, steps"),
    ):
        source = (Path(__file__).resolve().parent.parent
                  / "fate_reader" / "static" / "js" / name).read_text(encoding="utf-8")
        start = source.find("function openSavedProfile")
        if start < 0:
            findings.append(f"openSavedProfile not found in {name}")
            continue
        body = source[start:start + 3000]
        for needle, why in (
            ("makeSteps(", "does not build a checklist"),
            ("addSectionSteps(", "does not name the reading's sections"),
            (render_needle, "does not hand the checklist to the render"),
        ):
            if needle not in body:
                findings.append(f"{name} openSavedProfile {why} ({needle!r} missing)")
        observed[f"savedProfileWired:{name}"] = "addSectionSteps(" in body

    # --- no client may go back to a bare sentence --------------------------------------------------
    #
    # The regression this file was extended for was not subtle and would have been caught by a grep:
    # V2 shipped four separate `"Đang tải…"` string literals, one per lazily-loaded thing. Every wait
    # in either client goes through `makeSteps`, so *assigning* that literal is the signature of one
    # that does not. Matched as an assignment rather than as a substring, so the sentences in this
    # file's own explanatory comments — which have to quote it to explain it — do not count.
    bare_wait = re.compile(r"""=\s*["']Đang tải…["']""")
    for name in ("fate_reader_v2.js", "fate_reader_user.js"):
        source = (Path(__file__).resolve().parent.parent
                  / "fate_reader" / "static" / "js" / name).read_text(encoding="utf-8")
        bare = len(bare_wait.findall(source))
        if bare:
            findings.append(f"{name} still shows {bare} unnamed 'Đang tải…' wait(s)")

    print(json.dumps({"findings": findings, "observed": observed}, ensure_ascii=False, indent=2))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
