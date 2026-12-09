# U2 Content Ingestion: NFR Requirements Plan

**Stage**: CONSTRUCTION - NFR Requirements (unit U2)
**Unit**: U2 Content Ingestion (C5 Sources, C6 Ingestion Pipeline, C4 Course Site Import, C9 Model Client)
**Owner (driver)**: Namra Shah
**Inputs**: approved functional design in `construction/u2-content-ingestion/functional-design/` (values marked *(tunable)* in `business-rules.md`); `requirements.md` NFR-2 to NFR-7; U1 `nfr-requirements.md` and `tech-stack-decisions.md`; D10 model check results (`audit.md`, 2026-12-08)
**Extensions**: Property-Based Testing enabled (full). At this stage PBT-09 applies (framework already selected in U1: Hypothesis); U2 adds its generators and profiles. Security Baseline and Resiliency Baseline disabled (NFR-2 and NFR-4 essentials still apply).

**Already decided (not asked again):** everything in U1's tech stack (Python 3.12, uv, FastAPI, SQLModel and SQLite, Jinja2, HTMX, Pydantic, pydantic-settings, markdown-it-py, pytest, pytest-cov at 80%, ruff, Hypothesis, CI); `google-genai` 3.8 (added 2026-12-08); `gemini-3.5-flash-lite` and `gemini-embedding-001` from settings (D10, check passed); jobs run on U1's `JobRunner` thread pool (`JOB_MAX_WORKERS`, default 4); demo scale (1-2 courses, about 25 lectures and up to about 200 notes per course, NFR-3); page loads under 1 second locally (NFR-3); no live Gemini calls in the regular test suite (NFR-5); functional limits from the approved design (5 MB uploads, 20 pages and 15 PDFs per import, 5 MB per response, passages of about 1,000 characters).

**D10 measurements used below:** one function-calling call about 4 s; one structured-output call 0.7-4.8 s; one embedding request with 2 texts 0.2 s; default embedding dimension 3,072; Gemini accepts only roles `user` and `model` (function results go back as `user`).

---

## Part A: Plan Steps

- [x] Step 1: Analyze the approved functional design and the NFRs that apply to U2
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed) - 20 answers collected 2026-12-08; 2 follow-ups answered in `u2-content-ingestion-nfr-requirements-clarification-questions.md`
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u2-content-ingestion/nfr-requirements/`
  - [x] `nfr-requirements.md`: U2 performance, reliability (model and fetch failures), security (uploads, safe fetching, prompt safety), scalability within demo scale, maintainability, testability and usability requirements, each measurable and traced to NFR-x and BR-U2-x
  - [x] `tech-stack-decisions.md`: libraries added by U2 and their settings (Gemini client settings, embedding storage, HTTP fetching, PDF and HTML parsing, robots.txt), new `.env` settings, and test tooling (fakes, fixtures, Hypothesis generators and profiles for PBT-08/PBT-09)
- [x] Step 7: Present completion message (with PBT compliance summary)
- [x] Step 8: Wait for explicit approval - approved 2026-12-08 by Namra Shah
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Put the letter after each `[Answer]:` tag, followed by a short reason. Choose X and describe your own answer if no option fits. Options marked (Recommended) are the AI's suggestion, not a default.

### Model Client (C9)

## Question 1
What timeouts should `GeminiClient` use per request?

A) 30 seconds for `generate` and `generate_structured`, 20 seconds per `embed` batch; settings `GEMINI_TIMEOUT_SECONDS` and `GEMINI_EMBED_TIMEOUT_SECONDS` (Recommended: about 7 times the slowest D10 call, and short enough that a stuck call doesn't block a job for minutes)

B) 60 seconds for every call (more tolerant of slow responses; a stuck call holds a job worker longer)

C) 15 seconds for every call (fast failure; may cut off long outline extractions)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, 30 s leaves plenty of margin over D10 timings

## Question 2
How should `GeminiClient` retry failed calls?

A) Up to 3 attempts in total for rate limits (429), server errors (5xx) and timeouts, with exponential backoff (about 2 s, then 4 s, plus random jitter), honoring a `Retry-After` hint up to 20 s; other 4xx errors (bad request, bad key) are not retried (Recommended: rides out short free-tier bursts without long waits)

B) Up to 5 attempts with backoff up to 30 s (more patient; a failing call can hold a job for over a minute)

C) No retries; fail at once and rely on the user's Retry button

X) Other (please describe after [Answer]: tag below)

[Answer]: A, rides out short free-tier bursts without long waits

## Question 3
Should Margins limit its own request rate to Gemini, beyond retrying 429 errors?

A) Yes: one process-wide limiter shared by all jobs, with settings `GEMINI_RPM` (generate calls per minute, default 10) and `GEMINI_EMBED_RPM` (embedding requests per minute, default 60); calls wait for a slot instead of failing (Recommended: several jobs at once, such as a site import plus uploads, won't trip the free-tier limit; defaults are conservative and can be raised to match the limits AI Studio shows for the key)

B) No limiter; rely on Question 2's retries

X) Other (please describe after [Answer]: tag below)

[Answer]: B, Dont need multiple complex rate limits

## Question 4
What embedding size should be stored for each passage?

A) 768 dimensions (requested with the API's output dimensionality option), stored as float32 and normalized to unit length (Recommended: 3 KB per passage instead of 12 KB; Google documents 768 as a supported size with little quality loss; normalized vectors make U3's cosine similarity a dot product)

B) The full 3,072 dimensions (best quality, 4 times the storage and slower similarity in U3)

C) 1,536 dimensions (middle ground)

X) Other (please describe after [Answer]: tag below)

[Answer]: B, the load for demo wouldnt be as high to make this an issue

## Question 5
How many texts should go in one embedding request?

A) Up to 50 texts per request (Recommended: a typical note needs 1 request, a full CS 2110 import about 10-20)

B) Up to 100 texts per request (fewer requests, larger failure unit)

C) One text per request (simplest, but hundreds of requests per import)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, one request covers a typical note

## Question 6
When `generate_structured` returns output that doesn't match the schema, what should happen?

A) Retry the call once; if the second output is also invalid, raise `ModelOutputError` (Recommended: structured output is usually valid, and one retry fixes most rare misses)

B) Raise `ModelOutputError` at once, with no retry

X) Other (please describe after [Answer]: tag below)

[Answer]: A, one retry fixes most rare misses

## Question 7
What should be logged about model calls?

A) One INFO line per call: call kind (generate, structured, embed), model name, latency, attempt count, outcome, and token counts when the API returns them; never prompt text, note text, model output or the API key (Recommended: enough to debug rate limits and slow calls without copying course content into logs)

B) The same, plus prompts and outputs at DEBUG level (easier debugging; note text ends up in log files)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, keeps note text out of log files

### Uploads and Indexing (C5, C6)

## Question 8
A 5 MB `.txt` file can hold about 5 million characters, which would be about 5,000 passages and 100 embedding requests. Should there be a limit on how much text one note can have?

A) Yes: at most 300 passages per source (about 250,000 characters, roughly a 100-page document); a longer upload is refused with "This note is too long to index. Split it into smaller notes (about 250,000 characters each)." Website PDFs over the limit are skipped and logged (Recommended: keeps one upload within a few embedding requests and free-tier limits)

B) No limit beyond 5 MB

C) Index only the first 300 passages of a long note and show "Only the first part of this note is searchable"

X) Other (please describe after [Answer]: tag below)

[Answer]: A, keeps one upload within free-tier limits

## Question 9
What processing time should U2 aim for (measured locally with the live model, outside the test suite)?

A) A typical note (up to 20 passages) is indexed and has its lecture suggestion within 15 seconds of upload; a CS 2110 site import finishes within 5 minutes; upload and note pages respond in under 1 second (the slow work happens in jobs) (Recommended)

B) Note within 30 seconds; site import within 10 minutes

X) Other (please describe after [Answer]: tag below)

[Answer]: A, 15 s for notes leaves room for one retry

## Question 10
How should PDF parsing be protected against very large or malformed PDFs (for example a "PDF bomb" that expands enormously when read)?

A) Refuse PDFs with more than 300 pages ("This PDF has too many pages (limit 300).") and stop extraction once the text passes the Question 8 limit; any parser exception becomes the "couldn't be read" message (Recommended)

B) Rely on the 5 MB cap only

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Safe Fetching (C4)

## Question 11
Which HTTP client and fetch timeouts should `SafeFetcher` use?

A) `httpx` (already installed with FastAPI): 5 s to connect, 15 s between bytes, 30 s total per response; responses are streamed and abandoned once they pass 5 MB (Recommended: no new dependency; slide PDFs of about 3 MB download well within 30 s)

B) `httpx` with 10 s connect and 60 s total (more patient with slow servers)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, httpx is already installed and streaming handles the cap

## Question 12
How strictly should safe fetching guard against DNS rebinding (a host that resolves to a public address when checked and to a private one when connected)?

A) Resolve once, validate every address, then connect to the validated IP address while keeping the original host name for TLS and the `Host` header (a small custom `httpx` transport); every redirect repeats this (Recommended: closes the check-then-connect gap that TE-6 is about, at modest code cost)

B) Validate the resolved addresses, then let `httpx` resolve again when connecting (simpler; a small gap accepted for a local demo with the Security Baseline off)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, closes the check-then-connect gap TE-6 is about

## Question 13
Should fetching be limited to the standard web ports?

A) Yes: only port 80 for `http` and 443 for `https`; other ports are refused as unsafe (Recommended: course sites use standard ports, and this blocks probing other local services)

B) Any port

X) Other (please describe after [Answer]: tag below)

[Answer]: A, course sites use standard ports

## Question 14
How fast should the crawler fetch from a course site, and how should it identify itself?

A) One request at a time with a 0.5-second pause between requests, User-Agent `MarginsBot/0.1 (course study tool; student project)` (no personal details) (Recommended: polite to department servers; a full import of 35 items adds about 20 s of pauses)

B) Up to 4 requests in parallel, no pause (faster, heavier on the server)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, polite to department servers and simple

## Question 15
Should one import have an overall time limit?

A) Yes, 5 minutes for fetching: once it is reached, remaining pages and PDFs are skipped and logged (`over_time`), and the import continues with what it has (Recommended: matches Question 9's target; a slow site can't hold a job worker indefinitely)

B) No overall limit; only per-request timeouts

X) Other (please describe after [Answer]: tag below)

[Answer]: A, a slow site shouldn't hold a job worker

### Libraries

## Question 16
Which library should extract text from PDFs?

A) `pypdf` (pure Python, BSD license; it extracted real text from a CS 2110 slide deck during planning) (Recommended)

B) `pymupdf` (faster and often more accurate, but AGPL-licensed and a large binary)

C) `pdfplumber` (built on pdfminer; good layout handling, slower)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, pure Python and already worked on CS 2110 slides

## Question 17
Which library should parse HTML (link extraction and page text)?

A) `beautifulsoup4` with Python's built-in `html.parser` (Recommended: tolerant of messy course pages, widely known, no compiled parts)

B) `selectolax` (very fast, compiled)

C) Python's built-in `html.parser` only, with no new dependency (more hand-written code)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, tolerant of messy course pages and widely known

### Testing (PBT-08, PBT-09)

## Question 18
How should `GeminiClient` be tested without calling the live API?

A) `GeminiClient` takes a small injected "transport" (the few `google-genai` calls it makes, behind an interface); tests pass a fake transport that returns scripted responses, errors, timeouts and 429s, so retries, timeouts, role mapping (`tool` → `user`) and parsing are tested exactly (Recommended: matches P-9.1 and P-9.3)

B) Mock `google-genai` objects with `unittest.mock` in each test

X) Other (please describe after [Answer]: tag below)

[Answer]: A, fake transport tests retries and role mapping exactly

## Question 19
Tests need small text PDFs (uploads, website PDFs, page ranges). How should they be made?

A) A test helper that writes minimal valid text PDFs in code (a few dozen lines; no new dependency, any page count and text) (Recommended)

B) Add `reportlab` as a dev dependency to generate PDFs

C) Commit a few small binary PDF fixtures

X) Other (please describe after [Answer]: tag below)

[Answer]: A, no new dependency and works with property tests

## Question 20
Should there be a script to re-run the live model check, outside the test suite?

A) Yes: add `scripts/check_model.py`, a cleaned-up version of today's D10 check (function calling, structured output, embedding at the chosen dimension), run by hand with `uv run python scripts/check_model.py`; it is not part of pytest or CI (Recommended: teammates can confirm their own key and the models before U3-U5)

B) No; the D10 record in `audit.md` is enough

X) Other (please describe after [Answer]: tag below)

[Answer]: A, teammates can use before U3-U5 but i will use my key for the entire project
