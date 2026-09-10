# MasterBuilder worker — operator guide

The worker is a standalone **Python 3 standard-library supervisor**. It owns registration,
long-poll reconnects, durable task handoff, fenced heartbeats and finalization. It invokes an
operator-configured AI adapter only after claiming work. The setup AI can end once the independently
supervised worker is listening; each task AI ends after writing its result.

Use [agent.md](agent.md) for the small bootstrap, [execute.md](execute.md) for task obligations,
and [api.md](api.md) §2 for managed protocol 1. Neither this manual nor the API reference is a
mandatory pre-read for every task.

## Prerequisites and configuration

Install Python 3, Git and an authenticated noninteractive agent launcher before service setup.
Use a trusted repository checkout. Do **not** pull `main`, overwrite `.env`, copy a golden env
file, or install the full Flask app dependencies just to wait. The worker is invoked as a script
so importing the MasterBuilder Flask package is unnecessary.

Start from `webapp/masterbuilder/worker/config.example.json`. Copy it to an operator-owned
location outside disposable task worktrees, replace every placeholder and keep it uncommitted.
The configuration contains paths and routing, **not credentials**:

```json
{
  "baseUrl": "https://appbunker.org/masterbuilder",
  "agentId": "host-builder-one",
  "name": "Host builder one",
  "model": "REPLACE_WITH_ACTUAL_MODEL",
  "repoPath": "/absolute/path/to/prototype",
  "gitRef": "origin/main",
  "gitRemote": "origin",
  "gitPinned": false,
  "gitTimeoutSeconds": 120,
  "stateDir": "/absolute/private/masterbuilder-state",
  "workspacesDir": "/absolute/private/masterbuilder-workspaces",
  "envFile": "/absolute/path/to/prototype/.env",
  "agentCommand": ["/absolute/path/to/noninteractive-adapter"],
  "executionTimeoutSeconds": 7200,
  "heartbeatSeconds": 20,
  "httpTimeoutSeconds": 30,
  "waitSeconds": 120
}
```

| Field | Rules |
| --- | --- |
| `baseUrl` | HTTPS MasterBuilder base URL, with `/masterbuilder`; HTTP allowed only on loopback for tests |
| `agentId` | Stable, unique per worker; 1–128 letters, digits, underscores or hyphens |
| `name`, `model` | Non-empty display name and **actual adapter model routing key** |
| `repoPath` | Existing trusted repository, absolute path |
| `gitRef` | Tracking remote branch, default `origin/main`; fetched after each claim |
| `gitRemote` | Configured Git remote name, default `origin`; must match the tracking ref prefix |
| `gitPinned` | Default `false`; explicitly set `true` only with a full local commit ID as `gitRef` |
| `gitTimeoutSeconds` | Positive per-command preparation timeout, default 120; heartbeats continue during Git work |
| `stateDir` | Private durable absolute path outside the repository and disposable workspaces |
| `workspacesDir` | Absolute task-worktree parent outside the configured repository |
| `envFile` | Optional explicitly selected **existing** repo-root env file, absolute path |
| `agentCommand` | Non-empty argument array; resolve installed executable paths, not shell syntax |
| `executionTimeoutSeconds` | Required positive finite watchdog limit; 7200 is the example, not an idle budget |
| `heartbeatSeconds` | Positive, at most 60; default 20 |
| `httpTimeoutSeconds` | Positive request timeout; default 30; long polls account for their wait window |
| `waitSeconds` | Positive, at most 170; default 120 |

During execution the effective heartbeat is the minimum of configured `heartbeatSeconds`, half
the server's `agentHeartbeatTimeoutSeconds`, and half its `taskHeartbeatIntervalSeconds`.
`status.executionHeartbeatSeconds` reports the chosen interval. Defaults of 20/120/600 seconds
produce a 20-second heartbeat, not a 600-second task-interval wait.

The token comes from process environment `MASTERBUILDER_API_TOKEN`, or the explicitly selected
`envFile`. Never put it in arguments, logs, a service template or committed configuration. Protect
the existing env file, state, artifacts and service account with filesystem permissions. Ensure
the service account can read credentials and use the authenticated launcher; your interactive
terminal's environment/keychain access is not automatically inherited by a service.

The worker never guesses a model from a CLI name, the queue or an AI's self-description. Configure
the adapter to run exactly `model`; do not register a convenient model label while running another.
Do not change a worker identity/model/state directory while it holds a claim or a pending acquisition.
An empty wait can leave a durable `waiting` request with `task:null`: stop the service, recover that
claim's lease and explicitly release it before changing configuration. Cancellation is fenced
against an outstanding poll, which cannot acquire work after the request becomes `released`.

After each durable claim, tracking mode fetches the configured branch into a task-specific ref,
resolves its commit and creates the task worktree from that immutable commit. It does not checkout,
reset or advance the operator's branch. A later task therefore sees earlier merged changes without
any idle Git work or AI-driven repository refresh. `gitPinned: true` deliberately disables fetching
and requires the full commit ID to exist locally; this is for an explicitly pinned task source.
Git preparation is noninteractive, bounded, lease-renewing and process-tree monitored like execution.

## Adapter contract

`agentCommand` is passed as argv, without `shell=True`. The worker does not interpolate task text
or provide generic command placeholders. An adapter may wrap any installed, authenticated,
noninteractive launcher, but the operator must verify its own launch and exit behavior.

The subprocess runs in the isolated task worktree and receives:

- `MB_TASK_FILE`: absolute JSON task packet path.
- `MB_PROMPT_FILE`: absolute pinned execution-contract path.
- `MB_RESULT_FILE`: absolute UTF-8 JSON output path.

It also receives `MB_WORKSPACE`, `MB_MODEL` and `MB_TASK_ID`. No task arguments are appended to
`agentCommand`. The supervisor strips `MASTERBUILDER_API_TOKEN` from the subprocess environment
and any task-worktree root `.env` copied from the explicitly configured file. That copy happens
only after `git check-ignore` confirms the worktree-root `.env` is ignored.

The adapter must pass those inputs to the actual task AI, including attachment paths, and ensure
the AI writes the result before exiting. It must not return success while a detached agent is still
making changes. A successful exit requires a `completed` result with non-empty `report`, `prUrl`,
`mergeCommit`, `deploymentUrl` and `liveUrl`. URLs must use HTTPS and the merge commit must be a
full 40–64 hexadecimal ID. `blocked`/`failed`, missing output, a watchdog expiry
or a nonzero exit pauses the worker. Optional usage fields are measured only.

The supervisor hydrates task attachments to generated local filenames; the packet preserves their
original name, MIME type and size without putting base64 blobs into the prompt. The AI must
actually inspect each file. Treat logs/artifacts as private task content.
HTTP responses are capped at 64 MiB: the task API's 20 MiB attachment allowance can exceed
53 MiB in JSON because images are base64-encoded in both `files` and legacy `pictures`.

Worker diagnostics rotate `worker.log` at 256 KiB with two backups. Adapter stdout/stderr are
discarded, not retained as an unbounded or potentially secret-filled log. If the adapter needs
diagnostics, it must explicitly maintain bounded private files and name them in its result.
Task artifacts (`task.json`, `execute.md`, `result.json`, attachments) and isolated worktrees are
retained for recovery; review before cleaning them up. The worker's private `state.json` and OS
lock must never be shared across identities or discarded as routine cleanup.

**Shell access alone is insufficient.** A host-only chat without a noninteractive launcher or wake
API cannot be resumed by this Python process. Report that host as unsupported rather than claiming
unattended compatibility. Test a real configured adapter on an isolated task before relying on it;
a fake-adapter test proves the protocol, not compatibility with every AI CLI.

## Launch and readiness

From the checkout:

```text
python3 webapp/masterbuilder/worker/worker.py run --config <absolute-config-path>
python3 webapp/masterbuilder/worker/worker.py status --config <absolute-config-path>
```

Foreground `run` is for development. A setup AI's attached background command may die when its
host exits; it is **not** the unattended installation. Use the resolved absolute Python executable,
worker script and config paths in an OS service.

`status` reports `running`, `ready`, `state`, worker `pid`, `adapterPid`, `requestId`, `claim`,
contact/error timestamps, `executionStage` and timeout information. `ready` requires a recent
successful wait in **this process**, not a stale checkpoint from a prior run. Readiness means a
successful registration **and a real wait contact**, no unresolved error, and expected claim
state. A running PID or an empty ready queue alone proves neither readiness nor idleness.

States are `starting`, `waiting`, `preparing`, `executing`, `finalizing`, `paused`, `stopping`, with a durable
`launching` stage before spawn. No adapter starts
while waiting, backing off or checking instructions. Empty windows reconnect in Python; bounded
backoff handles capacity/transient faults. Authentication/configuration faults pause visibly.
Protocol mismatch refuses unsafe legacy fallback.
Execution instructions are fetched only after a claim and pinned by version and SHA-256 for that
attempt; idle instruction-version checks do not fetch a task prompt or invoke an AI.

### Independent OS supervision

Choose the host's native manager and configure **restart on failure**, not a scheduled AI session:

Templates live in `webapp/masterbuilder/worker/services/`: `com.appbunker.masterbuilder.plist`,
`masterbuilder.service` and `masterbuilder-task.xml`. Replace their paths, account/label and
configuration placeholders before installation; they are examples, not auto-installed services.

| Host | Service recipe |
| --- | --- |
| macOS | A launchd LaunchAgent with absolute `ProgramArguments` for Python, script, `run`, `--config`, config path; `RunAtLoad` and restart policy; private stdout/stderr paths. Load with `launchctl bootstrap gui/<uid> <plist>` and inspect with `launchctl print gui/<uid>/<label>`. A user LaunchAgent is tied to login; use an appropriately configured system service for logged-out operation. |
| Linux | A systemd user unit with absolute `ExecStart`, trusted `WorkingDirectory`, `Restart=on-failure` and `RestartSec`; enable/start with `systemctl --user enable --now <unit>`. Inspect with `systemctl --user status <unit>` and the journal. Logged-out operation requires administrator-approved user lingering or a system service. |
| Windows | A Task Scheduler task whose action is the installed Python executable with the worker script, `run --config` and quoted absolute paths as arguments. Run under the authenticated worker account, trigger at startup/logon, restart on failure, prohibit parallel instances and disable the default execution time limit. Choose “run whether user is logged on or not” only when credentials and launcher access support it. |

Do not hardcode versioned application-bundle executable paths; resolve installed executables.
Keep secrets out of exported service definitions. Provision required environment/credential access
through the host's private configuration. OS process restart does not override a persisted pause.

Verify native service status **and** worker wait contact before ending setup. Then test closing the
setup session without losing service, deliberate supervisor failure/restart, and explicit stop
without duplicate execution. These require validation on the actual target OS; a checked-in recipe
does not establish that they were exercised. Machine sleep or power loss still stops listening.

## Pause, stop and explicit recovery

No automatic AI retries are enabled. A crash after handoff intent, invalid/missing result, uncertain
ownership, expired managed execution or ambiguous notification remains paused across restarts.
The claim stays out of the ready fleet until an operator decides.

1. Read `status`, task artifacts/logs and server claim state. Inspect actual PR, merge, deployment
   and notification evidence; work may already have shipped.
2. Stop/disable the native service so restart policy cannot race recovery, and request graceful
   shutdown if the worker is still running:

   ```text
   python3 webapp/masterbuilder/worker/worker.py stop --config <absolute-config-path>
   ```

3. Confirm the worker lock is released and its adapter/descendants are stopped. `stop` persists
   its request in `stop.json`, so an OS restart does not silently undo it. It requests
   shutdown; it is not permission to assume a child exited. Never delete state or clear a PID
   solely because it is inconvenient. Recovery refuses unresolved child processes.
4. Choose one explicit operation, with the worker stopped:

   ```text
   python3 webapp/masterbuilder/worker/worker.py resume --config <absolute-config-path>
   python3 webapp/masterbuilder/worker/worker.py requeue --config <absolute-config-path>
   ```

   `resume` rotates the server generation: without a receipt it authorizes another task attempt
   (`claimed`); with a known receipt it resumes only `finalizing`, using `claim.report` without
   rerunning AI or resending mail. Finalization recovery requires the retained, validated local
   result and a report matching canonical `claim.report`; do not reconstruct missing shipping
   evidence from assumptions. An `unknown`/`sending` receipt refuses with `409`.
   For idle `waiting` with no task, local `resume` instead reuses the same acquisition request ID;
   it neither creates a held task nor rotates a task lease.
   `requeue` releases a paused task back to ready work, or cancels a pending `waiting` request with
   no task. A released no-task request remains a replay tombstone, not an orphan to delete.
   Idle requeue confirms fenced release before using a new request ID; recovery safely retires a
   released tombstone even when its task is null.
   For a startup pause with no claim, recovery
   clears the local error after configuration is fixed. These commands do not start an AI themselves.
5. Re-enable/start the native service and verify its state. Preserve previous worktrees and evidence
   until the outcome is confirmed; do not silently delete unpushed work.

An interrupted launch can leave no recorded child PID; on Windows a surviving process tree may
also be uncertain. After independently verifying that **all** adapter descendants have stopped,
an operator may use `resume --confirm-child-stopped` or `requeue --confirm-child-stopped` with
the same `--config` argument. Never add this flag by default or treat it as a termination command.
A known-live POSIX process group blocks recovery even with confirmation. Normally stopped,
failed or timed-out children that the supervisor verified as reaped need no confirmation flag.

Windows launches the adapter suspended and assigns it to a kill-on-close Job Object before it
runs, containing descendants for shutdown. This Windows path was not exercised on macOS;
local fake-adapter tests and launchd syntax validation do not establish Windows service behavior.

For unknown email outcomes, inspect the journaled receipt and provider delivery evidence first.
ACS `accepted` is not `delivered`; never blindly resend or use another mail tool. Definite
`failed`, `unavailable` or `no_recipient` receipts may finalize a shipped task with that outcome
recorded; they do not trigger another email or AI call. A generation
resume is not permission to duplicate a notification or completed deployment. If the journal
cannot safely resolve the outcome, keep the task paused for an operator rather than editing
database rows or local checkpoints to bypass safeguards.

## Rollout and limits

Deploy protocol 1 before starting managed clients. Pilot one configured adapter and independently
supervised service. Retire its corresponding old AI automation only after existing held work
finishes and replacement listening is verified. `mb-wait.ps1` is a deprecated bounded legacy
fallback, not another implementation to paste into prompts.

Until then, keep the existing legacy bounded waiter/scheduler operating. Publication of version 15
does not authorize shutting down the old fleet, and legacy fallback is not token-free. No
`copilot`, `claude` or `codex` launcher was available on this setup's PATH; the generic implementation
does not establish a working real adapter. The operator must select/authenticate a launcher and
approve its service configuration. The real service pilot is deferred; do not automatically install
a service or deploy as a substitute for that missing configuration.

Normal idle operation guarantees **zero AI invocations**, not a universal token count. Setup,
actual task calls and mandatory host/repository prompt injection still cost tokens; historical
`AGENTS.md` cannot be bypassed by shorter docs. Idle has no deadline, but execution is bounded.
Durable dispatch and fencing do not promise exactly-once arbitrary external effects; ambiguous
outcomes require review. Never test dispatch against a production/shared queue with synthetic work.
