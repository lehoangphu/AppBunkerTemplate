"""Guard the version and scheduled-worker re-arm contract in ``docs/agent.md``.

A running agent only learns that its instructions moved because the number at the top of the
document changed (see agent.md §3.4 and §11). An edit that forgets the bump therefore ships
silently: every agent already parked on ``/wait`` keeps running the old contract for the rest of its
life, with nothing anywhere to indicate it. That failure is invisible by construction, so it is
worth a check rather than a convention.

Compares the working copy against the last committed copy and fails when the body changed but the
version did not. Ignores the version line itself, so bumping the version is never mistaken for a
body change.

Usage:
    python webapp\\masterbuilder\\tools\\check_agent_doc_version.py [--against <git-ref>]

The lifecycle assertions protect the failure mode where a worker completes a long task, spends only
a token few seconds waiting, and exits with nobody listening. The document must preserve both ways
to stay live: a fresh idle budget in the current session, or an immediately verified replacement.

Exit codes: 0 = fine (or nothing to compare), 1 = version/contract failure.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

DOC_REPO_PATH = "webapp/masterbuilder/docs/agent.md"
VERSION_RE = re.compile(r"^\*\*Instructions version:\s*(\d+)\*\*", re.MULTILINE)
REQUIRED_CONTRACT = {
    "fresh post-task idle budget": "Reset that budget after every completed task.",
    "short probes do not re-arm": "a short probe followed by exit is not a re-arm",
    "replacement worker fallback": "start a replacement scheduled-worker automation/session immediately",
}


def parse_version(text: str) -> int:
    match = VERSION_RE.search(text or "")
    return int(match.group(1)) if match else 0


def body(text: str) -> str:
    """The document minus its version line, so a bump alone never looks like an edit."""
    return VERSION_RE.sub("", text or "").strip()


def committed(ref: str) -> str | None:
    """The doc as of ``ref``, or None when it does not exist there (e.g. first commit)."""
    try:
        out = subprocess.run(
            ["git", "show", f"{ref}:{DOC_REPO_PATH}"],
            capture_output=True,
            check=False,
        )
    except OSError:
        return None
    if out.returncode != 0:
        return None
    return out.stdout.decode("utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--against", default="HEAD", help="git ref to compare against (default HEAD)")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[3]
    current_path = repo_root / DOC_REPO_PATH
    if not current_path.is_file():
        print(f"FAIL  {DOC_REPO_PATH} not found at {current_path}")
        return 1

    current = current_path.read_text(encoding="utf-8")
    current_version = parse_version(current)
    if current_version <= 0:
        print("FAIL  agent.md carries no parseable '**Instructions version: N**' line.")
        return 1

    normalised = " ".join(current.split())
    missing = [label for label, text in REQUIRED_CONTRACT.items() if text not in normalised]
    if missing:
        print("FAIL  agent.md is missing scheduled-worker lifecycle contract: " + ", ".join(missing))
        return 1

    previous = committed(args.against)
    if previous is None:
        print(f"OK    nothing to compare against ({args.against}); version is {current_version}.")
        return 0

    previous_version = parse_version(previous)
    if body(current) == body(previous):
        print(f"OK    agent.md body unchanged vs {args.against} (version {current_version}).")
        return 0

    if current_version == previous_version:
        print(
            "FAIL  agent.md changed but 'Instructions version' is still "
            f"{current_version}.\n"
            "      Every edit that changes what an agent should do must bump it, or agents already\n"
            "      waiting will never re-read the document. See agent.md section 11."
        )
        return 1

    print(f"OK    agent.md changed and version moved {previous_version} -> {current_version}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
