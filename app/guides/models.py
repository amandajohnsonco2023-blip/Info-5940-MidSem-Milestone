"""Guide tables (domain-entities.md 2.1 to 2.3; NFR Design AP3)."""

from datetime import datetime

from sqlalchemy import JSON, Column, ForeignKey, Index, Integer, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.agent.context import StopReason
from app.dbtypes import UTCDateTime
from app.guides.scopes import GuideScopeKind


class Guide(SQLModel, table=True):
    """One shared guide per course and scope (Q16: A; BR-U4-8.1)."""

    __tablename__ = "guides"
    __table_args__ = (
        UniqueConstraint("course_id", "scope_key", name="uq_guide_scope"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    course_id: int = Field(foreign_key="courses.id")
    scope_kind: GuideScopeKind
    scope_key: str = Field(max_length=40)
    exam_id: int | None = None  # no FK: a website refresh may delete the exam (U1 BR-6.6)
    exam_name: str | None = Field(default=None, max_length=100)
    first_lecture: int | None = None
    last_lecture: int | None = None
    active_job_id: int | None = Field(default=None, foreign_key="jobs.id")
    # The highest version number ever used, so numbers are never reused (BR-U4-8.6).
    last_version_number: int = 0
    created_at: datetime = Field(sa_type=UTCDateTime)
    updated_at: datetime = Field(sa_type=UTCDateTime)


class GuideVersion(SQLModel, table=True):
    """A frozen, validated guide (Q18: A). `number` is `Guide.last_version_number + 1` at save
    time, so numbers are never reused within a guide (BR-U4-8.6)."""

    __tablename__ = "guide_versions"
    __table_args__ = (
        UniqueConstraint("guide_id", "number", name="uq_guide_version_number"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    guide_id: int = Field(foreign_key="guides.id")
    number: int
    created_at: datetime = Field(sa_type=UTCDateTime)
    requester_id: int = Field(foreign_key="users.id")  # audit only; never shown (BR-U4-10.3)
    job_id: int = Field(foreign_key="jobs.id")
    scope_label: str = Field(max_length=200)
    lecture_ids: list[int] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    content: dict = Field(sa_column=Column(JSON, nullable=False))  # a GuideDocument
    no_endorsements: bool = False
    dropped_sections: int = 0
    uncited_items: int = 0
    stop_reason: StopReason
    model_turns: int = 0
    tool_calls: int = 0


class GuideCitation(SQLModel, table=True):
    """One cited source per section of a version (BR-U4-4.7)."""

    __tablename__ = "guide_citations"
    __table_args__ = (
        UniqueConstraint("version_id", "section_index", "number", name="uq_guide_citation"),
        Index("ix_guide_citation_version", "version_id"),
        Index("ix_guide_citation_source", "source_id"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    version_id: int = Field(foreign_key="guide_versions.id")
    section_index: int
    number: int
    # NULL once the source is deleted: shown as "(removed note)" (BR-U4-9.1).
    source_id: int | None = Field(default=None, sa_column=Column(
        Integer, ForeignKey("sources.id", ondelete="SET NULL"), nullable=True))
    passage_ids: list[int] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
