"""Earlier exchanges sent to the model (BR-U5-4; P-U5-3).

Pure. Only the last `CHAT_HISTORY_EXCHANGES` exchanges are sent, as plain text with citation
numbers removed, framed as conversation rather than sources (U5-SEC-2).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

CHAT_HISTORY_EXCHANGES = 3
HISTORY_HEADER = "Earlier in this conversation (not a source):"
_CITATION_NUMBERS = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")


@dataclass(frozen=True)
class ChatHistoryItem:
    question: str
    answer_text: str


def strip_citation_numbers(text: str) -> str:
    return _CITATION_NUMBERS.sub("", text)


def history_for_model(exchanges: Sequence[tuple[str, str]],
                      keep: int = CHAT_HISTORY_EXCHANGES) -> list[ChatHistoryItem]:
    """`exchanges` are (question, saved answer body), oldest first."""
    if keep <= 0:
        return []
    return [ChatHistoryItem(q, strip_citation_numbers(a)) for q, a in list(exchanges)[-keep:]]


def format_user_message(history: Sequence[ChatHistoryItem], question: str) -> str:
    if not history:
        return question
    lines = [HISTORY_HEADER]
    for item in history:
        lines.append(f"Student: {item.question}")
        lines.append(f"Assistant: {item.answer_text}")
    lines += ["", f"New question: {question}"]
    return "\n".join(lines)
