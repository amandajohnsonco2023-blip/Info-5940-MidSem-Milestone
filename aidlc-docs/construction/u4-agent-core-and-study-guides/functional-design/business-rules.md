# U4 Agent Core and Study Guides: Business Rules

**Stage**: CONSTRUCTION - Functional Design (U4)
**Inputs**: plan answers Q1-Q24 (Q18 decided by U2) and clarifications 1-4, `requirements.md` (FR-4.4, FR-4.6, FR-5.4, FR-7, FR-8.3, FR-8.5, NFR-2, NFR-4, NFR-5, NFR-7), `stories.md` (US-7.1 to US-7.5, US-8.1, US-8.2, US-4.5, US-6.2), U1 `business-rules.md` (BR-6.14 to BR-6.18, BR-8), U2 `business-rules.md` (BR-U2-10, BR-U2-14) and `code-summary.md` section 7, U3 `business-rules.md` (BR-U3-4, BR-U3-6, BR-U3-8) and `code-summary.md` section 5
**Related**: [`domain-entities.md`](domain-entities.md), [`business-logic-model.md`](business-logic-model.md), [`frontend-components.md`](frontend-components.md)

Numbers marked **(NFR)** are placeholders that NFR Requirements settles; the rules here say what happens, not how large the limits are.

---

## 1. Agent Loop (C10; FR-7.2, NFR-4)

| ID | Rule |
|---|---|
| BR-U4-1.1 | `AgentRunner.run(profile, ctx, user_message, on_progress)` sends the conversation, the profile's system prompt and the declarations of the profile's allowed tools to U2's `ModelClient.generate`. One call is one **step**. |
| BR-U4-1.2 | A model turn with tool calls: each call is run in order through the registry (BR-U4-2.1), its result is added as a tool message, and the loop continues. Any text in the same turn is ignored. The model turn is kept in the conversation with each `ToolCall.signature` unchanged (U2 CD17). |
| BR-U4-1.3 | A model turn with text and no tool calls ends the run with `stop_reason = final_answer`. A turn with neither (empty) counts as a step and the loop continues. |
| BR-U4-1.4 | **Caps (NFR):** the run stops asking for tools once it has used `max_steps` steps or `max_tool_calls` tool calls. A turn that would go past `max_tool_calls` runs only the calls that fit; the rest get the tool error "Tool budget used up; write your answer now". |
| BR-U4-1.5 | **Final turn on cap (Q1: A):** when a cap is reached and the profile has `final_turn_on_cap`, the runner makes one more call with **no tools**, adding the instruction "You have used all your steps. Write your answer now from the evidence above, following the output rules." Text ends the run with `stop_reason = final_after_cap`; no text raises `AgentStopped`. Profiles without it raise `AgentStopped` at the cap. |
| BR-U4-1.6 | A successful run returns `AgentOutput(text, stop_reason, run)`. The runner never returns partial text as if it were complete: `AgentStopped`, `ModelUnavailableError` and `ModelOutputError` propagate to the caller, which fails the job (BR-U4-8.8). |
| BR-U4-1.7 | Nothing the model writes is shown to users until it has passed the citation validator (section 4). Progress messages are written by code (section 11). |

---

## 2. Tools and the Tool Registry (C10)

| ID | Rule |
|---|---|
| BR-U4-2.1 | `ToolRegistry.call(name, raw_args, ctx)`: an unknown name, or a tool not in the profile's allowed set, gives the tool error "Unknown tool". Arguments are validated with the tool's Pydantic model (extra fields refused). Invalid arguments give a tool error listing the bad field names and the reason, without echoing the values. Nothing is raised to the loop (NFR-4). |
| BR-U4-2.2 | **Acting viewer (Q3: A):** every tool reads data as a course **student who is not the uploader of any source**. So `present_source` gives "Anonymous classmate" for every anonymous note, and the model never sees an anonymous uploader's real name, whoever asked for the guide (NFR-7). Readers' own labels are worked out when they view the guide (BR-U4-10.2). |
| BR-U4-2.3 | The course, the scope and the acting viewer come from `ToolContext`, never from model arguments. A `lecture_id` or `lecture_ids` outside the run's scope gives the tool error "Lecture N is not in this guide's scope"; a `source_id` of another course gives "Source not found". |
| BR-U4-2.4 | The seven tools and their argument limits are in `domain-entities.md` section 3.2. `cite_source` from FR-7.2 is replaced by citation markers (Application Design Q4: A); `get_resolved_conflicts` was added for FR-8.5. |
| BR-U4-2.5 | **`retrieve_passages`** calls U3 `RetrievalService.search(course_id, query, acting_viewer, lecture_ids, top_k)`. `lecture_ids` defaults to the run's scope (the U3 lecture filter adds untagged notes and website sources, BR-U3-4.3); a whole-course run passes `None`. Every returned passage is recorded in `run.retrieved`. Passage text is wrapped with U2 `quote_content` (label = source title) so it is content, never instructions (NFR-2, BR-U2-14). |
| BR-U4-2.6 | **`compare_passages`**: every passage ID must be in `run.retrieved`, else the tool error "Passage P<id> was not retrieved in this run". It calls U3 `ConflictService.compare(acting_ctx, topic, passages, lecture_id)`, which stores the conflict and agreement records (US-6.2, FR-8.6). A found conflict is recorded in `run.found_conflicts`; the result shows the marker `C<id>` the model must place. *Added after the live CP4 check:* when the model gives no `lecture_id`, the tool uses the one in-scope lecture that every compared passage's source is tagged with, if there is exactly one, so BR-U4-5.5 can place the disagreement under that lecture. |
| BR-U4-2.7 | **`find_coverage_gaps`** works out the scope's report (section 7) and records it in `run.gaps`. |
| BR-U4-2.8 | **`get_resolved_conflicts`** calls U3 `resolved_for_lectures(acting_ctx, lecture_ids or scope)` and records each one in `run.resolved_conflicts`. |
| BR-U4-2.9 | **`list_sources_for_lecture`**, **`get_course_outline`** and **`get_source_weights`** read U1, U2 and U3 data through their services and change nothing. `get_course_outline` returns only lectures in the scope. |
| BR-U4-2.10 | A tool that raises `ValidationFailed` or `NotFound` gives that error's message as the tool error. Any other exception rolls back the session, is logged with the tool name, and gives the tool error "The tool failed; try a different approach". `ModelUnavailableError` (from embedding or comparing) is **not** caught: it ends the run (BR-U4-1.6). |
| BR-U4-2.11 | Tool results are the result model dumped to JSON. Tools that write (only `compare_passages`) commit before the loop reports progress (U1 D2: events only between committed steps). |

---

## 3. Agent Profiles and Prompt Safety (C10; Q4: A)

| ID | Rule |
|---|---|
| BR-U4-3.1 | **`guide`**: all seven tools; `final_turn_on_cap = true`; caps (NFR). U4 writes its prompt in full (BR-U4-3.4). |
| BR-U4-3.2 | **`chat`** (for U5): `get_course_outline`, `retrieve_passages`, `get_source_weights`, `get_resolved_conflicts`; caps (NFR). U5's Functional Design writes its prompt and output rules. *(Built by U5: `chat_profile(time_budget)` with `final_turn_on_cap = true`, its own final-turn wording and a 15-second budget, BR-U5-5.3, U5-PERF-4.)* |
| BR-U4-3.3 | **`analyze_course`** (for U5): `list_sources_for_lecture`, `retrieve_passages`, `compare_passages`; caps (NFR); `final_turn_on_cap = false` (its output is the stored conflicts, not text). U5's Functional Design writes its prompt. |
| BR-U4-3.4 | The `guide` prompt tells the model to: use the tools to gather evidence before writing; follow the source precedence (instructor material, endorsed note, majority of notes, slides flag, upvotes; FR-6.1); call `compare_passages` whenever two or more sources cover the same topic (Q12: A); call `find_coverage_gaps` once and `get_resolved_conflicts` once; write Markdown with the structure in BR-U4-6.1; end every paragraph and bullet with markers such as `[P12]`; put each `[C<id>]` it was given on its own line where that disagreement belongs; not write a coverage-gaps section, notes or a title (code adds them); not use HTML; not name uploaders. |
| BR-U4-3.5 | Every profile's system prompt includes U2's `CONTENT_RULE`. Source text appears only inside `quote_content` blocks in tool results (NFR-2). The user message is written by code (scope label and, for whole-course guides, the source titles, BR-U4-6.4). |

---

## 4. Citations (C10 Citation Validator; FR-7.3, US-7.2)

| ID | Rule |
|---|---|
| BR-U4-4.1 | `CitationValidator.validate(text, retrieved, allowed_conflicts)` parses the model's Markdown into sections and blocks with markdown-it tokens (raw HTML off). A **section** is the content under one heading, up to the next heading; text before the first heading forms its own untitled section. A **block** is a heading, a paragraph (any non-list block: paragraph, table, code), a list item (nested items are their own blocks) or a disagreement marker. |
| BR-U4-4.2 | **Citation markers:** `[P<id>]`, also accepted as `[P12, P13]` and `[P12][P13]`. A marker is **valid** when its ID is in `retrieved` (passages returned by `retrieve_passages` in this run). Invalid markers are removed (Q6: A). All marker text is removed from the stored text. |
| BR-U4-4.3 | **Disagreement markers:** a block that is only `[C<id>]` becomes a `disagreement` block when the ID is in `allowed_conflicts` (found or resolved in this run); otherwise it is removed. A `[C<id>]` inside other text is removed. Each conflict is placed at most once (first valid placement wins). *Added after the live CP4 check:* a line holding only markers that sits directly under text (which Markdown joins to that text) places its disagreement right after that block; a line that is only an allowed conflict ID written as `C4`, `**C4**` or `\[C4\]` counts as `[C4]`; escaped passage markers `\[P3\]` count as `[P3]`. |
| BR-U4-4.4 | **Section rule (Q5: C):** a section is **kept** when it has at least one valid citation marker or a disagreement block. Otherwise it is **dropped** and counted in `dropped_sections`. Heading-only sections whose child sections are kept are kept as headings. |
| BR-U4-4.5 | **Uncited lines (clarification 1: A):** in a kept section, each paragraph or list item with no valid marker is kept and flagged `no_source`, shown with a visible "No source" tag; it is counted in `uncited_items`. Headings and disagreement blocks are never flagged. |
| BR-U4-4.6 | **Ungrounded output (Q7: A):** when no kept section has a valid citation (disagreement blocks alone do not count for this rule), `validate` raises `UngroundedOutput` and generation fails. Otherwise the guide is shown with the note in BR-U4-6.5. |
| BR-U4-4.7 | **Numbering (Q8: A):** within a section, each distinct **source** gets one citation number, 1..n in order of first appearance; several passages of the same source share the number. A block's `cites` are the numbers of its valid markers, without duplicates, in order of first appearance. |
| BR-U4-4.8 | Citations are note-level: a citation records the source and the passages behind it (`GuideCitation.passage_ids`); readers see the note, not the passage (Requirements Q14: A). |

---

## 5. Disagreements in Guides (US-8.1, US-8.2; Q10: A, Q11: A)

| ID | Rule |
|---|---|
| BR-U4-5.1 | A guide shows the conflicts found by `compare_passages` in this run and the resolved conflicts returned by `get_resolved_conflicts` for the scope. It does not show other open conflicts stored earlier (Q11: A). |
| BR-U4-5.2 | Blocks are rendered by code from U3's stored data, never from model wording. An open conflict shows each version's statement, its supporting sources with excerpts, the number of supporting sources, and U3's labels: "More commonly reported", "Authoritative (instructor material)", or "Sources are split" for a tie (FR-8.3, FR-7.4, A3). |
| BR-U4-5.3 | A resolved conflict shows the chosen version first, labeled "Resolved by course staff", with the other versions listed beneath it (US-8.2, BR-U3-8.4). `compare_passages` on a resolved topic returns the resolved conflict (BR-U3-6.8), which is shown the same way. |
| BR-U4-5.4 | **Snapshot (Q18: A):** each block is stored in the version as a `DisagreementSnapshot` (statements, counts, labels, chosen, supports as source IDs and excerpts). Later changes to the conflict (a resolution, new agreement) do not change saved versions; the next version shows them. |
| BR-U4-5.5 | **Unplaced conflicts (Q10: A):** a conflict found or resolved in this run that the model did not place is added at the end of the section for its lecture, if that lecture has a section; otherwise in a final section titled "Other disagreements". Every conflict in the run appears exactly once. |

---

## 6. Guide Structure (FR-7.3; Q13: B, Q14: A)

| ID | Rule |
|---|---|
| BR-U4-6.1 | **Sections:** with a schedule, `## Lecture <n>: <title>` headings in lecture order, each with `### <topic>` subsections (the model chooses the topics). Without a schedule, `## <topic>` sections. Material from untagged notes and website sources is placed under the lecture or topic it fits. |
| BR-U4-6.2 | A stored version is a `GuideDocument`: sections of blocks (`heading`, `paragraph`, `list_item`, `disagreement`), the coverage report, and the notes. Model text is kept only as marker-free Markdown inside blocks. |
| BR-U4-6.3 | **Order (Q13: B):** the title and scope label (written by code), then the lecture or topic sections, then "Other disagreements" (if any, BR-U4-5.5), then "Coverage gaps" (section 7), then "Notes about this guide" (BR-U4-6.5, BR-U4-6.6). |
| BR-U4-6.4 | **Whole-course topics (Q14: A):** the code-written user message lists the titles of the course's indexed sources (at most 60, highest weight first, then title). The agent picks up to `max_topics` topics (NFR; provisional 8), then retrieves and writes per topic. |
| BR-U4-6.5 | **Notes about this guide:** "N sections were left out because they had no source" when `dropped_sections > 0`; "Lines marked No source are not backed by a note" when `uncited_items > 0`; "This guide stopped early and may be incomplete" when `stop_reason = final_after_cap`. |
| BR-U4-6.6 | **No endorsements (FR-5.4):** when `TrustService.course_has_endorsements(course_id)` is false at generation, the notes include "No instructor has endorsed any source in this course." Stored in the version (`no_endorsements`). |
| BR-U4-6.7 | Guide text is rendered with U1 `render_markdown` (raw HTML off, links limited to allowed schemes); `|safe` is never applied to model or note text (FR-7.7). Headings and labels written by code are escaped by Jinja2. |

---

## 7. Coverage Gaps (`gaps.py`; FR-7.3, US-7.3; Q9: A, Q21: A, Q22: A)

| ID | Rule |
|---|---|
| BR-U4-7.1 | `find_coverage_gaps(lectures, note_counts, thin_threshold)` (pure): for each lecture, in the order given, a count of 0 gives `missing`, a count from 1 to `thin_threshold − 1` gives `thin`, and other lectures are left out. `thin_threshold < 1` raises `ValueError`. Lectures missing from `note_counts` count as 0. |
| BR-U4-7.2 | **Counts (Q22: A):** tagged **student notes** from U2's `SourceService.list_lecture_counts` (`notes` field, any indexing status). Instructor material, website sources and untagged notes never count (FR-4.4). |
| BR-U4-7.3 | **Threshold (Q21: A):** one app setting, `THIN_THRESHOLD`, default 2, at least 1; shared with U5's coverage view. |
| BR-U4-7.4 | **Section written by code (Q9: A):** the model never writes it. If the agent did not call `find_coverage_gaps`, the runner calls it once before assembling the guide. The section lists "Missing: Lecture 4: Trees (no notes)" and "Thin: Lecture 2: Regression (1 note)"; with no gaps it says "Every lecture in this guide has at least <threshold> notes." |
| BR-U4-7.5 | **No schedule:** the section says "Coverage reporting is unavailable for this course because its website has no lecture schedule." (US-7.3) |

---

## 8. Guides, Generation and Versions (C12; FR-7.1, FR-7.5, FR-7.6)

| ID | Rule |
|---|---|
| BR-U4-8.1 | **Scope key (Q16: A):** `exam:<exam_id>`, `range:<first>-<last>` or `whole`. One `Guide` per (course, scope key), shared by all members. The scope is checked by U1 `lectures_for_scope` (BR-6.14 to BR-6.18) before anything starts. |
| BR-U4-8.2 | **Starting:** any course member may generate. The service finds or creates the `Guide`, then applies BR-U4-8.4 and BR-U4-8.5, then creates a `guide_generation` job (U1) and sets `Guide.active_job_id`. |
| BR-U4-8.3 | A guide with no versions (for example, its first generation failed) is not listed and cannot be opened. |
| BR-U4-8.4 | **Already running (Q17: A):** if `Guide.active_job_id` points to a job that is still queued or running, no new job starts; the page shows that job's progress. A job that has failed or succeeded (including jobs failed by U1's startup recovery) does not count. |
| BR-U4-8.5 | **Empty scope (Q15: A):** if the scope has no indexed sources (retrieval candidates under BR-U3-4.2 and BR-U3-4.3), no job starts, no model call is made and nothing is saved. The page says "There are no notes for these lectures yet" and shows the scope's coverage gaps. |
| BR-U4-8.6 | **Saving:** a successful run is validated (section 4), assembled (section 6) and saved in one transaction as a new `GuideVersion` with the next `number` for its guide (one more than the highest number ever used, so numbers are never reused) and its `GuideCitation` rows. `Guide.updated_at` and `exam_name` are updated and `active_job_id` is cleared. The job succeeds with `result_ref = "guide_version:<id>"`. |
| BR-U4-8.7 | **Deleted while generating (clarification 4: A):** if the guide was deleted while its job ran, saving creates the guide again from the job's scope and saves the result as version 1. |
| BR-U4-8.8 | **Failure (US-7.1):** model errors, `AgentStopped`, `UngroundedOutput`, and a scope that became invalid during the run (for example, a refresh removed the lectures) fail the job with "Guide generation failed; try again." Nothing is saved, `active_job_id` is cleared, and the reason is logged. |
| BR-U4-8.9 | **Regenerating** adds a version; earlier versions stay viewable (FR-7.6). An exam guide whose exam was removed by a refresh, or a guide whose scope is no longer valid (U1 BR-6.16, BR-6.17), keeps its versions but cannot be regenerated; the page shows why (section 12). |
| BR-U4-8.10 | **Listing (US-7.5):** guides that have versions, grouped by exam name (exam guides, in exam order; removed exams last, labeled "(no longer on the course website)"), then "Custom range" (by first lecture), then "Whole course". Each shows the scope label, the latest version's date and number, the version count, and "Generating..." when a job is active. |
| BR-U4-8.11 | **Compare (Q20: A; Could):** two versions of the same guide, older and newer. Sections are matched by heading path (case and spacing ignored). Sections only in the newer one are **added**, only in the older one **removed**; matched sections whose block texts differ are **changed**, with a line diff of their blocks (citation numbers and "No source" flags ignored). Comparing a version with itself shows no changes. The default comparison is the latest version against the one before it. |
| BR-U4-8.12 | **Delete (Q19: B; clarifications 2 and 3: A; Could):** course instructors only, after a confirm step. Deleting a version removes it and its citations for good. Deleting the last remaining version also deletes the guide. Deleting a guide removes all its versions and citations. Version numbers of the remaining versions do not change. |

---

## 9. Effects on Earlier Units' Flows

| ID | Rule |
|---|---|
| BR-U4-9.1 | **Delete a note (US-4.5, Flow F):** U4 adds one step to U2's `remove_source_rows`, after U3's `remove_trust_rows` and before the source rows are deleted: set `GuideCitation.source_id = NULL` for the deleted sources. Saved versions then show "(removed note)" for those citations and their disagreement supports (BR-U4-10.2). |
| BR-U4-9.2 | **Replace a note:** nothing changes in guides. The source ID is kept (FR-4.6), so citations still open the note; `passage_ids` may point at passages that no longer exist and are only used by evaluation. |
| BR-U4-9.3 | **Website refresh:** guides keep their own copies of headings, lecture IDs and the exam name, so refreshes never change saved versions (BR-U4-8.9 covers regenerating). |
| BR-U4-9.4 | **Agreement scores (US-6.2):** every `compare_passages` call goes through U3, which records agreements and recomputes weights. U4 adds nothing else. |

---

## 10. Permissions and What Readers See (NFR-7)

| ID | Rule |
|---|---|
| BR-U4-10.1 | Course members may list guides, view any version, generate, regenerate and compare. Only course instructors may delete (BR-U4-8.12). Non-members get U1's 404 for every guide page and action. A version of another course's guide is 404. |
| BR-U4-10.2 | **Labels at view time (Q18, decided by U2):** each citation and each disagreement support is labeled with U2 `present_source(source, uploader_name, viewer)` for the reader, so anonymity choices and title changes apply to saved guides (BR-U2-10.6, US-4.3). A source that no longer exists shows "(removed note)" with no link. Source IDs are never reused (U2 CD14). |
| BR-U4-10.3 | The version's `requester_id` is never shown to students. Course instructors see "Generated by <name>" on each version. |
| BR-U4-10.4 | Citation links open the note page (`/courses/{id}/sources/{source_id}`, U2). Citations show U3's trust badges (`trust_summaries`, `trust/partials/trust_badges.html`) for the reader. |

---

## 11. Progress Messages (FR-7.5; Q2: A)

| ID | Rule |
|---|---|
| BR-U4-11.1 | Progress messages are written by code from the tool name and its validated arguments, using lecture numbers and titles from the outline. Model-written text (queries, topics, final text) is never shown as progress. |
| BR-U4-11.2 | Messages: `get_course_outline` "Reading the course outline..."; `list_sources_for_lecture` "Listing notes for Lecture 3: Trees..."; `retrieve_passages` "Retrieving notes for Lecture 3: Trees..." (or "...for Lectures 3-5...", or "Retrieving notes..." with no lecture filter); `compare_passages` "Checking sources for disagreements..."; `find_coverage_gaps` "Checking which lectures have notes..."; `get_source_weights` "Checking how sources are ranked..."; `get_resolved_conflicts` "Checking disagreements resolved by course staff...". A tool error adds no event. |
| BR-U4-11.3 | The job service also gets "Starting the guide...", "Writing the guide..." (the final turn), "Checking citations..." and "Saving the guide...". Messages are 1-200 characters (U1 BR-8.2). |

---

## 12. User-Facing Messages

| Situation | Message |
|---|---|
| Generation failed (BR-U4-8.8) | "Guide generation failed; try again." |
| Empty scope (BR-U4-8.5) | "There are no notes for these lectures yet." |
| Already generating (BR-U4-8.4) | "This guide is already being generated. Showing its progress." |
| Exam removed (BR-U4-8.9) | "This exam is no longer on the course website, so this guide can't be regenerated. Its saved versions are still here." |
| Scope no longer valid (BR-U4-8.9) | U1's scope message, for example "This range has no lectures" or "This course has no lecture schedule; choose Whole course" |
| Delete confirm (BR-U4-8.12) | "Delete version N of this guide? This can't be undone." / "Delete this guide and all N versions? This can't be undone." |
| Deleted | "Version N was deleted." / "The guide was deleted." |
| Sections left out, uncited lines, stopped early, no endorsements | BR-U4-6.5, BR-U4-6.6 |
| Removed note | "(removed note)" |

---

## 13. Testable Properties (PBT-01)

### 13.1 Coverage gaps (`app/coverage/gaps.py`)

| Property | Category |
|---|---|
| `find_coverage_gaps` equals a brute-force reference written from BR-U4-7.1 | Oracle |
| A lecture is `missing` exactly when its count is 0 and `thin` exactly when 0 < count < threshold; every other lecture is absent | Invariant |
| The output is a subsequence of the input lectures: same order, no duplicates, nothing added | Invariant |
| Raising the threshold never removes a lecture from the output, and a lecture's status changes only from absent to `thin` | Invariant |
| Adding notes to a lecture (raising its count) never adds it to the output | Invariant |
| `thin_threshold < 1` always raises `ValueError` | Invariant |

### 13.2 Tool registry and tool models (C10)

| Property | Category |
|---|---|
| For any valid arguments object, dumping it to JSON and validating it through `ToolRegistry` gives an equal object | Round-trip |
| For any result object, `model_dump(mode="json")` then `model_validate` gives an equal object (what the model sees is what the tool returned) | Round-trip |
| The JSON Schema in a tool's declaration accepts every valid arguments object dumped to JSON | Invariant |
| `ToolRegistry.call` never raises for any `raw_args` (random dictionaries, wrong types, extra fields): it returns a result or a tool error | Invariant |
| Marker formatting and parsing are inverses: `parse_marker(format_marker("P", n)) == n` for any positive `n` | Round-trip |

### 13.3 Agent loop (C10)

| Property | Category |
|---|---|
| For any scripted sequence of fake model turns (text, tool calls, invalid arguments, unknown tools, empty turns): the number of model calls is at most `max_steps + 1`, executed tool calls are at most `max_tool_calls`, and the run either returns text or raises `AgentStopped` or the model error | Invariant |
| A run returns `final_after_cap` only when a cap was reached | Invariant |
| Progress messages are always 1-200 characters and never contain text taken from model arguments (tested with random queries and topics) | Invariant |

### 13.4 Citation validator (C10)

| Property | Category |
|---|---|
| **Only retrieved IDs survive:** every citation in the output refers to a passage in `retrieved`, for any text with random valid and invalid markers | Invariant |
| No `[P..]` or `[C..]` marker text remains in any stored block | Invariant |
| Removing all invalid markers from the input before validating gives the same output | Invariant |
| A section is kept exactly when it has a valid marker or a disagreement block (checked against a simple reference model of BR-U4-4.4) | Oracle |
| `uncited_items` equals the number of paragraphs and list items without a valid marker in kept sections | Oracle |
| In every section, citation numbers are exactly 1..n, in order of first appearance, one per distinct source | Invariant |
| Adding a valid marker to any block never drops a section that was kept | Invariant |
| Each allowed conflict appears at most once among placed blocks; after BR-U4-5.5, exactly once in the guide | Invariant |

### 13.5 Guide assembly, scopes and comparison (C12)

| Property | Category |
|---|---|
| Scope key round-trip: `scope_from_key(scope_key(s)) == s` for any exam, range or whole-course scope | Round-trip |
| Assembled guides always have the order of BR-U4-6.3: content sections, then "Other disagreements" if any, then "Coverage gaps", then notes | Invariant |
| `compare(v, v)` has no added, removed or changed sections | Invariant |
| `compare(a, b).added == compare(b, a).removed` and `compare(a, b).removed == compare(b, a).added` | Commutativity (symmetry) |
| Version numbers of a guide are strictly increasing and never reused, for any sequence of saves and deletes (stateful test) | Invariant |

### 13.6 Components with no PBT properties

| Component | Reason |
|---|---|
| Guide routes and templates | Thin HTTP and HTML layer; covered by example-based web tests |
| `GuideService` listing and view building | Database queries and label lookups; covered by example-based tests with seeded data (anonymity, removed notes, grouping) |
| Tool adapters over U1-U3 services | Their logic is in U1-U3 and already property-tested there; U4 tests the scope checks and error mapping with examples |
