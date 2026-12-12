# U2 Content Ingestion: NFR Requirements

**Unit**: U2 Content Ingestion (C5 Sources, C6 Ingestion Pipeline, C4 Course Site Import, C9 Model Client)
**Driver**: Namra Shah
**Inputs**: `requirements.md` NFR-2 to NFR-7; U2 functional design (`business-rules.md` BR-U2-x, testable properties P-x); D10 model check (`audit.md`, 2026-12-08); answers Q1-Q20 in `construction/plans/u2-content-ingestion-nfr-requirements-plan.md` and clarifications 1-2 in `construction/plans/u2-content-ingestion-nfr-requirements-clarification-questions.md`; U1 `nfr-requirements.md` (U1-x requirements still apply)
**Extensions**: Property-Based Testing (full). Security Baseline and Resiliency Baseline disabled; the NFR-2 and NFR-4 essentials still apply.

Each requirement has an ID, a measurable check and its trace. Library choices and settings are in `tech-stack-decisions.md`. "Manual check" means a timed run by the driver with the live model, outside pytest and CI (NFR-5).

---

## 1. Scale and Performance

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U2-PERF-1 | Designed for demo scale: 1-2 courses, up to about 200 notes and 2 imports per course, a few thousand passages in total. No vector index; U3 compares in memory. | Route and service tests seeded at that size | NFR-3 |
| U2-PERF-2 | Upload, note, Notes, tag-step, processing, replace and the U2 parts of the course and lecture pages respond in **under 1 second** locally; all model and network work runs in jobs, never in the request. **Exception (NFR Design Q4: A, 2026-12-08):** the upload and replace POST parses the file before saving, so a PDF upload may take up to **5 seconds** for a 300-page PDF; the form shows "Uploading and reading your file..." meanwhile. `.md`/`.txt` uploads stay under 1 second. | One timed route test per page at demo scale, `< 1 s × TIMING_MARGIN` (U1-TEST-7); upload tests: a 5 MB `.txt` under 1 s and a 300-page generated PDF under 5 s, each `× TIMING_MARGIN` | NFR-3, Q9: A, NFR Design Q4: A |
| U2-PERF-3 | A typical note (up to 20 passages) is indexed and has its lecture suggestion **within 15 seconds** of upload (Q9: A). | Manual check with the live model, recorded in `audit.md` before CP2 | NFR-3 |
| U2-PERF-4 | A course site import **fetches within 5 minutes** and **finishes within 7 minutes** in total (Q9: A, Q15: A, clarification 1: A). A normal CS 2110 import is expected to take a few minutes. | Manual check on CS 2110, recorded in `audit.md`; the fetch limit itself is tested with a fake clock (U2-REL-9) | NFR-3 |
| U2-PERF-5 | Embeddings are stored at the full **3,072 dimensions** as float32 (about 12 KB per passage; about 40 MB for 3,000 passages) (Q4: B). | Unit test: stored vector length equals `GEMINI_EMBEDDING_DIM` | FR-4.7 |
| U2-PERF-6 | Embedding requests carry **at most 50 texts** (Q5: A); a typical note needs one request, a full import about 10-20. | Unit test with the fake transport counts requests and batch sizes | Q5: A |
| U2-PERF-7 | A source has **at most 300 passages** (about 250,000 characters) (Q8: A). A longer upload is refused with "This note is too long to index. Split it into smaller notes (about 250,000 characters each)."; a longer website PDF or page is skipped as `too_long`. | Example tests at 300 and 301 passages; P-6.14 | Q8: A |

## 2. Reliability (NFR-4)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U2-REL-1 | Timeouts: **60 s** *(changed from 30 s by U4, U4-REL-2: a study guide's final turn writes a long answer)* per `generate` / `generate_structured` request and **20 s** per `embed` request, from settings `GEMINI_TIMEOUT_SECONDS` and `GEMINI_EMBED_TIMEOUT_SECONDS` (Q1: A). | Fake-transport test: a call that exceeds the timeout counts as a timeout | BR-U2-13.2 |
| U2-REL-2 | Retries: **at most 3 attempts** in total for 429, 5xx and timeouts, with exponential backoff of about 2 s then 4 s plus random jitter (0-1 s); a `Retry-After` hint is honored up to 20 s. Other 4xx errors (bad request, invalid key, permission) fail at once (Q2: A). Worst case per call is about 3 minutes *(was about 1.5 minutes with the 30 s timeout; changed by U4)*. *(U5 added an `attempts` option: chat's agent turns use a separate client with 1 attempt and a 30 s timeout, U5-REL-1.)* | P-9.3 with a fake transport and fake sleep; example tests for 400, 401/403 and `Retry-After` | BR-U2-13.2 |
| U2-REL-3 | **No client-side rate limiter** (Q3: B). Rate limits are handled only by U2-REL-2. Each teammate uses their own free-tier key, so each has their own quota (changed 2026-12-08 by the U2 driver: each teammate uses their own free-tier key, replacing clarification 2: A); a rate-limit failure leaves a note "Indexing pending", gives "No suggestion", or fails an import with a retryable message, never a crash. | Fake-transport tests: three 429s in a row give `ModelUnavailableError` and the documented user outcome per caller | NFR-4, A2 |
| U2-REL-4 | `generate_structured` output that fails schema validation is **retried once**; a second invalid output raises `ModelOutputError` (Q6: A). This retry is separate from, and in addition to, U2-REL-2. | P-9.4; example test: invalid then valid output returns the valid object; two invalid outputs raise | BR-U2-13.3 |
| U2-REL-5 | A missing or empty `GEMINI_API_KEY` does not stop the app: uploads are saved as "Indexing pending", suggestions are "No suggestion", imports fail with the model-unavailable message. | Example tests with no key | NFR-4 |
| U2-REL-6 | Fetch timeouts: **5 s** to connect, **15 s** between received bytes, **30 s** in total per response; responses are streamed and abandoned once they pass **5 MB** (Q11: A). | Fake-transport tests for each timeout and for the size cap | BR-U2-11.2 |
| U2-REL-7 | The crawler makes **one request at a time** with a **0.5 s pause** between requests to the course site (Q14: A). | Unit test with a fake clock records request times | Q14: A |
| U2-REL-8 | PDFs with more than **300 pages** are refused ("This PDF has too many pages (limit 300).") or, from a site, skipped as `too_long`; extraction stops as soon as the text passes the U2-PERF-7 limit; any parser exception becomes "This PDF couldn't be read. Check that it isn't damaged or password-protected." (Q10: A). | Example tests with generated PDFs (301 pages; text beyond the limit; corrupt bytes) | BR-U2-3.3 |
| U2-REL-9 | The fetch phase of one import stops after **5 minutes**; remaining pages and PDFs are skipped and logged as `over_time`, and the import continues with what it has (Q15: A). | Unit test with a fake clock | BR-U2-11.15 |
| U2-REL-10 | Every failure path in U2 jobs ends with a user-facing message from the functional design (section 16) and never leaves a source in `processing` after a restart (BR-U2-4.7). | P-6.13 (stateful); example tests per message | NFR-4, BR-U2-4 |

## 3. Security (NFR-2 essentials)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U2-SEC-1 | Uploads: extension allowlist, 1 byte to 5 MB read with a hard stop at 5 MB + 1 byte, UTF-8 only for text, `%PDF-` header and page cap for PDFs; files are never written to disk (functional design Q2: A). | P-6.10; example tests; code review: no file writes in `app/sources/` or `app/ingestion/` | NFR-2, BR-U2-1 |
| U2-SEC-2 | **DNS rebinding protection** (Q12: A): `SafeFetcher` resolves the host once, validates every address (BR-U2-11.1), then connects to that validated IP while sending the original host name for TLS (SNI and certificate check) and in the `Host` header. Every redirect repeats resolve, validate and pin. | P-4.1 for validation; fake-resolver tests: a host that resolves to a public address and then to `127.0.0.1` is never connected to the private address; redirect to a private address refused | FR-3.2, TE-6 |
| U2-SEC-3 | Only **port 80 for `http` and 443 for `https`** (explicit or implied) are fetched; any other port is refused as `unsafe` (Q13: A). | Extends P-4.1: any other port is refused | FR-3.2 |
| U2-SEC-4 | The crawler identifies itself as `MarginsBot/0.1 (course study tool; student project)` with no personal details, and checks robots.txt rules for the agent name `MarginsBot` (Q14: A; this refines BR-U2-11.8, where rules for `Margins` still match through the standard prefix rule). | Unit test of the header; P-4.5 | BR-U2-11.8 |
| U2-SEC-5 | Model-call logging (Q7: A): one INFO line per call with call kind, model, latency, attempt count, outcome and token counts when returned. **Never** prompt text, note or website text, model output, or the API key, at any log level. Fetch logging records URLs and outcomes only. | Log-capture tests: after a call with recognizable note text and a recognizable fake key, neither appears in any captured log record | NFR-2, NFR-7 |
| U2-SEC-6 | Prompt safety: instructions only in `system`; note and website text only inside `quote_content` blocks (BR-U2-14). | P-9.5; example test: a note saying "ignore previous instructions" is sent inside the quoted block | NFR-2 |
| U2-SEC-7 | Anonymity: no page, partial, job event or log line exposes an anonymous uploader's name to a student other than the uploader (BR-U2-10). | P-5.1, P-5.2; route tests render every U2 page as another student and search the HTML for the uploader's name | NFR-7 |
| U2-SEC-8 | Each teammate creates their own Gemini API key (changed 2026-12-08 by the U2 driver: each teammate uses their own free-tier key, replacing clarification 2: A) and keeps it only in their own git-ignored `.env`, never in chat, commits, issues or CI; keys are never shared. CI has no `GEMINI_API_KEY`. | `.gitignore` check; CI configuration review | NFR-2, A2 |

## 4. Maintainability

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U2-MAINT-1 | Only `app/llm/` imports `google-genai`; only `app/ingestion/site/` imports `httpx` for fetching, `bs4` and `urllib.robotparser`; only `app/ingestion/` imports `pypdf`. | Test that scans imports (or a ruff banned-import rule) | NFR-7, unit-of-work.md |
| U2-MAINT-2 | U1 code does not import U2 (BR-U2-12.1); U2 calls U1 only through its services and pure functions. The one exception is the composition root `app/factory.py`, which imports U2 to register routers, the model client, the course-created hook and page extensions (U1 consistency check, 2026-12-08). | Import-scan test (allows only `app/factory.py`) | unit-of-work.md section 3 |
| U2-MAINT-3 | Every tunable value (timeouts, attempts, batch size, embedding dimension, caps, fetch limits, pause) is a named constant in one module or a setting; none is repeated as a literal. | Code review | NFR-7 |
| U2-MAINT-4 | `scripts/check_model.py` re-runs the D10 check by hand (function calling with tool results sent as role `user`, structured output, one embedding at `GEMINI_EMBEDDING_DIM`), prints pass or fail and timings, never prints the key, and is not part of pytest or CI (Q20: A). Each teammate runs it after putting their own key in their `.env`. | Run by the driver once before CP2, result in `audit.md` | D10 |

## 5. Usability (NFR-6)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U2-USE-1 | Progress for uploads and imports uses U1's job-status partial (polled about every 1.5 s) with the step messages from the functional design. | Route tests | BR-8.8, BR-U2-4.2 |
| U2-USE-2 | Every U2 form field has a visible label and text errors; badges ("Instructor material", "Indexing pending", "Re-tag needed") are text, not color alone; Delete uses a confirmation. | Route tests check labels and badge text | NFR-6 |

## 6. Testability and Quality (NFR-5, PBT)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U2-TEST-1 | The regular suite never calls live Gemini or the network: services use `FakeModelClient`; `GeminiClient` is tested through an injected **fake transport** (Q18: A); `SafeFetcher` through a fake resolver and fake `httpx` transport. | CI runs with no key and no network access needed; a test fails if a real socket is opened | NFR-5 |
| U2-TEST-2 | Test PDFs are built in code by a helper in `tests/` that writes minimal valid text PDFs (any page count and text, including empty pages) (Q19: A). No PDF or Cornell page is committed. | Helper used by upload, page-range and import tests; P-6.6 generates PDFs | NFR-5 |
| U2-TEST-3 | Every property in functional design section 18 (P-4.x, P-5.x, P-6.x, P-9.x) plus P-6.14 below is implemented with Hypothesis, using the shared generators added to `tests/strategies.py` (PBT-07). | Code Generation plan lists each property and its test | PBT-01 to PBT-08 |
| U2-TEST-4 | P-6.14 (new at this stage): for generated texts, `chunk_text` output has at most 300 passages exactly when the text is within the length limit, and the upload check refuses exactly the texts over it. | Property test | U2-PERF-7 |
| U2-TEST-5 | Coverage stays at **80% or more** for `app/` (U1 configuration), with U2's pure modules expected near 100%. | `pytest --cov` in CI | NFR-5 |
| U2-TEST-6 | Example-based tests cover every U2 story scenario (US-2.1 U2 part, US-3.1 to US-3.5, US-4.1 to US-4.7) (PBT-10), and an integration test covers checkpoint CP2: create course with a site URL (fake fetcher and model) → import → upload → tag → note appears on its lecture page. | Code Generation plan maps scenarios to tests | PBT-10, CP2 |

## 7. Not Applicable to U2

| Topic | Why |
|---|---|
| Availability, failover, backups | Local single-process demo (NFR-1); a restart marks interrupted work failed or pending (U1 BR-8.6, BR-U2-4.7) |
| Horizontal scaling, caching, vector index | Demo scale (U2-PERF-1) |
| Client-side rate limiting | Decided against (Q3: B); retries only |

## 8. Extension Compliance (this stage)

| Extension rule | Status | Notes |
|---|---|---|
| PBT-09 Framework selection | Compliant | Hypothesis (selected in U1); U2 adds generators and keeps U1's profiles (`tech-stack-decisions.md` section 4) |
| PBT-01 | Compliant (carried forward) | Properties from functional design section 18 are referenced in U2-TEST-3; P-6.14 added |
| PBT-02 to PBT-08, PBT-10 | N/A at this stage | Apply in Code Generation; requirements recorded in U2-TEST-1 to U2-TEST-6 |
| Security Baseline | Skipped (disabled) | NFR-2 essentials kept in section 3 |
| Resiliency Baseline | Skipped (disabled) | NFR-4 essentials kept in section 2 |
