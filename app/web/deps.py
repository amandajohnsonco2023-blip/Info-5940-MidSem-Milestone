"""Request dependencies: app state, current user and course access (L5, S1, BR-7)."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from fastapi import Depends, Request
from sqlmodel import Session

from app.accounts.models import User
from app.accounts.rules import session_is_valid
from app.clock import Clock
from app.config import Settings
from app.courses.models import Course, CourseContext
from app.courses.services import MembershipService
from app.db import get_session
from app.errors import NotFound, NotSignedIn, PermissionDenied
from app.jobs.runner import JobRunner
from app.services_base import MSG_COURSE_INSTRUCTORS_ONLY, MSG_INSTRUCTOR_ACCOUNTS_ONLY
from app.web.permissions import Action, can

SESSION_USER = "user_id"
SESSION_LOGIN_AT = "login_at"


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_clock(request: Request) -> Clock:
    return request.app.state.clock


def get_job_runner(request: Request) -> JobRunner:
    return request.app.state.job_runner


def get_on_course_created(request: Request) -> Callable[[Course, User], None] | None:
    """The course-created hook a later unit registered at startup (U2 registers its site
    import, BR-U2-12), or None. U1 never imports the units that register hooks."""
    return getattr(request.app.state, "on_course_created", None)


def page_extensions(request: Request, page: str, session: Session,
                    ctx: CourseContext, **page_context: Any) -> dict[str, Any]:
    """Merge the template context that later units add to a U1 page (U2 adds note lists and
    counts to the course and lecture pages; U3 adds badges). Registered at startup on
    `app.state.page_extensions[page]` as functions (request, session, ctx, **page_context)."""
    merged: dict[str, Any] = {}
    for extension in getattr(request.app.state, "page_extensions", {}).get(page, []):
        merged.update(extension(request, session, ctx, **page_context))
    return merged


async def form_data(request: Request) -> dict[str, str]:
    """Read a form post once, keeping text fields only (routes stay synchronous)."""
    form = await request.form()
    return {key: value for key, value in form.items() if isinstance(value, str)}


def login_user(request: Request, user: User, now: datetime) -> None:
    """Start a fresh session holding only the user ID and login time (BR-2.8)."""
    request.session.clear()
    request.session[SESSION_USER] = user.id
    request.session[SESSION_LOGIN_AT] = now.isoformat()


def logout_user(request: Request) -> None:
    request.session.clear()


def _parse_login_at(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def get_current_user(
    request: Request,
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> User | None:
    """The signed-in user, or None. Expired or broken sessions are cleared (BR-2.9, P-1.2)."""
    request.state.user = None
    user_id = request.session.get(SESSION_USER)
    if user_id is None:
        return None
    login_at = _parse_login_at(request.session.get(SESSION_LOGIN_AT))
    if not isinstance(user_id, int) or not session_is_valid(login_at, clock.now()):
        request.session.clear()
        return None
    user = session.get(User, user_id)
    if user is None:
        request.session.clear()
        return None
    request.state.user = user
    return user


def require_user(user: User | None = Depends(get_current_user)) -> User:
    if user is None:
        raise NotSignedIn()
    return user


def require_instructor_flag(user: User = Depends(require_user)) -> User:
    """BR-3.1, BR-7.4: 403 without the seeded instructor flag."""
    if not can(Action.create_course, None, user.is_instructor):
        raise PermissionDenied(MSG_INSTRUCTOR_ACCOUNTS_ONLY)
    return user


def require_member(
    course_id: int,
    request: Request,
    user: User = Depends(require_user),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> CourseContext:
    """404 "Course not found" for a missing course or a non-member (BR-7.2)."""
    course = session.get(Course, course_id)
    role = MembershipService(session, clock).get_role(user, course_id) if course else None
    if course is None or not can(Action.view_course, role, user.is_instructor):
        raise NotFound("Course not found")
    ctx = CourseContext(course=course, user=user, role=role)  # type: ignore[arg-type]
    request.state.course_ctx = ctx
    return ctx


def require_course_instructor(ctx: CourseContext = Depends(require_member)) -> CourseContext:
    """403 for students of the course (BR-7.3)."""
    if not can(Action.manage_course, ctx.role, ctx.user.is_instructor):
        raise PermissionDenied(MSG_COURSE_INSTRUCTORS_ONLY)
    return ctx
