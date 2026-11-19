"""Fate Reader — the saved-profile controls must stay on the page production serves.

`USER_READING_MODE` shipped without them. Every ``/api/saved…`` route, ``store.py`` and the
``fate_reader_charts`` table were intact the whole time — the *page* simply had no controls, so a
signed-in reader could cast a chart and had no way to keep it and no way to reach one they had kept
earlier. That is a bad failure to have twice, and it is an easy one to have twice: nothing about
saving lives in the presentation layer, so nothing about saving breaks when a presentation layer is
replaced. It is only *absent*, silently, and every server-side test still passes.

**It then happened a third time**, and the reason is worth more than the repair. This guard existed,
it passed, and the controls were gone from production anyway — because it pinned
``FATE_READER_USER_READING_UI=1`` and asserted against *that* page, while ``READING_STRUCTURE_V2``
had become the flag `/fate_reader/` actually reads first. A guard that names its own layout is a
guard that stops guarding the moment a new layout is introduced, which is precisely when it is
needed.

So it no longer names one. ``LAYOUTS`` is every presentation the route can serve, the checks run
**once per layout**, and adding a fourth layout without its saved-profile controls fails here rather
than in production. The endpoint and ownership checks are server-side and run once.

Run it (needs ``DATABASE_URL``, ``GOOGLE_CLIENT_ID``/``SECRET`` in the repo-root ``.env``)::

    python webapp\\tools\\check_fate_reader_user_profiles.py

Every check prints ``PASS``/``FAIL`` with a number; the process exits non-zero on any failure.
"""

from __future__ import annotations

import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

import app as webapp  # noqa: E402
from fate_reader import authority, cache, store, tuvi  # noqa: E402

STYLES = os.path.join(WEBAPP, "fate_reader", "static", "css", "fate_reader_user.css")


def client_js(name: str) -> str:
    return os.path.join(WEBAPP, "fate_reader", "static", "js", name)


#: Every presentation ``/fate_reader/`` can serve, the flags that select it, and the client that
#: drives it. The needles are per layout because the two clients spell the same calls differently —
#: what must be identical is the *endpoints*, not the source line.
LAYOUTS = (
    {
        "label": "READING_STRUCTURE_V2",
        "env": {
            authority.READING_STRUCTURE_V2_FLAG: "1",
            authority.USER_READING_UI_FLAG: "0",
        },
        "js": client_js("fate_reader_v2.js"),
        "calls": (
            ('"GET", "/saved?lang=vi"', "lists the reader's profiles"),
            ('"POST", "/saved"', "saves the chart on screen"),
            ('"GET", "/saved/"', "opens one"),
            ('"PATCH", "/saved/"', "renames one"),
            ('"DELETE", "/saved/"', "deletes one"),
        ),
        "config": ('"/config"', "/auth/me"),
    },
    {
        "label": "USER_READING_MODE",
        "env": {
            authority.READING_STRUCTURE_V2_FLAG: "0",
            authority.USER_READING_UI_FLAG: "1",
        },
        "js": client_js("fate_reader_user.js"),
        "calls": (
            ('"GET", "/api/saved?lang=vi"', "lists the reader's profiles"),
            ('"POST", "/api/saved"', "saves the chart on screen"),
            ('"GET", "/api/saved/"', "opens one"),
            ('"PATCH", "/api/saved/"', "renames one"),
            ('"DELETE", "/api/saved/"', "deletes one"),
        ),
        "config": ('"/config"', "/auth/me"),
    },
)

FIXTURE = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

# The doorway's saved-profile list, and the save panel on the reading. Named individually rather than
# checked as one blob so a failure says which control went missing.
GATE_IDS = (
    "fru-saved", "fru-saved-signin", "fru-saved-panel", "fru-saved-list",
    "fru-saved-empty", "fru-saved-search",
)
READING_IDS = (
    "fru-save", "fru-save-signin", "fru-save-form", "fru-save-name", "fru-save-btn",
    "fru-save-current", "fru-save-current-name", "fru-save-rename", "fru-save-delete",
)

_results: list[tuple[bool, str, str]] = []
_counter = 0


def check(name: str, ok, detail: str = "") -> bool:
    global _counter
    _counter += 1
    _results.append((bool(ok), f"{_counter:02d} {name}", detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {_counter:02d} {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def sign_in(client, sub: str, name: str) -> None:
    with client.session_transaction() as sess:
        sess["user"] = {"sub": sub, "email": f"{sub}@example.test", "name": name, "picture": ""}


def sign_out(client) -> None:
    with client.session_transaction() as sess:
        sess.pop("user", None)


def check_layout(client, layout: dict, css: str) -> None:
    """Assert one presentation carries the controls and drives the endpoints that already exist."""
    label = layout["label"]
    for flag, value in layout["env"].items():
        os.environ[flag] = value

    served = client.get("/fate_reader/")
    page = served.get_data(as_text=True)
    check(f"[{label}] the page is served", served.status_code == 200, str(served.status_code))

    # The flag says which layout; the page must agree. Without this a layout could be "checked" while
    # the route quietly served a different one — the exact hole that let this guard pass while
    # production had no controls at all.
    marker = os.path.basename(layout["js"])
    check(f"[{label}] the page served is this layout's", marker in page, marker)

    missing = [i for i in GATE_IDS if f'id="{i}"' not in page]
    check(f"[{label}] the doorway offers the reader's saved profiles", not missing,
          ", ".join(missing) or "all present")

    missing = [i for i in READING_IDS if f'id="{i}"' not in page]
    check(f"[{label}] the reading offers saving, renaming and deleting", not missing,
          ", ".join(missing) or "all present")

    check(f"[{label}] there is a way back from the reading to the list", 'id="fru-back"' in page,
          "without it a saved profile can be made but never re-opened without a reload")

    check(f"[{label}] sign-in breaks out of the launcher iframe", page.count('target="_top"') >= 2,
          "a framed Google sign-in page is refused outright")

    js = read(layout["js"])
    for needle, what in layout["calls"]:
        check(f"[{label}] client {what}", needle in js, needle)

    config_needle, auth_needle = layout["config"]
    check(f"[{label}] the client asks whether saving is even available",
          config_needle in js and auth_needle in js,
          "a deployment without sign-in or a database must show no panels at all")

    check(f"[{label}] both panels are styled", ".fru-saved {" in css and ".fru-save {" in css)


def main() -> int:
    css = read(STYLES)
    client = webapp.app.test_client()

    # -- 1/2. every layout the route can serve carries the controls, and drives the same endpoints --
    for layout in LAYOUTS:
        check_layout(client, layout, css)

    # Leave the process on the layout production serves, so anything below sees the live one.
    for flag, value in LAYOUTS[0]["env"].items():
        os.environ[flag] = value

    # -- 3. signed out cannot save -----------------------------------------------------------------
    sign_out(client)
    listed = client.get("/fate_reader/api/saved?lang=vi")
    created = client.post("/fate_reader/api/saved", json={"name": "x", "birth": {}, "chart": {}})
    check("signed out cannot list profiles", listed.status_code == 401, str(listed.status_code))
    check("signed out cannot save one", created.status_code == 401, str(created.status_code))

    config = client.get("/fate_reader/config").get_json() or {}
    if not config.get("save"):
        check("round trip skipped — saving is not configured here", False,
              "needs GOOGLE_CLIENT_ID/SECRET and DATABASE_URL in the repo-root .env")
        return report()

    # Saving warms the reading caches in the background, which is real model spend for a test that
    # never reads a word of the result. This suite is about storage and ownership.
    cache.warm_saved_chart = lambda chart, lang: None  # type: ignore[assignment]

    chart = tuvi.build_chart(
        FIXTURE["day"], FIXTURE["month"], FIXTURE["year"], FIXTURE["hour"], FIXTURE["gender"],
        view_year=FIXTURE["viewYear"],
    ).to_dict()

    owner = f"check-profiles-{uuid.uuid4().hex[:10]}"
    other = f"check-profiles-{uuid.uuid4().hex[:10]}"
    name = f"Hồ sơ kiểm tra {uuid.uuid4().hex[:6]}"
    chart_id = ""

    try:
        sign_in(client, owner, "Người kiểm tra")
        created = client.post("/fate_reader/api/saved",
                              json={"name": name, "birth": FIXTURE, "chart": chart, "lang": "vi"})
        chart_id = (created.get_json() or {}).get("id") or ""
        check("a signed-in reader can save the chart on screen",
              created.status_code == 200 and bool(chart_id), str(created.status_code))

        listed = client.get("/fate_reader/api/saved?lang=vi").get_json() or {}
        ids = [c.get("id") for c in listed.get("charts") or []]
        check("it comes back in that reader's list", chart_id in ids, f"{len(ids)} profile(s)")

        opened = client.get(f"/fate_reader/api/saved/{chart_id}?lang=vi")
        got = opened.get_json() or {}
        check("opening it returns the birth data it is re-cast from",
              opened.status_code == 200
              and (got.get("birth") or {}).get("year") == FIXTURE["year"]
              and isinstance(got.get("chart"), dict),
              str(opened.status_code))

        renamed = client.patch(f"/fate_reader/api/saved/{chart_id}",
                               json={"name": name + " (đổi tên)", "lang": "vi"})
        check("it can be renamed",
              renamed.status_code == 200
              and (renamed.get_json() or {}).get("name") == name + " (đổi tên)",
              str(renamed.status_code))

        # -- 4. "saved profiles corresponding to users" is the whole feature ---------------------
        sign_in(client, other, "Người khác")
        theirs = client.get("/fate_reader/api/saved?lang=vi").get_json() or {}
        check("another account does not see it",
              chart_id not in [c.get("id") for c in theirs.get("charts") or []])
        check("another account cannot open it",
              client.get(f"/fate_reader/api/saved/{chart_id}?lang=vi").status_code == 404)
        check("another account cannot rename it",
              client.patch(f"/fate_reader/api/saved/{chart_id}",
                           json={"name": "cướp", "lang": "vi"}).status_code == 404)
        check("another account cannot delete it",
              client.delete(f"/fate_reader/api/saved/{chart_id}?lang=vi").status_code == 404)

        sign_in(client, owner, "Người kiểm tra")
        removed = client.delete(f"/fate_reader/api/saved/{chart_id}?lang=vi")
        check("the owner can delete it", removed.status_code == 200, str(removed.status_code))
        check("it is gone afterwards",
              client.get(f"/fate_reader/api/saved/{chart_id}?lang=vi").status_code == 404)
        chart_id = ""
    finally:
        # Never leave a probe row behind in a shared database.
        if chart_id:
            try:
                store.delete_chart(owner, chart_id)
            except store.SAVE_ERRORS:
                pass

    return report()


def report() -> int:
    failed = [name for ok, name, _ in _results if not ok]
    print(f"\n{len(_results) - len(failed)}/{len(_results)} passed")
    if failed:
        print("FAILED: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
