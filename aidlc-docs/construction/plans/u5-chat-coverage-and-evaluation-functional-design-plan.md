# U5 Chat, Coverage and Evaluation: Functional Design Plan

**Stage**: CONSTRUCTION - Functional Design (unit U5)
**Unit**: U5 Chat, Coverage and Evaluation (C14 Cited Chat, C13 Coverage and Course Analysis except `gaps.py`, C16 Evaluation Harness)
**Owner (driver)**: Anushka Vijay (assigned 2026-12-09). U5 is unit 5 of 5 in the sequential build order (U1 → U2 → U3 → U4 → U5) and the last unit before Build and Test.
**Stories**: US-10.1, US-10.2, US-9.1 (Must); US-10.3, US-9.2 (Should); US-9.3 (Could). Contribution: the coverage-view entry point to conflict resolution (US-8.2, built in U3).
**Checkpoint**: CP5 Key journey (see `unit-of-work-dependency.md` section 3): sign up, join, upload, embed, ask a question and get a cited answer or a plain "not covered" answer; coverage view, endorsement candidates and course analysis work; the evaluation harness runs on the planted set.
**Owned tables**: `ChatThread`, `ChatMessage`
**Inputs**: `unit-of-work.md` (U5 section), `unit-of-work-story-map.md`, `components.md` and `component-methods.md` (C13, C14, C16), `services.md` (Flows A and D), `requirements.md` (FR-6.1, FR-7.7, FR-9, FR-10, NFR-3, NFR-4, NFR-5 evaluation script), `stories.md` (E9, E10), U1 code (`JobKind.course_analysis`, exclusive per course under BR-8.4; `JobService.add_event`; auth dependencies; `render_markdown`), U2 code (`present_source`, `quote_content`, `FakeModelClient`), U3 code and `code-summary.md` section 5 (`RetrievalService.search` returning raw `similarity` for the "not covered" decision under BR-U3-4.8; `ConflictService.compare`; Disagreements page with its Resolve form at `/courses/{id}/conflicts?lecture=`; endorse route; `WeightService`; `trust_summaries`), U4 code and `code-summary.md` section 6 (`AgentRunner.run`, `CHAT_PROFILE` and `ANALYZE_COURSE_PROFILE` with provisional caps U4-PERF-5, placeholder `CHAT_SYSTEM_PROMPT` and `ANALYZE_SYSTEM_PROMPT` for U5 to write, `CitationValidator.validate`, `compute_coverage` and `CoverageReport`, `guides/partials/coverage.html`, `THIN_THRESHOLD` shared with U5)
**Base branch**: `unit/u5-chat-coverage-and-evaluation` started from `unit/u4-agent-core-and-study-guides` at `c4324e0` (U4 Code Generation approved; the U4 pull request is not opened yet). Same approach U3 took from U2 and U4 from U3; U5's branch is rebased onto `main` after CP4 is merged (driver decision 2026-12-09, see `audit.md`).
**Extensions**: Property-Based Testing enabled (full, PBT-01 to PBT-10). Security Baseline and Resiliency Baseline disabled.
**NFR stages**: run for U5 (`execution-plan.md`, Unit Sequence). Numbers such as caps, time budgets, the similarity floor value and page-time targets are settled there; this stage settles what chat, coverage, analysis and evaluation do.

---

## Part A: Plan Steps

- [x] Step 1: Analyze unit context (unit definition, story map, component methods, requirements, U1-U4 interfaces and U3's and U4's open items for U5)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed)
  - Answered 2026-12-09 by the driver, one question at a time in chat: A for all 23, with the driver's reasons recorded for Q1-Q5, Q7, Q11, Q12, Q14, Q17, Q18 and Q21. No vague or contradictory answers, so no clarification file at first.
  - Change request 2026-12-09 after Step 6: Q20 changed from A to B (model-generated notes with intentionally different tones and content). Three follow-ups in `u5-chat-coverage-and-evaluation-functional-design-clarification-questions.md`, answered 2026-12-09: all A (generate once with a script, review and commit; personas and required facts in the manifest with a check after generation; requirements and Vision updated at U5's carry-back). Artifacts regenerated for BR-U5-14.
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u5-chat-coverage-and-evaluation/functional-design/`
  - [x] `domain-entities.md`: `ChatThread`, `ChatMessage`; enums (message role, analysis lecture status); value objects (`ChatAnswer`, `CoverageRow`, `CoverageView`, `EndorsementCandidate`, `AnalysisSummary`, planted-set manifest and `EvaluationReport`)
  - [x] `business-rules.md`: chat prompt and output rules, "not covered" and partly-covered answers, citations and labels in chat, conversation history sent to the model, thread privacy and titles, chat failures and caps; coverage row definitions, no-schedule state, endorsement candidates, conflict links; analysis scope, per-lecture runs, partial failure and retry, the analysis prompt; evaluation set, matching rules and report; permissions; user-facing messages
  - [x] `business-logic-model.md`: flows for asking a question (including history, the agent run, citation validation and saving), opening and starting threads, building the coverage view, running and retrying course analysis, and running the evaluation
  - [x] `frontend-components.md`: Chat page (thread list, conversation, question box, loading and retry states, citations), Coverage page (per-lecture table, no-schedule state, endorsement candidates, Analyze course button and progress panel)
  - [x] "Testable Properties" section (PBT-01; in `business-rules.md`) covering coverage-row aggregation, endorsement-candidate selection, chat-history trimming, thread-title derivation, the "not covered" decision and evaluation matching, with a category per property, and components with no properties marked with a reason
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval - approved 2026-12-09 by Anushka Vijay
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Answer each question by putting a letter after its `[Answer]:` tag, followed by a short reason (for example "A, keeps answers grounded"). If no option fits, choose the last option (Other) and describe your answer. Options marked **(Recommended)** are the AI's suggestion, not a default.

**Already decided upstream, so not asked here:**
- The `chat` profile's tools are `get_course_outline`, `retrieve_passages`, `get_source_weights` and `get_resolved_conflicts`; the `analyze_course` profile's tools are `list_sources_for_lecture`, `retrieve_passages` and `compare_passages` (U4 BR-U4-3.2, BR-U4-3.3). Caps are provisional (U4-PERF-5) and are settled in U5's NFR Requirements.
- Chat runs inside the request with an HTMX loading indicator, not as a job (AD-15; NFR-3 about 20 seconds).
- Chat history is per user per course and visible only to that user; users can start a new conversation (FR-10.3).
- Every citation label comes from U2's `present_source` for the viewer ("Anonymous classmate", "Course website: ...", instructor material label) (U2 BR-U2-10).
- Answers are checked by U4's `CitationValidator`; only passages retrieved in this run can be cited (BR-U4-4, BR-U4-5.5).
- Markdown is rendered with `render_markdown` (raw HTML off, autoescaping on) and never marked `|safe` (FR-7.7, FR-10.4).
- Source text reaches the model only through `quote_content` blocks (U2 BR-U2-14, NFR-2).
- `course_analysis` jobs are exclusive per course: at most one runs at a time (U1 BR-8.4).
- "Missing" and "thin" use U4's `find_coverage_gaps` with the shared `THIN_THRESHOLD` (default 2); only tagged student notes count (BR-U4-7, FR-4.4).
- Conflicts are resolved on U3's Disagreements page with its Resolve form; endorsements use U3's endorse route (U3 frontend components).
- Analysis compares passages with U3's `ConflictService.compare`, which stores conflicts and agreement records and updates weights (U3 BR-U3-5, FR-8.6).

### Cited Chat (C14)

## Question 1
How should the chat decide that the course materials don't cover a question (US-10.2)?

A) The agent always runs; if the answer has no valid citation after `CitationValidator`, the reply is replaced by a fixed "The course notes and website don't cover this question." message **(Recommended: one rule, grounded by code, and the model never gets to show an uncited answer)**

B) As A, plus a similarity floor: if no retrieved passage reaches a minimum similarity (value set in NFR Requirements), the chat skips the final answer and shows the "not covered" message

C) The model decides when to say "not covered", and its text is shown as written

D) Other (please describe after [Answer]: tag below)

[Answer]: A - This makes it more automated, better than requiring human intervention for every scenario

## Question 2
How should a partly covered question be answered (US-10.2, second scenario)?

A) The prompt asks for the supported part with citations and, when part of the question is not covered, one closing line starting "Not covered by the course materials:" naming that part. That line is the only text allowed without a citation; any other uncited sentence is removed by the validator **(Recommended: matches the story, and the only uncited text is an admission of a gap)**

B) Uncited sentences are kept but marked "No source", as in guides

C) Any uncited sentence makes the whole answer "not covered"

D) Other (please describe after [Answer]: tag below)

[Answer]: A - I think this is a best effort approach, so that we do provide the best possible answer we can.

## Question 3
How should citations look in a chat answer?

A) The same as guides: small numbered markers in the text, with a source list under the answer; each source shows its label and trust badges and links to the note or website page **(Recommended: one citation style across the product; reuses U4's rendering)**

B) Only a source list under the answer, no markers in the text

C) Other (please describe after [Answer]: tag below)

[Answer]: A - I think this is better as it uses a consistent citation style throughout, which is better for users

## Question 4
How much of the earlier conversation should the model see when answering a follow-up question?

A) The last 3 exchanges in the thread (question plus final answer text, without tool results or citations) **(Recommended: follow-ups like "what about the second one?" work, and requests stay small for the free tier)**

B) Only the current question; each question is answered on its own

C) The whole thread

D) Other (please describe after [Answer]: tag below)

[Answer]: A - We opt for this to keep requests smaller while still getting the context behind the most recent aspect of the conversation, so recent past messages can still be referred back to.

## Question 5
When sources disagree on a chat answer (US-10.1, second scenario), how should the chat handle it? (The `chat` profile has no `compare_passages` tool.)

A) The prompt applies the precedence order (FR-6.1) and, when retrieved sources disagree, names the other version with its own citation in the answer. Resolved conflicts from `get_resolved_conflicts` take priority. Chat does not create stored conflicts **(Recommended: matches the story without letting every chat question write conflict records)**

B) Add `compare_passages` to the `chat` profile, so disagreements found in chat are stored and shown on the Disagreements page (changes U4's profile)

C) Other (please describe after [Answer]: tag below)

[Answer]: A - We don't want to rewrite trust scores and fill out the disagreements page

## Question 6
What happens when the Gemini API errors or times out during a chat question (US-10.1, fourth scenario)?

A) Nothing is saved; the page shows "The assistant couldn't answer right now. Try again." with a Retry button, and the question stays in the input box **(Recommended: matches the story; no half-finished messages in the thread)**

B) The question is saved in the thread with a "failed" mark and a Retry button next to it

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
What should happen when the chat agent reaches its step or tool-call cap? (U4's runner then gives one last turn with no tools, but its instruction says "Write the guide now".)

A) Give each profile its own final-turn instruction; the chat one says "Answer now from the evidence above, following the output rules". This is a small change to U4's `AgentProfile` and runner, for the U4 owner's review **(Recommended: the chat can still answer instead of failing, and the wording fits)**

B) On the cap, show the "not covered" message without a final turn

C) Other (please describe after [Answer]: tag below)

[Answer]: A - without this, a question that needed one more search would show 'not covered' even when the notes do cover it, which misleads students.

## Question 8
Who can use the chat in a course?

A) Every course member: students, TAs and professors. Each person's threads are private to them, including from course instructors **(Recommended: FR-10.1 says course members; instructors can check what the chat says about their course)**

B) Students only

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
How should threads be named and listed?

A) A thread's title is its first question, cut to 60 characters at a word boundary; threads are listed newest activity first **(Recommended: no extra model call, and easy to recognize)**

B) The model writes a short title after the first answer

C) Threads are labeled by date and time only

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
Can users delete or rename threads?

A) No; threads are kept, and New conversation starts a fresh one (no story asks for deletion) **(Recommended: keeps U5 to its stories)**

B) Users can delete their own threads (new scope; added as a Could story at carry-back)

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 11
What are the limits on a question?

A) 1 to 1,000 characters after trimming; an empty or longer question is refused with a message, and the question stays in the box **(Recommended: enough for a detailed question, keeps requests small)**

B) 1 to 2,000 characters

C) Other (please describe after [Answer]: tag below)

[Answer]: A - best with the tier of Gemini we're using.

### Coverage View (C13)

## Question 12
What does each per-lecture row count (US-9.1)?

A) Tagged notes = student notes tagged to the lecture (the same count as "missing"/"thin"); Endorsed = how many of those are endorsed; Instructor material = yes when any instructor material is tagged to the lecture; Open and Resolved conflicts = conflicts stored with that lecture. Below the table, one line shows the number of untagged notes, with a reminder that they don't count toward coverage **(Recommended: one definition everywhere, and instructors can see notes that need tags)**

B) As A, without the untagged-notes line

C) Other (please describe after [Answer]: tag below)

[Answer]: A - helps instructors track untagged notes as well.

## Question 13
Where does the coverage view live, and how do instructors reach conflicts from it?

A) A "Coverage" link on the course page, shown only to course instructors (students get 403 on the URL). Each lecture's conflict count links to U3's Disagreements page filtered to that lecture, where the Resolve form already is **(Recommended: reuses U3's page instead of building a second resolve UI)**

B) As A, but conflicts expand inline in the coverage table with their own Resolve form

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 14
Which notes can appear as endorsement candidates (US-9.3, FR-9.4)?

A) Student notes only that are not endorsed and have finished indexing, ordered by weight (highest first, ties newest first), up to 10. Website sources and instructor material are never listed **(Recommended: those are the only sources an instructor would endorse)**

B) As A, but include website sources

C) Other (please describe after [Answer]: tag below)

[Answer]: A - we only want instructors to endorse notes that can be searched

## Question 15
What do the candidate actions do?

A) Open goes to the note page; Endorse uses U3's endorse route, and the list refreshes with HTMX so the endorsed note drops out and the next candidate appears **(Recommended: one click per note, no new endorse logic)**

B) Open only; instructors endorse from the note page

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Course Analysis (C13)

## Question 16
How should "Analyze course" run (US-9.2, FR-9.2)?

A) One `analyze_course` agent run per lecture, one lecture after another, with progress "Analyzing Lecture 3 of 12: Trees". Lectures with fewer than two sources in scope are skipped with "Skipped: fewer than two sources" **(Recommended: matches FR-9.2's per-lecture wording, gives clear progress, and keeps each run small)**

B) One agent run for the whole course

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 17
Which sources does analysis consider for a lecture?

A) The same scope as guides: sources tagged to that lecture, plus untagged notes and website sources (U3 BR-U3-4.3) **(Recommended: analysis finds the same disagreements a guide would)**

B) Only sources tagged to that lecture

C) Other (please describe after [Answer]: tag below)

[Answer]: A - This aligns with US-9.2

## Question 18
What happens when the Gemini API fails partway through analysis (US-9.2, second scenario)?

A) Lectures already analyzed keep their results. The job ends as failed with a summary listing the lectures not analyzed, and "Retry" starts a new analysis of only those lectures **(Recommended: matches the story and doesn't spend free-tier requests twice)**

B) Retry re-analyzes every lecture

C) Other (please describe after [Answer]: tag below)

[Answer]: A - only retrying on failures saves our LLM resources.

## Question 19
What does "Analyze course" do for a course with no schedule?

A) The button is not shown; the coverage page shows the no-schedule limitation (FR-9.3). Students still get conflicts flagged when they generate guides **(Recommended: analysis is defined per lecture)**

B) Run one whole-course analysis by topic

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Evaluation Harness (C16)

## Question 20
What should the planted test set be (NFR-5 evaluation script)?

A) One demo course built from real notes the team writes (about 30 notes over 8 to 12 lectures), plus one instructor-material file, with a manifest file listing each planted item: lectures with no notes, lectures with one note, three or more factual conflicts, and one note contradicting the instructor material **(Recommended: matches Vision's open question on evaluation size and tests every guide feature)**

B) Notes generated by the model from a lecture list, with planted errors added by a script

C) Reuse the `seed-demo` course and add notes to it

D) Other (please describe after [Answer]: tag below)

[Answer]: B (revised 2026-12-09 after the artifacts were generated; first answer A) - model-generated notes that we intentionally make have different tones and content to highlight conflicts. Details settled in u5-chat-coverage-and-evaluation-functional-design-clarification-questions.md (CQ1-CQ3: all A).

## Question 21
How should the evaluation decide that a planted item was found, and what does it report?

A) Gaps: the stored coverage report lists exactly the planted missing and thin lectures. Conflicts: a stored conflict on the planted lecture includes passages from both planted sources. Professor contradiction: the guide marks the instructor version "Authoritative". It also reports citation validity (share of guide sections and chat answers with valid citations) and the run time, prints found/missed per item, and always exits 0 (informational) **(Recommended: checks stored results with code, not by reading text, and matches Vision's success metrics)**

B) As A, but exit with an error when any planted item is missed

C) Other (please describe after [Answer]: tag below)

[Answer]: A - this is more reproducible as no one has to read guide text and judge that.

## Question 22
How should the evaluation run?

A) `uv run python scripts/evaluate.py` creates a fresh scratch database, loads the planted set, runs Analyze course, one exam guide and a fixed list of chat questions (including two that are not covered) with the live model from the user's own `.env` key, writes the report to `reports/evaluation-<date>.md` and never touches `data/margins.db` **(Recommended: repeatable, and the report sits outside `aidlc-docs/` as the course asks)**

B) As A, but run against the user's normal database

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Integration Test (CP5)

## Question 23
What should the CP5 key-journey integration test cover?

A) With `FakeModelClient`: sign up, join with a student code, upload a `.md` note, index it, ask a question and get a cited answer whose citation opens the note; ask an uncovered question and get the "not covered" message; a second student cannot see the first student's thread; an instructor opens Coverage and a student gets 403 **(Recommended: covers the key journey end to end plus U5's privacy and permission rules)**

B) Only the key journey up to the cited answer

C) Other (please describe after [Answer]: tag below)

[Answer]: A
