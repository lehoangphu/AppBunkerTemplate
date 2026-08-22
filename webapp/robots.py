"""Site-wide crawler policy — keep appbunker.org out of search results, and scrapers off it.

Everything on this origin is a personal prototype: the launcher, every app, and the pages behind
them. None of it wants to be a search result. This module is the one place that decides who may
fetch what, so the policy cannot drift app by app — it is wired into ``app.py`` once and applies to
every blueprint, every template and every static asset.

Three levers, in increasing order of force:

1. **``X-Robots-Tag`` on every single response**, plus a ``<meta name="robots">`` in the shared
   shell (``templates/base.html``). This is the *deindexing* signal — the thing that actually
   removes a page that is already in an index.
2. **``robots.txt``**, which asks well-behaved crawlers not to fetch in the first place, and names
   the AI-training tokens (``GPTBot``, ``Google-Extended``, ``ClaudeBot``, …) explicitly rather than
   relying on the ``*`` group.
3. **``403`` at the door** for user agents that identify as scrapers. Politeness files are advisory;
   this is not.

### The trap this module exists to avoid: ``Disallow: /`` does not deindex anything

The obvious implementation — ``User-agent: * / Disallow: /`` and nothing else — is *worse* than
doing nothing for a site that is already indexed. A crawler that is disallowed never fetches the
page, so it never sees ``noindex``, so an already-indexed URL stays in the index (as a bare,
snippet-less result) essentially forever. Google documents this in as many words: to have a page
dropped, the page must be **crawlable** so the ``noindex`` can be read.

So the default mode is ``deindex``, not ``block``:

| Mode | Search engines that honour ``noindex`` | Everyone else | AI/SEO scrapers |
| ---- | -------------------------------------- | ------------- | --------------- |
| ``deindex`` (default) | may crawl, and are told ``noindex`` on every response | ``Disallow: /`` | ``403`` |
| ``block`` | ``Disallow: /`` **and** ``403`` | ``Disallow: /`` | ``403`` |
| ``allow`` | ordinary site, no headers, no restrictions | — | — |

``deindex`` is the state that makes the site *disappear*. ``block`` is the state that stops it being
*fetched*, and is only the right answer once the index is already empty — switch to it later, with
``SEARCH_INDEXING=block``, without touching code.

Two things are never blocked, whatever the mode, and both are load-bearing:

- **``/robots.txt`` itself.** Google treats a ``403`` on ``robots.txt`` as "no crawl restrictions
  known", i.e. the exact opposite of what a ``403`` looks like it is saying. Refusing to serve the
  file is how you accidentally invite the crawl you were trying to prevent.
- **``/health`` and ``/health/db``.** They are how a deployment is proved to be up, and a probe with
  an odd user agent must never be turned away by a policy about search engines.
"""

from __future__ import annotations

import os

from flask import request

# Every response carries this. `noindex` is the directive that does the work; the rest close the
# side doors (cached copies, snippets, image results) for engines that honour some but not all.
NOINDEX = (
    "noindex, nofollow, noarchive, nosnippet, noimageindex, notranslate, "
    "max-snippet:0, max-image-preview:none, max-video-preview:0"
)

# Crawlers that are documented to honour `noindex` and will genuinely drop pages when they read it.
# In `deindex` mode these are *allowed* to fetch, on purpose — see the module docstring.
SEARCH_ENGINES = (
    "googlebot",
    "google-inspectiontool",
    "storebot-google",
    "bingbot",
    "msnbot",
    "slurp",
    "duckduckbot",
    "duckduckgo",
    "applebot",
    "yandex",
    "baiduspider",
    "seznambot",
    "naver",
    "sogou",
    "petalbot",
)

# User agents that take content and give nothing back: AI training/answer crawlers, SEO backlink
# crawlers, content archivers and generic scraping frameworks. These get a 403 in every mode except
# `allow`. Matched as lowercase substrings of the User-Agent header.
SCRAPERS = (
    # AI training and AI answer engines
    "gptbot",
    "chatgpt-user",
    "oai-searchbot",
    "ccbot",
    "claudebot",
    "claude-web",
    "anthropic-ai",
    "perplexitybot",
    "perplexity-user",
    "bytespider",
    "amazonbot",
    "meta-externalagent",
    "meta-externalfetcher",
    "facebookbot",
    "cohere-ai",
    "cohere-training-data-crawler",
    "youbot",
    "iaskspider",
    "timpibot",
    "webzio",
    "omgili",
    "img2dataset",
    "imagesift",
    "diffbot",
    "seekr",
    # SEO / backlink / market-intelligence crawlers
    "ahrefsbot",
    "semrushbot",
    "mj12bot",
    "dotbot",
    "dataforseobot",
    "blexbot",
    "serpstatbot",
    "zoominfobot",
    "magpie-crawler",
    "barkrowler",
    "awariobot",
    "linkdexbot",
    "rogerbot",
    "screaming frog",
    "sitecheckerbot",
    # Archivers — a full copy of the site is exactly what we are trying not to hand out
    "ia_archiver",
    "archive.org_bot",
    # Generic scraping frameworks announcing themselves
    "scrapy",
    "httrack",
    "wget/",
    "nutch",
    "heritrix",
)

# Deliberately NOT in the list above, and each omission is a decision:
#   curl / python-requests  — every tool in webapp/tools, the MasterBuilder worker agents and the
#                             deployment checks talk to this site with them.
#   HeadlessChrome / Playwright / Puppeteer — the repo's own check_*.py drive a real headless
#                             Chromium against a local server; blocking it would break the test
#                             suite to stop a scraper that can trivially change its user agent.
# A user-agent deny list only ever catches crawlers that are honest about being crawlers. Blocking
# an ambiguous agent costs a real caller and buys nothing.

# robots.txt group tokens that are not crawlers at all — they are opt-out switches read by the
# owning company. They only work when named in their own group, so `Disallow: /` under `*` misses
# them entirely. This is the single highest-value part of robots.txt for an AI opt-out.
AI_TOKENS = (
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "Google-Extended",
    "Applebot-Extended",
    "ClaudeBot",
    "Claude-Web",
    "anthropic-ai",
    "CCBot",
    "PerplexityBot",
    "Perplexity-User",
    "Bytespider",
    "Amazonbot",
    "meta-externalagent",
    "FacebookBot",
    "cohere-ai",
    "Diffbot",
    "Omgilibot",
    "ImagesiftBot",
    "AhrefsBot",
    "SemrushBot",
    "MJ12bot",
    "DotBot",
    "DataForSeoBot",
)

MODES = ("deindex", "block", "allow")
DEFAULT_MODE = "deindex"

# Never refused, whatever the mode. See the module docstring for why robots.txt is on this list.
ALWAYS_ALLOWED_PATHS = ("/robots.txt", "/health", "/health/db")

_FORBIDDEN_BODY = (
    "403 Forbidden\n\n"
    "Automated crawling, indexing and scraping of this site are not permitted.\n"
    "See https://appbunker.org/robots.txt\n"
)


def mode() -> str:
    """The active policy, from ``SEARCH_INDEXING``. Anything unrecognised falls back to the default.

    Read on every call rather than cached at import, so a check tool can flip it with
    ``monkeypatch``/``os.environ`` and see the effect without rebuilding the app.
    """
    value = (os.environ.get("SEARCH_INDEXING") or "").strip().lower()
    return value if value in MODES else DEFAULT_MODE


def _matches(user_agent: str, needles: tuple[str, ...]) -> bool:
    agent = (user_agent or "").lower()
    return any(needle in agent for needle in needles)


def is_scraper(user_agent: str) -> bool:
    """True when this user agent should be refused outright."""
    if mode() == "allow":
        return False
    if _matches(user_agent, SCRAPERS):
        return True
    # In `block` mode the search engines lose their exemption too: nothing may fetch anything.
    return mode() == "block" and _matches(user_agent, SEARCH_ENGINES)


def robots_txt() -> str:
    """The body of ``/robots.txt`` for the active mode."""
    active = mode()
    if active == "allow":
        return "User-agent: *\nDisallow:\n"

    lines = [
        "# appbunker.org is a personal prototype. It is not intended to appear in search",
        "# results, be summarised by an answer engine, or be used as training data.",
        "#",
        "# Every response also carries:",
        f"#   X-Robots-Tag: {NOINDEX}",
        "",
    ]

    if active == "deindex":
        lines += [
            "# Search engines that honour noindex are deliberately allowed to fetch. They have to",
            "# read the X-Robots-Tag above to drop pages that are already indexed — a blanket",
            "# Disallow would leave those URLs in the index forever, unfetched and unremovable.",
            "",
        ]
        for engine in ("Googlebot", "Bingbot", "Slurp", "DuckDuckBot", "Applebot", "YandexBot"):
            lines += [f"User-agent: {engine}", "Disallow:", ""]

    lines += ["# AI training, answer engines, SEO and archive crawlers: nothing here, ever.", ""]
    for token in AI_TOKENS:
        lines += [f"User-agent: {token}", "Disallow: /", ""]

    lines += ["# Everyone else.", "", "User-agent: *", "Disallow: /", ""]
    return "\n".join(lines)


def init_app(app) -> None:
    """Wire the policy into a Flask app: one route, one gate, one header, one template value."""

    @app.route("/robots.txt")
    def robots():  # noqa: D401 - a route, not a function anyone calls directly
        response = app.response_class(robots_txt(), mimetype="text/plain")
        # Not `no-store`: a crawler re-reading this occasionally is fine, and an hour keeps a
        # policy change from taking a day to be noticed.
        response.headers["Cache-Control"] = "public, max-age=3600"
        return response

    @app.before_request
    def _refuse_scrapers():
        if request.path in ALWAYS_ALLOWED_PATHS:
            return None
        if not is_scraper(request.headers.get("User-Agent", "")):
            return None
        response = app.response_class(_FORBIDDEN_BODY, status=403, mimetype="text/plain")
        response.headers["X-Robots-Tag"] = NOINDEX
        return response

    @app.after_request
    def _noindex_header(response):
        # On *every* response, including JSON, manifests and static assets — a PDF or an image is
        # indexable on its own, and only a header can carry noindex for a non-HTML file.
        if mode() != "allow":
            response.headers["X-Robots-Tag"] = NOINDEX
        return response

    @app.context_processor
    def _inject_robots_meta():
        # Falsy in `allow` mode, so base.html simply omits the tag.
        return {"robots_meta": "" if mode() == "allow" else NOINDEX}
