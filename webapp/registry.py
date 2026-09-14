from dataclasses import dataclass


@dataclass(frozen=True)
class SubApp:
    """A sub-app surfaced on the home page.

    ``short_name`` and ``theme_color`` also feed the app's installable-PWA identity (see
    ``pwa.py``): ``short_name`` is the home-screen label and ``theme_color`` tints the icon and the
    standalone status bar. Both are optional — an app that omits them gets its full ``name`` and the
    platform default colour.

    ``owner`` is the Google account (email) that owns the app. New apps built through MasterBuilder
    inherit the email of whoever filed the task; every app that predates ownership is grandfathered
    to :data:`GRANDFATHER_OWNER`.
    """

    name: str
    description: str
    url: str
    tag: str = ""
    short_name: str = ""
    theme_color: str = ""
    owner: str = ""


# Apps that predate app-ownership are grandfathered to the platform's original owner.
GRANDFATHER_OWNER = "lehoangphu@gmail.com"


SUB_APPS: list[SubApp] = []
