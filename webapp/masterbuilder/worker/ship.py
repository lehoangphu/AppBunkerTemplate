#!/usr/bin/env python3
"""Serialize same-host MasterBuilder PR merges and verify production evidence.

This helper waits without an LLM process for pull-request checks and the matching
main deployment. A local lock serializes workers using the same fleet installation.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

WORKFLOW = ".github/workflows/azure-webapps-python.yml"
COMMIT_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")
PR_URL_RE = re.compile(r"^https://github\.com/([^/]+)/([^/]+)/pull/(\d+)/?$", re.I)
MAX_SHIP_SECONDS = 60 * 60


class ShipError(Exception):
    pass


def default_lock():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "MasterBuilder" / "shipping.lock"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "masterbuilder" / "shipping.lock"


def lock_file(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            deadline = time.monotonic() + MAX_SHIP_SECONDS
            while True:
                try:
                    handle.seek(0)
                    if not handle.read(1):
                        handle.write(b"0")
                        handle.flush()
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except (PermissionError, OSError):
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(5)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        with contextlib.suppress(OSError):
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


@contextlib.contextmanager
def shipping_lock(path):
    yield from lock_file(path)


def run(command, timeout=30, cwd=None, check=True):
    environment = dict(os.environ)
    environment["GH_PROMPT_DISABLED"] = "1"
    environment["GIT_TERMINAL_PROMPT"] = "0"
    try:
        result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                timeout=timeout, check=False, universal_newlines=True,
                                env=environment)
    except (OSError, subprocess.TimeoutExpired):
        raise ShipError("A required local shipping command was unavailable or timed out") from None
    if check and result.returncode:
        raise ShipError("A GitHub or Git shipping check failed; inspect the task artifacts before retrying")
    return result


def github_repo(cwd):
    remote = run(["git", "remote", "get-url", "origin"], cwd=cwd).stdout.strip()
    match = re.search(r"(?:github\.com[:/])([^/:]+/[^/]+?)(?:\.git)?$", remote, re.I)
    if not match:
        raise ShipError("The origin remote must identify a GitHub repository")
    return match.group(1).lower()


def pr_coordinates(url, repo):
    match = PR_URL_RE.fullmatch(url.strip()) if isinstance(url, str) else None
    if not match or (match.group(1) + "/" + match.group(2)).lower() != repo:
        raise ShipError("The pull request must be an HTTPS URL in this origin repository")
    return repo, match.group(3)


def gh_json(args, repo, timeout=30):
    command = ["gh", *args]
    if command[1] != "api":
        command += ["--repo", repo]
    result = run(command, timeout=timeout, check=False)
    if result.returncode:
        raise ShipError("GitHub could not verify the pull request or deployment evidence")
    try:
        value = json.loads(result.stdout)
    except ValueError:
        raise ShipError("GitHub returned an unreadable shipping response") from None
    return value


def pr_info(repo, pr_url):
    info = gh_json(["pr", "view", pr_url, "--json", "url,state,isDraft,baseRefName,headRefOid,mergeCommit"], repo)
    if not isinstance(info, dict):
        raise ShipError("GitHub returned an invalid pull-request record")
    return info


def pr_checks(repo, pr_url):
    info = gh_json(["pr", "view", pr_url, "--json", "statusCheckRollup"], repo)
    checks = info.get("statusCheckRollup") if isinstance(info, dict) else None
    if not isinstance(checks, list):
        raise ShipError("GitHub returned an invalid pull-request check summary")
    return checks


def merge_pr(repo, pr_url):
    deadline = time.monotonic() + MAX_SHIP_SECONDS
    info = pr_info(repo, pr_url)
    if info.get("baseRefName") != "main" or info.get("isDraft"):
        raise ShipError("Shipping requires a ready pull request targeting main")
    if info.get("state") == "MERGED":
        merge = info.get("mergeCommit") or {}
        return merge.get("oid")
    if info.get("state") != "OPEN":
        raise ShipError("The pull request is closed but has not merged")
    checked_head = info.get("headRefOid")
    if not isinstance(checked_head, str) or not COMMIT_RE.fullmatch(checked_head):
        raise ShipError("GitHub did not return a full pull-request head revision")
    if pr_checks(repo, pr_url):
        checks = run(["gh", "pr", "checks", pr_url, "--watch", "--interval", "20", "--repo", repo],
                     timeout=MAX_SHIP_SECONDS, check=False)
        if checks.returncode:
            raise ShipError("Pull-request checks failed or did not finish successfully")
    info = pr_info(repo, pr_url)
    if info.get("state") == "MERGED":
        return (info.get("mergeCommit") or {}).get("oid")
    if info.get("state") != "OPEN" or info.get("headRefOid") != checked_head or info.get("baseRefName") != "main":
        raise ShipError("The pull request changed while checks ran; validate the new revision before shipping")
    merge = run(["gh", "pr", "merge", pr_url, "--squash", "--match-head-commit", checked_head,
                 "--repo", repo], timeout=60, check=False)
    if merge.returncode:
        # A lost response can follow a committed merge. Reconcile GitHub before reporting failure.
        info = pr_info(repo, pr_url)
        if info.get("state") == "MERGED":
            return (info.get("mergeCommit") or {}).get("oid")
        raise ShipError("GitHub did not confirm the pull-request merge; inspect before retrying")
    while time.monotonic() < deadline:
        info = pr_info(repo, pr_url)
        if info.get("state") == "MERGED":
            return (info.get("mergeCommit") or {}).get("oid")
        if info.get("state") != "OPEN":
            raise ShipError("The pull request closed without a confirmed merge")
        time.sleep(10)
    raise ShipError("The pull request merge did not settle within the shipping timeout")


def deployment_for(repo, commit, wait=True):
    deadline = time.monotonic() + (MAX_SHIP_SECONDS if wait else 0)
    while True:
        runs = gh_json(["run", "list", "--workflow", WORKFLOW, "--commit", commit,
                        "--limit", "20", "--json", "databaseId,status,conclusion,url,headSha,headBranch,event"], repo)
        if not isinstance(runs, list):
            raise ShipError("GitHub returned an invalid deployment run list")
        candidates = [item for item in runs if item.get("headSha", "").lower() == commit.lower()
                      and item.get("headBranch") == "main" and item.get("event") == "push"]
        if candidates:
            selected = max(candidates, key=lambda item: int(item.get("databaseId") or 0))
            status = selected.get("status")
            if status == "completed":
                if selected.get("conclusion") != "success":
                    raise ShipError("The production deployment workflow failed")
                return selected
        if not wait or time.monotonic() >= deadline:
            raise ShipError("No successful production deployment was confirmed for the merge commit")
        time.sleep(15)


def allowed_host(host):
    host = (host or "").lower().rstrip(".")
    configured = urllib.parse.urlsplit(os.environ.get("MASTERBUILDER_PRODUCTION_URL", "").strip()).hostname
    configured = (configured or "").lower().rstrip(".")
    if configured and (host == configured or host.endswith("." + configured)):
        return True
    return host.endswith(".azurewebsites.net")


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlsplit(newurl)
        if parsed.scheme != "https" or not allowed_host(parsed.hostname):
            raise ShipError("The live endpoint redirected outside the production host")
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def get_json(url, timeout=20):
    opener = urllib.request.build_opener(SafeRedirect())
    try:
        with opener.open(url, timeout=timeout) as response:
            if response.status < 200 or response.status >= 300:
                raise ShipError("The live endpoint did not return a successful response")
            raw = response.read(64 * 1024 + 1)
    except (OSError, urllib.error.URLError, TimeoutError):
        raise ShipError("The live deployment endpoint could not be reached") from None
    if len(raw) > 64 * 1024:
        raise ShipError("The live deployment marker exceeded its size limit")
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise ShipError("The live deployment marker was not valid JSON") from None


def verify_live(repo, commit, live_url, wait=True):
    parsed = urllib.parse.urlsplit(live_url)
    if parsed.scheme != "https" or not allowed_host(parsed.hostname) or parsed.username or parsed.password:
        raise ShipError("liveUrl must be an HTTPS URL on the configured production host")
    opener = urllib.request.build_opener(SafeRedirect())
    deadline = time.monotonic() + (10 * 60 if wait else 0)
    marker_url = urllib.parse.urlunsplit(("https", parsed.netloc, "/static/release.json", "", ""))
    while True:
        try:
            request = urllib.request.Request(live_url, headers={"Cache-Control": "no-cache"})
            with opener.open(request, timeout=20) as response:
                if response.status < 200 or response.status >= 300:
                    raise ShipError("The task live URL did not return a successful response")
            marker = get_json(marker_url)
            deployed = marker.get("sha") if isinstance(marker, dict) else None
            if isinstance(deployed, str) and COMMIT_RE.fullmatch(deployed):
                compare = gh_json(["api", "repos/" + repo + "/compare/" + commit + "..." + deployed], repo)
                if compare.get("status") in ("ahead", "identical"):
                    return deployed
        except ShipError:
            if not wait or time.monotonic() >= deadline:
                raise
        except (OSError, urllib.error.URLError, TimeoutError):
            if not wait or time.monotonic() >= deadline:
                raise ShipError("The task live URL or deployed revision marker could not be verified") from None
        if not wait or time.monotonic() >= deadline:
            raise ShipError("The deployed revision marker does not contain the merge commit or a descendant")
        time.sleep(15)


def verify(repo, pr_url, merge_commit, deployment_url, live_url):
    if not isinstance(merge_commit, str) or not COMMIT_RE.fullmatch(merge_commit):
        raise ShipError("mergeCommit must be a full commit revision")
    _, pr_number = pr_coordinates(pr_url, repo)
    info = pr_info(repo, pr_url)
    merge = info.get("mergeCommit") or {}
    if (info.get("state") != "MERGED" or info.get("baseRefName") != "main"
            or merge.get("oid", "").lower() != merge_commit.lower()):
        raise ShipError("The reported PR or merge revision does not match GitHub main")
    deployment = deployment_for(repo, merge_commit, wait=False)
    if deployment.get("url") != deployment_url:
        raise ShipError("deploymentUrl does not identify the successful run for this merge revision")
    deployed = verify_live(repo, merge_commit, live_url, wait=False)
    return {"pullRequest": info.get("url", pr_url), "pullRequestNumber": pr_number,
            "mergeCommit": merge_commit.lower(), "deploymentUrl": deployment_url,
            "liveUrl": live_url, "deployedCommit": deployed.lower()}


def ship(repo, pr_url, live_url, lock_path):
    pr_coordinates(pr_url, repo)
    with shipping_lock(lock_path):
        merge_commit = merge_pr(repo, pr_url)
        if not isinstance(merge_commit, str) or not COMMIT_RE.fullmatch(merge_commit):
            raise ShipError("GitHub did not confirm a full main merge revision")
        deployment = deployment_for(repo, merge_commit)
        deployed = verify_live(repo, merge_commit, live_url)
        return {"pullRequest": pr_url, "mergeCommit": merge_commit.lower(),
                "deploymentUrl": deployment["url"], "liveUrl": live_url,
                "deployedCommit": deployed.lower()}


def persist_shipping_evidence(evidence):
    """Persist the helper's verified output for the task adapter to reconcile."""
    destination = os.environ.get("MB_SHIPPING_EVIDENCE_FILE")
    if not destination:
        return
    path = Path(destination).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".new")
    descriptor = os.open(str(temporary), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        json.dump(evidence, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    os.replace(str(temporary), str(path))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=os.getcwd())
    sub = parser.add_subparsers(dest="command", required=True)
    merge = sub.add_parser("ship", help="Merge one checked PR and wait for matching production evidence")
    merge.add_argument("--pr", required=True)
    merge.add_argument("--live-url", required=True)
    check = sub.add_parser("verify", help="Independently verify result evidence without mutating GitHub")
    check.add_argument("--pr", required=True)
    check.add_argument("--merge-commit", required=True)
    check.add_argument("--deployment-url", required=True)
    check.add_argument("--live-url", required=True)
    args = parser.parse_args(argv)
    try:
        repo_path = Path(args.repo).resolve()
        repo = github_repo(repo_path)
        if args.command == "ship":
            result = ship(repo, args.pr, args.live_url,
                          os.environ.get("MB_SHIP_LOCK") or default_lock())
            persist_shipping_evidence(result)
        else:
            result = verify(repo, args.pr, args.merge_commit, args.deployment_url, args.live_url)
        print(json.dumps(result, indent=2))
        return 0
    except (ShipError, OSError, ValueError, TypeError, AttributeError) as error:
        print("MasterBuilder shipping: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
