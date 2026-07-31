from flask import Blueprint, render_template

bp = Blueprint(
    "voiceassistant",
    __name__,
    url_prefix="/voiceassistant",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("voiceassistant/index.html")


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
