"""Builds the conversation sent on each step (NFR Design AP1; Q4: B, clarification 1: A). Pure.

The runner keeps every tool result in full and rebuilds the tool messages before each call:
- each passage's text is shown only where it first appears among the recent tool calls; later
  copies say "(already shown above)";
- only the last `keep_recent` tool calls keep `retrieve_passages` text; older search results
  keep their passage markers and source titles with "(text removed ...)";
- results of other tools are small and always sent in full;
- model turns are sent back exactly as received, so `ToolCall.signature`s are unchanged (CD17).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.llm.types import Message, ToolResult

RETRIEVE = "retrieve_passages"
ALREADY_SHOWN = "(already shown above)"
TEXT_REMOVED = "(text removed to save space; search again to see it)"


@dataclass(frozen=True)
class ToolRecord:
    """One executed (or refused) tool call. `index` counts tool calls in the run from 1."""

    index: int
    call_id: str
    name: str
    content: dict[str, Any]


@dataclass(frozen=True)
class ToolRound:
    records: tuple[ToolRecord, ...]


HistoryItem = Message | ToolRound


def _passages(record: ToolRecord) -> list[dict[str, Any]] | None:
    passages = record.content.get("passages") if record.name == RETRIEVE else None
    return passages if isinstance(passages, list) else None


def build_messages(first: Message, history: Sequence[HistoryItem],
                   keep_recent: int) -> list[Message]:
    records = [r for item in history if isinstance(item, ToolRound) for r in item.records]
    total = len(records)
    recent_from = total - keep_recent + 1  # records with index >= this keep their text
    visible: set[str] = set()
    contents: dict[int, dict[str, Any]] = {}
    for record in records:
        passages = _passages(record)
        if passages is None:
            contents[record.index] = record.content
            continue
        recent = keep_recent > 0 and record.index >= recent_from
        shown = []
        for passage in passages:
            marker = str(passage.get("marker", ""))
            entry = dict(passage)
            if not recent:
                entry["text"] = TEXT_REMOVED
            elif marker in visible:
                entry["text"] = ALREADY_SHOWN
            else:
                visible.add(marker)
            shown.append(entry)
        contents[record.index] = {**record.content, "passages": shown}

    messages = [first]
    for item in history:
        if isinstance(item, ToolRound):
            messages.append(Message(role="tool", tool_results=tuple(
                ToolResult(r.call_id, r.name, contents[r.index]) for r in item.records)))
        else:
            messages.append(item)
    return messages
