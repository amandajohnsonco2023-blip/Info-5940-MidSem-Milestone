# U5 Chat, Coverage and Evaluation: Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation (unit U5). Part 1 plan approved 2026-12-10 by Anushka Vijay; Part 2 in progress
**Owner (driver)**: Anushka Vijay
**Branch**: `unit/u5-chat-coverage-and-evaluation`, from `unit/u4-agent-core-and-study-guides` at `c4324e0` (U1 + U2 + U3 + U4). Rebase onto `main` once the U3 (#12) and U4 pull requests are merged (CP3, CP4).
**This plan is the single source of truth for U5 Code Generation.** Steps are done in order; each checkbox is ticked in the same interaction its work is done. Stories are built Must first, then Should, then Could; the Could part (endorsement candidates) is its own sub-step so it can be dropped if time runs short.

---

## 1. Unit Context

### 1.1 Inputs (approved 2026-12-09 and 2026-12-10)
- Functional Design: `construction/u5-chat-coverage-and-evaluation/functional-design/` (`domain-entities.md`, `business-rules.md` BR-U5-1 to 16 and P-U5-1 to 12, `business-logic-model.md`, `frontend-components.md`); plan answers Q1-Q23 (Q20 revised to B) and clarifications CQ1-CQ3.
- NFR Requirements: `nfr-requirements/` (U5-PERF, U5-REL, U5-SEC, U5-MAINT, U5-TEST, U5-EVAL, U5-USE) and `tech-stack-decisions.md` (no new dependency; two new settings).
- NFR Design: `nfr-design/` (patterns CR1-CR2, AR1-AR3, CC1-CC3, PF1-PF5, SC1-SC5; `logical-components.md`).
- U2, U3 and U4 `code-summary.md` (interfaces provided to U5).

### 1.2 Stories implemented

| Priority | Story |
|---|---|
| Must | [ ] US-10.1 Ask a question and get a cited answer (key journey) |
| Must | [ ] US-10.2 Be told plainly when the notes don't cover my question (key journey) |
| Must | [ ] US-9.1 See coverage per lecture |
| Should | [ ] US-10.3 Keep my chat history private |
| Should | [ ] US-9.2 Analyze the course for conflicts |
| Could | [ ] US-9.3 Find notes worth endorsing |
| Contribution | [ ] US-8.2 Resolve a conflict (entry point from Coverage to U3's page) |
| Checkpoint | [ ] CP5 key journey; NFR-5 evaluation harness |

### 1.3 Dependencies used (no new interfaces needed from other units beyond section 1.5)
- U1: `require_member`, `require_course_instructor`, `CourseContext`, `CourseStructureService.get_outline`, `JobService`, `JobRunner`, `run_with_rerun`, `render_markdown`, shared test fixtures, `TIMING_MARGIN`.
- U2: `ModelClient` protocol, `GeminiClient`, `FakeModelClient.queue_turn`, `UnavailableModelClient`, `present_source`, `SourceService.list_lecture_counts`, `quote_content`, upload and indexing services.
- U3: `RetrievalService` (via U4 tools), `ConflictService.compare` (via `compare_passages`), `TrustService.set_endorsement`, `trust_summaries`, `trust/partials/trust_badges.html`, Disagreements page `?lecture=&status=`.
- U4: `AgentRunner`, `CHAT_PROFILE`, `ANALYZE_COURSE_PROFILE`, `ToolContext`, `acting_context`, `RunState.retrieved_sources()`, `CitationValidator`, `default_registry()`, `compute_coverage`, `find_coverage_gaps`, `GuideService.generate`, guide citation template classes.

### 1.4 Tables owned
`ChatThread` (`chat_threads`), `ChatMessage` (`chat_messages`), with the indexes in NFR Design PF3.

### 1.5 Edits in other units' files (listed in `code-summary.md` for each owner's review)
| Owner | Files | Step |
|---|---|---|
| U1 Amanda Johnson | `app/jobs/services.py`, `app/jobs/runner.py`, `app/factory.py`, `app/db.py`, `app/templates/base.html` | 5, 15 |
| U2 Namra Shah | `app/llm/gemini.py`, `app/llm/deps.py` | 3 |
| U4 Ram Vaidya | `app/agent/profiles.py`, `runner.py`, `prompts.py`, `limits.py` | 4 |
| Project | `app/config.py`, `.env.example`, `.gitignore`, `README.md` | 2, 24 |

---

## 2. Steps

### Step 1: Design-document corrections found while planning (documents only, before any code)
- [x] `nfr-design/logical-components.md`:
  - **Evaluation code location:** the pure modules and the runner move from `scripts/evaluation/` to **`app/evaluation/`** (`manifest.py`, `generation.py`, `matching.py`, `runner.py`), because coverage is measured on `app/` only (`pyproject.toml`) and tests import from `app`. `scripts/generate_planted_set.py` and `scripts/evaluate.py` stay as thin command-line wrappers, like U2's `scripts/check_model.py`.
  - **Tests layout:** follow the existing folders (`tests/unit/` for pure modules and properties, `tests/services/`, `tests/web/`, `tests/integration/`) instead of `tests/chat/` and `tests/coverage/`.
  - **Navigation links:** the course navigation is in U1's `app/templates/base.html`, not `course.html`.
  - **Wiring:** `app/chat/wiring.py` and `app/coverage/wiring.py` each have `install(app)`, called from `app/factory.py` after U4's install (same pattern as U3 and U4).
- [x] `functional-design/business-logic-model.md` sections 1 and 7, `frontend-components.md` sections 1-2, `domain-entities.md` 3.5: the same path corrections.
- [x] Log the corrections in `audit.md`.

### Step 2: Settings and project files
- [x] `app/config.py` (edit): `chat_time_budget_seconds: int = Field(default=15, ge=5, le=60)`, `chat_model_timeout_seconds: int = Field(default=30, ge=5, le=120)`.
- [x] `.env.example` (edit): both settings with comments.
- [x] `.gitignore` (edit): `reports/` (U5-EVAL-2).
- [x] Settings tests (edit `tests/web/test_settings_env.py` or add to an existing settings test): defaults, ranges, values read from a copied `.env.example`.

### Step 3: U2 edits - chat model client (U5-REL-1)
- [x] `app/llm/gemini.py` (edit): `GeminiClient.__init__(..., attempts: int = MAX_ATTEMPTS)`, passed to `call_with_retries`. Default behavior unchanged.
- [x] `app/llm/deps.py` (edit): `build_chat_model_client(settings)` (`GeminiClient` with `chat_model_timeout_seconds` and `attempts=1`, or `UnavailableModelClient` without a key) and `get_chat_model_client(request)`.
- [x] `app/chat/model_pair.py` (new, U5): `ChatModelPair(chat, normal)` implementing `ModelClient`: `generate` and `generate_structured` go to `chat`, `embed` goes to `normal` (logical-components section 2).
- [x] Tests: `tests/services/test_gemini_client.py` (edit): `attempts=1` makes one call and raises `ModelUnavailableError` on a retryable error; default still 3. `tests/unit/test_llm_rules.py` or a new `tests/unit/test_chat_model_pair.py`: each method reaches the right client.

### Step 4: U4 edits - profiles, runner, prompts, caps
- [x] `app/agent/profiles.py` (edit): `AgentProfile.final_turn_instruction: str = FINAL_TURN_INSTRUCTION` (today's guide wording); `chat_profile(time_budget_seconds)` returns the chat profile with `CHAT_FINAL_TURN_INSTRUCTION` and the time budget; `CHAT_PROFILE` kept for U4's existing tests (no budget).
- [x] `app/agent/runner.py` (edit): the final turn uses `profile.final_turn_instruction`.
- [x] `app/agent/prompts.py` (edit): `CHAT_SYSTEM_PROMPT` (BR-U5-2.1 to 2.7), `CHAT_FINAL_TURN_INSTRUCTION` (BR-U5-5.3), `ANALYZE_SYSTEM_PROMPT` (BR-U5-10.7, at most 5 topics).
- [x] `app/agent/limits.py` (edit): `ANALYZE_CAPS = Caps(max_steps=8, max_tool_calls=12)` (U5-PERF-5).
- [x] Tests: U4's existing tests pass unchanged; new runner test that the chat final turn sends the chat instruction and the guide final turn still sends the guide wording; profile test for `ANALYZE_CAPS` and the chat budget; prompt tests (chat prompt names the "Not covered by the course materials:" prefix and the precedence order; analysis prompt names the 5-topic limit).

### Step 5: U1 edit - job retry list
- [x] `app/jobs/services.py` (edit): `fail(job_id, user_message, result_ref: str | None = None)`; existing callers unchanged.
- [x] `app/jobs/runner.py` (edit, added during generation): `JobRunner` passes a `result_ref` attribute of a `UserFacingError` to `fail`, because job work fails by raising, not by calling `fail` itself.
- [x] Test in `tests/services/test_jobs.py` (edit): `result_ref` saved on failure; default `None`.

### Step 6: Pure modules (Must, Should, Could)
- [x] `app/chat/outcome.py` (BR-U5-3.2 to 3.5): `decide_answer(cited) -> ChatAnswer`, `number_citations`, `NOT_COVERED`, `NOT_COVERED_PREFIX`.
- [x] `app/chat/history.py` (BR-U5-4): `history_for_model`, `strip_citation_numbers`, `format_history`.
- [x] `app/chat/titles.py` (BR-U5-1.5, BR-U5-6.1): `check_question`, `thread_title`.
- [x] `app/coverage/rows.py` (BR-U5-8.3 to 8.5, BR-U5-9.1 to 9.2): `build_rows`, `pick_candidates` (Could).
- [x] `app/coverage/analysis_plan.py` (BR-U5-10.4, BR-U5-12.3, 12.4): `encode_retry`, `decode_retry`, `should_skip`, `summarize`.
- [x] `app/evaluation/manifest.py` (BR-U5-14.2, 14.6): `PlantedManifest` and friends (Pydantic), `load_manifest(path)` with `tomllib`.
- [x] `app/evaluation/generation.py` (BR-U5-14.3, 14.4): `note_prompt(course, spec)`, `missing_facts(text, spec)`.
- [x] `app/evaluation/matching.py` (BR-U5-15.2 to 15.6): `match_gaps`, `match_conflict`, `match_contradiction`, `citation_validity`, `match_probe`.

### Step 7: Pure tests and generators
- [x] `tests/strategies.py` (edit): generators listed in `tech-stack-decisions.md` section 3.
- [x] Property tests, each named after its property with the category in the docstring:
  - `tests/unit/test_chat_rules.py`: P-U5-1 to P-U5-5.
  - `tests/unit/test_coverage_rows.py`: P-U5-6, P-U5-7 (oracle: `find_coverage_gaps`; sorting the eligible set).
  - `tests/unit/test_analysis_plan.py`: P-U5-8, P-U5-9.
  - `tests/unit/test_evaluation_rules.py`: P-U5-10 to P-U5-12.
- [x] Example tests: "not covered" line only → `not_covered`; two "not covered" lines → last kept; forged `[P999]` removed; title exactly 60 characters; title with no spaces; a 1,001-character question; a manifest conflict naming one source twice; `must_contain` with different case and spacing.
- [x] `tests/unit/test_pure_imports.py` (edit): U5 pure modules import no `sqlmodel`, `fastapi`, `httpx`, `google`.

### Step 8: Business logic summary (part 1)
- [x] Start `aidlc-docs/construction/u5-chat-coverage-and-evaluation/code/business-logic-summary.md`: modules, public functions, property-to-test map.

### Step 9: Chat models and database
- [x] `app/chat/models.py` (`domain-entities.md` 1.1-1.2, PF3; `sqlite_autoincrement`; JSON column for `cited_source_ids`).
- [x] `app/db.py` (edit, U1): register `app.chat.models`.

### Step 10: Chat service (C14; Must US-10.1, US-10.2; Should US-10.3)
- [x] `app/chat/service.py`: `ChatService(session, clock, model, chat_model, settings)`:
  - `ask(ctx, thread_id, question)`: `check_question`, `_own_thread` (SC1), history, `ToolContext` with `ChatModelPair`, `AgentRunner(default_registry()).run(chat_profile(budget), ...)`, `CitationValidator.validate`, `decide_answer`, `_save_exchange` under `run_with_rerun` (CR1, CC1). Error mapping as in CR2; raises `ChatUnavailable`.
  - `list_threads`, `get_thread` (owner-filtered queries only).
  - One log line per request (SC4).
- [x] `app/chat/views.py`: `ChatThreadSummary`, `ChatThreadView`, `ChatCitationView`, `build_citation_views` (one source query, one `trust_summaries` call, "(removed note)"; PF1).

### Step 11: Chat service tests
- [x] `tests/services/test_chat.py` (scripted `FakeModelClient`):
  - Cited answer saved with numbered citations; partly covered with the "not covered" line; no citations → `not_covered` (US-10.1, US-10.2).
  - Precedence prompt reaches the model; a resolved conflict from `get_resolved_conflicts` is available to the run.
  - History: the 4th question sends only the last 3 exchanges, with no citation numbers (P-U5-3 in context).
  - Failures: model error, timeout, `AgentStopped`, no key → `ChatUnavailable`, nothing saved, no thread created (U5-REL-2).
  - Time budget: fake clock past 15 s → final turn with the chat instruction.
  - Privacy: another user's thread and another course's thread → `NotFound` (U5-SEC-1).
  - Two saves racing for one position both succeed (CC1).
  - Injection note stays inside the quote block (U5-SEC-2); log capture shows no question, answer or note text (U5-SEC-5).
  - Citation views: anonymous label for a student, real name for an instructor, "(removed note)" after delete (U5-SEC-4).
- [x] `tests/services/test_chat_stateful.py` (PBT-06): random asks across threads and users; positions per thread are 0..n-1 with no gaps; every thread is visible only to its owner.

### Step 12: Coverage service and analysis job (C13; Must US-9.1; Should US-9.2; Could US-9.3)
- [x] `app/coverage/service.py`: `CoverageService(session, clock, settings)`:
  - `coverage_view(ctx)`: outline, three grouped queries (PF2), `build_rows`, untagged count, unassigned conflicts, analysis panel; no-schedule state (BR-U5-8.6).
  - **Could:** `candidates(ctx)` with `pick_candidates`, and `endorse_candidate(ctx, source_id)` via `TrustService.set_endorsement`.
  - `start_analysis(ctx, background, retry_job_id=None)` (BR-U5-10.1, BR-U5-12.4; AR2, AR3).
- [x] `app/coverage/analysis.py`: `run_analysis(session, job_id, lecture_ids, deps)` (BR-U5-10.2 to 10.6, BR-U5-11.1, BR-U5-12.1 to 12.3; AR1).
- [x] `app/coverage/views.py`.

### Step 13: Coverage and analysis tests
- [x] `tests/services/test_coverage.py`:
  - Rows on seeded data match US-9.1 (counts, instructor material, open/resolved, status, untagged line, unassigned conflicts); no-schedule state.
  - Candidates: eligibility, order, limit 10, endorse refreshes the list (US-9.3).
  - Analysis: skip, success, cap reached (`analyzed_at_limit`), failure at the first, a middle and the last lecture with the retry list, retry of only the remaining lectures, already-running returns the same job, progress messages (US-9.2; U5-TEST-4).
  - Grouped-query count with 25 lectures (U5-PERF-8).

### Step 14: Business logic summary (part 2)
- [x] Complete `business-logic-summary.md` with services, the full property-to-test map and any decisions made in Steps 9-13.

### Step 15: Wiring and U1 integration edits (for the owners' review)
- [x] `app/chat/wiring.py`, `app/coverage/wiring.py`: `install(app)`.
- [x] `app/factory.py` (edit, U1): build `app.state.chat_model_client`; call both installs after U4's.
- [x] `app/templates/base.html` (edit, U1): "Chat" link for members after "Guides" (`data-testid="course-nav-chat-link"`); "Coverage" link for course instructors next to "Settings" (`data-testid="course-nav-coverage-link"`).
- [x] Existing U1-U4 tests still pass unchanged.

### Step 16: Routes
- [x] `app/chat/routes.py` and `app/coverage/routes.py`: every route in `frontend-components.md` section 3. Chat returns HTMX partials (200, 422, 503); the analysis status route stops polling and sends `HX-Trigger: coverage-refresh` when the job ends (PF4).

### Step 17: Templates
- [x] `app/templates/chat/` and `app/templates/coverage/` as listed in `frontend-components.md`.
- [x] Model and note text only through `render_markdown` or autoescaping, never `|safe`. Text status labels; `aria-live` conversation; visible spinner text; `data-testid` on every interactive element.

### Step 18: Web tests
- [x] `tests/web/test_chat_web.py`: every acceptance scenario of US-10.1 to US-10.3 (PBT-10 example tests); non-members 403; other users' threads 404; `<script>` in a note and in model text escaped (U5-SEC-7); validation keeps the text; retry partial keeps the question; nav link present.
- [x] `tests/web/test_coverage_web.py`: US-9.1 to US-9.3 scenarios; students 403 on every coverage route; conflict links point to the Disagreements page with the right filters; analysis panel polling and refresh trigger; no Analyze button without a schedule.
- [x] `tests/web/test_timing.py` (edit): Chat page, thread page (50 messages), Coverage page and candidate Endorse under 1 second at U5-PERF-1 scale (with `TIMING_MARGIN`).

### Step 19: CP5 integration test
- [x] `tests/integration/test_cp5.py` (BR-U5-16, U5-TEST-3): sign up, join, upload a `.md` note, index it, ask and get a cited answer whose citation links to the note; ask an uncovered question and get `not_covered`; a second student gets 404 on the first student's thread; an instructor opens Coverage (200), a student gets 403.

### Step 20: Evaluation runner, scripts and manifest
- [x] `app/evaluation/runner.py` (Flow 6; NFR Design section 3): scratch database in a temporary folder, load manifest and committed notes, upload and index, Analyze course, one exam guide, chat probes, matching, report to `reports/evaluation-<YYYY-MM-DD-HHMM>.md`; progress lines; exit codes (BR-U5-15).
- [x] `scripts/generate_planted_set.py` and `scripts/evaluate.py`: thin CLIs (Flow 6a, Flow 6; U5-EVAL-1).
- [x] `tests/fixtures/planted_set/manifest.toml`: the planted course. **Proposed course:** "Applied Machine Learning" with 10 lectures, matching the subject of the existing `seed-demo` course so the demo and the evaluation tell one story (the driver can change this at plan approval). About 30 student notes with varied personas, one instructor-material file, 2 missing lectures, 2 thin lectures, 5 planted conflicts, 1 contradiction with the instructor material, 8 chat probes (2 not covered).
- [x] Tests (offline): `tests/services/test_evaluation_runner.py` with `FakeModelClient` and a tiny 3-note manifest: report written to a temporary folder, `data/margins.db` never opened (U5-SEC-8), missing key exits 1, invalid manifest exits 1.

### Step 21: Run checks (driver)
- [x] `uv run ruff check .` and `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov`: everything passes and coverage is at least 80%. The driver runs this on her machine (or a Codespace) and pastes the summary into the session so it is recorded. This session cannot run the app against the driver's environment.

### Step 22: Manual checks (driver)
- [x] Browser check: Chat (ask, citations open notes, not covered, partly covered, new conversation, thread list), Coverage as a course instructor (rows, links to Disagreements, Endorse a candidate), Analyze course (progress, finish, refreshed counts), Coverage as a student (403).
- [x] **CP5 live check** with the driver's own key (U5-TEST-5, U5-PERF-2, U5-PERF-6): at least 5 chat questions on the demo course (including one not covered and one partly covered) with times, outcomes and citation counts; one Analyze course run with its time and conflicts found. Record in `audit.md`; findings go back through the workflow before the pull request.

### Step 23: Planted set and evaluation run (driver and team)
- [x] `uv run python scripts/generate_planted_set.py` with the driver's key; the team reads and edits the notes; `--check` passes; commit `tests/fixtures/planted_set/notes/` (BR-U5-14.3 to 14.5).
- [x] `uv run python scripts/evaluate.py`; record the summary in `audit.md`; commit the report the team cites (U5-EVAL-2).

### Step 24: Code summary, documentation and carry-back
- [x] `aidlc-docs/construction/u5-chat-coverage-and-evaluation/code/code-summary.md`: created and modified files with the U1, U2 and U4 edits listed for review; story status; test counts and coverage; CP5 and evaluation results.
- [x] Carry-back (CQ3: A, NFR section 8): new decision in `requirements.md` section 5; NFR-3 (Analyze course about 5 minutes), NFR-4 (chat client one attempt, 30 s), NFR-5 (model-generated planted set); `stories.md` updates if any acceptance criterion changed; `Vision.md` evaluation-set paragraph and risk; `component-methods.md` for C13, C14, C16 interface changes; `TechnicalEnvironment.md` if settings are listed there.
- [x] `README.md`: Chat and Coverage in the feature list; how to run the evaluation (`generate_planted_set.py --check`, `evaluate.py`) and that it needs the user's own key.

---

## 3. Story Traceability

| Story | Steps |
|---|---|
| US-10.1 | 3, 4, 6, 7, 10, 11, 16, 17, 18, 19, 22 |
| US-10.2 | 4, 6, 7, 10, 11, 18, 19, 22 |
| US-10.3 | 6, 9, 10, 11, 16, 17, 18, 19 |
| US-9.1 | 6, 7, 12, 13, 15, 16, 17, 18, 19, 22 |
| US-9.2 | 4, 5, 6, 12, 13, 16, 17, 18, 22 |
| US-9.3 (Could) | 6, 7, 12, 13, 17, 18 |
| US-8.2 (contribution) | 12, 17, 18 |
| CP5 | 19, 22 |
| NFR-5 evaluation | 6, 7, 20, 23 |

## 4. Scope

- 24 steps.
- About 30 new application, template and script files; 11 edited files in U1, U2, U4 and project files; about 12 new or edited test files; one manifest.
- Edits outside U5 are limited to Steps 2-5 and 15 and are listed in the code summary for their owners' review.
- Steps 21-23 need the driver: running the tests and the app on her machine, the CP5 live check, and generating the planted set with her own key.
- The planted notes themselves are generated in Step 23, after the code is approved; the evaluation report depends on them.
