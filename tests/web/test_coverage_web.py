"""Coverage through the web layer (U5 frontend-components.md section 2; US-9.1 to US-9.3;
plan Step 18)."""

import pytest
from sqlmodel import select

from app.accounts.models import User
from app.conflicts.enums import ConflictStatus
from app.conflicts.models import Conflict
from app.coverage.analysis_plan import ANALYSIS_RUNNING
from app.jobs.enums import JobKind, JobStatus
from app.jobs.models import Job
from app.jobs.services import JobService
from app.llm.types import ModelUnavailableError
from app.trust.models import Endorsement
from tests.u2_helpers import make_world
from tests.u4_helpers import seed_course, text
from tests.web.conftest import HTMX
from tests.web.conftest import text as page_text


@pytest.fixture
def seed(web, db):
    return seed_course(db, web.clock, dim=web.model.dimension)


def login(web, db, user):
    web.login(db.get(User, user.id))


def base(seed) -> str:
    return f"/courses/{seed.world.course.id}/coverage"


def test_nav_link_only_for_instructors(web, db, seed):
    course = f"/courses/{seed.world.course.id}"
    login(web, db, seed.world.instructor)
    assert 'data-testid="course-nav-coverage-link"' in page_text(web.get(course))
    login(web, db, seed.world.student)
    assert 'data-testid="course-nav-coverage-link"' not in page_text(web.get(course))


def test_students_get_403_on_every_route(web, db, seed):
    login(web, db, seed.world.student)
    assert web.get(base(seed)).status_code == 403
    assert web.post(f"{base(seed)}/candidates/{seed.b}/endorse", headers=HTMX).status_code == 403
    assert web.post(f"{base(seed)}/analyze", headers=HTMX).status_code == 403
    assert web.get(f"{base(seed)}/analysis/1/status", headers=HTMX).status_code == 403


def test_table_shows_counts_labels_and_lines(web, db, seed):
    """US-9.1."""
    cid = seed.world.course.id
    now = web.clock.now()
    db.add(Conflict(course_id=cid, lecture_id=seed.lectures[1].id, topic="Tree height",
                    topic_key="tree height", status=ConflictStatus.open, created_at=now,
                    updated_at=now))
    db.add(Conflict(course_id=cid, lecture_id=None, topic="Misc", topic_key="misc",
                    status=ConflictStatus.resolved, created_at=now, updated_at=now))
    db.commit()
    login(web, db, seed.world.instructor)
    page = page_text(web.get(base(seed)))
    assert page.count('data-testid="coverage-row"') == 5
    for label in ("Covered", "Thin", "Missing"):
        assert f'data-testid="coverage-status">{label}<' in page
    assert f"/courses/{cid}/conflicts?lecture={seed.lectures[1].id}&status=open" in page
    assert f"/courses/{cid}/conflicts?lecture=none&status=resolved" in page
    assert "Untagged notes: 1." in page
    assert "Thin = fewer than 2 tagged notes." in page


def test_no_schedule_has_no_table_or_analyze_button(web, db):
    world = make_world(db)
    login(web, db, world.instructor)
    page = page_text(web.get(f"/courses/{world.course.id}/coverage"))
    assert 'data-testid="coverage-no-schedule"' in page
    assert 'data-testid="coverage-table"' not in page
    assert 'data-testid="coverage-analyze-button"' not in page


def test_endorse_a_candidate(web, db, seed):
    """US-9.3: endorsing replaces the candidates partial without that note."""
    login(web, db, seed.world.instructor)
    page = page_text(web.get(base(seed)))
    assert page.count('data-testid="coverage-candidate"') == 3
    response = web.post(f"{base(seed)}/candidates/{seed.b}/endorse", headers=HTMX)
    assert response.status_code == 200
    body = page_text(response)
    assert body.count('data-testid="coverage-candidate"') == 2
    assert f"/sources/{seed.b}\"" not in body
    db.expire_all()
    assert db.exec(select(Endorsement).where(Endorsement.source_id == seed.b)).first()


def test_analyze_runs_and_triggers_a_refresh(web, db, seed):
    """US-9.2: jobs run inline here, so the panel comes back finished with the refresh
    trigger and the done line."""
    login(web, db, seed.world.instructor)
    web.model.queue_turn(text("No disagreements."))
    web.model.queue_turn(text("No disagreements."))
    response = web.post(f"{base(seed)}/analyze", headers=HTMX)
    assert response.status_code == 200, response.text
    assert response.headers["HX-Trigger"] == "coverage-refresh"
    body = page_text(response)
    assert "Analysis finished: 2 lectures analyzed, 3 skipped, 0 new disagreements." in body
    assert 'hx-trigger="every' not in body
    assert 'hx-trigger="coverage-refresh from:body"' in page_text(web.get(base(seed)))


def test_running_analysis_polls_and_a_second_click_says_running(web, db, seed):
    login(web, db, seed.world.instructor)
    running = JobService(db, web.clock).create(seed.world.course.id, seed.world.instructor.id,
                                               JobKind.course_analysis)
    page = page_text(web.get(base(seed)))
    assert f"/coverage/analysis/{running.id}/status" in page and 'hx-trigger="every 1.5s"' in page
    response = web.post(f"{base(seed)}/analyze", headers=HTMX)
    body = page_text(response)
    assert ANALYSIS_RUNNING in body and "HX-Trigger" not in response.headers
    status = web.get(f"{base(seed)}/analysis/{running.id}/status", headers=HTMX)
    assert status.status_code == 200 and 'hx-trigger="every 1.5s"' in page_text(status)
    JobService(db, web.clock).mark_running(running.id)
    JobService(db, web.clock).succeed(running.id)
    finished = web.get(f"{base(seed)}/analysis/{running.id}/status", headers=HTMX)
    assert finished.headers["HX-Trigger"] == "coverage-refresh"
    assert 'hx-trigger="every' not in page_text(finished)


def test_failure_shows_the_lectures_left_and_retry(web, db, seed):
    login(web, db, seed.world.instructor)
    web.model.queue_turn(ModelUnavailableError())
    body = page_text(web.post(f"{base(seed)}/analyze", headers=HTMX))
    assert "Analysis stopped at Lecture 1 because the AI service failed." in body
    assert 'data-testid="coverage-not-analyzed"' in body and "Lecture 5: Heaps" in body
    failed = db.exec(select(Job)).one()
    assert failed.status is JobStatus.failed
    assert f'name="retry_job_id" value="{failed.id}"' in body
    web.model.queue_turn(text("No disagreements."))
    web.model.queue_turn(text("No disagreements."))
    retried = web.post(f"{base(seed)}/analyze", {"retry_job_id": str(failed.id)}, headers=HTMX)
    assert "Analysis finished" in page_text(retried)


def test_status_of_another_kind_of_job_is_not_found(web, db, seed):
    login(web, db, seed.world.instructor)
    other = JobService(db, web.clock).create(seed.world.course.id, seed.world.instructor.id,
                                             JobKind.guide_generation)
    assert web.get(f"{base(seed)}/analysis/{other.id}/status", headers=HTMX).status_code == 404
    assert web.post(f"{base(seed)}/analyze", {"retry_job_id": "abc"},
                    headers=HTMX).status_code == 404
