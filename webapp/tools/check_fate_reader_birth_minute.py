"""Fate Reader — the birth time must be enterable to the minute, and the minute must survive.

The intake form asked for an hour and nothing else, so a reader born at 10:30 could only tell the
app "10". The half hour was not rounded or warned about, it was simply never asked for: the reading
then printed the birth time back as ``Giờ Tỵ`` and the reader had no way to tell whether the app had
understood them. This guard is the repair, and it checks the two halves that can rot independently:

* **the control exists on every layout ``/fate_reader/`` can serve** — the same trap
  ``check_fate_reader_user_profiles.py`` documents at length, where a new presentation silently
  drops a control that nothing server-side depends on, so every other test still passes;
* **the value survives the server** — accepted, validated, defaulted, and echoed back.

And one invariant that is the reason this change is safe to make at all: **a minute cannot change
the cast chart.** The giờ is a two-hour branch whose boundaries fall on whole hours, so no minute
inside an hour can move it. The check compares two casts that differ only by minute and requires
them to be byte-identical — if that ever stops holding, the minute has quietly become an astrology
input, and every cached reading and provenance stamp keyed on the chart is wrong rather than merely
stale.

Run it (no database, no credentials, no browser)::

    python webapp\\tools\\check_fate_reader_birth_minute.py

Every check prints ``PASS``/``FAIL`` with a number; the process exits non-zero on any failure.
"""

from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)

# The reading is Vietnamese, so is every label this prints. A Windows console defaults to cp1252
# and would turn a passing check into a UnicodeEncodeError traceback.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import app as webapp  # noqa: E402
from fate_reader import authority  # noqa: E402

STYLES = os.path.join(WEBAPP, "fate_reader", "static", "css", "fate_reader_user.css")

BIRTH = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ", "viewYear": 2026}

#: Every presentation the route can serve, and the client that drives it. Named the same way as in
#: ``check_fate_reader_user_profiles.py``, and for the same reason: a guard that names one layout
#: stops guarding the moment a second one is introduced.
LAYOUTS = (
    {
        "label": "READING_STRUCTURE_V2",
        "env": {
            authority.READING_STRUCTURE_V2_FLAG: "1",
            authority.USER_READING_UI_FLAG: "0",
        },
        "js": "fate_reader_v2.js",
    },
    {
        "label": "USER_READING_MODE",
        "env": {
            authority.READING_STRUCTURE_V2_FLAG: "0",
            authority.USER_READING_UI_FLAG: "1",
        },
        "js": "fate_reader_user.js",
    },
)

_counter = 0
_failures = 0


def check(name: str, ok, detail: str = "") -> bool:
    global _counter, _failures
    _counter += 1
    if not ok:
        _failures += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {_counter:02d} {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def check_layout(client, layout: dict, css: str) -> None:
    label = layout["label"]
    for flag, value in layout["env"].items():
        os.environ[flag] = value

    served = client.get("/fate_reader/")
    page = served.get_data(as_text=True)
    check(f"[{label}] the page is served", served.status_code == 200, str(served.status_code))
    check(f"[{label}] the page served is this layout's", layout["js"] in page, layout["js"])

    check(f"[{label}] the form offers a minute control", 'id="fru-minute"' in page)

    # Every minute, not a 5-minute grid: a birth certificate says 10:37 as readily as 10:30, and a
    # control that cannot express it is the same loss of information in a smaller size.
    options = set(re.findall(r'<option value="(\d{1,2})"', page))
    check(f"[{label}] every minute 0–59 can be chosen",
          options >= {str(m) for m in range(60)}, f"{len(options)} options")

    check(f"[{label}] the minute belongs to the Giờ sinh field",
          'aria-labelledby="fru-time-label"' in page and 'id="fru-time-label"' in page,
          "grouped so a screen reader reads one field, not two orphan controls")

    # The hour input keeps its id. Every Playwright guard in webapp/tools fills #fru-hour, and so
    # does every reader's muscle memory.
    check(f"[{label}] the hour input is unchanged", 'id="fru-hour"' in page)

    js = read(os.path.join(WEBAPP, "fate_reader", "static", "js", layout["js"]))
    check(f"[{label}] the client reads the minute", 'fru-minute' in js)
    check(f"[{label}] the client posts the minute", re.search(r"minute:\s*Number", js) is not None)
    check(f"[{label}] the client prints the entered time back",
          "clockLabel" in js and "hourText" in js,
          "a reading that shows only the branch cannot be checked against a birth certificate")

    check(f"[{label}] the birth time is styled as one field", ".fru-time {" in css)
    check(f"[{label}] the row carrying it is two fields wide, not three",
          ".fru-form-row-time {" in css and "fru-form-row fru-form-row-time" in page,
          "measured: at a third of a 390px row the minute renders with no digits visible")


def main() -> int:
    css = read(STYLES)
    client = webapp.app.test_client()

    for layout in LAYOUTS:
        check_layout(client, layout, css)

    # --- the server ------------------------------------------------------------------------------
    def cast(**overrides):
        body = dict(BIRTH)
        body.update(overrides)
        return client.post("/fate_reader/api/chart", json=body)

    with_minute = cast(minute=30)
    check("a posted minute is accepted", with_minute.status_code == 200,
          str(with_minute.status_code))
    echoed = with_minute.get_json() or {}
    check("the minute is echoed back with the birth data",
          (echoed.get("birth") or {}).get("minute") == 30,
          json.dumps(echoed.get("birth"), ensure_ascii=False))

    # Back-compat is not optional: the legacy intake, a cached page still running yesterday's script
    # and every profile saved before today all post no minute at all.
    without = cast()
    check("a request with no minute still casts", without.status_code == 200,
          str(without.status_code))
    check("a missing minute defaults to 0",
          ((without.get_json() or {}).get("birth") or {}).get("minute") == 0)

    blank = cast(minute="")
    check("an empty minute defaults to 0",
          blank.status_code == 200
          and ((blank.get_json() or {}).get("birth") or {}).get("minute") == 0,
          str(blank.status_code))

    for bad in (60, -1):
        rejected = cast(minute=bad)
        check(f"minute {bad} is rejected", rejected.status_code == 400, str(rejected.status_code))
        check(f"minute {bad} is rejected in the reader's words",
              "phút" in ((rejected.get_json() or {}).get("message") or "").lower(),
              (rejected.get_json() or {}).get("message", ""))

    nonsense = cast(minute="ba mươi")
    check("a non-numeric minute is a 400, never a 500", nonsense.status_code == 400,
          str(nonsense.status_code))

    # --- the invariant ---------------------------------------------------------------------------
    at_00 = cast(minute=0).get_json() or {}
    at_45 = cast(minute=45).get_json() or {}
    same = json.dumps(at_00.get("chart"), sort_keys=True, ensure_ascii=False) == \
        json.dumps(at_45.get("chart"), sort_keys=True, ensure_ascii=False)
    check("the minute does not change the cast chart", same,
          "a giờ boundary falls on a whole hour, so it cannot — if this fails, every cached "
          "reading and provenance stamp keyed on the chart is now wrong, not merely stale")

    print()
    print(f"{_counter - _failures}/{_counter} checks passed")
    return 1 if _failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
