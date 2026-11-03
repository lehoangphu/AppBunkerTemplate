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
    def test_pull_request_must_be_https_and_in_origin_repository(self):
        repo = "lehoangphu/prototype"
        self.assertEqual(ship.pr_coordinates("https://github.com/lehoangphu/prototype/pull/12", repo),
                         (repo, "12"))
        for url in ("https://github.com/elsewhere/prototype/pull/12",
                    "http://github.com/lehoangphu/prototype/pull/12",
                    "https://github.com/lehoangphu/prototype/issues/12"):
            with self.subTest(url=url), self.assertRaises(ship.ShipError):
                ship.pr_coordinates(url, repo)

    def test_live_hosts_are_limited_to_the_configured_production_domains(self):
        with patch.dict(os.environ, {"MASTERBUILDER_PRODUCTION_URL": "https://worker.example/masterbuilder"}):
            self.assertTrue(ship.allowed_host("worker.example"))
            self.assertTrue(ship.allowed_host("api.worker.example"))
            self.assertTrue(ship.allowed_host("appbunker2.azurewebsites.net"))
            for host in ("example.org", "worker.example.attacker.test", "localhost"):
                with self.subTest(host=host):
                    self.assertFalse(ship.allowed_host(host))

    def test_completed_evidence_is_tied_to_merged_main_pr_and_successful_run(self):
        repo = "lehoangphu/prototype"
        commit = "a" * 40
        pr_url = "https://github.com/lehoangphu/prototype/pull/12"
        run_url = "https://github.com/lehoangphu/prototype/actions/runs/6789"
        info = {"url": pr_url, "state": "MERGED", "baseRefName": "main",
                "isDraft": False, "mergeCommit": {"oid": commit}}
        run = {"url": run_url, "status": "completed", "conclusion": "success",
               "headSha": commit, "headBranch": "main", "event": "push"}
        with patch.object(ship, "pr_info", return_value=info), \
             patch.object(ship, "deployment_for", return_value=run), \
             patch.object(ship, "verify_live", return_value=commit):
            evidence = ship.verify(repo, pr_url, commit, run_url, "https://deployment.example/example")
        self.assertEqual(evidence["mergeCommit"], commit)
        self.assertEqual(evidence["deployedCommit"], commit)
        with patch.object(ship, "pr_info", return_value={**info, "baseRefName": "feature"}), \
             self.assertRaises(ship.ShipError):
            ship.verify(repo, pr_url, commit, run_url, "https://deployment.example/example")

    def test_merge_response_loss_is_reconciled_before_any_retry(self):
        repo = "lehoangphu/prototype"
        commit = "b" * 40
        pr_url = "https://github.com/lehoangphu/prototype/pull/12"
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
        repo = "lehoangphu/prototype"
        pr_url = "https://github.com/lehoangphu/prototype/pull/12"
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
        evidence = {"pullRequest": "https://github.com/lehoangphu/prototype/pull/12",
                    "mergeCommit": "d" * 40,
                    "deploymentUrl": "https://github.com/lehoangphu/prototype/actions/runs/6789",
                    "liveUrl": "https://deployment.example/example",
                    "deployedCommit": "d" * 40}
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "shipping-evidence.json"
            with patch.object(ship, "github_repo", return_value="lehoangphu/prototype"), \
                 patch.object(ship, "ship", return_value=evidence), \
                 patch.dict(os.environ, {"MB_SHIPPING_EVIDENCE_FILE": str(path)}, clear=False), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ship.main(["--repo", temporary, "ship", "--pr",
                                            evidence["pullRequest"], "--live-url", evidence["liveUrl"]]), 0)
            self.assertEqual(json.loads(path.read_text()), evidence)


if __name__ == "__main__":
    unittest.main(verbosity=2)
