"""Book Reader sharing and Vietnamese-default contract check.

Run from the repository root:

    python webapp\tools\check_bookreader_share.py

The check is database-free. It verifies the server-generated link and QR image, the route's
visibility boundary through a mocked store, and the client wiring that a Flask response alone
cannot exercise.
"""

from __future__ import annotations

import base64
import re
import sys
from pathlib import Path
from unittest.mock import patch

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bookreader import bp  # noqa: E402
from bookreader import share  # noqa: E402

APP_ROOT = ROOT / "bookreader"
JS = (APP_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
I18N = (APP_ROOT / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
CSS = (APP_ROOT / "static" / "css" / "bookreader.css").read_text(encoding="utf-8")
HTML = (APP_ROOT / "templates" / "bookreader" / "index.html").read_text(encoding="utf-8")

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def svg_from_data_uri(uri: str) -> str:
    prefix = "data:image/svg+xml;base64,"
    check("QR uses an embeddable SVG data URI", uri.startswith(prefix))
    return base64.b64decode(uri.removeprefix(prefix)).decode("utf-8")


def main() -> int:
    app = Flask(__name__)
    app.secret_key = "check-bookreader-share"
    app.register_blueprint(bp)
    app.config["SERVER_NAME"] = "reader.example"

    book = {"id": "book-1", "title": "A Book", "visibility": "public"}
    with app.test_request_context("/bookreader/books/book-1/share"):
        url = share.share_url(book["id"])
        data = {
            "bookId": book["id"],
            "title": book["title"],
            "public": True,
            "url": url,
            "qr": share.qr_data_uri(url),
        }

    check(
        "the canonical link points directly at the book",
        data["url"] == "http://reader.example/bookreader?book=book-1",
        data["url"],
    )
    svg = svg_from_data_uri(data["qr"])
    size_match = re.search(r'viewBox="0 0 (\d+) \1"', svg)
    paths = re.findall(r"M(\d+) (\d+)h(\d+)v1h-\d+z", svg)
    check("QR has a square viewBox and black modules", bool(size_match and paths))
    if size_match and paths:
        size = int(size_match.group(1))
        occupied_x = [int(x) for x, _y, run in paths for x in range(int(x), int(x) + int(run))]
        occupied_y = [int(y) for _x, y, _run in paths]
        check(
            "QR preserves a four-module quiet zone",
            min(occupied_x) >= 4
            and min(occupied_y) >= 4
            and max(occupied_x) <= size - 5
            and max(occupied_y) <= size - 5,
        )

    with app.test_client() as client:
        with patch("bookreader.api.store.get_book", return_value=book):
            response = client.get("/bookreader/books/book-1/share")
        check("share route returns the exact server payload", response.status_code == 200)
        body = response.get_json()
        check("route URL and QR come from one payload", body == data)

        with patch("bookreader.api.store.get_book", return_value=None):
            response = client.get("/bookreader/books/private/share")
        check("an inaccessible private book is indistinguishable from missing", response.status_code == 404)

    check(
        "first visit defaults to Vietnamese but keeps a saved language",
        'const DEFAULT_LANG = "vi"' in I18N
        and "readCookie(COOKIE)" in I18N
        and "LANGS.includes(chosen)" in I18N,
    )
    check(
        "every card and the open-book title expose sharing",
        '"br-share br-card-share"' in JS
        and 'id="br-reader-share"' in HTML
        and "openShare(state.book, el.readerShare)" in JS,
    )
    check(
        "shared links open books and normal opens maintain the address",
        'get("book")' in JS
        and "setBookUrl(data.book.id)" in JS
        and 'url.searchParams.set("book", bookId)' in JS,
    )
    check(
        "the popup is centered over a blurred backdrop",
        "align-items: center" in CSS
        and "justify-content: center" in CSS
        and "backdrop-filter: blur(8px)" in CSS,
    )
    check(
        "popup exit and keyboard containment are wired",
        "event.target === el.shareOverlay" in JS
        and 'event.key === "Escape"' in JS
        and "trapShareFocus(event)" in JS
        and "restore.focus()" in JS,
    )
    check(
        "copy has a selectable fallback",
        "navigator.clipboard.writeText(link)" in JS
        and 'document.createElement("textarea")' in JS
        and 'document.execCommand("copy")' in JS
        and "el.shareUrl.select()" in JS,
    )

    if FAILURES:
        print(f"\n{len(FAILURES)} failure(s): {', '.join(FAILURES)}")
        return 1
    print("\nAll Book Reader share checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
