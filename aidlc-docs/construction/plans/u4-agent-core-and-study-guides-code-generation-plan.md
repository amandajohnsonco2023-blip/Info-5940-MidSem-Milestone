# U4 Agent Core and Study Guides: Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation (unit U4). Part 1 plan approved 2026-12-09 by Ram Vaidya; Part 2 in progress
**Owner (driver)**: Ram Vaidya
**Branch**: `unit/u4-agent-core-and-study-guides`, from `unit/u3-trust-and-retrieval` at `f1b07f4` (U1 + U2 + U3). Rebase onto `main` once U3's pull request (#12) is merged (CP3).
**This plan is the single source of truth for U4 Code Generation.** Steps are done in order; each checkbox is ticked in the same interaction its work is done. Stories are built Must first, then Should, then Could; the Could parts (compare, delete) are in their own steps so they can be dropped if time runs short.

---

## 1. Unit Context

### 1.1 Inputs (approved 2026-12-09)
- Functional Design: `construction/u4-agent-core-and-study-guides/functional-design/` (`domain-entities.md`, `business-rules.md` BR-U4-1 to 13, `business-logic-model.md`, `frontend-components.md`); plan answers Q1-Q24 and clarifications 1-4.
- NFR Requirements: `nfr-requirements/` (U4-PERF, U4-REL, U4-SEC, U4-MAINT, U4-USE, U4-TEST) and `tech-stack-decisions.md` (no new dependency; settings and constants).
- NFR Design: `nfr-design/` (patterns AR1-AR6, AP1-AP3, AS1-AS6; `logical-components.md`).
- U3 `code-summary.md` (interfaces provided to U4).

### 1.2 Stories implemented

| Priority | Story |
|---|---|
| Must | [x] US-7.1 Generate a guide for an exam or range |
| Must | [x] US-7.2 Verify every statement (citations; section-level check with "No source" lines, clarification 1) |
| Must | [x] US-7.3 See what nobody covered (coverage gaps) |
| Must | [x] US-8.1 Disagreements in guides (U4 part) |
| Should | [x] US-7.4 Topic guide without a schedule |
| Should | [x] US-7.5 Revisit saved guides (compare is Could) |
| Should | [x] US-8.2 Resolved disagreements in guides (U4 part) |
| Should | [x] US-4.5 Delete my note (U4 part: "(removed note)") |
| Should | [x] US-6.2 Agreement scores (U4 part: `compare_passages` goes through U3) |
| Could | [x] US-7.5 compare versions |
| Could | [x] New US-7.6 Delete a guide or version (added to `stories.md` in Step 20) |

### 1.3 Dependencies (checked in the code at `f1b07f4`)
- **U1**:
  - `CourseContext`, `CourseRole`, `require_member`, `require_course_instructor` (`app/web/deps.py`), `Lecture` (number, title), `Exam` (name, first and last lecture).
  - `CourseStructureService.lectures_for_scope(course_id, scope)` with `ExamScope | RangeScope | WholeCourseScope`.
  - Jobs:
    - `JobKind.guide_generation` (not exclusive) and `JobService.create`, `add_event`, `get`, `build_view`.
    - `JobRunner.start(job, work)`, where `work(session, job_id) -> result_ref`. The runner itself marks the job succeeded, or failed with a `UserFacingError`'s message.
  - `run_with_rerun`, `render_markdown` (`app/web/markdown.py`), `app/web/htmx.py` (`render`, HX-Redirect), `partials/job_status.html`, `form_field.html`.
- **U2**:
  - `ModelClient.generate(messages, tools, system)`, plus `Message` (roles user, model, tool), `ToolCall` (with `signature`), `ToolResult` (dict content), `ToolDeclaration` and `ModelTurn`.
  - `ModelUnavailableError` and `ModelOutputError`. Both are `UserFacingError`s, so the registry re-raises them before any other handling.
  - `FakeModelClient` (`queue_turn`, `calls`), `quote_content`, `CONTENT_RULE`, `present_source` / `Viewer`.
  - `SourceService.list_lecture_counts`, `remove_source_rows`, and `app.state.model_client` (set in `app/sources/wiring.py`).
- **U3**: `RetrievalService.search(course_id, query, viewer, lecture_ids, kinds, top_k)`, `ConflictService.compare(ctx, topic, passages, lecture_id)` and `resolved_for_lectures(ctx, lecture_ids)`, `TrustService.course_has_endorsements`, `trust_summaries(ctx, source_ids)`, `WeightService.get_weights`, `remove_trust_rows`, `templates/trust/partials/trust_badges.html`.

### 1.4 Interfaces U4 provides to U5
`AgentRunner`, `AgentProfile` (`CHAT_PROFILE`, `ANALYZE_COURSE_PROFILE`), `ToolRegistry`, `ToolContext`, `RunState`, `CitationValidator`, `find_coverage_gaps` / `CoverageGap`, `THIN_THRESHOLD`.

### 1.5 Database entities owned
`Guide`, `GuideVersion`, `GuideCitation` with the unique constraints and indexes of NFR Design AP3. Created by `init_db` (no migration tool; same as U1-U3).

### 1.6 Code layout (new unless marked "edit")

```
app/
  coverage/
    __init__.py
    gaps.py                    pure: CoverageGap, GapStatus, find_coverage_gaps
  agent/                       C10
    __init__.py
    limits.py                  guide_caps, CHAT/ANALYZE caps, KEEP_RECENT_TOOL_RESULTS,
                               argument limits, MAX_TOPICS, MAX_SOURCE_TITLES
    errors.py                  AgentStopped, UngroundedOutput
    citations.py               pure: marker parse/format, CitationValidator, CitedOutput
    context.py                 ToolContext, RunState, ToolOutcome, AgentOutput
    registry.py                ToolSpec, ToolRegistry
    messages.py                pure: build_tool_messages (AP1)
    runner.py                  AgentRunner
    profiles.py                AgentProfile, guide_profile, CHAT_PROFILE, ANALYZE_COURSE_PROFILE
    prompts.py                 GUIDE_SYSTEM_PROMPT, FINAL_TURN_INSTRUCTION, U5 placeholders
    progress.py                pure: progress message functions (BR-U4-11)
    tools/
      __init__.py              build_registry()
      course.py                get_course_outline, list_sources_for_lecture
      retrieval.py             retrieve_passages, get_source_weights
      conflicts.py             compare_passages, get_resolved_conflicts
      coverage.py              find_coverage_gaps tool, coverage_report()
  guides/                      C12
    __init__.py
    enums.py                   GuideScopeKind, StopReason, GuideBlockKind
    scopes.py                  pure: scope keys, labels, GuideScopeChoice <-> GuideScope
    document.py                GuideDocument, StoredSection, StoredBlock,
                               DisagreementSnapshot, CoverageReport (Pydantic)
    compare.py                 pure: compare_documents -> VersionDiff
    assembly.py                assemble(cited, run, coverage, no_endorsements) -> GuideDocument
    models.py                  Guide, GuideVersion, GuideCitation
    views.py                   GuideSummary, GuideVersionView, ResolvedCitation, GenerationStart
    service.py                 GuideService
    cleanup.py                 clear_guide_citations
    routes.py                  pages and actions
    wiring.py                  install(app)
  templates/guides/            index.html, new.html, progress.html, version.html, compare.html,
                               confirm_delete.html, partials/progress_status.html,
                               citations.html, disagreement.html, coverage.html
  config.py                    (edit) THIN_THRESHOLD, GUIDE_TIME_BUDGET_SECONDS,
                               gemini_timeout_seconds default 60
  db.py                        (edit) add app.guides.models
  factory.py                   (edit, U1) call guides install
  sources/service.py           (edit, U2) remove_source_rows calls clear_guide_citations
  templates/base.html          (edit, U1) "Guides" nav link
.env.example                   (edit) new settings, timeout 60
tests/
  strategies.py                (edit) U4 generators
  u4_helpers.py                turn builders, CP4 seed course
  unit/test_coverage_gaps.py, test_citations.py, test_agent_rules.py, test_guide_rules.py
  unit/test_pure_imports.py    (edit) U4 pure modules
  services/test_agent_runner.py, test_agent_tools.py, test_guides.py, test_guides_stateful.py
  web/test_guides_web.py
  web/test_timing.py           (edit) guide pages
  integration/test_cp4.py
```

---

## 2. Steps

### Step 1: Settings
- [x] `app/config.py` (edit): `thin_threshold: int = Field(default=2, ge=1)`, `guide_time_budget_seconds: int = Field(default=150, ge=30, le=600)`, `gemini_timeout_seconds` default 30 → **60** (U4-REL-2). `.env.example` (edit) to match. Settings tests updated.

### Step 2: Pure modules (Must)
*Changed during generation (see `business-logic-summary.md` 1.1): no `app/guides/enums.py`; `BlockKind` in `app/agent/citations.py`, `GuideScopeKind` in `scopes.py`, `StopReason` in `app/agent/context.py`; `CoverageReport` in `app/coverage/report.py`.*
- [x] `app/coverage/gaps.py` (BR-U4-7.1).
- [x] `app/agent/limits.py`, `errors.py`, `progress.py` (BR-U4-11; built only from tool names, validated IDs and lecture titles).
- [x] `app/agent/citations.py`: marker parsing (`[P12]`, `[P12, P13]`, `[P12][P13]`, `[C3]`) and `CitationValidator.validate(text, retrieved, allowed_conflicts)` using markdown-it tokens (BR-U4-4.1 to 4.8).
- [x] `app/agent/messages.py`: `build_tool_messages(run, keep_recent)` (AP1: each passage once, last 10 tool calls keep search text, stubs with IDs and titles, model turns untouched).
- [x] `app/guides/enums.py`, `scopes.py`, `document.py`.

### Step 3: Pure tests and generators
- [x] `tests/strategies.py` (edit): `lecture_counts()`, `guide_markdown()` (headings, paragraphs, lists, tables, random valid and invalid markers, returning text plus the expected result), `guide_scopes()`, `tool_result_sequences()` (PBT-07).
- [x] Property tests named after their rule with the category in the docstring:
  - `tests/unit/test_coverage_gaps.py`: section 13.1.
  - `tests/unit/test_citations.py`: 13.4, plus the marker round-trip from 13.2. It uses 500 examples under the `ci` profile (U4-TEST-4).
  - `tests/unit/test_agent_rules.py`: the AP1 property, cap function examples (U4-PERF-3) and progress message limits (13.3).
  - `tests/unit/test_guide_rules.py`: scope key round-trip (13.5).
- [x] Example tests: threshold 0 raises; empty input; table and nested-list sections; a section with only a disagreement block; all markers invalid (`UngroundedOutput`); the same source cited by two passages shares one number.
- [x] `tests/unit/test_pure_imports.py` (edit): U4 pure modules import no `sqlmodel`, `fastapi`, `httpx`, `google`; `app/agent` and `app/guides` never import `google` (U4-MAINT-1).

### Step 4: Business logic summary (part 1)
- [x] Start `aidlc-docs/construction/u4-agent-core-and-study-guides/code/business-logic-summary.md`: modules, public functions, property-to-test map.

### Step 5: Agent core (C10, Must)
- [x] `app/agent/context.py`, `registry.py`:
  - Validate arguments with Pydantic, with field errors that don't echo values.
  - Re-raise `ModelUnavailableError` and `ModelOutputError` first.
  - `ValidationFailed` and `NotFound` become tool errors.
  - Other exceptions roll back, are logged and become a tool error.
  - Declarations come from `model_json_schema()` (AR4).
- [x] `app/agent/runner.py`:
  - The loop (BR-U4-1) with the step, tool-call and time limits (AR5), checked against the injected clock and `guide_time_budget_seconds`.
  - The final turn with no tools.
  - Sequential tool calls (AP2) and progress after each successful tool.
  - Per-tool and per-run INFO log lines with no arguments (AS5).
- [x] `app/agent/profiles.py`, `prompts.py` (BR-U4-3; the guide prompt states precedence, the output contract, the markers, and that older search text may be removed).

### Step 6: Tools (C10, Must)
- [x] `app/agent/tools/` (BR-U4-2.4 to 2.11):
  - Scope and course checks come from `ToolContext`.
  - Passages are wrapped with `quote_content`.
  - `compare_passages` accepts only passages retrieved in this run.
  - `find_coverage_gaps` uses `list_lecture_counts().notes` and `THIN_THRESHOLD`.
  - Results are recorded in `RunState`.

### Step 7: Agent tests
- [x] `tests/services/test_agent_runner.py` (scripted `FakeModelClient`):
  - Final answer.
  - Final turn after the step cap, the tool cap and the time budget (fake clock).
  - No text after the cap raises `AgentStopped`.
  - Empty turns.
  - Over-budget calls get the "budget used up" error.
  - Model errors on the first, a middle and the final turn.
  - Signatures sent back unchanged.
  - Trimming and "already shown" in `FakeModelClient.calls`.
  - The 13.3 loop property over `agent_scripts()`.
- [x] `tests/services/test_agent_tools.py`:
  - Each tool on seeded data.
  - The 13.2 registry properties (arguments and results round-trip, the schema accepts dumped arguments, `call` never raises).
  - Scope errors and unretrieved passages.
  - Acting viewer: tool results show "Anonymous classmate" and never the uploader's name (U4-SEC-4).
  - An injection note stays inside the quoted block (U4-SEC-1).
  - Log capture: a secret phrase in a note, a query and the final text never appears in logs or job events (U4-SEC-3).
  - `CHAT_PROFILE` and `ANALYZE_COURSE_PROFILE` tool sets (U4-MAINT-4).

### Step 8: Guide models and database
- [x] `app/guides/models.py` with the constraints and indexes from `domain-entities.md` and AP3 (`sqlite_autoincrement` as in U2 and U3). `app/db.py` (edit): add `app.guides.models`.

### Step 9: Guide service (C12, Must and Should)
- [x] `app/guides/assembly.py`:
  - Disagreement snapshots from U3 views.
  - Unplaced conflicts go at the end of their lecture section or in "Other disagreements".
  - Coverage section, then the notes.
  - Order as in BR-U4-6.3.
- [x] `app/guides/service.py`:
  - **Starting:** `start_generation` with scope check, find or create under `run_with_rerun`, the already-running check, the empty-scope check, job creation and `active_job_id`.
  - **Generating:**
    - The `generate` work function runs `AgentRunner`, then gaps if missing, then validate, then assemble.
    - It saves in one transaction under `run_with_rerun` (AR1-AR3), clears `active_job_id` only for its own job, and returns `"guide_version:<id>"`.
    - On failure it raises `UserFacingError("Guide generation failed; try again.")` after clearing `active_job_id`.
  - **Reading:** `list_guides` (one grouped query), `get_version` (one source query, labels per reader, "(removed note)", `trust_summaries` once), `latest_version`, and regenerate checks (BR-U4-8.9).
- [x] `app/guides/views.py`, `cleanup.py`.

### Step 10: Guide service tests
- [x] `tests/services/test_guides.py`:
  - Starting:
    - An exam, a range and a whole-course guide (US-7.1, US-7.4).
    - Already running returns the same job.
    - A failed job doesn't block a new run.
    - An empty scope makes no model call.
  - Generating:
    - The saved version has citations, snapshots, coverage and notes.
    - The no-endorsement note appears.
    - Dropped sections and uncited counts are recorded.
    - `UngroundedOutput` and model errors fail with nothing saved.
    - A guide deleted mid-run is re-created.
    - A newer job keeps `active_job_id`.
  - Viewing and regenerating:
    - Labels per reader (anonymous, the uploader sees their own name).
    - A deleted note shows "(removed note)" (US-4.5).
    - A removed exam blocks regenerate.
    - A resolved conflict shows "Resolved by course staff" (US-8.2).
    - Assembly properties from 13.5: order, and each conflict exactly once.
- [x] `tests/services/test_guides_stateful.py` (PBT-06): random saves and deletes; version numbers always increase and are never reused.

### Step 11: Compare and delete (Could)
- [x] `app/guides/compare.py` (BR-U4-8.11) and `GuideService.compare_versions`. Properties from 13.5: `compare(v, v)` is empty, and added/removed are symmetric.
- [x] `GuideService.delete_version`, `delete_guide` (BR-U4-8.12; course instructors only). Tests: delete the last version deletes the guide; numbers of the rest unchanged; a student gets `PermissionDenied`.

### Step 12: Business logic summary (part 2)
- [x] Complete `business-logic-summary.md` with services, the full property-to-test map, and any decisions made in Steps 5-11.

### Step 13: U1 and U2 integration edits (for the owners' review in the pull request)
- [x] `app/sources/service.py` (edit, U2): `remove_source_rows` calls `clear_guide_citations` after `remove_trust_rows` (BR-U4-9.1).
- [x] `app/guides/wiring.py` `install(app)`; `app/factory.py` (edit, U1): call it after U3's install.
- [x] `app/templates/base.html` (edit, U1): "Guides" link after "Notes" (`data-testid="course-nav-guides-link"`).
- [x] Existing U1-U3 tests still pass unchanged.

### Step 14: Routes
- [x] `app/guides/routes.py`: every endpoint in `frontend-components.md` section 9, plus `GET .../progress/status`. This route returns U1's job partial while the job runs, an HX-Redirect to the new version when it succeeds, and the failed panel with "Try again" when it fails. Guide and version IDs are always looked up with the course ID (AS6).

### Step 15: Templates
- [x] `templates/guides/`:
  - `index.html` (grouped list).
  - `new.html` (exam, range or whole course; disabled exams with U1's reasons; empty-scope result).
  - `progress.html` and `partials/progress_status.html`.
  - `version.html` (header, sections, `citations.html`, `disagreement.html`, `coverage.html`, notes).
  - `compare.html`, `confirm_delete.html`.
- [x] Model and note text only through `render_markdown` or autoescaping, never `|safe` (AS3). Text badges ("No source", labels, "+" and "−" lines). `aria-label` on citation links. `data-testid` on every interactive element.

### Step 16: Web tests
- [x] `tests/web/test_guides_web.py`:
  - Every acceptance scenario of US-7.1 to US-7.5, the U4 parts of US-8.1 and US-8.2, and delete (PBT-10).
  - Non-members get 404; students get 403 on delete.
  - Another course's guide or version is 404.
  - `<script>` in a note and in model text is escaped (U4-SEC-6).
  - The progress page redirects on success and shows "Try again" on failure.
  - The nav link is present.
- [x] `tests/web/test_timing.py` (edit): Guides, version and compare pages under 1 second with 50 guides × 10 versions (U4-PERF-8, with `TIMING_MARGIN`).

### Step 17: CP4 integration test
- [x] `tests/integration/test_cp4.py` (offline, scripted turns, U4-TEST-2):
  - Seed course: schedule, notes with a planted conflict, one missing and one thin lecture, an anonymous note, an instructor endorsement.
  - Generate an exam guide.
  - Check citations, the disagreement block and labels, coverage gaps, notes, and that another student sees "Anonymous classmate".
  - Then delete a cited note and check "(removed note)".

### Step 18: Run checks
- [x] `uv run ruff check .` and `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov`: everything passes and coverage is at least 80%. Paste the summary into the session so it is recorded. This Mac has no `uv` or Python 3.12, so the driver runs this in the Codespace as U3's driver did, unless `uv` is installed here with the driver's OK. **Done 2026-12-09 on the driver's Mac** (driver installed `uv` with Homebrew): ruff passes; 1027 passed, coverage 96.46%.

### Step 19: Manual checks (driver)
- [x] Browser check in the Codespace: Guides tab, Generate form, progress, version page, citations open notes, compare, delete as a course instructor.
- [x] **CP4 live spot check** with the driver's own key (U4-TEST-3, U4-SEC-2, AP1). On a course with a planted conflict, gaps and a prompt-injection note, generate one exam guide, timed. Record in `audit.md`:
  - The time, steps and tool calls.
  - Whether citations open the right notes.
  - Whether the conflict is shown and the gaps are reported.
  - That the injection note had no effect.
  - The number of "No source" lines and dropped sections.
  - **Done 2026-12-09 on the driver's Mac** with the driver's key and eight dummy notes (results in `audit.md`). Findings 1-4 fixed the same day at the driver's request ("Yes, fix them"); 1045 tests pass, coverage 96.47%; version 3 of the live guide placed the disagreement under Lecture 3.

### Step 20: Code summary, documentation and carry-back
- [x] `aidlc-docs/construction/u4-agent-core-and-study-guides/code/code-summary.md`:
  - Created and modified files, with the U1 and U2 edits listed for review, including the timeout change.
  - Story status, test counts and coverage.
  - Open items for U5.
- [x] Carry-back:
  - `requirements.md` FR-7.3 and `stories.md` US-7.2: every section cites at least one source, and uncited lines are marked.
  - Add US-7.6 "Delete a guide or version" (Could).
  - `component-methods.md`: interface changes from `business-logic-model.md` section 1.
- [x] `README.md`: add study guides to the feature list if it lists features.

---

## 3. Story Traceability

| Story | Steps |
|---|---|
| US-7.1 | 2, 5, 6, 9, 10, 14, 15, 16, 17 |
| US-7.2 | 2, 3, 5, 9, 10, 15, 16, 17, 20 |
| US-7.3 | 2, 3, 6, 9, 15, 16, 17 |
| US-7.4 | 6, 9, 10, 15, 16 |
| US-7.5 (view) | 9, 10, 14, 15, 16 |
| US-7.5 (compare, Could) | 11, 14, 15, 16 |
| US-7.6 (delete, Could) | 11, 14, 15, 16, 20 |
| US-8.1 (U4 part) | 6, 9, 10, 15, 17 |
| US-8.2 (U4 part) | 6, 9, 10, 15 |
| US-4.5 (U4 part) | 9, 10, 13, 17 |
| US-6.2 (U4 part) | 6, 7 |

## 4. Scope

- 20 steps.
- About 35 new application and template files, 6 edited U1/U2 files, and 11 new or edited test files.
- The U1/U2 edits are limited to Steps 1 and 13 and are listed in the code summary for their owners' review.
- Steps 18-19 need the driver: the Codespace, and the live check with their own key.
