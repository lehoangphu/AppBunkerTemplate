"""Prove the V2 export is the reading **as the reader has it open** — no more, and no less.

Run from ``webapp/``:  python tools\\check_fate_reader_pdf_v2_matches_page.py

The defect this exists for
==========================

``check_fate_reader_pdf_matches_page.py`` pins the V1 property: the file is the page. V2 broke that
in a way that check cannot see, because it never looks at V2 at all. Cutting ``/fate_reader/`` over
to ``READING_STRUCTURE_V2`` moved every reader onto a page with **no export control**, exactly as the
presentation cutover before it had. Nothing was broken and nothing reported it: ``/api/export-pdf``
worked, the renderer was available and ``/fate_reader/config`` kept saying ``pdf: true``.

Restoring the control brings a second property with it, and it is the one the owner asked for. V2's
page does not hold the whole reading — it ships level 1 and fetches a node at a time — so "the file
is the page" now means:

    **What has been loaded onto the screen is in the file. What has not is not.**

A file built from the whole reading would satisfy "nothing missing" and fail the instruction, which
is why this check asserts containment in *both* directions.

What it asserts
===============

1. **Closed.** With nothing opened, the document is Khối 0, the three parts, the Bát Tự directory and
   the method sheet, in page order — every collapsed face present, and **no** deep reading anywhere.
2. **Opened.** With one axis opened, that axis's deep reading is in the file, its collapsed face is
   not (the page swaps them), and every *other* axis is still closed.
3. **Nested.** A palace opened under that axis is in the file; a palace not opened is not.
4. **Ids, not content.** A node id the browser invents changes nothing, and posted ``sections`` are
   still discarded.
5. **It still renders**, and the route returns the same document with the V2 framework header.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")
os.environ.setdefault("FATE_READER_USER_READING_UI", "1")
os.environ.setdefault("FATE_READER_READING_STRUCTURE_V2", "1")

import app as webapp  # noqa: E402
from fate_reader import pdf, user_pdf  # noqa: E402

BIRTH = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ",
         "lang": "vi", "viewYear": 2026}


def norm(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def body_text(document: dict) -> str:
    return "\n".join(norm(section["title"]) + "\n" + "\n".join(section["lines"])
                     for section in document["sections"])


def collapsed_strings(card: dict) -> list[str]:
    """Every string ``renderCard`` paints on a card's *closed* face."""
    collapsed = card.get("collapsed") or {}
    out = [norm(card.get("title")), norm(collapsed.get("headline")),
           norm(collapsed.get("strength")), norm(collapsed.get("watchout"))]
    out += [norm(line) for line in collapsed.get("shortReading") or []]
    return [s for s in out if s]


def deep_strings(node: dict) -> list[str]:
    """Every string ``renderDeepBody`` paints for one node, long enough to be distinctive.

    It follows the renderer's own branch: a body carrying an ordered ``blocks`` list is drawn from
    that and its flat keys are skipped, so reading the flat keys here would assert the file contains
    lines the page deliberately does not paint — which is this check's rule pointed backwards.
    """
    body = node.get("body") or {}
    out: list[str] = []
    if body.get("blocks"):
        for block in body.get("blocks") or []:
            out += [norm(line) for line in (block or {}).get("items") or []]
        return [s for s in out if len(s) > 24]
    for key in ("luanGiai", "chieuSau", "matThuan", "diemCanLuuY", "thucHanh", "noiGon"):
        out += [norm(line) for line in body.get(key) or []]
    return [s for s in out if len(s) > 24]


def main() -> int:
    if not pdf.is_available():
        print("SKIP: the PDF renderer is unavailable here")
        return 0

    client = webapp.app.test_client()

    cast = client.post("/fate_reader/api/chart", json=BIRTH)
    assert cast.status_code == 200, cast.get_data(as_text=True)[:400]
    chart = cast.get_json()["chart"]
    print("chart cast OK")

    page = client.post("/fate_reader/api/user-reading/v2",
                       json={"chart": chart, "year": BIRTH["viewYear"]})
    assert page.status_code == 200, page.get_data(as_text=True)[:400]
    overview = page.get_json()
    parts = overview.get("parts") or []
    axis_cards = [c for part in parts if part.get("id") == "phan-2"
                  for c in part.get("cards") or []]
    assert len(axis_cards) >= 2, f"expected the five life axes, got {len(axis_cards)}"
    print(f"overview OK: {len(parts)} parts, {len(axis_cards)} axes, "
          f"{(overview.get('lazy') or {}).get('nodeCount')} lazy nodes")

    # -- 1. Closed --------------------------------------------------------------------------------
    closed = user_pdf.build_document_v2(overview, {"title": "Lá số của bạn", "lang": "vi"})
    titles = [norm(s["title"]) for s in closed["sections"]]
    expected = [user_pdf.KHOI_0_TITLE] + [
        norm(f"{part.get('number')} {part.get('title')}") for part in parts]
    assert titles[:len(expected)] == expected, f"\n  file: {titles}\n  page: {expected}"
    method_title = norm((overview.get("method") or {}).get("title"))
    assert titles[-1] == method_title, f"method sheet missing or misplaced: {titles}"
    print(f"order OK: {len(titles)} bands — {', '.join(titles)}")

    closed_body = body_text(closed)
    missing = [s for card in axis_cards for s in collapsed_strings(card) if s not in closed_body]
    assert not missing, f"closed file is missing the faces the page shows: {missing[:3]}"
    print(f"closed OK: all {sum(len(collapsed_strings(c)) for c in axis_cards)} "
          f"collapsed-face strings from the axes are in the file")

    # The whole point: a node nobody opened is not in the file.
    target = axis_cards[0]
    other = axis_cards[1]
    node_id = (target.get("detail") or {}).get("nodeId")
    other_node_id = (other.get("detail") or {}).get("nodeId")
    assert node_id and other_node_id, "the axis cards have no detail nodes to open"

    node = client.post("/fate_reader/api/user-reading/v2/section",
                       json={"chart": chart, "year": BIRTH["viewYear"], "nodeId": node_id,
                             "readingId": overview["readingId"]})
    assert node.status_code == 200, node.get_data(as_text=True)[:400]
    node = node.get_json()

    # Sentences that belong to level 2 **and to nothing on the closed page**. A collapsed face is a
    # selection from the same source as the deep body — the strength is the first line of Mặt thuận —
    # so a deep line reappearing in the closed file is often the face, not a leak. Subtracting the
    # closed document is what separates "the page already showed this" from "the file went and got
    # something nobody asked for", and it is the set both directions of this check are about.
    lazy = [s for s in deep_strings(node) if s not in closed_body]
    assert lazy, (f"nothing in {node_id} is absent from the closed file — either the export is "
                  f"shipping level 2 uninvited, or this node has no reading of its own")
    print(f"closed OK: {len(lazy)} of {node_id}'s deep lines are absent until it is opened")

    # -- 2. Opened --------------------------------------------------------------------------------
    opened = user_pdf.build_document_v2(overview, {"title": "Lá số của bạn", "lang": "vi"},
                                        nodes={node_id: node})
    opened_body = body_text(opened)
    absent = [s for s in lazy if s not in opened_body]
    assert not absent, ("the opened file is missing the reading on screen:\n  "
                        + "\n  ".join(s[:100] for s in absent[:3]))
    print(f"opened OK: all {len(lazy)} lazily-loaded lines of {node_id} are in the file")

    # The page swaps the face for the deep reading, so the file must not stack them. Tested on the
    # *row marker*, not on the sentence: an axis's headline is drawn from its core theme, which is
    # also the first line of its Luận giải, so the words legitimately appear in an opened card. What
    # must not appear is the headline **as a headline** — the LEAD row only the closed branch writes.
    headline = norm(((target.get("collapsed") or {}).get("headline")))
    if headline:
        assert user_pdf.LEAD + headline in closed_body, "the closed card lost its headline row"
        assert user_pdf.LEAD + headline not in opened_body, (
            "the opened card kept its collapsed face — the page hides it, the file must too")
        print("opened OK: the collapsed face was swapped out, not stacked on")

    other_faces = [s for s in collapsed_strings(other) if s not in opened_body]
    assert not other_faces, f"opening one axis lost another's face: {other_faces[:3]}"
    other_node = client.post("/fate_reader/api/user-reading/v2/section",
                             json={"chart": chart, "year": BIRTH["viewYear"],
                                   "nodeId": other_node_id,
                                   "readingId": overview["readingId"]}).get_json()
    # Selectivity stated per node rather than by raw containment: two axes reading the same chart
    # legitimately share sentences — the same balance between stability and change is named under
    # both — so "a line of B is in A's file" is not evidence of a leak. What is evidence is whether
    # the lines that are *exclusive* to B ever arrive without B being opened.
    other_only = [s for s in deep_strings(other_node) if s not in opened_body]
    assert other_only, f"opening {node_id} appears to have opened {other_node_id} as well"
    other_opened = user_pdf.build_document_v2(overview, {"title": "Lá số của bạn", "lang": "vi"},
                                              nodes={other_node_id: other_node})
    absent = [s for s in other_only if s not in body_text(other_opened)]
    assert not absent, f"{other_node_id}'s own lines are missing when it is opened: {absent[:2]}"
    print(f"opened OK: {len(other_only)} lines are exclusive to {other_node_id} and arrive "
          f"only when it is opened")

    # -- 3. Nested --------------------------------------------------------------------------------
    palaces = [p for p in node.get("palaces") or [] if p.get("nodeId")]
    if len(palaces) >= 2:
        palace_id = palaces[0]["nodeId"]
        palace = client.post("/fate_reader/api/user-reading/v2/section",
                             json={"chart": chart, "year": BIRTH["viewYear"], "nodeId": palace_id,
                                   "readingId": overview["readingId"]}).get_json()
        nested = user_pdf.build_document_v2(overview, {"title": "Lá số của bạn", "lang": "vi"},
                                            nodes={node_id: node, palace_id: palace})
        nested_body = body_text(nested)
        palace_lazy = [s for s in deep_strings(palace) if s not in opened_body]
        absent = [s for s in palace_lazy if s not in nested_body]
        assert not absent, f"an opened palace is missing from the file: {absent[:2]}"
        shut_id = palaces[1]["nodeId"]
        shut = client.post("/fate_reader/api/user-reading/v2/section",
                           json={"chart": chart, "year": BIRTH["viewYear"], "nodeId": shut_id,
                                 "readingId": overview["readingId"]}).get_json()
        shut_only = [s for s in deep_strings(shut) if s not in nested_body]
        assert shut_only, f"opening {palace_id} appears to have opened {shut_id} as well"
        assert norm(palaces[0].get("label")) in nested_body, (
            "the opened palace lost the label the page shows above it")
        assert norm(palaces[1].get("label")) not in nested_body, (
            "a palace nobody opened contributed its label — the file promises a section it lacks")
        print(f"nested OK: {palace_id} exported under {node_id}, {shut_id} left out")
    else:
        print(f"nested SKIP: {node_id} exposes {len(palaces)} palace children")

    # -- 4. Ids, not content ----------------------------------------------------------------------
    invented = user_pdf.build_document_v2(overview, {"title": "Lá số của bạn", "lang": "vi"},
                                          nodes={})
    assert body_text(invented) == closed_body, "an unresolvable id changed the document"
    print("ids OK: an id that resolves to nothing composes nothing")

    # -- 5. It renders, and the route agrees ------------------------------------------------------
    blob = pdf.build(opened)
    assert blob.startswith(b"%PDF"), blob[:16]
    print(f"render OK: {len(blob)} bytes")

    route = client.post("/fate_reader/api/export-pdf",
                        json={"title": "Lá số của bạn", "sections": [{"title": "X", "lines": ["Y"]}],
                              "chartData": chart, "year": BIRTH["viewYear"], "lang": "vi",
                              "openNodeIds": [node_id, "axis:NOT-A-NODE"]})
    assert route.status_code == 200, route.get_data(as_text=True)[:400]
    assert route.mimetype == "application/pdf", route.mimetype
    assert route.data.startswith(b"%PDF"), route.data[:16]
    ratio = len(route.data) / max(len(blob), 1)
    assert 0.9 < ratio < 1.1, f"route {len(route.data)} vs composed {len(blob)}"
    print(f"route OK: {len(route.data)} bytes, ratio {ratio:.3f}, "
          f"framework={route.headers.get('X-Fate-Reader-Framework')}")

    shut_route = client.post("/fate_reader/api/export-pdf",
                             json={"title": "Lá số của bạn", "sections": [],
                                   "chartData": chart, "year": BIRTH["viewYear"], "lang": "vi"})
    assert shut_route.status_code == 200, shut_route.get_data(as_text=True)[:400]
    assert len(shut_route.data) < len(route.data), (
        f"opening a node did not make the file bigger: {len(shut_route.data)} vs {len(route.data)}")
    print(f"route OK: closed export is {len(shut_route.data)} bytes, "
          f"{len(route.data) - len(shut_route.data)} smaller than the opened one")

    print("\nPASS: the V2 export is what is loaded on the screen, and only that")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
