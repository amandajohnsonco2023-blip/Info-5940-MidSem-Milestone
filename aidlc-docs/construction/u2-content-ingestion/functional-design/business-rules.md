# U2 Content Ingestion: Business Rules

**Stage**: CONSTRUCTION - Functional Design (U2)
**Driver**: Namra Shah
**Decisions applied**: plan answers Q1-Q29 (`construction/plans/u2-content-ingestion-functional-design-plan.md`) and clarifications 1-2 (`construction/plans/u2-content-ingestion-functional-design-clarification-questions.md`)
**Related**: [`domain-entities.md`](domain-entities.md), [`business-logic-model.md`](business-logic-model.md), [`frontend-components.md`](frontend-components.md); U1 [`business-rules.md`](../../u1-platform-and-access/functional-design/business-rules.md) (BR-x.y)

Rule IDs are `BR-U2-x.y`, so they never clash with U1's `BR-x.y`. Functions in `code` font are pure (no database, no network) unless stated otherwise; they are the property-based test targets in section 18. Numeric limits marked *(tunable)* are starting values that NFR Requirements may change after the D10 model check.

---

## 1. Upload Validation (C5; FR-4.1, US-4.1)

Checks run in this order; the first failure is shown and **nothing is saved**.

| ID | Rule | Message |
|---|---|---|
| BR-U2-1.1 | Title is required, trimmed with inner runs of whitespace collapsed to one space (added at Code Generation), 1-200 chars. Titles need **not** be unique in a course (Q1: A); lists and citations tell same-titled notes apart by author label and date (BR-U2-15.2) | "Enter a title (up to 200 characters)" |
| BR-U2-1.2 | A file is required | "Choose a file to upload" |
| BR-U2-1.3 | `validate_upload(filename, size)`: the extension, compared case-insensitively, is `.md`, `.txt` or `.pdf` | "Only .md, .txt and .pdf files can be uploaded." |
| BR-U2-1.4 | Size is 1 byte to 5 MB (5 × 1024 × 1024 bytes). The server stops reading at 5 MB + 1 byte | Over: "Notes must be 5 MB or smaller." Empty: "This file is empty." |
| BR-U2-1.5 | The file must parse (section 3): `.md`/`.txt` must be UTF-8 (BR-U2-3.2); a `.pdf` must start with `%PDF-`, open without a password and have extractable text (BR-U2-3.3) | Messages in BR-U2-3.2 and BR-U2-3.3 |
| BR-U2-1.6 | The name choice (`anonymous`) defaults to **"Anonymous classmate"** for students (Q3: B). Course instructors see no choice: their uploads always show their name (Q3) | none |
| BR-U2-1.7 | The kind is decided by the uploader's course role, never by the form: course instructor → `professor_material`, student → `student_note` (Q4: A, US-4.7). Students never see an instructor-material option | none |
| BR-U2-1.8 | The original file is **not stored**; only the extracted text is kept (Q2: A, clarification 1: A). Nothing is written to disk | none |

---

## 2. Permissions on Sources (C5; NFR-7)

`can_source_action(action, viewer_role, viewer_id, source)` is the single pure check. Services re-check it and raise `PermissionDenied` (403). A source of another course, or any source for a non-member, gives 404 (U1 BR-7).

| Action | Student note | Professor material | Website source |
|---|---|---|---|
| View (list, page) | any member | any member | any member |
| Edit tags | uploader only (Q5: A) | uploader only | nobody (never tagged, Q8: A) |
| Change name display | uploader only | nobody (always named) | nobody |
| Replace file | uploader only (US-4.6) | uploader only | nobody (Refresh only) |
| Delete | uploader only (US-4.5) | uploader only | nobody (Refresh only) |
| Retry indexing | uploader or any course instructor (Q13: A) | uploader or any course instructor | any course instructor |

| ID | Rule |
|---|---|
| BR-U2-2.1 | Actions the viewer may not perform are not shown on the page, and the endpoint still returns 403 (US-4.5). |
| BR-U2-2.2 | Refresh and every import action need `course_instructor` (US-3.3); students get 403. |

---

## 3. Parsing and Chunking (C6; FR-4.7, Q9-Q12)

### 3.1 Parsing

| ID | Rule |
|---|---|
| BR-U2-3.1 | `normalize_text(s)`: remove a leading byte-order mark; convert `\r\n` and `\r` to `\n`; remove NUL and other control characters except `\n`, `\t` and `\f`; strip trailing spaces on each line; strip leading and trailing blank lines. Idempotent. The stored `Source.text` is always normalized. |
| BR-U2-3.2 | `decode_text(data)` for `.md` and `.txt`: **UTF-8 only**, a leading BOM allowed (Q11: A). Invalid UTF-8, or a NUL byte, is refused with "This file isn't UTF-8 text. Save it as UTF-8 and try again." A text with no non-whitespace character is refused with "This file has no text." |
| BR-U2-3.3 | `extract_pdf_text(data)`: text is extracted page by page and pages are joined with `\f`; `page_starts` records each page's start offset. A file that does not start with `%PDF-`, cannot be opened, or is encrypted with a real password is refused with (a PDF "encrypted" with an empty user password opens without one, so it is read normally; CD4) "This PDF couldn't be read. Check that it isn't damaged or password-protected." |
| BR-U2-3.4 | `has_extractable_text(text)` is true when the whole text has **at least 200 non-whitespace characters** (Q10: A). Otherwise the upload is refused with "This PDF has no text we can read (it may be a scan). Upload a typed PDF, .md or .txt file." The same rule skips website PDFs (`no_text`). |

### 3.2 Chunking (Q9: A)

`chunk_text(text, max_chars=1000, overlap=150, min_chars=300)` *(sizes tunable)*:

| ID | Rule |
|---|---|
| BR-U2-3.5 | Every passage is a span of the normalized text: `passage.text == text[start:end]`, with 1 ≤ `len` ≤ `max_chars`, and it contains at least one non-whitespace character. |
| BR-U2-3.6 | **Blocks.** The text is first split into blocks at: Markdown heading lines (a line starting with 1-6 `#` and a space), blank lines (paragraph breaks), and PDF page breaks (`\f`). |
| BR-U2-3.7 | **Packing.** Blocks are added to the current passage in order while it stays within `max_chars`. A heading block starts a new passage when the current passage already has at least `min_chars` characters, so passages follow the note's sections without becoming tiny. |
| BR-U2-3.8 | **Long blocks.** A single block longer than `max_chars - overlap` (850 characters) is split, so a size break always has room for the overlap (CD2): at sentence ends (`.`, `?`, `!` followed by whitespace); a sentence longer than that limit is split at the last whitespace before it, or exactly at it if there is none. |
| BR-U2-3.9 | **Overlap.** Each passage after the first that was started because of the size limit (not at a heading, BR-U2-3.7) starts up to `overlap` characters before the previous passage's end, moved forward to the next word start, so a sentence cut at a boundary appears in both. Starts and ends both strictly increase. |
| BR-U2-3.10 | **Coverage.** Every non-whitespace character of the text lies in at least one passage. A text of `max_chars` or fewer characters gives exactly one passage, even if it has headings (clarified at Code Generation, 2026-12-08). A passage started at a heading has no overlap, so citations begin at the section title. |
| BR-U2-3.11 | For PDFs, `page_from` and `page_to` are computed from `page_starts` and the passage span. |
| BR-U2-3.12 | `chunk_text` is deterministic: the same input gives the same passages. |

### 3.3 Embedding input (Q12: A)

| ID | Rule |
|---|---|
| BR-U2-3.13 | `embedding_input(title, origin_label, passage_text)` = `"Title: <title>\n"` + (website sources: `"Page: <page or file name>\n"`) + `"\n"` + passage text. The header is used only for embedding; the stored and cited passage text is unchanged. |
| BR-U2-3.14 | Embeddings are requested through `ModelClient.embed(texts, task=document)` in batches *(batch size tunable)*. Every vector returned must have the same dimension; a missing or extra vector is treated as a model failure. |

---

## 4. Indexing Status and Processing (C6; US-4.1, Q13, Q16)

| ID | Rule |
|---|---|
| BR-U2-4.1 | A new upload is saved with `indexing_status = processing` and a `source_processing` job is started (U1 `JobRunner`). Parsing and validation happen **before** saving (section 1), so a bad file saves nothing. |
| BR-U2-4.2 | The processing job runs: chunk → embed → store passages → lecture suggestion (section 5). Its progress messages are "Reading file...", "Indexing N passages...", "Suggesting a lecture..." (Q16: A). |
| BR-U2-4.3 | **Embedding succeeds**: the passages are stored and the status becomes `indexed` in one transaction. The job succeeds with `result_ref = "source:<id>"`. |
| BR-U2-4.4 | **Embedding fails** (`ModelUnavailableError` or `ModelOutputError`): no passages are stored, the status becomes `pending` ("Indexing pending"), no suggestion call is made, and the job fails with "Your note was saved, but indexing failed, so it won't appear in search yet. Use Retry indexing on the note page." The note is listed and readable, and it is excluded from search (U3 searches only `indexed` sources). |
| BR-U2-4.5 | **Retry indexing** (Q13: A) is offered on the page of a `pending` source to the uploader and to course instructors (BR-U2-2). It sets `processing`, starts a new `source_processing` job and runs BR-U2-4.2 to 4.4. Margins never retries automatically. |
| BR-U2-4.6 | A source has at most one active processing job. Retry or Replace while `processing_job_id` refers to a queued or running job gives "This note is still being processed. Try again in a moment." |
| BR-U2-4.7 | `recover_interrupted()` runs at startup after U1's job recovery (U1 BR-8.6): every source still `processing` becomes `pending`. |

---

## 5. Lecture Suggestion (C6, C9; US-4.2, Q14-Q15)

| ID | Rule |
|---|---|
| BR-U2-5.1 | A suggestion is made only when the course has a schedule (`has_schedule`, U1). Without a schedule there is no suggestion call and no tag step (US-3.4). |
| BR-U2-5.2 | Suggestions are made for `student_note` **and** `professor_material` (Q15: A), never for website sources. |
| BR-U2-5.3 | One `generate_structured` call with schema `LectureSuggestionResult` (Q14: A). The prompt holds the outline (number, date, title and topics of every lecture) and the **first 4,000 characters** *(tunable)* of the note text, quoted as content (section 14). |
| BR-U2-5.4 | `select_suggestions(raw, valid_numbers, limit=2)`: drop numbers not in the outline and `low` confidence; remove duplicates (keeping the higher confidence); order `high` before `medium`, then by lecture number; keep at most **2** (Q15: A). |
| BR-U2-5.5 | The result is stored as `suggested_lecture_ids`. An empty result, or any model failure or timeout, gives "No suggestion" and the uploader tags by hand (US-4.2). A failed suggestion never fails the job. |
| BR-U2-5.6 | The suggestion is never applied automatically: tags change only when the uploader saves the tag step (BR-U2-6.1). |

---

## 6. Tagging and "Re-tag needed" (C5; FR-4.3, US-3.3, US-4.2, Q5, Q27)

| ID | Rule |
|---|---|
| BR-U2-6.1 | `set_lecture_tags(ctx, source_id, lecture_ids)`: uploader only (Q5: A). Every ID must be a lecture of the same course; otherwise `ValidationFailed` "Choose lectures from this course". Duplicates are ignored. `[]` means "Not tied to a lecture". The old tag set is replaced in one transaction. |
| BR-U2-6.2 | A source can have any number of tags (FR-4.3). Untagged sources are searchable but do not count toward lecture coverage (FR-4.4). |
| BR-U2-6.3 | **Refresh.** `retag_effects(tags_by_source, removed_lecture_ids)` runs inside U1's `before_remove` hook (U1 BR-6.5): every tag to a removed lecture is deleted; a source whose tags were **all** removed gets `retag_needed = true`; a source that keeps at least one tag gets no badge (Q27: A). A source with no tags before the refresh is not touched. |
| BR-U2-6.4 | `retag_needed` is cleared whenever the uploader saves tags, including an empty set (Q27: A). |
| BR-U2-6.5 | The "Re-tag needed" badge is shown **only to the uploader** (on the note page, in lists and as a course-page notice "N of your notes need new lecture tags"). |
| BR-U2-6.6 | A refresh that finds no schedule removes every lecture (U1 BR-6.7), so every tagged source becomes untagged and is flagged by BR-U2-6.3. |

---

## 7. Replace (C5, C6; FR-4.6, US-4.6, Q6)

| ID | Rule |
|---|---|
| BR-U2-7.1 | Uploader only. The new file passes the same checks as an upload (section 1). It may be a different allowed type (for example `.md` replaced by `.pdf`) (Q6: A). A validation failure leaves the old version unchanged (US-4.6). |
| BR-U2-7.2 | Title, tags, anonymity, `id`, `created_at` and everything U3 attaches (upvotes, flags, endorsement) are **kept**. No new lecture suggestion is made (Q6: A); the uploader can retag afterwards. |
| BR-U2-7.3 | The new text is chunked and embedded in a `source_processing` job while the old version stays visible and searchable. Only when embedding succeeds are `text`, `file_type`, `original_filename`, `content_hash`, the passages and `updated_at` swapped, in one transaction. |
| BR-U2-7.4 | If embedding fails, or the job is interrupted, nothing changes and the job fails with "The new version couldn't be indexed, so the previous version is still shown. Try replacing again." |
| BR-U2-7.5 | Replacing professor material also applies the A4 duplicate rule to the new text (BR-U2-9.3). |

---

## 8. Delete (C5; FR-4.6, US-4.5, Q7)

| ID | Rule |
|---|---|
| BR-U2-8.1 | Uploader only, after a confirmation ("Delete this note? This can't be undone."). |
| BR-U2-8.2 | `SourceService.delete` is the **single delete entry point** (Q7: A). In U2 it deletes the source's tags, passages and the source in **one transaction** (hard delete). |
| BR-U2-8.3 | Later units add their steps to this same method, inside the same transaction: U3 deletes upvotes, flags, endorsement and agreement records; U4 makes saved guide citations show "(removed note)". These edits are listed in their code generation plans and reviewed by the U2 owner. |
| BR-U2-8.4 | Deleting a source with an active processing job is allowed; the job finds the source gone and ends without error. |
| BR-U2-8.5 | Website sources are removed only by Refresh, through the same internal row-removal step. |

---

## 9. Duplicate Documents (A4; Q26: A)

| ID | Rule |
|---|---|
| BR-U2-9.1 | `hash_key(text)`: casefold, then collapse every run of whitespace to one space and trim. `content_hash = sha256(hash_key(text))`. Texts that differ only in case or whitespace get the same hash. |
| BR-U2-9.2 | **On import:** a website source whose `content_hash` equals the hash of any `professor_material` in the course is not stored; it is logged as skipped (`duplicate_of_instructor_material`). |
| BR-U2-9.3 | **On instructor upload or replace:** website sources in the same course with the same hash are deleted in the same transaction that saves the professor material. |
| BR-U2-9.4 | Student notes are never deduplicated: two students may upload the same text. |

---

## 10. Anonymity Presenter (C5; FR-4.5, NFR-7, AD-13)

`present_source(source, uploader_name, viewer)` is the **only** function that turns a `Source` into something a template, agent tool or other unit sees.

| ID | Rule |
|---|---|
| BR-U2-10.1 | `website`: author label "Course website"; `origin_label` "Course website: <page title or file name>" (FR-3.7). |
| BR-U2-10.2 | `professor_material`: author label is the instructor's display name, for every viewer; kind label "Instructor material". |
| BR-U2-10.3 | `student_note`, not anonymous: author label is the display name, for every viewer. |
| BR-U2-10.4 | `student_note`, anonymous: course instructors see "<display name> (shown to students as Anonymous classmate)"; the uploader sees "You (shown as Anonymous classmate)"; every other student sees **"Anonymous classmate"**. |
| BR-U2-10.5 | `PublicSource` never contains `uploader_id`. For a student viewer who is not the uploader, no field contains the uploader's name when the note is anonymous. |
| BR-U2-10.6 | `set_anonymity(ctx, source_id, anonymous)`: uploader of a `student_note` only. The new choice applies everywhere at once, including saved guides when they are viewed again (US-4.3), because every display calls `present_source`. |

---

## 11. Course Site Import (C4; FR-3, US-3.1-US-3.4)

### 11.1 Safe fetching (FR-3.2, NFR-2)

| ID | Rule |
|---|---|
| BR-U2-11.1 | `validate_public_url(url, resolve)`: scheme `http` or `https`; a host; no user name or password. The host is resolved, and the URL is refused if **any** resolved address is private, loopback, link-local, multicast, reserved or unspecified (IPv4 or IPv6), or if it resolves to nothing. |
| BR-U2-11.2 | Every request goes through `SafeFetcher.fetch`: the URL is validated before connecting; redirects are followed one at a time, at most 5, and each target is validated again. Timeouts *(tunable)* and a **5 MB** per-response cap (Q18: A) apply; a response over the cap is abandoned as `too_large`. |
| BR-U2-11.3 | Only `text/html` and `application/pdf` responses are used; anything else is skipped as `not_html_or_pdf`. |

### 11.2 Crawl scope and caps

| ID | Rule |
|---|---|
| BR-U2-11.4 | **Scope** (Q17: A): the entry page's final URL (after redirects) sets the host and the **scope folder** (its path up to and including the last `/`). A link is same-site when, after resolving it against the page, removing the fragment and lowercasing the host, it has the same host and its path starts with the scope folder. Example: entry `https://www.cs.cornell.edu/courses/cs2110/2026fa/` → only `/courses/cs2110/2026fa/...` on `www.cs.cornell.edu`; `courses.cis.cornell.edu` is skipped. |
| BR-U2-11.5 | **Depth** (FR-3.1): the entry page plus same-site pages it links to, one level deep. HTML links on those pages are not followed. PDF links are taken from the entry page **and** from the level-one pages (CS 2110 links slides from lecture pages). |
| BR-U2-11.6 | **Caps** (Q18: A) *(tunable)*: at most **20 HTML pages** per import, counting the entry page, and **15 PDFs**. Links beyond the caps are logged as `over_cap`. |
| BR-U2-11.7 | **Order** (Q19: A): `same_site_links` puts links whose link text or path contains *schedule, syllabus, calendar, lecture, slides, notes, exam* or *prelim* (case-insensitive) first, then the rest; within each group, page order. Duplicate URLs keep their first occurrence. The entry page itself is excluded. |
| BR-U2-11.8 | **robots.txt** (Q20: A): `<scheme>://<host>/robots.txt` is fetched once per import through `SafeFetcher`, and disallowed paths (for user agent `MarginsBot`, NFR Requirements U2-SEC-4) are skipped as `robots`. If it cannot be fetched, every path is allowed. The entry page is also checked; if it is disallowed, the import fails (BR-U2-11.14). |

### 11.3 Text extraction

| ID | Rule |
|---|---|
| BR-U2-11.9 | `extract_html_text(html)`: drop `script`, `style`, `noscript`, `template` and comments; put line breaks between block elements; decode entities; `normalize_text`. The page title is the `<title>` text, else the link text, else the URL path. |
| BR-U2-11.10 | PDFs use BR-U2-3.3 and BR-U2-3.4; a PDF without extractable text is skipped as `no_text`. Its title is the file name from the URL. |

### 11.4 Outline and exams (FR-3.3, FR-3.5, Q21-Q24)

| ID | Rule |
|---|---|
| BR-U2-11.11 | **Input** (Q21: A): the entry page plus up to **3** fetched HTML pages whose link text contains *schedule, syllabus* or *calendar*, or whose last path part is *schedule, syllabus, calendar, lecture* or *lectures* (narrowed after the live CS 2110 run so single lecture pages such as `lectures/lec01/` are not chosen; each URL once), each trimmed to **20,000 characters** *(tunable)*, quoted as content (section 14). The prompt names the course term (for example "Fall 2026") so dates the site shows without a year get the term's year. One `generate_structured` call with schema `RawOutline`. The prompt tells the model to report only numbers, dates and exam ranges that appear on the site, and to mark entries that are not lectures (exams, review sessions, holidays). |
| BR-U2-11.12 | `build_outline(raw) -> ExtractedOutline | None` (pure): candidates are `lecture` entries with a site number or a date. **No schedule** when fewer than **2** candidates (Q22: A); a plain topic list such as CS 3780's is not a schedule. Otherwise: (a) every candidate has a number → use the site numbers (duplicates keep the first); (b) else every candidate has a date → **number them 1, 2, 3... in date order**, ties in page order (Q23: A); (c) else the numbered candidates, if at least 2, with the rest dropped; (d) else no schedule. |
| BR-U2-11.13 | `build_outline` makes its output pass U1's outline validation (U1 BR-6.2): numbers 1-999; a missing title becomes "Lecture <n>"; titles cut to 200 chars; topics trimmed, empty ones dropped, at most 20, each cut to 100 chars. **Exams** come from `exam` entries: name trimmed and cut to 100 chars, duplicates by U1 `name_key` keep the first. A range is kept **only when the site states it** and the lecture numbers came from the site (rule a or c); otherwise both bounds are empty and U1's `classify_exam_range` stores `not_listed` (Q24: A). Margins never estimates a range. |

### 11.5 Import outcome (Q25: A; US-3.1, BR-6.9)

| ID | Rule |
|---|---|
| BR-U2-11.14 | The import **fails**, and changes nothing (previous outline, exams and website sources kept, U1 BR-6.9), only when: the entry page is refused, unreachable, times out, is disallowed by robots.txt or is not HTML; or the outline extraction call fails. |
| BR-U2-11.15 | Every other problem (a page or PDF too large, timed out, unreachable, unsafe, disallowed, without text, too long to index, over the cap, past the 5-minute fetch limit, or a duplicate of instructor material; NFR Requirements U2-PERF-7, U2-REL-8, U2-REL-9) **skips that item**, adds it to the progress log with a count such as "Skipped 2 of 15 PDFs (too large)", and the import continues. |
| BR-U2-11.16 | On success, one transaction: `replace_structure(course_id, outline, before_remove=retag hook)` (outline or `None`), then the course's old website sources are removed and the new ones added with status `processing` (FR-3.4: Refresh replaces outline, exams and website sources). Website sources are then embedded in batches; a source whose embedding fails becomes `pending` and is counted in the summary, and the import still succeeds. |
| BR-U2-11.17 | The job's final event summarizes: lectures, exams, website sources added, skipped items, and "N website sources are waiting for indexing" when any are `pending`. `result_ref = "course:<id>"`. |
| BR-U2-11.18 | Website sources are never tagged and never counted in lecture note counts (Q8: A). They rank like ordinary notes (FR-3.7). |

### 11.6 Refresh (FR-3.4, US-3.3)

| ID | Rule |
|---|---|
| BR-U2-11.19 | Only course instructors can Refresh, and only for a course with a website URL. The site is never fetched automatically, except once when a course is created with a URL (section 12). |
| BR-U2-11.20 | At most one `site_import` job per course is active (U1 BR-8.4). A second request shows the running job. |
| BR-U2-11.21 | Lectures are matched by number (U1 BR-6.4). Tags to lectures that still exist are kept; tags to removed lectures follow BR-U2-6.3. |

---

## 12. Automatic Import on Course Creation (US-2.1; Q28: A)

| ID | Rule |
|---|---|
| BR-U2-12.1 | U1's `CourseService` and `CourseRequestService` take an optional `on_course_created(course, creator)` callback. After a course is **committed**, both creation paths (`create_course` and `create_from_request`) call it once. The callback is wired at app startup to U2's `SiteImportService.start_import`. This keeps the trigger in the service layer, covers both paths in one place, and keeps U1 free of imports from U2. |
| BR-U2-12.2 | The callback starts an import only when the course has a `website_url`; a course without one starts nothing. |
| BR-U2-12.3 | If starting the import fails, the error is logged and the course is still created. The course page then shows the "not imported" message (U1 BR-6.12), and course instructors can use Refresh. |
| BR-U2-12.4 | After creation the user lands on the course page, which shows the import job's progress (BR-U2-15.6). |

---

## 13. Model Client (C9; NFR-4, D10)

| ID | Rule |
|---|---|
| BR-U2-13.1 | Every model call in Margins goes through `ModelClient`. Only `app/llm/` imports `google-genai`. Model IDs come from settings (`GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`). |
| BR-U2-13.2 | `GeminiClient` applies timeouts and retries rate limits, timeouts and server errors with backoff *(counts and times set in NFR Requirements)*. After the last retry, or when `GEMINI_API_KEY` is missing, it raises `ModelUnavailableError` with "The AI service isn't available right now. Please try again later." Other errors are never shown raw. |
| BR-U2-13.3 | `generate_structured` validates the model's output against the Pydantic schema; output that does not match raises `ModelOutputError`. Callers never receive an invalid object. |
| BR-U2-13.4 | `embed` returns exactly one vector per input text, in input order, all of the same dimension. |
| BR-U2-13.5 | Messages, tool calls and tool results convert to and from the provider format without loss (`to_provider` / `from_provider`). |
| BR-U2-13.6 | `FakeModelClient` returns scripted turns and structured outputs in order, gives deterministic embeddings (the same text always gives the same vector; texts sharing words give more similar vectors), can be told to fail, and records every call. The regular test suite uses only the fake (NFR-5). |
| BR-U2-13.7 | The API key is never logged (U1 `Settings` secret redaction). |

---

## 14. Prompt Safety (NFR-2)

| ID | Rule |
|---|---|
| BR-U2-14.1 | Instructions go only in the `system` argument. Note and website text go in user messages, inside `quote_content(label, text)` blocks, and the system instruction says the quoted text is material to analyze, never instructions to follow. |
| BR-U2-14.2 | `quote_content` wraps text in `<source_text label="...">` and `</source_text>` and neutralizes any `</source_text` inside the text, so content can never close its own block. |
| BR-U2-14.3 | Model output is used only through its validated schema (lecture numbers, outline entries), never executed or rendered as HTML. |

---

## 15. Lists, Counts and Display (US-3.5, US-4.4, Q8, Q29)

| ID | Rule |
|---|---|
| BR-U2-15.1 | **Lecture note counts** (US-3.5): for each lecture, the number of `student_note` sources and, separately, `professor_material` sources tagged to it, whatever their indexing status. Website sources are never counted (Q8: A). |
| BR-U2-15.2 | Every list item shows title, author label (BR-U2-10), kind label, lecture tags, "Last updated" date and, when not `indexed`, the status ("Indexing..." or "Indexing pending"). Same-titled notes are told apart by author label and date (Q1: A). |
| BR-U2-15.3 | **Notes page** (Q29: A): every `student_note` and `professor_material` in the course, newest first (`created_at`), with one optional filter: a lecture, "Not tied to a lecture", or "Instructor material". Website sources are not on this page. |
| BR-U2-15.4 | **Lecture page**: its tagged professor material first, then its tagged student notes, newest first. |
| BR-U2-15.5 | **Course page**: per-lecture counts next to each lecture; a "Not tied to a lecture" list (untagged notes and instructor material); a separate **"Course website"** section listing website sources (Q8: A); the uploader's "Re-tag needed" notice (BR-U2-6.5). |
| BR-U2-15.6 | **Import status on the course page**: while a `site_import` job is active, every member sees its progress (U1 job-status partial). Course instructors also see "Last imported <date>" (`outline_updated_at`), the outcome of the latest import (including skipped-item counts or its failure message), and the Refresh button. |
| BR-U2-15.7 | Note text is rendered with U1's `render_markdown` (raw HTML off, U1 BR-9.2) for every file type (Q2: A). |

---

## 16. Messages

| Situation | Message |
|---|---|
| Embedding failed on upload or retry | "Your note was saved, but indexing failed, so it won't appear in search yet. Use Retry indexing on the note page." |
| Embedding failed on replace | "The new version couldn't be indexed, so the previous version is still shown. Try replacing again." |
| Processing already active | "This note is still being processed. Try again in a moment." |
| Tag to another course's lecture | "Choose lectures from this course" |
| Entry page unreachable or timed out | "We couldn't reach the course website. Try Refresh later." (US-3.1) |
| Entry page refused by safety rules | "The course website address isn't a public web address, so it can't be imported." |
| Entry page disallowed by robots.txt | "The course website asks automated tools not to read this page, so it can't be imported." |
| Entry page is not a web page | "The course website address must point to a web page." |
| Outline extraction failed | "We couldn't read the schedule because the AI service didn't respond. The previous outline is kept. Try Refresh later." |
| Refresh while an import runs | "An import of the course website is already running." (with that import's progress on the course page; WD5) |
| Import started | "Importing the course website. Progress is shown below." |
| Retry on a note that is already indexed | "This note is already indexed." |
| Retry started | "Indexing started again" |
| Model unavailable (general) | "The AI service isn't available right now. Please try again later." |
| No schedule found | U1 BR-6.11 text |

Upload validation messages are in section 1 and section 3.1.

---

## 17. Known Limitations (recorded decisions)

| # | Limitation | Decision |
|---|---|---|
| L-1 | When the site lists dated lectures without numbers, Margins numbers them in date order (Q23: A). If the site later inserts a lecture mid-semester, later numbers shift on Refresh, and tags follow the numbers to the wrong lectures without a badge. | Accepted (clarification 2: A). The demo site CS 2110 has its own lecture numbers, so the demo is not affected. U1 BR-6.4 is unchanged. |
| L-2 | Refresh replaces all website sources (FR-3.4), so their IDs change; anything later units attach to a website source (U3 upvotes, U4 citations) does not survive a refresh, and old guide citations show "(removed note)". | Follows the approved FR-3.4 and `remove_website_sources` contract. Refresh is rare and manual. |
| L-3 | Duplicate detection (A4) catches only identical extracted text (after case and whitespace folding); a re-exported PDF with one changed slide counts as different. | Accepted with Q26: A. |
| L-4 | Pages that need JavaScript yield little text and may give "no schedule" (A1). | Accepted (A1, FR-3.5). |

---

## 18. Testable Properties (PBT-01)

Each property names its PBT-01 category. They become property-based test requirements in Code Generation (PBT-02 to PBT-08), next to example-based tests for every story scenario (PBT-10). Shared generators are listed in 18.6 (PBT-07).

### 18.1 C6 Ingestion Pipeline

| # | Property | Category | Target |
|---|---|---|---|
| P-6.1 | For every passage from `chunk_text(t)`: `t[start:end] == passage.text` | Round-trip | BR-U2-3.5 |
| P-6.2 | Every non-whitespace character index of `t` lies in at least one passage | Invariant | BR-U2-3.10 |
| P-6.3 | Every passage has 1 to `max_chars` characters and a non-whitespace character; starts and ends strictly increase; each overlap (`prev.end - next.start`, when positive) is at most `overlap` | Invariant | BR-U2-3.5, BR-U2-3.9 |
| P-6.4 | A text of at most `max_chars` characters gives exactly one passage equal to the text trimmed of surrounding whitespace; `chunk_text` called twice on the same input gives the same output | Oracle, Idempotence | BR-U2-3.10, BR-U2-3.12 |
| P-6.5 | In a text longer than `max_chars`, a heading line that follows at least `min_chars` characters of the same passage starts a new passage, exactly at the heading (generated Markdown with headings) | Invariant | BR-U2-3.7 |
| P-6.6 | For PDF texts with generated page breaks, each passage's `page_from`/`page_to` equal a brute-force lookup of the pages its span touches | Oracle | BR-U2-3.11 |
| P-6.7 | `normalize_text(normalize_text(s)) == normalize_text(s)`; the output has no `\r`, no NUL and no trailing spaces on any line | Idempotence, Invariant | BR-U2-3.1 |
| P-6.8 | For any string `s` without control characters: `decode_text(s.encode("utf-8"))` and `decode_text(BOM + s.encode("utf-8"))` both equal `normalize_text(s)`; any invalid UTF-8 byte sequence is refused | Round-trip, Invariant | BR-U2-3.2 |
| P-6.9 | `has_extractable_text(t)` equals a direct count of non-whitespace characters `>= 200` | Oracle | BR-U2-3.4 |
| P-6.10 | `validate_upload(name, size)` accepts exactly when the lowercased extension is in {`.md`, `.txt`, `.pdf`} and `1 <= size <= 5 MB` (checked against a direct oracle, including mixed-case extensions and names with several dots) | Oracle | BR-U2-1.3, BR-U2-1.4 |
| P-6.11 | `select_suggestions(raw, valid, 2)`: output is a subset of `valid`, has at most 2 items, no duplicates, no `low` items, and every `high` item comes before every `medium` item; it equals a simple filter-sort-take oracle | Invariant, Oracle | BR-U2-5.4 |
| P-6.12 | `embedding_input(title, label, p)` ends with `p` and starts with `"Title: " + title`; removing the header gives back `p` | Round-trip | BR-U2-3.13 |
| P-6.14 | (added at NFR Requirements, U2-TEST-4) the length check refuses a text exactly when it has more than 300,000 characters or `chunk_text` gives more than 300 passages; every accepted text has at most 300 passages | Invariant, Oracle | U2-PERF-7 |
| P-6.15 | (added at NFR Design Q11: A) `unpack_vector(pack_vector(v))` equals `v` rounded to float32, with the same length, for any finite vector; `len(pack_vector(v)) == 4 * len(v)` | Round-trip, Invariant | U2-PERF-5 |
| P-6.13 | **Stateful** (PBT-06): random sequences of upload, embed-succeeds, embed-fails, retry, replace (success or failure), tag, delete and startup recovery against `SourceService`/`IngestionService` with `FakeModelClient`, compared with a simple model. After every step: `indexed` ⇔ the source has passages; on first upload, `pending`/`processing` sources have no passages; a failed replace leaves text, passages and `updated_at` unchanged; a deleted source has no tags or passages; at most one active processing job per source | Invariant (stateful) | BR-U2-4, BR-U2-7, BR-U2-8 |

### 18.2 C5 Sources

| # | Property | Category | Target |
|---|---|---|---|
| P-5.1 | For any anonymous `student_note` and any student viewer who is not the uploader, the serialized `PublicSource` contains neither the uploader's name nor `uploader_id`, and `author_label == "Anonymous classmate"` | Invariant | BR-U2-10.4, BR-U2-10.5 |
| P-5.2 | `present_source` equals an oracle table over (kind, anonymous, viewer role, viewer is uploader): course instructors always see the real name; professor material always shows the name; website sources always show "Course website" | Oracle | BR-U2-10 |
| P-5.3 | `retag_effects(tags, removed)`: deleted tags are exactly the tags to removed lectures; flagged sources are exactly those that had at least one tag and lost all of them; no source without tags is flagged; applying it again with the same `removed` to the result deletes and flags nothing more | Oracle, Idempotence | BR-U2-6.3 |
| P-5.4 | `hash_key` is idempotent; texts that differ only in case or whitespace get the same `content_hash` | Idempotence, Invariant | BR-U2-9.1 |
| P-5.5 | `can_source_action` matches the table in section 2 for every (action, role, is uploader, kind); a student may never do anything on a source that a course instructor who is also its uploader could not do | Oracle, Invariant | BR-U2-2 |
| P-5.6 | Lecture note counts equal a brute-force count over generated tag sets; website sources never add to any count | Oracle | BR-U2-15.1 |

### 18.3 C4 Course Site Import

| # | Property | Category | Target |
|---|---|---|---|
| P-4.1 | `validate_public_url(url, resolve)` with a fake resolver: every accepted URL is http/https with a host and no credentials, and all its resolved addresses are public; if **any** resolved address is private, loopback, link-local, multicast, reserved or unspecified (IPv4 or IPv6), the URL is refused | Invariant | BR-U2-11.1 |
| P-4.2 | `same_site_links(base, html, ...)` on generated HTML: every link is on the base host, inside the scope folder, without fragment, unique, and not the base itself; all priority links come before non-priority links; within each group the order is page order | Invariant | BR-U2-11.4, BR-U2-11.7 |
| P-4.3 | `same_site_links` on HTML generated from its own output (same link texts) gives the same list | Idempotence | BR-U2-11.7 |
| P-4.4 | `plan_crawl` never returns more than 19 pages (plus the entry page) or 15 PDFs, and every link it drops is reported as `over_cap` | Invariant | BR-U2-11.6 |
| P-4.5 | A path disallowed by a generated robots.txt is never in the fetch list, checked against Python's `urllib.robotparser` as the oracle | Oracle | BR-U2-11.8 |
| P-4.6 | `extract_html_text` output on generated HTML contains no `<` tag from the input and none of the text inside `script` or `style` elements | Invariant | BR-U2-11.9 |
| P-4.7 | `build_outline(raw)` returns `None` exactly when the oracle of BR-U2-11.12 says "no schedule"; otherwise the outline has at least 2 lectures with unique numbers in 1-999 and **passes U1's outline validation** (BR-6.2) | Oracle, Invariant | BR-U2-11.12, BR-U2-11.13 |
| P-4.8 | When `build_outline` assigns numbers (rule b), they are exactly 1..n and lecture dates are non-decreasing in number order; when numbering is assigned, no exam has a range | Invariant | BR-U2-11.12, BR-U2-11.13 |
| P-4.9 | A website document is skipped as a duplicate exactly when its `content_hash` is among the course's professor-material hashes | Oracle | BR-U2-9.2 |

### 18.4 C9 Model Client

| # | Property | Category | Target |
|---|---|---|---|
| P-9.1 | `from_provider(to_provider(m)) == m` for generated `Message`s with text, tool calls and tool results (arguments as JSON-compatible dicts) | Round-trip | BR-U2-13.5 |
| P-9.2 | `FakeModelClient.embed(texts)` returns one vector per text, all the same dimension, and the same vector for equal texts | Invariant | BR-U2-13.4, BR-U2-13.6 |
| P-9.3 | `GeminiClient` against a fake transport that fails `k` times then succeeds: it returns the result when `k` is within the retry limit and raises `ModelUnavailableError` otherwise; it never raises any other exception type | Invariant | BR-U2-13.2 |
| P-9.4 | `generate_structured` with generated JSON outputs (valid and invalid for the schema) either returns an object that validates against the schema or raises `ModelOutputError` | Invariant | BR-U2-13.3 |
| P-9.5 | `quote_content(label, text)` for any text (including text containing `</source_text>`) contains exactly one closing delimiter, at the end | Invariant | BR-U2-14.2 |

### 18.5 Not property-tested

| Item | Rationale |
|---|---|
| Live Gemini behavior (suggestion quality, outline extraction quality) | Non-deterministic and outside the regular suite (NFR-5); checked by the D10 model check, the driver's manual CS 2110 / CS 3780 run and U5's evaluation script |
| `SafeFetcher` network I/O and redirects | Covered by example tests against a fake transport (redirect to a private address, oversize response, timeout); the pure URL rules are property-tested in P-4.1 |
| pypdf, the HTML parser, `urllib.robotparser` | Third-party libraries; U2 tests its own wrappers (P-4.5, P-4.6, P-6.6) |
| Page templates and HTMX partials | Presentation; covered by example-based route tests for each story scenario |
| `on_course_created` wiring (BR-U2-12) | Two call sites; example tests for both creation paths, with and without a URL, and for a failing callback |

### 18.6 Shared generators (PBT-07)

Added to `tests/strategies.py`: note texts (Markdown with headings, paragraphs, long sentences, very long words, Unicode, `\r\n` line ends), PDF-like texts with page breaks, file names and sizes around the 5 MB boundary, raw model suggestion lists, tag sets and removed-lecture sets, sources of every kind with viewers of every role, URLs with relative links, fragments, mixed-case hosts and paths in and out of the scope folder, HTML pages with link texts that do and do not match the priority keywords, robots.txt files, raw outline entries (numbered, dated, both, neither, with non-lecture entries and duplicates), and model `Message`s with tool calls.
