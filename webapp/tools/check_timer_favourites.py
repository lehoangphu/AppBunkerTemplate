"""Timer — prove favourites belong to the reader, not to the chain.

**Dev-only**, like the other ``check_timer_*`` scripts: it needs a database, which the app itself
treats as optional.

    python webapp\\tools\\check_timer_favourites.py

A star looks like a boolean on a card, and that is exactly the misreading this file exists to
prevent. It is a boolean **per reader**: two people looking at the same chain must see different
stars, and the query that draws Explore has to answer for whoever is asking. Five things can be
quietly wrong here, and none of them shows on a page that looks completely normal:

* **``starred`` leaking across readers** — the join not being scoped to the viewer, so one person's
  star fills everybody's. It is the failure that looks most like the feature working.
* **A signed-out visitor breaking Explore.** There is no viewer to join on, so the column has to be
  produced without a join at all; a query whose *shape* depends on who is asking is how a signed-out
  visit gets a 500 on the busiest list in the app.
* **Your own chain appearing twice in Yours** — once as yours, once as a favourite — which is the
  one screen where both lists are shown together.
* **A double tap storing two stars.** The pair is the primary key precisely so this cannot happen;
  this proves the key is doing that job rather than the code hoping it is.
* **Stars outliving the chain they point at.** A deleted chain must take everybody's stars with it,
  or someone's favourites carry a card whose Load 404s — and if the id were ever reused, it would
  hand them a stranger's chain under the name they starred.

It writes two chains under throwaway addresses and removes them at both ends, so it is safe to run
repeatedly. Run it against the local PostgreSQL rather than production data.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import db  # noqa: E402
from timer import schema, store  # noqa: E402

# Two readers, because "per reader" is the whole claim and one reader cannot show it.
ANNA = "check-timer-fav-anna@example.invalid"
BAO = "check-timer-fav-bao@example.invalid"
ANNA_CHAIN = "check_timer_fav_anna"
BAO_CHAIN = "check_timer_fav_bao"

STEPS = [{"label": "One", "intro": "", "sound": "temple", "seconds": 60}]

failures: list[str] = []


def check(label: str, got, want) -> None:
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        print(f"        got  {got!r}")
        print(f"        want {want!r}")
        failures.append(label)


def sweep() -> None:
    """Remove anything an earlier run left behind, at both ends."""
    for owner in (ANNA, BAO):
        for chain in store.list_chains(owner):
            store.delete_chain(owner, chain["id"])


def starred_in_explore(viewer: str, chain_id: str):
    for chain in store.list_public_chains(viewer):
        if chain["id"] == chain_id:
            return chain["starred"]
    return "missing"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    if not db.is_configured():
        print("SKIP  favourites — no connection string configured")
        return 0

    schema.ensure_schema()
    tables = set(__import__("sqlalchemy").inspect(db.get_engine()).get_table_names())
    check("timer_favourites exists after ensure_schema", schema.favourites.name in tables, True)

    sweep()
    try:
        anna = store.save_chain(ANNA, ANNA_CHAIN, "check", STEPS)
        bao = store.save_chain(BAO, BAO_CHAIN, "check", STEPS)
        check("a freshly saved chain is not starred", anna["starred"], False)

        # --- A star belongs to the reader ----------------------------------------------------
        check("starring a real chain succeeds", store.add_favourite(ANNA, bao["id"]), True)
        check("Anna sees her star in Explore", starred_in_explore(ANNA, bao["id"]), True)
        check("Bao does not see Anna's star", starred_in_explore(BAO, bao["id"]), False)
        check("a signed-out visitor sees no star", starred_in_explore("", bao["id"]), False)

        # The signed-out path is a different SQL shape, not just a different value, so it is worth
        # asserting it returns rows at all rather than only that the flag is false.
        check("Explore still lists chains for a signed-out visitor",
              len(store.list_public_chains("")) >= 2, True)

        # --- The list itself ------------------------------------------------------------------
        favourites = store.list_favourite_chains(ANNA)
        check("Anna's favourites hold exactly the starred chain",
              [c["id"] for c in favourites], [bao["id"]])
        check("and it is marked starred there too",
              favourites[0]["starred"] if favourites else None, True)
        check("it still belongs to whoever wrote it",
              favourites[0]["owner"] if favourites else None, store.display_owner(BAO))
        check("Bao has no favourites", store.list_favourite_chains(BAO), [])

        # --- Your own chain never lands in your own favourites --------------------------------
        # The page does not offer the star on your own card; this is what makes a row for one
        # harmless rather than a duplicate card on the one screen that shows both lists.
        store.add_favourite(ANNA, anna["id"])
        check("your own chain is kept out of your favourites",
              [c["id"] for c in store.list_favourite_chains(ANNA)], [bao["id"]])

        # --- Idempotence ----------------------------------------------------------------------
        store.add_favourite(ANNA, bao["id"])
        store.add_favourite(ANNA, bao["id"])
        check("starring twice stores one star",
              len(store.list_favourite_chains(ANNA)), 1)

        # --- Un-starring ------------------------------------------------------------------------
        check("un-starring reports it removed one", store.remove_favourite(ANNA, bao["id"]), True)
        check("the favourites list is empty again", store.list_favourite_chains(ANNA), [])
        check("Explore agrees it is no longer starred",
              starred_in_explore(ANNA, bao["id"]), False)
        # Not an error: the page confirms before calling this, so answering "there was nothing to
        # remove" must not become a failure the user sees after saying yes.
        check("un-starring what is not starred is not an error",
              store.remove_favourite(ANNA, bao["id"]), False)

        # --- A star cannot point at nothing -----------------------------------------------------
        check("starring a chain that does not exist says so",
              store.add_favourite(ANNA, "no-such-chain-id"), None)

        store.add_favourite(ANNA, bao["id"])
        check("starred again, ready for the delete", len(store.list_favourite_chains(ANNA)), 1)
        store.delete_chain(BAO, bao["id"])
        check("deleting the chain takes everybody's stars with it",
              store.list_favourite_chains(ANNA), [])
    finally:
        sweep()

    print()
    print("FAILURES:" if failures else "All checks passed.")
    for label in failures:
        print(f"  - {label}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
