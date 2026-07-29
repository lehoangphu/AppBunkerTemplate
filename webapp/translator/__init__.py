from flask import Blueprint, render_template

bp = Blueprint(
    "translator",
    __name__,
    url_prefix="/translator",
    template_folder="templates",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("translator/index.html")
