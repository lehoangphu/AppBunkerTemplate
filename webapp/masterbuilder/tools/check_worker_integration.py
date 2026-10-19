"""Run the actual worker against the actual Flask protocol with a fake task adapter.

All Git repositories, queue rows and credentials are disposable fixtures. No AI,
email, production database or deployment is contacted.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.serving import WSGIRequestHandler, make_server

from check_worker_protocol import ProtocolChecks

WORKER = Path(__file__).resolve().parents[1] / "worker" / "worker.py"
TEMPLATES = Path(__file__).resolve().parents[2] / "templates"


class QuietHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        pass


class IntegrationChecks(ProtocolChecks):
    # Use the isolated backend fixture, not its individual protocol test methods.
    def setUp(self):
        super().setUp()
        self.app.template_folder = str(TEMPLATES)
        self.root = Path(self.directory.name)
        self.repo = self.root / "fixture repo"
        self.repo.mkdir()
        (self.repo / ".gitignore").write_text(".env\n", encoding="utf-8")
        (self.repo / "README.md").write_text("Disposable worker integration fixture.\n", encoding="utf-8")
        helper = self.repo / "webapp" / "masterbuilder" / "worker" / "ship.py"
        helper.parent.mkdir(parents=True)
        helper.write_bytes((WORKER.with_name("ship.py")).read_bytes())
        (self.repo / ".env").write_text(
            "MASTERBUILDER_API_TOKEN=test-worker-token\nFIXTURE_VALUE=local\n", encoding="utf-8"
        )
        for args in (["init", "-q", "-b", "main"], ["add", "."],
                     ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                      "commit", "-qm", "Worker fixture"]):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        self.original_head = subprocess.check_output(
            ["git", "-C", str(self.repo), "rev-parse", "HEAD"], text=True,
        ).strip()
        self.remote = self.root / "remote.git"
        subprocess.run(["git", "clone", "--bare", str(self.repo), str(self.remote)],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "remote", "add", "origin", str(self.remote)],
                       check=True, capture_output=True)
        self.calls = self.root / "adapter-calls"
        self.mode = self.root / "adapter-mode"
        self.mode.write_text("completed", encoding="utf-8")
        self.adapter = self.root / "fixture_adapter.py"
        self.adapter.write_text(
            "import json, os\nfrom pathlib import Path\n"
            f"calls = Path({str(self.calls)!r})\n"
            f"mode = Path({str(self.mode)!r}).read_text().strip()\n"
            "assert 'MASTERBUILDER_API_TOKEN' not in os.environ\n"
            "assert 'MASTERBUILDER_API_TOKEN' not in Path('.env').read_text()\n"
            "if os.environ['MB_TASK_ID'] == 'task2': assert Path('after-first-task').exists()\n"
            "packet = json.loads(Path(os.environ['MB_TASK_FILE']).read_text())\n"
            "with calls.open('a') as handle: handle.write(os.environ['MB_TASK_ID'] + '\\n')\n"
            "result = dict(status=mode, report='Fixture task evidence, not a real deployment.',\n"
            "prUrl='https://example.test/pr/1', mergeCommit='a'*40,\n"
            "deploymentUrl='https://example.test/deploy/1', liveUrl='https://example.test/app')\n"
            "Path(os.environ['MB_RESULT_FILE']).write_text(json.dumps(result))\n",
            encoding="utf-8",
        )
        self.server = make_server("127.0.0.1", 0, self.app, threaded=True, request_handler=QuietHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.email_patch = patch("masterbuilder.mailer.is_configured", return_value=False)
        self.email_patch.start()
        self.addCleanup(self.email_patch.stop)
        self.config = self.root / "worker-config.json"
        self.config.write_text(json.dumps({
            "baseUrl": f"http://127.0.0.1:{self.server.server_port}/masterbuilder",
            "agentId": "integration-worker", "name": "Fixture", "model": "test-model",
            "repoPath": str(self.repo), "stateDir": str(self.root / "state"),
            "workspacesDir": str(self.root / "workspaces"), "envFile": str(self.repo / ".env"),
            "agentCommand": [sys.executable, str(self.adapter)], "gitRef": "origin/main",
            "executionTimeoutSeconds": 20, "heartbeatSeconds": 1,
            "httpTimeoutSeconds": 5, "waitSeconds": 1,
        }), encoding="utf-8")
        self.process = None
        self.log = (self.root / "worker.log").open("w+")
        self.addCleanup(self.log.close)
        self.addCleanup(self.stop_worker)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def cli(self, action):
        result = subprocess.run(
            [sys.executable, str(WORKER), action, "--config", str(self.config)],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return json.loads(result.stdout or "{}")

    def start_worker(self):
        self.process = subprocess.Popen(
            [sys.executable, str(WORKER), "run", "--config", str(self.config)],
            stdout=self.log, stderr=self.log,
            env={**os.environ, "PYTHON_DOTENV_DISABLED": "1"},
        )

    def stop_worker(self):
        if self.process is not None and self.process.poll() is None:
            self.cli("stop")
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait(timeout=5)
                self.fail("Worker did not honor its stop request.")

    def await_condition(self, predicate, timeout=20):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            if predicate():
                return
            if self.process and self.process.poll() is not None:
                break
            time.sleep(0.1)
        self.log.flush()
        self.log.seek(0)
        self.fail("Worker condition timed out: " + self.log.read() +
                  "; status=" + repr(self.cli("status")))

    def invocation_count(self):
        return len(self.calls.read_text().splitlines()) if self.calls.exists() else 0

    def test_actual_worker_handles_two_tasks_then_waits(self):
        from masterbuilder import store

        self.start_worker()
        self.await_condition(lambda: self.cli("status").get("ready"))
        time.sleep(2.1)
        self.assertEqual(self.invocation_count(), 0)
        self.task()
        self.await_condition(lambda: store.get_task("task1")["status"] == "done")
        publisher = self.root / "publisher"
        subprocess.run(["git", "clone", str(self.remote), str(publisher)], check=True, capture_output=True)
        (publisher / "after-first-task").write_text("An earlier task was deployed.\n", encoding="utf-8")
        for args in (["add", "after-first-task"],
                     ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                      "commit", "-qm", "Earlier task"], ["push", "origin", "HEAD:main"]):
            subprocess.run(["git", "-C", str(publisher), *args], check=True, capture_output=True)
        self.task("task2")
        self.await_condition(lambda: store.get_task("task2")["status"] == "done")
        self.await_condition(lambda: self.cli("status").get("state") == "waiting")
        time.sleep(2.1)
        self.assertEqual(self.invocation_count(), 2)
        self.assertIsNone(self.process.poll())
        self.assertEqual(store.queue_snapshot()["managedPaused"], 0)
        head = subprocess.check_output(["git", "-C", str(self.repo), "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(head, self.original_head)

    def test_failed_adapter_stays_paused_until_explicit_requeue(self):
        from masterbuilder import store

        self.mode.write_text("failed", encoding="utf-8")
        self.start_worker()
        self.await_condition(lambda: self.cli("status").get("ready"))
        self.task()
        self.await_condition(lambda: store.get_task("task1")["workerState"] == "paused")
        time.sleep(2.1)
        self.assertEqual(self.invocation_count(), 1)
        self.assertEqual(store.queue_snapshot()["managedPaused"], 1)
        self.stop_worker()
        self.start_worker()
        self.await_condition(lambda: self.cli("status").get("state") == "paused")
        time.sleep(1.1)
        self.assertEqual(self.invocation_count(), 1)
        self.stop_worker()
        self.cli("requeue")
        self.mode.write_text("completed", encoding="utf-8")
        self.start_worker()
        self.await_condition(lambda: store.get_task("task1")["status"] == "done")
        self.assertEqual(self.invocation_count(), 2)


if __name__ == "__main__":
    suite = unittest.TestSuite(
        IntegrationChecks(name) for name in (
            "test_actual_worker_handles_two_tasks_then_waits",
            "test_failed_adapter_stays_paused_until_explicit_requeue",
        )
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(not result.wasSuccessful())
