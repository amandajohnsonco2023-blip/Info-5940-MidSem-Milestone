"""GuideService: start, generate, list, view, compare and delete guides (C12; business-logic-model
sections 2, 3 and 7 to 10; NFR Design AR1 to AR3).

Starting runs in the request; generating runs as a U1 job. The job's work function gets the
course, requester, scope and scope key, never the guide ID, so a guide deleted mid-run is
created again when the result is saved (BR-U4-8.7).
"""

import logging
from collections import defaultdict
from collections.abc import Iterable

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, func, select

from app.accounts.models import User
from app.agent import progress
from app.agent.citations import BlockKind, CitationValidator, CitedOutput
from app.agent.context import AgentOutput, ToolContext, acting_context
from app.agent.errors import AgentStopped, UngroundedOutput
from app.agent.limits import MAX_SOURCE_TITLES
from app.agent.profiles import guide_profile
from app.agent.registry import ToolRegistry
from app.agent.runner import AgentRunner
from app.agent.tools import build_registry
from app.agent.tools.coverage import compute_coverage
from app.clock import Clock
from app.courses.models import (
    Course,
    CourseContext,
    Exam,
    ExamScope,
    Lecture,
    RangeScope,
    WholeCourseScope,
)
from app.courses.structure import CourseStructureService
from app.errors import NotFound, UserFacingError, ValidationFailed
from app.guides import assembly
from app.guides.compare import compare_documents
from app.guides.document import GuideDocument, StoredBlock
from app.guides.models import Guide, GuideCitation, GuideVersion
from app.guides.scopes import (
    GROUP_RANGE,
    GROUP_WHOLE,
    GuideScopeChoice,
    GuideScopeKind,
    scope_from_key,
    scope_key,
    scope_label,
)
from app.guides.views import (
    NO_LONGER_ON_WEBSITE,
    REMOVED_NOTE,
    BlockView,
    DisagreementView,
    GenerationStart,
    GuideGroup,
    GuideSummary,
    GuideVersionView,
    ListItem,
    ResolvedCitation,
    SectionChange,
    SectionView,
    SupportLine,
    VersionDiff,
    VersionLine,
    VersionRef,
)
from app.jobs.enums import JobKind
from app.jobs.models import Job
from app.jobs.runner import JobRunner
from app.jobs.services import JobService
from app.llm.prompting import quote_content
from app.llm.types import ModelClient, ModelOutputError, ModelUnavailableError
from app.rerun import Collision, run_with_rerun
from app.retrieval.service import RetrievalService
from app.services_base import require
from app.sources.enums import IndexingStatus
from app.sources.models import Source
from app.sources.service import SourceService
from app.trust.service import TrustService
from app.web.permissions import Action

log = logging.getLogger(__name__)

MSG_FAILED = "Guide generation failed; try again."
MSG_EMPTY_SCOPE = "There are no notes for these lectures yet."
MSG_ALREADY_RUNNING = "This guide is already being generated. Showing its progress."
MSG_EXAM_REMOVED = ("This exam is no longer on the course website, so this guide can't be "
                    "regenerated. Its saved versions are still here.")
MSG_GUIDE_NOT_FOUND = "Guide not found"
MSG_VERSION_NOT_FOUND = "Guide version not found"
RESULT_PREFIX = "guide_version:"

EXPECTED_FAILURES = (AgentStopped, UngroundedOutput, ModelUnavailableError, ModelOutputError,
                     ValidationFailed, NotFound, UserFacingError)

_REGISTRY: ToolRegistry | None = None


def default_registry() -> ToolRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = build_registry()
    return _REGISTRY


def to_u1_scope(choice: GuideScopeChoice):
    if choice.kind is GuideScopeKind.exam:
        return ExamScope(choice.exam_id)  # type: ignore[arg-type]
    if choice.kind is GuideScopeKind.range:
        return RangeScope(choice.first, choice.last)  # type: ignore[arg-type]
    return WholeCourseScope()


def version_id_from_result(result_ref: str | None) -> int | None:
    if result_ref and result_ref.startswith(RESULT_PREFIX):
        rest = result_ref[len(RESULT_PREFIX):]
        return int(rest) if rest.isdigit() else None
    return None


class GuideService:
    def __init__(self, session: Session, clock: Clock, model: ModelClient | None = None,
                 runner: JobRunner | None = None, *, thin_threshold: int = 2,
                 time_budget_seconds: float | None = 150,
                 registry: ToolRegistry | None = None) -> None:
        self.session = session
        self.clock = clock
        self.model = model
        self.runner = runner
        self.thin_threshold = thin_threshold
        self.time_budget_seconds = time_budget_seconds
        self.registry = registry

    # --- helpers -------------------------------------------------------------------------------

    def _member(self, ctx: CourseContext) -> None:
        require(Action.view_course, ctx.role, ctx.user.is_instructor)

    def _instructor(self, ctx: CourseContext) -> None:
        require(Action.manage_course, ctx.role, ctx.user.is_instructor)

    def _find(self, course_id: int, key: str) -> Guide | None:
        return self.session.exec(select(Guide).where(Guide.course_id == course_id,
                                                     Guide.scope_key == key)).first()

    def _guide(self, ctx: CourseContext, guide_id: int) -> Guide:
        guide = self.session.get(Guide, guide_id, populate_existing=True)
        if guide is None or guide.course_id != ctx.course.id:
            raise NotFound(MSG_GUIDE_NOT_FOUND)
        return guide

    def _version(self, guide: Guide, version_id: int) -> GuideVersion:
        version = self.session.get(GuideVersion, version_id)
        if version is None or version.guide_id != guide.id:
            raise NotFound(MSG_VERSION_NOT_FOUND)
        return version

    def _active_job(self, guide: Guide) -> Job | None:
        if guide.active_job_id is None:
            return None
        job = self.session.get(Job, guide.active_job_id, populate_existing=True)
        return job if job is not None and job.status.is_active else None

    def _exam(self, course_id: int, exam_id: int | None) -> Exam | None:
        if exam_id is None:
            return None
        exam = self.session.get(Exam, exam_id)
        return exam if exam is not None and exam.course_id == course_id else None

    def _version_refs(self, guide_id: int) -> list[VersionRef]:
        rows = self.session.exec(
            select(GuideVersion.id, GuideVersion.number, GuideVersion.created_at)
            .where(GuideVersion.guide_id == guide_id).order_by(col(GuideVersion.number).desc()))
        return [VersionRef(i, n, at) for i, n, at in rows]

    # --- starting (business-logic-model section 2) -------------------------------------------

    def start_generation(self, ctx: CourseContext, choice: GuideScopeChoice) -> GenerationStart:
        """US-7.1, US-7.4. Scope errors raise ValidationFailed (shown on the form)."""
        self._member(ctx)
        course_id = ctx.course.id
        assert course_id is not None
        structure = CourseStructureService(self.session, self.clock)
        try:
            lectures = structure.lectures_for_scope(course_id, to_u1_scope(choice))
        except NotFound as error:
            raise ValidationFailed({"scope": "Choose an exam from the list."}) from error
        key = scope_key(choice)

        existing = self._find(course_id, key)
        if existing is not None and (job := self._active_job(existing)) is not None:
            self.session.rollback()
            return GenerationStart(existing.id, job.id, already_running=True)

        # BR-U4-8.5: no indexed sources in scope means no job and no model call.
        lecture_ids = [lecture.id for lecture in lectures if lecture.id is not None]
        if not RetrievalService(self.session, self.model)._candidates(  # type: ignore[arg-type]
                course_id, lecture_ids or None, None):
            outline = structure.get_outline(course_id)
            report = compute_coverage(self.session, self.clock, course_id, outline.has_schedule,
                                      {lec.id: (lec.number, lec.title) for lec in lectures},
                                      self.thin_threshold)
            return GenerationStart(existing.id if existing else None, empty_scope=report)

        if self.runner is None or self.model is None:
            raise RuntimeError("GuideService needs a model client and a JobRunner to start")
        exam = self._exam(course_id, choice.exam_id)
        guide = run_with_rerun(lambda: self._find_or_create(course_id, choice, key, exam))
        guide_id = guide.id
        if (job := self._active_job(guide)) is not None:  # started by someone just now
            self.session.rollback()
            return GenerationStart(guide_id, job.id, already_running=True)
        job = JobService(self.session, self.clock).create(course_id, ctx.user.id,
                                                          JobKind.guide_generation)
        job_id = job.id
        current = self.session.get(Guide, guide_id, populate_existing=True)
        if current is None:  # deleted in between; the job re-creates it when it saves
            self.session.rollback()
            guide_id = None
        else:
            current.active_job_id = job_id
            self.session.add(current)
            self._commit()
        self._start(job, course_id, ctx.user.id, choice, key)
        log.info("Guide generation queued: job %s, course %s, scope %s", job_id, course_id,
                 choice.kind.value)
        return GenerationStart(guide_id, job_id)

    def regenerate(self, ctx: CourseContext, guide_id: int) -> GenerationStart:
        """BR-U4-8.9: a new version for the same scope, unless the scope is gone."""
        self._member(ctx)
        guide = self._guide(ctx, guide_id)
        choice = scope_from_key(guide.scope_key)
        if choice.kind is GuideScopeKind.exam and self._exam(guide.course_id,
                                                              guide.exam_id) is None:
            raise ValidationFailed({"scope": MSG_EXAM_REMOVED})
        return self.start_generation(ctx, choice)

    def _commit(self) -> None:
        try:
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise

    def _find_or_create(self, course_id: int, choice: GuideScopeChoice, key: str,
                        exam: Exam | None) -> Guide:
        guide = self._find(course_id, key)
        if guide is not None:
            return guide
        now = self.clock.now()
        guide = Guide(course_id=course_id, scope_kind=choice.kind, scope_key=key,
                      exam_id=choice.exam_id, exam_name=exam.name if exam else None,
                      first_lecture=choice.first, last_lecture=choice.last,
                      created_at=now, updated_at=now)
        try:
            self.session.add(guide)
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise Collision() from error
        return guide

    def _start(self, job: Job, course_id: int, requester_id: int, choice: GuideScopeChoice,
               key: str) -> None:
        assert self.runner is not None
        clock, model, registry = self.clock, self.model, self.registry
        threshold, budget = self.thin_threshold, self.time_budget_seconds

        def work(session: Session, job_id: int) -> str | None:
            return GuideService(session, clock, model, thin_threshold=threshold,
                                time_budget_seconds=budget, registry=registry
                                ).generate(course_id, requester_id, choice, key, job_id)

        self.runner.start(job, work)

    # --- generating (business-logic-model section 3) -----------------------------------------

    def generate(self, course_id: int, requester_id: int, choice: GuideScopeChoice, key: str,
                 job_id: int) -> str:
        """The job's work function. Returns "guide_version:<id>"; on any failure clears
        `active_job_id` (if still this job's) and raises UserFacingError (BR-U4-8.8)."""
        jobs = JobService(self.session, self.clock)

        def report(message: str) -> None:
            self.session.rollback()  # tools end their transactions; this keeps events safe
            jobs.add_event(job_id, progress.clip(message))

        try:
            report(progress.STARTING)
            version_id = self._generate(course_id, requester_id, choice, key, job_id, report)
        except Exception as error:
            self.session.rollback()
            if isinstance(error, EXPECTED_FAILURES):
                log.info("Guide generation failed: job %s, course %s: %s", job_id, course_id,
                         type(error).__name__)
            else:
                log.error("Guide generation failed: job %s, course %s", job_id, course_id,
                          exc_info=True)
            self._release(course_id, key, job_id)
            raise UserFacingError(MSG_FAILED) from error
        return f"{RESULT_PREFIX}{version_id}"

    def _generate(self, course_id: int, requester_id: int, choice: GuideScopeChoice, key: str,
                  job_id: int, report) -> int:
        if self.model is None:
            raise RuntimeError("GuideService needs a model client to generate")
        course = self.session.get(Course, course_id)
        if course is None:
            raise NotFound("Course not found")
        structure = CourseStructureService(self.session, self.clock)
        outline = structure.get_outline(course_id)
        lectures = structure.lectures_for_scope(course_id, to_u1_scope(choice))
        exam = self._exam(course_id, choice.exam_id)
        exam_name = exam.name if exam else None
        label = scope_label(choice, [lec.number for lec in lectures], exam_name)
        labels = {lec.id: (lec.number, lec.title) for lec in lectures if lec.id is not None}
        lecture_ids = tuple(labels)
        message = self._user_message(course_id, label, lectures)
        self.session.rollback()

        ctx = ToolContext(acting=acting_context(course), session=self.session, model=self.model,
                          clock=self.clock, scope_lecture_ids=lecture_ids or None,
                          scope_label=label, has_schedule=outline.has_schedule,
                          thin_threshold=self.thin_threshold, lecture_labels=labels)
        profile = guide_profile(len(lectures) or None, self.time_budget_seconds)
        output = AgentRunner(self.registry or default_registry()).run(profile, ctx, message,
                                                                      report)
        report(progress.CHECKING_CITATIONS)
        document, no_endorsements, cited = self._document(course_id, outline.has_schedule,
                                                          labels, output)
        report(progress.SAVING)
        return run_with_rerun(lambda: self._save(
            course_id, requester_id, choice, key, job_id, exam_name, label, list(lecture_ids),
            document, no_endorsements, cited, output))

    def _user_message(self, course_id: int, label: str, lectures: list[Lecture]) -> str:
        """Written by code (BR-U4-6.4); titles from the website or uploads are quoted."""
        if lectures:
            listing = "\n".join(f"Lecture {lec.number}: {lec.title} (ID {lec.id})"
                                for lec in lectures)
            return (f"Write the study guide for {label}.\nLectures in scope:\n"
                    + quote_content("lectures", listing))
        titles = self.session.exec(
            select(Source.title).where(Source.course_id == course_id,
                                       Source.indexing_status == IndexingStatus.indexed)
            .order_by(col(Source.weight).desc(), Source.title).limit(MAX_SOURCE_TITLES)).all()
        return ("Write a study guide for the whole course, organized by topic. This course has "
                "no lecture schedule. Choose the topics from these source titles:\n"
                + quote_content("source titles", "\n".join(titles)))

    def _document(self, course_id: int, has_schedule: bool,
                  labels: dict[int, tuple[int, str]], output: AgentOutput
                  ) -> tuple[GuideDocument, bool, CitedOutput]:
        run = output.run
        coverage = run.gaps or compute_coverage(self.session, self.clock, course_id,
                                                has_schedule, labels, self.thin_threshold)
        cited = CitationValidator().validate(
            output.text, run.retrieved_sources(), run.conflict_ids(),
            {number: lecture_id for lecture_id, (number, _) in labels.items()})
        no_endorsements = not TrustService(self.session, self.clock).course_has_endorsements(
            course_id)
        self.session.rollback()
        snapshots, conflict_lectures = assembly.run_snapshots(run)
        notes = assembly.guide_notes(cited.dropped_sections, cited.uncited_items,
                                     output.stop_reason, no_endorsements)
        document = assembly.assemble(cited, snapshots, conflict_lectures, coverage, notes)
        return document, no_endorsements, cited

    def _save(self, course_id: int, requester_id: int, choice: GuideScopeChoice, key: str,
              job_id: int, exam_name: str | None, label: str, lecture_ids: list[int],
              document: GuideDocument, no_endorsements: bool, cited: CitedOutput,
              output: AgentOutput) -> int:
        """One transaction (AR1, AR2): the version, its citations and the guide's fields."""
        now = self.clock.now()
        try:
            guide = self._find(course_id, key)
            if guide is None:  # deleted while generating (BR-U4-8.7)
                guide = Guide(course_id=course_id, scope_kind=choice.kind, scope_key=key,
                              exam_id=choice.exam_id, first_lecture=choice.first,
                              last_lecture=choice.last, created_at=now, updated_at=now)
                self.session.add(guide)
                self.session.flush()
            number = guide.last_version_number + 1
            version = GuideVersion(
                guide_id=guide.id, number=number, created_at=now, requester_id=requester_id,
                job_id=job_id, scope_label=label[:200], lecture_ids=lecture_ids,
                content=document.model_dump(mode="json"), no_endorsements=no_endorsements,
                dropped_sections=cited.dropped_sections, uncited_items=cited.uncited_items,
                stop_reason=output.stop_reason, model_turns=output.run.model_turns,
                tool_calls=output.run.tool_calls)
            self.session.add(version)
            self.session.flush()
            for index, section in enumerate(cited.sections):
                for citation in section.citations:
                    self.session.add(GuideCitation(
                        version_id=version.id, section_index=index, number=citation.number,
                        source_id=citation.source_id, passage_ids=list(citation.passage_ids)))
            guide.last_version_number = number
            guide.updated_at = now
            if exam_name:
                guide.exam_name = exam_name
            if guide.active_job_id == job_id:  # a newer job keeps its own (AR2)
                guide.active_job_id = None
            self.session.add(guide)
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise Collision() from error
        except BaseException:
            self.session.rollback()
            raise
        log.info("Guide version saved: version %s (number %s), guide %s, job %s, "
                 "%d sections, %d dropped, %d uncited", version.id, number, guide.id, job_id,
                 len(document.sections), cited.dropped_sections, cited.uncited_items)
        assert version.id is not None
        return version.id

    def _release(self, course_id: int, key: str, job_id: int) -> None:
        try:
            guide = self._find(course_id, key)
            if guide is not None and guide.active_job_id == job_id:
                guide.active_job_id = None
                self.session.add(guide)
                self.session.commit()
        except Exception:
            self.session.rollback()
            log.error("Could not clear the active job of a guide: job %s", job_id,
                      exc_info=True)

    # --- reading (business-logic-model section 8) --------------------------------------------

    def list_guides(self, ctx: CourseContext) -> list[GuideGroup]:
        """BR-U4-8.10: guides with versions, grouped and ordered."""
        self._member(ctx)
        course_id = ctx.course.id
        stats = (select(GuideVersion.guide_id, func.max(GuideVersion.number).label("latest"),
                        func.count(col(GuideVersion.id)).label("total"))
                 .group_by(col(GuideVersion.guide_id)).subquery())
        rows = self.session.exec(
            select(Guide, GuideVersion, stats.c.total)
            .join(stats, stats.c.guide_id == Guide.id)
            .join(GuideVersion, (GuideVersion.guide_id == Guide.id)
                  & (GuideVersion.number == stats.c.latest))
            .where(Guide.course_id == course_id)).all()
        active_ids = [g.active_job_id for g, _, _ in rows if g.active_job_id is not None]
        active = set()
        if active_ids:
            active = {job.id for job in self.session.exec(
                select(Job).where(col(Job.id).in_(active_ids))) if job.status.is_active}
        exams = CourseStructureService(self.session, self.clock).get_outline(course_id).exams
        exam_order = {exam.id: (i, exam.name) for i, exam in enumerate(exams)}

        groups: dict[tuple, list[GuideSummary]] = defaultdict(list)
        for guide, latest, total in rows:
            missing = False
            if guide.scope_kind is GuideScopeKind.exam:
                if guide.exam_id in exam_order:
                    position, name = exam_order[guide.exam_id]
                    group_key = (0, position, name)
                else:
                    missing = True
                    name = f"{guide.exam_name or 'Exam'} {NO_LONGER_ON_WEBSITE}"
                    group_key = (1, 0, name)
            elif guide.scope_kind is GuideScopeKind.range:
                group_key, name = (2, 0, GROUP_RANGE), GROUP_RANGE
            else:
                group_key, name = (3, 0, GROUP_WHOLE), GROUP_WHOLE
            groups[group_key].append(GuideSummary(
                guide_id=guide.id, group=name, scope_label=latest.scope_label,
                latest_version_id=latest.id, latest_version_number=latest.number,
                latest_version_at=latest.created_at, version_count=total,
                generating=guide.active_job_id in active, exam_missing=missing))
        out = []
        for group_key in sorted(groups):
            guides = sorted(groups[group_key], key=lambda s: (
                self._range_start(s), s.scope_label.casefold(), s.guide_id))
            out.append(GuideGroup(group_key[2], guides))
        return out

    @staticmethod
    def _range_start(summary: GuideSummary) -> int:
        digits = "".join(ch if ch.isdigit() else " " for ch in summary.scope_label).split()
        return int(digits[0]) if digits and summary.group == GROUP_RANGE else 0

    def latest_version_id(self, ctx: CourseContext, guide_id: int) -> int:
        self._member(ctx)
        guide = self._guide(ctx, guide_id)
        refs = self._version_refs(guide.id)  # type: ignore[arg-type]
        if not refs:
            raise NotFound(MSG_GUIDE_NOT_FOUND)  # BR-U4-8.3
        return refs[0].id

    def version_guide_id(self, ctx: CourseContext, version_id: int) -> int:
        """The guide of a version in this course (the guide may have been re-created)."""
        version = self.session.get(GuideVersion, version_id)
        guide = self.session.get(Guide, version.guide_id) if version else None
        if guide is None or guide.course_id != ctx.course.id:
            raise NotFound(MSG_VERSION_NOT_FOUND)
        assert guide.id is not None
        return guide.id

    def regenerate_problem(self, guide: Guide) -> str | None:
        """BR-U4-8.9: why this guide can't be regenerated, or None."""
        choice = scope_from_key(guide.scope_key)
        if choice.kind is GuideScopeKind.exam and self._exam(guide.course_id,
                                                              guide.exam_id) is None:
            return MSG_EXAM_REMOVED
        try:
            CourseStructureService(self.session, self.clock).lectures_for_scope(
                guide.course_id, to_u1_scope(choice))
        except ValidationFailed as error:
            return next(iter(error.errors.values()), MSG_FAILED)
        except NotFound:
            return MSG_EXAM_REMOVED
        return None

    def get_guide(self, ctx: CourseContext, guide_id: int) -> Guide:
        self._member(ctx)
        return self._guide(ctx, guide_id)

    def get_version(self, ctx: CourseContext, guide_id: int, version_id: int
                    ) -> GuideVersionView:
        """US-7.2: labels, links and badges worked out for this reader (BR-U4-10)."""
        self._member(ctx)
        guide = self._guide(ctx, guide_id)
        version = self._version(guide, version_id)
        document = GuideDocument.model_validate(version.content)
        citations = list(self.session.exec(
            select(GuideCitation).where(GuideCitation.version_id == version.id)).all())
        ids = {c.source_id for c in citations if c.source_id is not None}
        ids |= document.source_ids()
        resolve = self._resolver(ctx, ids)

        by_section: dict[int, dict[int, ResolvedCitation]] = defaultdict(dict)
        for c in sorted(citations, key=lambda c: (c.section_index, c.number)):
            by_section[c.section_index][c.number] = resolve(c.source_id, c.number)
        sections = [self._section_view(section, by_section.get(i, {}), resolve)
                    for i, section in enumerate(document.sections)]

        refs = self._version_refs(guide.id)  # type: ignore[arg-type]
        older = [r for r in refs if r.number < version.number]
        generated_by = None
        if ctx.is_course_instructor:
            generated_by = self.session.exec(select(User.display_name).where(
                User.id == version.requester_id)).first()
        problem = self.regenerate_problem(guide)
        active = self._active_job(guide)
        return GuideVersionView(
            guide_id=guide.id, course_id=guide.course_id,  # type: ignore[arg-type]
            scope_label=version.scope_label, version_id=version.id,  # type: ignore[arg-type]
            number=version.number, created_at=version.created_at, sections=sections,
            coverage=document.coverage, notes=document.notes, versions=refs,
            can_delete=ctx.is_course_instructor, can_regenerate=problem is None,
            regenerate_blocked_reason=problem, generated_by=generated_by,
            generating_job_id=active.id if active else None,
            previous_version_id=older[0].id if older else None)

    def _resolver(self, ctx: CourseContext, source_ids: Iterable[int]):
        """Two to four queries for any number of sources (U4-PERF-8)."""
        ids = sorted(set(source_ids))
        sources = list(self.session.exec(select(Source).where(
            col(Source.id).in_(ids), Source.course_id == ctx.course.id)).all()) if ids else []
        public = {p.id: p for p in SourceService(self.session, self.clock).present_many(
            ctx, sources)}
        trust = TrustService(self.session, self.clock).trust_summaries(
            ctx, list(public)) if public else {}
        course_id = ctx.course.id

        def resolve(source_id: int | None, number: int = 0) -> ResolvedCitation:
            source = public.get(source_id) if source_id is not None else None
            if source is None:
                return ResolvedCitation(number, REMOVED_NOTE, "", None)
            return ResolvedCitation(number, source.title, source.author_label,
                                    f"/courses/{course_id}/sources/{source.id}",
                                    trust.get(source.id))

        return resolve

    def _section_view(self, section, numbered: dict[int, ResolvedCitation], resolve
                      ) -> SectionView:
        blocks: list[BlockView] = []
        items: list[ListItem] = []
        ordered = False

        def flush() -> None:
            nonlocal items
            if items:
                blocks.append(BlockView("list", ordered=ordered, items=items))
                items = []

        def cites(block: StoredBlock) -> list[ResolvedCitation]:
            return [numbered[n] for n in block.cites if n in numbered]

        for block in section.blocks:
            if block.kind is BlockKind.list_item:
                if items and block.depth == 0 and block.ordered != ordered:
                    flush()
                if not items:
                    ordered = block.ordered
                items.append(ListItem(block.text, block.depth, cites(block), block.no_source))
                continue
            flush()
            if block.kind is BlockKind.heading:
                blocks.append(BlockView("heading", text=block.text, level=block.level))
            elif block.kind is BlockKind.disagreement and block.disagreement is not None:
                blocks.append(BlockView("disagreement",
                                        disagreement=self._disagreement(block, resolve)))
            else:
                blocks.append(BlockView("paragraph", text=block.text, cites=cites(block),
                                        no_source=block.no_source))
        flush()
        return SectionView(list(section.heading_path), blocks,
                           [numbered[n] for n in sorted(numbered)])

    @staticmethod
    def _disagreement(block: StoredBlock, resolve) -> DisagreementView:
        snapshot = block.disagreement
        assert snapshot is not None
        versions = [VersionLine(
            statement=v.statement, support_count=v.support_count, labels=list(v.labels),
            chosen=v.chosen,
            supports=[SupportLine(resolve(s.source_id), s.excerpt) for s in v.supports])
            for v in snapshot.versions]
        return DisagreementView(snapshot.conflict_id, snapshot.topic, snapshot.resolved,
                                snapshot.split, versions)

    # --- comparing (BR-U4-8.11; Could) -------------------------------------------------------

    def compare_versions(self, ctx: CourseContext, guide_id: int, older_id: int | None = None,
                         newer_id: int | None = None) -> VersionDiff:
        """Defaults: the latest version against the one before it."""
        self._member(ctx)
        guide = self._guide(ctx, guide_id)
        refs = self._version_refs(guide.id)  # type: ignore[arg-type]
        if not refs:
            raise NotFound(MSG_GUIDE_NOT_FOUND)
        newer_id = newer_id or refs[0].id
        older_id = older_id or (refs[1].id if len(refs) > 1 else refs[0].id)
        first, second = self._version(guide, older_id), self._version(guide, newer_id)
        if first.number > second.number:
            first, second = second, first
        added, removed, changed, unchanged = compare_documents(
            GuideDocument.model_validate(first.content),
            GuideDocument.model_validate(second.content))
        return VersionDiff(
            older=VersionRef(first.id, first.number, first.created_at),  # type: ignore[arg-type]
            newer=VersionRef(second.id, second.number,  # type: ignore[arg-type]
                             second.created_at),
            added=added, removed=removed,
            changed=[SectionChange(path, lines) for path, lines in changed],
            unchanged_count=unchanged)

    def version_refs(self, ctx: CourseContext, guide_id: int) -> list[VersionRef]:
        self._member(ctx)
        return self._version_refs(self._guide(ctx, guide_id).id)  # type: ignore[arg-type]

    # --- deleting (BR-U4-8.12; Could) --------------------------------------------------------

    def delete_version(self, ctx: CourseContext, guide_id: int, version_id: int
                       ) -> tuple[int, int | None]:
        """Returns (deleted number, latest remaining version ID or None if the guide went)."""
        self._instructor(ctx)
        guide = self._guide(ctx, guide_id)
        version = self._version(guide, version_id)
        number = version.number
        try:
            self.session.exec(delete(GuideCitation).where(
                GuideCitation.version_id == version.id))
            self.session.exec(delete(GuideVersion).where(GuideVersion.id == version.id))
            remaining = self._version_refs(guide.id)  # type: ignore[arg-type]
            if not remaining:
                self.session.delete(guide)
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise
        log.info("Guide version deleted: version %s, guide %s", version_id, guide_id)
        return number, remaining[0].id if remaining else None

    def delete_guide(self, ctx: CourseContext, guide_id: int) -> int:
        """Returns how many versions were deleted."""
        self._instructor(ctx)
        guide = self._guide(ctx, guide_id)
        version_ids = [r.id for r in self._version_refs(guide.id)]  # type: ignore[arg-type]
        try:
            if version_ids:
                self.session.exec(delete(GuideCitation).where(
                    col(GuideCitation.version_id).in_(version_ids)))
                self.session.exec(delete(GuideVersion).where(
                    col(GuideVersion.id).in_(version_ids)))
            self.session.delete(guide)
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise
        log.info("Guide deleted: guide %s, %d versions", guide_id, len(version_ids))
        return len(version_ids)
