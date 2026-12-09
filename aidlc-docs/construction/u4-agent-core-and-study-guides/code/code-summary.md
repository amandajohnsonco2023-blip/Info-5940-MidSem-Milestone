# U4 Agent Core and Study Guides: Code Summary

**Stage**: CONSTRUCTION - Code Generation (U4), plan Step 20
**Driver**: Ram Vaidya. **Branch**: `unit/u4-agent-core-and-study-guides`.
**Generated**: 2026-12-09 on a Mac without `uv` or Python 3.12, so no test could run while the code was written (the driver later installed `uv`; results in section 4). What was checked locally:
- Every new or changed Python file compiles (`py_compile`, Python 3.9).
- A script found no unused imports and no line over 100 characters in the U4 files.
- Every guide template parses with Jinja2 and renders with stand-in data, with strict undefined variables.

The full suite (`ruff check`, pytest with Hypothesis, database, web and timing tests) is for the driver to run in the Codespace (plan Step 18). Results are recorded in section 4 when available.

## 1. Created files

- **Agent core:**
  - `app/agent/`: `__init__.py`, `limits.py`, `errors.py`, `progress.py`, `citations.py`, `messages.py`, `context.py`, `registry.py`, `runner.py`, `profiles.py`, `prompts.py`
  - `app/agent/tools/`: `__init__.py`, `common.py`, `course.py`, `retrieval.py`, `conflicts.py`, `coverage.py`
- **Coverage:** `app/coverage/`: `__init__.py`, `gaps.py`, `report.py`
- **Guides:** `app/guides/`: `__init__.py`, `scopes.py`, `document.py`, `models.py`, `assembly.py`, `compare.py`, `views.py`, `service.py`, `cleanup.py`, `routes.py`, `wiring.py`
- **Templates:** `app/templates/guides/`
  - Pages: `index.html`, `new.html`, `progress.html`, `version.html`, `compare.html`, `confirm_delete.html`
  - Partials: `partials/progress_status.html`, `partials/coverage.html`, `partials/citations.html`, `partials/cite_links.html`, `partials/disagreement.html`
- **Tests:** the counts are test functions; Hypothesis and `parametrize` add cases.
  - `tests/u4_helpers.py`
  - Unit: `tests/unit/test_coverage_gaps.py` (8), `tests/unit/test_citations.py` (21), `tests/unit/test_agent_rules.py` (6), `tests/unit/test_guide_rules.py` (4), `tests/unit/test_guide_assembly.py` (6)
  - Service: `tests/services/test_agent_runner.py` (12), `tests/services/test_agent_tools.py` (18), `tests/services/test_guides.py` (25), `tests/services/test_guides_stateful.py` (1 state machine)
  - Web: `tests/web/test_guides_web.py` (19)
  - Integration: `tests/integration/test_cp4.py` (1)

## 2. Modified files (for review by the earlier units' owners)

| File | Owner | Change |
|---|---|---|
| `app/config.py` | U2 | **`GEMINI_TIMEOUT_SECONDS` default 30 → 60** (U4-REL-2: a guide's final turn writes a long answer). Adds `THIN_THRESHOLD` (default 2, at least 1) and `GUIDE_TIME_BUDGET_SECONDS` (default 150, 30-600) |
| `.env.example` | shared | The three settings above |
| `app/sources/service.py` | U2 | `remove_source_rows` calls `clear_guide_citations` after `remove_trust_rows` (BR-U4-9.1; U2's documented extension point) |
| `app/factory.py` | U1 | Composition root: `guides.install(app)` after U3's install |
| `app/db.py` | U1 | `app.guides.models` added to `MODEL_MODULES` |
| `app/templates/base.html` | U1 | "Guides" course nav link after "Notes" (`course-nav-guides-link`) |
| `app/static/app.css` | U1 | Guide styles (disagreement block, citation links, diff lines) |
| `tests/strategies.py`, `tests/unit/test_pure_imports.py` | shared | U4 generators; U4 pure modules added to the import check, plus a check that U4 never imports the Gemini SDK |
| `tests/web/test_settings_env.py` | shared | U4 settings from a copied `.env.example`, and their limits |
| `tests/web/test_timing.py` | shared | Guides, version and compare pages with 50 guides × 10 versions (U4-PERF-8) |

## 3. Stories

| Story | Status |
|---|---|
| US-7.1 Generate an exam guide | Code and tests generated |
| US-7.2 Read a guide with citations | Code and tests generated (citation links, Sources list, trust badges, "No source", "(removed note)") |
| US-7.3 Coverage gaps | Code and tests generated |
| US-7.4 Range and whole-course guides | Code and tests generated |
| US-7.5 Versions, regenerate and compare | Code and tests generated |
| US-7.6 Delete a guide or version (new, Could) | Code and tests generated; story added in carry-back |
| US-8.1 Disagreements (U4 part) | Disagreement blocks from U3 snapshots, placed by the model or by code |
| US-8.2 Resolve (U4 part) | Resolved conflicts show "Resolved by course staff" first, other versions beneath |
| US-4.5 (U4 part) | Deleting a note keeps the citation as "(removed note)" |

## 4. Test results (plan Step 18)

Run 2026-12-09 on the driver's Mac, after the driver installed `uv` with Homebrew (Python 3.12, `uv sync`):

```bash
uv run ruff check .
HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov
```

- `ruff check`: all checks passed.
- First run: 1025 passed, 2 failed. Both failures were in `tests/web/test_guides_web.py`: the tests looked for "Lecture 3: Trees (no notes)" in the raw HTML, where the lecture name is a link (`Trees</a> (no notes)`). The page was right; the two tests now compare the visible text (a `visible()` helper strips tags). No application code changed.
- Second run: **1027 passed** (U1-U4; 1 warning from a dependency), total coverage **96.46%** (threshold 80%).
- U4 modules: `agent/runner.py`, `context.py`, `messages.py`, `profiles.py`, `progress.py`, `limits.py`, `coverage/gaps.py`, `coverage/report.py`, `guides/compare.py`, `guides/models.py` 100%; `agent/citations.py` 98%; `agent/registry.py` 93%; `agent/tools/*` 95-100%; `guides/assembly.py` 98%; `guides/views.py` 98%; `guides/service.py` 91%; `guides/cleanup.py` 88% (routes are omitted from coverage by the project config).

### Live CP4 check and fixes (plan Step 19)

Run 2026-12-09 on the driver's Mac with the driver's key and eight dummy notes (details in `audit.md`). Everything passed except disagreement placement: the disagreement went to "Other disagreements" instead of Lecture 3. Fixes:
- `app/agent/citations.py`: `normalize_markers` and `split_conflict_lines`. A disagreement marker directly under a line of text, or written as `C4`, `**C4**` or `\[C4\]`, now places the disagreement; escaped `\[P3\]` counts as a citation.
- `app/agent/tools/conflicts.py`: `shared_lecture` fills in the lecture when the model gives none.
- `app/agent/prompts.py`: asks for `lecture_id`, a blank line around each disagreement marker, and plain-text formulas (the app does not render LaTeX).
- Tests: 14 citation tests (including the new property, which fails without the fix), 4 compare-tool cases, 1 prompt test.

After the fixes: `ruff check` passes; **1045 passed**, coverage **96.47%**. A regenerated guide (version 3: 12 s, 4 model turns, 10 tool calls) showed the disagreement under "Lecture 3 › Loss function", no "Other disagreements" section, no LaTeX and no "No source" lines.

## 5. Notes for review

- **Logging.** U4 logs tool names, outcomes, durations and counts only (U4-SEC-3). U3's `ConflictService.compare` logs the normalized topic (`Comparison on %r`), and in a guide run that topic is written by the model. It is a short topic, not note text. It is listed here so U3's owner can decide whether to keep it.
- **Prompts for U5.** `CHAT_SYSTEM_PROMPT` and `ANALYZE_SYSTEM_PROMPT` are placeholders. U5's Functional Design writes them (BR-U4-3.2, 3.3).
- **Private helper.** The empty-scope check calls U3's `RetrievalService._candidates` so it counts exactly what retrieval would search. If U3 prefers, this can become a public `has_candidates` method.

## 6. Open items for U5

| Item | Where |
|---|---|
| Chat and course analysis use `AgentRunner(build_registry()).run(CHAT_PROFILE or ANALYZE_COURSE_PROFILE, ctx, message, on_progress)` with a `ToolContext` | `app/agent/runner.py`, `profiles.py`, `context.py` |
| Coverage view: `compute_coverage(session, clock, course_id, has_schedule, lecture_labels, settings.thin_threshold)` returns a `CoverageReport` | `app/agent/tools/coverage.py`, `app/coverage/report.py` |
| Citation checking for chat answers: `CitationValidator().validate(text, run.retrieved_sources(), run.conflict_ids())` | `app/agent/citations.py` |
| The coverage partial can be reused: `guides/partials/coverage.html` (needs `coverage` and `course_ctx`) | templates |
