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
    # The Task builder's "App name" picker lists every app on the platform (MasterBuilder included),
    # sourced from the canonical registry so it stays in step as apps come and go, plus a "create a
    # new app" choice the front end turns into a free-text field.
    app_names = [sub.name for sub in SUB_APPS]
    return render_template(
        "masterbuilder/index.html",
        api_auth=bool(api_token()),
        apps=app_names,
    )


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
