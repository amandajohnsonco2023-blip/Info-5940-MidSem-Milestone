"""Citation markers and the citation validator (BR-U4-4, BR-U4-5.5; FR-7.3, US-7.2). Pure.

The model writes Markdown with markers: `[P12]` (also `[P12, P13]` and `[P12][P13]`) cites a
passage it retrieved in this run, and a line holding only `[C4]` places a disagreement (also
when it sits directly under a line of text, and when the model writes it as `C4`, `**C4**` or
`\\[C4\\]`). The validator keeps only passages in `retrieved` and conflicts in
`allowed_conflicts`, removes every marker from the text, drops sections with no source, flags
uncited lines and numbers the cited sources per section. Nothing the model writes is shown
before it passes here (BR-U4-1.7).
"""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from markdown_it import MarkdownIt

from app.agent.errors import UngroundedOutput

PASSAGE = "P"
CONFLICT = "C"

# One bracket group of markers; uppercase P or C followed by digits, separated by , or ;
MARKER_GROUP = re.compile(r"\[\s*([PC]\d+(?:\s*[,;]\s*[PC]\d+)*)\s*\]")
_MARKER_ITEM = re.compile(r"([PC])(\d+)")
_MARKER_VALUE = re.compile(r"^\s*([PC])?\s*(\d+)\s*$")
_LECTURE_HEADING = re.compile(r"^\s*Lecture\s+(\d+)\b", re.IGNORECASE)
_SPACE_BEFORE_PUNCT = re.compile(r"[ \t]+([.,;:!?)])")
_SPACES = re.compile(r"[ \t]{2,}")
# Markers the model escaped as Markdown text: \[P3\] (shown as [P3] if left alone)
_ESCAPED_GROUP = re.compile(r"\\\[\s*([PC]\d+(?:\s*[,;]\s*[PC]\d+)*)\s*\\\]")
# A line that is only a conflict ID, possibly decorated: C4, **C4**, [C4], `C4`
_BARE_CONFLICT = re.compile(r"^[\s*_`\\\[\]()]*C(\d+)[\s*_`\\\[\]()]*$")

_md = MarkdownIt("commonmark", {"html": False})  # same parser family as render_markdown


class BlockKind(StrEnum):
    heading = "heading"
    paragraph = "paragraph"
    list_item = "list_item"
    disagreement = "disagreement"


# --- Markers ---------------------------------------------------------------------------------

def format_marker(kind: str, number: int) -> str:
    """`format_marker("P", 12)` is "P12" (shown to the model in tool results)."""
    if kind not in (PASSAGE, CONFLICT) or number < 1:
        raise ValueError("Invalid marker")
    return f"{kind}{number}"


def parse_marker(value: str | int, kind: str) -> int:
    """Accepts "P12", "12" or 12 for kind "P" (tool arguments, domain-entities 3.2)."""
    if isinstance(value, bool):
        raise ValueError("Invalid marker")
    if isinstance(value, int):
        number = value
    else:
        match = _MARKER_VALUE.match(str(value))
        if not match or (match.group(1) not in (None, kind)):
            raise ValueError(f"Expected a {kind} marker such as {kind}12")
        number = int(match.group(2))
    if number < 1:
        raise ValueError("Marker numbers start at 1")
    return number


def tidy(text: str) -> str:
    """Whitespace left behind by removed markers: no space before punctuation, single spaces,
    no empty lines inside a paragraph."""
    lines = []
    for line in text.split("\n"):
        line = _SPACES.sub(" ", _SPACE_BEFORE_PUNCT.sub(r"\1", line)).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def strip_markers(text: str, *, keep_layout: bool = False) -> tuple[str, list[tuple[str, int]]]:
    """Remove every marker group (repeating until none is left, so removal never leaves a new
    marker behind). Returns the cleaned text and the markers found, in order."""
    found: list[tuple[str, int]] = []

    def take(match: re.Match[str]) -> str:
        found.extend((kind, int(number)) for kind, number in _MARKER_ITEM.findall(match.group(1)))
        return "" if keep_layout else " "

    while True:
        cleaned = MARKER_GROUP.sub(take, text)
        if cleaned == text:
            break
        text = cleaned
    return (text if keep_layout else tidy(text)), found


def normalize_markers(text: str, allowed_conflicts: Collection[int]) -> str:
    """Repair marker forms the model gets slightly wrong, so they are read as markers rather
    than shown as text: escaped brackets, and a line holding only an allowed conflict ID."""
    lines = []
    for line in _ESCAPED_GROUP.sub(r"[\1]", text).split("\n"):
        match = _BARE_CONFLICT.match(line)
        if match and int(match.group(1)) in allowed_conflicts:
            line = f"[C{int(match.group(1))}]"
        lines.append(line)
    return "\n".join(lines)


def split_conflict_lines(text: str) -> tuple[str, list[int]]:
    """Lines of a block that hold only markers including a conflict marker. Markdown joins a
    line written directly under text into that text, so `fact [P1]\\n[C2]` arrives as one
    block; the conflict is placed after the block and the line's passage markers stay."""
    kept: list[str] = []
    conflicts: list[int] = []
    for line in text.split("\n"):
        cleaned, found = strip_markers(line)
        if cleaned or not any(kind == CONFLICT for kind, _ in found):
            kept.append(line)
            continue
        conflicts.extend(number for kind, number in found if kind == CONFLICT)
        passages = [number for kind, number in found if kind == PASSAGE]
        if passages:
            kept.append("[" + ", ".join(f"P{n}" for n in passages) + "]")
    return "\n".join(kept), conflicts


# --- Output objects (domain-entities 3.3) ----------------------------------------------------

@dataclass(frozen=True)
class CitedBlock:
    kind: BlockKind
    text: str = ""
    level: int = 0  # headings
    depth: int = 0  # list items: 0 = top level
    ordered: bool = False
    cites: tuple[int, ...] = ()  # citation numbers of this section
    no_source: bool = False
    conflict_id: int | None = None


@dataclass(frozen=True)
class SectionCitation:
    number: int
    source_id: int
    passage_ids: tuple[int, ...]


@dataclass(frozen=True)
class CitedSection:
    heading_path: tuple[str, ...]
    lecture_id: int | None
    blocks: tuple[CitedBlock, ...]
    citations: tuple[SectionCitation, ...] = ()


@dataclass(frozen=True)
class CitedOutput:
    sections: tuple[CitedSection, ...]
    dropped_sections: int
    uncited_items: int
    placed_conflicts: frozenset[int]

    @property
    def cited_passage_ids(self) -> frozenset[int]:
        return frozenset(p for s in self.sections for c in s.citations for p in c.passage_ids)


# --- Parsing Markdown into raw sections and blocks -------------------------------------------

@dataclass
class _Raw:
    kind: BlockKind
    text: str = ""
    level: int = 0
    depth: int = 0
    ordered: bool = False
    code: bool = False


@dataclass
class _RawSection:
    heading: _Raw | None
    path: tuple[str, ...]
    content: list[_Raw] = field(default_factory=list)


def _code_text(token) -> str:
    if token.type == "fence":
        return f"{token.markup}{token.info}\n{token.content}{token.markup}"
    return "\n".join("    " + line for line in token.content.rstrip("\n").split("\n"))


def parse_blocks(text: str) -> list[_Raw]:
    """Headings, paragraphs (any non-list block) and list items, in reading order. Nested
    list items are their own blocks; a list item's own paragraphs are joined."""
    tokens = _md.parse(text)
    blocks: list[_Raw] = []
    lists: list[bool] = []  # ordered flags of open lists
    items: list[_Raw] = []  # open list items
    for index, token in enumerate(tokens):
        kind = token.type
        if kind in ("bullet_list_open", "ordered_list_open"):
            lists.append(kind == "ordered_list_open")
        elif kind in ("bullet_list_close", "ordered_list_close"):
            lists.pop()
        elif kind == "list_item_open":
            item = _Raw(BlockKind.list_item, depth=len(lists) - 1, ordered=lists[-1])
            blocks.append(item)
            items.append(item)
        elif kind == "list_item_close":
            items.pop()
        elif kind == "inline":
            opener = tokens[index - 1]
            if opener.type == "heading_open":
                blocks.append(_Raw(BlockKind.heading, token.content, level=int(opener.tag[1:])))
            elif items:
                items[-1].text = "\n\n".join(t for t in (items[-1].text, token.content) if t)
            else:
                blocks.append(_Raw(BlockKind.paragraph, token.content))
        elif kind in ("fence", "code_block"):
            code = _code_text(token)
            if items:
                items[-1].text = "\n\n".join(t for t in (items[-1].text, code) if t)
                items[-1].code = True
            else:
                blocks.append(_Raw(BlockKind.paragraph, code, code=True))
    return blocks


def _sections(blocks: list[_Raw]) -> list[_RawSection]:
    sections = [_RawSection(None, ())]
    stack: list[tuple[int, str]] = []
    for block in blocks:
        if block.kind is BlockKind.heading:
            title, _ = strip_markers(block.text)
            block.text = title
            while stack and stack[-1][0] >= block.level:
                stack.pop()
            stack.append((block.level, title))
            sections.append(_RawSection(block, tuple(t for _, t in stack)))
        else:
            sections[-1].content.append(block)
    return [s for s in sections if s.heading is not None or s.content]


def lecture_for_path(path: tuple[str, ...], lecture_numbers: Mapping[int, int]) -> int | None:
    """The lecture of a "Lecture N: ..." heading in the path, if N is a known lecture."""
    for title in path:
        match = _LECTURE_HEADING.match(title)
        if match and int(match.group(1)) in lecture_numbers:
            return lecture_numbers[int(match.group(1))]
    return None


# --- The validator ---------------------------------------------------------------------------

@dataclass
class _Work:
    raw: _Raw
    text: str
    passages: list[int] = field(default_factory=list)
    conflict_id: int | None = None


class CitationValidator:
    """`retrieved` maps passage ID to source ID for every passage retrieved in this run."""

    def validate(self, text: str, retrieved: Mapping[int, int],
                 allowed_conflicts: Collection[int] = (),
                 lecture_numbers: Mapping[int, int] | None = None) -> CitedOutput:
        allowed = set(allowed_conflicts)
        placed: list[int] = []
        sections = _sections(parse_blocks(text))
        works = [self._works(s, retrieved, allowed, placed) for s in sections]
        has_content = [bool(w) for w in works]
        kept = [any(x.passages or x.conflict_id for x in w) for w in works]

        # A section without content of its own is kept as a heading when a later section
        # nested under it is kept (BR-U4-4.4), so the guide keeps its structure.
        heading_only = [False] * len(sections)
        for i, section in enumerate(sections):
            if kept[i] or not section.path:
                continue
            for j in range(i + 1, len(sections)):
                if sections[j].path[: len(section.path)] != section.path:
                    break
                if kept[j]:
                    heading_only[i] = True
                    break

        out: list[CitedSection] = []
        dropped = sum(1 for i in range(len(sections)) if has_content[i] and not kept[i])
        uncited = 0
        for i, section in enumerate(sections):
            if not (kept[i] or heading_only[i]):
                continue
            lecture_id = lecture_for_path(section.path, lecture_numbers or {})
            heading = ()
            if section.heading is not None:
                heading = (CitedBlock(BlockKind.heading, section.heading.text,
                                      level=section.heading.level),)
            if not kept[i]:
                out.append(CitedSection(section.path, lecture_id, heading))
                continue
            blocks, citations, missing = self._number(works[i], retrieved)
            uncited += missing
            out.append(CitedSection(section.path, lecture_id, heading + blocks, citations))

        if not any(s.citations for s in out):
            raise UngroundedOutput(dropped)
        return CitedOutput(tuple(out), dropped, uncited, frozenset(placed))

    @staticmethod
    def _works(section: _RawSection, retrieved: Mapping[int, int], allowed: set[int],
               placed: list[int]) -> list[_Work]:
        works: list[_Work] = []

        def place(number: int) -> None:
            if number in allowed and number not in placed:
                placed.append(number)
                works.append(_Work(_Raw(BlockKind.disagreement), "", conflict_id=number))

        for raw in section.content:
            text, after = raw.text, []
            if not raw.code:
                text, after = split_conflict_lines(normalize_markers(text, allowed))
            cleaned, found = strip_markers(text, keep_layout=raw.code)
            if raw.code:
                cleaned = cleaned.strip("\n")
            passages = [n for kind, n in found if kind == PASSAGE and n in retrieved]
            if cleaned.strip():
                works.append(_Work(raw, cleaned, _unique(passages)))
            else:
                # A block holding only markers: [C..] places disagreements (BR-U4-4.3); [P..]
                # belongs to the line above it (a citation the model put on its own line).
                for kind, number in found:
                    if kind == CONFLICT:
                        place(number)
                if passages:
                    target = next((w for w in reversed(works) if w.conflict_id is None), None)
                    if target is not None:
                        target.passages = _unique(target.passages + passages)
            for number in after:
                place(number)
        return works

    @staticmethod
    def _number(works: list[_Work], retrieved: Mapping[int, int]
                ) -> tuple[tuple[CitedBlock, ...], tuple[SectionCitation, ...], int]:
        numbers: dict[int, int] = {}  # source ID -> citation number
        passages: dict[int, list[int]] = {}
        blocks: list[CitedBlock] = []
        missing = 0
        for work in works:
            if work.conflict_id is not None:
                blocks.append(CitedBlock(BlockKind.disagreement, conflict_id=work.conflict_id))
                continue
            cites: list[int] = []
            for passage_id in work.passages:
                source_id = retrieved[passage_id]
                number = numbers.setdefault(source_id, len(numbers) + 1)
                passages.setdefault(number, [])
                if passage_id not in passages[number]:
                    passages[number].append(passage_id)
                if number not in cites:
                    cites.append(number)
            no_source = not cites
            missing += no_source
            raw = work.raw
            blocks.append(CitedBlock(raw.kind, work.text, depth=raw.depth, ordered=raw.ordered,
                                     cites=tuple(cites), no_source=no_source))
        citations = tuple(SectionCitation(number, source_id, tuple(passages[number]))
                          for source_id, number in numbers.items())
        return tuple(blocks), citations, missing


def _unique(values: list[int]) -> list[int]:
    return list(dict.fromkeys(values))
