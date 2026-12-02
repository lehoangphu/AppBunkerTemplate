#!/usr/bin/env python3
"""Deploy a fresh GitHub main snapshot to the configured App Service using the signed-in Azure CLI."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import shutil
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

SUBSCRIPTION = os.environ.get("AZURE_SUBSCRIPTION_ID", "")
RESOURCE_GROUP = os.environ.get("AZURE_RESOURCE_GROUP", "")
APP = os.environ.get("AZURE_WEBAPP_NAME", "AppBunkerTemplate")
STARTUP = "gunicorn --bind=0.0.0.0 --timeout 600 --workers 1 --threads 32 --access-logfile '-' --error-logfile '-' app:app"


def run(args, cwd=None, timeout=1800):
    # Windows CreateProcess doesn't resolve az.cmd through PATHEXT like a shell does.
    program = (shutil.which(args[0]) or args[0]) if os.name == "nt" else args[0]
    result = subprocess.run([program, *args[1:]], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        # Never print Azure output: settings and authentication responses can contain credentials.
        if Path(args[0]).stem.lower() == "az":
            raise RuntimeError(f"Azure command failed ({' '.join(args[:3])}); verify login and production subscription access")
        raise RuntimeError(f"Command failed: {' '.join(args[:4])}\n{result.stderr[-2000:]}")
    return result.stdout.strip()


def azure(*args):
    az_cli = shutil.which("az") or "az"
    return run([az_cli, *args, "--subscription", SUBSCRIPTION, "--only-show-errors", "--output", "json"])


def gh(repo, endpoint, body=None):
    args = ["gh", "api", f"repos/{repo}/{endpoint}"]
    if body is not None:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as data:
            json.dump(body, data)
            data_name = data.name
        try:
            return json.loads(run([*args, "--method", "POST", "--input", data_name]))
        finally:
            with contextlib.suppress(OSError):
                os.unlink(data_name)
    return json.loads(run(args))


def snapshot(repo_path, output):
    run(["git", "fetch", "origin", "main"], cwd=repo_path)
    sha = run(["git", "rev-parse", "origin/main"], cwd=repo_path)
    data = subprocess.run(["git", "archive", "--format=zip", sha], cwd=repo_path,
                          capture_output=True, check=True).stdout
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for entry in archive.infolist():
            target = output / entry.filename
            if not target.resolve().is_relative_to(output.resolve()):
                raise RuntimeError("Unsafe repository archive path")
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(entry))
                target.chmod((entry.external_attr >> 16) & 0o777 or 0o644)
    return sha


def validate(source, python):
    web = source / "webapp"
    print("Validating WSGI import and backend tests", flush=True)
    run([python, "-c", "import app; assert callable(app.app)"], cwd=web)
    # Run every backend unittest suite required by the existing CI import/test step.
    workflow = (source / ".github/workflows/azure-webapps-python.yml").read_text()
    section = workflow.split("- name: Install dependencies and verify the app imports", 1)[1].split("\n      - name:", 1)[0]
    import shlex
    for line in section.splitlines():
        command = shlex.split(line.strip())
        if command[:4] == [".venv/bin/python", "-m", "unittest", "discover"]:
            print(f"Testing {command[command.index('-s') + 1]}", flush=True)
            run([python, *command[1:]], cwd=web)
        elif command[:2] == [".venv/bin/python", "tools/check_auth_session.py"]:
            run([python, *command[1:]], cwd=web)
        elif command[:2] == ["node", "--check"]:
            run(command, cwd=web)
    print("Backend tests and JavaScript syntax checks passed", flush=True)


def package(source, destination, sha):
    web = source / "webapp"
    marker = {"sha": sha, "deploymentMethod": "azure-cli"}
    (web / "static/release.json").write_text(json.dumps(marker) + "\n")
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(web.rglob("*")):
            relative = path.relative_to(web)
            if not path.is_file() or any(p in {".venv", "__pycache__", ".env", ".git"} for p in relative.parts):
                continue
            if path.suffix == ".pyc" or any(p.startswith("audit-") for p in relative.parts):
                continue
            zinfo = zipfile.ZipInfo.from_file(path, relative.as_posix())
            zinfo.create_system = 3
            if path.suffix == ".sh" or path.name == "run.sh":
                zinfo.external_attr = 0o100755 << 16
            else:
                zinfo.external_attr = 0o100644 << 16
            with path.open("rb") as f:
                archive.writestr(zinfo, f.read())
    with zipfile.ZipFile(destination) as archive:
        for name in ["app.py", "requirements.txt", "static/release.json"]:
            archive.getinfo(name)


def preflight():
    if not SUBSCRIPTION or not RESOURCE_GROUP:
        raise RuntimeError("Set AZURE_SUBSCRIPTION_ID and AZURE_RESOURCE_GROUP for this deployment")
    site = json.loads(azure("webapp", "show", "--resource-group", RESOURCE_GROUP, "--name", APP))
    config = json.loads(azure("webapp", "config", "show", "--resource-group", RESOURCE_GROUP, "--name", APP))
    settings = json.loads(azure("webapp", "config", "appsettings", "list", "--resource-group", RESOURCE_GROUP, "--name", APP))
    values = {entry["name"]: entry["value"] for entry in settings}
    if values.get("SCM_DO_BUILD_DURING_DEPLOYMENT", "").lower() not in {"1", "true"}:
        raise RuntimeError("Oryx build automation must be enabled")
    startup = config.get("appCommandLine", "")
    if "--workers 1" not in startup or not config.get("webSocketsEnabled"):
        raise RuntimeError("Single-worker startup and WebSockets must be configured")
    return site


def kudu_deploy(bundle, host):
    """Use the existing Entra login when CLI deployment falls back to disabled basic auth."""
    token = json.loads(azure("account", "get-access-token", "--resource", "https://management.azure.com/"))["accessToken"]
    scm = "https://" + host.replace(".", ".scm.", 1)
    headers = {"Authorization": "Bearer " + token}
    request = urllib.request.Request(scm + "/api/zipdeploy?isAsync=true", data=bundle.read_bytes(),
        headers={**headers, "Content-Type": "application/zip"}, method="POST")
    with urllib.request.urlopen(request, timeout=180) as response:
        response.read()
    deadline = time.monotonic() + 1800
    while time.monotonic() < deadline:
        request = urllib.request.Request(scm + "/api/deployments/latest", headers=headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            status = json.load(response)
        if status.get("status") == 4:
            return
        if status.get("status") == 3:
            raise RuntimeError("Authenticated ZIP deployment failed; inspect the App Service build logs")
        time.sleep(5)
    raise RuntimeError("Authenticated ZIP deployment did not finish before the deadline")


def verify(sha, host):
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"https://{host}/static/release.json?sha={sha}", timeout=20) as response:
                marker = json.load(response)
            if marker.get("sha") == sha:
                for url in [f"https://{host}/health", f"https://{host}/"]:
                    with urllib.request.urlopen(url, timeout=30) as response:
                        if response.status != 200:
                            raise RuntimeError("Application health check failed")
                return
        except (OSError, ValueError, RuntimeError):
            pass
        time.sleep(10)
    raise RuntimeError("Live revision and health could not be verified")


def deploy(repo_path, python, build_only=False, locked=False):
    spec = importlib.util.spec_from_file_location("shipping", repo_path / "webapp/masterbuilder/worker/ship.py")
    shipping = importlib.util.module_from_spec(spec); spec.loader.exec_module(shipping)
    repo = shipping.github_repo(repo_path)
    with (contextlib.nullcontext() if locked else shipping.shipping_lock(shipping.default_lock())), tempfile.TemporaryDirectory(prefix="appbunker-deploy-") as folder:
        source = Path(folder) / "source"; source.mkdir()
        sha = snapshot(repo_path, source)
        print(f"Preparing GitHub main {sha}", flush=True)
        validate(source, python)
        bundle = Path(folder) / "release.zip"
        package(source, bundle, sha)
        print(f"Validated package: {bundle.stat().st_size:,} bytes", flush=True)
        if build_only:
            return {"sha": sha, "validated": True}
        site = preflight()
        # Never roll production backwards when a second publisher has already advanced it.
        try:
            with urllib.request.urlopen(f"https://{site['defaultHostName']}/static/release.json", timeout=20) as response:
                current = json.load(response).get("sha")
        except (OSError, ValueError):
            raise RuntimeError("Cannot inspect the current production revision") from None
        if current and current != sha:
            relation = gh(repo, f"compare/{current}...{sha}")
            if relation.get("status") != "ahead":
                raise RuntimeError("Fetched main would roll back or diverge from production")
        if run(["git", "ls-remote", "origin", "refs/heads/main"], cwd=repo_path).split()[0] != sha:
            raise RuntimeError("GitHub main changed during validation; rerun with the latest revision")
        record = gh(repo, "deployments", {"ref": sha, "auto_merge": False, "required_contexts": [],
                    "environment": "production", "production_environment": True,
                    "description": "Direct Azure CLI deployment after local validation",
                    "payload": {"method": "azure-cli", "app": APP, "subscription": SUBSCRIPTION}})
        endpoint = f"deployments/{record['id']}/statuses"
        gh(repo, endpoint, {"state": "in_progress", "environment": "production", "auto_inactive": False})
        try:
            print("Deploying with the Azure CLI; existing App Service settings are retained", flush=True)
            try:
                azure("webapp", "deploy", "--resource-group", RESOURCE_GROUP, "--name", APP,
                      "--src-path", str(bundle), "--type", "zip", "--async", "false", "--timeout", "1800000")
            except RuntimeError:
                print("Retrying ZIP deployment with the existing Entra bearer login", flush=True)
                kudu_deploy(bundle, site["defaultHostName"])
            verify(sha, site["defaultHostName"])
            gh(repo, endpoint, {"state": "success", "environment": "production",
                               "environment_url": "https://" + site["defaultHostName"], "auto_inactive": True})
        except Exception:
            gh(repo, endpoint, {"state": "failure", "environment": "production", "auto_inactive": False})
            raise
        return {"deploymentUrl": record["url"], "deployedCommit": sha, "liveUrl": "https://" + site["defaultHostName"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--python", default=sys.executable, help="Python with webapp/requirements.txt installed")
    parser.add_argument("--build-only", action="store_true", help="Validate and package without changing Azure or GitHub deployments")
    args = parser.parse_args()
    try:
        print(json.dumps(deploy(args.repo.resolve(), args.python, args.build_only)))
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr); sys.exit(1)
