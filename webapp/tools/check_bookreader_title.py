"""Book Reader owner-only title editing contract check.

Run from the repository root:

    python webapp\tools\check_bookreader_title.py

The check is database-free. It drives the Flask route with a mocked store and verifies the client
and persistence wiring that the route alone cannot exercise.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bookreader import bp  # noqa: E402

APP_ROOT = ROOT / "bookreader"
API = (APP_ROOT / "api.py").read_text(encoding="utf-8")
STORE = (APP_ROOT / "store.py").read_text(encoding="utf-8")
JS = (APP_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
I18N = (APP_ROOT / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
CSS = (APP_ROOT / "static" / "css" / "bookreader.css").read_text(encoding="utf-8")
HTML = (APP_ROOT / "templates" / "bookreader" / "index.html").read_text(encoding="utf-8")

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def main() -> int:
    app = Flask(__name__)
    app.secret_key = "check-bookreader-title"
    app.register_blueprint(bp)

    updated = {
        "id": "book-1",
        "title": "A Better Title",
        "mine": True,
        "visibility": "private",
    }
    with app.test_client() as client:
        with (
            patch("bookreader.api.auth.is_configured", return_value=True),
            patch("bookreader.api._viewer", return_value="owner@example.com"),
            patch("bookreader.api.store.update_title", return_value=updated) as rename,
        ):
            response = client.post(
                "/bookreader/books/book-1/title", json={"title": "  A Better Title  "}
            )
        check("an owner can rename a book", response.status_code == 200)
        check("the route returns the stored book", response.get_json() == {"book": updated})
        rename.assert_called_once_with(
            book_id="book-1", owner_email="owner@example.com", title="  A Better Title  "
        )

        with (
            patch("bookreader.api.auth.is_configured", return_value=True),
            patch("bookreader.api._viewer", return_value="owner@example.com"),
        ):
            blank = client.post("/bookreader/books/book-1/title", json={"title": "   "})
            long = client.post("/bookreader/books/book-1/title", json={"title": "x" * 301})
        check("blank titles are rejected", blank.status_code == 400)
        check("titles over 300 characters are rejected", long.status_code == 400)

        with (
            patch("bookreader.api.auth.is_configured", return_value=True),
            patch("bookreader.api._viewer", return_value=""),
        ):
            anonymous = client.post("/bookreader/books/book-1/title", json={"title": "No"})
        check("a signed-out caller is rejected", anonymous.status_code == 401)

        with (
            patch("bookreader.api.auth.is_configured", return_value=True),
            patch("bookreader.api._viewer", return_value="other@example.com"),
            patch("bookreader.api.store.update_title", return_value=None),
        ):
            not_owned = client.post("/bookreader/books/book-1/title", json={"title": "No"})
        check("not-owned and missing books both return 404", not_owned.status_code == 404)

    check(
        "the store authorizes and updates in one statement",
        ".where(books.c.id == book_id, books.c.owner_email == owner_email)" in STORE
        and ".values(title=title)" in STORE,
    )
    check(
        "the edit icon is next to the open title and owner-gated",
        'id="br-title-edit-button"' in HTML
        and "el.titleEditButton.hidden = !state.book.mine" in JS,
    )
    check(
        "saving updates normal and reader-mode titles without a reload",
        "state.book = { ...state.book, ...data.book }" in JS
        and "el.title.textContent = state.book.title" in JS
        and "el.rmTitle.textContent = state.book.title" in JS,
    )
    check(
        "a stale save cannot replace a different active book",
        "const bookId = state.book.id" in JS
        and "if (state.book?.id !== bookId) return" in JS,
    )
    check(
        "the title editor is keyboard and phone safe",
        'event.key !== "Escape"' in JS
        and ".br-title-form input" in CSS
        and "font-size: 16px" in CSS,
    )
    check(
        "both interface languages cover title editing",
        I18N.count('"title.edit"') == 2
        and I18N.count('"title.save"') == 2
        and I18N.count('"title.cancel"') == 2,
    )

    if FAILURES:
        print(f"\n{len(FAILURES)} failure(s): {', '.join(FAILURES)}")
        return 1
    print("\nAll Book Reader title checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
