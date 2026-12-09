"""US-2.1 (automatic import), US-3.1 to US-3.4 through the web layer (Step 17)."""

from sqlmodel import select

from app.courses.enums import CourseRole, OutlineStatus
from app.courses.models import Course
from app.ingestion.site.outline import RawOutline
from app.jobs.enums import JobKind
from app.jobs.services import JobService
from app.sources.models import Source
from tests.helpers import add_member, make_course, make_user
from tests.ingestion.site.fakes import BASE, cs2110_like_site, topic_list_site
from tests.web.conftest import HTMX, text

COURSE = {"name": "Data Structures", "code": "cs 2110", "season": "Fall", "year": "2026",
          "website_url": BASE}


def numbered(numbers):
    return RawOutline.model_validate({"entries": [
        {"kind": "lecture", "number": n, "date": f"2026-09-{n:02d}", "title": f"Topic {n}"}
        for n in numbers]})


def created_course(db) -> Course:
    db.expire_all()
    return db.exec(select(Course).order_by(Course.id.desc())).first()


def test_creating_a_course_with_a_url_imports_the_site(web, db):
    cs2110_like_site(web.internet, lectures=3)
    web.model.queue_structured(RawOutline, numbered((1, 2, 3)))
    instructor = make_user(db, instructor=True)
    web.login(instructor)
    response = web.post("/courses/new", COURSE)
    assert response.status_code == 303
    course = created_course(db)
    assert course.outline_status is OutlineStatus.imported
    page = text(web.get(f"/courses/{course.id}"))
    assert page.count('data-testid="lecture-row"') == 3
    assert "Course website" in page and "lec01.pdf" in page
    assert "Refresh from the course website" in page and "Last imported" in page
    assert "No notes yet" in page  # per-lecture counts column


def test_course_without_url_starts_no_import(web, db):
    instructor = make_user(db, instructor=True)
    web.login(instructor)
    web.post("/courses/new", {**COURSE, "website_url": ""})
    course = created_course(db)
    assert JobService(db, web.clock).latest_for_course(course.id, JobKind.site_import) is None
    assert web.internet.sent == []
    page = text(web.get(f"/courses/{course.id}"))
    assert "Refresh from the course website" not in page


def test_unreachable_site_keeps_the_course_usable(web, db):
    instructor = make_user(db, instructor=True)
    web.login(instructor)
    web.post("/courses/new", COURSE)  # the fake internet has no pages: every fetch fails
    course = created_course(db)
    page = text(web.get(f"/courses/{course.id}"))
    assert "We couldn't reach the course website. Try Refresh later." in page
    assert "The course outline will appear after the course website is imported." in page


def test_no_schedule_site(web, db):
    topic_list_site(web.internet)
    web.model.queue_structured(RawOutline, {"entries": [{"kind": "lecture", "title": "Kernels"}]})
    instructor = make_user(db, instructor=True)
    web.login(instructor)
    web.post("/courses/new", COURSE)
    course = created_course(db)
    page = text(web.get(f"/courses/{course.id}"))
    assert "No lecture schedule was found on the course website." in page
    assert "guides for this course are organized by topic" in page.lower()


def test_refresh_is_for_course_instructors_only(web, db):
    cs2110_like_site(web.internet, lectures=2)
    instructor = make_user(db, instructor=True)
    course = make_course(db, instructor)
    course.website_url = BASE
    db.add(course)
    db.commit()
    student = make_user(db)
    add_member(db, student, course, CourseRole.student)
    web.login(student)
    page = text(web.get(f"/courses/{course.id}"))
    assert "Refresh from the course website" not in page
    assert web.post(f"/courses/{course.id}/import").status_code == 403
    web.login(instructor)
    web.model.queue_structured(RawOutline, numbered((1, 2)))
    response = web.post(f"/courses/{course.id}/import")
    assert response.status_code == 303
    assert "Importing the course website" in text(web.get(f"/courses/{course.id}"))
    assert db.exec(select(Source).where(Source.course_id == course.id)).all()


def test_refresh_while_an_import_runs_shows_a_message(web, db):
    instructor = make_user(db, instructor=True)
    course = make_course(db, instructor)
    course.website_url = BASE
    db.add(course)
    db.commit()
    JobService(db, web.clock).create(course.id, instructor.id, JobKind.site_import)
    web.login(instructor)
    web.post(f"/courses/{course.id}/import")
    page = text(web.get(f"/courses/{course.id}"))
    assert "An import of the course website is already running." in page
    assert 'data-testid="job-status"' in page  # the running job's progress, for every member


def test_import_progress_partial_for_htmx(web, db):
    instructor = make_user(db, instructor=True)
    course = make_course(db, instructor)
    course.website_url = BASE
    db.add(course)
    db.commit()
    job = JobService(db, web.clock).create(course.id, instructor.id, JobKind.site_import)
    web.login(instructor)
    partial = web.get(f"/courses/{course.id}/jobs/{job.id}/status", headers=HTMX)
    assert partial.status_code == 200 and "Waiting to start..." in text(partial)
