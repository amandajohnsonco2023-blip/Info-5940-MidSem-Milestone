"""Timed tests at demo scale (U1-PERF-2, U1-PERF-3, U1-TEST-7). Limits x TIMING_MARGIN."""

import pytest
from sqlmodel import select

from app.accounts.models import User
from app.courses.forms import CourseRequestForm
from app.courses.models import Lecture
from app.courses.requests import CourseRequestService
from app.demo.service import INSTRUCTOR, seed_demo
from app.guides.models import Guide, GuideCitation, GuideVersion
from app.guides.scopes import GuideScopeKind
from app.jobs.enums import JobKind
from app.jobs.services import JobService
from tests.helpers import TEST_BCRYPT_ROUNDS, make_user
from tests.timing import fastest, limit
from tests.u4_helpers import script_success, seed_course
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


# --- U4: study guide pages (U4-PERF-8) --------------------------------------------------------

@pytest.fixture
def many_guides(web):
    """One generated guide, then 50 guides x 10 versions sharing its content and citations."""
    with web.db() as db:
        seed = seed_course(db, web.clock, dim=web.model.dimension)
        web.login(db.get(User, seed.world.student.id))
        script_success(web.model, db, seed)
        started = web.post(f"/courses/{seed.world.course.id}/guides/new",
                           {"kind": "exam", "exam_id": str(seed.exam_id)})
        url = web.get(started.headers["location"]).headers["location"]
        template = db.exec(select(GuideVersion)).one()
        citations = db.exec(select(GuideCitation)).all()
        for g in range(50):
            guide = Guide(course_id=seed.world.course.id, scope_kind=GuideScopeKind.range,
                          scope_key=f"range:{g + 10}-{g + 20}", first_lecture=g + 10,
                          last_lecture=g + 20, last_version_number=10,
                          created_at=web.clock.now(), updated_at=web.clock.now())
            db.add(guide)
            db.flush()
            for n in range(1, 11):
                version = GuideVersion(
                    guide_id=guide.id, number=n, created_at=web.clock.now(),
                    requester_id=template.requester_id, job_id=template.job_id,
                    scope_label=f"Lectures {g + 10}-{g + 20}", lecture_ids=[],
                    content=template.content, stop_reason=template.stop_reason)
                db.add(version)
                db.flush()
                for c in citations:
                    db.add(GuideCitation(version_id=version.id, section_index=c.section_index,
                                         number=c.number, source_id=c.source_id,
                                         passage_ids=c.passage_ids))
        db.commit()
        guide_id = template.guide_id
    return {"list": f"/courses/{seed.world.course.id}/guides", "version": url,
            "compare": f"/courses/{seed.world.course.id}/guides/{guide_id}/compare"}


@pytest.mark.parametrize("page", ["list", "version", "compare"])
def test_guide_pages_under_one_second(web, many_guides, page):
    url = many_guides[page]
    assert web.get(url).status_code == 200
    assert fastest(lambda: web.get(url)) < limit(1.0)


# --- U5 pages (U5-PERF-7 at U5-PERF-1 scale) --------------------------------------------------

@pytest.fixture
def u5_scale(web):
    """25 lectures, about 200 notes, 50 conflicts; one student with 50 threads, the open one
    holding 50 messages."""
    from app.chat.models import ChatMessage, ChatThread, MessageRole
    from app.chat.outcome import AnswerOutcome
    from app.conflicts.enums import ConflictStatus
    from app.conflicts.models import Conflict
    from tests.u3_helpers import add_source
    from tests.u4_helpers import lectures_by_number, set_schedule

    with web.db() as db:
        seed = seed_course(db, web.clock, dim=web.model.dimension)
        cid = seed.world.course.id
        set_schedule(db, web.clock, cid, numbers=tuple(range(1, 26)))
        lectures = list(lectures_by_number(db, cid).values())
        for n in range(195):
            add_source(db, cid, f"Note {n} about topic {n % 25}.", title=f"Note {n}",
                       uploader_id=seed.world.other.id, dim=web.model.dimension,
                       lecture_ids=[lectures[n % 25].id])
        now = web.clock.now()
        for n in range(50):
            db.add(Conflict(course_id=cid, lecture_id=lectures[n % 25].id, topic=f"T{n}",
                            topic_key=f"t{n}", status=ConflictStatus.open, created_at=now,
                            updated_at=now))
        threads = []
        for t in range(50):
            thread = ChatThread(course_id=cid, user_id=seed.world.student.id,
                                title=f"Thread {t}", created_at=now, last_activity_at=now)
            db.add(thread)
            db.flush()
            threads.append(thread.id)
        for position in range(1, 51):
            question = position % 2 == 1
            db.add(ChatMessage(
                thread_id=threads[-1], position=position,
                role=MessageRole.question if question else MessageRole.answer,
                outcome=None if question else AnswerOutcome.cited,
                body=f"Message {position} with **markdown**. [1]",
                cited_source_ids=[] if question else [seed.a], created_at=now))
        db.commit()
        ids = {"course": cid, "thread": threads[-1], "student": seed.world.student.id,
               "instructor": seed.world.instructor.id, "candidate": seed.b}
    return ids


def test_chat_pages_under_one_second(web, u5_scale):
    with web.db() as db:
        web.login(db.get(User, u5_scale["student"]))
    for url in (f"/courses/{u5_scale['course']}/chat",
                f"/courses/{u5_scale['course']}/chat/threads/{u5_scale['thread']}"):
        assert web.get(url).status_code == 200
        assert fastest(lambda url=url: web.get(url)) < limit(1.0)


def test_coverage_page_and_endorse_under_one_second(web, u5_scale):
    with web.db() as db:
        web.login(db.get(User, u5_scale["instructor"]))
    url = f"/courses/{u5_scale['course']}/coverage"
    assert web.get(url).status_code == 200
    assert fastest(lambda: web.get(url)) < limit(1.0)
    endorse = f"{url}/candidates/{u5_scale['candidate']}/endorse"
    assert web.post(endorse, headers=HTMX).status_code == 200
    assert fastest(lambda: web.post(endorse, headers=HTMX)) < limit(1.0)
