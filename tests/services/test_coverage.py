"""CoverageService: coverage rows, endorsement candidates and the Analyze course job
(BR-U5-8 to BR-U5-12; US-9.1, US-9.2, US-9.3; U5 NFR Design AR1-AR3, PF2)."""

import logging

import pytest
from sqlalchemy import event
from sqlmodel import select

from app.conflicts.enums import ConflictStatus
from app.conflicts.models import Conflict
from app.coverage.analysis import AnalysisDeps, AnalysisStopped, run_analysis, sources_in_scope
from app.coverage.analysis_plan import ANALYSIS_FAILED, decode_retry
from app.coverage.rows import CoverageStatus
from app.coverage.service import CoverageService
from app.errors import NotFound, PermissionDenied, ValidationFailed
from app.jobs.enums import JobKind, JobStatus
from app.jobs.models import Job, JobEvent
from app.jobs.services import JobService
from app.llm.types import ModelOutputError, ModelUnavailableError
from app.trust.models import Endorsement
from tests.u2_helpers import inline_runner, job, make_world
from tests.u3_helpers import add_source, grouping
from tests.u4_helpers import call, fake, pids, seed_course, set_schedule, text, tools


@pytest.fixture
def seed(session, clock):
    return seed_course(session, clock)


@pytest.fixture
def model():
    return fake()


@pytest.fixture
def coverage(session, session_factory, clock, model):
    return CoverageService(session, clock, model, inline_runner(session_factory, clock))


def events(session, job_id) -> list[str]:
    session.expire_all()
    return [e.message for e in session.exec(
        select(JobEvent).where(JobEvent.job_id == job_id).order_by(JobEvent.id))]


def script_lecture_1(model, session, seed):
    """One comparison that stores a conflict, then the closing text."""
    from app.conflicts.grouping import VersionGrouping
    p = pids(session, seed)
    model.queue_turn(tools(call("retrieve_passages", query="balanced tree height", top_k=8)))
    model.queue_structured(VersionGrouping, grouping(("log n", [p["a"], p["material"]]),
                                                     ("n", [p["b"]])))
    model.queue_turn(tools(call("compare_passages", topic="Tree height",
                                passage_ids=[f"P{p['a']}", f"P{p['b']}", f"P{p['material']}"],
                                lecture_id=seed.lectures[1].id)))
    model.queue_turn(text("One disagreement found."))


def script_quiet(model):
    model.queue_turn(text("No disagreements."))


# --- Coverage rows (US-9.1) -------------------------------------------------------------------

def test_rows_match_the_seed(session, seed, coverage):
    view = coverage.coverage_view(seed.world.prof)
    assert view.has_schedule and [r.number for r in view.rows] == [1, 2, 3, 4, 5]
    one, two, three = view.rows[:3]
    assert (one.tagged_notes, one.endorsed_notes, one.has_instructor_material) == (2, 1, True)
    assert one.status is CoverageStatus.covered
    assert two.status is CoverageStatus.thin and three.status is CoverageStatus.missing
    assert view.untagged_notes == 1
    assert view.unassigned_open_conflicts == 0


def test_conflict_counts_by_lecture_and_status(session, clock, seed, coverage):
    cid = seed.world.course.id
    for key, lecture, status in (("a", seed.lectures[1].id, ConflictStatus.open),
                                 ("b", seed.lectures[1].id, ConflictStatus.resolved),
                                 ("c", None, ConflictStatus.open)):
        session.add(Conflict(course_id=cid, lecture_id=lecture, topic=key, topic_key=key,
                             status=status, created_at=clock.now(), updated_at=clock.now()))
    session.commit()
    view = coverage.coverage_view(seed.world.prof)
    assert (view.rows[0].open_conflicts, view.rows[0].resolved_conflicts) == (1, 1)
    assert view.unassigned_open_conflicts == 1


def test_students_cannot_see_coverage(seed, coverage):
    with pytest.raises(PermissionDenied):
        coverage.coverage_view(seed.world.me)
    with pytest.raises(PermissionDenied):
        coverage.start_analysis(seed.world.me)


def test_without_a_schedule(session, clock, coverage):
    world = make_world(session)
    view = coverage.coverage_view(world.prof)
    assert not view.has_schedule and view.rows == []
    with pytest.raises(ValidationFailed):
        coverage.start_analysis(world.prof)


def test_rows_use_a_fixed_number_of_queries(session, seed, coverage, engine):
    """PF2: grouped queries, not one per lecture."""
    def count_for(view_ctx):
        statements = []
        listener = lambda *a, **k: statements.append(1)  # noqa: E731
        event.listen(engine, "before_cursor_execute", listener)
        try:
            coverage.coverage_view(view_ctx)
        finally:
            event.remove(engine, "before_cursor_execute", listener)
        return len(statements)
    before = count_for(seed.world.prof)
    set_schedule(session, coverage.clock, seed.world.course.id, numbers=tuple(range(1, 26)))
    assert count_for(seed.world.prof) == before


# --- Endorsement candidates (US-9.3) ----------------------------------------------------------

def test_candidates_are_unendorsed_indexed_notes(session, seed, coverage):
    ids = [c.source.id for c in coverage.candidates(seed.world.prof)]
    assert seed.a not in ids and seed.material not in ids
    assert set(ids) == {seed.b, seed.c, seed.anon}


def test_endorsing_a_candidate_refreshes_the_list(session, seed, coverage):
    remaining = coverage.endorse_candidate(seed.world.prof, seed.b)
    assert seed.b not in [c.source.id for c in remaining]
    assert session.exec(select(Endorsement).where(Endorsement.source_id == seed.b)).first()


def test_candidates_are_capped_at_ten(session, seed, coverage):
    for n in range(12):
        add_source(session, seed.world.course.id, f"Extra note {n}.", title=f"Extra {n}",
                   uploader_id=seed.world.other.id)
    assert len(coverage.candidates(seed.world.prof)) == 10


# --- Analyze course (US-9.2) ------------------------------------------------------------------

def test_scope_counts(session, seed):
    cid = seed.world.course.id
    counts = [sources_in_scope(session, cid, seed.lectures[n].id) for n in (1, 2, 3)]
    assert counts == [4, 2, 1]


def test_analysis_runs_lectures_in_order_and_skips_thin_ones(session, seed, model, coverage):
    script_lecture_1(model, session, seed)
    script_quiet(model)
    job_id = coverage.start_analysis(seed.world.prof)
    finished = job(session, job_id)
    assert finished.status is JobStatus.succeeded, finished.error_message
    messages = events(session, job_id)
    assert messages[0].startswith("Analyzing Lecture 1")
    assert any("Lecture 3" in m and "skipped" in m.lower() for m in messages)
    assert session.exec(select(Conflict)).first().lecture_id == seed.lectures[1].id
    panel = coverage.coverage_view(seed.world.prof).analysis
    assert panel.last_status is JobStatus.succeeded and not panel.can_retry
    assert panel.last_message == messages[-1]


def test_a_lecture_that_hits_the_cap_keeps_its_conflicts(session, seed, model, coverage):
    for _ in range(8):
        model.queue_turn(tools(call("retrieve_passages", query="tree", top_k=8)))
    script_quiet(model)
    job_id = coverage.start_analysis(seed.world.prof)
    assert job(session, job_id).status is JobStatus.succeeded  # BR-U5-10.6: not a failure
    assert "Lecture 1: reached the step limit; kept the disagreements found so far" in \
        events(session, job_id)
    assert len(model.calls) >= 9


@pytest.mark.parametrize("error", [ModelUnavailableError(), ModelOutputError("bad")])
def test_ai_failure_at_the_first_lecture_lists_every_analyzable_lecture(
        session, seed, model, coverage, error):
    model.queue_turn(error)
    job_id = coverage.start_analysis(seed.world.prof)
    failed = job(session, job_id)
    assert failed.status is JobStatus.failed
    assert decode_retry(failed.result_ref) == [seed.lectures[n].id for n in (1, 2, 3, 4, 5)]
    panel = coverage.coverage_view(seed.world.prof).analysis
    assert panel.can_retry and [r.number for r in panel.not_analyzed] == [1, 2, 3, 4, 5]


def test_ai_failure_midway_and_retry_runs_only_the_rest(session, seed, model, coverage):
    script_lecture_1(model, session, seed)
    model.queue_turn(ModelUnavailableError())
    first = coverage.start_analysis(seed.world.prof)
    failed = job(session, first)
    assert decode_retry(failed.result_ref) == [seed.lectures[n].id for n in (2, 3, 4, 5)]
    assert "Lecture 2" in failed.error_message
    assert session.exec(select(Conflict)).first() is not None  # lecture 1's work is kept
    script_quiet(model)
    second = coverage.start_analysis(seed.world.prof, retry_job_id=first)
    assert job(session, second).status is JobStatus.succeeded
    analyzing = [m for m in events(session, second) if m.startswith("Analyzing")]
    assert analyzing and not any(m.endswith(": Intro") for m in analyzing)
    assert analyzing[0].endswith("of 4: Regression")


def test_ai_failure_at_the_last_analyzable_lecture(session, clock, seed, model, coverage):
    script_lecture_1(model, session, seed)
    model.queue_turn(ModelUnavailableError())
    job_id = JobService(session, clock).create(seed.world.course.id, seed.world.instructor.id,
                                               JobKind.course_analysis).id
    JobService(session, clock).mark_running(job_id)
    with pytest.raises(AnalysisStopped) as stopped:
        run_analysis(session, clock, job_id, seed.world.course.id,
                     [seed.lectures[1].id, seed.lectures[2].id], AnalysisDeps(model, None))
    assert decode_retry(stopped.value.result_ref) == [seed.lectures[2].id]


def test_other_errors_fail_without_a_retry_list(session, seed, model, coverage, caplog):
    model.queue_turn(RuntimeError("boom"))
    caplog.set_level(logging.INFO)
    job_id = coverage.start_analysis(seed.world.prof)
    failed = job(session, job_id)
    assert failed.status is JobStatus.failed and failed.error_message == ANALYSIS_FAILED
    assert failed.result_ref is None
    panel = coverage.coverage_view(seed.world.prof).analysis
    assert panel.full_retry and panel.can_retry


def test_already_running_returns_the_active_job(session, clock, seed, model, coverage):
    running = JobService(session, clock).create(seed.world.course.id, seed.world.instructor.id,
                                                JobKind.course_analysis)
    assert coverage.start_analysis(seed.world.prof) == running.id
    assert len(session.exec(select(Job)).all()) == 1
    assert model.calls == []
    assert coverage.coverage_view(seed.world.prof).analysis.active_job_id == running.id


def test_retry_of_an_unknown_job_is_not_found(seed, coverage):
    with pytest.raises(NotFound):
        coverage.start_analysis(seed.world.prof, retry_job_id=999)
