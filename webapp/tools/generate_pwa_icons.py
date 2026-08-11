"""Generate the Progressive Web App icons for every app and the launcher.

Dev-only tool — Pillow is **not** a runtime dependency. Run it whenever an app is added, renamed,
recoloured, or its initials change, and commit the PNGs it writes under ``static/icons/``.

    pip install pillow
    python tools/generate_pwa_icons.py

For each app slug (and ``prototype`` for the launcher) it writes, into
``static/icons/<slug>/``:

    icon-192.png            192x192, rounded tile, transparent margin   (manifest "any")
    icon-512.png            512x512, rounded tile, transparent margin   (manifest "any")
    icon-maskable-512.png   512x512, full-bleed, initials inside the safe zone  (manifest "maskable")
    apple-touch-icon.png    180x180, full-bleed square, no transparency (iOS rounds it itself)

Colours and initials come from ``pwa.py``/``registry.py`` so the PNGs never disagree with the
manifest. The initials are drawn in white on the app's theme colour.
"""

from __future__ import annotations

import os
import sys

# Run from the tools/ dir but import the app modules from the parent (webapp/) package.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import pwa  # noqa: E402
from catalog import slug_for  # noqa: E402
from registry import SUB_APPS  # noqa: E402

ICONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "icons"
)

# A bold, widely available sans. Falls back through a few names so it works on Windows and Linux.
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _font(px: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, px)
    return ImageFont.load_default()


def _draw_centered(img: Image.Image, text: str, fill=(255, 255, 255)) -> None:
    draw = ImageDraw.Draw(img)
    # Two letters take ~42% of the icon; one letter can be bigger.
    frac = 0.5 if len(text) <= 1 else 0.42
    font = _font(int(img.width * frac))
    bbox = draw.textbbox((0, 0), text, font=font)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (img.width - w) / 2 - bbox[0]
    y = (img.height - h) / 2 - bbox[1]
    draw.text((x, y), text, font=font, fill=fill)


def _rounded_tile(size: int, color, margin_frac: float, radius_frac: float) -> Image.Image:
    """A rounded-rect tile of `color` on a transparent canvas."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    m = int(size * margin_frac)
    r = int(size * radius_frac)
    draw.rounded_rectangle([m, m, size - m - 1, size - m - 1], radius=r, fill=color + (255,))
    return img


def _full_square(size: int, color) -> Image.Image:
    """A full-bleed, fully opaque square (for maskable + apple-touch)."""
    return Image.new("RGBA", (size, size), color + (255,))


def generate(slug: str, name: str, color_hex: str) -> None:
    color = _hex_to_rgb(color_hex)
    initials = pwa.initials_for(name, slug)
    out = os.path.join(ICONS_DIR, slug)
    os.makedirs(out, exist_ok=True)

    for size, filename in ((192, "icon-192.png"), (512, "icon-512.png")):
        img = _rounded_tile(size, color, margin_frac=0.06, radius_frac=0.22)
        _draw_centered(img, initials)
        img.save(os.path.join(out, filename))

    # Maskable: full-bleed so it survives any mask; initials sit well inside the safe zone because
    # _draw_centered keeps them to ~42% of the width, centred.
    maskable = _full_square(512, color)
    _draw_centered(maskable, initials)
    maskable.save(os.path.join(out, "icon-maskable-512.png"))

    # Apple touch: full-bleed square, no transparency (iOS rounds the corners itself).
    apple = _full_square(180, color)
    _draw_centered(apple, initials)
    apple.convert("RGB").save(os.path.join(out, "apple-touch-icon.png"))

    print(f"  {slug:<16} {initials:<3} {color_hex}  ->  {out}")


def main() -> None:
    print("Generating PWA icons:")
    generate(pwa.SITE_SLUG, pwa.SITE_NAME, pwa.SITE_THEME)
    for item in SUB_APPS:
        slug = slug_for(item.url)
        generate(slug, item.name, pwa.theme_for(slug))
    print("Done.")


if __name__ == "__main__":
    main()
