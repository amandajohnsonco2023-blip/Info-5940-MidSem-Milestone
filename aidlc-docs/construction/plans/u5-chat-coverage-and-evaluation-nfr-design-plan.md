# U5 Chat, Coverage and Evaluation: NFR Design Plan

**Stage**: CONSTRUCTION - NFR Design (unit U5)
**Unit**: U5 Chat, Coverage and Evaluation (C14 Cited Chat, C13 Coverage and Course Analysis except `gaps.py`, C16 Evaluation Harness)
**Owner (driver)**: Anushka Vijay
**Inputs**: approved `construction/u5-chat-coverage-and-evaluation/functional-design/` and `nfr-requirements/`; U1-U4 `nfr-design/` (patterns already used: short transactions around model calls (U2 UR1), `run_with_rerun` for unique rules (U1), jobs opening their own session (U2), dependencies built in one place and passed in a `ToolContext` (U4), one-query loading of citation sources and trust badges (U4))
**Extensions**: Property-Based Testing enabled (full); this stage places the pure modules P-U5-1 to P-U5-12 test. Security Baseline and Resiliency Baseline disabled.

---

## Part A: Plan Steps

- [x] Step 1: Analyze the approved NFR requirements (U5-PERF, U5-REL, U5-SEC, U5-MAINT, U5-TEST, U5-EVAL, U5-USE)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed) - 11 answers collected 2026-12-10 one at a time in chat (all A); no ambiguities, no follow-ups
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u5-chat-coverage-and-evaluation/nfr-design/`
  - [x] `nfr-design-patterns.md`: resilience (chat failures inside a request, analysis failure and retry, transactions around model calls), performance (time budget, grouped queries, no N+1 citation loading, indexes), security (ownership checks in queries, prompt safety, logging), concurrency (two tabs, two analysis requests), each pattern traced to U5-x and BR-U5-x
  - [x] `logical-components.md`: packages and modules, dependency wiring (chat model client, services, `ToolContext`), routes, how the scripts reach the app's services, which pure module each property test targets
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval - approved 2026-12-10 by Anushka Vijay
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Answer each question by putting a letter after its `[Answer]:` tag, with a short reason. If no option fits, choose the last option (Other) and describe your answer. Options marked **(Recommended)** are the AI's suggestion, not a default.

### Resilience Patterns

## Question 1
How should chat handle database transactions around the model calls?

A) Never keep a transaction open across a model call (U2 UR1): tools read in short transactions during the run; after validation, the thread (if new), the question and the answer are written in one short final transaction **(Recommended: SQLite allows one writer at a time, and a 20-second request must not block other users' writes)**

B) One transaction for the whole chat request

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
How should an analysis job use the database so finished lectures survive a failure (BR-U5-12.1)?

A) The job opens its own session (as U2 and U4 jobs do). Each lecture's conflicts are committed by U3's `compare` as they are found, job events commit between lectures, and nothing is held open across a model call; a failure therefore never rolls back earlier lectures **(Recommended: matches the existing job pattern and gives US-9.2's "keep their new results" for free)**

B) One transaction per lecture, rolled back if that lecture fails

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Two browser tabs of the same user can ask in the same thread at the same time, and both try to save the next message position. What should happen?

A) Positions come from the thread's current maximum at save time, and the unique `(thread_id, position)` rule is retried with U1's `run_with_rerun` (at most 3 attempts), so both exchanges are saved in the order they finished **(Recommended: the same pattern U1-U4 use for unique rules; no lost answers)**

B) Lock the thread for the whole chat request

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
If a chat answer was saved but the browser never got the response (for example, the tab was closed), Retry could save the same question twice. How should that be handled?

A) Accept it: the duplicate exchange is harmless in a local demo, and the user sees both in the thread **(Recommended: preventing it needs request IDs and extra state for a rare case)**

B) Send a one-time request ID with each question and skip saving a duplicate ID

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Performance Patterns

## Question 5
How should a thread page load its answers' citations and trust badges?

A) In one query for every cited source in the thread (with uploaders) and one call to U3's `trust_summaries` for all of them, then build each answer's source list in memory, the same way U4's version page does **(Recommended: no per-citation queries, so a 50-message thread still loads under 1 second)**

B) Load each answer's sources separately

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
Which database indexes should U5 add?

A) Only for U5's own tables: `chat_threads(course_id, user_id, last_activity_at)` for the thread list and unique `chat_messages(thread_id, position)`. Coverage and candidates reuse existing indexes (`source(course_id, kind, created_at)`, `conflict(course_id, status)`, `tag(lecture_id)`) with grouped queries (U5-PERF-8) **(Recommended: one index per query U5 runs; no changes to other units' tables)**

B) Also add indexes to U2's and U3's tables for the coverage counts

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
How should the analysis progress panel be polled?

A) A small U5 route returns the analysis panel partial from U1's job status and events; HTMX polls it about every 1.5 seconds (U1's interval) and stops when the job ends, then reloads the coverage table once **(Recommended: reuses U1's job data and polling interval, as U4's guide progress does)**

B) Reuse U4's guide progress route

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Security Patterns

## Question 8
How should thread ownership be enforced (U5-SEC-1, BR-U5-7.2)?

A) In the query itself: every thread lookup filters by thread ID, course ID **and** the viewer's user ID, and "no row" becomes 404. There is no code path that loads a thread first and checks the owner afterwards **(Recommended: a forgotten check can't leak a thread, and 404 reveals nothing)**

B) Load the thread by ID, then compare its owner and raise 404

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Logical Components

## Question 9
How should the chat's special model client (one attempt, 30-second timeout, U5-REL-1) reach the chat code?

A) A FastAPI dependency `get_chat_model_client`, built once at startup on `app.state` next to the normal client; `ChatService` receives it as an argument and puts it in the `ToolContext`. Tests override the dependency with `FakeModelClient` **(Recommended: the same wiring as the normal client, and tests never touch Gemini)**

B) `ChatService` builds its own `GeminiClient` each request

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
How should U5's code be organized?

A) `app/chat/` (`models.py`, `service.py`, `outcome.py`, `history.py`, `titles.py`, `views.py`, `routes.py`); `app/coverage/` (`rows.py`, `analysis_plan.py`, `analysis.py` for the job, `service.py`, `views.py`, `routes.py`, next to U4's `gaps.py` and `report.py`); templates in `app/templates/chat/` and `app/templates/coverage/`; `scripts/evaluation/` (`manifest.py`, `generation.py`, `matching.py`, `runner.py`) used by `scripts/generate_planted_set.py` and `scripts/evaluate.py`; tests mirrored under `tests/` **(Recommended: same shape as U2-U4; pure modules sit apart from services so property tests need no database)**

B) One `app/chat/` package for chat, coverage and analysis

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 11
How should the evaluation script use the app?

A) Call the app's services directly (`SourceService`, `IngestionService`, `GuideService`, the analysis job function, `ChatService`) on a scratch database engine, without starting a web server. The CP5 integration test already covers the web layer **(Recommended: faster and simpler, and it runs exactly the same business code as the app)**

B) Start the app and drive it over HTTP with a test client

C) Other (please describe after [Answer]: tag below)

[Answer]: A
