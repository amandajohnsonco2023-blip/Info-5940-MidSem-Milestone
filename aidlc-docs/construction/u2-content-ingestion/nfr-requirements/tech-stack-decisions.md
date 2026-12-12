# U2 Content Ingestion: Tech Stack Decisions

**Unit**: U2 Content Ingestion
**Driver**: Namra Shah
**Inputs**: answers Q1-Q20 and clarifications 1-2 (`construction/plans/u2-content-ingestion-nfr-requirements-plan.md`, `...-nfr-requirements-clarification-questions.md`); U1 `tech-stack-decisions.md` (all U1 choices still apply); D10 model check (`audit.md`, 2026-12-08)
**Related**: [`nfr-requirements.md`](nfr-requirements.md)

Version policy is U1's: a lower bound (`>=`) at the version `uv` resolves when the package is added, with exact versions locked in `uv.lock`.

---

## 1. Runtime Dependencies Added by U2

| Package | Bound | Used for | Decision and reason |
|---|---|---|---|
| `google-genai` | `>=3.8` (added 2026-12-08 for the D10 check) | `GeminiClient`: `generate_content` (text, tools, JSON schema output) and `embed_content` | Already chosen (TE-3, D10). Only `app/llm/` imports it (U2-MAINT-1) |
| `pypdf` | `>=` version resolved at Code Generation | `extract_pdf_text`, page count for the 300-page cap | **Chosen in this stage** (Q16: A): pure Python, BSD license, extracted real CS 2110 slide text during planning. Not chosen: `pymupdf` (AGPL, large binary), `pdfplumber` (slower, larger dependency tree) |
| `beautifulsoup4` | `>=` version resolved at Code Generation | `same_site_links`, `extract_html_text`, page titles; with Python's built-in `html.parser` | **Chosen in this stage** (Q17: A): tolerant of messy course pages, widely known, pure Python (brings `soupsieve`). Not chosen: `selectolax` (compiled, less familiar), built-in `html.parser` alone (more hand-written code) |
| `httpx` | already installed with `fastapi[standard]`; U2 lists it explicitly with the resolved bound | `SafeFetcher` (streaming, timeouts, custom transport for IP pinning) | **Chosen in this stage** (Q11: A, Q12: A): no new install; supports streaming and custom transports. Listed explicitly because U2 code imports it directly |
| Standard library | n/a | `urllib.robotparser` (robots.txt), `ipaddress` and `socket.getaddrinfo` (address checks), `hashlib` (content hash), `struct`/`array` (float32 blobs) | No new dependency |

No new development dependencies: test PDFs are built in code (Q19: A); `reportlab` not added.

---

## 2. New Settings (`.env` and `.env.example`)

Added to U1's `Settings` (pydantic-settings) and to `.env.example` with these defaults:

| Setting | Default | Rule | Source |
|---|---|---|---|
| `GEMINI_API_KEY` | (empty) | Secret (`SecretStr`), never logged; each teammate's own free-tier key, never shared; an empty value means "no key" (the app then uses `UnavailableModelClient`; CD10) | U1, clarification 2: A |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | | D10 |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` | | D10 |
| `GEMINI_EMBEDDING_DIM` | `3072` | One of 768, 1536, 3072; changing it requires re-indexing every source | Q4: B |
| `GEMINI_TIMEOUT_SECONDS` | `60` *(changed from `30` by U4, U4-REL-2)* | 5-120 | Q1: A |
| `GEMINI_EMBED_TIMEOUT_SECONDS` | `20` | 5-120 | Q1: A |

Fixed constants (in code, one module each, not settings):

| Constant | Value | Module | Source |
|---|---|---|---|
| `MAX_ATTEMPTS` | 3 (the default of `GeminiClient(..., attempts=)`; the chat client uses 1, *added by U5, U5-REL-1*) | `app/llm/gemini.py` | Q2: A |
| Backoff | 2 s, 4 s, + jitter 0-1 s; `Retry-After` honored up to 20 s | `app/llm/gemini.py` | Q2: A |
| `STRUCTURED_OUTPUT_RETRIES` | 1 | `app/llm/gemini.py` | Q6: A |
| `EMBED_BATCH_SIZE` | 50 | `app/ingestion/limits.py` | Q5: A |
| `MAX_PASSAGES_PER_SOURCE` | 300 | `app/ingestion/limits.py` | Q8: A |
| `MAX_PDF_PAGES` | 300 | `app/ingestion/limits.py` | Q10: A |
| `CHUNK_MAX_CHARS`, `CHUNK_OVERLAP`, `CHUNK_MIN_CHARS` | 1000, 150, 300 | `app/ingestion/limits.py` | FD Q9: A |
| `SUGGESTION_INPUT_CHARS` | 4000 | `app/ingestion/limits.py` | FD Q14: A |
| `MAX_HTML_PAGES`, `MAX_PDFS` | 20 (including the entry page), 15 | `app/ingestion/site/limits.py` | FD Q18: A |
| `MAX_RESPONSE_BYTES` | 5 × 1024 × 1024 | `app/ingestion/site/limits.py` | FD Q18: A |
| `OUTLINE_PAGE_CHARS`, `OUTLINE_EXTRA_PAGES` | 20000, 3 | `app/ingestion/site/limits.py` | FD Q21: A |
| Fetch timeouts | connect 5 s, read 15 s, total 30 s | `app/ingestion/site/limits.py` | Q11: A |
| `MAX_REDIRECTS` | 5 | `app/ingestion/site/limits.py` | BR-U2-11.2 |
| `ALLOWED_PORTS` | `{"http": 80, "https": 443}` | `app/ingestion/site/limits.py` | Q13: A |
| `REQUEST_PAUSE_SECONDS` | 0.5 | `app/ingestion/site/limits.py` | Q14: A |
| `FETCH_TIME_LIMIT_SECONDS` | 300 | `app/ingestion/site/limits.py` | Q15: A, clarification 1: A |
| `USER_AGENT` | `MarginsBot/0.1 (course study tool; student project)` | `app/ingestion/site/limits.py` | Q14: A |

---

## 3. Component Settings

### 3.1 GeminiClient (C9)
- Built on `google.genai.Client(api_key=..., http_options=HttpOptions(timeout=...))`; the client is created once at app startup when a key is set, and shared by all jobs.
- **Transport seam** (Q18: A): `GeminiClient` calls a small `GeminiTransport` protocol with two methods, `generate_content(model, contents, config)` and `embed_content(model, contents, config)`. Production uses `GoogleGenAITransport` (a thin wrapper over `client.models`); tests pass `FakeGeminiTransport` with scripted responses and exceptions. Sleeping goes through an injected `sleep` so retry tests run instantly.
- **Role mapping** (D10 finding): Margins `Message.role` `user` → `user`, `model` → `model`, `tool` → **`user`** with function-response parts. Gemini rejects role `tool` with 400 INVALID_ARGUMENT.
- **Tool calls**: automatic function calling is disabled; tool declarations are built from Pydantic JSON schemas; returned `function_calls` become `ToolCall`s.
- **Structured output**: `response_mime_type="application/json"` and `response_schema=<Pydantic model>`; the result is validated with Pydantic (U2-REL-4).
- **Embeddings**: `task_type` `RETRIEVAL_DOCUMENT` for `EmbedTask.document`, `RETRIEVAL_QUERY` for `EmbedTask.query`; `output_dimensionality = GEMINI_EMBEDDING_DIM`. Vectors are checked for count and dimension. The 3,072-dimension output from `gemini-embedding-001` is already normalized; vectors are L2-normalized anyway before storage so U3 can always use a dot product.
- **Error mapping**: 429, 5xx, timeouts and connection errors → retry, then `ModelUnavailableError`; other `ClientError` 4xx → `ModelUnavailableError` at once (message never includes raw provider text); schema failures → `ModelOutputError`.

### 3.2 Embedding storage
- `Passage.embedding` is a `BLOB` of little-endian float32 values (`array("f")`, byte-swapped on big-endian machines), 3,072 values = 12,288 bytes. Read back with `numpy` only in U3 if U3 chooses it; U2 needs no `numpy`.

### 3.3 SafeFetcher (C4)
- `httpx.Client` with `timeout=httpx.Timeout(connect=5, read=15, write=15, pool=5)`, plus a wall-clock check for the 30 s total; `follow_redirects=False` (redirects handled by U2 so each target is re-validated); streaming with `client.stream("GET", ...)` and a byte counter that stops at 5 MB.
- **IP pinning** (Q12: A): a custom transport connects to the validated IP address and sets the TLS server name (SNI) and certificate check to the original host, with the original `Host` header. Implementation detail (an `httpx` transport using `httpcore` with a pinned address, or a custom network backend) is chosen in NFR Design.
- One request at a time, 0.5 s pause between requests, User-Agent `MarginsBot/0.1 (course study tool; student project)`.

### 3.4 Parsing
- `pypdf.PdfReader(BytesIO(data))`; `len(reader.pages)` checked against 300 before extracting; text extracted page by page, stopping once the passage limit's character budget is passed; `reader.is_encrypted` → "couldn't be read".
- `BeautifulSoup(html, "html.parser")`; `script`, `style`, `noscript`, `template` removed before `get_text("\n")`.
- `urllib.robotparser.RobotFileParser.parse(lines)` on the fetched robots.txt; agent name `MarginsBot`.

### 3.5 Logging (Q7: A)
- Logger `app.llm`: one INFO line per call, for example `model call kind=structured model=gemini-3.5-flash-lite attempts=1 outcome=ok latency_ms=731 tokens_in=412 tokens_out=18`.
- Logger `app.ingestion.site`: one INFO line per fetched or skipped URL with outcome and reason.
- No content or key at any level; the `google_genai`, `google.genai`, `httpx`, `httpx2`, `httpcore` and `pypdf` loggers are kept at WARNING so they never log request lines or bodies and `pypdf` doesn't warn on every slightly malformed slide PDF (CD19).
- A failed outline extraction logs one WARNING with the error type and its cause's type, never the prompt (CD19).

---

## 4. Testing and PBT (PBT-08, PBT-09)

### 4.1 Framework
Hypothesis (PBT-09, selected in U1); U1's `dev` and `ci` profiles and `TIMING_MARGIN` apply unchanged. `deadline=None` is set (with a comment) on U2 properties that touch the database or build PDFs: P-5.6, P-6.6, P-6.13, P-6.14 when it builds PDFs.

### 4.2 Fakes and helpers
| Helper | Location | Purpose |
|---|---|---|
| `FakeModelClient` | `app/llm/fake.py` (shipped, used by later units' tests) | Scripted turns and structured outputs, deterministic embeddings at `GEMINI_EMBEDDING_DIM`, programmable failures, call log (BR-U2-13.6) |
| `FakeGeminiTransport` | `tests/llm/fakes.py` | Scripted provider responses and exceptions for `GeminiClient` tests (Q18: A) |
| Fake resolver and fake `httpx` transport | `tests/ingestion/site/fakes.py` | Serve generated HTML, PDFs, redirects, slow and oversized responses; record connected IPs (U2-SEC-2) |
| `make_pdf(pages: list[str]) -> bytes` | `tests/pdf_builder.py` | Minimal valid text PDFs (Q19: A), used by examples and Hypothesis strategies |
| Fake clock and sleep | `tests/helpers.py` (U1) extended | Pause, time limit and backoff tests without waiting |

### 4.3 Generators (PBT-07)
Added to `tests/strategies.py` as listed in functional design section 18.6, plus: PDF page lists for `make_pdf`, provider responses and failure sequences (429, 5xx, timeout, invalid JSON) for the fake transport, and DNS answer sequences for rebinding tests.

### 4.4 CI
No change to U1's workflow: `uv sync --locked`, ruff, pytest with `HYPOTHESIS_PROFILE=ci`. No `GEMINI_API_KEY` in CI; no network access is needed.

---

## 5. Scripts

| Script | Run | Purpose |
|---|---|---|
| `scripts/check_model.py` | `uv run python scripts/check_model.py` (by hand) | D10 check: function-calling round trip (tool result as role `user`), structured output with the lecture-suggestion schema, one embedding at `GEMINI_EMBEDDING_DIM`; prints pass/fail and timings, never the key (Q20: A, U2-MAINT-4) |

---

## 6. Considered and Not Chosen

| Option | Why not |
|---|---|
| Client-side rate limiter (Q3: A) | Driver chose retries only (Q3: B) |
| 768 or 1,536 embedding dimensions (Q4) | Demo load is small; full quality chosen (Q4: B) |
| `pymupdf`, `pdfplumber` (Q16) | License and size; speed |
| `selectolax`, built-in parser only (Q17) | Familiarity; hand-written code |
| `unittest.mock` of `google-genai` (Q18) | Brittle; hard to property-test |
| `reportlab` or committed PDFs (Q19) | Extra dependency; fixed content |
| Parallel fetching (Q14) | Heavier on department servers; more concurrency code |
| DNS re-resolution at connect (Q12) | Leaves the rebinding gap FR-3.2 is meant to close |
