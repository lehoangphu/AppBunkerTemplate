"""Fleet manager checks; do not install or start native OS services."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import xml.etree.ElementTree as ET

FLEET_PATH = Path(__file__).resolve().parents[1] / "worker" / "fleet.py"
spec = importlib.util.spec_from_file_location("masterbuilder_fleet", FLEET_PATH)
fleet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fleet)


class FleetChecks(unittest.TestCase):
    def profile(self, workers=1):
        return {"id": "astra", "runtime": "codex", "model": "gpt-6-astra",
                "effort": "high", "permissions": "restricted", "workers": workers,
                "slots": ["mb-astra-01"]}

    def test_windows_default_root_is_visible_outside_desktop_sandboxes(self):
        with patch.object(fleet, "os", SimpleNamespace(name="nt", environ=fleet.os.environ, path=fleet.os.path)), \
             patch.object(fleet.Path, "home", return_value=Path("C:/Users/builder")):
            self.assertEqual(fleet.default_root().parent, Path("C:/Users/builder/.masterbuilder/instances"))

    def test_separate_checkouts_have_separate_fleets_and_services(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch.object(fleet, "ROOT", root / "first"):
                first = fleet.default_root()
            with patch.object(fleet, "ROOT", root / "second"):
                second = fleet.default_root()
            self.assertNotEqual(first, second)
            self.assertNotEqual(fleet.service_name("mb-luna-01", first),
                                fleet.service_name("mb-luna-01", second))

    def test_existing_fleet_rejects_another_queue_or_repository_before_starting(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            env = root / "worker.env"
            env.write_text("MASTERBUILDER_PRODUCTION_URL=https://new.example/masterbuilder\n")
            path = root / "fleet.json"
            config = {"schemaVersion": 1, "baseUrl": "https://old.example/masterbuilder",
                      "repoPath": str(repo), "envFile": str(env),
                      "stateRoot": str(root / "state"), "workspacesDir": str(root / "workspaces"), "pools": []}
            path.write_text(json.dumps(config))
            args = fleet.make_parser().parse_args(["up", "--repo", str(repo)])
            with self.assertRaisesRegex(fleet.FleetError, "queue does not match"):
                fleet.load_fleet(path, args, root)
            config["envFile"] = None
            path.write_text(json.dumps(config))
            args = fleet.make_parser().parse_args(["up", "--repo", str(repo), "--base-url", "https://new.example/masterbuilder"])
            with self.assertRaisesRegex(fleet.FleetError, "queue does not match"):
                fleet.load_fleet(path, args, root)
            args = fleet.make_parser().parse_args(["up", "--repo", str(root / "other")])
            with self.assertRaisesRegex(fleet.FleetError, "another repository"):
                fleet.load_fleet(path, args, root)
            self.assertEqual(json.loads(path.read_text()), config)

    def test_new_fleet_uses_selected_environment_queue(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            env = root / "worker.env"
            env.write_text("MASTERBUILDER_PRODUCTION_URL=https://new.example/masterbuilder/\n")
            args = fleet.make_parser().parse_args(["up", "--repo", str(repo), "--env-file", str(env)])
            config = fleet.load_fleet(root / "fleet.json", args, root)
            self.assertEqual(config["baseUrl"], "https://new.example/masterbuilder")

    def test_profile_validation_caps_waiters_and_rejects_bad_runtime(self):
        self.assertEqual(fleet.validate_pool(self.profile())["workers"], 1)
        for runtime in ("claude", "", None):
            value = self.profile()
            value["runtime"] = runtime
            with self.subTest(runtime=runtime), self.assertRaises(fleet.FleetError):
                fleet.validate_pool(value)
        value = self.profile(workers=7)
        with self.assertRaisesRegex(fleet.FleetError, "six"):
            fleet.validate_pool(value)

    def test_worker_repository_mapping_requires_worker_ids_and_absolute_paths(self):
        value = self.profile()
        value["workerRepos"] = {"mb-astra-01": str(Path("/tmp/prototype-clone").resolve())}
        self.assertEqual(fleet.validate_pool(value)["workerRepos"]["mb-astra-01"],
                         str(Path("/tmp/prototype-clone").resolve()))
        for mapping in ({"bad worker id": "/tmp/prototype"}, {"mb-astra-01": "relative/path"}, []):
            invalid = self.profile()
            invalid["workerRepos"] = mapping
            with self.subTest(mapping=mapping), self.assertRaises(fleet.FleetError):
                fleet.validate_pool(invalid)

    def test_worker_repository_cli_assignment_is_persisted_per_slot(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            default_repo = root / "prototype-default"
            sol_repo = root / "prototype-sol"
            default_repo.mkdir()
            sol_repo.mkdir()
            fleet_path = root / "fleet.json"
            config = {"schemaVersion": 1, "baseUrl": "https://example.test/masterbuilder",
                      "repoPath": str(default_repo), "stateRoot": str(root / "state"),
                      "workspacesDir": str(root / "workspaces"), "pools": []}
            args = type("Args", (), {
                "workers": 2, "foreground": False, "pool": "sol", "runtime": "codex",
                "model": "gpt-5.6-sol", "effort": "high", "permissions": None,
                "worker_repo": ["mb-sol-02=" + str(sol_repo)],
            })()
            with patch.dict(fleet.os.environ, {"MASTERBUILDER_API_TOKEN": "test-token"}), \
                 patch.object(fleet, "runtime_executable", return_value="/usr/bin/codex"), \
                 patch.object(fleet, "runtime_version", return_value="codex test"), \
                 patch.object(fleet, "github_cli_authenticated", return_value=True), \
                 patch.object(fleet, "install_runtime"), \
                 patch.object(fleet, "ensure_service"), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fleet.manage_up(args, fleet_path, root, config), 0)
            saved = json.loads(fleet_path.read_text())
            self.assertEqual(saved["pools"][0]["workerRepos"], {"mb-sol-02": str(sol_repo.resolve())})
            self.assertEqual(fleet.worker_repo_path(saved, saved["pools"][0], "mb-sol-01"), default_repo.resolve())
            self.assertEqual(fleet.worker_repo_path(saved, saved["pools"][0], "mb-sol-02"), sol_repo.resolve())
            loaded = fleet.load_fleet(fleet_path, object(), root)
            self.assertEqual(loaded["pools"][0]["workerRepos"]["mb-sol-02"], str(sol_repo.resolve()))

    def test_up_parser_accepts_repeated_worker_repository_options(self):
        args = fleet.make_parser().parse_args([
            "up", "--pool", "sol", "--worker-repo", "mb-sol-01=/tmp/prototype-one",
            "--worker-repo", "mb-sol-02=/tmp/prototype-two",
        ])
        self.assertEqual(args.worker_repo, ["mb-sol-01=/tmp/prototype-one", "mb-sol-02=/tmp/prototype-two"])

    def test_slot_configuration_uses_its_clone_and_refuses_reassignment(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            default_repo = root / "prototype-default"
            worker_repo = root / "prototype-worker"
            default_repo.mkdir()
            worker_repo.mkdir()
            state_root = root / "state"
            workspaces = root / "workspaces"
            fleet_config = {"baseUrl": "https://example.test/masterbuilder",
                            "repoPath": str(default_repo), "stateRoot": str(state_root),
                            "workspacesDir": str(workspaces)}
            pool = self.profile()
            pool["workerRepos"] = {"mb-astra-01": str(worker_repo)}
            with patch.object(fleet, "runtime_executable", return_value="/usr/bin/codex"), \
                 patch.object(fleet, "service_runtime_executable", return_value="/usr/bin/codex"), \
                 patch.object(fleet, "runtime_version", return_value="codex test"), \
                 patch.object(fleet, "adapter_script", return_value=Path("/tmp/adapter.py")):
                config_path = fleet.save_slot(fleet_config, root / "fleet-state", pool, "mb-astra-01")
                saved = json.loads(config_path.read_text())
                self.assertEqual(Path(saved["repoPath"]), worker_repo.resolve())
                saved["repoPath"] = str(default_repo.resolve())
                config_path.write_text(json.dumps(saved))
                with self.assertRaisesRegex(fleet.FleetError, "another repository clone"):
                    fleet.save_slot(fleet_config, root / "fleet-state", pool, "mb-astra-01")

    def test_runtime_install_is_stable_and_repairs_partial_install(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = fleet.install_runtime(root, {"pools": []})
            manifest = json.loads((directory / "runtime.json").read_text())
            self.assertEqual(manifest["sourceSha256"], fleet.runtime_digest())
            for name in fleet.RUNTIME_FILES:
                self.assertTrue((directory / name).is_file())
            (directory / "ship.py").unlink()
            fleet.install_runtime(root, {"pools": []})
            self.assertTrue((directory / "ship.py").is_file())

    def test_windows_codex_cli_is_staged_outside_desktop_sandbox(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_dir = root / "AppData" / "Local" / "OpenAI" / "Codex" / "bin" / "version"
            source_dir.mkdir(parents=True)
            source = source_dir / "codex.exe"
            helper = source_dir / "codex-command-runner.exe"
            source.write_bytes(b"codex")
            helper.write_bytes(b"helper")
            install = root / "host-visible"
            with patch.object(fleet.platform, "system", return_value="Windows"):
                staged = Path(fleet.service_runtime_executable("codex", source, install))
            self.assertEqual(staged.read_bytes(), b"codex")
            self.assertEqual((staged.parent / helper.name).read_bytes(), b"helper")

    def test_runtime_upgrade_refuses_a_live_slot(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime_root = root / "runtime"
            runtime_root.mkdir()
            (runtime_root / "runtime.json").write_text('{"sourceSha256":"old"}')
            pool = self.profile()
            with patch.object(fleet, "current_slots", return_value=[
                (pool, "mb-astra-01", root / "worker.json", {"running": True, "claim": None})
            ]), self.assertRaisesRegex(fleet.FleetError, "drain"):
                fleet.install_runtime(root, {"pools": [pool]})
            self.assertFalse((runtime_root / "worker.py").exists())

    def test_windows_service_definition_uses_stable_script_and_no_secret(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = root / "worker.json"
            config.write_text(json.dumps({"repoPath": str(root)}))
            with patch.object(fleet, "os", SimpleNamespace(name="nt", environ=fleet.os.environ, path=fleet.os.path)), patch.dict(fleet.os.environ, {
                "USERDOMAIN": "LOCAL", "USERNAME": "builder", "SystemRoot": "C:\\Windows",
            }, clear=False), patch.object(fleet.getpass, "getuser", return_value="builder"):
                xml = fleet.task_xml("mb-astra-01", "C:/Python/python.exe",
                                     root / "runtime" / "worker.py", config)
            tree = ET.fromstring(xml)
            self.assertTrue(xml.startswith((b"\xff\xfe", b"\xfe\xff")))
            self.assertEqual(tree.find(".//{*}MultipleInstancesPolicy").text, "IgnoreNew")
            self.assertIn("runtime/worker.py", tree.find(".//{*}Arguments").text.replace("\\", "/"))
            self.assertEqual(tree.find(".//{*}WorkingDirectory").text, "C:\\Windows\\System32")
            self.assertNotIn("MASTERBUILDER_API_TOKEN", xml.decode("utf-16"))

    def test_scale_down_persists_drain_intent_without_stopping_service(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            worker_config = root / "workers" / "mb-astra-02" / "worker.json"
            worker_config.parent.mkdir(parents=True)
            worker_config.write_text("{}")
            pool = self.profile(workers=2)
            pool["slots"].append("mb-astra-02")
            config_path = root / "fleet.json"
            config_path.write_text("{}")
            config = {"schemaVersion": 1, "pools": [pool]}
            calls = []
            with patch.object(fleet, "worker_script", return_value=root / "runtime" / "worker.py"), \
                 patch.object(fleet, "run", side_effect=lambda command, **kwargs: calls.append(command) or ""):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = fleet.scale_pool(type("Args", (), {"workers": 1, "pool": "astra"})(),
                                              config, root, config_path)
            self.assertEqual(result, 0)
            self.assertIn("drain", calls[0])
            self.assertEqual(config["pools"][0]["workers"], 1)
            self.assertEqual(config["pools"][0]["drainingSlots"], ["mb-astra-02"])
            self.assertEqual(json.loads(config_path.read_text())["pools"][0]["workers"], 1)

    def test_windows_existing_service_is_refreshed_before_start(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pool = self.profile()
            calls = []
            with patch.object(fleet.platform, "system", return_value="Windows"), \
                 patch.object(fleet, "service_is_installed", return_value=True), \
                 patch.object(fleet, "save_slot", return_value=root / "worker.json"), \
                 patch.object(fleet, "service_action", side_effect=lambda *args: calls.append(args)):
                fleet.ensure_service({}, root, pool, "mb-astra-01")
            self.assertEqual(calls[0][0], "install")

    def test_doctor_is_read_only_and_does_not_probe_an_ai(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            config_path = root / "fleet.json"
            config = {"repoPath": str(repo), "stateRoot": str(root / "state"),
                      "workspacesDir": str(root / "workspaces"), "pools": []}
            with patch.object(fleet.shutil, "which", return_value=None), \
                 patch.object(fleet.platform, "system", return_value="Windows"), \
                 contextlib.redirect_stdout(io.StringIO()):
                result = fleet.local_doctor(config, config_path, root)
            self.assertEqual(result, 1)
            self.assertFalse(config_path.exists())
            self.assertFalse((root / "state").exists())

    def test_scale_up_allows_active_running_claim_and_rejects_stopped_retained_claim(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            state = root / "state"
            workspaces = root / "workspaces"
            pool = self.profile(workers=1)
            config_path = root / "fleet.json"
            config_path.write_text("{}")
            config = {"schemaVersion": 1, "pools": [pool], "baseUrl": "https://example.test/masterbuilder",
                      "repoPath": str(repo), "stateRoot": str(state), "workspacesDir": str(workspaces)}
            worker_config = state / "workers" / "mb-astra-01" / "worker.json"
            worker_config.parent.mkdir(parents=True)
            worker_config.write_text(json.dumps({"repoPath": str(repo)}))

            with patch.object(fleet, "runtime_executable", return_value="codex"), \
                 patch.object(fleet, "runtime_version", return_value="1.0"), \
                 patch.object(fleet, "github_cli_authenticated", return_value=True), \
                 patch.dict(fleet.os.environ, {"MASTERBUILDER_API_TOKEN": "token"}):
                # 1. Stopped worker with claim has retained recovery state -> rejected
                with patch.object(fleet, "worker_status", return_value={"running": False, "state": "executing", "claim": {"taskId": "t1"}}):
                    with self.assertRaisesRegex(fleet.FleetError, "retained recovery state"):
                        fleet.manage_up(type("Args", (), {"workers": 2, "foreground": False, "pool": "astra",
                                                           "runtime": "codex", "model": "gpt-6-astra", "effort": "high",
                                                           "permissions": "restricted"})(),
                                        config_path, state, config)

                # 2. Actively running worker with claim -> allowed
                with patch.object(fleet, "worker_status", return_value={"running": True, "state": "executing", "claim": {"taskId": "t1"}}), \
                     patch.object(fleet, "install_runtime"), \
                     patch.object(fleet, "run"), \
                     patch.object(fleet, "ensure_service"):
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = fleet.manage_up(type("Args", (), {"workers": 2, "foreground": False, "pool": "astra",
                                                                   "runtime": "codex", "model": "gpt-6-astra", "effort": "high",
                                                                   "permissions": "restricted"})(),
                                                config_path, state, config)
                self.assertEqual(result, 0)


    def test_runtime_install_detects_drift_even_with_current_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = fleet.install_runtime(root, {"pools": []})
            (directory / "ship.py").write_text("# edited outside the checkout\n")
            self.assertNotEqual(fleet.runtime_digest(directory), fleet.runtime_digest())
            with patch.object(fleet, "current_slots", return_value=[
                    ({}, "worker", root / "worker.json", {"running": True})]):
                with self.assertRaisesRegex(fleet.FleetError, "drain the fleet"):
                    fleet.install_runtime(root, {"pools": []})
            fleet.install_runtime(root, {"pools": []})
            self.assertEqual(fleet.runtime_digest(directory), fleet.runtime_digest())


if __name__ == "__main__":
    unittest.main(verbosity=2)
