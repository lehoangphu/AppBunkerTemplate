"""Offline backend regression tests: SQLite memory only, mocked Wikimedia, no services."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from flask import Flask, Request  # noqa: E402
from jinja2 import DictLoader  # noqa: E402
import requests  # noqa: E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import auth  # noqa: E402
from prank_sound import bp, commons, schema, store  # noqa: E402

PREFIX = "/prank_sound"
WAV = (
    b"RIFF" + struct.pack("<I", 36 + 16) + b"WAVEfmt "
    + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16)
    + b"data" + struct.pack("<I", 16) + bytes(16)
)


def commons_page():
    return {
        "ns": 6, "title": "File:Door.ogg",
        "imageinfo": [{
            "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Door.ogg",
            "mime": "audio/ogg", "mediatype": "AUDIO",
            "extmetadata": {
                "LicenseShortName": {"value": "CC BY-SA 4.0"},
                "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0/"},
                "License": {"value": "cc-by-sa-4.0"},
                "Artist": {"value": '<a href="https://example.org">A &amp; B</a>'},
                "Attribution": {"value": "<b>Original creator</b>"},
                "ObjectName": {"value": "<i>Door slam</i>"},
            },
        }],
    }


def upstream(pages=None, status=200, raw=None):
    response = Mock()
    response.status_code = status
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.iter_content.return_value = [
        raw if raw is not None else json.dumps({
            "query": {"pages": pages if pages is not None else [commons_page()]},
        }).encode(),
    ]
    return response


class MemoryRequest(Request):
    def _get_file_stream(self, *args, **kwargs):
        return BytesIO()


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False},
        )
        self.db_patch = patch("db.get_engine", return_value=self.engine)
        self.db_mock = self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.addCleanup(self.engine.dispose)
        self.network_patch = patch("prank_sound.commons.requests.get", return_value=upstream())
        self.network = self.network_patch.start()
        self.addCleanup(self.network_patch.stop)
        self.auth_patch = patch("auth.is_configured", return_value=True)
        self.auth_patch.start()
        self.addCleanup(self.auth_patch.stop)
        with commons._lock:
            commons._cache.clear()
            commons._rates.clear()
            commons._global_window[:] = [0.0, 0]
        self.app = Flask(__name__)
        self.app.secret_key = "local-regression-test-only"
        self.app.testing = True
        self.app.request_class = MemoryRequest
        self.app.jinja_loader = DictLoader({
            "base.html": "{% block head %}{% endblock %}{% block content %}{% endblock %}",
        })
        self.app.context_processor(lambda: {"auth_enabled": False, "current_user": None})
        self.app.register_blueprint(bp)
        self.client = self.app.test_client()
        self.headers = self.login(self.client, "alice")

    def login(self, client, owner):
        with client.session_transaction() as session:
            session["user"] = {"sub": owner, "email": "same-email@example.test"}
        config = client.get(PREFIX + "/config")
        self.assertEqual(config.status_code, 200)
        return {"X-CSRF-Token": config.json["csrfToken"]}

    def mutate(self, method, path, **kwargs):
        return self.client.open(
            PREFIX + path, method=method, headers=self.headers, **kwargs,
        )

    def upload(self, data=WAV, mime="audio/wav", method="POST", path="/api/sounds",
               name="My sound", filename="not-trusted.txt"):
        # Construct in memory so large-file tests never use tempfile/spooled disk files.
        boundary = "prank-sound-test-boundary"
        body = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"kind\"\r\n\r\n"
            f"recording\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"name\""
            f"\r\n\r\n{name}\r\n--{boundary}\r\nContent-Disposition: form-data; "
            f'name="audio"; filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n'
        ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
        return self.mutate(method, path, data=body,
                           content_type=f"multipart/form-data; boundary={boundary}")

    def commons_create(self):
        return self.mutate("POST", "/api/sounds", json={
            "name": "Door", "kind": "commons", "commonsTitle": "File:Door.ogg",
        })

    def assert_private(self, response):
        self.assertEqual(response.headers.get("Cache-Control"), "private, no-store")
        self.assertIn("Cookie", response.headers.get("Vary", ""))
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    def test_page_config_and_signed_out(self):
        for path in ("", "/"):
            page = self.client.get(PREFIX + path)
            self.assertEqual(page.status_code, 200)
            self.assert_private(page)
        config = self.client.get(PREFIX + "/config")
        self.assertEqual(config.json, {
            "authEnabled": True, "authenticated": True, "storageEnabled": True,
            "searchEnabled": True, "maxSounds": 40, "maxRecordingBytes": 5242880,
            "maxRecordingSeconds": 30, "csrfToken": self.headers["X-CSRF-Token"],
        })
        self.assert_private(config)
        anonymous = self.app.test_client()
        with patch("prank_sound.store.available", side_effect=AssertionError("Must not probe")):
            config = anonymous.get(PREFIX + "/config")
        self.assertFalse(config.json["authenticated"])
        self.assertFalse(config.json["storageEnabled"])
        self.assertNotIn("csrfToken", config.json)
        for method, path in (
            ("GET", "/api/sounds"), ("GET", "/api/search?q=door"),
            ("GET", "/api/sounds/fart/audio"), ("POST", "/api/sounds"),
            ("PATCH", "/api/sounds/fart"), ("DELETE", "/api/sounds/fart"),
        ):
            response = anonymous.open(PREFIX + path, method=method)
            self.assertEqual(response.status_code, 401)
            self.assertIsInstance(response.json["error"], str)
            self.assert_private(response)

    def test_csrf_required_and_bound_to_account(self):
        for method, path in (("POST", "/api/sounds"), ("PATCH", "/api/sounds/fart"),
                             ("DELETE", "/api/sounds/fart")):
            for token in ("", "incorrect", "café"):
                response = self.client.open(PREFIX + path, method=method,
                                            headers={"X-CSRF-Token": token})
                self.assertEqual(response.status_code, 403)
        with self.client.session_transaction() as session:
            session["user"] = {"sub": "bob"}
        response = self.mutate("DELETE", "/api/sounds/fart")
        self.assertEqual(response.status_code, 403)
        self.assertNotEqual(self.login(self.client, "bob"), self.headers)
        self.network.assert_not_called()

    def test_defaults_once_even_when_empty_and_sub_identity(self):
        sounds = self.client.get(PREFIX + "/api/sounds").json["sounds"]
        self.assertEqual([sound["id"] for sound in sounds], [key for key, _ in store.DEFAULTS])
        for sound in sounds:
            self.assertEqual(sound["kind"], "builtin")
            self.assertEqual(sound["id"], sound["builtin"])
            self.assertIsNone(sound["audioUrl"])
            self.assertIsNone(sound["attribution"])
            self.assertEqual(self.mutate("DELETE", "/api/sounds/" + sound["id"]).json,
                             {"ok": True})
        self.assertEqual(self.client.get(PREFIX + "/api/sounds").json, {"sounds": []})
        new_client = self.app.test_client()
        self.login(new_client, "alice")
        self.assertEqual(new_client.get(PREFIX + "/api/sounds").json, {"sounds": []})
        self.login(new_client, "bob")
        self.assertEqual(len(new_client.get(PREFIX + "/api/sounds").json["sounds"]), len(store.DEFAULTS))
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(select(schema.users.c.owner_sub)).all(),
                             [("alice",), ("bob",)])

    def test_recording_crud_range_and_cross_account_privacy(self):
        created = self.upload()
        self.assertEqual(created.status_code, 201)
        sound = created.json["sound"]
        self.assertEqual(sound["kind"], "recording")
        self.assertIsNone(sound["builtin"])
        self.assertIsNone(sound["attribution"])
        path = "/api/sounds/" + sound["id"]
        audio = self.client.get(sound["audioUrl"])
        self.assertEqual(audio.data, WAV)
        self.assertEqual(audio.mimetype, "audio/wav")
        self.assert_private(audio)
        partial = self.client.get(sound["audioUrl"], headers={"Range": "bytes=0-3"})
        self.assertEqual(partial.status_code, 206)
        self.assertEqual(partial.data, b"RIFF")
        self.assert_private(partial)
        unchanged = self.client.get(sound["audioUrl"], headers={"If-None-Match": audio.headers["ETag"]})
        self.assertEqual(unchanged.status_code, 304)
        self.assert_private(unchanged)
        changed = self.mutate("PATCH", path, json={"name": "Renamed"}).json["sound"]
        self.assertEqual(changed["id"], sound["id"])
        self.assertEqual(changed["audioUrl"], sound["audioUrl"])
        other = self.app.test_client()
        headers = self.login(other, "bob")
        self.assertEqual(other.get(sound["audioUrl"]).status_code, 404)
        for method in ("PATCH", "DELETE"):
            response = other.open(PREFIX + path, method=method, headers=headers, json={"name": "Mine"})
            self.assertEqual(response.status_code, 404)
        self.assertNotIn(sound["id"], [
            item["id"] for item in other.get(PREFIX + "/api/sounds").json["sounds"]
        ])
        self.assertEqual(self.mutate("DELETE", path).status_code, 200)
        self.assertEqual(self.client.get(sound["audioUrl"]).status_code, 404)

    def test_source_replacement_preserves_ids_clears_previous_bytes(self):
        self.assertEqual(self.client.get(PREFIX + "/api/sounds").status_code, 200)
        result = self.upload(method="PATCH", path="/api/sounds/fart")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["sound"]["id"], "fart")
        result = self.mutate("PATCH", "/api/sounds/fart", json={
            "kind": "commons", "commonsTitle": "File:Door.ogg", "name": "Internet door",
        })
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["sound"]["id"], "fart")
        self.assertEqual(result.json["sound"]["kind"], "commons")
        self.assertEqual(self.client.get(PREFIX + "/api/sounds/fart/audio").status_code, 404)
        with self.engine.connect() as connection:
            row = connection.execute(select(schema.sounds).where(
                schema.sounds.c.owner_sub == "alice", schema.sounds.c.id == "fart",
            )).mappings().one()
            self.assertIsNone(row["audio"])
            self.assertIsNone(row["mime"])
            self.assertIsNone(row["builtin"])
        result = self.upload(method="PATCH", path="/api/sounds/fart")
        self.assertIsNone(result.json["sound"]["attribution"])
        self.assertEqual(self.client.get(result.json["sound"]["audioUrl"]).data, WAV)

    def test_recording_limits_and_mime_magic(self):
        valid = [
            (b"\x1a\x45\xdf\xa3\x01webm" + bytes(30), "audio/webm;codecs=opus", "audio/webm"),
            (b"OggS" + bytes(20) + b"OpusHead", "audio/ogg;codecs=opus", "audio/ogg"),
            (b"\0\0\0\x18ftypmp42" + bytes(20), "audio/mp4", "audio/mp4"),
            (b"ID3" + bytes(30), "audio/mpeg", "audio/mpeg"),
            (WAV, "audio/x-wav", "audio/wav"),
        ]
        for data, mime, expected in valid:
            with self.subTest(mime=mime):
                response = self.upload(data, mime)
                self.assertEqual(response.status_code, 201)
                self.assertEqual(self.client.get(response.json["sound"]["audioUrl"]).mimetype, expected)
        for data, mime in (
            (b"", "audio/wav"), (b"<script>alert(1)</script>", "audio/wav"),
            (WAV, "text/html"), (WAV, "audio/mp4"),
            (b"\x89PNG" + bytes(40), "audio/webm"),
            (WAV, "application/octet-stream"),
        ):
            self.assertEqual(self.upload(data, mime).status_code, 400)
        exact = WAV + bytes(store.MAX_RECORDING_BYTES - len(WAV))
        self.assertEqual(self.upload(exact).status_code, 201)
        self.assertEqual(self.upload(exact + b"x").status_code, 413)
        self.assertEqual(self.upload(exact + bytes(100000)).status_code, 413)

    def test_input_validation_and_limit_atomicity(self):
        for payload in ([], None, {}, {"name": 7}, {"name": " "}, {"name": "a" * 81},
                        {"name": "bad\nname"}, {"name": "a", "url": "https://evil.test"},
                        {"kind": "builtin", "name": "Fake"}, {"commonsTitle": 7}):
            response = self.mutate("POST", "/api/sounds", data=json.dumps(payload),
                                   content_type="application/json")
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.mutate("POST", "/api/sounds", data="{",
                                    content_type="application/json").status_code, 400)
        self.assertEqual(self.mutate("POST", "/api/sounds", data="x").status_code, 400)
        self.assertEqual(self.mutate("PATCH", "/api/sounds/fart", json={}).status_code, 400)
        store.list_sounds("alice")

        def create(_):
            try:
                store.create_sound("alice", dict(name="Concurrent", kind="recording",
                                                audio=WAV, mime="audio/wav"))
                return True
            except store.SoundLimit:
                return False

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(create, range(45)))
        self.assertEqual(sum(results), store.MAX_SOUNDS - len(store.DEFAULTS))
        self.assertEqual(len(store.list_sounds("alice")), 40)
        self.assertEqual(self.upload().status_code, 400)
        self.assertEqual(self.upload(method="PATCH", path="/api/sounds/fart").status_code, 200)
        self.assertEqual(self.mutate("DELETE", "/api/sounds/fart").status_code, 200)
        self.assertEqual(self.upload().status_code, 201)

    def test_concurrent_default_initialization(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            boards = list(pool.map(lambda _: store.list_sounds("first-visit"), range(16)))
        expected = [key for key, _ in store.DEFAULTS]
        for board in boards:
            self.assertEqual([row["id"] for row in board], expected)
        self.assertEqual(len(store.list_sounds("first-visit")), len(store.DEFAULTS))

    def test_search_and_canonical_save_attribution(self):
        result = self.client.get(PREFIX + "/api/search?q=door")
        self.assertEqual(result.status_code, 200)
        self.assert_private(result)
        sound = result.json["results"][0]
        self.assertEqual(sound["commonsTitle"], "File:Door.ogg")
        self.assertEqual(sound["name"], "Door slam")
        self.assertEqual(sound["attribution"]["artist"], "A & B; Original creator")
        self.assertEqual(sound["attribution"]["title"], "Door slam")
        self.assertEqual(sound["attribution"]["sourceUrl"],
                         "https://commons.wikimedia.org/wiki/File:Door.ogg")
        self.client.get(PREFIX + "/api/search?q=door")
        self.assertEqual(self.network.call_count, 1)
        response = self.commons_create()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.network.call_count, 2)
        self.assertEqual(response.json["sound"]["attribution"], sound["attribution"])
        args, kwargs = self.network.call_args
        self.assertEqual(args, (commons.API_URL,))
        self.assertEqual(kwargs["params"]["titles"], "File:Door.ogg")
        self.assertEqual(kwargs["timeout"], (3.05, 8))
        self.assertFalse(kwargs["allow_redirects"])
        self.assertTrue(kwargs["headers"]["User-Agent"])
        forged = self.mutate("POST", "/api/sounds", json={
            "name": "Forged", "kind": "commons", "commonsTitle": "File:Door.ogg",
            "audioUrl": "https://evil.test", "attribution": sound["attribution"],
        })
        self.assertEqual(forged.status_code, 400)
        self.assertEqual(self.client.get(PREFIX + "/api/search?q=" + "x" * 120).status_code, 200)

    def test_unsafe_or_nonfree_commons_metadata_is_refused(self):
        variants = []
        for field, value in (
            ("url", "https://evil.test/audio.ogg"),
            ("url", "http://upload.wikimedia.org/wikipedia/commons/a/ab/test.ogg"),
            ("url", "https://upload.wikimedia.org.evil.test/wikipedia/commons/test.ogg"),
            ("url", "https://upload.wikimedia.org/wikipedia/commons/test.ogg?redirect=evil"),
            ("mime", "text/html"), ("mime", []), ("mediatype", "VIDEO"),
        ):
            page = commons_page()
            page["imageinfo"][0][field] = value
            variants.append(page)
        for field, value in (
            ("LicenseShortName", "CC BY-NC 4.0"),
            ("LicenseUrl", "https://evil.test/cc-by-sa"),
            ("LicenseShortName", "All rights reserved"), ("Artist", ""),
        ):
            page = commons_page()
            page["imageinfo"][0]["extmetadata"][field]["value"] = value
            if field == "Artist":
                page["imageinfo"][0]["extmetadata"]["Attribution"]["value"] = ""
            variants.append(page)
        for page in variants:
            self.assertIsNone(commons._candidate(page))
            self.network.return_value = upstream([page])
            self.assertEqual(self.commons_create().status_code, 400)
        self.network.return_value = upstream([*variants, commons_page()])
        self.assertEqual(len(self.client.get(PREFIX + "/api/search?q=license").json["results"]), 1)
        for title in ("https://evil.test", "File:", "File:bad\nname", 42, None):
            self.assertEqual(self.mutate("POST", "/api/sounds", json={
                "name": "No", "kind": "commons", "commonsTitle": title,
            }).status_code, 400)

    def test_allowed_license_families(self):
        for short, url, code, copyrighted in (
            ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/", "cc-by-4.0", "True"),
            ("CC BY-SA 3.0", "https://creativecommons.org/licenses/by-sa/3.0/", "cc-by-sa-3.0", "True"),
            ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/", "cc-zero", "False"),
            ("Public domain", "", "pd", "False"),
        ):
            page = commons_page()
            metadata = page["imageinfo"][0]["extmetadata"]
            metadata.update({
                "LicenseShortName": {"value": short}, "LicenseUrl": {"value": url},
                "License": {"value": code}, "Copyrighted": {"value": copyrighted},
            })
            self.assertIsNotNone(commons._candidate(page))
        self.assertEqual(commons.plain('<script>bad()</script><b>Jane &amp; Joe</b>'), "Jane & Joe")
        tracked = commons_page()
        canonical_url = tracked["imageinfo"][0]["url"]
        tracked["imageinfo"][0]["url"] += (
            "?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"
        )
        self.assertEqual(commons._candidate(tracked)["audioUrl"], canonical_url)
        page = commons_page()
        page["imageinfo"][0]["extmetadata"]["Artist"]["value"] = "x" * 5000
        self.assertIsNone(commons._candidate(page))

    def test_commons_outages_bounded_payload_and_rate_limit(self):
        for response in (upstream(status=500), upstream(status=302),
                         upstream(raw=b"not json"), upstream(raw=b"[]" ),
                         upstream(raw=b"x" * (commons.MAX_RESPONSE_BYTES + 1))):
            self.network.return_value = response
            result = self.client.get(PREFIX + "/api/search?q=offline")
            self.assertEqual(result.status_code, 502)
            self.assertIsInstance(result.json["error"], str)
        self.network.side_effect = requests.Timeout("test timeout")
        self.assertEqual(self.client.get(PREFIX + "/api/search?q=timeout").status_code, 502)
        self.network.side_effect = None
        self.network.return_value = upstream(status=429)
        self.assertEqual(self.client.get(PREFIX + "/api/search?q=busy").status_code, 429)
        self.network.return_value = upstream()
        with commons._lock:
            commons._rates.clear()
            commons._global_window[:] = [0.0, 0]
        for _ in range(30):
            self.assertEqual(self.client.get(PREFIX + "/api/search?q=repeat").status_code, 200)
        response = self.client.get(PREFIX + "/api/search?q=repeat")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "60")
        for q in ("", "a", "x" * 121, "no%0A"):
            self.assertEqual(self.client.get(PREFIX + "/api/search?q=" + q).status_code, 400)

    def test_commons_concurrency_bound_and_malformed_metadata(self):
        acquired = 0
        try:
            for _ in range(4):
                self.assertTrue(commons._requests.acquire(blocking=False))
                acquired += 1
            response = self.client.get(PREFIX + "/api/search?q=door")
            self.assertEqual(response.status_code, 429)
            self.network.assert_not_called()
        finally:
            for _ in range(acquired):
                commons._requests.release()
        for malformed in (None, [], {}, {"ns": 6, "title": "File:a.wav", "imageinfo": []}):
            self.assertIsNone(commons._candidate(malformed))
        self.network.return_value = upstream(raw=b'{"query": {"pages": null}}')
        self.assertEqual(self.client.get(PREFIX + "/api/search?q=bad").status_code, 502)

    def test_database_outage_flags_and_json_errors(self):
        for exc in (RuntimeError("missing database"), OSError("offline"),
                    SQLAlchemyError("query failure")):
            with patch("db.get_engine", side_effect=exc):
                config = self.client.get(PREFIX + "/config")
                self.assertEqual(config.status_code, 200)
                self.assertFalse(config.json["storageEnabled"])
                self.assertTrue(config.json["authenticated"])
                self.assertTrue(config.json["searchEnabled"])
                self.assertEqual(self.client.get(PREFIX).status_code, 200)
                for method, path in (("GET", "/api/sounds"), ("DELETE", "/api/sounds/fart"),
                                     ("GET", "/api/sounds/fart/audio")):
                    result = self.mutate(method, path)
                    self.assertEqual(result.status_code, 503)
                    self.assertIsInstance(result.json["error"], str)
                    self.assert_private(result)
                self.assertEqual(self.upload().status_code, 503)
                self.assertEqual(self.client.get(PREFIX + "/api/search?q=door").status_code, 200)

    def test_reorder_sounds(self):
        created1 = self.upload(name="Second").json["sound"]
        created2 = self.upload(name="Third").json["sound"]
        sounds = self.client.get(PREFIX + "/api/sounds").json["sounds"]
        initial_ids = [s["id"] for s in sounds]
        self.assertEqual(len(initial_ids), 3)

        reversed_ids = list(reversed(initial_ids))
        res = self.mutate("PUT", "/api/sounds/reorder", json={"soundIds": reversed_ids})
        self.assertEqual(res.status_code, 200)
        reordered_ids = [s["id"] for s in res.json["sounds"]]
        self.assertEqual(reordered_ids, reversed_ids)

        fetched = self.client.get(PREFIX + "/api/sounds").json["sounds"]
        self.assertEqual([s["id"] for s in fetched], reversed_ids)

        # Reorder with POST also works
        res_post = self.mutate("POST", "/api/sounds/reorder", json={"soundIds": initial_ids})
        self.assertEqual(res_post.status_code, 200)
        self.assertEqual([s["id"] for s in res_post.json["sounds"]], initial_ids)

        # Invalid requests
        self.assertEqual(self.mutate("PUT", "/api/sounds/reorder", json={"soundIds": ["fart"]}).status_code, 400)
        self.assertEqual(self.mutate("PUT", "/api/sounds/reorder", json={"soundIds": ["non-existent", "b", "c"]}).status_code, 400)
        self.assertEqual(self.mutate("PUT", "/api/sounds/reorder", json={}).status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
