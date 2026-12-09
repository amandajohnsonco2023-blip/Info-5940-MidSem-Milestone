"""U3's additions to the course, lecture, Notes and note pages (frontend-components 2).

Registered on `app.state.page_extensions` by `app.trust.wiring.install`. Each returns `trust`
(source ID -> TrustSummary for the viewer), which U2's source partials use for badges.
"""

from typing import Any

from fastapi import Request
from sqlmodel import Session

from app.conflicts.service import ConflictService
from app.courses.models import CourseContext
from app.trust.service import TrustService


def source_trust(request: Request, session: Session, ctx: CourseContext,
                 **_: Any) -> dict[str, Any]:
    """Every source in the course: three grouped count queries at demo scale."""
    return {"trust": TrustService(session, request.app.state.clock).trust_summaries(ctx)}


def course_page(request: Request, session: Session, ctx: CourseContext,
                **page_context: Any) -> dict[str, Any]:
    context = source_trust(request, session, ctx, **page_context)
    open_conflicts = None
    if ctx.is_course_instructor:
        open_conflicts = ConflictService(session, request.app.state.clock).open_count(
            ctx.course.id)
    context["trust_links"] = {"open_conflicts": open_conflicts}
    return context


EXTENSIONS = {
    "course_page": course_page,
    "lecture_page": source_trust,
    "notes_page": source_trust,
    "note_page": source_trust,
}
