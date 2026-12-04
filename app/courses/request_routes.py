"""Course request pages (US-2.5, US-2.6; frontend-components section 4)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.accounts.models import User
from app.clock import Clock
from app.courses.forms import CourseRequestForm
from app.courses.requests import MSG_DISMISSED, MSG_REQUEST_SENT, CourseRequestService
from app.db import get_session
from app.errors import ValidationFailed
from app.forms import parse_form
from app.web.deps import form_data, get_clock, require_instructor_flag, require_user
from app.web.htmx import flash, is_htmx, redirect, render

router = APIRouter()

REQUEST_FIELDS = ("course_name", "website_url", "instructor_email")


def _request_form_page(request: Request, values: dict, errors: dict, status: int = 200):
    return render(
        request,
        "request_new.html",
        {"values": values, "errors": errors},
        partial="partials/request_form.html",
        status_code=status,
    )


@router.get("/course-requests/new")
def new_request_page(request: Request, user: User = Depends(require_user)) -> Response:
    return _request_form_page(request, {}, {})


@router.post("/course-requests/new")
def submit_request(
    request: Request,
    data: dict[str, str] = Depends(form_data),
    user: User = Depends(require_user),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    values = {k: data.get(k, "") for k in REQUEST_FIELDS}
    try:
        form = parse_form(CourseRequestForm, data)
        CourseRequestService(session, clock).submit(user, form)
    except ValidationFailed as exc:
        return _request_form_page(request, values, exc.errors, status=422)
    flash(request, MSG_REQUEST_SENT)
    return redirect(request, "/courses")


@router.get("/course-requests")
def list_requests(
    request: Request,
    user: User = Depends(require_instructor_flag),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    requests = CourseRequestService(session, clock).list_open(user)
    return render(request, "requests.html", {"requests": requests})


@router.post("/course-requests/{request_id}/dismiss")
def dismiss_request(
    request_id: int,
    request: Request,
    user: User = Depends(require_instructor_flag),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    try:
        CourseRequestService(session, clock).dismiss(user, request_id)
    except ValidationFailed as exc:
        message = next(iter(exc.errors.values()))
        if is_htmx(request):
            return render(request, "partials/request_row_done.html",
                          {"request_id": request_id, "message": message}, status_code=422)
        flash(request, message, "error")
        return redirect(request, "/course-requests")
    if is_htmx(request):
        return render(request, "partials/request_row_done.html",
                      {"request_id": request_id, "message": MSG_DISMISSED})
    flash(request, MSG_DISMISSED)
    return redirect(request, "/course-requests")
