"""Refresh: course instructors start a site import (US-3.3; frontend-components 2, 8)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.clock import Clock
from app.courses.models import CourseContext
from app.db import get_session
from app.errors import JobAlreadyActive
from app.ingestion.site.service import SiteImportService
from app.jobs.runner import JobRunner
from app.llm.deps import get_model_client
from app.llm.types import ModelClient
from app.web.deps import get_clock, get_job_runner, require_course_instructor
from app.web.htmx import flash, redirect

router = APIRouter()

MSG_IMPORT_STARTED = "Importing the course website. Progress is shown below."
MSG_IMPORT_RUNNING = "An import of the course website is already running."


@router.post("/courses/{course_id}/import")
def start_import(request: Request, ctx: CourseContext = Depends(require_course_instructor),
                 session: Session = Depends(get_session), clock: Clock = Depends(get_clock),
                 model: ModelClient = Depends(get_model_client),
                 runner: JobRunner = Depends(get_job_runner)) -> Response:
    service = SiteImportService(session, clock, model, runner,
                                request.app.state.fetcher_factory)
    try:
        service.start_import(ctx)
        flash(request, MSG_IMPORT_STARTED)
    except JobAlreadyActive:
        flash(request, MSG_IMPORT_RUNNING)
    return redirect(request, f"/courses/{ctx.course.id}")
