"""Site import end to end with a fake internet and FakeModelClient (US-3.1 to US-3.4, US-2.1).

Synthetic sites only: a CS 2110-like numbered schedule and a CS 3780-like topic list.
"""

from datetime import timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlmodel import select

from app.courses.enums import OutlineStatus
from app.courses.models import Course, Lecture
from app.errors import JobAlreadyActive, PermissionDenied, ValidationFailed
from app.ingestion.site.outline import RawOutline
from app.ingestion.site.service import (
    MSG_EXTRACTION,
    MSG_NOT_PAGE,
    MSG_ROBOTS,
    MSG_UNREACHABLE,
    MSG_UNSAFE,
    ImportResult,
    SiteImportService,
    SkippedItem,
    skipped_summary,
    start_import_after_create,
)
from app.jobs.enums import JobStatus
from app.jobs.models import JobEvent
from app.llm.fake import FakeModelClient
from app.llm.types import ModelUnavailableError
from app.sources.enums import IndexingStatus, SourceKind
from app.sources.models import Source
from app.sources.rules import content_hash
from tests.ingestion.site.fakes import (
    BASE,
    HOST,
    FakeInternet,
    Reply,
    cs2110_like_site,
    html,
    pdf,
    topic_list_site,
)
from tests.u2_helpers import (
    DIM,
    inline_runner,
    job,
    lecture_ids,
    make_world,
    services,
    tags_of,
    upload,
)


def numbered_outline(numbers, exams=()):
    entries = [{"kind": "lecture", "number": n, "date": f"2026-09-{n:02d}",
                "title": f"Topic {n}", "topics": ["nodes"]} for n in numbers]
    entries += [{"kind": "exam", "title": name, "exam_first_lecture": first,
                 "exam_last_lecture": last} for name, first, last in exams]
    return RawOutline.model_validate({"entries": entries})


@pytest.fixture
def internet():
    return FakeInternet()


@pytest.fixture
def model():
    return FakeModelClient(DIM)


@pytest.fixture
def world(session):
    return make_world(session, website_url=BASE)


def importer(session, session_factory, clock, model, internet, **kwargs):
    return SiteImportService(session, clock, model, inline_runner(session_factory, clock),
                             internet.factory(), **kwargs)


def run_import(session, session_factory, clock, model, internet, ctx):
    started = importer(session, session_factory, clock, model, internet).start_import(ctx)
    return job(session, started.id)


def events(session, job_id):
    return [e.message for e in session.exec(select(JobEvent).where(JobEvent.job_id == job_id)
                                            .order_by(JobEvent.id)).all()]


def website_sources(session, course_id):
    session.expire_all()
    return list(session.exec(select(Source).where(Source.course_id == course_id,
                                                  Source.kind == SourceKind.website)
                             .order_by(Source.id)).all())


def course(session, course_id):
    session.expire_all()
    return session.get(Course, course_id)


# --- first import (US-3.1, US-3.2) ---------------------------------------------------------


def test_numbered_site_builds_outline_and_website_sources(session, session_factory, clock,
                                                          model, internet, world):
    cs2110_like_site(internet, lectures=4)
    model.queue_structured(RawOutline, numbered_outline((1, 2, 3, 4),
                                                        [("Prelim 1", 1, 3), ("Final", None,
                                                                              None)]))
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert finished.status is JobStatus.succeeded, finished.error_message
    assert finished.result_ref == f"course:{world.course.id}"
    assert course(session, world.course.id).outline_status is OutlineStatus.imported
    numbers = sorted(lecture_ids(session, world.course.id))
    assert numbers == [1, 2, 3, 4]
    sites = website_sources(session, world.course.id)
    titles = sorted(s.title for s in sites)
    # entry page, staff page, 4 lecture pages, 4 slide PDFs; nothing from the other host
    assert len(sites) == 10 and "lec01.pdf" in titles and "Staff" in titles
    assert all(s.indexing_status is IndexingStatus.indexed for s in sites)
    assert all(HOST in s.origin_url for s in sites)
    assert not any("cis.example.edu" in url for url in internet.requested())
    log = events(session, finished.id)
    assert log[:2] == ["Checking robots.txt...", "Fetching course page..."]
    assert "Extracting the lecture outline..." in log
    assert any(m.startswith("Imported 4 lectures, 2 exams and 10 website") for m in log)
    from app.courses.models import Exam

    exams = {e.name: e for e in session.exec(select(Exam)).all()}
    assert (exams["Prelim 1"].first_lecture, exams["Prelim 1"].last_lecture) == (1, 3)
    assert exams["Final"].range_status.value == "not_listed"  # FD Q24: A


def test_model_sees_entry_page_as_quoted_content(session, session_factory, clock, model,
                                                 internet, world):
    cs2110_like_site(internet, lectures=2)
    model.queue_structured(RawOutline, numbered_outline((1, 2)))
    run_import(session, session_factory, clock, model, internet, world.prof)
    call = next(c for k, c in model.calls if k == "structured")
    text = call["messages"][0].text
    assert "<source_text" in text and "Lecture 1: Topic 1" in text
    assert "Never guess or infer" in call["system"]


def test_topic_list_site_is_no_schedule(session, session_factory, clock, model, internet,
                                        world):
    topic_list_site(internet)
    model.queue_structured(RawOutline, {"entries": [
        {"kind": "lecture", "title": "Linear regression"}, {"kind": "lecture",
                                                            "title": "Kernels"}]})
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert finished.status is JobStatus.succeeded
    assert course(session, world.course.id).outline_status is OutlineStatus.no_schedule
    assert len(website_sources(session, world.course.id)) == 1  # still searchable (FR-3.7)
    assert any(m.startswith("No lecture schedule was found") for m in
               events(session, finished.id))


# --- failures that change nothing (BR-U2-11.14) ---------------------------------------------


def _existing_outline(session, clock, world, internet, model, session_factory):
    cs2110_like_site(internet, lectures=3)
    model.queue_structured(RawOutline, numbered_outline((1, 2, 3)))
    run_import(session, session_factory, clock, model, internet, world.prof)
    return sorted(lecture_ids(session, world.course.id)), len(website_sources(
        session, world.course.id))


@pytest.mark.parametrize("break_site,message", [
    (lambda i: i.add(BASE, Reply(status=503)), MSG_UNREACHABLE),
    (lambda i: i.add(BASE, Reply(content_type="application/pdf", body=b"%PDF-1")), MSG_NOT_PAGE),
    (lambda i: i.resolver.set(HOST, [__import__("ipaddress").ip_address("10.0.0.1")]),
     MSG_UNSAFE),
    (lambda i: i.add(f"https://{HOST}/robots.txt", Reply(content_type="text/plain",
                                                         body=b"User-agent: *\nDisallow: /")),
     MSG_ROBOTS),
])
def test_entry_page_failures_keep_the_previous_outline(session, session_factory, clock, model,
                                                       internet, world, break_site, message):
    before = _existing_outline(session, clock, world, internet, model, session_factory)
    break_site(internet)
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert finished.status is JobStatus.failed and finished.error_message == message
    after = (sorted(lecture_ids(session, world.course.id)),
             len(website_sources(session, world.course.id)))
    assert after == before


def test_extraction_failure_keeps_the_previous_outline(session, session_factory, clock, model,
                                                       internet, world):
    before = _existing_outline(session, clock, world, internet, model, session_factory)
    model.queue_structured(RawOutline, ModelUnavailableError())
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert finished.error_message == MSG_EXTRACTION
    assert (sorted(lecture_ids(session, world.course.id)),
            len(website_sources(session, world.course.id))) == before


# --- partial failures are skipped and counted (BR-U2-11.15) ---------------------------------


def test_broken_links_are_skipped_and_reported(session, session_factory, clock, model,
                                               internet, world):
    cs2110_like_site(internet, lectures=3)
    internet.add(BASE + "slides/lec02.pdf", Reply(content_type="application/pdf",
                                                  body=b"%PDF-" + b"0" * (5 * 1024 * 1024)))
    internet.add(BASE + "slides/lec03.pdf", pdf("scan"))
    internet.add(BASE + "staff.html", Reply(status=404))
    model.queue_structured(RawOutline, numbered_outline((1, 2, 3)))
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert finished.status is JobStatus.succeeded
    log = events(session, finished.id)
    assert "Skipped 1 of 3 PDFs (too large)" in log
    assert "Skipped 1 of 3 PDFs (no readable text)" in log
    assert "Skipped 1 of 4 pages (unreachable)" in log


def test_link_to_a_private_address_is_skipped_and_logged(session, session_factory, clock,
                                                         model, internet, world):
    """US-3.1: a same-site link that leads to a private, loopback or link-local address is
    skipped and logged, and the import continues (BR-U2-11.1, 11.15; U2-SEC-2)."""
    cs2110_like_site(internet, lectures=2)
    internet.add(BASE, html('<table><tr><td>1</td><td><a href="lectures/01.html">L1</a></td>'
                            '</tr><tr><td>2</td><td><a href="lectures/02.html">L2</a></td></tr>'
                            '</table><a href="lectures/admin.html">Lecture admin</a>'))
    internet.add(BASE + "lectures/admin.html",
                 Reply(status=302, headers={"location": "http://127.0.0.1/admin"}))
    model.queue_structured(RawOutline, numbered_outline((1, 2)))
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert finished.status is JobStatus.succeeded
    assert "Skipped 1 of 3 pages (not a public address)" in events(session, finished.id)
    assert not any("127.0.0.1" in sent.url for sent in internet.sent)
    assert sorted(lecture_ids(session, world.course.id)) == [1, 2]
    assert all("admin" not in (s.origin_url or "") for s in website_sources(session,
                                                                           world.course.id))


def test_robots_disallowed_pdfs_are_skipped(session, session_factory, clock, model, internet,
                                            world):
    cs2110_like_site(internet, lectures=2)
    internet.add(f"https://{HOST}/robots.txt", Reply(
        content_type="text/plain", body=b"User-agent: *\nDisallow: /courses/cs2110/2026fa/slides/"))
    model.queue_structured(RawOutline, numbered_outline((1, 2)))
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert "Skipped 2 of 2 PDFs (blocked by robots.txt)" in events(session, finished.id)
    assert not any("slides/" in url for url in internet.requested())


def test_caps_and_time_limit(session, session_factory, clock, model, internet, world):
    links = "".join(f'<a href="p{n}.html">Page {n}</a>' for n in range(25))
    internet.add(BASE, html(links))
    for n in range(25):
        internet.add(BASE + f"p{n}.html", html(f"<p>page {n} text</p>"))
    model.queue_structured(RawOutline, numbered_outline((1, 2)))
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert "Skipped 6 of 25 pages (over the import limit)" in events(session, finished.id)
    fetched_pages = [u for u in internet.requested() if u.endswith(".html")]
    assert len(fetched_pages) == 19

    ticks = iter(range(0, 100_000, 100))  # each clock read is 100 s later
    later = SiteImportService(session, clock, model, inline_runner(session_factory, clock),
                              internet.factory(), monotonic=lambda: next(ticks))
    model.queue_structured(RawOutline, numbered_outline((1, 2)))
    finished = job(session, later.start_import(world.prof).id)
    assert finished.status is JobStatus.succeeded
    assert any("(import time limit reached)" in m for m in events(session, finished.id))


def test_website_indexing_failure_leaves_sources_pending(session, session_factory, clock,
                                                         model, internet, world):
    cs2110_like_site(internet, lectures=2)
    model.queue_structured(RawOutline, numbered_outline((1, 2)))
    model.fail_embed()
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert finished.status is JobStatus.succeeded
    sites = website_sources(session, world.course.id)
    assert sites and all(s.indexing_status is IndexingStatus.pending for s in sites)
    assert f"{len(sites)} website sources are waiting for indexing." in events(session,
                                                                                finished.id)


# --- duplicates of instructor material (A4, P-4.9) -------------------------------------------


def test_website_pdf_matching_instructor_material_is_not_stored(session, session_factory,
                                                                clock, model, internet, world):
    cs2110_like_site(internet, lectures=2)
    service, _ = services(session, session_factory, clock, model)
    from tests.ingestion.site.fakes import pdf as make_reply

    slide = make_reply("Lecture 1 slides\n" + "Topic 1 explained with nodes. " * 12).body
    upload(service, world.prof, slide, "lec01.pdf", "Lecture 1 slides")
    model.queue_structured(RawOutline, numbered_outline((1, 2)))
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    titles = [s.title for s in website_sources(session, world.course.id)]
    assert "lec01.pdf" not in titles and "lec02.pdf" in titles
    assert any("already uploaded as instructor material" in m
               for m in events(session, finished.id))


@settings(max_examples=30, deadline=None)
@given(st.lists(st.sampled_from(["a b", "A  B", "c", "d e f"]), max_size=6),
       st.sets(st.sampled_from(["a b", "c", "x"]), max_size=3))
def test_p_4_9_duplicate_rule_oracle(texts, professor_texts):
    """P-4.9 (oracle): a website document is skipped as a duplicate exactly when its content
    hash is among the course's professor-material hashes."""
    from app.ingestion.parsing import ParsedFile
    from app.ingestion.site.service import _Document

    hashes = {content_hash(t) for t in professor_texts}
    documents = [_Document(url=f"https://x.edu/{i}", title="t",
                           parsed=ParsedFile(text=t, file_type="html"), link_text=None)
                 for i, t in enumerate(texts)]
    result = ImportResult()
    kept = SiteImportService(None, None, None)._drop_duplicates(documents, hashes, result)  # type: ignore[arg-type]
    skipped = {item.url for item in result.skipped}
    for document in documents:
        if content_hash(document.parsed.text) in hashes:
            assert document.url in skipped and document not in kept
    assert all(content_hash(d.parsed.text) not in hashes for d in kept)


# --- Refresh (US-3.3) --------------------------------------------------------------------------


def test_refresh_keeps_matching_tags_and_flags_lost_ones(session, session_factory, clock,
                                                         model, internet, world):
    cs2110_like_site(internet, lectures=3)
    model.queue_structured(RawOutline, numbered_outline((1, 2, 3)))
    run_import(session, session_factory, clock, model, internet, world.prof)
    ids = lecture_ids(session, world.course.id)
    service, _ = services(session, session_factory, clock, model)
    kept, _ = upload(service, world.me, title="Lecture 1 notes")
    lost, _ = upload(service, world.me, title="Lecture 3 notes")
    service.set_lecture_tags(world.me, kept.id, [ids[1]])
    service.set_lecture_tags(world.me, lost.id, [ids[3]])
    old_sites = {s.id for s in website_sources(session, world.course.id)}
    clock.advance(timedelta(days=7))
    model.queue_structured(RawOutline, numbered_outline((1, 2)))
    finished = run_import(session, session_factory, clock, model, internet, world.prof)
    assert finished.status is JobStatus.succeeded
    new_ids = lecture_ids(session, world.course.id)
    assert new_ids == {1: ids[1], 2: ids[2]}  # matched by number, IDs kept
    assert tags_of(session, kept.id) == {ids[1]} and tags_of(session, lost.id) == set()
    session.expire_all()
    assert session.get(Source, lost.id).retag_needed and not session.get(Source,
                                                                         kept.id).retag_needed
    new_sites = {s.id for s in website_sources(session, world.course.id)}
    assert new_sites and new_sites.isdisjoint(old_sites)  # L-2: website sources replaced


def test_only_course_instructors_start_imports_and_one_at_a_time(session, session_factory,
                                                                 clock, model, internet, world):
    service = importer(session, session_factory, clock, model, internet)
    with pytest.raises(PermissionDenied):
        service.start_import(world.me)
    from app.jobs.enums import JobKind
    from app.jobs.services import JobService

    active = JobService(session, clock).create(world.course.id, world.instructor.id,
                                               JobKind.site_import)
    with pytest.raises(JobAlreadyActive) as info:
        service.start_import(world.prof)
    assert info.value.job_id == active.id
    world.course.website_url = None
    with pytest.raises(ValidationFailed):
        service.start_import(world.prof)


# --- automatic import at course creation (US-2.1, BR-U2-12) ----------------------------------


def test_course_created_hook(session, session_factory, clock, model, internet, world):
    cs2110_like_site(internet, lectures=2)
    model.queue_structured(RawOutline, numbered_outline((1, 2)))
    hook = start_import_after_create(session_factory, clock, lambda: model,
                                     inline_runner(session_factory, clock), internet.factory())
    hook(world.course, world.instructor)
    assert course(session, world.course.id).outline_status is OutlineStatus.imported
    world.course.website_url = None
    hook(world.course, world.instructor)  # no URL: nothing happens
    assert len(internet.sent) > 0


def test_course_created_hook_never_raises(session, session_factory, clock, world, caplog):
    def broken_factory():
        raise RuntimeError("boom")

    hook = start_import_after_create(session_factory, clock, lambda: FakeModelClient(DIM),
                                     inline_runner(session_factory, clock), broken_factory)
    hook(world.course, world.instructor)  # fails inside the job; the job records the failure
    hook = start_import_after_create(session_factory, clock, lambda: FakeModelClient(DIM),
                                     None, broken_factory)  # type: ignore[arg-type]
    with caplog.at_level("ERROR"):
        hook(world.course, world.instructor)  # cannot start: logged, never raised (BR-U2-12.3)
    assert "Could not start the site import" in caplog.text


def test_skipped_summary_wording():
    result = ImportResult(pages_found=4, pdfs_found=15, skipped=[
        SkippedItem("a", "too_large", True), SkippedItem("b", "too_large", True),
        SkippedItem("c", "timeout", False)])
    assert skipped_summary(result) == ["Skipped 1 of 4 pages (timed out)",
                                       "Skipped 2 of 15 PDFs (too large)"]


def test_lectures_table_untouched_by_failed_store(session, session_factory, clock, model,
                                                  internet, world, monkeypatch):
    """A store failure rolls back outline and website sources together (BR-U2-11.16)."""
    from app.courses.structure import CourseStructureService

    cs2110_like_site(internet, lectures=2)
    model.queue_structured(RawOutline, numbered_outline((1, 2)))

    def boom(self, *args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(CourseStructureService, "replace_structure", boom)
    service = importer(session, session_factory, clock, model, internet)
    finished = job(session, service.start_import(world.prof).id)
    assert finished.status is JobStatus.failed
    assert website_sources(session, world.course.id) == []
    assert session.exec(select(Lecture)).all() == []
