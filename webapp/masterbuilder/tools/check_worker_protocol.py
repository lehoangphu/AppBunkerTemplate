"""Managed-worker regression checks; isolated SQLite, no services or model calls.

Run: .venv/bin/python webapp/masterbuilder/tools/check_worker_protocol.py
SQLite checks behavior; production row-lock concurrency requires PostgreSQL.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import threading
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from flask import Flask
from sqlalchemy import create_engine, event, insert, select, update

import db
from masterbuilder import bp, schema, store, worker_store


class ProtocolChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{self.directory.name}/queue.db")

        @event.listens_for(self.engine, "connect")
        def functions(connection, _):
            connection.create_function("btrim", 1, lambda value: value.strip() if value else value)
            connection.create_function(
                "regexp_replace", 4,
                lambda value, pattern, replacement, flags: (
                    re.sub(pattern.replace("[[:space:]_]", r"[\s_]"), replacement, value)
                    if value is not None else None
                ),
            )
        schema.metadata.create_all(self.engine)
        self.engine_patch = patch.object(db, "get_engine", return_value=self.engine)
        self.schema_patch = patch.object(schema, "_ready", True)
        self.env_patch = patch.dict("os.environ", {"MASTERBUILDER_API_TOKEN": "test-worker-token"})
        self.engine_patch.start()
        self.schema_patch.start()
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.addCleanup(self.schema_patch.stop)
        self.addCleanup(self.engine_patch.stop)
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(self.engine.dispose)
        self.app = Flask(__name__)
        self.app.secret_key = "test-only"
        self.app.register_blueprint(bp)
        self.client = self.app.test_client()
        self.headers = {"Authorization": "Bearer test-worker-token"}

    def task(self, name="task1", model="test-model"):
        with self.engine.begin() as conn:
            conn.execute(insert(schema.tasks).values(
                task_id=name, title=name, payload=json.dumps({
                    "owner": "owner@example.test", "app": "Timer", "instruction": "Perform the fixture task.",
                }),
                model=model, status="ready", created_at=store._now(),
            ))
        store._announce_task()
        return name

    def wait(self, request_id="request1", agent="worker1", **extra):
        return self.client.post(f"/masterbuilder/api/workers/{agent}/wait", headers=self.headers, json={
            "requestId": request_id, "name": "Test worker", "model": "test-model", "waitSeconds": 0,
            **extra,
        })

    def action(self, claim, action, **extra):
        return self.client.post(
            f"/masterbuilder/api/workers/{claim['agentId']}/claims/{claim['requestId']}/{action}",
            headers=self.headers, json={"leaseId": claim["leaseId"], **extra},
        )

    def claim(self):
        self.task()
        response = self.wait()
        self.assertEqual(response.status_code, 200, response.json)
        return response.json["claim"]

    def test_auth_and_validation(self):
        response = self.client.post("/masterbuilder/api/workers/a/wait", json={})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.wait(waitSeconds=float("inf")).status_code, 400)
        self.assertEqual(self.wait(request_id="../bad").status_code, 400)
        self.assertEqual(self.wait(model="").status_code, 400)
        self.assertEqual(self.wait().json["reason"], "timeout")

    def test_lost_response_replay_and_single_assignment(self):
        self.task()
        self.task("task2")
        first = self.wait().json
        recovered = self.wait().json
        self.assertEqual(first["taskId"], recovered["taskId"])
        self.assertEqual(first["claim"]["leaseId"], recovered["claim"]["leaseId"])
        self.assertEqual(recovered["reason"], "recovered")
        self.assertEqual(self.wait("another").status_code, 409)
        self.assertEqual(self.wait(agent="different").status_code, 409)
        self.assertEqual(store.counts()["ready"], 1)

    def test_model_routing_and_legacy_identity_are_preserved(self):
        self.task(model="another-model")
        self.task("task2", model="Test Model")
        response = self.wait()
        self.assertEqual(response.json["taskId"], "task2")
        self.assertEqual(self.wait(model="another-model").status_code, 409)
        self.assertEqual(store.get_task("task1")["status"], "ready")
        store.claim_by_id("task1", "another-model", "legacy")
        response = self.wait("legacy-migration", agent="legacy", model="another-model")
        self.assertEqual(response.status_code, 409)

    def test_busy_limit_does_not_call_an_agent(self):
        with patch.object(store, "MAX_WAITERS", 0):
            response = self.wait(waitSeconds=1)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["reason"], "busy")
        self.assertIsNone(response.json["task"])
        self.assertEqual(store.waiting_count(), 0)

    def test_parallel_replay_does_not_claim_twice(self):
        self.task()
        self.task("task2")
        results = []
        errors = []

        def acquire():
            try:
                results.append(worker_store.wait("worker1", "request1", "Test", "test-model", 0))
            except Exception as exc:
                errors.append(exc)
        threads = [threading.Thread(target=acquire) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual({item["task"]["taskId"] for item in results}, {"task1"})
        self.assertEqual(store.counts()["ready"], 1)

    def test_notify_complete_and_old_request_replay(self):
        claim = self.claim()
        self.assertEqual(self.action(claim, "start").status_code, 200)
        resource = SimpleNamespace(name="test", role="primary")
        with patch("masterbuilder.mailer.is_configured", return_value=True), patch(
            "masterbuilder.mailer.send", return_value=("receipt1", resource)
        ) as send:
            first = self.action(claim, "notify", report="Built and deployed.")
            second = self.action(claim, "notify", report="Built and deployed.")
        self.assertEqual(first.status_code, 200, first.json)
        self.assertEqual(second.json["notification"]["messageId"], "receipt1")
        self.assertEqual(send.call_count, 1)
        self.assertEqual(self.action(claim, "complete", report="Different.").status_code, 409)
        complete = self.action(claim, "complete", report="Built and deployed.", tokensUsed=123)
        self.assertEqual(complete.status_code, 200, complete.json)
        self.assertEqual(complete.json["task"]["tokensUsed"], 123)
        self.assertEqual(self.action(claim, "complete", report="Built and deployed.").status_code, 200)
        self.task("task2")
        self.assertEqual(self.wait().json["claim"]["state"], "done")
        self.assertEqual(store.counts()["ready"], 1)
        self.assertEqual(self.wait("next").json["taskId"], "task2")

    def test_lease_rotation_and_legacy_guards(self):
        old = self.claim()
        self.assertEqual(self.action(old, "complete", report="Not shipped.").status_code, 409)
        self.assertEqual(self.action(old, "pause", reason="Review").status_code, 200)
        new = self.action(old, "resume").json["claim"]
        self.assertNotEqual(old["leaseId"], new["leaseId"])
        for action in ("start", "heartbeat", "pause", "complete"):
            response = self.action(old, action, reason="stale", report="stale")
            self.assertEqual(response.status_code, 409, (action, response.json))
        self.assertIsNone(store.heartbeat_task("task1", "intruder"))
        self.assertIsNone(store.complete_task("task1", report="intruder"))
        self.assertEqual(store.heartbeat_agent_tasks("worker1"), 0)
        notify = self.client.post("/masterbuilder/api/tasks/task1/notify",
                                  headers=self.headers, json={"report": "intruder"})
        self.assertEqual(notify.status_code, 409)
        with self.assertRaises(ValueError):
            store.bulk_update_tasks(["task1"], "requeue")
        self.assertEqual(self.action(new, "start").status_code, 200)

    def test_expired_managed_execution_pauses_not_requeues(self):
        claim = self.claim()
        past = store._now() - timedelta(seconds=store.task_stale_timeout_seconds() + 1)
        with self.engine.begin() as conn:
            conn.execute(update(schema.worker_claims).values(updated_at=past))
            conn.execute(update(schema.tasks).values(heartbeat_at=past))
        self.assertEqual(store.reclaim_stale_tasks(), [])
        self.assertEqual(store.get_task("task1")["workerState"], "paused")
        self.assertEqual(store.queue_snapshot()["managedPaused"], 1)
        self.assertEqual(self.action(claim, "heartbeat").status_code, 409)
        self.assertEqual(self.wait().json["claim"]["state"], "paused")
        self.assertEqual(store.get_task("task1")["status"], "running")

    def test_explicit_requeue_and_legacy_compatibility(self):
        claim = self.claim()
        self.action(claim, "pause", reason="Stopped child; operator requests requeue.")
        released = self.action(claim, "release")
        self.assertEqual(released.status_code, 200, released.json)
        self.assertEqual(released.json["task"]["status"], "ready")
        self.assertEqual(self.action(claim, "release").status_code, 200)
        self.assertIsNotNone(store.claim_by_id("task1", "test-model", "legacy"))
        self.assertIsNotNone(store.heartbeat_task("task1", "legacy"))
        self.assertIsNotNone(store.complete_task("task1", report="Legacy completion"))
        self.assertEqual(self.wait().json["claim"]["state"], "released")

    def test_dashboard_remove_releases_paused_managed_claim(self):
        claim = self.claim()
        self.assertEqual(self.action(claim, "start").status_code, 200)
        self.assertEqual(
            self.action(claim, "pause", reason="Stopped child; operator requests removal.").status_code,
            200,
        )

        response = self.client.post(
            "/masterbuilder/api/tasks/bulk",
            headers=self.headers,
            json={"taskIds": ["task1"], "action": "remove"},
        )

        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["count"], 1)
        self.assertEqual([task["taskId"] for task in response.json["tasks"]], ["task1"])
        self.assertIsNone(store.get_task("task1"))
        retained = worker_store.inspect_claim("worker1", "request1")
        self.assertEqual(retained["claim"]["state"], "released")
        self.assertEqual(retained["claim"]["reason"], "Removed by dashboard operator")
        self.assertIsNone(retained["task"])
        replay = self.action(claim, "release")
        self.assertEqual(replay.status_code, 200, replay.json)
        self.assertEqual(replay.json["claim"]["state"], "released")
        self.assertIsNone(replay.json["task"])

    def test_dashboard_remove_refuses_active_managed_claim_atomically(self):
        self.claim()
        self.task("task2")
        paused = self.wait("request2", agent="worker2").json["claim"]
        self.assertEqual(
            self.action(paused, "pause", reason="Stopped child; operator requests removal.").status_code,
            200,
        )

        response = self.client.post(
            "/masterbuilder/api/tasks/bulk",
            headers=self.headers,
            json={"taskIds": ["task1", "task2"], "action": "remove"},
        )

        self.assertEqual(response.status_code, 400, response.json)
        self.assertIn("paused worker claim", response.json["message"])
        self.assertEqual(store.get_task("task1")["status"], "running")
        self.assertEqual(store.get_task("task2")["status"], "running")
        self.assertEqual(worker_store.inspect_claim("worker1", "request1")["claim"]["state"], "claimed")
        self.assertEqual(worker_store.inspect_claim("worker2", "request2")["claim"]["state"], "paused")

    def test_uncertain_send_never_retries(self):
        claim = self.claim()
        self.action(claim, "start")
        packet, send = worker_store.begin_notification("worker1", "request1", claim["leaseId"], "Report")
        self.assertTrue(send)
        with patch("masterbuilder.mailer.send") as mail:
            result = self.action(claim, "notify", report="Report")
        self.assertEqual(result.json["notification"]["status"], "unknown")
        mail.assert_not_called()
        self.assertEqual(self.action(claim, "complete", report="Report").status_code, 409)
        self.action(claim, "pause", reason="Unknown email receipt")
        self.assertEqual(self.action(claim, "resume").status_code, 409)

    def test_resume_known_notification_only_finalizes(self):
        claim = self.claim()
        self.action(claim, "start")
        with patch("masterbuilder.mailer.is_configured", return_value=False):
            self.action(claim, "notify", report="Original report")
        self.action(claim, "pause", reason="Host stopped after notification")
        resumed = self.action(claim, "resume").json["claim"]
        self.assertEqual(resumed["state"], "finalizing")
        self.assertEqual(resumed["report"], "Original report")
        self.assertEqual(self.action(resumed, "start").status_code, 409)
        self.assertEqual(self.action(resumed, "complete", report="Original report").status_code, 200)

    def test_legacy_notification_reservation_prevents_takeover(self):
        self.task()
        store.claim_by_id("task1", "test-model", "legacy")
        stamp = worker_store.reserve_legacy_notification("task1")
        past = store._now() - timedelta(seconds=store.task_stale_timeout_seconds() + 1)
        with self.engine.begin() as conn:
            conn.execute(update(schema.tasks).values(heartbeat_at=past))
        self.assertEqual(store.reclaim_stale_tasks(), [])
        self.assertEqual(self.wait().json["reason"], "timeout")
        self.assertIsNone(store.complete_task("task1", report="premature"))
        with self.assertRaises(worker_store.ConflictError):
            worker_store.reserve_legacy_notification("task1")
        with self.assertRaises(ValueError):
            store.bulk_update_tasks(["task1"], "requeue")
        worker_store.finish_legacy_notification("task1", stamp)
        self.assertEqual(len(store.reclaim_stale_tasks()), 1)
        self.assertEqual(self.wait().json["taskId"], "task1")
        with self.assertRaises(worker_store.ConflictError):
            worker_store.reserve_legacy_notification("task1")

    def test_interrupted_legacy_notification_needs_explicit_recovery(self):
        self.task()
        store.claim_by_id("task1", "test-model", "legacy")
        worker_store.reserve_legacy_notification("task1")
        past = store._now() - timedelta(seconds=store.task_stale_timeout_seconds() + 1)
        with self.engine.begin() as conn:
            conn.execute(update(schema.tasks).values(legacy_notification_at=past, heartbeat_at=past))
        self.assertEqual(store.reclaim_stale_tasks(), [])
        self.assertEqual(store.queue_snapshot()["managedPaused"], 1)
        store.bulk_update_tasks(["task1"], "requeue")
        self.assertEqual(self.wait().json["taskId"], "task1")

    def test_legacy_notification_route_still_works(self):
        self.task()
        store.claim_by_id("task1", "test-model", "legacy")
        resource = SimpleNamespace(name="test", role="primary")
        with patch("masterbuilder.mailer.is_configured", return_value=True), patch(
            "masterbuilder.mailer.send", return_value=("legacy-receipt", resource)
        ):
            response = self.client.post("/masterbuilder/api/tasks/task1/notify",
                                        headers=self.headers, json={"report": "Legacy report"})
        self.assertEqual(response.status_code, 200, response.json)
        self.assertIsNotNone(store.complete_task("task1", report="Legacy report"))

    def test_slow_wait_wakes_on_work(self):
        results = []
        thread = threading.Thread(target=lambda: results.append(
            worker_store.wait("worker1", "request1", "Test", "test-model", 2)
        ))
        thread.start()
        self.task()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results[0]["task"]["taskId"], "task1")

    def test_cancel_idle_request_before_changing_model(self):
        self.assertEqual(self.wait().json["reason"], "timeout")
        claim = worker_store.inspect_claim("worker1", "request1")["claim"]
        self.assertEqual(claim["state"], "waiting")
        self.assertEqual(self.action(claim, "release").status_code, 200)
        self.assertEqual(self.wait().json["claim"]["state"], "released")
        self.task(model="new-model")
        response = self.wait("new-request", model="new-model")
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["taskId"], "task1")

    def test_public_configuration_and_task_state(self):
        claim = self.claim()
        self.action(claim, "pause", reason="Needs operator")
        response = self.client.get("/masterbuilder/config")
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(response.json["workerProtocolVersion"], 1)
        self.assertTrue(response.json["workerInstructionsUrl"].endswith("/docs/execute.md"))
        self.assertEqual(response.json["queue"]["managedPaused"], 1)
        self.assertNotIn(claim["leaseId"], response.get_data(as_text=True))
        task = store.page_tasks("running")["items"][0]
        self.assertEqual(task["workerState"], "paused")
        self.assertEqual(task["workerReason"], "Needs operator")


if __name__ == "__main__":
    unittest.main(verbosity=2)
