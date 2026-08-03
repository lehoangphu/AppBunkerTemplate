"""LegalRally — daily driving as a time-trial against a static clock.

Pick a destination, choose one of three route characters, and the traffic-aware ETA is locked in as
a Target Time that never moves again. The whole game is in that immovability: every other navigation
app quietly revises its estimate, which is exactly what makes a commute unwinnable.

Two routes here are not part of the JSON API and are deliberately served by the blueprint rather
than from ``static/``:

* ``/legalrally/manifest.webmanifest`` — installable as a home-screen app.
* ``/legalrally/sw.js`` — a service worker's default scope is the directory it is served from, so a
  worker at ``/legalrally/static/sw.js`` would only ever control ``/legalrally/static/``. Serving it
  from the app root is what gives it scope over the app itself.
"""

from flask import Blueprint, Response, render_template, url_for

bp = Blueprint(
    "legalrally",
    __name__,
    url_prefix="/legalrally",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("legalrally/index.html")


@bp.route("/manifest.webmanifest")
def manifest():
    icon = url_for("legalrally.static", filename="icons/icon.svg")
    return Response(
        render_template("legalrally/manifest.json", icon=icon),
        mimetype="application/manifest+json",
    )


@bp.route("/sw.js")
def service_worker():
    response = Response(
        render_template("legalrally/sw.js", shell=url_for("legalrally.index")),
        mimetype="text/javascript",
    )
    # Belt and braces: the header lets the worker claim a wider scope than its own path even if it
    # is ever moved, and no-cache stops a stale worker outliving a deploy.
    response.headers["Service-Worker-Allowed"] = "/legalrally/"
    response.headers["Cache-Control"] = "no-cache"
    return response


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
