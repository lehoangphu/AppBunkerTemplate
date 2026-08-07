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

The preview also accepts a **second identity** via ``?dev_as=<name>`` or an ``X-Dev-User`` header.
Lobby admission, roles and the roster are all multi-person features, so with one fixed preview user
they cannot be exercised on a local machine at all. The override lives behind the same three
conditions, so it is unreachable in production.
"""

from __future__ import annotations

import os
import re

from flask import has_request_context, request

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
    return _preview_user() if dev_preview_active() else None


def _preview_user() -> dict:
    """The preview identity, optionally swapped for a named second person (local preview only)."""
    return _named_preview(_requested_preview_name()) if _requested_preview_name() else dict(_PREVIEW_USER)


def _requested_preview_name() -> str:
    """A sanitised ``dev_as``/``X-Dev-User`` value, or empty when absent or not in a request."""
    if not has_request_context():
        return ""
    raw = request.args.get("dev_as") or request.headers.get("X-Dev-User") or ""
    return re.sub(r"[^a-z0-9]", "", raw.strip().lower())[:24]


def _named_preview(name: str) -> dict:
    """A stable synthetic identity for ``name`` — same name always means the same person."""
    return {
        "sub": f"dev-{name}",
        "email": f"{name}@meetingapp.local",
        "name": f"{name.capitalize()} (preview)",
        "picture": "",
    }


def is_enabled() -> bool:
    """True when the app can open: real sign-in is configured, or the local preview is active."""
    return auth.is_configured() or dev_preview_active()
