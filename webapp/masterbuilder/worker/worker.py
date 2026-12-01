#!/usr/bin/env python3
"""Persistent MasterBuilder supervisor. Run directly; no webapp dependencies."""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import json
import logging
from logging.handlers import RotatingFileHandler
import math
import os
from pathlib import Path
import random
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

PROTOCOL = 1
# The detail API includes images in both files and legacy pictures. Its 20 MiB
# decoded attachment allowance can therefore exceed 53 MiB after JSON/base64.
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
QUOTA_RETRY_SECONDS = 60 * 60


class WorkerError(Exception):
    pass


class ApiError(WorkerError):
    def __init__(self, status, retry_after=0):
        self.status = status
        self.retry_after = retry_after
        super().__init__(f"Queue request failed (HTTP {status or 'transport error'})")


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + ".new")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(value, output, ensure_ascii=False, allow_nan=False)
        output.flush()
        os.fsync(output.fileno())
    for attempt in range(20):
        try:
            os.replace(temporary, path)
            break
        except PermissionError:
            # Windows readers may briefly omit FILE_SHARE_DELETE while inspecting status.
            if attempt == 19:
                raise
            time.sleep(.025)


def env_values(path):
    values = {}
    if path:
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:]
            if "=" in line and not line.startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("'\"")
    return values


def positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise WorkerError(f"{name} must be a positive finite number")
    return value


def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise WorkerError("Configuration must be a JSON object")
    for key in ("baseUrl", "agentId", "name", "model", "repoPath", "stateDir", "workspacesDir"):
        if not isinstance(cfg.get(key), str) or not cfg[key].strip():
            raise WorkerError(f"Missing configuration: {key}")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", cfg["agentId"]):
        raise WorkerError("agentId must contain only letters, numbers, underscores and hyphens")
    url = urllib.parse.urlsplit(cfg["baseUrl"])
    if url.scheme not in ("https", "http") or not url.netloc or url.username or url.password or url.query or url.fragment:
        raise WorkerError("baseUrl must be an HTTP(S) URL without credentials, query or fragment")
    if url.scheme != "https" and url.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise WorkerError("HTTP is allowed only for local testing")
    cfg["baseUrl"] = cfg["baseUrl"].rstrip("/")
    for key in ("repoPath", "stateDir", "workspacesDir", "envFile", "docsMirrorDir",
                "shippingLockPath"):
        if cfg.get(key):
            item = Path(cfg[key]).expanduser()
            if not item.is_absolute():
                raise WorkerError(f"{key} must be an absolute host path")
            cfg[key] = str(item.resolve())
    repo, state, workspaces = (Path(cfg[k]) for k in ("repoPath", "stateDir", "workspacesDir"))
    if not repo.is_dir():
        raise WorkerError("repoPath does not exist")
    if state == repo or repo in state.parents or state == workspaces or workspaces in state.parents:
        raise WorkerError("stateDir must be outside repository and disposable workspaces")
    if workspaces == repo or repo in workspaces.parents:
        raise WorkerError("workspacesDir must be outside repoPath")
    if cfg.get("envFile") and not Path(cfg["envFile"]).is_file():
        raise WorkerError("envFile must already exist")
    command = cfg.get("agentCommand")
    if not isinstance(command, list) or not command or any(not isinstance(a, str) or not a or "\0" in a for a in command):
        raise WorkerError("agentCommand must be a nonempty argv array")
    positive(cfg.get("executionTimeoutSeconds"), "executionTimeoutSeconds")
    for key, default in (("heartbeatSeconds", 20), ("httpTimeoutSeconds", 30),
                         ("waitSeconds", 120), ("gitTimeoutSeconds", 120),
                         ("quotaRetrySeconds", QUOTA_RETRY_SECONDS)):
        cfg[key] = positive(cfg.get(key, default), key)
    if cfg["waitSeconds"] > 170 or cfg["heartbeatSeconds"] > 60:
        raise WorkerError("waitSeconds must be <=170 and heartbeatSeconds <=60")
    cfg.setdefault("gitRef", "origin/main")
    cfg.setdefault("gitRemote", "origin")
    cfg.setdefault("gitPinned", False)
    if not isinstance(cfg["gitRef"], str) or not cfg["gitRef"] or cfg["gitRef"].startswith("-"):
        raise WorkerError("gitRef must be a revision, not an option")
    if not isinstance(cfg["gitRemote"], str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", cfg["gitRemote"]):
        raise WorkerError("gitRemote must be a configured remote name")
    if not isinstance(cfg["gitPinned"], bool):
        raise WorkerError("gitPinned must be a boolean")
    if cfg["gitPinned"]:
        if not re.fullmatch(r"[0-9a-fA-F]{40,64}", cfg["gitRef"]):
            raise WorkerError("Pinned gitRef must be a full commit ID")
    elif not cfg["gitRef"].startswith(cfg["gitRemote"] + "/") or cfg["gitRef"].endswith("/"):
        raise WorkerError("Tracking gitRef must name a remote branch, such as origin/main")
    return cfg


class Lock:
    def __init__(self, directory):
        self.path = Path(directory) / "worker.lock"
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.handle = self.path.open("a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.handle.seek(0)
                if not self.handle.read(1):
                    self.handle.write(b"0")
                    self.handle.flush()
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            self.handle = None
            raise WorkerError("Worker is already running; stop it before recovery")
        return self

    def __exit__(self, *_):
        if self.handle:
            if os.name == "nt":
                import msvcrt
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            self.handle.close()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class WindowsJob:
    """Kill the whole adapter tree even when its root exits or this worker crashes."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        class BasicLimits(ctypes.Structure):
            _fields_ = [("processTime", ctypes.c_int64), ("jobTime", ctypes.c_int64),
                        ("flags", wintypes.DWORD), ("minWorkingSet", ctypes.c_size_t),
                        ("maxWorkingSet", ctypes.c_size_t), ("activeProcesses", wintypes.DWORD),
                        ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                        ("scheduling", wintypes.DWORD)]

        class IoCounters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in (
                "readOps", "writeOps", "otherOps", "readBytes", "writeBytes", "otherBytes")]

        class Limits(ctypes.Structure):
            _fields_ = [("basic", BasicLimits), ("io", IoCounters),
                        ("processMemory", ctypes.c_size_t), ("jobMemory", ctypes.c_size_t),
                        ("peakProcessMemory", ctypes.c_size_t), ("peakJobMemory", ctypes.c_size_t)]

        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.api.CreateJobObjectW.restype = wintypes.HANDLE
        self.api.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        self.api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.handle = self.api.CreateJobObjectW(None, None)
        limits = Limits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.handle or not self.api.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            self.close()
            raise WorkerError("Windows process-tree containment is unavailable")

    def start(self, process):
        import ctypes
        from ctypes import wintypes
        if not self.api.AssignProcessToJobObject(self.handle, int(process._handle)):
            process.kill()
            process.wait()
            raise WorkerError("Cannot contain adapter in Windows Job Object; launch refused")
        native = ctypes.WinDLL("ntdll")
        native.NtResumeProcess.argtypes = [wintypes.HANDLE]
        native.NtResumeProcess.restype = wintypes.LONG
        if native.NtResumeProcess(int(process._handle)) != 0:
            self.close()
            raise WorkerError("Cannot resume contained Windows adapter")

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def windows_process_alive(pid):
    import ctypes
    from ctypes import wintypes
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.OpenProcess.restype = wintypes.HANDLE
    api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = api.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        if ctypes.get_last_error() == 87:  # ERROR_INVALID_PARAMETER: PID no longer exists
            return False
        raise WorkerError("Cannot determine prior adapter process status; inspect permissions")
    try:
        return api.WaitForSingleObject(handle, 0) != 0
    finally:
        api.CloseHandle(handle)


class Worker:
    def __init__(self, cfg):
        self.cfg = cfg
        self.directory = Path(cfg["stateDir"])
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.directory / "state.json"
        self.stop_path = self.directory / "stop.json"
        self.drain_path = self.directory / "drain.json"
        self.stopping = False
        self.child = None
        self.job = None
        self.token = os.environ.get("MASTERBUILDER_API_TOKEN") or env_values(cfg.get("envFile")).get("MASTERBUILDER_API_TOKEN")
        self.identity = {k: cfg[k] for k in ("baseUrl", "agentId", "model", "repoPath", "workspacesDir")}
        self.state = {"identity": self.identity, "state": "starting", "requestId": None, "claim": None}
        if self.path.exists():
            try:
                self.state = json.loads(self.path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                raise WorkerError("Local state is unreadable; preserve it and reconcile the server before recovery")
            if self.state.get("identity") != self.identity:
                raise WorkerError("State belongs to a different worker/configuration; do not overwrite it")
        self.log = logging.getLogger("masterbuilder-worker-" + cfg["agentId"])
        self.log.setLevel(logging.INFO)
        self.log.propagate = False
        if not self.log.handlers:
            handler = RotatingFileHandler(self.directory / "worker.log", maxBytes=262144, backupCount=2)
            handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            self.log.addHandler(handler)
        self.opener = urllib.request.build_opener(NoRedirect())

    def save(self, **updates):
        previous = self.state.get("state")
        self.state.update(updates)
        self.state["updatedAt"] = time.time()
        atomic_json(self.path, self.state)
        if self.state.get("state") != previous:
            self.log.info("state=%s", self.state["state"])

    def stopped(self):
        return self.stopping or self.stop_path.exists()

    def draining(self):
        return self.drain_path.exists()

    def release_for_drain(self):
        """Release a task only when no adapter has been launched for its claim."""
        if self.child is not None or self.state.get("adapterPid"):
            return False
        request_id = self.state.get("requestId")
        if request_id:
            if not self.state.get("claim"):
                try:
                    self.reconcile()
                except ApiError as error:
                    if error.status == 404:
                        self.save(requestId=None)
                    else:
                        raise
            claim = self.state.get("claim")
            if claim:
                state = claim.get("state")
                if state == "waiting" and claim.get("taskId") is None:
                    self.action("release")
                    self.clear_claim()
                elif state == "claimed":
                    self.action("pause", reason="Worker drained before adapter launch")
                    self.action("release")
                    self.clear_claim()
                elif state in ("done", "released"):
                    self.clear_claim()
                else:
                    self.save(state="paused", lastError="Drain found a claim requiring operator recovery")
                    return False
            if self.state.get("requestId"):
                self.save(requestId=None, claim=None)
        self.save(state="stopping", lastError=None, pid=None)
        return True

    def sleep(self, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and not self.stopped():
            time.sleep(min(.2, max(0, deadline - time.monotonic())))

    def request(self, path, data=None, timeout=None, text=False):
        if not self.token:
            raise WorkerError("MASTERBUILDER_API_TOKEN is unavailable")
        url = path if path.startswith(("http://", "https://")) else self.cfg["baseUrl"] + path
        if urllib.parse.urlsplit(url)[:2] != urllib.parse.urlsplit(self.cfg["baseUrl"])[:2]:
            raise WorkerError("Instruction URL must use the queue origin")
        body = None if data is None else json.dumps(data, allow_nan=False).encode()
        req = urllib.request.Request(url, data=body, headers={
            "Authorization": "Bearer " + self.token, "Content-Type": "application/json",
        })
        try:
            with self.opener.open(req, timeout=timeout or self.cfg["httpTimeoutSeconds"]) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise WorkerError("Queue response exceeds size limit")
            self.save(lastQueueContact=time.time())
            return raw.decode("utf-8") if text else json.loads(raw)
        except urllib.error.HTTPError as error:
            retry = error.headers.get("Retry-After", "0")
            try:
                retry = max(0, min(120, float(retry)))
            except ValueError:
                retry = 0
            raise ApiError(error.code, retry) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ApiError(0) from None
        except (ValueError, UnicodeError):
            raise WorkerError("Queue response is not valid JSON/UTF-8") from None

    def claim_path(self):
        return "/api/workers/{}/claims/{}".format(self.cfg["agentId"], self.state["requestId"])

    def action(self, action, **data):
        return self.request(self.claim_path() + "/" + action,
                            {"leaseId": self.state["claim"]["leaseId"], **data})

    def reconcile(self):
        reply = self.request(self.claim_path())
        claim = reply.get("claim")
        if not isinstance(claim, dict) or claim.get("requestId") != self.state["requestId"] or claim.get("agentId") != self.cfg["agentId"]:
            raise WorkerError("Queue returned an inconsistent claim")
        self.save(claim=claim)
        return reply

    def pause(self, reason):
        unresolved_pid = self.state.get("adapterPid") if self.child is None else None
        self.terminate()
        self.save(state="paused", lastError=reason, adapterPid=unresolved_pid)
        self.log.warning("paused: %s", reason)
        if self.state.get("claim"):
            try:
                reply = self.action("pause", reason=reason)
                self.save(claim=reply.get("claim", self.state["claim"]), pauseReported=True)
            except WorkerError:
                self.save(pauseReported=False)

    def terminate(self):
        if not self.child:
            if self.job:
                self.job.close()
                self.job = None
            return
        if os.name == "nt":
            if self.job:
                self.job.close()
                self.job = None
            elif self.child.poll() is None:
                self.child.kill()
        else:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.child.pid, signal.SIGTERM)
            try:
                self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.child.pid, signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.child.wait(timeout=5)
        self.child = None
        self.save(childShutdownConfirmed=True)

    def prerequisite(self):
        if not self.token:
            raise WorkerError("MASTERBUILDER_API_TOKEN is unavailable")
        if not shutil.which(self.cfg["agentCommand"][0]):
            raise WorkerError("Configured adapter executable is unavailable")
        if not shutil.which("git"):
            raise WorkerError("Git executable is unavailable")

    def server_config(self):
        info = self.request("/config")
        if info.get("workerProtocolVersion") != PROTOCOL:
            raise WorkerError("Server requires an explicit worker protocol upgrade")
        version = info.get("agentDocVersion")
        instructions = info.get("workerInstructionsUrl")
        if not isinstance(version, int) or not isinstance(instructions, str):
            raise WorkerError("Server did not advertise versioned execution instructions")
        heartbeat = self.cfg["heartbeatSeconds"]
        for key in ("agentHeartbeatTimeoutSeconds", "taskHeartbeatIntervalSeconds"):
            if key in info:
                heartbeat = min(heartbeat, positive(info[key], key) / 2)
        self.save(agentDocVersion=version, workerInstructionsUrl=instructions,
                  executionHeartbeatSeconds=heartbeat)
        return info

    def clear_claim(self):
        self.save(state="waiting", requestId=None, claim=None, adapterPid=None,
                  workspace=None, taskDir=None, notification=None, result=None,
                  lastError=None, executionStage=None, quotaRetryCount=0, quotaRetryAt=None)

    def recover(self):
        if not self.state.get("requestId"):
            return
        try:
            reply = self.reconcile()
        except ApiError as error:
            if error.status == 404 and not self.state.get("claim") and self.state.get("state") not in ("launching", "executing", "finalizing"):
                return
            raise
        claim = reply["claim"]
        if self.state.get("adapterPid"):
            self.pause("Interrupted adapter process tree requires operator inspection")
        elif claim["state"] in ("done", "released"):
            self.clear_claim()
        elif self.state.get("state") == "paused":
            return
        elif claim["state"] == "waiting" and claim.get("taskId") is None:
            if self.state.get("state") in ("preparing", "launching", "executing", "finalizing"):
                self.pause("Local execution evidence conflicts with an idle server request")
            else:
                self.save(claim=None)
        elif claim["state"] == "paused":
            self.save(state="paused", lastError="Server claim is paused; explicit operator recovery required")
        elif self.state.get("state") in ("preparing", "launching", "executing") or claim["state"] == "executing":
            self.pause("Interrupted or uncertain adapter execution; inspect surviving processes before explicit recovery")
        elif self.state.get("state") == "finalizing":
            if self.state.get("notification") and self.state.get("result"):
                self.finalize()
            else:
                self.pause("Uncertain notification; inspect server receipt before explicit recovery")

    def git(self, *args):
        """Run bounded, noninteractive preparation with lease renewal and tree cleanup."""
        environment = dict(os.environ)
        environment.pop("MASTERBUILDER_API_TOKEN", None)
        environment.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
        self.action("heartbeat")
        self.save(state="preparing", executionStage="git", childShutdownConfirmed=False, adapterPid=None)
        kwargs = {"start_new_session": True} if os.name != "nt" else {
            "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | 0x4,
        }
        if os.name == "nt":
            self.job = WindowsJob()
        try:
            if self.stopped():
                raise WorkerError("Worker stopped during Git preparation")
            self.child = subprocess.Popen(
                ["git", "-C", self.cfg["repoPath"], *args], env=environment,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **kwargs,
            )
            self.save(adapterPid=self.child.pid)
            if self.job:
                self.job.start(self.child)
            deadline = time.monotonic() + self.cfg["gitTimeoutSeconds"]
            while True:
                if self.stopped():
                    raise WorkerError("Worker stopped during Git preparation")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise WorkerError("Git preparation exceeded gitTimeoutSeconds")
                try:
                    output, _ = self.child.communicate(timeout=min(
                        remaining, self.state["executionHeartbeatSeconds"],
                    ))
                    if self.child.returncode:
                        raise WorkerError("Git preparation failed; inspect source configuration and credentials")
                    return output.decode("utf-8").strip()
                except subprocess.TimeoutExpired:
                    self.action("heartbeat")
        finally:
            self.terminate()
            self.save(adapterPid=None)

    def prepare(self):
        claim = self.state["claim"]
        key = self.state["requestId"] + "-" + claim["leaseId"]
        safe = uuid.uuid5(uuid.NAMESPACE_URL, key).hex
        task_dir = self.directory / "tasks" / safe
        task_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        workspace = Path(self.cfg["workspacesDir"]) / safe
        self.save(taskDir=str(task_dir), workspace=str(workspace))
        if workspace.exists():
            raise WorkerError("Execution workspace already exists; operator review required")
        workspace.parent.mkdir(parents=True, exist_ok=True)
        source_ref = self.cfg["gitRef"]
        fetched_ref = None
        if not self.cfg["gitPinned"]:
            branch = source_ref[len(self.cfg["gitRemote"]) + 1:]
            fetched_ref = "refs/masterbuilder/" + safe
            remote_ref = "refs/remotes/" + self.cfg["gitRemote"] + "/" + branch
            self.git("fetch", "--no-tags", "--no-recurse-submodules", "--",
                     self.cfg["gitRemote"],
                     "+refs/heads/" + branch + ":" + fetched_ref,
                     "+refs/heads/" + branch + ":" + remote_ref)
            source_ref = fetched_ref
        source_commit = self.git("rev-parse", "--verify", source_ref + "^{commit}")
        if not re.fullmatch(r"[0-9a-fA-F]{40,64}", source_commit):
            raise WorkerError("Git did not resolve a full source commit")
        self.save(sourceCommit=source_commit)
        self.git("worktree", "add", "-b", "mb-worker-" + safe, str(workspace), source_commit)
        if fetched_ref:
            self.git("update-ref", "-d", fetched_ref, source_commit)
        if self.cfg.get("envFile"):
            ignored = subprocess.run(["git", "-C", str(workspace), "check-ignore", "--quiet", ".env"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            if ignored.returncode:
                raise WorkerError("Workspace root .env must be Git-ignored before copying secrets")
            # The queue credential belongs to the supervisor, not its adapter.
            lines = Path(self.cfg["envFile"]).read_text(encoding="utf-8-sig").splitlines()
            lines = [line for line in lines if not re.match(r"\s*(?:export\s+)?MASTERBUILDER_API_TOKEN\s*=", line)]
            env_path = workspace / ".env"
            fd = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as output:
                output.write("\n".join(lines) + "\n")
        task = self.request("/api/tasks/" + urllib.parse.quote(str(claim["taskId"]), safe=""))["task"]
        files = task.get("files") or []
        hydrated = []
        for index, item in enumerate(files):
            data_url = item.get("dataUrl", "")
            if not isinstance(data_url, str) or not re.match(r"^data:[^,]*;base64,", data_url):
                raise WorkerError("Attachment has an unsupported encoding")
            try:
                content = base64.b64decode(data_url.split(",", 1)[1], validate=True)
            except ValueError:
                raise WorkerError("Attachment base64 is invalid") from None
            name = str(item.get("filename") or "attachment")
            suffix = Path(name).suffix
            if not re.fullmatch(r"\.[A-Za-z0-9]{1,12}", suffix):
                suffix = ".bin"
            attachment = task_dir / f"attachment-{index:04d}{suffix}"
            attachment.write_bytes(content)
            hydrated.append({"filename": name, "path": str(attachment),
                             "mimeType": item.get("mimeType"), "sizeBytes": len(content)})
        def sanitize(value):
            if isinstance(value, dict):
                return {k: sanitize(v) for k, v in value.items() if k not in ("dataUrl", "data", "images", "files")}
            if isinstance(value, list):
                return [sanitize(v) for v in value]
            if isinstance(value, str) and value.startswith("data:"):
                return "[attachment materialized separately]"
            return value
        packet = sanitize(task)
        packet["files"] = hydrated
        packet["workspace"] = str(workspace)
        atomic_json(task_dir / "task.json", packet)
        info = self.server_config()
        instructions = self.request(info["workerInstructionsUrl"], text=True)
        if not instructions.strip() or len(instructions.encode()) > 65536:
            raise WorkerError("Execution instructions are empty or oversized")
        latest = self.request("/config")
        if latest.get("workerProtocolVersion") != PROTOCOL or latest.get("agentDocVersion") != info["agentDocVersion"]:
            raise WorkerError("Execution instructions changed during preparation; explicit recovery required")
        (task_dir / "execute.md").write_text(instructions, encoding="utf-8")
        # Keep the adapter's canonical artifact outside the repository, and stage read-only agent
        # inputs inside its workspace so every CLI (including Antigravity) can read them without
        # expanding filesystem permissions outside that task's worktree.
        agent_dir = workspace / ".masterbuilder"
        agent_attachments = agent_dir / "attachments"
        agent_attachments.mkdir(parents=True, exist_ok=True)
        agent_packet = json.loads(json.dumps(packet))
        for item in agent_packet.get("files", []):
            source = Path(item["path"])
            target = agent_attachments / source.name
            shutil.copyfile(source, target)
            item["path"] = str(target)
        atomic_json(agent_dir / "task.json", agent_packet)
        (agent_dir / "execute.md").write_text(instructions, encoding="utf-8")
        git_pointer = workspace / ".git"
        if git_pointer.is_file():
            pointer = git_pointer.read_text(encoding="utf-8").strip()
            if pointer.lower().startswith("gitdir:"):
                git_dir = Path(pointer.split(":", 1)[1].strip())
                if not git_dir.is_absolute():
                    git_dir = workspace / git_dir
                git_dir = git_dir.resolve()
                exclude = git_dir / "info" / "exclude"
                exclude.parent.mkdir(parents=True, exist_ok=True)
                text = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
                if "/.masterbuilder/" not in text.splitlines():
                    with exclude.open("a", encoding="utf-8") as output:
                        if text and not text.endswith("\n"):
                            output.write("\n")
                        output.write("/.masterbuilder/\n")
        task_ship_script = workspace / "webapp" / "masterbuilder" / "worker" / "ship.py"
        if not task_ship_script.is_file():
            raise WorkerError("The selected source revision does not contain the pinned shipping helper")
        self.save(pinnedAgentDocVersion=info["agentDocVersion"],
                  pinnedInstructionsSha256=hashlib.sha256(instructions.encode()).hexdigest(),
                  agentTaskFile=str(agent_dir / "task.json"), agentPromptFile=str(agent_dir / "execute.md"))
        return task_dir, workspace

    def execute(self):
        if self.stopped():
            raise WorkerError("Worker stopped before task execution")
        task_dir, workspace = self.prepare()
        if self.stopped():
            raise WorkerError("Worker stopped during task preparation")
        if self.draining():
            self.release_for_drain()
            return
        started = self.action("start")
        self.save(claim=started.get("claim", self.state["claim"]), state="launching",
                  executionStage="launch-intent", executionStartedAt=time.time(), childShutdownConfirmed=False)
        if self.draining():
            self.release_for_drain()
            return
        environment = dict(os.environ)
        environment.pop("MASTERBUILDER_API_TOKEN", None)
        environment.update({
            "MB_TASK_FILE": str(task_dir / "task.json"), "MB_PROMPT_FILE": str(task_dir / "execute.md"),
            "MB_RESULT_FILE": str(task_dir / "result.json"), "MB_WORKSPACE": str(workspace),
            "MB_MODEL": self.cfg["model"], "MB_TASK_ID": str(self.state["claim"]["taskId"]),
        })
        # Service accounts do not inherit an interactive shell's deployment settings.
        origin = urllib.parse.urlsplit(self.cfg["baseUrl"])
        environment["MASTERBUILDER_PRODUCTION_URL"] = urllib.parse.urlunsplit(
            (origin.scheme, origin.netloc, "", "", ""))
        environment["MB_AGENT_TASK_FILE"] = self.state["agentTaskFile"]
        environment["MB_AGENT_PROMPT_FILE"] = self.state["agentPromptFile"]
        environment["MB_SOURCE_COMMIT"] = self.state.get("sourceCommit", "")
        if self.cfg.get("docsMirrorDir"):
            environment["MB_DOCS_MIRROR_DIR"] = self.cfg["docsMirrorDir"]
        environment["MB_SHIP_SCRIPT"] = str(Path(workspace) / "webapp" / "masterbuilder" / "worker" / "ship.py")
        if self.cfg.get("shippingLockPath"):
            environment["MB_SHIP_LOCK"] = self.cfg["shippingLockPath"]
        # Adapter output is deliberately discarded: it can contain secrets and unbounded
        # progress output. Structured task evidence belongs in result.json.
        quota_retries = int(self.state.get("quotaRetryCount", 0))
        while True:
            kwargs = {"start_new_session": True} if os.name != "nt" else {
                "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | 0x4,  # CREATE_SUSPENDED
            }
            if os.name == "nt":
                self.job = WindowsJob()
            if self.stopped():
                raise WorkerError("Worker stopped before adapter launch")
            self.child = subprocess.Popen(self.cfg["agentCommand"], cwd=workspace, env=environment,
                                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL, **kwargs)
            self.save(state="executing", adapterPid=self.child.pid, executionStage="spawned")
            if self.job:
                self.job.start(self.child)
            deadline = time.monotonic() + self.cfg["executionTimeoutSeconds"]
            heartbeat = time.monotonic()
            failed_heartbeats = 0
            while self.child.poll() is None:
                if self.stopped():
                    raise WorkerError("Worker stopped during task execution")
                if time.monotonic() >= deadline:
                    raise WorkerError("Adapter exceeded executionTimeoutSeconds")
                if time.monotonic() >= heartbeat:
                    try:
                        response = self.action("heartbeat")
                        if response.get("claim", {}).get("state") == "paused":
                            raise WorkerError("Server paused this claim")
                        failed_heartbeats = 0
                        heartbeat = time.monotonic() + self.state["executionHeartbeatSeconds"]
                    except ApiError as error:
                        if error.status in (0, 408, 429, 500, 502, 503, 504) and failed_heartbeats < 5:
                            failed_heartbeats += 1
                            self.log.warning("Transient heartbeat error %s (attempt %s/5); will retry",
                                             error.status, failed_heartbeats)
                            heartbeat = time.monotonic() + min(5, self.state["executionHeartbeatSeconds"])
                        else:
                            raise
                self.sleep(min(.2, max(0, heartbeat - time.monotonic()),
                               max(0, deadline - time.monotonic())))
            code = self.child.returncode
            self.terminate()
            self.save(adapterPid=None)
            if not code:
                break
            status_path = task_dir / "runtime-status.json"
            try:
                runtime_status = json.loads(status_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                runtime_status = {}
            if runtime_status.get("status") == "model_unavailable":
                raise WorkerError("Configured model is unavailable in the selected AI CLI; fix the worker runtime before resuming")
            if runtime_status.get("status") != "quota_exhausted":
                raise WorkerError(f"Adapter exited with code {code}; no automatic retry")

            quota_retries += 1
            retry_delay = self.cfg["quotaRetrySeconds"]
            retry_at = time.monotonic() + retry_delay
            self.save(state="waiting_quota", executionStage="quota-wait",
                      quotaRetryCount=quota_retries,
                      quotaRetryAt=time.time() + retry_delay,
                      lastError="AI runtime usage limit reached; retrying this task hourly")
            self.log.warning("AI runtime quota exhausted; waiting one hour before retry %s", quota_retries)
            heartbeat = time.monotonic() + self.state["executionHeartbeatSeconds"]
            failed_quota_heartbeats = 0
            while time.monotonic() < retry_at:
                if self.stopped():
                    raise WorkerError("Worker stopped while waiting for AI runtime quota reset")
                if time.monotonic() >= heartbeat:
                    try:
                        response = self.action("heartbeat")
                        if response.get("claim", {}).get("state") == "paused":
                            raise WorkerError("Server paused this claim while waiting for quota")
                        failed_quota_heartbeats = 0
                        heartbeat = time.monotonic() + self.state["executionHeartbeatSeconds"]
                    except ApiError as error:
                        if error.status in (0, 408, 429, 500, 502, 503, 504) and failed_quota_heartbeats < 5:
                            failed_quota_heartbeats += 1
                            self.log.warning("Transient quota-wait heartbeat error %s (attempt %s/5); will retry",
                                             error.status, failed_quota_heartbeats)
                            heartbeat = time.monotonic() + min(5, self.state["executionHeartbeatSeconds"])
                        else:
                            raise
                self.sleep(min(.2, max(0, heartbeat - time.monotonic()),
                               max(0, retry_at - time.monotonic())))
            self.save(state="launching", executionStage="quota-retry", quotaRetryAt=None)
        result_path = task_dir / "result.json"
        if not result_path.is_file() or result_path.stat().st_size > 1024 * 1024:
            raise WorkerError("Adapter did not produce a bounded structured result")
        result = validate_result(json.loads(result_path.read_text(encoding="utf-8")))
        self.save(result=result, state="finalizing", executionStage="result-validated")
        self.finalize()

    def finalize(self):
        result = self.state["result"]
        if not self.state.get("notification"):
            self.save(state="finalizing", executionStage="notifying")
            try:
                reply = self.action("notify", report=result["report"])
            except WorkerError:
                self.pause("Notification outcome uncertain; review receipt, do not blindly resend")
                return
            claim = reply.get("claim", self.state["claim"])
            notification = reply.get("notification") or claim.get("notification")
            if not isinstance(notification, dict) or notification.get("status") not in ("accepted", "failed", "unavailable", "no_recipient"):
                self.pause("Notification outcome unknown; operator review required")
                return
            self.save(claim=claim, notification=notification, executionStage="notified")
        fields = {k: result[k] for k in ("report", "creditsUsed", "tokensUsed") if k in result}
        self.save(executionStage="completing")
        try:
            reply = self.action("complete", **fields)
        except ApiError:
            # Completion is idempotent, but first establish what the server committed.
            reply = self.reconcile()
            if reply["claim"]["state"] != "done":
                reply = self.action("complete", **fields)
        if reply.get("claim", {}).get("state") != "done":
            raise WorkerError("Completion was not confirmed")
        self.clear_claim()

    def run(self):
        self.save(pid=os.getpid(), processStartedAt=time.time())
        if self.stop_path.exists():
            self.save(state="paused", lastError="Explicit stop is persistent; resume before running")
        attempt = 0
        recovered = False
        registered = False
        try:
            while not self.stopped():
                if self.draining():
                    if self.release_for_drain():
                        break
                    if self.state.get("state") == "paused":
                        continue
                if self.state.get("state") == "paused":
                    self.sleep(1)
                    continue
                try:
                    self.prerequisite()
                    if not recovered:
                        self.recover()
                        recovered = True
                        if self.state.get("state") == "paused":
                            continue
                    self.server_config()
                    if not registered:
                        self.request("/api/agents/register", {
                            "agentId": self.cfg["agentId"], "name": self.cfg["name"],
                            "model": self.cfg["model"], "available": True,
                        })
                        registered = True
                    if not self.state.get("requestId"):
                        self.save(requestId=uuid.uuid4().hex)
                    self.save(state="waiting")
                    reply = self.request("/api/workers/" + self.cfg["agentId"] + "/wait", {
                        "name": self.cfg["name"], "model": self.cfg["model"],
                        "requestId": self.state["requestId"], "waitSeconds": self.cfg["waitSeconds"],
                    }, timeout=self.cfg["waitSeconds"] + self.cfg["httpTimeoutSeconds"])
                    if reply.get("workerProtocolVersion") != PROTOCOL:
                        raise WorkerError("Wait response has incompatible protocol")
                    self.save(lastWaitContact=time.time(), lastError=None)
                    attempt = 0
                    claim = reply.get("claim")
                    if not claim:
                        if reply.get("reason") == "busy":
                            self.sleep(2 + random.random())
                        elif reply.get("reason") != "timeout":
                            raise WorkerError("Wait returned an unknown outcome")
                        continue
                    if claim.get("requestId") != self.state["requestId"] or claim.get("agentId") != self.cfg["agentId"]:
                        raise WorkerError("Wait returned a different worker's claim")
                    self.save(claim=claim)
                    if self.draining():
                        self.release_for_drain()
                    elif claim["state"] in ("done", "released"):
                        self.clear_claim()
                    elif claim["state"] != "claimed":
                        self.pause("Recovered non-idle claim requires operator review")
                    else:
                        self.execute()
                except ApiError as error:
                    if self.state.get("claim") or error.status not in (0, 408, 429, 500, 502, 503, 504):
                        self.pause(str(error))
                    else:
                        attempt = min(attempt + 1, 7)
                        self.save(state="starting", lastError=str(error))
                        self.sleep(max(error.retry_after, min(60, 2 ** attempt) + random.random()))
                except (WorkerError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                    reason = str(error) if isinstance(error, WorkerError) else f"Local {type(error).__name__}; review workspace/state"
                    self.pause(reason)
        finally:
            if self.child:
                self.pause("Worker stopped during execution")
            if self.state.get("state") != "paused":
                self.save(state="stopping")
            self.save(pid=None)


def validate_result(result):
    if not isinstance(result, dict) or result.get("status") not in ("completed", "blocked", "failed"):
        raise WorkerError("Adapter result status must be completed, blocked or failed")
    if result["status"] != "completed":
        raise WorkerError("Adapter reported " + result["status"] + "; explicit recovery required")
    for key in ("report", "prUrl", "mergeCommit", "deploymentUrl", "liveUrl"):
        if not isinstance(result.get(key), str) or not result[key].strip():
            raise WorkerError("Completed adapter result lacks " + key)
    for key in ("prUrl", "deploymentUrl", "liveUrl"):
        url = urllib.parse.urlsplit(result[key])
        if url.scheme != "https" or not url.netloc or url.username or url.password:
            raise WorkerError("Completed adapter result has invalid " + key)
    if not re.fullmatch(r"[0-9a-fA-F]{40,64}", result["mergeCommit"]):
        raise WorkerError("mergeCommit must be a full commit hash")
    for key in ("creditsUsed", "tokensUsed"):
        if key in result:
            number = result[key]
            if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number) or number < 0:
                raise WorkerError(key + " must be a measured nonnegative finite number")
            if key == "tokensUsed" and (not isinstance(number, int) or number > 2147483647):
                raise WorkerError("tokensUsed must be a measured nonnegative 32-bit integer")
    return result


def operator(worker, command, confirm_child_stopped=False):
    state = worker.state
    if command == "status":
        try:
            with Lock(worker.directory):
                running = False
        except WorkerError:
            running = True
        last_wait = state.get("lastWaitContact") or 0
        ready = (
            running and state.get("state") == "waiting"
            and last_wait >= state.get("processStartedAt", float("inf"))
            and time.time() - last_wait < worker.cfg["waitSeconds"] + worker.cfg["httpTimeoutSeconds"] + 60
        )
        print(json.dumps({k: state.get(k) for k in (
            "state", "pid", "adapterPid", "requestId", "claim", "lastQueueContact",
            "lastWaitContact", "lastError", "updatedAt", "executionStage", "executionStartedAt",
            "executionHeartbeatSeconds",
        )} | {"running": running, "ready": ready,
              "draining": worker.draining(),
              "executionTimeoutSeconds": worker.cfg["executionTimeoutSeconds"]}, indent=2))
        return
    if command == "stop":
        atomic_json(worker.stop_path, {"requestedAt": time.time()})
        return
    if command == "drain":
        atomic_json(worker.drain_path, {"requestedAt": time.time()})
        return
    if command == "undrain":
        worker.drain_path.unlink(missing_ok=True)
        return
    with Lock(worker.directory):
        if state.get("state") not in ("paused", "stopping"):
            raise WorkerError("Recovery requires a stopped, paused worker")
        if state.get("adapterPid"):
            if os.name == "nt":
                if windows_process_alive(state["adapterPid"]):
                    raise WorkerError("Prior adapter process still exists; inspect/terminate it before recovery")
                if not confirm_child_stopped:
                    raise WorkerError("Inspect the previous adapter tree, then use --confirm-child-stopped")
            else:
                try:
                    os.killpg(state["adapterPid"], 0)
                except ProcessLookupError:
                    worker.save(adapterPid=None, childShutdownConfirmed=True)
                else:
                    raise WorkerError("Prior adapter process group still exists; inspect/terminate it before recovery")
        if state.get("childShutdownConfirmed") is False and not confirm_child_stopped:
            raise WorkerError("Interrupted launch requires process-tree inspection and --confirm-child-stopped")
        if confirm_child_stopped:
            worker.save(adapterPid=None, childShutdownConfirmed=True)
        if state.get("requestId"):
            try:
                reply = worker.reconcile()
            except ApiError as error:
                if error.status != 404 or state.get("claim"):
                    raise
                reply = {"claim": None}
            claim = reply.get("claim")
            if claim and claim["state"] == "waiting" and claim.get("taskId") is None:
                if command == "requeue":
                    worker.action("release")
                    worker.clear_claim()
                else:
                    worker.save(state="starting", claim=None, lastError=None)
            elif claim and claim["state"] not in ("done", "released"):
                if claim["state"] != "paused":
                    reply = worker.action("pause", reason="Explicit operator recovery")
                    worker.save(claim=reply.get("claim", claim))
                action = "resume" if command == "resume" else "release"
                reply = worker.action(action)
                worker.save(claim=reply["claim"])
                if command == "resume":
                    resumed = reply["claim"]
                    if resumed["state"] == "finalizing":
                        receipt = resumed.get("notification")
                        result = state.get("result")
                        if (not isinstance(receipt, dict)
                                or receipt.get("status") not in ("accepted", "failed", "unavailable", "no_recipient")
                                or not isinstance(result, dict)
                                or not resumed.get("report")
                                or result.get("report") != resumed["report"]):
                            worker.pause("Finalization evidence is missing or differs from the server report")
                            raise WorkerError("Cannot safely resume finalization; inspect retained result and receipt")
                        validate_result(result)
                        worker.save(state="finalizing", notification=receipt, result=result,
                                    executionStage="notified", lastError=None)
                    else:
                        worker.save(state="starting", executionStage=None, result=None,
                                    notification=None, workspace=None, taskDir=None)
                else:
                    worker.clear_claim()
            else:
                worker.clear_claim()
        else:
            worker.save(state="starting", lastError=None)
        worker.stop_path.unlink(missing_ok=True)
        worker.drain_path.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "status", "stop", "drain", "undrain", "resume", "requeue"))
    parser.add_argument("--config", required=True)
    parser.add_argument("--confirm-child-stopped", action="store_true",
                        help="After inspecting an interrupted launch, attest its adapter tree has stopped")
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        if args.command in ("drain", "undrain"):
            operator(Worker(cfg), args.command, args.confirm_child_stopped)
            return 0
        if args.command != "run":
            operator(Worker(cfg), args.command, args.confirm_child_stopped)
            return 0
        with Lock(cfg["stateDir"]):
            worker = Worker(cfg)
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, lambda *_: setattr(worker, "stopping", True))
            worker.run()
        return 0
    except (WorkerError, OSError, ValueError) as error:
        # Never echo arbitrary config/HTTP bodies (they can contain credentials).
        print(str(error) if isinstance(error, WorkerError) else
              f"Worker configuration/state error: {type(error).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
