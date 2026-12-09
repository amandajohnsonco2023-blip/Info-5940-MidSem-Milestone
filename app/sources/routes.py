"""Note pages: upload, processing, tags, name display, replace, delete, retry, note, Notes
(frontend-components sections 3-6 and 8). Routes parse input; services decide (BR-U2-2)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.clock import Clock
from app.courses.models import CourseContext
from app.courses.structure import CourseStructureService
from app.db import get_session
from app.errors import NotFound, ValidationFailed
from app.ingestion.limits import UPLOAD_MAX_BYTES
from app.ingestion.service import IngestionService
from app.jobs.models import Job
from app.jobs.runner import JobRunner
from app.jobs.services import JobService
from app.llm.deps import get_model_client
from app.llm.types import ModelClient
from app.sources.enums import SourceAction
from app.sources.service import SourceService, UploadedFile
from app.sources.views import SourceFilters
from app.web.deps import get_clock, get_job_runner, page_extensions, require_member
from app.web.htmx import flash, redirect, render

router = APIRouter()

MSG_DELETED = "Note deleted"
MSG_TAGS_SAVED = "Tags saved"
MSG_NAME_SAVED = "Name display saved"
MSG_RETRY_STARTED = "Indexing started again"
MSG_REPLACING = "Uploading the new version. The previous version stays until it is indexed."


async def upload_form(request: Request) -> tuple[dict[str, str], UploadedFile | None]:
    """Text fields plus the uploaded file, read with a 5 MB + 1 byte limit (BR-U2-1.4)."""
    form = await request.form()
    fields = {k: v for k, v in form.items() if isinstance(v, str)}
    upload = form.get("file")
    if upload is None or isinstance(upload, str) or not upload.filename:
        return fields, None
    data = await upload.read(UPLOAD_MAX_BYTES + 1)
    await upload.close()
    return fields, UploadedFile(upload.filename, data)


async def tag_form(request: Request) -> tuple[str, list[int]]:
    form = await request.form()
    ids = [int(v) for v in form.getlist("lecture_id") if isinstance(v, str) and v.isdigit()]
    return str(form.get("action") or "save"), ids


def source_service(request: Request, session: Session = Depends(get_session),
                   clock: Clock = Depends(get_clock),
                   model: ModelClient = Depends(get_model_client),
                   runner: JobRunner = Depends(get_job_runner)) -> SourceService:
    return SourceService(session, clock, model, runner)


def _base(ctx: CourseContext) -> str:
    return f"/courses/{ctx.course.id}"


def _has_schedule(session: Session, clock: Clock, ctx: CourseContext) -> bool:
    return CourseStructureService(session, clock).get_outline(ctx.course.id).has_schedule


# --- upload (US-4.1, US-4.3, US-4.7) ----------------------------------------------------------


def _upload_page(request: Request, ctx: CourseContext, values: dict, errors: dict,
                 status: int = 200) -> Response:
    return render(request, "sources/upload.html",
                  {"course_ctx": ctx, "values": values, "errors": errors},
                  partial="sources/partials/upload_form.html", status_code=status)


@router.get("/courses/{course_id}/sources/new")
def upload_page(request: Request, ctx: CourseContext = Depends(require_member)) -> Response:
    return _upload_page(request, ctx, {"name_display": "anonymous"}, {})


@router.post("/courses/{course_id}/sources/new")
def upload(request: Request, ctx: CourseContext = Depends(require_member),
           data: tuple[dict[str, str], UploadedFile | None] = Depends(upload_form),
           service: SourceService = Depends(source_service)) -> Response:
    fields, file = data
    values = {"title": fields.get("title", ""),
              "name_display": fields.get("name_display", "anonymous")}
    try:
        source, _ = service.upload(ctx, file, fields)
    except ValidationFailed as exc:
        return _upload_page(request, ctx, values, exc.errors, status=422)
    return redirect(request, f"{_base(ctx)}/sources/{source.id}/processing")


# --- processing view (Q16: A) ---------------------------------------------------------------


@router.get("/courses/{course_id}/sources/{source_id}/processing")
def processing(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
               service: SourceService = Depends(source_service),
               session: Session = Depends(get_session),
               clock: Clock = Depends(get_clock)) -> Response:
    source = service.get_owned(ctx, source_id, SourceAction.replace)  # uploader only
    detail = service.get_source(ctx, source_id)
    job = session.get(Job, source.processing_job_id) if source.processing_job_id else None
    view = JobService(session, clock).build_view(job) if job else None
    return render(request, "sources/processing.html",
                  {"course_ctx": ctx, "detail": detail, "job": view,
                   "has_schedule": _has_schedule(session, clock, ctx)},
                  partial="sources/partials/processing_status.html")


# --- tags (US-4.2) ----------------------------------------------------------------------------


def _tag_page(request: Request, ctx: CourseContext, service: SourceService, session: Session,
              clock: Clock, source_id: int, errors: dict, status: int = 200) -> Response:
    source = service.get_owned(ctx, source_id, SourceAction.edit_tags)
    if not _has_schedule(session, clock, ctx):
        raise NotFound("This course has no lecture schedule")
    detail = service.get_source(ctx, source_id)
    lectures = CourseStructureService(session, clock).get_outline(ctx.course.id).lectures
    return render(request, "sources/tags.html", {
        "course_ctx": ctx, "detail": detail, "lectures": lectures,
        "checked_ids": set(detail.source.lecture_ids),
        "suggested_ids": list(source.suggested_lecture_ids), "errors": errors,
    }, status_code=status)


@router.get("/courses/{course_id}/sources/{source_id}/tags")
def tags_page(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
              service: SourceService = Depends(source_service),
              session: Session = Depends(get_session),
              clock: Clock = Depends(get_clock)) -> Response:
    return _tag_page(request, ctx, service, session, clock, source_id, {})


@router.post("/courses/{course_id}/sources/{source_id}/tags")
def save_tags(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
              data: tuple[str, list[int]] = Depends(tag_form),
              service: SourceService = Depends(source_service),
              session: Session = Depends(get_session),
              clock: Clock = Depends(get_clock)) -> Response:
    action, lecture_ids = data
    if not _has_schedule(session, clock, ctx):
        raise NotFound("This course has no lecture schedule")
    try:
        service.set_lecture_tags(ctx, source_id, [] if action == "untag" else lecture_ids)
    except ValidationFailed as exc:
        return _tag_page(request, ctx, service, session, clock, source_id, exc.errors, 422)
    flash(request, MSG_TAGS_SAVED)
    return redirect(request, f"{_base(ctx)}/sources/{source_id}")


# --- name display, delete, retry ---------------------------------------------------------------


@router.post("/courses/{course_id}/sources/{source_id}/anonymity")
async def change_name_display(source_id: int, request: Request,
                              ctx: CourseContext = Depends(require_member),
                              service: SourceService = Depends(source_service)) -> Response:
    form = await request.form()
    service.set_anonymity(ctx, source_id, form.get("name_display") != "named")
    flash(request, MSG_NAME_SAVED)
    return redirect(request, f"{_base(ctx)}/sources/{source_id}")


@router.post("/courses/{course_id}/sources/{source_id}/delete")
def delete_source(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
                  service: SourceService = Depends(source_service)) -> Response:
    service.delete(ctx, source_id)
    flash(request, MSG_DELETED)
    return redirect(request, f"{_base(ctx)}/notes")


@router.post("/courses/{course_id}/sources/{source_id}/retry")
def retry(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
          session: Session = Depends(get_session), clock: Clock = Depends(get_clock),
          model: ModelClient = Depends(get_model_client),
          runner: JobRunner = Depends(get_job_runner)) -> Response:
    try:
        IngestionService(session, clock, model, runner).retry_indexing(ctx, source_id)
    except ValidationFailed as exc:
        flash(request, next(iter(exc.errors.values())), "error")
        return redirect(request, f"{_base(ctx)}/sources/{source_id}")
    flash(request, MSG_RETRY_STARTED)
    return redirect(request, f"{_base(ctx)}/sources/{source_id}")


# --- replace (US-4.6) ----------------------------------------------------------------------------


def _replace_page(request: Request, ctx: CourseContext, service: SourceService, source_id: int,
                  errors: dict, status: int = 200) -> Response:
    service.get_owned(ctx, source_id, SourceAction.replace)
    return render(request, "sources/replace.html",
                  {"course_ctx": ctx, "detail": service.get_source(ctx, source_id),
                   "errors": errors},
                  partial="sources/partials/replace_form.html", status_code=status)


@router.get("/courses/{course_id}/sources/{source_id}/replace")
def replace_page(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
                 service: SourceService = Depends(source_service)) -> Response:
    return _replace_page(request, ctx, service, source_id, {})


@router.post("/courses/{course_id}/sources/{source_id}/replace")
def replace(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
            data: tuple[dict[str, str], UploadedFile | None] = Depends(upload_form),
            service: SourceService = Depends(source_service)) -> Response:
    try:
        service.replace_file(ctx, source_id, data[1])
    except ValidationFailed as exc:
        return _replace_page(request, ctx, service, source_id, exc.errors, 422)
    flash(request, MSG_REPLACING)
    return redirect(request, f"{_base(ctx)}/sources/{source_id}")


# --- note page and Notes page (US-4.4) -----------------------------------------------------------


@router.get("/courses/{course_id}/sources/{source_id}")
def note_page(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
              service: SourceService = Depends(source_service),
              session: Session = Depends(get_session),
              clock: Clock = Depends(get_clock)) -> Response:
    detail = service.get_source(ctx, source_id)
    job = None
    if detail.processing_job_id is not None:
        row = session.get(Job, detail.processing_job_id)
        if row is not None and row.status.is_active:
            job = JobService(session, clock).build_view(row)
    extra = page_extensions(request, "note_page", session, ctx, source_id=source_id)  # U3
    return render(request, "sources/note.html",
                  {"course_ctx": ctx, "detail": detail, "job": job, **extra})


def _filters(value: str) -> SourceFilters:
    if value == "instructor":
        return SourceFilters(instructor_only=True)
    if value == "untagged":
        return SourceFilters(untagged=True)
    if value.startswith("lecture:") and value[8:].isdigit():
        return SourceFilters(lecture_id=int(value[8:]))
    return SourceFilters()


@router.get("/courses/{course_id}/notes")
def notes_page(request: Request, filter: str = "", ctx: CourseContext = Depends(require_member),
               service: SourceService = Depends(source_service),
               session: Session = Depends(get_session),
               clock: Clock = Depends(get_clock)) -> Response:
    outline = CourseStructureService(session, clock).get_outline(ctx.course.id)
    return render(request, "sources/notes.html", {
        "course_ctx": ctx, "sources": service.list_sources(ctx, _filters(filter)),
        "filter": filter, "lectures": outline.lectures, "has_schedule": outline.has_schedule,
        **page_extensions(request, "notes_page", session, ctx),  # U3: badges
    })
