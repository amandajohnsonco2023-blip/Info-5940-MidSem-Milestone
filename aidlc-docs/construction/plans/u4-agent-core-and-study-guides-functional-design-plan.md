# U4 Agent Core and Study Guides: Functional Design Plan

**Stage**: CONSTRUCTION - Functional Design (unit U4)
**Unit**: U4 Agent Core and Study Guides (C10 Agent Core, C12 Study Guides, and `app/coverage/gaps.py` from C13)
**Owner (driver)**: Ram Vaidya. U4 is unit 4 of 5 in the sequential build order (U1 → U2 → U3 → U4 → U5).
**Stories**: US-7.1, US-7.2, US-7.3 (Must); US-7.4, US-7.5 (Should; comparing versions is Could inside US-7.5). Contributions: guide display of disagreements (US-8.1, Must, completed at CP4), "Resolved by course staff" in guides (US-8.2), "(removed note)" citations (US-4.5), and the agent running `compare_passages` so agreement scores grow (US-6.2).
**Checkpoint**: CP4 Guides (see `unit-of-work-dependency.md` section 3), plus a manual spot check of one guide generated with the live model, logged in `audit.md`
**Owned tables**: `Guide`, `GuideVersion`, `GuideCitation`
**Provides to U5**: `AgentRunner.run`, `AgentProfile` (including `chat` and `analyze_course`), `ToolContext`, `CitationValidator.validate`, `find_coverage_gaps`
**Inputs**: `unit-of-work.md` (U4 section), `unit-of-work-story-map.md`, `components.md` and `component-methods.md` (C10, C12, C13 `gaps.py`), `services.md` (Flows C and F, cross-cutting patterns), `requirements.md` (FR-4.4, FR-5.4, FR-7, FR-8.3, FR-8.5, NFR-2, NFR-4, NFR-5), `stories.md`, U1 code (`JobKind.guide_generation`, `JobService.add_event`, `CourseStructureService.lectures_for_scope` with BR-6.14 to BR-6.18, `render_markdown`), U2 code (`ModelClient.generate` with tools, `ToolDeclaration`, `FakeModelClient.queue_turn`, `quote_content`, `present_source`, `remove_source_rows`), U3 code and `code-summary.md` section 5 (`RetrievalService.search` with the BR-U3-4.3 lecture filter, `ConflictService.compare` and `resolved_for_lectures`, `TrustService.course_has_endorsements` and `trust_summaries`)
**Base branch**: `unit/u4-agent-core-and-study-guides` started from `unit/u3-trust-and-retrieval` at `f1b07f4` before the U3 pull request (#12) is merged (driver decision 2026-12-09, same approach as U3 from U2; see `audit.md`). U4's branch is rebased onto `main` after CP3 is merged.
**Extensions**: Property-Based Testing enabled (full, PBT-01 to PBT-10). Security Baseline and Resiliency Baseline disabled.
**NFR stages**: run for U4 (`execution-plan.md`, Unit Sequence). Numbers such as step caps, time budgets and retry behavior are settled there; this stage settles what the agent and guides do.

---

## Part A: Plan Steps

- [x] Step 1: Analyze unit context (unit definition, story map, component methods, requirements, U1-U3 interfaces and U3's open items for U4)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed)
  - Answered 2026-12-09 by the driver: A for every question except Q5 (C), Q13 (B) and Q19 (B); Q18 decided upstream (U2). Two follow-ups (Q5 against FR-7.3 and US-7.2; Q19 is new scope) are in `u4-agent-core-and-study-guides-functional-design-clarification-questions.md`, answered 2026-12-09: all A (section-level check with "No source" marking; delete is Could, to be added as US-7.6 at carry-back; hard delete with confirm; deleting during regeneration re-creates the guide).
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u4-agent-core-and-study-guides/functional-design/`
  - [x] `domain-entities.md`: `Guide`, `GuideVersion`, `GuideCitation`; enums (scope kind, stop reason); value objects (`AgentProfile`, `ToolContext`, `AgentOutput`, tool argument and result models, `CitedOutput`, `CoverageGap`, `GuideSummary`, `GuideVersionView`, `VersionDiff`)
  - [x] `business-rules.md`: agent loop and caps, tool registry and argument validation, the seven tools, agent profiles, prompt safety, citation markers and validation, guide structure, coverage gaps, disagreement and resolved-conflict blocks, "no endorsements" note, guide identity and versions, compare, delete effects, permissions, progress messages, user-facing messages
  - [x] `business-logic-model.md`: flows for starting a guide, the agent run, citation validation, assembling and saving a version, viewing (with live citation labels), comparing, and deleting a cited note
  - [x] `frontend-components.md`: Guides page, Generate form (exam, range or whole course), progress panel, guide view (citations, disagreement and resolved blocks, coverage gaps, notes), version list and compare view
  - [x] "Testable Properties" section (PBT-01; in `business-rules.md`) covering `gaps.py`, the tool registry, the citation validator, guide assembly and version comparison, with a category per property, and components with no properties marked with a reason
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval - approved 2026-12-09 by Ram Vaidya
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Answer each question by putting a letter after its `[Answer]:` tag, followed by a short reason if you like (for example "A, keeps the gaps list reliable"). If no option fits, choose the last option (Other) and describe your answer. Options marked **(Recommended)** are the AI's suggestion, not a default.

**Already decided upstream, so not asked here:**
- Lecture filter for exam and range guides: sources tagged to a lecture in scope, plus untagged notes and website sources (U3 BR-U3-4.3, U3 FD Q10: A; FR-4.4).
- Scope rules: exam and range scopes only with a schedule, whole course only without one, empty ranges rejected (U1 BR-6.14 to BR-6.18).
- Markdown is rendered with `render_markdown` (raw HTML off) and never marked `|safe` (FR-7.7).
- Source text reaches the model only through `quote_content` blocks (U2 BR-U2-14, NFR-2).
- `guide_generation` jobs are not exclusive per course (U1 BR-8.4); Question 17 decides what happens for the same guide.
- Every citation label comes from U2's `present_source` for the person viewing the guide, including later views of saved guides, so a change to a note's anonymity shows in guides already saved (U2 BR-U2-10.4 to BR-U2-10.6, US-4.3). This decides Question 18.
- Citation label text: website sources show "Course website: <page title or file name>"; instructor material shows the instructor's name and "Instructor material"; anonymous student notes show "Anonymous classmate" to other students (U2 BR-U2-10.1 to BR-U2-10.4). Question 8 decides only the layout.
- A citation to a deleted note shows "(removed note)"; source IDs are never reused, so an old citation can never point at a new note (U2 CD14, U2 `code-summary.md` section 7).
- Agent turns are sent back to Gemini with each `ToolCall.signature` unchanged (U2 CD17). This is an implementation rule for Code Generation, not a design choice.

### Agent Loop (C10)

## Question 1
What happens when the agent reaches its step or tool-call cap before writing the guide?

A) The runner gives the model one last turn with no tools, asking it to write the guide from the evidence it already has; if that turn still has no usable text, generation fails with "Guide generation failed; try again" **(Recommended: fewer wasted runs on the free tier, and still never a half-finished guide)**

B) Generation fails immediately with the failure message

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
How should the agent's progress messages ("Retrieving notes for Lecture 3...") be written?

A) Code writes them from each tool call's name and arguments, using lecture titles from the outline; the model's own text is never shown as progress **(Recommended: predictable, and no model text reaches the page before it is checked)**

B) The model writes a short status line before each tool call, which is shown as progress

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Which viewer should the agent's tools act as when they show source names to the model?

A) Always as a student of the course, whoever asked for the guide, so the model never sees the real name of an anonymous uploader; each reader's citation labels are worked out when the guide is viewed **(Recommended: guides are shared with every member, NFR-7)**

B) As the member who asked for the guide

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
How much of the `chat` and `analyze_course` agent profiles (used by U5) should U4 define?

A) U4 defines all three profiles' tool sets and caps and writes the `guide` prompt in full; the `chat` and `analyze_course` prompts and output rules are finished in U5's Functional Design **(Recommended: U4 builds what it can test; U5 owns chat and analysis behavior)**

B) U4 defines all three profiles in full now

C) U4 defines only the `guide` profile; U5 adds the other two

D) Other (please describe after [Answer]: tag below)

[Answer]: A

### Citations (C10 Citation Validator)

## Question 5
How strictly should the citation check apply "every claim cites its source" (US-7.2)?

A) Every paragraph and every bullet item in a topic section needs at least one valid `[P<id>]` marker; items without one are removed, and a section left with nothing is dropped **(Recommended: matches "every claim" without parsing sentences)**

B) Every sentence needs a valid marker

C) Each section needs at least one valid marker anywhere in it

D) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 6
What should happen to a marker that points at a passage the agent did not retrieve in this run (a made-up or mistyped ID)?

A) The marker is removed, and the paragraph or bullet is then treated like any other uncited item (Question 5) **(Recommended: only retrieved passages can be cited, which is the property the unit must test)**

B) Generation fails

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
When uncited content is removed, when should the whole guide fail instead (US-7.2 allows either)?

A) Show what is left with a visible note such as "2 sections were left out because they had no source"; fail only when no cited topic section remains **(Recommended: students still get the grounded part)**

B) Fail when any section is dropped

C) Fail when more than half of the sections are dropped; otherwise show the note

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
How should citations look in the guide?

A) Small numbered links after each paragraph or bullet ([1], [2]) that open the note, with a "Sources" list under each section giving the note title and uploader ("Anonymous classmate" when chosen) or "Course website: <page>", plus trust badges from U3 **(Recommended: readable, one click to the note)**

B) The note title and uploader written inline in brackets after each paragraph or bullet

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Guide Content (C12)

## Question 9
How should the "Coverage gaps" section be produced?

A) Code writes it from the `find_coverage_gaps` tool result; if the agent never called the tool, the runner calls it once before assembling the guide. The model does not write this section **(Recommended: the evaluation requires 100% of planted gaps, so this list must be deterministic)**

B) The model writes the section from the tool result

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
How should disagreement blocks appear in the guide (US-8.1)?

A) The model places a marker such as `[C<id>]` where a conflict belongs; code renders the block from the stored conflict: each version, its sources, how many support it, and the labels "More commonly reported", "Sources are split" or "Authoritative (instructor material)". A conflict found in this run but not placed by the model is added at the end of its lecture or topic **(Recommended: labels and counts come from U3's stored data, not model wording)**

B) The model writes the disagreement blocks in prose from the `compare_passages` result

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 11
Which stored conflicts should a guide show?

A) Conflicts found by `compare_passages` in this run, plus resolved conflicts for lectures in scope (shown as "Resolved by course staff" with the other versions beneath, US-8.2) **(Recommended)**

B) Also every open conflict already stored for lectures in scope (for example from "Analyze course"), even if this run did not compare that topic

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 12
When should the agent call `compare_passages`?

A) The agent decides; the `guide` prompt tells it to compare whenever two or more sources cover the same topic **(Recommended: fits the free-tier call budget; the agent chooses its steps, FR-7.2)**

B) After the model writes the guide, code compares the passages cited in every topic section, so no topic is skipped

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 13
In what order should a guide's parts appear?

A) Title and scope, then the notes ("No instructor has endorsed any source in this course", sections left out), then "Coverage gaps", then the lecture or topic sections **(Recommended: students see what is missing before they start)**

B) Lecture or topic sections first, then "Coverage gaps", then the notes

C) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 14
For a whole-course guide in a course with no schedule (US-7.4), how are topics chosen?

A) The runner gives the model the titles of the course's sources, and the agent picks up to a fixed number of topics, then retrieves and writes per topic **(Recommended: the agent still chooses its steps)**

B) Code groups passages into topics using their embeddings, and the agent writes one section per group

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 15
What happens when the scope has no indexed sources at all?

A) No model call is made and no version is saved; the page says "There are no notes for these lectures yet" and still shows the coverage gaps for the scope **(Recommended: nothing to ground a guide on)**

B) A version is saved containing only the coverage gaps section

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Guides and Versions (C12)

## Question 16
What is one "guide" (FR-7.6 says saved per course and scope)?

A) One shared guide per course and scope (the same exam, the same lecture range, or whole course), visible to every member; any member can regenerate it, which adds a version **(Recommended)**

B) One guide per member and scope

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 17
What if someone asks to generate a guide that is already being generated?

A) Show the running job's progress instead of starting a second one **(Recommended: saves model calls; same pattern as U1's exclusive jobs)**

B) Start another run; each finished run adds its own version

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 18
What should a saved version keep fixed, and what should change later?

**Already decided by U2; no answer needed.** U2 BR-U2-10.6 and US-4.3 require a later anonymity change to show in saved guides when they are viewed again, so option B is not allowed.

A) The text and disagreement blocks are kept as generated; citation labels are worked out when viewed, so a later anonymity change, title change or deleted note ("(removed note)") shows up

B) Everything is kept exactly as generated, including uploader names

C) Other (please describe after [Answer]: tag below)

[Answer]: A (decided upstream by U2 BR-U2-10.6 and US-4.3)

## Question 19
Should anyone be able to delete guides or versions in the MVP?

A) No; versions are kept for the life of the course **(Recommended: demo scale, and nothing in the stories asks for it)**

B) Course instructors can delete a guide or a version

C) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 20
How should "Compare" show the difference between two versions (Could inside US-7.5)?

A) Section by section, matched by heading: added sections, removed sections, and changed sections with their changed lines highlighted **(Recommended: matches "added and removed sections highlighted")**

B) A line-by-line diff of the two Markdown texts

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Coverage Gaps (`gaps.py`)

## Question 21
Where does the "thin" threshold (default 2 notes) come from?

A) One setting for the whole app, `THIN_THRESHOLD` (default 2), shared with U5's coverage view **(Recommended)**

B) A per-course value that course instructors can change

C) A fixed constant in `gaps.py`

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 22
What counts as a note for a lecture's coverage? (Untagged notes never count, FR-4.4. U2's `SourceService.list_lecture_counts` already counts tagged student notes and tagged instructor material separately, whatever their indexing status, and never counts website sources.)

A) Tagged student notes, using U2's existing count; instructor material and website sources do not count **(Recommended: coverage measures what the class contributed, and the numbers match the lecture pages)**

B) Only tagged student notes that finished indexing (a new count; a note whose indexing failed would show as a gap)

C) Tagged student notes plus tagged instructor material

D) Other (please describe after [Answer]: tag below)

[Answer]: A

### Pages (Frontend)

## Question 23
Where do guides live in the course pages?

A) A "Guides" tab in the course navigation: the guide list grouped by exam, then "Custom range" and "Whole course", with a "Generate a guide" button that opens the scope form; the form offers exams and a lecture range, or only "Whole course (by topic)" when there is no schedule **(Recommended: matches US-7.4 and US-7.5)**

B) A Generate button on each exam and lecture page, with no separate list

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 24
What should the page show while a guide is generating?

A) The U1 job progress panel (HTMX polling) with the latest steps; when the job succeeds the page shows the new version, and when it fails it shows the retryable message with a "Try again" button **(Recommended: reuses U1's job pattern)**

B) A spinner only, then the finished guide

C) Other (please describe after [Answer]: tag below)

[Answer]: A
