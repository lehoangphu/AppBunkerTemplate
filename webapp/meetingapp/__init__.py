"""MeetingApp — a mobile-Teams-style Chat and Calendar behind Google sign-in.

The app is gated on the platform's shared Google sign-in (``webapp/auth.py``): visiting
``/meetingapp`` while signed out shows a sign-in screen rather than the app. Signing in does one
extra thing here beyond setting the shared cookie — it records the person in the ``meetingapp_``
directory, so that *everyone who has ever signed in* is findable by *everyone else*. That single
shared directory is the one genuinely functional feature; the Chat and Calendar screens are faithful
visual replicas driven by seeded sample data (see :mod:`meetingapp.fixtures`).

The page route is intentionally thin: it upserts the caller into the directory (best-effort) and
renders the one shell template. Everything dynamic is fetched by the client from the JSON API in
:mod:`meetingapp.api`.
"""

from flask import Blueprint, render_template

from . import directory, identity

bp = Blueprint(
    "meetingapp",
    __name__,
    url_prefix="/meetingapp",
    template_folder="templates",
    static_folder="static",
)


@bp.route("/", strict_slashes=False)
def index():
    # Record the signed-in caller in the shared directory so they become findable by everyone. This
    # is the natural moment: it is the one page every session lands on. Best-effort — a down database
    # must never stop the page rendering, so directory.remember swallows its own errors.
    directory.remember(identity.current_user())
    return render_template(
        "meetingapp/index.html",
        auth_configured=identity.is_enabled(),
        me=identity.current_user(),
    )


from .api import register_api  # noqa: E402  (deferred so the blueprint exists first)

register_api(bp)
