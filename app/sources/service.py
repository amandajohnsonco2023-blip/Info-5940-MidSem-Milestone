"""SourceService: upload, tags, name display, replace, delete and the page reads (C5).

Every service method re-checks permissions with `can_source_action` (BR-U2-2) and commits
once per use case (U1 R5). Views go through `present_source` only (BR-U2-10).
"""

import logging
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, func, select

from app.accounts.models import User
from app.clock import Clock
from app.courses.models import CourseContext, Lecture
from app.courses.structure import CourseStructureService
from app.errors import NotFound, PermissionDenied, ValidationFailed
from app.forms import parse_form
from app.guides.cleanup import clear_guide_citations  # U4
from app.ingestion.models import Passage
from app.ingestion.parsing import ParsedFile, ParseError, parse_file
from app.ingestion.service import (
    MSG_NOT_ALLOWED,
    MSG_NOTE_NOT_FOUND,
    MSG_STILL_PROCESSING,
    IngestionService,
    Replacement,
    is_active_job,
)
from app.jobs.models import Job
from app.jobs.runner import JobRunner
from app.llm.types import ModelClient
from app.rerun import Collision, run_with_rerun
from app.sources.enums import IndexingStatus, SourceAction, SourceKind
from app.sources.forms import UploadForm
from app.sources.models import Source, SourceLectureTag
from app.sources.presenter import present_detail, present_source
from app.sources.rules import (
    MSG_CHOOSE_FILE,
    MSG_LECTURES,
    can_source_action,
    content_hash,
    retag_effects,
    validate_upload,
)
from app.sources.views import (
    CoursePageSources,
    LectureNoteCounts,
    LectureRef,
    PublicSource,
    PublicSourceDetail,
    SourceFilters,
)
from app.trust.cleanup import remove_trust_rows  # U3
from app.trust.weighting import initial_weight  # U3

log = logging.getLogger(__name__)

UPLOADED_KINDS = (SourceKind.student_note, SourceKind.professor_material)


@dataclass(frozen=True)
class UploadedFile:
    filename: str
    data: bytes  # read with a limit of 5 MB + 1 byte, so oversize files are detectable


def remove_source_rows(session: Session, source_ids: Iterable[int]) -> None:
    """The single row-removal step for sources (BR-U2-8.2, 8.5). Does not commit.

    Extension point (BR-U2-8.3): U3 adds its upvotes, flags, endorsements and agreement
    records here, and U4 clears guide citations, inside the same transaction.
    """
    ids = list(source_ids)
    if not ids:
        return
    remove_trust_rows(session, ids)  # U3 (BR-U3-9.1): before the rows they point at
    clear_guide_citations(session, ids)  # U4 (BR-U4-9.1): saved guides show "(removed note)"
    session.exec(delete(SourceLectureTag).where(col(SourceLectureTag.source_id).in_(ids)))
    session.exec(delete(Passage).where(col(Passage.source_id).in_(ids)))
    session.exec(delete(Source).where(col(Source.id).in_(ids)))


def remove_duplicate_website_sources(session: Session, source: Source) -> list[int]:
    """A4 (BR-U2-9.3): professor material replaces website sources with the same text."""
    if source.kind is not SourceKind.professor_material:
        return []
    ids = list(session.exec(select(Source.id).where(
        Source.course_id == source.course_id, Source.kind == SourceKind.website,
        Source.content_hash == source.content_hash)).all())
    remove_source_rows(session, ids)
    if ids:
        log.info("Removed %d website source(s) duplicated by instructor material %s",
                 len(ids), source.id)
    return ids


class SourceService:
    def __init__(self, session: Session, clock: Clock, model: ModelClient | None = None,
                 runner: JobRunner | None = None) -> None:
        self.session = session
        self.clock = clock
        self.model = model
        self.runner = runner

    # --- helpers -------------------------------------------------------------------------------

    def _ingestion(self) -> IngestionService:
        if self.model is None:
            raise RuntimeError("SourceService needs a model client to start processing")
        return IngestionService(self.session, self.clock, self.model, self.runner,
                                on_replaced=remove_duplicate_website_sources)

    def _commit(self) -> None:
        try:
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise

    def _get(self, ctx: CourseContext, source_id: int) -> Source:
        source = self.session.get(Source, source_id, populate_existing=True)
        if source is None or source.course_id != ctx.course.id:
            raise NotFound(MSG_NOTE_NOT_FOUND)
        return source

    def _require(self, ctx: CourseContext, source: Source, action: SourceAction) -> None:
        if not can_source_action(action, ctx.role, source.uploader_id == ctx.user.id,
                                 SourceKind(source.kind)):
            raise PermissionDenied(MSG_NOT_ALLOWED)

    def _parse_upload(self, upload: UploadedFile | None, errors: dict[str, str]
                      ) -> ParsedFile | None:
        if upload is None or not upload.filename:
            errors["file"] = MSG_CHOOSE_FILE
            return None
        if problem := validate_upload(upload.filename, len(upload.data)):
            errors["file"] = problem
            return None
        try:
            return parse_file(upload.filename, upload.data)
        except ParseError as error:
            log.info("Upload refused: %s", error.reason)
            errors["file"] = error.message
            return None

    def _names(self, sources: Iterable[Source]) -> dict[int, str]:
        ids = {s.uploader_id for s in sources if s.uploader_id is not None}
        if not ids:
            return {}
        rows = self.session.exec(select(User.id, User.display_name).where(col(User.id).in_(ids)))
        return {user_id: name for user_id, name in rows}

    def _lecture_refs(self, source_ids: list[int]) -> dict[int, tuple[LectureRef, ...]]:
        if not source_ids:
            return {}
        rows = self.session.exec(
            select(SourceLectureTag.source_id, Lecture.id, Lecture.number, Lecture.title)
            .join(Lecture, Lecture.id == SourceLectureTag.lecture_id)
            .where(col(SourceLectureTag.source_id).in_(source_ids)))
        refs: dict[int, list[LectureRef]] = defaultdict(list)
        for source_id, lecture_id, number, title in rows:
            refs[source_id].append(LectureRef(lecture_id, number, title))
        return {k: tuple(sorted(v, key=lambda r: r.number)) for k, v in refs.items()}

    def present_many(self, ctx: CourseContext, sources: list[Source]) -> list[PublicSource]:
        """UP3: three queries for any number of sources, then presenting in memory."""
        names = self._names(sources)
        refs = self._lecture_refs([s.id for s in sources])
        return [present_source(s, names.get(s.uploader_id), ctx, refs.get(s.id, ()))
                for s in sources]

    def _course_sources(self, course_id: int, kinds: Iterable[SourceKind] = UPLOADED_KINDS):
        return (select(Source).where(Source.course_id == course_id,
                                     col(Source.kind).in_(list(kinds)))
                .order_by(col(Source.created_at).desc(), col(Source.id).desc()))

    # --- upload (US-4.1, US-4.7) ----------------------------------------------------------------

    def upload(self, ctx: CourseContext, upload: UploadedFile | None,
               form_data: dict[str, str]) -> tuple[Source, Job]:
        """BR-U2-1, BR-U2-4.1: validate and parse before saving; then save and start a job."""
        errors: dict[str, str] = {}
        form: UploadForm | None = None
        try:
            form = parse_form(UploadForm, form_data)
        except ValidationFailed as exc:
            errors.update(exc.errors)
        parsed = self._parse_upload(upload, errors)
        if errors or form is None or parsed is None or upload is None:
            raise ValidationFailed(errors)
        instructor = ctx.is_course_instructor
        kind = SourceKind.professor_material if instructor else SourceKind.student_note
        now = self.clock.now()
        source = Source(
            course_id=ctx.course.id, kind=kind, uploader_id=ctx.user.id, title=form.title,
            anonymous=(not instructor) and form.anonymous, file_type=parsed.file_type,
            original_filename=upload.filename.strip()[:255], text=parsed.text,
            content_hash=content_hash(parsed.text),
            page_starts=[[n, o] for n, o in parsed.pages],
            indexing_status=IndexingStatus.processing, created_at=now, updated_at=now,
            weight=initial_weight(kind),  # U3: 3.0 for instructor material (BR-U3-9.2)
        )
        try:
            self.session.add(source)
            self.session.flush()
            remove_duplicate_website_sources(self.session, source)
            job = self._ingestion().start_job(source, ctx.user.id)
        except BaseException:
            self.session.rollback()
            raise
        log.info("Source uploaded: source %s, kind %s, course %s", source.id, kind.value,
                 ctx.course.id)
        return source, job

    # --- tags (US-4.2) and name display (US-4.3) ------------------------------------------------

    def set_lecture_tags(self, ctx: CourseContext, source_id: int,
                         lecture_ids: Iterable[int]) -> None:
        """BR-U2-6.1, 6.4: uploader only; lectures of this course; clears "Re-tag needed"."""
        wanted = set(lecture_ids)

        def use_case() -> None:
            source = self._get(ctx, source_id)
            self._require(ctx, source, SourceAction.edit_tags)
            valid = set(self.session.exec(select(Lecture.id).where(
                Lecture.course_id == ctx.course.id, col(Lecture.id).in_(wanted))).all()) \
                if wanted else set()
            if valid != wanted:
                raise ValidationFailed({"lectures": MSG_LECTURES})
            try:
                self.session.exec(delete(SourceLectureTag).where(
                    col(SourceLectureTag.source_id) == source_id))
                now = self.clock.now()
                for lecture_id in sorted(wanted):
                    self.session.add(SourceLectureTag(source_id=source_id, lecture_id=lecture_id,
                                                      created_at=now))
                source.retag_needed = False
                self.session.add(source)
                self.session.commit()
            except IntegrityError as error:
                self.session.rollback()
                raise Collision() from error
            except BaseException:
                self.session.rollback()
                raise

        run_with_rerun(use_case)

    def set_anonymity(self, ctx: CourseContext, source_id: int, anonymous: bool) -> None:
        """BR-U2-10.6: uploader of a student note only; applies everywhere at once."""
        source = self._get(ctx, source_id)
        self._require(ctx, source, SourceAction.change_name)
        source.anonymous = anonymous
        self.session.add(source)
        self._commit()

    # --- replace (US-4.6) and delete (US-4.5) ----------------------------------------------------

    def replace_file(self, ctx: CourseContext, source_id: int,
                     upload: UploadedFile | None) -> Job:
        """BR-U2-7: same checks as an upload; the old version stays until indexing succeeds."""
        source = self._get(ctx, source_id)
        self._require(ctx, source, SourceAction.replace)
        if is_active_job(self.session, source.processing_job_id):
            raise ValidationFailed({"file": MSG_STILL_PROCESSING})
        errors: dict[str, str] = {}
        parsed = self._parse_upload(upload, errors)
        if errors or parsed is None or upload is None:
            raise ValidationFailed(errors)
        replacement = Replacement(parsed=parsed, original_filename=upload.filename.strip())
        return self._ingestion().start_job(source, ctx.user.id, replacement)

    def delete(self, ctx: CourseContext, source_id: int) -> None:
        """BR-U2-8: the single delete entry point; one transaction."""
        source = self._get(ctx, source_id)
        self._require(ctx, source, SourceAction.delete)
        try:
            remove_source_rows(self.session, [source_id])
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise
        log.info("Source deleted: source %s by user %s", source_id, ctx.user.id)

    # --- website sources (called by the site import, inside its transaction) --------------------

    def remove_website_sources(self, course_id: int) -> int:
        ids = list(self.session.exec(select(Source.id).where(
            Source.course_id == course_id, Source.kind == SourceKind.website)).all())
        remove_source_rows(self.session, ids)
        return len(ids)

    def professor_hashes(self, course_id: int) -> set[str]:
        return set(self.session.exec(select(Source.content_hash).where(
            Source.course_id == course_id,
            Source.kind == SourceKind.professor_material)).all())

    def retag_hook(self, course_id: int) -> Callable[[list[int]], None]:
        """BR-U2-6.3: U1's `before_remove` hook; runs inside replace_structure's transaction."""

        def before_remove(removed_lecture_ids: list[int]) -> None:
            removed = set(removed_lecture_ids)
            affected = set(self.session.exec(select(SourceLectureTag.source_id).where(
                col(SourceLectureTag.lecture_id).in_(removed))).all())
            if not affected:
                return
            tags: dict[int, set[int]] = defaultdict(set)
            for source_id, lecture_id in self.session.exec(
                    select(SourceLectureTag.source_id, SourceLectureTag.lecture_id)
                    .where(col(SourceLectureTag.source_id).in_(affected))):
                tags[source_id].add(lecture_id)
            deleted, flagged = retag_effects(tags, removed)
            for source_id, lecture_ids in deleted.items():
                self.session.exec(delete(SourceLectureTag).where(
                    col(SourceLectureTag.source_id) == source_id,
                    col(SourceLectureTag.lecture_id).in_(lecture_ids)))
            for source in self.session.exec(select(Source).where(col(Source.id).in_(flagged))):
                source.retag_needed = True
                self.session.add(source)
            self.session.flush()
            log.info("Refresh removed lectures %s: %d source(s) lost tags, %d need re-tagging",
                     sorted(removed), len(deleted), len(flagged))

        return before_remove

    # --- reads -------------------------------------------------------------------------------

    def get_source(self, ctx: CourseContext, source_id: int) -> PublicSourceDetail:
        source = self._get(ctx, source_id)
        names = self._names([source])
        refs = self._lecture_refs([source.id]).get(source.id, ())
        has_schedule = CourseStructureService(self.session, self.clock).get_outline(
            ctx.course.id).has_schedule
        return present_detail(source, names.get(source.uploader_id), ctx, refs, has_schedule)

    def get_owned(self, ctx: CourseContext, source_id: int, action: SourceAction) -> Source:
        """The raw source for a route that must check an action first (tag step, replace)."""
        source = self._get(ctx, source_id)
        self._require(ctx, source, action)
        return source

    def list_sources(self, ctx: CourseContext, filters: SourceFilters | None = None
                     ) -> list[PublicSource]:
        """BR-U2-15.3: student notes and professor material, newest first, one filter."""
        filters = filters or SourceFilters()
        query = self._course_sources(ctx.course.id)
        if filters.instructor_only:
            query = query.where(Source.kind == SourceKind.professor_material)
        tagged = select(SourceLectureTag.source_id)
        if filters.lecture_id is not None:
            query = query.where(col(Source.id).in_(
                tagged.where(SourceLectureTag.lecture_id == filters.lecture_id)))
        if filters.untagged:
            query = query.where(col(Source.id).not_in(tagged))
        return self.present_many(ctx, list(self.session.exec(query).all()))

    def list_for_lecture(self, ctx: CourseContext, lecture_id: int
                         ) -> tuple[list[PublicSource], list[PublicSource]]:
        """BR-U2-15.4: (professor material, student notes), each newest first."""
        tagged = self.list_sources(ctx, SourceFilters(lecture_id=lecture_id))
        material = [s for s in tagged if s.kind is SourceKind.professor_material]
        notes = [s for s in tagged if s.kind is SourceKind.student_note]
        return material, notes

    def list_untagged(self, ctx: CourseContext) -> list[PublicSource]:
        return self.list_sources(ctx, SourceFilters(untagged=True))

    def list_website_sources(self, ctx: CourseContext) -> list[PublicSource]:
        query = self._course_sources(ctx.course.id, [SourceKind.website]).order_by(None).order_by(
            col(Source.title), col(Source.id))
        return self.present_many(ctx, list(self.session.exec(query).all()))

    def list_lecture_counts(self, course_id: int) -> dict[int, LectureNoteCounts]:
        """BR-U2-15.1 (UP3): one GROUP BY query; website sources never count."""
        rows = self.session.exec(
            select(SourceLectureTag.lecture_id, Source.kind, func.count())
            .join(Source, Source.id == SourceLectureTag.source_id)
            .where(Source.course_id == course_id, col(Source.kind).in_(UPLOADED_KINDS))
            .group_by(SourceLectureTag.lecture_id, Source.kind))
        counts: dict[int, dict[str, int]] = defaultdict(dict)
        for lecture_id, kind, count in rows:
            counts[lecture_id][SourceKind(kind).value] = count
        return {lecture_id: LectureNoteCounts(
            lecture_id, notes=c.get("student_note", 0),
            instructor_material=c.get("professor_material", 0))
            for lecture_id, c in counts.items()}

    def count_retag_needed(self, ctx: CourseContext) -> int:
        return self.session.exec(select(func.count()).select_from(Source).where(
            Source.course_id == ctx.course.id, Source.uploader_id == ctx.user.id,
            Source.retag_needed == True)).one()  # noqa: E712

    def course_page_sources(self, ctx: CourseContext) -> CoursePageSources:
        return CoursePageSources(
            counts=self.list_lecture_counts(ctx.course.id),
            untagged=self.list_untagged(ctx),
            website_sources=self.list_website_sources(ctx),
            retag_count=self.count_retag_needed(ctx),
        )
