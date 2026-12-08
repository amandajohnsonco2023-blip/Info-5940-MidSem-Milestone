"""Split text into passages and build embedding inputs (BR-U2-3.5 to 3.13; FD Q9: A, Q12: A).

Pure. Passages are spans of the text: `text[start:end] == passage.text` (P-6.1).
"""

import bisect
import re
from dataclasses import dataclass

from app.ingestion.limits import CHUNK_MAX_CHARS, CHUNK_MIN_CHARS, CHUNK_OVERLAP

_HEADING = re.compile(r"#{1,6}[ \t]")
_SENTENCE_END = re.compile(r"[.?!](?=\s)")


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class _Piece:
    start: int
    end: int
    heading: bool


def _trim(text: str, start: int, end: int) -> tuple[int, int] | None:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return (start, end) if start < end else None


def _blocks(text: str) -> list[_Piece]:
    """Paragraph blocks split at blank lines and page breaks; heading lines are own blocks."""
    blocks: list[_Piece] = []
    para_start: int | None = None
    pos = 0

    def close(end: int) -> None:
        nonlocal para_start
        if para_start is not None and (span := _trim(text, para_start, end)):
            blocks.append(_Piece(*span, heading=False))
        para_start = None

    for line in text.split("\n"):
        line_end = pos + len(line)
        if not line.strip():
            close(pos)
        elif _HEADING.match(line.lstrip(" ")):
            close(pos)
            if span := _trim(text, pos, line_end):
                blocks.append(_Piece(*span, heading=True))
        elif para_start is None:
            para_start = pos
        pos = line_end + 1
    close(len(text))
    return blocks


def _hard_split(text: str, start: int, end: int, max_chars: int) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    while start < end:
        if end - start <= max_chars:
            spans.append((start, end))
            break
        limit = start + max_chars
        cut = max((i for i in range(start + 1, limit + 1) if text[i - 1].isspace()),
                  default=limit) if any(text[i].isspace() for i in range(start, limit)) else limit
        if span := _trim(text, start, cut):
            spans.append(span)
        start = cut
        while start < end and text[start].isspace():
            start += 1
    return spans


def _split_long(text: str, block: _Piece, max_chars: int) -> list[_Piece]:
    """BR-U2-3.8: sentence ends first, then the last whitespace, then exactly the limit.

    Callers pass `max_chars - overlap` as the limit, so a size break always has room for
    the overlap (BR-U2-3.9).
    """
    if block.end - block.start <= max_chars:
        return [block]
    cuts = [m.end() for m in _SENTENCE_END.finditer(text, block.start, block.end)]
    bounds = [block.start, *cuts, block.end]
    pieces: list[_Piece] = []
    for a, b in zip(bounds, bounds[1:], strict=False):
        span = _trim(text, a, b)
        if span is None:
            continue
        for s, e in _hard_split(text, span[0], span[1], max_chars):
            pieces.append(_Piece(s, e, heading=block.heading and not pieces))
    return pieces


def _overlap_start(text: str, prev: tuple[int, int], piece: _Piece, max_chars: int,
                   overlap: int) -> int:
    """Start up to `overlap` before the previous end, at a word start, fitting max_chars."""
    start = max(prev[1] - overlap, prev[0] + 1, piece.end - max_chars)
    while start < piece.start and not (
        not text[start].isspace() and (start == 0 or text[start - 1].isspace())
    ):
        start += 1
    return min(start, piece.start)


def chunk_text(text: str, max_chars: int = CHUNK_MAX_CHARS, overlap: int = CHUNK_OVERLAP,
               min_chars: int = CHUNK_MIN_CHARS) -> list[Chunk]:
    """BR-U2-3.5 to 3.12. Deterministic (P-6.4); every non-whitespace character is covered."""
    whole = _trim(text, 0, len(text))
    if whole is None:
        return []
    if whole[1] - whole[0] <= max_chars:
        return [Chunk(0, whole[0], whole[1], text[whole[0]:whole[1]])]
    piece_max = max(max_chars - overlap, 1)
    pieces = [p for block in _blocks(text) for p in _split_long(text, block, piece_max)]
    spans: list[tuple[int, int]] = []
    current: tuple[int, int] | None = None
    for piece in pieces:
        if current is None:
            current = (piece.start, piece.end)
            continue
        heading_break = piece.heading and piece.start - current[0] >= min_chars
        if not heading_break and piece.end - current[0] <= max_chars:
            current = (current[0], piece.end)
            continue
        spans.append(current)
        start = piece.start if heading_break else _overlap_start(
            text, current, piece, max_chars, overlap)
        current = (start, piece.end)
    if current is not None:
        spans.append(current)
    return [Chunk(i, s, e, text[s:e]) for i, (s, e) in enumerate(spans)]


def page_range(start: int, end: int, pages: list[tuple[int, int]]) -> tuple[int | None, int | None]:
    """BR-U2-3.11: first and last PDF page the span [start, end) touches (P-6.6)."""
    if not pages:
        return None, None
    offsets = [offset for _, offset in pages]
    first = max(bisect.bisect_right(offsets, start) - 1, 0)
    last = max(bisect.bisect_right(offsets, end - 1) - 1, 0)
    return pages[first][0], pages[last][0]


def _one_line(value: str) -> str:
    return " ".join(value.split())


def embedding_header(title: str, origin_label: str | None = None) -> str:
    header = f"Title: {_one_line(title)}\n"
    if origin_label:
        header += f"Page: {_one_line(origin_label)}\n"
    return header + "\n"


def embedding_input(title: str, origin_label: str | None, passage_text: str) -> str:
    """BR-U2-3.13: a short header for search; the stored passage text is unchanged (P-6.12)."""
    return embedding_header(title, origin_label) + passage_text
