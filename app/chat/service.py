"""C14 Cited Chat (U5 business-logic-model.md sections 2-3; NFR Design CR1, CR2, CC1, PF1, SC1,
SC4).

A question runs U4's agent with the chat profile inside the request. Nothing is saved unless
an answer (cited, partly covered or "not covered") is ready; every failure becomes
`ChatUnavailable`, shown with a Retry button (BR-U5-5).
"""

import logging
from collections.abc import Iterable

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.agent.citations import CitationValidator
from app.agent.context import ToolContext, acting_context
from app.agent.errors import AgentStopped, UngroundedOutput
from app.agent.profiles import chat_profile
from app.agent.registry import ToolRegistry
from app.agent.runner import AgentRunner
from app.chat.history import format_user_message, history_for_model
from app.chat.model_pair import ChatModelPair
from app.chat.models import ChatMessage, ChatThread, MessageRole
from app.chat.outcome import AnswerOutcome, ChatAnswer, decide_answer, not_covered_answer
from app.chat.titles import check_question, thread_title
from app.chat.views import AnswerView, ChatThreadSummary, ChatThreadView, ExchangeView
from app.clock import Clock
from app.courses.models import CourseContext
from app.courses.structure import CourseStructureService
from app.errors import NotFound, RetryLimitReached
from app.guides.service import default_registry
from app.guides.views import REMOVED_NOTE, ResolvedCitation
from app.llm.types import ModelClient, ModelOutputError, ModelUnavailableError
from app.rerun import Collision, run_with_rerun
from app.sources.models import Source
from app.sources.service import SourceService
from app.trust.service import TrustService

log = logging.getLogger(__name__)

CHAT_RETRY = "The assistant couldn't answer right now. Try again."
WHOLE_COURSE = "Whole course"


class ChatUnavailable(Exception):
    """The answer could not be produced; nothing was saved (BR-U5-5)."""

    def __init__(self, message: str = CHAT_RETRY) -> None:
        super().__init__(message)
        self.message = message


class ChatService:
    def __init__(self, session: Session, clock: Clock, model: ModelClient | None = None,
                 chat_model: ModelClient | None = None, *, time_budget_seconds: float = 15,
                 thin_threshold: int = 2, registry: ToolRegistry | None = None) -> None:
        self.session = session
        self.clock = clock
        self.model = model  # normal client: query embeddings keep U2's retries (U5-REL-1)
        self.chat_model = chat_model or model  # one attempt, short timeout for agent turns
        self.time_budget_seconds = time_budget_seconds
        self.thin_threshold = thin_threshold
        self.registry = registry

    # --- reading -------------------------------------------------------------------------

    def _own_thread(self, ctx: CourseContext, thread_id: int) -> ChatThread:
        """SC1: the owner filter is part of the query; any other thread is 404."""
        thread = self.session.exec(select(ChatThread).where(
            ChatThread.id == thread_id, ChatThread.course_id == ctx.course.id,
            ChatThread.user_id == ctx.user.id)).first()
        if thread is None:
            raise NotFound("Conversation not found")
        return thread

    def list_threads(self, ctx: CourseContext) -> list[ChatThreadSummary]:
        rows = self.session.exec(select(ChatThread).where(
            ChatThread.course_id == ctx.course.id, ChatThread.user_id == ctx.user.id
        ).order_by(col(ChatThread.last_activity_at).desc(), col(ChatThread.id).desc())).all()
        return [ChatThreadSummary(t.id, t.title, t.last_activity_at) for t in rows]  # type: ignore[arg-type]

    def latest_thread_id(self, ctx: CourseContext) -> int | None:
        threads = self.list_threads(ctx)
        return threads[0].id if threads else None

    def get_thread(self, ctx: CourseContext, thread_id: int | None) -> ChatThreadView:
        if thread_id is None:
            return ChatThreadView(None, None, [])
        thread = self._own_thread(ctx, thread_id)
        messages = self._messages(thread.id)  # type: ignore[arg-type]
        return ChatThreadView(thread.id, thread.title, self._exchanges_view(ctx, messages))

    def _messages(self, thread_id: int) -> list[ChatMessage]:
        return list(self.session.exec(select(ChatMessage).where(
            ChatMessage.thread_id == thread_id).order_by(col(ChatMessage.position))).all())

    def _exchanges_view(self, ctx: CourseContext,
                        messages: list[ChatMessage]) -> list[ExchangeView]:
        resolve = self._resolver(ctx, (sid for m in messages for sid in m.cited_source_ids))
        views, question = [], None
        for message in messages:
            if message.role is MessageRole.question:
                question = message
                continue
            if question is None:
                continue
            citations = [resolve(sid, n) for n, sid in enumerate(message.cited_source_ids, 1)]
            views.append(ExchangeView(question.id, question.body, AnswerView(  # type: ignore[arg-type]
                message.id, message.outcome or AnswerOutcome.not_covered,  # type: ignore[arg-type]
                message.body, message.uncovered_part, citations)))
            question = None
        return views

    def _resolver(self, ctx: CourseContext, source_ids: Iterable[int]):
        """PF1: one source query, one presenter pass and one trust call for a whole thread."""
        ids = sorted(set(source_ids))
        sources = list(self.session.exec(select(Source).where(
            col(Source.id).in_(ids), Source.course_id == ctx.course.id)).all()) if ids else []
        public = {p.id: p for p in SourceService(self.session, self.clock).present_many(
            ctx, sources)}
        trust = TrustService(self.session, self.clock).trust_summaries(
            ctx, list(public)) if public else {}
        course_id = ctx.course.id

        def resolve(source_id: int, number: int) -> ResolvedCitation:
            source = public.get(source_id)
            if source is None:
                return ResolvedCitation(number, REMOVED_NOTE, "", None)
            return ResolvedCitation(number, source.title, source.author_label,
                                    f"/courses/{course_id}/sources/{source.id}",
                                    trust.get(source.id))

        return resolve

    # --- asking ---------------------------------------------------------------------------

    def ask(self, ctx: CourseContext, thread_id: int | None, question: str
            ) -> tuple[int, ExchangeView]:
        """Returns the thread ID and the new exchange. Raises `ValidationFailed` (422),
        `NotFound` (404) or `ChatUnavailable` (Retry)."""
        text = check_question(question)
        exchanges: list[tuple[str, str]] = []
        if thread_id is not None:
            thread = self._own_thread(ctx, thread_id)
            exchanges = self._exchange_pairs(thread.id)  # type: ignore[arg-type]
        structure = CourseStructureService(self.session, self.clock)
        outline = structure.get_outline(ctx.course.id)  # type: ignore[arg-type]
        labels = {lec.id: (lec.number, lec.title) for lec in outline.lectures
                  if lec.id is not None}
        course = ctx.course
        self.session.rollback()  # CR1: no transaction is kept open across model calls

        answer, turns, calls = self._answer(course, outline.has_schedule, labels,
                                            format_user_message(history_for_model(exchanges),
                                                                text))
        try:
            saved_thread, exchange = run_with_rerun(
                lambda: self._save(ctx, thread_id, text, answer))
        except RetryLimitReached as error:
            log.info("Chat save gave up after collisions: course %s", ctx.course.id)
            raise ChatUnavailable() from error
        log.info("chat answer course=%s thread=%s outcome=%s model_turns=%s tool_calls=%s",
                 ctx.course.id, saved_thread, answer.outcome.value, turns, calls)
        return saved_thread, exchange

    def _exchange_pairs(self, thread_id: int) -> list[tuple[str, str]]:
        pairs, question = [], None
        for message in self._messages(thread_id):
            if message.role is MessageRole.question:
                question = message.body
            elif question is not None:
                pairs.append((question, message.body))
                question = None
        return pairs

    def _answer(self, course, has_schedule: bool, labels: dict[int, tuple[int, str]],
                message: str) -> tuple[ChatAnswer, int, int]:
        if self.model is None or self.chat_model is None:
            raise ChatUnavailable()
        tool_ctx = ToolContext(
            acting=acting_context(course), session=self.session,
            model=ChatModelPair(chat=self.chat_model, normal=self.model), clock=self.clock,
            scope_lecture_ids=None, scope_label=WHOLE_COURSE, has_schedule=has_schedule,
            thin_threshold=self.thin_threshold, lecture_labels=labels)
        try:
            output = AgentRunner(self.registry or default_registry()).run(
                chat_profile(self.time_budget_seconds), tool_ctx, message, lambda _: None)
        except (ModelUnavailableError, ModelOutputError, AgentStopped) as error:
            self.session.rollback()
            log.info("chat failed course=%s error=%s model_turns=%s tool_calls=%s",
                     course.id, type(error).__name__, tool_ctx.run.model_turns,
                     tool_ctx.run.tool_calls)
            raise ChatUnavailable() from error
        except Exception as error:
            self.session.rollback()
            log.error("chat failed course=%s error=%s", course.id, type(error).__name__)
            raise ChatUnavailable() from error
        self.session.rollback()
        try:
            cited = CitationValidator().validate(output.text, output.run.retrieved_sources())
            answer = decide_answer(cited)
        except UngroundedOutput:
            answer = not_covered_answer()
        return answer, output.run.model_turns, output.run.tool_calls

    def _save(self, ctx: CourseContext, thread_id: int | None, question: str,
              answer: ChatAnswer) -> tuple[int, ExchangeView]:
        """CR1, CC1: one short transaction; a position race raises `Collision` (rerun)."""
        now = self.clock.now()
        try:
            if thread_id is None:
                thread = ChatThread(course_id=ctx.course.id, user_id=ctx.user.id,  # type: ignore[arg-type]
                                    title=thread_title(question), created_at=now,
                                    last_activity_at=now)
                self.session.add(thread)
                self.session.flush()
                position = 0
            else:
                thread = self._own_thread(ctx, thread_id)
                top = self.session.exec(select(func.max(ChatMessage.position)).where(
                    ChatMessage.thread_id == thread.id)).one()
                position = 0 if top is None else top + 1
                thread.last_activity_at = now
                self.session.add(thread)
            asked = ChatMessage(thread_id=thread.id, position=position,  # type: ignore[arg-type]
                                role=MessageRole.question, body=question, created_at=now)
            answered = ChatMessage(
                thread_id=thread.id, position=position + 1, role=MessageRole.answer,  # type: ignore[arg-type]
                outcome=answer.outcome, body=answer.body,
                cited_source_ids=list(answer.cited_source_ids),
                uncovered_part=answer.uncovered_part, created_at=now)
            self.session.add(asked)
            self.session.add(answered)
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise Collision() from error
        view = self._exchanges_view(ctx, [asked, answered])
        return thread.id, view[0]  # type: ignore[return-value]
