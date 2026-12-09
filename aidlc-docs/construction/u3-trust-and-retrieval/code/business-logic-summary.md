# U3 Trust and Retrieval: Business Logic Summary

**Stage**: CONSTRUCTION - Code Generation (U3), plan Steps 5 and 11
**Plan**: `aidlc-docs/construction/plans/u3-trust-and-retrieval-code-generation-plan.md`
**New dependency**: numpy 2.5.5 (`numpy>=2.0`, added by the driver in plan Step 1)

## 1. Pure modules (no database, framework or network imports; `tests/unit/test_pure_imports.py`)

| Module | Public functions and types | Rules |
|---|---|---|
| `app/trust/enums.py` | `TrustAction`, `AgreementOutcome` | domain-entities 1 |
| `app/trust/weighting.py` | `WeightConfig`, `DEFAULT_WEIGHT_CONFIG`, `WeightInputs`, `smoothed_score`, `compute_weight`, `initial_weight`, `normalized_weight`, `upvote_score`, `precedence_rank`, `PRECEDENCE`, `ranking_lines`, `SEARCH_LINE` | BR-U3-3 |
| `app/trust/rules.py` | `can_trust_action`, `denial_message`, `SIGNAL_KINDS`, messages | BR-U3-1, 2, 10 |
| `app/trust/views.py` | `TrustSummary`, `SourceWeight`, `RankingExplanation` | domain-entities 3.1 |
| `app/retrieval/scoring.py` | `clean_query`, `cosine_similarities`, `combine_scores`, `Scored`, `rank_passages`, `lecture_filter_allows`, constants (`ALPHA` 0.2, `PER_SOURCE_CAP` 3, `TOP_K_DEFAULT` 12, `TOP_K_MAX` 50) | BR-U3-4 |
| `app/retrieval/views.py` | `RetrievedPassage` | domain-entities 3.2 |
| `app/conflicts/enums.py` | `ConflictStatus`, `VersionLabel`, `SPLIT_LABEL` | domain-entities 1 |
| `app/conflicts/decisions.py` | `normalize_topic`, `VersionSupport`, `MajorityDecision`, `decide_majority`, `label_versions`, `is_split`, `agreement_outcomes`, `winner`, `order_versions` | BR-U3-6, 7 |
| `app/conflicts/grouping.py` | `VersionGrouping` (model schema), `ComparedPassage`, `ValidVersion`, `SYSTEM`, `select_passages`, `distinct_sources`, `build_prompt`, `validate_grouping` | BR-U3-5 |
| `app/conflicts/views.py` | `SupportView`, `ConflictVersionView`, `ConflictView`, `ComparisonResult`, `ResolvedConflict` | domain-entities 3.3 |

## 2. Services

| Module | Contents | Rules |
|---|---|---|
| `app/trust/models.py` | `Upvote`, `SlidesFlag`, `Endorsement` (unique per source), `AgreementRecord` (unique per conflict and source) | domain-entities 2.1-2.4 |
| `app/conflicts/models.py` | `Conflict` (lecture FK `ON DELETE SET NULL`), `ConflictVersion`, `ConflictSupport`, `ConflictResolution` | domain-entities 2.5-2.8 |
| `app/trust/service.py` | `WeightService` (`inputs`, `recompute`, `recompute_many`, `recompute_all` in batches of 200, `get_weights`, `ranking_explanation`); `TrustService` (`toggle_upvote`, `toggle_slides_flag`, `set_endorsement`, `endorse_sources`, `record_agreement` replacing a conflict's set, `course_has_endorsements`, `trust_summaries`, `trust_summary`) | BR-U3-1 to 3, 7 |
| `app/retrieval/service.py` | `RetrievalService.search(course_id, query, viewer, lecture_ids, kinds, top_k)` | BR-U3-4 |
| `app/conflicts/service.py` | `ConflictService` (`compare`, `resolve`, `rebuild_after_removal`, `list_conflicts`, `open_count`, `get`, `resolved_for_lectures`) | BR-U3-5 to 9 |
| `app/trust/cleanup.py` | `remove_trust_rows(session, source_ids)`, called first by U2's `remove_source_rows` | BR-U3-9.1 |
| `app/trust/pages.py`, `app/trust/wiring.py` | page extensions (`trust` summaries on course, lecture, Notes and note pages; `trust_links` on the course page); `install`, `on_startup` (weight backfill) | frontend 2 |
| `app/trust/routes.py`, `app/conflicts/routes.py` | upvote, slides-flag, endorse, ranking page; Disagreements page, resolve | frontend 6 |

## 3. Property to test map (PBT-01, business-rules 11)

| ID | Category | Test |
|---|---|---|
| P-7.1 bounds, instructor material on top | Invariant | `tests/unit/test_trust_rules.py` |
| P-7.2 monotonic in every signal | Invariant | same |
| P-7.3 neutral start 1.0 | Invariant (examples) | same |
| P-7.4 one comparison at most 0.1 | Invariant | same |
| P-7.5 smoothed score between prior and ratio | Invariant | same |
| P-7.6 matches reference formula | Oracle | same |
| P-7.7 precedence follows FR-6.1 | Invariant | same |
| P-7.8 recompute idempotent, backfill | Idempotence | `tests/services/test_trust.py` |
| P-7.9 permissions | Invariant | `tests/unit/test_trust_rules.py` |
| P-8.1 cosine bounded, no NaN, self = 1 | Invariant | `tests/unit/test_retrieval_rules.py` |
| P-8.2 cosine ignores positive scaling | Invariant | same |
| P-8.3 combined score bounded, trust breaks ties, alpha 0 | Invariant | same |
| P-8.4 ranking capped, sorted, deterministic | Invariant | same |
| P-8.5 lecture filter | Invariant | same |
| P-11.1 majority strictly largest | Invariant / easy verification | `tests/unit/test_conflict_rules.py` |
| P-11.2 order independence | Commutativity | same |
| P-11.3 brute-force majority | Oracle | same |
| P-11.4 labels | Invariant | same |
| P-11.5 agreement outcomes | Invariant | same |
| P-11.6 records replaced, never inflated | Idempotence | `tests/services/test_conflicts.py` (end to end) |
| P-11.7 grouping validation | Invariant | `tests/unit/test_conflict_rules.py` |
| P-11.8 topic key idempotent | Idempotence | same |
| Stateful: weights equal the formula; one record per pair; no orphans; every conflict has 2+ supported versions | Stateful (PBT-06) | `tests/services/test_trust_stateful.py` |

Generators (PBT-07) added to `tests/strategies.py`: `weight_inputs`, `note_weight_inputs`, `query_and_matrix`, `version_supports`, `topics`.

## 4. Decisions made during generation

| Decision | Reason |
|---|---|
| Upload sets `Source.weight = initial_weight(kind)` instead of calling `recompute` after saving; replace does not recompute | A new source has no signals, so its weight is exactly its initial weight (3.0 for instructor material, 1.0 otherwise); replace keeps every signal, so the weight can't change. Website sources start at U2's default 1.0, which is already correct. The startup backfill covers sources saved before U3. Fewer edits to U2 code than plan Step 12 listed. |
| `ConflictService.compare(ctx, ...)` and `resolved_for_lectures(ctx, ...)` take the viewer's `CourseContext` instead of `course_id` | Version supports are presented with U2's `present_source`, which needs the viewer (anonymity, NFR-7). |
| U3 wiring lives in `app/trust/wiring.py`, not `app/trust_wiring.py` as the plan said | U2's import-scan test treats every file directly in `app/` as a U1 file that may not import U2 code. |
| `remove_trust_rows` imports `ConflictService` inside the function | `app.sources.service` imports the cleanup module and `ConflictService` imports `app.sources.service`; a top-level import would be circular. |
| U2's note page and Notes page now call `page_extensions` ("note_page", "notes_page") | Lets U3 add badges with the same mechanism U1 gave U2, instead of U2 importing U3 in its routes. |
| A version ID that is not part of the conflict returns 422 (form error), a missing conflict 404 | The conflict exists; only the choice is invalid. |
| No separate double-click race test | Toggles use U1's `run_with_rerun`, already tested in U1; the unique constraints are covered by the stateful test. |
