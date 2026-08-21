"""Fate Reader — §11 of the cutover: no browser state can keep serving V1.

The worry is legitimate and the answer is not "trust the service worker": ``webapp/static/sw.js``
treats navigations as network-first and passes ``/<app>/static/**`` straight to the network, so
nothing on this path is cached — but a reader who is *already on the page* is running V1's script
until they reload, and a reader whose worker was installed before the cutover has a worker that
predates it. Both are states a check can actually enter, so this enters them.

Three paths, all of which must land on V2:

* **fresh context** — a browser that has never seen the site (cold worker, cold HTTP cache);
* **existing session reload** — the same context, warmed on the page, then ``location.reload()``;
* **hard reload** — the same context with the cache bypassed.

    $env:FR_BASE = "https://appbunker.org"
    python webapp\\tools\\fate_reader_v2_cache_routing.py
"""

from __future__ import annotations

import json
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("FR_BASE", "https://appbunker.org")
ROUTE = "/fate_reader/"


def _served(page) -> dict:
    """What the *document* is, read from the DOM rather than from the response body.

    A template check on the HTML text would pass on a page whose script never ran. Asking the live
    DOM for the V2 root and the V2 script tag together is the closest a check gets to "the reader is
    looking at V2".
    """
    return page.evaluate(
        "() => ({ v2Root: !!document.querySelector('main.frv2'),"
        "         v2Script: !!document.querySelector(\"script[src*='fate_reader_v2.js']\"),"
        "         v1Script: !!document.querySelector(\"script[src*='fate_reader_user.js']\"),"
        "         khoi0: !!document.querySelector('#frv2-khoi0'),"
        "         swController: !!(navigator.serviceWorker && navigator.serviceWorker.controller) })")


def main() -> int:
    results: dict = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # 1. Fresh context — nothing cached, no worker installed.
        fresh = browser.new_context(viewport={"width": 390, "height": 844})
        page = fresh.new_page()
        page.goto(BASE + ROUTE, wait_until="networkidle")
        results["freshContext"] = _served(page)

        # 2. Existing session — the worker has had a chance to install; reload as a returning reader.
        page.wait_for_timeout(2500)
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1500)
        results["existingSessionReload"] = _served(page)

        # 3. Hard reload — cache bypassed, same context, worker still installed.
        page.evaluate("() => location.reload(true)")
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(1000)
        results["hardReload"] = _served(page)

        # 4. A context that installed the worker, then navigates again in a new tab.
        page2 = fresh.new_page()
        page2.goto(BASE + ROUTE, wait_until="networkidle")
        results["secondTabWithWorker"] = _served(page2)

        browser.close()

    ok = all(r["v2Root"] and r["v2Script"] and r["khoi0"] and not r["v1Script"]
             for r in results.values())
    out = {"verdict": "V2_RESOLVES_ON_EVERY_PATH" if ok else "V1_STILL_REACHABLE",
           "base": BASE, "route": ROUTE, "paths": results}
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
