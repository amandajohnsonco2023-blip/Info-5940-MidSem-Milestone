# U3 Trust and Retrieval: Business Logic Model

**Stage**: CONSTRUCTION - Functional Design (U3)
**Inputs**: `component-methods.md` (C7, C8, C11), `services.md` Flow E, plan answers Q1-Q24, U2 code interfaces
**Related**: [`domain-entities.md`](domain-entities.md), [`business-rules.md`](business-rules.md), [`frontend-components.md`](frontend-components.md)

---

## 1. Interface Changes from Application Design

| Change | Reason |
|---|---|
| `TrustService.trust_summaries(ctx, source_ids) -> dict[int, TrustSummary]` added | Badges and controls on lists without one query per source |
| `TrustService.record_agreement(conflict_id, outcomes)` **replaces** a conflict's records instead of adding | No inflation on re-runs (Q14: A, BR-U3-7.4) |
| `WeightService.recompute_many(source_ids)` and `recompute_all()` added | Agreement changes touch several sources; startup backfill (Q7: A) |
| `RetrievalService.search(course_id, query, viewer, ...)` takes the viewer (U2's `Viewer`, e.g. `CourseContext`) instead of `viewer_role` | U2's `present_source` needs the viewer's user and role |
| `ConflictService.compare(...)` key lookup and `ConflictSupport` table | Repeated topics and re-indexed passages (Q14, Q16) |
| `ConflictService.get(ctx, conflict_id) -> ConflictView` added | Disagreements page (Q21: A) |
| `remove_trust_rows(session, source_ids)` added in `app/trust/` and called from U2's `remove_source_rows` | Single delete step (U2 BR-U2-8.3, BR-U3-9.1) |
| `normalize_topic(topic)` (pure) added to `decisions.py` | Conflict key (BR-U3-6.6) |

All other signatures are as in `component-methods.md`.

---

## 2. Trust Signals (C7)

### 2.1 Toggle upvote / slides flag (US-5.1, US-5.2)
1. Route: `require_member`; load the source in the course (404 otherwise).
2. `can_trust_action` (BR-U3-2.1): own source, instructor material, or (flags) a course instructor → `PermissionDenied` with the BR-U3-10 message.
3. In one transaction (with `run_with_rerun`): if the user's row exists, delete it; else insert it. `WeightService.recompute(source_id)`. Commit.
4. Return the new state; HTMX swaps the source's trust bar (frontend 2.1).

### 2.2 Endorse / remove endorsement (US-5.3)
1. Route: `require_course_instructor`; source in the course, not instructor material.
2. `endorsed = true`: insert the row if missing (who, when). `false`: delete it if present.
3. Recompute; commit; swap the trust bar. The "Instructor-endorsed" badge now shows (or not) everywhere the source appears.

### 2.3 Trust summaries
`trust_summaries(ctx, source_ids)`: three grouped count queries (upvotes, flags, endorsements) plus "mine" lookups for the viewer, combined with `can_trust_action` per source. Used by U2's note list, note page and lecture page, and later by U4/U5 citations.

---

## 3. Weights (C7)

### 3.1 `recompute(source_id)`
1. Load kind and counts: upvotes, flags, endorsed, `agreed` and total agreement records.
2. `compute_weight(WeightInputs(...), DEFAULT_WEIGHT_CONFIG)`; store in `Source.weight` (no commit; caller's transaction).

### 3.2 Startup backfill
`recompute_all()` runs once in app startup after U1's job recovery, in batches of 200 sources per transaction. Logged as "Recomputed weights for n sources".

### 3.3 U2 hooks
- Upload and replace (`SourceService`): after the source row is saved, `recompute(source_id)` (instructor material gets 3.0 immediately).
- Delete and Refresh: `remove_source_rows` calls `remove_trust_rows` first (section 5.4).

### 3.4 Ranking explanation (US-6.1)
`ranking_explanation()` builds `RankingExplanation` from `DEFAULT_WEIGHT_CONFIG`: the precedence list (FR-6.1) and one line per signal with its constant, for example "Upvotes add up to 0.5; five upvotes give half of that."

---

## 4. Retrieval (C8)

### 4.1 `search(course_id, query, viewer, lecture_ids=None, kinds=None, top_k=12)`
1. Validate the query and `top_k` (BR-U3-4.1, 4.7).
2. Select candidate passages: course, source `indexed`, kind filter, lecture filter (BR-U3-4.2 to 4.4). If none, return `[]`.
3. `ModelClient.embed([query], EmbedTask.query)` → query vector.
4. Unpack passage vectors into a matrix (skip wrong lengths); `cosine_similarities`; load each source's weight; `combine_scores(sim, weights, 0.2)`.
5. Sort by score then passage ID; walk the list keeping at most 3 per source until `top_k` (BR-U3-4.7).
6. Present each source once with U2's `present_source(source, uploader_name, viewer, lectures)`; return `RetrievedPassage` list.

```mermaid
flowchart LR
    Q[Query] --> E[Embed query]
    C[Indexed passages in course, filtered] --> S[Cosine similarity]
    E --> S
    W[Source weights] --> M[Combine 0.8 sim + 0.2 weight]
    S --> M
    M --> R[Sort, max 3 per source, top k]
    R --> P[Present sources for viewer]
```

Text alternative: the query is embedded; the course's indexed passages (after filters) are compared by cosine similarity; similarities are combined with source weights (80/20); results are sorted, capped at 3 per source and `top_k`, and each source is presented for the viewer.

---

## 5. Conflicts (C11)

### 5.1 `compare(course_id, topic, passages, lecture_id)` (called by U4's `compare_passages` tool and U5's analysis)
1. Validate topic (1-200 chars). Compute the key (BR-U3-6.6). If a **resolved** conflict has that key, return its view (BR-U3-6.8).
2. Distinct sources among `passages` < 2 → return "no conflict" (BR-U3-5.1).
3. Take the first 12 passages; call `generate_structured(VersionGrouping)` with the quoted passage texts and IDs only (BR-U3-5.3).
4. Validate the output (BR-U3-5.5, 5.6); map passages to sources; build `VersionSupport` per version.
5. Not factual or fewer than 2 versions → "no conflict"; an existing open conflict with the key is left unchanged (BR-U3-6.7).
6. `decide_majority`; `label_versions`.
7. In one transaction: create the conflict, or replace an open conflict's versions and supports; set `majority_version_id`; `record_agreement` with the replaced set (BR-U3-7); `recompute_many` for every source whose records changed; commit.
8. Return `ComparisonResult` with presented versions.

### 5.2 `resolve(ctx, conflict_id, version_id, endorse)` (US-8.2)
1. Course instructor; conflict in the course; version in the conflict (else 404 / 422).
2. Upsert `ConflictResolution`; `status = resolved`; `updated_at`.
3. Rewrite agreement records from the chosen version (BR-U3-7.3).
4. If `endorse`: endorse each student note and website source in the chosen version (BR-U3-8.2).
5. Recompute affected sources; commit.

### 5.3 Reading
- `list_conflicts(ctx, lecture_id=None, status=None)`: course instructors; newest `updated_at` first; each as `ConflictView` with presented sources.
- `get(ctx, conflict_id)`: one `ConflictView`.
- `resolved_for_lectures(course_id, lecture_ids)`: for U4 (BR-U3-8.4).

### 5.4 Source removal (`remove_trust_rows`, called inside `remove_source_rows`)
1. Collect conflicts that have supports or records for the removed sources.
2. Delete the sources' upvotes, flags, endorsement, agreement records and supports.
3. For each affected conflict: drop versions with no supports; fewer than 2 versions → delete the conflict, its records and resolution; chosen version gone → delete the resolution and set `open`; otherwise recompute the majority and replace the records.
4. Recompute weights of the remaining sources whose records changed (BR-U3-9.1).

---

## 6. Story Traceability

| Story | Where |
|---|---|
| US-5.1 | 2.1; BR-U3-1.2, 1.5, 3 |
| US-5.2 | 2.1; BR-U3-1.3 |
| US-5.3 | 2.2; BR-U3-1.4, 1.7 |
| US-6.1 | 3.4; frontend 3 |
| US-6.2 | 3.1, 4.1, 5.1; BR-U3-3, 4.6, 7 |
| US-8.1 | 5.1; BR-U3-5, 6 (display in guides is U4) |
| US-8.2 | 5.2, 5.3; BR-U3-8; frontend 4 |
| US-3.5, US-4.4 (U3 part) | 2.3; frontend 2 |
| US-4.5, US-4.6, US-4.7 (U3 part) | 3.3, 5.4; BR-U3-9 |
