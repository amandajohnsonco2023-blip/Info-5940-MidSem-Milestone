# U3 Trust and Retrieval: Code Summary

**Stage**: CONSTRUCTION - Code Generation (U3), plan Step 18
**Driver**: Nancy Khosla. **Branch**: `unit/u3-trust-and-retrieval` (from `main` at `ac9ff60`).
**Generated**: 2026-12-09 in a cloud session that could run only the pure modules: lint (`ruff check`) passes, every file compiles, the 22 example tests of the pure modules pass, and the 19 pure property test bodies held on 3,000 random inputs each without Hypothesis. The full suite (database, web, Hypothesis and stateful tests) is run by the driver in the Codespace (plan Step 17); results are recorded below when available.

## 1. Created files

- `app/trust/`: `__init__.py`, `enums.py`, `weighting.py`, `rules.py`, `views.py`, `models.py`, `service.py`, `cleanup.py`, `pages.py`, `routes.py`, `wiring.py`
- `app/retrieval/`: `__init__.py`, `scoring.py`, `views.py`, `service.py`
- `app/conflicts/`: `__init__.py`, `enums.py`, `decisions.py`, `grouping.py`, `views.py`, `models.py`, `service.py`, `routes.py`
- `app/templates/trust/`: `ranking.html`, `conflicts.html`, `partials/trust_badges.html`, `partials/trust_bar.html`, `partials/conflict_card.html`, `partials/course_links.html`
- Tests: `tests/web/test_settings_env.py` (U2 fix, 7 cases), `tests/u3_helpers.py`, `tests/unit/test_trust_rules.py` (14), `tests/unit/test_retrieval_rules.py` (8), `tests/unit/test_conflict_rules.py` (18), `tests/services/test_trust.py` (12), `tests/services/test_retrieval.py` (10), `tests/services/test_conflicts.py` (15), `tests/services/test_trust_stateful.py` (1 state machine), `tests/web/test_trust_web.py` (11), `tests/web/test_conflicts_web.py` (6), `tests/integration/test_cp3.py` (1)

## 2. Modified files (for review by the earlier units' owners)

| File | Owner | Change |
|---|---|---|
| `app/sources/service.py` | U2 (Namra Shah) | `remove_source_rows` calls `remove_trust_rows` first (U2's documented extension point); `upload` sets `weight=initial_weight(kind)` |
| `app/sources/routes.py` | U2 | note page and Notes page merge `page_extensions(... "note_page" / "notes_page" ...)` |
| `app/templates/sources/partials/source_item.html` | U2 | includes `trust/partials/trust_badges.html` when `trust` is in the context |
| `app/templates/sources/note.html` | U2 | includes `trust/partials/trust_bar.html` in the header when `trust` is in the context |
| `app/config.py` | U2 (Namra Shah) | **Bug fix**: `GEMINI_EMBEDDING_DIM` from `.env` or the environment arrives as text ("3072") and `Literal[768, 1536, 3072]` rejected it, so a copied `.env.example` stopped `seed-demo` and the app at startup. A before-validator now converts digits to a number; other values are still refused. Found in U3's browser check; regression test `tests/web/test_settings_env.py` loads a copied `.env.example` |
| `app/factory.py` | U1 (Amanda Johnson) | composition root: `trust.install(app)` and `trust.on_startup(app, session)` after U2's |
| `app/db.py` | U1 | `app.trust.models`, `app.conflicts.models` added to `MODEL_MODULES` |
| `app/templates/course.html` | U1 | includes `trust/partials/course_links.html` when `trust_links` is in the context |
| `app/static/app.css` | U1 | U3 badge and control styles |
| `tests/strategies.py`, `tests/unit/test_pure_imports.py` | shared | U3 generators; U3 pure modules added to the import check |
| `pyproject.toml`, `uv.lock` | shared | numpy (committed by the driver in Step 1) |

## 3. Stories

| Story | Status |
|---|---|
| US-5.1 Upvote | Code and tests generated |
| US-5.2 Matches the slides | Code and tests generated |
| US-5.3 Endorse | Code and tests generated |
| US-6.1 How sources are ranked | Code and tests generated |
| US-6.2 Weights by code | Code and tests generated |
| US-8.1 Disagreements (U3 part) | Detection, majority, labels and storage generated; display in guides is U4 |
| US-8.2 Resolve | Code and tests generated (instructor Disagreements page) |
| US-3.5, US-4.4 (U3 part) | Badges and upvote counts on Notes, course, lecture and note pages |
| US-4.5, 4.6, 4.7 (U3 part) | Trust rows removed on delete, kept on replace; instructor material at 3.0 |

## 4. Test results (plan Step 17)

Driver's Codespace run, 2026-12-09: `uv run pytest --cov` **811 passed** (U1, U2 and U3 together; 1 warning), total coverage **96.27%** (threshold 80%). U3 modules: `retrieval/scoring.py` 100%, `retrieval/service.py` 97%, `trust/service.py` 91%, `trust/weighting.py` 99%, `trust/cleanup.py` 95%, other U3 modules 100% (routes are omitted from coverage by the project config). Settings fix tests: 26 passed (`test_settings_env.py`, `test_platform_web.py`); `ruff check` passes. Manual browser check passed 2026-12-09 (plan Step 17).

## 5. Open items for later units

| Item | For |
|---|---|
| `search_notes` tool: `RetrievalService(session, model).search(course_id, query, ctx, lecture_ids=..., top_k=...)`; each result has `similarity` for "not covered" decisions | U4, U5 |
| `compare_passages` tool: `ConflictService(session, clock, model).compare(ctx, topic, retrieved_passages, lecture_id)`; returns `ComparisonResult` | U4, U5 |
| Guides: `resolved_for_lectures(ctx, lecture_ids)` ("Resolved by course staff", other versions beneath) and `TrustService.course_has_endorsements(course_id)` (FR-5.4 note) | U4 |
| Citations: show trust badges with `TrustService.trust_summaries(ctx, source_ids)` and `trust/partials/trust_badges.html` | U4, U5 |
| Coverage view links to `/courses/{id}/conflicts?lecture={lecture_id}` | U5 |
| Deleted sources: U4 adds its citation handling to `remove_source_rows` after `remove_trust_rows` | U4 |
