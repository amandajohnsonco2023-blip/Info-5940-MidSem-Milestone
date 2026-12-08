"""U2's edits to U1 code (Step 14): course-created hook, latest_for_course, import rules."""

import ast
from datetime import timedelta
from pathlib import Path

import pytest

from app.courses.forms import CourseForm, CourseRequestForm
from app.courses.requests import CourseRequestService
from app.courses.services import CourseService
from app.forms import parse_form
from app.jobs.enums import JobKind
from app.jobs.services import JobService
from tests.helpers import make_course, make_user

COURSE = {"name": "Data Structures", "code": "cs 2110", "season": "Fall", "year": "2026",
          "website_url": "https://www.cs.example.edu/courses/cs2110/2026fa/"}


def test_create_course_calls_the_hook_once_after_commit(session, clock):
    calls = []
    instructor = make_user(session, instructor=True)
    service = CourseService(session, clock, on_course_created=lambda c, u: calls.append(
        (c.id, u.id, session.in_transaction())))
    course = service.create_course(instructor, parse_form(CourseForm, COURSE))
    assert calls == [(course.id, instructor.id, False)]


def test_create_from_request_calls_the_hook_once(session, clock):
    calls = []
    instructor = make_user(session, instructor=True)
    student = make_user(session)
    request = CourseRequestService(session, clock).submit(student, parse_form(
        CourseRequestForm, {"course_name": "DS", "website_url": COURSE["website_url"],
                            "instructor_email": "prof@example.edu"}))
    service = CourseRequestService(session, clock,
                                   on_course_created=lambda c, u: calls.append((c.id, u.id)))
    course = service.create_from_request(instructor, request.id, parse_form(CourseForm, COURSE))
    assert calls == [(course.id, instructor.id)]


def test_a_failing_hook_never_undoes_the_course(session, clock, caplog):
    instructor = make_user(session, instructor=True)

    def broken(course, user):
        raise RuntimeError("import could not start")

    course = CourseService(session, clock, on_course_created=broken).create_course(
        instructor, parse_form(CourseForm, COURSE))
    assert course.id is not None
    assert "Course-created hook failed" in caplog.text


def test_no_hook_is_fine(session, clock):
    instructor = make_user(session, instructor=True)
    assert CourseService(session, clock).create_course(
        instructor, parse_form(CourseForm, COURSE)).id


def test_latest_for_course(session, clock):
    instructor = make_user(session, instructor=True)
    course = make_course(session, instructor)
    jobs = JobService(session, clock)
    assert jobs.latest_for_course(course.id, JobKind.site_import) is None
    first = jobs.create(course.id, instructor.id, JobKind.site_import)
    jobs.mark_running(first.id)
    jobs.succeed(first.id)
    clock.advance(timedelta(minutes=5))
    second = jobs.create(course.id, instructor.id, JobKind.site_import)
    jobs.create(course.id, instructor.id, JobKind.source_processing)
    assert jobs.latest_for_course(course.id, JobKind.site_import).id == second.id


# --- U2-MAINT-1, U2-MAINT-2: who may import what ---------------------------------------------

ROOT = Path(__file__).resolve().parents[2]
U2_PACKAGES = ("app.sources", "app.ingestion", "app.llm")
COMPOSITION_ROOT = "app/factory.py"


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def _app_files(*packages: str) -> list[Path]:
    return [p for package in packages for p in (ROOT / "app" / package).rglob("*.py")]


U1_FILES = [p for p in (ROOT / "app").glob("*.py")] + _app_files("accounts", "courses",
                                                                    "jobs", "web", "demo")


@pytest.mark.parametrize("path", U1_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_u1_never_imports_u2_except_the_composition_root(path):
    if str(path.relative_to(ROOT)) == COMPOSITION_ROOT:
        return
    for name in _imports(path):
        assert not name.startswith(U2_PACKAGES), f"{path.relative_to(ROOT)} imports {name}"


@pytest.mark.parametrize("path", [p for p in (ROOT / "app").rglob("*.py")],
                         ids=lambda p: str(p.relative_to(ROOT)))
def test_only_the_model_client_imports_google_genai(path):
    rel = str(path.relative_to(ROOT))
    if any(name.startswith("google") for name in _imports(path)):
        assert rel.startswith("app/llm/"), rel
    if "pypdf" in _imports(path):
        assert rel.startswith("app/ingestion/"), rel
    if "bs4" in _imports(path):
        assert rel == "app/ingestion/site/html_text.py", rel
