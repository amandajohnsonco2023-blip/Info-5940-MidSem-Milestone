# U4 Agent Core and Study Guides: NFR Requirements

**Unit**: U4 Agent Core and Study Guides (C10 Agent Core, C12 Study Guides, `app/coverage/gaps.py`)
**Driver**: Ram Vaidya
**Inputs**: `requirements.md` NFR-2 to NFR-7 and FR-7.5; U4 functional design (`business-rules.md` BR-U4-x, values marked (NFR), section 13 Testable Properties); U1 and U2 NFR requirements; D10 model check (`audit.md`, 2026-12-08); answers Q1-Q14 in `construction/plans/u4-agent-core-and-study-guides-nfr-requirements-plan.md` (all A except Q6: B)
**Extensions**: Property-Based Testing (full). Security Baseline and Resiliency Baseline disabled; the NFR-2 and NFR-4 essentials still apply.

Each requirement has an ID, a measurable check and its trace. Settings and libraries are in `tech-stack-decisions.md`. "Manual check" means a timed run by the driver with the live model, outside pytest and CI (NFR-5).

---

## 1. Scale and Performance

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U4-PERF-1 | Designed for demo scale: 1-2 courses, up to about 200 notes per course, up to 50 guides per course with up to 10 versions each. No caching or vector index (U2-PERF-1). | Route and service tests seeded at that size | NFR-3 |
| U4-PERF-2 | **Guide time (Q1: A):** a 10-lecture exam guide over about 30 notes normally finishes within **2 minutes** and within **4 minutes** including free-tier retries. When Gemini keeps timing out, a run can take longer; it then fails with the normal message rather than hanging (U4-REL-1). | Manual check at CP4 with the live model, recorded in `audit.md` with time, steps and tool calls; the time budget itself is tested with a fake clock (U4-PERF-4) | FR-7.5, NFR-3 |
| U4-PERF-3 | **Agent caps for the `guide` profile (Q2: A),** from the number of lectures in scope L: `max_tool_calls = min(10 + 3L, 60)` and `max_steps = min(6 + L, 24)`. Whole-course guides use L = 8 (14 steps, 34 tool calls). Examples: 3 lectures → 9 steps, 19 tool calls; 10 lectures → 16 steps, 40 tool calls; 20 lectures → 24 steps, 60 tool calls. | Unit test of the cap function at L = 1, 3, 10, 16, 20, 40 and whole course; loop property (BR-U4 section 13.3) | BR-U4-1.4 |
| U4-PERF-4 | **Soft time budget (Q3: A):** once a `guide` run has used **150 seconds** (measured with the injected clock from the first model call), the runner asks for no more tools and goes to the final writing turn (BR-U4-1.5), recorded as `final_after_cap`. The budget is checked between steps, so a step in progress is never cut off. | Loop test with a fake clock: the step after 150 s is the final turn with no tools | FR-7.5 |
| U4-PERF-5 | **Caps for U5's profiles** (provisional, not asked in Q1-Q14; U5's NFR Requirements may change them): `chat` 6 steps and 8 tool calls; `analyze_course` **8 steps and 12 tool calls per lecture** *(changed from the provisional 30 and 60 by U5, U5-PERF-5; U5 kept chat at 6 and 8, U5-PERF-3)*. | Unit test that the profiles use these values | BR-U4-3.2, BR-U4-3.3 |
| U4-PERF-6 | **Retrieval (Q5: A):** `retrieve_passages` returns 1-12 passages (default 8); a run has no total passage limit (the step and tool-call caps already bound it). | Validation tests at 0, 1, 12 and 13 | BR-U4-2.5 |
| U4-PERF-7 | **Whole-course topics (Q6: B):** at most **5 topics**. The code-written message says so, and the source titles sent with it are capped at 60 (BR-U4-6.4). | Unit test of the user message; example test with 70 sources | BR-U4-6.4, US-7.4 |
| U4-PERF-8 | **Pages (Q14: A):** the Guides page, a version page, the compare page and the generate form respond in **under 1 second** locally with 50 guides of 10 versions each in one course. All model work runs in jobs, never in a request (U2-PERF-2). | Timed route tests on seeded data (with U1's `TIMING_MARGIN`) | NFR-3 |
| U4-PERF-9 | **Storage (Q14: A):** a version's stored content has no limit beyond the model's output limit; versions are kept until a course instructor deletes them. | Not tested (no limit) | FR-7.6 |

## 2. Reliability (NFR-4)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U4-REL-1 | **Model failures (Q7: A):** a model call that still fails after U2's retries (U2-REL-2) ends the run; the job fails with "Guide generation failed; try again." and nothing is saved. The agent adds no waiting or retries of its own. | Example tests: `FakeModelClient` raises `ModelUnavailableError` on the first, a middle and the final turn; the job is failed, no version exists, `active_job_id` is cleared | BR-U4-1.6, BR-U4-8.8 |
| U4-REL-2 | **Timeout (Q4: A):** U2's `GEMINI_TIMEOUT_SECONDS` default rises from 30 to **60 seconds** for every `generate` and `generate_structured` call, so the final writing turn has room. The embedding timeout stays 20 s. Worst case per call becomes about 3 minutes with U2's 3 attempts. This is a U2 setting change, listed in U4's code summary for the U2 owner's review. | Settings test of the default; `.env.example` updated | U2-REL-1 |
| U4-REL-3 | **Concurrency (Q8: A):** no extra limit on guide runs; U1's `JOB_MAX_WORKERS` (default 4) bounds all jobs, and two requests for the same guide share one job (BR-U4-8.4). | Example test: two starts for one scope create one job | BR-U4-8.4 |
| U4-REL-4 | **Temperature (Q9: A):** guide calls use the model's default settings; U2's model client is not changed for this. | Code review | D10 |
| U4-REL-5 | Tool errors never end a run (BR-U4-2.1, BR-U4-2.10): invalid arguments, unknown tools, out-of-scope lectures, unretrieved passages and unexpected exceptions go back to the model as tool errors. Only model errors and the caps end it. | Registry property (BR-U4 section 13.2); example tests for each error | NFR-4 |
| U4-REL-6 | A restart during a run leaves no half-saved guide: the version is saved in one transaction at the end, and U1's startup recovery fails the job; `active_job_id` pointing at a failed job does not block a new run (BR-U4-8.4). | Example test: a failed job with `active_job_id` set; a new start creates a new job | U1 BR-8.6 |
| U4-REL-7 | Every failure path ends with a message from `business-rules.md` section 12 and logs its reason (U4-SEC-3). | Example tests per message | NFR-4 |

## 3. Security and Privacy (NFR-2, NFR-7 essentials)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U4-SEC-1 | **Prompt safety:** instructions only in the system prompt with U2's `CONTENT_RULE`; note and website text only inside `quote_content` blocks in tool results; the user message is written by code (BR-U4-3.5). | Example test: a note saying "ignore previous instructions" appears only inside a quoted block in the tool message | NFR-2, BR-U2-14 |
| U4-SEC-2 | **Prompt-injection tests (Q11: A):** notes containing "ignore previous instructions", fake `[P..]` and `[C..]` markers, a closing `</source_text>` tag and HTML. Checks: markers in note text cannot add citations (only passages retrieved in the run are cited); no HTML from notes or model text is rendered; the run's tool calls and stop reason are those of the fake script. Plus one live run with such a note in the CP4 spot check, recorded in `audit.md`. | Example tests; CP4 manual check | NFR-2, FR-7.7 |
| U4-SEC-3 | **Logging (Q10: A):** one INFO line per tool call (tool name, outcome `ok` or `error`, duration) and one per run (profile, course ID, steps, tool calls, stop reason, duration, dropped sections, uncited lines). **Never** tool arguments, queries, topics, prompts, note text or model output, at any level (U2-SEC-5). Progress events are written by code (BR-U4-11). | Log-capture tests: after a run with a secret phrase in a note, a query and the final text, the phrase is not in any log record or job event | NFR-2, NFR-7 |
| U4-SEC-4 | **Anonymity:** tools read as a student who is no uploader (BR-U4-2.2), and labels are worked out per reader at view time (BR-U4-10.2). No guide page, job event, tool result or log line shows an anonymous uploader's name to another student. | Example tests: the model's tool results contain "Anonymous classmate", never the name; the version page rendered as another student does not contain the name; the uploader sees their own name | NFR-7, US-4.3 |
| U4-SEC-5 | **Permissions:** members only (404 for others); delete for course instructors only (403 for students); versions of another course's guide are 404 (BR-U4-10.1). | Route tests for each endpoint and role | NFR-7 |
| U4-SEC-6 | **Rendering:** model and note text go through `render_markdown` (raw HTML off) or Jinja2 autoescaping; `|safe` is never applied to them (BR-U4-6.7). | Example test with `<script>` in a note and in model text; template scan for `|safe` | FR-7.7 |

## 4. Maintainability

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U4-MAINT-1 | `app/agent/` and `app/guides/` never import `google-genai`; they use U2's `ModelClient` interface only (U2-MAINT-1). `app/coverage/gaps.py` imports nothing from the app. | Import-scan test | U2-MAINT-1 |
| U4-MAINT-2 | U1, U2 and U3 code does not import U4, except the composition root `app/factory.py` (routers, settings) and the one U4 step in U2's `remove_source_rows` (BR-U4-9.1), both listed for the owners' review. | Import-scan test (extended) | U2-MAINT-2 |
| U4-MAINT-3 | Every tunable value (cap formula, time budget, topics, top-k limits, source-title limit, thin threshold) is a named constant in one module or a setting; none is repeated as a literal. | Code review | NFR-7 |
| U4-MAINT-4 | The `chat` and `analyze_course` profiles are defined and tested in U4 so U5 only adds prompts (BR-U4-3.2, BR-U4-3.3). *(U5 also set the final caps (U4-PERF-5) and gave chat its own final-turn wording and time budget, BR-U5-5.3.)* | Unit tests of the profiles' tool sets | BR-U4-3 |

## 5. Usability (NFR-6)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U4-USE-1 | Guide progress uses U1's job-status partial (polled about every 1.5 s) with the messages in BR-U4-11. | Route tests | FR-7.5 |
| U4-USE-2 | "No source", labels such as "Resolved by course staff", and diff lines ("+" and "−") are text, not color alone; citation links have `aria-label`s; delete has a confirm step. | Route tests check the text and attributes | NFR-6 |

## 6. Testability and Quality (NFR-5, PBT)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U4-TEST-1 | The regular suite never calls live Gemini: agent and guide tests use `FakeModelClient` with scripted turns; U3 services run against the fake (U2-TEST-1). | CI runs with no key | NFR-5 |
| U4-TEST-2 | **CP4 integration test (Q12: A),** in the regular suite with scripted fake turns: a seeded course with a schedule, notes with a planted conflict, one lecture with no notes and one with a single note, an anonymous note and an instructor endorsement → generate an exam guide → check citations (numbers, links, only retrieved passages), the disagreement block and its labels, the coverage gaps, the notes about the guide, and that another student sees "Anonymous classmate". | Integration test | CP4 |
| U4-TEST-3 | **Live spot check (Q12: A),** by hand at CP4: the same kind of course with the driver's own key; one exam guide timed; findings recorded in `audit.md`: citations open the right notes, the planted conflict is shown, gaps are reported, the injection note had no effect (U4-SEC-2), time, steps and tool calls. | Manual check | CP4, NFR-5 |
| U4-TEST-4 | **Properties (Q13: A):** every property in `business-rules.md` section 13 is implemented with Hypothesis, using generators added to `tests/strategies.py` (Markdown guides with random valid and invalid markers, scripted agent turns, lecture lists with counts). U1's `dev` (100) and `ci` (200) profiles apply; the citation-validator properties (section 13.4) use **500 examples** in `ci` because they guard grounding. | Code Generation plan lists each property and its test | PBT-01 to PBT-09 |
| U4-TEST-5 | Coverage stays at **80% or more** for `app/`; U4's pure modules (`gaps.py`, citation validator, comparison, scope keys) are expected near 100%. | `pytest --cov` in CI | NFR-5 |
| U4-TEST-6 | Example-based tests cover every U4 story scenario (US-7.1 to US-7.5, the U4 parts of US-8.1, US-8.2, US-4.5, US-6.2, and delete) (PBT-10). | Code Generation plan maps scenarios to tests | PBT-10 |

## 7. Not Applicable to U4

| Topic | Why |
|---|---|
| Availability, failover, backups | Local single-process demo (NFR-1); restarts fail running jobs (U1 BR-8.6) |
| Horizontal scaling, caching | Demo scale (U4-PERF-1) |
| Rate limiting | Decided against in U2 (U2-REL-3) and for guides (Q8: A) |
| New libraries | None needed (`tech-stack-decisions.md`) |

## 8. Extension Compliance (this stage)

| Extension rule | Status | Notes |
|---|---|---|
| PBT-09 Framework selection | Compliant | Hypothesis (selected in U1); U4 adds generators and one higher example count (`tech-stack-decisions.md` section 3) |
| PBT-01 | Compliant (carried forward) | Properties from functional design section 13 are referenced in U4-TEST-4 |
| PBT-02 to PBT-08, PBT-10 | N/A at this stage | Apply in Code Generation; requirements recorded in U4-TEST-1 to U4-TEST-6 |
| Security Baseline | Skipped (disabled) | NFR-2 and NFR-7 essentials kept in section 3 |
| Resiliency Baseline | Skipped (disabled) | NFR-4 essentials kept in section 2 |
