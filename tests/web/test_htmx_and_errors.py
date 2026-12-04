"""HTMX behaviour (NFR design S1, S2, S3, P1) and error handling (business rules 7.2, R6)."""

import json
import logging
import re

import pytest
from fastapi import APIRouter

from app.courses.enums import CourseRole
from app.errors import JobAlreadyActive, RetryLimitReached
from app.jobs.enums import JobKind
from app.jobs.services import JobService
from app.services_base import MSG_COURSE_INSTRUCTORS_ONLY
from app.web.handlers import MSG_SERVER_ERROR
from tests.helpers import add_member, make_course, make_user
from tests.web.conftest import HTMX, start, text

SIGNUP_BAD = {"email": "kept@example.edu", "display_name": "Kept Name", "password": "short"}


# --- S1, S2 ---------------------------------------------------------------------------------


def test_signed_out_htmx_request_gets_hx_redirect_to_the_current_page(web):
    response = web.get("/courses/4/jobs/2/status",
                       headers={**HTMX, "HX-Current-URL": "http://testserver/courses/4?x=1"})
    assert response.status_code == 204
    assert response.headers["HX-Redirect"] == "/login?next=/courses/4%3Fx%3D1"


def test_successful_htmx_form_redirects_the_whole_page(web):
    response = web.post("/signup", {**SIGNUP_BAD, "password": "longenough"}, headers=HTMX)
    assert response.status_code == 204 and response.headers["HX-Redirect"] == "/courses"


# --- S3: the four required tests ------------------------------------------------------------


def test_s3_failed_htmx_sign_up_returns_the_form_partial_with_422(web):
    response = web.post("/signup", SIGNUP_BAD, headers=HTMX)
    body = text(response)
    assert response.status_code == 422
    assert "<html" not in body and 'data-testid="signup-form"' in body
    assert "Use at least 8 characters" in body
    assert 'value="kept@example.edu"' in body and 'value="Kept Name"' in body
    assert "short" not in re.findall(r'name="password"[^>]*', body)[0]


def test_s3_failed_sign_up_without_javascript_shows_the_same_message(web):
    response = web.post("/signup", SIGNUP_BAD)
    body = text(response)
    assert response.status_code == 422 and "<html" in body
    assert "Use at least 8 characters" in body and 'value="kept@example.edu"' in body


def htmx_rules(page: str) -> list[dict]:
    content = re.search(r'<meta name="htmx-config" content=\'([^\']*)\'', page).group(1)
    return json.loads(content)["responseHandling"]


def htmx_handling(rules: list[dict], status: int) -> dict:
    """Mirror htmx 2.0.11: the first rule whose `new RegExp(code).test(status)` matches."""
    for rule in rules:
        if re.search(rule["code"], str(status)):
            return rule
    return {"swap": False}


@pytest.mark.parametrize(
    ("status", "swap", "error"),
    [(200, True, None), (204, False, None), (422, True, None), (403, True, True),
     (404, True, True), (409, True, True), (500, True, True), (400, False, True),
     (401, False, True), (503, False, True)],
)
def test_s3_htmx_config_first_match(web, status, swap, error):
    rule = htmx_handling(htmx_rules(web.get("/login").text), status)
    assert rule["swap"] is swap and rule.get("error") is error


def test_s3_permission_denied_goes_to_flash(web, db):
    owner = make_user(db, instructor=True)
    course = make_course(db, owner)
    student = make_user(db)
    add_member(db, student, course, CourseRole.student)
    web.login(student)
    response = web.post(f"/courses/{course.id}/join-codes/student/regenerate", headers=HTMX)
    assert response.status_code == 403
    assert response.headers["HX-Retarget"] == "#flash"
    assert response.headers["HX-Reswap"] == "innerHTML"
    assert "<html" not in response.text and MSG_COURSE_INSTRUCTORS_ONLY in text(response)
    full = web.get(f"/courses/{course.id}/settings")
    assert full.status_code == 403 and "<html" in full.text and "Not allowed" in full.text


def test_unknown_page_uses_our_404_page(web):
    response = web.get("/no-such-page")
    assert response.status_code == 404 and "Page not found" in response.text
    partial = web.get("/no-such-page", headers=HTMX)
    assert partial.headers["HX-Retarget"] == "#flash"


# --- P1: job-status partial -----------------------------------------------------------------


def job_course(web, db):
    owner = make_user(db, instructor=True)
    course = make_course(db, owner)
    job = JobService(db, web.clock).create(course.id, owner.id, JobKind.site_import)
    web.login(owner)
    return owner, course, job


def test_active_job_partial_polls_and_final_partial_stops(web, db):
    owner, course, job = job_course(web, db)
    url = f"/courses/{course.id}/jobs/{job.id}/status"
    queued = web.get(url, headers=HTMX)
    assert 'hx-trigger="every 1.5s"' in queued.text and "Waiting to start..." in queued.text
    service = JobService(db, web.clock)
    service.mark_running(job.id)
    service.add_event(job.id, "Fetching schedule page...", 1, 3)
    running = web.get(url, headers=HTMX)
    assert "Fetching schedule page (1 of 3)..." in running.text and "hx-trigger" in running.text
    service.fail(job.id, "We couldn't reach the course website. Try Refresh later.")
    failed = web.get(url, headers=HTMX)
    assert "hx-trigger" not in failed.text and "hx-get" not in failed.text
    assert "We couldn't reach the course website" in text(failed)
    assert "Show all steps" in failed.text


def test_succeeded_job_partial(web, db):
    owner, course, job = job_course(web, db)
    service = JobService(db, web.clock)
    service.mark_running(job.id)
    service.succeed(job.id)
    done = web.get(f"/courses/{course.id}/jobs/{job.id}/status", headers=HTMX)
    assert "Done" in done.text and "hx-trigger" not in done.text


# --- Handlers for JobAlreadyActive, RetryLimitReached and unhandled errors -------------------


@pytest.fixture
def lenient_web(tmp_path, clock):
    """An app whose test client returns 500 responses instead of raising."""
    yield from start(tmp_path, clock, raise_errors=False)


def test_error_handlers_through_test_routes(lenient_web, caplog):
    web = lenient_web
    db = web.db()
    owner, course, job = job_course(web, db)
    router = APIRouter()

    @router.post("/test/active")
    def active():
        raise JobAlreadyActive(job.id)

    @router.post("/test/collide")
    def collide():
        raise RetryLimitReached()

    @router.get("/test/boom")
    def boom():
        raise RuntimeError("database exploded")

    web.app.include_router(router)

    shown = web.post("/test/active", headers=HTMX)
    assert shown.status_code == 200 and f'id="job-{job.id}"' in shown.text

    conflict = web.post("/test/collide", headers=HTMX)
    assert conflict.status_code == 409 and conflict.headers["HX-Retarget"] == "#flash"
    assert RetryLimitReached.message in text(conflict)

    with caplog.at_level(logging.INFO):
        crashed = web.get("/test/boom")
    assert crashed.status_code == 500 and MSG_SERVER_ERROR in crashed.text
    assert "database exploded" not in crashed.text  # details only in the log (R6)
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert errors and errors[0].exc_info is not None
    # The server keeps serving (U1-REL-6).
    assert web.get("/courses").status_code == 200
    db.close()
