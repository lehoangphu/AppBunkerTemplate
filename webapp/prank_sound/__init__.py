"""Prank Sound — a small, self-contained Web Audio soundboard."""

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
