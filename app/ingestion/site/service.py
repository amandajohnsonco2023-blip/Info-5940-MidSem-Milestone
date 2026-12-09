"""SiteImportService: first import, Refresh and the automatic import at course creation
(C4; business logic model 7 and 8; BR-U2-11, BR-U2-12).

The fetch and extraction phases write nothing (UR1); one transaction then stores the outline
and the website sources; website text is indexed afterwards, one source at a time.
"""

import logging
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

from sqlmodel import Session

from app.accounts.models import User
from app.clock import Clock
from app.courses.enums import CourseRole
from app.courses.models import Course, CourseContext
from app.courses.structure import CourseStructureService
from app.db import SessionFactory
from app.errors import PermissionDenied, UserFacingError, ValidationFailed
from app.ingestion.parsing import ParsedFile, ParseError, check_length, extract_pdf_text
from app.ingestion.service import IngestionService
from app.ingestion.site.extract import CourseStructureExtractor
from app.ingestion.site.fetch import FetchedDocument, FetchError, SafeFetcher
from app.ingestion.site.html_text import extract_html_text, extract_links, page_title
from app.ingestion.site.limits import FETCH_TIME_LIMIT_SECONDS
from app.ingestion.site.outline import OutlinePage
from app.ingestion.site.urls import CrawlLink, plan_crawl, same_site_links
from app.jobs.enums import JobKind
from app.jobs.models import Job
from app.jobs.runner import JobRunner
from app.jobs.services import JobService
from app.llm.types import ModelClient, ModelOutputError, ModelUnavailableError
from app.services_base import MSG_COURSE_INSTRUCTORS_ONLY
from app.sources.enums import FileType, IndexingStatus, SourceKind
from app.sources.models import Source
from app.sources.rules import content_hash
from app.sources.service import SourceService

log = logging.getLogger(__name__)

MSG_UNREACHABLE = "We couldn't reach the course website. Try Refresh later."
MSG_UNSAFE = "The course website address isn't a public web address, so it can't be imported."
MSG_ROBOTS = ("The course website asks automated tools not to read this page, so it can't be "
              "imported.")
MSG_NOT_PAGE = "The course website address must point to a web page."
MSG_EXTRACTION = ("We couldn't read the schedule because the AI service didn't respond. "
                  "The previous outline is kept. Try Refresh later.")
MSG_NO_URL = "This course has no website address to import."

REASON_LABELS = {
    "too_large": "too large", "timeout": "timed out", "unreachable": "unreachable",
    "unsafe": "not a public address", "robots": "blocked by robots.txt",
    "not_html_or_pdf": "not a page or PDF", "no_text": "no readable text",
    "too_long": "too long to index",
    "duplicate_of_instructor_material": "already uploaded as instructor material",
    "over_cap": "over the import limit", "over_time": "import time limit reached",
}
_ENTRY_FAILURES = {"unsafe": MSG_UNSAFE, "not_html_or_pdf": MSG_NOT_PAGE}

FetcherFactory = Callable[[], SafeFetcher]


@dataclass(frozen=True)
class SkippedItem:
    url: str
    reason: str
    is_pdf: bool


@dataclass
class ImportResult:
    outline_status: str = ""
    lectures: int = 0
    exams: int = 0
    website_sources: int = 0
    pending_indexing: int = 0
    skipped: list[SkippedItem] = field(default_factory=list)
    pages_found: int = 0
    pdfs_found: int = 0


@dataclass(frozen=True)
class _Document:
    url: str
    title: str
    parsed: ParsedFile
    link_text: str | None


def _file_name(url: str) -> str:
    name = unquote(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1])
    return name or url


def skipped_summary(result: ImportResult) -> list[str]:
    """Lines like "Skipped 2 of 15 PDFs (too large)" (BR-U2-11.15, 11.17)."""
    lines = []
    counts = Counter((item.is_pdf, item.reason) for item in result.skipped)
    for (is_pdf, reason), n in sorted(counts.items()):
        total = result.pdfs_found if is_pdf else result.pages_found
        noun = "PDFs" if is_pdf else "pages"
        lines.append(f"Skipped {n} of {max(total, n)} {noun} ({REASON_LABELS[reason]})")
    return lines


class SiteImportService:
    def __init__(self, session: Session, clock: Clock, model: ModelClient,
                 runner: JobRunner | None = None,
                 fetcher_factory: FetcherFactory = SafeFetcher,
                 monotonic: Callable[[], float] = time.monotonic) -> None:
        self.session = session
        self.clock = clock
        self.model = model
        self.runner = runner
        self.fetcher_factory = fetcher_factory
        self.monotonic = monotonic

    # --- start (US-3.1, US-3.3, US-2.1) ---------------------------------------------------------

    def start_import(self, ctx: CourseContext) -> Job:
        """BR-U2-11.19, 11.20: course instructors only; one active import per course (U1
        BR-8.4: JobAlreadyActive shows the running job; races are rerun inside create)."""
        if not ctx.is_course_instructor:
            raise PermissionDenied(MSG_COURSE_INSTRUCTORS_ONLY)
        if not ctx.course.website_url:
            raise ValidationFailed({"_form": MSG_NO_URL})
        if self.runner is None:
            raise RuntimeError("SiteImportService needs a JobRunner to start imports")
        job = JobService(self.session, self.clock).create(ctx.course.id, ctx.user.id,
                                                          JobKind.site_import)
        course_id, clock, model = ctx.course.id, self.clock, self.model
        factory, monotonic = self.fetcher_factory, self.monotonic

        def work(session: Session, job_id: int) -> str | None:
            service = SiteImportService(session, clock, model, fetcher_factory=factory,
                                        monotonic=monotonic)
            return service.import_site(course_id, job_id)

        self.runner.start(job, work)
        log.info("Site import started: course %s, job %s", course_id, job.id)
        return job

    # --- the job --------------------------------------------------------------------------------

    def _event(self, job_id: int, message: str, step: int | None = None,
               total: int | None = None) -> None:
        JobService(self.session, self.clock).add_event(job_id, message[:200], step, total)

    def import_site(self, course_id: int, job_id: int) -> str:
        course = self.session.get(Course, course_id)
        if course is None or not course.website_url:
            raise UserFacingError(MSG_NO_URL)
        url = course.website_url
        term = str(course.term)
        sources = SourceService(self.session, self.clock)
        professor_hashes = sources.professor_hashes(course_id)
        self.session.rollback()  # UR1: no transaction while fetching or calling the model
        result = ImportResult()
        fetcher = self.fetcher_factory()
        try:
            documents, outline_pages = self._fetch_all(fetcher, url, job_id, result)
        finally:
            fetcher.close()
        documents = self._drop_duplicates(documents, professor_hashes, result)

        self._event(job_id, "Extracting the lecture outline...")
        try:
            outline = CourseStructureExtractor(self.model).extract(outline_pages, term)
        except (ModelUnavailableError, ModelOutputError) as error:
            log.warning("Outline extraction failed for course %s: %s (cause %s)", course_id,
                        type(error).__name__, type(error.__cause__).__name__)
            raise UserFacingError(MSG_EXTRACTION) from None

        self._event(job_id, "Saving outline and website sources...")
        new_ids = self._store(course_id, job_id, outline, documents)
        result.lectures = len(outline.lectures) if outline else 0
        result.exams = len(outline.exams) if outline else 0
        result.outline_status = "imported" if outline else "no_schedule"
        result.website_sources = len(new_ids)

        ingestion = IngestionService(self.session, self.clock, self.model)
        for step, source_id in enumerate(new_ids, start=1):
            self._event(job_id, "Indexing website text...", step, len(new_ids))
            if not ingestion.index_website_source(source_id, job_id):
                result.pending_indexing += 1
        self._summarize(job_id, result)
        log.info("Site import finished: course %s, %d lectures, %d website sources, "
                 "%d skipped", course_id, result.lectures, result.website_sources,
                 len(result.skipped))
        return f"course:{course_id}"

    def _fetch_all(self, fetcher: SafeFetcher, url: str, job_id: int,
                   result: ImportResult) -> tuple[list[_Document], list[OutlinePage]]:
        """Fetch phase (BR-U2-11.2 to 11.10, 11.14, 11.15). No database writes."""
        deadline = self.monotonic() + FETCH_TIME_LIMIT_SECONDS
        self._event(job_id, "Checking robots.txt...")
        robots = fetcher.fetch_robots(url)
        if not robots.allows(url):
            raise UserFacingError(MSG_ROBOTS)
        self._event(job_id, "Fetching course page...")
        try:
            entry = fetcher.fetch(url, is_entry=True)
        except FetchError as error:
            raise UserFacingError(_ENTRY_FAILURES.get(error.reason, MSG_UNREACHABLE)) from None
        if entry.kind != "html":
            raise UserFacingError(MSG_NOT_PAGE)
        scope = entry.url
        entry_html = entry.text()
        links = same_site_links(entry.url, extract_links(entry_html), scope)
        plan = plan_crawl(links)
        result.pages_found = len([link for link in links if not link.is_pdf])
        for link in plan.over_cap:
            if not link.is_pdf:
                result.skipped.append(SkippedItem(link.url, "over_cap", False))

        fetched_pages: list[FetchedDocument] = []
        pdf_links: list[CrawlLink] = [link for link in links if link.is_pdf]
        total = len(plan.pages)
        for step, link in enumerate(plan.pages, start=1):
            if not self._allowed(link, robots, deadline, result):
                continue
            self._event(job_id, "Fetching linked pages...", step, total)
            document = self._fetch_one(fetcher, link, result)
            if document is None:
                continue
            if document.kind == "pdf":
                fetched_pages.append(document)
                continue
            fetched_pages.append(document)
            for found in same_site_links(document.url, extract_links(document.text()), scope):
                if found.is_pdf:
                    pdf_links.append(found)

        unique_pdfs: dict[str, CrawlLink] = {}
        for link in pdf_links:  # entry page first, then each page in fetch order
            unique_pdfs.setdefault(link.url, link)
        pdf_plan = plan_crawl([CrawlLink(link.url, link.link_text, True, link.priority, order)
                               for order, link in enumerate(unique_pdfs.values())])
        result.pdfs_found = len(unique_pdfs)
        for link in pdf_plan.over_cap:
            result.skipped.append(SkippedItem(link.url, "over_cap", True))
        pdf_documents: list[FetchedDocument] = []
        total = len(pdf_plan.pdfs)
        for step, link in enumerate(pdf_plan.pdfs, start=1):
            if not self._allowed(link, robots, deadline, result):
                continue
            self._event(job_id, "Reading linked PDFs...", step, total)
            document = self._fetch_one(fetcher, link, result)
            if document is not None:
                if document.kind != "pdf":
                    result.skipped.append(SkippedItem(link.url, "not_html_or_pdf", True))
                    continue
                pdf_documents.append(document)

        documents: list[_Document] = []
        outline_pages: list[OutlinePage] = []
        for document in [entry, *fetched_pages, *pdf_documents]:
            converted = self._convert(document, result)
            if converted is None:
                continue
            documents.append(converted)
            if converted.parsed.file_type == "html":
                outline_pages.append(OutlinePage(url=document.url, title=converted.title,
                                                 text=converted.parsed.text,
                                                 link_text=document.link_text,
                                                 is_entry=document.is_entry))
        if not any(page.is_entry for page in outline_pages):
            outline_pages.insert(0, OutlinePage(url=entry.url, title=entry.url, text="",
                                                link_text=None, is_entry=True))
        return documents, outline_pages

    def _allowed(self, link: CrawlLink, robots, deadline: float, result: ImportResult) -> bool:
        if self.monotonic() > deadline:
            result.skipped.append(SkippedItem(link.url, "over_time", link.is_pdf))
            return False
        if not robots.allows(link.url):
            result.skipped.append(SkippedItem(link.url, "robots", link.is_pdf))
            return False
        return True

    def _fetch_one(self, fetcher: SafeFetcher, link: CrawlLink,
                   result: ImportResult) -> FetchedDocument | None:
        try:
            return fetcher.fetch(link.url, link_text=link.link_text)
        except FetchError as error:
            result.skipped.append(SkippedItem(link.url, error.reason, link.is_pdf))
            return None

    def _convert(self, document: FetchedDocument, result: ImportResult) -> _Document | None:
        is_pdf = document.kind == "pdf"
        try:
            if is_pdf:
                parsed = extract_pdf_text(document.data)
                title = _file_name(document.url)
            else:
                html = document.text()
                text = extract_html_text(html)
                if not text.strip():
                    raise ParseError("", "no_text")
                parsed = ParsedFile(text=text, file_type="html")
                title = page_title(html) or document.link_text or _file_name(document.url)
            check_length(parsed.text)
        except ParseError as error:
            reason = "no_text" if error.reason in ("unreadable", "no_text") else error.reason
            if not document.is_entry:
                result.skipped.append(SkippedItem(document.url, reason, is_pdf))
            return None
        return _Document(url=document.url, title=" ".join(title.split())[:200] or "Page",
                         parsed=parsed, link_text=document.link_text)

    def _drop_duplicates(self, documents: list[_Document], professor_hashes: set[str],
                         result: ImportResult) -> list[_Document]:
        """A4 (BR-U2-9.2): skip copies of instructor material and repeats within the import."""
        kept: list[_Document] = []
        seen: set[str] = set()
        for document in documents:
            digest = content_hash(document.parsed.text)
            if digest in professor_hashes:
                result.skipped.append(SkippedItem(
                    document.url, "duplicate_of_instructor_material",
                    document.parsed.file_type == "pdf"))
                continue
            if digest in seen:
                continue
            seen.add(digest)
            kept.append(document)
        return kept

    def _store(self, course_id: int, job_id: int, outline, documents: list[_Document]
               ) -> list[int]:
        """BR-U2-11.16: one transaction for outline, exams and website sources."""
        sources = SourceService(self.session, self.clock)
        now = self.clock.now()
        new_sources: list[Source] = []
        try:
            sources.remove_website_sources(course_id)
            for document in documents:
                parsed = document.parsed
                source = Source(
                    course_id=course_id, kind=SourceKind.website, uploader_id=None,
                    title=document.title, anonymous=False, file_type=FileType(parsed.file_type),
                    original_filename=None, origin_url=document.url[:2048], text=parsed.text,
                    content_hash=content_hash(parsed.text),
                    page_starts=[[n, o] for n, o in parsed.pages],
                    indexing_status=IndexingStatus.processing, processing_job_id=job_id,
                    created_at=now, updated_at=now)
                self.session.add(source)
                new_sources.append(source)
            self.session.flush()
            # replace_structure validates, calls the retag hook and commits everything above.
            CourseStructureService(self.session, self.clock).replace_structure(
                course_id, outline, before_remove=sources.retag_hook(course_id))
        except BaseException:
            self.session.rollback()
            raise
        return [source.id for source in new_sources]

    def _summarize(self, job_id: int, result: ImportResult) -> None:
        if result.outline_status == "no_schedule":
            first = (f"No lecture schedule was found. Saved {result.website_sources} website "
                     "pages and files.")
        else:
            first = (f"Imported {result.lectures} lectures, {result.exams} exams and "
                     f"{result.website_sources} website pages and files.")
        self._event(job_id, first)
        for line in skipped_summary(result):
            self._event(job_id, line)
        if result.pending_indexing:
            self._event(job_id, f"{result.pending_indexing} website sources are waiting for "
                                "indexing.")


def start_import_after_create(session_factory: SessionFactory, clock: Clock,
                              model_client: Callable[[], ModelClient], runner: JobRunner,
                              fetcher_factory: FetcherFactory) -> Callable[[Course, User], None]:
    """The course-created hook (BR-U2-12): starts the import for a course with a URL.

    Never raises: a failure is logged and the course stays created (BR-U2-12.3).
    """

    def on_course_created(course: Course, creator: User) -> None:
        if not course.website_url:
            return
        session = session_factory()
        try:
            ctx = CourseContext(course=course, user=creator, role=CourseRole.course_instructor)
            SiteImportService(session, clock, model_client(), runner,
                              fetcher_factory).start_import(ctx)
        except Exception:
            log.error("Could not start the site import for course %s", course.id, exc_info=True)
        finally:
            session.close()

    return on_course_created
