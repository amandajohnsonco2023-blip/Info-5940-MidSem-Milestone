# U3 Trust and Retrieval: Carry-Back Plan

**Stage**: CONSTRUCTION - after U3 Code Generation (final project Step 4: "review each unit's final design files and propagate any changes back up the chain to requirements and user stories. Make a plan for how to do this step by step before executing.")
**Driver**: Nancy Khosla
**Requested**: 2026-12-11, after U3 was merged into `main` (pull request #12)
**Pattern**: the same as U2 (D12, `u2-content-ingestion-carry-back-plan.md`) and U5 (D13): short "*Built in U3 (D14):*" notes under the affected requirements, one decision row D14, and `stories.md` changed only where an acceptance criterion changed.
**Scope**: documents only; no application code changes. U3's files on `main` (`app/trust/`, `app/retrieval/`, `app/conflicts/`, `aidlc-docs/construction/u3-trust-and-retrieval/`) were checked and are identical to the approved Code Generation output, so the review uses them as they are.
**Status**: plan approved by the driver 2026-12-11 ("yes"), including the optional Step 6; all steps done 2026-12-11.

---

## Steps

- [x] **Step 1: Gather U3's final decisions.** Read U3's final design and code documents and code, and list every built decision that touches FR-5, FR-6, FR-8, A3 or the U3 stories, with where it comes from:
  - `functional-design/`: `domain-entities.md`, `business-rules.md` (BR-U3-1 to BR-U3-11), `business-logic-model.md`, `frontend-components.md`; plan answers Q1-Q24
  - `code/business-logic-summary.md` (including section 4, the decisions made during code generation) and `code/code-summary.md` (including the U2 `config.py` fix)
  - code: `app/trust/weighting.py` (formula and constants), `app/trust/rules.py` (permissions), `app/trust/service.py`, `app/trust/cleanup.py`, `app/retrieval/scoring.py` and `service.py`, `app/conflicts/decisions.py`, `grouping.py` and `service.py`, and the routes and templates
- [x] **Step 2: Compare and list.** Compare Step 1's list with `requirements.md` FR-5.1 to FR-5.4, FR-6.1 to FR-6.5 (including the constants FR-6.4 left to Functional Design), FR-8.1 to FR-8.6 and A3, and with stories US-5.1 to US-5.3, US-6.1, US-6.2, US-8.1 and US-8.2. Record the result in a "Comparison" section of this plan: one row per requirement and story criterion, marked **Matches** (with the evidence) or **Differs** (what the requirement says, what was built, and the source). Where a criterion is delivered by another unit (FR-8.3 guide labels by U4; FR-8.4 coverage view by U5), check only the U3 part and say which unit owns the rest.
  - Candidate differences seen while planning, to be confirmed or dropped in this step:
    - FR-5.1 to FR-5.3: signals also apply to course website sources and never to instructor material; instructors may upvote; one shared endorsement per note that any course instructor can remove
    - FR-6.2: upvotes are smoothed with a saturating score `n / (n + 5)` rather than a Bayesian average against the course
    - FR-6.3: agreement prior 0.5 with strength 4; records written only when a conflict has a majority (ties write none); records for a conflict are replaced, not added, when it is compared again; a staff resolution overrides the majority
    - FR-6.4: the constants themselves (base 1.0; upvotes +0.5; slides flags +0.25; endorsement +0.5; agreement ±0.5; note range 0.5-2.75; instructor material 3.0); a per-course "How sources are ranked" page
    - FR-6.5: 80% similarity and 20% weight; at most 3 passages per note; only indexed notes; a lecture filter that keeps untagged notes and website pages
    - FR-8.1 and FR-8.2: comparisons need 2 or more sources and send at most 12 passages, with no titles or names; versions keep a quoted excerpt per source; a conflict is keyed by topic and lecture; instructor material counts as one source in the majority
    - FR-8.4 and FR-8.5: an instructor-only "Disagreements" page (linked from U5's coverage view) is where conflicts are resolved; endorsing endorses every note behind the chosen version; a resolution can be changed; deleting the chosen side reopens the conflict
    - FR-4.6 (U2 requirement, U3 effect): deleting a note removes its trust records; replacing it keeps them
    - Settings fix in U2's `app/config.py` (`GEMINI_EMBEDDING_DIM` from `.env`)
- [x] **Step 3: Update `requirements.md`.** For each **Differs** row, add a short "*Built in U3 (D14):*" note under that requirement, in the style of D12 and D13: plain language, one or two sentences, no code names unless needed. Leave matching requirements unchanged. Add decision row **D14** to the decisions table after D13: what was carried back, the sources (U3 Functional Design Q1-Q24, BR-U3 rules, Code Generation decisions in `business-logic-summary.md` section 4, this plan), and the other documents it affects.
- [x] **Step 4: Update `stories.md` only where an acceptance criterion changed.** Add a "*Built in U3:*" line under a story only if what a tester would check is different from what the story says (likely candidates: US-5.3, US-8.2). Stories whose criteria still hold as written are left unchanged and listed as such in the Comparison section.
- [x] **Step 5: Check `Vision.md` and `TechnicalEnvironment.md`.** Change them only if a statement there is now wrong (for example, the numpy library, or how endorsements, conflicts or ranking are described). Record the decision either way in this plan, as U2 did in its Step 5.
- [x] **Step 6: Proposed extra (say if you don't want it): application design.** U5 updated `component-methods.md` to its built interfaces (D13). For U3 this would mean: `component-methods.md` C7, C8 and C11 updated to the built signatures (for example `compare` and `resolved_for_lectures` take the viewer, `search` takes the viewer), and the new `ConflictSupport` table added to the entity list in `components.md`. Without this step, application design keeps the planned signatures and the differences are documented only in U3's code summary.
- [x] **Step 7: Log and deliver.** Log the request, this plan, the approval and the changes in `audit.md` (raw user input, ISO timestamps, appended); add the carry-back to U3's row and the progress list in `aidlc-state.md`; tick this plan's boxes as each step is done; package the changed files for the driver to add on a branch, open a pull request, and merge (documents only, so no new tests; the driver may rerun `uv run pytest -q` as a check).

## Comparison

Sources: U3 `functional-design/` (Q1-Q24, BR-U3-1 to BR-U3-11), `code/business-logic-summary.md` (section 4: decisions made during code generation), `code/code-summary.md`, and the code on `main`. Where another unit delivers part of a requirement, only U3's part is judged and the owner is named.

### Requirements

| Requirement | Result | What the requirement says / what was built | Source |
|---|---|---|---|
| FR-4.6 (U2 requirement, U3 effect) | **Differs** (adds) | Delete and replace of notes. Built: deleting a note also removes its upvotes, flags, endorsement, agreement records and its side of any disagreement (a disagreement left with one side is removed); replacing a note keeps all of them | BR-U3-9.1, 9.2; Q17: A; `app/trust/cleanup.py` |
| FR-5.1 Upvote | **Differs** (adds) | Matches: one per user, removable, not on own notes, no downvotes. Built in addition: course website pages can be upvoted; instructor material cannot; course instructors can upvote; only counts are shown, never who | Q1: A; BR-U3-1.1, 1.2, 2.3; `app/trust/rules.py` |
| FR-5.2 Matches slides | **Differs** (adds) | Matches: students only, one per user, removable, weaker than endorsement. Built in addition: also on website pages, not on instructor material; badge "Matches slides (n)" | Q1: A, Q2: A; BR-U3-1.3 |
| FR-5.3 Endorse | **Differs** (adds) | Matches: course instructors endorse and remove; "Instructor-endorsed" badge. Built in addition: one shared endorsement per note (any course instructor can remove it); website pages can be endorsed; instructor material cannot | Q1: A, Q3: A; BR-U3-1.4 |
| FR-5.4 No endorsements | **Matches** | `TrustService.course_has_endorsements`; U4 guides add "No instructor has endorsed any source in this course." (`app/guides/assembly.py`) | BR-U3-1.7; U4 |
| FR-6.1 Precedence | **Differs** (partly applied) | Order is implemented as `precedence_rank` (instructor material > endorsed > majority > slides > upvotes) and the help page shows it. But inside a disagreement, versions are listed by support count (a staff choice first); precedence only breaks ties between equally supported versions. Instructor material is always labeled "Authoritative", but an endorsed note's version is not moved ahead of a larger majority, and sources inside a version are listed in the order the comparison returned them (BR-U3-3.8 said precedence orders them; the code does not). U4 keeps U3's order | BR-U3-3.7, 3.8, 6.9; `app/conflicts/decisions.py` `order_versions`; `app/conflicts/service.py` `_views` |
| FR-6.2 Weight inputs | **Differs** | Says "smoothed upvote score (Bayesian average)". Built: a saturating score `n / (n + 5)` (and `n / (n + 3)` for flags), i.e. smoothed toward zero with no course-wide statistics. Other inputs match (flag bonus, endorsement bonus, agreement, instructor material fixed at the top); computed only in `app/trust/weighting.py` | Q5: A; BR-U3-3.1 |
| FR-6.3 Agreement score | **Differs** (details) | Matches: recorded per compared claim, smoothed ratio, deterministic, from stored records. Built: `(agreed + 2) / (comparisons + 4)` (neutral 0.5; one comparison moves it to 0.6 or 0.4 at most); records only when a disagreement has a majority (ties write none); only for notes and website pages; comparing the same topic again replaces that disagreement's records rather than adding; an instructor's resolution replaces the majority | Q6: A, Q13: A, Q14: A, Q19: A; BR-U3-7 |
| FR-6.4 Constants and help page | **Differs** (constants set) | Constants set in Functional Design: start 1.0; upvotes up to +0.5 (5 give half); flags up to +0.25 (3 give half); endorsement +0.5; agreement ±0.5; note range 0.5-2.75; instructor material 3.0. Recomputed on every change and for every note at app start; the number is not shown; a per-course "How sources are ranked" page generated from the constants | Q4: A, Q7: A, Q8: A, Q23: A; BR-U3-3.2, 3.9-3.11 |
| FR-6.5 Retrieval ranking | **Differs** (details) | Matches: cosine similarity in numpy combined with the weight. Built: `0.8 × similarity + 0.2 × weight scaled to 0-1`; 12 passages per search, at most 3 per note; only indexed notes; a lecture filter keeps untagged notes and website pages; raw similarity kept for U5's "not covered" | Q9: A, Q10: A, Q11: A; BR-U3-4 |
| FR-8.1 Factual only | **Differs** (adds) | Matches: model groups versions and says whether the difference is factual; wording-only gives no conflict. Built in addition: runs only with 2+ sources; at most 12 passages; the model sees passage text and IDs only (no titles or names); cited passages that were not sent are dropped | Q15: A; BR-U3-5 |
| FR-8.2 What a conflict records | **Differs** (adds) | Matches: topic, lecture, versions with sources, counts, majority. Built in addition: a quoted excerpt (up to 500 characters) per source, stored by source so it survives re-indexing (new table `ConflictSupport`); instructor material counts as one source; a disagreement is identified by course, lecture and topic | Q12: A, Q14: A, Q16: A; BR-U3-6 |
| FR-8.3 Labels in the guide | **Matches** (U3 part) | U3 provides "More commonly reported", "Authoritative (instructor material)", "Resolved by course staff" and "Sources are split"; U4 shows them in guides (`app/agent/tools/conflicts.py`, `templates/guides/partials/disagreement.html`) | BR-U3-6.3; U4 |
| FR-8.4 Stored, shown to instructors | **Differs** (where shown) | Stored: matches; no notifications: matches. Built: conflicts are listed and resolved on an instructor-only "Disagreements" page per course (filters for status and lecture); U5's coverage view shows open and resolved counts per lecture and links to that page | Q21: A; BR-U3-8.5; U5 `templates/coverage/partials/table.html` |
| FR-8.5 Resolution | **Differs** (details) | Matches: instructor chooses the version, optional endorsement, later guides show it as resolved (U4). Built: "Endorse the notes behind this version" endorses every note and website page in the chosen version; a resolution can be changed later (no reopen button); a resolved topic is not compared again; if all sources of the chosen version are deleted, the disagreement becomes open again | Q18: A, Q20: A; BR-U3-8, 9.1 |
| FR-8.6 Feeds agreement | **Matches** | `ConflictService` writes agreement records through `TrustService.record_agreement`, then recomputes weights | BR-U3-7.5 |
| A3 Majority | **Matches** | Strictly more distinct sources than every other version; a tie has no majority label ("Sources are split") | BR-U3-6.1 |

### Stories

| Story | Result | Notes |
|---|---|---|
| US-5.1 Upvote | **Matches** | Count changes, button shows the state, second click removes, own note disabled (with the text "You can't upvote your own note"). Website pages are an addition that changes no criterion |
| US-5.2 Matches slides | **Matches** | Badge with a count, toggle, not on own note, ranks below endorsement and majority |
| US-5.3 Endorse | **Matches** | Badge everywhere, weight increases, removal, students get no control and 403. One shared endorsement changes no criterion |
| US-6.1 How sources are ranked | **Matches** | Precedence order and plain-language lines; every badge links to the page; text generated from the weight module's constants |
| US-6.2 Agreement over time | **Matches** | Smoothed agreement in the weight; near neutral with few comparisons; equally relevant passages ranked by weight; computed by code (tests in `test_trust_rules.py`, `test_retrieval.py`, `test_cp3.py`) |
| US-8.1 Disagreements | **Matches** (U3 part) | Versions with sources and counts, "More commonly reported", "Sources are split", "Authoritative (instructor material)", wording-only gives none, differing text kept, stored and feeding agreement. The guide block itself is U4 |
| US-8.2 Resolve | **Differs** | The story says the conflict is resolved "in the coverage view" and endorses "the note behind the chosen version". Built: resolved on the Disagreements page (linked from the coverage view); every note behind the chosen version is endorsed; the choice can be changed |

### Other documents

- **Vision.md**: no change. Its MVP features (upvotes, slides flags, endorsements, flagged disagreements with majority and authoritative labels, conflict resolution, ranking explanation) all exist. Its precedence statement describes the intended trust order; how far U3 applies it inside a disagreement is recorded under FR-6.1 and D14 rather than weakening the vision.
- **TechnicalEnvironment.md**: change needed. Section 2 lists the libraries added by units (U2's line) but not `numpy`, which U3 added for retrieval scoring.
- **U2 settings fix** (`app/config.py`, `GEMINI_EMBEDDING_DIM` read from `.env`): a bug fix that makes the documented `.env.example` work; it changes no requirement, so it is recorded only in D14 and U3's code summary.

## Changes Carried Back

| Where | Was | Now | Source |
|---|---|---|---|
| FR-4.6 | Delete and replace notes | Deleting also removes trust records and the note's side of any disagreement; replacing keeps them | BR-U3-9; Q17: A |
| FR-5.1 | Upvote another member's note | Also website pages; never instructor material; instructors may upvote; counts only | Q1: A; BR-U3-1.2, 2.3 |
| FR-5.2 | Students flag "matches slides" | Also website pages; never instructor material; instructors endorse instead; "Matches slides (n)" | Q1: A, Q2: A |
| FR-5.3 | Instructors endorse and remove | One shared endorsement per note, removable by any course instructor; website pages yes, instructor material no | Q1: A, Q3: A |
| FR-6.1 | Precedence when sources disagree | Applied as one sort key and on the help page; inside a disagreement only as a tie-breaker after support count | BR-U3-6.9; code |
| FR-6.2 | Bayesian-average upvote score | Saturating `n / (n + 5)` (flags `n / (n + 3)`) | Q5: A |
| FR-6.3 | Smoothed agreement ratio | `(agreed + 2) / (comparisons + 4)`; records only with a majority, replaced on re-comparison, overridden by a resolution | Q6, Q13, Q14, Q19 |
| FR-6.4 | Constants set in Functional Design | 1.0 start; +0.5 upvotes, +0.25 flags, +0.5 endorsement, ±0.5 agreement; notes 0.5-2.75; instructor material 3.0; recomputed on change and at start; per-course help page | Q4, Q7, Q8, Q23 |
| FR-6.5 | Similarity combined with weight | 0.8/0.2; 12 per search, 3 per note; indexed only; lecture filter keeps untagged and website pages | Q9-Q11 |
| FR-8.1 | Factual differences only | 2+ sources, at most 12 passages, text and IDs only, unknown passages dropped | Q15: A; BR-U3-5 |
| FR-8.2 | Topic, lecture, versions, counts, majority | Plus a quoted excerpt per source (`ConflictSupport`); instructor material counts once; keyed by course, lecture and topic | Q12, Q14, Q16 |
| FR-8.4 | Shown in the coverage view | Listed and resolved on an instructor Disagreements page; the coverage view shows counts and links to it | Q21: A |
| FR-8.5 | Resolve, optionally endorse "the note" | Endorses every note behind the version; changeable; resolved topics not re-compared; reopens if the chosen side is deleted | Q18, Q20; BR-U3-9.1 |
| D14 | (new) | Decision row listing the above, the numpy library and the U2 settings fix | this plan |
| US-8.2 | Resolve "in the coverage view"; endorse "the note behind" | *Built in U3* line: Disagreements page linked from the coverage view; every note behind the version; changeable | Q18, Q20, Q21 |
| TechnicalEnvironment.md section 2 | U2's libraries only | `numpy` line (added in U3) | U3 plan Step 1 |
| `components.md` C7, C8, C11, entity table | Planned responsibilities; no `ConflictSupport` | "Built in U3" notes; built interfaces; `ConflictSupport` entity | D14 |
| `component-methods.md` C7, C8, C11 | Planned signatures | Built signatures (viewer instead of role or course ID; `trust_summaries`, `remove_trust_rows`, `rank_passages`, `rebuild_after_removal`) | D14 |
| `application-design.md`, `unit-of-work.md` | Entity and table lists without `ConflictSupport` | `ConflictSupport` added | D14 |

Unchanged after checking: FR-5.4, FR-8.3, FR-8.6, A3; stories US-5.1, US-5.2, US-5.3, US-6.1, US-6.2, US-8.1; Vision.md (see Comparison, "Other documents").

**Open item for the team (not a documents change):** FR-6.1 says an endorsed note outranks the majority when sources disagree, but inside a disagreement U3 lists versions by support count, so a larger unendorsed majority is listed first (it is still labeled only "More commonly reported", and instructor material is still labeled "Authoritative"). If the team wants FR-6.1 applied fully, a small code change in `order_versions` (and ordering sources inside a version by `precedence_rank`) would do it; otherwise the D14 note records the built behavior.
