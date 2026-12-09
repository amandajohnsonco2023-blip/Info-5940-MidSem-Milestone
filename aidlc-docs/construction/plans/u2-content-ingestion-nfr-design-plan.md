# U2 Content Ingestion: NFR Design Plan

**Stage**: CONSTRUCTION - NFR Design (unit U2)
**Unit**: U2 Content Ingestion (C5 Sources, C6 Ingestion Pipeline, C4 Course Site Import, C9 Model Client)
**Owner (driver)**: Namra Shah
**Inputs**: approved U2 `nfr-requirements.md` and `tech-stack-decisions.md`; approved U2 functional design; U1 `nfr-design-patterns.md` and `logical-components.md`
**Extensions**: Property-Based Testing enabled (full). Security Baseline and Resiliency Baseline disabled.

**Already decided (not asked again):** U1's patterns apply to U2 unchanged: R1 dedicated job executor (`JobRunner`, 4 workers), R3 no automatic job retries, R4 startup recovery, R5 one commit per use case, S3 HTMX error display, S4 redacting log filter, S5 one active exclusive job per course, T1 injectable clock and settings, T3 inline jobs in tests. From U2 NFR Requirements: timeouts, 3-attempt retries, no rate limiter, structured-output retry, 3,072-dimension embeddings, batches of 50, 300-passage cap, fetch limits, IP pinning, ports 80/443, sequential polite crawling, metadata-only logging, fake transport for `GeminiClient`.

---

## Part A: Plan Steps

- [x] Step 1: Analyze the approved NFR requirements and tech stack decisions for U2
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed) - 11 answers collected 2026-12-08; no ambiguities, no follow-up questions
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u2-content-ingestion/nfr-design/`
  - [x] `nfr-design-patterns.md`: resilience (transactions around model calls, stale-job guard, retries), performance (indexes, upload parsing, embedding batches), security (IP pinning, upload handling, anonymity), testability, with traceability to U2-x requirements and BR-U2-x rules
  - [x] `logical-components.md`: U2 components, their wiring into the app (model client lifetime, course-created hook, startup recovery), key interactions, test doubles, extension compliance
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval - approved 2026-12-08 by Namra Shah
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Put the letter after each `[Answer]:` tag, followed by a short reason. Choose X and describe your own answer if no option fits. Options marked (Recommended) are the AI's suggestion, not a default.

### Resilience

## Question 1
How should a job hold database transactions while it waits on Gemini or the network (calls can take up to about 1.5 minutes with retries)?

A) Never keep a transaction open across a model or network call: read what the step needs, close the transaction, call the model or fetch, then open a short transaction to write the result (Recommended: SQLite allows one writer at a time, so a long-open write transaction would make every other save wait and could hit "database is locked")

B) One transaction for the whole job (simpler; blocks other writers while the job runs)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, short transactions keep other saves from waiting on Gemini

## Question 2
A job writes its result long after it started. Meanwhile the note may have been deleted, or a newer job (a retry or a replace) may have started for it. How should a job avoid overwriting newer state?

A) In the final write transaction, re-load the source and write only if it still exists and its `processing_job_id` is still this job; otherwise end quietly with "This note changed while it was being processed" logged, not shown as an error (Recommended: a cheap check in the same transaction as the write)

B) No check; the last job to finish wins

X) Other (please describe after [Answer]: tag below)

[Answer]: A, stale jobs shouldn't overwrite newer replaces or deleted notes

## Question 3
Should U2's write use cases use U1's "rerun on a simultaneous-save conflict" helper (`run_with_rerun`, at most 3 attempts, then a 409 message)?

A) Yes, for writes that can collide on a unique constraint (tag sets, the course-created import start against the one-active-import rule); other U2 writes commit once (Recommended: same rule as U1, D3)

B) No; U2 writes always commit once and show an error on any conflict

X) Other (please describe after [Answer]: tag below)

[Answer]: A, same rule as U1 so double-clicks quietly succeed

### Performance

## Question 4
Parsing a large PDF (up to 300 pages) in the upload request may take several seconds, above the 1-second page target (U2-PERF-2). How should that be handled?

A) Keep parsing in the upload request (so a bad file still saves nothing and the error shows on the form), and state that the 1-second target excludes the upload POST for PDFs; the target for that POST is 5 seconds for a 300-page PDF (Recommended: keeps the approved "nothing is saved" behavior; the form shows a "Uploading and reading your file..." indicator)

B) Move PDF parsing into the job; the upload saves the source first and a parse failure deletes it and fails the job (fast request, but a bad file briefly exists and its error appears on the processing view instead of the form)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, keeps bad-file errors on the upload form

## Question 5
Which database indexes should U2 add (beyond primary keys and unique constraints)?

A) `Source(course_id, kind, created_at)` for lists and the Notes page; `SourceLectureTag(lecture_id)` for lecture pages and counts; `Passage(course_id)` for U3's search; `Source(course_id, content_hash)` for duplicate checks. `Passage(source_id, ordinal)` and `SourceLectureTag(source_id, lecture_id)` are already unique indexes (Recommended: one index per query the pages and later units run)

B) No extra indexes at demo scale

X) Other (please describe after [Answer]: tag below)

[Answer]: A, one index per query the pages actually run

## Question 6
How should embedding batches run during a site import (about 10-20 requests)?

A) One batch at a time, in order (Recommended: matches the no-limiter decision, keeps the request rate low on the shared key, and a failed batch affects only its sources)

B) Up to 2 batches in parallel (faster import, higher chance of 429s)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, one batch at a time keeps the shared key's rate low

### Security

## Question 7
How should `SafeFetcher` connect to the pinned IP address while still checking the site's HTTPS certificate (U2-SEC-2)?

A) Send each request to the validated IP address in the URL, with the original host name in the `Host` header and in `httpx`'s `sni_hostname` request extension, so TLS uses and verifies the real host name (Recommended: a few lines with built-in `httpx`/`httpcore` features; easy to test with a fake transport)

B) A custom `httpcore` network backend that opens the socket to the pinned IP (more code, no URL rewriting)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, uses built-in httpx features and is easy to test

### Logical Components

## Question 8
How should the shared `GeminiClient` be created and handed to services and jobs?

A) Created once at app startup and stored on `app.state.model_client`; routes get it through a FastAPI dependency `get_model_client`, and services and job work functions receive it as a constructor argument; tests override the dependency with `FakeModelClient` (Recommended: same pattern as U1's settings and clock, T1)

B) A module-level global client imported wherever needed

X) Other (please describe after [Answer]: tag below)

[Answer]: A, same pattern as U1 so tests swap in the fake

## Question 9
What should `app.state.model_client` be when `GEMINI_API_KEY` is missing (U2-REL-5)?

A) An `UnavailableModelClient` whose every method raises `ModelUnavailableError` with the standard message, so callers need no special case and the app starts normally (Recommended)

B) `None`, with each caller checking for it

X) Other (please describe after [Answer]: tag below)

[Answer]: A, callers already handle the error so no special cases

## Question 10
How should the course-created hook (BR-U2-12) reach U1's course services without U1 importing U2?

A) At app startup, U2 registers its function as `app.state.on_course_created`; U1's course routes read it from `app.state` (through a small dependency) and pass it to `CourseService` and `CourseRequestService`; with nothing registered, nothing runs (Recommended: U1 stays free of U2 imports; tests can register a fake hook)

B) U1's course routes import U2's function directly (simpler, but U1 then depends on U2, against the unit rules)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, keeps U1 free of U2 imports

## Question 11
Embeddings are stored as float32 bytes and U3 will read them back. Where should the conversion live?

A) Pure functions `pack_vector(list[float]) -> bytes` and `unpack_vector(bytes) -> list[float]` in `app/ingestion/vectors.py`, owned by U2, used by U3; a round-trip property test (new P-6.15) checks them (Recommended: one format definition for both units)

B) Each unit writes its own conversion

X) Other (please describe after [Answer]: tag below)

[Answer]: A, one shared format so U3 reads what U2 writes
