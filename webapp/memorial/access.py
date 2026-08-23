"""Who may edit a memorial, and who may only visit.

The rule is one sentence: **a memorial is editable by the Google account that created it, and by
nobody else.** Anyone at all — signed in or not — can read it and leave a tribute, because a
memorial that only its family could see would be the opposite of the point.

That asymmetry lives here once and every mutating route imports it. The front end hides controls a
visitor cannot use, but the server is what actually enforces this, so a hand-made request from
another account is refused with 403.

When sign-in is not configured there is no way to tell who is asking, so **creating and editing are
closed for everyone** and the app is read-only. Viewing and leaving tributes are unaffected — the
capability disables only itself, exactly as ``AGENTS.md`` requires.
"""

from __future__ import annotations

import auth


def normalize_email(value) -> str:
    """Fold an address to the comparison form: trimmed and lowercased."""
    if not isinstance(value, str):
        return ""
    return value.strip().lower()[:320]


def sign_in_enabled() -> bool:
    """True when Google sign-in is configured, which is what makes ownership knowable."""
    return auth.is_configured()


def viewer_email() -> str:
    """The signed-in address, or ``""`` when nobody is signed in."""
    user = auth.current_user() or {}
    return normalize_email(user.get("email", ""))


def viewer_name() -> str:
    """The signed-in display name, used only to prefill the tribute form."""
    user = auth.current_user() or {}
    name = user.get("name") or ""
    return name.strip()[:120] if isinstance(name, str) else ""


def is_signed_in() -> bool:
    """True when we can name the caller."""
    return sign_in_enabled() and bool(viewer_email())


def can_create() -> bool:
    """Anyone signed in may start a memorial."""
    return is_signed_in()


def owns(created_by: str) -> bool:
    """True only for the signed-in account that created the memorial.

    A blank ``created_by`` — a row from a deployment where sign-in was off — is owned by nobody
    rather than by everybody. Treating "unknown" as "yours" is how an unauthenticated import
    becomes an open edit form.
    """
    owner = normalize_email(created_by)
    return bool(owner) and is_signed_in() and viewer_email() == owner
