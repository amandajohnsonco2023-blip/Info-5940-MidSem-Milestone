# U5 Chat, Coverage and Evaluation: Tech Stack Decisions

**Unit**: U5 Chat, Coverage and Evaluation
**Driver**: Anushka Vijay
**Inputs**: `nfr-requirements.md`; U1, U2 and U4 `tech-stack-decisions.md`; answers Q1-Q12 in the NFR Requirements plan

---

## 1. Libraries

**No new dependency.** U5 uses the existing stack (Python 3.12, FastAPI, SQLModel and SQLite, Jinja2 and HTMX, Pydantic, markdown-it-py, `google-genai`, pytest, Hypothesis). The planted-set manifest is read with Python's standard `tomllib`; scratch databases for the evaluation use the standard `tempfile` module.

## 2. Settings and Constants

| Name | Default | Range | Where | Requirement |
|---|---|---|---|---|
| `CHAT_CAPS` | 6 steps, 8 tool calls | constant | `app/agent/limits.py` (U4 file, value confirmed) | U5-PERF-3 |
| `CHAT_TIME_BUDGET_SECONDS` | 15 | 5-60 | `app/config.py` setting; passed as the `chat` profile's `time_budget_seconds` | U5-PERF-4 |
| `CHAT_MODEL_TIMEOUT_SECONDS` | 30 | 5-120 | `app/config.py` setting | U5-REL-1 |
| `CHAT_MODEL_ATTEMPTS` | 1 | constant | `app/llm/deps.py` chat client | U5-REL-1 |
| `ANALYZE_CAPS` | 8 steps, 12 tool calls | constant | `app/agent/limits.py` (U4 file, value changed from 30 and 60) | U5-PERF-5 |
| `ANALYZE_MAX_TOPICS` | 5 | constant | `app/agent/prompts.py` analysis prompt | BR-U5-10.7 |
| `CHAT_HISTORY_EXCHANGES` | 3 | constant | `app/chat/history.py` | BR-U5-4.1 |
| `QUESTION_MAX_CHARS` | 1,000 | constant | `app/chat/titles.py` | BR-U5-1.5 |
| `THREAD_TITLE_MAX_CHARS` | 60 | constant | `app/chat/titles.py` | BR-U5-6.1 |
| `CANDIDATE_LIMIT` | 10 | constant | `app/coverage/rows.py` | BR-U5-9.2 |
| `THIN_THRESHOLD` | 2 | ≥ 1 | existing U4 setting, shared | BR-U5-8.5 |

`CHAT_TIME_BUDGET_SECONDS` and `CHAT_MODEL_TIMEOUT_SECONDS` are added to `.env.example` with comments.

**Changes in other units' files (listed in U5's code summary for the owners' review):**

| Owner | File | Change |
|---|---|---|
| U2 (Namra Shah) | `app/llm/gemini.py` | `GeminiClient.__init__` takes an optional `attempts` (default `MAX_ATTEMPTS`, today's behavior) passed to `call_with_retries` |
| U2 | `app/llm/deps.py` | New `get_chat_model_client()` building a `GeminiClient` with `CHAT_MODEL_TIMEOUT_SECONDS` and `attempts=1`; the normal client is unchanged |
| U4 (Ram Vaidya) | `app/agent/limits.py` | `ANALYZE_CAPS` 8 and 12 |
| U4 | `app/agent/profiles.py`, `runner.py`, `prompts.py` | Per-profile `final_turn_instruction`; chat time budget; chat and analysis prompts (from Functional Design) |
| U1 (Amanda Johnson) | `app/jobs/services.py`, `app/templates/base.html` (corrected from `course.html`) | `JobService.fail(..., result_ref=None)`; Chat and Coverage links (from Functional Design) |
| Project | `.gitignore` | Add `reports/` (U5-EVAL-2) |

## 3. Test Tooling

| Tool | Use |
|---|---|
| `FakeModelClient` (U2) with `queue_turn` | Scripted chat and analysis runs: tool calls, final text with `[P..]` markers, model errors at chosen turns |
| Fake clock (U1 `Clock`) | Chat time budget (U5-PERF-4); analysis timing |
| Hypothesis generators (new, in `tests/strategies.py`) | Validated block lists with and without citations and "not covered" lines (P-U5-1, P-U5-2); threads of n exchanges (P-U5-3); arbitrary Unicode questions (P-U5-4, P-U5-5); lectures, tags, endorsements and conflicts (P-U5-6); sources with weights and dates (P-U5-7); lecture ID lists up to 25 (P-U5-8); source counts (P-U5-9); planted manifests and stored results (P-U5-10, P-U5-11); note texts and required facts with case and spacing changes (P-U5-12) |
| Hypothesis profiles | `dev` 100 examples, `ci` 200 with a fixed seed (U5-TEST-2) |
| U1 shared fixtures and `TIMING_MARGIN` | CP5 integration test; page-time tests |

## 4. Scripts

| Script | Command | Model client | Notes |
|---|---|---|---|
| Generate planted set | `uv run python scripts/generate_planted_set.py [--regenerate FILE ...] [--check]` | Normal `GeminiClient` (60 s, 3 attempts) | One call at a time; progress per file; `--check` needs no key (U5-EVAL-1) |
| Evaluate | `uv run python scripts/evaluate.py [--manifest PATH]` | Normal `GeminiClient` for indexing, guide and analysis; the chat client for chat probes, as in the app | Scratch database in a temporary folder; report to `reports/evaluation-<YYYY-MM-DD-HHMM>.md` (U5-EVAL-1, U5-EVAL-2) |

Neither script runs in pytest or CI.
