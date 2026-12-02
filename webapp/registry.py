from __future__ import annotations

from dataclasses import dataclass
import os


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
    admins: tuple[str, ...] = ()

    def is_admin_or_owner(self, email: str | None) -> bool:
        """Whether ``email`` may manage this app's MasterBuilder tasks."""
        if not email or not isinstance(email, str):
            return False
        clean = email.strip().lower()
        if self.owner and self.owner.strip().lower() == clean:
            return True
        return any(admin.strip().lower() == clean for admin in self.admins)


# Apps that predate app-ownership are grandfathered to the platform's original owner.
GRANDFATHER_OWNER = os.environ.get("APPBUNKER_OWNER_EMAIL", "").strip()


SUB_APPS: list[SubApp] = [
    SubApp(
        name="Presentation1",
        description="A voice-guided presentation stage with private rehearsal recording.",
        url="/presentation1",
        short_name="Presentation1",
        theme_color="#091b25",
        owner=GRANDFATHER_OWNER,
    ),
    SubApp(
        name="MasterBuilder",
        description="A task queue and dashboard for supervised coding agents.",
        url="/masterbuilder",
        tag="In development",
        short_name="MasterBuilder",
        theme_color="#0f766e",
        owner=GRANDFATHER_OWNER,
    ),
]
