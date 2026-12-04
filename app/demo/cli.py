"""`uv run seed-demo`: create the demo course and logins (U1-MAINT-4)."""

from sqlmodel import Session

from app.clock import SystemClock
from app.config import get_settings
from app.courses.rules import format_join_code
from app.db import init_db, make_engine, make_session_factory
from app.demo.service import DEMO_WARNING, seed_demo
from app.logging_setup import configure_logging


def main() -> int:
    settings = get_settings()
    configure_logging(settings)
    engine = make_engine(settings.database_url)
    init_db(engine)
    session: Session = make_session_factory(engine)()
    try:
        report = seed_demo(session, SystemClock(), settings.bcrypt_rounds)
    finally:
        session.close()
    course = report.course
    print("Demo data is ready." if report.created_anything else "Demo data already existed.")
    print(f"Course: {course.name} ({course.code}, {course.term})")
    print(f"  Student join code:    {format_join_code(course.student_join_code)}")
    print(f"  Instructor join code: {format_join_code(course.instructor_join_code)}")
    print("Logins:")
    for role, email, password in report.logins:
        print(f"  {role:<10} {email}  {password}")
    print(f"WARNING: {DEMO_WARNING}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
