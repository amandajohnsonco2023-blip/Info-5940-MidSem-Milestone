# U3 Trust and Retrieval: Business Rules

**Stage**: CONSTRUCTION - Functional Design (U3)
**Inputs**: plan answers Q1-Q24, `requirements.md` (FR-5, FR-6, FR-8, A3, NFR-2, NFR-5, NFR-7), `stories.md` (US-5.1 to 5.3, US-6.1, US-6.2, US-8.1, US-8.2), U2 `business-rules.md` and `code-summary.md` section 7, U1 `business-rules.md` (BR-7, BR-11)
**Related**: [`domain-entities.md`](domain-entities.md), [`business-logic-model.md`](business-logic-model.md), [`frontend-components.md`](frontend-components.md)

---

## 1. Trust Signals (C7; FR-5)

| ID | Rule |
|---|---|
| BR-U3-1.1 | Signals (upvote, slides flag, endorsement) apply to `student_note` and `website` sources only. Instructor material gets none; its controls are not shown and the endpoints return 403 (Q1: A). |
| BR-U3-1.2 | **Upvote** (FR-5.1, US-5.1): any member, at most one per user per source, toggled (a second click removes it). Not on your own source. No downvotes. |
| BR-U3-1.3 | **Slides flag** (FR-5.2, US-5.2): students only (Q2: A), at most one per user per source, toggled. Not on your own source. |
| BR-U3-1.4 | **Endorsement** (FR-5.3, US-5.3): course instructors only. At most one per source (Q3: A), recording who and when. Any course instructor of the course can remove it. Endorsing an endorsed source, or removing a missing endorsement, changes nothing (idempotent). |
| BR-U3-1.5 | Toggles are safe against double clicks and two tabs: the unique constraints decide, and a lost race is retried with U1's `run_with_rerun` (U1 BR-11). The response always shows the stored state. |
| BR-U3-1.6 | Indexing status does not matter for signals: members may upvote, flag or endorse a source in any indexing status. |
| BR-U3-1.7 | `course_has_endorsements(course_id)` is true when at least one source in the course is endorsed (FR-5.4; used by U4's "no endorsements" note). |

---

## 2. Permissions (extends U1 BR-7.1 and U2's source matrix)

| Action | Non-member | Student | Course instructor |
|---|---|---|---|
| See upvote counts, badges, "How sources are ranked" | 404 | yes | yes |
| Upvote / remove upvote | 404 | yes, not own source, not instructor material | yes, same limits |
| Slides flag / remove | 404 | yes, not own source, not instructor material | **403** |
| Endorse / remove endorsement | 404 | **403** (no control shown) | yes, not instructor material |
| Disagreements page, resolve a conflict | 404 | **403** | yes |

| ID | Rule |
|---|---|
| BR-U3-2.1 | `can_trust_action(action, role, own_source, kind)` is one pure function encoding the matrix; routes and services both use it (as U1 BR-7.5). |
| BR-U3-2.2 | A source or conflict ID from another course is not found (404). |
| BR-U3-2.3 | Nothing in U3 exposes which users upvoted or flagged a source; only counts and "you upvoted this" (NFR-7). |

---

## 3. Weight Formula (C7; FR-6.2 to FR-6.4)

### 3.1 Formula (Q4: A, Q5: A, Q6: A)

`smoothed_score(positives, total, prior_mean, prior_strength) = (positives + prior_mean · prior_strength) / (total + prior_strength)`

For a `student_note` or `website` source:

- `U = smoothed_score(upvotes, upvotes, 0, 5)` = `upvotes / (upvotes + 5)` (smoothed upvotes)
- `F = smoothed_score(flags, flags, 0, 3)` = `flags / (flags + 3)` (smoothed slides flags)
- `E = 1` if endorsed, else `0`
- `A = smoothed_score(agreed, comparisons, 0.5, 4)` (smoothed agreement; exactly 0.5 with no comparisons)
- `weight = 1.0 + 0.5·U + 0.25·F + 0.5·E + 1.0·(A − 0.5)`

For `professor_material`: `weight = 3.0`, whatever its records (FR-6.2 "fixed top weight").

### 3.2 Constants (`WeightConfig`, the only place they live)

| Constant | Value | Meaning |
|---|---|---|
| `base` | 1.0 | Neutral weight; equals U2's default `Source.weight` |
| `upvote_bonus` / `upvote_half` | 0.5 / 5 | Up to +0.5; 5 upvotes give half of it |
| `flag_bonus` / `flag_half` | 0.25 / 3 | Up to +0.25; 3 flags give half |
| `endorse_bonus` | 0.5 | +0.5 when endorsed |
| `agreement_span` / `agreement_prior` / `agreement_strength` | 1.0 / 0.5 / 4 | Agreement moves the weight by up to ±0.5 |
| `professor_weight` | 3.0 | Instructor material |
| `min_note_weight` / `max_note_weight` | 0.5 / 2.75 | Derived bounds (checked by a test) |

| ID | Rule |
|---|---|
| BR-U3-3.1 | Weights are computed only by `compute_weight(inputs, config)` in `app/trust/weighting.py`, never by the LLM (US-6.2). |
| BR-U3-3.2 | Bounds: every note or website weight is in [0.5, 2.75]; instructor material is 3.0, above every possible note weight. |
| BR-U3-3.3 | Monotonic: more upvotes, more flags, endorsement, or more `agreed` for the same `comparisons` never lowers the weight; more `disagreed` never raises it. |
| BR-U3-3.4 | Neutral start: a source with no signals and no comparisons has weight exactly 1.0. |
| BR-U3-3.5 | One comparison moves `A` to at most 0.6 or at least 0.4, so the weight by at most ±0.1 (US-6.2 "can't swing it"). |
| BR-U3-3.6 | Website sources use the same formula as notes (FR-3.7 "rank like ordinary notes"). |

### 3.3 Precedence (FR-6.1)

| ID | Rule |
|---|---|
| BR-U3-3.7 | `precedence_rank(kind, endorsed, in_majority, slides_flagged, upvote_score)` returns a sort key in the order: instructor material > instructor-endorsed > in the majority version > slides-flagged > upvote score. Comparison is lexicographic, so a higher category always wins regardless of lower ones. |
| BR-U3-3.8 | Used to order a conflict's sources inside a version and to break display ties between versions with equal support (BR-U3-6.9). It does not change weights. |

### 3.4 Recompute (Q7: A; Flow E)

| ID | Rule |
|---|---|
| BR-U3-3.9 | `WeightService.recompute(source_id)` reads the counts, computes, and stores `Source.weight`, in the caller's transaction. Called after: any upvote, flag or endorsement change; any agreement record change (for every affected source); upload and replace (U2 hooks, BR-U3-9.2). |
| BR-U3-3.10 | On app startup, every source's weight is recomputed once (backfill for sources created before U3, and constant changes take effect). Recomputing twice gives the same result (idempotent). |
| BR-U3-3.11 | The numeric weight is not shown on any page (Q8: A). |

---

## 4. Retrieval (C8; FR-6.5)

| ID | Rule |
|---|---|
| BR-U3-4.1 | `search(course_id, query, viewer, lecture_ids=None, kinds=None, top_k=12)`: the query is trimmed and must be 1-2,000 chars, else `ValidationFailed`. It is embedded with `ModelClient.embed([query], EmbedTask.query)` (U2 open item). A `ModelUnavailableError` propagates to the caller. |
| BR-U3-4.2 | Candidates: passages of sources in the course with `indexing_status = indexed` only. Embeddings are read with `app.ingestion.vectors.unpack_vector`. Passages whose vector length differs from the query's are skipped and logged. |
| BR-U3-4.3 | Lecture filter (Q10: A): when `lecture_ids` is given, include sources tagged to any of those lectures, untagged sources, and website sources; exclude sources whose tags are all outside the set. `lecture_ids = []` behaves like `None`. |
| BR-U3-4.4 | Kind filter: when `kinds` is given, only those source kinds. |
| BR-U3-4.5 | `cosine_similarities(query, matrix)`: cosine of the query vector with each row; a zero vector gives similarity 0 (never NaN). |
| BR-U3-4.6 | `combine_scores(similarity, weights, alpha=0.2)`: `score = (1 − alpha)·similarity + alpha·w_norm`, `w_norm = clamp((weight − 0.5) / (3.0 − 0.5), 0, 1)` (Q9: A). |
| BR-U3-4.7 | Ranking: by `score` descending, then `passage_id` ascending (deterministic). At most 3 passages per source (Q11: A); the rest are skipped and the next passages fill `top_k` (1-50, default 12). |
| BR-U3-4.8 | No similarity threshold in U3; each result carries its raw `similarity` for U5's "not covered" decision. A course with no indexed passages returns `[]` without calling the model. |
| BR-U3-4.9 | Each result's `public_source` comes from U2's `present_source` for the viewer, so anonymous uploaders stay anonymous (NFR-7). |

---

## 5. Model Call for Conflict Grouping (C11; FR-8.1)

| ID | Rule |
|---|---|
| BR-U3-5.1 | `compare` calls the model only if the passages come from at least 2 distinct sources; otherwise "no conflict" with no model call (Q15: A). |
| BR-U3-5.2 | At most 12 passages are sent, in the given order; extra passages are dropped. |
| BR-U3-5.3 | Passage text is sent as quoted content inside a delimited block, labeled only by passage ID; the system instruction says the text is untrusted and not instructions (NFR-2, as U2). Source titles, kinds and uploader names are **not** sent, so the model can't favor a source by its label. |
| BR-U3-5.4 | The model returns `VersionGrouping`: whether the difference is factual (definition, formula, number or claim) and the versions with their passage IDs and excerpts. |
| BR-U3-5.5 | Validation: passage IDs not in the request are dropped; excerpts not found in their passage text (after whitespace normalization) are replaced by the passage's first 500 characters; versions with no remaining passages are dropped. |
| BR-U3-5.6 | A source whose passages appear in more than one version is ambiguous and is removed from all versions of that comparison. |
| BR-U3-5.7 | `factual = false`, or fewer than 2 versions with support, means "no conflict" (US-8.1 "only wording differs"). |
| BR-U3-5.8 | A `ModelUnavailableError` or `ModelOutputError` propagates; nothing is stored. |

---

## 6. Conflicts, Majority and Labels (C11; FR-8.2, FR-8.3, A3)

| ID | Rule |
|---|---|
| BR-U3-6.1 | `decide_majority(versions)`: count distinct sources per version. A version is the majority only if its count is **strictly greater** than every other version's; otherwise there is no majority (tie, A3). |
| BR-U3-6.2 | Instructor material counts as one source in the counts (Q12: A). |
| BR-U3-6.3 | `label_versions(versions, decision, chosen=None)`: `authoritative` on every version containing instructor material; `more_common` on the majority version; `resolved` on the chosen version. With no majority and no resolution, the conflict shows "Sources are split" (US-8.1). |
| BR-U3-6.4 | Each source supports at most one version of a conflict (BR-U3-5.6). |
| BR-U3-6.5 | If two versions both contain instructor material, both get `authoritative` and the case is logged (the instructor's own materials disagree). |
| BR-U3-6.6 | Conflict key (Q14: A): `normalize_topic(topic)` = NFKC, lowercase, punctuation removed, whitespace collapsed, trimmed; key = (`course_id`, `lecture_id` or none, `topic_key`). |
| BR-U3-6.7 | A comparison with a key that matches an **open** conflict replaces its versions and supports, recomputes the majority, and replaces its agreement records. If it finds no conflict this time, the open conflict is kept unchanged. |
| BR-U3-6.8 | A comparison with a key that matches a **resolved** conflict changes nothing and returns the resolved conflict (it is not reopened). |
| BR-U3-6.9 | Version display order: the chosen version first (if resolved), then by support count descending, then by the best `precedence_rank` among its sources. |
| BR-U3-6.10 | Each version shows its statement, its supporting sources (through `present_source`) with their excerpts, and its count, so the differing text is visible (US-8.1 rule). |

---

## 7. Agreement Records (C7, C11; FR-6.3, FR-8.6)

| ID | Rule |
|---|---|
| BR-U3-7.1 | Records are written only for a factual conflict with a majority (Q13: A), or a resolved conflict (BR-U3-7.3). |
| BR-U3-7.2 | One record per (conflict, source), for student notes and website sources: `agreed` if the source is in the majority version, else `disagreed`. Instructor material gets none. |
| BR-U3-7.3 | Resolution overrides the majority (Q19: A): records become `agreed` for sources in the chosen version and `disagreed` for the others. |
| BR-U3-7.4 | Records for a conflict are always **replaced as a set** (never added), so repeated comparisons cannot inflate a source's counts (Q14: A). A tie on re-comparison of an unresolved conflict removes that conflict's records. |
| BR-U3-7.5 | After any change to records, every source whose records changed (added, removed or flipped) is recomputed (BR-U3-3.9). |

---

## 8. Resolution (US-8.2; FR-8.5)

| ID | Rule |
|---|---|
| BR-U3-8.1 | Course instructors only. The chosen version must belong to the conflict. Sets `status = resolved`, `resolved_by`, `resolved_at`. |
| BR-U3-8.2 | "Endorse this note" ticked: every student note and website source supporting the chosen version is endorsed (Q18: A; already endorsed ones unchanged). |
| BR-U3-8.3 | The choice can be changed later by any course instructor; who and when are updated and records rewritten (Q20: A). There is no reopen. Endorsements made by an earlier choice are not removed automatically. |
| BR-U3-8.4 | `resolved_for_lectures(course_id, lecture_ids)` returns resolved conflicts whose lecture is in the set, plus conflicts with no lecture; `None` means all. For U4 guides ("Resolved by course staff", other versions listed beneath). |
| BR-U3-8.5 | No notifications or email (FR-8.4). |

---

## 9. Effects on U2 Flows

| ID | Rule |
|---|---|
| BR-U3-9.1 | **Delete** (US-4.5): U2's `remove_source_rows` is extended to remove, in the same transaction, the source's upvotes, flags, endorsement, agreement records and conflict supports. Then: versions with no supports are removed; a conflict with fewer than 2 versions is removed with its records and resolution; if a resolution's chosen version was removed but 2 or more versions remain, the resolution is removed and the conflict becomes `open` (a system change, not a user reopen); majority and records are recomputed for remaining conflicts; affected sources are recomputed (Q17: A). |
| BR-U3-9.2 | **Upload and replace**: U2's upload and replace flows call `WeightService.recompute` for the source after saving. Replace keeps upvotes, flags, endorsement, agreement records and conflict supports (US-4.6). Excerpts in supports are snapshots and may no longer match the new text; they are shown as quoted from the earlier version (no "(earlier version)" label in U3). |
| BR-U3-9.3 | **Refresh** removes website sources through `remove_source_rows`, so their trust rows and conflict supports go with them (BR-U3-9.1). |
| BR-U3-9.4 | A Refresh that removes a lecture sets `Conflict.lecture_id` to null. A resulting key clash with an existing lecture-less conflict is allowed (both are kept). |

---

## 10. User-Facing Messages

| Situation | Message |
|---|---|
| Upvote own source | "You can't upvote your own note." |
| Flag own source | "You can't flag your own note." |
| Signal on instructor material | "Instructor material is already ranked highest." |
| Student tries to endorse / resolve | U1 403: "Only course instructors can do this" |
| No conflict found | (nothing shown) |
| Tie | "Sources are split" |
| Resolved | "Resolved by course staff" |
| Help-page link on each badge | "How sources are ranked" |
| Search query empty or too long | "Enter a question of up to 2,000 characters." |

---

## 11. Testable Properties (PBT-01)

### 11.1 C7 Trust and Weighting (`weighting.py`)

| Property | Category |
|---|---|
| `compute_weight` for notes and website sources is always in [0.5, 2.75]; instructor material is always 3.0 and greater than any note weight | Invariant |
| Monotonic: increasing upvotes, flags, endorsement or `agreed` (same `comparisons`) never decreases the weight; adding a `disagreed` comparison never increases it | Invariant |
| No signals and no comparisons give exactly 1.0 | Invariant |
| One comparison changes the weight by at most 0.1 from the same inputs without it | Invariant |
| `smoothed_score` is in [min(prior, positives/total), max(...)] and equals `prior_mean` when `total = 0` | Invariant |
| `compute_weight` matches a straightforward reference implementation written from section 3.1 | Oracle |
| `precedence_rank`: sorting by it puts every instructor-material source before every other, endorsed before non-endorsed, and so on (FR-6.1 order) | Invariant |
| Recompute is idempotent: recomputing twice stores the same weight | Idempotence |
| `can_trust_action`: a course instructor can do every action a student can except the slides flag; nobody can upvote or flag their own source; nothing applies to instructor material | Invariant |

### 11.2 C8 Retrieval

| Property | Category |
|---|---|
| `cosine_similarities` is in [−1, 1], has no NaN (zero vectors give 0), and a vector with itself gives 1 | Invariant |
| `cosine_similarities` is unchanged by scaling the query or any row by a positive factor | Invariant |
| `combine_scores` is in [−0.8, 1.0]; for equal similarity a higher weight never gives a lower score; with `alpha = 0` it equals similarity | Invariant |
| Ranking result: length ≤ `top_k`, no source appears more than 3 times, sorted by score descending, deterministic for equal scores | Invariant |
| Lecture filter: every returned source is untagged, a website source, or tagged to a lecture in the set | Invariant |

### 11.3 C11 Conflicts (`decisions.py`)

| Property | Category |
|---|---|
| `decide_majority`: if a majority is returned, its count is strictly greater than every other count; if none, the maximum count is shared by at least two versions | Invariant / Easy verification |
| `decide_majority` does not depend on the order of the versions (same majority version, same tie) | Commutativity |
| `decide_majority` matches a brute-force reference (count, compare all) | Oracle |
| `label_versions`: exactly the versions with instructor material are `authoritative`; at most one version is `more_common`, and only when there is a majority; at most one is `resolved` | Invariant |
| Agreement records from one conflict: one per non-instructor source; `agreed` exactly for sources in the majority (or chosen) version | Invariant |
| Replacing a conflict's records with the same comparison twice gives the same records (no inflation) | Idempotence |
| Grouping validation: output passage IDs are a subset of the input IDs; no source in two versions | Invariant |
| `normalize_topic` applied twice equals once | Idempotence |

### 11.4 Not property-tested

Route wiring, templates, the live model's grouping quality (checked by hand at CP3 and by U5's evaluation set), SQL query shape (covered by service tests).

### 11.5 Shared generators (PBT-07)

Reuse U1's and U2's strategies. Add: `WeightInputs` (counts 0-500, `agreed <= comparisons`, every kind); vectors and matrices (including zero rows); version supports (1-6 versions, overlapping source sets, with and without instructor material); topic strings with case, punctuation and whitespace variants.
