# U3 Trust and Retrieval: Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation (unit U3). Part 1 plan approved 2026-12-09 by Nancy Khosla; Part 2 in progress
**Owner (driver)**: Nancy Khosla
**Branch**: `unit/u3-trust-and-retrieval` (from `main` at `ac9ff60`, which contains U1 and U2)
**This plan is the single source of truth for U3 Code Generation.** Steps are done in order; each checkbox is ticked in the same interaction its work is done.

---

## 1. Unit Context

### 1.1 Inputs (approved)
- Functional Design (approved 2026-12-09): `construction/u3-trust-and-retrieval/functional-design/` (`domain-entities.md`, `business-rules.md`, `business-logic-model.md`, `frontend-components.md`), plan answers Q1-Q24.
- NFR Requirements and NFR Design: skipped for U3 (`unit-of-work.md`, Q11: A). U3 reuses U1's and U2's NFR decisions: U1 transactions and `run_with_rerun`, U2's `ModelClient` (timeouts, retries, `ModelUnavailableError`, `ModelOutputError`), `quote_content` for untrusted text, offline tests with `FakeModelClient`.
- U2 code summary section 7 (open items for U3).

### 1.2 Stories implemented (Must, then Should)
- [x] US-5.1 Upvote a classmate's note
- [x] US-5.3 Endorse a note (course instructor)
- [x] US-8.1 See disagreements between sources (U3 part: detection, majority, labels, storage; guide display is U4)
- [x] US-5.2 Flag a note as matching the slides
- [x] US-6.1 See how sources are ranked
- [x] US-6.2 Trust weights computed by code
- [x] US-8.2 Resolve a disagreement (course instructor)
- [x] US-3.5 and US-4.4 (U3 part: badges and upvote counts on lists and lecture pages; both stories fully accepted at CP3)
- [x] US-4.5, US-4.6, US-4.7 (U3 part: trust rows removed on delete, kept on replace, instructor material at the top weight)

### 1.3 Dependencies
- **U1**: `CourseContext`, `require_member`, `require_course_instructor`, `CourseRole`, `Lecture`, `run_with_rerun`, `UserFacingError`, `PermissionDenied`, `NotFound`, templates and partials, `app.state.page_extensions`.
- **U2**: `Source` (`weight` default 1.0, `kind`, `indexing_status`), `SourceLectureTag`, `Passage` (`embedding` via `app.ingestion.vectors.unpack_vector`), `present_source` / `Viewer`, `SourceService` (`upload`, `replace_file`, `delete`), `remove_source_rows` (single delete step), `ModelClient` with `EmbedTask.query`, `FakeModelClient`, `quote_content`, U2 page extensions and `templates/sources/` partials.

### 1.4 Interfaces U3 provides to later units
- `RetrievalService.search(course_id, query, viewer, lecture_ids=None, kinds=None, top_k=12) -> list[RetrievedPassage]` (U4 `search_notes` tool, U5 chat)
- `ConflictService.compare(course_id, topic, passages, lecture_id) -> ComparisonResult` (U4 `compare_passages` tool, U5 analysis)
- `ConflictService.resolved_for_lectures(course_id, lecture_ids)` (U4 guides), `list_conflicts` (U5 coverage view)
- `TrustService.course_has_endorsements(course_id)`, `trust_summaries(ctx, source_ids)` (U4/U5 citations)
- `WeightService.get_weights(source_ids)`

### 1.5 Database entities owned
`Upvote`, `SlidesFlag`, `Endorsement`, `AgreementRecord`, `Conflict`, `ConflictVersion`, `ConflictSupport`, `ConflictResolution`; writes `Source.weight`. Created by `init_db` (no migration tool in this project; SQLite file is recreated for the demo, as in U1 and U2).

### 1.6 Code layout (new unless marked "edit")

```
app/
  trust/                       C7
    __init__.py
    enums.py                   TrustAction
    weighting.py               pure: WeightConfig, DEFAULT_WEIGHT_CONFIG, WeightInputs,
                               smoothed_score, compute_weight, precedence_rank, weight_bounds
    rules.py                   pure: can_trust_action, messages
    views.py                   TrustSummary, SourceWeight, RankingExplanation
    models.py                  Upvote, SlidesFlag, Endorsement, AgreementRecord
    service.py                 TrustService, WeightService, remove_trust_rows
    routes.py                  upvote, slides-flag, endorse, ranking page
  retrieval/                   C8
    __init__.py
    scoring.py                 pure: cosine_similarities, combine_scores, rank_passages,
                               lecture_filter_allows
    views.py                   RetrievedPassage
    service.py                 RetrievalService
  conflicts/                   C11
    __init__.py
    enums.py                   ConflictStatus, AgreementOutcome, VersionLabel
    decisions.py               pure: normalize_topic, decide_majority, label_versions,
                               agreement_outcomes, order_versions
    grouping.py                pure: VersionGrouping schema, build_prompt, validate_grouping
    views.py                   VersionSupport, MajorityDecision, LabeledVersion,
                               ComparisonResult, ConflictVersionView, ConflictView,
                               ResolvedConflict
    models.py                  Conflict, ConflictVersion, ConflictSupport, ConflictResolution
    service.py                 ConflictService
    routes.py                  Disagreements page, resolve
  trust_wiring.py              install(app), on_startup(app, session) for U3
  templates/trust/             ranking.html, conflicts.html,
                               partials/trust_badges.html, trust_bar.html, conflict_card.html
  db.py                        (edit) add U3 model modules to the model list
  factory.py                   (edit) call U3 install and on_startup
  sources/service.py           (edit, U2) recompute on upload/replace; remove_trust_rows in
                               remove_source_rows
  sources/pages.py, routes.py  (edit, U2) supply trust summaries to source lists and pages
  templates/sources/...        (edit, U2) include trust badges / trust bar
tests/
  unit/test_trust_rules.py, test_retrieval_rules.py, test_conflict_rules.py
  services/test_trust.py, test_retrieval.py, test_conflicts.py
  web/test_trust_routes.py, test_conflict_routes.py
  integration/test_cp3.py
  strategies.py               (edit) U3 generators
```

---

## 2. Steps

### Step 1: Dependency (driver runs in the Codespace) (done)
- [x] `uv add "numpy>=2.0"` (FR-6.5 cosine similarity in numpy; TechnicalEnvironment.md lists numpy); commit `pyproject.toml` and `uv.lock`. Done by the driver 2026-12-09 in the Codespace (after `pip install uv`); resolved numpy 2.5.5.

### Step 2: Trust pure modules (C7) (done)
- [x] `app/trust/enums.py`, `weighting.py` (formula and constants exactly as `business-rules.md` 3.1-3.2; `weight_bounds(config)`), `rules.py` (`can_trust_action` per section 2; BR-U3-10 messages), `views.py`.

### Step 3: Retrieval and conflict pure modules (C8, C11) (done)
- [x] `app/retrieval/scoring.py` (BR-U3-4.3 to 4.7: zero-vector safe cosine, `combine_scores` with clamp, ranking with score then passage ID and 3-per-source cap, lecture filter predicate).
- [x] `app/conflicts/enums.py`, `decisions.py` (BR-U3-6.1 to 6.9, 7.2 to 7.3), `grouping.py` (BR-U3-5.2 to 5.7; prompt sends passage IDs and quoted text only, through U2's `quote_content`), `views.py`.

### Step 4: Pure tests and generators (done)
- [x] `tests/strategies.py` (edit): `weight_inputs()`, `vectors()` and `matrices()` with zero rows, `version_supports()`, `topics()` (business-rules 11.5, PBT-07).
- [x] Property tests, each named after its ID with the category in the docstring: **P-7.1 to P-7.9** (`tests/unit/test_trust_rules.py`, business-rules 11.1), **P-8.1 to P-8.5** (`tests/unit/test_retrieval_rules.py`, 11.2), **P-11.1 to P-11.8** (`tests/unit/test_conflict_rules.py`, 11.3). Oracles (P-7.6, P-11.3) use independent reference code written in the test.
- [x] Example tests: neutral 1.0; 1 and 5 upvotes; one agreed and one disagreed comparison (±0.1); bounds; precedence order per FR-6.1; tie of 2-2; majority 3-1-1; two authoritative versions; grouping with unknown passage IDs, missing excerpts, one source in two versions, `factual = false`.
- [x] `tests/unit/test_pure_imports.py` (edit): U3 pure modules import no `sqlmodel`, `fastapi`, `httpx`, `google`.

### Step 5: Business logic summary (part 1) (done)
- [x] Start `aidlc-docs/construction/u3-trust-and-retrieval/code/business-logic-summary.md`: modules, public functions, P-x to test map, numpy version.

### Step 6: Models and database (done)
- [x] `app/trust/models.py`, `app/conflicts/models.py` with the unique constraints and indexes from `domain-entities.md` 2.1-2.8 (`sqlite_autoincrement` like U2).
- [x] `app/db.py` (edit): add `app.trust.models`, `app.conflicts.models` to the model list.

### Step 7: Trust services (C7) (done)
- [x] `app/trust/service.py`: `TrustService` (`toggle_upvote`, `toggle_slides_flag`, `set_endorsement`, `record_agreement` replacing a conflict's set, `course_has_endorsements`, `trust_summaries` with grouped counts), `WeightService` (`recompute`, `recompute_many`, `recompute_all` in batches of 200, `get_weights`, `ranking_explanation`), `remove_trust_rows(session, source_ids)` (business-logic-model 5.4; no commit). Toggles use `run_with_rerun` (BR-U3-1.5).

### Step 8: Retrieval service (C8) (done)
- [x] `app/retrieval/service.py`: `RetrievalService.search` per business-logic-model 4.1 (indexed only, filters, `EmbedTask.query`, skip wrong-length vectors with a log line, no model call when there are no candidates, present each source once with `present_source`).

### Step 9: Conflict service (C11) (done)
- [x] `app/conflicts/service.py`: `ConflictService.compare` (key lookup, resolved short-circuit, fewer than 2 sources short-circuit, 12-passage cap, `generate_structured(VersionGrouping)`, validate, decide, store or replace, agreement, recompute, one transaction after the model call so no write lock is held during it, as U2's UR1), `resolve`, `list_conflicts`, `get`, `resolved_for_lectures`.

### Step 10: Service tests (done)
- [x] `tests/services/test_trust.py`: toggles on and off, own note refused, instructor material refused, flags by instructors refused, endorsement idempotent, double toggle race with `run_with_rerun`, recompute after each change, startup backfill sets 1.0 / 3.0 and is idempotent, `trust_summaries` never includes user names (BR-U3-2.3).
- [x] `tests/services/test_retrieval.py` (`FakeModelClient` hash vectors): only `indexed` sources, lecture filter cases (tagged in set, untagged, website, tagged outside set), kind filter, 3-per-source cap, higher weight wins a near tie, empty course makes no model call, anonymous uploader not exposed in results, `ModelUnavailableError` propagates.
- [x] `tests/services/test_conflicts.py` (scripted `FakeModelClient`): no conflict for one source; wording only; majority writes records and changes weights; tie writes none; re-compare replaces records (no inflation, P-11.6 end to end); resolved key not reopened; resolve with endorse; change resolution; delete a supporting note (version dropped, conflict removed under 2 versions, resolution cleared when chosen version removed); replace keeps rows; model failure stores nothing.
- [x] Stateful test (PBT-06, `RuleBasedStateMachine`): random upvotes, flags, endorsements, comparisons and deletes; invariants: every stored weight equals `compute_weight` of current counts, at most one agreement record per (conflict, source), no orphan rows after deletes.

### Step 11: Business logic summary (part 2) (done)
- [x] Complete `business-logic-summary.md` with services, the full P-x to test map, and any decisions made in Steps 7-10.

### Step 12: U2 and U1 integration edits (reviewed by the U2 owner in the pull request) (done)
*Changed during generation (see `business-logic-summary.md` section 4): upload sets the initial weight instead of calling `recompute`; replace needs no recompute; the wiring module is `app/trust/wiring.py`; U2's note and Notes pages call `page_extensions`.*
- [x] `app/sources/service.py` (edit): call `remove_trust_rows` at the start of `remove_source_rows` (U2's documented extension point, BR-U2-8.3); call `WeightService.recompute` after a source is saved in `upload` and `replace_file` and for new website sources in the import (BR-U3-9.2, 9.3).
- [x] `app/trust_wiring.py`: `install(app)` (routers, page extension that adds trust summaries for the sources a page shows), `on_startup(app, session)` (`recompute_all`).
- [x] `app/factory.py` (edit): call U3 `install` after U2's, and U3 `on_startup` after U2's in the lifespan.
- [x] `app/sources/pages.py` and `app/sources/routes.py` (edit): pass `trust` (source ID → `TrustSummary`) to the note page, Notes list, "Course website" section and lecture page.
- [x] Existing U1 and U2 tests still pass unchanged (a new source starts at weight 1.0, as before).

### Step 13: U3 routes (done)
- [x] `app/trust/routes.py`: POST upvote, slides-flag, endorse (HTMX returns the trust bar; normal POST redirects back), GET ranking page.
- [x] `app/conflicts/routes.py`: GET Disagreements page with status and lecture filters, POST resolve (HTMX returns the conflict card).
- [x] 404 for other courses' sources and conflicts; 403 per the permissions table.

### Step 14: Templates (done)
- [x] `templates/trust/partials/trust_badges.html`, `trust_bar.html` (`aria-pressed`, disabled own-note buttons with visible text, no controls on instructor material), `templates/trust/ranking.html` (from `RankingExplanation`), `templates/trust/conflicts.html` and `partials/conflict_card.html`.
- [x] (edit, U2) `templates/sources/` note page, `source_item.html`, lecture-page and course-page sections: include badges and the trust bar; course page links "How sources are ranked" and, for course instructors, "Disagreements (n open)".
- [x] `data-testid` on every interactive element; text badges; no `|safe`.

### Step 15: Web tests (done)
- [x] `tests/web/test_trust_routes.py`: every acceptance scenario of US-5.1, 5.2, 5.3, 6.1 (PBT-10); students get 403 on endorse; HTMX and normal POST; badges appear on the Notes list, lecture page and note page; own-note buttons disabled with text; anonymous uploader names never appear for other students on any U3-changed page.
- [x] `tests/web/test_conflict_routes.py`: US-8.2 scenarios; students get 403; filters; resolve and change resolution; empty state.

### Step 16: CP3 integration test (done)
- [x] `tests/integration/test_cp3.py` (offline, `FakeModelClient`): two students upload notes, one upvotes and flags, an instructor endorses, a comparison with scripted grouping records a majority, retrieval ranks the endorsed note above an equally relevant one, the instructor resolves the conflict, deleting a note cleans up its conflict. This is the CP3 definition in `unit-of-work-dependency.md` section 3.

### Step 17: Run checks (driver, in the Codespace) (done)
- [x] `uv run ruff check .` and `uv run pytest --cov` pass with coverage at or above the project threshold; paste the summary into the session so it is recorded. Done 2026-12-09: 811 passed, coverage 96.27%.
- [x] Manual browser check: upvote, flag, endorse, ranking page, Disagreements page with a seeded conflict. Done 2026-12-09 by the driver in the Codespace (demo data, no Gemini key): upvote and slides flag toggle without reload; own note shows disabled buttons and "You can't upvote your own note"; anonymous uploader shown as "Anonymous classmate" to students and with the real name to the instructor; endorsement badge on the note and the Notes list; Disagreements page empty state (no conflicts can exist before U4). The seeded-conflict case is covered by `tests/web/test_conflicts_web.py`.

### Step 18: Code summary and documentation (done)
- [x] `aidlc-docs/construction/u3-trust-and-retrieval/code/code-summary.md`: created and modified files (U1 and U2 edits listed for review), story status, test counts and coverage, open items for U4 and U5.
- [x] `README.md`: no change needed (its feature list does not list per-unit pages).

---

## 3. Story Traceability

| Story | Steps |
|---|---|
| US-5.1 | 2, 4, 7, 10, 13, 14, 15 |
| US-5.2 | 2, 4, 7, 10, 13, 14, 15 |
| US-5.3 | 2, 7, 10, 13, 14, 15 |
| US-6.1 | 2, 7, 13, 14, 15 |
| US-6.2 | 2, 3, 4, 7, 8, 10, 16 |
| US-8.1 | 3, 4, 9, 10, 16 |
| US-8.2 | 9, 10, 13, 14, 15, 16 |
| US-3.5, US-4.4 (U3 part) | 12, 14, 15 |
| US-4.5, 4.6, 4.7 (U3 part) | 7, 10, 12 |

## 4. Scope

18 steps; about 25 new application and template files, 7 edited U1/U2 files, 9 new test files. The U1/U2 edits are limited to Step 12 and the template includes in Step 14, and are listed in the code summary for the U2 owner's review.
