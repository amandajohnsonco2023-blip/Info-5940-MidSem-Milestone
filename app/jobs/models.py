"""Job tables and the status view (domain-entities.md 2.7, 2.8 and 3)."""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import Index, text
from sqlmodel import Field, SQLModel

from app.dbtypes import UTCDateTime
from app.jobs.enums import JobKind, JobStatus


class Job(SQLModel, table=True):
    __tablename__ = "jobs"
    __table_args__ = (
        # At most one active job per course for the exclusive kinds (BR-8.4, NFR design S5).
        Index(
            "uq_job_active_exclusive",
            "course_id",
            "kind",
            unique=True,
            sqlite_where=text(
                "status IN ('queued', 'running') AND kind IN ('site_import', 'course_analysis')"
            ),
        ),
        Index("ix_job_course_kind_status", "course_id", "kind", "status"),  # NFR design P3
    )

    id: int | None = Field(default=None, primary_key=True)
    course_id: int = Field(foreign_key="courses.id")
    requester_id: int = Field(foreign_key="users.id")
    kind: JobKind
    status: JobStatus = JobStatus.queued
    created_at: datetime = Field(sa_type=UTCDateTime)
    started_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    finished_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    result_ref: str | None = Field(default=None, max_length=200)
    error_message: str | None = Field(default=None, max_length=300)


class JobEvent(SQLModel, table=True):
    __tablename__ = "job_events"
    __table_args__ = (Index("ix_jobevent_job", "job_id", "id"),)  # NFR design P3

    id: int | None = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="jobs.id")
    created_at: datetime = Field(sa_type=UTCDateTime)
    message: str = Field(max_length=200)  # plain text, always escaped (BR-9.3)
    step: int | None = None
    total: int | None = None


@dataclass(frozen=True)
class JobStatusView:
    """What the job-status partial shows (BR-8.8, BR-8.9)."""

    job_id: int
    course_id: int
    kind: JobKind
    status: JobStatus
    message: str
    step: int | None = None
    total: int | None = None
    events: list[JobEvent] = field(default_factory=list)  # filled only when final
    error_message: str | None = None
    result_ref: str | None = None

    @property
    def is_final(self) -> bool:
        return self.status.is_final
