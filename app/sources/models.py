"""Source tables (domain-entities.md 2.1, 2.2; NFR design UP2 indexes)."""

from datetime import datetime

from sqlalchemy import JSON, Column, Index, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.dbtypes import UTCDateTime
from app.sources.enums import FileType, IndexingStatus, SourceKind


class Source(SQLModel, table=True):
    __tablename__ = "sources"
    __table_args__ = (
        Index("ix_source_course_kind_created", "course_id", "kind", "created_at"),
        Index("ix_source_course_hash", "course_id", "content_hash"),
        # IDs are never reused after a delete, so old guide citations can't point at a new
        # note (CD14).
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    course_id: int = Field(foreign_key="courses.id")
    kind: SourceKind
    uploader_id: int | None = Field(default=None, foreign_key="users.id")
    title: str = Field(max_length=200)
    anonymous: bool = False
    file_type: FileType
    original_filename: str | None = Field(default=None, max_length=255)
    origin_url: str | None = Field(default=None, max_length=2048)
    text: str = Field(sa_column=Column(Text, nullable=False))
    content_hash: str = Field(max_length=64)
    # PDF only: [[page number, start offset in text], ...] so re-indexing keeps page ranges.
    page_starts: list[list[int]] = Field(default_factory=list,
                                         sa_column=Column(JSON, nullable=False))
    indexing_status: IndexingStatus = IndexingStatus.processing
    processing_job_id: int | None = Field(default=None, foreign_key="jobs.id")
    suggested_lecture_ids: list[int] = Field(default_factory=list,
                                             sa_column=Column(JSON, nullable=False))
    retag_needed: bool = False
    weight: float = 1.0  # written only by U3's WeightService
    created_at: datetime = Field(sa_type=UTCDateTime)
    updated_at: datetime = Field(sa_type=UTCDateTime)


class SourceLectureTag(SQLModel, table=True):
    __tablename__ = "source_lecture_tags"
    __table_args__ = (
        UniqueConstraint("source_id", "lecture_id", name="uq_tag_source_lecture"),
        Index("ix_tag_lecture", "lecture_id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    source_id: int = Field(foreign_key="sources.id")
    lecture_id: int = Field(foreign_key="lectures.id")
    created_at: datetime = Field(sa_type=UTCDateTime)
