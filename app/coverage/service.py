"""C13 Coverage view, endorsement candidates and Analyze course (U5 business-logic-model.md
sections 4-5; NFR Design AR2, AR3, PF2)."""

import logging

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.clock import Clock
from app.conflicts.enums import ConflictStatus
from app.conflicts.models import Conflict
from app.courses.models import CourseContext
from app.courses.structure import CourseStructureService
from app.coverage.analysis import AnalysisDeps, run_analysis
from app.coverage.analysis_plan import decode_retry
from app.coverage.rows import CandidateInput, LectureInfo, build_rows, pick_candidates
from app.coverage.views import AnalysisPanel, CoverageView, EndorsementCandidate, LectureRef
from app.errors import JobAlreadyActive, NotFound, PermissionDenied, ValidationFailed
from app.jobs.enums import JobKind, JobStatus
from app.jobs.models import Job
from app.jobs.runner import JobRunner
from app.jobs.services import JobService
from app.llm.types import ModelClient
from app.sources.enums import IndexingStatus, SourceKind
from app.sources.models import Source, SourceLectureTag
from app.sources.service import SourceService
from app.trust.models import Endorsement
from app.trust.service import TrustService

log = logging.getLogger(__name__)

MSG_INSTRUCTORS_ONLY = "Only course instructors can see coverage."
MSG_NO_SCHEDULE = "Analysis needs a lecture schedule."


class CoverageService:
    def __init__(self, session: Session, clock: Clock, model: ModelClient | None = None,
                 runner: JobRunner | None = None, *, thin_threshold: int = 2,
                 registry=None) -> None:
        self.session = session
        self.clock = clock
        self.model = model
        self.runner = runner
        self.thin_threshold = thin_threshold
        self.registry = registry

    @staticmethod
    def _require_instructor(ctx: CourseContext) -> None:
        if not ctx.is_course_instructor:
            raise PermissionDenied(MSG_INSTRUCTORS_ONLY)

    # --- the page --------------------------------------------------------------------------

    def coverage_view(self, ctx: CourseContext) -> CoverageView:
        self._require_instructor(ctx)
        course_id: int = ctx.course.id  # type: ignore[assignment]
        outline = CourseStructureService(self.session, self.clock).get_outline(course_id)
        rows = []
        if outline.has_schedule:
            counts = SourceService(self.session, self.clock).list_lecture_counts(course_id)
            rows = build_rows(
                [LectureInfo(lec.id, lec.number, lec.title, lec.date)  # type: ignore[arg-type]
                 for lec in outline.lectures],
                {lid: c.notes for lid, c in counts.items()}, self._endorsed_counts(course_id),
                {lid: c.instructor_material for lid, c in counts.items()},
                self._conflict_counts(course_id), self.thin_threshold)
        unassigned = self._conflict_counts(course_id).get(None, (0, 0))  # type: ignore[call-overload]
        return CoverageView(
            has_schedule=outline.has_schedule, rows=rows,
            untagged_notes=self._untagged_count(course_id),
            unassigned_open_conflicts=unassigned[0],
            unassigned_resolved_conflicts=unassigned[1],
            thin_threshold=self.thin_threshold, candidates=self.candidates(ctx),
            analysis=self.analysis_panel(ctx, outline.has_schedule))

    def _endorsed_counts(self, course_id: int) -> dict[int, int]:
        rows = self.session.exec(
            select(SourceLectureTag.lecture_id, func.count())
            .join(Source, Source.id == SourceLectureTag.source_id)
            .join(Endorsement, Endorsement.source_id == Source.id)
            .where(Source.course_id == course_id, Source.kind == SourceKind.student_note)
            .group_by(SourceLectureTag.lecture_id)).all()
        return {lecture_id: count for lecture_id, count in rows}

    def _conflict_counts(self, course_id: int) -> dict[int | None, tuple[int, int]]:
        rows = self.session.exec(
            select(Conflict.lecture_id, Conflict.status, func.count())
            .where(Conflict.course_id == course_id)
            .group_by(Conflict.lecture_id, Conflict.status)).all()
        counts: dict[int | None, list[int]] = {}
        for lecture_id, status, count in rows:
            pair = counts.setdefault(lecture_id, [0, 0])
            pair[0 if ConflictStatus(status) is ConflictStatus.open else 1] += count
        return {k: (v[0], v[1]) for k, v in counts.items()}

    def _untagged_count(self, course_id: int) -> int:
        tagged = select(SourceLectureTag.source_id)
        return self.session.exec(select(func.count()).select_from(Source).where(
            Source.course_id == course_id, Source.kind == SourceKind.student_note,
            col(Source.id).not_in(tagged))).one()

    # --- endorsement candidates (Could, US-9.3) -------------------------------------------

    def candidates(self, ctx: CourseContext) -> list[EndorsementCandidate]:
        self._require_instructor(ctx)
        endorsed = select(Endorsement.source_id)
        rows = list(self.session.exec(select(Source).where(
            Source.course_id == ctx.course.id, Source.kind == SourceKind.student_note,
            Source.indexing_status == IndexingStatus.indexed,
            col(Source.id).not_in(endorsed))).all())
        picked = pick_candidates([CandidateInput(s.id, True, True, False, s.weight,  # type: ignore[arg-type]
                                                 s.created_at) for s in rows])
        by_id = {s.id: s for s in rows}
        chosen = [by_id[c.source_id] for c in picked]
        public = {p.id: p for p in SourceService(self.session, self.clock).present_many(
            ctx, chosen)}
        trust = TrustService(self.session, self.clock).trust_summaries(
            ctx, list(public)) if public else {}
        return [EndorsementCandidate(public[s.id], s.weight, trust.get(s.id))  # type: ignore[index]
                for s in chosen]

    def endorse_candidate(self, ctx: CourseContext, source_id: int
                          ) -> list[EndorsementCandidate]:
        """BR-U5-9.4: U3's rules and weight recompute, then the refreshed list."""
        self._require_instructor(ctx)
        TrustService(self.session, self.clock).set_endorsement(ctx, source_id, True)
        return self.candidates(ctx)

    # --- Analyze course (Should, US-9.2) --------------------------------------------------

    def analysis_panel(self, ctx: CourseContext, has_schedule: bool) -> AnalysisPanel:
        # The job runs in its own session: drop any stale copy so its latest state is read.
        for obj in list(self.session.identity_map.values()):
            if isinstance(obj, Job):
                self.session.expire(obj)
        jobs = JobService(self.session, self.clock)
        active = jobs.active_job(ctx.course.id, JobKind.course_analysis)  # type: ignore[arg-type]
        last = self.session.exec(select(Job).where(
            Job.course_id == ctx.course.id, Job.kind == JobKind.course_analysis,
            col(Job.status).in_([JobStatus.succeeded, JobStatus.failed])
        ).order_by(col(Job.id).desc()).limit(1)).first()
        if last is None:
            return AnalysisPanel(has_schedule, active.id if active else None)
        message = last.error_message
        if last.status is JobStatus.succeeded:
            view = jobs.build_view(last)
            message = view.events[-1].message if view.events else None
        remaining = self._lecture_refs(ctx.course.id, decode_retry(last.result_ref))  # type: ignore[arg-type]
        return AnalysisPanel(
            has_schedule, active.id if active else None, last.id, last.status,
            last.finished_at, message, remaining,
            full_retry=last.status is JobStatus.failed and not remaining)

    def _lecture_refs(self, course_id: int, ids: list[int]) -> list[LectureRef]:
        if not ids:
            return []
        outline = CourseStructureService(self.session, self.clock).get_outline(course_id)
        by_id = {lec.id: lec for lec in outline.lectures}
        return [LectureRef(i, by_id[i].number, by_id[i].title) for i in ids if i in by_id]

    def start_analysis(self, ctx: CourseContext, retry_job_id: int | None = None) -> int:
        """Returns the job ID (the running one when analysis is already running, AR3)."""
        self._require_instructor(ctx)
        course_id: int = ctx.course.id  # type: ignore[assignment]
        outline = CourseStructureService(self.session, self.clock).get_outline(course_id)
        if not outline.has_schedule:
            raise ValidationFailed({"_form": MSG_NO_SCHEDULE})
        lecture_ids = [lec.id for lec in outline.lectures]
        if retry_job_id is not None:
            failed = self.session.get(Job, retry_job_id)
            if (failed is None or failed.course_id != course_id
                    or failed.kind is not JobKind.course_analysis
                    or failed.status is not JobStatus.failed):
                raise NotFound("Analysis not found")
            remaining = [i for i in decode_retry(failed.result_ref) if i in set(lecture_ids)]
            if remaining:
                lecture_ids = remaining
        if self.runner is None or self.model is None:
            raise RuntimeError("CoverageService needs a model client and a JobRunner to start")
        try:
            job = JobService(self.session, self.clock).create(course_id, ctx.user.id,  # type: ignore[arg-type]
                                                              JobKind.course_analysis)
        except JobAlreadyActive as active:
            return active.job_id
        clock, deps = self.clock, AnalysisDeps(self.model, self.registry, self.thin_threshold)
        ids = list(lecture_ids)

        def work(session: Session, job_id: int) -> str | None:
            return run_analysis(session, clock, job_id, course_id, ids, deps)  # type: ignore[arg-type]

        self.runner.start(job, work)
        log.info("analysis queued job=%s course=%s lectures=%s", job.id, course_id, len(ids))
        return job.id  # type: ignore[return-value]
