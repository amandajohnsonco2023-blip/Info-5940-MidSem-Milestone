# U4 Agent Core and Study Guides: Tech Stack Decisions

**Unit**: U4 Agent Core and Study Guides
**Driver**: Ram Vaidya
**Related**: [`nfr-requirements.md`](nfr-requirements.md)

**Fixed earlier (not revisited)**: everything in U1's and U2's tech-stack decisions: Python 3.12+, uv, FastAPI, Pydantic v2, pydantic-settings, Jinja2, HTMX, SQLModel + SQLite, markdown-it-py, `google-genai`, numpy (U3), pytest, pytest-cov, ruff, Hypothesis. Models `gemini-3.5-flash-lite` and `gemini-embedding-001` (D10).

---

## 1. Libraries

**U4 adds no dependency.** `pyproject.toml` and `uv.lock` do not change.

| Need | Choice | Why |
|---|---|---|
| Agent loop, tool calls | U2's `ModelClient.generate` with `ToolDeclaration`s | Keeps `google-genai` inside `app/llm/` (U4-MAINT-1) |
| Tool argument checks and declaration schemas | Pydantic v2 models; `model_json_schema()` for `ToolDeclaration.parameters` | Same models validate and declare (BR-U4 section 13.2) |
| Parsing guide Markdown into sections and blocks | markdown-it-py tokens (already used by `render_markdown`) | Same parser that renders the text (BR-U4-4.1) |
| Version comparison | Python's standard `difflib` | Line diffs of block text (BR-U4-8.11) |
| Rendering | U1 `render_markdown`, Jinja2 autoescaping | FR-7.7 |

## 2. Settings and Constants

### 2.1 Settings (`app/config.py`, `.env.example`)

| Setting | Default | Limits | Owner | Notes |
|---|---|---|---|---|
| `GEMINI_TIMEOUT_SECONDS` | **60** (was 30) | 5-120 (unchanged) | U2 | U4-REL-2; U2 owner review |
| `THIN_THRESHOLD` | 2 | ≥ 1 | U4 (shared with U5) | BR-U4-7.3 |
| `GUIDE_TIME_BUDGET_SECONDS` | 150 | 30-600 | U4 | U4-PERF-4 |

### 2.2 Constants (`app/agent/limits.py`)

| Constant | Value | Trace |
|---|---|---|
| `guide_caps(lectures)` | steps `min(6 + L, 24)`, tool calls `min(10 + 3L, 60)`; whole course L = 8 | U4-PERF-3 |
| `CHAT_CAPS` | 6 steps, 8 tool calls *(confirmed by U5, U5-PERF-3)* | U4-PERF-5 |
| `ANALYZE_CAPS` | 8 steps, 12 tool calls per lecture *(changed from the provisional 30 and 60 by U5, U5-PERF-5)* | U4-PERF-5 |
| `RETRIEVE_TOP_K_MAX` / `_DEFAULT` | 12 / 8 | U4-PERF-6 |
| `MAX_TOPICS` | 5 | U4-PERF-7 |
| `MAX_SOURCE_TITLES` | 60 | BR-U4-6.4 |
| `COMPARE_PASSAGES_MIN` / `_MAX` | 2 / 12 | BR-U4-2.4 |
| `GET_WEIGHTS_MAX_IDS` | 30 | BR-U4-2.4 |

## 3. Testing

| Need | Decision |
|---|---|
| Model | U2's `FakeModelClient` with `queue_turn` scripts; a small helper in `tests/u4_helpers.py` builds turns (tool calls with signatures, final text) and seeds courses with notes, a conflict, gaps, an anonymous note and an endorsement |
| Clock | Injected clock (U1's pattern) for the time budget |
| Hypothesis profiles | U1's `dev` (100) and `ci` (200); the citation-validator properties use `@settings(max_examples=500)` when `HYPOTHESIS_PROFILE=ci` (U4-TEST-4) |
| Shared generators (`tests/strategies.py`, PBT-07) | `guide_markdown()` (headings, paragraphs, lists, with random valid and invalid `[P..]`/`[C..]` markers and their expected results); `agent_scripts()` (sequences of text, tool calls, invalid arguments, unknown tools, empty turns); `lecture_counts()` (lectures with note counts and thresholds); `guide_scopes()` (exam, range, whole) |
| Database-backed properties | `deadline=None` with a comment, as in U1 (stateful version-number test) |
| Live check | No new script: the CP4 spot check uses the running app with the driver's key (U4-TEST-3); `scripts/check_model.py` (U2) confirms the key first |

## 4. Changes Outside U4 (for owners' review)

| File | Change | Owner |
|---|---|---|
| `app/config.py`, `.env.example` | `GEMINI_TIMEOUT_SECONDS` default 30 → 60; new `THIN_THRESHOLD`, `GUIDE_TIME_BUDGET_SECONDS` | U1 (settings), U2 (timeout) |
| `app/sources/` `remove_source_rows` | Null `guide_citations.source_id` (BR-U4-9.1) | U2 |
| `app/templates/base.html` | "Guides" link in the course navigation | U1 |
| `app/factory.py` | Register the guides router | U1 |
