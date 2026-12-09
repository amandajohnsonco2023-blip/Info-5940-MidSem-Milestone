"""Parse uploaded and fetched files into normalized text (BR-U2-1, BR-U2-3.1 to 3.4).

Pure apart from pypdf: no database, framework or network imports. Every problem raises
`ParseError` with the exact user message from the functional design.
"""

import io
import logging
import re
from dataclasses import dataclass, field

from app.ingestion.chunking import chunk_text
from app.ingestion.limits import (
    MAX_PASSAGES_PER_SOURCE,
    MAX_PDF_PAGES,
    MAX_TEXT_CHARS,
    MIN_PDF_TEXT_CHARS,
)

log = logging.getLogger(__name__)

MSG_NOT_UTF8 = "This file isn't UTF-8 text. Save it as UTF-8 and try again."
MSG_NO_TEXT = "This file has no text."
MSG_PDF_UNREADABLE = (
    "This PDF couldn't be read. Check that it isn't damaged or password-protected."
)
MSG_PDF_NO_TEXT = (
    "This PDF has no text we can read (it may be a scan). Upload a typed PDF, .md or .txt file."
)
MSG_PDF_TOO_MANY_PAGES = f"This PDF has too many pages (limit {MAX_PDF_PAGES})."
MSG_TOO_LONG = (
    "This note is too long to index. Split it into smaller notes "
    "(about 250,000 characters each)."
)
MSG_UNSUPPORTED = "Only .md, .txt and .pdf files can be uploaded."

PAGE_BREAK = "\n\f\n"
_KEEP_CONTROLS = {"\n", "\t", "\f"}


class ParseError(ValueError):
    """A file Margins refuses; `message` is shown to the user. `reason` names it for logs."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.message = message
        self.reason = reason


@dataclass(frozen=True)
class ParsedFile:
    text: str
    file_type: str  # "md" | "txt" | "pdf" | "html"
    # PDF only: (page number, offset where that page's text starts in `text`), in order.
    pages: list[tuple[int, int]] = field(default_factory=list)


def _drop_controls(text: str) -> str:
    return "".join(
        ch for ch in text if ch in _KEEP_CONTROLS or not (ord(ch) < 32 or 127 <= ord(ch) < 160)
    )


def normalize_text(text: str) -> str:
    """BR-U2-3.1. Idempotent (P-6.7)."""
    text = text.replace("﻿", "").replace("\r\n", "\n").replace("\r", "\n")
    text = _drop_controls(text)
    lines = [line.rstrip(" \t") for line in text.split("\n")]
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def has_extractable_text(text: str) -> bool:
    """BR-U2-3.4: at least 200 non-whitespace characters in the whole text (P-6.9)."""
    return sum(1 for ch in text if not ch.isspace()) >= MIN_PDF_TEXT_CHARS


def decode_text(data: bytes) -> str:
    """BR-U2-3.2: UTF-8 only, a leading BOM allowed; NUL bytes refused (P-6.8)."""
    if b"\x00" in data:
        raise ParseError(MSG_NOT_UTF8, "not_utf8")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ParseError(MSG_NOT_UTF8, "not_utf8") from None
    text = normalize_text(text)
    if not text.strip():
        raise ParseError(MSG_NO_TEXT, "no_text")
    return text


def extract_pdf_text(data: bytes, max_chars: int = MAX_TEXT_CHARS) -> ParsedFile:
    """BR-U2-3.3, U2-REL-8: page cap first, extraction stops past the text limit.

    Non-empty pages are normalized and joined with a page break line; empty pages are skipped
    but keep their page numbers in `pages`.
    """
    if not data.lstrip()[:5] == b"%PDF-":
        raise ParseError(MSG_PDF_UNREADABLE, "unreadable")
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ParseError(MSG_PDF_UNREADABLE, "unreadable")
        page_count = len(reader.pages)
        if page_count > MAX_PDF_PAGES:
            raise ParseError(MSG_PDF_TOO_MANY_PAGES, "too_long")
        texts: list[tuple[int, str]] = []
        total = 0
        for number, page in enumerate(reader.pages, start=1):
            page_text = normalize_text(page.extract_text() or "")
            if page_text.strip():
                texts.append((number, page_text))
                total += len(page_text) + len(PAGE_BREAK)
            if total > max_chars:
                raise ParseError(MSG_TOO_LONG, "too_long")
    except ParseError:
        raise
    except Exception as error:  # noqa: BLE001 - any parser failure is "couldn't be read"
        log.info("PDF could not be parsed: %s", type(error).__name__)
        raise ParseError(MSG_PDF_UNREADABLE, "unreadable") from None
    pages: list[tuple[int, int]] = []
    parts: list[str] = []
    offset = 0
    for number, page_text in texts:
        if parts:
            offset += len(PAGE_BREAK)
        pages.append((number, offset))
        parts.append(page_text)
        offset += len(page_text)
    text = PAGE_BREAK.join(parts)
    if not has_extractable_text(text):
        raise ParseError(MSG_PDF_NO_TEXT, "no_text")
    return ParsedFile(text=text, file_type="pdf", pages=pages)


def extension_of(filename: str) -> str:
    match = re.search(r"\.([A-Za-z0-9]+)$", filename.strip())
    return match.group(1).lower() if match else ""


def parse_file(filename: str, data: bytes) -> ParsedFile:
    """Parse an upload by extension (BR-U2-1.5). Size and type are checked before this."""
    ext = extension_of(filename)
    if ext in ("md", "txt"):
        parsed = ParsedFile(text=decode_text(data), file_type=ext)
    elif ext == "pdf":
        parsed = extract_pdf_text(data)
    else:
        raise ParseError(MSG_UNSUPPORTED, "unsupported")
    check_length(parsed.text)
    return parsed


def too_long(text: str, max_chars: int = MAX_TEXT_CHARS,
             max_passages: int = MAX_PASSAGES_PER_SOURCE, **chunking: int) -> bool:
    """U2-PERF-7 (P-6.14): more than 300,000 characters or more than 300 passages."""
    return len(text) > max_chars or len(chunk_text(text, **chunking)) > max_passages


def check_length(text: str) -> None:
    if too_long(text):
        raise ParseError(MSG_TOO_LONG, "too_long")
