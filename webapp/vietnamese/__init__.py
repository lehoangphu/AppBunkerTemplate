from flask import Blueprint, render_template

bp = Blueprint(
    "vietnamese",
    __name__,
    url_prefix="/vietnamese",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("vietnamese/index.html")


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
