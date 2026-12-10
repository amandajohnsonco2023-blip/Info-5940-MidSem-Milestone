# U5 Chat, Coverage and Evaluation: NFR Design Patterns

**Unit**: U5 Chat, Coverage and Evaluation
**Driver**: Anushka Vijay
**Inputs**: `nfr-requirements/nfr-requirements.md` (U5-x), `nfr-requirements/tech-stack-decisions.md`, `functional-design/` (BR-U5-x), U1-U4 NFR design patterns; answers Q1-Q11 in `construction/plans/u5-chat-coverage-and-evaluation-nfr-design-plan.md` (all A)

Pattern IDs: **CR** chat resilience, **AR** analysis resilience, **CC** concurrency, **PF** performance, **SC** security. Each traces to the requirement it serves.

---

## 1. Resilience

### CR1 Short transactions around model calls (Q1: A; U5-REL-6, U2 UR1)
- A chat request never holds a transaction open while waiting for the model.
- Tools read in short transactions during the run (U4's tools already roll back after reading, as `compute_coverage` does).
- After validation, one short final transaction writes the new thread (if any), the question message and the answer message, and updates `last_activity_at`.
- Effect: other users' writes (uploads, upvotes, other chats) are never blocked by a 20-second chat request, and a failure before the final write saves nothing (BR-U5-5.1).

### CR2 Fail fast inside the request (U5-REL-1, U5-REL-2)
- Chat uses the chat model client: one attempt, 30-second timeout per call. Embeddings for chat searches keep U2's normal client settings.
- The 15-second soft time budget (U5-PERF-4) is the `chat` profile's `time_budget_seconds`, checked by U4's runner between steps; after it, the chat final-turn instruction is used (BR-U5-5.3).
- Error mapping in `ChatService.ask`:

| Raised | Shown | Saved |
|---|---|---|
| `ModelUnavailableError`, `ModelOutputError`, timeout | `CHAT_RETRY` with Retry | nothing |
| `AgentStopped` (no text after the final turn) | `CHAT_RETRY` with Retry | nothing |
| No key configured (`UnavailableModelClient`) | `CHAT_RETRY` with Retry; the error is logged once | nothing |
| Validated text with no cited block | — | `not_covered` answer (BR-U5-5.5) |
| Any other exception | `CHAT_RETRY`; logged with type only | nothing |

- The route always returns an HTMX partial (200 for answers, 422 for validation, 503 for the retry partial), never an error page.

### AR1 Analysis job keeps finished work (Q2: A; U5-REL-3, BR-U5-12.1)
- The analysis job runs in U1's `JobRunner`, which opens its own session (as U2 and U4 jobs do).
- Conflicts and agreement records are committed by U3's `ConflictService.compare` inside the `compare_passages` tool as they are found; job events commit between lectures; no transaction spans a model call.
- A model failure at lecture k therefore never rolls back lectures 1..k-1, and partial conflicts already committed for lecture k stay (they are valid stored conflicts).
- On failure the job calls `JobService.fail(job_id, ANALYSIS_STOPPED, result_ref=encode_retry(remaining_ids))` (BR-U5-12.3).

### AR2 Retry only the remaining lectures (BR-U5-12.4)
- The Retry form posts `retry_job_id`. The service loads that job (must be a failed `course_analysis` job of this course, else 404), decodes `result_ref`, drops lecture IDs that no longer exist, and starts a new job over the rest.
- A failed job with no `result_ref` (interrupted by a restart, or an unexpected error) offers a full run (BR-U5-12.5).

### AR3 Exclusive analysis (U1 BR-8.4)
- Starting analysis while one is active returns the active job's panel with `ANALYSIS_RUNNING`; U1's unique active-job rule guarantees at most one job, even for two simultaneous clicks.

## 2. Concurrency

### CC1 Message positions under two tabs (Q3: A)
- At save time, `position = max(position) + 1` for the thread (or 0 for a new thread), inside the final transaction.
- The unique `(thread_id, position)` rule turns a race into a `Collision`; the save runs under U1's `run_with_rerun` (at most 3 attempts), recomputing the position each time. Both exchanges are saved in the order they finished. After 3 collisions the retry partial is shown (U1 `RetryLimitReached`).

### CC2 Duplicate save on Retry is accepted (Q4: A)
- If an answer was saved but its response never reached the browser, Retry saves a second copy of the exchange. No request IDs are kept; the duplicate is visible and harmless.

### CC3 New conversation in two tabs
- Two "new conversation" questions create two threads; each is a valid thread. No extra handling.

## 3. Performance

### PF1 Thread page loads citations in bulk (Q5: A; U5-PERF-7)
- Collect every `cited_source_ids` value in the thread; load those sources (with uploaders) in **one** query, and trust badges with **one** `TrustService.trust_summaries(ctx, source_ids)` call; build each answer's source list in memory with `present_source`. Missing IDs become "(removed note)".
- The same helper renders the source list of a newly saved answer.

### PF2 Coverage in grouped queries (U5-PERF-8)
- Three grouped queries per page: tagged counts by lecture and kind (U2 `list_lecture_counts`), endorsed tagged student notes by lecture (join `source_lecture_tags`, `sources`, `endorsements`), conflicts by lecture and status (including null lecture). One query for untagged notes and one for candidates (`ORDER BY weight DESC, created_at DESC, id DESC LIMIT 10`).

### PF3 Indexes (Q6: A)
| Table | Index | Query served |
|---|---|---|
| `chat_threads` | `(course_id, user_id, last_activity_at)` | Thread list (BR-U5-6.2) and ownership lookup |
| `chat_messages` | unique `(thread_id, position)` | Loading a thread in order; CC1 |
| existing `sources` | `(course_id, kind, created_at)` | Candidates, untagged count |
| existing `conflicts` | `(course_id, status)` | Conflict counts |
| existing `source_lecture_tags` | `(lecture_id)` | Tagged and endorsed counts |

No index is added to other units' tables.

### PF4 Polling the analysis panel (Q7: A)
- `GET /courses/{id}/coverage/analysis/{job_id}/status` renders the panel from U1's job status and events. HTMX polls every 1.5 seconds (U1's interval) with `hx-trigger="every 1.5s"` while the job is active; the finished response omits the trigger (polling stops) and sends `HX-Trigger: coverage-refresh`, which reloads the table partial once.

### PF5 Small model requests
- History is the last 3 exchanges without tool results (BR-U5-4); the question is at most 1,000 characters; the analysis prompt limits topics to 5. These keep each request small on the free tier.

## 4. Security

### SC1 Ownership in the query (Q8: A; U5-SEC-1, BR-U5-7.2)
- The only way to load a thread is `ChatService._own_thread(ctx, thread_id)`, which selects `WHERE id = :thread_id AND course_id = :course_id AND user_id = :viewer_id`; no row raises `NotFound` (404). Asking in a thread uses the same function. There is no load-by-ID-then-check path.
- Messages are loaded only through their thread.

### SC2 Prompt separation (U5-SEC-2)
- Source text only reaches the model in U2's `quote_content` blocks inside tool results; earlier answers in the history are prefixed "Earlier in this conversation (not a source):"; U2's `CONTENT_RULE` is added by U4's runner.

### SC3 Grounding by code (U5-SEC-3)
- `CitationValidator` keeps only passages retrieved in this run; `decide_answer` (pure) removes uncited blocks (BR-U5-3.2). The model's raw text is never stored or shown.

### SC4 Logging (U5-SEC-5)
- Chat logs one line per request: course ID, thread ID, outcome, model turns, tool calls, duration, error type. Analysis logs one line per lecture and one per job. No text fields are ever passed to the logger.

### SC5 Rendering and anonymity (U5-SEC-4, U5-SEC-7)
- Answer bodies go through `render_markdown`; labels through `present_source` for the viewer; the agent's acting viewer keeps tool results anonymous.

## 5. Traceability

| Pattern | Requirements | Rules |
|---|---|---|
| CR1 | U5-REL-6 | BR-U5-5.1 |
| CR2 | U5-REL-1, U5-REL-2, U5-PERF-4 | BR-U5-5 |
| AR1-AR3 | U5-REL-3, U5-REL-6 | BR-U5-10.1, BR-U5-12 |
| CC1-CC3 | U5-REL-6 | BR-U5-5.1, BR-U5-6 |
| PF1-PF5 | U5-PERF-1 to U5-PERF-8 | BR-U5-3.6, BR-U5-8, BR-U5-11 |
| SC1-SC5 | U5-SEC-1 to U5-SEC-7 | BR-U5-2, 3, 7 |
