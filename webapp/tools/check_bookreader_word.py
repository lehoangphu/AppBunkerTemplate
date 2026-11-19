"""Book Reader Word upload contract check.

Run from the repository root:

    python webapp\\tools\\check_bookreader_word.py

The fixtures are built in memory. This keeps the check deterministic and avoids committing an
opaque binary Word file merely to exercise the documented piece-table mechanics.
"""

from __future__ import annotations

import io
import struct
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bookreader import bp, extract  # noqa: E402


FAILURES: list[str] = []
TRANSITIONAL_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
STRICT_W_NS = "http://purl.oclc.org/ooxml/wordprocessingml/main"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  PASS  " if ok else "  FAIL  ") + name + (f" :: {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def docx_fixture(*, strict: bool = False) -> bytes:
    document = """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
 xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
 xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">
  <w:body>
    <w:p><w:pPr><w:pStyle w:val="BookPart"/></w:pPr><w:r><w:t>First chapter</w:t></w:r></w:p>
    <w:p><w:r><w:t>Hello </w:t></w:r><w:r><w:t>from DOCX.</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="BodyWithOutline"/></w:pPr><w:r><w:t>Ordinary body.</w:t></w:r></w:p>
    <w:p>
      <w:r><w:t>Before</w:t></w:r>
      <w:r><w:txbxContent><w:p><w:r><w:t>Box text</w:t></w:r></w:p></w:txbxContent></w:r>
      <w:r><w:t>After</w:t></w:r>
    </w:p>
    <mc:AlternateContent>
      <mc:Choice Requires="wps"><w:p><w:r><w:t>Choice-only text</w:t></w:r></w:p></mc:Choice>
      <mc:Fallback><w:p><w:r><w:t>Compatible text</w:t></w:r></w:p></mc:Fallback>
    </mc:AlternateContent>
    <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Table prose</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
    <w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Second chapter</w:t></w:r></w:p>
    <w:p><w:r><w:t>More prose.</w:t></w:r></w:p>
  </w:body>
</w:document>"""
    styles = """<?xml version="1.0" encoding="UTF-8"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="BookPart">
    <w:name w:val="Book Part"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="BodyWithOutline">
    <w:name w:val="Body with outline"/><w:pPr><w:outlineLvl w:val="9"/></w:pPr>
  </w:style>
</w:styles>"""
    core = """<?xml version="1.0" encoding="UTF-8"?>
<cp:coreProperties
 xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:title>Fixture title</dc:title><dc:creator>Fixture author</dc:creator>
</cp:coreProperties>"""
    if strict:
        document = document.replace(TRANSITIONAL_W_NS, STRICT_W_NS)
        styles = styles.replace(TRANSITIONAL_W_NS, STRICT_W_NS)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", document)
        archive.writestr("word/styles.xml", styles)
        archive.writestr("docProps/core.xml", core)
    return output.getvalue()


def binary_doc_streams(
    text: str,
    *,
    encoding: str = "cp1252",
    lid: int = 0x0409,
    lid_fe: int = 0,
) -> tuple[bytes, bytes]:
    encoded = text.encode(encoding)
    word = bytearray(1024 + len(encoded))
    struct.pack_into("<H", word, 0, 0xA5EC)
    struct.pack_into("<H", word, 0x06, lid)
    if lid_fe:
        struct.pack_into("<H", word, 0x0A, 0x4000)
        struct.pack_into("<H", word, 0x3C, lid_fe)
    struct.pack_into("<I", word, 0x4C, len(text))
    struct.pack_into("<H", word, 0x98, 34)

    text_offset = 768
    word[text_offset : text_offset + len(encoded)] = encoded
    plc = bytearray(16)
    struct.pack_into("<II", plc, 0, 0, len(text))
    struct.pack_into("<I", plc, 10, 0x40000000 | (text_offset * 2))
    clx = b"\x02" + struct.pack("<I", len(plc)) + plc

    table_offset = 64
    table = bytearray(table_offset + len(clx))
    table[table_offset:] = clx
    struct.pack_into("<II", word, 0x9A + 33 * 8, table_offset, len(clx))
    return bytes(word), bytes(table)


def corrupt_docx_fixture(raw: bytes, member: str = "word/document.xml") -> bytes:
    broken = bytearray(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        info = archive.getinfo(member)
    name_length = struct.unpack_from("<H", broken, info.header_offset + 26)[0]
    extra_length = struct.unpack_from("<H", broken, info.header_offset + 28)[0]
    data_offset = info.header_offset + 30 + name_length + extra_length
    broken[data_offset : data_offset + min(info.compress_size, 8)] = b"\xff" * min(
        info.compress_size, 8
    )
    return bytes(broken)


def crowded_docx_fixture(*, falsify_count: bool = False) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
        for index in range(extract.MAX_DOCX_ZIP_ENTRIES):
            archive.writestr(f"empty/{index}", "")
    raw = bytearray(output.getvalue())
    if falsify_count:
        eocd = raw.rfind(b"PK\x05\x06")
        struct.pack_into("<HH", raw, eocd + 8, 1, 1)
    return bytes(raw)


def crowded_epub_fixture() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("mimetype", "application/epub+zip")
        for index in range(extract.MAX_EPUB_ZIP_ENTRIES):
            archive.writestr(f"empty/{index}", "")
    return output.getvalue()


def oversized_epub_container_fixture() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr(
            "META-INF/container.xml",
            b"x" * (extract.MAX_EPUB_CONTAINER_BYTES + 1),
        )
    return output.getvalue()


def main() -> int:
    print("\n1. DOCX is identified from either its extension or its bytes")
    raw = docx_fixture()
    check("the picker extensions include DOCX", extract.is_supported("book.docx"))
    check("the bytes sniff as DOCX without a useful name", extract.sniff_format(raw) == "docx")

    print("\n2. DOCX prose, metadata and chapter styles survive extraction")
    parsed = extract.extract(raw, "upload.bin")
    check("the detected format wins over the filename", parsed["format"] == "docx")
    check("core title is returned", parsed["title"] == "Fixture title", parsed["title"])
    check("core author is returned", parsed["author"] == "Fixture author", parsed["author"])
    check(
        "built-in and outline-level styles create chapters",
        [section["title"] for section in parsed["sections"]]
        == ["First chapter", "Second chapter"],
        repr(parsed["sections"]),
    )
    positions = [
        parsed["text"].index(value)
        for value in (
            "from DOCX.",
            "Ordinary body.",
            "Box text",
            "Compatible text",
            "Table prose",
        )
    ]
    check("table and text-box text remain in document order", positions == sorted(positions))
    check(
        "text boxes remain between surrounding paragraph text",
        "Before\n\nBox text\n\nAfter" in parsed["text"],
        repr(parsed["sections"]),
    )
    check("outline level 9 remains body text", "Ordinary body." in parsed["sections"][0]["text"])
    check("text-box prose is extracted once", parsed["text"].count("Box text") == 1)
    check(
        "the OOXML compatibility fallback is extracted once",
        parsed["text"].count("Compatible text") == 1
        and "Choice-only text" not in parsed["text"],
    )
    strict = extract.extract(docx_fixture(strict=True), "strict.docx")
    check(
        "strict OOXML namespaces preserve prose and headings",
        "Hello from DOCX." in strict["text"]
        and [section["title"] for section in strict["sections"]]
        == ["First chapter", "Second chapter"],
    )

    print("\n3. DOCX structural and compression guards reject hostile input")
    try:
        extract._parse_xml_bounded(b"<root><a/><b/><c/></root>", 3, "too complex")
    except extract.ExtractError as exc:
        check("the XML node ceiling is enforced", str(exc) == "too complex", str(exc))
    else:
        check("the XML node ceiling is enforced", False)

    broken = bytearray(raw)
    local = broken.find(b"PK\x03\x04")
    central = broken.find(b"PK\x01\x02")
    while local >= 0:
        name_length = struct.unpack_from("<H", broken, local + 26)[0]
        name = bytes(broken[local + 30 : local + 30 + name_length])
        if name == b"word/document.xml":
            struct.pack_into("<H", broken, local + 8, 99)
            break
        local = broken.find(b"PK\x03\x04", local + 4)
    while central >= 0:
        name_length = struct.unpack_from("<H", broken, central + 28)[0]
        name = bytes(broken[central + 46 : central + 46 + name_length])
        if name == b"word/document.xml":
            struct.pack_into("<H", broken, central + 10, 99)
            break
        central = broken.find(b"PK\x01\x02", central + 4)
    try:
        extract.extract(bytes(broken), "broken.docx")
    except extract.ExtractError:
        check("unsupported ZIP compression is a controlled extraction error", True)
    else:
        check("unsupported ZIP compression is a controlled extraction error", False)
    try:
        extract.extract(crowded_docx_fixture(), "crowded.docx")
    except extract.ExtractError:
        check("oversized ZIP directories are rejected before member parsing", True)
    else:
        check("oversized ZIP directories are rejected before member parsing", False)
    try:
        extract.extract(crowded_docx_fixture(falsify_count=True), "crowded.docx")
    except extract.ExtractError:
        check("a forged ZIP entry count cannot bypass the directory ceiling", True)
    else:
        check("a forged ZIP entry count cannot bypass the directory ceiling", False)
    try:
        extract.extract(crowded_epub_fixture(), "crowded.epub")
    except extract.ExtractError:
        check("EPUB directories are bounded before Python opens the ZIP", True)
    else:
        check("EPUB directories are bounded before Python opens the ZIP", False)
    try:
        extract.extract(oversized_epub_container_fixture(), "oversized.epub")
    except extract.ExtractError:
        check("EPUB container XML is bounded while decompressing", True)
    else:
        check("EPUB container XML is bounded while decompressing", False)

    app = Flask(__name__)
    app.register_blueprint(bp)
    app.config["TESTING"] = True
    with patch("bookreader.api.auth.is_configured", return_value=False):
        response = app.test_client().post(
            "/bookreader/upload",
            data={"file": (io.BytesIO(corrupt_docx_fixture(raw)), "broken.docx")},
            content_type="multipart/form-data",
        )
    check(
        "corrupt deflate data returns a controlled upload error",
        response.status_code == 422,
        response.get_data(as_text=True),
    )
    degraded = extract.extract(
        corrupt_docx_fixture(raw, "word/styles.xml"),
        "broken-styles.docx",
    )
    check(
        "corrupt optional styles degrade without losing prose",
        "Hello from DOCX." in degraded["text"],
    )

    deeply_nested = ElementTree.fromstring(
        f'<w:p xmlns:w="{extract._W_NS[1:-1]}">'
        + "<w:r>" * 1_100
        + "<w:t>Deep text</w:t>"
        + "</w:r>" * 1_100
        + "</w:p>"
    )
    check(
        "deep paragraph markup is traversed without recursion",
        extract._docx_paragraph_text(deeply_nested) == "Deep text",
    )

    print("\n4. Legacy Word piece tables decode prose without exposing field instructions")
    word, table = binary_doc_streams(
        "Chapter 1\rBefore \x13HYPERLINK \"https://example.test\"\x14visible link\x15 after."
    )
    text = extract._doc_piece_text(word, table)
    check("compressed Word text is decoded", "Before visible link after." in text, repr(text))
    check("field instructions are hidden", "HYPERLINK" not in text, repr(text))
    check("the legacy extension is accepted", extract.is_supported("book.doc"))
    russian = "\u041f\u0440\u0438\u0432\u0435\u0442 \u043c\u0438\u0440"
    word, table = binary_doc_streams(russian, encoding="cp1251", lid=0x0419)
    check(
        "the document language selects Cyrillic decoding",
        extract._doc_piece_text(word, table) == russian,
    )
    vietnamese = "\u0110oc sach"
    word, table = binary_doc_streams(
        vietnamese,
        encoding="cp1258",
        lid=0x0409,
        lid_fe=0x042A,
    )
    check(
        "the Far East language override selects Vietnamese decoding",
        extract._doc_piece_text(word, table) == vietnamese,
    )
    nested_fields = "\x13\x14" * 10_000 + "visible" + "\x15" * 10_000
    check(
        "deeply nested legacy Word fields are cleaned in linear time",
        extract._clean_doc_text(nested_fields) == "visible",
    )
    piece_count = extract.MAX_DOC_PIECES + 1
    plc_size = 4 + piece_count * 12
    oversized_word = bytearray(0x1AA)
    struct.pack_into("<H", oversized_word, 0, 0xA5EC)
    struct.pack_into("<I", oversized_word, 0x4C, 1)
    struct.pack_into("<H", oversized_word, 0x98, 34)
    struct.pack_into("<II", oversized_word, 0x9A + 33 * 8, 0, 5 + plc_size)
    oversized_table = bytearray(5 + plc_size)
    oversized_table[0] = 0x02
    struct.pack_into("<I", oversized_table, 1, plc_size)
    try:
        extract._doc_piece_text(bytes(oversized_word), bytes(oversized_table))
    except extract.ExtractError:
        check("oversized legacy Word piece tables are rejected", True)
    else:
        check("oversized legacy Word piece tables are rejected", False)

    print("\n5. The page and API advertise both Word formats")
    template = (ROOT / "bookreader/templates/bookreader/index.html").read_text(encoding="utf-8")
    api = (ROOT / "bookreader/api.py").read_text(encoding="utf-8")
    check("the picker accepts .doc", ".doc," in template)
    check("the picker accepts .docx", ".docx," in template)
    check("the rejection names Word", "EPUB, PDF, Word or text" in api)

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed: {', '.join(FAILURES)}")
        return 1
    print("\nAll Book Reader Word checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
