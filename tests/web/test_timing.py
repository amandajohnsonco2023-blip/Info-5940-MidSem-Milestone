"""Timed tests at demo scale (U1-PERF-2, U1-PERF-3, U1-TEST-7). Limits x TIMING_MARGIN."""

import pytest
from sqlmodel import select

from app.accounts.models import User
from app.courses.forms import CourseRequestForm
from app.courses.models import Lecture
from app.courses.requests import CourseRequestService
from app.demo.service import INSTRUCTOR, seed_demo
from app.jobs.enums import JobKind
from app.jobs.services import JobService
from tests.helpers import TEST_BCRYPT_ROUNDS, make_user
from tests.timing import fastest, limit
from tests.web.conftest import HTMX

pytestmark = pytest.mark.timed


@pytest.fixture
def demo(web):
    """seed-demo data plus 20 open course requests and a job with 200 events."""
    with web.db() as db:
        report = seed_demo(db, web.clock, TEST_BCRYPT_ROUNDS)
        course_id = report.course.id
        instructor = db.exec(select(User).where(User.email == INSTRUCTOR[0])).one()
        student = make_user(db)
        requests = CourseRequestService(db, web.clock)
        for n in range(20):
            requests.submit(student, CourseRequestForm(
                course_name=f"Course {n}", website_url=f"https://example.edu/c{n}",
                instructor_email="prof@example.edu"))
        jobs = JobService(db, web.clock)
        job = jobs.create(course_id, instructor.id, JobKind.guide_generation)
        jobs.mark_running(job.id)
        for step in range(1, 201):
            jobs.add_event(job.id, f"Step {step}...", step, 200)
        lecture_id = db.exec(select(Lecture.id).where(Lecture.course_id == course_id)).first()
        instructor_id = instructor.id
    with web.db() as db:
        web.login(db.get(User, instructor_id), INSTRUCTOR[2])
    return {"course": course_id, "lecture": lecture_id, "job": job.id}


PAGES = ["/courses", "/courses/{course}", "/courses/{course}/lectures/{lecture}",
         "/courses/{course}/settings", "/courses/new", "/course-requests", "/course-requests/new",
         "/join"]


@pytest.mark.parametrize("path", PAGES)
def test_every_u1_page_under_one_second(web, demo, path):
    url = path.format(**demo)
    assert web.get(url).status_code == 200
    assert fastest(lambda: web.get(url)) < limit(1.0)


def test_signed_out_pages_under_one_second(web):
    for url in ("/signup", "/login"):
        assert fastest(lambda url=url: web.get(url)) < limit(1.0)


def test_job_status_under_100_ms_with_200_events(web, demo):
    url = "/courses/{course}/jobs/{job}/status".format(**demo)
    response = web.get(url, headers=HTMX)
    assert "Step 200 (200 of 200)..." in response.text
    assert fastest(lambda: web.get(url, headers=HTMX)) < limit(0.1)
