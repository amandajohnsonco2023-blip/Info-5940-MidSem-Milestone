# U5 Chat, Coverage and Evaluation: Business Rules

**Stage**: CONSTRUCTION - Functional Design (unit U5)
**Inputs**: `u5-chat-coverage-and-evaluation-functional-design-plan.md` (answers Q1-Q23), `requirements.md` (FR-6.1, FR-7.7, FR-9, FR-10, NFR-3 to NFR-5), `stories.md` (US-9.1 to US-9.3, US-10.1 to US-10.3), U1-U4 business rules

Numbers that belong to NFR Requirements (chat caps, the 20-second target, analysis time budget) are marked "(NFR)". Rule IDs are `BR-U5-<group>.<n>`.

---

## BR-U5-1 Asking a Question (C14; FR-10.1, US-10.1)

| ID | Rule |
|---|---|
| BR-U5-1.1 | **Who (Q8: A):** any course member (student, TA, professor) can ask. Non-members get 403 (U1 `require_member`). |
| BR-U5-1.2 | Chat runs inside the request with an HTMX loading indicator (AD-15). The question box is disabled while waiting, and the question text stays in it until an answer is saved. |
| BR-U5-1.3 | Each question runs U4's `AgentRunner` with `CHAT_PROFILE` (tools `get_course_outline`, `retrieve_passages`, `get_source_weights`, `get_resolved_conflicts`; BR-U4-3.2). The `ToolContext` covers the whole course (`scope_lecture_ids = None`) and uses U4's acting viewer, so tool results show anonymous notes as "Anonymous classmate" whoever asks (BR-U4-2.2). |
| BR-U5-1.4 | The user message sent to the model is the earlier exchanges (BR-U5-4) followed by the new question. Source text reaches the model only inside `quote_content` blocks returned by tools (U2 BR-U2-14), and U2's `CONTENT_RULE` is added to the system prompt by the runner (BR-U4-3.5). |
| BR-U5-1.5 | **Limits (Q11: A):** the question is trimmed; 1 to 1,000 characters. Empty: "Type a question first." Too long: "Questions can be at most 1,000 characters." Both keep the text in the box and call no model. |
| BR-U5-1.6 | A question with no thread ID starts a new thread (New conversation, US-10.3). A question with a thread ID must belong to the asker's own thread, otherwise 404 (BR-U5-7.2). |

## BR-U5-2 Chat Prompt and Output Rules (C14; FR-10.2, US-10.1, US-10.2)

`CHAT_SYSTEM_PROMPT` replaces U4's placeholder (BR-U4-3.2). It tells the model:

| ID | Rule |
|---|---|
| BR-U5-2.1 | Answer only from what the tools return; never from general knowledge. Use `retrieve_passages` before answering; use `get_course_outline` when the question names a lecture or exam. |
| BR-U5-2.2 | End every sentence that states course content with the passage markers it relies on, such as `[P12]` or `[P12, P15]`. |
| BR-U5-2.3 | **Precedence (FR-6.1, Q5: A):** when retrieved sources disagree, follow instructor material, then course-staff-endorsed notes, then what most sources say, then notes flagged as matching the slides, then upvotes (`get_source_weights` gives the signals). Name the other version in one sentence with its own marker, for example "One note says 0.01 instead [P20]." |
| BR-U5-2.4 | Call `get_resolved_conflicts` once. When a resolved conflict covers the question, give the version course staff chose and say "Course staff resolved this." |
| BR-U5-2.5 | **Partly covered (Q2: A):** when only part of the question is supported, answer that part with markers, then end with one line that starts exactly `Not covered by the course materials:` naming the unsupported part. |
| BR-U5-2.6 | When nothing retrieved supports an answer, reply in one sentence that the course materials don't cover the question, with no markers. |
| BR-U5-2.7 | Write short Markdown: at most about 200 words, paragraphs or a short list, no headings, no tables, plain-text formulas (no LaTeX, matching BR-U4-4 guidance from CP4). |
| BR-U5-2.8 | Chat never stores conflicts: the `chat` profile has no `compare_passages` tool, so asking questions never changes agreement scores or the Disagreements page (Q5: A). |

## BR-U5-3 Grounding and Citations in Answers (C14; FR-10.2, Q1: A, Q3: A)

| ID | Rule |
|---|---|
| BR-U5-3.1 | The model's final text goes through U4's `CitationValidator.validate(text, run.retrieved_sources())`. Only passages retrieved in this run count; any other marker is removed (BR-U4-4). Nothing the model writes is shown before this check. |
| BR-U5-3.2 | The answer is read as one section. Each block (paragraph or list item) keeps its citations. A block with no valid citation is **removed**, except the single block whose text starts with `Not covered by the course materials:` (BR-U5-2.5). |
| BR-U5-3.3 | **Outcome (Q1: A):** if no cited block remains, the answer is `not_covered` and its body is the fixed message "The course notes and website don't cover this question." Otherwise it is `partly_covered` when the "not covered" line is present, else `cited`. |
| BR-U5-3.4 | If the model writes more than one "not covered" line, only the last is kept. If it writes the line but no cited block survives, the outcome is `not_covered` (fixed message, the model's line is dropped). |
| BR-U5-3.5 | **Display (Q3: A):** the same style as guides: numbered markers `[1]`, `[2]` in the text, numbered in order of first use within the answer, and a source list under the answer. Each source shows its `present_source` label for the viewer, U3's trust badges and a link to the note, or to the website page for website sources ("Course website: ..."). |
| BR-U5-3.6 | Labels are built when the thread is viewed, never stored (domain-entities 1.2). A cited source that was deleted shows "(removed note)" with no link. |
| BR-U5-3.7 | The answer body is rendered with U1's `render_markdown` (raw HTML off, autoescaping on) and never marked `|safe` (FR-7.7, FR-10.4). |

## BR-U5-4 Conversation History Sent to the Model (Q4: A)

| ID | Rule |
|---|---|
| BR-U5-4.1 | The model sees the **last 3 exchanges** of the thread before the new question, oldest first. An exchange is the question text and the saved answer body with citation numbers `[n]` removed. |
| BR-U5-4.2 | Tool results, passage text and citation lists from earlier exchanges are never resent. Earlier answers are framed as "Earlier in this conversation" and are not sources: the new answer must still cite passages retrieved in this run (BR-U5-3.1). |
| BR-U5-4.3 | A new thread sends no history. |

## BR-U5-5 Failures and Caps (Q6: A, Q7: A; NFR-4)

| ID | Rule |
|---|---|
| BR-U5-5.1 | A question and its answer are saved together in one transaction after validation; on any failure nothing is saved (no question, no thread). |
| BR-U5-5.2 | **Model errors:** `ModelUnavailableError`, `ModelOutputError` or a timeout show "The assistant couldn't answer right now. Try again." with a Retry button that resends the same question; the question stays in the box. |
| BR-U5-5.3 | **Cap reached (Q7: A):** U4's runner gives one final turn with no tools. Each `AgentProfile` gets its own final-turn instruction (new field `final_turn_instruction`, defaulting to U4's current guide wording). The chat instruction is "Answer now from the evidence above, following the output rules. Do not call any tools." This is a change to U4's `profiles.py` and `runner.py` for the U4 owner's review; the guide's behavior does not change. |
| BR-U5-5.4 | If the run still ends with no text (`AgentStopped`), the user sees the retryable message in BR-U5-5.2, not the "not covered" message, because the materials may cover the question. |
| BR-U5-5.5 | An answer whose validated text is empty is a grounding result, not a failure: it is saved as `not_covered` (BR-U5-3.3). |

## BR-U5-6 Threads (US-10.3; Q9: A, Q10: A)

| ID | Rule |
|---|---|
| BR-U5-6.1 | **Title (Q9: A):** the first question with whitespace collapsed; if longer than 60 characters, cut at the last space at or before character 57 and add "..."; if there is no space, cut at 57 and add "...". The title never changes. |
| BR-U5-6.2 | The thread list shows the viewer's own threads in the course, newest `last_activity_at` first (ties: higher ID first), each with its title and a relative date. |
| BR-U5-6.3 | Opening Chat shows the most recent thread, or an empty conversation when the user has none. "New conversation" shows an empty conversation; the thread is created by its first answer (domain-entities 1.1). |
| BR-U5-6.4 | **No delete or rename (Q10: A).** |

## BR-U5-7 Chat Privacy (FR-10.3, US-10.3)

| ID | Rule |
|---|---|
| BR-U5-7.1 | Threads are visible only to their owner, including from course instructors and TAs (Q8: A). |
| BR-U5-7.2 | Opening or asking in another user's thread, or a thread from another course, returns **404** (not 403), so thread IDs reveal nothing. |
| BR-U5-7.3 | Questions and answers are never logged with their text; logs carry IDs, outcome, model turns, tool calls and time only (U4-SEC logging rule). |

## BR-U5-8 Coverage View (C13; FR-9.1, FR-9.3, US-9.1; Q12: A, Q13: A)

| ID | Rule |
|---|---|
| BR-U5-8.1 | **Access (Q13: A):** `GET /courses/{id}/coverage`, course instructors only (professor or TA, U1 `require_course_instructor`); students get 403. The course navigation shows a "Coverage" link only to course instructors. |
| BR-U5-8.2 | One row per lecture in outline order: number, date, title. |
| BR-U5-8.3 | **Tagged notes:** student notes tagged to the lecture, the same count U4's `find_coverage_gaps` uses (U2 `list_lecture_counts`, BR-U4-7.2). **Endorsed:** how many of those notes are endorsed. **Instructor material:** "Yes" when at least one instructor-material source is tagged to the lecture. |
| BR-U5-8.4 | **Conflicts:** open and resolved counts of conflicts stored with that lecture (U3 `Conflict.lecture_id`). Each non-zero count links to U3's Disagreements page filtered to that lecture and status (`/courses/{id}/conflicts?lecture={lecture_id}&status=open|resolved`), where the Resolve form is (US-8.2). |
| BR-U5-8.5 | **Status:** "Missing" (0 tagged notes) or "Thin" (fewer than `THIN_THRESHOLD`, default 2) from U4's `find_coverage_gaps`; "Covered" otherwise. |
| BR-U5-8.6 | **No schedule (FR-9.3):** no rows; the page shows U4's no-schedule message ("Coverage reporting is unavailable for this course because its website has no lecture schedule.") and no Analyze button (BR-U5-11.2). Endorsement candidates are still shown. |
| BR-U5-8.7 | **Below the table (Q12: A):** "Untagged notes: n. Untagged notes are searchable but don't count toward coverage." (shown only when n > 0), and "Disagreements not tied to a lecture: n open, m resolved" linking to the Disagreements page's "No lecture" filter (`?lecture=none`) (shown only when non-zero). |

## BR-U5-9 Endorsement Candidates (FR-9.4, US-9.3; Q14: A, Q15: A)

| ID | Rule |
|---|---|
| BR-U5-9.1 | **Eligible:** sources of kind `student_note` in the course, `indexing_status = indexed`, with no endorsement. Website sources and instructor material are never listed. |
| BR-U5-9.2 | **Order:** weight descending (U3's stored `Source.weight`), then newest `created_at`, then higher ID. **Limit:** 10. |
| BR-U5-9.3 | Each candidate shows its title (link to the note page), its `present_source` label (course instructors see real names, U2 BR-U2-10.3), its trust badges and an **Endorse** button. |
| BR-U5-9.4 | **Endorse (Q15: A):** posts to a U5 route that calls U3's `TrustService.set_endorsement(ctx, source_id, True)` (same permission and weight-recompute rules) and returns the refreshed candidate list with HTMX, so the endorsed note drops out and the next candidate appears. |
| BR-U5-9.5 | With no eligible notes: "No unendorsed notes to review." |

## BR-U5-10 Analyze Course: Scope and Runs (FR-9.2, US-9.2; Q16: A, Q17: A)

| ID | Rule |
|---|---|
| BR-U5-10.1 | `POST /courses/{id}/coverage/analyze`, course instructors only. It creates a U1 `course_analysis` job, which is exclusive per course (U1 BR-8.4): if one is already running, the page shows that job's progress with "Analysis is already running." |
| BR-U5-10.2 | **Per lecture (Q16: A):** one `ANALYZE_COURSE_PROFILE` run per lecture, one after another in outline order. Each run's `ToolContext` has `scope_lecture_ids = (lecture_id,)` and the user message "Find factual disagreements between sources about Lecture {n}: {title}." |
| BR-U5-10.3 | **Sources in scope (Q17: A):** the same scope guides use: sources tagged to the lecture, plus untagged notes and website sources (U3 BR-U3-4.3). Only indexed sources count. |
| BR-U5-10.4 | **Skip:** a lecture with fewer than two indexed sources in scope is skipped without a model call, with status `skipped` and the progress line "Skipped Lecture {n}: fewer than two sources". |
| BR-U5-10.5 | Conflicts and agreement records are stored by U3's `ConflictService.compare` through the `compare_passages` tool (U3 BR-U3-5, FR-8.6). Analysis itself stores nothing else. U3's conflict key (course, lecture, topic) keeps re-analysis from creating duplicates; resolved conflicts stay resolved. |
| BR-U5-10.6 | A run that reaches its cap ends with status `analyzed_at_limit`; conflicts found so far are kept (`final_turn_on_cap = false`, BR-U4-3.3). |
| BR-U5-10.7 | **Analysis prompt** (replaces U4's placeholder): list the lecture's sources with `list_sources_for_lecture`; use `retrieve_passages` for the lecture's main topics (at most 5 topics); call `compare_passages` with the lecture ID whenever two or more sources cover the same topic; report only factual differences (definitions, formulas, numbers, claims), not wording (FR-8.1); finish with one short sentence. No text is shown to users. |

## BR-U5-11 Analyze Course: Progress and Display

| ID | Rule |
|---|---|
| BR-U5-11.1 | Progress uses U1's job events and polling partial (FR-7.5): "Analyzing Lecture {k} of {N}: {title}", "Skipped Lecture {n}: fewer than two sources", "Lecture {n}: reached the step limit; kept the disagreements found so far" (added after the first evaluation run, 2026-12-10), tool progress lines from U4, and at the end "Analysis finished: {a} lectures analyzed, {s} skipped, {c} new disagreements." |
| BR-U5-11.2 | The "Analyze course" button is shown only when the course has a schedule (Q19: A). |
| BR-U5-11.3 | When the job finishes, the coverage table's conflict counts are refreshed (the page reloads the rows). |
| BR-U5-11.4 | The panel under the table shows the last analysis: when it ran, the summary line, and for a failed job the lectures not analyzed and a Retry button (BR-U5-12). |

## BR-U5-12 Analyze Course: Failure and Retry (US-9.2 second scenario; Q18: A)

| ID | Rule |
|---|---|
| BR-U5-12.1 | A model error (`ModelUnavailableError`, `ModelOutputError`, timeout) stops the job at the current lecture. Lectures already analyzed keep their conflicts. |
| BR-U5-12.2 | The job ends **failed** with the message "Analysis stopped at Lecture {n} because the AI service failed. {a} lectures were analyzed; {r} were not." |
| BR-U5-12.3 | The lectures not analyzed (the failed one and every later one) are saved as `retry:<ids>` in `Job.result_ref` (domain-entities 3.4; needs an optional `result_ref` on U1's `JobService.fail`, for the U1 owner's review). |
| BR-U5-12.4 | **Retry** starts a new `course_analysis` job over only those lectures, in outline order. Lectures that no longer exist are dropped. The progress denominator is the retried count. |
| BR-U5-12.5 | Any other unexpected error fails the job with "Analysis failed; try again." and a full-run retry. |

## BR-U5-13 Permissions Summary

| Action | Who | Otherwise |
|---|---|---|
| View Chat, ask, start a new conversation | Course members | 403 (non-member), redirect to login (signed out) |
| Open a thread | Its owner | 404 |
| View Coverage, Endorse a candidate, Analyze, Retry | Course instructors (professor, TA) | 403 |

## BR-U5-14 Evaluation Harness: Planted Set (C16; NFR-5; Q20: B, revised; CQ1-CQ3: A)

| ID | Rule |
|---|---|
| BR-U5-14.1 | The planted set lives in `tests/fixtures/planted_set/`: one demo course of 8 to 12 lectures, about 30 student notes and one instructor-material file, all **generated by the model** and committed as Markdown files (Q20: B). |
| BR-U5-14.2 | `manifest.toml` lists the course (title, code, term, lectures with number, title and date, exams), every source and the planted items. Each source entry gives: file name, kind, uploader alias, anonymous flag, lecture numbers (some notes left untagged on purpose), a **writer persona** (for example "terse bullet points, heavy abbreviations", "full paragraphs with worked examples", "copies slide headings, adds own questions"), the topics to cover, and the **required facts** it must state, each with a short `must_contain` text (CQ2: A). Planted items: lectures with no notes, lectures with exactly one note, **five** factual conflicts (each naming its two source files, lecture and the two values; Vision's metric is at least 4 of 5 flagged), one note that contradicts the instructor material, and the chat probes (at least two not covered). |
| BR-U5-14.3 | **Generation, once (CQ1: A):** `uv run python scripts/generate_planted_set.py` calls the live model with the user's own key, one request per source, using the persona, topics and required facts from the manifest; the prompt asks for realistic student notes in that persona's style and never mentions that facts are planted. It writes each file under `notes/`, skips files that already exist unless named with `--regenerate <file>`, and prints what it wrote. |
| BR-U5-14.4 | **Fact check (CQ2: A):** after writing a file, the script checks that every `must_contain` text of that source appears in it (case-insensitive, whitespace-collapsed). A missing fact stops with "{file}: missing planted fact '{text}'"; the team regenerates or edits that file. |
| BR-U5-14.5 | **Review and commit:** the team reads the generated notes, edits any that are unrealistic or wrong in an unplanned way, reruns the fact check (`--check`), and commits the files. The evaluation **only reads committed files and never generates notes**, so every run uses the same set (CQ1: A). |
| BR-U5-14.6 | The manifest is validated on load by both scripts (every lecture number is in the outline, every planted conflict names two different sources with different values, every source has a persona; for the evaluation, every file exists and passes the fact check); an invalid manifest stops with a message naming the problem. |
| BR-U5-14.7 | **Requirements impact (CQ3: A):** NFR-5 says "real notes" and Vision.md describes an evaluation set from team members' own notes. Both are updated in U5's carry-back after Code Generation, recorded as a new decision in `requirements.md` section 5. |

## BR-U5-15 Evaluation Harness: Run, Matching and Report (Q21: A, Q22: A)

| ID | Rule |
|---|---|
| BR-U5-15.1 | **Run (Q22: A):** `uv run python scripts/evaluate.py` creates a fresh scratch SQLite database in a temporary folder (never `data/margins.db`), loads the manifest (outline via `CourseStructureService.replace_structure`, uploads via U2's services, indexing with the live model), then runs Analyze course, one exam guide covering the planted lectures, and every chat probe, with the live `GeminiClient` and the key from the user's own `.env`. No key: stops with "Set GEMINI_API_KEY in .env to run the evaluation." |
| BR-U5-15.2 | **Gaps found:** the guide's stored coverage report lists exactly the planted missing lectures as missing and the planted thin lectures as thin. Report precision and recall over the planted gap lectures. |
| BR-U5-15.3 | **Conflict found:** a stored conflict on the planted lecture has passages from both planted sources among its versions, and they are in different versions. |
| BR-U5-15.4 | **Professor contradiction found:** a stored conflict on that lecture has the instructor file's version labeled "Authoritative (instructor material)", and the guide places that conflict. |
| BR-U5-15.5 | **Citation validity:** the share of guide sections and chat answers (excluding `not_covered`) with at least one valid citation that resolves to a stored source (Vision success metric). A guide section with no text of its own (only a heading over cited subsections) carries no claim and is not counted; the report gives the number of such sections and the guide's own notes on sections it left out (clarified after the second evaluation run, 2026-12-10, Q: A). |
| BR-U5-15.6 | **Chat probes:** a `covered` probe passes when its outcome is `cited` or `partly_covered`; a `not_covered` probe passes when its outcome is `not_covered`. A probe whose answer is unavailable (the AI call failed) is asked once more after 30 seconds, and the report marks it "asked twice" (change after the first evaluation run, 2026-12-10, Q: A). |
| BR-U5-15.7 | **Report:** a Markdown file `reports/evaluation-<YYYY-MM-DD-HHMM>.md` (outside `aidlc-docs/`) with the model ID, date, a found/missed line per planted item, the gap, citation and chat figures, the time of each step, and (added after the first evaluation run, 2026-12-10, Q: A) every stored disagreement with the planted files in each version, the Analyze course log, and the guide sections without a valid citation; the same summary is printed. The script always exits 0 (informational); it exits non-zero only when it could not run (no key, invalid manifest). |
| BR-U5-15.8 | The evaluation is not part of the regular pytest suite or CI (NFR-5). |

## BR-U5-16 CP5 Integration Test (Q23: A)

| ID | Rule |
|---|---|
| BR-U5-16.1 | One integration test, with `FakeModelClient` and U1's shared fixtures, runs through the real app: sign up, join with a student code, upload a `.md` note, index it, ask a question and get a `cited` answer whose citation links to the note page. |
| BR-U5-16.2 | The same test asks a question the fake retrieval can't support and gets the `not_covered` message; a second student gets 404 on the first student's thread; a course instructor opens Coverage (200) and a student gets 403. |

## User-Facing Messages

| Key | Text |
|---|---|
| `NOT_COVERED` | The course notes and website don't cover this question. |
| `NOT_COVERED_PREFIX` | Not covered by the course materials: |
| `CHAT_RETRY` | The assistant couldn't answer right now. Try again. |
| `QUESTION_EMPTY` | Type a question first. |
| `QUESTION_TOO_LONG` | Questions can be at most 1,000 characters. |
| `NO_CANDIDATES` | No unendorsed notes to review. |
| `UNTAGGED_LINE` | Untagged notes: {n}. Untagged notes are searchable but don't count toward coverage. |
| `ANALYSIS_RUNNING` | Analysis is already running. |
| `ANALYSIS_DONE` | Analysis finished: {a} lectures analyzed, {s} skipped, {c} new disagreements. |
| `ANALYSIS_STOPPED` | Analysis stopped at Lecture {n} because the AI service failed. {a} lectures were analyzed; {r} were not. |
| `ANALYSIS_FAILED` | Analysis failed; try again. |
| `EVAL_NO_KEY` | Set GEMINI_API_KEY in .env to run the evaluation. |
| `GEN_MISSING_FACT` | {file}: missing planted fact '{text}' |

---

## Testable Properties (PBT-01)

| ID | Component | Property | Category |
|---|---|---|---|
| P-U5-1 | Chat outcome (BR-U5-3.2 to 3.4) | For any validated block list: the outcome is `not_covered` exactly when no block has a citation; every kept block has a citation except at most one "not covered" line; `partly_covered` exactly when that line is kept | Invariant |
| P-U5-2 | Citation numbering (BR-U5-3.5) | Numbers are 1..k with no gaps, in order of first use; `cited_source_ids` has length k and no duplicates; every number in the body maps to an entry | Invariant |
| P-U5-3 | History trimming (BR-U5-4.1) | For any thread of n exchanges, the history has min(n, 3) items, is the last ones in order, and contains no `[n]` citation numbers | Invariant |
| P-U5-4 | Thread title (BR-U5-6.1) | For any question: the title is at most 60 characters, non-empty, is a prefix of the collapsed question (ignoring the trailing "..."), and equals the question when it fits | Invariant / idempotence (title of a title is unchanged) |
| P-U5-5 | Question limits (BR-U5-1.5) | Accepted exactly when 1 <= len(trimmed) <= 1,000 | Invariant |
| P-U5-6 | Coverage rows (BR-U5-8.3 to 8.5) | For generated lectures, tags, endorsements and conflicts: one row per lecture in order; `endorsed_notes <= tagged_notes`; status agrees with `find_coverage_gaps` for the same counts; summed open + resolved counts plus the unassigned counts equal the course's conflict total | Invariant / oracle (find_coverage_gaps) |
| P-U5-7 | Endorsement candidates (BR-U5-9.1, 9.2) | Result has at most 10 items, all eligible, sorted by (weight desc, created_at desc, id desc), and no eligible source outside the result ranks above the last item | Invariant / oracle (sort the eligible set) |
| P-U5-8 | Retry list (BR-U5-12.3, 12.4) | Encoding then decoding `retry:<ids>` returns the same IDs in order; for up to 25 lectures the text is at most 200 characters; analyzed and not-analyzed lectures partition the job's lecture list | Round-trip / invariant |
| P-U5-9 | Analysis skip rule (BR-U5-10.4) | A lecture is skipped exactly when fewer than two indexed sources are in its scope | Invariant |
| P-U5-10 | Evaluation matching (BR-U5-15.2 to 15.6) | For generated stored results and manifests: a planted conflict is found exactly when both sources appear in different versions of a conflict on its lecture; gap precision and recall are 1 when the stored report equals the planted gaps | Oracle |
| P-U5-11 | Manifest validation (BR-U5-14.6) | Any manifest with an unknown lecture number, a source with no persona, or a conflict naming the same source twice or the same value twice is rejected; a valid generated manifest is accepted | Invariant |
| P-U5-12 | Planted-fact check (BR-U5-14.4) | For any note text and `must_contain` list: the check passes exactly when every text appears after case-folding and whitespace collapsing; inserting a required text anywhere makes that fact pass; changing letter case or spacing never changes the result | Invariant / metamorphic |

**Components with no properties:** the note-generation prompt (model output; checked by P-U5-12's fact check and the team's review), the chat and analysis prompts (model behavior; checked by the CP5 integration test with the fake model and by the evaluation harness), route wiring and templates (covered by web tests), the live evaluation run itself (manual, outside CI).
