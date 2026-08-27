"""Timer — a chain of countdowns that run one after another.

Everything the app owns lives in this folder: the blueprint and its routes (:mod:`api`), the one
database table behind saved chains (:mod:`schema`) and the queries over it (:mod:`store`).

There are no built-in chains. What the app offers to browse is what people have saved: your own
chains under **Của bạn / Yours**, and everybody's under **Khám phá / Explore**.
"""

import hashlib
from pathlib import Path

from flask import Blueprint, render_template

_ROOT = Path(__file__).resolve().parent
_ASSET_FILES = ("static/css/timer.css", "static/js/timer.js")


def _asset_version() -> str:
    """Content address the shell assets so persistent WebKit stores cannot retain an old runtime."""
    digest = hashlib.sha256()
    for relative in _ASSET_FILES:
        digest.update(relative.encode("ascii"))
        digest.update(b"\0")
        # Git checks these text files out as CRLF on Windows and LF on App Service. Universal-newline
        # reading keeps one deployed version stable across both environments.
        digest.update((_ROOT / relative).read_text(encoding="utf-8").encode("utf-8"))
    return digest.hexdigest()[:12]


ASSET_VERSION = _asset_version()

bp = Blueprint(
    "timer",
    __name__,
    url_prefix="/timer",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("timer/index.html", timer_asset_version=ASSET_VERSION)


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
