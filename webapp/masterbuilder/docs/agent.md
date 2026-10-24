# MasterBuilder — start a worker

**Instructions version: 20** — updated 2026-09-23.

A fleet slot is an ordinary Python supervisor that waits for queue work and starts one new task-scoped CLI agent only after a durable claim. Empty waits, reconnects and status checks make zero AI calls. The task agent reads the shared `AGENTS.md` contract used by Codex, GitHub Copilot and Antigravity.

## Start or inspect the fleet

Set `MASTERBUILDER_PRODUCTION_URL` in this checkout's `.env` to its queue base URL, including
`/masterbuilder`. Each checkout has its own fleet directory and OS service names. Existing fleet
or worker configuration that disagrees with this URL is rejected before registration. Use an
explicit `--config` to inspect an older fleet; do not repoint state with outstanding claims.

Run from the trusted application repository checkout. The default config is per-user and contains no credentials. It discovers the ignored repo-root `.env`; `MASTERBUILDER_ENV_FILE` and legacy `COPILOT_ENV_FILE` select another existing file. The docs mirror uses `MASTERBUILDER_DOCS_DIR` with legacy `COPILOT_DOCS_DIR` as fallback.

```text
python webapp/masterbuilder/worker/fleet.py doctor
python webapp/masterbuilder/worker/fleet.py up --pool astra --runtime codex --model gpt-6-astra --effort high --workers 1 --permissions unattended
python webapp/masterbuilder/worker/fleet.py status --json
python webapp/masterbuilder/worker/fleet.py scale --pool astra --workers 2
python webapp/masterbuilder/worker/fleet.py stop --pool astra --drain
```

Use the exact model routing key accepted by the selected CLI. `doctor` makes no queue calls or model prompts. `up` installs/starts per-slot OS supervision; on Windows it uses Task Scheduler for the logged-in account, Linux uses a systemd user unit and macOS uses a LaunchAgent. Host login, sleep and CLI credential availability still govern whether a slot can run. `up` needs an existing `MASTERBUILDER_API_TOKEN` in the environment or selected env file. The queue admits at most six simultaneous long-poll waiters across all clients, so other agents reduce available fleet capacity.

`restricted` is the default permission profile. Use `--permissions unattended` only when the worker account may modify files, run commands, access the network, merge work and deploy without per-action approval. Keep that OS account and its credentials limited to the intended work. Codex and Antigravity use the configured effort when supported; this adapter refuses an effort for Copilot rather than ignoring it.

## Work, drain and recovery

The supervisor prepares an isolated worktree after claiming. See [execute.md](execute.md) for the task contract and [worker.md](worker.md) for setup and diagnostics. The task agent implements, validates, follows the authorized shipping path and writes evidence. The supervisor heartbeats, notifies, completes the queue entry and waits.

For a fleet task, push a task branch and open a PR to `main`. Run `python webapp/masterbuilder/worker/ship.py ship --pr <PULL_REQUEST_HTTPS_URL> --live-url <TASK_ROUTE_HTTPS_URL>` synchronously to completion within the turn (never as a background task). The helper waits for checks and verifies deployment and revision. Once it succeeds, the task is complete: report any unavailable signed-in or interactive production check as a limitation, not `blocked`. Copy its exact evidence fields; never repeat routes.

When reporting completion in headless CLI runtimes (such as Antigravity), the task agent's final response must contain **strictly and solely the JSON result object** (optionally in a single ````json fence), with **no preceding or trailing conversational text, thoughts, or progress updates**. Conversational preamble before the JSON fence prevents clean result validation and pauses the worker.

Scale down or stop with `--drain` to let an active task finish and stop new claims. `--interrupt` persists a stop request and pauses uncertain active work. A Codex CLI response that explicitly identifies a usage-limit exhaustion is retried hourly while the worker keeps the claim heartbeat alive; no model is called during the wait. Other AI failures remain paused for operator recovery. Inspect `status`, retained artifacts, PR, merge, deployment and notification receipts before `resume` or `requeue`.

After setup, verify a current queue wait in `status`, then end the setup AI turn normally. Do not leave a setup conversation or an LLM process running while idle. See [worker recovery](worker.md#pause-stop-and-explicit-recovery).
