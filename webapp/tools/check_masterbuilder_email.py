"""Browser check: the ACS email failover banner on the MasterBuilder dashboard.

The failover this banner reports is **silent by construction** — when the primary ACS resource is
down the backup sends the mail and it still arrives, so nothing about the email itself would ever
reveal that a resource has been dead for weeks. The banner is the only thing that says so, which
makes it exactly the kind of UI that must be driven in a real browser: asserting the JSON from
Python proves the server can describe the problem, not that anyone would ever see it.

Three states, each stubbed on ``GET /api/board`` (the poll the dashboard already makes every five
seconds, so no waiting and no real outage is needed):

  * healthy pool          -> no banner at all;
  * primary down, backup serving -> a banner naming the dead resource *and* the one now serving;
  * every resource down   -> a banner that says there is nothing left to fall back to, which is a
    materially different message and must not be collapsed into the first.

Usage:  python webapp\\tools\\check_masterbuilder_email.py [--base http://127.0.0.1:9007]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

from playwright.sync_api import sync_playwright

EMPTY_PAGE = {"items": [], "total": 0, "page": 1, "pages": 1, "perPage": 5}

QUEUE_OK = {
    "ready": 0,
    "readyModels": [],
    "readyOldestAgeSeconds": None,
    "unservedModels": [],
    "liveAgentModels": [],
    "stalled": False,
    "waiting": 0,
}


def resource(name: str, role: str, healthy: bool) -> dict:
    return {
        "name": name,
        "role": role,
        "endpoint": f"https://{name}.unitedstates.communication.azure.com",
        "healthy": healthy,
        "cooldownSeconds": 0 if healthy else 47,
    }


def board(email: dict) -> dict:
    return {
        "counts": {"ready": 0, "running": 0, "done": 0},
        "pending": EMPTY_PAGE,
        "running": EMPTY_PAGE,
        "completed": EMPTY_PAGE,
        "queue": QUEUE_OK,
        "waiting": 0,
        "email": email,
    }


HEALTHY = {
    "configured": True,
    "backup": True,
    "degraded": False,
    "serving": "primary-acs",
    "resources": [resource("primary-acs", "primary", True), resource("backup-acs", "backup", True)],
}

FAILED_OVER = {
    "configured": True,
    "backup": True,
    "degraded": True,
    "serving": "backup-acs",
    "resources": [resource("primary-acs", "primary", False), resource("backup-acs", "backup", True)],
}

ALL_DOWN = {
    "configured": True,
    "backup": True,
    "degraded": True,
    "serving": None,
    "resources": [resource("primary-acs", "primary", False), resource("backup-acs", "backup", False)],
}

UNCONFIGURED = {
    "configured": False,
    "backup": False,
    "degraded": False,
    "serving": None,
    "resources": [],
}


def read_banner(page, base: str, email: dict) -> tuple[bool, str]:
    """Load the dashboard's Queue tab with a stubbed board and report the banner's state."""
    page.route(
        "**/masterbuilder/api/board*",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(board(email)),
        ),
    )
    page.goto(base + "/masterbuilder/", wait_until="domcontentloaded")
    page.click("#mb-tab-queue")
    banner = page.locator("#mb-email-health")
    # The board poll is what fills it, so wait for the element to settle rather than racing it.
    page.wait_for_timeout(1500)
    visible = banner.is_visible()
    return visible, (banner.inner_text().strip() if visible else "")


def check_server_side() -> list[str]:
    """Assert what the *server* reports, in the app's own interpreter.

    The browser half above stubs ``/api/board``, so it can only prove the dashboard renders what it
    is given. This half proves the server gives it the truth, and it guards one bug specifically:
    ``serving`` must go **null** when every resource is cooling down. ``acs_pool`` deliberately
    keeps trying a cooling resource (all-failed and nothing-configured are different states), so the
    obvious implementation — "the resource the pool would try first" — names the dead primary and
    the banner then tells the operator their mail is going out through a resource that is down.
    """
    webapp = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    python = os.path.join(webapp, ".venv", "Scripts", "python.exe")
    snippet = (
        "import sys, os, json\n"
        f"sys.path.insert(0, r'{webapp}')\n"
        f"os.chdir(r'{webapp}')\n"
        "import app  # loads .env\n"
        "from masterbuilder import api, mailer\n"
        "pool = mailer.pool()\n"
        "names = [r.name for r in pool.all_resources()]\n"
        "out = {'names': names}\n"
        "out['healthy'] = api._email_health()\n"
        "for r in pool.all_resources():\n"
        "    pool._mark_failed(r, RuntimeError('check'))\n"
        "out['alldown'] = api._email_health()\n"
        "pool._blocked_until.clear()\n"
        "print(json.dumps(out))\n"
    )
    result = subprocess.run(
        [python if os.path.isfile(python) else sys.executable, "-c", snippet],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        return [f"server-side check failed to run:\n{result.stdout}\n{result.stderr}"]

    data = json.loads(result.stdout.strip().splitlines()[-1])
    problems: list[str] = []
    if not data["names"]:
        print("SKIP  server-side: no ACS email resource configured in this environment")
        return problems

    healthy, alldown = data["healthy"], data["alldown"]
    if healthy["degraded"] or healthy["serving"] != data["names"][0]:
        problems.append(f"a healthy pool should serve the primary, said {healthy!r}")
    if not alldown["degraded"]:
        problems.append("every resource failed and degraded stayed false")
    if alldown["serving"] is not None:
        problems.append(
            f"every resource failed but serving named {alldown['serving']!r} — that resource is down"
        )
    if not problems:
        print("OK    server-side: serving=%s healthy, null when every resource is down"
              % healthy["serving"])
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:9007")
    args = parser.parse_args()

    failures: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for label, email, want_visible, want_words in (
                ("healthy", HEALTHY, False, []),
                ("unconfigured", UNCONFIGURED, False, []),
                ("failed over", FAILED_OVER, True, ["primary-acs", "backup-acs"]),
                ("all down", ALL_DOWN, True, ["primary-acs", "backup-acs"]),
            ):
                page = browser.new_page(viewport={"width": 1200, "height": 900})
                visible, text = read_banner(page, args.base, email)
                page.close()

                if visible != want_visible:
                    failures.append(
                        f"{label}: banner visible={visible}, expected {want_visible} ({text!r})"
                    )
                    continue
                missing = [word for word in want_words if word not in text]
                if missing:
                    failures.append(f"{label}: banner is missing {missing} — said {text!r}")
                    continue
                print(f"OK    {label}: " + (text if visible else "no banner, as expected"))

            # The two degraded messages must differ: "we failed over and it still works" and "there
            # is nothing left" call for different reactions from whoever reads them.
            page = browser.new_page(viewport={"width": 1200, "height": 900})
            _, failed_text = read_banner(page, args.base, FAILED_OVER)
            page.close()
            page = browser.new_page(viewport={"width": 1200, "height": 900})
            _, down_text = read_banner(page, args.base, ALL_DOWN)
            page.close()
            if failed_text == down_text:
                failures.append("failed-over and all-down show the same message")
            else:
                print("OK    the two degraded states say different things")
        finally:
            browser.close()

    failures.extend(check_server_side())

    if failures:
        for failure in failures:
            print("FAIL  " + failure)
        return 1
    print("\nAll email-banner checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
