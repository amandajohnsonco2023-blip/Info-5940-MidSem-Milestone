# U4 Agent Core and Study Guides: NFR Requirements Plan

**Stage**: CONSTRUCTION - NFR Requirements (unit U4)
**Unit**: U4 Agent Core and Study Guides (C10 Agent Core, C12 Study Guides, `app/coverage/gaps.py`)
**Owner (driver)**: Ram Vaidya
**Inputs**: approved functional design in `construction/u4-agent-core-and-study-guides/functional-design/` (values marked **(NFR)** in `business-rules.md`); `requirements.md` NFR-2 to NFR-7 and FR-7.5; U1 and U2 `nfr-requirements.md` and `tech-stack-decisions.md`; the D10 model check (`audit.md`, 2026-12-08)
**Extensions**: Property-Based Testing enabled (full). At this stage PBT-09 applies (framework already selected in U1: Hypothesis); U4 adds its generators. Security Baseline and Resiliency Baseline disabled (NFR-2 and NFR-4 essentials still apply).

**Already decided (not asked again):**
- Tech stack from U1 and U2: Python 3.12, FastAPI, SQLModel and SQLite, Jinja2 and HTMX, Pydantic, markdown-it-py, `google-genai`, pytest, Hypothesis (profiles `dev` 100 examples, `ci` 200). U4 needs **no new library**: version comparison uses Python's standard `difflib`.
- Model: `gemini-3.5-flash-lite` for every agent turn, `gemini-embedding-001` for queries (D10).
- U2's model client: 30 s timeout per `generate` call (`GEMINI_TIMEOUT_SECONDS`), at most 3 attempts with backoff for 429, 5xx and timeouts (worst case about 1.5 minutes per call), no client-side rate limiter, each teammate's own free-tier key (U2-REL-1 to U2-REL-3, U2-SEC-8).
- U2's logging rule: never log prompt text, note or website text, model output or the key (U2-SEC-5).
- U1 jobs: up to `JOB_MAX_WORKERS` (4) jobs at once; progress polled about every 1.5 s; interrupted jobs are failed at startup.
- Pages respond in under 1 second locally; model work runs only in jobs (U1, U2-PERF-2).
- The regular test suite never calls live Gemini; tests use `FakeModelClient` (U2-TEST-1).

**D10 measurements used below:** one function-calling call took about 4 s; one structured-output call (used by `compare_passages`) 0.7-4.8 s; one embedding request 0.2 s. During U2's live import, 8 of 26 website pages were left "Indexing pending" because of free-tier rate limits (`audit.md`, 2026-12-08).

---

## Part A: Plan Steps

- [x] Step 1: Analyze the approved functional design and the NFRs that apply to U4
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed) - 14 answers collected 2026-12-09 (all A except Q6: B); no ambiguities, no follow-ups
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u4-agent-core-and-study-guides/nfr-requirements/`
  - [x] `nfr-requirements.md`: U4 performance (guide time, agent caps, page times), reliability (model failures, caps, timeouts during a run), security (prompt safety, anonymity, citation forging, permissions), scalability within demo scale, maintainability, testability (fakes, property tests, CP4 integration test, live spot check) and usability, each measurable and traced to NFR-x and BR-U4-x
  - [x] `tech-stack-decisions.md`: settings added by U4 (caps, time budget, thin threshold, topics), any change to U2 settings, test tooling (scripted fake turns, Markdown-with-markers generators, Hypothesis use for PBT-08 and PBT-09)
- [x] Step 7: Present completion message (with PBT compliance summary)
- [x] Step 8: Wait for explicit approval - approved 2026-12-09 by Ram Vaidya
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Answer each question by putting a letter after its `[Answer]:` tag, with a short reason if you like. If no option fits, choose the last option (Other) and describe your answer. Options marked **(Recommended)** are the AI's suggestion, not a default.

### Performance and Agent Limits

## Question 1
What is the guide time target (FR-7.5: "about 2 minutes at demo scale"), and how is it checked?

A) A 10-lecture guide over about 30 notes normally finishes within **2 minutes** and always within **4 minutes** (rate-limit retries included), checked by a timed manual run with the live model at CP4 and recorded in `audit.md` **(Recommended: free-tier retries alone can add a minute)**

B) Always within 2 minutes, checked the same way

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
How should the agent's step and tool-call caps be set for the `guide` profile (BR-U4-1.4)?

A) Scaled to the scope: `max_tool_calls = min(10 + 3 × lectures, 60)` and `max_steps = min(6 + lectures, 24)`; whole-course guides use the values for 8 lectures. A 10-lecture guide gets 40 tool calls and 16 steps **(Recommended: big exams get enough evidence; at about 4 s per step, 16 steps fit the time target)**

B) Fixed: 12 steps and 30 tool calls for every guide

C) Fixed but larger: 24 steps and 60 tool calls

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Should a guide run also have a time budget, besides the caps?

A) Yes, a soft budget of **150 seconds**: once it passes, the runner stops asking for tools and goes to the final writing turn (BR-U4-1.5), so slow runs still finish near the target **(Recommended)**

B) No; the caps are enough

C) A hard limit: the job fails once it passes 4 minutes

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
U2's 30-second timeout per model call (`GEMINI_TIMEOUT_SECONDS`) may be too short for the final turn, where the model writes the whole guide. What should U4 do?

A) Raise the default of `GEMINI_TIMEOUT_SECONDS` to **60 seconds** for every call (a U2 setting change, listed for the U2 owner's review) **(Recommended: simple; other calls finish long before it)**

B) Keep 30 seconds for every call, and add a separate, longer timeout only for the final writing turn (a small change to U2's model client)

C) Keep 30 seconds everywhere and tell the model to keep guides short

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
How many passages can one `retrieve_passages` call return, and should a run have a total limit?

A) Up to 12 per call (default 8), as in the functional design, and no total limit: the model's context is large, and the caps already limit calls **(Recommended)**

B) Up to 12 per call, plus a total of 120 passages per run; later calls get the tool error "Retrieval budget used up"

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
How many topics may a whole-course guide have (BR-U4-6.4, provisionally 8)?

A) Up to 8 **(Recommended: fits the caps and the time target)**

B) Up to 5

C) Up to 12

D) Other (please describe after [Answer]: tag below)

[Answer]: B

### Reliability

## Question 7
What should happen when a model call fails during a guide run after U2's retries (for example, the free-tier rate limit)?

A) The guide fails with "Guide generation failed; try again." and nothing is saved, as in the functional design; the agent adds no extra waiting **(Recommended: matches U2's "retries only" decision)**

B) The agent loop waits up to 60 seconds more and tries that step once again before failing

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
Should guide runs be limited when several are started at once (they are not exclusive per course, U1 BR-8.4)?

A) No extra limit: U1's `JOB_MAX_WORKERS` (4) bounds all jobs, and each teammate has their own key **(Recommended: same as U2's decision against rate limiters)**

B) At most one running guide per course; other requests wait in the queue

C) At most one running guide per person

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
Should guide calls set a lower model temperature for steadier output?

A) No; keep the model's defaults, so U2's model client does not change **(Recommended)**

B) Yes; add an optional temperature setting to U2's model client and use a low value for guides

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Security and Privacy

## Question 10
What should U4 log about agent runs (U2-SEC-5 already forbids prompts, note text, model output and keys)?

A) One INFO line per tool call (tool name, outcome, duration) and one per run (profile, course ID, steps, tool calls, stop reason, duration, dropped sections, uncited lines). Never tool arguments, because queries and topics are model text that can quote notes **(Recommended)**

B) As A, and also tool arguments at DEBUG level

C) One line per run only

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 11
How should the guide's protection against prompt injection be checked?

A) Example tests with notes containing "ignore previous instructions", fake `[P..]` and `[C..]` markers, a closing `</source_text>` tag and HTML, checking that markers can only cite passages retrieved in the run, no HTML is rendered, and the run's behavior is unchanged; plus one live run with such a note during the CP4 spot check **(Recommended)**

B) The example tests only

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Testability

## Question 12
How should the CP4 integration test and the live spot check be set up?

A) Integration test (in the regular suite, with `FakeModelClient` scripted turns): seeded course with a schedule, notes with a planted conflict, a planted missing and thin lecture, an anonymous note and an instructor endorsement → generate an exam guide → checks citations, disagreement labels, coverage gaps, notes and anonymity. Live spot check (by hand, at CP4): the same kind of course with the driver's key, timed, with the findings (citations correct, conflict shown, gaps reported, time, steps, tool calls) in `audit.md` **(Recommended: matches the CP4 definition)**

B) The integration test only; the spot check just confirms a guide appears

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 13
How should Hypothesis be used for U4's properties (PBT-08, PBT-09)?

A) U1's `dev` and `ci` profiles; shared generators added to `tests/strategies.py` for Markdown guides with random valid and invalid markers, scripted agent turns, and lecture lists with counts; the citation-validator properties run with 500 examples in `ci` because they guard grounding **(Recommended)**

B) U1's profiles for everything, with no extra examples

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Pages and Storage

## Question 14
How fast should guide pages be, and how large can a saved version be?

A) The Guides page, a version page and the compare page respond in **under 1 second** locally with 50 guides of 10 versions each; a version's stored text is not limited beyond the model's output limit, and versions are kept until deleted **(Recommended: demo scale)**

B) Same page times, plus a cap of 100,000 characters per stored version (longer output fails generation)

C) Other (please describe after [Answer]: tag below)

[Answer]: A
