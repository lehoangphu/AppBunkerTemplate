"""Fate Reader — the per-section refresh control and the reading store.

Two features, one property each, and they are opposites — which is why they are checked together:

* **Refresh** must ignore every cache between the button and the engine. A control that returns the
  bytes already on screen looks like it worked and is worthless.
* **The store** must ignore the network when nothing has changed, and must not when something has.

The thing that makes the second one honest is ``reading_v2.LOGIC_VERSION``: a digest of the modules
that decide what a reading says. The two constants already in the cache key —
``STRUCTURE_VERSION`` and ``COMPOSITION_VERSION_ID`` — are hand-bumped, so a deploy that changes an
interpretation and forgets to bump one is answered from the previous deploy's cache, silently and
forever. Checks 3 and 4 below are that property stated as a test rather than as a comment.

Part 1 (no browser, no server) checks the version and the server cache directly.
Part 2 drives the real page in Chromium and needs a running server::

    C:\\Python\\Python311\\python.exe webapp\\tools\\check_fate_reader_v2_refresh_cache.py [base_url]
    C:\\Python\\Python311\\python.exe webapp\\tools\\check_fate_reader_v2_refresh_cache.py --no-ui

Start that server with ``FATE_READER_READING_STRUCTURE_V2=1``. Every check prints PASS/FAIL with a
number and the process exits non-zero on any failure.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)
sys.path.insert(0, HERE)

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from fate_reader import reading_v2 as v2  # noqa: E402
from fate_reader import tuvi  # noqa: E402

_results: list[tuple[bool, str, str]] = []


def check(number: int, name: str, ok: bool, detail: str = "") -> bool:
    _results.append((bool(ok), f"{number} {name}", detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {number} {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


JS = os.path.join(WEBAPP, "fate_reader", "static", "js", "fate_reader_v2.js")
CSS = os.path.join(WEBAPP, "fate_reader", "static", "css", "fate_reader_v2.css")


def part_1() -> None:
    source = open(JS, encoding="utf-8").read()

    # -- 1. the version is published, and it is one value everywhere -------------------------------
    check(1, "the reading carries a logic version",
          bool(v2.LOGIC_VERSION) and len(v2.LOGIC_VERSION) >= 8, v2.LOGIC_VERSION)
    check(2, "the server cache key carries it",
          v2.LOGIC_VERSION in v2.cache_key({"a": 1}, 2026), v2.cache_key({"a": 1}, 2026))

    # -- 3/4. the version answers the actual question ----------------------------------------------
    #
    # Both directions matter and they are different failures. A version that does not change on a
    # logic edit serves last week's reading for ever. A version that changes on every deploy throws
    # away a cache that was correct, which is the feature not working at all.
    base = v2._logic_version()  # noqa: SLF001

    def edited(filename: str) -> str:
        path = os.path.join(WEBAPP, "fate_reader", filename)
        shutil.copy2(path, path + ".probe-bak")
        try:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write("\n# probe\n")
            return v2._logic_version()  # noqa: SLF001
        finally:
            shutil.move(path + ".probe-bak", path)

    logic = edited("topic_narrative.py")
    check(3, "editing a module that decides what a reading says changes it",
          logic != base, f"{base} -> {logic}")
    other = edited("mailer.py")
    check(4, "editing a module that does not, does not",
          other == base, f"{base} -> {other}")
    check(5, "the probe left the tree as it found it", v2._logic_version() == base)  # noqa: SLF001

    # -- 6/7. the server cache honours refresh -----------------------------------------------------
    chart = tuvi.build_chart(6, 5, 1987, 10, "nữ", view_year=2026).to_dict()
    v2.cache_clear()
    builds = {"n": 0}

    def produce():
        builds["n"] += 1
        return v2.build(chart, year=2026)

    v2.cached(chart, year=2026, produce=produce)
    v2.cached(chart, year=2026, produce=produce)
    check(6, "a second request for the same reading is not rebuilt", builds["n"] == 1,
          f"{builds['n']} build(s)")
    v2.cached(chart, year=2026, produce=produce, refresh=True)
    check(7, "refresh rebuilds it", builds["n"] == 2, f"{builds['n']} builds")
    v2.cached(chart, year=2026, produce=produce)
    check(8, "and refresh repopulates, so the next reader is fast again", builds["n"] == 2,
          f"{builds['n']} builds")
    v2.cache_clear()

    # -- 9-14. the page is wired to both -----------------------------------------------------------
    check(9, "the page has a per-section refresh control",
          "function refreshControl(" in source and "frv2-refresh-btn" in source)
    check(10, "every section gets one, from the shared node renderer",
          "refreshControl(nodeId, host, card)" in source)
    check(11, "refresh bypasses the page's own caches and asks the server to rebuild",
          "loadNode(nodeId, true)" in source and "refresh: !!refresh" in source)
    check(12, "a loaded section is stored for the next visit",
          'storeSet("node"' in source and 'storeGet("node"' in source)
    check(13, "so is the arrival payload — the part a reader waits for",
          'storeSet("overview"' in source and 'storeGet("overview"' in source)
    check(14, "the store is keyed on the logic version and pruned when it moves",
          "STORE_PREFIX" in source and "function storePrune(" in source
          and "storeState.version" in source)
    check(15, "storage failure disables the cache instead of the page",
          "storeState.ok = false" in source and source.count("catch (err)") >= 3)
    check(16, "the control is styled", ".frv2-refresh-btn" in open(CSS, encoding="utf-8").read())


def part_2(base_url: str) -> None:
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844})
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        posts: list[tuple[str, dict]] = []

        def record(request) -> None:
            if request.method != "POST":
                return
            if "/user-reading/v2" not in request.url:
                return
            try:
                posts.append((request.url, json.loads(request.post_data or "{}")))
            except ValueError:
                posts.append((request.url, {}))

        page.on("request", record)

        def cast() -> None:
            page.fill("#fru-day", "6")
            page.fill("#fru-month", "5")
            page.fill("#fru-year", "1987")
            page.fill("#fru-hour", "10")
            page.select_option("#fru-gender", "nữ")
            page.click(".fru-submit")
            page.wait_for_selector("#fru-reading:not([hidden])", timeout=180_000)

        # -- first visit -------------------------------------------------------------------------
        page.goto(f"{base_url}/fate_reader/", wait_until="domcontentloaded")
        page.evaluate("() => window.localStorage.clear()")
        page.reload(wait_until="domcontentloaded")
        if page.locator("#frv2-main").count() != 1:
            check(20, "the server under test serves the V2 reading", False,
                  "start it with FATE_READER_READING_STRUCTURE_V2=1")
            browser.close()
            return
        posts.clear()
        cast()
        overview_posts = [u for u, _b in posts if u.endswith("/user-reading/v2")]
        check(20, "a first visit builds the reading on the server", len(overview_posts) == 1,
              f"{len(overview_posts)} overview request(s)")

        # open the first section that has a deep reading
        page.locator(".frv2-card .frv2-cta").first.click()
        page.wait_for_selector(".frv2-refresh-btn", timeout=180_000)
        check(21, "an opened section carries a 'Làm mới' control",
              page.locator(".frv2-refresh-btn").count() >= 1,
              f"{page.locator('.frv2-refresh-btn').count()} control(s) on screen")

        section_before = len([u for u, _b in posts if u.endswith("/v2/section")])
        posts.clear()
        page.locator(".frv2-refresh-btn").first.click()
        page.wait_for_timeout(1500)
        page.wait_for_selector(".frv2-refresh-btn:not([disabled])", timeout=180_000)
        refreshed = [b for u, b in posts if u.endswith("/v2/section")]
        check(22, "pressing it re-requests the section with refresh set",
              bool(refreshed) and all(b.get("refresh") is True for b in refreshed),
              f"{len(refreshed)} request(s), refresh={[b.get('refresh') for b in refreshed]}")
        check(23, "the section is still on screen afterwards",
              page.locator(".frv2-refresh-btn").count() >= 1)

        stored = page.evaluate(
            """() => Object.keys(window.localStorage)
                       .filter((k) => k.indexOf('frv2-read:') === 0).length""")
        check(24, "the visit left a stored reading behind", stored >= 1, f"{stored} entries")

        # -- second visit: same deploy, nothing changed --------------------------------------------
        page.goto(f"{base_url}/fate_reader/", wait_until="domcontentloaded")
        posts.clear()
        cast()
        again = [u for u, _b in posts if u.endswith("/user-reading/v2")]
        check(25, "a second visit to the same chart asks the server for nothing",
              not again, f"{len(again)} overview request(s)")
        page.locator(".frv2-card .frv2-cta").first.click()
        page.wait_for_selector(".frv2-refresh-btn", timeout=180_000)
        section_again = [u for u, _b in posts if u.endswith("/v2/section")]
        check(26, "and neither does re-opening a section it already has",
              not section_again, f"{len(section_again)} section request(s)")

        # -- a deploy that changes the logic -------------------------------------------------------
        #
        # Simulated by filing the stored entries under a version this deploy is not on, which is
        # exactly what a real deploy does from the page's point of view.
        page.evaluate(
            """() => {
                const move = [];
                for (let i = 0; i < window.localStorage.length; i += 1) {
                    const k = window.localStorage.key(i);
                    if (k && k.indexOf('frv2-read:') === 0) move.push(k);
                }
                move.forEach((k) => {
                    const parts = k.split(':');
                    parts[1] = 'OLDDEPLOY0000';
                    window.localStorage.setItem(parts.join(':'), window.localStorage.getItem(k));
                    window.localStorage.removeItem(k);
                });
            }""")
        page.goto(f"{base_url}/fate_reader/", wait_until="domcontentloaded")
        posts.clear()
        cast()
        after_deploy = [u for u, _b in posts if u.endswith("/user-reading/v2")]
        check(27, "a deploy that changes the logic makes the page rebuild the reading",
              len(after_deploy) == 1, f"{len(after_deploy)} overview request(s)")
        left = page.evaluate(
            """() => Object.keys(window.localStorage)
                       .filter((k) => k.indexOf('frv2-read:OLDDEPLOY0000') === 0).length""")
        check(28, "and drops the entries of the deploy it replaced, rather than leaking quota",
              left == 0, f"{left} stale entries")

        check(29, "no page errors throughout", not errors, "; ".join(errors[:2]))
        browser.close()


def main() -> int:
    started = time.time()
    args = [a for a in sys.argv[1:]]
    ui = "--no-ui" not in args
    base_url = next((a for a in args if a.startswith("http")), "http://localhost:9002")

    part_1()
    if ui:
        try:
            part_2(base_url)
        except Exception as exc:  # noqa: BLE001 — a broken UI run is a failure, not a crash
            check(30, "the browser run completed", False, f"{type(exc).__name__}: {exc}")
    else:
        print("(browser checks skipped: --no-ui)")

    passed = sum(1 for ok, _n, _d in _results if ok)
    print(f"\n{passed}/{len(_results)} checks passed in {time.time() - started:.1f}s")
    failed = [name for ok, name, _d in _results if not ok]
    if failed:
        print("FAILED: " + "; ".join(failed))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
