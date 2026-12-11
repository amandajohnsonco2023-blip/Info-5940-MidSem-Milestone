# U4 Agent Core and Study Guides: NFR Design Plan

**Stage**: CONSTRUCTION - NFR Design (unit U4)
**Unit**: U4 Agent Core and Study Guides (C10 Agent Core, C12 Study Guides, `app/coverage/gaps.py`)
**Owner (driver)**: Ram Vaidya
**Inputs**: approved U4 `nfr-requirements.md` and `tech-stack-decisions.md`; approved U4 functional design; U1 and U2 `nfr-design-patterns.md` and `logical-components.md`; U3 code (`app/conflicts/service.py` commits its own writes)
**Extensions**: Property-Based Testing enabled (full). Security Baseline and Resiliency Baseline disabled.

**Already decided (not asked again):**
- U1's patterns apply unchanged: R1 job executor (`JobRunner`, 4 workers), R3 no automatic job retries, R4 startup recovery, R5 one commit per use case, S3 HTMX error display, S4 redacting log filter, T1 injectable clock and settings, T3 inline jobs in tests.
- U2's patterns apply unchanged: UR1 short transactions around slow calls, UR3 model-call retries, US4 content never becomes instructions or markup, US5 metadata-only logging, one presenter for names.
- U4 NFR Requirements: caps and time budget, 60 s timeout, no extra concurrency limit, logging without tool arguments, 500 examples for the citation-validator properties.
- U3's `ConflictService.compare` already commits its own writes in a short transaction.

**Size facts used below:** passages are at most 1,000 characters (`CHUNK_MAX_CHARS`). A 10-lecture guide may make up to 40 tool calls; if most were searches of 8 passages, the conversation would carry up to about 300,000 characters (about 75,000 tokens), and the whole conversation is sent again on every step.

---

## Part A: Plan Steps

- [x] Step 1: Analyze the approved NFR requirements and tech stack decisions for U4
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed) - 11 answers collected 2026-12-09 (all A except Q4: B); one follow-up on how trimming works in `u4-agent-core-and-study-guides-nfr-design-clarification-questions.md`, answered A (always on, last 10 tool calls, only search results trimmed)
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u4-agent-core-and-study-guides/nfr-design/`
  - [x] `nfr-design-patterns.md`: resilience (transactions during a run, final save guard, save conflicts), performance (conversation size, tool-call order, indexes, page queries), security (acting viewer, prompt and rendering safety), testability, with traceability to U4-x requirements
  - [x] `logical-components.md`: U4 modules, how the agent gets the model client and services, wiring into the app (router, delete hook, settings), key interactions, test doubles, extension compliance
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval - approved 2026-12-09 by Ram Vaidya
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Put the letter after each `[Answer]:` tag, with a short reason if you like. Choose the last option (Other) and describe your own answer if no option fits. Options marked **(Recommended)** are the AI's suggestion, not a default.

### Resilience

## Question 1
A guide run lasts minutes. How should it use database sessions while it runs?

A) Never keep a transaction open across a model call (U2 UR1): each tool reads in a short transaction, `compare_passages` commits through U3 as it does now, job events commit between tools, and the version is saved in one final transaction **(Recommended: SQLite allows one writer at a time)**

B) One session and transaction for the whole run

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
When a run finishes, its guide may have changed: it may have been deleted (clarification 4), or deleted and then started again by someone else, so a newer job now owns `active_job_id`. How should the final save behave?

A) Always save the result as a new version of the guide found (or re-created) by scope key; clear `active_job_id` only if it still points at this job, so a newer running job keeps its progress panel **(Recommended: both results are valid guides, and nothing newer is overwritten)**

B) Save only if `active_job_id` still points at this job; otherwise drop the result and log it

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Two writes can collide on a unique rule: two people starting the same new guide (unique course and scope key) and two versions saved at once (unique guide and number). How should these be handled?

A) Use U1's `run_with_rerun` for "find or create the guide" and for the final save, as U1-U3 do for unique rules (at most 3 attempts, then the usual conflict message) **(Recommended)**

B) Lock with a database transaction mode instead

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Performance

## Question 4
The whole conversation is sent again on every step, and the free tier limits tokens per minute. How should U4 keep it small?

A) Show each passage's full text only the first time in a run; later searches that return it again list it as "P12 (already shown above)" with its source title. No other trimming **(Recommended: repeated searches are common and this needs no summarizing)**

B) As A, and also drop the text of tool results older than the last 10 tool calls

C) No trimming; send everything every time

D) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 5
When one model turn asks for several tool calls, how should they run?

A) One after another, in the order given **(Recommended: SQLite writes, U3's compare calls and the rate limit all favor one at a time, and progress messages stay in order)**

B) Read-only tools in parallel threads, writing tools one at a time

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
Which indexes and query shapes should the guide pages use?

A) Unique indexes `guides(course_id, scope_key)` and `guide_versions(guide_id, number)`; plain indexes `guide_citations(version_id)` (version page) and `guide_citations(source_id)` (the delete-a-note hook). The Guides page loads each guide's latest version and version count in one grouped query; the version page loads all cited sources and their uploaders in one query and U3's trust badges in one call **(Recommended: one index per query the pages run; no N+1 queries)**

B) Only the unique indexes; no extra query work at demo scale

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Security

## Question 7
How should the "acting viewer" (a course student who is not any uploader, BR-U4-2.2) be built?

A) An in-memory `CourseContext` with the real course, the role `student`, and a placeholder user that is never saved and whose ID (0) matches no real user. It is created only inside `GuideService.generate` and never used for anything shown to people **(Recommended: no fake account in the database, and `present_source` already treats non-uploaders as anonymous readers)**

B) A real "Study guide agent" user account added to each course as a student

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
Who is recorded as the actor when the agent's `compare_passages` stores a conflict through U3?

A) Nobody: U3 stores conflicts by course and topic only, so the acting viewer is never saved; job events and the version's `requester_id` record who asked for the guide **(Recommended: matches U3's current code)**

B) Add a "found by" column to U3's conflicts pointing at the requester

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Logical Components

## Question 9
How should U4's code be laid out?

A) `app/agent/` (`runner.py`, `registry.py`, `tools/` with one module per tool group, `profiles.py`, `prompts.py`, `citations.py`, `limits.py`, `errors.py`); `app/guides/` (`models.py`, `service.py`, `assembly.py`, `compare.py`, `scopes.py`, `views.py`, `routes.py`, `templates/guides/`); `app/coverage/gaps.py` **(Recommended: same shape as U2 and U3; the agent core has no guide-specific code, so U5 reuses it)**

B) Everything in one `app/guides/` package

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
How should the agent get the model client and the U1-U3 services?

A) `GuideService.generate` opens its own session (as U2's jobs do), builds the services and the model client from `app.state`, and passes them in a `ToolContext`; tools call services only through it. Tests pass a `FakeModelClient` and the test session the same way **(Recommended: one place builds dependencies; matches U2's job wiring)**

B) Tools import and build the services themselves

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 11
Where should the prompts live?

A) Python string constants in `app/agent/prompts.py`, with tests that check the key rules are present (precedence order, marker format, "no HTML", "no names", `CONTENT_RULE`) **(Recommended: no file loading, easy to review in diffs)**

B) Text files in `app/agent/prompts/` loaded at startup

C) Other (please describe after [Answer]: tag below)

[Answer]: A
