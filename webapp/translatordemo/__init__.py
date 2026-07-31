from flask import Blueprint, render_template

bp = Blueprint(
    "translatordemo",
    __name__,
    url_prefix="/translatordemo",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("translatordemo/index.html")


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
