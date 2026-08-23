"""Memorial — a place to remember someone.

Two page routes, one template. ``/memorial`` is the directory of memorials and ``/memorial/m/<id>``
opens one of them directly, so a family can share a link to their own page rather than to a list
with theirs somewhere in it. Both render the same document; the id is handed to the front end in a
data attribute and the page decides what to show, which keeps a shared link a *real* URL instead of
a fragment the server never sees.
"""

from flask import Blueprint, render_template

bp = Blueprint(
    "memorial",
    __name__,
    url_prefix="/memorial",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("memorial/index.html", memorial_id="")


@bp.route("/m/<memorial_id>", strict_slashes=False)
def memorial_page(memorial_id):
    return render_template("memorial/index.html", memorial_id=memorial_id)


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
