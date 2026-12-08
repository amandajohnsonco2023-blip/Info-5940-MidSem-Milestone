"""US-4.1 to US-4.7, the U2 parts of US-3.4 and US-3.5, through the web layer (Step 17).

Real app, inline jobs, FakeModelClient and a fake internet (no network, no live model).
"""

import re
from datetime import date

import pytest
from fastapi.routing import APIRoute
from sqlmodel import select

from app.courses.enums import CourseRole
from app.courses.models import ExtractedLecture, ExtractedOutline, Lecture
from app.courses.structure import CourseStructureService
from app.ingestion.suggest import LectureSuggestionResult
from app.jobs.models import Job
from app.sources.models import Source, SourceLectureTag
from app.sources.routes import router as sources_router
from app.sources.service import MSG_NOT_ALLOWED
from tests.helpers import add_member, make_course, make_user
from tests.pdf_builder import make_pdf
from tests.timing import fastest, limit
from tests.web.conftest import HTMX, text
from tests.web.test_platform_web import snapshot

NOTE = b"# Linked lists\n\nA node holds a value and a reference to the next node.\n"
SECRET_NAME = "Priya Zeta-Raman"


@pytest.fixture
def course_setup(web, db):
    instructor = make_user(db, instructor=True, name="Prof Rivera")
    student = make_user(db, name=SECRET_NAME)
    other = make_user(db, name="Jordan Lee")
    course = make_course(db, instructor)
    add_member(db, student, course, CourseRole.student)
    add_member(db, other, course, CourseRole.student)
    return course, instructor, student, other


def outline(db, clock, course_id, numbers=(1, 2, 3)):
    CourseStructureService(db, clock).replace_structure(course_id, ExtractedOutline(
        lectures=[ExtractedLecture(number=n, date=date(2026, 9, n), title=f"Topic {n}")
                  for n in numbers], exams=[]))
    db.expire_all()
    return {lec.number: lec.id for lec in db.exec(select(Lecture).where(
        Lecture.course_id == course_id)).all()}


def post_upload(web, course_id, data=NOTE, name="notes.md", title="Lecture 5 notes",
                display="anonymous", headers=None):
    return web.client.post(f"/courses/{course_id}/sources/new",
                           data={"title": title, "name_display": display},
                           files={"file": (name, data)}, follow_redirects=False,
                           headers=headers or {})


def newest(db) -> Source:
    db.expire_all()
    return db.exec(select(Source).order_by(Source.id.desc())).first()


# --- upload (US-4.1) and processing view (FD Q16) ---------------------------------------------


def test_upload_goes_to_processing_then_tags(web, db, course_setup):
    course, _, student, _ = course_setup
    ids = outline(db, web.clock, course.id)
    web.model.on_structured(LectureSuggestionResult, lambda m, s: LectureSuggestionResult(
        suggestions=[{"lecture_number": 2, "confidence": "high"}]))
    web.login(student)
    response = post_upload(web, course.id)
    source = newest(db)
    assert response.status_code == 303
    assert response.headers["location"] == f"/courses/{course.id}/sources/{source.id}/processing"
    page = text(web.get(response.headers["location"]))
    assert "Your note is ready." in page and "Continue to lecture tags" in page
    tags = text(web.get(f"/courses/{course.id}/sources/{source.id}/tags"))
    assert "Suggested: L2 Topic 2" in tags
    assert re.search(r'data-testid="tag-form-lecture-2"[^>]*checked', tags)
    saved = web.post(f"/courses/{course.id}/sources/{source.id}/tags",
                     {"lecture_id": [str(ids[2]), str(ids[3])], "action": "save"})
    assert saved.status_code == 303
    assert set(db.exec(select(SourceLectureTag.lecture_id).where(
        SourceLectureTag.source_id == source.id)).all()) == {ids[2], ids[3]}
    lecture = text(web.get(f"/courses/{course.id}/lectures/{ids[2]}"))
    assert "Lecture 5 notes" in lecture
    outline_page = text(web.get(f"/courses/{course.id}"))
    assert re.search(r'lecture-count-2">\s*1 note', outline_page)


def test_upload_errors_keep_the_form(web, db, course_setup):
    course, _, student, _ = course_setup
    web.login(student)
    response = post_upload(web, course.id, data=b"x", name="slides.docx", title="Keep me",
                           display="named", headers=HTMX)
    assert response.status_code == 422
    body = text(response)
    assert "Only .md, .txt and .pdf files can be uploaded." in body
    assert 'value="Keep me"' in body and re.search(r'value="named"[^>]*checked', body)
    assert 'data-testid="upload-form"' in body and "<html" not in body  # HTMX partial
    assert db.exec(select(Source)).all() == []
    scan = post_upload(web, course.id, data=make_pdf(["scan"]), name="scan.pdf")
    assert scan.status_code == 422 and "may be a scan" in text(scan)


def test_upload_form_shows_name_choice_only_to_students(web, db, course_setup):
    course, instructor, student, _ = course_setup
    web.login(student)
    form = text(web.get(f"/courses/{course.id}/sources/new"))
    assert re.search(r'upload-form-anonymous-radio"[^>]*checked', form)  # FD Q3: B
    assert "Instructor material" not in form  # US-4.7: no option for students
    web.login(instructor)
    form = text(web.get(f"/courses/{course.id}/sources/new"))
    assert "upload-form-anonymous-radio" not in form
    assert "saved as Instructor material and shown with your name" in form


def test_indexing_failure_shows_pending_and_retry(web, db, course_setup):
    course, instructor, student, other = course_setup
    web.model.fail_embed(times=1)
    web.login(student)
    post_upload(web, course.id)
    source = newest(db)
    processing = text(web.get(f"/courses/{course.id}/sources/{source.id}/processing"))
    assert "indexing failed" in processing and "Go to your note" in processing
    note = text(web.get(f"/courses/{course.id}/sources/{source.id}"))
    assert "Indexing pending" in note and "Retry indexing" in note
    web.login(other)
    assert "Retry indexing" not in text(web.get(f"/courses/{course.id}/sources/{source.id}"))
    assert web.post(f"/courses/{course.id}/sources/{source.id}/retry").status_code == 403
    web.login(instructor)
    assert web.post(f"/courses/{course.id}/sources/{source.id}/retry").status_code == 303
    assert newest(db).indexing_status.value == "indexed"


def test_no_schedule_course_skips_the_tag_step(web, db, course_setup):
    course, _, student, _ = course_setup
    web.login(student)
    post_upload(web, course.id)
    source = newest(db)
    page = text(web.get(f"/courses/{course.id}/sources/{source.id}/processing"))
    assert "Continue to lecture tags" not in page and "Go to your note" in page
    assert web.get(f"/courses/{course.id}/sources/{source.id}/tags").status_code == 404
    assert web.model.count("structured") == 0
    course_page = text(web.get(f"/courses/{course.id}"))
    assert 'id="untagged-heading">Notes<' in course_page and "Lecture 5 notes" in course_page


# --- anonymity (US-4.3, NFR-7) ----------------------------------------------------------------


def test_anonymous_name_never_reaches_other_students(web, db, course_setup):
    course, instructor, student, other = course_setup
    ids = outline(db, web.clock, course.id)
    web.login(student)
    post_upload(web, course.id)
    source = newest(db)
    web.post(f"/courses/{course.id}/sources/{source.id}/tags", {"lecture_id": str(ids[1])})
    pages = [f"/courses/{course.id}", f"/courses/{course.id}/notes",
             f"/courses/{course.id}/notes?filter=lecture:{ids[1]}",
             f"/courses/{course.id}/lectures/{ids[1]}", f"/courses/{course.id}/sources/{source.id}"]
    web.login(other)
    for path in pages:
        for headers in ({}, HTMX):
            body = text(web.get(path, headers=headers))
            assert SECRET_NAME not in body, path
    assert "Anonymous classmate" in text(web.get(pages[-1]))
    web.login(student)
    assert "You (shown as Anonymous classmate)" in text(web.get(pages[-1]))
    web.login(instructor)
    assert f"{SECRET_NAME} (shown to students as Anonymous classmate)" in text(web.get(pages[-1]))
    web.login(student)
    web.post(f"/courses/{course.id}/sources/{source.id}/anonymity", {"name_display": "named"})
    web.login(other)
    assert SECRET_NAME in text(web.get(pages[-1]))


# --- professor material (US-4.7) ---------------------------------------------------------------


def test_instructor_upload_is_instructor_material(web, db, course_setup):
    course, instructor, _, other = course_setup
    web.login(instructor)
    post_upload(web, course.id, title="Week 1 slides", display="anonymous")
    source = newest(db)
    assert source.kind.value == "professor_material" and not source.anonymous
    web.login(other)
    note = text(web.get(f"/courses/{course.id}/sources/{source.id}"))
    assert "Instructor material" in note and "Prof Rivera" in note
    notes = text(web.get(f"/courses/{course.id}/notes?filter=instructor"))
    assert "Week 1 slides" in notes


# --- browse and read (US-4.4) -------------------------------------------------------------------


def test_notes_page_lists_newest_first_and_filters(web, db, course_setup):
    from datetime import timedelta

    course, _, student, other = course_setup
    outline(db, web.clock, course.id)
    web.login(student)
    assert "No notes yet. Be the first to upload one." in text(web.get(
        f"/courses/{course.id}/notes"))
    post_upload(web, course.id, title="Older")
    web.clock.advance(timedelta(minutes=5))
    web.login(other)
    post_upload(web, course.id, title="Newer")
    body = text(web.get(f"/courses/{course.id}/notes"))
    assert body.index("Newer") < body.index("Older")
    untagged = text(web.get(f"/courses/{course.id}/notes?filter=untagged"))
    assert "Newer" in untagged and "Older" in untagged
    empty = text(web.get(f"/courses/{course.id}/notes?filter=instructor"))
    assert "No notes match this filter." in empty


def test_note_page_renders_markdown_safely(web, db, course_setup):
    course, _, student, _ = course_setup
    web.login(student)
    post_upload(web, course.id, data=b"# Title\n\n<script>alert(1)</script> **bold**")
    source = newest(db)
    page = web.get(f"/courses/{course.id}/sources/{source.id}").text
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;" in page
    assert "<strong>bold</strong>" in page and "Last updated" in page


def test_non_members_get_404(web, db, course_setup):
    course, _, student, _ = course_setup
    web.login(student)
    post_upload(web, course.id)
    source = newest(db)
    outsider = make_user(db)
    web.login(outsider)
    for path in (f"/courses/{course.id}/sources/{source.id}", f"/courses/{course.id}/notes",
                 f"/courses/{course.id}/sources/new"):
        assert web.get(path).status_code == 404
    other_course = make_course(db, outsider)
    assert web.get(f"/courses/{other_course.id}/sources/{source.id}").status_code == 404


# --- delete (US-4.5) and replace (US-4.6) --------------------------------------------------------


def test_delete_only_by_the_uploader(web, db, course_setup):
    course, instructor, student, other = course_setup
    web.login(student)
    post_upload(web, course.id)
    source = newest(db)
    for user in (other, instructor):
        web.login(user)
        page = text(web.get(f"/courses/{course.id}/sources/{source.id}"))
        assert "note-delete-button" not in page
        response = web.post(f"/courses/{course.id}/sources/{source.id}/delete", headers=HTMX)
        assert response.status_code == 403 and MSG_NOT_ALLOWED in text(response)
    web.login(student)
    page = text(web.get(f"/courses/{course.id}/sources/{source.id}"))
    assert 'hx-confirm="Delete this note? This can\'t be undone."' in page
    response = web.post(f"/courses/{course.id}/sources/{source.id}/delete")
    assert response.headers["location"] == f"/courses/{course.id}/notes"
    assert "Note deleted" in text(web.get(f"/courses/{course.id}/notes"))
    assert newest(db) is None


def test_replace_keeps_the_note_and_shows_the_new_text(web, db, course_setup):
    from datetime import timedelta

    course, _, student, other = course_setup
    web.login(student)
    post_upload(web, course.id)
    source = newest(db)
    web.clock.advance(timedelta(days=1))
    bad = web.client.post(f"/courses/{course.id}/sources/{source.id}/replace",
                          files={"file": ("x.docx", b"x")}, headers=HTMX)
    assert bad.status_code == 422 and "Only .md, .txt and .pdf" in text(bad)
    good = web.client.post(f"/courses/{course.id}/sources/{source.id}/replace",
                           files={"file": ("v2.md", b"Corrected: nodes have next and prev.")},
                           follow_redirects=False)
    assert good.status_code == 303
    page = text(web.get(f"/courses/{course.id}/sources/{source.id}"))
    assert "Corrected: nodes have next and prev." in page and "Lecture 5 notes" in page
    assert newest(db).id == source.id
    web.login(other)
    assert web.get(f"/courses/{course.id}/sources/{source.id}/replace").status_code == 403


# --- re-tag needed after Refresh (US-3.3) -------------------------------------------------


def test_retag_badge_and_course_notice_for_the_uploader_only(web, db, course_setup):
    course, _, student, other = course_setup
    ids = outline(db, web.clock, course.id, (1, 2))
    web.login(student)
    post_upload(web, course.id)
    source = newest(db)
    web.post(f"/courses/{course.id}/sources/{source.id}/tags", {"lecture_id": str(ids[2])})
    from app.sources.service import SourceService

    CourseStructureService(db, web.clock).replace_structure(course.id, ExtractedOutline(
        lectures=[ExtractedLecture(number=1, title="Topic 1")], exams=[]),
        before_remove=SourceService(db, web.clock).retag_hook(course.id))
    course_page = text(web.get(f"/courses/{course.id}"))
    assert "1 of your notes need new lecture tags." in course_page
    note = text(web.get(f"/courses/{course.id}/sources/{source.id}"))
    assert "Re-tag needed" in note
    web.login(other)
    assert "Re-tag needed" not in text(web.get(f"/courses/{course.id}/sources/{source.id}"))
    assert "need new lecture tags" not in text(web.get(f"/courses/{course.id}"))
    web.login(student)
    web.post(f"/courses/{course.id}/sources/{source.id}/tags", {"action": "untag"})
    assert "Re-tag needed" not in text(web.get(f"/courses/{course.id}/sources/{source.id}"))


# --- GET routes never write; timing --------------------------------------------------------------

U2_GET_PATHS = {
    "/courses/{course_id}/sources/new", "/courses/{course_id}/sources/{source_id}/processing",
    "/courses/{course_id}/sources/{source_id}/tags", "/courses/{course_id}/sources/{source_id}",
    "/courses/{course_id}/sources/{source_id}/replace", "/courses/{course_id}/notes",
}


def test_every_u2_get_route_leaves_the_database_unchanged(web, db, course_setup):
    routes = {r.path for r in sources_router.routes if isinstance(r, APIRoute)
              and "GET" in r.methods}
    assert routes == U2_GET_PATHS  # a new GET route must be added here
    course, instructor, student, _ = course_setup
    outline(db, web.clock, course.id)
    web.login(student)
    post_upload(web, course.id)
    source = newest(db)
    for user in (student, instructor):
        web.login(user)
        before = snapshot(db)
        for path in sorted(U2_GET_PATHS):
            url = path.format(course_id=course.id, source_id=source.id)
            web.get(url)
            web.get(url, headers=HTMX)
        assert snapshot(db) == before


@pytest.mark.timed
def test_u2_pages_are_fast(web, db, course_setup):
    """U2-PERF-1, U2-PERF-2: U2 pages under 1 s at demo scale: 25 lectures, 200 tagged notes
    (student notes and instructor material) and 20 website sources."""
    from app.sources.enums import FileType, IndexingStatus, SourceKind
    from app.sources.rules import content_hash
    from tests.helpers import START

    course, instructor, student, other = course_setup
    ids = outline(db, web.clock, course.id, tuple(range(1, 26)))
    for n in range(220):
        kind = (SourceKind.website if n >= 200 else
                SourceKind.professor_material if n % 10 == 0 else SourceKind.student_note)
        uploader = None if kind is SourceKind.website else (
            instructor if kind is SourceKind.professor_material else (student, other)[n % 2])
        text_ = f"Note {n} about topic {n % 25} with nodes and references."
        row = Source(course_id=course.id, kind=kind, uploader_id=uploader.id if uploader else None,
                     title=f"Note {n}", anonymous=n % 3 == 0 and kind is SourceKind.student_note,
                     file_type=FileType.md, text=text_, content_hash=content_hash(text_),
                     indexing_status=IndexingStatus.indexed, created_at=START, updated_at=START)
        db.add(row)
        db.flush()
        if kind is not SourceKind.website and n % 7:
            for lecture in {ids[n % 25 + 1], ids[(n + 3) % 25 + 1]}:
                db.add(SourceLectureTag(source_id=row.id, lecture_id=lecture, created_at=START))
    db.commit()
    assert len(db.exec(select(Source)).all()) == 220
    web.login(student)
    source = db.exec(select(Source).where(Source.uploader_id == student.id)).first()
    for path in (f"/courses/{course.id}", f"/courses/{course.id}/notes",
                 f"/courses/{course.id}/notes?filter=untagged",
                 f"/courses/{course.id}/notes?filter=lecture:{ids[1]}",
                 f"/courses/{course.id}/lectures/{ids[1]}",
                 f"/courses/{course.id}/sources/{source.id}",
                 f"/courses/{course.id}/sources/new"):
        assert fastest(lambda p=path: web.get(p)) < limit(1.0), path


def test_upload_post_time(web, db, course_setup):
    """U2-PERF-2 exception (NFR Design Q4): a 300-page PDF upload under 5 s (parse plus the
    inline job here, so this is stricter than the request alone)."""
    import time

    course, _, student, _ = course_setup
    web.login(student)
    big = make_pdf(["Slide text about linked data structures and trees. " * 4] * 300)
    started = time.perf_counter()
    response = post_upload(web, course.id, data=big, name="big.pdf")
    assert response.status_code == 303
    assert time.perf_counter() - started < limit(5.0)
    assert db.exec(select(Job)).all()
