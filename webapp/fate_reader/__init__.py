"""Fate Reader — an interactive Vietnamese tử vi (Tử Vi Đẩu Số) reader.

The user enters their birth date, hour and gender (by typing or by voice), confirms or edits the
captured data, and gets a computed chart with a plain-language summary to verify it is theirs, a
reading across six life aspects and every đại vận, and an "Đối thoại với AI" panel to ask questions.

The chart maths (``tuvi.py`` + ``lunar.py``) is pure Python and always available; the readings and the
chat sit on top via ``llm.py`` (Azure OpenAI gpt-5.6-terra) and disable themselves cleanly when the
model is unconfigured. See ``fate_reader.md`` for the full rebuild spec.
"""

from flask import Blueprint, render_template

bp = Blueprint(
    "fate_reader",
    __name__,
    url_prefix="/fate_reader",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    return render_template("fate_reader/index.html")


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
