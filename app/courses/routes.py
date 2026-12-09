"""Course pages: My courses, join, create, outline, lecture, settings (frontend-components 3)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.accounts.models import User
from app.clock import Clock
from app.courses.enums import JoinCodeKind, Season
from app.courses.forms import CourseForm, JoinForm
from app.courses.models import CourseContext
from app.courses.requests import CourseRequestService, RequestAlreadyHandled
from app.courses.services import CourseService, MembershipService
from app.courses.structure import CourseStructureService
from app.db import get_session
from app.errors import NotFound, ValidationFailed
from app.forms import parse_form
from app.web.deps import (
    form_data,
    get_clock,
    get_on_course_created,
    page_extensions,
    require_course_instructor,
    require_instructor_flag,
    require_member,
    require_user,
)
from app.web.htmx import flash, is_htmx, redirect, render
from app.web.timefmt import to_local

router = APIRouter()

MSG_COURSE_CREATED = "Course created"
COURSE_FIELDS = ("name", "code", "season", "year", "website_url")


# --- My courses and joining ----------------------------------------------------------------


@router.get("/courses")
def my_courses(
    request: Request,
    user: User = Depends(require_user),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    return render(
        request,
        "my_courses.html",
        {
            "courses": CourseService(session, clock).list_my_courses(user),
            "my_requests": CourseRequestService(session, clock).list_mine(user),
            "join_values": {},
            "join_error": None,
        },
    )


def _join_error(request: Request, code: str, error: str) -> Response:
    return render(
        request,
        "join.html",
        {"join_values": {"code": code}, "join_error": error},
        partial="partials/join_form.html",
        status_code=422,
    )


@router.get("/join")
def join_page(request: Request, user: User = Depends(require_user)) -> Response:
    return render(request, "join.html", {"join_values": {}, "join_error": None})


@router.post("/join")
def join(
    request: Request,
    data: dict[str, str] = Depends(form_data),
    user: User = Depends(require_user),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    raw = data.get("code", "")
    try:
        form = parse_form(JoinForm, data)
        result = MembershipService(session, clock).join_by_code(user, form.code)
    except ValidationFailed as exc:
        return _join_error(request, raw, next(iter(exc.errors.values())))
    flash(request, result.message)
    return redirect(request, f"/courses/{result.course.id}")


# --- Create a course (registered before /courses/{course_id}) ------------------------------


def _year_choices(clock: Clock) -> list[int]:
    year = to_local(clock.now()).year
    return [year, year + 1]


def _course_form_page(request: Request, clock: Clock, values: dict, errors: dict,
                      request_id: int | None, status: int = 200) -> Response:
    return render(
        request,
        "course_new.html",
        {
            "values": values,
            "errors": errors,
            "seasons": [s.value for s in Season],
            "years": _year_choices(clock),
            "request_id": request_id,
        },
        partial="partials/course_form.html",
        status_code=status,
    )


@router.get("/courses/new")
def new_course_page(
    request: Request,
    request_id: int | None = None,
    user: User = Depends(require_instructor_flag),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    values: dict = {}
    if request_id is not None:
        try:
            source = CourseRequestService(session, clock).get_open(user, request_id)
        except RequestAlreadyHandled as exc:
            flash(request, exc.errors["_form"], "error")
            return redirect(request, "/course-requests")
        values = {"name": source.course_name, "website_url": source.website_url}
    return _course_form_page(request, clock, values, {}, request_id)


@router.post("/courses/new")
def create_course(
    request: Request,
    data: dict[str, str] = Depends(form_data),
    user: User = Depends(require_instructor_flag),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
    on_created=Depends(get_on_course_created),
) -> Response:
    request_id = int(data["request_id"]) if data.get("request_id", "").isdigit() else None
    values = {k: data.get(k, "") for k in COURSE_FIELDS}
    try:
        form = parse_form(CourseForm, data)
        if request_id is not None:
            course = CourseRequestService(
                session, clock, on_course_created=on_created
            ).create_from_request(user, request_id, form)
        else:
            course = CourseService(session, clock, on_course_created=on_created).create_course(
                user, form
            )
    except ValidationFailed as exc:
        return _course_form_page(request, clock, values, exc.errors, request_id, status=422)
    flash(request, MSG_COURSE_CREATED)
    return redirect(request, f"/courses/{course.id}")


# --- Course pages ----------------------------------------------------------------------------


@router.get("/courses/{course_id}")
def course_page(
    request: Request,
    ctx: CourseContext = Depends(require_member),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    outline = CourseStructureService(session, clock).get_outline(ctx.course.id)
    extra = page_extensions(request, "course_page", session, ctx, outline=outline)
    return render(request, "course.html", {"course_ctx": ctx, "outline": outline, **extra})


@router.get("/courses/{course_id}/lectures/{lecture_id}")
def lecture_page(
    lecture_id: int,
    request: Request,
    ctx: CourseContext = Depends(require_member),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    page = CourseStructureService(session, clock).get_lecture_page(ctx.course.id, lecture_id)
    extra = page_extensions(request, "lecture_page", session, ctx, lecture=page.lecture)
    return render(request, "lecture.html", {"course_ctx": ctx, "page": page, **extra})


@router.get("/courses/{course_id}/settings")
def course_settings(
    request: Request, ctx: CourseContext = Depends(require_course_instructor)
) -> Response:
    return render(request, "course_settings.html", {"course_ctx": ctx,
                                                     "kinds": list(JoinCodeKind)})


@router.post("/courses/{course_id}/join-codes/{kind}/regenerate")
def regenerate_code(
    kind: str,
    request: Request,
    ctx: CourseContext = Depends(require_course_instructor),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> Response:
    try:
        code_kind = JoinCodeKind(kind)
    except ValueError:
        raise NotFound() from None
    CourseService(session, clock).regenerate_join_code(ctx, code_kind)
    if is_htmx(request):
        session.refresh(ctx.course)
        return render(request, "partials/join_code_card.html",
                      {"course_ctx": ctx, "kind": code_kind, "regenerated": True})
    flash(request, "New code created. The old code no longer works.")
    return redirect(request, f"/courses/{ctx.course.id}/settings")
