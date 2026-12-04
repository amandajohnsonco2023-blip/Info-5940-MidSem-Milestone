"""Outline storage and scopes: P-3.11, P-3.12 and business rules 6 examples."""

from datetime import date

import pytest
from hypothesis import given, settings
from sqlmodel import select

from app.courses.enums import ExamRangeStatus, OutlineStatus
from app.courses.models import (
    Course,
    Exam,
    ExamScope,
    ExtractedExam,
    ExtractedLecture,
    ExtractedOutline,
    Lecture,
    RangeScope,
    WholeCourseScope,
)
from app.courses.structure import CourseStructureService
from app.errors import NotFound, ValidationFailed
from tests.helpers import FixedClock, make_course, make_user, scratch_database
from tests.strategies import extracted_outlines


def lecture_ids(session, course_id) -> dict[int, int]:
    rows = session.exec(select(Lecture).where(Lecture.course_id == course_id)).all()
    return {lec.number: lec.id for lec in rows}


def exam_state(session, course_id):
    rows = session.exec(select(Exam).where(Exam.course_id == course_id)).all()
    return sorted((e.name_key, e.id, e.first_lecture, e.last_lecture, e.range_status)
                  for e in rows)


# deadline=None: database-backed (tech-stack-decisions 4.2).
@settings(max_examples=40, deadline=None)
@given(extracted_outlines(), extracted_outlines())
def test_p_3_11_replace_keeps_ids_by_number_and_reports_removed(first, second):
    """P-3.11 (invariant)."""
    with scratch_database() as (_, session):
        course = make_course(session, make_user(session, instructor=True))
        service = CourseStructureService(session, FixedClock())
        service.replace_structure(course.id, first)
        before = lecture_ids(session, course.id)
        seen: list[list[int]] = []
        service.replace_structure(course.id, second, before_remove=seen.append)
        after = lecture_ids(session, course.id)
        assert set(after) == {lec.number for lec in second.lectures}
        for number in set(before) & set(after):
            assert after[number] == before[number]
        gone = sorted(before[n] for n in set(before) - set(after))
        assert (sorted(seen[0]) if seen else []) == gone


@settings(max_examples=40, deadline=None)
@given(extracted_outlines())
def test_p_3_12_replacing_twice_equals_replacing_once(outline):
    """P-3.12 (idempotence)."""
    with scratch_database() as (_, session):
        course = make_course(session, make_user(session, instructor=True))
        service = CourseStructureService(session, FixedClock())
        service.replace_structure(course.id, outline)
        once = (lecture_ids(session, course.id), exam_state(session, course.id))
        change = service.replace_structure(course.id, outline)
        assert (lecture_ids(session, course.id), exam_state(session, course.id)) == once
        assert change.added == [] and change.removed == []


def outline(*numbers, exams=()) -> ExtractedOutline:
    return ExtractedOutline(
        lectures=[ExtractedLecture(number=n, title=f"Lecture {n}", topics=["t"])
                  for n in numbers],
        exams=[ExtractedExam(name=name, first_lecture=a, last_lecture=b) for name, a, b in exams],
    )


@pytest.fixture
def course(session):
    return make_course(session, make_user(session, instructor=True))


def test_exam_ranges_are_classified_and_unclear_ranges_dropped(session, clock, course):
    service = CourseStructureService(session, clock)
    service.replace_structure(course.id, outline(1, 2, 3, exams=[
        ("Prelim 1", 1, 2), ("Prelim 2", 3, None), ("Final", None, None), ("Quiz", 3, 1)]))
    exams = {e.name: e for e in session.exec(select(Exam)).all()}
    assert exams["Prelim 1"].range_status is ExamRangeStatus.complete
    assert (exams["Prelim 2"].range_status, exams["Prelim 2"].first_lecture) == (
        ExamRangeStatus.incomplete, None)
    assert exams["Final"].range_status is ExamRangeStatus.not_listed
    assert (exams["Quiz"].range_status, exams["Quiz"].last_lecture) == (
        ExamRangeStatus.unclear, None)
    refreshed = session.get(Course, course.id)
    assert refreshed.outline_status is OutlineStatus.imported
    assert refreshed.outline_updated_at == clock.now()


def test_invalid_outline_changes_nothing(session, clock, course):
    service = CourseStructureService(session, clock)
    service.replace_structure(course.id, outline(1, 2))
    bad = outline(3, 3, exams=[("Final", None, None), ("final ", None, None)])
    with pytest.raises(ValidationFailed) as error:
        service.replace_structure(course.id, bad)
    assert "Lecture number 3 appears twice" in error.value.errors["outline"]
    assert "appears twice" in error.value.errors["outline"].split("; ")[-1]
    assert set(lecture_ids(session, course.id)) == {1, 2}


def test_no_schedule_removes_everything_after_the_hook(session, clock, course):
    service = CourseStructureService(session, clock)
    service.replace_structure(course.id, outline(1, 2, exams=[("Final", 1, 2)]))
    seen = []
    change = service.replace_structure(course.id, None, before_remove=seen.append)
    assert len(seen[0]) == 2 and change.removed == seen[0]
    assert lecture_ids(session, course.id) == {} and exam_state(session, course.id) == []
    assert session.get(Course, course.id).outline_status is OutlineStatus.no_schedule


def test_hook_failure_aborts_the_replacement(session, clock, course):
    service = CourseStructureService(session, clock)
    service.replace_structure(course.id, outline(1, 2))

    def refuse(ids):
        raise RuntimeError("tagged notes could not be updated")

    with pytest.raises(RuntimeError):
        service.replace_structure(course.id, outline(1), before_remove=refuse)
    assert set(lecture_ids(session, course.id)) == {1, 2}


def test_outline_and_lecture_page(session, clock, course):
    service = CourseStructureService(session, clock)
    service.replace_structure(course.id, ExtractedOutline(
        lectures=[ExtractedLecture(number=n, title=f"L{n}") for n in (3, 1, 2)],
        exams=[ExtractedExam(name="B", date=date(2026, 12, 1)),
               ExtractedExam(name="A", date=date(2026, 10, 1)), ExtractedExam(name="C")]))
    result = service.get_outline(course.id)
    assert [lec.number for lec in result.lectures] == [1, 2, 3]
    assert [e.name for e in result.exams] == ["A", "B", "C"]
    assert result.has_schedule
    ids = lecture_ids(session, course.id)
    page = service.get_lecture_page(course.id, ids[2])
    assert (page.prev_id, page.next_id) == (ids[1], ids[3])
    other = make_course(session, make_user(session, instructor=True))
    with pytest.raises(NotFound):
        service.get_lecture_page(other.id, ids[2])


def test_lectures_for_scope_rules(session, clock, course):
    service = CourseStructureService(session, clock)
    with pytest.raises(ValidationFailed) as error:
        service.lectures_for_scope(course.id, RangeScope(1, 2))
    assert error.value.errors == {
        "scope": "This course has no lecture schedule; choose Whole course"}
    assert service.lectures_for_scope(course.id, WholeCourseScope()) == []

    service.replace_structure(course.id, outline(1, 2, 4, 5, exams=[
        ("Prelim 1", 2, 4), ("Final", None, None)]))
    exams = {e.name: e.id for e in session.exec(select(Exam)).all()}
    assert [x.number for x in service.lectures_for_scope(course.id,
                                                         ExamScope(exams["Prelim 1"]))] == [2, 4]
    assert [x.number for x in service.lectures_for_scope(course.id, RangeScope(4, 9))] == [4, 5]
    for scope, message in [
        (WholeCourseScope(), "Choose an exam or a lecture range"),
        (RangeScope(3, 3), "This range has no lectures"),
        (RangeScope(5, 2), "This range has no lectures"),
        (ExamScope(exams["Final"]), "This range has no lectures"),
    ]:
        with pytest.raises(ValidationFailed) as error:
            service.lectures_for_scope(course.id, scope)
        assert error.value.errors == {"scope": message}
    other = make_course(session, make_user(session, instructor=True))
    CourseStructureService(session, clock).replace_structure(
        other.id, outline(1, exams=[("Other exam", 1, 1)]))
    other_exam = session.exec(select(Exam).where(Exam.course_id == other.id)).one()
    with pytest.raises(NotFound):
        service.lectures_for_scope(course.id, ExamScope(other_exam.id))
