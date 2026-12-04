"""seed-demo is idempotent and goes through the services (U1-MAINT-4)."""

from datetime import timedelta

from sqlmodel import select

from app.accounts.models import User
from app.accounts.passwords import verify_password
from app.courses.enums import CourseRole, ExamRangeStatus, OutlineStatus
from app.courses.models import Course, Exam, Lecture, Membership
from app.demo.service import DEMO_WARNING, INSTRUCTOR, STUDENTS, seed_demo
from tests.helpers import TEST_BCRYPT_ROUNDS


def snapshot(session):
    def rows(model):
        return [tuple(sorted(r.model_dump().items(), key=lambda kv: kv[0]))
                for r in session.exec(select(model).order_by(model.id)).all()]

    return {m.__name__: rows(m) for m in (User, Course, Membership, Lecture, Exam)}


def test_seed_demo_twice_gives_the_same_rows(session, clock):
    first = seed_demo(session, clock, TEST_BCRYPT_ROUNDS)
    assert first.created_anything
    before = snapshot(session)
    clock.advance(timedelta(days=30))  # time passes; nothing changes
    second = seed_demo(session, clock, TEST_BCRYPT_ROUNDS)
    assert not second.created_anything
    assert snapshot(session) == before


def test_seed_demo_contents(session, clock):
    report = seed_demo(session, clock, TEST_BCRYPT_ROUNDS)
    course = report.course
    assert course.outline_status is OutlineStatus.imported
    instructor = session.exec(select(User).where(User.email == INSTRUCTOR[0])).one()
    assert instructor.is_instructor and verify_password(INSTRUCTOR[2], instructor.password_hash)
    roles = {
        m.user_id: m.role
        for m in session.exec(select(Membership).where(Membership.course_id == course.id)).all()
    }
    assert roles[instructor.id] is CourseRole.course_instructor
    for email, _, _ in STUDENTS:
        student = session.exec(select(User).where(User.email == email)).one()
        assert not student.is_instructor and roles[student.id] is CourseRole.student
    statuses = {e.name: e.range_status for e in session.exec(select(Exam)).all()}
    assert statuses["Prelim 2"] is ExamRangeStatus.incomplete
    assert len(report.logins) == 3
    assert "local demo passwords only" in DEMO_WARNING
