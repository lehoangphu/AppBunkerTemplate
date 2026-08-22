"""The whole site must be unindexable, and it must stay that way when someone adds an app.

**Dev-only**, no browser and no network: it builds the real Flask app and drives it with the test
client, so it runs anywhere ``python app.py`` runs::

    cd webapp
    python tools/check_robots.py

It pins the policy in ``webapp/robots.py``, and in particular the two rules that are easy to
"simplify" into a site that is quietly back in Google:

1. **In the default ``deindex`` mode, Googlebot must NOT be blocked.** A crawler that is refused
   never reads ``noindex``, so pages already in the index stay there — the exact opposite of the
   goal. The blanket ``Disallow: /`` belongs to everyone *else*.
2. **``/robots.txt`` and ``/health`` are never refused, for any user agent.** Google treats a 403 on
   ``robots.txt`` as "no crawl restrictions known", so refusing the file invites the crawl it was
   meant to prevent — and a health probe is how a deploy is proved to work.

It also checks the header lands on non-HTML responses (a manifest, a stylesheet), because a ``meta``
tag cannot carry ``noindex`` for anything that is not HTML.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FAILURES = []


def check(label, condition, detail=""):
    mark = "ok  " if condition else "FAIL"
    print(f"  [{mark}] {label}" + (f" — {detail}" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def build_app(mode_value):
    """A fresh app with SEARCH_INDEXING set. robots.mode() reads the env per call, so this is enough."""
    os.environ["SEARCH_INDEXING"] = mode_value
    for module in ("app",):
        sys.modules.pop(module, None)
    import app as app_module

    return app_module.app


UA_GOOGLE = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
UA_GPTBOT = "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.2; +https://openai.com/gptbot"
UA_AHREFS = "Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)"
UA_BROWSER = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1"
UA_CURL = "curl/8.7.1"
UA_PLAYWRIGHT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HeadlessChrome/125.0.0.0 Safari/537.36"

# Paths that exercise the three response kinds a policy has to cover: HTML, JSON, static asset.
PAGES = ["/", "/timer", "/translatordemo", "/health", "/manifest.webmanifest", "/static/css/style.css"]


def main():
    print("SEARCH_INDEXING=deindex (the default)")
    flask_app = build_app("deindex")
    client = flask_app.test_client()

    body = client.get("/robots.txt")
    text = body.get_data(as_text=True)
    check("/robots.txt is 200 text/plain", body.status_code == 200 and "text/plain" in body.content_type,
          f"{body.status_code} {body.content_type}")
    check("robots.txt disallows everyone by default", "User-agent: *\nDisallow: /" in text)
    check("robots.txt lets Googlebot fetch, so it can read the noindex",
          "User-agent: Googlebot\nDisallow:\n" in text)
    for token in ("GPTBot", "Google-Extended", "ClaudeBot", "CCBot", "Applebot-Extended"):
        check(f"robots.txt names {token} in its own group", f"User-agent: {token}\nDisallow: /" in text)

    for path in PAGES:
        response = client.get(path, headers={"User-Agent": UA_BROWSER})
        tag = response.headers.get("X-Robots-Tag", "")
        check(f"X-Robots-Tag on {path}", "noindex" in tag, f"{response.status_code} tag={tag!r}")

    for path in ("/", "/timer"):
        html = client.get(path, headers={"User-Agent": UA_BROWSER}).get_data(as_text=True)
        check(f"<meta name=robots> in {path}", 'name="robots"' in html and "noindex" in html)

    check("Googlebot is served (deindex mode)",
          client.get("/", headers={"User-Agent": UA_GOOGLE}).status_code == 200)
    check("GPTBot is refused", client.get("/", headers={"User-Agent": UA_GPTBOT}).status_code == 403)
    check("AhrefsBot is refused", client.get("/", headers={"User-Agent": UA_AHREFS}).status_code == 403)
    check("a refused scraper still gets robots.txt",
          client.get("/robots.txt", headers={"User-Agent": UA_GPTBOT}).status_code == 200)
    check("a refused scraper still gets /health",
          client.get("/health", headers={"User-Agent": UA_GPTBOT}).status_code == 200)
    check("curl is not refused", client.get("/health", headers={"User-Agent": UA_CURL}).status_code == 200)
    check("headless Chromium (our own checks) is not refused",
          client.get("/", headers={"User-Agent": UA_PLAYWRIGHT}).status_code == 200)
    check("an app's static asset is not refused for a browser",
          client.get("/static/css/style.css", headers={"User-Agent": UA_BROWSER}).status_code == 200)

    print("\nSEARCH_INDEXING=block")
    client = build_app("block").test_client()
    text = client.get("/robots.txt").get_data(as_text=True)
    check("robots.txt disallows everyone", "User-agent: *\nDisallow: /" in text)
    check("no Googlebot allow-group", "User-agent: Googlebot\nDisallow:\n" not in text)
    check("Googlebot is refused", client.get("/", headers={"User-Agent": UA_GOOGLE}).status_code == 403)
    check("robots.txt still served to Googlebot",
          client.get("/robots.txt", headers={"User-Agent": UA_GOOGLE}).status_code == 200)
    check("a browser is still served", client.get("/", headers={"User-Agent": UA_BROWSER}).status_code == 200)

    print("\nSEARCH_INDEXING=allow (the escape hatch)")
    client = build_app("allow").test_client()
    response = client.get("/", headers={"User-Agent": UA_BROWSER})
    check("no X-Robots-Tag", "X-Robots-Tag" not in response.headers)
    check("no robots meta", 'name="robots"' not in response.get_data(as_text=True))
    check("robots.txt allows all", client.get("/robots.txt").get_data(as_text=True) == "User-agent: *\nDisallow:\n")
    check("GPTBot is served", client.get("/", headers={"User-Agent": UA_GPTBOT}).status_code == 200)

    print()
    if FAILURES:
        print(f"FAILED: {len(FAILURES)}")
        for name in FAILURES:
            print(f"  - {name}")
        return 1
    print("All robots policy checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
