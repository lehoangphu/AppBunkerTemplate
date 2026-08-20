"""Timer — prove the star behaves, and that un-starring asks first.

**Dev-only.** It drives a real Chromium through Playwright, which is deliberately *not* in
``webapp/requirements.txt``: nothing in production needs a browser.

    pip install playwright && playwright install chromium
    python webapp\\tools\\check_timer_stars.py --base-url http://127.0.0.1:8000

`check_timer_favourites.py` proves the storage — that a star belongs to the reader and survives the
right things. This proves the part of the feature that only exists in the browser, and that a
reading of the code cannot settle:

* **The confirm.** Un-starring destroys a list somebody built by hand and there is no way back to
  it, so it asks; starring is free to undo, so it does not. A confirm that can be *dismissed* and
  still removes the star is worse than no confirm at all, so dismissing is asserted to change
  nothing **and send nothing**.
* **Where the star is offered.** Not on your own chain — it is already in Yours, above the
  favourites, and a card in both lists is the same chain twice on one screen — and not at all when
  there is nobody to keep favourites for.
* **The two lists agreeing.** The same chain is a separate object in Explore and in Favourites, so
  a star toggled in one has to reach the other or the screen shows two different answers about one
  chain.

Every endpoint is stubbed. The point under test is the page's own logic, and stubbing is also what
lets "signed in" be a state this check can simply assert into rather than an OAuth round trip.

``service_workers="block"`` is not tidiness: the app registers a root-scoped worker, and a request
that goes through a service worker is **not** seen by ``page.route`` — the stubs would silently stop
firing. See ``check_timer_ios_audio.py``, where that cost an afternoon.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from playwright.sync_api import sync_playwright

MINE = {
    "id": "chain-mine",
    "name": "Chuỗi của tôi",
    "purpose": "yoga",
    "intro": "",
    "closing": [],
    "steps": [{"label": "Một", "seconds": 60, "sound": "temple", "intro": ""}],
    "owner": "me",
    "loads": 2,
    "mine": True,
    "starred": False,
    "createdAt": None,
    "updatedAt": None,
}
THEIRS = dict(MINE, id="chain-theirs", name="Chuỗi của người khác", owner="bao", mine=False,
              starred=False)
STARRED = dict(MINE, id="chain-starred", name="Chuỗi đã đánh dấu", owner="anna", mine=False,
               starred=True)

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


class Api:
    """Every Timer endpoint the page touches, and a log of what it was asked to do."""

    def __init__(self, *, signed_in: bool = True) -> None:
        self.signed_in = signed_in
        self.calls: list[tuple[str, str]] = []
        self.explore = [dict(MINE), dict(THEIRS), dict(STARRED)]
        self.favourites = [dict(STARRED)]

    # --- routes --------------------------------------------------------------------------------
    def config(self, route) -> None:
        route.fulfill(json={
            "persists": True, "signIn": True, "signedIn": self.signed_in,
            "maxSteps": 60, "maxSeconds": 86399, "maxIntro": 2000, "maxStepIntro": 500,
            "closingPhrases": ["done"], "maxClosingParts": 8, "maxClosingText": 500,
            "voice": False, "voiceMaxChars": 600, "voiceResources": [],
        })

    def explore_list(self, route) -> None:
        route.fulfill(json={"chains": [dict(c) for c in self.explore], "sort": "latest"})

    def yours(self, route) -> None:
        route.fulfill(json={
            "chains": [dict(MINE)] if self.signed_in else [],
            "favourites": [dict(c) for c in self.favourites] if self.signed_in else [],
            "canSave": self.signed_in,
        })

    def favourite(self, route) -> None:
        request = route.request
        chain_id = request.url.split("/api/chains/")[1].split("/favourite")[0]
        self.calls.append((request.method, chain_id))
        starred = request.method == "POST"
        for row in self.explore:
            if row["id"] == chain_id:
                row["starred"] = starred
        if starred:
            source = next((dict(c) for c in self.explore if c["id"] == chain_id), None)
            if source and not any(f["id"] == chain_id for f in self.favourites):
                self.favourites.append(source)
        else:
            self.favourites = [f for f in self.favourites if f["id"] != chain_id]
        route.fulfill(json={"chainId": chain_id, "starred": starred})


def open_page(browser, base_url: str, api: Api):
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    page.route("**/timer/config", api.config)
    page.route("**/timer/api/chains/explore*", api.explore_list)
    page.route("**/timer/api/chains/*/favourite", api.favourite)
    # Registered last so the more specific patterns above win; Playwright matches most-recent-first.
    page.route("**/timer/api/chains", api.yours)
    page.goto(base_url.rstrip("/") + "/timer", wait_until="domcontentloaded")
    page.wait_for_selector("#tm-start")
    return page


def close(page) -> None:
    try:
        page.unroute_all(behavior="ignoreErrors")
    except Exception:  # noqa: BLE001 - teardown must never decide the result
        pass
    context = page.context
    page.close()
    try:
        context.close()
    except Exception:  # noqa: BLE001
        pass


def wait_until(predicate, timeout: float = 10.0, step: float = 0.1) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return False


def stars(page, container: str) -> list:
    """`[{name, pressed}]` for every star in one list, in the order they are drawn."""
    return page.evaluate(
        """(id) => Array.prototype.map.call(
             document.querySelectorAll("#" + id + " .tm-star"),
             (b) => ({ name: b.closest(".tm-card").querySelector("h3").textContent,
                       pressed: b.getAttribute("aria-pressed") }))""",
        container,
    )


def show_explore(page) -> None:
    page.click("#tm-tab-explore")
    page.wait_for_selector("#tm-explore .tm-card")


def show_yours(page) -> None:
    page.click("#tm-tab-yours")
    page.wait_for_selector("#tm-saved .tm-card")


def test_where_the_star_is_offered(browser, base_url: str) -> None:
    print("\n1. The star is offered on other people's chains and on nothing else")
    api = Api()
    page = open_page(browser, base_url, api)
    show_explore(page)

    drawn = stars(page, "tm-explore")
    check("every card has a star except your own",
          sorted(s["name"] for s in drawn) == sorted([THEIRS["name"], STARRED["name"]]),
          str([s["name"] for s in drawn]))
    check("a chain you have starred is drawn pressed",
          next((s["pressed"] for s in drawn if s["name"] == STARRED["name"]), None) == "true",
          str(drawn))
    check("one you have not is drawn unpressed",
          next((s["pressed"] for s in drawn if s["name"] == THEIRS["name"]), None) == "false",
          str(drawn))
    close(page)


def test_starring_does_not_ask(browser, base_url: str) -> None:
    print("\n2. Starring is immediate — the confirm is for the direction that destroys something")
    api = Api()
    page = open_page(browser, base_url, api)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    show_explore(page)

    page.click(f"#tm-explore .tm-card:has(h3:text-is('{THEIRS['name']}')) .tm-star")
    sent = wait_until(lambda: api.calls != [])
    check("it was sent as a POST", sent and api.calls[0] == ("POST", THEIRS["id"]), str(api.calls))
    check("nothing was asked", asked == [], str(asked))
    filled = wait_until(lambda: any(
        s["name"] == THEIRS["name"] and s["pressed"] == "true" for s in stars(page, "tm-explore")))
    check("the star fills", filled, str(stars(page, "tm-explore")))
    close(page)


def test_unstarring_asks_and_dismissing_changes_nothing(browser, base_url: str) -> None:
    print("\n3. Un-starring asks, and saying no really means no")
    api = Api()
    page = open_page(browser, base_url, api)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    show_explore(page)

    page.click(f"#tm-explore .tm-card:has(h3:text-is('{STARRED['name']}')) .tm-star")
    was_asked = wait_until(lambda: asked != [])
    check("it asked before removing the star", was_asked, str(asked))
    check("and named the chain in the question",
          bool(asked) and STARRED["name"] in asked[0], str(asked))

    # The important half: a dismissed confirm must send nothing at all. A request that goes anyway
    # and is merely not drawn is a star the reader loses on their next visit.
    time.sleep(0.6)
    check("nothing was sent", api.calls == [], str(api.calls))
    check("the star is still filled",
          any(s["name"] == STARRED["name"] and s["pressed"] == "true"
              for s in stars(page, "tm-explore")),
          str(stars(page, "tm-explore")))
    close(page)


def test_confirming_removes_it(browser, base_url: str) -> None:
    print("\n4. Confirming removes it, from both lists at once")
    api = Api()
    page = open_page(browser, base_url, api)
    page.on("dialog", lambda d: d.accept())
    show_yours(page)

    check("the favourites heading is shown",
          page.is_visible("#tm-fav-heading"), "")
    check("the starred chain is listed under it",
          [s["name"] for s in stars(page, "tm-fav")] == [STARRED["name"]],
          str(stars(page, "tm-fav")))

    page.click("#tm-fav .tm-star")
    sent = wait_until(lambda: api.calls != [])
    check("it was sent as a DELETE", sent and api.calls[0] == ("DELETE", STARRED["id"]),
          str(api.calls))
    gone = wait_until(lambda: stars(page, "tm-fav") == [])
    check("it leaves the favourites list", gone, str(stars(page, "tm-fav")))
    check("and the empty state explains where the star is",
          page.is_visible("#tm-fav-note") and page.inner_text("#tm-fav-note").strip() != "",
          page.inner_text("#tm-fav-note"))

    # The same chain in Explore is a different object; if it still reads as starred, the screen is
    # showing two different answers about one chain.
    show_explore(page)
    check("Explore agrees it is no longer starred",
          any(s["name"] == STARRED["name"] and s["pressed"] == "false"
              for s in stars(page, "tm-explore")),
          str(stars(page, "tm-explore")))
    close(page)


def test_signed_out(browser, base_url: str) -> None:
    print("\n5. Signed out there is nobody to keep favourites for, so there are none")
    api = Api(signed_in=False)
    page = open_page(browser, base_url, api)
    show_explore(page)
    check("no stars are offered", stars(page, "tm-explore") == [], str(stars(page, "tm-explore")))

    page.click("#tm-tab-yours")
    page.wait_for_timeout(300)
    check("and no favourites section is drawn", not page.is_visible("#tm-fav-heading"), "")
    close(page)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()

    # The app is Vietnamese first, so every label this prints is too. A Windows console defaults to
    # cp1252 and raises on the first `Đ`, which turns a passing check into a traceback that reads
    # like an app failure.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    print(f"Timer favourites, in the browser — {args.base_url}")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed)
        try:
            test_where_the_star_is_offered(browser, args.base_url)
            test_starring_does_not_ask(browser, args.base_url)
            test_unstarring_asks_and_dismissing_changes_nothing(browser, args.base_url)
            test_confirming_removes_it(browser, args.base_url)
            test_signed_out(browser, args.base_url)
        finally:
            browser.close()

    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILED: " + ", ".join(FAILURES))
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
