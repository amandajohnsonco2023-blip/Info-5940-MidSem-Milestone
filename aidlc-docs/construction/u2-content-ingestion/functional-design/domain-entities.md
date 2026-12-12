# U2 Content Ingestion: Domain Entities

**Stage**: CONSTRUCTION - Functional Design (U2)
**Driver**: Namra Shah
**Inputs**: `unit-of-work.md` (U2), `component-methods.md` (C4, C5, C6, C9), U1 `domain-entities.md`, plan answers Q1-Q29 and clarifications 1-2 (`construction/plans/u2-content-ingestion-functional-design-plan.md`, `construction/plans/u2-content-ingestion-functional-design-clarification-questions.md`)
**Related**: [`business-rules.md`](business-rules.md), [`business-logic-model.md`](business-logic-model.md), [`frontend-components.md`](frontend-components.md)

U2 owns three tables: `Source`, `SourceLectureTag` and `Passage`. This document fixes their fields, constraints and relationships, plus the enums, value objects and model-client message types that later units import. Validation rules and messages are in `business-rules.md` (rule IDs BR-U2-x.y).

Conventions (same as U1): every `id` is an auto-increment integer primary key; every timestamp is UTC; foreign keys are enforced.

---

## 1. Enums

| Enum | Values | Notes |
|---|---|---|
| `SourceKind` | `student_note`, `professor_material`, `website` | Decided by who uploads, never chosen on the form (Q4: A): a course instructor's upload is `professor_material`, a student's is `student_note`. `website` sources come only from the site import (C4). Display labels: "Note", "Instructor material", "Course website". |
| `IndexingStatus` | `processing`, `indexed`, `pending` | `processing`: first indexing is running. `indexed`: passages and embeddings are stored and the source is searchable. `pending`: shown as "Indexing pending"; the source is saved but not searchable until a retry succeeds (US-4.1, Q13: A). |
| `FileType` | `md`, `txt`, `pdf`, `html` | `md`, `txt`, `pdf` for uploads (FR-4.1); `html` and `pdf` for website sources. |
| `SuggestionConfidence` | `high`, `medium`, `low` | Returned by the lecture-suggestion call; only `high` and `medium` are shown (Q14: A). |
| `EmbedTask` | `document`, `query` | Passed to `ModelClient.embed`. U2 always uses `document`; U3 retrieval uses `query`. |

---

## 2. Tables

### 2.1 `Source` (C5)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK; **stable across replace** (FR-4.6); never reused after a delete (SQLite `AUTOINCREMENT`, CD14), so old citations can't point at a new note |
| `course_id` | FK `Course.id` | Required |
| `kind` | `SourceKind` | Required; never changes |
| `uploader_id` | FK `User.id` or null | Required for `student_note` and `professor_material`; null for `website` |
| `title` | str | Trimmed; 1-200 chars (US-4.1). Not unique (Q1: A). For website sources: the page `<title>` or the PDF file name, trimmed and cut to 200 chars |
| `anonymous` | bool | `student_note` only: default **true** ("Anonymous classmate", Q3: B). Always false for `professor_material` (instructor material always shows the instructor's name, Q3) and for `website` |
| `file_type` | `FileType` | Type of the current version |
| `original_filename` | str or null | Upload file name (cut to 255 chars), shown on the note page; null for website pages |
| `origin_url` | str or null | Website sources only: the fetched URL after redirects (max 2048 chars) |
| `text` | str | The extracted, normalized text of the current version (BR-U2-3.1). **The uploaded file itself is not kept** (Q2: A, clarification 1: A) |
| `content_hash` | str | SHA-256 hex of `hash_key(text)` (BR-U2-9.1); used only for duplicate detection (A4, Q26: A) |
| `page_starts` | list of [page, offset] (JSON) | PDF only: where each non-empty page starts in `text`, so retry and replace keep passage page ranges (added at Code Generation, CD13) |
| `indexing_status` | `IndexingStatus` | See BR-U2-4 |
| `processing_job_id` | FK `Job.id` or null | The latest `source_processing` job for this source (upload, retry or replace). Used to refuse a second processing run while one is active (BR-U2-4.6) |
| `suggested_lecture_ids` | list of int (JSON) | 0-2 lecture IDs from the last suggestion (Q15: A); shown pre-selected on the tag step. Empty means "No suggestion" |
| `retag_needed` | bool | Default false. Set by Refresh when the source lost all its tags (Q27: A); cleared when the uploader saves tags (BR-U2-6.4) |
| `weight` | float | Default `1.0`. **Written only by U3's `WeightService`**; U2 never changes it *(changed by U3: upload sets the starting weight with U3's `initial_weight(kind)`, 1.0 for notes and 3.0 for instructor material, BR-U3-9.2; later changes still go through `WeightService`)* |
| `created_at` | datetime | Set on insert; "Uploaded" date |
| `updated_at` | datetime | Set on insert and on a successful replace; shown as "Last updated" (FR-4.6) |

Constraints and invariants:
- `kind = website` exactly when `uploader_id` is null; `origin_url` is set only for `website`.
- `anonymous = true` only for `student_note`.
- `indexing_status = indexed` implies at least one `Passage` (a stored text always has at least one non-whitespace character, BR-U2-3).
- On first upload, `processing` and `pending` sources have **no** passages. A replacement that is still running or that failed leaves the old passages and status `indexed` (BR-U2-7.3).
- Website sources have no `SourceLectureTag` rows (Q8: A).

Relationships: belongs to `Course`; belongs to `User` (uploader); has many `SourceLectureTag`, `Passage`. U3 adds `Upvote`, `SlidesFlag`, `Endorsement`, `AgreementRecord`; U4 `GuideCitation` refers to passages and sources.

### 2.2 `SourceLectureTag` (C5)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `source_id` | FK `Source.id` | Required |
| `lecture_id` | FK `Lecture.id` | Required; must belong to the same course as the source |
| `created_at` | datetime | Set on insert |

Constraints: **unique** (`source_id`, `lecture_id`). A source has 0 or more tags (FR-4.3); 0 means "Not tied to a lecture".

### 2.3 `Passage` (C6)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK; new IDs on every re-index (replace or retry), never reused (`AUTOINCREMENT`, CD14) |
| `source_id` | FK `Source.id` | Required |
| `course_id` | FK `Course.id` | Copied from the source, so retrieval (U3) filters by course without a join |
| `ordinal` | int | 0-based position in the source; unique per source |
| `text` | str | 1-1,000 chars; exactly `source.text[char_start:char_end]` (BR-U2-3.5) |
| `char_start`, `char_end` | int | Span in `source.text`; `0 <= char_start < char_end <= len(text)` |
| `page_from`, `page_to` | int or null | PDF page numbers (1-based) the passage spans; null for `md`, `txt`, `html` |
| `embedding` | bytes | Float32 vector, little-endian. All passages in the database share one dimension (set in NFR Requirements) |

Constraints: **unique** (`source_id`, `ordinal`). Passages are only ever replaced as a whole set per source (BR-U2-4).

---

## 3. Value Objects (Pydantic, not tables)

### 3.1 Sources and ingestion

| Name | Fields | Used by |
|---|---|---|
| `UploadForm` | `title: str` (1-200 after trim, inner whitespace collapsed), `name_display: "anonymous" \| "named"` (default `anonymous`; ignored for course instructors) | Upload route |
| `UploadedFile` | `filename: str`, `data: bytes` (read with a 5 MB + 1 byte limit) | Upload and replace |
| `ParsedFile` | `text: str`, `file_type`, `pages: list[(page number, offset)]` (PDF: where each non-empty page begins in `text`; empty otherwise; CD5) | Output of `parse_file` and `extract_pdf_text` |
| `Chunk` | `ordinal: int`, `start: int`, `end: int`, `text: str` | Output of `chunk_text`; `text == source_text[start:end]` |
| `PublicSource` | `id`, `course_id`, `kind`, `kind_label`, `title`, `author_label`, `is_mine: bool`, `lecture_ids: list[int]`, `indexing_status`, `retag_needed` (true only when `is_mine`), `created_at`, `updated_at`, `origin_label?` (website: "Course website: <page or file>") | Every list and page; U4 citations; U4/U5 agent tools. **Never contains `uploader_id` or the real name of an anonymous uploader for a student viewer** (NFR-7) |
| `PublicSourceDetail` | `source: PublicSource` (with `lectures: tuple[LectureRef]`), `text`, `original_filename?`, `origin_url?`, `anonymous`, `can_edit_tags`, `can_change_name`, `can_replace`, `can_delete`, `can_retry`, `processing_job_id?` | Note page |
| `LectureRef` | `id`, `number`, `title` | Tags on note pages and lists |
| `SourceFilters` | `lecture_id: int \| None`, `untagged: bool`, `instructor_only: bool` (at most one set) | Notes page (Q29: A) |
| `LectureNoteCounts` | `lecture_id`, `notes: int` (student notes), `instructor_material: int` | Course page (US-3.5) |
| `LectureSuggestion` | `lecture_number: int`, `confidence: SuggestionConfidence` | Model output item |
| `LectureSuggestionResult` | `suggestions: list[LectureSuggestion]` (the model may return any number; U2 keeps at most 2) | Schema for `generate_structured` |
| `ProcessingResult` | Not built: `process_source` returns the job's `result_ref` (`source:<id>`, or None when the stale-job guard dropped the result); the outcome is read from the `Source` row | Code Generation |

### 3.2 Course site import

| Name | Fields | Used by |
|---|---|---|
| `ValidatedUrl` | `url: str` (normalized), `host: str`, `addresses: list[IPAddress]` | `validate_public_url` |
| `FetchedDocument` | `url` (final URL after redirects), `kind` (`html`, `pdf` or `text`), `data: bytes`, `charset?`, `link_text: str \| None` (text of the link that led here), `is_entry: bool` | `SafeFetcher.fetch` |
| `CrawlLink` | `url`, `link_text`, `is_pdf: bool`, `priority: bool` (Q19 keyword match), `page_order: int` | `same_site_links` |
| `CrawlPlan` | `pages: list[CrawlLink]` (max 19, plus the entry page = 20), `pdfs: list[CrawlLink]` (max 15), `over_cap: list[CrawlLink]` | Crawl caps (Q18: A) |
| `ExtractedPage` | `url`, `title`, `text`, `file_type` | After HTML/PDF text extraction |
| `RawOutlineEntry` | `kind: lecture \| exam \| review \| holiday \| other`, `number: int \| None`, `date: str \| None` (`YYYY-MM-DD`, parsed by Margins; CD12), `title: str \| None`, `topics: list[str]`, `exam_first_lecture: int \| None`, `exam_last_lecture: int \| None` | Schema for the outline `generate_structured` call |
| `RawOutline` | `entries: list[RawOutlineEntry]` | Model output; turned into U1's `ExtractedOutline` by `build_outline` |
| `ExtractedOutline`, `ExtractedLecture`, `ExtractedExam` | U1 value objects | Input to `replace_structure` |
| `ImportResult` | `outline_status`, `lectures: int`, `exams: int`, `website_sources: int`, `skipped: list[SkippedItem]`, `pending_indexing: int` | Return of `import_site`; summary event |
| `SkippedItem` | `url`, `reason: too_large \| timeout \| unreachable \| unsafe \| robots \| not_html_or_pdf \| no_text \| too_long \| duplicate_of_instructor_material \| over_cap \| over_time` (`too_long` and `over_time` added at NFR Requirements: U2-PERF-7, U2-REL-8, U2-REL-9) | Progress log (Q25: A) |

### 3.3 Model client (C9)

| Name | Fields | Notes |
|---|---|---|
| `Message` | `role: user \| model \| tool`, `text: str \| None`, `tool_calls: list[ToolCall]` (role `model` only), `tool_results: list[ToolResult]` (role `tool` only) | Provider-neutral; only `app/llm/` converts to `google-genai` types |
| `ToolDeclaration` | `name` (1-64 chars, `[a-z_][a-z0-9_]*`), `description`, `parameters: dict` (JSON Schema from a Pydantic model) | Used by U4's agent |
| `ToolCall` | `id: str`, `name: str`, `arguments: dict`, `signature: bytes \| None` | `signature` is Gemini 3's opaque `thought_signature`; it must be sent back unchanged when a model turn is replayed, or Gemini answers 400 (CD17, found by the live check). Margins' own IDs for calls without one start with `margins-local-` |
| `ToolResult` | `call_id: str`, `name: str`, `content: dict` | |
| `ModelTurn` | `text: str \| None`, `tool_calls: list[ToolCall]` | Return of `generate` |
| `ModelUnavailableError` | `user_message: str` | Timeouts, rate limits after retries, server errors, missing key. A `UserFacingError` (U1), so jobs show the message |
| `ModelOutputError` | `user_message: str` | `generate_structured` got output that does not match the schema |

---

## 4. Relationships Summary

| From | To | Cardinality | Notes |
|---|---|---|---|
| `Course` | `Source` | 1 to many | |
| `User` | `Source` (`uploader_id`) | 1 to many | null for website sources |
| `Source` | `SourceLectureTag` | 1 to many | uploader-edited (Q5: A); removed by Refresh (Q27: A) |
| `Lecture` | `SourceLectureTag` | 1 to many | tags to a removed lecture are deleted in `before_remove` (U1 BR-6.5) |
| `Source` | `Passage` | 1 to many | replaced as a whole set |
| `Source` | `Job` (`processing_job_id`) | many to 0..1 | latest processing job |

---

## 5. Interface Changes from Application Design

These refine the contracts in `component-methods.md` (that file is updated to match).

| Method | Change | Reason |
|---|---|---|
| `SourceService.upload(ctx, upload, form)` | The `kind` argument is removed; kind comes from the uploader's course role | Q4: A |
| `present_source(source, viewer: CourseContext)` | Takes the viewer's context (user and role) instead of only the role, and returns `is_mine` | The uploader must recognize their own anonymous notes; `retag_needed` is shown only to the uploader (Q27: A) |
| `IngestionService.process_source` | Suggestion runs for student notes **and** professor material, up to 2 lectures, only when the course has a schedule | Q15: A, US-3.4 |
| `IngestionService.retry_indexing(ctx, source_id) -> Job` | New | Q13: A |
| `IngestionService.recover_interrupted() -> int` | New; runs at startup after U1's job recovery | BR-U2-4.7 |
| `SourceService.list_lecture_counts(course_id)`, `list_for_lecture(ctx, lecture_id)`, `list_untagged(ctx)`, `list_website_sources(ctx)`, `count_retag_needed(ctx)` | New read methods for the course page | US-3.5, Q8: A, Q27: A |
| `ModelClient.embed(texts, task: EmbedTask = document)` | New `task` argument | Gemini embeddings differ for documents and queries; U3 uses `query` |
| `SiteImportService.start_import(ctx) -> Job` | Also used for the automatic import at course creation, through a course-created hook (BR-U2-12) | Q28: A |
| U1 `CourseService`, `CourseRequestService` | New optional constructor argument `on_course_created: Callable[[Course, User], None]` | Q28: A, keeps U1 free of U2 imports |
| U1 `JobService.latest_for_course(course_id, kind) -> Job \| None` | New read method | Course page shows the latest import status (BR-U2-15.6) |
