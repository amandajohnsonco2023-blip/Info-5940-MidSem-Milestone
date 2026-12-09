# U3 Trust and Retrieval: Functional Design Plan

**Stage**: CONSTRUCTION - Functional Design (unit U3)
**Unit**: U3 Trust and Retrieval (C7 Trust and Weighting, C8 Retrieval, C11 Conflicts)
**Owner (driver)**: Nancy Khosla. U3 is unit 3 of 5 in the sequential build order (U1 → U2 → U3 → U4 → U5).
**Stories**: US-5.1, US-5.3, US-8.1 (Must); US-5.2, US-6.1, US-6.2, US-8.2 (Should). Contributions: badges and upvote counts on U1's lecture pages and U2's note lists (US-3.5 and US-4.4 fully accepted at CP3); weights kept on replace (US-4.6), trust rows removed on delete (US-4.5), top weight for professor material (US-4.7).
**Checkpoint**: CP3 Trust and Retrieval (see `unit-of-work-dependency.md` section 3)
**Owned tables**: `Upvote`, `SlidesFlag`, `Endorsement`, `AgreementRecord`, `Conflict`, `ConflictVersion`, `ConflictResolution`, plus `ConflictSupport` (added in this design); writes `Source.weight`
**Inputs**: `unit-of-work.md` (U3 section), `unit-of-work-story-map.md`, `components.md` and `component-methods.md` (C7, C8, C11), `services.md` (Flow E), `requirements.md` (FR-5, FR-6, FR-8, A3, NFR-5, NFR-7), `stories.md`, U2 `functional-design/`, U2 `code/code-summary.md` section 7 (open items for U3), U2 code on `unit/u2-content-ingestion` (`Source.weight` default 1.0, `IndexingStatus.indexed`, `remove_source_rows`, `present_source`, `app.ingestion.vectors.unpack_vector`, `EmbedTask.query`)
**Base branch**: started from `unit/u2-content-ingestion` before the U2 pull request is merged (team decision 2026-12-08, see `audit.md`); U3's branch is rebased onto `main` after CP2 is merged.
**Extensions**: Property-Based Testing enabled (full, PBT-01 to PBT-10). Security Baseline and Resiliency Baseline disabled.
**NFR stages**: skipped for U3 (`unit-of-work.md`, Q11: A). U3's one LLM call (conflict grouping) uses U2's `ModelClient` and its NFR decisions.

---

## Part A: Plan Steps

- [x] Step 1: Analyze unit context (unit definition, story map, component methods, requirements, U2 interfaces and open items)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed)
  - Answered 2026-12-08 by the AI at the driver's request (the driver asked the AI to answer the U2 questions the same way and asked for U3 to be done). The AI chose the marked recommendation for every question. No ambiguous answers. The driver reviews these answers when approving the stage.
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u3-trust-and-retrieval/functional-design/`
  - [x] `domain-entities.md`: the eight owned tables (seven plus `ConflictSupport`), `Source.weight`, enums (`ConflictStatus`, `VersionLabel`, `AgreementOutcome`), value objects (`WeightInputs`, `WeightConfig`, `SourceWeight`, `RankingExplanation`, `RetrievedPassage`, `VersionGrouping`, `VersionSupport`, `MajorityDecision`, `LabeledVersion`, `ComparisonResult`, `ConflictView`, `ResolvedConflict`, `TrustSummary`)
  - [x] `business-rules.md`: signal rules (upvotes, flags, endorsements), the weight formula and constants, precedence, recompute and backfill, retrieval scoring and filters, conflict grouping, majority and labels, agreement records, conflict storage and de-duplication, resolution, delete/replace effects, permissions, messages
  - [x] `business-logic-model.md`: flows for toggling signals, recompute, backfill, U2 hooks, search, compare, resolve, list conflicts, resolved conflicts for U4
  - [x] `frontend-components.md`: badges and trust controls on note detail, note lists and lecture pages; "How sources are ranked" page; instructor "Disagreements" page with the resolve form
  - [x] "Testable Properties" section (PBT-01; in `business-rules.md`) covering C7, C8 and C11, with a category per property
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval - approved 2026-12-09 by Nancy Khosla
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Answers below were filled in by the AI on 2026-12-08 at the driver's request; the driver reviews them at stage approval and may change any. Options marked **(Recommended)** were the AI's suggestion.

### Trust Signals (C7)

## Question 1
Which sources can receive upvotes, slides flags and endorsements?

A) Student notes and website sources. Instructor material already has the fixed top weight, so it gets none of the three **(Recommended)**

B) Student notes only

C) All three kinds, including instructor material

D) Other (please describe after [Answer]: tag below)

[Answer]: A. Website sources rank like ordinary notes (FR-3.7), so they should be able to earn trust the same way; signals on instructor material would change nothing.

## Question 2
Who may add a "matches the posted slides" flag (FR-5.2 says "a student")?

A) Students only; course instructors endorse instead **(Recommended)**

B) Any member

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Keeps the two signals distinct: flags are the class's view, endorsement is staff's.

## Question 3
How should endorsements be stored and removed?

A) At most one endorsement per source (the course's endorsement, not per instructor), recording who endorsed and when; any course instructor of that course can remove it **(Recommended)**

B) One per instructor; the badge shows while at least one instructor endorses; each instructor removes only their own

C) Other (please describe after [Answer]: tag below)

[Answer]: A. One endorsement per note matches the single "Instructor-endorsed" badge and keeps the weight bonus binary.

### Weight Formula (C7; FR-6.2 to FR-6.4)

## Question 4
How should the weight formula be shaped?

A) Additive around a neutral 1.0 (U2's default, so unweighted notes are already neutral):
`weight = 1.0 + 0.5·U + 0.25·F + 0.5·E + 1.0·(A − 0.5)`, where U = smoothed upvotes, F = smoothed flags, E = 1 if endorsed, A = smoothed agreement. Range 0.5 to 2.75. Instructor material is fixed at 3.0, above any note **(Recommended)**

B) Multiplicative: `weight = 1.0 · (1 + U) · (1 + 0.5·F) · (1 + E) · (0.5 + A)`, instructor material fixed above the maximum

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Each signal's effect is easy to explain on the help page, the bounds are clear, and it is monotonic in every signal.

## Question 5
How should upvotes and flags be smoothed ("a few early votes cannot swing it")?

A) Saturating score `n / (n + k)` (the same `smoothed_score` function with a prior mean of 0): k = 5 for upvotes (5 upvotes give half the bonus), k = 3 for flags **(Recommended)**

B) Bayesian average against course size: upvotes divided by the number of members who could have voted, smoothed toward the course average

C) Other (please describe after [Answer]: tag below)

[Answer]: A. It needs no course-wide statistics, is bounded, and a single upvote adds only a small amount.

## Question 6
How should the agreement score be smoothed (FR-6.3)?

A) `smoothed_score(agreed, comparisons, prior_mean = 0.5, prior_strength = 4)`: with no comparisons it is exactly neutral (0.5); one comparison moves it at most to 0.6 or 0.4 **(Recommended)**

B) Same, with prior strength 10 (slower to move)

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Strength 4 lets the score respond after a handful of comparisons at demo scale, while one comparison can't swing it (US-6.2).

## Question 7
When is a source's weight recomputed?

A) Immediately, in the same transaction as the change: upvote, flag, endorsement, agreement records, upload and replace (U2 hooks). On app startup, every source's weight is recomputed once (backfill, and constants changes take effect) **(Recommended)**

B) Same, but backfill is a one-time command instead of a startup step

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Demo scale makes a startup recompute cheap, and it removes a manual step.

## Question 8
Should the numeric weight be shown anywhere?

A) No; pages show badges and counts, and the help page explains the formula in words with the constants **(Recommended)**

B) Show the number to course instructors on the note page

C) Show it to everyone

D) Other (please describe after [Answer]: tag below)

[Answer]: A. A number invites gaming and needs explaining; badges carry the meaning.

### Retrieval (C8; FR-6.5)

## Question 9
How should similarity and weight be combined into one ranking score?

A) `score = 0.8 · similarity + 0.2 · w_norm`, where `w_norm = (weight − 0.5) / (3.0 − 0.5)` maps the weight range onto 0-1. Relevance dominates; between equally relevant passages the higher-weight source wins (US-6.2) **(Recommended)**

B) `score = similarity · weight` (multiplicative)

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Bounded and predictable; a very trusted but off-topic note can't outrank a relevant one.

## Question 10
What should a lecture filter include (used by U4 for exam and range guides)?

A) Sources tagged to any lecture in the set, plus untagged sources and website sources; sources tagged only to lectures outside the set are excluded **(Recommended; FR-4.4 says untagged notes are still used)**

B) Only sources tagged to a lecture in the set

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Keeps untagged notes useful while keeping out notes clearly about other lectures.

## Question 11
How many passages should `search` return, and should one source be allowed to dominate?

A) `top_k` default 12, at most 3 passages per source; no similarity threshold in U3 (each result carries its raw similarity so U5 can decide "not covered") **(Recommended)**

B) `top_k` 12 with no per-source cap

C) Other (please describe after [Answer]: tag below)

[Answer]: A. A per-source cap keeps guides and answers drawing on several sources.

### Conflicts (C11; FR-8)

## Question 12
How is a version's support counted, and does instructor material count toward the majority?

A) Support = number of distinct sources in the version. Instructor material counts as one source like any other for "More commonly reported", and its version is also labeled "Authoritative (instructor material)" **(Recommended)**

B) Instructor material is left out of the counts and only labeled

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Simple and matches A3 ("more distinct sources support one version"); the authoritative label already shows precedence.

## Question 13
When are agreement records written (FR-6.3)?

A) Only for a factual conflict that has a majority version: each student note and website source in the conflict gets "agreed" (in the majority version) or "disagreed". Ties and "only wording differs" write nothing. Instructor material gets no records (its weight is fixed) **(Recommended)**

B) Also when sources agree with no conflict (every compared source gets "agreed")

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Model calls that find no conflict are noisy evidence; recording only decided disputes keeps the score meaningful.

## Question 14
How are repeated comparisons of the same topic handled (guides and "Analyze course" may compare the same claim many times)?

A) A conflict is keyed by course, lecture (or none) and normalized topic. A later comparison with the same key updates the open conflict's versions and **replaces** its agreement records (never adds to them), so re-runs can't inflate agreement. A resolved conflict with that key is kept as resolved and not reopened **(Recommended)**

B) Every comparison creates a new conflict and new agreement records

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Prevents duplicate conflicts in the coverage view and double-counted agreement.

## Question 15
What limits apply to one comparison?

A) Skip without calling the model unless the passages come from at least 2 distinct sources; send at most 12 passages; versions may only cite passage IDs that were sent, others are dropped; a result with fewer than 2 supported versions, or marked "wording only", is "no conflict" **(Recommended)**

B) Same, with at most 20 passages

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Bounded prompt size and strict validation of model output.

## Question 16
How should a version store its support, given that U2 gives passages new IDs on every re-index?

A) Store the version's statement plus, per supporting source, the source ID and a quoted excerpt (text copy, max 500 characters). Do not depend on passage IDs after the comparison **(Recommended)**

B) Store passage IDs

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Survives note replacement and keeps the differing text visible (US-8.1 rule).

## Question 17
What happens to conflicts when a note is deleted or replaced?

A) Delete: its support rows and agreement records are removed; a version left with no sources is removed; a conflict left with fewer than 2 versions is deleted (resolved or not). Replace: conflicts, support and agreement records are kept (weights are kept, US-4.6) **(Recommended)**

B) Delete: keep conflicts as they were, showing "(removed note)" for the missing source

C) Other (please describe after [Answer]: tag below)

[Answer]: A. A disagreement with one side gone is no longer a disagreement.

### Resolution (US-8.2)

## Question 18
When an instructor resolves a conflict with "Endorse this note" ticked, which notes are endorsed?

A) Every student note and website source supporting the chosen version **(Recommended)**

B) The instructor picks one note from the chosen version

C) Other (please describe after [Answer]: tag below)

[Answer]: A. One tick, no extra choice; the version's supporters are the notes "behind" it.

## Question 19
Does a resolution change agreement records?

A) Yes: the staff choice overrides the majority for that conflict. Records are rewritten so sources in the chosen version "agreed" and the others "disagreed", then weights are recomputed **(Recommended)**

B) No; agreement always follows the majority vote

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Staff decisions are stronger evidence than a vote count.

## Question 20
Can a resolution be changed?

A) Yes: a course instructor can choose a different version later (who and when are updated, and agreement records rewritten). There is no "reopen" **(Recommended)**

B) No; resolutions are final

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Mistakes can be fixed without adding a reopen state.

## Question 21
Where do course instructors resolve conflicts before U5 builds the coverage view?

A) U3 adds a small instructor-only "Disagreements" page per course (open and resolved conflicts, filter by lecture, resolve form). U5's coverage view links to it **(Recommended)**

B) No page in U3; the service only, with the UI in U5

C) Other (please describe after [Answer]: tag below)

[Answer]: A. US-8.2 is a U3 story due at CP3, so it needs a working page.

### Display (US-3.5, US-4.4, US-6.1)

## Question 22
Which badges and controls appear, and where?

A) Badges "Instructor material", "Instructor-endorsed" and "Matches slides (n)", plus the upvote count, on note lists, lecture pages and the note page; each badge links to "How sources are ranked". The note page has Upvote (toggle), Matches slides (students) and Endorse / Remove endorsement (course instructors), all HTMX toggles **(Recommended)**

B) Same badges, but controls only on the note page and counts only on the note page

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Matches US-3.5, US-4.4, US-5.x and US-6.1.

## Question 23
Where is "How sources are ranked"?

A) One page per course (`/courses/{id}/ranking`), visible to all members, generated from `WeightConfig` so it always matches the code (FR-6.4) **(Recommended)**

B) A single site-wide page

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Keeps it inside the course navigation; the content is the same for every course but the links stay in context.

## Question 24
Can a user upvote or flag their own note, and what does the disabled control look like?

A) No; on their own note the Upvote and Matches slides buttons are shown disabled with the text "You can't upvote your own note" (screen-reader visible), and the endpoint returns 403 **(Recommended; US-5.1)**

B) Hide the controls entirely on your own note

C) Other (please describe after [Answer]: tag below)

[Answer]: A. US-5.1 says the button is disabled, not hidden.
