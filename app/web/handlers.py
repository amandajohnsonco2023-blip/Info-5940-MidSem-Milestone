"""Exception handlers: business rules 7.2, NFR design S1, S3, R6."""

import logging
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.errors import (
    JobAlreadyActive,
    NotFound,
    NotSignedIn,
    PermissionDenied,
    RetryLimitReached,
    ValidationFailed,
)
from app.jobs.services import JobService
from app.web.htmx import current_page, is_htmx, redirect, render

log = logging.getLogger(__name__)

MSG_SERVER_ERROR = "Something went wrong. Please try again."
MSG_PAGE_NOT_FOUND = "Page not found"
FLASH_TARGET = {"HX-Retarget": "#flash", "HX-Reswap": "innerHTML"}


def error_response(request: Request, status: int, message: str) -> Response:
    """HTMX: a fragment swapped into #flash. Otherwise: the full error page."""
    if is_htmx(request):
        return render(request, "partials/error_message.html", {"message": message},
                      status_code=status, headers=FLASH_TARGET)
    template = f"errors/{status}.html" if status in (403, 404, 409, 500) else "errors/error.html"
    return render(request, template, {"message": message, "status": status},
                  status_code=status)


async def not_signed_in(request: Request, exc: NotSignedIn) -> Response:
    """303 to /login?next=..., or 204 plus HX-Redirect for HTMX (S1)."""
    target = "/login?next=" + quote(current_page(request), safe="/")
    return redirect(request, target)


async def not_found(request: Request, exc: NotFound) -> Response:
    return error_response(request, 404, exc.message)


async def permission_denied(request: Request, exc: PermissionDenied) -> Response:
    return error_response(request, 403, exc.message)


async def validation_failed(request: Request, exc: ValidationFailed) -> Response:
    """Fallback for errors not shown inside a form by the route itself."""
    message = " ".join(dict.fromkeys(exc.errors.values()))
    return error_response(request, 422, message)


async def retry_limit(request: Request, exc: RetryLimitReached) -> Response:
    return error_response(request, 409, exc.message)


async def job_already_active(request: Request, exc: JobAlreadyActive) -> Response:
    """Show the active job's progress instead of starting a new one (BR-8.4)."""
    session = request.app.state.session_factory()
    try:
        view = JobService(session, request.app.state.clock).build_view(
            JobService(session, request.app.state.clock).get(exc.job_id)
        )
    finally:
        session.close()
    return render(request, "partials/job_status.html", {"job": view}, status_code=200)


async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
    """Unknown routes and wrong methods get our own pages."""
    message = MSG_PAGE_NOT_FOUND if exc.status_code == 404 else str(exc.detail)
    return error_response(request, exc.status_code, message)


async def server_error(request: Request, exc: Exception) -> Response:
    """Any other exception: the 500 page; details only in the server log (R6, U1-REL-6)."""
    log.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return error_response(request, 500, MSG_SERVER_ERROR)


def register_handlers(app: FastAPI) -> None:
    app.add_exception_handler(NotSignedIn, not_signed_in)
    app.add_exception_handler(NotFound, not_found)
    app.add_exception_handler(PermissionDenied, permission_denied)
    app.add_exception_handler(ValidationFailed, validation_failed)
    app.add_exception_handler(RetryLimitReached, retry_limit)
    app.add_exception_handler(JobAlreadyActive, job_already_active)
    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(Exception, server_error)
