"""Checkpoint CP2 (Content): the U2 journey end to end through the real app (U2-TEST-6).

Fake course site and FakeModelClient; inline jobs; no network or live model.
"""

import re

import pytest
from sqlmodel import select

from app.courses.models import Course, Lecture
from app.ingestion.site.outline import RawOutline
from app.ingestion.suggest import LectureSuggestionResult
from app.sources.models import Source
from tests.helpers import make_user
from tests.ingestion.site.fakes import BASE, cs2110_like_site, pdf
from tests.web.conftest import start, text

COURSE = {"name": "Data Structures", "code": "cs 2110", "season": "Fall", "year": "2026",
          "website_url": BASE}
NOTE = b"# Lecture 2\n\nLinked nodes: each node holds a value and a next reference.\n"


@pytest.fixture
def web(tmp_path, clock):
    yield from start(tmp_path, clock)


@pytest.fixture
def db(web):
    session = web.db()
    yield session
    session.close()


def raw(numbers):
    return RawOutline.model_validate({"entries": [
        {"kind": "lecture", "number": n, "date": f"2026-09-{n:02d}", "title": f"Topic {n}"}
        for n in numbers] + [{"kind": "exam", "title": "Prelim 1", "exam_first_lecture": 1,
                              "exam_last_lecture": 2}]})


def upload(web, course_id, title, data=NOTE, name="notes.md", display="anonymous"):
    response = web.client.post(f"/courses/{course_id}/sources/new",
                               data={"title": title, "name_display": display},
                               files={"file": (name, data)}, follow_redirects=False)
    assert response.status_code == 303, text(response)
    return int(re.search(r"/sources/(\d+)/processing", response.headers["location"]).group(1))


def test_cp2_end_to_end(web, db):
    # 1. An instructor creates a course with a website; the import runs automatically.
    cs2110_like_site(web.internet, lectures=3)
    web.model.queue_structured(RawOutline, raw((1, 2, 3)))
    instructor = make_user(db, instructor=True, name="Prof Rivera")
    web.login(instructor)
    web.post("/courses/new", COURSE)
    db.expire_all()
    course = db.exec(select(Course)).one()
    lectures = {lec.number: lec.id for lec in db.exec(select(Lecture)).all()}
    assert sorted(lectures) == [1, 2, 3]
    course_page = text(web.get(f"/courses/{course.id}"))
    assert "Prelim 1" in course_page and "Lectures 1-2" in course_page
    assert "lec01.pdf" in course_page  # "Course website" section

    # 2. Two students join with the student code.
    priya = make_user(db, name="Priya Raman")
    jordan = make_user(db, name="Jordan Lee")
    for student in (priya, jordan):
        web.login(student)
        assert web.post("/join", {"code": course.student_join_code}).status_code == 303

    # 3. Priya uploads anonymously, accepts the suggestion, and the note appears on the
    #    lecture page with an updated count.
    web.model.on_structured(LectureSuggestionResult, lambda m, s: LectureSuggestionResult(
        suggestions=[{"lecture_number": 2, "confidence": "high"}]))
    web.login(priya)
    note_id = upload(web, course.id, "Linked nodes")
    tags = text(web.get(f"/courses/{course.id}/sources/{note_id}/tags"))
    assert "Suggested: L2 Topic 2" in tags
    web.post(f"/courses/{course.id}/sources/{note_id}/tags",
             {"lecture_id": str(lectures[2]), "action": "save"})
    assert "Linked nodes" in text(web.get(f"/courses/{course.id}/lectures/{lectures[2]}"))
    assert re.search(r'lecture-count-2">\s*1 note', text(web.get(f"/courses/{course.id}")))

    # 4. Jordan sees "Anonymous classmate"; the instructor sees the real name.
    web.login(jordan)
    note_url = f"/courses/{course.id}/sources/{note_id}"
    jordan_view = text(web.get(note_url))
    assert "Anonymous classmate" in jordan_view and "Priya Raman" not in jordan_view
    web.login(instructor)
    assert "Priya Raman (shown to students as Anonymous classmate)" in text(web.get(note_url))

    # 5. Priya also tags a note only to lecture 3, which the next Refresh removes.
    web.login(priya)
    lost_id = upload(web, course.id, "Lecture 3 recap")
    web.post(f"/courses/{course.id}/sources/{lost_id}/tags", {"lecture_id": str(lectures[3])})

    # 6. The instructor uploads the lecture 1 slides; the website copy is removed (A4).
    web.login(instructor)
    slides = pdf("Lecture 1 slides\n" + "Topic 1 explained with nodes. " * 12).body
    upload(web, course.id, "Lecture 1 slides", data=slides, name="lec01.pdf")
    db.expire_all()
    website_titles = [s.title for s in db.exec(select(Source).where(
        Source.kind == "website")).all()]
    assert "lec01.pdf" not in website_titles and "lec02.pdf" in website_titles

    # 7. Refresh: the site now lists lectures 1-2. Tags to lecture 2 stay; Priya's lecture 3
    #    note loses its tag and shows "Re-tag needed" to her only.
    web.model.queue_structured(RawOutline, raw((1, 2)))
    assert web.post(f"/courses/{course.id}/import").status_code == 303
    db.expire_all()
    assert {lec.number: lec.id for lec in db.exec(select(Lecture)).all()} == {
        1: lectures[1], 2: lectures[2]}
    assert "lec01.pdf" not in [s.title for s in db.exec(select(Source).where(
        Source.kind == "website")).all()]  # still counted once, as instructor material
    web.login(priya)
    assert "1 of your notes need new lecture tags." in text(web.get(f"/courses/{course.id}"))
    assert "Re-tag needed" in text(web.get(f"/courses/{course.id}/sources/{lost_id}"))
    assert "Linked nodes" in text(web.get(f"/courses/{course.id}/lectures/{lectures[2]}"))
    web.login(jordan)
    assert "Re-tag needed" not in text(web.get(f"/courses/{course.id}/sources/{lost_id}"))
