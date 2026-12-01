#!/usr/bin/env python3
"""Provision, supervise, and inspect MasterBuilder CLI worker fleets.

No AI is invoked by this program. Runtime executables are selected per pool and
started only by the existing queue supervisor after it durably claims work.
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import platform
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
WORKER = Path(__file__).with_name("worker.py").resolve()
ADAPTER = Path(__file__).with_name("adapter.py").resolve()
DEFAULT_BASE_URL = ""
RUNTIMES = {"codex": "codex", "copilot": "copilot", "antigravity": "agy"}
EFFORTS = {"low", "medium", "high", "xhigh", "max", "ultra"}
POOL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
WORKER_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
TASK_NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"
MAX_WORKERS = 6  # The server currently admits at most six simultaneous long-poll waiters.
RUNTIME_FILES = ("worker.py", "adapter.py", "ship.py", "result.schema.json")


class FleetError(Exception):
    pass


def default_root():
    # A host can serve several independent deployments. Never inherit another checkout's fleet.
    repository = os.path.normcase(str(ROOT.resolve()))
    instance = hashlib.sha256(repository.encode("utf-8")).hexdigest()[:12]
    if os.name == "nt":
        # Desktop app sandboxes can virtualize LOCALAPPDATA. A scheduled task
        # running as the same user then sees a different directory. Keep the
        # per-user fleet in the directly addressable profile instead.
        return Path.home() / ".masterbuilder" / "instances" / instance
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "masterbuilder" / "instances" / instance



def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".new")
    descriptor = os.open(str(temporary), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        json.dump(value, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    for attempt in range(20):
        try:
            os.replace(str(temporary), str(path))
            break
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(.025)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        raise FleetError("A fleet configuration or state file is unreadable") from None


def env_value(path, name):
    if not path:
        return None
    try:
        lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return None
    for raw in lines:
        line = raw.strip()
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, delimiter, value = line.partition("=")
        if delimiter and key.strip() == name:
            return value.strip().strip("\"'") or None
    return None


def docs_mirror_value():
    explicit = os.environ.get("MASTERBUILDER_DOCS_DIR")
    return str(Path(explicit).expanduser().resolve()) if explicit else None



def slug(value):
    value = re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-_")
    if not value or not value[0].isalnum():
        value = "w-" + value
    return value[:80]


def runtime_executable(runtime):
    if runtime not in RUNTIMES:
        raise FleetError("runtime must be codex, copilot, or antigravity")
    path = shutil.which(RUNTIMES[runtime])
    if not path:
        raise FleetError("The selected runtime is not installed or is not on this account's PATH")
    return str(Path(path).resolve())


def runtime_version(executable):
    try:
        completed = subprocess.run([executable, "--version"], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, timeout=15, check=False,
                                    universal_newlines=True)
    except (OSError, subprocess.TimeoutExpired):
        raise FleetError("The selected AI CLI version could not be read without a prompt") from None
    lines = completed.stdout.strip().splitlines()
    if completed.returncode or not lines:
        raise FleetError("The selected AI CLI does not expose a usable --version command")
    return lines[0][:160]


def service_runtime_executable(runtime, executable, root):
    """Stage a desktop-sandbox Codex CLI where the native service can execute it."""
    source = Path(executable).resolve()
    marker = "\\appdata\\local\\openai\\codex\\bin\\"
    if platform.system() != "Windows" or runtime != "codex" or marker not in str(source).lower():
        return str(source)
    destination_dir = Path(root) / "runtime" / "codex-cli"
    destination_dir.mkdir(parents=True, exist_ok=True)
    for sibling in source.parent.glob("*.exe"):
        destination = destination_dir / sibling.name
        source_stat = sibling.stat()
        if (not destination.is_file() or destination.stat().st_size != source_stat.st_size
                or destination.stat().st_mtime_ns != source_stat.st_mtime_ns):
            shutil.copy2(str(sibling), str(destination))
    staged = destination_dir / source.name
    if not staged.is_file():
        raise FleetError("The Codex CLI could not be staged for the Windows service account")
    return str(staged.resolve())


def github_cli_authenticated():
    executable = shutil.which("gh")
    if not executable:
        return False
    try:
        result = subprocess.run([executable, "auth", "status"], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                timeout=10, check=False)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def worker_script(root):
    installed = Path(root) / "runtime" / "worker.py"
    return installed if installed.is_file() else WORKER


def adapter_script(root):
    installed = Path(root) / "runtime" / "adapter.py"
    return installed if installed.is_file() else ADAPTER


def runtime_digest(directory=None):
    digest = hashlib.sha256()
    for name in RUNTIME_FILES:
        path = Path(directory) / name if directory is not None else WORKER.with_name(name)
        digest.update(name.encode("utf-8") + b"\0" + path.read_bytes())
    return digest.hexdigest()


def install_runtime(root, fleet):
    """Pin stdlib worker/adapter code outside the editable repository checkout."""
    root = Path(root)
    directory = root / "runtime"
    desired = runtime_digest()
    manifest_path = directory / "runtime.json"
    manifest = read_json(manifest_path, {}) or {}
    installed_files_present = all((directory / name).is_file() for name in RUNTIME_FILES)
    installed_matches = installed_files_present and runtime_digest(directory) == desired
    if manifest.get("sourceSha256") != desired or not installed_matches:
        # Updating code under a live process is safe for the current turn but must not silently
        # switch the version of its next task. Require a drained fleet before replacing it.
        for pool, worker_id, config_path, state in current_slots(fleet, root):
            if state and (state.get("running") or state.get("claim")):
                raise FleetError("Worker runtime code changed; drain the fleet and resolve retained claims before upgrading")
        directory.mkdir(parents=True, exist_ok=True)
        for name in RUNTIME_FILES:
            source = WORKER.with_name(name)
            target = directory / name
            temporary = target.with_name(target.name + ".new")
            temporary.write_bytes(source.read_bytes())
            os.replace(str(temporary), str(target))
        atomic_json(manifest_path, {"schemaVersion": 1, "sourceSha256": desired,
                                   "installedAt": time.time()})
    return directory


def validate_pool(pool, allow_empty=False):
    if not isinstance(pool, dict):
        raise FleetError("Each fleet pool must be a JSON object")
    pool_id = pool.get("id")
    if not isinstance(pool_id, str) or not POOL_ID.fullmatch(pool_id):
        raise FleetError("Pool id must use 1–40 letters, digits, underscores, or hyphens")
    if pool.get("runtime") not in RUNTIMES:
        raise FleetError("Pool runtime must be codex, copilot, or antigravity")
    if not isinstance(pool.get("model"), str) or not pool["model"].strip():
        raise FleetError("Each pool needs the actual model routing key supported by its CLI")
    effort = pool.get("effort")
    if effort is not None and effort not in EFFORTS:
        raise FleetError("Reasoning effort must be supported by the selected runtime")
    if pool.get("runtime") == "copilot" and effort is not None:
        raise FleetError("Copilot CLI does not accept this adapter's effort flag; configure effort in its user settings")
    if pool.get("permissions", "restricted") not in ("restricted", "unattended"):
        raise FleetError("Pool permissions must be restricted or unattended")
    worker_repos = pool.get("workerRepos", {})
    if not isinstance(worker_repos, dict):
        raise FleetError("Pool workerRepos must map worker IDs to absolute repository paths")
    configured_slots = pool.get("slots", [])
    expected_slots = {slot_name(pool_id, number) for number in range(1, MAX_WORKERS + 1)}
    valid_slots = set(configured_slots) | expected_slots if isinstance(configured_slots, list) else expected_slots
    for worker_id, repo_path in worker_repos.items():
        if not isinstance(worker_id, str) or not WORKER_ID.fullmatch(worker_id):
            raise FleetError("workerRepos keys must be valid worker IDs")
        if worker_id not in valid_slots:
            raise FleetError("workerRepos keys must belong to this pool's worker slots")
        if not isinstance(repo_path, str) or not repo_path.strip() or not Path(repo_path).expanduser().is_absolute():
            raise FleetError("Each workerRepos value must be an absolute repository path")
    workers = pool.get("workers", 0 if allow_empty else 1)
    if isinstance(workers, bool) or not isinstance(workers, int) or workers < 0 or workers > MAX_WORKERS:
        raise FleetError("Worker count must be an integer from 0 through 6; the queue caps simultaneous waiters at six")
    pool["workers"] = workers
    if "permissions" not in pool:
        pool["permissions"] = "restricted"
    return pool


def make_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="Fleet JSON file (defaults to the local per-user configuration)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Check local setup without registering, claiming, or invoking an AI")
    models = commands.add_parser("models", help="List models without sending a prompt where the CLI supports it")
    models.add_argument("--runtime", choices=sorted(RUNTIMES), required=True)
    up = commands.add_parser("up", help="Start or resize a supervised runtime/model pool")
    up.add_argument("--pool", default="default")
    up.add_argument("--runtime", choices=sorted(RUNTIMES))
    up.add_argument("--model")
    up.add_argument("--effort", choices=sorted(EFFORTS))
    up.add_argument("--workers", type=int, default=1)
    up.add_argument("--permissions", choices=("restricted", "unattended"))
    up.add_argument("--repo", default=str(ROOT))
    up.add_argument("--worker-repo", action="append", metavar="WORKER_ID=PATH",
                    help="Assign a local repository clone to a slot; repeat for multiple workers")
    up.add_argument("--base-url", default=os.environ.get("MASTERBUILDER_PRODUCTION_URL", ""))
    up.add_argument("--env-file")
    up.add_argument("--foreground", action="store_true", help="Run one worker in the current terminal")
    scale = commands.add_parser("scale", help="Change a pool size; reductions drain active tasks")
    scale.add_argument("--pool", required=True)
    scale.add_argument("--workers", type=int, required=True)
    for name, help_text in (
        ("status", "Show per-slot worker and OS service state"),
        ("resume", "Explicitly resume one stopped, paused worker"),
        ("requeue", "Explicitly release one stopped, paused task back to the queue"),
    ):
        child = commands.add_parser(name, help=help_text)
        if name == "status":
            child.add_argument("--json", action="store_true", help="Emit machine-readable JSON (the default)")
        if name != "status":
            child.add_argument("--worker", required=True)
    stop = commands.add_parser("stop", help="Drain a pool or interrupt workers for explicit recovery")
    stop_target = stop.add_mutually_exclusive_group(required=True)
    stop_target.add_argument("--pool")
    stop_target.add_argument("--worker")
    stop_mode = stop.add_mutually_exclusive_group(required=True)
    stop_mode.add_argument("--drain", action="store_true")
    stop_mode.add_argument("--interrupt", action="store_true")
    return parser


def fleet_paths(args):
    config = Path(args.config).expanduser().resolve() if args.config else default_root() / "fleet.json"
    runtime_root = config.parent
    return config, runtime_root


def initial_config(args, config_path, state_root):
    repo = Path(getattr(args, "repo", ROOT)).expanduser().resolve()
    if not repo.is_dir():
        raise FleetError("The configured repository directory does not exist")
    env_file = getattr(args, "env_file", None)
    if not env_file:
        env_file = os.environ.get("MASTERBUILDER_ENV_FILE")
    if not env_file and (repo / ".env").is_file():
        env_file = repo / ".env"
    if env_file:
        env_file = Path(env_file).expanduser().resolve()
    docs_mirror = docs_mirror_value()
    configured_base_url = getattr(args, "base_url", None)
    if not configured_base_url and env_file:
        configured_base_url = env_value(str(env_file), "MASTERBUILDER_PRODUCTION_URL")
    if not configured_base_url and not env_file:
        configured_base_url = os.environ.get("MASTERBUILDER_PRODUCTION_URL")
    if not configured_base_url:
        raise FleetError("Set MASTERBUILDER_PRODUCTION_URL in the selected env file or pass --base-url")
    return {
        "schemaVersion": 1,
        "baseUrl": configured_base_url.strip().rstrip("/"),
        "repoPath": str(repo),
        "gitRef": "origin/main",
        "gitRemote": "origin",
        "envFile": str(env_file) if env_file else None,
        "docsMirrorDir": docs_mirror,
        "stateRoot": str(state_root / "slots"),
        "workspacesDir": str(state_root / "workspaces"),
        "pools": [],
    }


def load_fleet(path, args, state_root):
    config = read_json(path)
    if config is None:
        config = initial_config(args, path, state_root)
    if not isinstance(config, dict) or config.get("schemaVersion") != 1:
        raise FleetError("Fleet configuration must use schemaVersion 1")
    for key in ("baseUrl", "repoPath", "stateRoot", "workspacesDir"):
        if not isinstance(config.get(key), str) or not config[key].strip():
            raise FleetError("Fleet configuration is missing " + key)
        config[key] = str(Path(config[key]).expanduser().resolve()) if key != "baseUrl" else config[key].rstrip("/")
    parsed_url = urllib.parse.urlsplit(config["baseUrl"])
    if (parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username is not None
            or parsed_url.password is not None or parsed_url.query or parsed_url.fragment
            or parsed_url.path != "/masterbuilder"):
        raise FleetError("The queue base URL must be HTTPS and end in /masterbuilder, without credentials, query or fragment")
    repo = Path(config["repoPath"])
    state = Path(config["stateRoot"])
    workspaces = Path(config["workspacesDir"])
    if not repo.is_dir() or state == repo or repo in state.parents or workspaces == repo or repo in workspaces.parents:
        raise FleetError("Repository, durable worker state, and disposable workspaces must be separate")
    if state == workspaces or workspaces in state.parents or state in workspaces.parents:
        raise FleetError("Worker state and disposable workspaces cannot overlap")
    if config.get("envFile"):
        env_path = Path(config["envFile"]).expanduser().resolve()
        config["envFile"] = str(env_path)
    # An existing fleet is immutable with respect to its queue and default repository. In
    # particular, --base-url/--env-file must never be silently ignored by an `up` command.
    if getattr(args, "command", None) == "up":
        requested_repo = Path(getattr(args, "repo", ROOT)).expanduser().resolve()
        if requested_repo != repo:
            raise FleetError("Fleet belongs to another repository; use this checkout's default fleet or a separate --config")
        requested_env = getattr(args, "env_file", None)
        if requested_env and Path(requested_env).expanduser().resolve() != Path(config.get("envFile") or "").resolve():
            raise FleetError("Fleet uses a different environment file; create a separate --config")
    expected_url = getattr(args, "base_url", None) or env_value(config.get("envFile"), "MASTERBUILDER_PRODUCTION_URL")
    if not expected_url and not config.get("envFile"):
        expected_url = os.environ.get("MASTERBUILDER_PRODUCTION_URL")
    if expected_url and expected_url.strip().rstrip("/") != config["baseUrl"]:
        raise FleetError("Fleet queue does not match MASTERBUILDER_PRODUCTION_URL or --base-url; preserve its state and create a separate --config")
    if config.get("docsMirrorDir"):
        mirror = Path(config["docsMirrorDir"]).expanduser().resolve()
        config["docsMirrorDir"] = str(mirror)
    if not isinstance(config.get("pools"), list):
        raise FleetError("Fleet pools must be a JSON list")
    for pool in config["pools"]:
        validate_pool(pool, allow_empty=True)
        pool["workerRepos"] = {
            worker_id: str(Path(repo_path).expanduser().resolve())
            for worker_id, repo_path in pool.get("workerRepos", {}).items()
        }
    return config



def slot_name(pool_id, number):
    return slug("mb-" + pool_id + "-" + str(number).zfill(2))


def worker_repo_path(fleet, pool, worker_id):
    configured = pool.get("workerRepos", {}).get(worker_id, fleet["repoPath"])
    return Path(configured).expanduser().resolve()


def validate_worker_repo(fleet, pool, worker_id):
    repo = worker_repo_path(fleet, pool, worker_id)
    if not repo.is_dir():
        raise FleetError("Repository clone for worker " + worker_id + " does not exist: " + str(repo))
    state = Path(fleet["stateRoot"]).expanduser().resolve()
    workspaces = Path(fleet["workspacesDir"]).expanduser().resolve()
    if any(candidate == repo or candidate in repo.parents or repo in candidate.parents
           for candidate in (state, workspaces)):
        raise FleetError("Worker state and task workspaces must stay outside every worker repository clone")
    return repo


def parse_worker_repo_args(values):
    result = {}
    for value in values or []:
        worker_id, separator, raw_path = value.partition("=")
        if not separator or not WORKER_ID.fullmatch(worker_id) or not raw_path.strip():
            raise FleetError("--worker-repo must use WORKER_ID=absolute-path")
        if worker_id in result:
            raise FleetError("Specify --worker-repo only once for each worker ID")
        path = Path(raw_path).expanduser()
        if not path.is_absolute():
            raise FleetError("--worker-repo paths must be absolute")
        result[worker_id] = str(path.resolve())
    return result


def service_name(worker_id, state_root=None):
    instance = hashlib.sha256(os.path.normcase(str(Path(state_root or default_root()).resolve())).encode("utf-8")).hexdigest()[:12]
    return "AppBunkerMasterBuilder-" + instance + "-" + worker_id



def task_xml(worker_id, python, script, config):
    """Build a logon-scoped, least-privilege Windows task without embedding secrets."""
    username = os.environ.get("USERDOMAIN", ".") + "\\" + getpass.getuser()
    command_line = subprocess.list2cmdline([python, str(script), "run", "--config", str(config)])
    root = ET.Element("Task", {"version": "1.4", "xmlns": TASK_NS})
    registration = ET.SubElement(root, "RegistrationInfo")
    ET.SubElement(registration, "Description").text = "Persistent MasterBuilder CLI worker; configuration contains no secrets."
    triggers = ET.SubElement(root, "Triggers")
    logon = ET.SubElement(triggers, "LogonTrigger")
    ET.SubElement(logon, "Enabled").text = "true"
    ET.SubElement(logon, "UserId").text = username
    for change in ("RemoteConnect", "ConsoleConnect", "SessionUnlock"):
        session = ET.SubElement(triggers, "SessionStateChangeTrigger")
        ET.SubElement(session, "Enabled").text = "true"
        ET.SubElement(session, "StateChange").text = change
        ET.SubElement(session, "UserId").text = username
    time_trigger = ET.SubElement(triggers, "TimeTrigger")
    ET.SubElement(time_trigger, "StartBoundary").text = "2026-01-01T00:00:00"
    ET.SubElement(time_trigger, "Enabled").text = "true"
    repetition = ET.SubElement(time_trigger, "Repetition")
    ET.SubElement(repetition, "Interval").text = "PT5M"
    principals = ET.SubElement(root, "Principals")
    principal = ET.SubElement(principals, "Principal", {"id": "Author"})
    ET.SubElement(principal, "UserId").text = username
    ET.SubElement(principal, "LogonType").text = "InteractiveToken"
    ET.SubElement(principal, "RunLevel").text = "LeastPrivilege"
    settings = ET.SubElement(root, "Settings")
    for key, value in (("MultipleInstancesPolicy", "IgnoreNew"),
                       ("DisallowStartIfOnBatteries", "false"), ("StopIfGoingOnBatteries", "false"),
                       ("StartWhenAvailable", "true"), ("ExecutionTimeLimit", "PT0S")):
        ET.SubElement(settings, key).text = value
    restart = ET.SubElement(settings, "RestartOnFailure")
    ET.SubElement(restart, "Interval").text = "PT1M"
    ET.SubElement(restart, "Count").text = "999"
    actions = ET.SubElement(root, "Actions", {"Context": "Author"})
    execute = ET.SubElement(actions, "Exec")
    ET.SubElement(execute, "Command").text = python
    ET.SubElement(execute, "Arguments").text = subprocess.list2cmdline([str(script), "run", "--config", str(config)])
    # Start from Windows' guaranteed system directory. Task Scheduler can fail
    # before Python starts when an action's working directory is a Dev Drive or
    # an app-container path; all worker and repository paths are absolute.
    system_root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or "C:\\Windows"
    ET.SubElement(execute, "WorkingDirectory").text = str(PureWindowsPath(system_root) / "System32")
    # Task Scheduler rejects an XML declaration whose encoding does not match
    # the file bytes. Emit its native UTF-16 form, including the BOM.
    return ET.tostring(root, encoding="utf-16", xml_declaration=True)


@contextlib.contextmanager
def management_lock(path):
    """Prevent concurrent fleet commands from allocating the same slot."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            if not handle.read(1):
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise FleetError("Another fleet management command is still running") from None
    try:
        yield
    finally:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def run(args, timeout=30, input_text=None):
    try:
        result = subprocess.run(args, input=input_text, stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
                                universal_newlines=True, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise FleetError("An operating-system or runtime command did not complete") from None
    if result.returncode:
        raise FleetError("An operating-system or runtime command failed; inspect status before retrying")
    return result.stdout


def service_action(action, worker_id, python=None, worker_config=None, state_root=None):
    name = service_name(worker_id, state_root)
    system = platform.system()
    if system == "Windows":
        if action == "install":
            xml = task_xml(worker_id, python, worker_script(state_root), worker_config)
            task_file = Path(state_root) / (worker_id + ".task.xml")
            task_file.parent.mkdir(parents=True, exist_ok=True)
            task_file.write_bytes(xml)
            run(["schtasks.exe", "/Create", "/F", "/TN", name, "/XML", str(task_file)])
            run(["schtasks.exe", "/Run", "/TN", name])
        elif action == "start":
            run(["schtasks.exe", "/Run", "/TN", name])
        elif action == "stop":
            # Stopping the service is intentionally separate from pausing/requeueing its claim.
            run(["schtasks.exe", "/End", "/TN", name])
        elif action == "delete":
            run(["schtasks.exe", "/Delete", "/F", "/TN", name])
        return
    home = Path.home()
    if system == "Linux":
        directory = home / ".config" / "systemd" / "user"
        unit = name.lower() + ".service"
        path = directory / unit
        systemctl = shutil.which("systemctl") or "systemctl"
        if action == "install":
            directory.mkdir(parents=True, exist_ok=True)
            quoted = " ".join(shlex.quote(value) for value in (python, str(worker_script(state_root)), "run", "--config", str(worker_config)))
            worker_values = read_json(worker_config, {}) or {}
            body = ("[Unit]\nDescription=MasterBuilder worker " + worker_id +
                    "\nAfter=network-online.target\n\n[Service]\nType=simple\nExecStart=" + quoted +
                    "\nWorkingDirectory=" + shlex.quote(str(worker_values.get("repoPath") or ROOT)) +
                    "\nRestart=on-failure\nRestartSec=60\n\n[Install]\nWantedBy=default.target\n")
            path.write_text(body, encoding="utf-8")
            run([systemctl, "--user", "daemon-reload"])
            run([systemctl, "--user", "enable", "--now", unit])
        elif action == "start":
            run([systemctl, "--user", "start", unit])
        elif action == "stop":
            run([systemctl, "--user", "stop", unit])
        elif action == "delete":
            run([systemctl, "--user", "disable", "--now", unit])
            path.unlink(missing_ok=True)
            run([systemctl, "--user", "daemon-reload"])
        return
    if system == "Darwin":
        uid = os.getuid()
        label = "org.appbunker.masterbuilder." + name.lower()
        directory = home / "Library" / "LaunchAgents"
        path = directory / (label + ".plist")
        launchctl = shutil.which("launchctl") or "launchctl"
        if action == "install":
            import plistlib
            directory.mkdir(parents=True, exist_ok=True)
            worker_values = read_json(worker_config, {}) or {}
            document = {"Label": label, "ProgramArguments": [python, str(worker_script(state_root)), "run", "--config", str(worker_config)],
                        "WorkingDirectory": str(worker_values.get("repoPath") or ROOT), "RunAtLoad": True,
                        "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 60}
            with path.open("wb") as output:
                plistlib.dump(document, output)
            run([launchctl, "bootstrap", "gui/" + str(uid), str(path)])
        elif action == "start":
            run([launchctl, "kickstart", "gui/" + str(uid) + "/" + label])
        elif action == "stop":
            run([launchctl, "bootout", "gui/" + str(uid) + "/" + label])
        elif action == "delete":
            run([launchctl, "bootout", "gui/" + str(uid) + "/" + label])
            path.unlink(missing_ok=True)
        return
    raise FleetError("This operating system has no implemented worker supervisor")



def service_is_installed(worker_id, state_root=None):
    name = service_name(worker_id, state_root)
    system = platform.system()
    if system == "Windows":
        try:
            result = subprocess.run(["schtasks.exe", "/Query", "/TN", name], stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=10, check=False)
            return result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False
    if system == "Linux":
        return (Path.home() / ".config" / "systemd" / "user" / (name.lower() + ".service")).is_file()
    if system == "Darwin":
        return (Path.home() / "Library" / "LaunchAgents" / ("org.appbunker.masterbuilder." + name.lower() + ".plist")).is_file()
    return False



def save_slot(fleet, root, pool, worker_id):
    state_root = Path(fleet["stateRoot"]).resolve()
    workspaces = Path(fleet["workspacesDir"]).resolve()
    repo = validate_worker_repo(fleet, pool, worker_id)
    slot_root = root / "workers" / worker_id
    config_path = slot_root / "worker.json"
    existing_config = read_json(config_path, {}) or {} if config_path.exists() else {}
    existing_repo = existing_config.get("repoPath") if isinstance(existing_config, dict) else None
    if existing_repo and Path(existing_repo).expanduser().resolve() != repo:
        raise FleetError("Worker " + worker_id + " already has durable state for another repository clone; create a new worker slot")
    slot_root.mkdir(parents=True, exist_ok=True)
    executable = runtime_executable(pool["runtime"])
    service_executable = service_runtime_executable(pool["runtime"], executable, root)
    profile = {"runtime": pool["runtime"], "executable": service_executable, "model": pool["model"],
               "effort": pool.get("effort"), "permissions": pool.get("permissions", "restricted"),
               "cliVersion": runtime_version(executable)}
    profile_path = slot_root / "runtime.json"
    atomic_json(profile_path, profile)
    fingerprint = hashlib.sha256(json.dumps(profile, sort_keys=True).encode("utf-8")).hexdigest()
    atomic_json(slot_root / "installation.json", {
        "schemaVersion": 1, "workerId": worker_id, "runtime": pool["runtime"],
        "executable": executable, "cliVersion": profile["cliVersion"], "profileSha256": fingerprint,
    })
    worker_config = {
        "baseUrl": fleet["baseUrl"], "agentId": worker_id, "name": worker_id,
        "model": pool["model"], "repoPath": str(repo),
        "gitRef": fleet.get("gitRef", "origin/main"), "gitRemote": fleet.get("gitRemote", "origin"),
        "gitPinned": False, "gitTimeoutSeconds": 120,
        "stateDir": str(state_root / worker_id), "workspacesDir": str(workspaces),
        "envFile": fleet.get("envFile"),
        "docsMirrorDir": fleet.get("docsMirrorDir"),
        "shippingLockPath": str(Path(root) / "shipping.lock"),
        "agentCommand": [sys.executable, str(adapter_script(root)), "--profile", str(profile_path)],
        "executionTimeoutSeconds": 7200, "heartbeatSeconds": 20,
        "quotaRetrySeconds": 3600,
        "httpTimeoutSeconds": 30, "waitSeconds": 120,
    }
    atomic_json(config_path, worker_config)
    return config_path


def local_doctor(fleet, config_path, root):
    checks = []
    repo = Path(fleet["repoPath"])
    checks.append((repo.is_dir(), "repository exists"))
    for pool in fleet["pools"]:
        for worker_id in pool.get("workerRepos", {}):
            try:
                validate_worker_repo(fleet, pool, worker_id)
                valid = True
            except FleetError:
                valid = False
            checks.append((valid, "repository clone exists and is isolated for " + worker_id))
    checks.append((Path(sys.executable).is_file(), "Python executable is available"))
    checks.append((shutil.which("git") is not None, "Git is on the service account PATH"))
    gh = shutil.which("gh")
    checks.append((gh is not None, "GitHub CLI is on the service account PATH for task shipping"))
    if gh:
        checks.append((github_cli_authenticated(), "GitHub CLI has a usable authenticated account"))
    checks.append((WORKER.is_file() and ADAPTER.is_file() and (WORKER.parent / "ship.py").is_file(),
                   "worker, adapter and shipping helper source files are present"))
    env_token = os.environ.get("MASTERBUILDER_API_TOKEN") or env_value(fleet.get("envFile"), "MASTERBUILDER_API_TOKEN")
    checks.append((bool(env_token), "queue API token is available from the environment or selected env file"))
    if fleet.get("envFile"):
        checks.append((Path(fleet["envFile"]).is_file(), "selected environment file exists"))
    checks.append((Path(fleet["stateRoot"]) != repo and repo not in Path(fleet["stateRoot"]).parents,
                   "durable state is outside the repository"))
    checks.append((Path(fleet["workspacesDir"]) != repo and repo not in Path(fleet["workspacesDir"]).parents,
                   "task workspaces are outside the repository"))
    if fleet.get("docsMirrorDir"):
        checks.append((Path(fleet["docsMirrorDir"]).is_dir(), "configured documentation mirror exists"))
    checks.append((sum(pool.get("workers", 0) for pool in fleet["pools"]) <= MAX_WORKERS,
                   "configured simultaneous waiters do not exceed the queue cap"))
    for runtime in sorted({pool["runtime"] for pool in fleet["pools"]}):
        try:
            executable = runtime_executable(runtime)
            runtime_version(executable)
            ok = True
        except FleetError:
            ok = False
        checks.append((ok, runtime + " CLI is available and exposes --version"))
    print(json.dumps({"config": str(config_path), "operatingSystem": platform.system(),
                      "python": sys.version.split()[0], "checks": [{"ok": ok, "check": name} for ok, name in checks],
                      "ready": all(ok for ok, _ in checks)}, indent=2))
    return int(not all(ok for ok, _ in checks))


def worker_status(config_path, root=None):
    try:
        script = worker_script(root) if root is not None else WORKER
        output = run([sys.executable, str(script), "status", "--config", str(config_path)], timeout=12)
        return json.loads(output)
    except (FleetError, ValueError):
        return None


def pool_by_id(fleet, pool_id):
    for pool in fleet["pools"]:
        if pool["id"] == pool_id:
            return pool
    return None


def current_slots(fleet, root):
    result = []
    for pool in fleet["pools"]:
        for worker_id in pool.get("slots", []):
            directory = root / "workers" / worker_id
            config = directory / "worker.json"
            result.append((pool, worker_id, config, worker_status(config, root) if config.is_file() else None))
    return result


def ensure_service(fleet, root, pool, worker_id):
    config_path = save_slot(fleet, root, pool, worker_id)
    # /Create /F refreshes an existing Windows task definition. This keeps the
    # registered action aligned with a repaired or upgraded pinned runtime.
    if platform.system() == "Windows" or not service_is_installed(worker_id, root):
        service_action("install", worker_id, sys.executable, config_path, root)
    else:
        state = worker_status(config_path, root)
        if not state or not state.get("running"):
            service_action("start", worker_id, sys.executable, config_path, root)
    return config_path


def manage_up(args, config_path, root, fleet):
    if args.workers < 1 or args.workers > MAX_WORKERS:
        raise FleetError("Worker count must be from 1 through 6; the queue caps simultaneous waiters at six")
    if args.foreground and args.workers != 1:
        raise FleetError("Foreground mode can run exactly one worker")
    original = pool_by_id(fleet, args.pool)
    pool = dict(original) if original else {"id": args.pool, "slots": [], "permissions": "restricted"}
    pool["slots"] = list(pool.get("slots", []))
    for key in ("runtime", "model"):
        provided = getattr(args, key, None)
        if provided is not None and pool.get(key) is not None and provided != pool[key]:
            raise FleetError("Runtime/model are fixed for an existing pool; create a new pool id for the other profile")
    changes = {"workers": args.workers}
    if args.permissions is not None:
        changes["permissions"] = args.permissions
    for key in ("runtime", "model", "effort"):
        provided = getattr(args, key, None)
        if provided is not None:
            changes[key] = provided
    for key in ("runtime", "model"):
        if key not in changes and pool.get(key) is None:
            raise FleetError("First use of a pool requires --runtime and --model")
    pool.update(changes)
    validate_pool(pool)
    requested_repos = parse_worker_repo_args(getattr(args, "worker_repo", None))
    executable = runtime_executable(pool["runtime"])
    runtime_version(executable)
    token = os.environ.get("MASTERBUILDER_API_TOKEN") or env_value(fleet.get("envFile"), "MASTERBUILDER_API_TOKEN")
    if not token:
        raise FleetError("Set MASTERBUILDER_API_TOKEN or use an existing --env-file before starting workers")
    if not github_cli_authenticated():
        raise FleetError("Install and authenticate GitHub CLI for the worker account before starting a shipping fleet")
    if fleet.get("docsMirrorDir") and not Path(fleet["docsMirrorDir"]).is_dir():
        raise FleetError("The configured documentation mirror is missing; fix the path before starting workers")
    slots = list(pool.get("slots", []))
    next_id = len(slots) + 1
    while len(slots) < args.workers:
        worker_id = slot_name(pool["id"], next_id)
        next_id += 1
        if worker_id not in slots:
            slots.append(worker_id)
    pool["slots"] = slots
    pool["workers"] = args.workers
    active_slots = slots[:args.workers]
    if any(worker_id not in active_slots for worker_id in requested_repos):
        raise FleetError("--worker-repo can only assign a slot that will be active after this up command")
    worker_repos = dict(pool.get("workerRepos", {}))
    worker_repos.update(requested_repos)
    if worker_repos:
        pool["workerRepos"] = worker_repos
    validate_pool(pool)
    for worker_id in active_slots:
        repo = validate_worker_repo(fleet, pool, worker_id)
        worker_config = root / "workers" / worker_id / "worker.json"
        old_config = read_json(worker_config, {}) or {} if worker_config.exists() else {}
        old_repo = old_config.get("repoPath") if isinstance(old_config, dict) else None
        if old_repo and Path(old_repo).expanduser().resolve() != repo:
            raise FleetError("Worker " + worker_id + " already has durable state for another repository clone; create a new worker slot")
    if not args.foreground:
        for worker_id in slots[:args.workers]:
            worker_config = root / "workers" / worker_id / "worker.json"
            state = worker_status(worker_config, root) if worker_config.exists() else None
            if state and (state.get("state") == "paused" or (not state.get("running") and state.get("claim"))):
                raise FleetError("Worker " + worker_id + " has retained recovery state; inspect it before changing its pool")
    install_runtime(root, fleet)
    if original is None:
        fleet["pools"].append(pool)
    else:
        original.clear()
        original.update(pool)
    atomic_json(config_path, fleet)
    if args.foreground:
        worker_config = save_slot(fleet, root, pool, slots[0])
        return subprocess.call([sys.executable, str(worker_script(root)), "run", "--config", str(worker_config)],
                               cwd=str(validate_worker_repo(fleet, pool, slots[0])))
    for worker_id in slots[:args.workers]:
        worker_config = root / "workers" / worker_id / "worker.json"
        if worker_config.exists():
            run([sys.executable, str(worker_script(root)), "undrain", "--config", str(worker_config)])
        ensure_service(fleet, root, pool, worker_id)
    print(json.dumps({"pool": pool["id"], "runtime": pool["runtime"], "model": pool["model"],
                      "effort": pool.get("effort"), "desiredWorkers": pool["workers"],
                      "workerIds": slots[:args.workers], "status": "started"}, indent=2))
    return 0


def control_worker(args, fleet, root):
    worker_id = args.worker
    item = next((entry for entry in current_slots(fleet, root) if entry[1] == worker_id), None)
    if item is None:
        raise FleetError("The selected worker is not in this fleet configuration")
    _, _, config_path, state = item
    if state and state.get("state") not in ("paused", "stopping"):
        raise FleetError("Stop the worker and inspect its retained task before recovery")
    return subprocess.call([sys.executable, str(worker_script(root)), args.command, "--config", str(config_path)], cwd=str(ROOT))


def show_status(fleet, root):
    slots = []
    for pool, worker_id, config_path, state in current_slots(fleet, root):
        worker_config = read_json(config_path, {}) or {}
        repository = worker_config.get("repoPath", str(worker_repo_path(fleet, pool, worker_id)))
        slots.append({"id": worker_id, "runtime": pool["runtime"], "model": pool["model"],
                      "repoPath": repository,
                      "effort": pool.get("effort"), "serviceInstalled": service_is_installed(worker_id, root),
                      "worker": state or {"state": "not-started", "ready": False}})
    print(json.dumps({"repository": fleet["repoPath"], "queue": fleet["baseUrl"], "slots": slots}, indent=2))


def scale_pool(args, fleet, root, config_path):
    if args.workers < 0 or args.workers > MAX_WORKERS:
        raise FleetError("Worker count must be from 0 through 6; the queue caps simultaneous waiters at six")
    pool = pool_by_id(fleet, args.pool)
    if pool is None:
        raise FleetError("The selected pool does not exist; start it with up first")
    existing = list(pool.get("slots", []))
    desired = args.workers
    current = min(max(0, int(pool.get("workers", len(existing)))), len(existing))
    if desired < current:
        retire = existing[desired:current]
        for worker_id in retire:
            worker_config = root / "workers" / worker_id / "worker.json"
            if worker_config.is_file():
                run([sys.executable, str(worker_script(root)), "drain", "--config", str(worker_config)])
        pool["drainingSlots"] = sorted(set(pool.get("drainingSlots", []) + retire))
        pool["workers"] = desired
        atomic_json(config_path, fleet)
        print(json.dumps({"pool": pool["id"], "desiredWorkers": desired, "draining": retire}, indent=2))
        return 0
    pool["workers"] = desired
    pool["drainingSlots"] = [worker_id for worker_id in pool.get("drainingSlots", [])
                             if worker_id not in existing[:desired]]
    atomic_json(config_path, fleet)
    namespace = argparse.Namespace(workers=max(1, desired), foreground=False, pool=pool["id"],
                                   runtime=pool["runtime"], model=pool["model"], effort=pool.get("effort"),
                                   permissions=pool.get("permissions", "restricted"))
    if desired == 0:
        print(json.dumps({"pool": pool["id"], "desiredWorkers": 0, "draining": existing}, indent=2))
        return 0
    return manage_up(namespace, config_path, root, fleet)


def stop_pool(args, fleet, root, config_path):
    if args.worker:
        item = next((entry for entry in current_slots(fleet, root) if entry[1] == args.worker), None)
        if item is None:
            raise FleetError("The selected worker is not in this fleet configuration")
        _, worker_id, worker_config, _ = item
        if worker_config.is_file():
            command = "drain" if args.drain else "stop"
            run([sys.executable, str(worker_script(root)), command, "--config", str(worker_config)])
        print(json.dumps({"worker": worker_id, "requested": "drain" if args.drain else "interrupt"}, indent=2))
        return 0
    pool = pool_by_id(fleet, args.pool)
    if pool is None:
        raise FleetError("The selected pool does not exist")
    command = "drain" if args.drain else "stop"
    for worker_id in pool.get("slots", []):
        worker_config = root / "workers" / worker_id / "worker.json"
        if worker_config.is_file():
            run([sys.executable, str(worker_script(root)), command, "--config", str(worker_config)])
    if args.drain:
        pool["workers"] = 0
    atomic_json(config_path, fleet)
    print(json.dumps({"pool": pool["id"], "requested": command, "workers": pool.get("slots", [])}, indent=2))
    return 0


def main(argv=None):
    args = make_parser().parse_args(argv)
    config_path, root = fleet_paths(args)
    try:
        lock = management_lock(config_path.with_suffix(config_path.suffix + ".lock")) \
            if args.command in ("up", "scale", "stop", "resume", "requeue") else contextlib.nullcontext()
        with lock:
            fleet = load_fleet(config_path, args, root)
            if args.command == "doctor":
                return local_doctor(fleet, config_path, root)
            if args.command == "models":
                executable = runtime_executable(args.runtime)
                if args.runtime == "copilot":
                    raise FleetError("Copilot has no documented noninteractive model catalog; inspect /models in its interactive CLI")
                command = [executable, "debug", "models"] if args.runtime == "codex" else [executable, "models"]
                print(run(command, timeout=30))
                return 0
            if args.command == "up":
                return manage_up(args, config_path, root, fleet)
            if args.command == "status":
                show_status(fleet, root)
                return 0
            if args.command == "scale":
                return scale_pool(args, fleet, root, config_path)
            if args.command == "stop":
                return stop_pool(args, fleet, root, config_path)
            if args.command in ("resume", "requeue"):
                return control_worker(args, fleet, root)
            raise FleetError("Unknown fleet command")
    except (FleetError, OSError, ValueError) as error:
        message = str(error) if isinstance(error, FleetError) else "Fleet configuration or service operation failed"
        print("MasterBuilder fleet: " + message, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
