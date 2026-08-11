"""Who may edit Anle, and who may only look.

Anle is a personal website: **everyone** can view the wall, but only the site's single admin account
can upload media or change the layout and text. That asymmetry is the whole access model, so it
lives here once and every mutating route imports :func:`require_admin`.

The admin address is read from the environment (``ANLE_ADMIN_EMAIL``) with the task-provided default
baked in, and compared against the signed-in Google account — never against anything in the request
body, so it cannot be spoofed. When sign-in is not configured there is no way to know who is asking,
so editing is closed for everyone and the site is read-only; viewing still works exactly as before.
"""

from __future__ import annotations

import os

import auth

# The account that owns and edits this site. Overridable per deployment, defaulting to the owner the
# build task named. Compared case-insensitively against the signed-in Google address.
DEFAULT_ADMIN_EMAIL = "lequocan2001@gmail.com"


def normalize_email(value) -> str:
    """Fold an address to the comparison form: trimmed and lowercased."""
    if not isinstance(value, str):
        return ""
    return value.strip().lower()[:320]


def admin_email() -> str:
    """The configured admin address, normalised. Blank disables editing for everyone."""
    raw = os.environ.get("ANLE_ADMIN_EMAIL")
    return normalize_email(DEFAULT_ADMIN_EMAIL if raw is None else raw)


def viewer_email() -> str:
    """The signed-in address, or ``""`` when nobody is signed in."""
    user = auth.current_user() or {}
    return normalize_email(user.get("email", ""))


def editing_enabled() -> bool:
    """True when editing can work at all: sign-in configured and an admin address set."""
    return auth.is_configured() and bool(admin_email())


def is_admin() -> bool:
    """True only for the signed-in admin on a deployment where editing is enabled."""
    return editing_enabled() and viewer_email() == admin_email()
