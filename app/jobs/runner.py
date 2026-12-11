"""Background job runner on a bounded thread pool (NFR design R1-R3, L9)."""

import logging
from collections.abc import Callable
from concurrent.futures import Executor, Future, ThreadPoolExecutor

from sqlmodel import Session

from app.clock import Clock
from app.db import SessionFactory
from app.errors import UserFacingError
from app.jobs.models import Job
from app.jobs.services import ERROR_MESSAGE_MAX, MSG_GENERIC_FAILURE, JobService

log = logging.getLogger(__name__)

# work(session, job_id) -> result_ref or None. Raise UserFacingError to choose the message.
Work = Callable[[Session, int], str | None]


class InlineExecutor(Executor):
    """Runs each submitted function at once, in the caller's thread (tests; T3)."""

    def submit(self, fn, /, *args, **kwargs) -> Future:
        future: Future = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as exc:  # pragma: no cover - _run never raises
            future.set_exception(exc)
        return future

    def shutdown(self, wait: bool = True, *, cancel_futures: bool = False) -> None:
        return None


def make_executor(max_workers: int) -> ThreadPoolExecutor:
    return ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="job")


class JobRunner:
    def __init__(self, executor: Executor, session_factory: SessionFactory, clock: Clock):
        self.executor = executor
        self.session_factory = session_factory
        self.clock = clock

    def start(self, job: Job, work: Work) -> Future:
        """Call after the job row is committed. Returns at once; the job runs on the pool."""
        if job.id is None:
            raise ValueError("Commit the job before starting it")
        return self.executor.submit(self._run, job.id, work)

    def shutdown(self) -> None:
        """Drop jobs still waiting (they stay queued until startup recovery, D6)."""
        self.executor.shutdown(wait=False, cancel_futures=True)

    def _run(self, job_id: int, work: Work) -> None:
        """R3: never lets an exception escape (BR-8.5, U1-REL-5)."""
        session = self.session_factory()
        jobs = JobService(session, self.clock)
        try:
            jobs.mark_running(job_id)
            log.info("Job started: job %s", job_id)
            result_ref = work(session, job_id)
            session.rollback()  # anything the work left uncommitted is discarded
            jobs.succeed(job_id, result_ref)
            log.info("Job succeeded: job %s", job_id)
        except Exception as exc:
            session.rollback()
            if isinstance(exc, UserFacingError):
                message = exc.message.strip()[:ERROR_MESSAGE_MAX] or MSG_GENERIC_FAILURE
                log.info("Job failed: job %s: %s", job_id, message)
            else:
                message = MSG_GENERIC_FAILURE
                log.error("Job failed: job %s", job_id, exc_info=True)
            # U5 BR-U5-12.3: a user-facing error may carry a result_ref (analysis retry list).
            result_ref = getattr(exc, "result_ref", None) if isinstance(exc, UserFacingError) \
                else None
            try:
                jobs.fail(job_id, message, result_ref=result_ref)
            except Exception:
                log.error("Could not mark job %s failed; startup recovery will", job_id,
                          exc_info=True)
        finally:
            session.close()
