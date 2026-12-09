"""US-5.1, US-5.2, US-5.3, US-6.1 and the U3 parts of US-3.5 and US-4.4 through the web layer
(plan Step 15). Real app, inline jobs, FakeModelClient; no network."""

import pytest
from fastapi.routing import APIRoute
from sqlmodel import select

from app.conflicts.routes import router as conflicts_router
from app.courses.enums import CourseRole
from app.courses.models import Lecture
from app.sources.enums import SourceKind
from app.sources.models import SourceLectureTag
from app.trust.models import Endorsement, Upvote
from app.trust.routes import router as trust_router
from tests.helpers import START, add_member, make_course, make_user
from tests.u3_helpers import add_source
from tests.web.conftest import HTMX, text
from tests.web.test_platform_web import snapshot

SECRET_NAME = "Priya Zeta-Raman"
NOTE_TEXT = "Heaps keep the smallest key at the root."


@pytest.fixture
def setup(web, db):
    instructor = make_user(db, instructor=True, name="Prof Rivera")
    student = make_user(db, name=SECRET_NAME)
    other = make_user(db, name="Jordan Lee")
    course = make_course(db, instructor)
    add_member(db, student, course, CourseRole.student)
    add_member(db, other, course, CourseRole.student)
    note = add_source(db, course.id, NOTE_TEXT, uploader_id=student.id, anonymous=True,
                      title="Heap notes")
    return course, instructor, student, other, note


def note_url(course, note):
    return f"/courses/{course.id}/sources/{note.id}"


def test_upvote_with_htmx_swaps_the_trust_bar(web, db, setup):
    course, _, _, other, note = setup
    web.login(other)
    response = web.post(f"{note_url(course, note)}/upvote", headers=HTMX)
    assert response.status_code == 200
    page = text(response)
    assert 'id="trust-bar-' in page and "1 upvote" in page and 'aria-pressed="true"' in page
    again = text(web.post(f"{note_url(course, note)}/upvote", headers=HTMX))
    assert "0 upvotes" in again and 'aria-pressed="false"' in again
    assert db.exec(select(Upvote)).all() == []


def test_upvote_without_htmx_redirects_to_the_note(web, db, setup):
    course, _, _, other, note = setup
    web.login(other)
    response = web.post(f"{note_url(course, note)}/upvote")
    assert response.status_code == 303
    assert response.headers["location"] == note_url(course, note)
    assert "1 upvote" in text(web.get(note_url(course, note)))


def test_own_note_shows_disabled_buttons_and_refuses_votes(web, db, setup):
    course, _, student, _, note = setup
    web.login(student)
    page = text(web.get(note_url(course, note)))
    assert "You can't upvote your own note" in page
    assert 'data-testid="trust-upvote-disabled"' in page
    assert 'data-testid="trust-upvote-form"' not in page
    response = web.post(f"{note_url(course, note)}/upvote", headers=HTMX)
    assert response.status_code == 403
    assert "You can't upvote your own note." in text(response)


def test_slides_flag_for_students_only(web, db, setup):
    course, instructor, _, other, note = setup
    web.login(other)
    assert "Matches slides (1)" in text(web.post(f"{note_url(course, note)}/slides-flag",
                                                 headers=HTMX))
    web.login(instructor)
    assert 'data-testid="trust-flag-form"' not in text(web.get(note_url(course, note)))
    assert web.post(f"{note_url(course, note)}/slides-flag").status_code == 403


def test_endorse_shows_the_badge_everywhere(web, db, setup):
    course, instructor, _, other, note = setup
    lecture = Lecture(course_id=course.id, number=1, title="Heaps")
    db.add(lecture)
    db.commit()
    tagged = add_source(db, course.id, "Tagged heap note", uploader_id=other.id)
    db.add(SourceLectureTag(source_id=tagged.id, lecture_id=lecture.id, created_at=START))
    db.commit()
    web.login(other)
    assert web.post(f"{note_url(course, note)}/endorse", data={"endorsed": "true"}
                    ).status_code == 403
    web.login(instructor)
    page = text(web.post(f"{note_url(course, note)}/endorse", data={"endorsed": "true"},
                         headers=HTMX))
    assert "Instructor-endorsed" in page and "Remove endorsement" in page
    web.post(f"/courses/{course.id}/sources/{tagged.id}/endorse", data={"endorsed": "true"})
    assert len(db.exec(select(Endorsement)).all()) == 2
    for url in (f"/courses/{course.id}/notes", f"/courses/{course.id}",
                f"/courses/{course.id}/lectures/{lecture.id}", note_url(course, note)):
        assert "Instructor-endorsed" in text(web.get(url)), url
    web.post(f"{note_url(course, note)}/endorse", data={"endorsed": "false"})
    assert len(db.exec(select(Endorsement)).all()) == 1


def test_instructor_material_has_no_controls(web, db, setup):
    course, instructor, student, _, _ = setup
    material = add_source(db, course.id, "Official", kind=SourceKind.professor_material,
                          uploader_id=instructor.id)
    web.login(student)
    page = text(web.get(note_url(course, material)))
    assert "Instructor material is already ranked highest." in page
    assert 'data-testid="trust-upvote-form"' not in page
    assert web.post(f"{note_url(course, material)}/upvote").status_code == 403


def test_ranking_page_for_members_only(web, db, setup):
    course, _, student, _, _ = setup
    web.login(student)
    page = text(web.get(f"/courses/{course.id}/ranking"))
    assert "How sources are ranked" in page and "Instructor material" in page
    assert "2.75" in page and "never by the AI" in page
    outsider = make_user(db)
    web.login(outsider)
    assert web.get(f"/courses/{course.id}/ranking").status_code == 404


def test_course_page_links(web, db, setup):
    course, instructor, student, _, _ = setup
    web.login(student)
    page = text(web.get(f"/courses/{course.id}"))
    assert "How sources are ranked" in page and "Disagreements" not in page
    web.login(instructor)
    assert "Disagreements (0 open)" in text(web.get(f"/courses/{course.id}"))


def test_anonymous_name_never_reaches_classmates_on_u3_pages(web, db, setup):
    course, _, _, other, note = setup
    web.login(other)
    web.post(f"{note_url(course, note)}/upvote")
    for url in (note_url(course, note), f"/courses/{course.id}/notes", f"/courses/{course.id}",
                f"/courses/{course.id}/ranking"):
        assert SECRET_NAME not in text(web.get(url)), url
    assert SECRET_NAME not in text(web.post(f"{note_url(course, note)}/upvote", headers=HTMX))


def test_sources_of_other_courses_are_not_found(web, db, setup):
    course, _, _, other, _ = setup
    second = make_user(db, instructor=True)
    elsewhere = make_course(db, second)
    foreign = add_source(db, elsewhere.id, "Elsewhere", uploader_id=second.id)
    web.login(other)
    assert web.post(f"/courses/{course.id}/sources/{foreign.id}/upvote").status_code == 404


U3_GET_PATHS = {"/courses/{course_id}/ranking", "/courses/{course_id}/conflicts"}


def test_every_u3_get_route_leaves_the_database_unchanged(web, db, setup):
    routes = {r.path for router in (trust_router, conflicts_router) for r in router.routes
              if isinstance(r, APIRoute) and "GET" in r.methods}
    assert routes == U3_GET_PATHS  # a new GET route must be added here
    course, instructor, student, _, note = setup
    for user in (student, instructor):
        web.login(user)
        before = snapshot(db)
        for path in sorted(U3_GET_PATHS) + ["/courses/{course_id}",
                                            "/courses/{course_id}/notes",
                                            "/courses/{course_id}/sources/{source_id}"]:
            url = path.format(course_id=course.id, source_id=note.id)
            web.get(url)
            web.get(url, headers=HTMX)
        assert snapshot(db) == before
