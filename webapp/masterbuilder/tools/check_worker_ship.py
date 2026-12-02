"""Shipping helper checks use mocked GitHub evidence and never merge or deploy."""

import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SHIP_PATH = Path(__file__).resolve().parents[1] / "worker" / "ship.py"
spec = importlib.util.spec_from_file_location("masterbuilder_ship", SHIP_PATH)
ship = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ship)


class ShippingChecks(unittest.TestCase):
    def setUp(self):
        self.settings = patch.dict(os.environ, {"MASTERBUILDER_PRODUCTION_URL": "https://appbunker.org/masterbuilder", "AZURE_WEBAPP_NAME": "AppBunkerTemplate", "AZURE_SUBSCRIPTION_ID": "test-subscription"})
        self.settings.start()
        self.addCleanup(self.settings.stop)

    def test_direct_deployment_requires_success_and_matching_production_payload(self):
        repo = "lehoangphu/appbunkertemplate"
        url = "https://api.github.com/repos/lehoangphu/AppBunkerTemplate/deployments/12"
        record = {"url": url, "sha": "a" * 40, "environment": "production", "payload": {
            "method": "azure-cli", "app": "AppBunkerTemplate", "subscription": "test-subscription"}}
        with patch.object(ship, "gh_json", side_effect=[record, [{"state": "success"}]]):
            self.assertEqual(ship.deployment_record(repo, "a" * 40, url)["headSha"], "a" * 40)
        with patch.object(ship, "gh_json", side_effect=[record, [{"state": "inactive"}, {"state": "success"}]]):
            self.assertEqual(ship.deployment_record(repo, "a" * 40, url)["headSha"], "a" * 40)
        for change, statuses in [({}, [{"state": "failure"}]), ({"environment": "preview"}, [{"state": "success"}]),
                                 ({"payload": {"method": "azure-cli", "app": "other"}}, [{"state": "success"}])]:
            with self.subTest(change=change, statuses=statuses), patch.object(ship, "gh_json", side_effect=[{**record, **change}, statuses]), self.assertRaises(ship.ShipError):
                ship.deployment_record(repo, "a" * 40, url)

    def test_pull_request_must_be_https_and_in_origin_repository(self):
        repo = "example-owner/feedback-repo"
        self.assertEqual(ship.pr_coordinates("https://github.com/example-owner/feedback-repo/pull/12", repo),
                         (repo, "12"))
        for url in ("https://github.com/elsewhere/prototype/pull/12",
                    "http://github.com/example-owner/feedback-repo/pull/12",
                    "https://github.com/example-owner/feedback-repo/issues/12"):
            with self.subTest(url=url), self.assertRaises(ship.ShipError):
                ship.pr_coordinates(url, repo)

    def test_live_hosts_are_limited_to_the_configured_production_domains(self):
        self.assertTrue(ship.allowed_host("appbunker.org"))
        self.assertTrue(ship.allowed_host("www.appbunker.org"))
        self.assertTrue(ship.allowed_host("appbunker2.azurewebsites.net"))
        for host in ("example.org", "appbunker.org.attacker.test", "localhost"):
            with self.subTest(host=host):
                self.assertFalse(ship.allowed_host(host))

    def test_completed_evidence_is_tied_to_merged_main_pr_and_successful_run(self):
        repo = "example-owner/feedback-repo"
        commit = "a" * 40
        pr_url = "https://github.com/example-owner/feedback-repo/pull/12"
        run_url = "https://github.com/example-owner/feedback-repo/actions/runs/6789"
        info = {"url": pr_url, "state": "MERGED", "baseRefName": "main",
                "isDraft": False, "mergeCommit": {"oid": commit}}
        run = {"url": run_url, "status": "completed", "conclusion": "success",
               "headSha": commit, "headBranch": "main", "event": "push"}
        with patch.object(ship, "pr_info", return_value=info), \
             patch.object(ship, "deployment_record", return_value=run), \
             patch.object(ship, "verify_live", return_value=commit):
            evidence = ship.verify(repo, pr_url, commit, run_url, "https://appbunker.org/example")
        self.assertEqual(evidence["mergeCommit"], commit)
        self.assertEqual(evidence["deployedCommit"], commit)
        with patch.object(ship, "pr_info", return_value={**info, "baseRefName": "feature"}), \
             self.assertRaises(ship.ShipError):
            ship.verify(repo, pr_url, commit, run_url, "https://appbunker.org/example")

    def test_recorded_deployment_can_be_a_verified_main_descendant(self):
        repo = "example-owner/feedback-repo"
        url = "https://github.com/example-owner/feedback-repo/actions/runs/123"
        record = {"path": ship.WORKFLOW, "status": "completed", "conclusion": "success",
                  "head_branch": "main", "event": "push", "head_sha": "b" * 40, "html_url": url}
        with patch.object(ship, "gh_json", side_effect=[record, {"status": "ahead"}]):
            self.assertEqual(ship.deployment_record(repo, "a" * 40, url)["headSha"], "b" * 40)
        with patch.object(ship, "gh_json", side_effect=[record, {"status": "diverged"}]), self.assertRaises(ship.ShipError):
            ship.deployment_record(repo, "a" * 40, url)
        for change in ({"path": "other-workflow.yml"}, {"event": "pull_request"},
                       {"head_branch": "feature"}, {"conclusion": "failure"}):
            with self.subTest(change=change), patch.object(ship, "gh_json", return_value={**record, **change}), self.assertRaises(ship.ShipError):
                ship.deployment_record(repo, "a" * 40, url)

    def test_failed_original_run_can_reconcile_a_later_successful_deployment(self):
        failed = {"headSha": "a" * 40, "headBranch": "main", "event": "push",
                  "databaseId": 1, "status": "completed", "conclusion": "failure"}
        later = {"url": "https://github.com/example-owner/feedback-repo/actions/runs/2", "headSha": "b" * 40}
        with patch.object(ship, "gh_json", side_effect=[[failed], [later]]), \
             patch.object(ship, "deployment_record", return_value=later) as verified:
            self.assertEqual(ship.deployment_for("example-owner/feedback-repo", "a" * 40, wait=False), later)
            verified.assert_called_once_with("example-owner/feedback-repo", "a" * 40, later["url"])

    def test_production_host_defaults_and_configured_origin(self):
        for value in ("", "   ", "http://wrong.example", "https://user:password@wrong.example"):
            with self.subTest(value=value), patch.dict(os.environ, {"MASTERBUILDER_PRODUCTION_URL": value}):
                self.assertFalse(ship.allowed_host("appbunker.org"))
                self.assertFalse(ship.allowed_host("appbunker.org.attacker.test"))
        with patch.dict(os.environ, {"MASTERBUILDER_PRODUCTION_URL": "https://Builder.Example/masterbuilder"}):
            self.assertTrue(ship.allowed_host("builder.example"))
            self.assertTrue(ship.allowed_host("www.builder.example"))
            self.assertFalse(ship.allowed_host("builder.example.attacker.test"))
            self.assertFalse(ship.allowed_host("other.example"))

    def test_merge_response_loss_is_reconciled_before_any_retry(self):
        repo = "example-owner/feedback-repo"
        commit = "b" * 40
        pr_url = "https://github.com/example-owner/feedback-repo/pull/12"
        opened = {"url": pr_url, "state": "OPEN", "baseRefName": "main",
                  "isDraft": False, "headRefOid": "c" * 40}
        merged = {**opened, "state": "MERGED", "mergeCommit": {"oid": commit}}
        with patch.object(ship, "pr_info", side_effect=[opened, opened, merged]), \
             patch.object(ship, "pr_checks", return_value=[]), \
             patch.object(ship, "run", return_value=subprocess.CompletedProcess([], 1)) as mocked:
            self.assertEqual(ship.merge_pr(repo, pr_url), commit)
        self.assertEqual(mocked.call_count, 1)
        self.assertIn("--match-head-commit", mocked.call_args.args[0])

    def test_configured_checks_are_watched_before_merge(self):
        repo = "example-owner/feedback-repo"
        pr_url = "https://github.com/example-owner/feedback-repo/pull/12"
        head = "c" * 40
        merge = "d" * 40
        opened = {"url": pr_url, "state": "OPEN", "baseRefName": "main",
                  "isDraft": False, "headRefOid": head}
        merged = {**opened, "state": "MERGED", "mergeCommit": {"oid": merge}}
        with patch.object(ship, "pr_info", side_effect=[opened, opened, merged]), \
             patch.object(ship, "pr_checks", return_value=[{"name": "tests"}]), \
             patch.object(ship, "run", return_value=subprocess.CompletedProcess([], 0)) as mocked:
            self.assertEqual(ship.merge_pr(repo, pr_url), merge)
        self.assertEqual(mocked.call_count, 2)
        self.assertIn("checks", mocked.call_args_list[0].args[0])

    def test_ship_persists_verified_evidence_for_the_adapter(self):
        evidence = {"pullRequest": "https://github.com/example-owner/feedback-repo/pull/12",
                    "mergeCommit": "d" * 40,
                    "deploymentUrl": "https://github.com/example-owner/feedback-repo/actions/runs/6789",
                    "liveUrl": "https://appbunker.org/example",
                    "deployedCommit": "d" * 40}
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "shipping-evidence.json"
            with patch.object(ship, "github_repo", return_value="example-owner/feedback-repo"), \
                 patch.object(ship, "ship", return_value=evidence), \
                 patch.dict(os.environ, {"MB_SHIPPING_EVIDENCE_FILE": str(path)}, clear=False), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ship.main(["--repo", temporary, "ship", "--pr",
                                            evidence["pullRequest"], "--live-url", evidence["liveUrl"]]), 0)
            self.assertEqual(json.loads(path.read_text()), evidence)


if __name__ == "__main__":
    unittest.main(verbosity=2)
