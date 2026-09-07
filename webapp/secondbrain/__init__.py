"""Second Brain blueprint: tenant-scoped notes, retrieval, and grounded answers."""
from flask import Blueprint, render_template

bp = Blueprint(
    "secondbrain",
    __name__,
    url_prefix="/secondbrain",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("secondbrain/index.html")


from . import api  # noqa: E402,F401 - register routes after blueprint exists
