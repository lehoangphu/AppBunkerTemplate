"""Verify the AppBunker admin role and console.

Run from ``webapp/``::

    python tools\\check_admin.py

The interesting assertions are the negative ones. A console that renders nicely for its author but
is reachable by a stranger, or that quietly denies the admin the moment the database hiccups, has
failed in exactly the ways that matter — so those are what this checks hardest:

* every ``/admin`` route refuses an anonymous caller **and** a signed-in non-admin;
* the Admin button is absent from the launcher for both of them, and present for an admin;
* a database outage still admits the seeded admin, rather than locking them out when they most
  need to look;
* the period filter buckets rows by the window it names;
* the console is not a registry app, so it never appears on the launcher or counts as an app open.

No network and no live database: the store is stubbed, so this runs anywhere.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Deterministic identity before anything imports the module under test.
os.environ.setdefault("APPBUNKER_ADMIN_EMAILS", "")
os.environ.setdefault("FLASK_SECRET_KEY", "check-admin-secret")

import admins  # noqa: E402
import app as webapp  # noqa: E402
from admin import usage  # noqa: E402
from registry import SUB_APPS  # noqa: E402

ADMIN = "lehoangphu@gmail.com"
STRANGER = "someone.else@example.com"

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  -- {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def signed_in_as(client, email: str | None) -> None:
    """Put a user in the session, or clear it. Mirrors what auth.callback writes."""
    with client.session_transaction() as session:
        if email is None:
            session.pop("user", None)
        else:
            session["user"] = {"sub": f"sub-{email}", "email": email, "name": email.split("@")[0]}


ADMIN_ROUTES = ["/admin/", "/admin/api/overview", "/admin/api/apps/timer", "/admin/api/admins"]


def main() -> int:
    webapp.app.config.update(TESTING=True)
    client = webapp.app.test_client()

    # --- The role itself ------------------------------------------------------------------
    print("== the admin role ==")
    real_emails = admins.admin_emails

    admins.admin_emails = lambda refresh=False: frozenset({ADMIN})
    try:
        check("the seeded first admin is an admin", admins.is_admin(ADMIN))
        check("a stranger is not", not admins.is_admin(STRANGER))
        check("capitalisation does not matter", admins.is_admin("LeHoangPhu@Gmail.COM"))
        check("an empty address is not an admin", not admins.is_admin(""))
        check(
            "is_admin() outside a request context answers instead of crashing",
            admins.is_admin() is False,
            "no request means nobody is signed in",
        )
    finally:
        admins.admin_emails = real_emails

    # A database outage must not become an access outage: the fallback is the seed list.
    def explode(refresh=False):
        raise RuntimeError("no database configured")

    real_ensure = admins.ensure_schema
    admins.ensure_schema = explode
    try:
        admins._invalidate()
        check(
            "a database outage still admits the seeded admin",
            admins.is_admin(ADMIN),
            "falls back to the seed list, does not deny",
        )
        check("a database outage does not admit a stranger", not admins.is_admin(STRANGER))
    finally:
        admins.ensure_schema = real_ensure
        admins._invalidate()

    # --- The gate -------------------------------------------------------------------------
    print("\n== the gate ==")
    admins.admin_emails = lambda refresh=False: frozenset({ADMIN})
    try:
        signed_in_as(client, None)
        codes = {route: client.get(route).status_code for route in ADMIN_ROUTES}
        check("anonymous is refused everywhere", all(c == 403 for c in codes.values()), str(codes))

        signed_in_as(client, STRANGER)
        codes = {route: client.get(route).status_code for route in ADMIN_ROUTES}
        check("a signed-in non-admin is refused everywhere", all(c == 403 for c in codes.values()), str(codes))

        signed_in_as(client, ADMIN)
        codes = {route: client.get(route).status_code for route in ADMIN_ROUTES}
        check("the admin is allowed everywhere", all(c == 200 for c in codes.values()), str(codes))

        check(
            "an unknown app slug is a 404, not a 500",
            client.get("/admin/api/apps/no-such-app").status_code == 404,
        )
    finally:
        admins.admin_emails = real_emails

    # --- The button -----------------------------------------------------------------------
    print("\n== the button ==")
    admins.admin_emails = lambda refresh=False: frozenset({ADMIN})
    try:
        signed_in_as(client, ADMIN)
        html_admin = client.get("/").get_data(as_text=True)
        signed_in_as(client, STRANGER)
        html_other = client.get("/").get_data(as_text=True)
        signed_in_as(client, None)
        html_anon = client.get("/").get_data(as_text=True)

        check("the admin sees the Admin button", 'class="masthead-admin"' in html_admin)
        check("a signed-in non-admin does not", 'class="masthead-admin"' not in html_other)
        check("an anonymous visitor does not", 'class="masthead-admin"' not in html_anon)
        check(
            "the button points at the console",
            'href="/admin/"' in html_admin or 'href="/admin"' in html_admin,
        )
    finally:
        admins.admin_emails = real_emails

    # --- Period windows -------------------------------------------------------------------
    print("\n== period filters ==")
    now = datetime(2026, 8, 24, 12, 0, tzinfo=timezone.utc)
    for period, days in (("day", 1), ("week", 7), ("month", 30)):
        since, previous = usage.window(period, now)
        check(
            f"'{period}' is the last {days} day(s)",
            since == now - timedelta(days=days) and previous == now - timedelta(days=days * 2),
        )
    check("'all' has no window", usage.window("all", now) == (None, None))
    check("an unknown period falls back to the default", usage.normalise_period("fortnight") == usage.DEFAULT_PERIOD)
    check("a missing period falls back to the default", usage.normalise_period(None) == usage.DEFAULT_PERIOD)

    # --- The two telemetry columns must agree ---------------------------------------------
    print("\n== instrumented vs unknown ==")
    watched = usage.AppUsage(slug="x", name="X", url="/x", events=0, users=0)
    unwatched = usage.AppUsage(slug="y", name="Y", url="/y", events=0, users=None)
    check(
        "an instrumented app with no traffic is instrumented",
        watched.instrumented,
        "0 events is a measurement, not an absence",
    )
    check("an app nothing watches is not", not unwatched.instrumented)
    check(
        "the flag is serialised for the client",
        watched.as_dict()["instrumented"] is True and unwatched.as_dict()["instrumented"] is False,
    )
    admins.admin_emails = lambda refresh=False: frozenset({ADMIN})
    real_overview = usage.overview
    usage.overview = lambda *args, **kwargs: [
        usage.AppUsage(slug="watched", name="Watched", url="/watched", opens=5, events=0, users=0),
        usage.AppUsage(slug="unwatched", name="Unwatched", url="/unwatched", opens=5, events=0, users=None),
    ]
    try:
        signed_in_as(client, ADMIN)
        html = client.get("/admin/").get_data(as_text=True)
        watched_row = html.split('data-slug="watched"')[1].split("</tr>")[0]
        unwatched_row = html.split('data-slug="unwatched"')[1].split("</tr>")[0]
        # The template used to decide per column, and Jinja truthiness made a real 0 render as an em
        # dash while the neighbouring cell printed 0 — contradicting itself in one row.
        check(
            "a watched app with no traffic shows 0 in BOTH telemetry columns",
            watched_row.count(">0<") >= 2 and "&mdash;" not in watched_row,
            "0 events and 0 users, never an em dash",
        )
        check(
            "an unwatched app shows an em dash in both",
            unwatched_row.count("ad-nil") >= 2,
        )
    finally:
        usage.overview = real_overview
        admins.admin_emails = real_emails

    # --- Trend arithmetic -----------------------------------------------------------------
    print("\n== trend ==")
    row = usage.AppUsage(slug="x", name="X", url="/x", opens=10, previous_opens=5)
    check("a doubling reads as +100%", abs(row.trend - 1.0) < 1e-9, f"trend={row.trend}")
    row = usage.AppUsage(slug="x", name="X", url="/x", opens=5, previous_opens=10)
    check("a halving reads as -50%", abs(row.trend + 0.5) < 1e-9, f"trend={row.trend}")
    row = usage.AppUsage(slug="x", name="X", url="/x", opens=5, previous_opens=0)
    check(
    "no baseline is None, not a fabricated percentage",
    row.trend is None,
    "0 -> 5 is 'new', not '+500%'",
    )

    # --- Not an app -----------------------------------------------------------------------
    print("\n== the console is not an app ==")
    slugs = {item.url.strip("/").split("/")[0] for item in SUB_APPS}
    check("/admin is not in the registry", "admin" not in slugs)
    check("so it is not in the launcher's open-tracking map", "admin" not in webapp._APP_PATHS)
    admins.admin_emails = lambda refresh=False: frozenset({ADMIN})
    try:
        signed_in_as(client, ADMIN)
        check(
            "and it has no PWA manifest",
            client.get("/admin/manifest.webmanifest").status_code == 404,
        )
    finally:
        admins.admin_emails = real_emails

    print("\n" + ("ALL PASSED" if not failures else f"FAILURES ({len(failures)}): {failures}"))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
