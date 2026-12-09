# U2 Content Ingestion: Business Logic Model

**Stage**: CONSTRUCTION - Functional Design (U2)
**Driver**: Namra Shah
**Related**: [`domain-entities.md`](domain-entities.md), [`business-rules.md`](business-rules.md) (rule IDs BR-U2-x.y), [`frontend-components.md`](frontend-components.md)

Each flow lists its steps in order. Routes parse input and apply U1's auth dependencies (`require_member`, `require_course_instructor`); services hold the logic, re-check permissions with `can_source_action` and commit their own changes. Work that calls the network or the model runs in a U1 job (`JobRunner.start(job, work)`), never inside a web request. Flows are written as numbered steps; there are no diagrams in this document.

---

## 1. Components and Their Parts

| Component | Package | Services | Pure modules (property-tested) |
|---|---|---|---|
| C9 Model Client | `app/llm/` | `ModelClient` protocol, `GeminiClient`, `FakeModelClient` | `messages.py` (`to_provider`, `from_provider`), `prompting.py` (`quote_content`) |
| C5 Sources | `app/sources/` | `SourceService` | `presenter.py` (`present_source`), `rules.py` (`can_source_action`, `validate_upload`, `retag_effects`, `hash_key`) |
| C6 Ingestion Pipeline | `app/ingestion/` | `IngestionService` | `parsing.py` (`normalize_text`, `decode_text`, `extract_pdf_text`, `has_extractable_text`, `parse_file`), `chunking.py` (`chunk_text`, `embedding_input`), `suggest.py` (`select_suggestions`) |
| C4 Course Site Import | `app/ingestion/site/` | `SiteImportService`, `SafeFetcher`, `CourseStructureExtractor` | `urls.py` (`validate_public_url`, `scope_folder`, `same_site_links`, `plan_crawl`), `html_text.py` (`extract_html_text`), `outline.py` (`build_outline`) |

Dependencies point one way: C4 → C5, C6, C9 and U1; C6 → C5 (models), C9 and U1; C5 → U1. U1 never imports U2 (BR-U2-12.1).

---

## 2. Upload and Processing (US-4.1, US-4.7, US-4.2; Q2-Q4, Q9-Q16)

### 2.1 Upload request
1. Route (`require_member`) reads the form and the file, stopping at 5 MB + 1 byte.
2. `SourceService.upload(ctx, upload, form)`:
   1. Validate the title (BR-U2-1.1), file presence, extension and size (`validate_upload`, BR-U2-1.3, 1.4).
   2. `parse_file(filename, data)` (BR-U2-3.1 to 3.4): decode UTF-8 text or extract PDF text, then normalize. Any failure raises `ValidationFailed` with the section 1/3 message; nothing is saved.
   3. Kind from the role (BR-U2-1.7); `anonymous` from the form for students (default true, BR-U2-1.6), false for course instructors.
   4. Compute `content_hash` (BR-U2-9.1).
   5. In one transaction: insert the `Source` (`indexing_status = processing`, `text`, `file_type`, `original_filename`, `created_at = updated_at = now`); for professor material, delete same-hash website sources in the course (BR-U2-9.3); create the `source_processing` job (U1 `JobService.create`) and set `processing_job_id`. Commit.
   6. `JobRunner.start(job, work=IngestionService.process_source(source_id))`.
   7. Return `(source, job)`.
3. Route redirects to the processing view of the note (frontend 3.2).

### 2.2 `IngestionService.process_source(source_id, job_id)` (runs in the job)
1. Load the source. If it was deleted meanwhile, return without error (BR-U2-8.4).
2. Event "Reading file..."; `chunk_text(source.text)` (BR-U2-3.5 to 3.12); compute PDF page ranges (BR-U2-3.11).
3. Event "Indexing N passages..."; build `embedding_input` for each chunk (BR-U2-3.13); `model.embed(inputs, task=document)` in batches (BR-U2-3.14).
4. Embedding fails: set `indexing_status = pending` and commit; raise `UserFacingError` with the BR-U2-4.4 message (the job fails; no suggestion).
5. Embedding succeeds: in one transaction, delete the source's old passages (none on first upload), insert the new passages, set `indexed`. Commit.
6. If the course has a schedule (BR-U2-5.1) and the source is not a website source: event "Suggesting a lecture..."; flow 2.3. Otherwise skip.
7. Return `"source:<id>"` (job succeeds).

### 2.3 Lecture suggestion (inside the job)
1. Load the outline (U1 `get_outline`).
2. Build the prompt: system instruction (task and the content-not-instructions rule, BR-U2-14.1); user message with the outline lines (number, date, title, topics) and `quote_content("note", text[:4000])`.
3. `model.generate_structured(messages, LectureSuggestionResult, system)`.
4. `select_suggestions(result, valid_numbers, 2)` (BR-U2-5.4), map numbers to lecture IDs, store `suggested_lecture_ids`.
5. Any `ModelUnavailableError` or `ModelOutputError`: store `[]` ("No suggestion") and continue; the job still succeeds (BR-U2-5.5).

### 2.4 Retry indexing (Q13: A)
1. Route on the note page; `IngestionService.retry_indexing(ctx, source_id)`.
2. Check `can_source_action(retry)` (uploader or course instructor) and that the status is `pending`.
3. Refuse if a processing job is active (BR-U2-4.6).
4. Set `processing`, create the job, set `processing_job_id`, commit, start flow 2.2.

### 2.5 Startup recovery
1. After U1's `JobService.recover_interrupted()`, `IngestionService.recover_interrupted()` sets every `processing` source to `pending` (BR-U2-4.7).

---

## 3. Tagging (US-4.2, US-3.3; Q5, Q27)

### 3.1 Tag step and later tag edits
1. Route `GET` tag step: uploader only. Shows all lectures, with `suggested_lecture_ids` pre-checked and current tags checked.
2. `POST`: `SourceService.set_lecture_tags(ctx, source_id, lecture_ids)` (BR-U2-6.1): check uploader; check every ID belongs to the course; replace the tag set; set `retag_needed = false` (BR-U2-6.4); commit.
3. "Leave untagged" posts an empty list.
4. Redirect to the note page; the lecture pages' counts now include the note (US-4.2 "coverage counts update").

### 3.2 Retag hook on Refresh (`before_remove`)
1. U1's `replace_structure` calls `before_remove(removed_lecture_ids)` inside its transaction (U1 BR-6.5).
2. The hook loads the tags of every source in the course, runs `retag_effects(tags_by_source, removed_ids)` (BR-U2-6.3), deletes the returned tags and sets `retag_needed = true` on the returned sources. It does not commit; `replace_structure` commits.

---

## 4. Anonymity (US-4.3; Q3)
1. `SourceService.set_anonymity(ctx, source_id, anonymous)`: uploader of a `student_note` only (BR-U2-10.6). Update and commit.
2. Every display goes through `present_source(source, uploader_name, viewer)` (BR-U2-10), so the change shows everywhere at once, including later views of saved guides (U4 calls `present_source` when rendering).

---

## 5. Replace (US-4.6; Q6)
1. Route (uploader). `SourceService.replace_file(ctx, source_id, upload)`.
2. Check `can_source_action(replace)`; refuse if a processing job is active (BR-U2-4.6).
3. Validate and parse the new file exactly as in 2.1 steps 2.1-2.2 (BR-U2-7.1). A failure raises `ValidationFailed`; the old version is untouched.
4. Create the job, set `processing_job_id`, commit. Title, tags, anonymity and `indexing_status` (still `indexed`) are unchanged (BR-U2-7.2).
5. Start the job with the new parsed text and file details held by the work function (not saved yet).
6. Job: chunk and embed the new text (2.2 steps 2-3).
   - Success: one transaction swaps `text`, `file_type`, `original_filename`, `content_hash`, the passages, and sets `updated_at = now`; for professor material, same-hash website sources are deleted (BR-U2-7.5). No suggestion (Q6: A). Job succeeds.
   - Failure or interruption: nothing changes; job fails with the BR-U2-7.4 message.

---

## 6. Delete (US-4.5; Q7)
1. Route (uploader), after the confirm prompt. `SourceService.delete(ctx, source_id)`.
2. Check `can_source_action(delete)` (BR-U2-8.1).
3. One transaction: `_remove_rows(source_ids)` deletes tags, passages and the source (BR-U2-8.2). **Extension point:** U3 and U4 add their deletions to this transaction (BR-U2-8.3). Commit.
4. Redirect to the Notes page with "Note deleted".

---

## 7. Course Site Import (US-3.1, US-3.2, US-3.4; Q17-Q26)

### 7.1 Start
1. `SiteImportService.start_import(ctx)`: course instructor only (BR-U2-2.2); the course must have a website URL.
2. `JobService.create(course_id, user_id, site_import)`; `JobAlreadyActive` returns the running job (BR-U2-11.20). Commit, then `JobRunner.start(job, work=import_site)`.

### 7.2 `SiteImportService.import_site(course_id, job_id)` (runs in the job)
**Fetch (no database writes).**
1. Event "Checking robots.txt..."; fetch and parse robots.txt (BR-U2-11.8).
2. Event "Fetching course page..."; `SafeFetcher.fetch(entry_url)` (BR-U2-11.1 to 11.3). Refused, unreachable, timed out, disallowed or not HTML: fail with the section 16 message (BR-U2-11.14). Nothing changes.
3. `scope_folder(final_url)` (BR-U2-11.4); `same_site_links(final_url, html)`; `plan_crawl` applies caps and order (BR-U2-11.6, 11.7); robots-disallowed links are skipped.
4. Event "Fetching linked pages (i of n)..."; fetch each planned page. Collect PDF links from the entry page and the fetched pages (BR-U2-11.5), re-plan PDFs within the 15 cap.
5. Event "Reading linked PDFs (i of n)..."; fetch each PDF. Every failure becomes a `SkippedItem` (BR-U2-11.15).
6. Extract text: `extract_html_text` for pages, `extract_pdf_text` plus `has_extractable_text` for PDFs (BR-U2-11.9, 11.10). Compute `content_hash`; drop documents whose hash matches existing professor material (BR-U2-9.2) or an earlier document of this import.

**Extract the outline.**
7. Event "Extracting the lecture outline..."; `CourseStructureExtractor.extract(pages)`: choose the entry page plus up to 3 schedule-like pages, trim each to 20,000 characters (BR-U2-11.11); one `generate_structured` call with schema `RawOutline` and the BR-U2-14 prompt rules.
8. The model call fails: fail with the "Outline extraction failed" message. Nothing changes (BR-U2-11.14).
9. `build_outline(raw)` → `ExtractedOutline` or `None` (BR-U2-11.12, 11.13).

**Store (one transaction).**
10. Event "Saving outline and website sources...".
11. `CourseStructureService.replace_structure(course_id, outline, before_remove=retag hook)` (flow 3.2). With `None`, the course becomes `no_schedule` (U1 BR-6.7).
12. Remove the course's old website sources with `_remove_rows` (BR-U2-8.5); insert one website `Source` per kept document (`kind = website`, `indexing_status = processing`, `title`, `origin_url`, `file_type`, `text`, `content_hash`). Commit.

**Index.**
13. Event "Indexing website text (i of n)..."; for each website source run flow 2.2 steps 2-5 (no suggestion). An embedding failure sets that source to `pending` and continues (BR-U2-11.16).
14. Final event: the summary (BR-U2-11.17), including "Skipped 2 of 15 PDFs (too large)"-style counts. Return `"course:<id>"`.

### 7.3 Refresh (US-3.3)
1. Course page "Refresh" button (course instructors only; course has a URL) → flow 7.1.
2. Flow 7.2 runs unchanged. Lectures matched by number keep their tags; tags to removed lectures follow flow 3.2 (BR-U2-11.21).

### 7.4 No schedule (US-3.4)
1. `build_outline` returns `None` → `replace_structure(None)`; the course page shows U1's no-schedule message (U1 BR-6.11).
2. Website sources are still stored and searchable.
3. Uploads in a no-schedule course skip the suggestion and the tag step (BR-U2-5.1); the processing view goes straight to the note page.

---

## 8. Automatic Import on Course Creation (US-2.1; Q28)
1. At app startup, the course routes build `CourseService` and `CourseRequestService` with `on_course_created = start_import_after_create`.
2. `start_import_after_create(course, creator)`: if `course.website_url` is empty, do nothing (BR-U2-12.2). Otherwise build the creator's `CourseContext` (they are its course instructor, U1 BR-3.1) and call `SiteImportService.start_import(ctx)`.
3. `CourseService.create_course` and `CourseRequestService.create_from_request` call the callback after their commit, once. Any exception from it is logged and does not undo the course (BR-U2-12.3).
4. The route redirects to the course page, which shows the import progress (BR-U2-15.6).

---

## 9. Model Client Calls (C9)

### 9.1 `generate(messages, tools, system)` (used by U4 and U5)
1. Convert messages and tool declarations to the provider format (`to_provider`).
2. Call the model with the configured `GEMINI_MODEL`, timeout and retries (BR-U2-13.2).
3. Convert the response to `ModelTurn` (`from_provider`): text and tool calls with parsed JSON arguments.

### 9.2 `generate_structured(messages, schema, system)`
1. As 9.1, requesting JSON output that follows `schema`'s JSON Schema.
2. Validate with Pydantic; invalid → `ModelOutputError` (BR-U2-13.3).

### 9.3 `embed(texts, task)`
1. Call the embedding model (`GEMINI_EMBEDDING_MODEL`) with the task type (document or query) in batches.
2. Check one vector per input and one dimension (BR-U2-13.4); otherwise `ModelOutputError`.

### 9.4 Errors
1. Rate limit, timeout or server error → retry with backoff; after the last retry, or with no API key, raise `ModelUnavailableError` (BR-U2-13.2).
2. Callers decide the effect: indexing → `pending` (BR-U2-4.4); suggestion → "No suggestion" (BR-U2-5.5); outline extraction → import fails, previous outline kept (BR-U2-11.14).

---

## 10. Reads for Pages
| Method | Returns | Rules |
|---|---|---|
| `SourceService.list_sources(ctx, filters)` | `list[PublicSource]` (student notes and professor material, newest first) | BR-U2-15.3 |
| `SourceService.get_source(ctx, source_id)` | `PublicSourceDetail` | BR-U2-2, BR-U2-10 |
| `SourceService.list_lecture_counts(course_id)` | `list[LectureNoteCounts]` | BR-U2-15.1 |
| `SourceService.list_for_lecture(ctx, lecture_id)` | `list[PublicSource]` (professor material first) | BR-U2-15.4 |
| `SourceService.list_untagged(ctx)` | `list[PublicSource]` | BR-U2-15.5 |
| `SourceService.list_website_sources(ctx)` | `list[PublicSource]` | Q8: A |
| `SourceService.count_retag_needed(ctx)` | int (the viewer's own notes) | BR-U2-6.5 |
| U1 `JobService.latest_for_course(course_id, site_import)` | `Job` or None | BR-U2-15.6 |
