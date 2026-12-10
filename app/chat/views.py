"""What chat pages show (U5 frontend-components.md section 1; NFR Design PF1)."""

from dataclasses import dataclass
from datetime import datetime

from app.chat.outcome import AnswerOutcome
from app.guides.views import ResolvedCitation


@dataclass(frozen=True)
class ChatThreadSummary:
    id: int
    title: str
    last_activity_at: datetime


@dataclass(frozen=True)
class AnswerView:
    message_id: int
    outcome: AnswerOutcome
    body: str
    uncovered_part: str | None
    citations: list[ResolvedCitation]

    @property
    def is_not_covered(self) -> bool:
        return self.outcome is AnswerOutcome.not_covered


@dataclass(frozen=True)
class ExchangeView:
    question_id: int
    question: str
    answer: AnswerView


@dataclass(frozen=True)
class ChatThreadView:
    thread_id: int | None  # None: a new, empty conversation
    title: str | None
    exchanges: list[ExchangeView]
