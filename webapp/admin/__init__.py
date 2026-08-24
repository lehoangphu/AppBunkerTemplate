"""The AppBunker admin console — usage across every app, for platform admins only.

This is a *platform* surface, not an app on the launcher, and the difference is deliberate:

* It is **not** in ``registry.SUB_APPS``, so it never appears in the app directory, is never framed
  in the launcher's iframe, gets no PWA manifest, and is not counted as an app open. Registering it
  would put an admin-only page in front of every visitor and make the console pollute the very
  numbers it reports.
* Every route is gated **server-side** on :func:`admins.is_admin`. The Admin button in the home
  masthead is only a display decision; a button that is merely absent is not an access control, and
  the URL is guessable.

A non-admin gets ``403`` whether or not they are signed in. That is on purpose: distinguishing
"not signed in" from "signed in but not an admin" would confirm the console exists to anyone poking
at the URL, and there is nothing here a stranger needs to know about.
"""

from __future__ import annotations

from functools import wraps

from flask import Blueprint, abort, jsonify, render_template, request

import admins
from registry import SUB_APPS

from . import usage

bp = Blueprint(
    "admin",
    __name__,
    url_prefix="/admin",
    template_folder="templates",
    static_folder="static",
)


def admin_only(view):
    """Refuse anyone who is not a platform admin, before the view runs."""

    @wraps(view)
    def guarded(*args, **kwargs):
        if not admins.is_admin():
            abort(403)
        return view(*args, **kwargs)

    return guarded


@bp.route("/", strict_slashes=False)
@admin_only
def index():
    """The console. Server-rendered so it is useful with JavaScript off."""
    period = usage.normalise_period(request.args.get("period"))
    rows = usage.overview(SUB_APPS, period)
    return render_template(
        "admin/index.html",
        rows=rows,
        period=period,
        periods=list(usage.PERIODS),
        totals=usage.totals(rows),
        # An empty table has two very different causes, and the page must not present them alike:
        # nothing has been used yet, or the database is unreachable.
        degraded=not rows,
        admin_list=admins.list_admins(),
    )


@bp.route("/api/overview")
@admin_only
def api_overview():
    """Per-app usage as JSON, for the client-side sort and the period switch."""
    period = usage.normalise_period(request.args.get("period"))
    rows = usage.overview(SUB_APPS, period)
    return jsonify(
        period=period,
        periods=list(usage.PERIODS),
        apps=[row.as_dict() for row in rows],
        totals=usage.totals(rows),
        degraded=not rows,
    )


@bp.route("/api/apps/<slug>")
@admin_only
def api_app(slug):
    """One app's detail: its usage, a day-by-day series, and (from phase 2) its own events."""
    period = usage.normalise_period(request.args.get("period"))
    detail = usage.app_detail(SUB_APPS, slug, period)
    if detail is None:
        return jsonify(error="not_found", message="No such app.", slug=slug), 404
    return jsonify(detail)


@bp.route("/api/admins")
@admin_only
def api_admins():
    """Who currently holds the platform admin role."""
    return jsonify(admins=admins.list_admins())
