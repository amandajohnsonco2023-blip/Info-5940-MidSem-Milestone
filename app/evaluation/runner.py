"""The evaluation run (business-logic-model.md Flow 6; BR-U5-15; NFR Design section 3).

Builds a scratch SQLite database in a temporary folder (never `data/margins.db`, U5-SEC-8),
loads the committed planted set, then runs Analyze course, one guide and every chat probe with
the given model clients, matches the results and writes a Markdown report. The scripts in
`scripts/` are thin wrappers; tests pass `FakeModelClient`.
"""

import datetime as dt
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlmodel import Session, select

from app.accounts.forms import SignUpForm
from app.accounts.models import User
from app.accounts.services import AccountService
from app.chat.service import ChatService, ChatUnavailable
from app.clock import Clock, SystemClock
from app.conflicts.service import ConflictService
from app.conflicts.views import ConflictView
from app.courses.enums import CourseRole, Season
from app.courses.forms import CourseForm
from app.courses.models import (
    Course,
    CourseContext,
    ExtractedExam,
    ExtractedLecture,
    ExtractedOutline,
    Lecture,
)
from app.courses.services import CourseService, MembershipService
from app.courses.structure import CourseStructureService
from app.coverage.service import CoverageService
from app.db import init_db, make_engine, make_session_factory
from app.evaluation.generation import missing_facts
from app.evaluation.manifest import (
    ManifestError,
    PlantedManifest,
    SourceKindName,
    load_manifest,
    missing_files,
)
from app.evaluation.matching import (
    GapMatch,
    ItemResult,
    StoredConflict,
    citation_validity,
    match_conflict,
    match_contradiction,
    match_gaps,
    match_probe,
)
from app.guides.scopes import GuideScopeChoice
from app.guides.service import GuideService, version_id_from_result
from app.jobs.enums import JobStatus
from app.jobs.models import Job
from app.jobs.runner import InlineExecutor, JobRunner
from app.jobs.services import JobService
from app.llm.types import ModelClient
from app.sources.models import Source
from app.sources.service import SourceService, UploadedFile

EVAL_NO_KEY = "Set GEMINI_API_KEY in .env to run the evaluation."
PROBE_RETRY_SECONDS = 30  # wait before asking an "unavailable" probe once more
EVAL_PASSWORD = "evaluation-only-password"  # scratch accounts in a throwaway database
DEFAULT_MANIFEST = Path("tests/fixtures/planted_set/manifest.toml")
DEFAULT_REPORTS = Path("reports")

Printer = Callable[[str], None]


@dataclass
class EvaluationResult:
    model_id: str
    started_at: dt.datetime
    items: list[ItemResult] = field(default_factory=list)
    gaps: GapMatch | None = None
    citation_share: float = 0.0
    citation_count: int = 0
    probes: list[tuple[str, str, str, bool]] = field(default_factory=list)  # q, expect, got, ok
    retried_probes: set[str] = field(default_factory=set)
    stored: list[str] = field(default_factory=list)  # one line per stored disagreement
    analysis_log: list[str] = field(default_factory=list)
    uncited_sections: list[str] = field(default_factory=list)
    heading_only_sections: int = 0
    guide_notes: list[str] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    @property
    def conflicts_found(self) -> int:
        return sum(1 for i in self.items if i.kind == "conflict" and i.found)

    @property
    def conflicts_total(self) -> int:
        return sum(1 for i in self.items if i.kind == "conflict")


def check_planted_set(manifest_path: Path) -> tuple[PlantedManifest, Path]:
    """BR-U5-14.6: valid manifest, every file present and passing the fact check."""
    manifest = load_manifest(manifest_path)
    folder = manifest_path.parent
    absent = missing_files(manifest, folder)
    if absent:
        raise ManifestError(f"missing planted file: {absent[0]}")
    for spec in manifest.sources:
        missing = missing_facts((folder / spec.file).read_text(encoding="utf-8"), spec)
        if missing:
            raise ManifestError(f"{spec.file}: missing planted fact '{missing[0]}'")
    return manifest, folder


# --- building the scratch course ---------------------------------------------------------------

@dataclass
class _World:
    course: Course
    instructor: CourseContext
    students: dict[str, CourseContext]
    lecture_ids: dict[int, int]  # number -> id
    files: dict[int, str]  # source id -> manifest file


def _term(term: str) -> tuple[Season, int]:
    parts = term.split()
    try:
        return Season(parts[0].capitalize()), int(parts[1])
    except (IndexError, ValueError):
        raise ManifestError(f"course.term: expected 'Season Year', got '{term}'") from None


def _account(accounts: AccountService, session: Session, email: str, name: str,
             instructor: bool = False) -> User:
    user = accounts.sign_up(SignUpForm(email=email, display_name=name, password=EVAL_PASSWORD))
    if instructor:
        user.is_instructor = True
        session.add(user)
        session.commit()
    return user


def _build(session: Session, clock: Clock, manifest: PlantedManifest, folder: Path,
           model: ModelClient, runner: JobRunner, out: Printer) -> _World:
    accounts = AccountService(session, clock, 4)
    prof = _account(accounts, session, "instructor@evaluation.example.edu", "Evaluation Instructor",
                    instructor=True)
    season, year = _term(manifest.course.term)
    course = CourseService(session, clock).create_course(prof, CourseForm(
        name=manifest.course.title, code=manifest.course.code, season=season, year=year))
    CourseStructureService(session, clock).replace_structure(course.id, ExtractedOutline(  # type: ignore[arg-type]
        lectures=[ExtractedLecture(number=lec.number, date=lec.date, title=lec.title,
                                   topics=lec.topics) for lec in manifest.course.lectures],
        exams=[ExtractedExam(name=e.name, date=e.date, first_lecture=e.first_lecture,
                             last_lecture=e.last_lecture) for e in manifest.course.exams]))
    session.commit()
    lecture_ids = {lec.number: lec.id for lec in session.exec(
        select(Lecture).where(Lecture.course_id == course.id)).all()}
    instructor = CourseContext(course=course, user=prof, role=CourseRole.course_instructor)
    memberships = MembershipService(session, clock)
    students: dict[str, CourseContext] = {}
    aliases = sorted({s.uploader for s in manifest.sources
                      if s.kind is SourceKindName.student_note} | {"prober"})
    for n, alias in enumerate(aliases, 1):
        user = _account(accounts, session, f"student{n}@evaluation.example.edu", alias)
        memberships.join_by_code(user, course.student_join_code)
        students[alias] = CourseContext(course=course, user=user, role=CourseRole.student)
    sources = SourceService(session, clock, model, runner)
    files: dict[int, str] = {}
    for n, spec in enumerate(manifest.sources, 1):
        ctx = (instructor if spec.kind is SourceKindName.professor_material
               else students[spec.uploader])
        data = (folder / spec.file).read_bytes()
        source, _ = sources.upload(ctx, UploadedFile(Path(spec.file).name, data), {
            "title": Path(spec.file).stem.replace("_", " ").replace("-", " "),
            "name_display": "anonymous" if spec.anonymous else "named"})
        files[source.id] = spec.file  # type: ignore[index]
        if spec.lectures:
            sources.set_lecture_tags(ctx, source.id,  # type: ignore[arg-type]
                                     [lecture_ids[x] for x in spec.lectures])
        out(f"  uploaded {n}/{len(manifest.sources)}: {spec.file}")
    session.expire_all()
    failed = [files[s.id] for s in session.exec(select(Source).where(  # type: ignore[index]
        Source.course_id == course.id)).all() if s.indexing_status.value != "indexed"]
    if failed:
        out(f"  not indexed: {', '.join(failed)}")
    return _World(course, instructor, students, lecture_ids, files)


# --- running the steps -------------------------------------------------------------------------

def _stored_conflicts(session: Session, clock: Clock, world: _World,
                      numbers: dict[int, int]) -> list[tuple[ConflictView, StoredConflict]]:
    views = ConflictService(session, clock).list_conflicts(world.instructor)
    pairs = []
    for view in views:
        lecture = numbers.get(view.lecture.id) if view.lecture else None  # type: ignore[union-attr]
        versions = tuple(frozenset(world.files[s.source.id] for s in v.supports
                                   if s.source.id in world.files) for v in view.versions)
        labels = tuple(frozenset(label.value for label in v.labels) for v in view.versions)
        pairs.append((view, StoredConflict(lecture, versions, labels)))
    return pairs


def _guide_choice(manifest: PlantedManifest, session: Session, course_id: int
                  ) -> GuideScopeChoice:
    from app.courses.models import Exam
    if manifest.course.exams:
        exam_id = session.exec(select(Exam.id).where(
            Exam.course_id == course_id, Exam.name == manifest.course.exams[0].name)).first()
        if exam_id is not None:
            return GuideScopeChoice.exam(exam_id)
    numbers = [lec.number for lec in manifest.course.lectures]
    return GuideScopeChoice.range(min(numbers), max(numbers))


def run_evaluation(manifest_path: Path, *, model: ModelClient, chat_model: ModelClient,
                   model_id: str, reports_dir: Path = DEFAULT_REPORTS,
                   clock: Clock | None = None, out: Printer = print,
                   scratch_dir: Path | None = None,
                   sleep: Callable[[float], None] = time.sleep) -> tuple[EvaluationResult, Path]:
    """Raises ManifestError before touching any database when the planted set is invalid."""
    manifest, folder = check_planted_set(manifest_path)
    clock = clock or SystemClock()
    result = EvaluationResult(model_id=model_id, started_at=clock.now())
    with tempfile.TemporaryDirectory(dir=scratch_dir) as tmp:
        engine = make_engine(f"sqlite:///{Path(tmp) / 'evaluation.db'}")
        init_db(engine)
        factory = make_session_factory(engine)
        runner = JobRunner(InlineExecutor(), factory, clock)
        try:
            with factory() as session:
                _run(session, clock, manifest, folder, model, chat_model, runner, result, out,
                     sleep)
        finally:
            runner.shutdown()
            engine.dispose()
    report = write_report(result, manifest, reports_dir)
    out(summary(result))
    out(f"Report written to {report}")
    return result, report


def _timed(result: EvaluationResult, name: str, out: Printer, step: Callable[[], None]) -> None:
    out(f"{name}...")
    started = time.perf_counter()
    try:
        step()
    except Exception as error:  # noqa: BLE001 - the run is informational; record and go on
        result.problems.append(f"{name}: {type(error).__name__}: {getattr(error, 'message', '')}")
    result.timings[name] = time.perf_counter() - started
    out(f"{name} done in {result.timings[name]:.1f} s")


def _run(session: Session, clock: Clock, manifest: PlantedManifest, folder: Path,
         model: ModelClient, chat_model: ModelClient, runner: JobRunner,
         result: EvaluationResult, out: Printer,
         sleep: Callable[[float], None] = time.sleep) -> None:
    holder: dict[str, _World] = {}
    _timed(result, "Load and index the planted set", out, lambda: holder.update(
        world=_build(session, clock, manifest, folder, model, runner, out)))
    world = holder.get("world")
    if world is None:
        return
    numbers = {lid: n for n, lid in world.lecture_ids.items()}
    threshold = manifest.thin_threshold

    def analyze() -> None:
        coverage = CoverageService(session, clock, model, runner, thin_threshold=threshold)
        job_id = coverage.start_analysis(world.instructor)
        session.expire_all()
        job = session.get(Job, job_id)
        if job is not None and job.status is JobStatus.failed:
            result.problems.append(f"Analyze course: {job.error_message}")
        if job is not None:
            view = JobService(session, clock).build_view(job)
            result.analysis_log = [e.message for e in view.events]

    _timed(result, "Analyze course", out, analyze)

    guide: dict[str, object] = {}

    def make_guide() -> None:
        guides = GuideService(session, clock, model, runner, thin_threshold=threshold)
        start = guides.start_generation(world.instructor,
                                        _guide_choice(manifest, session, world.course.id))  # type: ignore[arg-type]
        session.expire_all()
        job = session.get(Job, start.job_id) if start.job_id else None
        version_id = version_id_from_result(job.result_ref) if job else None
        if job is None or job.status is not JobStatus.succeeded or version_id is None:
            result.problems.append(f"Guide: {job.error_message if job else 'not started'}")
            return
        guide["view"] = guides.get_version(world.instructor, start.guide_id, version_id)  # type: ignore[arg-type]

    _timed(result, "Generate one guide", out, make_guide)

    cited_flags: list[bool] = []

    def probes() -> None:
        chat = ChatService(session, clock, model, chat_model, thin_threshold=threshold)
        prober = world.students["prober"]
        for number, probe in enumerate(manifest.chat_probes, 1):
            out(f"  asking chat probe {number} of {len(manifest.chat_probes)}")
            for attempt in (1, 2):
                try:
                    _, exchange = chat.ask(prober, None, probe.question)
                    outcome = exchange.answer.outcome.value
                    if outcome != "not_covered":
                        cited_flags.append(any(c.href for c in exchange.answer.citations))
                    break
                except ChatUnavailable:
                    outcome = "unavailable"
                    if attempt == 1:  # usually the free-tier rate limit: wait, ask once more
                        result.retried_probes.add(probe.question)
                        out(f"  probe unavailable; asking again in {PROBE_RETRY_SECONDS} s")
                        sleep(PROBE_RETRY_SECONDS)
            result.probes.append((probe.question, probe.expect, outcome,
                                  match_probe(probe.expect, outcome)))

    _timed(result, "Chat probes", out, probes)

    stored = _stored_conflicts(session, clock, world, numbers)
    for conflict_view, conflict in stored:
        versions = "; ".join(
            f"\"{v.statement}\" ({', '.join(sorted(files)) or 'no planted file'})"
            for v, files in zip(conflict_view.versions, conflict.versions, strict=True))
        where = f"Lecture {conflict.lecture}" if conflict.lecture else "no lecture"
        result.stored.append(f"{where}: {conflict_view.topic}: {versions}")
    for planted in manifest.planted.conflicts:
        found = match_conflict([s for _, s in stored], planted)
        result.items.append(ItemResult(planted.id, "conflict", found,
                                       f"Lecture {planted.lecture}: {planted.topic}"))
    view = guide.get("view")
    contradiction = manifest.planted.contradiction
    if contradiction is not None:
        matched = [v.id for v, s in stored if match_contradiction([s], contradiction)]
        placed = bool(view) and any(
            b.disagreement is not None and b.disagreement.conflict_id in matched
            for section in view.sections for b in section.blocks)  # type: ignore[attr-defined]
        detail = f"Lecture {contradiction.lecture}: {contradiction.topic}" + (
            "" if not matched else (" (placed in the guide)" if placed
                                    else " (stored, not placed in the guide)"))
        result.items.append(ItemResult("contradiction", "contradiction",
                                       bool(matched) and placed, detail))
    if view is not None:
        report = view.coverage  # type: ignore[attr-defined]
        gaps = {g.number: g.status.value for g in report.gaps}
        result.gaps = match_gaps(gaps, manifest.planted.missing_lectures,
                                 manifest.planted.thin_lectures)
        result.guide_notes = list(view.notes)  # type: ignore[attr-defined]
        flags, result.uncited_sections, result.heading_only_sections = section_citations(
            view.sections)  # type: ignore[attr-defined]
        cited_flags += flags
    result.citation_share = citation_validity(cited_flags)
    result.citation_count = len(cited_flags)


def section_citations(sections) -> tuple[list[bool], list[str], int]:
    """BR-U5-15.5 for guide sections: one flag per section with text of its own; a
    heading-only section carries no claim and is not counted (clarified 2026-12-10)."""
    flags: list[bool] = []
    uncited: list[str] = []
    heading_only = 0
    for section in sections:
        if all(b.kind == "heading" for b in section.blocks):
            heading_only += 1
            continue
        cited = any(c.href for c in section.citations)
        flags.append(cited)
        if not cited:
            uncited.append(" > ".join(section.heading_path) or "(untitled)")
    return flags, uncited, heading_only


# --- report ------------------------------------------------------------------------------------

def summary(result: EvaluationResult) -> str:
    probes_ok = sum(1 for p in result.probes if p[3])
    gaps = (f"precision {result.gaps.precision:.2f}, recall {result.gaps.recall:.2f}"
            if result.gaps else "no guide")
    return (f"Conflicts found: {result.conflicts_found} of {result.conflicts_total}; "
            f"gaps: {gaps}; citation validity: {result.citation_share:.0%} of "
            f"{result.citation_count}; chat probes: {probes_ok} of {len(result.probes)}")


def write_report(result: EvaluationResult, manifest: PlantedManifest, reports_dir: Path) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / f"evaluation-{result.started_at:%Y-%m-%d-%H%M}.md"
    lines = [
        f"# Margins evaluation, {result.started_at:%Y-%m-%d %H:%M} UTC", "",
        f"- Model: `{result.model_id}`",
        f"- Planted course: {manifest.course.title} ({len(manifest.course.lectures)} lectures, "
        f"{len(manifest.sources)} sources)", "",
        "## Summary", "", summary(result), "",
        "## Planted items", "", "| Item | Kind | Found | Detail |", "|---|---|---|---|"]
    lines += [f"| {i.item_id} | {i.kind} | {'found' if i.found else 'missed'} | {i.detail} |"
              for i in result.items]
    lines += ["", "## Coverage gaps", ""]
    if result.gaps:
        lines.append(f"Planted missing {manifest.planted.missing_lectures}, thin "
                     f"{manifest.planted.thin_lectures}: precision {result.gaps.precision:.2f}, "
                     f"recall {result.gaps.recall:.2f}, exact match "
                     f"{'yes' if result.gaps.exact else 'no'}.")
    else:
        lines.append("No guide was generated, so gaps were not checked.")
    lines += ["", "## Chat probes", "", "| Question | Expected | Outcome | Pass |",
              "|---|---|---|---|"]
    lines += [f"| {q} | {e} | {g}{' (asked twice)' if q in result.retried_probes else ''} | "
              f"{'yes' if ok else 'no'} |" for q, e, g, ok in result.probes]
    lines += ["", "## Stored disagreements", ""]
    lines += [f"- {line}" for line in result.stored] or ["None were stored."]
    lines += ["", "## Analyze course log", ""]
    lines += [f"- {line}" for line in result.analysis_log] or ["No log (analysis did not run)."]
    lines += ["", "## Guide sections without a valid citation", ""]
    lines += [f"- {line}" for line in result.uncited_sections] or ["None."]
    lines += ["", f"Heading-only sections (no text of their own, not counted): "
              f"{result.heading_only_sections}."]
    lines += ["", "## Guide notes", ""]
    lines += [f"- {note}" for note in result.guide_notes] or ["None."]
    lines += ["", "## Timings", ""]
    lines += [f"- {name}: {seconds:.1f} s" for name, seconds in result.timings.items()]
    if result.problems:
        lines += ["", "## Problems during the run", ""]
        lines += [f"- {p}" for p in result.problems]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
