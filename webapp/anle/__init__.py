from flask import Blueprint, render_template

bp = Blueprint(
    "anle",
    __name__,
    url_prefix="/anle",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("anle/index.html")


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
