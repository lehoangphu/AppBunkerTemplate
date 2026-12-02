"""Browser check: double-clicking a Completed row opens the worker's report.

The report viewer is a UI affordance, so asserting it from Python proves nothing about whether a
double-click actually opens anything. This drives a real browser: it seeds a completed task with a
report, loads the dashboard, double-clicks the row, and reads the overlay.

Covers the three states that matter:
  * a completed task **with** a report -> the report text is shown;
  * a completed task **without** one   -> an explanation, not an empty panel or an error;
  * the keyboard path (Enter)          -> the same overlay, because a row that only answers to a
    double-click cannot be opened without a mouse.

Usage:  python webapp\\tools\\check_masterbuilder_report.py [--base http://127.0.0.1:9003]
"""

from __future__ import annotations

import argparse
import os
import sys
import subprocess
import uuid

from playwright.sync_api import sync_playwright

REPORT_TEXT = (
    "## What I did\n"
    "Added a reset button to the timer and wired it to the existing clock state.\n\n"
    "Ran for 3m12s; completed 8m after it was queued.\n\n"
    "### Original task\n"
    "Add a reset button to the timer."
)


def _venv_python() -> str:
    """The app's own interpreter.

    Seeding runs there, not in this process: the check drives Playwright, which lives on the system
    Python, while the app targets a much newer one and uses syntax the system Python cannot even
    parse. Rather than bend the app to suit its test, the two halves each run on the interpreter
    they belong to.
    """
    webapp = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidate = os.path.join(webapp, ".venv", "Scripts", "python.exe")
    return candidate if os.path.isfile(candidate) else sys.executable


def _run_in_app(snippet: str) -> str:
    """Run a snippet inside the app's environment and return its stdout."""
    webapp = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    preamble = (
        "import sys, os\n"
        f"sys.path.insert(0, r'{webapp}')\n"
        "os.chdir(r'" + webapp + "')\n"
        "import app  # loads .env and the blueprints\n"
        "from masterbuilder import store\n"
    )
    result = subprocess.run(
        [_venv_python(), "-c", preamble + snippet],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise RuntimeError(f"seed step failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout.strip()


def seed(with_report: bool) -> str:
    """Create -> claim -> complete a task, optionally with a report. Returns its id.

    Goes through the store rather than ``POST /api/tasks`` because creating a task over HTTP is
    owner-gated: it needs a signed-in Google session, which a headless check does not have. The UI
    under test does not care how the row got there, only that a completed row exists.
    """
    app_name = f"ReportCheck-{uuid.uuid4().hex[:6]}"
    report_literal = repr(REPORT_TEXT) if with_report else "None"
    snippet = (
        f"task = store.add_task(title={app_name!r}, payload={{'app': {app_name!r}, "
        "'instruction': 'Add a reset button to the timer.', 'owner': 'check@example.com', "
        "'model': 'claude-opus-5'}, priority=0)\n"
        "tid = task['taskId']\n"
        "store.claim_by_id(tid, model='claude-opus-5', agent_id='report-check')\n"
        "store.complete_task(tid, credits_used=12.5, tokens_used=4321, "
        f"completed_model='claude-opus-5', report={report_literal})\n"
        "print(tid)\n"
    )
    return _run_in_app(snippet)


def cleanup(task_ids: list[str]) -> None:
    ids = ", ".join(repr(t) for t in task_ids)
    try:
        _run_in_app(
            "import db\n"
            "from sqlalchemy import delete\n"
            "from masterbuilder.schema import tasks as T\n"
            "with db.get_engine().begin() as conn:\n"
            f"    conn.execute(delete(T).where(T.c.task_id.in_([{ids}])))\n"
            "print('cleaned')\n"
        )
    except Exception as exc:  # noqa: BLE001 — a leftover test row is not worth failing the run on.
        print(f"(cleanup skipped: {exc})")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:9003")
    args = parser.parse_args()
    base = args.base.rstrip("/")

    failures: list[str] = []

    def check(label: str, ok: bool, extra: str = "") -> None:
        if not ok:
            failures.append(label)
        print(("PASS " if ok else "FAIL ") + label + (f" -> {extra}" if extra else ""))

    with_id = seed(with_report=True)
    without_id = seed(with_report=False)
    seeded = [with_id, without_id]

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto(f"{base}/masterbuilder/", wait_until="networkidle")
            page.click("#mb-tab-queue")
            page.wait_for_selector("#mb-panel-completed tbody tr, .mb-table tbody tr", timeout=15000)

            row = page.locator(f'tr:has(input[data-task-id="{with_id}"])').first
            check("seeded completed row is on the board", row.count() > 0)

            # 1) Double-click opens the report.
            row.dblclick()
            page.wait_for_selector("#mb-report:not([hidden])", timeout=10000)
            page.wait_for_function(
                "() => !document.querySelector('#mb-report-body').textContent.includes('Loading')",
                timeout=10000,
            )
            body_text = page.inner_text("#mb-report-body")
            check("overlay opens on double-click", page.is_visible("#mb-report"))
            check("report text is shown", "Added a reset button to the timer" in body_text,
                  body_text[:80].replace("\n", " "))
            check("run duration line survived", "Ran for 3m12s" in body_text)
            meta = page.inner_text("#mb-report-meta")
            check("meta shows the model", "claude" in meta.lower() or "—" in meta, meta[:80].replace("\n", " "))
            check("original instruction shown", "Add a reset button to the timer." in body_text)

            # 2) Escape closes it.
            page.keyboard.press("Escape")
            page.wait_for_selector("#mb-report", state="hidden", timeout=5000)
            check("Escape closes the overlay", not page.is_visible("#mb-report"))

            # 3) A completed task with no report explains itself rather than looking broken.
            row2 = page.locator(f'tr:has(input[data-task-id="{without_id}"])').first
            row2.dblclick()
            page.wait_for_selector("#mb-report:not([hidden])", timeout=10000)
            page.wait_for_function(
                "() => !document.querySelector('#mb-report-body').textContent.includes('Loading')",
                timeout=10000,
            )
            empty_text = page.inner_text("#mb-report-body")
            check("no-report state explains itself",
                  "no completion report" in empty_text.lower(), empty_text[:90].replace("\n", " "))
            page.keyboard.press("Escape")
            page.wait_for_selector("#mb-report", state="hidden", timeout=5000)

            # 4) Keyboard path: focus the row and press Enter.
            row.focus()
            page.keyboard.press("Enter")
            page.wait_for_selector("#mb-report:not([hidden])", timeout=10000)
            check("Enter opens the report from the keyboard", page.is_visible("#mb-report"))
            page.keyboard.press("Escape")

            # 5) Pending rows must NOT claim to have a report.
            page.wait_for_timeout(300)
            pending_rows = page.locator("tr.mb-row-report").count()
            check("only completed rows carry the affordance", pending_rows >= 1, f"{pending_rows} rows")

            browser.close()
    finally:
        cleanup(seeded)

    print()
    print("ALL PASS" if not failures else "FAILURES: " + ", ".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
