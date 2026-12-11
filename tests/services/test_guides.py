"""GuideService: start, generate, view, regenerate, compare and delete (BR-U4-5 to BR-U4-10;
US-7.1 to US-7.5, US-8.1, US-8.2, US-4.5)."""

import logging

import pytest
from sqlmodel import select

from app.agent.context import ACTING_USER_ID
from app.conflicts.service import ConflictService
from app.courses.structure import CourseStructureService
from app.errors import NotFound, PermissionDenied, UserFacingError, ValidationFailed
from app.guides import assembly
from app.guides.models import Guide, GuideCitation, GuideVersion
from app.guides.scopes import GuideScopeChoice
from app.guides.service import MSG_EXAM_REMOVED, MSG_FAILED, GuideService
from app.guides.views import REMOVED_NOTE
from app.jobs.enums import JobKind, JobStatus
from app.jobs.models import Job, JobEvent
from app.jobs.services import JobService
from app.llm.types import ModelUnavailableError
from app.sources.service import SourceService
from tests.u2_helpers import inline_runner, job, make_world
from tests.u3_helpers import add_source, first_passage
from tests.u4_helpers import (
    SECRET_NAME,
    call,
    fake,
    pids,
    script_success,
    seed_course,
    set_schedule,
    text,
    tools,
)


@pytest.fixture
def seed(session, clock):
    return seed_course(session, clock)


@pytest.fixture
def model():
    return fake()


@pytest.fixture
def guides(session, session_factory, clock, model):
    return GuideService(session, clock, model, inline_runner(session_factory, clock))


def exam_choice(seed):
    return GuideScopeChoice.exam(seed.exam_id)


def saved(session, guide_id=None) -> list[GuideVersion]:
    session.expire_all()
    query = select(GuideVersion).order_by(GuideVersion.id)
    if guide_id is not None:
        query = query.where(GuideVersion.guide_id == guide_id)
    return list(session.exec(query).all())


# --- Starting (US-7.1, US-7.4) -----------------------------------------------------------------

def test_exam_guide_is_generated_and_saved(session, seed, model, guides):
    script_success(model, session, seed)
    start = guides.start_generation(seed.world.me, exam_choice(seed))
    assert not start.already_running and start.empty_scope is None
    finished = job(session, start.job_id)
    assert finished.status is JobStatus.succeeded
    [version] = saved(session)
    assert finished.result_ref == f"guide_version:{version.id}"
    assert version.number == 1 and version.scope_label == "Prelim 1 (Lectures 1-3)"
    assert (version.dropped_sections, version.uncited_items) == (1, 1)
    assert version.model_turns == 4 and version.tool_calls == 3
    guide = session.get(Guide, start.guide_id)
    assert guide.active_job_id is None and guide.exam_name == "Prelim 1"
    assert guide.last_version_number == 1

    doc = version.content
    assert [s["heading_path"] for s in doc["sections"]] == [["Lecture 1: Intro"],
                                                           ["Lecture 2: Regression"]]
    # The unplaced conflict goes to the end of its lecture's section (BR-U4-5.5).
    last = doc["sections"][0]["blocks"][-1]
    assert last["kind"] == "disagreement" and last["disagreement"]["topic"] == "Tree height"
    assert [g["number"] for g in doc["coverage"]["gaps"]] == [2, 3]
    assert doc["notes"] == [assembly.note_dropped(1), assembly.NOTE_UNCITED]

    rows = session.exec(select(GuideCitation).order_by(GuideCitation.section_index,
                                                       GuideCitation.number)).all()
    assert [(r.section_index, r.number, r.source_id) for r in rows] == [
        (0, 1, seed.a), (0, 2, seed.material), (1, 1, seed.anon)]


def test_progress_events_are_recorded(session, seed, model, guides):
    script_success(model, session, seed)
    start = guides.start_generation(seed.world.me, exam_choice(seed))
    events = [e.message for e in session.exec(
        select(JobEvent).where(JobEvent.job_id == start.job_id).order_by(JobEvent.id))]
    assert events[0] == "Starting the guide..."
    assert "Reading the course outline..." in events
    assert "Retrieving notes for Lectures 1-3..." in events
    assert events[-2:] == ["Checking citations...", "Saving the guide..."]


def test_placed_conflict_stays_where_the_model_put_it(session, seed, model, guides):
    script_success(model, session, seed, place_conflict=True)
    guides.start_generation(seed.world.me, exam_choice(seed))
    blocks = saved(session)[0].content["sections"][0]["blocks"]
    kinds = [b["kind"] for b in blocks]
    assert kinds.count("disagreement") == 1 and kinds[-1] == "disagreement"
    assert kinds[-2] == "list_item"


def test_range_guide(session, seed, model, guides):
    script_success(model, session, seed)
    start = guides.start_generation(seed.world.me, GuideScopeChoice.range(1, 2))
    assert job(session, start.job_id).status is JobStatus.succeeded
    assert saved(session)[0].scope_label == "Lectures 1-2"


def test_whole_course_guide_without_a_schedule(session, clock, model, guides):
    world = make_world(session)
    CourseStructureService(session, clock).replace_structure(world.course.id, None)
    session.commit()
    note = add_source(session, world.course.id, "Heaps keep the smallest item on top.",
                      title="Heap notes", uploader_id=world.other.id)
    pid = first_passage(session, note.id).id
    model.queue_turn(tools(call("retrieve_passages", query="heaps")))
    model.queue_turn(text(f"## Heaps\n\nThe smallest item is on top. [P{pid}]\n"))
    start = guides.start_generation(world.me, GuideScopeChoice.whole())
    assert job(session, start.job_id).status is JobStatus.succeeded
    [version] = saved(session)
    assert version.scope_label == "Whole course (by topic)" and version.lecture_ids == []
    assert version.content["coverage"]["available"] is False
    first = [args for kind, args in model.calls if kind == "generate"][0]
    assert "Heap notes" in first["messages"][0].text  # source titles in the user message
    assert assembly.NOTE_NO_ENDORSEMENTS in version.content["notes"]


def test_scope_errors_are_form_errors(seed, guides):
    with pytest.raises(ValidationFailed):
        guides.start_generation(seed.world.me, GuideScopeChoice.whole())  # has a schedule
    with pytest.raises(ValidationFailed):
        guides.start_generation(seed.world.me, GuideScopeChoice.range(7, 9))
    with pytest.raises(ValidationFailed):
        guides.start_generation(seed.world.me, GuideScopeChoice.exam(9999))


def test_already_running_returns_the_same_job(session, clock, seed, model, guides):
    script_success(model, session, seed)
    first = guides.start_generation(seed.world.me, exam_choice(seed))
    running = JobService(session, clock).create(seed.world.course.id, seed.world.student.id,
                                                JobKind.guide_generation)
    guide = session.get(Guide, first.guide_id)
    guide.active_job_id = running.id
    session.add(guide)
    session.commit()
    again = guides.start_generation(seed.world.classmate, exam_choice(seed))
    assert again.already_running and again.job_id == running.id
    assert len(session.exec(select(Job)).all()) == 2


def test_a_failed_job_does_not_block_a_new_run(session, clock, seed, model, guides):
    model.queue_turn(ModelUnavailableError())
    failed = guides.start_generation(seed.world.me, exam_choice(seed))
    assert job(session, failed.job_id).status is JobStatus.failed
    script_success(model, session, seed)
    again = guides.start_generation(seed.world.me, exam_choice(seed))
    assert not again.already_running and job(session, again.job_id).status is JobStatus.succeeded


def test_empty_scope_starts_nothing(session, clock, model, guides):
    world = make_world(session)
    set_schedule(session, clock, world.course.id)
    start = guides.start_generation(world.me, GuideScopeChoice.range(1, 3))
    assert start.job_id is None and start.empty_scope is not None
    assert [g.number for g in start.empty_scope.missing] == [1, 2, 3]
    assert model.calls == []
    assert session.exec(select(Guide)).all() == [] and session.exec(select(Job)).all() == []


# --- Failures (BR-U4-8.8) ----------------------------------------------------------------------

@pytest.mark.parametrize("final", [
    text("## Lecture 1: Intro\n\nNo markers at all.\n"),  # UngroundedOutput
    ModelUnavailableError(),
])
def test_failures_save_nothing(session, seed, model, guides, final, caplog):
    model.queue_turn(tools(call("get_course_outline")))
    model.queue_turn(final)
    caplog.set_level(logging.INFO)
    start = guides.start_generation(seed.world.me, exam_choice(seed))
    failed = job(session, start.job_id)
    assert failed.status is JobStatus.failed and failed.error_message == MSG_FAILED
    assert saved(session) == []
    assert session.get(Guide, start.guide_id).active_job_id is None
    assert "Guide generation failed" in caplog.text


def test_scope_removed_during_the_run_fails(session, clock, seed, model):
    """A refresh removed the exam after the job started (BR-U4-8.8)."""
    job_id = running_job(session, clock, seed)
    set_schedule(session, clock, seed.world.course.id, exams=())
    with pytest.raises(UserFacingError, match=MSG_FAILED):
        GuideService(session, clock, model).generate(
            seed.world.course.id, seed.world.student.id, exam_choice(seed),
            f"exam:{seed.exam_id}", job_id)
    assert model.calls == []


def test_secret_text_never_reaches_logs_or_events(session, seed, model, guides, caplog):
    """U4-SEC-3: a query and the final text with a secret phrase."""
    caplog.set_level(logging.DEBUG)
    script_success(model, session, seed, secret="zebrasecret")
    start = guides.start_generation(seed.world.me, exam_choice(seed))
    assert job(session, start.job_id).status is JobStatus.succeeded
    events = " ".join(e.message for e in session.exec(select(JobEvent)))
    assert "zebrasecret" not in caplog.text and "zebrasecret" not in events


# --- Saving edge cases (BR-U4-8.6, BR-U4-8.7; AR2) --------------------------------------------

def running_job(session, clock, seed):
    created = JobService(session, clock).create(seed.world.course.id, seed.world.student.id,
                                                JobKind.guide_generation)
    JobService(session, clock).mark_running(created.id)
    return created.id


def test_a_guide_deleted_mid_run_is_created_again(session, clock, seed, model):
    script_success(model, session, seed)
    job_id = running_job(session, clock, seed)
    worker = GuideService(session, clock, model)
    result = worker.generate(seed.world.course.id, seed.world.student.id, exam_choice(seed),
                             f"exam:{seed.exam_id}", job_id)
    [version] = saved(session)
    assert result == f"guide_version:{version.id}" and version.number == 1
    guide = session.get(Guide, version.guide_id)
    assert guide.scope_key == f"exam:{seed.exam_id}" and guide.exam_name == "Prelim 1"


def test_a_newer_job_keeps_the_active_job(session, clock, seed, model, guides):
    script_success(model, session, seed)
    first = guides.start_generation(seed.world.me, exam_choice(seed))
    older = running_job(session, clock, seed)
    newer = running_job(session, clock, seed)
    guide = session.get(Guide, first.guide_id)
    guide.active_job_id = newer
    session.add(guide)
    session.commit()
    script_success(model, session, seed)
    GuideService(session, clock, model).generate(
        seed.world.course.id, seed.world.student.id, exam_choice(seed), guide.scope_key, older)
    session.expire_all()
    guide = session.get(Guide, first.guide_id)
    assert guide.active_job_id == newer and guide.last_version_number == 2


# --- Viewing (US-7.2, BR-U4-10) ----------------------------------------------------------------

@pytest.fixture
def generated(session, seed, model, guides):
    script_success(model, session, seed)
    start = guides.start_generation(seed.world.me, exam_choice(seed))
    return start.guide_id, saved(session)[0].id


def labels(view):
    out = []
    for section in view.sections:
        out += [(c.title, c.author_label) for c in section.citations]
        for block in section.blocks:
            if block.disagreement:
                out += [(s.source.title, s.source.author_label)
                        for v in block.disagreement.versions for s in v.supports]
    return out


def test_labels_depend_on_the_reader(seed, guides, generated):
    guide_id, version_id = generated
    classmate = guides.get_version(seed.world.classmate, guide_id, version_id)
    uploader = guides.get_version(seed.world.me, guide_id, version_id)
    assert ("Regression notes", "Anonymous classmate") in labels(classmate)
    assert SECRET_NAME not in repr(classmate)
    assert ("Regression notes", "You (shown as Anonymous classmate)") in labels(uploader)
    section = classmate.sections[0]
    assert [c.number for c in section.citations] == [1, 2]
    assert section.citations[0].href == f"/courses/{seed.world.course.id}/sources/{seed.a}"
    assert section.citations[0].trust is not None and section.citations[0].trust.endorsed
    assert section.blocks[1].kind == "list" and section.blocks[1].items[1].no_source
    assert classmate.generated_by is None and not classmate.can_delete
    prof = guides.get_version(seed.world.prof, guide_id, version_id)
    assert prof.generated_by == "Priya Raman" and prof.can_delete
    assert classmate.can_regenerate and classmate.previous_version_id is None


def test_the_acting_viewer_is_never_saved(session, generated):
    assert all(v.requester_id != ACTING_USER_ID for v in saved(session))


def test_a_deleted_note_shows_as_removed(session, clock, seed, guides, generated):
    guide_id, version_id = generated
    SourceService(session, clock).delete(seed.world.classmate, seed.a)
    view = guides.get_version(seed.world.me, guide_id, version_id)
    first = view.sections[0].citations[0]
    assert first.title == REMOVED_NOTE and first.href is None and first.trust is None
    supports = [s.source for b in view.sections[0].blocks if b.disagreement
                for v in b.disagreement.versions for s in v.supports]
    assert any(s.title == REMOVED_NOTE for s in supports)
    assert session.exec(select(GuideCitation.source_id)
                        .where(GuideCitation.number == 1,
                               GuideCitation.section_index == 0)).one() is None


def test_other_courses_and_versions_are_not_found(session, clock, seed, guides, generated):
    guide_id, version_id = generated
    other = make_world(session)
    with pytest.raises(NotFound):
        guides.get_version(other.me, guide_id, version_id)
    with pytest.raises(NotFound):
        guides.get_version(seed.world.me, guide_id, version_id + 100)


def test_a_removed_exam_blocks_regenerate(session, clock, seed, guides, generated):
    guide_id, version_id = generated
    set_schedule(session, clock, seed.world.course.id, exams=())
    view = guides.get_version(seed.world.me, guide_id, version_id)
    assert not view.can_regenerate and view.regenerate_blocked_reason == MSG_EXAM_REMOVED
    with pytest.raises(ValidationFailed):
        guides.regenerate(seed.world.me, guide_id)
    [group] = guides.list_guides(seed.world.me)
    assert group.name.endswith("(no longer on the course website)")
    assert view.versions[0].number == 1  # saved versions stay viewable


def test_regenerate_shows_a_resolved_conflict(session, clock, seed, model, guides, generated):
    guide_id, first_id = generated
    conflict_id = saved(session)[0].content["sections"][0]["blocks"][-1]["disagreement"][
        "conflict_id"]
    view = ConflictService(session, clock).list_conflicts(seed.world.prof)
    chosen = next(v.id for c in view if c.id == conflict_id for v in c.versions
                  if v.statement == "log n")
    ConflictService(session, clock).resolve(seed.world.prof, conflict_id, chosen, endorse=False)
    script_success(model, session, seed, resolved=True)
    start = guides.regenerate(seed.world.me, guide_id)
    assert job(session, start.job_id).status is JobStatus.succeeded
    second = saved(session)[-1]
    assert second.number == 2
    block = second.content["sections"][0]["blocks"][-1]["disagreement"]
    assert block["resolved"] and block["versions"][0]["chosen"]
    assert block["versions"][0]["labels"][0] == "Resolved by course staff"
    # The first version is a frozen snapshot (BR-U4-5.4).
    first = session.get(GuideVersion, first_id)
    assert not first.content["sections"][0]["blocks"][-1]["disagreement"]["resolved"]
    view = guides.get_version(seed.world.me, guide_id, second.id)
    assert view.previous_version_id == first_id


def test_list_guides_groups_and_counts(session, seed, model, guides, generated):
    script_success(model, session, seed)
    guides.start_generation(seed.world.me, GuideScopeChoice.range(1, 2))
    script_success(model, session, seed)
    guides.start_generation(seed.world.me, exam_choice(seed))
    groups = guides.list_guides(seed.world.classmate)
    assert [g.name for g in groups] == ["Prelim 1", "Custom range"]
    exam_guide = groups[0].guides[0]
    assert exam_guide.version_count == 2 and exam_guide.latest_version_number == 2
    assert not exam_guide.generating


def test_a_guide_without_versions_is_not_listed(session, seed, model, guides):
    model.queue_turn(ModelUnavailableError())
    start = guides.start_generation(seed.world.me, exam_choice(seed))
    assert guides.list_guides(seed.world.me) == []
    with pytest.raises(NotFound):
        guides.latest_version_id(seed.world.me, start.guide_id)


# --- Compare and delete (Could) ----------------------------------------------------------------

def test_compare_versions(session, seed, model, guides, generated):
    guide_id, _ = generated
    same = guides.compare_versions(seed.world.me, guide_id)
    assert same.empty and same.unchanged_count == 2
    p = pids(session, seed)
    model.queue_turn(tools(call("retrieve_passages", query="balanced tree height", top_k=12)))
    model.queue_turn(text(f"## Lecture 1: Intro\n\nHeight is log n. [P{p['a']}]\n\n"
                          f"## Lecture 3: Trees\n\nTrees have a height. [P{p['c']}]\n"))
    guides.regenerate(seed.world.me, guide_id)
    diff = guides.compare_versions(seed.world.me, guide_id)
    assert (diff.older.number, diff.newer.number) == (1, 2)
    assert diff.added == [["Lecture 3: Trees"]]
    assert diff.removed == [["Lecture 2: Regression"]]
    [changed] = diff.changed
    assert ("added", "Height is log n.") in changed.lines
    assert any(kind == "removed" for kind, _ in changed.lines)


def test_delete_version_and_guide(session, seed, model, guides, generated):
    guide_id, first_id = generated
    script_success(model, session, seed)
    guides.regenerate(seed.world.me, guide_id)
    with pytest.raises(PermissionDenied):
        guides.delete_version(seed.world.me, guide_id, first_id)
    number, latest = guides.delete_version(seed.world.prof, guide_id, first_id)
    assert number == 1 and saved(session)[0].number == 2 and latest == saved(session)[0].id
    script_success(model, session, seed)
    guides.regenerate(seed.world.me, guide_id)
    assert [v.number for v in saved(session)] == [2, 3]  # numbers are never reused
    for version in saved(session)[:-1]:
        guides.delete_version(seed.world.prof, guide_id, version.id)
    _, latest = guides.delete_version(seed.world.prof, guide_id, saved(session)[0].id)
    assert latest is None and session.get(Guide, guide_id) is None
    assert session.exec(select(GuideCitation)).all() == []


def test_delete_guide(session, seed, guides, generated):
    guide_id, _ = generated
    with pytest.raises(PermissionDenied):
        guides.delete_guide(seed.world.classmate, guide_id)
    assert guides.delete_guide(seed.world.prof, guide_id) == 1
    session.expire_all()
    assert session.get(Guide, guide_id) is None and saved(session) == []
