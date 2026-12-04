"""Course enums (pure; stored in the database as their lowercase values)."""

from enum import StrEnum


class CourseRole(StrEnum):
    student = "student"
    course_instructor = "course_instructor"

    @property
    def rank(self) -> int:
        return _ROLE_RANK[self]

    @property
    def label(self) -> str:
        return "Course instructor" if self is CourseRole.course_instructor else "Student"


_ROLE_RANK = {CourseRole.student: 1, CourseRole.course_instructor: 2}


class JoinCodeKind(StrEnum):
    student = "student"
    instructor = "instructor"

    @property
    def role(self) -> CourseRole:
        return CourseRole.student if self is JoinCodeKind.student else CourseRole.course_instructor


class Season(StrEnum):
    Spring = "Spring"
    Summer = "Summer"
    Fall = "Fall"
    Winter = "Winter"


class OutlineStatus(StrEnum):
    not_imported = "not_imported"
    imported = "imported"
    no_schedule = "no_schedule"


class ExamRangeStatus(StrEnum):
    complete = "complete"
    not_listed = "not_listed"
    incomplete = "incomplete"
    unclear = "unclear"

    @property
    def reason(self) -> str | None:
        return _RANGE_REASONS.get(self)


_RANGE_REASONS = {
    ExamRangeStatus.not_listed: "Lecture range not listed on the course website",
    ExamRangeStatus.incomplete: "Lecture range incomplete on the course website",
    ExamRangeStatus.unclear: "Lecture range unclear on the course website",
}


class CourseRequestStatus(StrEnum):
    open = "open"
    created = "created"
    dismissed = "dismissed"
