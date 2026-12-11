"""Helpers shared by the tools (BR-U4-2.3, BR-U4-3.5)."""

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict

from app.agent.context import ToolContext
from app.agent.registry import ToolError
from app.llm.prompting import quote_content


class Args(BaseModel):
    """Tool arguments: extra fields are refused (domain-entities 3.2)."""

    model_config = ConfigDict(extra="forbid")


class NoArgs(Args):
    pass


def quoted(text: str, label: str = "title") -> str:
    """Titles and passage text written by people or websites are content, never instructions
    (NFR-2; NFR Design AS3)."""
    return quote_content(label, text)


def check_lectures(ctx: ToolContext, lecture_ids: Iterable[int] | None) -> tuple[int, ...] | None:
    """Lectures from model arguments must be in the run's scope (BR-U4-2.3)."""
    if lecture_ids is None:
        return None
    chosen = tuple(dict.fromkeys(lecture_ids))
    for lecture_id in chosen:
        if not ctx.in_scope(lecture_id):
            raise ToolError(f"Lecture {lecture_id} is not in this guide's scope")
    return chosen


def lecture_numbers(ctx: ToolContext, lecture_ids: Iterable[int]) -> list[int]:
    return sorted(ctx.lecture_labels[i][0] for i in lecture_ids if i in ctx.lecture_labels)
