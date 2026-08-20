"""A task must be able to carry **any** file, and an old client must not notice.

**Dev-only.** Run it against a local app and the local Postgres::

    python app.py                                    # in another shell, e.g. PORT=9003
    python tools/check_masterbuilder_files.py http://127.0.0.1:9003

It creates tasks and removes them again, so point it at a development database only.

The bug this exists for: the Task builder could attach **images only**. `store.normalise_pictures`
rejected anything whose MIME type did not start with `image/`, and the file input carried
`accept="image/*"`, so a task about a voice memo or a specification PDF could not carry the one
thing it was about. Widening that is easy to get *almost* right, and the four ways it goes wrong are
each asserted below:

1. **The old field must keep working.** `pictures` is documented, and a client that still posts it
   must be accepted; `pictures` on the way *out* must stay images-only, or a reader written before
   this is handed an mp3 to render in an `<img>`.
2. **A browser does not always know the type.** It reports an empty type — or the generic
   `application/octet-stream`, which Chromium substitutes — for anything the OS has no association
   for, so both must fall through to the extension. Otherwise ordinary files land anonymous.
3. **The limits must be reachable.** Attachments travel base64 (4/3 larger) inside one JSON body
   that `app.py` caps at 32 MB, so a per-task total above ~24 MB could never be posted: Werkzeug
   would 413 first and the limit this app states would be one nobody can meet.
4. **A filename is not a path.** `../` and drive letters are stripped, because the name is echoed to
   a browser and may well be used to save the file.
"""

import base64
import json
import os
import sys
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:9003").rstrip("/") + "/masterbuilder"
TITLE = "FileAttachmentCheck"


def _token() -> str:
    """The API bearer token, from the environment or the repo-root ``.env``.

    Read here rather than required on the command line so the check runs against a local app that
    has a token configured without the operator pasting a secret into a shell history. An empty
    string is fine — a deployment with no token configured leaves the API open.
    """
    from_env = os.environ.get("MASTERBUILDER_API_TOKEN", "").strip()
    if from_env:
        return from_env
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    try:
        with open(os.path.join(root, ".env"), encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MASTERBUILDER_API_TOKEN="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


TOKEN = _token()

# A real 1x1 PNG, a plausible MP3 header, a minimal PDF, and bytes with no signature at all.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
MP3 = b"ID3\x03\x00\x00\x00\x00\x00\x00\xff\xfb\x90\x64" + b"\x00" * 512
PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
BLOB = b"arbitrary bytes with no known type\n" * 10

failures: list[str] = []
created: list[str] = []


def call(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Accept", "application/json")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"raw": raw[:200]}


def check(label: str, condition: bool, detail="") -> None:
    print(("  ok   " if condition else "  FAIL ") + label + (f" :: {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(label)


def data_url(mime: str, raw: bytes) -> str:
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def create(instruction: str, **extra):
    status, body = call(
        "POST",
        "/api/tasks",
        {"title": TITLE, "payload": {"app": TITLE, "instruction": instruction}, **extra},
    )
    if status == 201 and body.get("taskId"):
        created.append(body["taskId"])
    return status, body


print(f"MasterBuilder attachments — {BASE}\n")

print("limits are published")
status, cfg = call("GET", "/config")
check("/config answers", status == 200, status)
check("maxFiles is published", isinstance(cfg.get("maxFiles"), int), cfg.get("maxFiles"))
check("maxFileBytes is published", isinstance(cfg.get("maxFileBytes"), int), cfg.get("maxFileBytes"))
check(
    "maxTotalFileBytes is published",
    isinstance(cfg.get("maxTotalFileBytes"), int),
    cfg.get("maxTotalFileBytes"),
)
# The whole point of (3): a total above what the request cap allows is a limit nobody can reach.
# 32 MB request cap / (4/3 base64 inflation) leaves ~24 MB of decoded bytes, before the JSON around it.
check(
    "the per-task total fits inside the 32 MB request cap once base64-inflated",
    isinstance(cfg.get("maxTotalFileBytes"), int)
    and cfg["maxTotalFileBytes"] * 4 / 3 < 32 * 1024 * 1024,
    cfg.get("maxTotalFileBytes"),
)

print("\nany file type is carried")
status, task = create(
    "mixed attachments",
    files=[
        {"dataUrl": data_url("image/png", PNG), "filename": "shot.png"},
        {"dataUrl": data_url("audio/mpeg", MP3), "filename": "memo.mp3"},
        {"dataUrl": data_url("application/pdf", PDF), "filename": "spec.pdf"},
    ],
)
check("a task with an image, an mp3 and a pdf is created", status == 201, task)
if status != 201:
    print("\ncannot continue without a task")
    sys.exit(1)

status, body = call("GET", f"/api/tasks/{task['taskId']}")
got = body["task"]["files"]
check("all three come back", len(got) == 3, got)
check(
    "in the order they were attached",
    [f["filename"] for f in got] == ["shot.png", "memo.mp3", "spec.pdf"],
    [f["filename"] for f in got],
)
check("the mp3 kept its type", got[1]["mimeType"] == "audio/mpeg", got[1]["mimeType"])
check("the pdf kept its type", got[2]["mimeType"] == "application/pdf", got[2]["mimeType"])
check(
    "the bytes survive the round trip",
    base64.b64decode(got[1]["dataUrl"].split(",", 1)[1]) == MP3,
)
check(
    "each reports its decoded size",
    [f["sizeBytes"] for f in got] == [len(PNG), len(MP3), len(PDF)],
    [f["sizeBytes"] for f in got],
)

print("\nthe old shape still works (1)")
check(
    "`pictures` on the way out is the image subset only",
    [f["filename"] for f in body["task"]["pictures"]] == ["shot.png"],
    body["task"]["pictures"],
)
status, legacy = create("legacy client", pictures=[data_url("image/png", PNG)])
check("a client still posting `pictures` is accepted", status == 201, legacy)
check(
    "...and gets both shapes back",
    status == 201 and len(legacy.get("files", [])) == 1 and len(legacy.get("pictures", [])) == 1,
    legacy.get("files"),
)

print("\nan unknown type is named from the extension (2)")
status, typed = create(
    "typeless files",
    files=[
        {"dataUrl": "data:;base64," + base64.b64encode(BLOB).decode(), "filename": "notes.md"},
        {"dataUrl": data_url("application/octet-stream", BLOB), "filename": "voice.m4a"},
    ],
)
check("a file with no type at all is accepted", status == 201, typed)
if status == 201:
    kinds = [f["mimeType"] for f in typed["files"]]
    check("an empty type falls through to the extension", kinds[0] == "text/markdown", kinds)
    check(
        "the generic octet-stream a browser substitutes does too",
        kinds[1] == "audio/mp4",
        kinds,
    )

print("\na filename is a name, not a path (4)")
status, pathy = create(
    "path traversal",
    files=[{"dataUrl": data_url("image/png", PNG), "filename": "../../etc/passwd.png"}],
)
check(
    "any directory part is stripped",
    status == 201 and pathy["files"][0]["filename"] == "passwd.png",
    pathy.get("files"),
)

print("\nthe limits are enforced (3)")
status, err = create("too many", files=[data_url("image/png", PNG)] * (cfg["maxFiles"] + 1))
check("too many files is a 400", status == 400, (status, err))
status, err = create(
    "over per-file",
    files=[data_url("audio/mpeg", b"\x00" * (cfg["maxFileBytes"] + 1024))],
)
check("an oversize file is a 400", status == 400, (status, err))
half = cfg["maxTotalFileBytes"] // 2 + 1024 * 1024
status, err = create(
    "over the task total",
    files=[data_url("audio/mpeg", b"\x00" * half), data_url("audio/mpeg", b"\x00" * half)],
)
check(
    "over the per-task total is refused (400 here, or 413 from the request cap)",
    status in (400, 413),
    (status, err),
)
status, err = create("not base64", files=["data:text/plain,hello"])
check("a non-base64 data URL is a 400", status == 400, (status, err))
status, err = create("not a data url", files=["https://example.com/x.png"])
check("a plain URL is a 400, not a fetch", status == 400, (status, err))

# Leave the queue as it was found.
if created:
    call("POST", "/api/tasks/bulk", {"taskIds": created, "action": "remove"})
    print(f"\ncleaned up {len(created)} task(s)")

print()
if failures:
    print("FAIL")
    for line in failures:
        print("  -", line)
    sys.exit(1)
print("All checks passed.")
