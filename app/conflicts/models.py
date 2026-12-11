"""Conflict tables (domain-entities.md 2.5 to 2.8)."""

from datetime import datetime

from sqlalchemy import Column, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.conflicts.enums import ConflictStatus
from app.dbtypes import UTCDateTime


class Conflict(SQLModel, table=True):
    """Keyed by (course, lecture or none, normalized topic) (BR-U3-6.6). SQLite treats null
    lecture IDs as distinct in the unique index, so the service also checks the key."""

    __tablename__ = "conflicts"
    __table_args__ = (
        UniqueConstraint("course_id", "lecture_id", "topic_key", name="uq_conflict_key"),
        Index("ix_conflict_course_status", "course_id", "status"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    course_id: int = Field(foreign_key="courses.id")
    # Set to NULL when a Refresh removes the lecture (BR-U3-9.4); foreign keys are enforced.
    lecture_id: int | None = Field(default=None, sa_column=Column(
        Integer, ForeignKey("lectures.id", ondelete="SET NULL"), nullable=True))
    topic: str = Field(max_length=200)
    topic_key: str = Field(max_length=200)
    status: ConflictStatus = ConflictStatus.open
    majority_version_id: int | None = None  # no FK: versions are replaced on re-comparison
    created_at: datetime = Field(sa_type=UTCDateTime)
    updated_at: datetime = Field(sa_type=UTCDateTime)


class ConflictVersion(SQLModel, table=True):
    __tablename__ = "conflict_versions"
    __table_args__ = (
        Index("ix_conflict_version_conflict", "conflict_id"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    conflict_id: int = Field(foreign_key="conflicts.id")
    position: int
    statement: str = Field(sa_column=Column(Text, nullable=False))


class ConflictSupport(SQLModel, table=True):
    """The sources behind a version, with a quoted excerpt (Q16: A). Survives re-indexing
    because it never stores passage IDs."""

    __tablename__ = "conflict_supports"
    __table_args__ = (
        UniqueConstraint("version_id", "source_id", name="uq_support_version_source"),
        Index("ix_support_source", "source_id"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    version_id: int = Field(foreign_key="conflict_versions.id")
    source_id: int = Field(foreign_key="sources.id")
    excerpt: str = Field(sa_column=Column(Text, nullable=False))


class ConflictResolution(SQLModel, table=True):
    __tablename__ = "conflict_resolutions"
    __table_args__ = (
        UniqueConstraint("conflict_id", name="uq_resolution_conflict"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    conflict_id: int = Field(foreign_key="conflicts.id")
    version_id: int = Field(foreign_key="conflict_versions.id")
    resolved_by: int = Field(foreign_key="users.id")
    resolved_at: datetime = Field(sa_type=UTCDateTime)
