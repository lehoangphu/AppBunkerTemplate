"""Guard the small bootstrap and versioned one-task execution contract.

Usage: python webapp/masterbuilder/tools/check_agent_doc_version.py [--against HEAD]
Both agent.md and execute.md changes require a strictly increasing bootstrap version.
This check is local-only: it never imports the web app or contacts a queue.
"""

from __future__ import annotations

import argparse
import re
import runpy
import subprocess
import sys
from pathlib import Path

DOC_REPO_PATH = "webapp/masterbuilder/docs/agent.md"
EXECUTE_REPO_PATH = "webapp/masterbuilder/docs/execute.md"
VERSION_RE = re.compile(r"^\*\*Instructions version:\s*(\d+)\*\*", re.MULTILINE)
MAX_BYTES = 4000
MAX_WORDS = 600
ROOT_DOC_PATH = "AGENTS.md"
ROOT_MAX_BYTES = 12 * 1024
ROOT_MAX_WORDS = 1500
INVENTORY_PATH = "docs/engineering/README.md"


def parse_version(text: str) -> int:
    match = VERSION_RE.search(text or "")
    return int(match.group(1)) if match else 0


def body(text: str) -> str:
    return VERSION_RE.sub("", text or "").strip()


def committed(ref: str, path: str = DOC_REPO_PATH) -> str | None:
    try:
        out = subprocess.run(
            ["git", "show", f"{ref}:{path}"],
            cwd=Path(__file__).resolve().parents[3],
            capture_output=True,
            check=False,
        )
    except OSError:
        return None
    return out.stdout.decode("utf-8") if out.returncode == 0 else None


def contract_errors(current: str, execution: str, repo_root: Path) -> list[str]:
    errors = []
    if len(current.encode("utf-8")) > MAX_BYTES or len(current.split()) > MAX_WORDS:
        errors.append(f"agent.md exceeds {MAX_BYTES} UTF-8 bytes or {MAX_WORDS} words")
    version = parse_version(current)
    if version <= 0:
        errors.append("agent.md needs '**Instructions version: N**'")
    if f"instructions version **{version}**" not in execution:
        errors.append("execute.md must identify the same instructions version")
    worker = "webapp/masterbuilder/worker/worker.py"
    fleet = "webapp/masterbuilder/worker/fleet.py"
    for command in ("python webapp/masterbuilder/worker/fleet.py doctor",
                    "python webapp/masterbuilder/worker/fleet.py up --pool",
                    "python webapp/masterbuilder/worker/fleet.py status --json",
                    "python webapp/masterbuilder/worker/fleet.py scale --pool",
                    "python webapp/masterbuilder/worker/fleet.py stop --pool"):
        if command not in current:
            errors.append(f"missing maintained fleet command: {command}")
    for filename in ("worker.md", "execute.md"):
        if f"]({filename})" not in current:
            errors.append(f"missing bootstrap link to {filename}")
        if not (repo_root / DOC_REPO_PATH).with_name(filename).is_file():
            errors.append(f"missing linked document {filename}")
    for target in (worker, fleet, "webapp/masterbuilder/worker/ship.py"):
        if not (repo_root / target).is_file():
            errors.append(f"missing launch target {target}")
    fences = re.findall(r"^```([^\n]*)", current, re.MULTILINE)
    if any(language not in ("", "text") for language in fences):
        errors.append("bootstrap code fences must contain commands, not an inline implementation")
    required = {
        "task-only launch": "only after a durable claim",
        "no idle model calls": "zero ai calls",
        "no automatic retry": "ai retry happens automatically",
        "independent supervision": "os supervision",
        "setup termination": "end the setup ai turn normally",
    }
    normalized = " ".join(current.replace("**", "").lower().split())
    errors.extend(label for label, text in required.items() if text not in normalized)
    for obsolete in ("rearm", "re-arm", "scheduledworker", "idle budget",
                     "replacement scheduled-worker", "maxseconds"):
        if obsolete in normalized:
            errors.append(f"obsolete bootstrap lifecycle: {obsolete}")
    for field in ("MB_TASK_FILE", "MB_PROMPT_FILE", "MB_RESULT_FILE", "completed",
                  "blocked", "failed", "report", "prUrl", "mergeCommit", "deploymentUrl",
                  "liveUrl", "creditsUsed", "tokensUsed"):
        if field not in execution:
            errors.append(f"execution contract missing {field}")
    normalized_root = (repo_root / ROOT_DOC_PATH).read_text(encoding="utf-8")
    if len(normalized_root.encode("utf-8")) > ROOT_MAX_BYTES or len(normalized_root.split()) > ROOT_MAX_WORDS:
        errors.append(f"AGENTS.md exceeds {ROOT_MAX_BYTES} UTF-8 bytes or {ROOT_MAX_WORDS} words")
    for required in ("docs/engineering/app-development.md", "docs/engineering/platform-ui.md",
                     "docs/engineering/database.md", "docs/engineering/deployment.md",
                     "docs/engineering/host-configuration.md", "docs/engineering/services/ai.md",
                     "docs/engineering/services/platform-integrations.md"):
        if not (repo_root / required).is_file() or required not in normalized_root:
            errors.append(f"root reading map is missing {required}")
    for pointer in (".github/copilot-instructions.md", ".agents/rules/prototype.md"):
        path = repo_root / pointer
        if not path.is_file() or "AGENTS.md" not in path.read_text(encoding="utf-8"):
            errors.append(f"cross-runtime instruction pointer is missing or not canonical: {pointer}")
    inventory = repo_root / INVENTORY_PATH
    if not inventory.is_file():
        errors.append("the root instruction extraction inventory is missing")
    elif "## ##" in inventory.read_text(encoding="utf-8"):
        errors.append("the extraction inventory contains duplicated heading markers")
    return errors


def version_errors(current: str, execution: str, previous: str | None,
                   previous_execution: str | None) -> list[str]:
    if previous is None:
        return []
    current_version, previous_version = parse_version(current), parse_version(previous)
    if current_version < previous_version:
        return ["instructions version must not decrease"]
    changed = body(current) != body(previous) or execution != (previous_execution or "")
    if changed and current_version <= previous_version:
        return ["agent.md or execute.md changed without a strictly increasing instructions version"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--against", default="HEAD", help="git ref to compare against (default HEAD)")
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[3]
    try:
        current = (repo_root / DOC_REPO_PATH).read_text(encoding="utf-8")
        execution = (repo_root / EXECUTE_REPO_PATH).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"FAIL  {exc}")
        return 1
    errors = contract_errors(current, execution, repo_root)
    reader = runpy.run_path(str(repo_root / "webapp/masterbuilder/agentdoc.py"))
    if reader["version"]() != parse_version(current):
        errors.append("server document reader does not propagate the bootstrap version")
    errors += version_errors(current, execution, committed(args.against),
                             committed(args.against, EXECUTE_REPO_PATH))
    for error in errors:
        print(f"FAIL  {error}")
    if errors:
        return 1
    print(f"OK    version {parse_version(current)}; bootstrap "
          f"{len(current.encode('utf-8'))} UTF-8 bytes, {len(current.split())} words; "
          f"bootstrap and execution contract checked against {args.against}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
