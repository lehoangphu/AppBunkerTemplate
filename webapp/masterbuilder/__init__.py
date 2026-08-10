"""MasterBuilder — a task queue that agent sessions pull work from.

The dashboard is for a human to fill and watch the queue; the JSON API under ``/masterbuilder/api``
is what an agent session in another window talks to. An agent lists ready tasks, claims one by
**deleting** it, and works it — and because the claim is an atomic conditional delete, two agents
pulling at once never get handed the same task.

A note on "polling when idle": an interactive Copilot session does not wake itself up. "Poll for
work" is realised by *running the pull prompt in a session* (optionally wrapped in a scheduled
workflow), which loops the claim call. The correctness guarantee — one task, one agent — lives in
the database, so any number of pullers is safe.
"""

from flask import Blueprint, render_template

from auth import current_user, is_configured
from registry import SUB_APPS

from .api import api_token

bp = Blueprint(
    "masterbuilder",
    __name__,
    url_prefix="/masterbuilder",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    # The dashboard is same-origin, so its own fetches are authorised even when a token is set (see
    # api._authorised). It only needs to know *whether* a token is set, to explain the API to the
    # operator — never the token value itself.
    #
    # The Task builder's "App name" picker is owner-scoped: it lists only the apps the signed-in user
    # owns, plus a "create a new app" choice. Signed out (with auth enabled) it lists nothing and the
    # create option is disabled. When Google sign-in is not configured at all, ownership cannot be
    # enforced, so the picker falls back to every app — the capability disables only itself.
    user = current_user()
    owner_email = (user or {}).get("email") if user else None
    auth_enabled = is_configured()

    if not auth_enabled:
        app_names = [sub.name for sub in SUB_APPS]
    elif owner_email:
        app_names = [sub.name for sub in SUB_APPS if sub.owner == owner_email]
    else:
        app_names = []

    return render_template(
        "masterbuilder/index.html",
        api_auth=bool(api_token()),
        apps=app_names,
        auth_enabled=auth_enabled,
        signed_in=bool(owner_email),
    )


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
