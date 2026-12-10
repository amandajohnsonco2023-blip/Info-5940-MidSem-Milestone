# U5 Chat, Coverage and Evaluation: Logical Components

**Unit**: U5 Chat, Coverage and Evaluation
**Driver**: Anushka Vijay
**Inputs**: `nfr-design-patterns.md`, `nfr-requirements/`, `functional-design/`; answers Q9-Q11 in the NFR Design plan

---

## 1. Packages and Modules (Q10: A)

### 1.1 `app/chat/` (C14)

| Module | Kind | Contents |
|---|---|---|
| `models.py` | Tables | `ChatThread`, `ChatMessage`, enums `MessageRole`, `AnswerOutcome`; indexes from PF3 |
| `outcome.py` | Pure | `decide_answer`, `number_citations`; constants `NOT_COVERED`, `NOT_COVERED_PREFIX` (P-U5-1, P-U5-2) |
| `history.py` | Pure | `history_for_model`, `strip_citation_numbers`, `CHAT_HISTORY_EXCHANGES` (P-U5-3) |
| `titles.py` | Pure | `thread_title`, `check_question`, `QUESTION_MAX_CHARS`, `THREAD_TITLE_MAX_CHARS` (P-U5-4, P-U5-5) |
| `service.py` | Service | `ChatService(session, clock, model, chat_model)`: `ask`, `list_threads`, `get_thread`, `_own_thread` (SC1), `_save_exchange` (CR1, CC1) |
| `views.py` | View models | `ChatThreadSummary`, `ChatThreadView`, `ChatCitationView`; `build_citation_views` (PF1) |
| `routes.py` | Routes | `/courses/{id}/chat`, `/chat/new`, `/chat/threads/{thread_id}`, `/chat/ask` |

### 1.2 `app/coverage/` (C13; beside U4's `gaps.py` and `report.py`)

| Module | Kind | Contents |
|---|---|---|
| `rows.py` | Pure | `build_rows`, `pick_candidates`, `CANDIDATE_LIMIT` (P-U5-6, P-U5-7) |
| `analysis_plan.py` | Pure | `encode_retry`, `decode_retry`, `should_skip`, `summarize` (P-U5-8, P-U5-9) |
| `service.py` | Service | `CoverageService(session, clock)`: `coverage_view`, `endorse_candidate`, `start_analysis` |
| `analysis.py` | Job | `run_analysis(session, job_id, lecture_ids, deps)`: the per-lecture loop (AR1) |
| `views.py` | View models | `CoverageRow`, `CoverageView`, `EndorsementCandidate`, `AnalysisPanel`, `AnalysisSummary` |
| `routes.py` | Routes | `/courses/{id}/coverage`, `/coverage/candidates/{source_id}/endorse`, `/coverage/analyze`, `/coverage/analysis/{job_id}/status` |

### 1.3 Templates

`app/templates/chat/` (`index.html`, `partials/thread_list.html`, `conversation.html`, `exchange.html`, `sources.html`, `ask_form.html`, `error.html`) and `app/templates/coverage/` (`index.html`, `partials/table.html`, `no_schedule.html`, `analysis.html`, `candidates.html`), as listed in `frontend-components.md`.

### 1.4 Evaluation (C16)

*Corrected at Code Generation planning (2026-12-10): the evaluation modules live in `app/evaluation/`, not `scripts/evaluation/`, because test coverage is measured on `app/` only (`pyproject.toml`) and tests import from `app`. The scripts are thin wrappers, like U2's `scripts/check_model.py`.*

| Path | Contents |
|---|---|
| `app/evaluation/manifest.py` | Pure: `load_manifest`, validation (P-U5-11) |
| `app/evaluation/generation.py` | Pure: `note_prompt`, `missing_facts` (P-U5-12) |
| `app/evaluation/matching.py` | Pure: `match_gaps`, `match_conflict`, `match_contradiction`, `citation_validity`, `match_probe` (P-U5-10) |
| `app/evaluation/runner.py` | Builds the scratch database and services; runs the steps; writes the report |
| `scripts/generate_planted_set.py` | CLI for generation and `--check` (Flow 6a) |
| `scripts/evaluate.py` | CLI for the evaluation (Flow 6) |
| `tests/fixtures/planted_set/` | `manifest.toml`, `notes/` (generated, reviewed, committed) |

### 1.5 Tests

*Corrected at Code Generation planning: tests follow the project's existing folders.* `tests/unit/` (pure modules and properties: `test_chat_rules.py`, `test_coverage_rows.py`, `test_analysis_plan.py`, `test_evaluation_rules.py`), `tests/services/` (`test_chat.py`, `test_chat_stateful.py`, `test_coverage.py`, `test_evaluation_runner.py`), `tests/web/` (`test_chat_web.py`, `test_coverage_web.py`, timing), `tests/integration/test_cp5.py`; new generators in `tests/strategies.py`.

### 1.6 Wiring

`app/chat/wiring.py` and `app/coverage/wiring.py` each have `install(app)`, called from `app/factory.py` after U4's install (same pattern as U3 and U4).

## 2. Dependency Wiring (Q9: A)

```
startup (app/factory.py lifespan)
  app.state.model_client      = build_model_client(settings)            (U2, unchanged)
  app.state.chat_model_client = build_chat_model_client(settings)       (new, app/llm/deps.py)
                                 GeminiClient(timeout=CHAT_MODEL_TIMEOUT_SECONDS, attempts=1)
                                 or UnavailableModelClient without a key

request
  get_model_client(request)       -> app.state.model_client
  get_chat_model_client(request)  -> app.state.chat_model_client         (new dependency)
  ChatService(session, clock, model=embeddings client, chat_model=chat client)
     ToolContext(model=chat_model, ...)   generation calls use the chat client
     retrieval embeds the query through the normal client (U5-REL-1: embeddings keep U2 settings)

job
  CoverageService.start_analysis -> JobRunner.start(background, job, work)
     work opens its own session (U1), builds ToolContext with app.state.model_client (normal client)

tests
  app.dependency_overrides[get_chat_model_client] = lambda: fake
  app.dependency_overrides[get_model_client]      = lambda: fake
```

**Note for Code Generation:** `ToolContext.model` is used by U4's runner for `generate` and by U3's retrieval for `embed`. For chat, the context gets a small `ChatModelPair` wrapper that sends `generate` and `generate_structured` to the chat client and `embed` to the normal client, so embeddings keep U2's timeout and retries. The wrapper implements U2's `ModelClient` protocol, so U3 and U4 code is unchanged.

## 3. How the Scripts Reach the App (Q11: A)

```
scripts/evaluate.py
  settings from .env; GeminiClient (normal) and chat client built as in section 2
  scratch engine: sqlite in tempfile.TemporaryDirectory(); create_all tables
  services called directly with that session and clock:
    CourseService, CourseStructureService.replace_structure, SourceService (upload),
    IngestionService.process_source, run_analysis, GuideService.generate, ChatService.ask
  no FastAPI app, no web server; the CP5 integration test covers the web layer
```

`generate_planted_set.py` uses only the normal `GeminiClient` and the pure generation module; it never opens a database.

## 4. Changes Outside U5 (consolidated for the pull request)

| Owner | File | Change | From |
|---|---|---|---|
| U1 Amanda Johnson | `app/jobs/services.py` | `fail(job_id, user_message, result_ref=None)` | BR-U5-12.3 |
| U1 | `app/templates/base.html` (course navigation; corrected from `course.html`) | Chat link (members), Coverage link (course instructors) | BR-U5-1.1, 8.1 |
| U1 | `app/factory.py` | Build `app.state.chat_model_client`; call the chat and coverage `install(app)` | Section 2 |
| U1 | `app/db.py` | Register `app.chat.models` | Section 1.1 |
| U2 Namra Shah | `app/llm/gemini.py` | Optional `attempts` on `GeminiClient` | U5-REL-1 |
| U2 | `app/llm/deps.py` | `build_chat_model_client`, `get_chat_model_client` | U5-REL-1 |
| U4 Ram Vaidya | `app/agent/profiles.py`, `runner.py` | Per-profile `final_turn_instruction`; chat time budget from settings | BR-U5-5.3, U5-PERF-4 |
| U4 | `app/agent/prompts.py` | Chat and analysis prompts | BR-U5-2, 10.7 |
| U4 | `app/agent/limits.py` | `ANALYZE_CAPS` 8 and 12 | U5-PERF-5 |
| Project | `app/config.py`, `.env.example` | `CHAT_TIME_BUDGET_SECONDS`, `CHAT_MODEL_TIMEOUT_SECONDS` | Tech stack section 2 |
| Project | `.gitignore` | `reports/` | U5-EVAL-2 |

## 5. Property Tests and Their Modules

| Property | Module |
|---|---|
| P-U5-1, P-U5-2 | `app/chat/outcome.py` |
| P-U5-3 | `app/chat/history.py` |
| P-U5-4, P-U5-5 | `app/chat/titles.py` |
| P-U5-6, P-U5-7 | `app/coverage/rows.py` |
| P-U5-8, P-U5-9 | `app/coverage/analysis_plan.py` |
| P-U5-10 | `app/evaluation/matching.py` |
| P-U5-11 | `app/evaluation/manifest.py` |
| P-U5-12 | `app/evaluation/generation.py` |
