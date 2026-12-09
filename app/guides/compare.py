"""Comparing two versions of a guide (BR-U4-8.11; Could). Pure.

Sections are matched by heading path (case and spacing ignored). Block texts are compared line
by line, with citation numbers and "No source" flags ignored. Disagreement blocks compare by
topic and statements.
"""

import difflib
import re

from app.agent.citations import BlockKind
from app.guides.document import GuideDocument, StoredBlock, StoredSection

_SPACES = re.compile(r"\s+")


def section_key(path: list[str]) -> tuple[str, ...]:
    return tuple(_SPACES.sub(" ", part).strip().casefold() for part in path)


def block_lines(block: StoredBlock) -> list[str]:
    if block.kind is BlockKind.heading:
        return []  # the heading is the section's key
    if block.disagreement is not None:
        d = block.disagreement
        return [f"Disagreement: {d.topic}"] + [f"- {v.statement}" for v in d.versions]
    prefix = "  " * block.depth + ("- " if block.kind is BlockKind.list_item else "")
    return [prefix + line for line in block.text.splitlines() if line.strip()]


def section_lines(section: StoredSection) -> list[str]:
    return [line for block in section.blocks for line in block_lines(block)]


def compare_documents(older: GuideDocument, newer: GuideDocument
                      ) -> tuple[list[list[str]], list[list[str]],
                                 list[tuple[list[str], list[tuple[str, str]]]], int]:
    """(added paths, removed paths, changed (path, lines), unchanged count)."""
    old = {section_key(s.heading_path): s for s in older.sections}
    new = {section_key(s.heading_path): s for s in newer.sections}
    added = [s.heading_path for k, s in new.items() if k not in old]
    removed = [s.heading_path for k, s in old.items() if k not in new]
    changed = []
    unchanged = 0
    for key, section in new.items():
        if key not in old:
            continue
        before, after = section_lines(old[key]), section_lines(section)
        if before == after:
            unchanged += 1
            continue
        lines: list[tuple[str, str]] = []
        matcher = difflib.SequenceMatcher(a=before, b=after, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                lines += [("same", text) for text in before[i1:i2]]
                continue
            lines += [("removed", text) for text in before[i1:i2]]
            lines += [("added", text) for text in after[j1:j2]]
        changed.append((section.heading_path, lines))
    return added, removed, changed, unchanged
