"""Sources and ingestion services with inline jobs and FakeModelClient (Step 12).

Covers every service scenario of US-4.1 to US-4.7 and the retag hook of US-3.3, the stateful
lifecycle property P-6.13, P-5.6, and the reliability patterns UR1 and UR2.
"""

import time
from datetime import timedelta

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule
from sqlmodel import select

from app.accounts.models import User
from app.courses.enums import CourseRole
from app.courses.models import CourseContext, ExtractedLecture, ExtractedOutline
from app.courses.structure import CourseStructureService
from app.db import make_session_factory
from app.errors import NotFound, PermissionDenied, ValidationFailed
from app.ingestion.limits import UPLOAD_MAX_BYTES
from app.ingestion.models import Passage
from app.ingestion.parsing import MSG_NOT_UTF8, MSG_PDF_NO_TEXT, parse_file
from app.ingestion.service import (
    MSG_INDEX_FAILED,
    MSG_NOT_PENDING,
    MSG_REPLACE_FAILED,
    MSG_STILL_PROCESSING,
    IngestionService,
)
from app.ingestion.suggest import LectureSuggestionResult
from app.ingestion.vectors import unpack_vector
from app.jobs.enums import JobKind, JobStatus
from app.jobs.models import Job, JobEvent
from app.jobs.services import JobService
from app.llm.fake import FakeModelClient
from app.llm.types import ModelOutputError
from app.sources.enums import FileType, IndexingStatus, SourceKind
from app.sources.forms import MSG_TITLE
from app.sources.models import Source, SourceLectureTag
from app.sources.presenter import ANONYMOUS
from app.sources.rules import MSG_CHOOSE_FILE, MSG_LECTURES, MSG_TOO_BIG, content_hash
from app.sources.service import SourceService, UploadedFile
from app.sources.views import SourceFilters
from tests.helpers import (
    START,
    FixedClock,
    context,
    make_course,
    make_user,
    scratch_database,
)
from tests.pdf_builder import make_pdf
from tests.timing import fastest, limit
from tests.u2_helpers import (
    DIM,
    NOTE,
    inline_runner,
    job,
    lecture_ids,
    make_world,
    passages_of,
    services,
    set_outline,
    source,
    tags_of,
    upload,
)

SLIDES = make_pdf(["Linked Data\n" + "A node holds a value and the next reference. " * 8,
                   "", "Trees\n" + "A binary tree node has two children. " * 8])


@pytest.fixture
def world(session):
    return make_world(session)


@pytest.fixture
def svc(session, session_factory, clock):
    return services(session, session_factory, clock)


def events(session, job_id: int) -> list[str]:
    return [e.message for e in session.exec(select(JobEvent).where(JobEvent.job_id == job_id)
                                            .order_by(JobEvent.id)).all()]


# --- upload (US-4.1, US-4.3, US-4.7) ----------------------------------------------------------


def test_student_upload_is_indexed_anonymous_by_default(session, world, svc):
    service, model = svc
    note, started = upload(service, world.me)
    saved = source(session, note.id)
    assert saved.kind is SourceKind.student_note and saved.anonymous is True
    assert saved.indexing_status is IndexingStatus.indexed
    assert saved.uploader_id == world.student.id and saved.file_type is FileType.md
    passages = passages_of(session, note.id)
    assert len(passages) == 1 and len(unpack_vector(passages[0].embedding)) == DIM
    assert passages[0].text == saved.text[passages[0].char_start:passages[0].char_end]
    finished = job(session, started.id)
    assert finished.status is JobStatus.succeeded and finished.result_ref == f"source:{note.id}"
    assert finished.kind is JobKind.source_processing
    assert events(session, started.id)[:2] == ["Reading file...", "Indexing 1 passage..."]
    embedded = model.calls[0][1]["texts"][0]
    assert embedded.startswith("Title: Lecture 5\n\n")


def test_named_upload_and_instructor_material(session, world, svc):
    service, _ = svc
    named, _ = upload(service, world.me, display="named")
    assert source(session, named.id).anonymous is False
    material, _ = upload(service, world.prof, display="anonymous", title="Slides")
    saved = source(session, material.id)
    assert saved.kind is SourceKind.professor_material and saved.anonymous is False


def test_pdf_upload_keeps_page_ranges(session, world, svc):
    service, _ = svc
    note, _ = upload(service, world.me, SLIDES, "slides.pdf", "Slides")
    saved = source(session, note.id)
    assert saved.file_type is FileType.pdf and [p[0] for p in saved.page_starts] == [1, 3]
    pages = {(p.page_from, p.page_to) for p in passages_of(session, note.id)}
    assert pages == {(1, 3)}  # one short passage spans both non-empty pages


@pytest.mark.parametrize("data,name,title,errors", [
    (NOTE, "notes.md", "", {"title": MSG_TITLE}),
    (NOTE, "notes.docx", "T", {"file": "Only .md, .txt and .pdf files can be uploaded."}),
    (b"x" * (UPLOAD_MAX_BYTES + 1), "big.txt", "T", {"file": MSG_TOO_BIG}),
    (b"", "empty.md", "T", {"file": "This file is empty."}),
    ("café".encode("cp1252"), "old.txt", "T", {"file": MSG_NOT_UTF8}),
    (make_pdf(["scan"]), "scan.pdf", "T", {"file": MSG_PDF_NO_TEXT}),
    (b"", "", "", {"title": MSG_TITLE, "file": MSG_CHOOSE_FILE}),
])
def test_invalid_uploads_save_nothing(session, world, svc, data, name, title, errors):
    service, model = svc
    with pytest.raises(ValidationFailed) as info:
        service.upload(world.me, UploadedFile(name, data), {"title": title})
    assert info.value.errors == errors
    assert session.exec(select(Source)).all() == []
    assert session.exec(select(Job)).all() == [] and model.calls == []


def test_missing_file_object_is_refused(world, svc):
    with pytest.raises(ValidationFailed) as info:
        svc[0].upload(world.me, None, {"title": "T"})
    assert info.value.errors == {"file": MSG_CHOOSE_FILE}


# --- indexing failures and retry (US-4.1, BR-U2-4) --------------------------------------------


def test_embedding_failure_leaves_the_note_pending(session, world, svc):
    service, model = svc
    model.fail_embed()
    note, started = upload(service, world.me)
    saved = source(session, note.id)
    assert saved.indexing_status is IndexingStatus.pending
    assert passages_of(session, note.id) == []
    finished = job(session, started.id)
    assert finished.status is JobStatus.failed and finished.error_message == MSG_INDEX_FAILED
    assert model.count("structured") == 0


def test_retry_indexing_by_uploader_and_instructor(session, session_factory, clock, world, svc):
    service, model = svc
    model.fail_embed(times=2)
    note, _ = upload(service, world.me)
    ingestion = IngestionService(session, clock, model, inline_runner(session_factory, clock))
    retried = ingestion.retry_indexing(world.prof, note.id)  # still failing once more
    assert job(session, retried.id).status is JobStatus.failed
    assert source(session, note.id).indexing_status is IndexingStatus.pending
    retried = ingestion.retry_indexing(world.me, note.id)
    assert job(session, retried.id).status is JobStatus.succeeded
    assert source(session, note.id).indexing_status is IndexingStatus.indexed
    with pytest.raises(ValidationFailed) as info:
        ingestion.retry_indexing(world.me, note.id)
    assert info.value.errors == {"_form": MSG_NOT_PENDING}


def test_retry_rules(session, session_factory, clock, world, svc):
    service, model = svc
    model.fail_embed()
    note, _ = upload(service, world.me)
    ingestion = IngestionService(session, clock, model, inline_runner(session_factory, clock))
    with pytest.raises(PermissionDenied):
        ingestion.retry_indexing(world.classmate, note.id)
    other_course = make_course(session, world.instructor)
    outsider = context(world.instructor, other_course, CourseRole.course_instructor)
    with pytest.raises(NotFound):
        ingestion.retry_indexing(outsider, note.id)
    active = JobService(session, clock).create(world.course.id, world.student.id,
                                               JobKind.source_processing)
    saved = source(session, note.id)
    saved.processing_job_id = active.id
    session.add(saved)
    session.commit()
    with pytest.raises(ValidationFailed) as info:
        ingestion.retry_indexing(world.me, note.id)
    assert info.value.errors == {"_form": MSG_STILL_PROCESSING}


def test_startup_recovery_marks_processing_sources_pending(session, clock, world, svc):
    service, model = svc
    note, _ = upload(service, world.me)
    saved = source(session, note.id)
    saved.indexing_status = IndexingStatus.processing
    session.add(saved)
    session.commit()
    assert IngestionService(session, clock, model).recover_interrupted() == 1
    assert source(session, note.id).indexing_status is IndexingStatus.pending


# --- lecture suggestion (US-4.2, BR-U2-5) -----------------------------------------------------


def test_suggestion_is_stored_for_notes_and_professor_material(session, clock, world, svc):
    service, model = svc
    set_outline(session, clock, world.course.id, (4, 5, 6))
    ids = lecture_ids(session, world.course.id)
    model.on_structured(LectureSuggestionResult, lambda messages, system: (
        LectureSuggestionResult.model_validate({"suggestions": [
            {"lecture_number": 6, "confidence": "medium"},
            {"lecture_number": 5, "confidence": "high"},
            {"lecture_number": 4, "confidence": "low"},
            {"lecture_number": 99, "confidence": "high"}]})))
    note, started = upload(service, world.me)
    assert source(session, note.id).suggested_lecture_ids == [ids[5], ids[6]]
    assert "Suggesting a lecture..." in events(session, started.id)
    call = next(c for k, c in model.calls if k == "structured")
    assert "L5 (2026-09-05): Lecture 5 topic" in call["messages"][0].text
    assert "Text inside <source_text> blocks" in call["system"]
    material, _ = upload(service, world.prof, title="Slides")
    assert source(session, material.id).suggested_lecture_ids == [ids[5], ids[6]]


def test_suggestion_failure_means_no_suggestion(session, clock, world, svc):
    service, model = svc
    set_outline(session, clock, world.course.id)
    model.queue_structured(LectureSuggestionResult, ModelOutputError())
    note, started = upload(service, world.me)
    assert source(session, note.id).suggested_lecture_ids == []
    assert job(session, started.id).status is JobStatus.succeeded


def test_no_schedule_means_no_suggestion_call(session, world, svc):
    service, model = svc
    upload(service, world.me)
    assert model.count("structured") == 0


# --- stale-job guard (UR2) and no locks during model calls (UR1) -------------------------------


class _DuringEmbed(FakeModelClient):
    def __init__(self, action) -> None:
        super().__init__(DIM)
        self.action = action

    def embed(self, texts, task=None):
        self.action()
        return super().embed(texts)


def _newest_source_id(session_factory) -> int:
    other = session_factory()
    try:
        return other.exec(select(Source.id).order_by(Source.id.desc())).first()
    finally:
        other.close()


def test_note_deleted_while_indexing_is_not_resurrected(session, session_factory, clock,
                                                        world):
    def delete_it():
        other = session_factory()
        SourceService(other, clock).delete(world.me, _newest_source_id(session_factory))
        other.close()

    service = SourceService(session, clock, _DuringEmbed(delete_it),
                            inline_runner(session_factory, clock))
    note, started = upload(service, world.me)
    assert source(session, note.id) is None
    assert session.exec(select(Passage)).all() == []
    finished = job(session, started.id)
    assert finished.status is JobStatus.succeeded and finished.result_ref is None


def test_newer_job_wins_over_an_older_one(session, session_factory, clock, world):
    def newer_job_started():
        other = session_factory()
        saved = other.get(Source, _newest_source_id(session_factory))
        saved.processing_job_id = None  # as if a newer job had taken over
        other.add(saved)
        other.commit()
        other.close()

    service = SourceService(session, clock, _DuringEmbed(newer_job_started),
                            inline_runner(session_factory, clock))
    note, _ = upload(service, world.me)
    assert passages_of(session, note.id) == []
    assert source(session, note.id).indexing_status is IndexingStatus.processing


def test_no_write_lock_is_held_while_the_model_runs(session, session_factory, clock, world):
    """UR1: another request can save while the model is being called."""
    timings: list[float] = []

    def write_elsewhere():
        other = session_factory()
        started = time.perf_counter()
        other.add(User(email=f"w{len(timings)}@example.edu", display_name="W",
                       password_hash="x", created_at=START))
        other.commit()
        timings.append(time.perf_counter() - started)
        other.close()

    model = _DuringEmbed(write_elsewhere)
    service = SourceService(session, clock, model, inline_runner(session_factory, clock))
    upload(service, world.me)
    assert timings and max(timings) < 1.0


# --- tags (US-4.2) and name display (US-4.3) ----------------------------------------------------


def test_tags_by_the_uploader(session, clock, world, svc):
    service, _ = svc
    set_outline(session, clock, world.course.id)
    ids = lecture_ids(session, world.course.id)
    note, _ = upload(service, world.me)
    service.set_lecture_tags(world.me, note.id, [ids[1], ids[2], ids[2]])
    assert tags_of(session, note.id) == {ids[1], ids[2]}
    service.set_lecture_tags(world.me, note.id, [ids[3]])
    assert tags_of(session, note.id) == {ids[3]}
    service.set_lecture_tags(world.me, note.id, [])
    assert tags_of(session, note.id) == set()


def test_tag_rules(session, clock, world, svc):
    service, _ = svc
    set_outline(session, clock, world.course.id)
    note, _ = upload(service, world.me)
    other = make_course(session, world.instructor)
    set_outline(session, clock, other.id)
    foreign = lecture_ids(session, other.id)[1]
    with pytest.raises(ValidationFailed) as info:
        service.set_lecture_tags(world.me, note.id, [foreign])
    assert info.value.errors == {"lectures": MSG_LECTURES}
    with pytest.raises(PermissionDenied):
        service.set_lecture_tags(world.classmate, note.id, [])
    with pytest.raises(PermissionDenied):
        service.set_lecture_tags(world.prof, note.id, [])  # FD Q5: A, uploader only


def test_name_display_change(session, world, svc):
    service, _ = svc
    note, _ = upload(service, world.me)
    assert service.get_source(world.classmate, note.id).source.author_label == ANONYMOUS
    service.set_anonymity(world.me, note.id, False)
    assert service.get_source(world.classmate, note.id).source.author_label == "Priya Raman"
    with pytest.raises(PermissionDenied):
        service.set_anonymity(world.classmate, note.id, True)
    material, _ = upload(service, world.prof, title="Slides")
    with pytest.raises(PermissionDenied):
        service.set_anonymity(world.prof, material.id, True)


# --- replace (US-4.6) --------------------------------------------------------------------------


def test_replace_keeps_id_title_tags_and_swaps_content(session, clock, world, svc):
    service, model = svc
    set_outline(session, clock, world.course.id)
    ids = lecture_ids(session, world.course.id)
    note, _ = upload(service, world.me)
    service.set_lecture_tags(world.me, note.id, [ids[2]])
    old_passages = {p.id for p in passages_of(session, note.id)}
    clock.advance(timedelta(hours=2))
    structured_before = model.count("structured")
    replaced = service.replace_file(world.me, note.id, UploadedFile("v2.pdf", SLIDES))
    assert job(session, replaced.id).status is JobStatus.succeeded
    saved = source(session, note.id)
    assert saved.title == "Lecture 5" and saved.file_type is FileType.pdf
    assert "binary tree" in saved.text and saved.original_filename == "v2.pdf"
    assert saved.updated_at == clock.now() and saved.created_at == START
    assert saved.content_hash == content_hash(saved.text)
    assert tags_of(session, note.id) == {ids[2]}
    assert {p.id for p in passages_of(session, note.id)}.isdisjoint(old_passages)
    assert model.count("structured") == structured_before  # no new suggestion (FD Q6: A)


def test_failed_replacements_keep_the_old_version(session, clock, world, svc):
    service, model = svc
    note, _ = upload(service, world.me)
    before = source(session, note.id)
    old = (before.text, before.updated_at, [p.id for p in passages_of(session, note.id)])
    with pytest.raises(ValidationFailed):
        service.replace_file(world.me, note.id, UploadedFile("scan.pdf", make_pdf(["x"])))
    clock.advance(timedelta(hours=1))
    model.fail_embed()
    failed = service.replace_file(world.me, note.id, UploadedFile("v2.md", b"New text"))
    finished = job(session, failed.id)
    assert finished.status is JobStatus.failed and finished.error_message == MSG_REPLACE_FAILED
    after = source(session, note.id)
    assert (after.text, after.updated_at, [p.id for p in passages_of(session, note.id)]) == old
    assert after.indexing_status is IndexingStatus.indexed


def test_replace_rules(session, clock, world, svc):
    service, _ = svc
    note, _ = upload(service, world.me)
    with pytest.raises(PermissionDenied):
        service.replace_file(world.classmate, note.id, UploadedFile("a.md", b"x"))
    active = JobService(session, clock).create(world.course.id, world.student.id,
                                               JobKind.source_processing)
    saved = source(session, note.id)
    saved.processing_job_id = active.id
    session.add(saved)
    session.commit()
    with pytest.raises(ValidationFailed) as info:
        service.replace_file(world.me, note.id, UploadedFile("a.md", b"x"))
    assert info.value.errors == {"file": MSG_STILL_PROCESSING}


# --- delete (US-4.5) -------------------------------------------------------------------------


def test_delete_removes_the_note_its_tags_and_passages(session, clock, world, svc):
    service, _ = svc
    set_outline(session, clock, world.course.id)
    note, _ = upload(service, world.me)
    service.set_lecture_tags(world.me, note.id, list(lecture_ids(session, world.course.id)
                                                     .values()))
    keep, _ = upload(service, world.classmate, title="Other")
    with pytest.raises(PermissionDenied):
        service.delete(world.prof, note.id)
    with pytest.raises(PermissionDenied):
        service.delete(world.classmate, note.id)
    service.delete(world.me, note.id)
    assert source(session, note.id) is None
    assert session.exec(select(SourceLectureTag).where(
        SourceLectureTag.source_id == note.id)).all() == []
    assert passages_of(session, note.id) == [] and passages_of(session, keep.id)
    with pytest.raises(NotFound):
        service.delete(world.me, note.id)


# --- duplicates (A4, BR-U2-9) -------------------------------------------------------------------


def _website_source(session, course_id, text):
    site = Source(course_id=course_id, kind=SourceKind.website, title="lec05.pdf",
                  file_type=FileType.pdf, origin_url="https://x.edu/lec05.pdf", text=text,
                  content_hash=content_hash(text), indexing_status=IndexingStatus.indexed,
                  created_at=START, updated_at=START)
    session.add(site)
    session.commit()
    return site.id


def test_instructor_upload_replaces_the_same_website_document(session, world, svc):
    service, _ = svc
    text = parse_file("s.pdf", SLIDES).text
    site_id = _website_source(session, world.course.id, text.upper())
    upload(service, world.me, SLIDES, "s.pdf")  # students never dedupe
    assert source(session, site_id) is not None
    upload(service, world.prof, SLIDES, "s.pdf", "Slides")
    assert source(session, site_id) is None


def test_instructor_replace_also_dedupes(session, world, svc):
    service, _ = svc
    material, _ = upload(service, world.prof, title="Slides")
    site_id = _website_source(session, world.course.id, parse_file("s.pdf", SLIDES).text)
    service.replace_file(world.prof, material.id, UploadedFile("s.pdf", SLIDES))
    assert source(session, site_id) is None


# --- reads (US-4.4, US-3.5) ---------------------------------------------------------------------


def test_lists_filters_and_counts(session, clock, world, svc):
    service, _ = svc
    set_outline(session, clock, world.course.id)
    ids = lecture_ids(session, world.course.id)
    first, _ = upload(service, world.me, title="First")
    clock.advance(timedelta(minutes=1))
    material, _ = upload(service, world.prof, title="Slides")
    clock.advance(timedelta(minutes=1))
    untagged, _ = upload(service, world.classmate, title="Loose", display="named")
    _website_source(session, world.course.id, "Website text about nodes")
    service.set_lecture_tags(world.me, first.id, [ids[1]])
    service.set_lecture_tags(world.prof, material.id, [ids[1], ids[2]])
    titles = lambda items: [s.title for s in items]  # noqa: E731
    assert titles(service.list_sources(world.me)) == ["Loose", "Slides", "First"]
    assert titles(service.list_sources(world.me, SourceFilters(instructor_only=True))) == [
        "Slides"]
    assert titles(service.list_sources(world.me, SourceFilters(untagged=True))) == ["Loose"]
    assert titles(service.list_sources(world.me, SourceFilters(lecture_id=ids[1]))) == [
        "Slides", "First"]
    lecture_material, lecture_notes = service.list_for_lecture(world.me, ids[1])
    assert titles(lecture_material) == ["Slides"] and titles(lecture_notes) == ["First"]
    assert titles(service.list_website_sources(world.me)) == ["lec05.pdf"]
    counts = service.list_lecture_counts(world.course.id)
    assert (counts[ids[1]].notes, counts[ids[1]].instructor_material) == (1, 1)
    assert (counts[ids[2]].notes, counts[ids[2]].instructor_material) == (0, 1)
    assert ids[3] not in counts
    page = service.course_page_sources(world.me)
    assert titles(page.untagged) == ["Loose"] and page.retag_count == 0


def test_detail_hides_anonymous_names_from_classmates(session, world, svc):
    service, _ = svc
    note, _ = upload(service, world.me)
    assert service.get_source(world.classmate, note.id).source.author_label == ANONYMOUS
    assert "Priya Raman" in service.get_source(world.prof, note.id).source.author_label
    mine = service.get_source(world.me, note.id)
    assert mine.can_delete and mine.source.is_mine


def test_p_5_6_counts_match_brute_force():
    """P-5.6 (oracle): per-lecture counts equal a brute-force count; website never counts."""

    @given(st.lists(st.tuples(st.sampled_from(list(SourceKind)),
                              st.sets(st.integers(1, 4), max_size=4)), max_size=8))
    @settings(max_examples=25, deadline=None)
    def check(sources):
        with scratch_database() as (_engine, session):
            world = make_world(session)
            clock = FixedClock()
            set_outline(session, clock, world.course.id, (1, 2, 3, 4))
            ids = lecture_ids(session, world.course.id)
            expected: dict[int, list[int]] = {}
            for kind, numbers in sources:
                row = Source(course_id=world.course.id, kind=kind,
                             uploader_id=None if kind is SourceKind.website
                             else world.student.id, title="t", file_type=FileType.md, text="t",
                             content_hash="h", created_at=START, updated_at=START)
                session.add(row)
                session.flush()
                for n in numbers:
                    session.add(SourceLectureTag(source_id=row.id, lecture_id=ids[n],
                                                 created_at=START))
                    if kind is not SourceKind.website:
                        bucket = expected.setdefault(ids[n], [0, 0])
                        bucket[kind is SourceKind.professor_material] += 1
            session.commit()
            counts = SourceService(session, clock).list_lecture_counts(world.course.id)
            assert {k: [v.notes, v.instructor_material] for k, v in counts.items()} == expected

    check()


# --- Refresh retag hook (US-3.3, BR-U2-6.3) ---------------------------------------------------


def test_refresh_retags_only_notes_that_lost_every_lecture(session, clock, world, svc):
    service, _ = svc
    set_outline(session, clock, world.course.id, (1, 2, 3))
    ids = lecture_ids(session, world.course.id)
    lost_all, _ = upload(service, world.me, title="Only lecture 3")
    kept_one, _ = upload(service, world.me, title="Lectures 2 and 3")
    service.set_lecture_tags(world.me, lost_all.id, [ids[3]])
    service.set_lecture_tags(world.me, kept_one.id, [ids[2], ids[3]])
    outline = ExtractedOutline(lectures=[ExtractedLecture(number=n, title=f"L{n}")
                                         for n in (1, 2)], exams=[])
    CourseStructureService(session, clock).replace_structure(
        world.course.id, outline, before_remove=service.retag_hook(world.course.id))
    assert tags_of(session, lost_all.id) == set() and tags_of(session, kept_one.id) == {ids[2]}
    assert source(session, lost_all.id).retag_needed is True
    assert source(session, kept_one.id).retag_needed is False
    assert service.count_retag_needed(world.me) == 1
    assert service.count_retag_needed(world.classmate) == 0
    assert service.get_source(world.prof, lost_all.id).source.retag_needed is False
    service.set_lecture_tags(world.me, lost_all.id, [])
    assert source(session, lost_all.id).retag_needed is False


# --- timing (U2-PERF-2) --------------------------------------------------------------------------


@pytest.mark.timed
def test_upload_parsing_time():
    """The request parses before saving: .txt under 1 s, a 300-page PDF under 5 s."""
    text = ("Body text about nodes and references. " * 20 + "\n\n").encode() * 300
    big_pdf = make_pdf(["Slide text about linked data structures. " * 5] * 300)
    assert fastest(lambda: parse_file("n.txt", text), runs=2) < limit(1.0)
    assert fastest(lambda: parse_file("s.pdf", big_pdf), runs=2) < limit(5.0)


# --- stateful lifecycle (P-6.13) -----------------------------------------------------------------


class SourceLifecycle(RuleBasedStateMachine):
    """P-6.13 (invariant, stateful): uploads, failures, retries, replaces, tags, deletes and
    restarts, compared with a simple model of what must be stored."""

    def __init__(self) -> None:
        super().__init__()
        self._db = scratch_database()
        self.engine, self.session = self._db.__enter__()
        self.clock = FixedClock()
        factory = make_session_factory(self.engine)
        self.model = FakeModelClient(DIM)
        self.world = make_world(self.session)
        self.service = SourceService(self.session, self.clock, self.model,
                                     inline_runner(factory, self.clock))
        self.ingestion = IngestionService(self.session, self.clock, self.model,
                                          inline_runner(factory, self.clock))
        self.expected: dict[int, dict] = {}  # id -> {"status", "text", "updated_at"}
        self.counter = 0

    def teardown(self) -> None:
        self._db.__exit__(None, None, None)

    def _ctx(self) -> CourseContext:
        return self.world.me

    @rule(fail=st.booleans())
    def upload(self, fail):
        self.counter += 1
        if fail:
            self.model.fail_embed()
        note, _ = upload(self.service, self._ctx(), f"note {self.counter} nodes".encode())
        self.model.recover()
        saved = source(self.session, note.id)
        self.expected[note.id] = {"status": "pending" if fail else "indexed",
                                  "text": saved.text, "updated_at": saved.updated_at}

    @rule(data=st.data(), fail=st.booleans())
    def retry(self, data, fail):
        pending = [i for i, e in self.expected.items() if e["status"] == "pending"]
        if not pending:
            return
        source_id = data.draw(st.sampled_from(pending))
        if fail:
            self.model.fail_embed()
        self.ingestion.retry_indexing(self._ctx(), source_id)
        self.model.recover()
        self.expected[source_id]["status"] = "pending" if fail else "indexed"

    @rule(data=st.data(), outcome=st.sampled_from(["ok", "invalid", "embed_fails"]))
    def replace(self, data, outcome):
        if not self.expected:
            return
        source_id = data.draw(st.sampled_from(sorted(self.expected)))
        self.clock.advance(timedelta(minutes=1))
        self.counter += 1
        new = f"replacement {self.counter} text".encode()
        if outcome == "invalid":
            with pytest.raises(ValidationFailed):
                self.service.replace_file(self._ctx(), source_id, UploadedFile("x.docx", new))
            return
        if outcome == "embed_fails":
            self.model.fail_embed()
        self.service.replace_file(self._ctx(), source_id, UploadedFile("v.md", new))
        self.model.recover()
        if outcome == "ok":
            self.expected[source_id] = {"status": "indexed", "text": new.decode(),
                                        "updated_at": self.clock.now()}

    @rule(data=st.data())
    def delete(self, data):
        if not self.expected:
            return
        source_id = data.draw(st.sampled_from(sorted(self.expected)))
        self.service.delete(self._ctx(), source_id)
        del self.expected[source_id]

    @rule()
    def restart(self):
        self.ingestion.recover_interrupted()

    @invariant()
    def stored_state_matches(self):
        self.session.expire_all()
        rows = {s.id: s for s in self.session.exec(select(Source)).all()}
        assert set(rows) == set(self.expected)
        for source_id, row in rows.items():
            want = self.expected[source_id]
            has_passages = bool(passages_of(self.session, source_id))
            assert row.indexing_status.value == want["status"]
            assert (row.indexing_status is IndexingStatus.indexed) == has_passages
            assert row.text == want["text"] and row.updated_at == want["updated_at"]
            if row.processing_job_id is not None:
                assert self.session.get(Job, row.processing_job_id).status.is_final
        orphans = self.session.exec(select(Passage).where(
            Passage.source_id.not_in(list(rows) or [0]))).all()  # type: ignore[union-attr]
        assert orphans == []


SourceLifecycle.TestCase.settings = settings(max_examples=15, stateful_step_count=12,
                                             deadline=None,
                                             suppress_health_check=[HealthCheck.too_slow])
test_p_6_13_source_lifecycle = SourceLifecycle.TestCase


def test_other_course_members_cannot_see_notes(session, world, svc):
    service, _ = svc
    note, _ = upload(service, world.me)
    outsider = make_user(session)
    other_course = make_course(session, outsider)  # the creator is its course instructor
    with pytest.raises(NotFound):
        service.get_source(context(outsider, other_course, CourseRole.course_instructor),
                           note.id)
