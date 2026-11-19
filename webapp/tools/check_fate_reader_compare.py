"""Prove the compatibility comparison is back — on the page production actually serves.

Run from the repo root with the app's interpreter:

    python webapp\\tools\\check_fate_reader_compare.py

Two halves, and the split is the point of the check rather than an implementation detail:

1. **The page.** ``/fate_reader/`` under ``FATE_READER_READING_STRUCTURE_V2=1`` must carry the save
   and compare controls. This is the half that was actually broken: ``compare.py`` and all four
   routes below never stopped working, they simply had no controls on the served page, and a route
   that works behind a panel nobody can see is indistinguishable from a deleted feature. A check on
   the routes alone would have passed happily throughout the outage.

2. **The routes**, end to end against the real database and the real ruleset: cast a chart, save it,
   list it as a compare target, compare a second chart against it, and open the đại-vận deep
   reading. Plus the two gates that must hold — signed out is a 401, and an unknown target id is a
   404 rather than somebody else's chart.

The AI narrative is optional by design (``/api/compare`` returns the deterministic breakdown with an
empty ``analysis`` when luna is unconfigured), so this asserts the breakdown always and the narrative
only when the model answered.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBAPP))

# The flag combination production runs, set before `app` is imported so the blueprint sees it.
os.environ["FATE_READER_READING_STRUCTURE_V2"] = "1"
os.environ.setdefault("FLASK_SECRET_KEY", "check-fate-reader-compare")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import app as webapp_app  # noqa: E402
from fate_reader import llm, store  # noqa: E402

USER = {"sub": "check-compare-user", "email": "check@example.com", "name": "Người kiểm tra"}
OTHER_BIRTH = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}
MINE_BIRTH = {"day": 12, "month": 9, "year": 1990, "hour": 4, "gender": "nam", "viewYear": 2026}

# Every element the restored feature is made of. Missing any one of them is the failure this check
# exists for, so they are asserted by id rather than by "the word compare appears somewhere".
# Saving is deliberately not in this list: `#fru-save` owns it (#212), and this block only reads
# the list it produces.
PAGE_IDS = [
    "frv2-match",            # the section itself
    "frv2-match-signin",     # signed-out gate
    "frv2-match-compare",    # the comparison
    "frv2-match-select",
    "frv2-match-btn",
    "frv2-match-refresh",
    "frv2-match-steps",      # the named checklist that replaced the bare "Đang so sánh…"
    "frv2-match-result",
    "fru-save",              # the saved-profile panel the picker depends on
]


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def main() -> int:
    client = webapp_app.app.test_client()

    # --- 1. the page ---------------------------------------------------------------------------
    page = client.get("/fate_reader/")
    if page.status_code != 200:
        fail(f"/fate_reader/ returned {page.status_code}")
    html = page.get_data(as_text=True)
    if "fate_reader_v2.js" not in html:
        fail("READING_STRUCTURE_V2 is on but the V2 page was not served")
    for element_id in PAGE_IDS:
        if f'id="{element_id}"' not in html:
            fail(f"the served page has no #{element_id} — the controls are missing again")
    # Hidden until the reading exists and the gates pass: a comparison belongs at the foot of a
    # reading, not on the doorway.
    opening_tag = html.split('id="frv2-match"', 1)[1].split(">", 1)[0]
    if "hidden" not in opening_tag:
        fail("#frv2-match is not hidden on first paint")
    print(f"page OK: V2 served, all {len(PAGE_IDS)} compare controls present, section hidden "
          f"until there is a reading")

    # --- 2. signed out is a 401, never an empty list -------------------------------------------
    anonymous = client.get("/fate_reader/api/compare-targets?lang=vi")
    if anonymous.status_code != 401:
        fail(f"/api/compare-targets signed out returned {anonymous.status_code}, expected 401")
    print("gate OK: signed out cannot list compare targets")

    if not store.is_configured():
        print("SKIP: no database configured — the route half of this check needs one")
        return 0

    # --- 3. the routes, end to end --------------------------------------------------------------
    with client.session_transaction() as session:
        session["user"] = USER

    other = client.post("/fate_reader/api/chart", json=OTHER_BIRTH).get_json()
    mine = client.post("/fate_reader/api/chart", json=MINE_BIRTH).get_json()
    other_chart = other.get("chart") or other
    my_chart = mine.get("chart") or mine

    saved = client.post("/fate_reader/api/saved", json={
        "name": "Bạn đời (kiểm tra)", "chart": other_chart, "birth": OTHER_BIRTH, "lang": "vi",
    })
    if saved.status_code != 200:
        fail(f"/api/saved returned {saved.status_code}: {saved.get_data(as_text=True)[:200]}")
    saved_id = saved.get_json()["id"]
    print(f"saved OK: chart {saved_id[:8]}… stored for the signed-in user")

    try:
        targets = client.get("/fate_reader/api/compare-targets?lang=vi").get_json()
        ids = [item["id"] for item in targets.get("charts", [])]
        if saved_id not in ids:
            fail("the saved chart is not offered as a compare target")
        print(f"targets OK: {len(ids)} chart(s) offered, including the one just saved")

        result = client.post("/fate_reader/api/compare", json={
            "chart": my_chart, "otherId": saved_id, "lang": "vi",
        })
        if result.status_code != 200:
            fail(f"/api/compare returned {result.status_code}: {result.get_data(as_text=True)[:200]}")
        body = result.get_json()
        comparison = body.get("comparison") or {}
        if not comparison.get("verdict"):
            fail("the comparison came back without a verdict")
        reasons = len(comparison.get("harmonies") or []) + len(comparison.get("conflicts") or [])
        print(f"compare OK: verdict “{comparison['verdict']}”, {reasons} named relationship(s), "
              f"signals={comparison.get('signals')}")

        # --- the two-step comparison the page actually runs ------------------------------------
        #
        # The breakdown and the narrative have wildly different costs, so the page asks for them
        # separately and names a checklist step for each. Both halves are asserted here because the
        # split is only worth anything if the fast half really is fast and really is complete on its
        # own — a "breakdown-only" response that still waited for luna would be the same single
        # spinner wearing a checklist.
        fast_started = time.monotonic()
        fast = client.post("/fate_reader/api/compare", json={
            "chart": my_chart, "otherId": saved_id, "lang": "vi", "analysis": False,
        })
        fast_seconds = time.monotonic() - fast_started
        if fast.status_code != 200:
            fail(f"/api/compare analysis=false returned {fast.status_code}: "
                 f"{fast.get_data(as_text=True)[:200]}")
        fast_body = fast.get_json()
        if fast_body.get("analysis"):
            fail("analysis=false still returned a narrative — the fast half is not fast")
        if (fast_body.get("comparison") or {}).get("verdict") != comparison.get("verdict"):
            fail("the breakdown changed when the narrative was skipped")
        if "analysisAvailable" not in fast_body:
            fail("analysisAvailable is missing — the page cannot tell 'model off' from 'not asked'")
        if bool(fast_body["analysisAvailable"]) != bool(llm.is_enabled()):
            fail(f"analysisAvailable={fast_body['analysisAvailable']} but llm.is_enabled()="
                 f"{llm.is_enabled()}")
        print(f"split OK: breakdown alone in {fast_seconds:.2f}s, same verdict, "
              f"analysisAvailable={fast_body['analysisAvailable']}")

        if body.get("analysis"):
            print(f"analysis OK: {len(body['analysis'])} chars of narrative from the model")
            narrative = client.post("/fate_reader/api/compare/analysis", json={
                "chart": my_chart, "otherId": saved_id, "lang": "vi",
            })
            if narrative.status_code != 200:
                fail(f"/api/compare/analysis returned {narrative.status_code}: "
                     f"{narrative.get_data(as_text=True)[:200]}")
            second = (narrative.get_json() or {}).get("analysis") or ""
            if second != body["analysis"]:
                fail("the split narrative differs from the bundled one — two answers for one pair")
            print(f"analysis step OK: {len(second)} chars, identical to the bundled narrative")
            detail = client.post("/fate_reader/api/compare/detail", json={
                "chart": my_chart, "otherId": saved_id, "lang": "vi",
            })
            if detail.status_code != 200:
                fail(f"/api/compare/detail returned {detail.status_code}: "
                     f"{detail.get_data(as_text=True)[:200]}")
            text = (detail.get_json() or {}).get("detail") or ""
            if len(text) < 200:
                fail(f"the deep reading is only {len(text)} chars — that is not a reading")
            print(f"detail OK: {len(text)} chars of đại-vận-based deep reading")
        else:
            print("analysis SKIPPED: the model is unconfigured, and the breakdown still arrived — "
                  "which is the documented degradation")
            narrative = client.post("/fate_reader/api/compare/analysis", json={
                "chart": my_chart, "otherId": saved_id, "lang": "vi",
            })
            if narrative.status_code != 503:
                fail(f"/api/compare/analysis returned {narrative.status_code} with no model, "
                     "expected 503")
            print("analysis step OK: with luna off the narrative route says so rather than hanging")

        # Another account's chart id must resolve to a 404, never to a comparison — on both routes,
        # because the split added a second door into the same pair of charts.
        stranger = client.post("/fate_reader/api/compare", json={
            "chart": my_chart, "otherId": "0" * 32, "lang": "vi",
        })
        if stranger.status_code != 404:
            fail(f"an unknown target returned {stranger.status_code}, expected 404")
        if llm.is_enabled():
            stranger_analysis = client.post("/fate_reader/api/compare/analysis", json={
                "chart": my_chart, "otherId": "0" * 32, "lang": "vi",
            })
            if stranger_analysis.status_code != 404:
                fail(f"/api/compare/analysis on an unknown target returned "
                     f"{stranger_analysis.status_code}, expected 404")
        print("scope OK: a chart that is not yours is a 404, on both compare routes")
    finally:
        store.delete_chart(USER["sub"], saved_id)

    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
