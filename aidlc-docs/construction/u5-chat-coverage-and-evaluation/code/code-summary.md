# U5 Chat, Coverage and Evaluation: Code Summary

**Stage**: CONSTRUCTION - Code Generation (unit U5), plan Step 24
**Driver**: Anushka Vijay
**Branch**: `unit/u5-chat-coverage-and-evaluation` (from `unit/u4-agent-core-and-study-guides` at `c4324e0`)

Business rules, decisions and the property-to-test map are in `business-logic-summary.md` in this folder.

---

## 1. Story Status

| Story | Priority | Status | Where |
|---|---|---|---|
| US-10.1 Ask a question and get a cited answer | Must | Done | `app/chat/`, `templates/chat/`; `tests/services/test_chat.py`, `tests/web/test_chat_web.py`, CP5 |
| US-10.2 Be told plainly when the notes don't cover my question | Must | Done (not covered and partly covered) | `app/chat/outcome.py`; same tests |
| US-10.3 Keep my chat history private | Must | Done (other users' threads 404) | `ChatService._own_thread`; web tests, CP5 |
| US-9.1 See coverage per lecture | Must | Done | `app/coverage/service.py`, `rows.py`, `templates/coverage/` |
| US-9.2 Analyze the course for conflicts | Should | Done (progress, refresh, retry of remaining lectures) | `app/coverage/analysis.py`; `tests/services/test_coverage.py` |
| US-9.3 Find notes worth endorsing | Could | Done | `CoverageService.candidates`, `endorse_candidate` |

No acceptance criterion changed, so `stories.md` is unchanged.

## 2. Files Created (U5)

- **Chat (C14):** `app/chat/` — `models.py` (`chat_threads`, `chat_messages`), `service.py`, `outcome.py`, `history.py`, `titles.py`, `model_pair.py`, `views.py`, `render.py`, `routes.py`, `wiring.py`; `app/templates/chat/` (page and 9 partials).
- **Coverage (C13):** `app/coverage/` — `service.py`, `analysis.py`, `analysis_plan.py`, `rows.py`, `views.py`, `routes.py`, `wiring.py`; `app/templates/coverage/` (page and 4 partials). `gaps.py` and `report.py` are U4's and unchanged.
- **Evaluation (C16):** `app/evaluation/` — `manifest.py`, `generation.py`, `matching.py`, `runner.py`, `cli.py`; `scripts/generate_planted_set.py`, `scripts/evaluate.py`; `tests/fixtures/planted_set/manifest.toml`, 31 generated notes under `notes/`; `reports/evaluation-2026-12-10-2032.md` (the cited report).
- **Tests:** `tests/unit/test_chat_rules.py`, `test_chat_model_pair.py`, `test_coverage_rows.py`, `test_analysis_plan.py`, `test_evaluation_rules.py`; `tests/services/test_chat.py`, `test_chat_stateful.py`, `test_coverage.py`, `test_evaluation_runner.py`; `tests/web/test_chat_web.py`, `test_coverage_web.py`; `tests/integration/test_cp5.py`; `tests/u5_helpers.py`.

## 3. Changes to Other Units' Files (for their owners' review)

| Owner | File | Change | Why |
|---|---|---|---|
| U1 (Amanda) | `app/factory.py` | New `chat_model_client` test seam; calls the chat and coverage `install(app)` after U4's | Composition root |
| U1 | `app/templates/base.html` | "Chat" link for members after Guides; "Coverage" link for course instructors next to Settings | BR-U5-1.1, BR-U5-8.1 |
| U1 | `app/db.py` | Registers `app.chat.models` | New tables |
| U1 | `app/jobs/services.py`, `app/jobs/runner.py` | `fail(job_id, message, result_ref=None)`; the runner passes a `UserFacingError`'s `result_ref` | Retry list of lectures not analyzed (BR-U5-12.3) |
| U1 | `app/config.py`, `.env.example` | `CHAT_TIME_BUDGET_SECONDS` (15), `CHAT_MODEL_TIMEOUT_SECONDS` (30) | U5-PERF-4, U5-REL-1 |
| U1 | `.gitignore` | `reports/` | U5-EVAL-2 |
| U1 | `tests/web/conftest.py` | Passes the fake model as the chat client too | Tests script one queue |
| U2 (Namra) | `app/llm/gemini.py` | `GeminiClient(..., attempts=3)` option | One-attempt chat client |
| U2 | `app/llm/deps.py` | `build_chat_model_client`, `get_chat_model_client` | U5-REL-1 |
| U3 (Nancy) | `app/static/app.css` | Space between the trust badges and the trust buttons on the note page | Found in the U5 browser check |
| U4 (Ram) | `app/agent/prompts.py` | Chat and analyze prompts, chat final-turn instruction, `NOT_COVERED_PREFIX` | Placeholders filled in (BR-U5-3, BR-U5-10) |
| U4 | `app/agent/profiles.py`, `runner.py`, `limits.py` | `chat_profile(time_budget)`, per-profile final-turn instruction, `ANALYZE_CAPS` 8 steps / 12 tool calls | BR-U5-5.3, U5-PERF-5 |
| U1-U4 tests | `test_agent_rules.py`, `test_agent_runner.py`, `test_gemini_client.py`, `test_jobs.py`, `test_settings_env.py`, `test_pure_imports.py`, `test_timing.py`, `strategies.py` | Tests for the changes above; U5 generators | — |

## 4. Changes Made After Code Review Started (driver checks and evaluation)

| Change | Reason | Record |
|---|---|---|
| Trust bar spacing (`app.css`) | Browser check | audit.md, Step 22 |
| Evaluation report lists stored disagreements, the Analyze course log and uncited guide sections | First run could not explain its misses (Q: A) | BR-U5-15.7 |
| Unavailable chat probe asked once more after 30 s | First run lost a probe to a failed AI call (Q: A) | BR-U5-15.6 |
| Progress line when a lecture reaches the step limit | Shows the cap in the log and on the Coverage page | BR-U5-11.1 |
| Citation validity skips heading-only guide sections | `## Lecture N` headings carry no claim (Q: A) | BR-U5-15.5 |

## 5. Checks

| Check | Result |
|---|---|
| ruff | Passes (driver's Mac and this session) |
| pytest, `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3`, driver's Mac (Python 3.14.4), after Step 20 | 1213 passed, coverage 96.23% (U5 modules 90-100%) |
| pytest in this session after the evaluation changes | 1215 passed |
| Browser check (Step 22) | Passed for a student, a second student and a course instructor |
| CP5 live check (Step 22, driver's key) | All 5 chat questions gave the expected outcome; Analyze course found the planted disagreement; times not measured (driver's estimate: chat about 10 s, page actions 3-5 s) |

## 6. Evaluation Results (Step 23; `gemini-3.5-flash-lite`, 2026-12-10)

| | Run 1 | Run 2 | Run 3 (cited report) |
|---|---|---|---|
| Planted conflicts found | 3 of 5 | 4 of 5 | 3 of 5 |
| Coverage gaps (missing 6, 9; thin 4, 8) | exact | exact | exact |
| Chat probes | 7 of 8 (one failed AI call) | 8 of 8 | 8 of 8 |
| Contradiction with the instructor handout | not detected | detected, not placed in the guide | detected, not placed in the guide |
| Citation validity | 76% of 34 (old counting) | 77% of 35 (old counting) | 100% of 27 |
| Analyze course time | 154 s | 251 s | 185 s |

- C2 and C4 were found every run, C1 and C5 in two of three, C3 (L1 vs L2 regularization) never. No lecture reached the step limit; the analysis usually made one or two comparisons per lecture.
- Run 3 also stored a disagreement that was not planted: the cost-function divisor m vs 2m between two generated Lecture 2 notes. Both conventions exist in real courses, so it is a genuine difference, not a false alarm.
- The Vision target (at least 4 of 5 planted conflicts) was met in one of three runs. Results are reported for every run.

## 7. Known Limitations

- **Untagged notes count toward every lecture's analysis scope** (BR-U5-10.3), so a course with untagged notes rarely skips a lecture, and Analyze course takes longer.
- **Contradictions are detected but not placed in guides:** U4's guide did not place the stored contradiction in two runs.
- **Run-to-run variation:** the model chooses which topics to compare, so the conflicts found differ between runs.
- **Chat makes one attempt:** on the free tier a rate-limited chat call shows "Try again" rather than retrying automatically (U5-REL-1).
