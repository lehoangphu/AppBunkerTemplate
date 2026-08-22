"""A reading the server no longer recognises must recover, not dead-end.

Run (it starts its own server)::

    python webapp\\tools\\check_fate_reader_stale_reading_recovery.py

**What this reproduces.** A V2 overview is stored in the reader's browser and carries a
``readingId`` — ``snapshot.semantic_snapshot_id``. Every "Xem luận giải chi tiết" sends that id back,
and ``/api/user-reading/v2/section`` answers ``409 stale_reading`` when it does not match the reading
the server now builds. That check is right. What was wrong is what happened next: the page printed
"Bản đọc đã thay đổi. Hãy lập lại lá số." with, deliberately, no retry — and recasting could not
help, because the browser's store is keyed on birth data and handed back the very overview that was
causing the ``409``. Every deep reading on the page was gone, permanently, and the only escape was
clearing site data.

It was reachable because the store's key covered the modules that decide what a reading *says* and
not those that decide the id it is *bound to*; ``check_fate_reader_cache_key.py`` closes that. This
check covers the half that remains reachable regardless — a deploy landing between the overview call
and a section call — and, more importantly, pins the *behaviour*: a stale reading must repair itself.

**How it is simulated, faithfully rather than by mocking the failure.** The first overview response
is rewritten in flight to carry a foreign ``readingId``, which is exactly the state a reader was left
in. Nothing else is faked: the ``409`` that follows is the real server refusing a real mismatch, and
the recovery is the real client code rebuilding from the real route.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)
os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")
os.environ.setdefault("FATE_READER_READING_STRUCTURE_V2", "1")

PORT = int(os.environ.get("PORT", "8934"))
BASE = f"http://127.0.0.1:{PORT}"
FOREIGN_ID = "0000000000000000"

_failures: list[str] = []
_n = 0


def check(number: int, label: str, ok: bool, detail: str = "") -> None:
    global _n
    _n += 1
    print(f"  {'PASS' if ok else 'FAIL'} {number:>2}. {label}" + (f" — {detail}" if detail else ""))
    if not ok:
        _failures.append(f"{number}. {label}" + (f" — {detail}" if detail else ""))


def serve() -> None:
    from app import app
    app.run(host="127.0.0.1", port=PORT, threaded=True, use_reloader=False)


def stale_reading_id(body: str) -> tuple[str, bool]:
    """Rewrite the ``readingId`` of the payload object inside an NDJSON overview response.

    The stream's last object is ``{"payload": {...}}`` (or ``{"error": {...}}``) — see
    ``api._stream_v2_reading`` — so the id is one level in, not at the top. A non-streaming answer
    carries it at the top, and both are accepted so this keeps working if the transport changes.
    """
    lines = body.splitlines()
    for index in range(len(lines) - 1, -1, -1):
        try:
            obj = json.loads(lines[index])
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        holder = obj.get("payload") if isinstance(obj.get("payload"), dict) else obj
        if holder.get("readingId"):
            holder["readingId"] = FOREIGN_ID
            lines[index] = json.dumps(obj, ensure_ascii=False)
            return "\n".join(lines) + "\n", True
    return body, False


def cast(page) -> None:
    page.wait_for_selector("#fru-form", timeout=30000)
    page.fill("#fru-day", "4")
    page.fill("#fru-month", "11")
    page.fill("#fru-year", "1961")
    page.fill("#fru-hour", "21")
    page.select_option("#fru-gender", "nam")
    page.click("#fru-form button[type=submit]")
    page.wait_for_selector("#fru-reading:not([hidden])", timeout=180000)


def detail_button(page):
    for button in page.query_selector_all(".frv2-cta"):
        if "luận giải chi tiết" in (button.inner_text() or ""):
            return button
    return None


def main() -> int:
    from playwright.sync_api import sync_playwright

    print("fate_reader — a stale reading recovers instead of dead-ending\n")
    threading.Thread(target=serve, daemon=True).start()
    time.sleep(3)

    seen = {"overviews": 0, "sections": 0, "conflicts": 0, "injected": False, "sentIds": []}

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        def handle(route):
            request = route.request
            url = request.url
            if url.endswith("/api/user-reading/v2"):
                seen["overviews"] += 1
                response = route.fetch()
                body = response.text()
                # Only the first one. The recovery rebuild must see the truth, exactly as it would
                # after a real deploy — otherwise this would be testing an unrecoverable server.
                if seen["overviews"] == 1:
                    body, seen["injected"] = stale_reading_id(body)
                headers = {k: v for k, v in response.headers.items()
                           if k.lower() not in ("content-length", "content-encoding")}
                route.fulfill(status=response.status, headers=headers, body=body)
                return
            if url.endswith("/api/user-reading/v2/section"):
                seen["sections"] += 1
                try:
                    seen["sentIds"].append(json.loads(request.post_data or "{}").get("readingId"))
                except ValueError:
                    seen["sentIds"].append("<unparsable>")
                response = route.fetch()
                if response.status == 409:
                    seen["conflicts"] += 1
                route.fulfill(response=response)
                return
            route.continue_()

        page.route("**/fate_reader/api/user-reading/v2**", handle)
        page.goto(BASE + "/fate_reader", wait_until="domcontentloaded")
        cast(page)

        check(1, "the reading renders from the (stale) overview",
              not page.query_selector("#fru-reading[hidden]"))
        check(2, "the stored overview was given a foreign readingId",
              seen["injected"], f"{seen['overviews']} overview call(s)")

        button = detail_button(page)
        check(3, "a 'Xem luận giải chi tiết' control is on the page", button is not None)
        if button is None:
            return finish(browser)

        button.click()
        # The recovery rebuilds the overview with `refresh`, which is a full server build, so this
        # is a poll rather than one long wait — a timeout here must say what the page was doing.
        deadline = time.time() + 240
        text = ""
        while time.time() < deadline:
            page.wait_for_timeout(2000)
            text = page.inner_text("body")
            if "Bản đọc đã được cập nhật" in text or "không tự cập nhật được" in text:
                break
        if "Bản đọc đã được cập nhật" not in text and "không tự cập nhật được" not in text:
            print(f"     … no verdict after 240s: overviews={seen['overviews']} "
                  f"sections={seen['sections']} conflicts={seen['conflicts']} "
                  f"injected={seen['injected']} sentIds={seen['sentIds']}")
            steps = page.query_selector_all(".fru-steps, .frv2-steps")
            for node in steps[:2]:
                print("     steps:", (node.inner_text() or "")[:200].replace("\n", " | "))

        check(4, "the server really refused the stale id", seen["conflicts"] >= 1,
              f"{seen['conflicts']} × 409 of {seen['sections']} section call(s)")
        check(5, "the page rebuilt the reading instead of stopping", seen["overviews"] >= 2,
              f"{seen['overviews']} overview call(s)")

        text = page.inner_text("body")
        check(6, "the reader is told the reading was updated",
              "Bản đọc đã được cập nhật" in text)
        check(7, "the dead-end advice is gone",
              "Hãy lập lại lá số" not in text)
        check(8, "no page error", not errors, "; ".join(errors[:2]))

        # And the page is genuinely usable again: the same control now opens.
        button = detail_button(page)
        check(9, "the reading is on screen after recovery", button is not None)
        if button is not None:
            before = seen["sections"]
            button.click()
            deadline = time.time() + 240
            while time.time() < deadline:
                page.wait_for_timeout(2000)
                if page.query_selector(".frv2-disclosure-body[data-loaded]"):
                    break
            check(10, "and the deep reading now loads", seen["sections"] > before,
                  f"{seen['sections'] - before} further section call(s)")
            body_text = page.inner_text("#fru-reading")
            check(11, "the deep reading has content, not an error",
                  "LUẬN GIẢI" in body_text.upper()
                  and "không tự cập nhật được" not in body_text)

        return finish(browser)


def finish(browser) -> int:
    browser.close()
    print()
    if _failures:
        print(f"FAILED {len(_failures)}/{_n}")
        for line in _failures:
            print("  - " + line)
        return 1
    print(f"PASSED {_n}/{_n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
