"""The reader's cache key must cover everything a cached reading is bound to.

Run: ``python webapp\\tools\\check_fate_reader_cache_key.py``

**The failure this exists to prevent, in one paragraph.** A V2 reading is stored in the reader's
browser under a key built from ``reading_v2.LOGIC_VERSION`` — a digest of module source — and the
stored overview carries a ``readingId``, which is ``snapshot.semantic_snapshot_id``. Every deep
reading ("Xem luận giải chi tiết") sends that id back, and ``/api/user-reading/v2/section`` refuses
it with ``409 stale_reading`` if it does not match the reading the server now builds. That check is
correct and load-bearing. What was wrong is that the digest was taken over the modules that decide
what a reading *says* and **not** over the modules that decide the id it is *bound to* — so a deploy
touching ``tuvi.py`` or ``aux_stars.py`` moved every affected reader's ``readingId`` while leaving
their cache key exactly where it was. Their browser went on serving the old overview, and every
detail on it was refused. It is invisible until the reader taps, and it was permanent: a ``409``
offers no retry, and the advice it gave — recast the chart — re-read the very entry that was causing
it, because the store is keyed on birth data.

Measured on the deploy that shipped it (``ece8c3b1``): ``LOGIC_VERSION`` unchanged,
``semantic_snapshot_id`` moved on 2 of 60 sweep charts.

So this checks three things, none of which a reader could ever have reported as anything other than
"the detail view is broken":

1. **Nothing is unclassified.** Every module reachable from the reading build is in
   ``LOGIC_MODULES``, ``SNAPSHOT_MODULES`` or the explicit ``NON_SEMANTIC_MODULES``. A new module
   fails this until somebody decides which it is — that decision is the whole point, and it is what
   silently did not happen before.
2. **Every hashed module exists.** A renamed file would otherwise be folded in as ``<unreadable>``
   and stay that way, quietly freezing part of the key.
3. **The key really moves.** For each covered module, perturbing its bytes changes
   ``LOGIC_VERSION`` — the property the two lists exist to deliver, tested rather than assumed.
4. **The reported symptom, end to end.** Cast a chart, take the overview as the browser stores it,
   and ask for its deep readings with the ``readingId`` it published. That is the exact call that
   was answering ``409``, and an id from another snapshot is still refused, so the guarantee the
   ``409`` exists for is checked at the same time as the bug it caused.
"""
from __future__ import annotations

import ast
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEBAPP = os.path.dirname(HERE)
sys.path.insert(0, WEBAPP)
os.environ.setdefault("FATE_READER_NEW_FRAMEWORK", "1")

from fate_reader import reading_v2 as rv  # noqa: E402

PKG = os.path.join(WEBAPP, "fate_reader")

#: Where a reading is built from. The closure of these is what must be classified.
SEEDS = (
    "reading_v2", "user_reading", "snapshot", "tuvi", "canon",
    "bazi", "bazi_states", "aux_stars", "aux_star_positional",
)

_failures: list[str] = []
_n = 0


def check(number: int, label: str, ok: bool, detail: str = "") -> None:
    global _n
    _n += 1
    mark = "PASS" if ok else "FAIL"
    print(f"  {mark} {number:>2}. {label}" + (f" — {detail}" if detail else ""))
    if not ok:
        _failures.append(f"{number}. {label}" + (f" — {detail}" if detail else ""))


def module_names() -> set[str]:
    return {f[:-3] for f in os.listdir(PKG) if f.endswith(".py") and f != "__init__.py"}


def imports_of(mod: str, names: set[str]) -> set[str]:
    out: set[str] = set()
    try:
        with open(os.path.join(PKG, mod + ".py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
    except OSError:
        return out
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                base = alias.name.split(".")[-1]
                if base in names:
                    out.add(base)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                base = node.module.split(".")[-1]
                if base in names:
                    out.add(base)
            for alias in node.names:
                if alias.name in names:
                    out.add(alias.name)
    return out


def closure() -> set[str]:
    names = module_names()
    seen: set[str] = set()
    stack = [s for s in SEEDS if s in names]
    while stack:
        mod = stack.pop()
        if mod in seen:
            continue
        seen.add(mod)
        stack.extend(imports_of(mod, names) - seen)
    return seen


def digest(files: dict[str, bytes]) -> str:
    out = hashlib.sha256()
    for name in rv.CACHE_KEY_MODULES:
        out.update(name.encode("utf-8"))
        out.update(files.get(name, b"<unreadable>"))
    return out.hexdigest()[:12]


def read_all() -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for name in rv.CACHE_KEY_MODULES:
        try:
            with open(os.path.join(PKG, name), "rb") as handle:
                files[name] = handle.read()
        except OSError:
            files[name] = b"<unreadable>"
    return files


def main() -> int:
    print("fate_reader — reading cache key covers what a cached reading is bound to\n")

    covered = set(rv.CACHE_KEY_MODULES)
    excluded = set(rv.NON_SEMANTIC_MODULES)
    reachable = {m + ".py" for m in closure()}

    # -- 1. every reachable module is classified ---------------------------------------------------
    unclassified = sorted(reachable - covered - excluded)
    check(1, "every module the reading build reaches is classified",
          not unclassified,
          ", ".join(unclassified) or f"{len(reachable)} modules reachable")

    # -- 2. the two lists do not overlap, and nothing is both hashed and excluded -------------------
    both = sorted(covered & excluded)
    check(2, "no module is both hashed and declared non-semantic", not both, ", ".join(both))
    overlap = sorted(set(rv.LOGIC_MODULES) & set(rv.SNAPSHOT_MODULES))
    check(3, "LOGIC_MODULES and SNAPSHOT_MODULES are disjoint", not overlap, ", ".join(overlap))

    # -- 3. every hashed module exists ---------------------------------------------------------------
    missing = sorted(n for n in rv.CACHE_KEY_MODULES
                     if not os.path.exists(os.path.join(PKG, n)))
    check(4, "every hashed module exists on disk", not missing, ", ".join(missing))
    dead = sorted(n for n in rv.NON_SEMANTIC_MODULES
                  if not os.path.exists(os.path.join(PKG, n)))
    check(5, "every excluded module exists on disk", not dead, ", ".join(dead))

    # -- 4. the snapshot's own inputs are hashed -----------------------------------------------------
    # The specific omission that caused the outage, pinned by name rather than by the closure alone,
    # so that a refactor which happens to hide one of these behind an indirection still fails here.
    must_hash = ("snapshot.py", "tuvi.py", "aux_stars.py", "aux_star_positional.py", "canon.py",
                 "foundation.py", "palace_state.py", "palace_context.py", "patterns.py",
                 "pattern_engine_v2.py", "qualification.py", "periods.py", "bazi.py")
    absent = [n for n in must_hash if n not in covered]
    check(6, "every module that decides semantic_snapshot_id is hashed", not absent,
          ", ".join(absent) or f"{len(covered)} modules hashed")

    # -- 5. the key actually moves -------------------------------------------------------------------
    base_files = read_all()
    base = digest(base_files)
    check(7, "the computed key matches reading_v2.LOGIC_VERSION",
          base == rv.LOGIC_VERSION, f"{base} vs {rv.LOGIC_VERSION}")

    frozen = []
    for name in rv.CACHE_KEY_MODULES:
        perturbed = dict(base_files)
        perturbed[name] = base_files[name] + b"\n# cache-key probe\n"
        if digest(perturbed) == base:
            frozen.append(name)
    check(8, "changing any hashed module changes the key", not frozen,
          ", ".join(frozen) or f"{len(rv.CACHE_KEY_MODULES)} modules probed")

    # -- 6. the symptom itself, end to end -----------------------------------------------------------
    # Everything above is about the key. This is the thing the reader reported: cast a chart, take
    # the overview exactly as the browser stores it, then ask for a deep reading with the id it
    # carries. A 409 here is "Bản đọc đã thay đổi" on the page, and the payload's own logicVersion is
    # what the browser files it under — so if that does not equal the key we just verified, a stored
    # reading can outlive the id it is bound to all over again.
    from app import app  # noqa: PLC0415 — importing Flask is only worth it if we get this far

    client = app.test_client()
    response = client.post("/fate_reader/api/chart",
                           json={"day": 4, "month": 11, "year": 1961, "hour": 21,
                                 "gender": "male", "viewYear": 2026})
    check(9, "a chart casts", response.status_code == 200, str(response.status_code))
    if response.status_code != 200:
        return finish()
    chart = response.get_json()["chart"]

    response = client.post("/fate_reader/api/user-reading/v2", json={"chart": chart, "year": 2026})
    check(10, "the overview builds", response.status_code == 200, str(response.status_code))
    if response.status_code != 200:
        return finish()
    overview = response.get_json()
    check(11, "the overview is filed under the key this check verified",
          overview.get("logicVersion") == rv.LOGIC_VERSION,
          f"{overview.get('logicVersion')} vs {rv.LOGIC_VERSION}")

    reading_id = overview.get("readingId")
    node_ids = [n for n in (overview.get("lazy") or {}).get("nodeIds") or []
                if n.startswith(("axis:", "palace:", "period:", "bazi:"))][:6]
    check(12, "the overview publishes a readingId and lazy nodes",
          bool(reading_id) and bool(node_ids), f"{reading_id} · {len(node_ids)} nodes")

    stale = []
    for node_id in node_ids:
        section = client.post("/fate_reader/api/user-reading/v2/section",
                              json={"chart": chart, "year": 2026, "nodeId": node_id,
                                    "readingId": reading_id})
        if section.status_code != 200:
            stale.append(f"{node_id}:{section.status_code}")
    check(13, "every deep reading is served against the id the overview published",
          not stale, ", ".join(stale) or f"{len(node_ids)} nodes")

    # And the guarantee the 409 exists for still holds — an id from another reading is refused.
    refused = client.post("/fate_reader/api/user-reading/v2/section",
                          json={"chart": chart, "year": 2026, "nodeId": node_ids[0],
                                "readingId": "0000000000000000"})
    check(14, "a detail from a different snapshot is still refused",
          refused.status_code == 409, str(refused.status_code))

    return finish()


def finish() -> int:
    print()
    if _failures:
        print(f"FAILED {len(_failures)}/{_n}")
        for line in _failures:
            print("  - " + line)
        return 1
    print(f"PASSED {_n}/{_n} — cache key covers {len(rv.CACHE_KEY_MODULES)} modules "
          f"({len(rv.LOGIC_MODULES)} logic + {len(rv.SNAPSHOT_MODULES)} snapshot); "
          f"LOGIC_VERSION={rv.LOGIC_VERSION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
