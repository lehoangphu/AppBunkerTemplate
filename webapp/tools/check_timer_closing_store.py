"""Timer — prove the closing words survive the round trip through the database.

**Dev-only**, like the other ``check_timer_*`` scripts: it needs a database, which the app itself
treats as optional.

    python webapp\\tools\\check_timer_closing_store.py

The closing words are the one part of a chain that is stored as a *list of ids* rather than as text,
and three things about that can be quietly wrong in ways no page would show:

* an **unknown id** — a phrase this deployment does not have wording for — being stored and handed
  back, which renders as a blank slot in the closing line;
* **absent** being read as **empty**, which would silently take the closing line away from every
  chain saved before the feature existed;
* the **order** not surviving, which is the entire feature: arranging the lines is the point.

It also exercises the migration path, because ``timer_chains`` already exists in every deployment
and the ``closing`` column has to be added to it rather than created with it.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import db  # noqa: E402
from timer import schema, store  # noqa: E402

OWNER = "check-timer-closing@example.invalid"
NAME = "check_timer_closing"

failures: list[str] = []


def check(label: str, got, want) -> None:
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        print(f"        got  {got!r}")
        print(f"        want {want!r}")
        failures.append(label)


def main() -> int:
    # --- Pure normalisation, no database needed --------------------------------------------------
    check(
        "absent means the line the app always showed",
        store.clean_closing(None),
        [{"id": "done"}],
    )
    check(
        "an explicit empty list is honoured",
        store.clean_closing([]),
        [],
    )
    check(
        "an unknown id is dropped, not defaulted",
        store.clean_closing([{"id": "done"}, {"id": "nope"}, {"id": "seeYou"}]),
        [{"id": "done"}, {"id": "seeYou"}],
    )
    check(
        "order is preserved exactly",
        store.clean_closing([{"id": "seeYou"}, {"id": "done"}, {"id": "wellDone"}]),
        [{"id": "seeYou"}, {"id": "done"}, {"id": "wellDone"}],
    )
    check(
        "a custom line keeps its own words, trimmed",
        store.clean_closing([{"id": "custom", "text": "  Hẹn gặp lại.  "}]),
        [{"id": "custom", "text": "Hẹn gặp lại."}],
    )
    check(
        "a custom line keeps its translation cache",
        store.clean_closing([{
            "id": "custom",
            "text": "  Hẹn gặp lại.  ",
            "translations": {"vi": "  Hẹn gặp lại.  ", "en": "  See you.  ", "fr": "À bientôt."},
        }]),
        [{
            "id": "custom",
            "text": "Hẹn gặp lại.",
            "translations": {"vi": "Hẹn gặp lại.", "en": "See you."},
        }],
    )
    check(
        "an empty custom line is dropped",
        store.clean_closing([{"id": "custom", "text": "   "}, {"id": "done"}]),
        [{"id": "done"}],
    )
    check(
        "a bare string is accepted as an id",
        store.clean_closing(["done", "seeYou"]),
        [{"id": "done"}, {"id": "seeYou"}],
    )
    check(
        "custom text is capped",
        len(store.clean_closing([{"id": "custom", "text": "x" * 900}])[0]["text"]),
        store.MAX_CLOSING_TEXT,
    )
    check(
        "custom translations are capped",
        len(store.clean_closing([{
            "id": "custom",
            "text": "x",
            "translations": {"en": "y" * 900},
        }])[0]["translations"]["en"]),
        store.MAX_CLOSING_TEXT,
    )
    check(
        "the number of lines is capped",
        len(store.clean_closing([{"id": "done"}] * 20)),
        store.MAX_CLOSING_PARTS,
    )

    # --- The round trip --------------------------------------------------------------------------
    if not db.is_configured():
        print("SKIP  database round trip — no connection string configured")
        return 1 if failures else 0

    schema.ensure_schema()
    columns = {c["name"] for c in __import__("sqlalchemy").inspect(db.get_engine()).get_columns(schema.chains.name)}
    check("the closing column exists after ensure_schema", "closing" in columns, True)

    steps = [{"label": "One", "intro": "", "sound": "temple", "seconds": 60}]
    arranged = [
        {"id": "seeYou"},
        {
            "id": "custom",
            "text": "Cảm ơn bạn.",
            "translations": {"vi": "Cảm ơn bạn.", "en": "Thank you."},
        },
        {"id": "done"},
    ]
    try:
        saved = store.save_chain(OWNER, NAME, "check", steps, "", arranged)
        check("save returns what was arranged", saved["closing"], arranged)

        listed = [c for c in store.list_chains(OWNER) if c["name"] == NAME]
        check("the chain reads back", len(listed), 1)
        if listed:
            check("the arrangement survives the database", listed[0]["closing"], arranged)

        # Saving again with nothing chosen: an empty list must stay empty rather than being read as
        # "not specified" and quietly restored to the default.
        store.save_chain(OWNER, NAME, "check", steps, "", [])
        listed = [c for c in store.list_chains(OWNER) if c["name"] == NAME]
        check("an empty arrangement stays empty", listed[0]["closing"] if listed else None, [])
    finally:
        for chain in store.list_chains(OWNER):
            if chain["name"] == NAME:
                store.delete_chain(OWNER, chain["id"])

    print()
    print("FAILURES:" if failures else "All checks passed.")
    for label in failures:
        print(f"  - {label}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
