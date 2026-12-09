"""Lecture suggestion: schema, prompt and filtering (BR-U2-5; FD Q14: A, Q15: A).

Pure. The model's answer is only trusted through `select_suggestions` (P-6.11).
"""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.ingestion.limits import MAX_SUGGESTIONS, SUGGESTION_INPUT_CHARS
from app.llm.prompting import CONTENT_RULE, quote_content
from app.llm.types import Message


class SuggestionConfidence(StrEnum):
    high = "high"
    medium = "medium"
    low = "low"


_RANK = {SuggestionConfidence.high: 0, SuggestionConfidence.medium: 1,
         SuggestionConfidence.low: 2}


class LectureSuggestion(BaseModel):
    lecture_number: int
    confidence: SuggestionConfidence


class LectureSuggestionResult(BaseModel):
    suggestions: list[LectureSuggestion] = Field(default_factory=list)


SYSTEM = (
    "You match a student's course notes to the lectures they cover. You are given the "
    "course's lecture outline and the start of one note. Answer with the lecture numbers "
    f"the note covers (at most {MAX_SUGGESTIONS}), each with a confidence of high, medium or "
    "low. Use only lecture numbers from the outline. If you are unsure, return an empty "
    "list. " + CONTENT_RULE
)


def outline_lines(lectures) -> str:
    """One line per lecture: number, date, title, topics."""
    lines = []
    for lecture in lectures:
        date = lecture.date.isoformat() if lecture.date else "date not listed"
        topics = ", ".join(lecture.topics)
        lines.append(f"L{lecture.number} ({date}): {lecture.title}"
                     + (f" - topics: {topics}" if topics else ""))
    return "\n".join(lines)


def suggestion_messages(lectures, note_title: str, note_text: str) -> list[Message]:
    excerpt = note_text[:SUGGESTION_INPUT_CHARS]
    return [Message.user(
        "Course outline:\n" + outline_lines(lectures) + "\n\nThe note:\n"
        + quote_content(note_title, excerpt)
    )]


def select_suggestions(raw: list[LectureSuggestion], valid_numbers: set[int],
                       limit: int = MAX_SUGGESTIONS) -> list[int]:
    """BR-U2-5.4: drop unknown numbers and low confidence, de-duplicate keeping the higher
    confidence, order high before medium then by number, keep at most `limit`."""
    best: dict[int, SuggestionConfidence] = {}
    for item in raw:
        if item.lecture_number not in valid_numbers:
            continue
        if item.confidence is SuggestionConfidence.low:
            continue
        current = best.get(item.lecture_number)
        if current is None or _RANK[item.confidence] < _RANK[current]:
            best[item.lecture_number] = item.confidence
    ordered = sorted(best.items(), key=lambda kv: (_RANK[kv[1]], kv[0]))
    return [number for number, _ in ordered[:limit]]
