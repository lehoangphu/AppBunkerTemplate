"""Stdlib worker acceptance checks: local fake HTTP, fake adapter, isolated Git.

Run: python3 webapp/masterbuilder/tools/check_worker_runtime.py
No model calls, production queue, service installation, or external dependencies.
"""

import base64
import contextlib
import importlib.util
import json
import logging
import os
from pathlib import Path
import shutil
import socket
import signal
import subprocess
import sys
import threading
import tempfile
import time
import stat
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
import xml.etree.ElementTree as ET

WORKER = Path(__file__).resolve().parents[1] / "worker" / "worker.py"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("standalone_worker", WORKER)
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)

ADAPTER = '''
import json, os, pathlib, time
packet = json.loads(pathlib.Path(os.environ["MB_TASK_FILE"]).read_text())
root = pathlib.Path(os.environ["MB_WORKSPACE"])
assert root == pathlib.Path.cwd()
assert "MASTERBUILDER_API_TOKEN" not in os.environ
assert os.environ["MASTERBUILDER_PRODUCTION_URL"] == packet["expectedOrigin"]
assert "MASTERBUILDER_API_TOKEN" not in (root / ".env").read_text()
assert not (root / "webapp" / ".env").exists()
assert "data:" not in json.dumps(packet)
assert pathlib.Path(packet["files"][0]["path"]).read_bytes() == b"attachment contents"
assert pathlib.Path(os.environ["MB_PROMPT_FILE"]).read_text() == "Execute exactly one task."
with pathlib.Path(packet["marker"]).open("a") as out:
    out.write(packet["taskId"] + "\\n")
mode = packet.get("mode", "success")
if mode == "model-unavailable":
    (pathlib.Path(os.environ["MB_TASK_FILE"]).parent / "runtime-status.json").write_text(
        json.dumps({"status": "model_unavailable"}))
    raise SystemExit(2)
if mode == "quota-once" and len(pathlib.Path(packet["marker"]).read_text().splitlines()) == 1:
    (pathlib.Path(os.environ["MB_TASK_FILE"]).parent / "runtime-status.json").write_text(
        json.dumps({"status": "quota_exhausted"}))
    raise SystemExit(2)
if mode == "hang":
    time.sleep(20)
elif mode == "slow":
    time.sleep(.6)
if mode not in ("missing", "hang"):
    result = {
        "status": "failed" if mode == "failed" else "completed",
        "report": "Shipped and verified.",
        "prUrl": "https://github.com/example/repo/pull/1",
        "mergeCommit": "a" * 40,
        "deploymentUrl": "https://github.com/example/repo/actions/runs/1",
        "liveUrl": "https://example.test/app",
        "tokensUsed": 42,
    }
    pathlib.Path(os.environ["MB_RESULT_FILE"]).write_text(json.dumps(result))
'''


class Queue:
    def __init__(self):
        self.tasks = []
        self.claims = {}
        self.calls = []
        self.version = 15
        self.drop_wait = False
        self.drop_complete = False
        self.drop_notify = False
        self.busy = 0
        self.heartbeat_status = 200
        self.wait_status = 200
        self.notification_status = "accepted"
        self.agent_timeout = 120
        self.task_interval = 600
        self.lock = threading.Lock()

    def serve(self, handler):
        with self.lock:
            body = json.loads(handler.rfile.read(int(handler.headers.get("Content-Length", 0))) or "{}")
            path = handler.path
            self.calls.append((handler.command, path, body))
            self.last_auth = handler.headers.get("Authorization")
            status, reply, drop = 200, {}, False
            if path == "/masterbuilder/config":
                reply = {"workerProtocolVersion": 1, "agentDocVersion": self.version,
                         "agentHeartbeatTimeoutSeconds": self.agent_timeout,
                         "taskHeartbeatIntervalSeconds": self.task_interval,
                         "workerInstructionsUrl": f"http://127.0.0.1:{handler.server.server_port}/execute.md"}
            elif path == "/execute.md":
                handler.send_response(200)
                handler.end_headers()
                handler.wfile.write(b"Execute exactly one task.")
                return
            elif path.endswith("/register"):
                reply = {"agent": body}
            elif "/api/tasks/" in path:
                task_id = path.rsplit("/", 1)[-1]
                reply = {"task": next(item for item in self.tasks if item["taskId"] == task_id)}
            elif path.endswith("/wait"):
                if self.wait_status != 200:
                    handler.send_response(self.wait_status)
                    handler.end_headers()
                    return
                request_id = body["requestId"]
                claim = self.claims.get(request_id)
                if self.busy:
                    self.busy -= 1
                    reason = "busy"
                else:
                    held = {c["taskId"] for c in self.claims.values() if c["state"] != "released"}
                    task = next((item for item in self.tasks if item["taskId"] not in held), None)
                    if claim and claim["state"] != "waiting":
                        reason = "recovered"
                    else:
                        if not claim:
                            claim = {"requestId": request_id, "agentId": "test-worker", "leaseId": uuid.uuid4().hex,
                                     "taskId": None, "state": "waiting", "notification": None}
                            self.claims[request_id] = claim
                        if task:
                            claim.update(taskId=task["taskId"], state="claimed")
                            reason = "claimed"
                        else:
                            reason = "timeout"
                visible = claim if claim and claim["state"] != "waiting" else None
                reply = {"reason": reason, "claim": visible, "task": None, "workerProtocolVersion": 1,
                         "agentDocVersion": self.version}
                if visible and self.drop_wait:
                    drop = True
                    self.drop_wait = False
            elif "/claims/" in path:
                tail = path.split("/claims/", 1)[1].split("/")
                claim = self.claims.get(tail[0])
                if not claim:
                    status = 404
                else:
                    action = tail[1] if len(tail) > 1 else None
                    if action and body.get("leaseId") != claim["leaseId"]:
                        status = 409
                    elif action == "start":
                        claim["state"] = "executing"
                    elif action == "pause":
                        claim["state"] = "paused"
                    elif action == "heartbeat":
                        status = self.heartbeat_status
                    elif action == "resume":
                        receipt = claim.get("notification")
                        if receipt and receipt["status"] in ("unknown", "sending"):
                            status = 409
                        else:
                            claim["state"] = "finalizing" if receipt else "claimed"
                            claim["leaseId"] = uuid.uuid4().hex
                    elif action == "release":
                        claim["state"] = "released"
                    elif action == "notify":
                        claim["state"] = "finalizing"
                        claim["report"] = body["report"]
                        claim["notification"] = {"status": self.notification_status, "messageId": "fake-receipt"}
                        drop = self.drop_notify
                        self.drop_notify = False
                    elif action == "complete":
                        claim["state"] = "done"
                        drop = self.drop_complete
                        self.drop_complete = False
                    reply = {"claim": claim, "task": next((item for item in self.tasks if item["taskId"] == claim["taskId"]), None)}
                    if action == "notify":
                        reply["notification"] = claim["notification"]
            else:
                status = 404
            if drop:
                handler.connection.shutdown(socket.SHUT_RDWR)
                handler.connection.close()
                return
            data = json.dumps(reply).encode()
        if path.endswith("/wait") and not reply.get("claim"):
            time.sleep(.01)
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            handler.wfile.write(data)


class RuntimeChecks(unittest.TestCase):
    def setUp(self):
        # A local temp volume avoids exercising Git's worktree support on a cloud-synced/network
        # checkout (where read-only Git objects and long paths can break otherwise valid fixtures).
        self.root = Path(tempfile.mkdtemp(prefix="masterbuilder-worker-check-"))
        self.addCleanup(self.cleanup_fixture, self.root)
        self.repo = self.root / "source repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Runtime Test")
        self.git("config", "user.email", "test@example.test")
        (self.repo / "README").write_text("fixture\n")
        (self.repo / ".gitignore").write_text(".env\n")
        ship_source = WORKER.with_name("ship.py")
        ship_fixture = self.repo / "webapp" / "masterbuilder" / "worker" / "ship.py"
        ship_fixture.parent.mkdir(parents=True)
        shutil.copyfile(ship_source, ship_fixture)
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.original_head = self.git("rev-parse", "HEAD")
        (self.repo / "README").write_text("user dirty edit\n")
        (self.repo / ".env").write_text("MASTERBUILDER_API_TOKEN=fake-test-only\nSERVICE_SETTING=fixture\n")
        self.marker = self.root / "invocations"
        self.adapter = self.root / "fake adapter.py"
        self.adapter.write_text(ADAPTER)
        self.queue = Queue()
        queue = self.queue

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                queue.serve(self)

            def do_POST(self):
                queue.serve(self)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.cfg = {
            "baseUrl": f"http://127.0.0.1:{self.server.server_port}/masterbuilder",
            "agentId": "test-worker", "name": "Fixture", "model": "fake-model",
            "repoPath": str(self.repo), "stateDir": str(self.root / "persistent state"),
            "workspacesDir": str(self.root / "task workspaces"), "envFile": str(self.repo / ".env"),
            "agentCommand": [sys.executable, str(self.adapter)],
            "gitRef": self.original_head, "gitPinned": True,
            "executionTimeoutSeconds": 5, "heartbeatSeconds": .1, "waitSeconds": .1,
            "httpTimeoutSeconds": 1,
        }
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps(self.cfg))
        self.processes = []
        self.addCleanup(self.stop_processes)

    @staticmethod
    def cleanup_fixture(path):
        for name, logger in logging.Logger.manager.loggerDict.items():
            if name.startswith("masterbuilder-worker-") and isinstance(logger, logging.Logger):
                for handler in logger.handlers[:]:
                    handler.close()
                    logger.removeHandler(handler)

        def writable_retry(function, filename, _error):
            os.chmod(filename, stat.S_IWRITE)
            function(filename)

        shutil.rmtree(path, onerror=writable_retry)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], stderr=subprocess.DEVNULL).decode().strip()

    def task(self, name="task-one", mode="success"):
        self.queue.tasks.append({
            "taskId": name, "marker": str(self.marker), "mode": mode,
            "expectedOrigin": self.cfg["baseUrl"].rsplit("/", 1)[0],
            "payload": {"owner": "owner@example.test"},
            "files": [{"filename": "../unsafe name.pdf", "mimeType": "application/pdf",
                       "dataUrl": "data:application/pdf;base64," + base64.b64encode(b"attachment contents").decode()}],
        })

    def start(self):
        self.config.write_text(json.dumps(self.cfg))
        process = subprocess.Popen([sys.executable, str(WORKER), "run", "--config", str(self.config)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.processes.append(process)
        return process

    def stop_processes(self):
        for process in self.processes:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)

    def state(self):
        path = Path(self.cfg["stateDir"]) / "state.json"
        if not path.exists():
            return {}
        for _ in range(20):
            try:
                return json.loads(path.read_text())
            except PermissionError:
                time.sleep(.01)
        return json.loads(path.read_text())

    def until(self, predicate, seconds=12):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.025)
        self.fail("Condition not reached; state=" + repr(self.state()))

    def count(self, suffix):
        return sum(path.endswith(suffix) for _, path, _ in self.queue.calls)

    def control(self, action):
        return subprocess.run([sys.executable, str(WORKER), action, "--config", str(self.config)],
                              capture_output=True, text=True, timeout=5)

    def test_idle_busy_versions_restart_and_singleton(self):
        self.queue.busy = 1
        process = self.start()
        self.until(lambda: self.count("/wait") >= 8)
        self.queue.version += 1
        self.until(lambda: self.state().get("agentDocVersion") == self.queue.version)
        duplicate = self.start()
        self.assertEqual(duplicate.wait(timeout=3), 2)
        self.assertFalse(self.marker.exists())
        self.assertFalse(Path(self.cfg["workspacesDir"]).exists())
        self.assertEqual(self.count("/execute.md"), 0)
        self.assertTrue(json.loads(self.control("status").stdout)["ready"])
        process.terminate()
        process.wait(timeout=3)
        self.start()
        count = self.count("/wait")
        self.until(lambda: self.count("/wait") >= count + 10)
        self.assertFalse(self.marker.exists())
        logs = Path(self.cfg["stateDir"]) / "worker.log"
        self.assertLess(logs.stat().st_size, 4096)

    def test_two_tasks_lost_claim_and_completion_responses(self):
        self.task()
        self.task("task-two")
        self.queue.drop_wait = True
        self.queue.drop_complete = True
        self.start()
        self.until(lambda: sum(c["state"] == "done" for c in self.queue.claims.values()) == 2)
        self.until(lambda: self.state().get("state") == "waiting")
        self.assertEqual(self.marker.read_text().splitlines(), ["task-one", "task-two"])
        self.assertEqual(self.count("/notify"), 2)
        self.assertEqual(self.count("/complete"), 2)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.original_head)
        self.assertEqual((self.repo / "README").read_text(), "user dirty edit\n")
        waits = [body["requestId"] for _, path, body in self.queue.calls if path.endswith("/wait")]
        self.assertEqual(waits[0], waits[1])
        self.assertEqual(self.queue.last_auth, "Bearer fake-test-only")

    def test_codex_quota_waits_hourly_with_heartbeats_then_retries_same_task(self):
        self.cfg["quotaRetrySeconds"] = .35
        self.task("quota-task", "quota-once")
        self.start()
        self.until(lambda: self.state().get("state") == "waiting_quota")
        self.assertEqual(self.state().get("quotaRetryCount"), 1)
        self.assertGreaterEqual(self.count("/heartbeat"), 2)
        self.until(lambda: self.count("/complete") == 1)
        self.assertEqual(self.marker.read_text().splitlines(), ["quota-task", "quota-task"])
        self.until(lambda: self.state().get("quotaRetryCount") == 0)
        self.assertIsNone(self.state().get("quotaRetryAt"))
        self.assertEqual(self.state().get("state"), "waiting")

    def test_failed_and_missing_results_pause_across_restart(self):
        for mode in ("failed", "missing"):
            with self.subTest(mode=mode):
                self.task(mode, mode)
                process = self.start()
                self.until(lambda: self.state().get("state") == "paused")
                self.assertEqual(self.count("/complete"), 0)
                process.terminate()
                process.wait(timeout=3)
                restarted = self.start()
                time.sleep(.3)
                self.assertEqual(self.marker.read_text().splitlines(), [mode])
                self.assertEqual(self.state()["state"], "paused")
                restarted.terminate()
                restarted.wait(timeout=3)
                self.assertEqual(self.control("requeue").returncode, 0)
                self.queue.tasks.clear()
                self.queue.claims.clear()
                self.marker.unlink()

    def test_unavailable_model_pauses_as_configuration_failure(self):
        self.task("unsupported-model", "model-unavailable")
        self.start()
        self.until(lambda: self.state().get("state") == "paused")
        self.assertIn("Configured model is unavailable", self.state()["lastError"])
        self.assertEqual(self.count("/complete"), 0)
        self.assertEqual(self.count("/notify"), 0)

    def test_hung_child_watchdog_and_explicit_resume(self):
        self.cfg["executionTimeoutSeconds"] = .4
        self.task(mode="hang")
        process = self.start()
        self.until(lambda: self.state().get("state") == "paused")
        self.assertIn("executionTimeout", self.state()["lastError"])
        self.assertIsNone(self.state()["adapterPid"])
        process.terminate()
        process.wait(timeout=3)
        self.queue.tasks[0]["mode"] = "success"
        self.cfg["executionTimeoutSeconds"] = 5
        self.config.write_text(json.dumps(self.cfg))
        lease = self.state()["claim"]["leaseId"]
        self.assertEqual(self.control("resume").returncode, 0)
        self.assertNotEqual(self.state()["claim"]["leaseId"], lease)
        self.start()
        self.until(lambda: self.count("/complete") == 1)
        self.assertEqual(len(self.marker.read_text().splitlines()), 2)

    def test_execution_heartbeat_respects_agent_and_task_liveness(self):
        self.cfg["heartbeatSeconds"] = 60
        self.cfg["executionTimeoutSeconds"] = .9
        self.queue.agent_timeout = .4
        self.queue.task_interval = 600
        self.task(mode="hang")
        process = self.start()
        self.until(lambda: self.state().get("state") == "paused")
        self.assertEqual(self.state()["executionHeartbeatSeconds"], .2)
        self.assertGreaterEqual(self.count("/heartbeat"), 3)
        self.assertEqual(len(self.marker.read_text().splitlines()), 1)
        # The paused supervisor still polls and persists state. Stop it before a
        # second in-process Worker uses that same state directory for the next assertion.
        process.terminate()
        process.wait(timeout=3)
        self.queue.agent_timeout = 120
        self.queue.task_interval = .2
        worker = runtime.Worker(runtime.load_config(self.config))
        worker.server_config()
        self.assertEqual(worker.state["executionHeartbeatSeconds"], .1)

    def test_lost_notification_is_never_replayed(self):
        self.task()
        self.queue.drop_notify = True
        process = self.start()
        self.until(lambda: self.state().get("state") == "paused")
        self.assertEqual(self.count("/notify"), 1)
        self.assertEqual(self.count("/complete"), 0)
        process.terminate()
        process.wait(timeout=3)
        self.start()
        time.sleep(.3)
        self.assertEqual(self.count("/notify"), 1)
        self.assertEqual(len(self.marker.read_text().splitlines()), 1)

    def test_known_receipt_resume_only_finalizes(self):
        self.task()
        self.queue.drop_notify = True
        process = self.start()
        self.until(lambda: self.state().get("state") == "paused")
        process.terminate()
        process.wait(timeout=3)
        self.assertEqual(self.control("resume").returncode, 0)
        self.assertEqual(self.state()["state"], "finalizing")
        self.start()
        self.until(lambda: self.count("/complete") == 1)
        self.assertEqual(self.count("/notify"), 1)
        self.assertEqual(len(self.marker.read_text().splitlines()), 1)
        completion = next(body for _, path, body in self.queue.calls if path.endswith("/complete"))
        self.assertEqual(completion["report"], "Shipped and verified.")
        self.assertEqual(completion["tokensUsed"], 42)

    def test_unknown_receipt_resume_refused_requeue_explicit(self):
        self.task()
        self.queue.notification_status = "unknown"
        process = self.start()
        self.until(lambda: self.state().get("state") == "paused")
        process.terminate()
        process.wait(timeout=3)
        self.assertEqual(self.control("resume").returncode, 2)
        self.assertEqual(self.state()["state"], "paused")
        self.assertEqual(self.control("requeue").returncode, 0)
        self.assertEqual(self.count("/complete"), 0)
        self.assertEqual(self.count("/notify"), 1)

    def test_unavailable_and_no_recipient_still_complete(self):
        self.queue.notification_status = "unavailable"
        self.task("unavailable")
        self.start()
        self.until(lambda: self.count("/complete") == 1)
        self.queue.notification_status = "no_recipient"
        self.task("no-recipient")
        self.until(lambda: self.count("/complete") == 2)
        self.assertEqual(self.marker.read_text().splitlines(), ["unavailable", "no-recipient"])

    def test_idle_request_recovered_and_operator_resume_reuses_id(self):
        process = self.start()
        self.until(lambda: self.count("/wait") > 3)
        request_id = self.state()["requestId"]
        self.assertEqual(self.queue.claims[request_id]["state"], "waiting")
        self.assertEqual(self.control("stop").returncode, 0)
        process.wait(timeout=3)
        self.assertEqual(self.control("resume").returncode, 0)
        self.assertEqual(self.state()["requestId"], request_id)
        self.assertIsNone(self.state()["claim"])
        self.task()
        self.start()
        self.until(lambda: self.count("/complete") == 1)
        self.assertEqual(self.queue.claims[request_id]["state"], "done")

    def test_idle_requeue_releases_fenced_request_before_new_acquisition(self):
        process = self.start()
        self.until(lambda: self.count("/wait") > 3)
        request_id = self.state()["requestId"]
        old_lease = self.queue.claims[request_id]["leaseId"]
        self.assertEqual(self.control("stop").returncode, 0)
        process.wait(timeout=3)
        self.assertEqual(self.control("requeue").returncode, 0)
        self.assertEqual(self.queue.claims[request_id]["state"], "released")
        self.assertIsNone(self.queue.claims[request_id]["taskId"])
        self.assertIsNone(self.state()["requestId"])
        release = next(body for _, path, body in self.queue.calls if path.endswith("/release"))
        self.assertEqual(release["leaseId"], old_lease)
        self.task()
        worker = runtime.Worker(runtime.load_config(self.config))
        replay = worker.request("/api/workers/test-worker/wait", {
            "requestId": request_id, "name": "Fixture", "model": "fake-model", "waitSeconds": .1})
        self.assertEqual(replay["reason"], "recovered")
        self.assertEqual(replay["claim"]["state"], "released")
        self.assertIsNone(replay["claim"]["taskId"])
        self.start()
        self.until(lambda: self.count("/complete") == 1)
        completed = next(c for c in self.queue.claims.values() if c["state"] == "done")
        self.assertNotEqual(completed["requestId"], request_id)

    def test_drain_idle_wait_releases_request_and_exits(self):
        process = self.start()
        self.until(lambda: self.state().get("state") == "waiting")
        request_id = self.state()["requestId"]
        self.assertEqual(self.control("drain").returncode, 0)
        self.assertEqual(process.wait(timeout=3), 0)
        self.assertTrue((Path(self.cfg["stateDir"]) / "drain.json").is_file())
        self.assertIsNone(self.state().get("requestId"))
        self.assertEqual(self.queue.claims[request_id]["state"], "released")
        self.assertEqual(self.count("/complete"), 0)

    def test_drain_active_task_finishes_once_then_exits(self):
        self.task(mode="slow")
        process = self.start()
        try:
            self.until(lambda: self.state().get("state") == "executing")
        except AssertionError as error:
            self.fail(str(error) + "; recent queue calls=" + repr(self.queue.calls[-8:]))
        self.assertEqual(self.control("drain").returncode, 0)
        try:
            return_code = process.wait(timeout=6)
        except subprocess.TimeoutExpired:
            self.fail("Drained worker did not exit; state=" + repr(self.state()) +
                      "; recent queue calls=" + repr(self.queue.calls[-8:]))
        self.assertEqual(return_code, 0)
        self.assertEqual(self.count("/complete"), 1)
        self.assertEqual(len(self.marker.read_text().splitlines()), 1)
        self.assertEqual(self.state().get("state"), "stopping")
        self.assertIsNone(self.state().get("requestId"))

    def test_lease_conflict_terminates_child(self):
        self.task(mode="hang")
        self.queue.heartbeat_status = 409
        self.start()
        self.until(lambda: self.state().get("state") == "paused")
        self.assertIn("409", self.state()["lastError"])
        self.assertIsNone(self.state()["adapterPid"])
        self.assertEqual(self.count("/complete"), 0)

    def test_stop_persists_until_operator_resume(self):
        process = self.start()
        self.until(lambda: self.count("/wait") > 2)
        self.assertEqual(self.control("stop").returncode, 0)
        self.assertEqual(process.wait(timeout=3), 0)
        self.task()
        restarted = self.start()
        self.assertEqual(restarted.wait(timeout=3), 0)
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.control("resume").returncode, 0)
        self.start()
        self.until(lambda: self.count("/complete") == 1)

    def test_restart_launch_intent_never_spawns(self):
        self.task()
        worker = runtime.Worker(runtime.load_config(self.config))
        worker.save(requestId="durable-before-network")
        reply = worker.request("/api/workers/test-worker/wait", {
            "requestId": worker.state["requestId"], "name": "Fixture", "model": "fake-model", "waitSeconds": .1})
        worker.save(claim=reply["claim"], state="launching", childShutdownConfirmed=False)
        process = self.start()
        self.until(lambda: self.state().get("state") == "paused")
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.count("/start"), 0)
        process.terminate()
        process.wait(timeout=3)
        self.assertEqual(self.control("resume").returncode, 2)

    @unittest.skipIf(os.name == "nt", "POSIX process group assertion")
    def test_surviving_child_requires_explicit_inspection(self):
        self.task(mode="hang")
        process = self.start()
        self.until(lambda: self.state().get("adapterPid") and self.marker.exists())
        child_pid = self.state()["adapterPid"]
        self.addCleanup(self.kill_group, child_pid)
        process.kill()
        process.wait(timeout=3)
        restarted = self.start()
        self.until(lambda: self.state().get("state") == "paused")
        self.assertEqual(self.state()["adapterPid"], child_pid)
        restarted.terminate()
        restarted.wait(timeout=3)
        self.assertEqual(self.control("resume").returncode, 2)
        self.assertEqual(len(self.marker.read_text().splitlines()), 1)

    @staticmethod
    def kill_group(pid):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(pid, signal.SIGKILL)

    def test_unavailable_adapter_pauses_without_queue_work(self):
        self.cfg["agentCommand"] = [str(self.root / "nonexistent adapter")]
        self.start()
        self.until(lambda: self.state().get("state") == "paused")
        self.assertIn("unavailable", self.state()["lastError"])
        self.assertEqual(self.count("/wait"), 0)
        self.assertFalse(Path(self.cfg["workspacesDir"]).exists())

    def test_transient_wait_retries_same_request_then_auth_pauses(self):
        self.queue.wait_status = 503
        process = self.start()
        self.until(lambda: self.count("/wait") == 1)
        first = self.state()["requestId"]
        self.queue.wait_status = 200
        self.until(lambda: self.count("/wait") >= 3)
        self.assertEqual(self.state()["requestId"], first)
        self.assertFalse(self.marker.exists())
        self.queue.wait_status = 401
        self.until(lambda: self.state().get("state") == "paused")
        self.assertIn("401", self.state()["lastError"])
        count = self.count("/wait")
        process.terminate()
        process.wait(timeout=3)
        self.start()
        time.sleep(.3)
        self.assertEqual(self.count("/wait"), count)

    def test_corrupt_state_and_config_validation(self):
        directory = Path(self.cfg["stateDir"])
        directory.mkdir()
        (directory / "state.json").write_text("{broken")
        process = self.start()
        self.assertEqual(process.wait(timeout=3), 2)
        self.assertEqual((directory / "state.json").read_text(), "{broken")
        for value in (None, 0, -1, float("inf"), float("nan"), True):
            with self.subTest(timeout=value):
                self.cfg["executionTimeoutSeconds"] = value
                self.config.write_text(json.dumps(self.cfg))
                with self.assertRaises(runtime.WorkerError):
                    runtime.load_config(self.config)

    def test_adapter_result_validation_and_service_templates(self):
        for value in ({}, {"status": "completed"}, {"status": "blocked"}, {"status": "failed"}):
            with self.assertRaises(runtime.WorkerError):
                runtime.validate_result(value)
        for path in WORKER.parent.joinpath("services").iterdir():
            if path.suffix in (".xml", ".plist"):
                ET.fromstring(path.read_text())
        source = WORKER.read_text()
        self.assertNotIn("shell=True", source)
        self.assertNotIn("import masterbuilder", source)
        self.assertNotIn("tempfile", source)

    def test_permitted_large_image_with_legacy_duplicate(self):
        image = {
            "filename": "large.png", "mimeType": "image/png",
            "dataUrl": "data:image/png;base64," + base64.b64encode(b"x" * (13 * 1024 * 1024)).decode(),
        }
        self.queue.tasks.append({"taskId": "large", "files": [image], "pictures": [image]})
        self.assertGreater(len(image["dataUrl"]) * 2, 32 * 1024 * 1024)
        worker = runtime.Worker(runtime.load_config(self.config))
        reply = worker.request("/api/tasks/large", timeout=10)
        self.assertEqual(reply["task"]["files"][0]["dataUrl"], image["dataUrl"])

    @unittest.skipIf(os.name == "nt", "POSIX executable/process-group fixture")
    def test_git_preparation_watchdog_renews_lease_and_stops_tree(self):
        binary = self.root / "fake-bin"
        binary.mkdir()
        git = binary / "git"
        pid_file = self.root / "git-pid"
        real_git = shutil.which("git")
        git.write_text(
            f"#!{sys.executable}\nimport os, sys, time\n"
            f"if 'fetch' in sys.argv:\n"
            f"    open({str(pid_file)!r}, 'w').write(str(os.getpid()))\n"
            f"    time.sleep(30)\n"
            f"else:\n    os.execv({real_git!r}, [{real_git!r}, *sys.argv[1:]])\n"
        )
        git.chmod(0o700)
        self.cfg.update(gitPinned=False, gitRef="origin/main", gitTimeoutSeconds=.7)
        self.task()
        with patch.dict(os.environ, {"PATH": str(binary) + os.pathsep + os.environ.get("PATH", "")}):
            self.start()
        self.until(lambda: self.state().get("state") == "paused")
        self.assertIn("gitTimeoutSeconds", self.state()["lastError"])
        self.assertFalse(self.marker.exists())
        self.assertGreaterEqual(self.count("/heartbeat"), 2)
        pid = int(pid_file.read_text())
        with self.assertRaises(ProcessLookupError):
            os.killpg(pid, 0)
        self.assertIsNone(self.state().get("adapterPid"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
