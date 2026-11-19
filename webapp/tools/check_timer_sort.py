"""Timer's Explore ordering: Latest by default, Popular counted from loads.

**Dev-only**, and it needs a **real database** — it writes chains and load rows and deletes them
again, so run it against the local PostgreSQL, never against production data. It drives the Flask
test client rather than a live server, so there is nothing to start first::

    cd webapp
    python tools\\check_timer_sort.py

Six claims are made about this feature, and each one fails silently if it stops being true — a
wrong order still renders a perfectly good grid of cards:

1. **Latest is the default, and an unknown sort falls back to it** rather than erroring. The answer
   always echoes the sort it used, which is what stops a control claiming one order while the list
   under it is in another.
2. **Popular really is ordered by load count**, most-loaded first, and ties break on ``updated_at``
   so a system where nothing has been loaded yet still has a meaningful order.
3. **Ordering happens in SQL, before the 200-chain cap.** Asserted by ordering a chain that is
   oldest by a mile to the top on loads alone.
4. **A load is counted through the endpoint**, and an unknown chain is a ``404`` rather than a
   silently-counted phantom.
5. **Overwriting a chain keeps its loads** (it is the same chain being edited), while **deleting it
   removes its load rows** (there is no foreign key to cascade for us, and an orphaned count would
   resurrect itself if an id were ever reused).
6. **The count is exposed on Yours too**, not only on Explore, so an owner can see whether anybody
   picked their chain up.
"""

import os
import sys

sys.path.insert(0, __file__.rsplit("tools", 1)[0])

from dotenv import load_dotenv  # noqa: E402

load_dotenv(__file__.rsplit("webapp", 1)[0] + ".env")

import db  # noqa: E402
from sqlalchemy import delete, select, func  # noqa: E402

from timer import schema, store  # noqa: E402

FAILURES: list[str] = []

# A prefix nothing else uses, so a failed run leaves rows that are obvious and easy to sweep.
MARK = "zz-check-timer-sort"


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {label}{(' — ' + detail) if detail else ''}")
    if not ok:
        FAILURES.append(label)


def sweep() -> None:
    """Remove anything this check wrote, including from an earlier failed run."""
    with db.get_engine().begin() as connection:
        ids = [
            row.chain_id
            for row in connection.execute(
                select(schema.chains.c.chain_id).where(schema.chains.c.purpose == MARK)
            )
        ]
        if ids:
            connection.execute(delete(schema.chain_loads).where(schema.chain_loads.c.chain_id.in_(ids)))
            connection.execute(delete(schema.chains).where(schema.chains.c.chain_id.in_(ids)))
    return None


def main() -> int:
    if not db.is_configured():
        print("No DATABASE_URL configured — this check needs a real database.")
        return 2

    os.chdir(__file__.rsplit("tools", 1)[0])
    import app as application  # noqa: PLC0415 — needs sys.path and .env set first.

    client = application.app.test_client()
    schema.ensure_schema()
    sweep()

    # Three chains, saved oldest first, so "latest" and "popular" cannot accidentally agree.
    made = [
        store.save_chain(f"{name}@example.com", f"{MARK}-{name}", MARK,
                         [{"label": "a", "seconds": 60}], "")
        for name in ("alpha", "beta", "gamma")
    ]
    ours = {chain["id"] for chain in made}
    order = lambda body: [c["id"] for c in body["chains"] if c["id"] in ours]  # noqa: E731

    try:
        # 1. Default and fallback --------------------------------------------------------------
        for query, expected in (("", "latest"), ("?sort=nonsense", "latest"),
                                ("?sort=LATEST", "latest"), ("?sort=popular", "popular")):
            body = client.get("/timer/api/chains/explore" + query).get_json()
            check(f"sort echo for {query or '(no query)'}", body.get("sort") == expected,
                  f"got {body.get('sort')!r}")
        latest = order(client.get("/timer/api/chains/explore").get_json())
        check("latest is newest-updated first",
              latest == [made[2]["id"], made[1]["id"], made[0]["id"]], str(latest))

        # 2/3/4. Loads decide Popular ----------------------------------------------------------
        for _ in range(2):
            reply = client.post(f"/timer/api/chains/{made[0]['id']}/load")
            check("load counted", reply.status_code == 200 and reply.get_json().get("counted") is True,
                  f"HTTP {reply.status_code} {reply.get_json()}")
        client.post(f"/timer/api/chains/{made[1]['id']}/load")

        unknown = client.post("/timer/api/chains/nope-not-a-chain/load")
        check("unknown chain is 404", unknown.status_code == 404, f"HTTP {unknown.status_code}")

        body = client.get("/timer/api/chains/explore?sort=popular").get_json()
        popular = order(body)
        check("popular is most-loaded first, oldest chain lifted to the top",
              popular == [made[0]["id"], made[1]["id"], made[2]["id"]], str(popular))
        counts = {c["id"]: c["loads"] for c in body["chains"] if c["id"] in ours}
        check("counts are reported per chain",
              [counts[m["id"]] for m in made] == [2, 1, 0], str([counts[m["id"]] for m in made]))
        check("a chain nobody loaded still appears", made[2]["id"] in popular)

        # 6. Yours carries the count too -------------------------------------------------------
        mine = store.list_chains("alpha@example.com")
        row = next((c for c in mine if c["id"] == made[0]["id"]), None)
        check("Yours reports loads", bool(row) and row["loads"] == 2,
              str(row and row["loads"]))

        # 5. Overwrite keeps them, delete clears them ------------------------------------------
        again = store.save_chain("alpha@example.com", f"{MARK}-alpha", MARK,
                                 [{"label": "a", "seconds": 90}], "")
        check("overwriting a chain keeps its loads", again["loads"] == 2, str(again["loads"]))

        store.delete_chain("alpha@example.com", made[0]["id"])
        with db.get_engine().connect() as connection:
            left = connection.execute(
                select(func.count()).select_from(schema.chain_loads)
                .where(schema.chain_loads.c.chain_id == made[0]["id"])
            ).scalar_one()
        check("deleting a chain clears its load rows", left == 0, f"{left} left")
    finally:
        sweep()

    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILED: " + ", ".join(FAILURES))
        return 1
    print("All Explore sorting checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
