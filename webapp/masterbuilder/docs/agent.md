# MasterBuilder — start a worker

**Instructions version: 21** — updated 2026-11-13.

A Python supervisor waits for queue work and starts a task-scoped CLI agent only after a durable claim.
Empty waits, reconnects and status checks make zero AI calls. Task agents follow `AGENTS.md`.

## Start or inspect the fleet

Complete [fresh-clone setup](worker.md#from-a-fresh-clone) first: install Python, Git, GitHub CLI and
the coding CLI; authenticate both CLIs; obtain this deployment's queue URL and matching token;
create the ignored root `.env`. Cloning alone provides no credentials. Use a
pool name unique across all machines on this queue; replace `HOST_POOL` and `EXACT_CLI_MODEL` below.
If the queue URL is unknown, ask for the web app's deployed domain. Use
`https://<domain>/masterbuilder`, verify `/config`, and obtain the token separately.

Set `MASTERBUILDER_PRODUCTION_URL` (HTTPS, ending in `/masterbuilder`) and `MASTERBUILDER_API_TOKEN`
in the ignored root `.env`. Existing configurations that disagree with the URL are rejected.
Each checkout has separate fleet state and services. Never repoint outstanding claims.
Run from the repository root; `--env-file` or `MASTERBUILDER_ENV_FILE` selects another existing env
file. Set `MASTERBUILDER_DOCS_DIR` only for a required documentation mirror.

```text
python webapp/masterbuilder/worker/fleet.py doctor
python webapp/masterbuilder/worker/fleet.py up --pool HOST_POOL --runtime codex --model EXACT_CLI_MODEL --workers 1 --permissions unattended
python webapp/masterbuilder/worker/fleet.py status --json
python webapp/masterbuilder/worker/fleet.py scale --pool HOST_POOL --workers 2
python webapp/masterbuilder/worker/fleet.py stop --pool HOST_POOL --drain
```

Use the exact model routing key supported by the CLI. `doctor` is local-only; it cannot prove queue
connectivity. `up` installs OS supervision: Windows Task Scheduler, Linux systemd user units or
macOS LaunchAgents. Host login, sleep and credentials govern availability. The queue admits six
simultaneous waiters across all machines. Choose `copilot` or `antigravity` instead of `codex` when
appropriate; use `--effort` only with a supporting adapter.

`restricted` is the default permission profile. Use `unattended` only when authorized to edit,
run commands, merge and deploy without per-action approval. Copilot rejects the adapter's effort flag.

## Work, drain and recovery

The supervisor prepares an isolated worktree and owns heartbeats, notification and completion.
The agent follows [execute.md](execute.md), implements the task, verifies and writes its result.
See [worker.md](worker.md) for diagnostics.

When shipping is authorized, push a task branch, open a PR and run `ship.py ship` as documented in
`execute.md`, synchronously to completion. Copy its verified evidence fields. Report unavailable
signed-in interaction checks as limitations after successful shipping.

Headless CLI final responses contain only the JSON result object (optionally fenced), with no
conversational preamble or trailing text; otherwise result validation pauses the worker.

Use `--drain` to finish active work and stop new claims. `--interrupt` pauses uncertain work.
Explicit Codex quota exhaustion retries hourly with heartbeats and no idle model calls. Other
failures pause for review. Inspect state, artifacts and shipping/notification receipts before
`resume` or `requeue`.

After setup, check the queue URL, repository, `serviceInstalled`, `worker.running`, `worker.ready`
and recent `worker.lastWaitContact` in `status`; `started` alone is not readiness. Then end the
setup AI turn normally. See
[worker recovery](worker.md#pause-stop-and-explicit-recovery).
