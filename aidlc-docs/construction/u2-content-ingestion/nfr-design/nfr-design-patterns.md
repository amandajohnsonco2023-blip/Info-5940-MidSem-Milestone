# U2 Content Ingestion: NFR Design Patterns

**Unit**: U2 Content Ingestion (C5 Sources, C6 Ingestion Pipeline, C4 Course Site Import, C9 Model Client)
**Driver**: Namra Shah
**Inputs**: U2 `nfr-requirements.md` (U2-x) and `tech-stack-decisions.md`; U2 functional design (BR-U2-x, P-x); answers Q1-Q11 in `construction/plans/u2-content-ingestion-nfr-design-plan.md`; U1 `nfr-design-patterns.md` (R1-R6, P1-P4, S1-S7, T1-T4)
**Related**: [`logical-components.md`](logical-components.md)

U1's patterns apply to U2 unchanged and are not repeated: R1 dedicated job executor, R2 bounded concurrency (4 workers), R3 no automatic job retries, R4 startup recovery, R5 one commit per use case, S3 HTMX errors, S4 redacting log filter, S5 one active exclusive job, T1 injectable clock and settings, T3 inline jobs in tests. This document adds U2's patterns.

---

## 1. Resilience Patterns

### UR1. Short transactions around slow calls (Q1: A)
- A job never holds a database transaction across a model call or a network request.
- Each job step follows **read → close → call → write**: a short read (load the source or course data the step needs), close the session's transaction, do the slow call with no lock held, then a short write transaction for the result.
- Progress events (`JobService.add_event`) commit on their own between steps (U1 D2 still applies: never with uncommitted changes).
- Effect: other users' saves never wait on Gemini or a slow site; SQLite's 5-second busy timeout (U1) is not reached by U2 jobs.
- Traces: U2-PERF-2, U2-PERF-3, U2-PERF-4, BR-U2-4.2, BR-U2-11.16.

### UR2. Stale-job guard on every final write (Q2: A)
- The final write of a processing step re-loads the source **inside the write transaction** and writes only if (a) the source still exists and (b) `source.processing_job_id == this job's id`.
- If not, the step writes nothing, logs `"source <id> changed while job <job_id> was processing; result discarded"` at INFO, and the job ends `succeeded` with no `result_ref` (it is not the user's problem).
- Applies to: upload indexing (flow 2.2), retry, replace swap (flow 5), suggestion storage, and each website source's indexing in an import (whose `processing_job_id` is the import job).
- Import's store step (flow 7.2 steps 10-12) is guarded by the one-active-import rule (U1 S5) instead.
- Traces: BR-U2-4.6, BR-U2-7.3, BR-U2-8.4, U2-REL-10, P-6.13 (the stateful model includes "a newer job started" and "deleted during processing").

### UR3. Model-call retry wrapper (from NFR Requirements)
- One function `call_with_retries(op, *, attempts=3, sleep, clock)` in `app/llm/gemini.py` wraps every transport call.
- Classifies errors: retryable (429, 5xx, timeout, connection error) → wait `min(retry_after or backoff(attempt), 20 s)` with `backoff = 2 s × 2^(attempt-1) + jitter(0-1 s)`; fatal (other 4xx) → raise `ModelUnavailableError` at once.
- Structured output adds one schema-retry around the whole call (U2-REL-4), so the worst case is 2 × 3 attempts.
- No rate limiter (U2-REL-3). Embedding batches run **one at a time** (Q6: A); a batch that still fails marks only its own sources `pending`.
- Traces: U2-REL-1 to U2-REL-4, P-9.3, P-9.4.

### UR4. Rerun on simultaneous-save conflicts (Q3: A)
- U1's `run_with_rerun` (at most 3 attempts, then `RetryLimitReached`, 409) wraps the U2 writes that can collide on a unique constraint:
  - `set_lecture_tags` (unique `source_id, lecture_id`), so a double-clicked Save succeeds;
  - `start_import` (U1's one-active-import partial unique index), where a collision returns the active job (BR-U2-11.20) instead of an error.
- Every other U2 write (upload, anonymity, replace start, delete, retry start) commits once (U1 R5).
- Traces: U1 D3 and BR-11.1, BR-U2-6.1, BR-U2-11.20.

### UR5. Startup recovery for sources
- In the app lifespan, after U1's `recover_interrupted`, U2 runs `IngestionService.recover_interrupted()`: every `processing` source becomes `pending`. A replace that was interrupted leaves the old version (its status stayed `indexed`, BR-U2-7.3).
- Traces: BR-U2-4.7, U2-REL-10.

### UR6. Graceful degradation without a key (Q9: A)
- With no `GEMINI_API_KEY`, `app.state.model_client` is an `UnavailableModelClient` (null object) whose methods raise `ModelUnavailableError("The AI service isn't available right now. Please try again later.")`.
- Callers need no special case: indexing → `pending`, suggestion → "No suggestion", import → fails with the model message after fetching nothing it can store (extraction is the first model call). The app starts and every non-model page works.
- Traces: U2-REL-5.

### UR7. Bounded fetching
- Per response: 5 s connect, 15 s between bytes, 30 s total, 5 MB streamed cap (U2-REL-6).
- Per import: one request at a time, 0.5 s pause (U2-REL-7); fetch phase stops at 5 minutes and skips the rest as `over_time` (U2-REL-9); caps of 20 pages and 15 PDFs (BR-U2-11.6).
- Every skip is recorded as a `SkippedItem` and summarized; the import fails only for the entry page or the extraction call (BR-U2-11.14).

---

## 2. Scalability Patterns

| Pattern | Decision |
|---|---|
| Demo scale only | 1-2 courses, about 200 notes, a few thousand passages (U2-PERF-1). No caching, no vector index, no queue beyond U1's 4-worker pool |
| Bounded work per item | 300 passages per source and 300 pages per PDF (U2-PERF-7, U2-REL-8) keep any one upload to at most 6 embedding requests |
| Bounded work per import | Caps, the 5-minute fetch limit and sequential embedding keep an import's model use to about 1 extraction call plus 10-20 embedding requests |
| Per-person quota | Each teammate uses their own free-tier key, so each laptop has its own quota (changed 2026-12-08 by the U2 driver: each teammate uses their own free-tier key, replacing clarification 2: A); sequential calls and retries are the only rate control (U2-REL-3) |

---

## 3. Performance Patterns

### UP1. Parse in the request, index in the job (Q4: A)
- Upload and replace POSTs read the file (stopping at 5 MB + 1 byte), validate and parse it **before saving**, so bad files never create a source and errors show on the form (BR-U2-1).
- Target: `.md`/`.txt` under 1 s; a 300-page PDF under **5 s** (U2-PERF-2 exception). The form uses `hx-indicator` to show "Uploading and reading your file..." and disables the submit button while the request runs.
- Chunking, embedding and suggestion run in the job (UR1).

### UP2. Indexes (Q5: A)

| Index | Query it serves |
|---|---|
| `Source(course_id, kind, created_at)` | Notes page, untagged list, "Course website" section, newest first (BR-U2-15.3, 15.5) |
| `SourceLectureTag(lecture_id)` | Lecture page lists and per-lecture counts (BR-U2-15.1, 15.4); the unique index leads with `source_id` and can't serve these |
| `Passage(course_id)` | U3 search loads a course's passages |
| `Source(course_id, content_hash)` | Duplicate checks on instructor upload and import (BR-U2-9) |

Not added (U1 D4 rule): indexes duplicating `Passage(source_id, ordinal)` or `SourceLectureTag(source_id, lecture_id)`, which are unique indexes already.

### UP3. Cheap page queries
- Per-lecture counts: one `GROUP BY lecture_id, kind` query over `SourceLectureTag` joined to `Source` for the course.
- Lists: one query for sources plus one for their tags (`IN` list) plus one for uploader names; `present_source` runs in memory. No per-row queries.
- Passage text and embeddings are never loaded by list or note pages.

### UP4. Sequential embedding batches (Q6: A)
- Batches of 50 in order; a typical note is one request (U2-PERF-6). Website sources are indexed one source at a time after the store step, so progress events can say "Indexing website text (i of n)...".

---

## 4. Security Patterns

### US1. Resolve, validate, pin (Q7: A; U2-SEC-2, U2-SEC-3)
For every request, including robots.txt and each redirect hop:
1. Parse the URL; scheme must be `http` or `https`, port must be 80 or 443 (explicit or default), no credentials.
2. Resolve the host once (`getaddrinfo`, injectable resolver); every address must pass `validate_public_url` (BR-U2-11.1).
3. Pick the first validated address and build the request URL with that IP (IPv6 in brackets), keeping path and query.
4. Send it with header `Host: <original host>` and request extension `sni_hostname=<original host>`, so TLS sends the real name and verifies the certificate against it (`verify=True`, default CA bundle).
5. `follow_redirects=False`; on a 3xx, resolve the `Location` against the original URL (not the IP URL) and repeat from step 1, at most 5 hops.
Tests use a fake resolver that answers differently on successive lookups and a fake transport that records the URL, `Host` header and `sni_hostname` of every request (rebinding test in U2-SEC-2).

### US2. Uploads stay in memory
- `UploadFile` is read with a size-limited loop into bytes; nothing is written to disk; the original file is discarded after parsing (Q2: A of Functional Design). `pypdf` reads from `BytesIO`; page count is checked before extraction (U2-REL-8).

### US3. One presenter, one place for names
- Only `present_source` reads `User.display_name` for sources; templates, job events and logs receive `PublicSource` only. Job progress messages never include uploader names or note text.
- Traces: U2-SEC-7, BR-U2-10, P-5.1.

### US4. Content never becomes instructions or markup
- `quote_content` blocks for every note or site text sent to the model; only the `system` argument holds instructions (U2-SEC-6).
- Note text is rendered only through `render_markdown` (raw HTML off); model output is used only through validated schemas (BR-U2-14.3).

### US5. Metadata-only logging
- Model and fetch log lines carry kinds, IDs, URLs, timings and outcomes only (U2-SEC-5). U1's redacting filter (S4) additionally masks the key if it ever appears. `google_genai` and `httpx` loggers are set to WARNING.

---

## 5. Testability Patterns

| Pattern | Decision |
|---|---|
| UT1 Injected model client (Q8: A) | Services and job work functions take a `ModelClient` argument; routes get it from the `get_model_client` dependency; tests override it with `FakeModelClient` |
| UT2 Transport seam for Gemini | `GeminiClient(transport, settings, sleep, clock)` *(U5 added `attempts=`, default 3)*; tests use `FakeGeminiTransport` (U2-TEST-1) |
| UT3 Fetch seams | `SafeFetcher(resolver, transport, clock, sleep)`; tests use a fake resolver and `httpx.MockTransport`-style fake |
| UT4 Pure modules for properties | `chunking`, `parsing`, `suggest`, `rules`, `presenter`, `urls`, `html_text`, `outline`, `messages`, `prompting`, `vectors` have no database or network access (P-4.x, P-5.x, P-6.x, P-9.x) |
| UT5 Shared vector format (Q11: A) | `pack_vector` / `unpack_vector` in `app/ingestion/vectors.py` (little-endian float32), owned by U2 and imported by U3; P-6.15 round trip |
| UT6 Hook registration (Q10: A) | Tests register a recording fake as `app.state.on_course_created` to check both creation paths call it once, after commit |
| UT7 Inline jobs | U1's inline executor runs jobs at once in tests, so a route test can upload and then assert the note is `indexed` |

---

## 6. Traceability Summary

| Pattern | Plan answer | Requirements | Rules and properties |
|---|---|---|---|
| UR1 Short transactions | Q1 | U2-PERF-2 to 4 | BR-U2-4.2, BR-U2-11.16 |
| UR2 Stale-job guard | Q2 | U2-REL-10 | BR-U2-4.6, BR-U2-7.3, BR-U2-8.4, P-6.13 |
| UR3 Retry wrapper | NFR Req Q1, Q2, Q6 | U2-REL-1 to 4 | BR-U2-13.2, 13.3, P-9.3, P-9.4 |
| UR4 Rerun on conflicts | Q3 | | BR-U2-6.1, BR-U2-11.20, U1 BR-11.1 |
| UR5 Source recovery | (decided) | U2-REL-10 | BR-U2-4.7 |
| UR6 Unavailable client | Q9 | U2-REL-5 | BR-U2-4.4, 5.5, 11.14 |
| UR7 Bounded fetching | NFR Req Q11, Q14, Q15 | U2-REL-6, 7, 9 | BR-U2-11.2, 11.6, 11.15 |
| UP1 Parse in request | Q4 | U2-PERF-2 | BR-U2-1, BR-U2-4.1 |
| UP2 Indexes | Q5 | U2-PERF-1, 2 | BR-U2-9, 15 |
| UP4 Sequential batches | Q6 | U2-PERF-6, U2-REL-3 | BR-U2-3.14 |
| US1 Resolve, validate, pin | Q7 | U2-SEC-2, 3 | BR-U2-11.1, 11.2, P-4.1 |
| US2-US5 | (decided) | U2-SEC-1, 5, 6, 7 | BR-U2-10, 14, P-5.1, P-9.5 |
| UT1-UT7 | Q8, Q10, Q11 | U2-TEST-1 to 6 | P-6.15 |

---

## 7. Design Decisions

| # | Decision | Reason | Documents changed |
|---|---|---|---|
| UD1 | The PDF upload/replace POST has a 5-second target; other pages keep 1 second | Q4: A keeps parse-before-save | `nfr-requirements.md` U2-PERF-2 |
| UD2 | P-6.14 and P-6.15 added to the functional design's testable properties | Keep all U2 properties in one list for Code Generation (PBT-01) | `business-rules.md` section 18.1 |
| UD3 | A job whose result is discarded by the stale-job guard ends `succeeded` without `result_ref` | The newer action owns what the user sees; a failure message would confuse | None |
