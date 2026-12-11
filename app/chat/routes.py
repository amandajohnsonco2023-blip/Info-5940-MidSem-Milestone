"""Chat pages (U5 frontend-components.md sections 1 and 3; US-10.1 to US-10.3).

Thread IDs are always looked up with the course and the reader (SC1); another user's thread
is 404. The ask route answers HTMX with partials: 200 (new exchange plus the thread list out
of band), 422 (validation) or 503 (Retry).
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session

from app.chat.service import ChatService, ChatUnavailable
from app.chat.titles import QUESTION_MAX_CHARS
from app.clock import Clock
from app.config import Settings
from app.courses.models import CourseContext
from app.db import get_session
from app.errors import ValidationFailed
from app.llm.deps import get_chat_model_client, get_model_client
from app.llm.types import ModelClient
from app.web.deps import form_data, get_clock, get_settings_dep, require_member
from app.web.htmx import render

router = APIRouter()


def chat_service(session: Session = Depends(get_session), clock: Clock = Depends(get_clock),
                 model: ModelClient = Depends(get_model_client),
                 chat_model: ModelClient = Depends(get_chat_model_client),
                 settings: Settings = Depends(get_settings_dep)) -> ChatService:
    return ChatService(session, clock, model, chat_model,
                       time_budget_seconds=settings.chat_time_budget_seconds,
                       thin_threshold=settings.thin_threshold)


def _page(request: Request, ctx: CourseContext, service: ChatService,
          thread_id: int | None) -> Response:
    return render(request, "chat/index.html", {
        "course_ctx": ctx, "thread": service.get_thread(ctx, thread_id),
        "threads": service.list_threads(ctx), "max_chars": QUESTION_MAX_CHARS})


@router.get("/courses/{course_id}/chat")
def chat_page(request: Request, ctx: CourseContext = Depends(require_member),
              service: ChatService = Depends(chat_service)) -> Response:
    return _page(request, ctx, service, service.latest_thread_id(ctx))


@router.get("/courses/{course_id}/chat/new")
def new_chat(request: Request, ctx: CourseContext = Depends(require_member),
             service: ChatService = Depends(chat_service)) -> Response:
    return _page(request, ctx, service, None)


@router.get("/courses/{course_id}/chat/threads/{thread_id}")
def thread_page(thread_id: int, request: Request, ctx: CourseContext = Depends(require_member),
                service: ChatService = Depends(chat_service)) -> Response:
    return _page(request, ctx, service, thread_id)


def _thread_id(raw: str) -> int | None:
    raw = raw.strip()
    return int(raw) if raw.isdigit() else None


@router.post("/courses/{course_id}/chat/ask")
def ask(request: Request, ctx: CourseContext = Depends(require_member),
        fields: dict[str, str] = Depends(form_data),
        service: ChatService = Depends(chat_service)) -> Response:
    thread_id = _thread_id(fields.get("thread_id", ""))
    try:
        saved_thread, exchange = service.ask(ctx, thread_id, fields.get("question", ""))
    except ValidationFailed as exc:
        return render(request, "chat/partials/error.html", {
            "course_ctx": ctx, "message": exc.errors.get("question"), "retry": False},
            status_code=422, headers={"HX-Reswap": "none"})
    except ChatUnavailable as exc:
        return render(request, "chat/partials/error.html", {
            "course_ctx": ctx, "message": exc.message, "retry": True},
            status_code=503, headers={"HX-Reswap": "none"})
    return render(request, "chat/partials/ask_result.html", {
        "course_ctx": ctx, "exchange": exchange, "thread_id": saved_thread,
        "threads": service.list_threads(ctx)})
