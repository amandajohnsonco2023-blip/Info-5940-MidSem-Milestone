# U4 Agent Core and Study Guides: NFR Design Patterns

**Unit**: U4 Agent Core and Study Guides (C10 Agent Core, C12 Study Guides, `app/coverage/gaps.py`)
**Driver**: Ram Vaidya
**Inputs**: U4 `nfr-requirements.md` (U4-x IDs) and `tech-stack-decisions.md`; U4 functional design (BR-U4-x); answers Q1-Q11 in `construction/plans/u4-agent-core-and-study-guides-nfr-design-plan.md` (all A except Q4: B) and clarification 1 (A) in `u4-agent-core-and-study-guides-nfr-design-clarification-questions.md`
**Related**: [`logical-components.md`](logical-components.md)

**Carried over unchanged:**
- **From U1:** R1 job executor, R3 no automatic job retries, R4 startup recovery, R5 one commit per use case, S3 HTMX error display, S4 redacting log filter, T1 injectable clock and settings, T3 inline jobs in tests.
- **From U2:** UR1 short transactions around slow calls, UR3 model-call retries, US3 one presenter for names, US4 content never becomes instructions or markup, US5 metadata-only logging.

---

## 1. Resilience Patterns

### AR1. Short transactions during a run (Q1: A; U4-REL-6)
- The job worker gives the work function a fresh session (U1 `JobRunner`). No transaction stays open across a model call.
- Read-only tools (outline, sources, search, weights, resolved conflicts, gaps) read and then end their transaction before returning.
- `compare_passages` writes through U3's `ConflictService.compare`, which commits its own short transaction (already true in U3).
- Job events are committed between tool calls (U1 D2).
- The guide version is written in one final transaction (BR-U4-8.6). A failure before that leaves only U3's committed conflicts, which are valid on their own.

### AR2. Final-save guard (Q2: A; BR-U4-8.6, BR-U4-8.7)
- The work function carries the scope key, not the guide ID. In the final transaction it finds the guide by (course, scope key), or re-creates it if it was deleted, and always saves the result as a new version.
- `active_job_id` is cleared **only if it still equals this job's ID**. If someone deleted the guide and started it again, the newer job keeps its progress panel, and both results become versions.
- On failure the same rule applies: clear `active_job_id` only if it points at this job.

### AR3. Rerun on unique-rule collisions (Q3: A)
- "Find or create the guide" (unique course and scope key) and the final save (unique guide and version number; the number is `max(number) + 1`) both run through U1's `run_with_rerun`: at most 3 attempts, then the usual conflict message.
- A double-click on Generate therefore either creates one guide and one job or shows the running job (BR-U4-8.4).

### AR4. Contained tool errors (U4-REL-5; BR-U4-2.1, BR-U4-2.10)
- `ToolRegistry.call` is the only place tools run. It catches validation errors, `ValidationFailed`, `NotFound` and unexpected exceptions and turns them into tool errors after rolling back the session.
- Only `ModelUnavailableError` and `ModelOutputError` are re-raised; they end the run and fail the job (U4-REL-1). The agent adds no retries of its own; U2's client already retries (UR3).

### AR5. Bounded runs (U4-PERF-3, U4-PERF-4; BR-U4-1.4, BR-U4-1.5)
- Before each step, the runner checks three limits: steps used, tool calls used, and time since the first model call (injected clock) against `GUIDE_TIME_BUDGET_SECONDS`.
- Any limit reached leads to the single final turn with no tools. The time limit is checked between steps, so a call in progress is never cut off; the 60 s client timeout (U4-REL-2) bounds each call.

### AR6. Restart safety (U4-REL-6)
- U1's startup recovery fails interrupted jobs. A guide whose `active_job_id` points at a failed job is treated as not running (BR-U4-8.4), so no cleanup step is needed in U4.

## 2. Scalability Patterns

- Demo scale only (U4-PERF-1). Guide runs share U1's `JOB_MAX_WORKERS` (4) with every other job (Q8 of NFR Requirements: A); two requests for the same scope share one job (AR3).
- Nothing is cached between runs; each run builds its own `RunState`.

## 3. Performance Patterns

### AP1. Small conversations (Q4: B; clarification 1: A)
The runner keeps the full tool results in `RunState` and **rebuilds the tool messages it sends on each step**. Model turns are never changed, so their `ToolCall.signature`s are sent back exactly as received (U2 CD17).

1. **Each passage once:** a `retrieve_passages` result shows a passage's full text only if that text is not already visible in the conversation. Otherwise the entry is "P12 (already shown above)" with its source title.
2. **Trimming, always on:** only the **last 10 tool calls** (constant `KEEP_RECENT_TOOL_RESULTS = 10`) keep their full `retrieve_passages` text. Older `retrieve_passages` results are sent as their passage IDs and source titles with "(text removed to save space; search again to see it)". Results of the other tools are small and are always sent in full.
3. **Searching again:** if a passage's text has been removed, the next search that returns it shows its full text again (rule 1 counts only text still visible).
4. **Citations are unaffected:** a passage stays citable once retrieved (`run.retrieved`), whether or not its text is still visible (BR-U4-4.2).
5. **The guide prompt** tells the model that older search text is removed and that it can search again before writing about a lecture.
6. **Known trade-off:** sections for lectures searched early may be thinner. The CP4 live spot check records "No source" lines and dropped sections (U4-TEST-3).

### AP2. Tool calls one at a time (Q5: A)
- Tool calls in one turn run sequentially in the order given. This keeps SQLite writes and U3's compare calls serialized, spaces requests to Gemini, and keeps progress messages in order.

### AP3. Indexes and page queries (Q6: A; U4-PERF-8)

| Index | Kind | Used by |
|---|---|---|
| `guides(course_id, scope_key)` | Unique | Find or create; Guides page |
| `guide_versions(guide_id, number)` | Unique | Next number; version list |
| `guide_citations(version_id)` | Plain | Version page |
| `guide_citations(source_id)` | Plain | Delete-a-note hook (BR-U4-9.1) |

- **Guides page:** one grouped query returns each guide with its latest version (number, date) and version count; a second query finds active jobs.
- **Version page:** load the version and its citations; collect every source ID from citations and disagreement snapshots; load those sources with their uploaders in **one** query; call U3 `trust_summaries` **once** for all of them. No per-citation queries.
- **Compare page:** loads two versions; the diff runs in memory (`difflib`).

## 4. Security Patterns

### AS1. In-memory acting viewer (Q7: A; U4-SEC-4; BR-U4-2.2)
- `GuideService.generate` builds an in-memory `CourseContext(course, user=<unsaved placeholder with id 0>, role=student)`.
- ID 0 matches no real user (IDs start at 1), so `present_source` treats every anonymous note as written by someone else and gives "Anonymous classmate".
- The acting context is used only for tools. It is never stored, logged or used to render pages, and it never passes a membership check (it is built in code, not from a request).

### AS2. No actor stored for agent-found conflicts (Q8: A)
- U3 stores conflicts by course, lecture and topic only, so nothing about the acting viewer is saved. Who asked for the guide is recorded in the job and in `GuideVersion.requester_id` (shown only to course instructors, BR-U4-10.3).

### AS3. Content stays content (U4-SEC-1, U4-SEC-2)
- System prompt with `CONTENT_RULE`; every passage, title and excerpt in a tool result goes through U2's `quote_content`, which neutralizes closing tags.
- The user message is built in code from lecture numbers and titles and source titles (titles are quoted too).
- Model text and note text are rendered only through `render_markdown` (raw HTML off) or Jinja2 escaping (U4-SEC-6).

### AS4. Grounding by construction (BR-U4-4)
- Only IDs recorded in `run.retrieved` and the run's conflict IDs can survive the citation validator. Markers written inside notes are just text inside quoted blocks; even if the model copies them, they count only when their ID was actually retrieved in this run.
- Stored blocks contain no marker text, and citations are stored as rows, not as text.

### AS5. Metadata-only logging (Q10 of NFR Requirements: A; U4-SEC-3)
- Per tool call: name, outcome, duration. Per run: profile, course ID, steps, tool calls, stop reason, duration, dropped sections, uncited lines.
- Arguments, queries, topics, prompts, note text and model output are never logged. Progress messages are built from validated IDs and lecture titles (BR-U4-11).

### AS6. Permission checks at the route (U4-SEC-5)
- Every route uses U1's `require_member`; delete routes also require the course instructor role.
- Guide and version IDs are always looked up together with the course ID, so another course's guide is 404.

## 5. Testability Patterns

| Pattern | Design |
|---|---|
| Scripted model | `FakeModelClient.queue_turn` scripts each step; the fake records the messages it was sent, so tests can check signatures, trimming (AP1) and "already shown" entries |
| Clock | Injected clock for the time budget (AR5) |
| Inline jobs | U1 T3: the job runs inline in tests, so a POST to Generate followed by a GET shows the finished version |
| Pure cores | `gaps.py`, citation parsing and validation, scope keys, comparison, cap function and the message-trimming function (`build_tool_messages(run, keep_recent)`) are pure and property-tested |
| Seed helper | `tests/u4_helpers.py` seeds a course with a schedule, notes with a planted conflict, a missing and a thin lecture, an anonymous note and an endorsement (U4-TEST-2) |
| New property (AP1) | For any sequence of tool results: at most `KEEP_RECENT_TOOL_RESULTS` calls show `retrieve_passages` text; every passage's full text appears at most once in the messages sent; every retrieved passage ID appears in the messages; model turns are unchanged (Invariant) |

## 6. Traceability Summary

| Requirement | Patterns |
|---|---|
| U4-PERF-2, U4-PERF-3, U4-PERF-4 | AR5, AP1, AP2 |
| U4-PERF-8 | AP3 |
| U4-REL-1, U4-REL-5 | AR4 |
| U4-REL-2 | AR5 (client timeout bounds each call) |
| U4-REL-3 | AR3, section 2 |
| U4-REL-6 | AR1, AR2, AR6 |
| U4-SEC-1, U4-SEC-2, U4-SEC-6 | AS3, AS4 |
| U4-SEC-3 | AS5 |
| U4-SEC-4 | AS1, AS2 |
| U4-SEC-5 | AS6 |
| U4-TEST-1 to U4-TEST-4 | Section 5 |

## 7. Design Decisions

| Decision | Answer | Reason |
|---|---|---|
| Transactions | Q1: A | SQLite allows one writer; runs last minutes |
| Final save | Q2: A | Nothing newer is overwritten; both results are kept |
| Unique collisions | Q3: A | Same rule as U1-U3 |
| Conversation size | Q4: B, clarification 1: A | Smaller requests on the free tier; quality trade-off checked at CP4 |
| Tool-call order | Q5: A | SQLite, U3 writes, rate limits, ordered progress |
| Indexes and queries | Q6: A | One index per query; no N+1 queries |
| Acting viewer | Q7: A | No fake account in the database |
| Conflict actor | Q8: A | Matches U3's tables |
| Layout, wiring, prompts | Q9-Q11: A | See `logical-components.md` |
