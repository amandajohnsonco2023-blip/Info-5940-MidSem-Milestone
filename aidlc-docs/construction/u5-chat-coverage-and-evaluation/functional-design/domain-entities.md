# U5 Chat, Coverage and Evaluation: Domain Entities

**Stage**: CONSTRUCTION - Functional Design (unit U5)
**Inputs**: `u5-chat-coverage-and-evaluation-functional-design-plan.md` (answers Q1-Q23), `components.md` (C13, C14, C16), U1-U4 code and design documents

U5 owns two tables, `ChatThread` and `ChatMessage`. Everything else U5 shows (coverage rows, candidates, analysis summaries, evaluation reports) is computed from tables owned by U1-U4 and is never stored by U5, except the analysis retry list, which goes in U1's `Job.result_ref` (see section 3.4).

---

## 1. Tables (owned by U5)

### 1.1 `ChatThread` (`chat_threads`)

One conversation of one user in one course (FR-10.3, US-10.3).

| Field | Type | Rules |
|---|---|---|
| `id` | int, primary key | Never reused (`sqlite_autoincrement`) |
| `course_id` | int, FK `courses.id` | Required |
| `user_id` | int, FK `users.id` | Required; the only user who can open the thread (BR-U5-7) |
| `title` | str, 1-60 chars | The thread's first question, cut at a word boundary (BR-U5-6.1); never changes |
| `created_at` | UTC datetime | When the first answer was saved |
| `last_activity_at` | UTC datetime | Time of the latest saved message; orders the thread list (BR-U5-6.2) |

Index: `(course_id, user_id, last_activity_at)` for the thread list.

A thread is created only when its first question gets an answer (either a cited answer or the "not covered" message). A failed first question saves nothing, so there are no empty threads (Q6: A, BR-U5-5).

### 1.2 `ChatMessage` (`chat_messages`)

| Field | Type | Rules |
|---|---|---|
| `id` | int, primary key | Never reused |
| `thread_id` | int, FK `chat_threads.id` | Required; deleted with its thread (threads are never deleted in the MVP, Q10: A) |
| `position` | int | 0, 1, 2, ... within the thread; unique per thread |
| `role` | `MessageRole` | `question` or `answer` |
| `outcome` | `AnswerOutcome` or null | Null for questions; for answers `cited`, `partly_covered` or `not_covered` |
| `body` | str | Question: the trimmed question text (1-1,000 chars, BR-U5-1.5). Answer: the validated Markdown with citation markers replaced by numbers `[1]`, `[2]` (BR-U5-3); for `not_covered` the fixed message |
| `cited_source_ids` | JSON list of int | Answer only: source ID for citation number 1, 2, ... in order; empty for questions and `not_covered` answers |
| `uncovered_part` | str or null | Answer only: the text of the "Not covered by the course materials:" line when the outcome is `partly_covered` (BR-U5-2) |
| `created_at` | UTC datetime | |

Constraint: unique `(thread_id, position)`. Questions and answers alternate; a question is always saved together with its answer in one transaction (BR-U5-5.1).

Citation labels are **not stored**. They are built at view time from `cited_source_ids` with U2's `present_source` for the person viewing, so anonymity changes and deletions show in old answers (U2 BR-U2-10.4 to BR-U2-10.6). A source ID that no longer exists shows "(removed note)"; source IDs are never reused (U2 CD14).

---

## 2. Enums

| Enum | Values | Used by |
|---|---|---|
| `MessageRole` | `question`, `answer` | `ChatMessage.role` |
| `AnswerOutcome` | `cited` (every kept sentence cited), `partly_covered` (cited part plus the "not covered" line), `not_covered` (fixed message) | `ChatMessage.outcome`, chat view |
| `LectureAnalysisStatus` | `analyzed`, `analyzed_at_limit` (the run reached its cap; conflicts found so far are kept), `skipped` (fewer than two sources in scope), `not_analyzed` (the job stopped before this lecture) | `AnalysisSummary` (not stored) |
| `CoverageStatus` | `missing`, `thin`, `covered` | `CoverageRow` (`missing`/`thin` from U4's `GapStatus`; `covered` otherwise) |

---

## 3. Value Objects (not stored)

### 3.1 Chat

| Object | Fields | Notes |
|---|---|---|
| `ChatHistoryItem` | `question: str`, `answer_text: str` | One earlier exchange sent to the model: the answer's `body` with citation numbers removed (BR-U5-4) |
| `ChatAnswer` | `outcome`, `body`, `cited_source_ids`, `uncovered_part` | Result of `ChatService.ask`, saved as one `ChatMessage` |
| `ChatCitationView` | `number`, `source: PublicSource | None`, `label`, `href`, trust badges | One row of the source list under an answer; `source` is None for a removed note |
| `ChatThreadSummary` | `id`, `title`, `last_activity_at` | Thread list entry |
| `ChatThreadView` | `thread`, `messages` (question/answer pairs with `ChatCitationView`s) | Thread page |

### 3.2 Coverage

| Object | Fields | Notes |
|---|---|---|
| `CoverageRow` | `lecture_id`, `number`, `title`, `date`, `tagged_notes`, `endorsed_notes`, `has_instructor_material: bool`, `open_conflicts`, `resolved_conflicts`, `status: CoverageStatus` | One per lecture in outline order (BR-U5-8) |
| `CoverageView` | `has_schedule`, `rows: list[CoverageRow]`, `untagged_notes`, `unassigned_open_conflicts`, `unassigned_resolved_conflicts`, `thin_threshold`, `candidates: list[EndorsementCandidate]`, `analysis: AnalysisPanel | None` | Whole page; without a schedule `rows` is empty and the no-schedule message is shown (BR-U5-8.6) |
| `EndorsementCandidate` | `source: PublicSource`, `weight`, `trust badges`, `created_at` | Up to 10 (BR-U5-9) |
| `AnalysisPanel` | `active_job_id | None`, `last_job: AnalysisSummary | None` | Shown under the table (BR-U5-11) |

### 3.3 Course analysis

| Object | Fields | Notes |
|---|---|---|
| `LectureAnalysis` | `lecture_id`, `number`, `title`, `status: LectureAnalysisStatus`, `new_conflicts: int` | Per lecture in one job |
| `AnalysisSummary` | `job_id`, `lectures: list[LectureAnalysis]`, `new_conflicts`, `failed: bool`, `not_analyzed_ids: list[int]` | Built from the job's events and `result_ref`; drives the summary and the Retry button (BR-U5-12) |

### 3.4 Analysis retry list (stored in U1's `Job.result_ref`)

When an analysis job fails partway, `result_ref` holds `retry:<lecture id>,<lecture id>,...` (the lectures not analyzed, in outline order). At most 25 lectures at demo scale (NFR-3), so the text fits U1's 200-character limit. This needs `JobService.fail` to accept an optional `result_ref`, a small U1 change for the U1 owner's review (BR-U5-12.3).

### 3.5 Evaluation harness

| Object | Fields | Notes |
|---|---|---|
| `PlantedManifest` | `course` (title, code, term, lectures with number, title and date, exams), `sources: list[PlantedSourceSpec]`, `planted` (missing lectures, thin lectures, conflicts, professor contradiction), `chat_questions` | Loaded from `tests/fixtures/planted_set/manifest.toml` (BR-U5-14) |
| `PlantedSourceSpec` | `file`, `kind`, `uploader_alias`, `anonymous`, `lectures`, `persona`, `topics`, `required_facts: list[RequiredFact]` | Drives generation and the fact check (BR-U5-14.2 to 14.4) |
| `RequiredFact` | `statement`, `must_contain` | A fact the note must state; `must_contain` is the short text the check looks for (for example "0.01") |
| `PlantedConflict` | `id`, `lecture`, `source_a`, `source_b`, `topic`, `value_a`, `value_b` | A factual disagreement planted through the two sources' required facts |
| `PlantedContradiction` | `lecture`, `instructor_file`, `note_file`, `topic` | One note contradicting the instructor material |
| `ChatProbe` | `question`, `expect: covered | not_covered` | Fixed chat questions; at least two are `not_covered` |
| `ItemResult` | `item_id`, `kind`, `found: bool`, `detail` | One line of the report |
| `EvaluationReport` | `run_at`, `model`, `item_results`, `gap_precision`, `citation_validity`, `chat_results`, `timings` | Written to `reports/evaluation-<date>.md` (BR-U5-15) |

---

## 4. Relationships

```
User 1 ── * ChatThread * ── 1 Course
ChatThread 1 ── * ChatMessage
ChatMessage (answer) ── cited_source_ids ──> Source (U2), labels via present_source
CoverageRow <── Lecture (U1), SourceLectureTag + Source (U2), Endorsement (U3), Conflict (U3), find_coverage_gaps (U4)
EndorsementCandidate <── Source (U2, kind student_note, indexed), Endorsement (U3), Source.weight (U3)
AnalysisSummary <── Job + JobEvent (U1), Conflict (U3, created by compare_passages)
Generated note files <── generate_planted_set.py (once) <── PlantedManifest personas and required facts
EvaluationReport <── scratch database built from PlantedManifest and the committed note files
```

### Text alternative

A user has many chat threads per course; each thread has many messages. An answer message points to the sources it cites by ID. Coverage rows are computed from lectures, lecture tags, sources, endorsements, conflicts and U4's gap rules. Endorsement candidates come from indexed, unendorsed student notes ordered by weight. Analysis summaries come from U1 job records and the conflicts U3 stores. The planted notes are generated once from the manifest's personas and required facts, reviewed and committed; the evaluation report comes from a scratch database loaded from the manifest and those committed files.
