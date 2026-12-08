# U2 Content Ingestion: Code Summary

**Stage**: CONSTRUCTION - Code Generation (U2), Step 22
**Driver**: Namra Shah
**Branch**: `unit/u2-content-ingestion`
**Plan**: `construction/plans/u2-content-ingestion-code-generation-plan.md` (22 steps, all done)
**Details**: [`business-logic-summary.md`](business-logic-summary.md) (modules, decisions CD1-CD20, property map), [`web-and-frontend-summary.md`](web-and-frontend-summary.md) (routes, templates, `data-testid`s, WD1-WD7)

---

## 1. Files Created

| Area | Files |
|---|---|
| Model client (C9) | `app/llm/__init__.py`, `types.py`, `messages.py`, `prompting.py`, `transport.py`, `gemini.py`, `unavailable.py`, `fake.py`, `deps.py` |
| Sources (C5) | `app/sources/__init__.py`, `enums.py`, `models.py`, `views.py`, `forms.py`, `rules.py`, `presenter.py`, `service.py`, `pages.py`, `routes.py`, `wiring.py` |
| Ingestion (C6) | `app/ingestion/__init__.py`, `limits.py`, `models.py`, `parsing.py`, `chunking.py`, `suggest.py`, `vectors.py`, `service.py` |
| Site import (C4) | `app/ingestion/site/__init__.py`, `limits.py`, `urls.py`, `robots.py`, `html_text.py`, `outline.py`, `fetch.py`, `extract.py`, `service.py`, `routes.py` |
| Templates | `app/templates/sources/` (`upload.html`, `processing.html`, `tags.html`, `note.html`, `replace.html`, `notes.html`, `partials/`: `upload_form.html`, `processing_status.html`, `lecture_checkboxes.html`, `replace_form.html`, `source_item.html`, `source_list.html`, `course_sections.html`, `lecture_sections.html`) |
| Script | `scripts/check_model.py` |
| Tests | `tests/pdf_builder.py`, `tests/u2_helpers.py`, `tests/llm/fakes.py`, `tests/ingestion/site/fakes.py`, `tests/unit/test_llm_rules.py`, `test_ingestion_rules.py`, `test_source_rules.py`, `test_site_rules.py`, `tests/services/test_gemini_client.py`, `test_sources.py`, `test_safe_fetch.py`, `test_site_import.py`, `test_u1_extensions.py`, `tests/web/test_sources_web.py`, `test_import_web.py`, `tests/integration/test_cp2.py` |

## 2. U1 Files Modified (for U1-owner review)

| File | Change | Why |
|---|---|---|
| `app/config.py` | `gemini_embedding_dim`, `gemini_timeout_seconds`, `gemini_embed_timeout_seconds`; an empty `GEMINI_API_KEY` means no key | NFR tech-stack 2; CD10 |
| `app/db.py` | `MODEL_MODULES` lists `app.sources.models`, `app.ingestion.models` | New tables |
| `app/factory.py` | `create_app(..., model_client=None, fetcher_factory=None)`; calls `app.sources.wiring.install` and its startup step | Composition root (r1, r3) |
| `app/courses/services.py`, `app/courses/requests.py` | Optional `on_course_created` callback, called once after commit; failures logged | BR-U2-12 |
| `app/courses/routes.py` | Passes the hook from `app.state`; merges page extensions into the course and lecture pages | r2 |
| `app/web/deps.py` | `get_on_course_created`, `page_extensions` | r2 |
| `app/jobs/services.py` | `latest_for_course` | BR-U2-15.6 |
| `app/logging_setup.py` | `RedactingFilter` rewrites only records that contain a secret | **Pre-existing U1 bug** fixed (CD20): uvicorn access-log lines failed on every request |
| `app/templates/course.html`, `lecture.html`, `base.html`, `app/static/app.css` | Notes column and U2 sections when U2 context is present; Notes and Upload links; U2 styles | frontend-components 2, 7 |
| `tests/conftest.py` | Autouse guard: any non-loopback connection or DNS lookup fails the test | U2-TEST-1 |
| `tests/web/conftest.py` | Every test app gets `FakeModelClient` and an empty `FakeInternet` | r1 |
| `tests/integration/test_cp1.py` | Passes the U2 fakes and switches off U2's course-created hook (CP1 checks U1 alone) | WD4 |
| `tests/strategies.py`, `tests/unit/test_pure_imports.py`, `tests/web/test_platform_web.py` | U2 generators; U2 pure modules in the import check; access-log regression test | PBT-07, U2-MAINT-1, CD20 |
| `pyproject.toml`, `uv.lock`, `.env.example`, `README.md` | `pypdf`, `beautifulsoup4`, `httpx`, `google-genai`; new settings; U2 instructions | tech-stack 1-2 |

## 3. Stories

| Story | Status |
|---|---|
| US-4.1 Upload a note | Done (CP2) |
| US-4.2 Tag a note to lectures | Done (CP2) |
| US-4.3 Choose how my name appears | Done (CP2) |
| US-4.4 Browse and read class notes | U2 part done; U3 adds badges and upvote counts (CP3) |
| US-4.7 Upload professor material | Done (CP2) |
| US-3.1 Import the course outline | Done (CP2) |
| US-3.4 No schedule found | Done (CP2) |
| US-2.1 Create a course (automatic import) | Done (CP2) |
| US-3.5 Browse the outline (counts, notes on lecture pages, "Not tied to a lecture") | U2 part done; U3 adds badges and upvotes (CP3) |
| US-4.5 Delete my note | U2 part done; U3 and U4 extend `remove_source_rows` |
| US-4.6 Replace my note | Done (CP2) |
| US-3.2 See exams | Done (CP2) |
| US-3.3 Refresh | Done (CP2) |

## 4. Tests and PBT Compliance

- **Results (2026-12-08):** `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov`: **681 passed** (284 U1 + 397 U2), coverage **96.38%** (gate 80%); after the completeness check the page-timing test runs at demo scale (25 lectures, 200 tagged notes, 20 website sources) and an end-to-end import test covers a same-site link redirecting to a private address (US-3.1); `ruff check` clean; `uv lock --check` consistent; CI passing on GitHub (run 48165087093, commit 0c37d6c).
- **Properties:** all 35 implemented (map in `business-logic-summary.md` section 5).

| Rule | Status |
|---|---|
| PBT-01 | Compliant: properties from Functional Design section 18 plus P-6.14, P-6.15 |
| PBT-02 Round-trip | P-6.1, P-6.8, P-6.12, P-6.15, P-9.1 |
| PBT-03 Invariant | P-4.1 to P-4.4, P-4.6 to P-4.8, P-5.1, P-5.4, P-5.5, P-6.2, P-6.3, P-6.5, P-6.7, P-6.11, P-6.14, P-9.2 to P-9.5 |
| PBT-04 Idempotence | P-4.3, P-5.3, P-5.4, P-6.4, P-6.7 |
| PBT-05 Oracle | P-4.5, P-4.7, P-4.9, P-5.2, P-5.3, P-5.5, P-5.6, P-6.4, P-6.6, P-6.9 to P-6.11 |
| PBT-06 Stateful | P-6.13 (`SourceLifecycle`, `RuleBasedStateMachine`) |
| PBT-07 Generators | U2 strategies in `tests/strategies.py`; `make_pdf` |
| PBT-08 Shrinking and reproducibility | U1 profiles unchanged; shrinking never disabled; `deadline=None` only on database-backed properties |
| PBT-09 Framework | Hypothesis |
| PBT-10 Examples alongside | Example tests for every story scenario (services, web, CP2) |

## 5. Manual Live Run (Step 21; details in `audit.md`)

| Check | Result | Target |
|---|---|---|
| `scripts/check_model.py` | PASS: function-calling round trip 1.07 s, structured 0.66 s, embedding 0.22 s (3,072 dims), one attempt each | D10 |
| CS 2110 Fall 2026 import | Succeeded in 120 s: 28 lectures with 2026 dates, 3 exams (`not_listed`), 26 website sources (8 HTML pages "Indexing pending" after free-tier rate limits) | Fetch ≤ 5 min, total ≤ 7 min (U2-PERF-4) |
| Linked-list note upload | Indexed and suggested "L13 Linked Data" in 3.0 s | ≤ 15 s (U2-PERF-3) |
| CS 3780 Fall 2026 import | "No lecture schedule was found" in 4.8 s, 1 website source | US-3.4 |

The live run found and fixed three things offline tests could not: Gemini 3's `thought_signature` requirement (CD17), outline input selection and dates without a year (CD18), and U1's access-log bug (CD20).

## 6. How to Run

```bash
uv sync
cp .env.example .env    # set SESSION_SECRET and the team's GEMINI_API_KEY
uv run python scripts/check_model.py
uv run fastapi dev app/main.py
uv run pytest --cov     # no key or network needed
```

## 7. Open Items for Later Units

| Item | For |
|---|---|
| Write `Source.weight` (default 1.0) through `WeightService`; add recompute calls to upload, replace and delete | U3 |
| Add upvotes, flags, endorsements and agreement records to `remove_source_rows` (the single delete step) | U3 |
| Read embeddings with `app.ingestion.vectors.unpack_vector`; search only `indexed` sources; embed queries with `EmbedTask.query` | U3 |
| Use `present_source` for every citation; show "(removed note)" for deleted sources (source IDs are never reused, CD14) | U4 |
| Replay agent turns with `ToolCall.signature` intact (Gemini 3 requirement, CD17) | U4 |
| Consider a simple rate limit or longer backoff if large imports regularly leave website pages "Indexing pending" (live run: 8 of 26); NFR Q3 chose retries only | Team decision |
