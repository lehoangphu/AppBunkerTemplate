"""Public-source company research with conservative, explainable extraction.

The app never labels an inferred address as validated. Search results and page URLs are retained
alongside every candidate so a person can review the evidence before sending a test message.
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
from urllib.request import Request, urlopen


class _Results(HTMLParser):
    def __init__(self):
        super().__init__()
        self.href = ""
        self.text = []
        self.results = []
        self.in_link = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            href = attrs["href"]
            if "duckduckgo.com/l/?" in href:
                target = parse_qs(urlparse(href).query).get("uddg", [""])[0]
                href = unquote(target)
            if href.startswith("http"):
                self.href, self.text, self.in_link = href, [], True

    def handle_data(self, data):
        if self.in_link:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.in_link:
            label = " ".join("".join(self.text).split())
            if label and self.href:
                self.results.append((label, self.href))
            self.href, self.text, self.in_link = "", [], False


def _search(query: str) -> list[dict]:
    url = "https://html.duckduckgo.com/html/?q=" + quote_plus(query)
    request = Request(url, headers={"User-Agent": "Prototype company research/1.0"})
    try:
        with urlopen(request, timeout=8) as response:
            parser = _Results()
            parser.feed(response.read().decode("utf-8", "replace"))
    except Exception:
        return []
    seen = set()
    output = []
    for title, result_url in parser.results:
        host = urlparse(result_url).netloc.lower()
        if not host or host in seen:
            continue
        seen.add(host)
        output.append({"title": html.unescape(title), "url": result_url, "snippet": title})
    return output[:8]


def _domain(company: str, results: list[dict]) -> str | None:
    for result in results:
        host = urlparse(result["url"]).netloc.lower().removeprefix("www.")
        if host and "linkedin.com" not in host and "facebook.com" not in host and "crunchbase.com" not in host:
            return host
    slug = re.sub(r"[^a-z0-9]+", "", company.lower())
    return f"{slug}.com" if slug else None


def _name_candidates(text: str) -> list[tuple[str, str]]:
    text = re.sub(r"\s+", " ", text)
    patterns = [
        (r"(?:founder|co-founder|cofounder)\s*[:,-]?\s*([A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){1,3})", "Founder"),
        (r"(?:chief executive officer|CEO)\s*[:,-]?\s*([A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){1,3})", "CEO"),
        (r"([A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){1,3})\s*,\s*(?:founder|CEO)", "Founder / CEO"),
    ]
    found = []
    for pattern, role in patterns:
        found.extend((match.group(1).strip(" .,-"), role) for match in re.finditer(pattern, text, re.I))
    return found


def _emails(text: str) -> list[str]:
    return sorted(set(re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.I)))


def research_company(company: str) -> dict:
    company = " ".join((company or "").split())
    if not company:
        return {"company": "", "candidates": [], "sources": [], "notice": "Enter a company name."}
    queries = [f'"{company}" founder CEO LinkedIn', f'"{company}" founder email']
    results = []
    for query in queries:
        results.extend(_search(query))
    deduped = []
    seen = set()
    for result in results:
        if result["url"] not in seen:
            seen.add(result["url"])
            deduped.append(result)
    sources = deduped[:12]
    domain = _domain(company, sources)
    text = " ".join(f'{item["title"]} {item["snippet"]}' for item in sources)
    names = _name_candidates(text)
    emails = _emails(text)
    candidates = []
    for name, role in names:
        linkedin = next((item["url"] for item in sources if "linkedin.com/in/" in item["url"].lower() and any(part.lower() in item["url"].lower() for part in name.split())), None)
        matching = next((email for email in emails if domain and email.lower().endswith("@" + domain)), None)
        if not matching and domain:
            parts = re.sub(r"[^a-z ]", "", name.lower()).split()
            if len(parts) >= 2:
                matching = f"{parts[0]}.{parts[-1]}@{domain}"
                email_source = "inferred"
            else:
                email_source = None
        else:
            email_source = "public source" if matching else None
        candidates.append({
            "personName": name, "role": role, "linkedinUrl": linkedin,
            "email": matching, "emailSource": email_source,
            "confidence": 55 if linkedin or matching else 35,
            "sources": sources[:5],
        })
    if not candidates and domain:
        candidates.append({"personName": "Candidate not identified", "role": "Founder / CEO", "linkedinUrl": None, "email": None, "emailSource": None, "confidence": 0, "sources": sources[:5]})
    return {"company": company, "domain": domain, "candidates": candidates[:10], "sources": sources, "notice": "Public search results are leads, not proof. Review every field before sending."}
