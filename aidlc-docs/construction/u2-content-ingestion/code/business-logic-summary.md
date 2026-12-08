# U2 Content Ingestion: Business Logic Summary

**Stage**: CONSTRUCTION - Code Generation (U2), Steps 9 and 13
**Driver**: Namra Shah
**Plan**: `construction/plans/u2-content-ingestion-code-generation-plan.md`

This summary is written in two parts: part 1 (Step 9) covers the model client and the pure modules; part 2 (Step 13) adds the services and completes the property-to-test map.

---

## 1. Locked Versions of New Packages (`uv.lock`)

| Package | Version | Bound in `pyproject.toml` |
|---|---|---|
| `google-genai` | 3.8.0 | `>=3.8.0` |
| `pypdf` | 7.3.1 | `>=7.3.1` |
| `beautifulsoup4` (with `soupsieve` 4.1.4) | 4.15.0 | `>=4.15.0` |
| `httpx` (with `httpcore` 1.0.9) | 0.29.0 | `>=0.29.0` (already installed by FastAPI; now listed because U2 imports it) |

Python in the local virtual environment is 3.13 (the project requires 3.12 or later).

## 2. Modules (part 1: model client and pure modules)

| Module | Public functions and classes | Rules |
|---|---|---|
| `app/llm/types.py` | `ModelClient`, `Message`, `ToolDeclaration`, `ToolCall`, `ToolResult`, `ModelTurn`, `EmbedTask`, `ModelUnavailableError`, `ModelOutputError` (both are U1 `UserFacingError`s, so jobs show their message) | BR-U2-13 |
| `app/llm/messages.py` | `to_provider`, `from_provider`, `text_of`, `tool_calls_of` | BR-U2-13.5 |
| `app/llm/prompting.py` | `quote_content`, `CONTENT_RULE` | BR-U2-14 |
| `app/llm/transport.py` | `GeminiTransport`, `GoogleGenAITransport` (SDK retries set to 1 attempt) | UT2 |
| `app/llm/gemini.py` | `GeminiClient`, `call_with_retries`, `backoff_seconds`, `parse_structured`, `l2_normalize` | U2-REL-1 to 4, U2-SEC-5 |
| `app/llm/unavailable.py`, `fake.py`, `deps.py` | `UnavailableModelClient`, `FakeModelClient`, `fake_vector`, `build_model_client`, `get_model_client` | UR6, UT1 |
| `app/ingestion/limits.py` | all ingestion limits | U2-MAINT-3 |
| `app/ingestion/parsing.py` | `normalize_text`, `decode_text`, `extract_pdf_text`, `has_extractable_text`, `parse_file`, `too_long`, `check_length`, `ParseError`, `ParsedFile` | BR-U2-1.5, BR-U2-3.1 to 3.4, U2-PERF-7, U2-REL-8 |
| `app/ingestion/chunking.py` | `chunk_text`, `page_range`, `embedding_header`, `embedding_input`, `Chunk` | BR-U2-3.5 to 3.13 |
| `app/ingestion/suggest.py` | `LectureSuggestion`, `LectureSuggestionResult`, `SuggestionConfidence`, `suggestion_messages`, `select_suggestions` | BR-U2-5 |
| `app/ingestion/vectors.py` | `pack_vector`, `unpack_vector` (shared with U3) | UT5 |
| `app/sources/enums.py`, `views.py`, `forms.py` | `SourceKind`, `IndexingStatus`, `FileType`, `SourceAction`; `PublicSource`, `PublicSourceDetail`, `LectureRef`, `SourceFilters`, `LectureNoteCounts`, `CoursePageSources`; `UploadForm` | domain-entities 1, 3.1 |
| `app/sources/rules.py` | `validate_upload`, `can_source_action`, `retag_effects`, `hash_key`, `content_hash` | BR-U2-1.3, 1.4, BR-U2-2, 6.3, 9.1 |
| `app/sources/presenter.py` | `present_source`, `present_detail`, `author_label` | BR-U2-10 |
| `app/sources/models.py`, `app/ingestion/models.py` | `Source`, `SourceLectureTag`, `Passage` with the UP2 indexes | domain-entities 2 |
| `app/ingestion/site/limits.py` | all crawl and fetch limits, `USER_AGENT` | U2-MAINT-3 |
| `app/ingestion/site/urls.py` | `validate_public_url`, `normalize_url`, `scope_folder`, `in_scope`, `same_site_links`, `plan_crawl`, `UnsafeUrl` | BR-U2-11.1 to 11.7, U2-SEC-3 |
| `app/ingestion/site/robots.py` | `RobotsRules` | BR-U2-11.8 |
| `app/ingestion/site/html_text.py` | `extract_html_text`, `page_title`, `extract_links` | BR-U2-11.9 |
| `app/ingestion/site/outline.py` | `RawOutline`, `RawOutlineEntry`, `build_outline`, `choose_outline_pages`, `outline_messages`, `OutlinePage` | BR-U2-11.11 to 11.13 |

## 3. Design Decisions Made While Coding (Steps 1-8)

| # | Decision | Why | Recorded |
|---|---|---|---|
| CD1 | Texts of at most 1,000 characters stay one passage even with headings; passages started at a heading have no overlap; size breaks keep the 150-character overlap | Two approved rules conflicted (BR-U2-3.10/P-6.4 vs P-6.5; BR-U2-3.9 vs P-6.5) | `business-rules.md` BR-U2-3.9, 3.10, P-6.5; `audit.md` |
| CD2 | Long paragraphs are cut into pieces of at most 850 characters (1,000 minus the overlap) before packing | Otherwise a paragraph cut at nearly 1,000 characters leaves no room for the overlap BR-U2-3.9 asks for; found by a test | this summary |
| CD3 | The length limit is exact: refused when over 300,000 characters or over 300 passages (`too_long`) | U2-PERF-7 said "about 250,000 characters"; P-6.14 needed an exact rule | `business-rules.md` P-6.14; `audit.md` |
| CD4 | A PDF encrypted with an empty user password (common for "protected" handouts) is opened; any other encrypted PDF gets "couldn't be read" | Such PDFs are readable without a password, so they are not "password-protected" in the user's sense | this summary |
| CD5 | `ParsedFile.pages` is a list of `(page number, start offset)` for non-empty pages; empty pages are skipped in the text but keep their numbers | Keeps `Source.text` a fixed point of `normalize_text` and page numbers correct | this summary |
| CD6 | `same_site_links(page_url, links, scope_url)` takes `(href, text)` pairs from `extract_links` instead of raw HTML and a cap; `plan_crawl` applies the caps | Keeps `urls.py` free of the HTML parser (pure-import check) and caps in one place | this summary |
| CD7 | `validate_public_url` reuses U1's `check_public_url_syntax` and `_ip_is_public` (pure U1 functions) and adds the port rule and post-DNS check | One definition of "public address" for course creation and fetching | this summary |
| CD8 | `present_source(source, uploader_name, viewer, lectures)` takes any viewer with `.user.id` and `.role` (a Protocol), not U1's `CourseContext` class | Keeps the presenter free of database imports; `CourseContext` still fits | this summary |
| CD9 | `UploadForm` has `name_display` = `anonymous` (default) or `named` | A radio group with the anonymous default (FD Q3: B) | this summary |
| CD10 | An empty `GEMINI_API_KEY=` line in `.env` means "no key" | The `.env` created for the driver has blank values; without this, startup would build a Gemini client with an empty key | `app/config.py` |
| CD11 | `outline.py` keeps its own `_name_key`, tested to equal U1's `name_key` | U1's `name_key` lives in a module that imports the database layer | test `test_local_name_key_matches_u1` |
| CD13 | `Source.page_starts` (JSON) stores PDF page offsets | A retry re-chunks the stored text and needs the page numbers again; they can't be recovered from the text alone when empty pages were skipped | `domain-entities.md` 2.1 |
| CD14 | `sources` and `passages` use SQLite `AUTOINCREMENT`, so IDs are never reused after a delete or re-index | A test found SQLite reusing the largest freed row ID; a U4 citation to a deleted note or replaced passage would then point at different text | `app/sources/models.py`, `app/ingestion/models.py` |
| CD15 | Services re-read jobs and sources with `populate_existing`, so a long-lived session never acts on a stale cached status | A test found `is_active_job` seeing its own cached "queued" job after the job had finished in its own session | `app/ingestion/service.py`, `app/sources/service.py` |
| CD16 | A job whose stale-job guard drops its result ends `succeeded` with no `result_ref` (UD3) and logs one INFO line | NFR design UD3 | `app/ingestion/service.py` |
| CD17 | `ToolCall` carries the provider's opaque `signature`, sent back unchanged; Margins' own made-up call IDs use the prefix `margins-local-` | The live check (Step 21) failed with 400 "Function call is missing a thought_signature"; Gemini 3 requires it on replayed function calls, and its call IDs start with `call_` (the old synthetic prefix). U4's agent loop depends on this | `app/llm/types.py`, `app/llm/messages.py`; tests `test_gemini_call_ids_and_thought_signatures_are_sent_back`, P-9.1 generators |
| CD18 | Outline input pages: schedule-like means link text with schedule/syllabus/calendar or a last path part of schedule/syllabus/calendar/lecture/lectures; pages are de-duplicated by URL; the prompt names the course term | Live CS 2110 run: every `lectures/lecNN/` page matched "lecture", the syllabus page was sent twice (two links redirect to it), and dates without a year came back as 2025 | `business-rules.md` BR-U2-11.11; `app/ingestion/site/outline.py`, `extract.py`, `service.py` |
| CD19 | A failed outline extraction logs a WARNING with the error type; `httpx2` and `pypdf` loggers are quieted | Diagnosing the live failure needed the cause; `pypdf` warns on every slightly malformed slide PDF | `app/ingestion/site/service.py`, `app/sources/wiring.py` |
| CD20 | U1's `RedactingFilter` now rewrites a log record only when it contains a secret (U1 edit, for U1-owner review) | Pre-existing U1 bug found when starting the real server: clearing `record.args` on every record broke every uvicorn access-log line ("Logging error ... expected 5, got 0") | `app/logging_setup.py`; regression test in `tests/web/test_platform_web.py` |
| CD12 | Exam dates and lecture dates in the model schema are strings parsed by Margins (`YYYY-MM-DD`; anything else becomes "no date") | Avoids depending on Gemini's support for JSON Schema date formats | this summary |

## 4. Services (part 2, Step 13)

| Module | Public methods | Patterns and rules |
|---|---|---|
| `app/ingestion/service.py` | `IngestionService.process_source`, `index_website_source`, `start_job`, `retry_indexing`, `recover_interrupted`; `Replacement`, `is_active_job`, `batches` | UR1 read-close-call-write (`_snapshot` rolls back before any model call), UR2 stale-job guard (`_current`), UR3 batches of 50, UR5; BR-U2-4, 5, 7 |
| `app/sources/service.py` | `SourceService.upload`, `set_lecture_tags` (with `run_with_rerun`), `set_anonymity`, `replace_file`, `delete`, `get_source`, `get_owned`, `list_sources`, `list_for_lecture`, `list_untagged`, `list_website_sources`, `list_lecture_counts`, `count_retag_needed`, `course_page_sources`, `present_many`, `remove_website_sources`, `professor_hashes`, `retag_hook`; `remove_source_rows` (single delete step and U3/U4 extension point), `remove_duplicate_website_sources` (A4), `UploadedFile` | BR-U2-1, 2, 6, 7, 8, 9, 10, 15; UP3 (three queries per list) |
| `app/ingestion/site/fetch.py` | `SafeFetcher.fetch`, `fetch_robots`, `system_resolver`; `FetchError`, `FetchedDocument` | US1 resolve-validate-pin with `Host` and `sni_hostname`; manual redirects (5); 5/15/30 s timeouts; 5 MB streamed cap; 0.5 s pause; UR7 |
| `app/ingestion/site/extract.py` | `CourseStructureExtractor.extract` | BR-U2-11.11 to 11.13 |
| `app/ingestion/site/service.py` | `SiteImportService.start_import`, `import_site`; `start_import_after_create` (course-created hook); `skipped_summary`, `ImportResult`, `SkippedItem` | business logic model 7, 8; BR-U2-11.14 to 11.21, BR-U2-12; one store transaction (website sources added before `replace_structure`, which commits them with the outline) |

## 5. Property-to-Test Map (complete)

| Property | Test |
|---|---|
| P-9.1, P-9.5 | `tests/unit/test_llm_rules.py` |
| P-9.2, P-9.3, P-9.4 | `tests/services/test_gemini_client.py` |
| P-6.1 to P-6.12, P-6.14, P-6.15 | `tests/unit/test_ingestion_rules.py` |
| P-5.1 to P-5.5 | `tests/unit/test_source_rules.py` |
| P-4.1 to P-4.8 | `tests/unit/test_site_rules.py` |
| P-6.13 (stateful `RuleBasedStateMachine`), P-5.6 | `tests/services/test_sources.py` |
| P-4.9 | `tests/services/test_site_import.py` |

All 35 properties are implemented; every property test is named after its ID and states its category in the docstring.

## 6. Example, Safety and Reliability Tests (Steps 3-12)

| File | Covers |
|---|---|
| `tests/services/test_sources.py` | every service scenario of US-4.1 to US-4.7 (upload kinds and messages, pending and retry, suggestions, tags, name display, replace success and both failures, delete, A4 both directions, lists, filters, counts, detail views); US-3.3 retag hook; UR1 (another session commits while the model runs, under 1 s); UR2 (deleted during indexing, newer job wins); parse timing (U2-PERF-2) |
| `tests/services/test_safe_fetch.py` | pinned IP with real `Host`/SNI, DNS rebinding, any private address, unsafe redirects (private, metadata IP, port 8443, ftp), redirect limit, size cap, timeouts, 4xx/5xx, content types, total time limit, pause and User-Agent, charsets, robots.txt, the network guard |
| `tests/services/test_site_import.py` | CS 2110-like import (outline, exams with stated range and `not_listed`, 10 website sources, other host never fetched), quoted model input, CS 3780-like no schedule, four entry-page failures and extraction failure keep the previous outline, skipped items with counts, robots-blocked PDFs, page cap (19 + entry) and the 5-minute limit, pending website indexing, A4 on import, Refresh keeps lecture IDs and tags and flags lost tags, permissions and one active import, the course-created hook, store rollback |

Test run after Step 12 (2026-12-08): `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest -q`: **513 passed** (284 U1 + 229 U2); `ruff check` clean.
