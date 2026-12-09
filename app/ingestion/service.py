"""IngestionService: chunk, embed, store passages and suggest lectures, inside a job (C6).

NFR design patterns used here:
- UR1 read -> close -> call -> write: no transaction is open while the model is called;
- UR2 stale-job guard: a result is written only if the source still exists and its
  `processing_job_id` is still this job; otherwise the result is dropped quietly (UD3);
- UR3 embedding batches of 50, one at a time; UR5 startup recovery.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlmodel import Session, col, delete, select

from app.clock import Clock
from app.courses.models import CourseContext
from app.courses.structure import CourseStructureService
from app.errors import NotFound, PermissionDenied, UserFacingError, ValidationFailed
from app.ingestion.chunking import chunk_text, embedding_input, page_range
from app.ingestion.limits import EMBED_BATCH_SIZE
from app.ingestion.models import Passage
from app.ingestion.parsing import ParsedFile
from app.ingestion.suggest import (
    SYSTEM as SUGGEST_SYSTEM,
)
from app.ingestion.suggest import (
    LectureSuggestionResult,
    select_suggestions,
    suggestion_messages,
)
from app.ingestion.vectors import pack_vector
from app.jobs.enums import JobKind
from app.jobs.models import Job
from app.jobs.runner import JobRunner
from app.jobs.services import JobService
from app.llm.types import ModelClient, ModelOutputError, ModelUnavailableError
from app.sources.enums import IndexingStatus, SourceAction, SourceKind
from app.sources.models import Source
from app.sources.rules import can_source_action, content_hash

log = logging.getLogger(__name__)

MSG_INDEX_FAILED = (
    "Your note was saved, but indexing failed, so it won't appear in search yet. "
    "Use Retry indexing on the note page."
)
MSG_REPLACE_FAILED = (
    "The new version couldn't be indexed, so the previous version is still shown. "
    "Try replacing again."
)
MSG_STILL_PROCESSING = "This note is still being processed. Try again in a moment."
MSG_NOT_PENDING = "This note is already indexed."
MSG_NOTE_NOT_FOUND = "Note not found"
MSG_NOT_ALLOWED = "You can't do this with this note."
EV_READING = "Reading file..."
EV_INDEXING = "Indexing {n} {noun}..."
EV_SUGGESTING = "Suggesting a lecture..."


@dataclass(frozen=True)
class Replacement:
    """A parsed new version held in memory until it is indexed (BR-U2-7.3)."""

    parsed: ParsedFile
    original_filename: str


@dataclass(frozen=True)
class _Snapshot:
    """What a processing step needs, copied before the read transaction closes (UR1)."""

    id: int
    course_id: int
    kind: SourceKind
    title: str
    text: str
    pages: list[tuple[int, int]] = field(default_factory=list)


def batches[T](items: list[T], size: int = EMBED_BATCH_SIZE) -> list[list[T]]:
    return [items[i:i + size] for i in range(0, len(items), size)]


def is_active_job(session: Session, job_id: int | None) -> bool:
    if job_id is None:
        return False
    job = session.get(Job, job_id, populate_existing=True)  # never a stale cached status
    return job is not None and job.status.is_active


class IngestionService:
    def __init__(self, session: Session, clock: Clock, model: ModelClient,
                 runner: JobRunner | None = None,
                 on_replaced: Callable[[Session, Source], None] | None = None) -> None:
        self.session = session
        self.clock = clock
        self.model = model
        self.runner = runner
        # Called inside the replace write transaction (A4 dedupe of professor material).
        self.on_replaced = on_replaced

    # --- job helpers ---------------------------------------------------------------------------

    def _event(self, job_id: int | None, message: str, step: int | None = None,
               total: int | None = None) -> None:
        if job_id is not None:
            JobService(self.session, self.clock).add_event(job_id, message, step, total)

    def _current(self, source_id: int, job_id: int) -> Source | None:
        """UR2: the source, if it still exists and this job is still its latest job."""
        source = self.session.get(Source, source_id, populate_existing=True)
        if source is None or source.processing_job_id != job_id:
            log.info("source %s changed while job %s was processing; result discarded",
                     source_id, job_id)
            return None
        return source

    def _snapshot(self, source_id: int, job_id: int,
                  replacement: Replacement | None) -> _Snapshot | None:
        source = self._current(source_id, job_id)
        if source is None:
            self.session.rollback()
            return None
        text = replacement.parsed.text if replacement else source.text
        pages = replacement.parsed.pages if replacement else [
            (int(n), int(o)) for n, o in source.page_starts]
        snap = _Snapshot(source.id, source.course_id, SourceKind(source.kind), source.title,
                         text, list(pages))
        self.session.rollback()  # close the read transaction before any model call
        return snap

    def _embed_passages(self, snap: _Snapshot, job_id: int | None) -> list[Passage]:
        """Chunk and embed with no transaction open. Raises the model errors."""
        chunks = chunk_text(snap.text)
        label = snap.title if snap.kind is SourceKind.website else None
        inputs = [embedding_input(snap.title, label, chunk.text) for chunk in chunks]
        noun = "passage" if len(chunks) == 1 else "passages"
        self._event(job_id, EV_INDEXING.format(n=len(chunks), noun=noun))
        vectors: list[list[float]] = []
        for batch in batches(inputs):
            vectors.extend(self.model.embed(batch))
        passages = []
        for chunk, vector in zip(chunks, vectors, strict=True):
            first, last = page_range(chunk.start, chunk.end, snap.pages)
            passages.append(Passage(source_id=snap.id, course_id=snap.course_id,
                                    ordinal=chunk.ordinal, text=chunk.text,
                                    char_start=chunk.start, char_end=chunk.end,
                                    page_from=first, page_to=last,
                                    embedding=pack_vector(vector)))
        return passages

    def _store_passages(self, source_id: int, passages: list[Passage]) -> None:
        self.session.exec(delete(Passage).where(col(Passage.source_id) == source_id))
        for passage in passages:
            self.session.add(passage)

    def _commit(self) -> None:
        try:
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise

    # --- work functions ----------------------------------------------------------------------

    def process_source(self, source_id: int, job_id: int,
                       replacement: Replacement | None = None) -> str | None:
        """Upload, retry and replace processing (BR-U2-4.2 to 4.4, BR-U2-7.3, 7.4).

        Returns `source:<id>` on success and None when the result was discarded (UD3).
        """
        snap = self._snapshot(source_id, job_id, replacement)
        if snap is None:
            return None
        self._event(job_id, EV_READING)
        try:
            passages = self._embed_passages(snap, job_id)
        except (ModelUnavailableError, ModelOutputError):
            if replacement is not None:
                raise UserFacingError(MSG_REPLACE_FAILED) from None
            source = self._current(source_id, job_id)
            if source is not None:
                source.indexing_status = IndexingStatus.pending
                self.session.add(source)
                self._commit()
            raise UserFacingError(MSG_INDEX_FAILED) from None
        source = self._current(source_id, job_id)
        if source is None:
            self.session.rollback()
            return None
        self._store_passages(source_id, passages)
        source.indexing_status = IndexingStatus.indexed
        if replacement is not None:
            parsed = replacement.parsed
            source.text = parsed.text
            source.file_type = parsed.file_type
            source.original_filename = replacement.original_filename[:255]
            source.content_hash = content_hash(parsed.text)
            source.page_starts = [[n, o] for n, o in parsed.pages]
            source.updated_at = self.clock.now()
            if self.on_replaced is not None:
                self.on_replaced(self.session, source)
        self.session.add(source)
        self._commit()
        if replacement is None and snap.kind is not SourceKind.website:
            self._suggest(snap, job_id)
        return f"source:{source_id}"

    def index_website_source(self, source_id: int, job_id: int) -> bool:
        """Index one website source inside an import job; False when it ended `pending`."""
        snap = self._snapshot(source_id, job_id, None)
        if snap is None:
            return False
        try:
            passages = self._embed_passages(snap, None)
        except (ModelUnavailableError, ModelOutputError):
            source = self._current(source_id, job_id)
            if source is not None:
                source.indexing_status = IndexingStatus.pending
                self.session.add(source)
                self._commit()
            return False
        source = self._current(source_id, job_id)
        if source is None:
            self.session.rollback()
            return False
        self._store_passages(source_id, passages)
        source.indexing_status = IndexingStatus.indexed
        self.session.add(source)
        self._commit()
        return True

    def _suggest(self, snap: _Snapshot, job_id: int) -> None:
        """BR-U2-5: one structured call; any failure means "No suggestion"."""
        outline = CourseStructureService(self.session, self.clock).get_outline(snap.course_id)
        if not outline.has_schedule:
            self.session.rollback()
            return
        lectures = list(outline.lectures)
        by_number = {lecture.number: lecture.id for lecture in lectures}
        messages = suggestion_messages(lectures, snap.title, snap.text)
        self.session.rollback()
        self._event(job_id, EV_SUGGESTING)
        try:
            result = self.model.generate_structured(messages, LectureSuggestionResult,
                                                    system=SUGGEST_SYSTEM)
            numbers = select_suggestions(result.suggestions, set(by_number))
        except (ModelUnavailableError, ModelOutputError):
            log.info("lecture suggestion failed for source %s; no suggestion", snap.id)
            numbers = []
        source = self._current(snap.id, job_id)
        if source is None:
            self.session.rollback()
            return
        source.suggested_lecture_ids = [by_number[n] for n in numbers]
        self.session.add(source)
        self._commit()

    # --- use cases ---------------------------------------------------------------------------

    def start_job(self, source: Source, requester_id: int,
                  replacement: Replacement | None = None) -> Job:
        """Create a processing job for `source` (committing any pending changes with it) and
        start it on the runner."""
        if self.runner is None:
            raise RuntimeError("IngestionService needs a JobRunner to start jobs")
        job = JobService(self.session, self.clock).create(source.course_id, requester_id,
                                                          JobKind.source_processing)
        source.processing_job_id = job.id
        self.session.add(source)
        self._commit()
        source_id, model, clock, on_replaced = source.id, self.model, self.clock, self.on_replaced

        def work(session: Session, job_id: int) -> str | None:
            return IngestionService(session, clock, model, on_replaced=on_replaced
                                    ).process_source(source_id, job_id, replacement)

        self.runner.start(job, work)
        return job

    def retry_indexing(self, ctx: CourseContext, source_id: int) -> Job:
        """BR-U2-4.5: uploader or course instructors, only for "Indexing pending"."""
        source = self.session.get(Source, source_id, populate_existing=True)
        if source is None or source.course_id != ctx.course.id:
            raise NotFound(MSG_NOTE_NOT_FOUND)
        if not can_source_action(SourceAction.retry, ctx.role,
                                 source.uploader_id == ctx.user.id, SourceKind(source.kind)):
            raise PermissionDenied(MSG_NOT_ALLOWED)
        if is_active_job(self.session, source.processing_job_id):
            raise ValidationFailed({"_form": MSG_STILL_PROCESSING})
        if source.indexing_status is not IndexingStatus.pending:
            raise ValidationFailed({"_form": MSG_NOT_PENDING})
        source.indexing_status = IndexingStatus.processing
        self.session.add(source)
        return self.start_job(source, ctx.user.id)

    def recover_interrupted(self) -> int:
        """BR-U2-4.7 (UR5): sources still `processing` after a restart become `pending`."""
        sources = self.session.exec(
            select(Source).where(Source.indexing_status == IndexingStatus.processing)).all()
        for source in sources:
            source.indexing_status = IndexingStatus.pending
            self.session.add(source)
        self._commit()
        if sources:
            log.info("%d interrupted source(s) marked Indexing pending", len(sources))
        return len(sources)
