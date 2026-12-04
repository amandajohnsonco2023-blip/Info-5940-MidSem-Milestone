"""Course outline storage and scopes (C3; business rules 6). Only writer: replace_structure."""

import logging
from collections.abc import Callable
from dataclasses import dataclass

from sqlmodel import Session, select

from app.clock import Clock
from app.courses import rules
from app.courses.enums import ExamRangeStatus, OutlineStatus
from app.courses.models import (
    Course,
    CourseOutline,
    Exam,
    ExamScope,
    ExtractedOutline,
    GuideScope,
    Lecture,
    RangeScope,
    StructureChange,
    WholeCourseScope,
)
from app.courses.rules import select_exam_lectures, select_range
from app.errors import NotFound, ValidationFailed

__all__ = ["CourseStructureService", "LecturePage", "name_key", "select_exam_lectures"]

log = logging.getLogger(__name__)

TITLE_MAX = 200
TOPICS_MAX = 20
TOPIC_MAX = 100
EXAM_NAME_MAX = 100

MSG_NO_SCHEDULE = "This course has no lecture schedule; choose Whole course"
MSG_CHOOSE_SCOPE = "Choose an exam or a lecture range"
MSG_EMPTY_RANGE = "This range has no lectures"


def name_key(name: str) -> str:
    """Exam match key: casefolded, whitespace collapsed (domain-entities 2.6)."""
    return " ".join(name.split()).casefold()


def _outline_problems(outline: ExtractedOutline) -> list[str]:
    """BR-6.2: validate the whole outline before any change."""
    problems: list[str] = []
    numbers: set[int] = set()
    for lecture in outline.lectures:
        if not rules.LECTURE_NUMBER_MIN <= lecture.number <= rules.LECTURE_NUMBER_MAX:
            problems.append(f"Lecture number {lecture.number} is outside 1-999")
        if lecture.number in numbers:
            problems.append(f"Lecture number {lecture.number} appears twice")
        numbers.add(lecture.number)
        if not 1 <= len(lecture.title.strip()) <= TITLE_MAX:
            problems.append(f"Lecture {lecture.number} title must be 1-200 characters")
        if len(lecture.topics) > TOPICS_MAX:
            problems.append(f"Lecture {lecture.number} has more than 20 topics")
        if any(not 1 <= len(t.strip()) <= TOPIC_MAX for t in lecture.topics):
            problems.append(f"Lecture {lecture.number} topics must be 1-100 characters")
    keys: set[str] = set()
    for exam in outline.exams:
        key = name_key(exam.name)
        if not 1 <= len(exam.name.strip()) <= EXAM_NAME_MAX:
            problems.append("Exam names must be 1-100 characters")
        if key in keys:
            problems.append(f"Exam {exam.name.strip()!r} appears twice")
        keys.add(key)
        for bound in (exam.first_lecture, exam.last_lecture):
            if bound is not None and not 1 <= bound <= 999:
                problems.append(f"Exam {exam.name.strip()!r} has a lecture number outside 1-999")
    return problems


@dataclass(frozen=True)
class LecturePage:
    lecture: Lecture
    prev_id: int | None
    next_id: int | None


class CourseStructureService:
    def __init__(self, session: Session, clock: Clock) -> None:
        self.session = session
        self.clock = clock

    def _lectures(self, course_id: int) -> list[Lecture]:
        return list(
            self.session.exec(
                select(Lecture).where(Lecture.course_id == course_id).order_by(Lecture.number)
            ).all()
        )

    def _exams(self, course_id: int) -> list[Exam]:
        exams = list(self.session.exec(select(Exam).where(Exam.course_id == course_id)).all())
        # By date (exams without a date last), then name.
        exams.sort(key=lambda e: (e.date is None, e.date or 0, e.name))
        return exams

    def _course(self, course_id: int) -> Course:
        course = self.session.get(Course, course_id)
        if course is None:
            raise NotFound("Course not found")
        return course

    def get_outline(self, course_id: int) -> CourseOutline:
        course = self._course(course_id)
        return CourseOutline(course.outline_status, self._lectures(course_id),
                             self._exams(course_id))

    def get_lecture_page(self, course_id: int, lecture_id: int) -> LecturePage:
        """A lecture of this course with previous and next links; other courses give 404."""
        lectures = self._lectures(course_id)
        for index, lecture in enumerate(lectures):
            if lecture.id == lecture_id:
                prev_id = lectures[index - 1].id if index > 0 else None
                next_id = lectures[index + 1].id if index + 1 < len(lectures) else None
                return LecturePage(lecture, prev_id, next_id)
        raise NotFound("Lecture not found")

    def replace_structure(
        self,
        course_id: int,
        outline: ExtractedOutline | None,
        before_remove: Callable[[list[int]], None] | None = None,
    ) -> StructureChange:
        """BR-6.2 to BR-6.8: replace lectures and exams, keeping IDs matched by number / name.

        `outline=None` means no schedule was found. `before_remove(ids)` runs in the same
        transaction before lecture rows are deleted; an exception from it aborts everything.
        """
        if outline is not None and (problems := _outline_problems(outline)):
            raise ValidationFailed({"outline": "; ".join(problems)})
        try:
            course = self._course(course_id)
            change = self._replace_lectures(course_id, outline, before_remove)
            self._replace_exams(course_id, outline)
            course.outline_status = (
                OutlineStatus.no_schedule if outline is None else OutlineStatus.imported
            )
            course.outline_updated_at = self.clock.now()
            self.session.add(course)
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise
        log.info(
            "Outline replaced: course %s (%d added, %d kept, %d removed)",
            course_id, len(change.added), len(change.kept), len(change.removed),
        )
        return change

    def _replace_lectures(self, course_id, outline, before_remove) -> StructureChange:
        current = {lec.number: lec for lec in self._lectures(course_id)}
        incoming = {lec.number: lec for lec in (outline.lectures if outline else [])}
        removed = [current[n] for n in sorted(current.keys() - incoming.keys())]
        if removed and before_remove is not None:
            before_remove([lec.id for lec in removed])
        for lecture in removed:
            self.session.delete(lecture)
        self.session.flush()
        kept, added = [], []
        for number in sorted(incoming):
            data = incoming[number]
            lecture = current.get(number)
            if lecture is None:
                lecture = Lecture(course_id=course_id, number=number, title="")
                added.append(lecture)
            else:
                kept.append(lecture)
            lecture.date = data.date
            lecture.title = data.title.strip()
            lecture.topics = [t.strip() for t in data.topics]
            self.session.add(lecture)
        self.session.flush()
        return StructureChange(
            added=[lec.id for lec in added],
            kept=[lec.id for lec in kept],
            removed=[lec.id for lec in removed],
        )

    def _replace_exams(self, course_id: int, outline: ExtractedOutline | None) -> None:
        current = {exam.name_key: exam for exam in self._exams(course_id)}
        incoming = {name_key(e.name): e for e in (outline.exams if outline else [])}
        for key in current.keys() - incoming.keys():
            self.session.delete(current[key])
        self.session.flush()
        for key, data in incoming.items():
            exam = current.get(key) or Exam(
                course_id=course_id, name="", name_key=key,
                range_status=ExamRangeStatus.not_listed,
            )
            status = rules.classify_exam_range(data.first_lecture, data.last_lecture)
            complete = status is ExamRangeStatus.complete
            exam.name = data.name.strip()
            exam.date = data.date
            exam.range_status = status
            # Every status except complete is stored with no range (BR-6.3).
            exam.first_lecture = data.first_lecture if complete else None
            exam.last_lecture = data.last_lecture if complete else None
            self.session.add(exam)
        self.session.flush()

    def lectures_for_scope(self, course_id: int, scope: GuideScope) -> list[Lecture]:
        """BR-6.14 to BR-6.18 (used by U4)."""
        outline = self.get_outline(course_id)
        if isinstance(scope, WholeCourseScope):
            if outline.has_schedule:
                raise ValidationFailed({"scope": MSG_CHOOSE_SCOPE})
            return []
        if not outline.has_schedule:
            raise ValidationFailed({"scope": MSG_NO_SCHEDULE})
        if isinstance(scope, ExamScope):
            exam = self.session.get(Exam, scope.exam_id)
            if exam is None or exam.course_id != course_id:
                raise NotFound("Exam not found")
            chosen = select_exam_lectures(outline.lectures, exam)
        elif isinstance(scope, RangeScope):
            if scope.first > scope.last:
                raise ValidationFailed({"scope": MSG_EMPTY_RANGE})
            chosen = select_range(outline.lectures, scope.first, scope.last)
        else:  # pragma: no cover - GuideScope is closed
            raise TypeError(scope)
        if not chosen:
            raise ValidationFailed({"scope": MSG_EMPTY_RANGE})
        return chosen
