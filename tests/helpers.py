"""Test helpers shared by every unit: fixed clock, fresh databases, quick factories."""

import itertools
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.accounts.models import User
from app.accounts.passwords import hash_password
from app.courses.enums import CourseRole, Season
from app.courses.models import Course, CourseContext, Membership
from app.db import init_db, make_engine, make_session_factory

TEST_BCRYPT_ROUNDS = 4
TEST_PASSWORD = "correct horse battery"
TEST_SECRET = "test-session-secret-that-is-long-enough-123"
START = datetime(2026, 9, 1, 14, 0, tzinfo=UTC)

_counter = itertools.count(1)


class FixedClock:
    """A clock tests move by hand (T1)."""

    def __init__(self, at: datetime = START) -> None:
        self.at = at

    def now(self) -> datetime:
        return self.at

    def advance(self, delta: timedelta) -> None:
        self.at += delta


def new_engine(directory: Path) -> Engine:
    """A fresh SQLite file with the app's PRAGMAs and tables (U1-TEST-5)."""
    engine = make_engine(f"sqlite:///{directory / 'test.db'}")
    init_db(engine)
    return engine


@contextmanager
def scratch_database() -> Iterator[tuple[Engine, Session]]:
    """For property tests: a new database per example."""
    with tempfile.TemporaryDirectory() as directory:
        engine = new_engine(Path(directory))
        session = make_session_factory(engine)()
        try:
            yield engine, session
        finally:
            session.close()
            engine.dispose()


_HASH = hash_password(TEST_PASSWORD, TEST_BCRYPT_ROUNDS)


def make_user(session: Session, *, instructor: bool = False, email: str | None = None,
              name: str = "Test User") -> User:
    user = User(
        email=email or f"user{next(_counter)}@example.edu",
        display_name=name,
        password_hash=_HASH,
        is_instructor=instructor,
        created_at=START,
    )
    session.add(user)
    session.commit()
    return user


def make_course(session: Session, creator: User, *, code: str | None = None,
                name: str = "Test Course") -> Course:
    n = next(_counter)
    course = Course(
        name=name,
        code=code or f"TEST {n}",
        term_season=Season.Fall,
        term_year=2026,
        student_join_code=f"S{n:07d}"[-8:].replace("0", "A").replace("1", "B"),
        instructor_join_code=f"I{n:07d}"[-8:].replace("0", "C").replace("1", "D"),
        created_by=creator.id,
        created_at=START,
    )
    session.add(course)
    session.flush()
    session.add(Membership(user_id=creator.id, course_id=course.id,
                           role=CourseRole.course_instructor, joined_at=START))
    session.commit()
    return course


def add_member(session: Session, user: User, course: Course, role: CourseRole) -> None:
    session.add(Membership(user_id=user.id, course_id=course.id, role=role, joined_at=START))
    session.commit()


def context(user: User, course: Course, role: CourseRole) -> CourseContext:
    return CourseContext(course=course, user=user, role=role)
