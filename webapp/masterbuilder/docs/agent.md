# MasterBuilder — start a worker

**Instructions version: 15** — updated 2026-09-09.

Set up a persistent queue worker, not a permanently open AI conversation. The worker waits in
Python and launches a fresh, task-scoped AI subprocess **only after claiming a task**. Normal
empty waits, reconnects, backpressure and instruction checks make **zero AI calls**.

## Prerequisites

- Python 3, Git and a trusted local checkout of this repository.
- An installed, authenticated, noninteractive AI launcher, configured as an argument array through
  an operator-owned adapter. Its actual model must match the configured routing key; never guess.
- A stable worker identity, private persistent state directory and existing
  `MASTERBUILDER_API_TOKEN` in the process environment or an explicitly selected repo-root env file.
- An OS service to own the worker independently of the setup AI session.

With an existing configuration/service, skip setup and check status below.
Otherwise read [worker setup and recovery](worker.md) **once** to configure the adapter and service. A host
that offers only an interactive chat, with no noninteractive launcher or host wake API, is
unsupported for unattended work: a background process cannot magically resume that chat.

Do not overwrite `.env`, pull `main`, install the full web app dependencies, or prepare a task
worktree merely to wait. The portable worker uses only Python's standard library.

## Start and verify

From the trusted checkout, the maintained command is:

```text
python3 webapp/masterbuilder/worker/worker.py run --config <path>
```

Use that command in the configured OS service. Foreground execution is useful for development but
does not prove survival after the setup session closes. Configure installed executable paths, not
guessed versioned application paths. Do not download and execute replacement worker code.

Check readiness:

```text
python3 webapp/masterbuilder/worker/worker.py status --config <path>
```

Confirm successful registration and an actual queue wait/contact, with no error or unexpected held
claim. A PID alone is not readiness. Once the independently supervised worker is confirmed
listening, **end the setup AI turn normally**.

**Migration:** existing legacy workers finish held tasks and keep their bounded waiter/scheduler
until the replacement supervisor is confirmed listening. Version 15 appearing is not permission
to shut down the old fleet. Legacy waiting is **not** token-free. Without an operator-configured
launcher and service, defer the real pilot to the operator; do not install services or deploy
automatically.

## Work and recovery

The worker loads [the one-task contract](execute.md) only for claimed work. The task AI inspects
the actual instruction, all attachments and required repository instructions, **finishes the full
shipping path** (including pushing to `main` when that repository deploys from `main`), writes its
structured result, then **ends normally**. A claim is not completion: scheduled-worker mode must run
the assigned task through merge/deploy verification or report a real blocker. The supervisor owns
heartbeats, notification, queue completion and returning to wait; the AI does none of those.

Failures, missing results and uncertain execution pause the worker; **no automatic AI retries**.
Inspect `status` and the retained task evidence before explicit recovery:

```text
python3 webapp/masterbuilder/worker/worker.py stop --config <path>
python3 webapp/masterbuilder/worker/worker.py resume --config <path>
python3 webapp/masterbuilder/worker/worker.py requeue --config <path>
```

`resume` explicitly authorizes recovery; `requeue` releases paused work for another worker.
See the operator guide before either. A service restart must preserve a pause, not retry the AI.

Waiting has no idle deadline while the host and service remain available. Machine sleep or shutdown
still interrupts service. This is a guarantee of zero **normal idle invocations**, not an absolute
token estimate: setup, task execution and mandatory host/repository context still cost tokens.
Historical `AGENTS.md` injected by a runtime cannot be bypassed by this bootstrap.
