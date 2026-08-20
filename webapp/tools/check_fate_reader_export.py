"""Prove that /api/share-email attaches the same PDF /api/export-pdf hands back.

Run from ``webapp/``:  python tools\check_fate_reader_export.py

It is a check, not a unit test: the platform has no test runner, and the property that matters here
is a cross-route one — "the file a reader downloads and the file a reader is emailed are the same
bytes from the same pipeline" — which only exists once both routes have actually run.

``mailer.send`` is replaced for the duration, so nothing is delivered and no ACS resource is touched.
That is deliberate: the thing under test is the attachment the route builds, and putting a real send
in the way of it would make a mail outage look like a broken export.
"""

from __future__ import annotations

import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as webapp  # noqa: E402
from fate_reader import api as fr_api, mailer, pdf  # noqa: E402

BIRTH = {"day": 6, "month": 5, "year": 1987, "hour": 10, "gender": "nữ",
         "lang": "vi", "viewYear": 2026}


def main() -> int:
    if not pdf.is_available():
        print("SKIP: the PDF renderer is unavailable here")
        return 0

    client = webapp.app.test_client()

    cast = client.post("/fate_reader/api/chart", json=BIRTH)
    assert cast.status_code == 200, cast.get_data(as_text=True)[:400]
    chart = cast.get_json()["chart"]
    print("chart cast OK")

    # 1. The download path still produces a PDF after the builder was extracted.
    doc = {"title": "Lá số của bạn", "subtitle": "Nữ · 6/5/1987", "note": "ghi chú",
           "noteLabel": "Lời nhắn", "sections": [], "chartData": chart, "lang": "vi"}
    got = client.post("/fate_reader/api/export-pdf", json=doc)
    assert got.status_code == 200, got.get_data(as_text=True)[:400]
    assert got.mimetype == "application/pdf", got.mimetype
    blob = got.data
    assert blob.startswith(b"%PDF"), blob[:16]
    print(f"export-pdf OK: {len(blob)} bytes, framework={got.headers.get('X-Fate-Reader-Framework')}")

    # 2. The email carries that same document as a file.
    captured: dict = {}

    def fake_send(to, subject, html, text, attachments=None):
        captured.update(to=to, subject=subject, html=html, text=text,
                        attachments=attachments or [])
        return "test-message-id"

    real_send = mailer.send
    mailer.send = fake_send
    try:
        sent = client.post("/fate_reader/api/share-email", json={
            "to": "reader@example.com", "subject": "Lá số", "html": "<p>tóm tắt</p>",
            "text": "tóm tắt", "attachPdf": True, "chartData": chart,
            "pdfName": "fate-reader-1987-05-06.pdf", "lang": "vi",
        })
    finally:
        mailer.send = real_send

    assert sent.status_code == 200, sent.get_data(as_text=True)[:400]
    body = sent.get_json()
    assert body.get("ok") is True, body
    assert body.get("pdfAttached") is True, body
    attachments = captured.get("attachments") or []
    assert len(attachments) == 1, attachments
    one = attachments[0]
    assert one["contentType"] == "application/pdf", one["contentType"]
    assert one["name"] == "fate-reader-1987-05-06.pdf", one["name"]
    attached = base64.b64decode(one["contentInBase64"])
    assert attached.startswith(b"%PDF"), attached[:16]
    print(f"share-email OK: attached {len(attached)} bytes as {one['name']}")

    # Byte equality is not asserted — the report embeds a build timestamp, so two composes of the
    # same chart differ in a handful of bytes. What must hold is that the attachment is a real PDF of
    # the same order of size, i.e. the whole document and not an envelope with nothing in it.
    ratio = len(attached) / max(len(blob), 1)
    assert 0.9 < ratio < 1.1, f"attachment {len(attached)} vs download {len(blob)}"
    print(f"same document: attachment/download size ratio {ratio:.3f}")

    # 3. A reader with no PDF renderer still gets their email — the capability disables only itself.
    was_available = pdf.is_available
    pdf.is_available = lambda: False
    captured.clear()
    mailer.send = fake_send
    try:
        degraded = client.post("/fate_reader/api/share-email", json={
            "to": "reader@example.com", "html": "<p>tóm tắt</p>", "attachPdf": True,
            "chartData": chart, "lang": "vi",
        })
    finally:
        mailer.send = real_send
        pdf.is_available = was_available
    assert degraded.status_code == 200, degraded.get_data(as_text=True)[:400]
    degraded_body = degraded.get_json()
    assert degraded_body.get("ok") is True, degraded_body
    assert degraded_body.get("pdfAttached") is False, degraded_body
    assert degraded_body.get("pdfError"), degraded_body
    assert not (captured.get("attachments") or []), captured.get("attachments")
    print("degrades OK: no renderer -> mail still sent, pdfAttached=false")

    # 4. A bad recipient is still rejected before anything is composed.
    bad = client.post("/fate_reader/api/share-email", json={
        "to": "not-an-email", "html": "<p>x</p>", "attachPdf": True,
        "chartData": chart, "lang": "vi",
    })
    assert bad.status_code == 400, bad.status_code
    print("validation OK: bad address -> 400, nothing composed")

    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
