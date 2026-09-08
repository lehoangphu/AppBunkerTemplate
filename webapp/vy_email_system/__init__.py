"""Vy email system: public company research and user-confirmed email validation."""
from flask import Blueprint, render_template

bp = Blueprint(
    "vy_email_system", __name__, url_prefix="/vy_email_system",
    template_folder="templates", static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("vy_email_system/index.html")


from . import api  # noqa: E402,F401 - register routes after blueprint exists
