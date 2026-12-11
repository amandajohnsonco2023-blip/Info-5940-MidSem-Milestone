"""US-8.2 through the web layer: the Disagreements page and resolve form (plan Step 15)."""

import pytest
from sqlmodel import select

from app.conflicts.grouping import VersionGrouping
from app.conflicts.models import ConflictResolution
from app.conflicts.service import ConflictService
from app.courses.enums import CourseRole
from app.retrieval.views import RetrievedPassage
from app.sources.service import SourceService
from app.trust.models import Endorsement
from tests.helpers import add_member, context, make_course, make_user
from tests.u3_helpers import add_source, first_passage, grouping
from tests.web.conftest import HTMX, text


@pytest.fixture
def conflict(web, db):
    instructor = make_user(db, instructor=True, name="Prof Rivera")
    student = make_user(db, name="Priya Raman")
    other = make_user(db, name="Jordan Lee")
    course = make_course(db, instructor)
    add_member(db, student, course, CourseRole.student)
    add_member(db, other, course, CourseRole.student)
    a = add_source(db, course.id, "Search is O(log n).", uploader_id=student.id, title="A")
    b = add_source(db, course.id, "Search is O(log n) too.", uploader_id=other.id, title="B")
    c = add_source(db, course.id, "Search is O(n).", uploader_id=other.id, title="C")
    staff = context(instructor, course, CourseRole.course_instructor)
    public = {p.id: p for p in SourceService(db, None).present_many(staff, [a, b, c])}
    passages = [RetrievedPassage(first_passage(db, s.id).id, s.text, 1, 1, public[s.id])
                for s in (a, b, c)]
    web.model.queue_structured(VersionGrouping, grouping(
        ("O(log n)", [passages[0].passage_id, passages[1].passage_id]),
        ("O(n)", [passages[2].passage_id])))
    view = ConflictService(db, web.clock, web.model).compare(staff, "Binary search", passages)
    return course, instructor, student, view.conflict, (a, b, c)


def test_students_get_403(web, db, conflict):
    course, _, student, view, _ = conflict
    web.login(student)
    assert web.get(f"/courses/{course.id}/conflicts").status_code == 403
    assert web.post(f"/courses/{course.id}/conflicts/{view.id}/resolve",
                    {"version_id": str(view.versions[0].id)}).status_code == 403


def test_page_lists_versions_with_labels_and_excerpts(web, db, conflict):
    course, instructor, _, view, _ = conflict
    web.login(instructor)
    page = text(web.get(f"/courses/{course.id}/conflicts"))
    assert "Binary search" in page and "More commonly reported" in page
    assert "Search is O(n)." in page and "2 sources" in page and "1 source" in page
    assert "Save resolution" in page
    assert "No disagreements found yet" in text(
        web.get(f"/courses/{course.id}/conflicts?status=resolved"))


def test_resolve_with_htmx_and_endorse(web, db, conflict):
    course, instructor, _, view, (_, _, c) = conflict
    web.login(instructor)
    minority = next(v for v in view.versions if v.statement == "O(n)")
    response = web.post(f"/courses/{course.id}/conflicts/{view.id}/resolve",
                        {"version_id": str(minority.id), "endorse": "on"}, headers=HTMX)
    assert response.status_code == 200
    card = text(response)
    assert "Resolution saved." in card and "Resolved by course staff" in card
    assert "Change resolution" in card
    db.expire_all()
    assert db.exec(select(Endorsement.source_id)).all() == [c.id]
    resolved = text(web.get(f"/courses/{course.id}/conflicts?status=resolved"))
    assert "Binary search" in resolved
    assert "Disagreements (0 open)" in text(web.get(f"/courses/{course.id}"))


def test_resolve_without_htmx_redirects(web, db, conflict):
    course, instructor, _, view, _ = conflict
    web.login(instructor)
    response = web.post(f"/courses/{course.id}/conflicts/{view.id}/resolve",
                        {"version_id": str(view.versions[0].id)})
    assert response.status_code == 303
    assert response.headers["location"] == f"/courses/{course.id}/conflicts?status=all"
    assert len(db.exec(select(ConflictResolution)).all()) == 1


def test_bad_input(web, db, conflict):
    course, instructor, _, view, _ = conflict
    web.login(instructor)
    url = f"/courses/{course.id}/conflicts/{view.id}/resolve"
    assert web.post(url, {}).status_code == 422
    assert web.post(url, {"version_id": "999999"}).status_code == 422
    assert web.post(f"/courses/{course.id}/conflicts/999999/resolve",
                    {"version_id": "1"}).status_code == 404


def test_lecture_filter_none(web, db, conflict):
    course, instructor, _, _, _ = conflict
    web.login(instructor)
    assert "Binary search" in text(web.get(f"/courses/{course.id}/conflicts?lecture=none"))
    assert "Binary search" in text(web.get(f"/courses/{course.id}/conflicts?status=bogus"))
