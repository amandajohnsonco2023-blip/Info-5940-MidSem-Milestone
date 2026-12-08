"""Sessions, settings, logging, startup and the GET/|safe rules (U1-SEC-2 to U1-SEC-10,
U1-REL-1, U1-REL-4, U1-LOG-2, NFR design S4)."""

import base64
import json
import logging
import re
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from pydantic import ValidationError
from sqlmodel import Session, SQLModel, select

from app.accounts.models import User
from app.accounts.seed import SeedRow, seed_instructor_rows
from app.config import SECRET_HELP, Settings, get_settings
from app.courses.enums import CourseRole
from app.courses.models import Lecture
from app.db import init_db, make_engine, make_session_factory
from app.factory import ROUTERS, SESSION_COOKIE
from app.jobs.enums import JobKind, JobStatus
from app.jobs.models import Job
from app.jobs.services import MSG_INTERRUPTED, JobService
from app.logging_setup import REDACTED, RedactingFilter, install_redaction
from app.templating import TEMPLATE_DIR
from tests.helpers import TEST_PASSWORD, TEST_SECRET, add_member, make_course, make_user
from tests.web.conftest import TEST_GEMINI_KEY, start, text

# --- Sessions (U1-SEC-2, U1-SEC-3) ----------------------------------------------------------


def session_cookie(web) -> str:
    return web.client.cookies.get(SESSION_COOKIE)


def session_data(web) -> dict:
    payload = session_cookie(web).split(".")[0]
    return json.loads(base64.b64decode(payload + "=" * (-len(payload) % 4)))


def test_cookie_flags_and_contents(web, db):
    user = make_user(db)
    response = web.login(user)
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    assert "max-age=604800" in cookie and "secure" not in cookie
    web.get("/courses")
    assert set(session_data(web)) == {"user_id", "login_at"}
    assert session_data(web)["user_id"] == user.id


def test_session_expires_seven_days_after_login(web, db):
    user = make_user(db)
    web.login(user)
    web.clock.advance(timedelta(days=7) - timedelta(seconds=1))
    assert web.get("/courses").status_code == 200  # activity does not extend the session
    web.clock.advance(timedelta(seconds=1))
    response = web.get("/courses")
    assert response.status_code == 303 and response.headers["location"].startswith("/login")
    web.clock.advance(-timedelta(days=1))
    assert web.get("/courses").status_code == 303  # cleared, not just hidden


def test_tampered_or_unsigned_cookie_is_signed_out(web, db):
    web.login(make_user(db))
    good = session_cookie(web)
    forged = base64.b64encode(json.dumps({"user_id": 1, "login_at": "2026-09-01T14:00:00+00:00"})
                              .encode()).decode()
    for value in (good[:-2] + ("AA" if not good.endswith("AA") else "BB"), forged, "garbage"):
        web.client.cookies.clear()
        web.client.cookies.set(SESSION_COOKIE, value)
        assert web.get("/courses").status_code == 303, value


def test_session_for_a_deleted_user_is_signed_out(web, db):
    user = make_user(db)
    web.login(user)
    db.delete(db.get(User, user.id))
    db.commit()
    assert web.get("/courses").status_code == 303


# --- Settings (U1-SEC-4) --------------------------------------------------------------------


@pytest.mark.parametrize("secret", ["", "short", "x" * 31])
def test_short_session_secret_is_refused_with_help(secret):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, session_secret=secret)
    assert "secrets.token_urlsafe(32)" in str(error.value)


def test_missing_session_secret_is_refused(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no .env here
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    get_settings.cache_clear()
    with pytest.raises(ValidationError) as error:
        get_settings()
    get_settings.cache_clear()
    assert "secrets.token_urlsafe(32)" in str(error.value)


def test_settings_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SESSION_SECRET", "y" * 32)
    monkeypatch.setenv("JOB_MAX_WORKERS", "2")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.job_max_workers == 2 and settings.bcrypt_rounds == 12
        assert settings.gemini_api_key is None  # U1 and CI need no key
        assert settings.secret_values() == ["y" * 32]
        assert "y" * 32 not in repr(settings)
    finally:
        get_settings.cache_clear()
    assert SECRET_HELP.startswith("SESSION_SECRET must be at least 32 characters")


# --- Logging (U1-SEC-9, S4, U1-LOG-2) -------------------------------------------------------


def without_redaction(caplog) -> None:
    """Test the rule itself, not the safety net: remove the filter from the capture handler."""
    for handler in (caplog.handler, *logging.getLogger().handlers):
        for f in [f for f in handler.filters if isinstance(f, RedactingFilter)]:
            handler.removeFilter(f)


def test_no_secret_reaches_the_log(tmp_path, clock, caplog):
    """U1-SEC-9: sign-up, failed login, seeding and a forced 500."""
    for web in start(tmp_path, clock, raise_errors=False):
        caplog.set_level(logging.INFO)
        without_redaction(caplog)

        @web.app.get("/test/boom")
        def boom():
            raise RuntimeError("forced failure")

        web.post("/signup", {"email": "log@example.edu", "display_name": "Log",
                             "password": "signup-password-123"})
        cookie = session_cookie(web)
        web.logout()
        web.post("/login", {"email": "LOG@example.edu", "password": "wrong-password-456"})
        web.post("/login", {"email": "log@example.edu", "password": "signup-password-123"})
        db = web.db()
        report = seed_instructor_rows(db, [SeedRow(1, "prof@example.edu", "Prof")], clock, 4)
        hashes = [u.password_hash for u in db.exec(select(User)).all()]
        db.close()
        assert web.get("/test/boom").status_code == 500

    logged = caplog.text + "".join(
        logging.Formatter().formatException(r.exc_info) for r in caplog.records if r.exc_info
    )
    secrets = [TEST_SECRET, TEST_GEMINI_KEY, "signup-password-123", "wrong-password-456",
               cookie, *hashes, *(password for _, password in report.created)]
    assert not [s for s in secrets if s in logged]
    assert "Login failed for log@example.edu" in logged  # normalized email only (U1-LOG-2)
    assert "Traceback" in logged and "forced failure" in logged


def test_redacting_filter_cleans_messages_and_tracebacks():
    records: list[str] = []

    class Collect(logging.Handler):
        def emit(self, record):
            records.append(self.format(record))

    handler = Collect()
    handler.addFilter(RedactingFilter([TEST_SECRET, "short"]))
    log = logging.getLogger("tests.redaction")
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    try:
        log.warning("secret is %s", TEST_SECRET)
        try:
            raise ValueError(f"bad key {TEST_SECRET}")
        except ValueError:
            log.exception("failed")
        log.info("a short value stays: short")
    finally:
        log.removeHandler(handler)
    joined = "\n".join(records)
    assert TEST_SECRET not in joined and joined.count(REDACTED) == 2
    assert "a short value stays: short" in joined  # under 8 characters: not treated as secret


def test_install_redaction_replaces_its_old_filter():
    root = logging.getLogger()
    handler = logging.NullHandler()
    root.addHandler(handler)
    try:
        install_redaction([TEST_SECRET])
        install_redaction([TEST_SECRET])
        assert sum(isinstance(f, RedactingFilter) for f in handler.filters) == 1
    finally:
        root.removeHandler(handler)


def test_info_events_for_account_and_course_actions(web, db, caplog):
    caplog.set_level(logging.INFO)
    instructor = make_user(db, instructor=True)
    web.login(instructor)
    web.post("/courses/new", {"name": "Logged", "code": "LOG 1000", "season": "Fall",
                              "year": "2026", "website_url": ""})
    web.logout()
    messages = [r.getMessage() for r in caplog.records]
    assert f"Login: user {instructor.id}" in messages
    assert any(m.startswith("Course created: course") for m in messages)
    assert f"Logout: user {instructor.id}" in messages


# --- Startup (U1-REL-1, U1-REL-4) -----------------------------------------------------------


def test_connections_use_the_sqlite_pragmas(web):
    with web.app.state.engine.connect() as connection:
        read = lambda name: connection.exec_driver_sql(f"PRAGMA {name}").scalar()  # noqa: E731
        assert read("journal_mode") == "wal"
        assert read("busy_timeout") == 5000
        assert read("foreign_keys") == 1


def test_startup_marks_interrupted_jobs_failed(tmp_path, clock, caplog):
    engine = make_engine(f"sqlite:///{tmp_path / 'web.db'}")
    init_db(engine)
    with make_session_factory(engine)() as session:
        user = make_user(session, instructor=True)
        course = make_course(session, user)
        jobs = JobService(session, clock)
        job = jobs.create(course.id, user.id, JobKind.site_import)
        jobs.mark_running(job.id)
    engine.dispose()
    caplog.set_level(logging.INFO)
    for web in start(tmp_path, clock):
        with web.db() as session:
            stored = session.get(Job, job.id)
            assert stored.status is JobStatus.failed and stored.error_message == MSG_INTERRUPTED
    assert any("Margins started" in m and "1 interrupted job(s)" in m
               for m in (r.getMessage() for r in caplog.records))


# --- GET routes never write (U1-SEC-5); templates never use |safe (U1-SEC-10) ---------------


def snapshot(session: Session) -> dict:
    session.expire_all()
    return {
        table.name: [tuple(row) for row in session.execute(table.select()).all()]
        for table in SQLModel.metadata.sorted_tables
    }


GET_PATHS = {
    "/", "/signup", "/login", "/courses", "/join", "/courses/new", "/courses/{course_id}",
    "/courses/{course_id}/lectures/{lecture_id}", "/courses/{course_id}/settings",
    "/course-requests/new", "/course-requests", "/courses/{course_id}/jobs/{job_id}/status",
}


def test_every_get_route_leaves_the_database_unchanged(web, db):
    routes = {r.path for router in ROUTERS for r in router.routes
              if isinstance(r, APIRoute) and "GET" in r.methods}
    assert routes == GET_PATHS  # a new GET route must be added here
    instructor = make_user(db, instructor=True)
    course = make_course(db, instructor)
    lecture = Lecture(course_id=course.id, number=1, title="Intro")
    db.add(lecture)
    db.commit()
    job = JobService(db, web.clock).create(course.id, instructor.id, JobKind.site_import)
    student = make_user(db)
    add_member(db, student, course, CourseRole.student)
    ids = {"course_id": course.id, "lecture_id": lecture.id, "job_id": job.id}
    for user in (None, student, instructor):
        if user is None:
            web.logout()
        else:
            web.login(user)
        before = snapshot(db)
        for path in sorted(GET_PATHS):
            web.get(path.format(**ids))
            web.get(path.format(**ids), headers={"HX-Request": "true"})
        assert snapshot(db) == before


def test_templates_never_mark_content_safe_and_load_only_local_assets():
    for template in Path(TEMPLATE_DIR).rglob("*.html"):
        source = template.read_text()
        assert not re.search(r"\|\s*safe\b|autoescape\s+false|Markup\(", source), template
    base = (Path(TEMPLATE_DIR) / "base.html").read_text()
    assert not re.search(r'(src|href)="(https?:)?//', base)


def test_display_name_is_escaped(web, db):
    user = make_user(db, name="<script>alert(1)</script>")
    course = make_course(db, user, name="<b>Bold</b> course")
    web.login(user)
    page = web.get(f"/courses/{course.id}").text
    assert "<b>Bold</b>" not in page and "&lt;b&gt;Bold&lt;/b&gt;" in page
    assert TEST_PASSWORD not in text(web.get("/courses"))


def test_redaction_keeps_uvicorn_access_log_arguments():
    """Regression (U2 Step 21): records without a secret keep their args, so uvicorn's access
    formatter, which unpacks five args, still works."""
    from uvicorn.logging import AccessFormatter

    from app.logging_setup import RedactingFilter

    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                               '%s - "%s %s HTTP/%s" %d',
                               ("127.0.0.1:5000", "GET", "/login", "1.1", 200), None)
    assert RedactingFilter(["a-secret-value-123"]).filter(record)
    assert "GET /login" in AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s'
                                           ).format(record)
