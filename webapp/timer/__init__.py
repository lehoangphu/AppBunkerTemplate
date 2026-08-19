"""Timer — a chain of countdowns that run one after another.

Everything the app owns lives in this folder: the blueprint and its routes (:mod:`api`), the one
database table behind saved chains (:mod:`schema`) and the queries over it (:mod:`store`).

There are no built-in chains. What the app offers to browse is what people have saved: your own
chains under **Của bạn / Yours**, and everybody's under **Khám phá / Explore**.
"""

from flask import Blueprint, render_template

bp = Blueprint(
    "timer",
    __name__,
    url_prefix="/timer",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("timer/index.html")


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
