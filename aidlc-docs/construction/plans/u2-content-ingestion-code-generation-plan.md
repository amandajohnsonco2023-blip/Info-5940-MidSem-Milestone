# U2 Content Ingestion: Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation (unit U2)
**Unit**: U2 Content Ingestion (C5 Sources, C6 Ingestion Pipeline, C4 Course Site Import, C9 Model Client)
**Owner (driver)**: Namra Shah
**Project type**: Greenfield, one FastAPI application (modular monolith); U1 code is merged into `main` and U2 builds on it. Workspace root (driver's machine): `/Users/namra/Desktop/Cornell Classes/INFO 5940/Info-5940-MidSem-Milestone`
**Branch**: `unit/u2-content-ingestion` (merged to `main` through a reviewed pull request)
**Approval**: plan approved by the driver on 2026-12-08, including plan-level decisions (a)-(e), with the instruction to check the plan against U1's plans and to test the functionality thoroughly
**This plan is the single source of truth for U2 Code Generation.** Steps run in order; each step is checked off in this file as soon as it is done. Anything the plan does not say is not built. A design decision that comes up while coding stops the step: the design documents are updated and the decision is logged in `audit.md` before coding continues.

---

## 1. Unit Context

### 1.1 Inputs (all approved 2026-12-08)
- Functional design: `construction/u2-content-ingestion/functional-design/` (`domain-entities.md`, `business-rules.md` BR-U2-x and P-x, `business-logic-model.md`, `frontend-components.md`)
- NFR requirements: `construction/u2-content-ingestion/nfr-requirements/` (U2-x IDs, `tech-stack-decisions.md`)
- NFR design: `construction/u2-content-ingestion/nfr-design/` (patterns UR, UP, US, UT; `logical-components.md`)
- Application design: `component-methods.md` (C4, C5, C6, C9 and the U1 additions), `unit-of-work.md` (U2), `unit-of-work-dependency.md` (CP2)
- U1 code (`main`): interfaces listed in U1 `code-summary.md` section 9

### 1.2 Stories implemented (Must, then Should)

| Story | Priority | Implemented in steps | Done at |
|---|---|---|---|
| US-4.1 Upload a note | Must | 4-6, 9-12, 15-17 | CP2 |
| US-4.2 Tag a note to lectures | Must | 4-6, 9-12, 15-17 | CP2 |
| US-4.3 Choose how my name appears | Must | 5-6, 10, 12, 15-17 | CP2 |
| US-4.4 Browse and read class notes | Must | 5-6, 10, 12, 15-17 | CP3 (U3 adds badges and upvotes) |
| US-4.7 Upload professor material | Must | 5-6, 10, 12, 15-17 | CP2 |
| US-3.1 Import the course outline from the public website | Must | 7-8, 11-12, 15-17 | CP2 |
| US-3.4 Understand when no schedule was found | Must | 7-8, 11-12, 16-17 | CP2 |
| US-2.1 Create a course (U2 part: automatic import) | Must | 11, 14, 17 | CP2 |
| US-3.5 Browse the course outline (U2 part: counts, notes on lecture pages, "Not tied to a lecture") | Must | 10, 14, 16-17 | CP3 (U3 adds badges and upvotes) |
| US-4.5 Delete my note | Should | 10, 12, 15-17 | CP3/CP4 (U3, U4 extend delete) |
| US-4.6 Replace my note with a new version | Should | 10, 12, 15-17 | CP2 |
| US-3.2 See exams from the course website | Should | 7-8, 11-12 | CP2 |
| US-3.3 Refresh the course website import | Should | 10-12, 15-17 | CP2 |

Story checklist (checked when the story's code and tests are written):
- [x] US-4.1
- [x] US-4.2
- [x] US-4.3
- [x] US-4.4 (U2 part)
- [x] US-4.7
- [x] US-3.1
- [x] US-3.4
- [x] US-2.1 (U2 part)
- [x] US-3.5 (U2 part)
- [x] US-4.5 (U2 part)
- [x] US-4.6
- [x] US-3.2
- [x] US-3.3

### 1.3 Dependencies
- On U1 (merged): `create_app`/lifespan, `Settings`, `Clock`, `session_factory`, auth dependencies and `CourseContext`, domain exceptions, `UserFacingError`, `run_with_rerun`, `JobService`/`JobRunner`, `CourseStructureService` (`get_outline`, `get_lecture_page`, `replace_structure` with `before_remove`), `name_key`, `check_public_url_syntax`, `render`, `render_markdown`, `base.html`, `job_status.html`, `tests/conftest.py`, `tests/helpers.py`, `tests/strategies.py`, `tests/timing.py`.
- External: Gemini API (only in `scripts/check_model.py` and manual runs), public course sites (only in manual runs). New packages: `pypdf`, `beautifulsoup4`; `httpx` listed explicitly (`google-genai` already added).

### 1.4 Interfaces U2 provides to later units
`ModelClient`, message types, `GeminiClient`, `UnavailableModelClient`, `FakeModelClient`, `get_model_client`; `Source`, `SourceLectureTag`, `Passage` models and enums; `present_source`, `PublicSource`, `PublicSourceDetail`; `SourceService` (`list_sources`, `get_source`, `list_for_lecture`, `delete` extension point); `IngestionService.process_source`; `pack_vector`/`unpack_vector`; `quote_content`; test helpers `make_pdf` and the U2 strategies.

### 1.5 Database entities owned
`Source`, `SourceLectureTag`, `Passage` (`domain-entities.md`), with the indexes of NFR design UP2. New tables are created by `create_all` at startup; no U1 table changes, so existing `data/margins.db` files keep working.

### 1.6 Code layout

```text
app/
  llm/
    __init__.py
    types.py          ModelClient protocol, Message, ToolDeclaration, ToolCall, ToolResult,
                      ModelTurn, EmbedTask, ModelUnavailableError, ModelOutputError
    messages.py       to_provider / from_provider (pure)
    prompting.py      quote_content (pure)
    transport.py      GeminiTransport protocol, GoogleGenAITransport (only google-genai importer)
    gemini.py         GeminiClient, call_with_retries (UR3)
    unavailable.py    UnavailableModelClient (UR6)
    fake.py           FakeModelClient
    deps.py           get_model_client, build_model_client(settings)
  sources/
    __init__.py
    enums.py          SourceKind, IndexingStatus, FileType
    models.py         Source, SourceLectureTag
    views.py          PublicSource, PublicSourceDetail, LectureRef, SourceFilters, LectureNoteCounts
    forms.py          UploadForm
    rules.py          can_source_action, validate_upload, retag_effects, hash_key, content_hash (pure)
    presenter.py      present_source (pure)
    service.py        SourceService
    routes.py         upload, processing, tags, anonymity, replace, delete, retry, note page, Notes page
  ingestion/
    __init__.py
    limits.py         chunk, passage, PDF, batch and suggestion constants
    models.py         Passage
    parsing.py        normalize_text, decode_text, extract_pdf_text, has_extractable_text, parse_file (pure)
    chunking.py       chunk_text, embedding_input, passage page ranges (pure)
    suggest.py        LectureSuggestion schemas, select_suggestions, suggestion prompt (pure)
    vectors.py        pack_vector, unpack_vector (pure)
    service.py        IngestionService (process_source, suggest, retry_indexing, recover_interrupted)
    site/
      __init__.py
      limits.py       crawl, fetch and outline constants, USER_AGENT
      urls.py         validate_public_url, scope_folder, same_site_links, plan_crawl (pure)
      html_text.py    extract_html_text, page_title (pure)
      outline.py      RawOutline schemas, build_outline, outline prompt (pure)
      robots.py       robots rules wrapper over urllib.robotparser (pure given the text)
      fetch.py        SafeFetcher (resolve, validate, pin; redirects; streaming caps)
      extract.py      CourseStructureExtractor
      service.py      SiteImportService, start_import_after_create (hook)
      routes.py       POST /courses/{id}/import
  templates/sources/, templates/ingestion/   pages and partials (frontend-components.md)
scripts/check_model.py
tests/
  pdf_builder.py      make_pdf
  llm/fakes.py        FakeGeminiTransport
  ingestion/site/fakes.py   fake resolver and fake httpx transport, generated sites
  unit/               test_llm_*.py, test_ingestion_rules.py, test_source_rules.py, test_site_rules.py
  services/           test_sources.py, test_ingestion.py, test_site_import.py, test_safe_fetch.py,
                      test_gemini_client.py
  web/                test_sources_web.py, test_import_web.py
  integration/test_cp2.py
```

U1 files modified (edits to U1 code, reviewed by the U1 owner in the PR): `app/config.py`, `.env.example`, `app/db.py` (`init_db` imports U2 models), `app/factory.py` (model client, U2 routers, U2 startup recovery, hook registration), `app/courses/services.py` and `app/courses/requests.py` (`on_course_created`), `app/courses/routes.py` and `app/courses/request_routes.py` (hook dependency, course and lecture page context), `app/jobs/services.py` (`latest_for_course`), `app/templates/base.html` (Notes and Upload links), `app/templates/course.html`, `app/templates/lecture.html`, `tests/strategies.py`, `tests/web/conftest.py`, `tests/unit/test_pure_imports.py`, `pyproject.toml`, `uv.lock`, `README.md`.

**U1 consistency check (2026-12-08, before Step 1; driver's instruction at approval).** U1's design, plans and code were checked against this plan. Three refinements were needed so U1 stays correct and free of U2 imports; they are applied in Steps 14 and 17 and in the design documents named in `audit.md`:
- (r1) **Test seams and no network in tests.** U1's web tests create courses with `https://example.edu/...` URLs and U1's test settings include a fake Gemini key, so the automatic import would make real DNS lookups and fetches. `create_app` gains optional `model_client` and `fetcher` arguments (like `clock` and `executor`); `tests/web/conftest.py` passes a `FakeModelClient` and an offline fake fetcher by default; an autouse guard in `tests/conftest.py` makes any non-loopback socket connection or DNS lookup fail the test (U2-TEST-1).
- (r2) **Page extensions instead of U1 importing U2.** The course page and lecture page additions are provided by U2 functions registered on `app.state.page_extensions` (`"course_page"`, `"lecture_page"`); U1's two routes merge the context they return and the templates include U2 partials only when that context is present. U1 route modules import nothing from U2.
- (r3) **Composition root.** `app/factory.py` is the only U1 file that imports U2 (routers, model client builder, hook and page-extension registration, startup recovery). U2-MAINT-2's import-scan test allows exactly this file.

**Plan-level decisions [for review]:** (a) `Passage` lives in `app/ingestion/models.py` and `Source`/`SourceLectureTag` in `app/sources/models.py`, matching component ownership (C6, C5). (b) Tests keep U1's layer folders (`unit`, `services`, `web`, `integration`) with U2 file names; fakes live next to them. (c) `app/llm/fake.py` ships in the app package (not `tests/`) because U3-U5 tests import it. (d) Repository layer: none (services use the session, AD-8). Database migrations: none (`create_all`; new tables only). (e) `seed-demo` is not extended in U2 (no design asks for demo notes); the manual run uses real uploads of team-written CS 2110 notes.

---

## 2. Steps

### Step 1: Dependencies and settings (done)
- [x] `uv add pypdf beautifulsoup4 httpx` (lower bounds at the resolved versions, `tech-stack-decisions.md` 1); commit `uv.lock`.
- [x] `app/config.py`: add `gemini_embedding_dim` (768/1536/3072, default 3072), `gemini_timeout_seconds` (30, 5-120), `gemini_embed_timeout_seconds` (20, 5-120).
- [x] `.env.example`: the three new settings with comments; note that the key is shared privately within the team (clarification 2: A). *Changed 2026-12-08: each teammate uses their own free-tier key; the comment now says so.*
- Traces: tech-stack-decisions 1-2, U2-SEC-8.

### Step 2: Model client (C9) (done)
- [x] `app/llm/types.py`, `messages.py` (role `tool` → `user` with function-response parts; tool calls with JSON args), `prompting.py` (`quote_content`, BR-U2-14).
- [x] `transport.py` (`GeminiTransport`, `GoogleGenAITransport` with `HttpOptions(timeout)`), `gemini.py` (`GeminiClient.generate`, `generate_structured` with one schema retry, `embed` with task type, `output_dimensionality`, batch check and L2 normalization; `call_with_retries` with 3 attempts, 2 s/4 s backoff plus jitter, `Retry-After` up to 20 s, fatal 4xx; metadata-only INFO log line), `unavailable.py`, `fake.py`, `deps.py`.
- Traces: BR-U2-13, U2-REL-1 to U2-REL-5, U2-SEC-5, UR3, UR6, UT1, UT2.

### Step 3: Model client tests (done)
- [x] `tests/llm/fakes.py` (`FakeGeminiTransport`).
- [x] Properties **P-9.1** to **P-9.5** (`tests/unit/test_llm_rules.py`, `tests/services/test_gemini_client.py`).
- [x] Examples: role mapping sends tool results as `user`; 400/401/403 fail at once; `Retry-After` honored and capped; timeout counts as retryable; invalid then valid structured output; two invalid → `ModelOutputError`; embed dimension and count checks; `UnavailableModelClient` message; log capture shows no prompt text, note text or key (U2-SEC-5); `FakeModelClient` determinism.
- Traces: PBT-02, PBT-03, PBT-10.

### Step 4: Ingestion pure modules (C6) (done)
- [x] `app/ingestion/limits.py`, `parsing.py` (UTF-8 with BOM, NUL refusal, `%PDF-` check, encrypted check, 300-page cap, early stop at the passage budget, 200-character rule), `chunking.py` (blocks, packing with `min_chars`, sentence and hard splits, overlap, page ranges, 300-passage limit), `suggest.py` (schemas, `select_suggestions`, prompt builder), `vectors.py`.
- Traces: BR-U2-1, BR-U2-3, BR-U2-5.4, U2-PERF-7, U2-REL-8, UT5.

### Step 5: Sources pure modules and models (C5) (done)
- [x] `app/sources/enums.py`, `views.py`, `forms.py`, `rules.py` (`can_source_action` table, `validate_upload`, `retag_effects`, `hash_key`, `content_hash`), `presenter.py` (`present_source(source, uploader_name, viewer)`, BR-U2-10).
- [x] `app/sources/models.py` (`Source`, `SourceLectureTag`) and `app/ingestion/models.py` (`Passage`) with constraints and UP2 indexes; `app/db.py` `init_db` imports them.
- Traces: domain-entities 1-3, BR-U2-2, BR-U2-6.3, BR-U2-9, BR-U2-10, UP2.

### Step 6: Pure tests for C5 and C6 (done)
- [x] `tests/pdf_builder.py` (`make_pdf`, U2-TEST-2); U2 generators added to `tests/strategies.py` (functional design 18.6, NFR additions; PBT-07).
- [x] Properties **P-6.1** to **P-6.12**, **P-6.14**, **P-6.15**, **P-5.1** to **P-5.5** (`tests/unit/test_ingestion_rules.py`, `tests/unit/test_source_rules.py`), each named after its ID with its category in the docstring.
- [x] Examples for every upload message at its limit (BR-U2-1, BR-U2-3.2 to 3.4, U2-PERF-7, U2-REL-8), heading and page-break chunking cases, suggestion filtering cases, presenter cases per viewer.
- [x] `tests/unit/test_pure_imports.py` extended to the U2 pure modules (no `sqlmodel`, `fastapi`, `httpx`, `google`).

### Step 7: Site import pure modules (C4) (done)
- [x] `app/ingestion/site/limits.py`, `urls.py` (`validate_public_url` with ports 80/443, all-addresses rule; `scope_folder`; `same_site_links` with priority keywords; `plan_crawl` with caps and `over_cap`), `html_text.py` (bs4 with `html.parser`), `robots.py` (agent `MarginsBot`), `outline.py` (`RawOutline` schemas, `build_outline` rules a-d, limits, exam ranges only from site numbering, outline prompt with schedule-page selection).
- Traces: BR-U2-11.1 to 11.13, U2-SEC-3, U2-SEC-4.

### Step 8: Site import pure tests (done)
- [x] Properties **P-4.1** to **P-4.8** (`tests/unit/test_site_rules.py`); P-4.7 checks output against U1's outline validation.
- [x] Examples: CS 2110-style numbered table, CS 4820-style dated list (numbers assigned by date, no exam ranges), CS 3780-style topic list (no schedule), mixed entries, duplicates, out-of-scope and `courses.cis.cornell.edu` links, explicit `:8080` refused, IPv6 literals, robots disallow (synthetic HTML only; no Cornell pages committed).

### Step 9: Business logic summary (part 1) (done)
- [x] Start `aidlc-docs/construction/u2-content-ingestion/code/business-logic-summary.md`: modules, public functions, P-x to test map so far, locked versions of new packages.

### Step 10: Sources and ingestion services (done)
- [x] `app/ingestion/service.py`: `IngestionService` (`process_source` with UR1 read-close-call-write, UR2 stale-job guard, events "Reading file...", "Indexing N passages...", "Suggesting a lecture..."; failure → `pending` with BR-U2-4.4 message; suggestion only with a schedule; `retry_indexing`; `recover_interrupted`; replace swap path).
- [x] `app/sources/service.py`: `SourceService` (`upload`, `set_lecture_tags` with `run_with_rerun`, `set_anonymity`, `replace_file`, `delete` (single entry point, extension comment for U3/U4), `list_sources`, `get_source`, `list_for_lecture`, `list_untagged`, `list_website_sources`, `list_lecture_counts`, `count_retag_needed`, internal `_remove_rows`, website add/remove helpers, A4 dedupe on instructor upload/replace).
- Traces: BR-U2-1 to BR-U2-10, BR-U2-15, UR1, UR2, UR4, UR5.

### Step 11: Site import services (done)
- [x] `app/ingestion/site/fetch.py`: `SafeFetcher(resolver, transport, clock, sleep)` (US1 resolve-validate-pin with `Host` header and `sni_hostname`; manual redirects up to 5; connect 5 s / read 15 s / total 30 s; 5 MB streaming cap; content-type filter; User-Agent; 0.5 s pause; robots.txt once).
- [x] `app/ingestion/site/extract.py`: `CourseStructureExtractor` (entry page plus up to 3 schedule-like pages, 20,000 characters each, one structured call, `build_outline`).
- [x] `app/ingestion/site/service.py`: `SiteImportService` (`start_import` with `run_with_rerun` and `JobAlreadyActive` → active job; `import_site` per business logic model 7.2 with the 5-minute fetch limit, skipped items, A4 dedupe, one store transaction with `replace_structure` and the retag hook, sequential indexing of website sources, summary event); `start_import_after_create(course, creator)` hook.
- Traces: BR-U2-9, BR-U2-11, BR-U2-12, U2-REL-6, U2-REL-7, U2-REL-9, U2-SEC-2 to U2-SEC-4, UR7, US1.

### Step 12: Service tests (done)
- [x] `tests/ingestion/site/fakes.py` (fake resolver with per-call answers; fake transport serving generated sites and recording URL, `Host` and `sni_hostname`).
- [x] Properties **P-5.6**, **P-4.9**, **P-6.13** (stateful `RuleBasedStateMachine`, PBT-06, including "newer job started" and "deleted during processing").
- [x] Examples for every service scenario of the stories in 1.2 not covered by a property (PBT-10): upload of each type; embedding failure → pending and retry; suggestion failure → "No suggestion"; tags by non-uploader 403; anonymity change; replace success, validation failure and embedding failure (old version kept); delete cascades; recovery; A4 dedupe both directions; import success (CS 2110-like fake site), no schedule (CS 3780-like), entry page unreachable, extraction failure keeps old outline, skipped items with counts, 5-minute fetch limit with a fake clock, refresh retag effects and badge, one active import, hook with and without URL and a failing hook.
- [x] Safety tests (`tests/services/test_safe_fetch.py`): DNS rebinding (public then `127.0.0.1`), redirect to a private address, non-standard port, oversize response, each timeout, robots disallow, no real socket opened (U2-TEST-1).
- [x] Reliability: no write lock held during model calls (a second session can commit while a fake model call blocks) (UR1); timed upload tests: `.txt` under 1 s and a 300-page PDF under 5 s × `TIMING_MARGIN` (U2-PERF-2).

### Step 13: Business logic summary (part 2) (done)
- [x] Complete `business-logic-summary.md` with services, the full P-x to test map and any design decisions made in Steps 10-12.

### Step 14: U1 integration edits (done)
- [x] `app/courses/services.py`, `app/courses/requests.py`: optional `on_course_created` called once after commit, exceptions logged and swallowed (BR-U2-12).
- [x] `app/jobs/services.py`: `latest_for_course(course_id, kind)`.
- [x] `app/factory.py`: build the model client (`build_model_client`), include U2 routers, run `IngestionService.recover_interrupted` after U1's recovery, register `app.state.on_course_created`; set `google_genai` and `httpx` loggers to WARNING.
- [x] `app/courses/routes.py`, `request_routes.py`: `get_on_course_created` dependency passed to both services; course and lecture pages merge the context from `app.state.page_extensions` (r2). U2's `course_page` extension supplies import status, counts, "Not tied to a lecture" (or "Notes" without a schedule), "Course website" and the re-tag notice; its `lecture_page` extension supplies instructor material and notes.
- [x] `app/factory.py`: `create_app(settings, clock, executor, model_client=None, fetcher=None)` (r1); `tests/conftest.py` autouse network guard; `tests/web/conftest.py` passes `FakeModelClient` and an offline fetcher; import-scan test for U2-MAINT-2 allowing only `app/factory.py` (r3).
- [x] U1 tests still pass unchanged; new tests for `latest_for_course` and the hook calls (UT6).
- Traces: BR-U2-12, BR-U2-15, US-2.1, US-3.5, Q10 (NFR design).

### Step 15: U2 routes (done)
- [x] `app/sources/routes.py` and `app/ingestion/site/routes.py`: all routes in `frontend-components.md` section 8 with U1 auth dependencies, `get_model_client`, normal POST plus HTMX responses, 404 for other courses' sources, 403 for disallowed actions, tag route 404 without a schedule.
- Traces: frontend-components 3-8, BR-U2-2.

### Step 16: U2 templates (done)
- [x] `templates/sources/`: upload form (anonymous default for students, instructor note, `hx-indicator` "Uploading and reading your file..."), processing view, tag step, Notes page with filter, note page with owner actions and retry, replace form; partials `source_item.html`, `source_list.html`, `lecture_checkboxes.html`.
- [x] Course and lecture page sections; Notes and Upload links in the course navigation.
- [x] `data-testid` on every interactive element (`{component}-{element-role}`); labels and text badges; no `|safe`; note text only through `render_markdown`.
- Traces: frontend-components 1-7, U2-USE-1, U2-USE-2, US4.

### Step 17: Web tests (done)
- [x] Route tests for every acceptance scenario of the stories in 1.2 (PBT-10), using inline jobs and `FakeModelClient`.
- [x] Anonymity: every U2 page and partial rendered as another student contains no anonymous uploader's name (U2-SEC-7); the uploader sees "You (shown as Anonymous classmate)"; an instructor sees the real name.
- [x] Permissions: non-member 404; non-uploader 403 on tags, anonymity, replace, delete; student 403 on Refresh; retry allowed for course instructors.
- [x] HTMX: upload validation 422 partial; job polling partials; delete confirm; every GET leaves the database unchanged (U1-SEC-5); no `|safe` in U2 templates.
- [x] Timed page tests under 1 s × `TIMING_MARGIN` at demo scale (U2-PERF-2).

### Step 18: Web and frontend summary (done)
- [x] `aidlc-docs/construction/u2-content-ingestion/code/web-and-frontend-summary.md`: routes table, templates, `data-testid` list, HTMX behavior, design decisions made in Steps 14-17.

### Step 19: CP2 integration test (done)
- [x] `tests/integration/test_cp2.py`: an instructor creates a course with a site URL (fake site and `FakeModelClient`); the import runs automatically and builds the outline and website sources; a student uploads a note, accepts the suggestion, and the note appears on its lecture page with an updated count; an anonymous note shows "Anonymous classmate" to another student and the real name to the instructor; an instructor uploads professor material that removes a duplicate website PDF; Refresh with a changed fake site removes a lecture and the affected note shows "Re-tag needed" to its uploader (CP2, U2-TEST-6).

### Step 20: Scripts and documentation (done)
- [x] `scripts/check_model.py` (U2-MAINT-4): function-calling round trip with the tool result as role `user`, structured output with the suggestion schema, one embedding at `GEMINI_EMBEDDING_DIM`; prints pass/fail and timings; never prints the key; not collected by pytest.
- [x] `README.md`: Gemini key setup (shared privately, `.env` only; *changed 2026-12-08 to each teammate's own key*), `scripts/check_model.py`, uploading notes, importing a course site, Refresh, known limitations L-1 to L-4.

### Step 21: Deployment artifacts and local verification
- [x] CI workflow unchanged (no key, no network); confirm it still passes on the U2 branch after pushing (`gh run watch` / `gh pr checks`).
  - Result (2026-12-08): GitHub Actions run 48165087093 for commit 0c37d6c succeeded (checked through the GitHub API; `gh` is not installed on the driver's machine).
- [x] Local: `uv lock --check`, `uv run ruff check`, `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov` (gate 80%); start `uv run fastapi dev app/main.py` and load `/login`. Record results in the code summary.
- [x] Manual live run by the driver (outside pytest, NFR-5): `scripts/check_model.py`; create a course with the CS 2110 Fall 2026 site and time the import (U2-PERF-4: fetch ≤ 5 min, total ≤ 7 min); upload a team-written CS 2110 note and time indexing plus suggestion (U2-PERF-3: ≤ 15 s); create a course with the CS 3780 site and confirm "No lecture schedule was found". Results logged in `audit.md`.

### Step 22: Unit summary and progress (done)
- [x] `aidlc-docs/construction/u2-content-ingestion/code/code-summary.md`: files created and modified (U1 edits listed separately for U1-owner review), stories covered, P-x to test map, PBT compliance, how to run, open items for U3 (weights, delete extension, `unpack_vector`).
- [x] Check off the stories in section 1.2; update `aidlc-state.md`.

---

## 3. Property-to-Test Map

All **33 + 2 = 35** properties from functional design section 18 (including P-6.14 and P-6.15 added at NFR stages).

| Property | Test file | Step |
|---|---|---|
| P-9.1, P-9.5 | `tests/unit/test_llm_rules.py` | 3 |
| P-9.2, P-9.3, P-9.4 | `tests/services/test_gemini_client.py` | 3 |
| P-6.1 to P-6.12, P-6.14, P-6.15 | `tests/unit/test_ingestion_rules.py` | 6 |
| P-5.1 to P-5.5 | `tests/unit/test_source_rules.py` | 6 |
| P-4.1 to P-4.8 | `tests/unit/test_site_rules.py` | 8 |
| P-6.13 (stateful), P-5.6 | `tests/services/test_sources.py` | 12 |
| P-4.9 | `tests/services/test_site_import.py` | 12 |

## 4. Extension Compliance Plan (Property-Based Testing, full)

| Rule | How this plan meets it |
|---|---|
| PBT-01 | Properties identified in Functional Design (section 18) and NFR stages (P-6.14, P-6.15) |
| PBT-02 Round-trip | P-6.1, P-6.8, P-6.12, P-6.15, P-9.1 |
| PBT-03 Invariant | P-4.1 to P-4.4, P-4.6 to P-4.8, P-5.1, P-5.4, P-5.5, P-6.2, P-6.3, P-6.5, P-6.7, P-6.11, P-6.14, P-9.2 to P-9.5 |
| PBT-04 Idempotence | P-4.3, P-5.3, P-5.4, P-6.4, P-6.7 |
| PBT-05 Oracle | P-4.5, P-4.7, P-4.9, P-5.2, P-5.3, P-5.5, P-5.6, P-6.4, P-6.6, P-6.9 to P-6.11 |
| PBT-06 Stateful | P-6.13 (`RuleBasedStateMachine`) |
| PBT-07 Generators | U2 strategies in `tests/strategies.py`; `make_pdf` |
| PBT-08 Shrinking, reproducibility | U1 `dev`/`ci` profiles unchanged; CI uses `ci` |
| PBT-09 Framework | Hypothesis |
| PBT-10 Examples alongside | Example tests for every story scenario (Steps 3, 6, 8, 12, 17, 19) |
