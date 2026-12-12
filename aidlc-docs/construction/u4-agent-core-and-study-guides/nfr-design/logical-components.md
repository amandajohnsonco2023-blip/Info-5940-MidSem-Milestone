# U4 Agent Core and Study Guides: Logical Components

**Unit**: U4 Agent Core and Study Guides
**Driver**: Ram Vaidya
**Inputs**: answers Q9-Q11 (all A) in `construction/plans/u4-agent-core-and-study-guides-nfr-design-plan.md`; U2 `logical-components.md` (wiring patterns)
**Related**: [`nfr-design-patterns.md`](nfr-design-patterns.md)

---

## 1. Components (Q9: A)

### 1.1 `app/agent/` (C10; no guide-specific code, reused by U5)

| Module | Contents |
|---|---|
| `runner.py` | `AgentRunner.run(profile, ctx, user_message, on_progress)`: the loop, the caps and time budget (AR5), the final turn, `build_tool_messages(run, keep_recent)` (AP1) |
| `registry.py` | `ToolRegistry`: `declarations(allowed)`, `call(name, raw_args, ctx)` with argument checks and error containment (AR4) |
| `tools/` | `course.py` (`get_course_outline`, `list_sources_for_lecture`), `retrieval.py` (`retrieve_passages`, `get_source_weights`), `conflicts.py` (`compare_passages`, `get_resolved_conflicts`), `coverage.py` (`find_coverage_gaps`); each tool is a `ToolSpec` with its argument model, result model, function and progress function |
| `context.py` | `ToolContext`, `RunState`, `ToolOutcome`, `AgentOutput` |
| `profiles.py` | `guide_profile(lecture_count)`, `CHAT_PROFILE`, `ANALYZE_COURSE_PROFILE` *(U5 added `chat_profile(time_budget)`, which chat uses; `CHAT_PROFILE` is kept for tests)* |
| `prompts.py` | Prompt text as Python constants (Q11: A); the guide prompt in full, placeholders for U5 *(filled in by U5: chat and analyze prompts, chat final-turn instruction, `NOT_COVERED_PREFIX`)* |
| `citations.py` | Marker parsing and formatting; `CitationValidator` |
| `limits.py` | `guide_caps`, profile caps, `KEEP_RECENT_TOOL_RESULTS = 10`, top-k and argument limits (`tech-stack-decisions.md` section 2.2) |
| `errors.py` | `AgentStopped`, `UngroundedOutput` |

### 1.2 `app/guides/` (C12)

| Module | Contents |
|---|---|
| `models.py` | `Guide`, `GuideVersion`, `GuideCitation` tables and indexes (AP3) |
| `scopes.py` | Scope keys and labels, `GuideScopeChoice` ↔ U1 `GuideScope` |
| `service.py` | `GuideService`: start, generate (job work), list, view, compare, delete |
| `assembly.py` | Builds the `GuideDocument` from `CitedOutput`, conflict snapshots, coverage and notes |
| `compare.py` | Section matching and line diffs (pure) |
| `views.py` | View models and label resolution for readers |
| `cleanup.py` | `clear_guide_citations(session, source_ids)` for U2's delete hook |
| `routes.py`, `templates/guides/` | Pages and partials (`frontend-components.md`) |

### 1.3 `app/coverage/gaps.py`

`find_coverage_gaps` and `CoverageGap`: pure, with no app imports (U4-MAINT-1).

## 2. Wiring into the App (Q10: A)

| Concern | Design |
|---|---|
| Dependencies for a run | `GuideService.start_generation` builds the work function as a closure over the course ID, requester ID, scope, scope key, settings, clock and `app.state.model_client` (U2's wiring). The U1 worker gives it a fresh session. Inside, `generate` builds the U1-U3 services on that session and puts them, the model client, the acting viewer (AS1) and the `RunState` in the `ToolContext`. Tools reach services only through `ToolContext`. |
| Router | `app/factory.py` includes `app.guides.routes.router` (U1 file, for review) |
| Tables | Registered on the shared SQLModel metadata; created at startup after U3's tables |
| Navigation | "Guides" link in `base.html` (U1 file, for review) |
| Delete hook | U2's `remove_source_rows` calls `clear_guide_citations` after U3's `remove_trust_rows` (BR-U4-9.1; U2 file, for review) |
| Settings | `THIN_THRESHOLD`, `GUIDE_TIME_BUDGET_SECONDS`; `GEMINI_TIMEOUT_SECONDS` default 60 (`tech-stack-decisions.md` section 2.1) |
| Startup recovery | Nothing new: U1 fails interrupted jobs, and AR6 covers `active_job_id` |
| Test seams | `create_app(..., model_client=FakeModelClient())` as in U2; `AgentRunner` and `ToolRegistry` can also be built directly in unit tests with a session and a fake |

## 3. Key Interactions

### 3.1 Generate an exam guide
1. POST `/guides/new` → `start_generation`: check the scope (U1) → find or create the guide (`run_with_rerun`) → running job? show it → no indexed sources? show the empty-scope page → create the job, set `active_job_id`, start the work.
2. Worker: "Starting the guide..." → build the `ToolContext` → `AgentRunner.run`. Each step sends the rebuilt messages (AP1); tools run one at a time (AP2) with progress events between them.
3. Final text → "Checking citations..." → gaps if missing → `CitationValidator` → assemble → "Saving the guide..." → one transaction (AR2, AR3) → job succeeds → the progress panel redirects to the version.

### 3.2 Guide deleted during a run
The instructor deletes the guide; the job keeps running. At the final save the guide is re-created by scope key and gets version 1; `active_job_id` is set on it only if no newer job owns it (AR2).

### 3.3 Gemini unavailable mid-run
U2's client retries, then raises `ModelUnavailableError` → the registry re-raises it → the runner ends → the job fails with "Guide generation failed; try again." → `active_job_id` is cleared if it is still this job. Conflicts already stored by U3 stay (they are valid).

### 3.4 A note is deleted
U2's delete flow → `clear_guide_citations` sets `source_id = NULL` → saved versions show "(removed note)" (BR-U4-10.2).

## 4. Test Doubles and Fixtures

| Double or fixture | Use |
|---|---|
| `FakeModelClient` (U2) | `queue_turn` scripts agent turns; `queue_structured`/`on_structured` drive U3's compare; `calls` records the messages sent (signatures, trimming) |
| Fake clock (U1) | Time budget |
| `tests/u4_helpers.py` | Turn builders (tool calls with signatures, final text with markers) and the CP4 seed course |
| `tests/strategies.py` | `guide_markdown()`, `agent_scripts()`, `lecture_counts()`, `guide_scopes()`, plus tool-result sequences for the AP1 property |

## 5. Not Included (and why)

| Item | Why |
|---|---|
| Caching, queues, circuit breakers | Demo scale; U2's retries cover Gemini errors |
| Parallel tool calls | Q5: A |
| A separate agent user account | Q7: A |
| Prompt files on disk | Q11: A |
| A setting to turn trimming off | Clarification 1: A (a constant; changing it is a code change) |

## 6. Extension Compliance (this stage)

| Extension rule | Status | Notes |
|---|---|---|
| PBT-01 | Compliant | New AP1 property added (`nfr-design-patterns.md` section 5); functional design section 13 unchanged |
| PBT-07 | Compliant (planned) | Generators listed in section 4; implemented in Code Generation |
| PBT-09 | Compliant | Hypothesis (U1) |
| PBT-02 to PBT-06, PBT-08, PBT-10 | N/A at this stage | Apply in Code Generation |
| Security Baseline | Skipped (disabled) | NFR-2 and NFR-7 essentials in `nfr-design-patterns.md` section 4 |
| Resiliency Baseline | Skipped (disabled) | NFR-4 essentials in `nfr-design-patterns.md` section 1 |
