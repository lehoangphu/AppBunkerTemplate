"""Check the Prank Sound page, registry entry, manifest, and sound definitions."""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import app  # noqa: E402
from registry import SUB_APPS  # noqa: E402


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> None:
    app.testing = True
    client = app.test_client()

    page = client.get("/prank_sound")
    require(page.status_code == 200, "GET /prank_sound must return 200")
    require(client.get("/prank_sound/").status_code == 200, "trailing slash must serve without redirect")
    html = page.get_data(as_text=True)
    require(html.count('class="ps-sound"') == 7, "page must expose seven square sound buttons")
    for sound in ("fart", "break", "horn", "footsteps", "keys", "phone", "chair"):
        require(f'data-sound="{sound}"' in html, f"missing {sound} sound button")
    require('data-sound="knock"' not in html, "door knock sound must be excluded")
    require(html.count('class="ps-shard"') == 8, "breaking glass must render eight visual shards")
    require("prank_sound.js" in html and "prank_sound.css" in html, "page assets are not wired")
    require("soundboard.js" in html, "private soundboard editor is not wired")
    for control in ("ps-add", "ps-manage", "ps-editor", "ps-record", "ps-search", "ps-save", "ps-delete"):
        require(f'id="{control}"' in html, f"missing editor control {control}")
    require('data-theme", theme' in html, "Clawpilot theme detection is missing")

    entry = next((item for item in SUB_APPS if item.url == "/prank_sound"), None)
    require(entry is not None, "Prank Sound is missing from the registry")
    require(entry.owner == "patrick.lebao@gmail.com", "registry owner does not match task owner")

    manifest = client.get("/prank_sound/manifest.webmanifest")
    require(manifest.status_code == 200, "Prank Sound manifest must return 200")
    data = manifest.get_json()
    require(data["name"] == "Prank Sound", "manifest name is wrong")
    require(data["scope"] == "/prank_sound/", "manifest scope is wrong")
    require(data["icons"][0]["src"].startswith("/static/icons/prank_sound/"), "icon path is wrong")

    health = client.get("/health")
    require(health.status_code == 200, "health endpoint regressed")
    require(health.get_json()["apps"] == len(SUB_APPS), "health app count is stale")

    js_path = os.path.join(ROOT, "prank_sound", "static", "js", "prank_sound.js")
    with open(js_path, encoding="utf-8") as handle:
        script = handle.read()
    for function_name in (
        "playFart",
        "playBreaking",
        "playHorn",
        "playFootsteps",
        "playKeys",
        "playPhone",
        "playChair",
    ):
        require(f"function {function_name}" in script, f"missing {function_name} synthesizer")
    require("createOscillator" in script and "createBufferSource" in script, "sounds are not generated")
    require("createDynamicsCompressor" in script, "breaking glass needs controlled layered dynamics")
    require("createStereoPanner" in script, "breaking shards need stereo placement")
    require("shardFrequencies" in script and "noiseImpact" in script, "glass layers are incomplete")
    require("void button.offsetWidth" in script, "rapid replay must restart the shatter animation")
    require('button.dataset.shattering = "true"' in script, "visual shatter cue is not triggered")

    print("Prank Sound check passed: route, tiles, registry, manifest, health, and synthesis.")


if __name__ == "__main__":
    main()
