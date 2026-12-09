"""CP1 (U1-TEST-6): the whole U1 platform end to end, through HTTP, with a real job pool.

Steps: a seeded instructor logs in and creates a course; a background job builds the
outline (standing in for U2's website import) while its status is polled to the end; a
student signs up, joins with the student code and sees the outline; a TA joins with the
instructor code; a non-member is refused; a student requests a course, an instructor creates
it from the request, and another request is dismissed.
"""

import html
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from fastapi.testclient import TestClient
from sqlmodel import select

from app.accounts.seed import SeedRow, seed_instructor_rows
from app.courses.enums import CourseRequestStatus
from app.courses.models import (
    Course,
    CourseRequest,
    ExtractedExam,
    ExtractedLecture,
    ExtractedOutline,
)
from app.courses.structure import CourseStructureService
from app.factory import create_app
from app.jobs.enums import JobKind
from app.jobs.services import JobService
from app.llm.fake import FakeModelClient
from tests.helpers import FixedClock
from tests.ingestion.site.fakes import FakeInternet
from tests.web.conftest import HTMX, make_settings

TEMP_PASSWORD = "cp1-temporary-password"
OUTLINE = ExtractedOutline(
    lectures=[ExtractedLecture(number=n, date=date(2026, 9, n + 1), title=f"Topic {n}",
                               topics=[f"idea {n}"]) for n in range(1, 5)],
    exams=[ExtractedExam(name="Prelim 1", first_lecture=1, last_lecture=3),
           ExtractedExam(name="Final")],
)


def page(response) -> str:
    return html.unescape(response.text)


def login(client, email, password):
    client.post("/logout")
    response = client.post("/login", data={"email": email, "password": password},
                           follow_redirects=False)
    assert response.status_code == 303, page(response)


def signup(client, email, name):
    client.post("/logout")
    response = client.post("/signup", data={"email": email, "display_name": name,
                                            "password": "cp1-student-pw"}, follow_redirects=False)
    assert response.headers["location"] == "/courses"


def test_cp1_end_to_end(tmp_path):
    clock = FixedClock()
    pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cp1-job")
    app = create_app(make_settings(tmp_path), clock, pool, model_client=FakeModelClient(8),
                     fetcher_factory=FakeInternet().factory())
    # CP1 checks U1 alone and starts its own import job below; U2's automatic import at
    # course creation (US-2.1) is covered by CP2 (tests/integration/test_cp2.py).
    app.state.on_course_created = None
    with TestClient(app) as client:
        factory = app.state.session_factory

        # 1. Seeded instructor logs in and creates a course with a website.
        with factory() as db:
            seed_instructor_rows(db, [SeedRow(1, "prof@example.edu", "Prof Ada")], clock, 4,
                                 make_password=lambda: TEMP_PASSWORD)
        login(client, "prof@example.edu", TEMP_PASSWORD)
        assert 'data-testid="nav-create-course-link"' in client.get("/courses").text
        created = client.post("/courses/new", data={
            "name": "Applied ML", "code": "INFO 5940", "season": "Fall", "year": "2026",
            "website_url": "https://example.edu/info5940"}, headers=HTMX)
        assert created.status_code == 204
        course_url = created.headers["HX-Redirect"]
        course_id = int(course_url.rsplit("/", 1)[1])
        assert "Course created" in page(client.get(course_url))
        settings = page(client.get(f"{course_url}/settings"))
        student_code, instructor_code = re.findall(r'data-testid="join-code-\w+">([A-Z0-9-]+)<',
                                                   settings)

        # 2. A background job builds the outline; its status is polled until it is final.
        release = threading.Event()

        def build_outline(session, job_id):
            jobs = JobService(session, clock)
            jobs.add_event(job_id, "Fetching schedule page...", 1, 2)
            release.wait(5)
            jobs.add_event(job_id, "Extracting outline...", 2, 2)
            CourseStructureService(session, clock).replace_structure(course_id, OUTLINE)
            return f"course:{course_id}"

        with factory() as db:
            instructor_id = db.exec(select(Course)).one().created_by
            job = JobService(db, clock).create(course_id, instructor_id, JobKind.site_import)
        future = app.state.job_runner.start(job, build_outline)
        status_url = f"{course_url}/jobs/{job.id}/status"
        seen = set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            partial = page(client.get(status_url, headers=HTMX))
            message = re.search(r'data-testid="job-status-message">([^<]*)<', partial).group(1)
            seen.add(message)
            if "Fetching schedule page" in message:
                release.set()
            if "hx-trigger" not in partial:
                break
            time.sleep(0.02)
        future.result(timeout=5)
        assert "Fetching schedule page (1 of 2)..." in seen and message == "Done"

        # 3. A student signs up, joins with the student code and sees the outline.
        signup(client, "sam@example.edu", "Sam")
        joined = client.post("/join", data={"code": student_code.lower()}, follow_redirects=False)
        assert joined.headers["location"] == course_url
        outline = page(client.get(course_url))
        assert outline.count('data-testid="lecture-row"') == 4
        assert "Prelim 1" in outline and "Lectures 1-3" in outline
        assert student_code not in outline and instructor_code not in outline
        assert client.get(f"{course_url}/settings").status_code == 403

        # 4. A TA joins with the instructor code and manages this course only.
        signup(client, "tia@example.edu", "Tia")
        client.post("/join", data={"code": instructor_code})
        assert "Course instructor" in page(client.get("/courses"))
        assert client.get(f"{course_url}/settings").status_code == 200
        assert client.get("/courses/new").status_code == 403

        # 5. A non-member is refused.
        signup(client, "nora@example.edu", "Nora")
        refused = client.get(course_url, follow_redirects=False)
        assert refused.status_code == 404 and "Course not found" in page(refused)

        # 6. Course requests: one created from the request, one dismissed.
        for name in ("Algorithms", "Databases"):
            client.post("/course-requests/new", data={
                "course_name": name, "website_url": f"https://example.edu/{name.lower()}",
                "instructor_email": "prof@example.edu"})
        login(client, "prof@example.edu", TEMP_PASSWORD)
        with factory() as db:
            algorithms, databases = db.exec(select(CourseRequest).order_by(CourseRequest.id)).all()
        prefilled = page(client.get(f"/courses/new?request_id={algorithms.id}"))
        assert 'value="Algorithms"' in prefilled
        client.post("/courses/new", data={
            "name": "Algorithms", "code": "CS 4820", "season": "Fall", "year": "2026",
            "website_url": "https://example.edu/algorithms", "request_id": str(algorithms.id)})
        client.post(f"/course-requests/{databases.id}/dismiss", headers=HTMX)
        with factory() as db:
            statuses = [r.status for r in db.exec(select(CourseRequest).order_by(CourseRequest.id))]
            assert statuses == [CourseRequestStatus.created, CourseRequestStatus.dismissed]
            assert len(db.exec(select(Course)).all()) == 2
        assert 'data-testid="requests-empty"' in client.get("/course-requests").text
