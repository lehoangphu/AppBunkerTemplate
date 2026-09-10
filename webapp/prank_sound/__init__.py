"""Prank Sound — synthesized defaults and private, customizable sound lists."""

from flask import Blueprint, render_template

bp = Blueprint(
    "prank_sound",
    __name__,
    url_prefix="/prank_sound",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("prank_sound/index.html")


@bp.after_request
def private_response(response):
    if not (response.content_type or "").startswith(("text/css", "text/javascript")):
        response.headers["Cache-Control"] = "private, no-store"
        response.vary.add("Cookie")
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


from . import api  # noqa: E402,F401
