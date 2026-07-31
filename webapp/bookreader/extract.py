"""Turn an uploaded book file into plain text.

Three formats, three very different problems:

* **TXT** — only needs decoding, defensively, because "plain text" arrives in every encoding.
* **EPUB** — a ZIP of XHTML. The standard library covers it: read ``META-INF/container.xml`` to find
  the OPF package, read the OPF for the reading order (the *spine*) and the metadata, then strip the
  tags. No dependency is needed, and adding one would not make it more correct.
* **PDF** — needs ``pypdf``. A PDF has no notion of paragraphs, so extracted lines are re-joined
  (see :func:`_reflow`) or every line break would become a narration pause.

Extraction never raises for a merely disappointing file: a scanned PDF with no text layer returns an
empty string, and the API turns that into a clear ``422`` rather than storing a silent, empty book.
"""

from __future__ import annotations

import html
import io
import posixpath
import re
import unicodedata
import zipfile
from xml.etree import ElementTree

TEXT_EXTENSIONS = {".txt", ".text", ".md", ".markdown"}
EPUB_EXTENSIONS = {".epub"}
PDF_EXTENSIONS = {".pdf"}

SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | EPUB_EXTENSIONS | PDF_EXTENSIONS

# Tags whose content is markup, not prose — dropped wholesale before stripping the rest.
_DROP_TAGS = re.compile(r"(?is)<(script|style|head)\b.*?</\1\s*>")
# Tags that end a paragraph. Everything else becomes a space, so words never fuse together.
_BREAK_TAGS = re.compile(r"(?i)</?(p|div|br|li|tr|h[1-6]|section|article|blockquote)\b[^>]*>")
_ANY_TAG = re.compile(r"<[^>]+>")

_OPF_NS = "{http://www.idpf.org/2007/opf}"
_DC_NS = "{http://purl.org/dc/elements/1.1/}"
_CONTAINER_NS = "{urn:oasis:names:tc:opendocument:xmlns:container}"

# An EPUB is a ZIP, so the upload limit bounds only the *compressed* size. Deflate reaches roughly
# 1000:1 on repetitive input, which makes a 200 KB upload capable of decompressing to hundreds of
# megabytes and OOM-killing the worker — taking every other app on the instance with it. So every
# member is read through a hard ceiling rather than trusting the archive's declared sizes, which the
# uploader controls. Both budgets sit far above any real book and far below what hurts: a whole
# book's markup is single-digit megabytes, and an OPF package document is a few kilobytes.
MAX_EPUB_MARKUP_BYTES = 32 * 1024 * 1024
MAX_EPUB_OPF_BYTES = 4 * 1024 * 1024
# The same reasoning for PDF: content streams are Flate-compressed, so extracted text is not bounded
# by the file size either. Above this a book is truncated rather than refused, because unlike a zip
# bomb an enormous PDF is usually just an enormous PDF.
MAX_PDF_TEXT_CHARS = 8_000_000


class ExtractError(RuntimeError):
    """Raised when a file cannot be read at all, as opposed to merely holding no text."""


def extension_of(filename: str) -> str:
    name = (filename or "").strip().lower()
    dot = name.rfind(".")
    return name[dot:] if dot != -1 else ""


def is_supported(filename: str) -> bool:
    return extension_of(filename) in SUPPORTED_EXTENSIONS


def sniff_format(raw: bytes) -> str:
    """The format implied by the file's own bytes, or "" if they say nothing useful.

    A phone does not always hand over a helpful filename — iOS in particular can supply a name with
    no extension, or one the picker invented. EPUB and PDF both start with unambiguous magic, so the
    content can be trusted over the name. Text is deliberately not sniffed: "decodes as UTF-8" is
    true of almost any file and would turn a broken upload into a book of mojibake.
    """
    if raw.startswith(b"%PDF-"):
        return "pdf"
    if raw.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                names = set(archive.namelist())
                if "META-INF/container.xml" in names:
                    return "epub"
                if "mimetype" in names:
                    declared = _read_bounded(archive, "mimetype", 128).strip()
                    if declared == b"application/epub+zip":
                        return "epub"
        except (zipfile.BadZipFile, OSError, KeyError, ExtractError):
            return ""
    return ""


def format_of(filename: str) -> str:
    ext = extension_of(filename)
    if ext in EPUB_EXTENSIONS:
        return "epub"
    if ext in PDF_EXTENSIONS:
        return "pdf"
    return "txt"


def _decode(raw: bytes) -> str:
    """Decode bytes that claim to be text, honouring a BOM and never raising."""
    for bom, encoding in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if raw.startswith(bom):
            try:
                return raw.decode(encoding)
            except (UnicodeDecodeError, LookupError):
                break
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def normalise(text: str) -> str:
    """Collapse the whitespace zoo into plain paragraphs separated by blank lines."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    # Soft and non-printing characters that survive extraction and would be spoken as nothing.
    text = re.sub(r"[\u00ad\u200b-\u200d\ufeff]", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _strip_markup(markup: str) -> str:
    markup = _DROP_TAGS.sub(" ", markup)
    markup = _BREAK_TAGS.sub("\n", markup)
    markup = _ANY_TAG.sub(" ", markup)
    return normalise(html.unescape(markup))


def _epub_opf_path(archive: zipfile.ZipFile) -> str | None:
    try:
        container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
    except (KeyError, ElementTree.ParseError):
        return None
    for element in container.iter(f"{_CONTAINER_NS}rootfile"):
        path = element.get("full-path")
        if path:
            return path
    # Some producers omit the namespace; fall back to any rootfile element.
    for element in container.iter():
        if element.tag.endswith("rootfile") and element.get("full-path"):
            return element.get("full-path")
    return None


def _epub_metadata(root: ElementTree.Element) -> tuple[str, str]:
    def first(tag: str) -> str:
        for element in root.iter(f"{_DC_NS}{tag}"):
            if element.text and element.text.strip():
                return element.text.strip()
        return ""

    return first("title"), first("creator")


def _read_bounded(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    """Read one ZIP member, refusing to allocate more than ``limit`` bytes.

    ``ZipFile.read`` decompresses a whole member into memory in one go, and the sizes recorded in
    the archive directory come from whoever built the file — so the ceiling has to be enforced on
    the decompressed stream itself, not on what the archive claims.
    """
    with archive.open(name) as member:
        data = member.read(limit + 1)
    if len(data) > limit:
        raise ExtractError("That EPUB is too large to read.")
    return data


def _extract_epub(raw: bytes) -> tuple[str, str, str]:
    """Returns (text, title, author). Reads the spine so chapters come out in reading order."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except (zipfile.BadZipFile, OSError) as exc:
        raise ExtractError("That EPUB could not be opened.") from exc

    with archive:
        opf_path = _epub_opf_path(archive)
        title = author = ""
        hrefs: list[str] = []

        if opf_path:
            try:
                package = ElementTree.fromstring(
                    _read_bounded(archive, opf_path, MAX_EPUB_OPF_BYTES)
                )
            # A missing or malformed OPF is survivable — fall back to scanning the archive. An
            # oversized one is not: ExtractError is deliberately left to propagate, because a real
            # package document is a few kilobytes and anything near the ceiling is an attack.
            except (KeyError, OSError, ElementTree.ParseError):
                package = None

            if package is not None:
                title, author = _epub_metadata(package)
                base = posixpath.dirname(opf_path)
                manifest = {
                    item.get("id"): item.get("href")
                    for item in package.iter(f"{_OPF_NS}item")
                    if item.get("id") and item.get("href")
                }
                for ref in package.iter(f"{_OPF_NS}itemref"):
                    href = manifest.get(ref.get("idref"))
                    if href:
                        hrefs.append(posixpath.normpath(posixpath.join(base, href)))

        if not hrefs:
            # No usable spine — fall back to every document in archive order.
            hrefs = [
                name
                for name in archive.namelist()
                if name.lower().endswith((".xhtml", ".html", ".htm"))
            ]

        parts: list[str] = []
        budget = MAX_EPUB_MARKUP_BYTES
        for href in hrefs:
            try:
                markup = _read_bounded(archive, href, budget)
            except (KeyError, OSError):
                continue
            budget -= len(markup)
            chunk = _strip_markup(_decode(markup))
            if chunk:
                parts.append(chunk)

    return normalise("\n\n".join(parts)), title, author


def _reflow(page: str) -> str:
    """Re-join PDF line breaks into paragraphs.

    A PDF stores positioned glyphs, so extraction emits one line per *visual* line. Narrating that
    verbatim would pause every eight words. Lines are joined unless the break looks deliberate — a
    blank line, or a line that ends a sentence and is followed by an obvious new start.
    """
    page = page.replace("\r\n", "\n").replace("\r", "\n")
    # A word split across lines with a hyphen is one word.
    page = re.sub(r"(\w)-\n(\w)", r"\1\2", page)

    out: list[str] = []
    for paragraph in re.split(r"\n\s*\n", page):
        lines = [line.strip() for line in paragraph.split("\n") if line.strip()]
        if not lines:
            continue
        joined = lines[0]
        for line in lines[1:]:
            if re.search(r"[.!?:;\"'\u201d\u2019)]$", joined) and re.match(r"[A-Z\u201c\u2018(]", line):
                joined += "\n" + line
            else:
                joined += " " + line
        out.append(joined)
    return "\n\n".join(out)


def _extract_pdf(raw: bytes) -> tuple[str, str, str]:
    """Returns (text, title, author). Empty text means a scanned PDF with no text layer."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dependency is declared in requirements.txt
        raise ExtractError("PDF support is not installed on the server.") from exc

    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # noqa: BLE001 — any failure here means the same thing
                raise ExtractError("That PDF is password protected.") from exc

        pages: list[str] = []
        kept = 0
        for page in reader.pages:
            if kept >= MAX_PDF_TEXT_CHARS:
                break
            try:
                text = _reflow(page.extract_text() or "")
            except Exception:  # noqa: BLE001 — one broken page must not lose the whole book
                continue
            pages.append(text)
            kept += len(text)

        info = reader.metadata or {}
        title = (info.get("/Title") or "") if hasattr(info, "get") else ""
        author = (info.get("/Author") or "") if hasattr(info, "get") else ""
    except ExtractError:
        raise
    except Exception as exc:  # noqa: BLE001 — pypdf raises a wide variety on malformed input
        raise ExtractError("That PDF could not be read.") from exc

    return normalise("\n\n".join(pages)), str(title).strip(), str(author).strip()


def _title_from_filename(filename: str) -> str:
    name = (filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    dot = name.rfind(".")
    if dot > 0:
        name = name[:dot]
    return re.sub(r"[_\-]+", " ", name).strip()


def extract(raw: bytes, filename: str) -> dict:
    """Extract a book from an uploaded file.

    Returns ``{"text", "title", "author", "format"}``. ``text`` is empty when the file held no
    readable prose — the caller decides what to tell the user. Raises :class:`ExtractError` only
    when the file itself could not be opened.

    The extension picks the reader, but the file's own bytes win when they disagree: a phone can
    hand over an EPUB named without an extension, and the content is the more reliable witness.
    """
    fmt = format_of(filename) if is_supported(filename) else ""
    sniffed = sniff_format(raw)
    if sniffed and sniffed != fmt:
        fmt = sniffed
    if not fmt:
        raise ExtractError("That file type is not supported.")

    if fmt == "epub":
        text, title, author = _extract_epub(raw)
    elif fmt == "pdf":
        text, title, author = _extract_pdf(raw)
    else:
        text, title, author = normalise(_decode(raw)), "", ""

    return {
        "text": text,
        "title": title or _title_from_filename(filename) or "Untitled",
        "author": author,
        "format": fmt,
    }
