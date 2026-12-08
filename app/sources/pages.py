"""U2's additions to U1's course and lecture pages (BR-U2-15.4 to 15.6; consistency check r2).

Registered on `app.state.page_extensions` by `app.sources.wiring.install`; U1's routes merge
the returned context and its templates include the U2 partials when it is present.
"""

from typing import Any

from fastapi import Request
from sqlmodel import Session

from app.courses.models import CourseContext, CourseOutline, Lecture
from app.jobs.enums import JobKind
from app.jobs.services import JobService
from app.sources.service import SourceService


def course_page(request: Request, session: Session, ctx: CourseContext,
                outline: CourseOutline, **_: Any) -> dict[str, Any]:
    clock = request.app.state.clock
    jobs = JobService(session, clock)
    latest = jobs.latest_for_course(ctx.course.id, JobKind.site_import)
    show = latest is not None and (latest.status.is_active or ctx.is_course_instructor)
    return {
        "course_sources": SourceService(session, clock).course_page_sources(ctx),
        "import_job": jobs.build_view(latest) if show else None,
        "has_schedule": outline.has_schedule,
    }


def lecture_page(request: Request, session: Session, ctx: CourseContext, lecture: Lecture,
                 **_: Any) -> dict[str, Any]:
    material, notes = SourceService(session, request.app.state.clock).list_for_lecture(
        ctx, lecture.id)
    return {"lecture_sources": True, "lecture_material": material, "lecture_notes": notes}
