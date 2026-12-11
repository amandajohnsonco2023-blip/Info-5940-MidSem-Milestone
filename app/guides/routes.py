"""Guide pages (frontend-components.md section 9; US-7.1 to US-7.5, US-8.1, US-8.2).

Guide and version IDs are always looked up with the course ID (AS6); non-members get U1's 404
from `require_member`.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.clock import Clock
from app.config import Settings
from app.courses.models import CourseContext
from app.courses.structure import CourseStructureService
from app.db import get_session
from app.errors import NotFound, PermissionDenied, ValidationFailed
from app.guides.scopes import GuideScopeChoice
from app.guides.service import (
    MSG_ALREADY_RUNNING,
    MSG_EMPTY_SCOPE,
    MSG_FAILED,
    GuideService,
    version_id_from_result,
)
from app.guides.views import GenerationStart
from app.jobs.enums import JobKind, JobStatus
from app.jobs.runner import JobRunner
from app.jobs.services import JobService
from app.llm.deps import get_model_client
from app.llm.types import ModelClient
from app.services_base import MSG_COURSE_INSTRUCTORS_ONLY
from app.web.deps import (
    form_data,
    get_clock,
    get_job_runner,
    get_settings_dep,
    require_member,
)
from app.web.htmx import flash, redirect, render

router = APIRouter()

MSG_CHOOSE = "Choose an exam or a lecture range."
MSG_VERSION_DELETED = "Version {number} was deleted."
MSG_GUIDE_DELETED = "The guide was deleted."


def guide_service(session: Session = Depends(get_session), clock: Clock = Depends(get_clock),
                  model: ModelClient = Depends(get_model_client),
                  runner: JobRunner = Depends(get_job_runner),
                  settings: Settings = Depends(get_settings_dep)) -> GuideService:
    return GuideService(session, clock, model, runner, thin_threshold=settings.thin_threshold,
                        time_budget_seconds=settings.guide_time_budget_seconds)


def _base(ctx: CourseContext) -> str:
    return f"/courses/{ctx.course.id}/guides"


def _progress_url(ctx: CourseContext, start: GenerationStart) -> str:
    return f"{_base(ctx)}/{start.guide_id or 0}/progress?job={start.job_id}"


# --- Guides page (US-7.5) ----------------------------------------------------------------------

@router.get("/courses/{course_id}/guides")
def guides_page(request: Request, ctx: CourseContext = Depends(require_member),
                service: GuideService = Depends(guide_service)) -> Response:
    return render(request, "guides/index.html", {
        "course_ctx": ctx, "groups": service.list_guides(ctx)})


# --- Generate form (US-7.1, US-7.4) ------------------------------------------------------------

def _form_page(request: Request, ctx: CourseContext, session: Session, clock: Clock,
               values: dict[str, str] | None = None, errors: dict[str, str] | None = None,
               empty_scope=None, status: int = 200) -> Response:
    outline = CourseStructureService(session, clock).get_outline(ctx.course.id)
    lectures = outline.lectures
    values = values or {}
    if lectures:
        values.setdefault("first", str(lectures[0].number))
        values.setdefault("last", str(lectures[-1].number))
    exams = list(outline.exams)
    values.setdefault("kind", "exam" if any(e.range_status.value == "complete" for e in exams)
                      else "range")
    return render(request, "guides/new.html", {
        "course_ctx": ctx, "outline": outline, "exams": exams, "values": values,
        "errors": errors or {}, "empty_scope": empty_scope,
        "empty_message": MSG_EMPTY_SCOPE if empty_scope else None}, status_code=status)


def _parse_choice(fields: dict[str, str]) -> GuideScopeChoice:
    kind = fields.get("kind", "")
    try:
        if kind == "whole":
            return GuideScopeChoice.whole()
        if kind == "exam" and fields.get("exam_id", "").isdigit():
            return GuideScopeChoice.exam(int(fields["exam_id"]))
        if kind == "range" and fields.get("first", "").isdigit() \
                and fields.get("last", "").isdigit():
            return GuideScopeChoice.range(int(fields["first"]), int(fields["last"]))
    except ValueError:
        pass
    raise ValidationFailed({"scope": MSG_CHOOSE})


def _started(request: Request, ctx: CourseContext, start: GenerationStart) -> Response:
    if start.already_running:
        flash(request, MSG_ALREADY_RUNNING)
    return redirect(request, _progress_url(ctx, start))


@router.get("/courses/{course_id}/guides/new")
def new_guide(request: Request, ctx: CourseContext = Depends(require_member),
              session: Session = Depends(get_session),
              clock: Clock = Depends(get_clock)) -> Response:
    return _form_page(request, ctx, session, clock)


@router.post("/courses/{course_id}/guides/new")
def start_guide(request: Request, ctx: CourseContext = Depends(require_member),
                fields: dict[str, str] = Depends(form_data),
                service: GuideService = Depends(guide_service),
                session: Session = Depends(get_session),
                clock: Clock = Depends(get_clock)) -> Response:
    values = {k: fields.get(k, "") for k in ("kind", "exam_id", "first", "last")}
    try:
        start = service.start_generation(ctx, _parse_choice(fields))
    except ValidationFailed as exc:
        return _form_page(request, ctx, session, clock, values, exc.errors, status=422)
    if start.empty_scope is not None:
        return _form_page(request, ctx, session, clock, values, empty_scope=start.empty_scope)
    return _started(request, ctx, start)


@router.post("/courses/{course_id}/guides/{guide_id}/regenerate")
def regenerate(guide_id: int, request: Request, ctx: CourseContext = Depends(require_member),
               service: GuideService = Depends(guide_service)) -> Response:
    try:
        start = service.regenerate(ctx, guide_id)
    except ValidationFailed as exc:
        flash(request, next(iter(exc.errors.values()), MSG_FAILED), "error")
        return redirect(request, f"{_base(ctx)}/{guide_id}")
    if start.empty_scope is not None:
        flash(request, MSG_EMPTY_SCOPE, "error")
        return redirect(request, f"{_base(ctx)}/{guide_id}")
    return _started(request, ctx, start)


# --- Progress (Q24: A) -------------------------------------------------------------------------

def _guide_job(ctx: CourseContext, session: Session, clock: Clock, job: int):
    view = JobService(session, clock).get_status(ctx, job)  # 404 for other courses
    if view.kind is not JobKind.guide_generation:
        raise NotFound("Job not found")
    return view


def _latest_or_none(service: GuideService, ctx: CourseContext, guide_id: int) -> int | None:
    try:
        return service.latest_version_id(ctx, guide_id)
    except NotFound:
        return None


@router.get("/courses/{course_id}/guides/{guide_id}/progress")
def progress_page(guide_id: int, request: Request, job: int = 0,
                  ctx: CourseContext = Depends(require_member),
                  service: GuideService = Depends(guide_service),
                  session: Session = Depends(get_session),
                  clock: Clock = Depends(get_clock)) -> Response:
    view = _guide_job(ctx, session, clock, job)
    target = _finished_target(ctx, service, guide_id, view)
    if target is not None:
        return redirect(request, target)
    return render(request, "guides/progress.html", {
        "course_ctx": ctx, "guide_id": guide_id, "job": view,
        "latest_version_id": _latest_or_none(service, ctx, guide_id),
        "failed_message": MSG_FAILED})


def _finished_target(ctx: CourseContext, service: GuideService, guide_id: int,
                     view) -> str | None:
    if view.status is not JobStatus.succeeded:
        return None
    version_id = version_id_from_result(view.result_ref)
    if version_id is None:
        return None
    try:
        owner = service.version_guide_id(ctx, version_id)
    except NotFound:
        return None  # deleted since: the page says Done
    return f"{_base(ctx)}/{owner}/versions/{version_id}"


@router.get("/courses/{course_id}/guides/{guide_id}/progress/status")
def progress_status(guide_id: int, request: Request, job: int = 0,
                    ctx: CourseContext = Depends(require_member),
                    service: GuideService = Depends(guide_service),
                    session: Session = Depends(get_session),
                    clock: Clock = Depends(get_clock)) -> Response:
    """Polled by HTMX: the job partial while it runs, HX-Redirect to the new version when it
    succeeds, the failed panel with "Try again" when it fails."""
    view = _guide_job(ctx, session, clock, job)
    target = _finished_target(ctx, service, guide_id, view)
    if target is not None:
        return redirect(request, target)
    return render(request, "guides/partials/progress_status.html", {
        "course_ctx": ctx, "guide_id": guide_id, "job": view, "failed_message": MSG_FAILED})


# --- Versions (US-7.2, US-7.5) -----------------------------------------------------------------

@router.get("/courses/{course_id}/guides/{guide_id}")
def latest(guide_id: int, request: Request, ctx: CourseContext = Depends(require_member),
           service: GuideService = Depends(guide_service)) -> Response:
    version_id = service.latest_version_id(ctx, guide_id)
    return redirect(request, f"{_base(ctx)}/{guide_id}/versions/{version_id}")


@router.get("/courses/{course_id}/guides/{guide_id}/versions/{version_id}")
def version_page(guide_id: int, version_id: int, request: Request,
                 ctx: CourseContext = Depends(require_member),
                 service: GuideService = Depends(guide_service)) -> Response:
    view = service.get_version(ctx, guide_id, version_id)
    return render(request, "guides/version.html", {"course_ctx": ctx, "v": view})


@router.get("/courses/{course_id}/guides/{guide_id}/compare")
def compare_page(guide_id: int, request: Request, older: str = "", newer: str = "",
                 ctx: CourseContext = Depends(require_member),
                 service: GuideService = Depends(guide_service)) -> Response:
    diff = service.compare_versions(ctx, guide_id, int(older) if older.isdigit() else None,
                                    int(newer) if newer.isdigit() else None)
    return render(request, "guides/compare.html", {
        "course_ctx": ctx, "guide_id": guide_id, "diff": diff,
        "versions": service.version_refs(ctx, guide_id)})


# --- Delete (course instructors; Could) --------------------------------------------------------

@router.get("/courses/{course_id}/guides/{guide_id}/versions/{version_id}/delete")
def confirm_delete_version(guide_id: int, version_id: int, request: Request,
                           ctx: CourseContext = Depends(require_member),
                           service: GuideService = Depends(guide_service)) -> Response:
    view = service.get_version(ctx, guide_id, version_id)
    if not view.can_delete:
        raise PermissionDenied(MSG_COURSE_INSTRUCTORS_ONLY)
    return render(request, "guides/confirm_delete.html", {
        "course_ctx": ctx, "v": view, "what": "version",
        "action": f"{_base(ctx)}/{guide_id}/versions/{version_id}/delete",
        "message": f"Delete version {view.number} of this guide? This can't be undone."})


@router.get("/courses/{course_id}/guides/{guide_id}/delete")
def confirm_delete_guide(guide_id: int, request: Request,
                         ctx: CourseContext = Depends(require_member),
                         service: GuideService = Depends(guide_service)) -> Response:
    version_id = service.latest_version_id(ctx, guide_id)
    view = service.get_version(ctx, guide_id, version_id)
    if not view.can_delete:
        raise PermissionDenied(MSG_COURSE_INSTRUCTORS_ONLY)
    count = len(view.versions)
    noun = "version" if count == 1 else "versions"
    return render(request, "guides/confirm_delete.html", {
        "course_ctx": ctx, "v": view, "what": "guide",
        "action": f"{_base(ctx)}/{guide_id}/delete",
        "message": f"Delete this guide and all {count} {noun}? This can't be undone."})


@router.post("/courses/{course_id}/guides/{guide_id}/versions/{version_id}/delete")
def delete_version(guide_id: int, version_id: int, request: Request,
                   ctx: CourseContext = Depends(require_member),
                   service: GuideService = Depends(guide_service)) -> Response:
    number, latest_id = service.delete_version(ctx, guide_id, version_id)
    if latest_id is None:
        flash(request, MSG_GUIDE_DELETED)
        return redirect(request, _base(ctx))
    flash(request, MSG_VERSION_DELETED.format(number=number))
    return redirect(request, f"{_base(ctx)}/{guide_id}/versions/{latest_id}")


@router.post("/courses/{course_id}/guides/{guide_id}/delete")
def delete_guide(guide_id: int, request: Request, ctx: CourseContext = Depends(require_member),
                 service: GuideService = Depends(guide_service)) -> Response:
    service.delete_guide(ctx, guide_id)
    flash(request, MSG_GUIDE_DELETED)
    return redirect(request, _base(ctx))
