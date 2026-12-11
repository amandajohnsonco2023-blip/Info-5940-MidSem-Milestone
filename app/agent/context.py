"""What tools see during one agent run (domain-entities.md section 3.1).

The course, the scope and the acting viewer come from here, never from model arguments
(BR-U4-2.3). The acting viewer is an in-memory course student who uploaded nothing, so tools
show anonymous notes as "Anonymous classmate" whoever asked for the run (BR-U4-2.2, AS1).
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from sqlmodel import Session

from app.clock import Clock
from app.conflicts.views import ConflictView, ResolvedConflict
from app.courses.enums import CourseRole
from app.courses.models import Course, CourseContext
from app.coverage.report import CoverageReport
from app.llm.types import ModelClient
from app.retrieval.views import RetrievedPassage

ACTING_USER_ID = 0  # matches no real user: IDs start at 1


class StopReason(StrEnum):
    final_answer = "final_answer"
    final_after_cap = "final_after_cap"


@dataclass(frozen=True)
class ActingUser:
    """Never saved, logged or shown (NFR Design AS1)."""

    id: int = ACTING_USER_ID
    name: str = "Study guide agent"
    display_name: str = "Study guide agent"
    email: str = ""
    is_instructor: bool = False


def acting_context(course: Course) -> CourseContext:
    user = ActingUser()
    return CourseContext(course=course, user=user, role=CourseRole.student)  # type: ignore


@dataclass
class RunState:
    """Filled by tools during one run; read by the guide service afterwards."""

    retrieved: dict[int, RetrievedPassage] = field(default_factory=dict)
    found_conflicts: dict[int, ConflictView] = field(default_factory=dict)
    resolved_conflicts: dict[int, ResolvedConflict] = field(default_factory=dict)
    gaps: CoverageReport | None = None
    model_turns: int = 0
    tool_calls: int = 0
    tool_errors: int = 0

    def retrieved_sources(self) -> dict[int, int]:
        """Passage ID -> source ID, for the citation validator."""
        return {pid: p.public_source.id for pid, p in self.retrieved.items()}

    def conflict_ids(self) -> set[int]:
        return set(self.found_conflicts) | set(self.resolved_conflicts)


@dataclass
class ToolContext:
    acting: CourseContext
    session: Session
    model: ModelClient
    clock: Clock
    scope_lecture_ids: tuple[int, ...] | None  # None: whole course
    scope_label: str
    has_schedule: bool
    thin_threshold: int
    # lecture ID -> (number, title) for the lectures in scope (empty without a schedule)
    lecture_labels: dict[int, tuple[int, str]] = field(default_factory=dict)
    run: RunState = field(default_factory=RunState)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def course_id(self) -> int:
        assert self.acting.course.id is not None
        return self.acting.course.id

    def in_scope(self, lecture_id: int) -> bool:
        return self.scope_lecture_ids is None or lecture_id in self.scope_lecture_ids


@dataclass(frozen=True)
class AgentOutput:
    text: str
    stop_reason: StopReason
    run: RunState
