"""Job-status partial polled by HTMX (frontend-components section 5; BR-8.7 to BR-8.10)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.clock import Clock
from app.courses.models import CourseContext
from app.db import get_session
from app.jobs.services import JobService
from app.web.deps import get_clock, require_member
from app.web.htmx import render

router = APIRouter()


@router.get("/courses/{course_id}/jobs/{job_id}/status")
def job_status(
    job_id: int,
    request: Request,
    ctx: CourseContext = Depends(require_member),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    view = JobService(session, clock).get_status(ctx, job_id)
    return render(request, "partials/job_status.html", {"job": view})
