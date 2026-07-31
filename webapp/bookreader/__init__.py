from flask import Blueprint, render_template

bp = Blueprint(
    "bookreader",
    __name__,
    url_prefix="/bookreader",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("bookreader/index.html")


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
