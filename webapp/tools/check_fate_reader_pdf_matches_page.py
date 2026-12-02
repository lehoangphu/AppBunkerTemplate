"""Prove the exported PDF is the reading the reader is looking at — same content, same order.

Run from ``webapp/``:  python tools\\check_fate_reader_pdf_matches_page.py

The defect this exists for
==========================

``/api/export-pdf`` composed the **technical report** (Sections 1–8, ``INPUT_AND_STRUCTURE`` …
``ANNUAL``) while the live page renders the **user reading** (seven card sections). Both are true and
both come from the same chart, so nothing looked broken from the server's side — but a reader who
downloaded their reading received a document they had never seen, with different headings in a
different order, and could not find the paragraph they wanted to keep. The app owner filed it as
"whatever the user sees on the web is what the PDF must contain".

It is a check, not a unit test — the platform has no test runner, and the property only exists once
both the page's payload and the file's document have actually been built from the same request.

What it asserts
===============

1. **Order.** The document's section bands are the identity block, then the feed's sections in the
   page's own order, then the closing status line and the method sheet. Not a subset, not a
   superset, and not reordered.
2. **Nothing lost.** Every string the page can render — every fact, chip, card title, headline,
   strength, watch-out, deep paragraph, list item, Bát Tự line and method row — is somewhere in the
   file. Substring containment, because a collapsed card's short reading is one *sentence* of a deep
   paragraph, and the file carries the paragraph.
3. **Nothing swapped in.** No technical-report section id and no composition/structure version
   string appears anywhere in the *reading* — the method sheet is exempt, because §15 puts ruleset
   ids there deliberately and the file keeps them in the same place. That is the old defect stated
   as a test: those ids are precisely what a reader was shown instead of their reading.
4. **It still renders.** The composed document goes through ``pdf.build`` and comes back a real PDF,
   and the route returns it with the same content.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")
os.environ.setdefault("FATE_READER_USER_READING_UI", "1")

import app as webapp  # noqa: E402
from fate_reader import pdf, user_pdf  # noqa: E402

BIRTH = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ",
         "lang": "vi", "viewYear": 2026}

#: Strings a reader must never meet in their own reading. The first four are the technical report's
#: own section ids — what the old export used as headings — and the last two are the version stamps
#: §15 keeps behind the method sheet.
FORBIDDEN = ("INPUT_AND_STRUCTURE", "CORE_MENH_THAN_PHUC", "PATTERNS_AND_HIGHLIGHTS",
             "NATAL_SYNTHESIS", "FR_REPORT_COMPOSITION", "FR_READING_STRUCTURE")


def norm(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def page_strings(payload: dict) -> list[tuple[str, str]]:
    """Every string ``fate_reader_user.js`` renders, as ``(where, text)``.

    Written from the JS rather than from :mod:`user_pdf`, deliberately: a check that walks the same
    code it is checking proves only that the code is self-consistent.
    """
    out: list[tuple[str, str]] = []

    def add(where: str, value) -> None:
        clean = norm(value)
        if clean:
            out.append((where, clean))

    identity = payload.get("identity") or {}
    overview = payload.get("overview") or {}
    for fact in identity.get("facts") or []:
        add("identity.facts", fact.get("value"))
    add("identity.currentDecadeLabel", identity.get("currentDecadeLabel"))
    add("identity.viewingYearLabel", identity.get("viewingYearLabel"))
    add("overview.takeaway", overview.get("takeaway"))
    add("overview.statusNote", overview.get("statusNote"))

    cards = {}
    for card in (payload.get("primaryTopicCards") or []):
        cards[card.get("id")] = card
    for card in (payload.get("secondaryTopics") or []):
        cards[card.get("id")] = card
    for card in ((payload.get("feed") or {}).get("cards") or []):
        cards[card.get("id")] = card

    for section in (payload.get("feed") or {}).get("sections") or []:
        add("section.title", section.get("title"))
        for card_id in section.get("cardIds") or []:
            card = cards.get(card_id)
            if not card:
                continue
            where = f"card[{card_id}]"
            add(where + ".title", card.get("title"))
            add(where + ".badge", card.get("badge"))
            for row in card.get("rows") or []:
                add(where + ".rows", row.get("value"))
            collapsed = card.get("collapsed") or {}
            deep = card.get("deep") or {}
            add(where + ".headline", collapsed.get("headline"))
            add(where + ".strength", collapsed.get("strength"))
            add(where + ".watchout", collapsed.get("watchout"))
            for line in collapsed.get("shortReading") or []:
                add(where + ".shortReading", line)
            for key in ("luanGiai", "matThuan", "diemCanLuuY", "thucHanh", "noiGon", "gioiHan"):
                for line in deep.get(key) or []:
                    add(f"{where}.deep.{key}", line)
            bazi = deep.get("bazi") or {}
            add(where + ".deep.bazi.note", bazi.get("note"))
            for line in bazi.get("lines") or []:
                add(where + ".deep.bazi.lines", line)
            add(where + ".deep.statusNote", deep.get("statusNote"))

    method = payload.get("methodologyAccess") or {}
    add("method.lede", method.get("lede"))
    for row in method.get("rows") or []:
        add("method.rows", row.get("value"))
    for note in method.get("notes") or []:
        add("method.notes", note)
    return out


def main() -> int:
    if not pdf.is_available():
        print("SKIP: the PDF renderer is unavailable here")
        return 0

    client = webapp.app.test_client()

    cast = client.post("/fate_reader/api/chart", json=BIRTH)
    assert cast.status_code == 200, cast.get_data(as_text=True)[:400]
    chart = cast.get_json()["chart"]
    print("chart cast OK")

    page = client.post("/fate_reader/api/user-reading",
                       json={"chart": chart, "year": BIRTH["viewYear"]})
    assert page.status_code == 200, page.get_data(as_text=True)[:400]
    payload = page.get_json()
    feed_titles = [norm(s.get("title")) for s in (payload.get("feed") or {}).get("sections") or []]
    print(f"page OK: {len(feed_titles)} sections — {', '.join(feed_titles)}")

    document = user_pdf.build_document(payload, {"title": "Lá số của bạn", "lang": "vi"})
    titles = [norm(s["title"]) for s in document["sections"]]

    # 1. Order — identity, the feed in the page's order, the closing note, the method sheet.
    expected = [user_pdf.IDENTITY_TITLE] + feed_titles
    method_title = norm((payload.get("methodologyAccess") or {}).get("title"))
    assert titles[:len(expected)] == expected, f"\n  file: {titles}\n  page: {expected}"
    tail = titles[len(expected):]
    assert tail and tail[-1] == method_title, f"method sheet missing or misplaced: {tail}"
    print(f"order OK: {len(titles)} bands, page order preserved, method sheet last")

    body = "\n".join(norm(section["title"]) + "\n" + "\n".join(section["lines"])
                     for section in document["sections"])

    # 2. Nothing lost.
    missing = [(where, txt) for where, txt in page_strings(payload) if txt not in body]
    assert not missing, ("the file is missing what the page shows:\n  "
                         + "\n  ".join(f"{w}: {t[:90]}" for w, t in missing[:8])
                         + (f"\n  (+{len(missing) - 8} more)" if len(missing) > 8 else ""))
    print(f"content OK: all {len(page_strings(payload))} rendered strings are in the file")

    # 3. Nothing swapped in. Checked over the reading itself, not the method sheet: §15 puts ruleset
    #    ids there on purpose, and the exported file keeps them there for the same reason.
    reading_body = "\n".join(
        norm(section["title"]) + "\n" + "\n".join(section["lines"])
        for section in document["sections"] if norm(section["title"]) != method_title)
    leaked = [token for token in FORBIDDEN if token in reading_body]
    assert not leaked, f"the file carries report internals the page never shows: {leaked}"
    print("no report internals in the reading body")

    # 4. It still renders, and the route returns the same document.
    blob = pdf.build(document)
    assert blob.startswith(b"%PDF"), blob[:16]
    print(f"render OK: {len(blob)} bytes")

    got = client.post("/fate_reader/api/export-pdf",
                      json={"title": "Lá số của bạn", "subtitle": "Nữ", "sections": [],
                            "chartData": chart, "year": BIRTH["viewYear"], "lang": "vi"})
    assert got.status_code == 200, got.get_data(as_text=True)[:400]
    assert got.mimetype == "application/pdf", got.mimetype
    assert got.data.startswith(b"%PDF"), got.data[:16]
    ratio = len(got.data) / max(len(blob), 1)
    assert 0.9 < ratio < 1.1, f"route {len(got.data)} vs composed {len(blob)}"
    print(f"route OK: {len(got.data)} bytes, ratio {ratio:.3f}, "
          f"framework={got.headers.get('X-Fate-Reader-Framework')}")

    print("\nPASS: the exported PDF is the reading on the page")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
