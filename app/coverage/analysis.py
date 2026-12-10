"""The Analyze course job (U5 BR-U5-10 to BR-U5-12; NFR Design AR1).

One `analyze_course` agent run per lecture, one after another. Conflicts are stored by U3's
`compare` inside the `compare_passages` tool as they are found; this module only reports
progress and decides what is left to retry when the AI service fails.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, or_
from sqlmodel import Session, col, select

from app.agent.context import ToolContext, acting_context
from app.agent.errors import AgentStopped
from app.agent.profiles import ANALYZE_COURSE_PROFILE
from app.agent.registry import ToolRegistry
from app.agent.runner import AgentRunner
from app.clock import Clock
from app.conflicts.models import Conflict
from app.courses.models import Course, Lecture
from app.coverage.analysis_plan import (
    ANALYSIS_FAILED,
    LectureAnalysis,
    LectureAnalysisStatus,
    analyzing_message,
    at_limit_message,
    done_message,
    encode_retry,
    should_skip,
    skipped_message,
    stopped_message,
)
from app.errors import NotFound, UserFacingError
from app.jobs.services import JobService
from app.llm.types import ModelClient, ModelOutputError, ModelUnavailableError
from app.sources.enums import IndexingStatus, SourceKind
from app.sources.models import Source, SourceLectureTag

log = logging.getLogger(__name__)

PROGRESS_MAX = 200


class AnalysisStopped(UserFacingError):
    """The AI service failed partway; `result_ref` lists the lectures still to analyze
    (BR-U5-12.3). U1's JobRunner saves it with the failed job."""

    def __init__(self, message: str, result_ref: str) -> None:
        super().__init__(message)
        self.result_ref = result_ref


@dataclass(frozen=True)
class AnalysisDeps:
    model: ModelClient
    registry: ToolRegistry | None
    thin_threshold: int = 2


def sources_in_scope(session: Session, course_id: int, lecture_id: int) -> int:
    """Indexed sources tagged to the lecture, plus untagged notes and website sources
    (BR-U5-10.3, the same scope guides use)."""
    tagged = select(SourceLectureTag.source_id).where(SourceLectureTag.lecture_id == lecture_id)
    any_tag = select(SourceLectureTag.source_id)
    return session.exec(select(func.count()).select_from(Source).where(
        Source.course_id == course_id, Source.indexing_status == IndexingStatus.indexed,
        or_(col(Source.id).in_(tagged),
            Source.kind == SourceKind.website,
            (Source.kind == SourceKind.student_note) & col(Source.id).not_in(any_tag)),
    )).one()


def _max_conflict_id(session: Session, course_id: int) -> int:
    return session.exec(select(func.max(Conflict.id)).where(
        Conflict.course_id == course_id)).one() or 0


def _new_conflicts(session: Session, course_id: int, since: int) -> int:
    return session.exec(select(func.count()).select_from(Conflict).where(
        Conflict.course_id == course_id, col(Conflict.id) > since)).one()


def run_analysis(session: Session, clock: Clock, job_id: int, course_id: int,
                 lecture_ids: Sequence[int], deps: AnalysisDeps,
                 runner: AgentRunner | None = None) -> str | None:
    """The job's work function body. Returns None on success; raises `AnalysisStopped` (with
    the retry list) when the AI service fails, or `UserFacingError(ANALYSIS_FAILED)`."""
    from app.guides.service import default_registry  # avoids an import cycle at startup

    jobs = JobService(session, clock)
    course = session.get(Course, course_id)
    if course is None:
        raise NotFound("Course not found")
    wanted = set(lecture_ids)
    lectures = [lec for lec in session.exec(select(Lecture).where(
        Lecture.course_id == course_id).order_by(col(Lecture.number))).all()
        if lec.id in wanted]
    session.rollback()
    agent = runner or AgentRunner(deps.registry or default_registry())
    done: list[LectureAnalysis] = []
    total = len(lectures)

    def report(message: str) -> None:
        session.rollback()
        jobs.add_event(job_id, message[:PROGRESS_MAX])

    for position, lecture in enumerate(lectures, 1):
        lecture_id, number, title = lecture.id, lecture.number, lecture.title
        count = sources_in_scope(session, course_id, lecture_id)  # type: ignore[arg-type]
        if should_skip(count):
            done.append(LectureAnalysis(lecture_id, number, title,  # type: ignore[arg-type]
                                        LectureAnalysisStatus.skipped))
            report(skipped_message(number))
            continue
        report(analyzing_message(position, total, number, title))
        before = _max_conflict_id(session, course_id)
        session.rollback()
        ctx = ToolContext(
            acting=acting_context(course), session=session, model=deps.model, clock=clock,
            scope_lecture_ids=(lecture_id,), scope_label=f"Lecture {number}",  # type: ignore[arg-type]
            has_schedule=True, thin_threshold=deps.thin_threshold,
            lecture_labels={lecture_id: (number, title)})  # type: ignore[dict-item]
        status = LectureAnalysisStatus.analyzed
        try:
            agent.run(ANALYZE_COURSE_PROFILE, ctx,
                      f"Find factual disagreements between sources about Lecture {number}: "
                      f"{title}. lecture_id={lecture_id}", report)
        except AgentStopped:
            status = LectureAnalysisStatus.analyzed_at_limit  # BR-U5-10.6: keep what was found
            session.rollback()
            report(at_limit_message(number))
        except (ModelUnavailableError, ModelOutputError) as error:
            session.rollback()
            remaining = [lec.id for lec in lectures[position - 1:]]
            analyzed = sum(1 for x in done if x.status is not LectureAnalysisStatus.skipped)
            log.info("analysis stopped job=%s course=%s lecture=%s error=%s", job_id, course_id,
                     lecture_id, type(error).__name__)
            raise AnalysisStopped(stopped_message(number, analyzed, len(remaining)),
                                  encode_retry(remaining)) from error  # type: ignore[arg-type]
        except Exception as error:
            session.rollback()
            log.error("analysis failed job=%s course=%s lecture=%s error=%s", job_id, course_id,
                      lecture_id, type(error).__name__)
            raise UserFacingError(ANALYSIS_FAILED) from error
        session.rollback()
        found = _new_conflicts(session, course_id, before)
        done.append(LectureAnalysis(lecture_id, number, title, status, found))  # type: ignore[arg-type]
        log.info("analysis lecture job=%s course=%s lecture=%s status=%s new_conflicts=%s "
                 "model_turns=%s tool_calls=%s", job_id, course_id, lecture_id, status.value,
                 found, ctx.run.model_turns, ctx.run.tool_calls)
    report(done_message(done))
    log.info("analysis finished job=%s course=%s lectures=%s", job_id, course_id, len(done))
    return None
