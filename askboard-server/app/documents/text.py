"""Reading a document's text and cutting it into chunks (plan 13 section 4.9, "Indexing").

Pure functions, no database:

- `sniff` checks a file's content against what its name says (a ".pdf" must start with "%PDF-"; text and
  Markdown must be text: no NUL bytes, readable as UTF-8, UTF-16 with a BOM, or Windows cp1252).
- `pdf_pages` reads the text of each PDF page with pypdf, falling back to pdfminer.six when pypdf fails or finds
  nothing; a PDF with no text layer fails with "No text found. Scanned PDFs aren't read." (no OCR).
- `text_pages` splits plain text and Markdown into pages of about 3,000 characters, at paragraph, line or word
  breaks.
- `chunks` cuts one page into pieces of about 1,200 characters that overlap by 200, at word breaks, keeping the
  page number (search answers cite it).
"""

from __future__ import annotations

import codecs
import re
from dataclasses import dataclass
from pathlib import Path

PDF = "application/pdf"
TEXT = "text/plain"
MARKDOWN = "text/markdown"
EXTENSIONS = {".pdf": PDF, ".txt": TEXT, ".md": MARKDOWN, ".markdown": MARKDOWN}
SUFFIX_OF = {PDF: "pdf", TEXT: "txt", MARKDOWN: "md"}

PAGE_CHARS = 3000
CHUNK_CHARS = 1200
CHUNK_OVERLAP = 200
MAX_PAGES = 500

NO_TEXT = "No text found. Scanned PDFs aren't read."
TOO_MANY_PAGES = f"This file has more than {MAX_PAGES} pages. Split it into smaller files."
PROTECTED = "This PDF is protected with a password."
UNREADABLE = "This file couldn't be read."


class ExtractFailed(Exception):
    """Indexing can't go on: `message` is what the file table shows after "Failed: "."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Chunk:
    page: int  # 1-based
    ordinal: int  # 0-based, across the file
    text: str


# --- What a file is ----------------------------------------------------------------------------------------------


def media_type_for(file_name: str) -> str | None:
    """The media type its name promises, or None for anything but .pdf, .txt, .md and .markdown."""
    suffix = Path(file_name).suffix.lower()
    return EXTENSIONS.get(suffix)


def decode(data: bytes) -> str | None:
    """Text from bytes: UTF-16 by its BOM, else UTF-8 (a BOM is dropped), else Windows cp1252. None when the bytes
    hold NUL characters outside UTF-16 (a binary file named .txt)."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252")
    except UnicodeDecodeError:
        return None


def sniff(path: Path, media_type: str) -> bool:
    """True when the content really is what the name says (plan 4.9: "type checked by content")."""
    with path.open("rb") as f:
        head = f.read(8192)
    if media_type == PDF:
        return head.lstrip(b"\r\n\t ").startswith(b"%PDF-")
    if head.lstrip().startswith((b"%PDF-", b"PK\x03\x04", b"\x89PNG", b"\xff\xd8\xff", b"GIF8")):
        return False
    return decode(head) is not None or _decodes_whole(path)


def _decodes_whole(path: Path) -> bool:
    # The first 8 KB may end inside a multi-byte character; decide on the whole file then.
    return decode(path.read_bytes()) is not None


# --- PDFs --------------------------------------------------------------------------------------------------------


def _pypdf_pages(path: Path) -> list[str]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            if not reader.decrypt(""):
                raise ExtractFailed(PROTECTED)
        except ExtractFailed:
            raise
        except Exception as exc:
            raise ExtractFailed(PROTECTED) from exc
    if len(reader.pages) > MAX_PAGES:
        raise ExtractFailed(TOO_MANY_PAGES)
    return [page.extract_text() or "" for page in reader.pages]


def _pdfminer_pages(path: Path) -> list[str]:
    from pdfminer.high_level import extract_text

    text = extract_text(str(path))
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]  # pdfminer ends the last page with a form feed too
    if len(pages) > MAX_PAGES:
        raise ExtractFailed(TOO_MANY_PAGES)
    return pages


def pdf_pages(path: Path) -> list[str]:
    """The text of each page, in order. Raises ExtractFailed with the plan's messages."""
    pages: list[str] = []
    try:
        pages = _pypdf_pages(path)
    except ExtractFailed:
        raise
    except Exception:
        pages = []
    if not any(p.strip() for p in pages):
        try:
            pages = _pdfminer_pages(path)
        except ExtractFailed:
            raise
        except Exception as exc:
            if not pages:
                raise ExtractFailed(UNREADABLE) from exc
    if not any(p.strip() for p in pages):
        raise ExtractFailed(NO_TEXT)
    return pages


# --- Text and Markdown -------------------------------------------------------------------------------------------


def _cut_at(text: str, limit: int, floor: int) -> int:
    """Where to end a piece of at most `limit` characters: the last paragraph, line or word break after `floor`,
    or `limit` itself when there is none."""
    if len(text) <= limit:
        return len(text)
    for mark in ("\n\n", "\n", " "):
        at = text.rfind(mark, floor, limit)
        if at > 0:
            return at + len(mark)
    return limit


def text_pages(text: str, size: int = PAGE_CHARS) -> list[str]:
    """Plain text and Markdown as pages of about `size` characters (plan 4.9)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    pages: list[str] = []
    rest = text
    while rest.strip():
        end = _cut_at(rest, size, size // 2)
        pages.append(rest[:end])
        rest = rest[end:]
    if len(pages) > MAX_PAGES:
        raise ExtractFailed(TOO_MANY_PAGES)
    if not pages:
        raise ExtractFailed("This file has no text.")
    return pages


# --- Chunks ------------------------------------------------------------------------------------------------------

_SPACES = re.compile(r"\s+")


def tidy(text: str) -> str:
    """One line of text: runs of spaces, tabs and line breaks become one space (quotes read cleanly)."""
    return _SPACES.sub(" ", text).strip()


def chunks(pages: list[str], size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[Chunk]:
    """Every page cut into pieces of about `size` characters overlapping by `overlap`, at word breaks."""
    out: list[Chunk] = []
    ordinal = 0
    for number, page in enumerate(pages, start=1):
        text = tidy(page)
        start = 0
        while start < len(text):
            end = start + _cut_at(text[start:], size, size - 150)
            piece = text[start:end].strip()
            if piece:
                out.append(Chunk(number, ordinal, piece))
                ordinal += 1
            if end >= len(text):
                break
            next_start = max(end - overlap, start + 1)
            space = text.find(" ", next_start, end)  # start the overlap on a whole word
            start = space + 1 if space != -1 else next_start
    return out


def quote(text: str, words: list[str], length: int = 240) -> str:
    """About two lines of `text` around the first query word found (the Sources list in "How I got this")."""
    lowered = text.lower()
    at = -1
    for word in words:
        found = lowered.find(word.lower())
        if found != -1 and (at == -1 or found < at):
            at = found
    if at == -1 or len(text) <= length:
        start = 0
    else:
        start = max(0, min(at - length // 4, len(text) - length))
        space = text.find(" ", start)
        start = space + 1 if 0 <= space < at else start
    piece = text[start : start + length].strip()
    prefix = "..." if start > 0 else ""
    suffix = "..." if start + length < len(text) else ""
    return f"{prefix}{piece}{suffix}"
