"""Measure what a MasterBuilder task actually cost, and print the body to complete it with.

    cd webapp
    python masterbuilder\\tools\\task_spend.py <session_id> <started_iso_utc> [<ended_iso_utc>]

A worker's model usage is recorded locally, per session, in `~/.copilot/session-store.db`. This sums
it over the window a task was held and converts it: **1 AIU = 1 Azure AI Credit = 1 cent**, so
``credits = total_nano_aiu / 1e9`` and ``usd = credits * 0.01``.

**Why this lives in the repository.** The same measurement previously existed only as a loose script
on one machine, with the store path hard-coded into it — and every agent that could not find it
completed its tasks reporting nothing at all. That is not a cosmetic gap: with no reported spend the
queue falls back to pricing a task by **wall-clock time** at a flat $/hour, which is a different
quantity, not an approximation of the same one. Measured on a real task: reported $1.91 against an
actual $10.79, because most of the wall clock was CI and deploys rather than model calls.

So the output is deliberately the *exact JSON body* for ``POST /api/tasks/{id}/complete``. There is no
arithmetic left for a worker to get wrong, and no reason to send nothing.

Read-only: the CLI is writing to this database while we read it.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

#: 1 AI Unit (AIU) == 1 Azure AI Credit == 1 cent.
NANO_PER_AIU = 1_000_000_000
USD_PER_CREDIT = 0.01


def store_path() -> Path:
    """Find the session store. Resolved, never pasted — this path is per-user by construction.

    ``COPILOT_SESSION_STORE`` wins so a different machine or a test can point it elsewhere; otherwise
    it is ``~/.copilot/session-store.db``, which is where the CLI puts it for whoever is logged in.
    A hard-coded ``C:\\Users\\<somebody>`` is how the previous copy of this script became unusable for
    everyone except its author.
    """
    override = os.environ.get("COPILOT_SESSION_STORE", "").strip()
    if override:
        return Path(override)
    return Path.home() / ".copilot" / "session-store.db"


def measure(session_id: str, started: str, ended: str | None = None,
            path: Path | None = None) -> dict:
    """Sum one session's model usage over a window."""
    ended = ended or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    db = path or store_path()
    if not db.exists():
        raise FileNotFoundError(
            f"session store not found at {db}. Set COPILOT_SESSION_STORE if it lives elsewhere."
        )
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        calls, nano, tin, tout = conn.execute(
            """
            SELECT COUNT(*),
                   COALESCE(SUM(total_nano_aiu), 0),
                   COALESCE(SUM(input_tokens), 0),
                   COALESCE(SUM(output_tokens), 0)
            FROM assistant_usage_events
            WHERE session_id = ? AND created_at >= ? AND created_at <= ?
            """,
            (session_id, started, ended),
        ).fetchone()
        by_model = conn.execute(
            """
            SELECT model, COUNT(*), COALESCE(SUM(total_nano_aiu), 0),
                   COALESCE(SUM(input_tokens + output_tokens), 0)
            FROM assistant_usage_events
            WHERE session_id = ? AND created_at >= ? AND created_at <= ?
            GROUP BY model ORDER BY 3 DESC
            """,
            (session_id, started, ended),
        ).fetchall()
    finally:
        conn.close()

    credits = nano / NANO_PER_AIU
    tokens = int(tin) + int(tout)
    models = [
        {"model": model, "calls": count, "credits": round(n / NANO_PER_AIU, 2),
         "tokens": int(tok)}
        for model, count, n, tok in by_model
    ]
    return {
        "sessionId": session_id,
        "startedAt": started,
        "endedAt": ended,
        "calls": int(calls),
        "credits": round(credits, 2),
        "usd": round(credits * USD_PER_CREDIT, 4),
        "tokensUsed": tokens,
        "inputTokens": int(tin),
        "outputTokens": int(tout),
        "byModel": models,
        # Exactly what to POST. A window with no rows reports zero rather than nothing: "0" is a
        # measurement, and a missing field is understood as "not reported" and silently re-estimated.
        "completeBody": {
            "creditsUsed": round(credits, 2),
            "tokensUsed": tokens,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session_id", help="the last path segment of your session-state folder")
    parser.add_argument("started", help="when you claimed the task, ISO-8601 UTC (…Z)")
    parser.add_argument("ended", nargs="?", help="defaults to now")
    parser.add_argument("--agent-id", help="include agentId in completeBody, so the model is recorded")
    parser.add_argument("--body-only", action="store_true",
                        help="print only the JSON body for POST /complete")
    args = parser.parse_args()

    try:
        result = measure(args.session_id, args.started, args.ended)
    except (FileNotFoundError, sqlite3.Error) as exc:
        print(f"task_spend: {exc}", file=sys.stderr)
        return 1

    if args.agent_id:
        result["completeBody"]["agentId"] = args.agent_id
    payload = result["completeBody"] if args.body_only else result
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
