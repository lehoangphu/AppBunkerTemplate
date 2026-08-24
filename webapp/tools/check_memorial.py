"""Memorial — prove a memorial can be built, watched, moderated and taken down.

**Dev-only.** It drives the Flask app in-process with ``app.test_client()``, so it needs no browser
and no running server — only a reachable database. Azure Speech is exercised for real when it is
configured, and skipped with a note when it is not.

    python webapp\\tools\\check_memorial.py

Why this exists rather than a click-through. Every rule this app has is a *server* rule with a
plausible-looking client in front of it, and each of them fails silently in a different way:

* **Ownership.** The buttons are hidden from a visitor, so the only thing actually stopping another
  signed-in account from rewriting a family's memorial is the 403. A regression here looks like
  nothing at all until somebody edits a stranger's page.
* **Ownership of the *parts*.** A memorial is protected, but its photographs are addressed by their
  own ids on routes of their own (``/api/media/<id>``), and its slideshow order is set by naming
  ids. Both are places where the check can be forgotten while the memorial itself stays locked.
* **The creator's address is a permission key, not public information.** It must never appear in a
  response for a page anyone can read.
* **Range requests.** The audio track is a media element the browser expects to seek; without a
  ``206`` Safari will not play a long track at all, and nothing on the page says why.
* **The sound the visitor came for.** A memorial with a story but no recording is the normal case,
  so narration is what makes "audio plays with the pictures" true for most families. This runs it
  end to end against the Speech pool and checks the bytes are really an MP3.
* **The reading nobody asked for.** It is supposed to start with the slideshow whether or not the
  family ever pressed a button, and to be made *once* per wording. Both halves fail silently: a
  broken trigger is a silent memorial that looks exactly like the old one, and a broken cache is a
  bill nobody sees, since the page works perfectly either way.
* **Tributes.** Anyone may leave one; only the memorial's creator or the author may remove it.
"""

from __future__ import annotations

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as webapp  # noqa: E402
from memorial import narration, store  # noqa: E402

FAILURES: list[str] = []

# A 1x1 PNG — the smallest thing that is honestly an image.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000100ffff03000006000557bfabd400"
    "00000049454e44ae426082"
)
# A minimal MP3-ish blob. Never decoded — it only has to survive storage and come back byte-identical.
MP3 = b"\xff\xfb\x90\x00" + bytes(512)

OWNER = "owner@example.com"
STRANGER = "stranger@example.com"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def client():
    webapp.app.config["TESTING"] = True
    return webapp.app.test_client()


def sign_in(test_client, email: str | None) -> None:
    """Put a Google identity in the session, or clear it, exactly as auth.py would."""
    with test_client.session_transaction() as session:
        if email is None:
            session.pop("user", None)
        else:
            session["user"] = {
                "sub": email,
                "email": email,
                "name": email.split("@")[0].title(),
                "picture": "",
            }


def body(response) -> dict:
    try:
        return response.get_json() or {}
    except Exception:  # noqa: BLE001 - a non-JSON body is itself the failure being reported
        return {}


def test_pages_render(test_client) -> None:
    print("\n1. Both page routes render standalone")
    for path in ("/memorial", "/memorial/", "/memorial/m/does-not-exist"):
        response = test_client.get(path)
        check(f"GET {path} is 200", response.status_code == 200, str(response.status_code))
    html = test_client.get("/memorial").get_data(as_text=True)
    check("the app page carries no masthead of its own", "All applications" not in html)
    check("it renders the shared shell", 'class="shell"' in html)


def test_config(test_client) -> None:
    print("\n2. /config reports each capability separately")
    payload = body(test_client.get("/memorial/config"))
    for key in ("persists", "signIn", "narration", "voices", "tokens", "slideSeconds"):
        check(f"config carries {key}", key in payload)
    check(
        "narration health is per-resource, so a dead primary is visible",
        isinstance(payload.get("narrationResources"), list),
    )
    check("the database is reachable for this run", payload.get("persists") is True,
          "this check needs a database")
    return payload


def test_creation_requires_sign_in(test_client) -> None:
    print("\n3. Creating requires an identity")
    sign_in(test_client, None)
    response = test_client.post("/memorial/api/memorials", json={"name": "Nobody"})
    check("an anonymous create is refused", response.status_code == 401, str(response.status_code))

    sign_in(test_client, OWNER)
    response = test_client.post("/memorial/api/memorials", json={"name": "   "})
    check("a blank name is refused", response.status_code == 400, str(response.status_code))


def make_memorial(test_client) -> dict:
    sign_in(test_client, OWNER)
    response = test_client.post(
        "/memorial/api/memorials",
        json={
            "name": "Check Subject",
            "headline": "Built by check_memorial.py",
            "born": "1932",
            "died": "2026",
            "story": "The first paragraph of a life.\n\nAnd a second one, with an & in it.",
            "slideSeconds": 5,
            "accent": "#8b6fae",
        },
    )
    check("a memorial is created", response.status_code == 201, str(response.status_code))
    return body(response).get("memorial", {})


def test_owner_only(test_client, memorial_id: str) -> None:
    print("\n5. Only the creator can change it")
    sign_in(test_client, STRANGER)
    for method, path, kwargs in (
        ("patch", f"/memorial/api/memorials/{memorial_id}", {"json": {"name": "Hijacked"}}),
        ("delete", f"/memorial/api/memorials/{memorial_id}", {}),
        ("post", f"/memorial/api/memorials/{memorial_id}/narrate", {"json": {}}),
        ("post", f"/memorial/api/memorials/{memorial_id}/media/reorder", {"json": {"order": []}}),
    ):
        response = getattr(test_client, method)(path, **kwargs)
        check(
            f"another account cannot {method.upper()} {path.split('/')[-1] or 'the memorial'}",
            response.status_code == 403,
            str(response.status_code),
        )

    sign_in(test_client, None)
    response = test_client.patch(f"/memorial/api/memorials/{memorial_id}", json={"name": "X"})
    check("an anonymous edit is refused", response.status_code == 403, str(response.status_code))

    response = test_client.get(f"/memorial/api/memorials/{memorial_id}")
    check("but anyone can read it", response.status_code == 200, str(response.status_code))
    payload = body(response).get("memorial", {})
    check("a visitor is told they cannot edit", payload.get("canEdit") is False)
    check(
        "the creator's address is never published",
        "createdBy" not in payload,
        str(sorted(payload.keys())),
    )
    listing = body(test_client.get("/memorial/api/memorials")).get("memorials", [])
    check(
        "nor in the directory listing",
        all("createdBy" not in item for item in listing),
    )


def upload(test_client, memorial_id: str, data: bytes, filename: str, mime: str, kind: str):
    return test_client.post(
        f"/memorial/api/memorials/{memorial_id}/media",
        data={"file": (io.BytesIO(data), filename, mime), "kind": kind},
        content_type="multipart/form-data",
    )


def test_media(test_client, memorial_id: str) -> list[dict]:
    print("\n6. Photographs and sound")
    sign_in(test_client, OWNER)
    ids = []
    for index in range(3):
        response = upload(test_client, memorial_id, PNG, f"p{index}.png", "image/png", "image")
        check(f"photograph {index + 1} uploads", response.status_code == 201, str(response.status_code))
        ids.append(body(response).get("item", {}).get("id"))

    response = upload(test_client, memorial_id, MP3, "song.mp3", "audio/mpeg", "audio")
    check("an audio track uploads", response.status_code == 201, str(response.status_code))
    audio_id = body(response).get("item", {}).get("id")

    response = upload(
        test_client, memorial_id, b"%PDF-1.4 not media", "notes.pdf", "application/pdf", ""
    )
    check("a non-media file is refused", response.status_code == 400, str(response.status_code))

    page = body(test_client.get(f"/memorial/api/memorials/{memorial_id}")).get("memorial", {})
    check("the memorial lists 3 photographs", len(page.get("photos", [])) == 3,
          str(len(page.get("photos", []))))
    check("and 1 audio track", len(page.get("audio", [])) == 1, str(len(page.get("audio", []))))
    check("the cover is the first photograph", page.get("coverUrl", "").endswith(f"{ids[0]}/raw"))
    check(
        "a photograph's bytes are never in the JSON",
        all("data" not in photo for photo in page.get("photos", [])),
    )

    print("\n7. Slideshow order is the creator's")
    reversed_ids = list(reversed(ids))
    response = test_client.post(
        f"/memorial/api/memorials/{memorial_id}/media/reorder", json={"order": reversed_ids}
    )
    check("reorder is accepted", response.status_code == 200, str(response.status_code))
    page = body(test_client.get(f"/memorial/api/memorials/{memorial_id}")).get("memorial", {})
    check(
        "the slideshow now runs in the new order",
        [photo["id"] for photo in page.get("photos", [])] == reversed_ids,
    )

    print("\n8. A media item is protected by its memorial, not only the memorial")
    sign_in(test_client, STRANGER)
    check(
        "another account cannot caption someone's photograph",
        test_client.patch(f"/memorial/api/media/{ids[0]}", json={"caption": "no"}).status_code == 403,
    )
    check(
        "nor delete it",
        test_client.delete(f"/memorial/api/media/{ids[0]}").status_code == 403,
    )
    sign_in(test_client, OWNER)
    response = test_client.patch(f"/memorial/api/media/{ids[0]}", json={"caption": "On the porch"})
    check("the creator can caption it", response.status_code == 200, str(response.status_code))
    check("the caption is stored", body(response).get("item", {}).get("caption") == "On the porch")

    print("\n9. Media bytes stream, and seek")
    response = test_client.get(f"/memorial/api/media/{audio_id}/raw")
    check("a full fetch is 200", response.status_code == 200, str(response.status_code))
    check("the bytes come back unchanged", response.get_data() == MP3)
    check("it advertises range support", response.headers.get("Accept-Ranges") == "bytes")

    response = test_client.get(
        f"/memorial/api/media/{audio_id}/raw", headers={"Range": "bytes=10-19"}
    )
    check("a range request is 206", response.status_code == 206, str(response.status_code))
    check("the slice is exactly 10 bytes", len(response.get_data()) == 10, str(len(response.get_data())))
    check(
        "and Content-Range names the whole file",
        response.headers.get("Content-Range") == f"bytes 10-19/{len(MP3)}",
        str(response.headers.get("Content-Range")),
    )
    response = test_client.get(
        f"/memorial/api/media/{audio_id}/raw", headers={"Range": f"bytes={len(MP3) + 10}-"}
    )
    check("a range past the end is 416", response.status_code == 416, str(response.status_code))

    check(
        "a missing item is 404, not 500",
        test_client.get("/memorial/api/media/nope/raw").status_code == 404,
    )
    return ids + [audio_id]


def test_tributes(test_client, memorial_id: str) -> None:
    print("\n10. Tributes")
    sign_in(test_client, None)
    response = test_client.post(
        f"/memorial/api/memorials/{memorial_id}/comments",
        json={"author": "A neighbour", "token": "candle", "body": "She always waved."},
    )
    check("a visitor can leave one", response.status_code == 201, str(response.status_code))
    anonymous_id = body(response).get("comment", {}).get("id")

    response = test_client.post(
        f"/memorial/api/memorials/{memorial_id}/comments", json={"token": "candle"}
    )
    check("an anonymous tribute needs a name", response.status_code == 400, str(response.status_code))

    response = test_client.post(
        f"/memorial/api/memorials/{memorial_id}/comments",
        json={"author": "Someone", "body": "", "token": ""},
    )
    check("an empty tribute is refused", response.status_code == 400, str(response.status_code))

    response = test_client.post(
        f"/memorial/api/memorials/{memorial_id}/comments",
        json={"author": "Someone", "token": "not-a-token", "body": "hello"},
    )
    check("an unknown gesture is dropped, not stored", response.status_code == 201)
    check("...and comes back blank", body(response).get("comment", {}).get("token") == "")

    sign_in(test_client, STRANGER)
    response = test_client.post(
        f"/memorial/api/memorials/{memorial_id}/comments",
        json={"author": "Impersonating The Owner", "body": "I knew them."},
    )
    check("a signed-in tribute is created", response.status_code == 201, str(response.status_code))
    mine = body(response).get("comment", {})
    check(
        "a signed-in visitor cannot post under another name",
        mine.get("author") != "Impersonating The Owner",
        str(mine.get("author")),
    )

    listed = body(test_client.get(f"/memorial/api/memorials/{memorial_id}/comments"))
    # Three were accepted; the nameless one and the empty one were correctly refused.
    check("tributes list", len(listed.get("comments", [])) == 3, str(len(listed.get("comments", []))))
    check(
        "an author's email is never published",
        all("email" not in item for item in listed.get("comments", [])),
    )

    check(
        "the author can withdraw their own",
        test_client.delete(f"/memorial/api/comments/{mine['id']}").status_code == 200,
    )
    check(
        "but not someone else's",
        test_client.delete(f"/memorial/api/comments/{anonymous_id}").status_code == 403,
    )
    sign_in(test_client, OWNER)
    check(
        "the memorial's creator moderates their own page",
        test_client.delete(f"/memorial/api/comments/{anonymous_id}").status_code == 200,
    )

    check(
        "a tribute on a memorial that does not exist is 404",
        test_client.post(
            "/memorial/api/memorials/nope/comments", json={"author": "X", "body": "hi"}
        ).status_code == 404,
    )


def test_narration(test_client, memorial_id: str) -> None:
    print("\n11. Reading the memorial aloud")
    pieces = narration.chunk("One. Two! Three?\n\nFour.")
    check("a story splits at sentence boundaries", len(pieces) >= 1, str(pieces))
    check(
        "a long story splits into several requests",
        len(narration.chunk(("A sentence that is long. " * 200))) > 1,
    )
    check(
        "SSML escapes the text, so an '&' cannot invalidate the document",
        "&amp;" in narration.build_ssml("Bell & Sons", narration.DEFAULT_VOICE),
    )
    check(
        "a voice the client invented falls back to the default",
        narration.clean_voice("evil-voice") == narration.DEFAULT_VOICE,
    )

    # The reading is the *person*, not just their story — the task this app exists for asks for the
    # details to be read out too, and a visitor arriving at a shared link needs to be told who this
    # is before they are told about them.
    spoken = narration.reading_text(
        {
            "name": "Margaret Chen",
            "headline": "She kept the garden on Alma Street",
            "born": "1932",
            "died": "2026",
            "story": "She was born in Hue.",
        }
    )
    for label, fragment in (
        ("the name", "Margaret Chen."),
        ("the headline", "She kept the garden on Alma Street."),
        ("the dates, as sentences", "Born 1932. Died 2026."),
        ("the story", "She was born in Hue."),
    ):
        check(f"the reading carries {label}", fragment in spoken, spoken[:120])
    check(
        "the name is read before the story",
        spoken.index("Margaret Chen") < spoken.index("She was born in Hue"),
    )
    check(
        "the em dash the page prints is never spoken",
        "\u2014" not in spoken,
        spoken[:120],
    )
    check(
        "a memorial with only a name still has something to read",
        narration.reading_text({"name": "Just A Name"}).strip() == "Just A Name.",
    )
    check(
        "the key changes when a word does",
        narration.reading_key("a story") != narration.reading_key("a story."),
    )
    check(
        "and is stable for the same words",
        narration.reading_key(" a story ") == narration.reading_key("a story"),
    )

    if not narration.is_enabled():
        print("  SKIP  no Speech resource configured — narration not exercised live")
        return

    sign_in(test_client, OWNER)
    response = test_client.post(f"/memorial/api/memorials/{memorial_id}/narrate", json={})
    check("narration is produced", response.status_code == 201, str(response.status_code))
    if response.status_code != 201:
        return
    item = body(response).get("item", {})
    check("it is stored as an audio track", item.get("kind") == "audio")
    check("marked as generated, so it can be replaced", item.get("narration") is True)

    audio = test_client.get(f"/memorial/api/media/{item['id']}/raw")
    data = audio.get_data()
    check("the narration is real audio", len(data) > 2000, f"{len(data)} bytes")
    check(
        "and really is an MP3 frame stream",
        data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"),
        data[:4].hex(),
    )

    page = body(test_client.get(f"/memorial/api/memorials/{memorial_id}")).get("memorial", {})
    generated = [track for track in page.get("audio", []) if track.get("narration")]
    check("exactly one generated track exists", len(generated) == 1, str(len(generated)))

    response = test_client.post(
        f"/memorial/api/memorials/{memorial_id}/narrate",
        json={"voice": "en-US-AndrewMultilingualNeural"},
    )
    check("re-reading succeeds", response.status_code == 201, str(response.status_code))
    check(
        "in the voice that was asked for",
        body(response).get("voice") == "en-US-AndrewMultilingualNeural",
        str(body(response).get("voice")),
    )
    page = body(test_client.get(f"/memorial/api/memorials/{memorial_id}")).get("memorial", {})
    generated = [track for track in page.get("audio", []) if track.get("narration")]
    check(
        "re-reading replaces rather than stacks",
        len(generated) == 1,
        str(len(generated)),
    )
    check("the uploaded track is untouched", len(page.get("audio", [])) == 2,
          str(len(page.get("audio", []))))


def test_auto_narration(test_client, memorial_id: str) -> None:
    """The reading starts with the slideshow, without anyone having pressed a button.

    This is the whole request the feature exists for, and every part of it fails quietly if it
    regresses: a visitor simply gets a silent memorial, exactly as they did before, with nothing on
    the page and nothing in a log to say that a reading was supposed to happen.
    """
    print("\n11b. The reading happens on its own, and only once")
    if not narration.is_enabled():
        print("  SKIP  no Speech resource configured — the automatic reading is not exercised live")
        return

    page = store.create_page(
        name="Auto Narration",
        headline="Read without being asked",
        born="1940",
        died="2020",
        story="She liked the long way home.",
        created_by=OWNER,
    )
    page_id = page["id"]
    try:
        # A visitor, not the creator: nobody has to be signed in for a shared link to speak.
        sign_in(test_client, None)
        response = test_client.post(f"/memorial/api/memorials/{page_id}/narration", json={})
        check(
            "a visitor's first view produces the reading",
            response.status_code == 201,
            str(response.status_code) + " " + str(body(response))[:160],
        )
        first = body(response)
        if response.status_code != 201:
            return
        check("it says it made one", first.get("generated") is True)
        reading = first.get("narration") or {}
        check("which is a generated audio track", reading.get("narration") is True)
        raw = test_client.get(f"/memorial/api/media/{reading.get('id')}/raw").get_data()
        check("with real MP3 bytes behind it", len(raw) > 2000, f"{len(raw)} bytes")

        # The one property that keeps this from costing money on every page view.
        response = test_client.post(f"/memorial/api/memorials/{page_id}/narration", json={})
        again = body(response)
        check("a second view is served from store", response.status_code == 200,
              str(response.status_code))
        check("and did not synthesize again", again.get("generated") is False)
        check(
            "handing back the same recording",
            (again.get("narration") or {}).get("id") == reading.get("id"),
        )

        # Editing the story must invalidate it, or a family corrects a name and is read the old one
        # for ever.
        sign_in(test_client, OWNER)
        test_client.patch(
            f"/memorial/api/memorials/{page_id}",
            json={"story": "She liked the long way home, and always stopped at the bridge."},
        )
        sign_in(test_client, None)
        response = test_client.post(f"/memorial/api/memorials/{page_id}/narration", json={})
        third = body(response)
        check("an edited story is read again", response.status_code == 201,
              str(response.status_code))
        check(
            "replacing the stale reading rather than joining it",
            len(
                [
                    track
                    for track in body(
                        test_client.get(f"/memorial/api/memorials/{page_id}")
                    ).get("memorial", {}).get("audio", [])
                    if track.get("narration")
                ]
            )
            == 1,
        )

        # A creator who chose a voice keeps it when the words change — otherwise every edit silently
        # resets the family's choice to the default.
        sign_in(test_client, OWNER)
        test_client.post(
            f"/memorial/api/memorials/{page_id}/narrate",
            json={"voice": "en-US-BrianMultilingualNeural"},
        )
        test_client.patch(
            f"/memorial/api/memorials/{page_id}", json={"headline": "Changed again"}
        )
        sign_in(test_client, None)
        response = test_client.post(f"/memorial/api/memorials/{page_id}/narration", json={})
        check(
            "and the chosen voice survives the edit",
            body(response).get("voice") == "en-US-BrianMultilingualNeural",
            str(body(response).get("voice")),
        )

        check(
            "a memorial that does not exist is 404, not a synthesis",
            test_client.post("/memorial/api/memorials/nope/narration", json={}).status_code == 404,
        )
        _ = third
    finally:
        store.delete_page(page_id)


def test_teardown(test_client, memorial_id: str, media_ids: list[str]) -> None:
    print("\n12. Deleting takes everything with it")
    sign_in(test_client, OWNER)
    response = test_client.delete(f"/memorial/api/memorials/{memorial_id}")
    check("the memorial is deleted", response.status_code == 200, str(response.status_code))
    check(
        "the page is gone",
        test_client.get(f"/memorial/api/memorials/{memorial_id}").status_code == 404,
    )
    check(
        "its photographs went with it",
        all(test_client.get(f"/memorial/api/media/{mid}/raw").status_code == 404 for mid in media_ids),
    )
    check(
        "and so did its tributes",
        body(test_client.get(f"/memorial/api/memorials/{memorial_id}/comments")).get("comments") == [],
    )
    check(
        "deleting twice is 404, not 500",
        test_client.delete(f"/memorial/api/memorials/{memorial_id}").status_code == 404,
    )


def test_wiring(test_client) -> None:
    print("\n13. Every control the script reaches for exists in the page")
    # The creator's tooling — the file pickers, the narrate dialog, the manage list — is wired by id
    # and never exercised by the API checks above. A mistyped id there fails *silently*: the listener
    # is simply never attached and the button does nothing, with no error anywhere. Comparing the two
    # lists costs nothing and catches exactly that.
    import re

    js_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "memorial", "static", "js", "memorial.js",
    )
    with open(js_path, encoding="utf-8") as handle:
        script = handle.read()
    # Precisely the ids the script resolves through getElementById: every one is either read back
    # from the `el` map or looked up inline. Matching the `mm-` prefix alone would sweep up class
    # names out of the template strings and report them as missing controls.
    wanted = set(re.findall(r'el\["([^"]+)"\]', script))
    wanted |= set(re.findall(r'getElementById\("([^"]+)"\)', script))

    html = test_client.get("/memorial").get_data(as_text=True)
    present = set(re.findall(r'id="([^"]+)"', html))
    missing = sorted(name for name in wanted if name not in present)
    check(
        "no control is looked up by an id the page does not have",
        not missing,
        ", ".join(missing),
    )
    check("the script really does wire up controls", len(wanted) > 40, str(len(wanted)))

    for control in ("mm-add-photos", "mm-add-audio", "mm-narrate", "mm-photo-input",
                    "mm-audio-input", "mm-manage-list", "mm-edit-dialog", "mm-narrate-dialog",
                    "mm-audio", "mm-begin"):
        check(f"the page has #{control}", control in present)

    check(
        "the audio element is present for the slideshow's sound",
        'id="mm-audio"' in html,
    )
    check(
        "the story field is a textarea, so paragraphs survive",
        "<textarea id=\"mm-f-story\"" in html,
    )


def main() -> int:
    test_client = client()
    test_pages_render(test_client)
    config = test_config(test_client)
    if config.get("persists") is not True:
        print("\nFATAL: no database — the rest of this check cannot mean anything.")
        return 1

    test_creation_requires_sign_in(test_client)
    print("\n4. A memorial is built")
    memorial = make_memorial(test_client)
    memorial_id = memorial.get("id")
    if not memorial_id:
        print("\nFATAL: could not create a memorial.")
        return 1
    check("the creator is told they can edit", memorial.get("canEdit") is True)
    check("the slideshow dwell is kept", memorial.get("slideSeconds") == 5)
    check("it has a shareable url", memorial.get("url") == f"/memorial/m/{memorial_id}")

    try:
        test_owner_only(test_client, memorial_id)
        media_ids = test_media(test_client, memorial_id)
        test_tributes(test_client, memorial_id)
        test_narration(test_client, memorial_id)
        test_auto_narration(test_client, memorial_id)
        test_teardown(test_client, memorial_id, media_ids)
        test_wiring(test_client)
    finally:
        # Never leave a check's memorial behind on a shared database.
        try:
            store.delete_page(memorial_id)
        except Exception:  # noqa: BLE001 - teardown must not mask the real result
            pass

    print("\n" + ("ALL CHECKS PASSED" if not FAILURES else f"{len(FAILURES)} FAILED:"))
    for failure in FAILURES:
        print("  - " + failure)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
