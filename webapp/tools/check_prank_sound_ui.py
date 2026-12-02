"""Offline browser regression for the real Prank Sound page and private editor.

Run: python webapp/tools/check_prank_sound_ui.py
Uses the repository's Playwright test convention; all APIs and audio are local fixtures.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch
import wave

from playwright.sync_api import sync_playwright
from sqlalchemy import create_engine
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

with patch("dotenv.load_dotenv"):
    from app import app


def check_recording_api(browser, base: str) -> None:
    """Round-trip actual MediaRecorder bytes through the real API and a disposable database."""
    from prank_sound import schema

    with tempfile.TemporaryDirectory(prefix="prank-sound-ui-") as directory:
        engine = create_engine(f"sqlite:///{Path(directory) / 'test.db'}")
        schema.metadata.create_all(engine)
        with patch("db.get_engine", return_value=engine), patch("admins.is_admin", return_value=False):
            with app.test_client() as client:
                with client.session_transaction() as session:
                    session["user"] = {
                        "sub": "prank-ui-fixture", "name": "UI fixture",
                        "email": "fixture@example.test", "picture": "",
                    }
                cookie = client.get_cookie(app.config["SESSION_COOKIE_NAME"])
            context = browser.new_context(
                viewport={"width": 390, "height": 844},
                permissions=["microphone"], service_workers="block",
            )
            context.add_cookies([{
                "name": app.config["SESSION_COOKIE_NAME"], "value": cookie.value, "url": base,
            }])
            page = context.new_page()
            page.route("**/prank_sound/api/search?**", lambda route: route.fulfill(json={"results": []}))
            page.goto(f"{base}/prank_sound")
            page.locator("#ps-add").wait_for(state="visible")
            assert page.locator(".ps-sound").count() == 1
            page.locator("#ps-add").click()
            page.locator("#ps-label").fill("Real recording")
            page.locator("#ps-record-tab").click()
            page.locator("#ps-record").click()
            page.wait_for_function("document.querySelector('#ps-record').textContent === 'Stop recording'")
            page.wait_for_timeout(600)
            page.locator("#ps-record").click()
            page.locator("#ps-record-preview").wait_for(state="visible")
            page.locator("#ps-save").click()
            page.wait_for_function("!document.querySelector('#ps-editor').open")
            page.reload()
            tile = page.get_by_role("button", name="Play Real recording", exact=True)
            tile.wait_for()
            audio_url = tile.get_attribute("data-audio-url")
            assert audio_url.startswith("/prank_sound/api/sounds/")
            tile.click()
            page.wait_for_function("document.querySelector('[data-playing=true]') !== null")
            response = context.request.get(f"{base}{audio_url}", headers={"Range": "bytes=0-63"})
            assert response.status == 206 and len(response.body()) == 64
            assert "no-store" in response.headers["cache-control"]
            anonymous = browser.new_context()
            assert anonymous.request.get(f"{base}{audio_url}").status == 401
            anonymous.close()
            page.locator("#ps-stop").click()
            page.locator("#ps-manage").click()
            page.get_by_role("button", name="Edit Real recording", exact=True).click()
            page.once("dialog", lambda prompt: prompt.accept())
            page.locator("#ps-delete").click()
            page.wait_for_function("!document.querySelector('#ps-editor').open")
            assert context.request.get(f"{base}{audio_url}").status == 404
            page.reload()
            page.locator("#ps-add").wait_for(state="visible")
            assert page.locator(".ps-sound").count() == 1
            context.close()
        engine.dispose()


def main() -> None:
    app.testing = True
    audio = io.BytesIO()
    with wave.open(audio, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(8000)
        output.writeframes(b"\0\0" * 8000 * 5)
    default_names = [
        ("fart", "Fart"),
    ]
    board = [
        {"id": key, "name": name, "kind": "builtin", "builtin": key,
         "audioUrl": None, "attribution": None}
        for key, name in default_names
    ]
    signed_in = False
    storage_enabled = True
    fail_search = False
    fail_save = False
    search_queries = []
    mutations = []
    errors = []
    with patch("catalog.record_open"), patch("telemetry.record"):
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        attribution = {
            "title": "Dog bark", "artist": "Fixture artist",
            "license": "CC0", "licenseUrl": "https://creativecommons.org/publicdomain/zero/1.0/",
            "sourceUrl": "https://commons.wikimedia.org/wiki/File:Dog_bark.ogg",
        }

        def route_api(route):
            nonlocal board
            request = route.request
            path = request.url.split("/prank_sound", 1)[1]
            if path == "/config":
                result = {
                    "authenticated": signed_in, "authEnabled": True,
                    "storageEnabled": storage_enabled, "searchEnabled": True,
                    "csrfToken": "test-csrf", "maxSounds": 40,
                    "maxRecordingBytes": 5242880, "maxRecordingSeconds": 30,
                }
            elif path.startswith("/api/search"):
                if fail_search:
                    route.fulfill(status=502, json={"error": "Wikimedia is unavailable. Try again."})
                    return
                search_queries.append(request.url)
                result = {"results": [
                    {"commonsTitle": f"File:Dog_{i}.wav", "name": f"Dog bark {i}",
                     "audioUrl": f"{base}/test-tone.wav", "attribution": attribution}
                    for i in (1, 2)
                ]}
            elif path == "/api/sounds" and request.method == "GET":
                result = {"sounds": board}
            elif path == "/api/sounds/reorder":
                payload = request.post_data_json
                id_map = {item["id"]: item for item in board}
                board = [id_map[sound_id] for sound_id in payload["soundIds"] if sound_id in id_map]
                result = {"ok": True, "sounds": board}
            else:
                assert request.headers.get("x-csrf-token") == "test-csrf"
                if fail_save and request.method in ("POST", "PATCH"):
                    route.fulfill(status=503, json={"error": "Your sound could not be saved. Try again."})
                    return
                mutations.append((request.method, path))
                key = path.rsplit("/", 1)[1]
                if request.method == "DELETE":
                    board = [item for item in board if item["id"] != key]
                    result = {"ok": True}
                else:
                    if "multipart/form-data" in request.headers.get("content-type", ""):
                        assert b'name="audio"' in request.post_data_buffer
                        assert b"audio/webm" in request.post_data_buffer
                        payload = {"name": "My recording", "kind": "recording"}
                    else:
                        payload = request.post_data_json
                    item = next((item.copy() for item in board if item["id"] == key), {})
                    item.update({
                        "id": key if request.method == "PATCH" else f"custom-{len(mutations)}",
                        "name": payload["name"], "kind": payload.get("kind", item.get("kind")),
                    })
                    if "kind" in payload:
                        item.update({
                            "audioUrl": f"{base}/test-tone.wav", "builtin": None,
                            "attribution": attribution if payload["kind"] == "commons" else None,
                        })
                    if request.method == "POST":
                        board.append(item)
                    else:
                        board = [item if old["id"] == key else old for old in board]
                    result = {"sound": item}
            route.fulfill(status=200, content_type="application/json", body=json.dumps(result))

        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(args=[
                    "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                ])
                context = browser.new_context(
                    viewport={"width": 390, "height": 844},
                    permissions=["microphone"], service_workers="block",
                )
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.route("**/prank_sound/config", route_api)
                page.route("**/prank_sound/api/**", route_api)
                page.route("**/test-tone.wav", lambda route: route.fulfill(
                    content_type="audio/wav", body=audio.getvalue()))
                page.goto(f"{base}/prank_sound")
                page.wait_for_function("document.querySelector('#ps-account a') !== null")
                assert page.locator(".ps-sound").count() == 1
                assert not page.locator("#ps-add").is_visible()
                assert page.locator("#ps-account a").get_attribute("target") == "_top"
                page.locator('[data-sound="fart"]').click()
                page.wait_for_function("document.querySelector('[data-playing=true]') !== null")
                page.locator("#ps-stop").click()
                assert page.locator('[data-playing="true"]').count() == 0

                signed_in = True
                page.reload()
                page.locator("#ps-add").wait_for(state="visible")
                page.locator("#ps-add").click()
                page.evaluate("""() => {
                    document.documentElement.style.setProperty('--safe-top', '59px');
                    document.documentElement.style.setProperty('--safe-bottom', '34px');
                }""")
                assert page.locator("#ps-label").evaluate("(input) => parseFloat(getComputedStyle(input).fontSize) >= 16")
                assert page.locator("#ps-editor").evaluate("""(dialog) => {
                    const rect = dialog.getBoundingClientRect();
                    return rect.left >= 0 && rect.right <= innerWidth && rect.top >= 59 && rect.bottom <= innerHeight - 34;
                }""")
                page.locator("#ps-label").fill("Dog")
                page.locator("#ps-query").fill("dog bark")
                fail_search = True
                page.locator("#ps-search").click()
                page.wait_for_function("document.querySelector('#ps-edit-status').textContent.includes('Wikimedia is unavailable')")
                assert page.locator("#ps-save").is_disabled()
                fail_search = False
                page.locator("#ps-search").click()
                page.locator(".ps-result").first.wait_for()
                previews = page.locator(".ps-result audio")
                previews.nth(0).evaluate("(audio) => audio.play()")
                page.wait_for_function("!document.querySelector('.ps-result audio').paused")
                previews.nth(1).evaluate("(audio) => audio.play()")
                assert previews.nth(0).evaluate("(audio) => audio.paused")
                assert not previews.nth(1).evaluate("(audio) => audio.paused")
                page.locator(".ps-result input").nth(1).check()
                fail_save = True
                page.locator("#ps-save").click()
                page.wait_for_function("document.querySelector('#ps-edit-status').textContent.includes('could not be saved')")
                assert len(board) == 1
                assert page.locator(".ps-result input").nth(1).is_checked()
                fail_save = False
                page.locator("#ps-save").click()
                page.wait_for_function("!document.querySelector('#ps-editor').open")
                assert page.locator(".ps-sound").count() == 2
                assert page.locator(".ps-credit").count() == 1
                page.get_by_role("button", name="Play Dog", exact=True).click()
                page.wait_for_function("document.querySelector('[data-playing=true]') !== null")
                page.locator("#ps-stop").click()
                page.reload()
                page.locator("#ps-add").wait_for(state="visible")
                assert page.locator(".ps-sound").count() == 2

                # Test keyboard reordering (Alt+ArrowDown on first sound)
                first_sound = page.locator(".ps-sound").first
                first_sound.focus()
                page.keyboard.press("Alt+ArrowDown")
                page.wait_for_timeout(300)
                assert [item["id"] for item in board] == ["custom-1", "fart"]
                # Reorder back with Alt+ArrowUp
                page.locator(".ps-sound").last.focus()
                page.keyboard.press("Alt+ArrowUp")
                page.wait_for_timeout(300)
                assert [item["id"] for item in board] == ["fart", "custom-1"]

                page.locator("#ps-manage").click()
                page.get_by_role("button", name="Edit Fart", exact=True).click()
                page.locator(".ps-result").first.wait_for()
                assert any("q=Fart" in query for query in search_queries)
                page.locator(".ps-result input").first.check()
                page.locator("#ps-label").fill("A different sound")
                page.locator("#ps-save").click()
                page.wait_for_function("!document.querySelector('#ps-editor').open")
                assert board[0]["kind"] == "commons" and board[0]["id"] == "fart"
                page.get_by_role("button", name="Edit A different sound", exact=True).click()
                page.locator("#ps-label").fill("Renamed only")
                page.locator("#ps-save").click()
                page.wait_for_function("!document.querySelector('#ps-editor').open")
                assert board[0]["kind"] == "commons" and board[0]["name"] == "Renamed only"
                page.get_by_role("button", name="Edit Dog", exact=True).click()
                page.once("dialog", lambda prompt: prompt.accept())
                page.locator("#ps-delete").click()
                page.wait_for_function("!document.querySelector('#ps-editor').open")
                assert not any(item["name"] == "Dog" for item in board)

                page.locator("#ps-add").click()
                page.locator("#ps-label").fill("My recording")
                page.locator("#ps-record-tab").click()
                page.locator("#ps-record").click()
                page.wait_for_function("document.querySelector('#ps-record').textContent === 'Stop recording'")
                page.wait_for_timeout(500)
                assert page.locator("#ps-save").is_disabled()
                page.locator("#ps-record").click()
                page.locator("#ps-record-preview").wait_for(state="visible")
                page.locator("#ps-record-preview").evaluate("(audio) => audio.play()")
                assert not page.locator("#ps-record-preview").evaluate("(audio) => audio.paused")
                draft_url = page.locator("#ps-record-preview").get_attribute("src")
                page.locator("#ps-internet").click()
                page.locator("#ps-record-tab").click()
                assert page.locator("#ps-record-preview").get_attribute("src") == draft_url
                assert not page.locator("#ps-save").is_disabled()
                page.locator("#ps-save").click()
                page.wait_for_function("!document.querySelector('#ps-editor').open")
                assert board[-1]["kind"] == "recording"

                # Closing during the permission prompt must stop a late-arriving microphone.
                page.locator("#ps-add").click()
                page.locator("#ps-record-tab").click()
                page.evaluate("""() => {
                    window.originalGetUserMedia = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
                    navigator.mediaDevices.getUserMedia = () => new Promise(resolve => {
                        window.resolveMicrophone = resolve;
                    });
                }""")
                page.locator("#ps-record").click()
                page.locator("#ps-close").click()
                page.evaluate("""async () => {
                    const stream = await window.originalGetUserMedia({audio: true});
                    window.lateStream = stream;
                    window.resolveMicrophone(stream);
                }""")
                page.wait_for_function("window.lateStream.getTracks().every(track => track.readyState === 'ended')")

                board = []
                page.reload()
                page.locator("#ps-empty").wait_for(state="visible")
                assert page.locator(".ps-sound").count() == 0
                storage_enabled = False
                page.reload()
                page.locator("#ps-retry").wait_for(state="visible")
                assert not page.locator("#ps-add").is_visible()
                assert page.locator(".ps-sound").count() == 1
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                assert not errors, errors
                check_recording_api(browser, base)
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)
    print("Prank Sound UI passed: anonymous playback, private CRUD, previews, recording, cancellation, and outage.")


if __name__ == "__main__":
    main()
