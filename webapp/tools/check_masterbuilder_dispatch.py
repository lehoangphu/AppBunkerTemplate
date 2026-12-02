"""A queue nobody is listening to must say so, and a claim must survive the death of its claimer.

**Dev-only.** Run it against a local app and the local Postgres::

    python app.py                                    # in another shell, e.g. PORT=9007
    python tools/check_masterbuilder_dispatch.py http://127.0.0.1:9007

It rewrites the local ``masterbuilder_*`` tables, so point it at a development database only.

The bug this exists for, in two halves.

**Half one — the queue could not tell you it was dead.** A worker parked on ``/wait`` inside a
process its CLI host later destroyed left no trace at all: it simply stopped heartbeating and
dropped out of the agent directory 120 s later. Pending rows sitting in a table are exactly what a
*healthy* queue looks like, so a claimable task aged for over an hour with nothing anywhere
reporting a problem. ``queue_snapshot`` now computes ``stalled``/``unservedModels`` from live agent
registrations, and it is carried on ``/config`` (tokenless, so it still answers when every worker
holding a token is gone), ``/api/board``, ``/wait`` and ``/queue``.

**Half two — the dead waiter had already claimed a task.** The claim left the ready queue and went
into a process that no longer existed, then burned the full 30-minute stale timeout before being
requeued. ``agent.md`` v2 has the wait write the claim to disk *before* printing it and recover it
on the next re-arm; the recovery rules are asserted here against the real endpoints, because the
first implementation read ``.status`` instead of ``.task.status`` and would have thrown every
recoverable claim away while reporting success.
"""

import json
import sys
import urllib.error
import urllib.request

sys.path.insert(0, __file__.rsplit("tools", 1)[0])

from dotenv import load_dotenv  # noqa: E402

load_dotenv(__file__.rsplit("webapp", 1)[0] + ".env")

import db  # noqa: E402
from masterbuilder import agentdoc, schema, store  # noqa: E402
from sqlalchemy import delete  # noqa: E402

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:9007").rstrip("/")
MB = BASE + "/masterbuilder"

failures: list[str] = []
checks = 0


def check(label: str, got, want) -> None:
    global checks
    checks += 1
    if got != want:
        failures.append(f"{label}: got {got!r}, want {want!r}")
        print(f"  FAIL {label}: got {got!r}, want {want!r}")
    else:
        print(f"  ok   {label}")


def api(path: str, method: str = "GET", body=None, token: str | None = None):
    req = urllib.request.Request(MB + path, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data, timeout=30) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def reset() -> None:
    schema.ensure_schema()
    with db.get_engine().begin() as conn:
        conn.execute(delete(schema.task_pictures))
        conn.execute(delete(schema.tasks))
        conn.execute(delete(schema.agents))


def main() -> int:
    import os

    token = os.environ.get("MASTERBUILDER_API_TOKEN") or ""

    # --- Stall detection, straight against the store ------------------------------------------
    print("\nstall detection")
    reset()
    store.add_task(title="Fate Reader", payload={"app": "Fate Reader", "instruction": "x",
                                                 "owner": "o@e.com", "model": "claude-opus-5"})

    snap = store.queue_snapshot("claude-opus-5")
    check("ready work, no agent at all -> stalled", snap["stalled"], True)
    check("...and names the unserved model", snap["unservedModels"], ["claude-opus-5"])
    check("...and reports an age", isinstance(snap["readyOldestAgeSeconds"], int), True)

    store.register_agent("a-luna", "Luna", "gpt-5.6-luna", True)
    snap = store.queue_snapshot("gpt-5.6-luna")
    check("only a wrong-model agent -> still stalled", snap["stalled"], True)
    check("...and that agent cannot claim it", snap["claimable"], 0)

    # The whole point of normalising: a differently-spelled registration must count as listening,
    # or the banner cries wolf on a perfectly healthy queue.
    store.register_agent("a-opus", "Opus", "Claude_Opus 5", True)
    snap = store.queue_snapshot("claude-opus-5")
    check("differently-spelled live agent -> not stalled", snap["stalled"], False)
    check("...unserved list empties", snap["unservedModels"], [])

    # The two sides of a match are folded by *different* functions in claim_next (the task column by
    # _MODEL_KEY_SQL, the agent's model by _normalise_model), and _normalise_model additionally
    # collapses runs of hyphens and strips them from the ends. Folding both sides with one function
    # reported these agents as absent while they were actively claiming those very tasks — a false
    # "nothing is listening" banner on a perfectly healthy queue, which is the one failure mode this
    # signal must not have. Claimability and listening must never disagree.
    print("\nstall detection agrees with claimability")
    for spelling in ["Claude  Opus 5", "claude-opus-5", "CLAUDE_OPUS 5", "  Claude Opus 5  ",
                     "claude_opus-5", "Claude-Opus-5_", "claude__opus  5", "claude - opus - 5"]:
        reset()
        store.add_task(title="T", payload={"app": "X", "instruction": "y", "owner": "o@e.com",
                                           "model": "claude-opus-5"})
        store.register_agent("a-x", "X", spelling, True)
        snap = store.queue_snapshot(spelling)
        check(f"{spelling!r}: (claimable, listening)",
              (snap["claimable"] > 0, not snap["stalled"]), (True, True))

    reset()
    store.add_task(title="Any", payload={"app": "X", "instruction": "y", "owner": "o@e.com"})
    check("untargeted task, nothing alive -> stalled", store.queue_snapshot(None)["stalled"], True)
    store.register_agent("a-any", "Any", "gpt-5.6-luna", True)
    check("untargeted task, something alive -> not stalled",
          store.queue_snapshot(None)["stalled"], False)

    reset()
    snap = store.queue_snapshot(None)
    check("empty queue is never stalled", snap["stalled"], False)
    check("...and reports no age", snap["readyOldestAgeSeconds"], None)

    # --- The same facts must reach every surface ----------------------------------------------
    print("\nsurfaces")
    reset()
    store.add_task(title="Fate Reader", payload={"app": "Fate Reader", "instruction": "x",
                                                 "owner": "o@e.com", "model": "claude-opus-5"})

    status, cfg = api("/config")
    check("/config answers without a token", status, 200)
    check("/config carries queue.stalled", cfg.get("queue", {}).get("stalled"), True)
    check("/config names the unserved model",
          cfg.get("queue", {}).get("unservedModels"), ["claude-opus-5"])
    # Read the expected version out of the document rather than pinning a literal. A hardcoded copy
    # of a version number is the exact drift agent.md §11 warns about: it has to be edited by hand on
    # every bump, and the failure when someone forgets looks like a broken endpoint rather than a
    # stale test. Asserting doc-and-endpoint-agree is also the stronger property — it catches the
    # serving path breaking, which a literal never would.
    expected_doc_version = agentdoc.version()
    check("agent.md carries a parseable version", expected_doc_version > 0, True)
    check("/config publishes the agent doc version",
          cfg.get("agentDocVersion"), expected_doc_version)

    status, board = api("/api/board?perPage=5", token=token)
    check("/api/board authorised", status, 200)
    check("/api/board carries the stall snapshot", board.get("queue", {}).get("stalled"), True)

    status, waited = api("/api/agents/probe-luna/wait", "POST", token=token,
                         body={"name": "Probe", "model": "gpt-5.6-luna", "waitSeconds": 0})
    check("/wait always answers 200", status, 200)
    check("/wait carries stalled", waited.get("stalled"), True)
    check("/wait warns about the mismatch", "cannot be claimed" in (waited.get("warning") or ""), True)
    check("/wait names the stranded model", "stranded" in (waited.get("warning") or ""), True)

    status, q = api("/api/agents/probe-luna/queue", token=token)
    check("/queue carries stalled", q.get("stalled"), True)
    check("/queue for an unknown agent is 404", api("/api/agents/nobody/queue", token=token)[0], 404)

    # --- Claim recovery -----------------------------------------------------------------------
    # These assert the *server* facts the wait script's recovery step reads. The shape matters:
    # GET /api/tasks/{id} nests the task, and reading it flat is what silently discards a
    # recoverable claim.
    print("\nclaim recovery")
    status, claimed = api("/api/agents/rec-opus/wait", "POST", token=token,
                          body={"name": "Rec", "model": "claude-opus-5", "waitSeconds": 0})
    check("a matching agent claims it", claimed.get("reason"), "claimed")
    task_id = claimed.get("taskId")

    status, held = api(f"/api/tasks/{task_id}", token=token)
    check("inspect returns 200 for a held claim", status, 200)
    check("inspect NESTS the task under .task", "task" in held, True)
    check("...nested status is running", held["task"]["status"], "running")
    check("...nested agentId is the claimer", held["task"]["agentId"], "rec-opus")
    check("reading it flat finds nothing (the trap)", held.get("status"), None)

    api(f"/api/tasks/{task_id}/complete", "POST", token=token, body={"agentId": "rec-opus"})
    status, done = api(f"/api/tasks/{task_id}", token=token)
    check("a finished claim reads as done", done["task"]["status"], "done")

    check("an unknown task is 404, not an error shape", api("/api/tasks/deadbeef", token=token)[0], 404)

    reset()
    print(f"\n{checks - len(failures)}/{checks} checks passed")
    if failures:
        print("\nFAILURES:")
        for line in failures:
            print("  " + line)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
