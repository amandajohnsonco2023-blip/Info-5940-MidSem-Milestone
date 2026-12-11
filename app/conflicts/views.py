"""What conflict pages, guides and the coverage view see (domain-entities 3.3). Pure."""

from dataclasses import dataclass
from datetime import datetime

from app.conflicts.enums import ConflictStatus, VersionLabel
from app.sources.views import LectureRef, PublicSource


@dataclass(frozen=True)
class SupportView:
    source: PublicSource
    excerpt: str


@dataclass(frozen=True)
class ConflictVersionView:
    id: int
    statement: str
    labels: tuple[VersionLabel, ...]
    count: int
    supports: tuple[SupportView, ...]
    chosen: bool

    @property
    def label_texts(self) -> tuple[str, ...]:
        return tuple(label.label for label in self.labels)


@dataclass(frozen=True)
class ConflictView:
    id: int
    course_id: int
    topic: str
    lecture: LectureRef | None
    status: ConflictStatus
    versions: tuple[ConflictVersionView, ...]
    split: bool  # "Sources are split": a tie and no staff choice
    resolved_at: datetime | None
    updated_at: datetime

    @property
    def chosen(self) -> ConflictVersionView | None:
        return next((v for v in self.versions if v.chosen), None)


@dataclass(frozen=True)
class ComparisonResult:
    """`found` is False when there is no factual conflict or the comparison was skipped."""

    found: bool
    conflict: ConflictView | None = None

    @property
    def conflict_id(self) -> int | None:
        return self.conflict.id if self.conflict else None


@dataclass(frozen=True)
class ResolvedConflict:
    """For U4 guides: the staff choice, with the other versions listed beneath (BR-U3-8.4)."""

    conflict_id: int
    topic: str
    lecture_id: int | None
    chosen: ConflictVersionView
    others: tuple[ConflictVersionView, ...]
