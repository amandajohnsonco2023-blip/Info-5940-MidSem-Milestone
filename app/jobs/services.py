"""Jobs and progress (C15; business rules 8; NFR design R3-R5, S5, D1, D2)."""

import logging

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.clock import Clock
from app.courses.models import CourseContext
from app.errors import JobAlreadyActive, NotFound
from app.jobs.enums import JobKind, JobStatus, can_transition
from app.jobs.models import Job, JobEvent, JobStatusView
from app.rerun import Collision, run_with_rerun
from app.services_base import has_pending_changes, require
from app.web.permissions import Action

log = logging.getLogger(__name__)

EVENT_MESSAGE_MAX = 200
ERROR_MESSAGE_MAX = 300
RESULT_REF_MAX = 200
MSG_WAITING = "Waiting to start..."
MSG_STARTING = "Starting..."
MSG_DONE = "Done"
MSG_INTERRUPTED = "This task was interrupted. Please try again."
MSG_GENERIC_FAILURE = "Something went wrong. Please try again."


class InvalidTransition(Exception):
    """A status change that BR-8.1 does not allow (a programming error)."""


class PendingChangesError(RuntimeError):
    """add_event called while the session holds uncommitted changes (NFR design D2)."""


def step_text(message: str, step: int | None, total: int | None) -> str:
    """'Reading linked PDFs...' + (3, 8) -> 'Reading linked PDFs (3 of 8)...' (BR-8.8)."""
    if step is None or total is None:
        return message
    counter = f"({step} of {total})"
    if message.endswith("..."):
        return f"{message[:-3].rstrip()} {counter}..."
    return f"{message} {counter}"


class JobService:
    def __init__(self, session: Session, clock: Clock) -> None:
        self.session = session
        self.clock = clock

    # --- helpers --------------------------------------------------------------------------

    def get(self, job_id: int) -> Job:
        job = self.session.get(Job, job_id)
        if job is None:
            raise NotFound("Job not found")
        return job

    def active_job(self, course_id: int, kind: JobKind) -> Job | None:
        return self.session.exec(
            select(Job).where(
                Job.course_id == course_id,
                Job.kind == kind,
                col(Job.status).in_([JobStatus.queued, JobStatus.running]),
            )
        ).first()

    def _transition(self, job: Job, new: JobStatus) -> None:
        if not can_transition(job.status, new):
            raise InvalidTransition(f"Job {job.id}: {job.status.value} -> {new.value}")
        job.status = new

    def _commit(self) -> None:
        try:
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise

    # --- use cases ------------------------------------------------------------------------

    def create(self, course_id: int, requester_id: int, kind: JobKind) -> Job:
        """Insert a queued job and commit. Exclusive kinds raise JobAlreadyActive (BR-8.4).

        The partial unique index decides races; if the active job finished in the meantime,
        the use case is rerun (at most 3 attempts, BR-11.1).
        """

        def use_case() -> Job:
            job = Job(course_id=course_id, requester_id=requester_id, kind=kind,
                      created_at=self.clock.now())
            try:
                self.session.add(job)
                self.session.commit()
                return job
            except IntegrityError as error:
                self.session.rollback()
                active = self.active_job(course_id, kind) if kind.exclusive else None
                if active is not None:
                    raise JobAlreadyActive(active.id) from error
                if kind.exclusive:
                    raise Collision() from error
                raise
            except BaseException:
                self.session.rollback()
                raise

        job = run_with_rerun(use_case)
        log.info("Job queued: job %s, kind %s, course %s", job.id, kind.value, course_id)
        return job

    def mark_running(self, job_id: int) -> None:
        job = self.get(job_id)
        self._transition(job, JobStatus.running)
        job.started_at = self.clock.now()
        self.session.add(job)
        self._commit()

    def add_event(
        self, job_id: int, message: str, step: int | None = None, total: int | None = None
    ) -> JobEvent:
        """BR-8.2. Commits at once so polling sees it, so it refuses to run with uncommitted
        changes in the session: work functions report progress only between use cases (D2).
        """
        if has_pending_changes(self.session):
            raise PendingChangesError("Commit or roll back before reporting job progress")
        message = message.strip()
        if not 1 <= len(message) <= EVENT_MESSAGE_MAX:
            raise ValueError("Event message must be 1-200 characters")
        if (step is None) != (total is None) or (
            step is not None and not 1 <= step <= total  # type: ignore[operator]
        ):
            raise ValueError("step and total must be set together with 1 <= step <= total")
        job = self.get(job_id)
        if job.status is not JobStatus.running:
            raise InvalidTransition(f"Job {job_id} is {job.status.value}; events need running")
        event = JobEvent(job_id=job_id, created_at=self.clock.now(), message=message,
                         step=step, total=total)
        self.session.add(event)
        self._commit()
        return event

    def succeed(self, job_id: int, result_ref: str | None = None) -> None:
        """BR-8.3."""
        if result_ref is not None and len(result_ref) > RESULT_REF_MAX:
            raise ValueError("result_ref must be at most 200 characters")
        job = self.get(job_id)
        self._transition(job, JobStatus.succeeded)
        job.result_ref = result_ref
        job.finished_at = self.clock.now()
        self.session.add(job)
        self._commit()

    def fail(self, job_id: int, user_message: str, result_ref: str | None = None) -> None:
        """BR-8.3: a user-facing message of 1-300 characters is required. `result_ref` lets a
        failed job leave a reference behind (U5 BR-U5-12.3: lectures still to analyze)."""
        user_message = user_message.strip()
        if not 1 <= len(user_message) <= ERROR_MESSAGE_MAX:
            raise ValueError("A failed job needs a user message of 1-300 characters")
        if result_ref is not None and len(result_ref) > RESULT_REF_MAX:
            raise ValueError("result_ref must be at most 200 characters")
        job = self.get(job_id)
        self._transition(job, JobStatus.failed)
        job.error_message = user_message
        job.result_ref = result_ref
        job.finished_at = self.clock.now()
        self.session.add(job)
        self._commit()

    def recover_interrupted(self) -> int:
        """BR-8.6: on startup, every queued or running job becomes failed."""
        jobs = self.session.exec(
            select(Job).where(col(Job.status).in_([JobStatus.queued, JobStatus.running]))
        ).all()
        now = self.clock.now()
        for job in jobs:
            job.status = JobStatus.failed
            job.error_message = MSG_INTERRUPTED
            job.finished_at = now
            self.session.add(job)
        self._commit()
        return len(jobs)

    def latest_for_course(self, course_id: int, kind: JobKind) -> Job | None:
        """The most recent job of this kind for the course (added for U2's course page)."""
        return self.session.exec(
            select(Job).where(Job.course_id == course_id, Job.kind == kind)
            .order_by(col(Job.created_at).desc(), col(Job.id).desc()).limit(1)
        ).first()

    def get_status(self, ctx: CourseContext, job_id: int) -> JobStatusView:
        """BR-8.7 to BR-8.9. Two queries while active (NFR design P2)."""
        require(Action.poll_job, ctx.role, ctx.user.is_instructor)
        job = self.session.get(Job, job_id)
        if job is None or job.course_id != ctx.course.id:
            raise NotFound("Job not found")
        return self.build_view(job)

    def build_view(self, job: Job) -> JobStatusView:
        base = dict(job_id=job.id, course_id=job.course_id, kind=job.kind, status=job.status)
        if job.status is JobStatus.queued:
            return JobStatusView(**base, message=MSG_WAITING)
        if job.status is JobStatus.running:
            latest = self.session.exec(
                select(JobEvent)
                .where(JobEvent.job_id == job.id)
                .order_by(col(JobEvent.id).desc())
                .limit(1)
            ).first()
            if latest is None:
                return JobStatusView(**base, message=MSG_STARTING)
            return JobStatusView(**base, message=step_text(latest.message, latest.step,
                                                           latest.total),
                                 step=latest.step, total=latest.total)
        events = list(
            self.session.exec(
                select(JobEvent).where(JobEvent.job_id == job.id).order_by(col(JobEvent.id))
            ).all()
        )
        if job.status is JobStatus.succeeded:
            return JobStatusView(**base, message=MSG_DONE, events=events,
                                 result_ref=job.result_ref)
        return JobStatusView(**base, message=job.error_message or MSG_GENERIC_FAILURE,
                             events=events, error_message=job.error_message)
