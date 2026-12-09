"""The instructor-only Disagreements page and resolve form (frontend-components 4; US-8.2)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.clock import Clock
from app.conflicts.enums import ConflictStatus
from app.conflicts.service import ConflictService
from app.courses.models import CourseContext
from app.courses.structure import CourseStructureService
from app.db import get_session
from app.errors import ValidationFailed
from app.web.deps import form_data, get_clock, require_course_instructor
from app.web.htmx import flash, is_htmx, redirect, render

router = APIRouter()

MSG_RESOLVED = "Resolution saved"
STATUS_FILTERS = {"open": ConflictStatus.open, "resolved": ConflictStatus.resolved, "all": None}


def conflict_service(session: Session = Depends(get_session),
                     clock: Clock = Depends(get_clock)) -> ConflictService:
    return ConflictService(session, clock)


@router.get("/courses/{course_id}/conflicts")
def conflicts_page(request: Request, status: str = "open", lecture: str = "",
                   ctx: CourseContext = Depends(require_course_instructor),
                   service: ConflictService = Depends(conflict_service),
                   session: Session = Depends(get_session),
                   clock: Clock = Depends(get_clock)) -> Response:
    status = status if status in STATUS_FILTERS else "open"
    lecture_id = int(lecture) if lecture.isdigit() else None
    conflicts = service.list_conflicts(ctx, lecture_id=lecture_id,
                                       status=STATUS_FILTERS[status],
                                       no_lecture=lecture == "none")
    outline = CourseStructureService(session, clock).get_outline(ctx.course.id)
    return render(request, "trust/conflicts.html", {
        "course_ctx": ctx, "conflicts": conflicts, "status": status, "lecture": lecture,
        "lectures": outline.lectures})


@router.post("/courses/{course_id}/conflicts/{conflict_id}/resolve")
def resolve(conflict_id: int, request: Request,
            ctx: CourseContext = Depends(require_course_instructor),
            form: dict[str, str] = Depends(form_data),
            service: ConflictService = Depends(conflict_service)) -> Response:
    raw = form.get("version_id", "")
    if not raw.isdigit():
        raise ValidationFailed({"version_id": "Choose one of the versions."})
    view = service.resolve(ctx, conflict_id, int(raw), endorse=form.get("endorse") == "on")
    if is_htmx(request):
        return render(request, "trust/partials/conflict_card.html",
                      {"course_ctx": ctx, "c": view, "saved": True})
    flash(request, MSG_RESOLVED)
    return redirect(request, f"/courses/{ctx.course.id}/conflicts?status=all")
