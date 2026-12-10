"""Jobs: P-15.1 (stateful), P-15.2, P-15.3 and the reliability checks (R1-R5, S5, D1, D2)."""

import logging
import shutil
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule
from sqlalchemy.exc import OperationalError
from sqlmodel import select

from app.courses.enums import CourseRole
from app.courses.models import Course
from app.db import make_session_factory
from app.errors import JobAlreadyActive, NotFound, UserFacingError
from app.jobs.enums import JobKind, JobStatus, can_transition
from app.jobs.models import Job, JobEvent
from app.jobs.runner import InlineExecutor, JobRunner
from app.jobs.services import (
    MSG_GENERIC_FAILURE,
    MSG_INTERRUPTED,
    InvalidTransition,
    JobService,
    PendingChangesError,
    step_text,
)
from tests.helpers import (
    FixedClock,
    context,
    make_course,
    make_user,
    new_engine,
    scratch_database,
)
from tests.strategies import event_messages, job_kinds

# --- P-15.1 stateful model ----------------------------------------------------------------


class JobMachine(RuleBasedStateMachine):
    """Random sequences of create, start, event, succeed, fail and startup recovery."""

    def __init__(self) -> None:
        super().__init__()
        self.directory = tempfile.mkdtemp()
        self.engine = new_engine(Path(self.directory))
        self.session = make_session_factory(self.engine)()
        self.service = JobService(self.session, FixedClock())
        user = make_user(self.session, instructor=True)
        self.courses = [make_course(self.session, user).id for _ in range(2)]
        self.user_id = user.id
        self.model: dict[int, tuple[int, JobKind, JobStatus]] = {}
        self.events_while_running: dict[int, int] = {}

    def teardown(self) -> None:
        self.session.close()
        self.engine.dispose()
        shutil.rmtree(self.directory, ignore_errors=True)

    def _active(self, course_id: int, kind: JobKind) -> int | None:
        for job_id, (c, k, status) in self.model.items():
            if c == course_id and k == kind and status.is_active:
                return job_id
        return None

    @rule(course=st.integers(0, 1), kind=job_kinds)
    def create(self, course, kind):
        course_id = self.courses[course]
        active = self._active(course_id, kind) if kind.exclusive else None
        if active is not None:
            with pytest.raises(JobAlreadyActive) as error:
                self.service.create(course_id, self.user_id, kind)
            assert error.value.job_id == active
        else:
            job = self.service.create(course_id, self.user_id, kind)
            self.model[job.id] = (course_id, kind, JobStatus.queued)

    def _move(self, job_id: int, new: JobStatus, action) -> None:
        course_id, kind, old = self.model[job_id]
        if can_transition(old, new):
            action()
            self.model[job_id] = (course_id, kind, new)
        else:
            with pytest.raises(InvalidTransition):
                action()

    @precondition(lambda self: self.model)
    @rule(data=st.data())
    def start(self, data):
        job_id = data.draw(st.sampled_from(sorted(self.model)))
        self._move(job_id, JobStatus.running, lambda: self.service.mark_running(job_id))

    @precondition(lambda self: self.model)
    @rule(data=st.data())
    def succeed(self, data):
        job_id = data.draw(st.sampled_from(sorted(self.model)))
        self._move(job_id, JobStatus.succeeded, lambda: self.service.succeed(job_id, "ref:1"))

    @precondition(lambda self: self.model)
    @rule(data=st.data())
    def fail(self, data):
        job_id = data.draw(st.sampled_from(sorted(self.model)))
        self._move(job_id, JobStatus.failed, lambda: self.service.fail(job_id, "It broke."))

    @precondition(lambda self: self.model)
    @rule(data=st.data(), message=event_messages)
    def add_event(self, data, message):
        job_id = data.draw(st.sampled_from(sorted(self.model)))
        if self.model[job_id][2] is JobStatus.running:
            self.service.add_event(job_id, message)
            self.events_while_running[job_id] = self.events_while_running.get(job_id, 0) + 1
        else:
            with pytest.raises(InvalidTransition):
                self.service.add_event(job_id, message)

    @rule()
    def startup_recovery(self):
        self.service.recover_interrupted()
        for job_id, (c, k, status) in list(self.model.items()):
            if status.is_active:
                self.model[job_id] = (c, k, JobStatus.failed)

    @invariant()
    def real_matches_model(self):
        jobs = {j.id: j for j in self.session.exec(select(Job)).all()}
        assert {i: j.status for i, j in jobs.items()} == {i: m[2] for i, m in self.model.items()}
        for job in jobs.values():
            if job.status is JobStatus.failed:
                assert job.error_message
            assert job.status.is_final == (job.finished_at is not None)

    @invariant()
    def events_only_for_jobs_that_ran(self):
        counts: dict[int, int] = {}
        for event in self.session.exec(select(JobEvent)).all():
            counts[event.job_id] = counts.get(event.job_id, 0) + 1
        assert counts == {k: v for k, v in self.events_while_running.items() if v}

    @invariant()
    def one_active_exclusive_job_per_course_and_kind(self):
        active = [(c, k) for c, k, s in self.model.values() if k.exclusive and s.is_active]
        assert len(active) == len(set(active))


# deadline=None: database-backed (tech-stack-decisions 4.2).
TestJobStateMachine = JobMachine.TestCase
TestJobStateMachine.settings = settings(max_examples=30, stateful_step_count=25, deadline=None)


# --- P-15.2 the runner never raises -------------------------------------------------------

exceptions = st.one_of(
    st.sampled_from([ValueError, RuntimeError, KeyError, ZeroDivisionError, OperationalError,
                     LookupError, TypeError]).map(
        lambda cls: cls("x", None, Exception("y")) if cls is OperationalError else cls("boom")),
    st.text(max_size=400).map(UserFacingError),
)


@settings(max_examples=30, deadline=None)
@given(exceptions)
def test_p_15_2_failing_work_always_leaves_the_job_failed(error):
    """P-15.2 (invariant): any exception -> failed with a non-empty message; never re-raised."""
    with scratch_database() as (engine, session):
        user = make_user(session, instructor=True)
        course = make_course(session, user)
        job = JobService(session, FixedClock()).create(course.id, user.id, JobKind.site_import)
        runner = JobRunner(InlineExecutor(), make_session_factory(engine), FixedClock())

        def work(work_session, job_id):
            raise error

        runner.start(job, work).result()  # does not raise
        session.expire_all()
        stored = session.get(Job, job.id)
        assert stored.status is JobStatus.failed
        assert stored.error_message and len(stored.error_message) <= 300


# --- P-15.3 step text ---------------------------------------------------------------------


@settings(max_examples=40, deadline=None)
@given(st.lists(st.tuples(event_messages, st.integers(1, 20), st.integers(0, 20)), min_size=1,
                max_size=5))
def test_p_15_3_step_counter_text(events):
    """P-15.3 (invariant): '(step of total)' in the text; stored events keep 1 <= step <= total."""
    with scratch_database() as (_, session):
        user = make_user(session, instructor=True)
        course = make_course(session, user)
        service = JobService(session, FixedClock())
        job = service.create(course.id, user.id, JobKind.guide_generation)
        service.mark_running(job.id)
        ctx = context(user, course, CourseRole.course_instructor)
        for message, total, offset in events:
            step = max(1, total - offset)
            service.add_event(job.id, message, step, total)
            view = service.get_status(ctx, job.id)
            assert f"({step} of {total})" in view.message
        for event in session.exec(select(JobEvent)).all():
            assert 1 <= event.step <= event.total


# --- Examples -----------------------------------------------------------------------------


@pytest.fixture
def job_setup(session, clock):
    user = make_user(session, instructor=True)
    course = make_course(session, user)
    return user, course, JobService(session, clock)


def test_status_messages_through_the_lifecycle(session, job_setup):
    user, course, service = job_setup
    ctx = context(user, course, CourseRole.student)
    job = service.create(course.id, user.id, JobKind.guide_generation)
    assert service.get_status(ctx, job.id).message == "Waiting to start..."  # D1
    service.mark_running(job.id)
    assert service.get_status(ctx, job.id).message == "Starting..."
    service.add_event(job.id, "Reading linked PDFs...", 3, 8)
    view = service.get_status(ctx, job.id)
    assert view.message == "Reading linked PDFs (3 of 8)..." and view.events == []
    service.succeed(job.id, "guide_version:12")
    final = service.get_status(ctx, job.id)
    assert final.is_final and final.message == "Done" and final.result_ref == "guide_version:12"
    assert [e.message for e in final.events] == ["Reading linked PDFs..."]


def test_step_text_without_trailing_dots():
    assert step_text("Embedding", 2, 5) == "Embedding (2 of 5)"
    assert step_text("Embedding", None, None) == "Embedding"


def test_job_of_another_course_is_not_found(session, job_setup):
    user, course, service = job_setup
    other = make_course(session, user)
    job = service.create(other.id, user.id, JobKind.guide_generation)
    with pytest.raises(NotFound):
        service.get_status(context(user, course, CourseRole.student), job.id)


def test_event_rules(session, job_setup):
    user, course, service = job_setup
    job = service.create(course.id, user.id, JobKind.source_processing)
    with pytest.raises(InvalidTransition):
        service.add_event(job.id, "too early")  # only while running (BR-8.2)
    service.mark_running(job.id)
    for bad in [("", None, None), ("x" * 201, None, None), ("ok", 3, 2), ("ok", 1, None)]:
        with pytest.raises(ValueError):
            service.add_event(job.id, *bad)


def test_add_event_refuses_pending_changes(session, job_setup):
    """D2: a progress event never commits half a use case."""
    user, course, service = job_setup
    job = service.create(course.id, user.id, JobKind.source_processing)
    service.mark_running(job.id)
    course.name = "Half-written change"
    session.add(course)
    with pytest.raises(PendingChangesError):
        service.add_event(job.id, "Embedding...")
    session.rollback()
    assert session.get(Course, course.id).name == "Test Course"


def test_fail_needs_a_message(job_setup):
    user, course, service = job_setup
    job = service.create(course.id, user.id, JobKind.source_processing)
    with pytest.raises(ValueError):
        service.fail(job.id, "   ")


def test_startup_recovery_fails_interrupted_jobs(session, job_setup, clock):
    user, course, service = job_setup
    queued = service.create(course.id, user.id, JobKind.guide_generation)
    running = service.create(course.id, user.id, JobKind.site_import)
    service.mark_running(running.id)
    done = service.create(course.id, user.id, JobKind.course_analysis)
    service.mark_running(done.id)
    service.succeed(done.id)
    assert service.recover_interrupted() == 2
    for job_id in (queued.id, running.id):
        job = session.get(Job, job_id)
        assert job.status is JobStatus.failed and job.error_message == MSG_INTERRUPTED
        assert job.finished_at == clock.now()
    assert session.get(Job, done.id).status is JobStatus.succeeded


def test_runner_success_keeps_committed_work_and_result(engine, session, job_setup, clock):
    user, course, service = job_setup
    job = service.create(course.id, user.id, JobKind.site_import)
    runner = JobRunner(InlineExecutor(), make_session_factory(engine), clock)

    def work(work_session, job_id):
        jobs = JobService(work_session, clock)
        jobs.add_event(job_id, "Fetching pages...", 1, 2)
        c = work_session.get(Course, course.id)
        c.name = "Renamed by the job"
        work_session.add(c)
        work_session.commit()  # one use case, committed
        jobs.add_event(job_id, "Extracting outline...", 2, 2)
        return "outline"

    runner.start(job, work).result()
    session.expire_all()
    stored = session.get(Job, job.id)
    assert stored.status is JobStatus.succeeded and stored.result_ref == "outline"
    assert session.get(Course, course.id).name == "Renamed by the job"


def test_runner_failure_rolls_back_uncommitted_work_and_logs(engine, session, job_setup, clock,
                                                             caplog):
    user, course, service = job_setup
    job = service.create(course.id, user.id, JobKind.site_import)
    runner = JobRunner(InlineExecutor(), make_session_factory(engine), clock)

    def work(work_session, job_id):
        c = work_session.get(Course, course.id)
        c.name = "Never saved"
        work_session.add(c)
        work_session.flush()
        raise KeyError("parser exploded")

    with caplog.at_level(logging.INFO):
        runner.start(job, work).result()
    session.expire_all()
    stored = session.get(Job, job.id)
    assert (stored.status, stored.error_message) == (JobStatus.failed, MSG_GENERIC_FAILURE)
    assert session.get(Course, course.id).name == "Test Course"
    failure = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert failure and f"Job failed: job {job.id}" in failure[0].getMessage()
    assert failure[0].exc_info is not None  # traceback logged at ERROR (U1-REL-5)


def test_user_facing_error_message_is_kept(engine, session, job_setup, clock):
    user, course, service = job_setup
    job = service.create(course.id, user.id, JobKind.site_import)
    runner = JobRunner(InlineExecutor(), make_session_factory(engine), clock)

    def work(work_session, job_id):
        raise UserFacingError("The course website could not be reached.")

    runner.start(job, work).result()
    session.expire_all()
    assert session.get(Job, job.id).error_message == "The course website could not be reached."


def test_two_threads_creating_the_same_exclusive_job_get_one_job(engine, session, job_setup):
    """S5: the partial unique index decides the race."""
    user, course, _ = job_setup
    factory = make_session_factory(engine)
    barrier = threading.Barrier(2)
    results: list = []

    def create():
        thread_session = factory()
        try:
            barrier.wait()
            job = JobService(thread_session, FixedClock()).create(course.id, user.id,
                                                                  JobKind.course_analysis)
            results.append(("created", job.id))
        except JobAlreadyActive as exc:
            results.append(("active", exc.job_id))
        finally:
            thread_session.close()

    threads = [threading.Thread(target=create) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    kinds = sorted(kind for kind, _ in results)
    assert kinds == ["active", "created"]
    assert results[0][1] == results[1][1]
    assert len(session.exec(select(Job)).all()) == 1


def test_job_writes_while_pages_read_do_not_lock(engine, session, job_setup):
    """U1-REL-2: 50 events written while 50 status reads run in another thread."""
    user, course, service = job_setup
    job = service.create(course.id, user.id, JobKind.guide_generation)
    service.mark_running(job.id)
    factory = make_session_factory(engine)
    errors: list[Exception] = []
    ctx = context(user, course, CourseRole.student)

    def writer():
        s = factory()
        try:
            for i in range(50):
                JobService(s, FixedClock()).add_event(job.id, f"Step {i}...", i + 1, 50)
        except Exception as exc:  # noqa: BLE001 - collected for the assertion
            errors.append(exc)
        finally:
            s.close()

    def reader():
        s = factory()
        try:
            for _ in range(50):
                JobService(s, FixedClock()).get_status(ctx, job.id)
                s.rollback()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        for future in [pool.submit(writer), pool.submit(reader)]:
            future.result()
    assert errors == []
    assert len(session.exec(select(JobEvent)).all()) == 50


def test_pool_runs_jobs_off_the_calling_thread(engine, session, job_setup, clock):
    """R1/R2: with a real pool the job runs in a worker thread, at most N at a time."""
    user, course, service = job_setup
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="job")
    runner = JobRunner(pool, make_session_factory(engine), clock)
    gate = threading.Event()
    names: list[str] = []

    def work(work_session, job_id):
        names.append(threading.current_thread().name)
        gate.wait(5)
        return None

    first = service.create(course.id, user.id, JobKind.guide_generation)
    second = service.create(course.id, user.id, JobKind.guide_generation)
    futures = [runner.start(first, work), runner.start(second, work)]
    ctx = context(user, course, CourseRole.student)
    # With one worker the second job waits as queued.
    for _ in range(100):
        session.expire_all()
        if session.get(Job, first.id).status is JobStatus.running:
            break
        threading.Event().wait(0.01)
    assert service.get_status(ctx, second.id).message == "Waiting to start..."
    gate.set()
    for future in futures:
        future.result(timeout=5)
    pool.shutdown()
    assert all(name.startswith("job") for name in names)


# --- U5 edit: a failed job can keep a result_ref (BR-U5-12.3) ----------------------------------

def test_fail_keeps_a_result_ref(session, job_setup):
    user, course, service = job_setup
    plain = service.create(course.id, user.id, JobKind.site_import)
    service.fail(plain.id, "Failed.")
    assert session.get(Job, plain.id).result_ref is None
    analysis = service.create(course.id, user.id, JobKind.course_analysis)
    service.fail(analysis.id, "Stopped.", result_ref="retry:3,4")
    assert session.get(Job, analysis.id).result_ref == "retry:3,4"
    with pytest.raises(ValueError):
        service.fail(service.create(course.id, user.id, JobKind.source_processing).id,
                     "Stopped.", result_ref="x" * 201)


def test_runner_forwards_result_ref_from_a_user_facing_error(engine, session, job_setup, clock):
    from app.errors import UserFacingError

    class Stopped(UserFacingError):
        def __init__(self) -> None:
            super().__init__("Analysis stopped.")
            self.result_ref = "retry:7,8"

    user, course, service = job_setup
    job = service.create(course.id, user.id, JobKind.course_analysis)
    runner = JobRunner(InlineExecutor(), make_session_factory(engine), clock)

    def work(work_session, job_id):
        raise Stopped()

    runner.start(job, work).result()
    session.expire_all()
    stored = session.get(Job, job.id)
    assert (stored.status, stored.error_message, stored.result_ref) == (
        JobStatus.failed, "Analysis stopped.", "retry:7,8")
