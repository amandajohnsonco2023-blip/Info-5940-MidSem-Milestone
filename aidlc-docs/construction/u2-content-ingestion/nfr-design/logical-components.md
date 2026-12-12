# U2 Content Ingestion: Logical Components

**Unit**: U2 Content Ingestion
**Driver**: Namra Shah
**Related**: [`nfr-design-patterns.md`](nfr-design-patterns.md); U1 [`logical-components.md`](../../u1-platform-and-access/nfr-design/logical-components.md)

U2 adds no infrastructure: no queue, cache, vector store or external service other than the Gemini API and the public course sites. Everything runs in the one FastAPI process on U1's job executor and SQLite database.

---

## 1. Components

| Component | Package / module | Kind | Depends on | Used by |
|---|---|---|---|---|
| `ModelClient` protocol, message types | `app/llm/types.py` | Interface | none | U2-U5 |
| `GeminiClient` | `app/llm/gemini.py` | Adapter (only importer of `google-genai`) | `GeminiTransport`, settings, `sleep`, clock | U2-U5 through `ModelClient` |
| `GoogleGenAITransport` / `GeminiTransport` | `app/llm/transport.py` | Thin adapter / seam | `google-genai` | `GeminiClient` |
| `UnavailableModelClient` | `app/llm/unavailable.py` | Null object (UR6) | none | App startup without a key |
| `FakeModelClient` | `app/llm/fake.py` | Test double (shipped) | none | Tests of U2-U5 |
| `messages.py`, `prompting.py` | `app/llm/` | Pure | none | `GeminiClient`, extractors |
| `SourceService` | `app/sources/service.py` | Service | SQLModel session, clock, `JobService`, `JobRunner`, `IngestionService` (to start jobs), U1 `CourseStructureService` | Routes; U3 (extends delete, reads); U4 (citations) |
| `presenter.py`, `rules.py` | `app/sources/` | Pure | none | `SourceService`, U3-U5 |
| `IngestionService` | `app/ingestion/service.py` | Service + job work | session factory, `ModelClient`, `JobService`, clock | `SourceService`, `SiteImportService`, routes (retry), app startup (recovery) |
| `parsing.py`, `chunking.py`, `suggest.py`, `vectors.py`, `limits.py` | `app/ingestion/` | Pure (`parsing` uses `pypdf`) | none | `IngestionService`, `SourceService`; `vectors.py` also U3 |
| `SiteImportService` | `app/ingestion/site/service.py` | Service + job work | session factory, `SafeFetcher`, `CourseStructureExtractor`, `SourceService`, `IngestionService`, U1 `CourseStructureService`, `JobService`, `JobRunner` | Routes (Refresh), course-created hook |
| `SafeFetcher` | `app/ingestion/site/fetch.py` | Adapter (only network code besides Gemini) | `httpx`, resolver, clock, `sleep`, robots parser | `SiteImportService` |
| `CourseStructureExtractor` | `app/ingestion/site/extract.py` | Model caller | `ModelClient`, `outline.py` | `SiteImportService` |
| `urls.py`, `html_text.py`, `outline.py`, `site/limits.py` | `app/ingestion/site/` | Pure (`html_text` uses `bs4`) | none | `SafeFetcher`, `SiteImportService` |
| U2 routes | `app/sources/routes.py`, `app/ingestion/site/routes.py` | Web | U1 auth dependencies, `get_model_client`, services | Browser |
| U2 templates | `app/templates/sources/`, `app/templates/ingestion/` | Views | U1 `base.html`, partials | Routes |

Dependency direction: `app/llm` ← `app/ingestion` ← `app/ingestion/site`; `app/sources` ← `app/ingestion`; all of them → U1. U1 never imports U2 (U2-MAINT-2).

---

## 2. Wiring into the App

| Concern | Design | Answer |
|---|---|---|
| Model client lifetime | `create_app` builds the client once: `GeminiClient(GoogleGenAITransport(api_key, timeouts), settings)` when `GEMINI_API_KEY` is set, otherwise `UnavailableModelClient()`; stored on `app.state.model_client`. Dependency `get_model_client(request)` returns it. *(U5 added a second client for chat's agent turns, `build_chat_model_client` (1 attempt, `CHAT_MODEL_TIMEOUT_SECONDS`), stored on `app.state.chat_model_client` and returned by `get_chat_model_client`, U5-REL-1.)* | Q8: A, Q9: A |
| Services in jobs | Job work functions are closures built in the route/service with the model client, settings and clock passed in; the worker gives them a fresh session (U1 `JobRunner`) | Q8: A, UR1 |
| Course-created hook | At startup U2 sets `app.state.on_course_created = start_import_after_create` (a function that builds a `SiteImportService` with its own session and starts the import). U1's course routes get it through a small dependency `get_on_course_created(request)` (returns `None` if unset) and pass it to `CourseService` and `CourseRequestService`. This is an edit to U1 route code, listed in U2's code generation plan | Q10: A, BR-U2-12 |
| Startup | Lifespan order: U1 creates tables and runs `JobService.recover_interrupted`; then U2 creates its tables (same metadata) and runs `IngestionService.recover_interrupted`; then the hook is registered | UR5 |
| Page extensions (r2, U1 consistency check) | U2 registers `course_page` and `lecture_page` functions on `app.state.page_extensions`; U1's course and lecture routes call every registered function for their page and merge the returned context; templates include U2 partials only when that context is present. U1 route modules never import U2 | Q10: A pattern |
| Test seams (r1) | `create_app(..., model_client=None, fetcher=None)`; tests pass `FakeModelClient` and a fake fetcher; production builds them from settings | Q8: A |
| Settings | U1's `Settings` gains `gemini_embedding_dim`, `gemini_timeout_seconds`, `gemini_embed_timeout_seconds` (tech-stack-decisions section 2); `.env.example` updated | NFR Req |
| Shutdown | Nothing extra: `httpx` clients are opened per import and closed in `finally`; the Gemini client has no open resources to close | |

---

## 3. Key Interactions

### 3.1 Upload of a note
1. Browser POSTs the form (HTMX shows "Uploading and reading your file...").
2. Route (`require_member`) → `SourceService.upload`: read ≤ 5 MB, validate, parse (UP1), save source `processing`, create job, commit, `JobRunner.start`.
3. Response: redirect to the processing view, which polls U1's job-status partial.
4. Worker: `IngestionService.process_source` with its own session: read source (short) → chunk → `embed` batches (no transaction, UR1; retries UR3) → write passages with the stale-job guard (UR2) → suggestion call → write `suggested_lecture_ids` (guarded).
5. The partial shows "Continue to lecture tags" when the job succeeds.

### 3.2 Site import (first import or Refresh)
1. Route (`require_course_instructor`) or the course-created hook → `SiteImportService.start_import` (wrapped in `run_with_rerun`, UR4) → job created, started.
2. Worker: robots.txt and the entry page through `SafeFetcher` (US1); plan the crawl; fetch pages and PDFs one at a time with pauses and the 5-minute limit (UR7). No transaction is open during fetching.
3. Extract text; drop duplicates of instructor material (short read of course hashes).
4. `CourseStructureExtractor.extract` → one structured call (schema retry once, UR3).
5. One write transaction: `replace_structure(outline, before_remove=retag hook)`, remove old website sources, insert new ones (`processing`, `processing_job_id` = import job). Commit.
6. Index each website source as in 3.1 step 4 (no suggestion), one at a time.
7. Final summary event; job succeeds with `course:<id>`.

### 3.3 Delete while processing
1. Uploader deletes the note; `SourceService.delete` removes rows in one transaction.
2. The running job reaches its write step; the stale-job guard finds no source; it discards its result and ends `succeeded` (UR2, UD3).

### 3.4 No API key
1. App starts with `UnavailableModelClient` (UR6).
2. Upload: parsing works; the job's first `embed` raises `ModelUnavailableError`; the source becomes `pending` and the job fails with the BR-U2-4.4 message; Retry indexing is offered.
3. Import: fetching runs; extraction raises; the import fails with the outline-extraction message; nothing is stored (BR-U2-11.14).

---

## 4. Test Doubles and Fixtures

| Double / fixture | Location | Purpose |
|---|---|---|
| `FakeModelClient` | `app/llm/fake.py` | Scripted outputs, deterministic embeddings, failure injection, call log |
| `FakeGeminiTransport` | `tests/llm/fakes.py` | Provider responses and exceptions for `GeminiClient` (UT2) |
| Fake resolver, fake `httpx` transport | `tests/ingestion/site/fakes.py` | Serve generated sites; rebinding and redirect tests (UT3, US1) |
| `make_pdf` | `tests/pdf_builder.py` | Minimal text PDFs (U2-TEST-2) |
| Model-client override | `tests/web/conftest.py` (extended) | Overrides `get_model_client` with a `FakeModelClient` per test (UT1) |
| Recording course-created hook | `tests/web/conftest.py` | Checks both creation paths (UT6) |
| Strategies | `tests/strategies.py` (extended) | Functional design 18.6 plus NFR additions |

---

## 5. Not Included (and why)

| Item | Why |
|---|---|
| Rate limiter | Decided against (NFR Req Q3: B) |
| Message queue, cache, vector database | Demo scale; SQLite and the 4-worker pool are enough |
| Circuit breaker | Retries with a cap and per-call failure handling are enough; the Resiliency Baseline is off |
| File storage | Only extracted text is kept (Functional Design Q2: A) |
| Parallel fetching or embedding | NFR Req Q14: A, NFR Design Q6: A |

---

## 6. Extension Compliance (this stage)

| Extension rule | Status | Notes |
|---|---|---|
| PBT-01 | Compliant | P-6.15 added for the new pure module `vectors.py`; every new pure module in section 1 has properties in `business-rules.md` section 18 |
| PBT-09 | Compliant | Hypothesis, unchanged |
| PBT-02 to PBT-08, PBT-10 | N/A at this stage | Apply in Code Generation; seams in section 4 make them testable |
| Security Baseline | Skipped (disabled) | NFR-2 essentials designed in `nfr-design-patterns.md` section 4 |
| Resiliency Baseline | Skipped (disabled) | NFR-4 essentials designed in section 1 |
