# U4 Agent Core and Study Guides: Domain Entities

**Stage**: CONSTRUCTION - Functional Design (U4)
**Inputs**: plan answers Q1-Q24 and clarifications 1-4, `component-methods.md` (C10, C12, C13 `gaps.py`), `requirements.md` (FR-7, FR-8.3, FR-8.5, FR-5.4, FR-4.4), U1 `domain-entities.md` (jobs, scopes, lectures, exams), U2 `domain-entities.md` (`Source`, `PublicSource`, model-client types), U3 `domain-entities.md` (`RetrievedPassage`, `ConflictView`, `ResolvedConflict`)
**Related**: [`business-rules.md`](business-rules.md), [`business-logic-model.md`](business-logic-model.md), [`frontend-components.md`](frontend-components.md)

---

## 1. Enums

| Enum | Values | Notes |
|---|---|---|
| `GuideScopeKind` | `exam`, `range`, `whole_course` | Mirrors U1's `ExamScope`, `RangeScope`, `WholeCourseScope` |
| `StopReason` | `final_answer`, `final_after_cap` | Why a successful agent run ended (BR-U4-1.6). A run that ends with no usable text raises `AgentStopped` instead |
| `GuideBlockKind` | `heading`, `paragraph`, `list_item`, `disagreement` | The parts of a stored guide section (BR-U4-6.2) |
| `GapStatus` | `missing`, `thin` | From `find_coverage_gaps` (BR-U4-7.1) |
| `ToolName` | `get_course_outline`, `list_sources_for_lecture`, `retrieve_passages`, `compare_passages`, `find_coverage_gaps`, `get_source_weights`, `get_resolved_conflicts` | The seven tools (BR-U4-2.4) |

---

## 2. Tables (owned by U4)

### 2.1 `Guide` (`guides`)

One shared guide per course and scope (Q16: A).

| Field | Type | Rules |
|---|---|---|
| `id` | int | PK; `AUTOINCREMENT` (IDs never reused, like U2 CD14) |
| `course_id` | int | FK `courses.id` |
| `scope_kind` | `GuideScopeKind` | |
| `scope_key` | str (≤ 40) | `exam:<exam_id>`, `range:<first>-<last>` or `whole`; unique with `course_id` (BR-U4-8.1) |
| `exam_id` | int \| None | Set for exam guides. **No foreign key**: a website refresh may delete the exam (U1 BR-6.6), and the guide must survive it |
| `exam_name` | str \| None (≤ 100) | The exam's name when the guide was last generated; shown when the exam is gone |
| `first_lecture`, `last_lecture` | int \| None | Set for range guides (lecture numbers, U1 BR-6.15) |
| `active_job_id` | int \| None | FK `jobs.id`; the running `guide_generation` job for this guide, if any (Q17: A; BR-U4-8.4) |
| `created_at`, `updated_at` | datetime (UTC) | `updated_at` = time of the newest version |

Unique: (`course_id`, `scope_key`). A guide with no versions is never listed (BR-U4-8.3).

### 2.2 `GuideVersion` (`guide_versions`)

| Field | Type | Rules |
|---|---|---|
| `id` | int | PK; `AUTOINCREMENT` |
| `guide_id` | int | FK `guides.id` |
| `number` | int | 1, 2, 3... per guide; never reused within a guide, even after a delete (BR-U4-8.6) |
| `created_at` | datetime (UTC) | |
| `requester_id` | int | FK `users.id`; who asked for it. Stored for the audit trail, **not shown** to students (BR-U4-10.3) |
| `job_id` | int | FK `jobs.id` |
| `scope_label` | str (≤ 200) | For example "Prelim 1 (Lectures 1-8)", "Lectures 3-7", "Whole course (by topic)" |
| `lecture_ids` | JSON list[int] | The lectures the scope resolved to at generation; empty for whole course |
| `content` | JSON (`GuideDocument`, section 3.4) | The validated guide: sections, blocks, disagreement snapshots, coverage gaps and notes. Frozen (Q18: A) |
| `no_endorsements` | bool | FR-5.4, decided at generation (BR-U4-6.6) |
| `dropped_sections` | int | Sections left out for having no source (Q7: A) |
| `uncited_items` | int | Paragraphs and bullets shown with "No source" (clarification 1: A) |
| `stop_reason` | `StopReason` | |
| `model_turns`, `tool_calls` | int | Counts from the agent run, for the spot check and NFR tuning |

### 2.3 `GuideCitation` (`guide_citations`)

One row per cited source per section of a version (citations are note-level, Q14: A of Requirements).

| Field | Type | Rules |
|---|---|---|
| `id` | int | PK |
| `version_id` | int | FK `guide_versions.id`; deleted with the version |
| `section_index` | int | 0-based index into `content.sections` |
| `number` | int | The citation number shown in that section, 1..n in order of first appearance (BR-U4-4.7) |
| `source_id` | int \| None | FK `sources.id`; **set to NULL** when the source is deleted, shown as "(removed note)" (FR-4.6, Flow F) |
| `passage_ids` | JSON list[int] | The retrieved passages behind this citation. No foreign key: passages are re-created on replace. Used by the evaluation script and the CP4 spot check, never shown |

Unique: (`version_id`, `section_index`, `number`).

### 2.4 Relationships and effects on other units' tables

- `Guide` 1-n `GuideVersion` 1-n `GuideCitation`.
- U1 `Job`: read only; `Guide.active_job_id` points at it. No U1 table change.
- U1 `Exam`, `Lecture`: read only. Guides keep their own copies (`exam_name`, `lecture_ids`, headings in `content`), so a refresh never breaks a saved version.
- U2 `Source`: `GuideCitation.source_id` refers to it. U4 adds one statement to U2's `remove_source_rows` (BR-U4-9.1).
- U3 `Conflict`: not referenced by key. Disagreement blocks are stored as snapshots in `content` (BR-U4-5.4).

---

## 3. Value Objects

### 3.1 Agent Core (C10)

| Object | Fields | Notes |
|---|---|---|
| `AgentProfile` | `name` (`guide` \| `chat` \| `analyze_course`), `system_prompt`, `allowed_tools: frozenset[ToolName]`, `max_steps`, `max_tool_calls`, `final_turn_on_cap: bool` *(U5 added `final_turn_instruction`, so each profile words its own final turn, BR-U5-5.3; the time budget is `time_budget_seconds`, AR5)* | Section 3 of `business-rules.md`. Cap values are set in NFR Requirements |
| `ToolContext` | `course: Course`, `acting_viewer` (a course **student** who is no uploader; BR-U4-2.2), `session`, `model: ModelClient`, `clock`, `scope_lecture_ids: tuple[int, ...] \| None` (None = whole course), `run: RunState` | Built by code, never from model output |
| `RunState` | `retrieved: dict[int, RetrievedPassage]` (by passage ID), `found_conflicts: dict[int, ConflictView]`, `resolved_conflicts: dict[int, ResolvedConflict]`, `gaps: CoverageReport \| None`, `model_turns: int`, `tool_calls: int` | Filled by tools during one run |
| `ToolSpec` | `name`, `description`, `args_model`, `result_model`, `fn(ctx, args) -> result`, `progress(ctx, args) -> str` | Registered once at startup |
| `ToolOutcome` | `content: dict` (the result model dumped to JSON) or `error: str` | Becomes U2's `ToolResult` for the model |
| `AgentOutput` | `text: str`, `stop_reason: StopReason`, `run: RunState` | Returned by `AgentRunner.run` |
| `AgentStopped` (error) | `reason` (`no_final_text`) | The run hit its caps and the final turn gave no text (Q1: A) |

### 3.2 Tool argument and result models (Pydantic)

All argument models forbid extra fields and use the limits in `business-rules.md` section 2. Passage and conflict IDs are shown to the model as markers (`P12`, `C4`) and accepted in either form (`"P12"` or `12`).

| Tool | Arguments | Result |
|---|---|---|
| `get_course_outline` | none | `has_schedule`, `scope_label`, `lectures: [{lecture_id, number, title, date, topics}]` (in scope only), `exams: [{name, first_lecture, last_lecture}]` |
| `list_sources_for_lecture` | `lecture_id` | `sources: [{source_id, title, kind_label, author_label, endorsed}]` |
| `retrieve_passages` | `query` (1-300 chars), `lecture_ids?` (subset of the scope), `top_k?` (1-12, default 8) | `passages: [{marker "P<id>", source_id, source_title, kind_label, author_label, lecture_numbers, text (quoted with quote_content)}]` |
| `compare_passages` | `topic` (1-120 chars), `passage_ids` (2-12, each retrieved in this run), `lecture_id?` (in scope) | `found: bool`, and when found: `marker "C<id>"`, `resolved: bool`, `versions: [{statement, support_count, labels}]` |
| `find_coverage_gaps` | none | `available: bool`, `thin_threshold`, `gaps: [{lecture_number, title, note_count, status}]` |
| `get_source_weights` | `source_ids` (1-30, sources of this course) | `sources: [{source_id, weight, endorsed, instructor_material, precedence}]` |
| `get_resolved_conflicts` | `lecture_ids?` (subset of the scope) | `conflicts: [{marker "C<id>", topic, lecture_number, chosen_statement, other_statements}]` |

### 3.3 Citations (C10 Citation Validator)

| Object | Fields | Notes |
|---|---|---|
| `CitedBlock` | `kind: GuideBlockKind`, `text` (marker-free Markdown), `level` (headings), `depth`, `ordered` (list items), `cites: tuple[int, ...]` (citation numbers), `no_source: bool`, `conflict_id: int \| None` | One block of a section |
| `CitedSection` | `heading_path: tuple[str, ...]` (for example `("Lecture 3: Trees", "Pruning")`), `lecture_id: int \| None`, `blocks`, `citations: tuple[SectionCitation, ...]` | |
| `SectionCitation` | `number`, `source_id`, `passage_ids` | Becomes a `GuideCitation` row |
| `CitedOutput` | `sections`, `dropped_sections`, `uncited_items`, `placed_conflicts: frozenset[int]` | Result of `CitationValidator.validate` |
| `UngroundedOutput` (error) | `dropped_sections` | No section with a valid citation remains (Q7: A) |

### 3.4 Stored guide document (`GuideVersion.content`)

| Object | Fields |
|---|---|
| `GuideDocument` | `sections: list[StoredSection]`, `coverage: CoverageReport`, `notes: list[str]` |
| `StoredSection` | `heading_path`, `lecture_id`, `blocks: list[StoredBlock]` |
| `StoredBlock` | as `CitedBlock`; a `disagreement` block carries a `DisagreementSnapshot` instead of text |
| `DisagreementSnapshot` | `conflict_id`, `topic`, `resolved: bool`, `split: bool`, `versions: [{statement, support_count, labels, chosen, supports: [{source_id, excerpt}]}]` |
| `CoverageReport` | `available: bool`, `thin_threshold`, `gaps: list[CoverageGap]`, `lecture_count` |

`DisagreementSnapshot.supports` stores source IDs, not names: names are worked out when the guide is viewed (BR-U4-10.2).

### 3.5 Coverage gaps (`app/coverage/gaps.py`, pure)

| Object | Fields |
|---|---|
| `CoverageGap` | `lecture_id`, `title`, `note_count`, `status: GapStatus` (as in `TechnicalEnvironment.md` section 7) |

### 3.6 Guide views (C12)

| Object | Fields | Notes |
|---|---|---|
| `GuideScopeChoice` | `kind`, `exam_id?`, `first?`, `last?` | Parsed from the Generate form, turned into U1's `GuideScope` |
| `GuideSummary` | `guide_id`, `group` ("Prelim 1", "Custom range" or "Whole course"), `scope_label`, `latest_version_number`, `latest_version_at`, `version_count`, `generating: bool`, `exam_missing: bool` | For the Guides page (US-7.5) |
| `GuideVersionView` | `guide`, `version`, `sections` with resolved citation labels, `disagreements` with resolved support labels, `coverage`, `notes`, `versions: list[(id, number, created_at)]`, `can_delete: bool`, `can_regenerate: bool`, `regenerate_blocked_reason: str \| None` | Built per viewer at view time |
| `ResolvedCitation` | `number`, `label` (from `present_source` or "(removed note)"), `href \| None`, `trust: TrustSummary \| None` | |
| `VersionDiff` | `older`, `newer`, `added: list[heading_path]`, `removed: list[heading_path]`, `changed: list[SectionChange]`, `unchanged_count` | Q20: A |
| `SectionChange` | `heading_path`, `lines: list[(kind: "added" \| "removed" \| "same", text)]` | |
| `GenerationStart` | `job_id` and `already_running: bool`, or `empty_scope: CoverageReport` | Result of `start_generation` (Q15: A, Q17: A) |
