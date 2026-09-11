"""Bounded Wikimedia Commons discovery; only server-verified free audio is saved."""

from collections import OrderedDict
from html.parser import HTMLParser
import json
import re
import threading
import time
from urllib.parse import parse_qsl, quote, urlsplit

import requests

API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "AppBunker-PrankSound/1.0 (https://appbunker.org/prank_sound)"
MAX_RESULTS = 12
MAX_RESPONSE_BYTES = 1024 * 1024
CACHE_SECONDS = 120
_cache = OrderedDict()
_rates = OrderedDict()
_lock = threading.Lock()
_requests = threading.BoundedSemaphore(4)
_global_window = [0.0, 0]
_AUDIO_MIMES = {
    "audio/ogg", "application/ogg", "audio/mpeg", "audio/mp3",
    "audio/wav", "audio/x-wav", "audio/vnd.wave", "audio/webm", "audio/mp4",
}


class CommonsError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag in {"br", "p", "div"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if tag in {"p", "div"}:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain(value):
    if not isinstance(value, str) or len(value) > 16000:
        return ""
    parser = _PlainText()
    parser.feed(value)
    return " ".join("".join(parser.parts).split())


def validate_title(title):
    if (not isinstance(title, str) or not title.startswith("File:")
            or not 6 <= len(title) <= 240 or title != title.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in title)):
        raise CommonsError("Choose a valid Wikimedia Commons file.", 400)
    return title


def _metadata(info, key):
    value = info.get("extmetadata", {}).get(key, {})
    return plain(value.get("value", "")) if isinstance(value, dict) else ""


def _license(info):
    short = _metadata(info, "LicenseShortName")
    url = _metadata(info, "LicenseUrl")
    code = _metadata(info, "License").lower()
    match = re.fullmatch(r"CC (BY(?:-SA)?) (1\.0|2\.0|2\.5|3\.0|4\.0)", short, re.I)
    if match:
        family, version = match.groups()
        canonical = f"https://creativecommons.org/licenses/{family.lower()}/{version}/"
        if url.rstrip("/") == canonical.rstrip("/"):
            return f"CC {family.upper()} {version}", canonical
    if short.upper() in {"CC0", "CC0 1.0"} and url.rstrip("/") == (
        "https://creativecommons.org/publicdomain/zero/1.0"
    ):
        return "CC0", "https://creativecommons.org/publicdomain/zero/1.0/"
    if (short.lower() == "public domain" and code == "pd"
            and _metadata(info, "Copyrighted").lower() == "false"
            and url in {"", "https://creativecommons.org/publicdomain/mark/1.0/",
                        "https://creativecommons.org/publicdomain/mark/1.0"}):
        return "Public domain", "https://creativecommons.org/publicdomain/mark/1.0/"
    return None


def _candidate(page):
    if not isinstance(page, dict) or page.get("ns") != 6:
        return None
    title = page.get("title")
    try:
        validate_title(title)
    except CommonsError:
        return None
    infos = page.get("imageinfo")
    if not isinstance(infos, list) or not infos or not isinstance(infos[0], dict):
        return None
    info = infos[0]
    if not isinstance(info.get("extmetadata"), dict):
        return None
    if (info.get("mediatype") != "AUDIO" or not isinstance(info.get("mime"), str)
            or info["mime"] not in _AUDIO_MIMES):
        return None
    audio_url = info.get("url", "")
    if not isinstance(audio_url, str) or len(audio_url) > 2048:
        return None
    try:
        parsed = urlsplit(audio_url)
        tracking = parse_qsl(parsed.query, max_num_fields=8, strict_parsing=True) if parsed.query else []
    except ValueError:
        return None
    if (parsed.scheme != "https" or parsed.netloc != "upload.wikimedia.org"
            or not parsed.path.startswith("/wikipedia/commons/")
            or any(key not in {"utm_source", "utm_campaign", "utm_content"}
                   for key, _ in tracking) or parsed.fragment
            or any(ord(char) < 33 for char in audio_url)):
        return None
    # Imageinfo now appends analytics parameters; retain only the canonical file URL.
    audio_url = parsed._replace(query="").geturl()
    license_info = _license(info)
    if not license_info:
        return None
    artist_parts = list(dict.fromkeys(filter(None, (
        _metadata(info, "Artist"), _metadata(info, "Attribution"),
        _metadata(info, "Credit"),
    ))))
    artist = "; ".join(artist_parts)
    # Reject overlong credit rather than silently truncating a license obligation.
    if not artist or len(artist) > 4000:
        return None
    work_title = _metadata(info, "ObjectName") or title[5:]
    if len(work_title) > 1000:
        return None
    return {
        "commonsTitle": title,
        "name": (work_title or title[5:])[:80],
        "audioUrl": audio_url,
        "attribution": {
            "title": work_title, "artist": artist,
            "license": license_info[0], "licenseUrl": license_info[1],
            "sourceUrl": "https://commons.wikimedia.org/wiki/" + quote(title, safe=":"),
        },
    }


def _rate_limit(owner):
    now = time.monotonic()
    with _lock:
        while _rates and now - next(iter(_rates.values()))[0] >= 60:
            _rates.popitem(last=False)
        if now - _global_window[0] >= 60:
            _global_window[:] = [now, 0]
        window, count = _rates.get(owner, (now, 0))
        if now - window >= 60:
            window, count = now, 0
        if (count >= 30 or _global_window[1] >= 120
                or (owner not in _rates and len(_rates) >= 2048)):
            raise CommonsError("Too many sound searches. Try again in a minute.", 429)
        _rates[owner] = (window, count + 1)
        _global_window[1] += 1


def _fetch(params):
    if not _requests.acquire(blocking=False):
        raise CommonsError("Sound search is busy. Try again shortly.", 429)
    started = time.monotonic()
    try:
        with requests.get(
            API_URL,
            params={"action": "query", "format": "json", "formatversion": 2,
                    "prop": "imageinfo", "iiprop": "url|mime|mediatype|extmetadata",
                    **params},
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=(3.05, 8), stream=True, allow_redirects=False,
        ) as response:
            if response.status_code == 429:
                raise CommonsError("Wikimedia is busy. Try again shortly.", 429)
            if response.status_code != 200:
                raise CommonsError("Wikimedia sound search is unavailable.")
            body = bytearray()
            for chunk in response.iter_content(16384):
                if time.monotonic() - started > 15:
                    raise CommonsError("Wikimedia sound search timed out.")
                body.extend(chunk)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise CommonsError("Wikimedia returned too much metadata.")
            payload = json.loads(body)
        if not isinstance(payload, dict) or "error" in payload:
            raise CommonsError("Wikimedia could not complete this search.")
        query = payload.get("query", {})
        pages = query.get("pages", []) if isinstance(query, dict) else None
        if not isinstance(pages, list):
            raise CommonsError("Wikimedia returned invalid metadata.")
        return pages[:MAX_RESULTS]
    except (requests.RequestException, ValueError, TypeError, RecursionError) as exc:
        raise CommonsError("Wikimedia sound search is unavailable.") from exc
    finally:
        _requests.release()


def search(owner, query):
    if (not isinstance(query, str) or not 2 <= len(query.strip()) <= 120
            or any(ord(char) < 32 or ord(char) == 127 for char in query)):
        raise CommonsError("Search must contain 2–120 characters.", 400)
    query = query.strip()
    _rate_limit(owner)
    now = time.monotonic()
    with _lock:
        cached = _cache.get(query)
        if cached and now - cached[0] < CACHE_SECONDS:
            _cache.move_to_end(query)
            return cached[1]
    # Strip query syntax: callers search words, not arbitrary MediaWiki operators.
    words = " ".join(re.findall(r"[\w'-]+", query, flags=re.UNICODE))
    if not words:
        raise CommonsError("Enter some search words.", 400)
    pages = _fetch({
        "generator": "search", "gsrsearch": words + " filetype:audio",
        "gsrnamespace": 6, "gsrlimit": MAX_RESULTS,
    })
    results = [result for page in pages if (result := _candidate(page))]
    with _lock:
        _cache[query] = (now, results)
        _cache.move_to_end(query)
        while len(_cache) > 128:
            _cache.popitem(last=False)
    return results


def resolve(owner, title):
    validate_title(title)
    _rate_limit(owner)
    # A save always rechecks Wikimedia rather than trusting a search result or client URL.
    pages = _fetch({"titles": title, "redirects": 1})
    result = _candidate(pages[0]) if len(pages) == 1 else None
    if result is None:
        raise CommonsError(
            "This file is not supported audio with verified free licensing and attribution.", 400,
        )
    return result
