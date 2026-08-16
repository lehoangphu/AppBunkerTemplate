"""MasterBuilder — a task queue that agent sessions pull work from.

The dashboard is for a human to fill and watch the queue; the JSON API under ``/masterbuilder/api``
is what an agent session in another window talks to. An agent registers, waits for work on a call
the server holds open, and is handed a task — and because the claim is an atomic conditional
``UPDATE ready -> running``, two agents waiting at once never get the same task.

A note on "polling when idle": an interactive Copilot session does not wake itself up, so an idle
agent is **parked inside the server** rather than looping in a client. ``POST
/api/agents/<id>/wait`` blocks until work is filed and returns it — see the Dispatch section of
``masterbuilder.md``, and ``docs/agent.md`` for the operating prompt itself. The correctness
guarantee — one task, one agent — lives in the database, so any number of waiters is safe.
"""

from flask import Blueprint, abort, render_template, send_from_directory

from auth import current_user, is_configured
from registry import SUB_APPS

from .api import api_token, is_admin

import os

bp = Blueprint(
    "masterbuilder",
    __name__,
    url_prefix="/masterbuilder",
    template_folder="templates",
    static_folder="static",
)

_DOCS_DIR = os.path.join(os.path.dirname(__file__), "docs")

# The published guides, in nav order. api.md is the HTTP reference; agent.md is the operating
# prompt a worker session is started with.
_DOCS = {
    "api.md": "API reference",
    "agent.md": "Agent instructions",
}


@bp.route("/", strict_slashes=False)
def index():
    # The dashboard is same-origin, so its own fetches are authorised even when a token is set (see
    # api._authorised). It only needs to know *whether* a token is set, to explain the API to the
    # operator — never the token value itself.
    #
    # The Task builder's "App name" picker is owner-scoped: it lists only the apps the signed-in user
    # owns, plus a "create a new app" choice. An **admin** account sees every app, so it can file a
    # task against any of them. Signed out (with auth enabled) it lists nothing and the create option
    # is disabled. When Google sign-in is not configured at all, ownership cannot be enforced, so the
    # picker falls back to every app — the capability disables only itself.
    user = current_user()
    owner_email = (user or {}).get("email") if user else None
    auth_enabled = is_configured()

    if not auth_enabled:
        app_names = [sub.name for sub in SUB_APPS]
    elif owner_email and is_admin(owner_email):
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


# --- Public API documentation --------------------------------------------------------------------
# The agent guides (docs/*.md) are published on the web so any agent or operator can read the
# contract without cloning the repo. These routes are deliberately *outside* /api, so the bearer
# token guard does not apply — the docs are public. The guides name no secrets, so this is safe.
#
# agent.md is fetched by URL at the start of every agent run, so it must stay reachable as raw
# Markdown at a stable path.


@bp.route("/docs", strict_slashes=False)
def docs():
    """Render the API reference — the default doc."""
    return _render_doc("api.md")


@bp.route("/docs/<name>")
def docs_named(name):
    """Serve a published doc: raw Markdown for ``<name>.md``, rendered HTML for a bare name."""
    if name.endswith(".md"):
        if name not in _DOCS or _read_doc(name) is None:
            abort(404)
        return send_from_directory(_DOCS_DIR, name, mimetype="text/markdown")
    return _render_doc(f"{name}.md")


def _render_doc(name: str):
    import markdown as md

    if name not in _DOCS:
        abort(404)
    source = _read_doc(name)
    if source is None:
        abort(404)
    html = md.markdown(
        source,
        extensions=["fenced_code", "tables", "toc", "sane_lists"],
        output_format="html5",
    )
    return render_template(
        "masterbuilder/docs.html",
        doc_html=html,
        doc_name=name[: -len(".md")],
        docs=[{"name": key[: -len(".md")], "label": label} for key, label in _DOCS.items()],
    )


def _read_doc(name: str) -> str | None:
    path = os.path.join(_DOCS_DIR, name)
    # Guard against path traversal: only files that live directly in the docs dir are served.
    if os.path.dirname(os.path.abspath(path)) != os.path.abspath(_DOCS_DIR):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return None
