from flask import Blueprint, render_template

bp = Blueprint(
    "translator",
    __name__,
    url_prefix="/translator",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("translator/index.html")


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
