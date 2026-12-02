"""Adapter contract checks; never launch a real model or network request."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ADAPTER_PATH = Path(__file__).resolve().parents[1] / "worker" / "adapter.py"
spec = importlib.util.spec_from_file_location("masterbuilder_adapter", ADAPTER_PATH)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class AdapterChecks(unittest.TestCase):
    def test_codex_output_schema_uses_the_strict_supported_shape(self):
        schema = json.loads(adapter.SCHEMA.read_text())
        self.assertNotIn("allOf", schema)
        self.assertEqual(set(schema["required"]), set(schema["properties"]))
        self.assertFalse(schema["additionalProperties"])

    def test_codex_command_pins_model_effort_schema_and_workspace(self):
        with patch.dict(os.environ, {"MB_WORKSPACE": "C:/task/work"}):
            command = adapter.runtime_command({
                "runtime": "codex", "executable": "codex", "model": "gpt-6-astra",
                "effort": "high", "permissions": "restricted",
            }, "prompt", "C:/private/final.txt", "C:/private")
        self.assertEqual(command[0:2], ["codex", "exec"])
        self.assertIn("--ephemeral", command)
        self.assertIn("--model", command)
        self.assertEqual(command[command.index("--model") + 1], "gpt-6-astra")
        self.assertIn("-c", command)
        self.assertIn('model_reasoning_effort="high"', command)
        self.assertIn("--output-schema", command)
        self.assertEqual(command[command.index("--cd") + 1], "C:/task/work")
        self.assertIn("--sandbox", command)
        self.assertIn("workspace-write", command)

    def test_runtime_permissions_and_copilot_effort_fail_closed(self):
        with patch.dict(os.environ, {"MB_WORKSPACE": "C:/task/work", "MY_TOKEN": "secret"}):
            copilot = adapter.runtime_command({
                "runtime": "copilot", "executable": "copilot", "model": "gpt-6-astra",
                "permissions": "unattended",
            }, "prompt", "unused", "unused")
            agy = adapter.runtime_command({
                "runtime": "antigravity", "executable": "agy", "model": "gemini-pro",
                "effort": "high", "permissions": "unattended",
            }, "prompt", "unused", "unused")
            self.assertTrue(any(arg.startswith("--secret-env-vars=") and "MY_TOKEN" in arg
                                for arg in copilot))
        self.assertIn("--allow-all-tools", copilot)
        self.assertIn("--allow-all-paths", copilot)
        self.assertIn("--allow-all-urls", copilot)
        self.assertIn("--dangerously-skip-permissions", agy)
        self.assertIn("--effort", agy)
        with self.assertRaisesRegex(adapter.AdapterError, "configured in user settings"):
            adapter.runtime_command({
                "runtime": "copilot", "executable": "copilot", "model": "m",
                "effort": "high",
            }, "prompt", "unused", "unused")

    def test_result_parser_and_codex_usage_use_measured_values(self):
        self.assertEqual(adapter.parse_result('```json\n{"status":"blocked","report":"wait"}\n```'),
                         {"status": "blocked", "report": "wait"})
        self.assertEqual(adapter.parse_result('Task completed.\n```json\n{"status":"completed","report":"done"}\n```\n'),
                         {"status": "completed", "report": "done"})
        with tempfile.TemporaryDirectory() as directory:
            events = Path(directory) / "events.jsonl"
            events.write_text(json.dumps({"type": "turn.completed", "usage": {
                "input_tokens": 7, "output_tokens": 3, "total_tokens": 10,
            }}) + "\n")
            self.assertEqual(adapter.codex_usage(events)["total_tokens"], 10)

    def test_codex_quota_detection_requires_an_explicit_limit_error(self):
        with tempfile.TemporaryDirectory() as directory:
            stdout = Path(directory) / "stdout.log"
            stderr = Path(directory) / "stderr.log"
            stdout.write_text('{"type":"error","message":"You\'ve hit your usage limit. Try again later."}')
            stderr.write_text("")
            self.assertTrue(adapter.is_codex_quota_exhaustion(stdout, stderr))
            stdout.write_text("The task failed while checking a deployment.")
            self.assertFalse(adapter.is_codex_quota_exhaustion(stdout, stderr))

    def test_adapter_writes_result_and_omits_private_queue_credentials(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "work"
            workspace.mkdir()
            task = root / "task.json"
            task.write_text('{"taskId":"t-1"}')
            instructions = root / "execute.md"
            instructions.write_text("Read the task.")
            profile = root / "profile.json"
            profile.write_text(json.dumps({"runtime": "codex", "executable": "codex",
                                           "model": "gpt-6-astra", "effort": "high",
                                           "permissions": "restricted", "cliVersion": "test"}))
            result_path = root / "result.json"
            child_env = {}
            child_stdin = object()

            def fake_run(command, **kwargs):
                nonlocal child_env, child_stdin
                child_env = kwargs["env"]
                child_stdin = kwargs["stdin"]
                final = Path(command[command.index("--output-last-message") + 1])
                final.write_text(json.dumps({"status": "blocked", "report": "Awaiting approval.",
                                             "tokensUsed": 999, "creditsUsed": 99}))
                kwargs["stdout"].write((json.dumps({"type": "turn.completed", "usage": {
                    "input_tokens": 5, "output_tokens": 4, "total_tokens": 9,
                }}) + "\n").encode())
                return subprocess.CompletedProcess(command, 0)

            changed = {
                "MB_TASK_FILE": str(task), "MB_PROMPT_FILE": str(instructions),
                "MB_RESULT_FILE": str(result_path), "MB_WORKSPACE": str(workspace),
                "MASTERBUILDER_API_TOKEN": "private-queue-token",
            }
            previous = Path.cwd()
            try:
                os.chdir(workspace)
                with patch.dict(os.environ, changed, clear=False), \
                     patch.object(adapter.shutil, "which", return_value="codex"), \
                     patch.object(adapter.subprocess, "run", side_effect=fake_run):
                    self.assertEqual(adapter.main(["--profile", str(profile)]), 0)
            finally:
                os.chdir(previous)
            result = json.loads(result_path.read_text())
            self.assertEqual(result["tokensUsed"], 9)
            self.assertNotIn("creditsUsed", result)
            self.assertNotIn("MASTERBUILDER_API_TOKEN", child_env)
            self.assertNotIn("MB_RESULT_FILE", child_env)
            self.assertIsNone(child_stdin)
            self.assertEqual(json.loads((root / "runtime-metadata.json").read_text())["runtimeVersion"], "test")

    def test_completed_results_require_a_pinned_independent_verifier(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "work"
            workspace.mkdir()
            for name, content in (("task.json", "{}"), ("execute.md", "instructions"),
                                  ("profile.json", json.dumps({"runtime": "copilot", "executable": "copilot",
                                   "model": "gpt", "permissions": "restricted"}))):
                (root / name).write_text(content)
            result_path = root / "result.json"
            changed = {"MB_TASK_FILE": str(root / "task.json"), "MB_PROMPT_FILE": str(root / "execute.md"),
                       "MB_RESULT_FILE": str(result_path), "MB_WORKSPACE": str(workspace)}
            previous = Path.cwd()
            try:
                os.chdir(workspace)
                def fake_run(command, **kwargs):
                    if "verify" in command:
                        return subprocess.CompletedProcess(command, 2, stderr=b"MasterBuilder shipping: rejected production host")
                    kwargs["stdout"].write(json.dumps({
                        "status": "completed", "report": "claim", "prUrl": "https://github.com/a/b/pull/1",
                        "mergeCommit": "a" * 40, "deploymentUrl": "https://github.com/a/b/actions/runs/1",
                        "liveUrl": "https://appbunker.org/",
                    }).encode())
                    return subprocess.CompletedProcess(command, 0)

                with patch.dict(os.environ, changed, clear=False), \
                     patch.object(adapter.shutil, "which", return_value="copilot"), \
                     patch.object(adapter.subprocess, "run", side_effect=fake_run), \
                     contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(adapter.main(["--profile", str(root / "profile.json")]), 2)
                self.assertFalse(result_path.exists())
                self.assertTrue((root / "pending-result.json").is_file())
                self.assertIn("rejected production host", (root / "shipping-verification-error.log").read_text())
                original_output = (root / "runtime-output.log").read_bytes()

                def verify_only(command, **kwargs):
                    self.assertIn("verify", command, "Recovery must never launch an AI")
                    return subprocess.CompletedProcess(command, 0)

                with patch.dict(os.environ, changed, clear=False), \
                     patch.object(adapter.subprocess, "run", side_effect=verify_only):
                    self.assertEqual(adapter.main(["--profile", str(root / "profile.json"), "--recover-only"]), 0)
                self.assertEqual((root / "runtime-output.log").read_bytes(), original_output)
                self.assertEqual(json.loads(result_path.read_text())["status"], "completed")
                self.assertTrue(json.loads((root / "runtime-metadata.json").read_text())["recoveredWithoutInference"])
            finally:
                os.chdir(previous)

    def test_completed_result_uses_verified_helper_fields_when_model_mistypes_them(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "work"
            workspace.mkdir()
            for name, content in (("task.json", "{}"), ("execute.md", "instructions"),
                                  ("profile.json", json.dumps({"runtime": "copilot", "executable": "copilot",
                                   "model": "gpt", "permissions": "restricted"}))):
                (root / name).write_text(content)
            (root / "shipping-evidence.json").write_text(json.dumps({
                "pullRequest": "https://github.com/a/b/pull/1",
                "mergeCommit": "a" * 40,
                "deploymentUrl": "https://github.com/a/b/actions/runs/1",
                "liveUrl": "https://appbunker.org/secondbrain",
                "deployedCommit": "a" * 40,
            }))
            result_path = root / "result.json"
            changed = {"MB_TASK_FILE": str(root / "task.json"), "MB_PROMPT_FILE": str(root / "execute.md"),
                       "MB_RESULT_FILE": str(result_path), "MB_WORKSPACE": str(workspace)}
            previous = Path.cwd()
            try:
                os.chdir(workspace)

                def fake_run(command, **kwargs):
                    if "verify" in command:
                        self.assertEqual(command[-1], "https://appbunker.org/secondbrain")
                        return subprocess.CompletedProcess(command, 0)
                    kwargs["stdout"].write(json.dumps({
                        "status": "completed", "report": "shipped", "prUrl": "https://github.com/a/b/pull/999",
                        "mergeCommit": "b" * 40, "deploymentUrl": "https://github.com/a/b/actions/runs/999",
                        "liveUrl": "https://appbunker.org/secondbrain/secondbrain",
                    }).encode())
                    return subprocess.CompletedProcess(command, 0)

                with patch.dict(os.environ, changed, clear=False), \
                     patch.object(adapter.shutil, "which", return_value="copilot"), \
                     patch.object(adapter.subprocess, "run", side_effect=fake_run):
                    self.assertEqual(adapter.main(["--profile", str(root / "profile.json")]), 0)
            finally:
                os.chdir(previous)
            result = json.loads(result_path.read_text())
            self.assertEqual(result["prUrl"], "https://github.com/a/b/pull/1")
            self.assertEqual(result["mergeCommit"], "a" * 40)
            self.assertEqual(result["deploymentUrl"], "https://github.com/a/b/actions/runs/1")
            self.assertEqual(result["liveUrl"], "https://appbunker.org/secondbrain")
            metadata = json.loads((root / "runtime-metadata.json").read_text())
            self.assertTrue(metadata["shippingEvidenceCanonicalized"])

    def test_adapter_recovers_when_runtime_fails_after_shipping_evidence_verified(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "work"
            workspace.mkdir()
            for name, content in (("task.json", json.dumps({"payload": {"taskTitle": "Fix bug"}})),
                                  ("execute.md", "instructions"),
                                  ("profile.json", json.dumps({"runtime": "antigravity", "executable": "agy",
                                                               "model": "gemini-3.8-flash", "permissions": "restricted"}))):
                (root / name).write_text(content)
            (root / "shipping-evidence.json").write_text(json.dumps({
                "pullRequest": "https://github.com/a/b/pull/381",
                "mergeCommit": "c" * 40,
                "deploymentUrl": "https://github.com/a/b/actions/runs/123",
                "liveUrl": "https://appbunker.org/stocksim",
                "deployedCommit": "c" * 40,
            }))
            result_path = root / "result.json"
            changed = {"MB_TASK_FILE": str(root / "task.json"), "MB_PROMPT_FILE": str(root / "execute.md"),
                       "MB_RESULT_FILE": str(result_path), "MB_WORKSPACE": str(workspace)}
            previous = Path.cwd()
            try:
                os.chdir(workspace)

                def fake_run(command, **kwargs):
                    if "verify" in command:
                        return subprocess.CompletedProcess(command, 0)
                    kwargs["stdout"].write(json.dumps({
                        "status": "ERROR",
                        "error": "Individual quota reached. Resets in 1h.",
                        "usage": {"total_tokens": 12345},
                    }).encode())
                    kwargs["stderr"].write(b"RESOURCE_EXHAUSTED (code 429): Individual quota reached.")
                    return subprocess.CompletedProcess(command, 2)

                with patch.dict(os.environ, changed, clear=False), \
                     patch.object(adapter.shutil, "which", return_value="agy"), \
                     patch.object(adapter.subprocess, "run", side_effect=fake_run):
                    self.assertEqual(adapter.main(["--profile", str(root / "profile.json")]), 0)
            finally:
                os.chdir(previous)
            result = json.loads(result_path.read_text())
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["prUrl"], "https://github.com/a/b/pull/381")
            self.assertEqual(result["mergeCommit"], "c" * 40)
            self.assertEqual(result["tokensUsed"], 12345)
            self.assertIn("Fix bug", result["report"])
            metadata = json.loads((root / "runtime-metadata.json").read_text())
            self.assertTrue(metadata["shippingEvidenceCanonicalized"])

    def test_antigravity_quota_detection_marks_quota_exhausted(self):
        with tempfile.TemporaryDirectory() as directory:
            stdout = Path(directory) / "stdout.log"
            stderr = Path(directory) / "stderr.log"
            stdout.write_text('{"status":"ERROR","error":"Individual quota reached. Please upgrade."}')
            stderr.write_text('AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429)"}')
            self.assertTrue(adapter.is_quota_exhaustion(stdout, stderr))

    def test_unavailable_model_is_classified_without_a_completion(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "work"
            workspace.mkdir()
            (root / "task.json").write_text('{"taskId":"unstarted"}')
            (root / "execute.md").write_text("Execute one task.")
            profile = root / "profile.json"
            profile.write_text(json.dumps({"runtime": "copilot", "executable": "copilot",
                                           "model": "unavailable-model"}))
            changed = {"MB_TASK_FILE": str(root / "task.json"), "MB_PROMPT_FILE": str(root / "execute.md"),
                       "MB_RESULT_FILE": str(root / "result.json"), "MB_WORKSPACE": str(workspace)}

            def unavailable(command, **kwargs):
                kwargs["stderr"].write(b'Error: Model "unavailable-model" from --model flag is not available.')
                return subprocess.CompletedProcess(command, 2)

            previous = Path.cwd()
            try:
                os.chdir(workspace)
                with patch.dict(os.environ, changed), \
                     patch.object(adapter.shutil, "which", return_value="copilot"), \
                     patch.object(adapter.subprocess, "run", side_effect=unavailable), \
                     contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(adapter.main(["--profile", str(profile)]), 2)
                self.assertEqual(json.loads((root / "runtime-status.json").read_text())["status"], "model_unavailable")
                self.assertFalse((root / "result.json").exists())
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main(verbosity=2)
