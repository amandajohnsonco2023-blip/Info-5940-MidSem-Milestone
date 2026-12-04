"""Small helpers every service uses (R5: one commit per use case, permission re-checks)."""

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.courses.enums import CourseRole
from app.errors import PermissionDenied
from app.web.permissions import Action, can

MSG_COURSE_INSTRUCTORS_ONLY = "Only course instructors can do this"
MSG_INSTRUCTOR_ACCOUNTS_ONLY = "Only Margins instructor accounts can do this"


def require(action: Action, role: CourseRole | None, is_instructor: bool) -> None:
    """Services re-check permissions with the same pure function as the routes (BR-7.5)."""
    if not can(action, role, is_instructor):
        if action == Action.manage_course:
            raise PermissionDenied(MSG_COURSE_INSTRUCTORS_ONLY)
        raise PermissionDenied(MSG_INSTRUCTOR_ACCOUNTS_ONLY)


def integrity_mentions(error: IntegrityError, *names: str) -> bool:
    """True when the SQLite constraint message names any of the given columns or indexes."""
    message = str(error.orig)
    return any(name in message for name in names)


def has_pending_changes(session: Session) -> bool:
    return bool(session.new or session.dirty or session.deleted)
