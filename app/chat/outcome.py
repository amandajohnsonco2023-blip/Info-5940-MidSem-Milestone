"""What a validated chat answer becomes (BR-U5-3.2 to 3.5; P-U5-1, P-U5-2).

Pure. Input is U4's `CitedOutput` for one answer; output is the `ChatAnswer` that is saved.
Blocks without a valid citation are removed, except one line starting with
`NOT_COVERED_PREFIX`, which becomes `uncovered_part`. With no cited block left, the answer is
the fixed `NOT_COVERED` message.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.agent.citations import BlockKind, CitedBlock, CitedOutput
from app.agent.prompts import NOT_COVERED_PREFIX

NOT_COVERED = "The course notes and website don't cover this question."

__all__ = ["NOT_COVERED", "NOT_COVERED_PREFIX", "AnswerOutcome", "ChatAnswer", "decide_answer",
           "not_covered_answer", "number_citations"]


class AnswerOutcome(StrEnum):
    cited = "cited"
    partly_covered = "partly_covered"
    not_covered = "not_covered"


@dataclass(frozen=True)
class ChatAnswer:
    outcome: AnswerOutcome
    body: str
    cited_source_ids: tuple[int, ...] = ()
    uncovered_part: str | None = None


def not_covered_answer() -> ChatAnswer:
    return ChatAnswer(AnswerOutcome.not_covered, NOT_COVERED)


def _is_not_covered_line(block: CitedBlock) -> bool:
    return block.kind in (BlockKind.paragraph, BlockKind.list_item) and \
        block.text.strip().startswith(NOT_COVERED_PREFIX)


def number_citations(blocks: list[tuple[CitedBlock, tuple[int, ...]]]
                     ) -> tuple[str, tuple[int, ...]]:
    """`blocks` pairs each kept block with the source IDs it cites, in order. Numbers are given
    1..k in order of first use; the body is Markdown with `[n]` markers after each block."""
    numbers: dict[int, int] = {}
    lines: list[str] = []
    for block, source_ids in blocks:
        cites = []
        for source_id in source_ids:
            if source_id not in numbers:
                numbers[source_id] = len(numbers) + 1
            if numbers[source_id] not in cites:
                cites.append(numbers[source_id])
        marker = "".join(f"[{n}]" for n in cites)
        text = f"{block.text.strip()} {marker}".rstrip()
        if block.kind is BlockKind.list_item:
            bullet = "1." if block.ordered else "-"
            lines.append(f"{'  ' * block.depth}{bullet} {text}")
        else:
            if lines:
                lines.append("")
            lines.append(text)
    ordered = tuple(sorted(numbers, key=numbers.__getitem__))
    return "\n".join(lines).strip(), ordered


def decide_answer(cited: CitedOutput) -> ChatAnswer:
    """BR-U5-3.2 to 3.4. Headings and disagreement blocks are not used in chat answers."""
    kept: list[tuple[CitedBlock, tuple[int, ...]]] = []
    uncovered: str | None = None
    for section in cited.sections:
        by_number = {c.number: c.source_id for c in section.citations}
        for block in section.blocks:
            if block.kind not in (BlockKind.paragraph, BlockKind.list_item):
                continue
            if _is_not_covered_line(block):
                rest = block.text.strip()[len(NOT_COVERED_PREFIX):].strip()
                uncovered = rest or uncovered  # the last one wins (BR-U5-3.4)
                continue
            sources = tuple(by_number[n] for n in block.cites if n in by_number)
            if block.no_source or not sources:
                continue  # uncited text is removed (BR-U5-3.2)
            kept.append((block, sources))
    if not kept:
        return not_covered_answer()
    body, source_ids = number_citations(kept)
    if uncovered:
        return ChatAnswer(AnswerOutcome.partly_covered, body, source_ids, uncovered)
    return ChatAnswer(AnswerOutcome.cited, body, source_ids)
