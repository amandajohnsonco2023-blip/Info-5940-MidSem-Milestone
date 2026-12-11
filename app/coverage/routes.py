"""Coverage pages for course instructors (U5 frontend-components.md sections 2 and 3;
US-9.1 to US-9.3). Students get U1's 403 from `require_course_instructor`."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.clock import Clock
from app.config import Settings
from app.courses.models import CourseContext
from app.coverage.analysis_plan import ANALYSIS_RUNNING
from app.coverage.service import CoverageService
from app.db import get_session
from app.errors import NotFound, ValidationFailed
from app.jobs.enums import JobKind
from app.jobs.runner import JobRunner
from app.jobs.services import JobService
from app.llm.deps import get_model_client
from app.llm.types import ModelClient
from app.web.deps import (
    form_data,
    get_clock,
    get_job_runner,
    get_settings_dep,
    require_course_instructor,
)
from app.web.htmx import render

router = APIRouter()

REFRESH_EVENT = "coverage-refresh"


def coverage_service(session: Session = Depends(get_session), clock: Clock = Depends(get_clock),
                     model: ModelClient = Depends(get_model_client),
                     runner: JobRunner = Depends(get_job_runner),
                     settings: Settings = Depends(get_settings_dep)) -> CoverageService:
    return CoverageService(session, clock, model, runner, thin_threshold=settings.thin_threshold)


@router.get("/courses/{course_id}/coverage")
def coverage_page(request: Request, ctx: CourseContext = Depends(require_course_instructor),
                  service: CoverageService = Depends(coverage_service),
                  session: Session = Depends(get_session),
                  clock: Clock = Depends(get_clock)) -> Response:
    view = service.coverage_view(ctx)
    active = view.analysis.active_job_id
    job = JobService(session, clock).get_status(ctx, active) if active else None
    return render(request, "coverage/index.html", {
        "course_ctx": ctx, "view": view, "job": job})


@router.post("/courses/{course_id}/coverage/candidates/{source_id}/endorse")
def endorse(source_id: int, request: Request,
            ctx: CourseContext = Depends(require_course_instructor),
            service: CoverageService = Depends(coverage_service)) -> Response:
    return render(request, "coverage/partials/candidates.html", {
        "course_ctx": ctx, "candidates": service.endorse_candidate(ctx, source_id)})


def _retry_id(raw: str) -> int | None:
    raw = raw.strip()
    if not raw:
        return None
    if not raw.isdigit():
        raise NotFound("Analysis not found")
    return int(raw)


@router.post("/courses/{course_id}/coverage/analyze")
def analyze(request: Request, ctx: CourseContext = Depends(require_course_instructor),
            fields: dict[str, str] = Depends(form_data),
            service: CoverageService = Depends(coverage_service),
            session: Session = Depends(get_session),
            clock: Clock = Depends(get_clock)) -> Response:
    already = JobService(session, clock).active_job(ctx.course.id, JobKind.course_analysis)  # type: ignore[arg-type]
    try:
        service.start_analysis(ctx, _retry_id(fields.get("retry_job_id", "")))
    except ValidationFailed as exc:
        panel = service.analysis_panel(ctx, False)
        return render(request, "coverage/partials/analysis.html", {
            "course_ctx": ctx, "panel": panel, "job": None,
            "notice": next(iter(exc.errors.values()), None)}, status_code=422)
    return _panel(request, ctx, service, session, clock,
                  notice=ANALYSIS_RUNNING if already else None)


def _panel(request: Request, ctx: CourseContext, service: CoverageService, session: Session,
           clock: Clock, notice: str | None = None) -> Response:
    panel = service.analysis_panel(ctx, True)
    job = (JobService(session, clock).get_status(ctx, panel.active_job_id)
           if panel.active_job_id else None)
    headers = {} if job else {"HX-Trigger": REFRESH_EVENT}
    return render(request, "coverage/partials/analysis.html", {
        "course_ctx": ctx, "panel": panel, "job": job, "notice": notice}, headers=headers)


@router.get("/courses/{course_id}/coverage/analysis/{job_id}/status")
def analysis_status(job_id: int, request: Request,
                    ctx: CourseContext = Depends(require_course_instructor),
                    service: CoverageService = Depends(coverage_service),
                    session: Session = Depends(get_session),
                    clock: Clock = Depends(get_clock)) -> Response:
    """Polled by HTMX while the job runs; when it ends the panel stops polling and the page
    reloads its table (PF4)."""
    view = JobService(session, clock).get_status(ctx, job_id)  # 404 for other courses
    if view.kind is not JobKind.course_analysis:
        raise NotFound("Job not found")
    if not view.is_final:
        return render(request, "coverage/partials/analysis.html", {
            "course_ctx": ctx, "panel": service.analysis_panel(ctx, True), "job": view,
            "notice": None})
    return _panel(request, ctx, service, session, clock)
