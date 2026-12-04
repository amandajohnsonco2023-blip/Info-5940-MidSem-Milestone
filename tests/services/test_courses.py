"""Courses, joining, join codes and course requests (business rules 3-5, 11; S6, D3)."""

import itertools
import logging
from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.courses.enums import CourseRequestStatus, CourseRole, JoinCodeKind, Season
from app.courses.forms import CourseForm, CourseRequestForm
from app.courses.models import Course, CourseRequest, Membership
from app.courses.requests import (
    CourseRequestService,
    DuplicateRequest,
    RequestAlreadyHandled,
)
from app.courses.rules import JOIN_ALPHABET
from app.courses.services import (
    CourseExists,
    CourseService,
    JoinCodeExhausted,
    MembershipService,
)
from app.errors import PermissionDenied, RetryLimitReached, ValidationFailed
from app.rerun import MAX_ATTEMPTS
from tests.helpers import add_member, context, make_course, make_user


def course_form(**overrides) -> CourseForm:
    data = dict(name="Applied ML", code="info 5940", season=Season.Fall, year=2026,
                website_url="https://www.cornell.edu/info5940")
    data.update(overrides)
    return CourseForm(**data)


# --- Create (US-2.1) -----------------------------------------------------------------------


def test_create_course_adds_creator_membership_and_two_codes(session, clock):
    prof = make_user(session, instructor=True)
    course = CourseService(session, clock).create_course(prof, course_form())
    assert course.code == "INFO 5940" and course.outline_status.value == "not_imported"
    assert course.student_join_code != course.instructor_join_code
    for code in (course.student_join_code, course.instructor_join_code):
        assert len(code) == 8 and set(code) <= set(JOIN_ALPHABET)
    membership = session.exec(select(Membership).where(Membership.course_id == course.id)).one()
    assert membership.user_id == prof.id and membership.role is CourseRole.course_instructor


def test_only_instructor_accounts_create_courses(session, clock):
    student = make_user(session)
    with pytest.raises(PermissionDenied):
        CourseService(session, clock).create_course(student, course_form())
    assert session.exec(select(Course)).all() == []


def test_duplicate_course_code_and_term(session, clock):
    prof = make_user(session, instructor=True)
    service = CourseService(session, clock)
    service.create_course(prof, course_form())
    with pytest.raises(CourseExists) as error:
        service.create_course(prof, course_form(code="INFO  5940", name="Other"))
    assert error.value.errors == {"code": "INFO 5940 already exists for Fall 2026"}
    service.create_course(prof, course_form(season=Season.Spring))  # another term is fine


def test_join_code_collision_with_either_column_draws_again(session, clock):
    """S6: a drawn code used as another course's instructor code is skipped."""
    prof = make_user(session, instructor=True)
    existing = make_course(session, prof)
    taken = existing.instructor_join_code
    draws = iter(list(taken) + list("ABCDEFGH") + list("HGFEDCBA"))
    service = CourseService(session, clock, choice=lambda alphabet: next(draws))
    course = service.create_course(prof, course_form())
    assert course.student_join_code == "ABCDEFGH"
    assert course.instructor_join_code == "HGFEDCBA"


def test_join_code_gives_up_after_ten_draws(session, clock):
    """BR-4.2: every draw repeats an existing code, so creation stops after 10 draws."""
    prof = make_user(session, instructor=True)
    existing = make_course(session, prof)
    repeat = itertools.cycle(existing.student_join_code)
    service = CourseService(session, clock, choice=lambda alphabet: next(repeat))
    with pytest.raises(JoinCodeExhausted):
        service.create_course(prof, course_form())
    assert session.exec(select(Course)).all() == [existing]


def test_simultaneous_code_collision_reruns_at_most_three_times(session, clock, monkeypatch):
    """D3 / BR-11.1: an insert that always collides runs exactly 3 times, then 409."""
    prof = make_user(session, instructor=True)
    service = CourseService(session, clock)
    attempts = []
    original = service.insert_course

    def always_collides(creator, form):
        attempts.append(1)
        original(creator, form)
        raise IntegrityError("INSERT", {}, Exception(
            "UNIQUE constraint failed: courses.student_join_code"))

    monkeypatch.setattr(service, "insert_course", always_collides)
    with pytest.raises(RetryLimitReached):
        service.create_course(prof, course_form())
    assert len(attempts) == MAX_ATTEMPTS == 3
    assert session.exec(select(Course)).all() == []  # nothing was saved


def test_forced_failure_midway_leaves_nothing(session, clock, monkeypatch):
    """U1-REL-7: course plus membership plus codes are all-or-nothing."""
    prof = make_user(session, instructor=True)
    service = CourseService(session, clock)
    monkeypatch.setattr(Membership, "__init__", _explode)
    with pytest.raises(RuntimeError):
        service.create_course(prof, course_form())
    monkeypatch.undo()
    assert session.exec(select(Course)).all() == []


def _explode(*args, **kwargs):
    raise RuntimeError("forced failure after the course row was flushed")


def test_list_my_courses_newest_term_first(session, clock):
    prof = make_user(session, instructor=True)
    service = CourseService(session, clock)
    service.create_course(prof, course_form(code="B 1", season=Season.Spring, year=2026))
    service.create_course(prof, course_form(code="A 1", season=Season.Fall, year=2026))
    service.create_course(prof, course_form(code="C 1", season=Season.Fall, year=2025))
    service.create_course(prof, course_form(code="A 0", season=Season.Fall, year=2026))
    other = make_user(session, instructor=True)
    service.create_course(other, course_form(code="Z 9"))
    codes = [c.course.code for c in service.list_my_courses(prof)]
    assert codes == ["A 0", "A 1", "B 1", "C 1"]


# --- Join codes and joining (US-2.2 to US-2.4) ---------------------------------------------


@pytest.fixture
def course_setup(session, clock):
    prof = make_user(session, instructor=True)
    course = CourseService(session, clock).create_course(prof, course_form())
    return prof, course


def test_join_with_student_code_then_instructor_code(session, clock, course_setup):
    _, course = course_setup
    student = make_user(session)
    memberships = MembershipService(session, clock)
    first = memberships.join_by_code(student, course.student_join_code.lower())
    assert first.message == "You joined Applied ML" and first.membership.role is CourseRole.student
    again = memberships.join_by_code(student, course.student_join_code)
    assert again.message == "You're already in this course"
    upgraded = memberships.join_by_code(student, course.instructor_join_code)
    assert upgraded.message == "You're now a course instructor in Applied ML"
    assert upgraded.membership.role is CourseRole.course_instructor
    assert upgraded.membership.role_changed_at is not None
    down = memberships.join_by_code(student, course.student_join_code)
    assert down.membership.role is CourseRole.course_instructor  # never goes down (BR-4.7)
    session.refresh(student)
    assert student.is_instructor is False  # BR-4.9


def test_ta_joins_with_instructor_code(session, clock, course_setup):
    _, course = course_setup
    ta = make_user(session)
    result = MembershipService(session, clock).join_by_code(ta, course.instructor_join_code)
    assert result.message == "You joined Applied ML as a course instructor"
    assert result.membership.role is CourseRole.course_instructor


def test_unknown_code_changes_nothing(session, clock, course_setup):
    student = make_user(session)
    with pytest.raises(ValidationFailed) as error:
        MembershipService(session, clock).join_by_code(student, "ZZZZZZZZ")
    assert error.value.errors == {"code": "That code doesn't match any course"}
    assert session.exec(select(Membership).where(Membership.user_id == student.id)).all() == []


def test_role_in_one_course_gives_nothing_in_another(session, clock, course_setup):
    prof, course = course_setup
    other = make_course(session, prof)
    ta = make_user(session)
    memberships = MembershipService(session, clock)
    memberships.join_by_code(ta, course.instructor_join_code)
    assert memberships.get_role(ta, other.id) is None  # BR-7.6


def test_regenerate_replaces_code_and_old_code_stops_working(session, clock, course_setup):
    prof, course = course_setup
    old = course.student_join_code
    service = CourseService(session, clock)
    new = service.regenerate_join_code(context(prof, course, CourseRole.course_instructor),
                                       JoinCodeKind.student)
    assert new != old and session.get(Course, course.id).student_join_code == new
    with pytest.raises(ValidationFailed):
        MembershipService(session, clock).join_by_code(make_user(session), old)


def test_students_cannot_regenerate(session, clock, course_setup):
    _, course = course_setup
    student = make_user(session)
    with pytest.raises(PermissionDenied) as error:
        CourseService(session, clock).regenerate_join_code(
            context(student, course, CourseRole.student), JoinCodeKind.instructor)
    assert error.value.message == "Only course instructors can do this"


def test_join_logs_the_outcome(session, clock, course_setup, caplog):
    _, course = course_setup
    student = make_user(session)
    with caplog.at_level(logging.INFO):
        MembershipService(session, clock).join_by_code(student, course.student_join_code)
    assert f"Join: user {student.id}, course {course.id}, role student" in caplog.text


# --- Course requests (US-2.5, US-2.6) ------------------------------------------------------


def request_form(url="https://www.cs.cornell.edu/courses/cs4780/", name="Machine Learning"):
    return CourseRequestForm(course_name=name, website_url=url,
                             instructor_email="Prof@Cornell.edu")


def test_submit_and_duplicate_request(session, clock):
    student = make_user(session)
    service = CourseRequestService(session, clock)
    request = service.submit(student, request_form())
    assert request.status is CourseRequestStatus.open
    assert request.instructor_email == "prof@cornell.edu"
    with pytest.raises(DuplicateRequest) as error:
        service.submit(student, request_form(url="HTTPS://www.cs.cornell.edu/courses/cs4780#x"))
    assert error.value.errors == {"website_url": "You've already requested this course"}
    service.submit(make_user(session), request_form())  # another user may request it too
    assert service.list_mine(student) == [request]


def test_request_again_after_it_was_resolved(session, clock):
    student, prof = make_user(session), make_user(session, instructor=True)
    service = CourseRequestService(session, clock)
    first = service.submit(student, request_form())
    service.dismiss(prof, first.id)
    service.submit(student, request_form())  # allowed again (BR-5.3)


def test_list_open_oldest_first_for_instructors_only(session, clock):
    student, prof = make_user(session), make_user(session, instructor=True)
    service = CourseRequestService(session, clock)
    clock.advance(timedelta(hours=1))
    newer = service.submit(student, request_form(url="https://newer.edu/"))
    clock.at -= timedelta(hours=2)
    older = service.submit(student, request_form(url="https://older.edu/"))
    assert service.list_open(prof) == [older, newer]
    with pytest.raises(PermissionDenied):
        service.list_open(student)


def test_create_course_from_request_in_one_transaction(session, clock):
    student, prof = make_user(session), make_user(session, instructor=True)
    service = CourseRequestService(session, clock)
    request = service.submit(student, request_form())
    course = service.create_from_request(prof, request.id, course_form(code="CS 4780"))
    session.refresh(request)
    assert request.status is CourseRequestStatus.created
    assert request.course_id == course.id and request.resolved_by == prof.id
    with pytest.raises(RequestAlreadyHandled) as error:
        service.dismiss(prof, request.id)
    assert error.value.errors == {"_form": "This request was already handled"}


def test_invalid_course_leaves_the_request_open(session, clock):
    student, prof = make_user(session, instructor=False), make_user(session, instructor=True)
    service = CourseRequestService(session, clock)
    CourseService(session, clock).create_course(prof, course_form(code="CS 4780"))
    request = service.submit(student, request_form())
    with pytest.raises(CourseExists):
        service.create_from_request(prof, request.id, course_form(code="CS 4780"))
    session.refresh(request)
    assert request.status is CourseRequestStatus.open
    assert len(session.exec(select(Course)).all()) == 1


def test_students_cannot_act_on_requests(session, clock):
    student = make_user(session)
    service = CourseRequestService(session, clock)
    request = service.submit(student, request_form())
    with pytest.raises(PermissionDenied):
        service.dismiss(student, request.id)
    assert session.get(CourseRequest, request.id).status is CourseRequestStatus.open


def test_add_member_helper_roles(session, clock):
    prof = make_user(session, instructor=True)
    course = make_course(session, prof)
    student = make_user(session)
    add_member(session, student, course, CourseRole.student)
    assert MembershipService(session, clock).get_role(student, course.id) is CourseRole.student
