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
# The navigation document (EPUB 3 nav or EPUB 2 toc.ncx) is read under the same reasoning as the OPF:
# a real table of contents is kilobytes, so anything approaching this is an attack, not a book.
MAX_EPUB_NAV_BYTES = 4 * 1024 * 1024
# …and the per-file ceiling alone is not enough, because an archive may hold any number of files that
# look like a table of contents. A book declares one. Reading a handful is generous; reading every
# `*.ncx` in a crafted archive is an unbounded amount of work for a 32 MB upload.
MAX_EPUB_NAV_DOCS = 2
MAX_EPUB_NAV_TOTAL_BYTES = 8 * 1024 * 1024

# A chapter title longer than this is not a title — it is a paragraph that happened to match, which
# some producers do emit. Truncated rather than dropped so the entry still points somewhere useful.
MAX_CHAPTER_TITLE = 120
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


def clean_title(value: str) -> str:
    """Normalise one chapter heading, or return "" when it is not usable as a title."""
    title = normalise(html.unescape(value or "")).replace("\n", " ").strip()
    title = re.sub(r"\s+", " ", title)
    if not title:
        return ""
    return title[:MAX_CHAPTER_TITLE].strip()


def _heading_in(markup: str) -> str:
    """The first <h1>–<h6>, else <title>, from one EPUB document."""
    for pattern in (r"(?is)<h[1-6]\b[^>]*>(.*?)</h[1-6]\s*>", r"(?is)<title\b[^>]*>(.*?)</title\s*>"):
        match = re.search(pattern, markup)
        if match:
            title = clean_title(_ANY_TAG.sub(" ", match.group(1)))
            if title:
                return title
    return ""


def _local(tag: object) -> str:
    """The local name of an ElementTree tag, lowercased, namespace stripped."""
    return str(tag).rsplit("}", 1)[-1].lower()


def _ncx_nav_point(element: ElementTree.Element) -> tuple[str, str]:
    """Read one NCX ``navPoint``'s own target and label, ignoring nested navPoints.

    Only **direct** children are inspected. Walking the subtree with ``iter()`` instead would be
    quadratic on a legally nested NCX — navPoints contain navPoints — and a few kilobytes of deeply
    nested markup would then cost minutes of CPU per upload.
    """
    src = label = ""
    for child in element:
        tag = _local(child.tag)
        if tag == "content" and not src:
            src = child.get("src") or ""
        elif tag == "navlabel" and not label:
            for text_node in child:
                if _local(text_node.tag) == "text" and text_node.text:
                    label = clean_title(text_node.text)
                    break
    return src, label


def _epub_nav_candidates(
    archive: zipfile.ZipFile,
    package: ElementTree.Element | None,
    manifest: dict[str, str],
    base: str,
) -> list[str]:
    """The documents worth reading as a table of contents, most authoritative first.

    A book *declares* its navigation document — EPUB 3 through the manifest item's ``nav`` property,
    EPUB 2 through the spine's ``toc`` attribute. Guessing from filenames is only the fallback for a
    package document that could not be read, and is capped, because an archive may contain any number
    of files ending in ``.ncx``.
    """
    found: list[str] = []

    def add(href: str) -> None:
        path = posixpath.normpath(posixpath.join(base, href))
        if path not in found:
            found.append(path)

    if package is not None:
        for item in package.iter(f"{_OPF_NS}item"):
            if "nav" in (item.get("properties") or "").split() and item.get("href"):
                add(item.get("href"))
        for spine in package.iter(f"{_OPF_NS}spine"):
            href = manifest.get(spine.get("toc") or "")
            if href:
                add(href)

    if not found:
        for name in archive.namelist():
            if name.lower().endswith((".ncx", "nav.xhtml", "nav.html", "toc.xhtml", "toc.html")):
                if name not in found:
                    found.append(name)

    return found[:MAX_EPUB_NAV_DOCS]


def _epub_nav_titles(
    archive: zipfile.ZipFile, hrefs: list[str], candidates: list[str]
) -> dict[str, str]:
    """Map spine document path -> title, from the EPUB 3 nav document or the EPUB 2 NCX.

    Both formats point at ``file#fragment`` targets, so only the path part is matched — a chapter
    linked by anchor still resolves to the document it lives in. Targets are resolved against the
    *nav document's* own folder, not the OPF's, because that is what the spec says they are relative
    to. Best-effort throughout: a missing or malformed table of contents just means titles come from
    the documents' own headings instead.
    """
    titles: dict[str, str] = {}
    known = set(hrefs)
    budget = MAX_EPUB_NAV_TOTAL_BYTES

    for name in candidates:
        try:
            markup = _read_bounded(archive, name, min(MAX_EPUB_NAV_BYTES, budget))
        # A table of contents is decoration: any problem reading it, including an implausibly large
        # one, falls back to per-document headings rather than failing the upload.
        except (ExtractError, KeyError, OSError):
            continue
        budget -= len(markup)
        try:
            tree = ElementTree.fromstring(markup)
        except ElementTree.ParseError:
            continue

        base = posixpath.dirname(name)
        for element in tree.iter():
            tag = _local(element.tag)
            # EPUB 2 NCX: <navPoint><navLabel><text>…</text></navLabel><content src="…"/>
            if tag == "navpoint":
                target, title = _ncx_nav_point(element)
            # EPUB 3 nav: <a href="…">Title</a>
            elif tag == "a" and element.get("href"):
                target = element.get("href")
                title = clean_title("".join(element.itertext()))
            else:
                continue

            if not target or not title:
                continue
            path = posixpath.normpath(posixpath.join(base, target.split("#", 1)[0]))
            if path in known and path not in titles:
                titles[path] = title

        if budget <= 0:
            break

    # A nav document that resolved nothing leaves the map empty, and headings take over.
    return titles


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


def _extract_epub(raw: bytes) -> tuple[list[dict], str, str]:
    """Returns (sections, title, author). Reads the spine so chapters come out in reading order.

    One spine document is one section, which is how EPUBs are almost always built — so the reading
    order the publisher chose *is* the chapter list, and no guessing is needed.
    """
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except (zipfile.BadZipFile, OSError) as exc:
        raise ExtractError("That EPUB could not be opened.") from exc

    with archive:
        opf_path = _epub_opf_path(archive)
        title = author = ""
        hrefs: list[str] = []
        base = ""
        package = None
        manifest: dict[str, str] = {}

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

        nav_titles = _epub_nav_titles(
            archive, hrefs, _epub_nav_candidates(archive, package, manifest, base)
        )

        sections: list[dict] = []
        budget = MAX_EPUB_MARKUP_BYTES
        for href in hrefs:
            try:
                markup = _read_bounded(archive, href, budget)
            except (KeyError, OSError):
                continue
            budget -= len(markup)
            decoded = _decode(markup)
            chunk = _strip_markup(decoded)
            if chunk:
                sections.append(
                    {"title": nav_titles.get(href) or _heading_in(decoded), "text": chunk}
                )

    return sections, title, author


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


def _pdf_outline_pages(reader) -> list[tuple[int, str]]:
    """(page index, title) for each PDF bookmark, in page order. Best-effort and never raises.

    A PDF's outline is a nested tree of destinations, which is the only structural chapter
    information a PDF carries — there is no notion of a "chapter" in the format itself.
    """
    found: list[tuple[int, str]] = []

    def walk(nodes) -> None:
        for node in nodes:
            if isinstance(node, list):
                walk(node)
                continue
            try:
                page = reader.get_destination_page_number(node)
                title = clean_title(str(node.title))
            except Exception:  # noqa: BLE001 — a broken bookmark must not lose the others
                continue
            if title and page is not None and page >= 0:
                found.append((int(page), title))

    try:
        walk(reader.outline or [])
    except Exception:  # noqa: BLE001 — some files have no readable outline at all
        return []

    found.sort(key=lambda item: item[0])
    # Several bookmarks can land on one page (a chapter and its first subsection); the first wins,
    # because a section boundary can only be as precise as a page.
    out: list[tuple[int, str]] = []
    for page, title in found:
        if not out or out[-1][0] != page:
            out.append((page, title))
    return out


def _extract_pdf(raw: bytes) -> tuple[list[dict], str, str]:
    """Returns (sections, title, author). Empty text means a scanned PDF with no text layer."""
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
                pages.append("")
                continue
            pages.append(text)
            kept += len(text)

        starts = _pdf_outline_pages(reader)

        info = reader.metadata or {}
        title = (info.get("/Title") or "") if hasattr(info, "get") else ""
        author = (info.get("/Author") or "") if hasattr(info, "get") else ""
    except ExtractError:
        raise
    except Exception as exc:  # noqa: BLE001 — pypdf raises a wide variety on malformed input
        raise ExtractError("That PDF could not be read.") from exc

    sections = _pdf_sections(pages, starts)
    return sections, str(title).strip(), str(author).strip()


def _pdf_sections(pages: list[str], starts: list[tuple[int, str]]) -> list[dict]:
    """Group extracted pages into sections at the outline's page boundaries."""
    if not pages:
        return []
    if not starts:
        joined = normalise("\n\n".join(pages))
        return [{"title": "", "text": joined}] if joined else []

    # Anything before the first bookmark is front matter and keeps its own untitled section.
    bounds = [(0, "")] + [item for item in starts if 0 < item[0] < len(pages)]
    sections: list[dict] = []
    for position, (page, title) in enumerate(bounds):
        end = bounds[position + 1][0] if position + 1 < len(bounds) else len(pages)
        text = normalise("\n\n".join(pages[page:end]))
        if text:
            sections.append({"title": title, "text": text})
    return sections


# A heading in plain text or Markdown. Both shapes are common in the wild:
#   "# Chapter One"           — Markdown ATX
#   "Chapter One" / "PART II" — a bare line naming a division
# Deliberately strict: it must be a short line on its own, or ordinary prose starting with the word
# "Chapter" would split the book at random.
_MD_HEADING = re.compile(r"^(#{1,3})\s+(\S.*)$")

# A numbered division must actually carry its number — "Chapter 4", "PART II", "Book Two". Without
# that requirement, and without the word boundary, hard-wrapped prose splits into hundreds of bogus
# chapters: "Partially deaf, he leaned closer" starts with "part", and "sections of the ministry"
# starts with "section". Both were observed producing 134 spurious sections in 43 KB of ordinary
# text, which then broke blocks mid-sentence because each section is split independently.
_DIVISION = r"(?:chapter|part|book|section|volume|canto|act)"
# Standalone divisions carry no number by nature, so the line must be *only* the word (plus an
# optional subtitle after a separator).
_STANDALONE = r"(?:prologue|epilogue|introduction|afterword|foreword|preface|appendix|interlude)"
# A number, a well-formed roman numeral, or a number written out. The roman numeral pattern is the
# strict one on purpose: a loose `[ivxlcdm]+` also matches English words like "did" and "mix".
_ORDINAL = (
    r"(?:\d{1,4}"
    r"|(?=[ivxlcdm])m{0,3}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})"
    r"|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth"
    r"|one|two|three|four|five|six|seven|eight|nine|ten"
    r"|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen"
    r"|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|last)"
)
# What may follow: nothing, a separator and a subtitle, or a subtitle that starts like a title does.
# A lower-case continuation means the line is a sentence, not a heading.
_HEADING_TAIL = r"(?:\s*[:.\u2014\u2013-]\s*\S.*|\s+[A-Z\u00c0-\u00de\"'\u201c][^.!?]*)?"
_NAMED_DIVISION = re.compile(
    rf"^\s*(?:{_DIVISION}\b\.?\s*{_ORDINAL}\b|{_STANDALONE}\b){_HEADING_TAIL}\s*$",
    re.IGNORECASE,
)
# A line longer than this is prose, not a heading, however much it looks like one.
_MAX_HEADING_LINE = 80


def _text_sections(text: str) -> list[dict]:
    """Split plain text or Markdown into sections at headings. Returns [] when there are none."""
    lines = text.split("\n")
    starts: list[tuple[int, str]] = []

    for number, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or len(stripped) > _MAX_HEADING_LINE:
            continue

        match = _MD_HEADING.match(stripped)
        if match:
            title = clean_title(match.group(2))
            if title:
                starts.append((number, title))
            continue

        # A setext heading is the line *above* a run of = or -, so the heading is the previous line.
        if re.fullmatch(r"[=-]{3,}", stripped) and number and lines[number - 1].strip():
            previous = lines[number - 1].strip()
            if len(previous) <= _MAX_HEADING_LINE:
                title = clean_title(previous)
                if title and (not starts or starts[-1][0] != number - 1):
                    starts.append((number - 1, title))
            continue

        division = _NAMED_DIVISION.match(stripped)
        if division:
            title = clean_title(stripped)
            if title:
                starts.append((number, title))

    if not starts:
        return []

    bounds = starts if starts[0][0] == 0 else [(0, "")] + starts
    sections: list[dict] = []
    for position, (start, title) in enumerate(bounds):
        end = bounds[position + 1][0] if position + 1 < len(bounds) else len(lines)
        body = normalise("\n".join(lines[start:end]))
        if body:
            sections.append({"title": title, "text": body})
    # One heading at the very top is a book title, not a chapter list — no structure was found.
    return sections if len(sections) > 1 else []


def _title_from_filename(filename: str) -> str:
    name = (filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    dot = name.rfind(".")
    if dot > 0:
        name = name[:dot]
    return re.sub(r"[_\-]+", " ", name).strip()


def extract(raw: bytes, filename: str) -> dict:
    """Extract a book from an uploaded file.

    Returns ``{"text", "title", "author", "format", "sections"}``. ``text`` is empty when the file
    held no readable prose — the caller decides what to tell the user. Raises :class:`ExtractError`
    only when the file itself could not be opened.

    ``sections`` is the book's own structure — one entry per chapter, each ``{"title", "text"}`` —
    and is empty when the file carries none. ``text`` is always the whole book, so a caller that
    does not care about chapters is unaffected.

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
        sections, title, author = _extract_epub(raw)
    elif fmt == "pdf":
        sections, title, author = _extract_pdf(raw)
    else:
        body = normalise(_decode(raw))
        sections, title, author = _text_sections(body), "", ""
        if not sections and body:
            sections = [{"title": "", "text": body}]

    text = normalise("\n\n".join(section["text"] for section in sections))
    # A lone untitled section is not a table of contents, it is just the book.
    if len(sections) == 1 and not sections[0]["title"]:
        sections = []

    return {
        "text": text,
        "title": title or _title_from_filename(filename) or "Untitled",
        "author": author,
        "format": fmt,
        "sections": sections,
    }
