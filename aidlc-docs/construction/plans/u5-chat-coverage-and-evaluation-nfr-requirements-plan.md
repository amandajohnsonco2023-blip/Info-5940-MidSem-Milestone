# U5 Chat, Coverage and Evaluation: NFR Requirements Plan

**Stage**: CONSTRUCTION - NFR Requirements (unit U5)
**Unit**: U5 Chat, Coverage and Evaluation (C14 Cited Chat, C13 Coverage and Course Analysis except `gaps.py`, C16 Evaluation Harness)
**Owner (driver)**: Anushka Vijay
**Inputs**: approved functional design in `construction/u5-chat-coverage-and-evaluation/functional-design/` (values marked "(NFR)" in `business-rules.md`); `requirements.md` NFR-2 to NFR-7, FR-9.2 and FR-10; U1, U2 and U4 `nfr-requirements.md` and `tech-stack-decisions.md` (U4-PERF-5 provisional caps for `chat` and `analyze_course`); the D10 model check (`audit.md`, 2026-12-08)
**Extensions**: Property-Based Testing enabled (full). At this stage PBT-09 applies (framework already selected in U1: Hypothesis); U5 adds its generators. Security Baseline and Resiliency Baseline disabled (NFR-2 and NFR-4 essentials still apply).

**Already decided (not asked again):**
- Tech stack from U1-U4: Python 3.12, FastAPI, SQLModel and SQLite, Jinja2 and HTMX, Pydantic, markdown-it-py, `google-genai`, pytest, Hypothesis (profiles `dev` 100 examples, `ci` 200). U5 reads the planted-set manifest with Python's standard `tomllib`, so it needs **no new library**.
- Model: `gemini-3.5-flash-lite` for every agent turn and for note generation, `gemini-embedding-001` for embeddings (D10).
- U2's model client: `GEMINI_TIMEOUT_SECONDS` 60 (raised by U4, U4-REL-2), embedding timeout 20 s, at most 3 attempts with backoff for 429, 5xx and timeouts (worst case about 3 minutes per call), no client-side rate limiter, each teammate's own free-tier key (U2-REL-1 to U2-REL-3, U2-SEC-8).
- Logging: never log prompt text, note or website text, questions, answers, model output or the key (U2-SEC-5, BR-U5-7.3).
- U1 jobs: up to `JOB_MAX_WORKERS` (4) jobs at once; progress polled about every 1.5 s; interrupted jobs are failed at startup; `course_analysis` is exclusive per course (BR-8.4).
- Model work in a request is allowed only for chat (AD-15); everything else runs in jobs (U2-PERF-2).
- The regular test suite never calls live Gemini; tests use `FakeModelClient` (U2-TEST-1). The evaluation and generation scripts are outside pytest and CI (NFR-5, BR-U5-15.8).
- Agent turns use the model's default settings (same as U4-REL-4).

**D10 and CP4 measurements used below:** one function-calling call took about 4 s; one structured-output call (used by `compare_passages`) 0.7-4.8 s; one embedding request 0.2 s. The CP4 live guide run took 12.3 s with 4 model turns and 10 tool calls. During U2's live import, 8 of 26 website pages were left "Indexing pending" because of free-tier rate limits (`audit.md`).

---

## Part A: Plan Steps

- [x] Step 1: Analyze the approved functional design and the NFRs that apply to U5
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed) - 12 answers collected 2026-12-09 one at a time in chat (all A); no ambiguities, no follow-ups
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u5-chat-coverage-and-evaluation/nfr-requirements/`
  - [x] `nfr-requirements.md`: U5 performance (chat time, chat and analysis caps, analysis time, page times), reliability (chat failures inside a request, analysis failures, rate limits), security and privacy (thread privacy, prompt safety, anonymity, logging), scalability within demo scale, maintainability, testability (fakes, property tests, CP5 integration test, CP5 live check) and usability, each measurable and traced to NFR-x and BR-U5-x
  - [x] `tech-stack-decisions.md`: settings added or changed by U5 (chat caps and time limits, analysis caps), test tooling (generators for P-U5-1 to P-U5-12, scripted fake turns for chat and analysis), the scripts' runtime behavior, the `reports/` folder
- [x] Step 7: Present completion message (with PBT compliance summary)
- [x] Step 8: Wait for explicit approval - approved 2026-12-09 by Anushka Vijay
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Answer each question by putting a letter after its `[Answer]:` tag, with a short reason. If no option fits, choose the last option (Other) and describe your answer. Options marked **(Recommended)** are the AI's suggestion, not a default.

### Performance

## Question 1
What is the chat time target (NFR-3: "normally within about 20 seconds"), and how is it checked?

A) A normal answer returns within **20 seconds** at demo scale; checked by a timed manual run at CP5 with the live model (at least 5 questions on the demo course, times recorded in `audit.md`), and the caps and time limit are tested with a fake clock **(Recommended: matches NFR-3 and the way U4 checked its guide time at CP4)**

B) A target of 30 seconds, checked the same way

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
What caps should the `chat` profile use (provisionally 6 steps and 8 tool calls, U4-PERF-5)?

A) Keep **6 steps and 8 tool calls** **(Recommended: at about 4 s per model call, 6 steps fit the 20-second target, and a chat answer needs only outline, search, weights and resolved conflicts)**

B) 4 steps and 6 tool calls (faster, less searching)

C) 8 steps and 12 tool calls (more searching, slower)

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Chat runs inside the web request, but U2's client can wait up to 60 seconds per call and retry 3 times (about 3 minutes worst case). How should chat limit waiting?

A) A **soft time budget of 15 seconds** from the first model call: after it, the runner asks for no more tools and goes to the final answer turn (as U4 does for guides). Chat model calls use **one attempt with a 30-second timeout** (no retries), so a stuck call shows the Retry button instead of hanging; the student can retry right away **(Recommended: the student is watching a spinner, so a fast clear failure is better than a 3-minute wait)**

B) The same soft budget, but keep U2's normal timeout and retries for chat

C) No time budget; rely on the caps and U2's normal timeout and retries

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
What caps should each per-lecture `analyze_course` run use (provisionally 30 steps and 60 tool calls, U4-PERF-5)?

A) **8 steps and 12 tool calls per lecture**, with at most 5 topics per lecture (BR-U5-10.7) **(Recommended: enough to list sources, search a few topics and compare them, while keeping one lecture to well under a minute; 30 steps per lecture would make a 12-lecture course take far too long)**

B) 12 steps and 20 tool calls per lecture

C) Keep 30 steps and 60 tool calls

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
What is the time target for "Analyze course"? NFR-3 says "about 2 minutes", but with one run per lecture (BR-U5-10.2) and about 4 seconds per model call, a 10-lecture course needs roughly 20-40 seconds per lecture.

A) Target **about 5 minutes for a 10-lecture course** at demo scale, lectures run one after another; checked by a timed manual run at CP5 recorded in `audit.md`. NFR-3 is updated at U5's carry-back to say so **(Recommended: honest about the sequential design, and safer on the free tier than running lectures in parallel)**

B) Keep about 2 minutes by running up to 3 lectures at the same time (higher risk of free-tier rate-limit errors, which stop the analysis)

C) Keep about 2 minutes by lowering the per-lecture caps to 4 steps and 6 tool calls and at most 2 topics

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
What page-time and data-size targets should the Chat and Coverage pages meet?

A) Chat page, thread page, Coverage page and the candidate Endorse response each respond in **under 1 second** locally at demo scale: 25 lectures, about 200 notes, 50 conflicts, and per user 50 threads of up to 50 messages. No limit on how many threads or messages a user keeps **(Recommended: matches NFR-3's page target and U4-PERF-8; demo-scale data stays small)**

B) The same, but cap each thread at 50 messages and ask the user to start a new conversation after that

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Reliability

## Question 7
Should "Analyze course" pace its model calls to avoid free-tier rate limits?

A) No pause; U2's retries with backoff already handle 429 errors, and a failure keeps finished lectures and offers Retry (BR-U5-12) **(Recommended: no added waiting in the normal case, and the retry path already exists)**

B) Wait 2 seconds between lectures

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
Should the chat limit how often one user can ask questions? (In the local demo, everyone shares the key of the teammate running the app.)

A) No limit; the question box is disabled while an answer is loading (BR-U5-1.2), so one browser tab sends one question at a time **(Recommended: local demo with a handful of users; a limit adds code and blocks honest use)**

B) At most 10 questions per user per minute, with a message when exceeded

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Maintainability and Testing

## Question 9
How should U5 be checked with the live model before its pull request (besides the regular tests)?

A) A **manual CP5 live check** by the driver, recorded in `audit.md`: at least 5 chat questions on the demo course (including one not covered and one partly covered) with their times, outcomes and citation counts; one Analyze course run with its time and conflicts found; findings fixed through the workflow before the pull request (same approach as U4's CP4 check) **(Recommended: catches prompt problems the fake model can't, before the team relies on U5)**

B) Only the evaluation harness run (BR-U5-15), no separate manual check

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
How many Hypothesis examples should U5's property tests use?

A) The project profiles: **100 locally (`dev`) and 200 in CI (`ci`)**, with a fixed seed in CI, for all of P-U5-1 to P-U5-12 **(Recommended: the same settings as U1-U4; U5's properties are cheap pure functions)**

B) 500 examples for the chat-outcome and citation-numbering properties (as U4 did for its citation validator), the profile defaults for the rest

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 11
What should happen to the evaluation reports written to `reports/`?

A) `reports/` is git-ignored, except reports the team chooses to keep: the team commits the final evaluation report they cite in the presentation, by name **(Recommended: keeps trial runs out of the repository while graders can still see the evidence)**

B) Commit every report

C) Never commit reports

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 12
How should the two scripts behave on the free tier?

A) `generate_planted_set.py` and `evaluate.py` make their model calls one at a time, print progress after each step ("Generated 7 of 31: note_week3_alex.md"), and use U2's normal timeout and retries. No time target; the evaluation report records each step's time **(Recommended: simple, uses the existing retry policy, and the report already measures time)**

B) Run several generation calls at once to finish faster

C) Other (please describe after [Answer]: tag below)

[Answer]: A
