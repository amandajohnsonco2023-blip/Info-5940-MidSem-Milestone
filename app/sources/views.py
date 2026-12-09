"""Anonymity-safe views of sources (domain-entities.md 3.1). Templates only ever get these."""

from dataclasses import dataclass, field
from datetime import datetime

from app.sources.enums import IndexingStatus, SourceKind


@dataclass(frozen=True)
class LectureRef:
    id: int
    number: int
    title: str


@dataclass(frozen=True)
class PublicSource:
    """Never contains uploader_id, nor an anonymous uploader's name for other students."""

    id: int
    course_id: int
    kind: SourceKind
    kind_label: str
    title: str
    author_label: str
    is_mine: bool
    lectures: tuple[LectureRef, ...]
    indexing_status: IndexingStatus
    retag_needed: bool
    created_at: datetime
    updated_at: datetime
    origin_label: str | None = None

    @property
    def lecture_ids(self) -> list[int]:
        return [lecture.id for lecture in self.lectures]


@dataclass(frozen=True)
class PublicSourceDetail:
    source: PublicSource
    text: str
    original_filename: str | None
    origin_url: str | None
    can_edit_tags: bool
    can_change_name: bool
    can_replace: bool
    can_delete: bool
    can_retry: bool
    anonymous: bool
    processing_job_id: int | None


@dataclass(frozen=True)
class SourceFilters:
    """At most one filter is set (Notes page, BR-U2-15.3)."""

    lecture_id: int | None = None
    untagged: bool = False
    instructor_only: bool = False


@dataclass(frozen=True)
class LectureNoteCounts:
    lecture_id: int
    notes: int = 0
    instructor_material: int = 0


@dataclass(frozen=True)
class CoursePageSources:
    """What U2 adds to U1's course page (BR-U2-15.5, 15.6)."""

    counts: dict[int, LectureNoteCounts] = field(default_factory=dict)
    untagged: list[PublicSource] = field(default_factory=list)
    website_sources: list[PublicSource] = field(default_factory=list)
    retag_count: int = 0
