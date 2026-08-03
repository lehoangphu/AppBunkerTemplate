"""Who is signed in — with a local, production-inert preview escape hatch.

MeetingApp is gated on the platform's Google sign-in. That is exactly right in production, but it
means the app cannot even be *looked at* on a machine that has no Google credentials configured —
which is every fresh local checkout. So this module wraps :func:`auth.current_user` with an optional
development preview: a synthetic signed-in user, enabled only when it is impossible to be in
production.

The preview activates only when **all three** hold:

* ``MEETINGAPP_DEV_PREVIEW=1`` — an explicit, deliberate opt-in;
* ``auth.is_configured()`` is **False** — real Google sign-in is not available, so nothing is being
  bypassed;
* ``WEBSITE_HOSTNAME`` is unset — App Service always sets it, so this can never be a deployed host.

In production Google *is* configured and ``WEBSITE_HOSTNAME`` *is* set, so the preview is dead code
there no matter what the opt-in says. Every route reads identity through here, never
``auth.current_user`` directly, so the preview is honoured consistently and there is exactly one
place that decides who the caller is.
"""

from __future__ import annotations

import os

import auth

# The stand-in identity used only under the local preview. A recognisable name so it is obvious in
# the UI and the directory that this is a preview session, not a real account.
_PREVIEW_USER = {
    "sub": "dev-preview",
    "email": "preview@meetingapp.local",
    "name": "Preview User",
    "picture": "",
}


def dev_preview_active() -> bool:
    """True only when a local, non-production preview is explicitly opted into and safe."""
    return (
        os.environ.get("MEETINGAPP_DEV_PREVIEW") == "1"
        and not auth.is_configured()
        and not os.environ.get("WEBSITE_HOSTNAME")
    )


def current_user() -> dict | None:
    """The signed-in user, or the preview stand-in when the local preview is active, else None."""
    user = auth.current_user()
    if user:
        return user
    return dict(_PREVIEW_USER) if dev_preview_active() else None


def is_enabled() -> bool:
    """True when the app can open: real sign-in is configured, or the local preview is active."""
    return auth.is_configured() or dev_preview_active()
