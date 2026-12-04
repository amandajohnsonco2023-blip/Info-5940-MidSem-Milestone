"""Course tables and value objects (domain-entities.md 2.2-2.6 and 3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date as Date
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import JSON, Column, Index, UniqueConstraint, text
from sqlmodel import Field, SQLModel

from app.accounts.models import User
from app.courses.enums import (
    CourseRequestStatus,
    CourseRole,
    ExamRangeStatus,
    OutlineStatus,
    Season,
)
from app.courses.rules import Term
from app.dbtypes import UTCDateTime

# --- Tables -----------------------------------------------------------------------------------


class Course(SQLModel, table=True):
    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("code", "term_season", "term_year", name="uq_course_code_term"),
    )

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    code: str = Field(max_length=20)  # normalized (BR-1.2)
    term_season: Season
    term_year: int
    website_url: str | None = Field(default=None, max_length=2048)
    student_join_code: str = Field(max_length=8, unique=True)
    instructor_join_code: str = Field(max_length=8, unique=True)
    outline_status: OutlineStatus = OutlineStatus.not_imported
    outline_updated_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    created_by: int = Field(foreign_key="users.id")
    created_at: datetime = Field(sa_type=UTCDateTime)

    @property
    def term(self) -> Term:
        return Term(self.term_season, self.term_year)


class Membership(SQLModel, table=True):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "course_id", name="uq_membership_user_course"),
        Index("ix_membership_course", "course_id"),  # members page (NFR design P3)
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id")
    course_id: int = Field(foreign_key="courses.id")
    role: CourseRole
    joined_at: datetime = Field(sa_type=UTCDateTime)
    role_changed_at: datetime | None = Field(default=None, sa_type=UTCDateTime)


class CourseRequest(SQLModel, table=True):
    __tablename__ = "course_requests"
    __table_args__ = (
        # One open request per user and URL key (BR-5.3).
        Index(
            "uq_course_request_open",
            "submitted_by",
            "website_url_key",
            unique=True,
            sqlite_where=text("status = 'open'"),
        ),
        Index("ix_courserequest_status_created", "status", "created_at"),  # NFR design P3
    )

    id: int | None = Field(default=None, primary_key=True)
    submitted_by: int = Field(foreign_key="users.id")
    course_name: str = Field(max_length=100)
    website_url: str = Field(max_length=2048)
    website_url_key: str = Field(max_length=2048)
    instructor_email: str = Field(max_length=254)
    status: CourseRequestStatus = CourseRequestStatus.open
    created_at: datetime = Field(sa_type=UTCDateTime)
    resolved_by: int | None = Field(default=None, foreign_key="users.id")
    resolved_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    course_id: int | None = Field(default=None, foreign_key="courses.id")


class Lecture(SQLModel, table=True):
    __tablename__ = "lectures"
    __table_args__ = (UniqueConstraint("course_id", "number", name="uq_lecture_course_number"),)

    id: int | None = Field(default=None, primary_key=True)
    course_id: int = Field(foreign_key="courses.id")
    number: int
    date: Date | None = None
    title: str = Field(max_length=200)
    topics: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))


class Exam(SQLModel, table=True):
    __tablename__ = "exams"
    __table_args__ = (UniqueConstraint("course_id", "name_key", name="uq_exam_course_name_key"),)

    id: int | None = Field(default=None, primary_key=True)
    course_id: int = Field(foreign_key="courses.id")
    name: str = Field(max_length=100)
    name_key: str = Field(max_length=100)
    date: Date | None = None
    first_lecture: int | None = None
    last_lecture: int | None = None
    range_status: ExamRangeStatus


# --- Value objects (not tables) ---------------------------------------------------------------


@dataclass(frozen=True)
class CourseContext:
    """Returned by require_member and passed to every course-scoped service method."""

    course: Course
    user: User
    role: CourseRole

    @property
    def is_course_instructor(self) -> bool:
        return self.role is CourseRole.course_instructor


@dataclass(frozen=True)
class CourseWithRole:
    course: Course
    role: CourseRole


@dataclass(frozen=True)
class CourseOutline:
    status: OutlineStatus
    lectures: list[Lecture]
    exams: list[Exam]

    @property
    def has_schedule(self) -> bool:
        return self.status is OutlineStatus.imported and len(self.lectures) > 0


class ExtractedLecture(BaseModel):
    number: int
    date: Date | None = None
    title: str
    topics: list[str] = []


class ExtractedExam(BaseModel):
    name: str
    date: Date | None = None
    first_lecture: int | None = None
    last_lecture: int | None = None


class ExtractedOutline(BaseModel):
    """Input to replace_structure; produced by U2's extractor. None means no schedule."""

    lectures: list[ExtractedLecture]
    exams: list[ExtractedExam]


@dataclass(frozen=True)
class StructureChange:
    added: list[int] = field(default_factory=list)
    kept: list[int] = field(default_factory=list)
    removed: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class ExamScope:
    exam_id: int


@dataclass(frozen=True)
class RangeScope:
    first: int
    last: int


@dataclass(frozen=True)
class WholeCourseScope:
    pass


GuideScope = ExamScope | RangeScope | WholeCourseScope
