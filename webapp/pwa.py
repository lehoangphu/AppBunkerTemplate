"""Progressive Web App wiring shared by every app.

Each registered app — and the launcher itself — is an installable PWA: this module turns the
registry into per-app web manifests and the per-request set of ``<head>`` tags that ``base.html``
renders. It is the single source of PWA truth, so a new app becomes installable with **no** extra
work: it inherits sensible defaults from its registry entry and can override the colour, short name
and icon initials there (see ``registry.SubApp``).

The design mirrors the rest of the platform: ``registry.py`` stays the canonical list, and this
module augments it. One root-scoped service worker (``/sw.js``) serves both install shapes — the
site-wide "Prototype" install (scope ``/``) and each per-app install (scope ``/<slug>/``).
"""

from __future__ import annotations

from catalog import slug_for
from registry import SUB_APPS, SubApp

# ── Site-wide (launcher) identity ────────────────────────────────────────────────────────────────
SITE_NAME = "Prototype"
SITE_SHORT = "Prototype"
SITE_DESCRIPTION = "A launcher for a set of small, self-contained web apps."
SITE_THEME = "#11121a"
SITE_BACKGROUND = "#0f1020"
SITE_SLUG = "prototype"  # the icon folder under static/icons for the launcher

# Fallbacks for an app that does not set its own values in the registry.
DEFAULT_THEME = "#4b4ea3"
DEFAULT_BACKGROUND = "#ffffff"
STATUS_BAR_STYLE = "default"

# The two viewport shapes. Zoomable is the accessible default; locked disables pinch-zoom and the
# iOS focus-zoom for phone-style, app-like UIs (opt in per app via ``SubApp.lock_zoom``). iOS only
# honours the locked form for installed PWAs; Android honours it everywhere.
VIEWPORT_ZOOMABLE = "width=device-width, initial-scale=1, viewport-fit=cover"
VIEWPORT_LOCKED = (
    "width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover"
)

# Hand-picked home-screen initials read better than ones auto-derived from a camelCase name; the
# icon generator uses the same map so the manifest and the PNG never disagree.
INITIALS: dict[str, str] = {
    "translatordemo": "TR",
    "vietnamese": "VI",
    "voiceassistant": "VA",
    "bookreader": "BR",
    "legalrally": "LR",
    "meetingapp": "MA",
    SITE_SLUG: "P",
}


def known_slugs() -> set[str]:
    """The slugs of every registered app (the launcher is not one of them)."""
    return {slug_for(item.url) for item in SUB_APPS}


def _app_by_slug(slug: str) -> SubApp | None:
    for item in SUB_APPS:
        if slug_for(item.url) == slug:
            return item
    return None


def initials_for(name: str, slug: str) -> str:
    """The 1–2 character monogram for an app's generated icon."""
    if slug in INITIALS:
        return INITIALS[slug]
    caps = [c for c in name if c.isupper()]
    if len(caps) >= 2:
        return (caps[0] + caps[1]).upper()
    words = [w for w in name.split() if w]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return name[:2].upper()


def theme_for(slug: str) -> str:
    """An app's theme colour, falling back to the platform default."""
    app = _app_by_slug(slug)
    if app is None:
        return SITE_THEME if slug == SITE_SLUG else DEFAULT_THEME
    return app.theme_color or DEFAULT_THEME


def viewport_for(slug: str | None) -> str:
    """The viewport meta content for a slug: locked for app-like UIs, zoomable otherwise.

    The launcher and any non-app path (``slug`` ``None`` or unknown) stay zoomable.
    """
    if slug is None:
        return VIEWPORT_ZOOMABLE
    app = _app_by_slug(slug)
    if app is not None and app.lock_zoom:
        return VIEWPORT_LOCKED
    return VIEWPORT_ZOOMABLE


def _icons(icon_slug: str) -> list[dict]:
    base = f"/static/icons/{icon_slug}"
    return [
        {"src": f"{base}/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": f"{base}/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {
            "src": f"{base}/icon-maskable-512.png",
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "maskable",
        },
    ]


def _manifest(
    *,
    name: str,
    short_name: str,
    description: str,
    scope: str,
    theme: str,
    background: str,
    icon_slug: str,
) -> dict:
    # start_url stays inside scope (trailing slash) and carries a marker so an install is
    # distinguishable in logs; the query never affects open-tracking, which matches on path only.
    start_url = f"{scope}?source=pwa"
    return {
        "id": scope,
        "name": name,
        "short_name": short_name,
        "description": description,
        "start_url": start_url,
        "scope": scope,
        "display": "standalone",
        "orientation": "portrait",
        "theme_color": theme,
        "background_color": background,
        "icons": _icons(icon_slug),
    }


def manifest_for(slug: str | None) -> dict | None:
    """Build the web manifest for an app slug, or the launcher when ``slug`` is ``None``.

    Returns ``None`` for an unknown slug so the route can answer 404.
    """
    if slug is None:
        return _manifest(
            name=SITE_NAME,
            short_name=SITE_SHORT,
            description=SITE_DESCRIPTION,
            scope="/",
            theme=SITE_THEME,
            background=SITE_BACKGROUND,
            icon_slug=SITE_SLUG,
        )
    app = _app_by_slug(slug)
    if app is None:
        return None
    return _manifest(
        name=app.name,
        short_name=app.short_name or app.name,
        description=app.description,
        scope=f"/{slug}/",
        theme=app.theme_color or DEFAULT_THEME,
        background=DEFAULT_BACKGROUND,
        icon_slug=slug,
    )


def pwa_context(path: str | None) -> dict:
    """The per-request values ``base.html`` needs, chosen from the request path.

    Any path whose first segment is a registered app slug gets that app's PWA identity; everything
    else (the launcher, health checks, unknown paths) gets the site-wide identity.
    """
    first = (path or "/").strip("/").split("/")[0] if path else ""
    slug = first if first in known_slugs() else None

    if slug is None:
        return {
            "manifest_url": "/manifest.webmanifest",
            "theme_color": SITE_THEME,
            "title": SITE_SHORT,
            "icon_slug": SITE_SLUG,
            "status_bar_style": STATUS_BAR_STYLE,
            "viewport": VIEWPORT_ZOOMABLE,
        }

    app = _app_by_slug(slug)
    return {
        "manifest_url": f"/{slug}/manifest.webmanifest",
        "theme_color": app.theme_color or DEFAULT_THEME,
        "title": app.short_name or app.name,
        "icon_slug": slug,
        "status_bar_style": STATUS_BAR_STYLE,
        "viewport": VIEWPORT_LOCKED if app.lock_zoom else VIEWPORT_ZOOMABLE,
    }
