# MasterBuilder — start a worker

**Instructions version: 21** — updated 2026-11-24.

A fleet slot is a Python supervisor that waits for queue work and starts one new task-scoped CLI agent only after a durable claim. Empty waits, reconnects and status checks make zero AI calls. The task agent reads the shared `AGENTS.md` contract used by Codex, GitHub Copilot and Antigravity.

## Start or inspect the fleet

Run from the trusted Prototype checkout. The default config is per-user with no credentials. It discovers `.env`; `MASTERBUILDER_ENV_FILE` selects another file. The docs mirror uses `MASTERBUILDER_DOCS_DIR` (fallback `COPILOT_DOCS_DIR`).

```text
python webapp/masterbuilder/worker/fleet.py doctor
python webapp/masterbuilder/worker/fleet.py up --pool astra --runtime codex --model gpt-6-astra --effort high --workers 1 --permissions unattended
python webapp/masterbuilder/worker/fleet.py status --json
python webapp/masterbuilder/worker/fleet.py scale --pool astra --workers 2
python webapp/masterbuilder/worker/fleet.py stop --pool astra --drain
```

Use the exact model routing key accepted by the CLI. `doctor` makes no queue calls or prompts. `up` installs/starts per-slot OS supervision (Task Scheduler on Windows, systemd on Linux, LaunchAgent on macOS). Host login, sleep and credentials govern whether a slot runs. `up` needs `MASTERBUILDER_API_TOKEN` in the environment or env file. The queue admits at most six simultaneous long-poll waiters across all clients.

`restricted` is the default. Use `--permissions unattended` only when the account may modify files, run commands, network, merge and deploy without interactive approval. Codex and Antigravity use configured effort when supported; Copilot refuses effort.

## Work, drain and recovery

The supervisor prepares an isolated worktree after claiming. See [execute.md](execute.md) for the task contract and [worker.md](worker.md) for setup and diagnostics. The task agent implements, validates, follows the authorized shipping path and writes evidence. The supervisor heartbeats, notifies, completes the queue entry and waits.

For a fleet task, push a task branch and open a PR to `main`. Run `python webapp/masterbuilder/worker/ship.py ship --pr <PULL_REQUEST_HTTPS_URL> --live-url <TASK_ROUTE_HTTPS_URL> --deployment direct` synchronously to completion within the turn (never as a background task). The helper merges the PR and deploys directly to Azure without relying on GitHub Actions, as Actions credits are exhausted. Once it succeeds, the task is complete: report any unavailable signed-in production check as a limitation, not `blocked`. Copy its exact evidence fields; never repeat routes.

In headless CLI runtimes such as Antigravity, the final response must contain **strictly and solely the JSON result object** (optionally in a single ```json fence), with no preceding conversational commentary.

Scale down or stop with `--drain` to let an active task finish and stop new claims. `--interrupt` persists a stop request and pauses uncertain active work. A Codex CLI response identifying a usage-limit exhaustion is retried hourly while keeping the heartbeat alive; no AI retry happens automatically for other failures, which remain paused for operator recovery. Inspect `status`, retained artifacts, PR, merge, deployment and receipts before `resume` or `requeue`.

After setup, verify a current queue wait in `status`, then end the setup AI turn normally. Do not leave a setup conversation or LLM process running while idle. See [worker recovery](worker.md#pause-stop-and-explicit-recovery).
