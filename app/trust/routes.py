"""Upvote, slides flag, endorse and "How sources are ranked" (frontend-components 3 and 6).

Routes parse input; `TrustService` decides and re-checks permissions (BR-U3-2.1). HTMX posts
get the refreshed trust bar; normal posts are redirected back to the note page.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.clock import Clock
from app.courses.models import CourseContext
from app.db import get_session
from app.trust.service import TrustService, WeightService
from app.web.deps import form_data, get_clock, require_member
from app.web.htmx import is_htmx, redirect, render

router = APIRouter()

TRUST_BAR = "trust/partials/trust_bar.html"


def trust_service(session: Session = Depends(get_session),
                  clock: Clock = Depends(get_clock)) -> TrustService:
    return TrustService(session, clock)


def _after_change(request: Request, service: TrustService, ctx: CourseContext,
                  source_id: int) -> Response:
    if is_htmx(request):
        return render(request, TRUST_BAR,
                      {"course_ctx": ctx, "t": service.trust_summary(ctx, source_id)})
    return redirect(request, f"/courses/{ctx.course.id}/sources/{source_id}")


@router.post("/courses/{course_id}/sources/{source_id}/upvote")
def upvote(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
           service: TrustService = Depends(trust_service)) -> Response:
    service.toggle_upvote(ctx, source_id)
    return _after_change(request, service, ctx, source_id)


@router.post("/courses/{course_id}/sources/{source_id}/slides-flag")
def slides_flag(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
                service: TrustService = Depends(trust_service)) -> Response:
    service.toggle_slides_flag(ctx, source_id)
    return _after_change(request, service, ctx, source_id)


@router.post("/courses/{course_id}/sources/{source_id}/endorse")
def endorse(source_id: int, request: Request, ctx: CourseContext = Depends(require_member),
            form: dict[str, str] = Depends(form_data),
            service: TrustService = Depends(trust_service)) -> Response:
    service.set_endorsement(ctx, source_id, form.get("endorsed", "true") != "false")
    return _after_change(request, service, ctx, source_id)


@router.get("/courses/{course_id}/ranking")
def ranking_page(request: Request, ctx: CourseContext = Depends(require_member),
                 session: Session = Depends(get_session)) -> Response:
    return render(request, "trust/ranking.html", {
        "course_ctx": ctx, "explanation": WeightService(session).ranking_explanation()})
