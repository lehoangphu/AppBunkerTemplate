"""Fate Reader — an interactive Vietnamese tử vi (Tử Vi Đẩu Số) reader.

The user enters their birth date, hour and gender (by typing or by voice), confirms or edits the
captured data, and gets a computed chart with a plain-language summary to verify it is theirs, a
reading across six life aspects and every đại vận, and an "Đối thoại với AI" panel to ask questions.

The chart maths (``tuvi.py`` + ``lunar.py``) is pure Python and always available; the readings and the
chat sit on top via ``llm.py`` (Azure OpenAI gpt-5.6-luna) and disable themselves cleanly when the
model is unconfigured. See ``fate_reader.md`` for the full rebuild spec.
"""

from flask import Blueprint, abort, render_template

bp = Blueprint(
    "fate_reader",
    __name__,
    url_prefix="/fate_reader",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    # The presentation switch, and the *only* place it changes what a reader is shown. With
    # ``FATE_READER_USER_READING_UI`` off — which is the production state — this is byte for byte
    # the call that was here before: same template, same everything. That is deliberate, and it is
    # what makes "the flag changes nothing while off" a property of the code rather than a claim.
    from .authority import (  # noqa: PLC0415 — avoid an import cycle
        reading_structure_v2_enabled,
        user_reading_ui_enabled,
    )

    # ``READING_STRUCTURE_V2`` is read **first**, and it decides on its own rather than only inside
    # the reading-UI branch. That ordering is the whole cutover: while it was nested, the flag could
    # be on, ``/config`` could answer ``READING_STRUCTURE_V2``, and this route would still hand the
    # reader V1's topic feed — configuration saying one thing and the page rendering another, which
    # is precisely the state a reviewer cannot detect and the one the structure flag exists to make
    # impossible. Now ``reading_structure()`` and the template served here cannot disagree.
    if reading_structure_v2_enabled():
        return render_template("fate_reader/user_reading_v2.html")
    if user_reading_ui_enabled():
        return render_template("fate_reader/user_reading.html")
    return render_template("fate_reader/index.html")


@bp.route("/reading", strict_slashes=False)
def reading():
    """The progressive-disclosure reading on its own URL, for controlled review.

    404 while the flag is off. A preview that is reachable in production regardless of the flag is
    not a dark launch, it is a launch with an extra step — and §76 is explicit that this phase ends
    before the cutover, not at a URL nobody has been told about.

    It follows the same structure switch as ``/`` above. This URL is *the reading*, not "the V1
    reading", so leaving it pinned to V1 after the cutover would quietly keep a second, older
    arrangement alive at an address readers have already been given.
    """
    from .authority import (  # noqa: PLC0415 — avoid an import cycle
        reading_structure_v2_enabled,
        user_reading_ui_enabled,
    )

    if reading_structure_v2_enabled():
        return render_template("fate_reader/user_reading_v2.html")
    if not user_reading_ui_enabled():
        abort(404)
    return render_template("fate_reader/user_reading.html")


@bp.route("/reading-v2", strict_slashes=False)
def reading_v2_page():
    """``READING_STRUCTURE_V2`` on its own URL, for controlled review. 404 while the flag is off.

    Same shape as ``/reading`` above and for the same reason. Note which flag it reads: the V2
    structure is reviewable **without** switching the live reading UI over, so the two dark launches
    are independent and neither can be turned on by accident while reviewing the other.
    """
    from .authority import reading_structure_v2_enabled  # noqa: PLC0415 — avoid an import cycle

    if not reading_structure_v2_enabled():
        abort(404)
    return render_template("fate_reader/user_reading_v2.html")


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
