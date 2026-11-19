"""Offline contract checks for the platform feedback widget.

Run from ``webapp`` with ``python tools\\check_feedback.py``. This deliberately leaves the GitHub
App and Blob settings unset, so it cannot create an Issue or access production media.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("GITHUB_APP_ID", None)
os.environ.pop("GITHUB_APP_INSTALLATION_ID", None)
os.environ.pop("GITHUB_APP_PRIVATE_KEY", None)
os.environ.setdefault("FLASK_SECRET_KEY", "feedback-check-secret")

import app as webapp  # noqa: E402
import feedback  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def main() -> int:
    client = webapp.app.test_client()
    anonymous = client.get("/")
    check("shared widget is absent for anonymous users", "feedback-trigger" not in anonymous.get_data(as_text=True))
    check("config remains available without authentication", client.get("/feedback/config").status_code == 200)
    check("anonymous submit is refused", client.post("/feedback/submit").status_code == 401)

    with client.session_transaction() as session:
        session["user"] = {"sub": "check-user", "email": "check@example.test", "name": "Check User"}
    signed = client.get("/")
    check("shared widget renders for a Google session", "feedback-trigger" in signed.get_data(as_text=True))
    config = client.get("/feedback/config").get_json()
    check("GitHub setup is reported as disabled", config["authenticated"] and not config["enabled"])
    csrf_response = client.post("/feedback/submit", json={"text": "offline contract check"})
    check("signed-in submit without same-origin CSRF is refused", csrf_response.status_code == 403 and csrf_response.get_json()["error"] == "csrf_failed")
    with client.session_transaction() as session:
        csrf = session["feedback_csrf"]
    response = client.post(
        "/feedback/submit",
        json={"text": "offline contract check"},
        headers={"Origin": "http://localhost", "X-CSRF-Token": csrf, "Idempotency-Key": "feedback-check"},
    )
    check("missing GitHub setup returns stable 503", response.status_code == 503 and response.get_json()["error"] == "setup_required")

    check("routes are registered", {"/feedback/config", "/feedback/submit", "/feedback/media/<attachment_id>"}.issubset(
        {str(rule) for rule in webapp.app.url_map.iter_rules()}
    ))
    print()
    if failures:
        print(f"FAILED: {len(failures)}")
        return 1
    print("All feedback contract checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
