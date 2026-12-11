# U4 Agent Core and Study Guides: Business Logic Summary

**Stage**: CONSTRUCTION - Code Generation (U4), plan Steps 4 and 12 (complete)
**Plan**: `construction/plans/u4-agent-core-and-study-guides-code-generation-plan.md`

## 1. Pure Modules (Steps 2-3)

| Module | Public names | Rules |
|---|---|---|
| `app/coverage/gaps.py` | `GapStatus`, `CoverageGap`, `find_coverage_gaps` | BR-U4-7.1 |
| `app/coverage/report.py` | `GapEntry`, `CoverageReport` (`missing`, `thin`, `summary`), `build_report`, `MSG_NO_SCHEDULE` | BR-U4-7.2 to 7.5 |
| `app/agent/limits.py` | `Caps`, `guide_caps`, `CHAT_CAPS`, `ANALYZE_CAPS`, `KEEP_RECENT_TOOL_RESULTS`, argument limits, `MAX_TOPICS`, `MAX_SOURCE_TITLES`, `PROGRESS_MAX_CHARS` | U4-PERF-3 to 7, AP1 |
| `app/agent/errors.py` | `AgentStopped`, `UngroundedOutput` | BR-U4-1.5, BR-U4-4.6 |
| `app/agent/progress.py` | stage messages, `retrieving`, `listing`, `lecture_phrase`, `clip` | BR-U4-11 |
| `app/agent/citations.py` | `BlockKind`, `format_marker`, `parse_marker`, `strip_markers`, `tidy`, `parse_blocks`, `lecture_for_path`, `CitedBlock`, `SectionCitation`, `CitedSection`, `CitedOutput`, `CitationValidator` | BR-U4-4 |
| `app/agent/messages.py` | `ToolRecord`, `ToolRound`, `build_messages` | NFR Design AP1 |
| `app/guides/scopes.py` | `GuideScopeKind`, `GuideScopeChoice`, `scope_key`, `scope_from_key`, `scope_label`, `lectures_text` | BR-U4-8.1, 8.10 |
| `app/guides/document.py` | `GuideDocument`, `StoredSection`, `StoredBlock`, `DisagreementSnapshot`, `VersionSnapshot`, `SupportSnapshot` | BR-U4-5.4, 6.2 |

### 1.1 Decisions made while writing the pure modules

- **No `app/guides/enums.py`.** The enums live with the code that owns them:
  - `BlockKind` is in `app/agent/citations.py`, because the agent core may not import guide code.
  - `GuideScopeKind` is in `scopes.py`.
  - `StopReason` is in `app/agent/context.py` (Step 5).
- **`CoverageReport` is in `app/coverage/report.py`** rather than in the guide document, so the `find_coverage_gaps` tool and U5 can use it without importing guide code. It carries lecture numbers, so the guide can show "Lecture 4: Trees".
- **Citation-validator details** (all within BR-U4-4):
  - A line that holds only markers, such as `[P3]` under a paragraph, adds its citations to the line above, so they aren't lost.
  - Markers in headings are removed and not counted.
  - Code blocks keep their layout.
  - A parent heading whose own content was dropped is kept as a heading when a section under it is kept. Its dropped content still counts in `dropped_sections`.
  - Marker removal repeats until no marker is left, so removing one can't leave a new one behind (`[[P1]P2]`).
- **`build_messages`** rebuilds only tool messages. Model messages are passed through as the same objects.

## 2. Agent Core, Tools and Guide Services (Steps 5-11)

| Module | Public names | Rules |
|---|---|---|
| `app/agent/context.py` | `ActingUser`, `acting_context`, `StopReason`, `RunState`, `ToolContext`, `AgentOutput` | BR-U4-2.2, 2.3; AS1 |
| `app/agent/registry.py` | `ToolSpec`, `ToolOutcome`, `ToolError`, `ToolRegistry` (`declarations`, `call`), `describe_errors`, `MSG_UNKNOWN_TOOL`, `MSG_TOOL_FAILED`, `MSG_BUDGET_USED` | BR-U4-2.1, 2.10; AR4; AS5 |
| `app/agent/runner.py` | `AgentRunner.run(profile, ctx, user_message, on_progress)` | BR-U4-1; AR5, AP1, AP2, AS5 |
| `app/agent/profiles.py`, `prompts.py` | `AgentProfile`, `guide_profile`, `CHAT_PROFILE`, `ANALYZE_COURSE_PROFILE`, `GUIDE_SYSTEM_PROMPT`, `FINAL_TURN_INSTRUCTION` | BR-U4-3 |
| `app/agent/tools/` | `build_registry`, `ALL_SPECS`, `TOOL_NAMES`; `course.py`, `retrieval.py`, `conflicts.py`, `coverage.py` (`compute_coverage`) | BR-U4-2.4 to 2.11 |
| `app/guides/models.py` | `Guide`, `GuideVersion`, `GuideCitation` | domain-entities 2; AP3 |
| `app/guides/assembly.py` | `snapshot_from_view`, `snapshot_from_resolved`, `run_snapshots`, `assemble`, `guide_notes`, note texts | BR-U4-5, 6 |
| `app/guides/compare.py` | `compare_documents`, `section_key` | BR-U4-8.11 |
| `app/guides/views.py` | `GenerationStart`, `GuideSummary`, `GuideGroup`, `GuideVersionView`, `SectionView`, `BlockView`, `ResolvedCitation`, `DisagreementView`, `VersionDiff`, `REMOVED_NOTE` | domain-entities 3.6 |
| `app/guides/service.py` | `GuideService`: `start_generation`, `regenerate`, `generate` (job work), `list_guides`, `get_version`, `latest_version_id`, `version_guide_id`, `regenerate_problem`, `compare_versions`, `version_refs`, `delete_version`, `delete_guide` | BR-U4-8, 10 |
| `app/guides/cleanup.py` | `clear_guide_citations` | BR-U4-9.1 |

### 2.1 Decisions made in Steps 5-11

- **Version numbers** use a counter on the guide, `Guide.last_version_number`, so a deleted latest version's number is never reused (BR-U4-8.6). A guide deleted and created again starts at 1; it is a new guide with a new ID.
- **Empty scope** is checked before the guide row is created, so an empty scope leaves nothing behind (BR-U4-8.5). The check reuses U3's `RetrievalService._candidates`, so it counts exactly what a search would see.
- **Progress for a job, not a guide.** The progress URL carries the job ID (`.../guides/{guide_id}/progress?job=N`). The guide may be deleted and created again during a run (BR-U4-8.7), so the redirect on success looks up the new version's guide.
- **Search progress names the scope.** When the model searches without naming lectures, the message names the scope's lectures, for example "Retrieving notes for Lectures 1-3...".
- **Labels on resolved conflicts.** "Resolved by course staff" is always the first label of the chosen version, and only of that version.
- **The user message lists lecture IDs.** Each lecture in the code-written message reads "Lecture N: Title (ID k)", inside a `source_text` block, so the model can pass lecture IDs to tools without guessing.
- **Job events.** Before each event the work function rolls back its session, because U1's `add_event` refuses to run with pending changes and every tool has already ended its own transaction.
- **The acting user** gained `display_name` and `is_instructor` fields (both inert), so any U2 or U3 code that reads them works with it.
- **After the live CP4 check** (findings 1-4 in `audit.md`): the citation validator reads a disagreement marker written directly under a line, or as a bare or escaped ID (BR-U4-4.3); `compare_passages` fills in the lecture the compared passages share when the model gives none (BR-U4-2.6); the guide prompt asks for `lecture_id`, a blank line around each disagreement marker, and plain-text formulas instead of LaTeX.
- **Lists in the view.** Consecutive list items are grouped into one list block for rendering. Nesting is shown by indentation.

## 3. Property-to-Test Map

| Property (business-rules 13) | Category | Test |
|---|---|---|
| 13.1 gaps equal a brute-force reference | Oracle | `tests/unit/test_coverage_gaps.py::test_matches_reference` |
| 13.1 missing/thin/absent rules | Invariant | `test_status_rules` |
| 13.1 output is a subsequence | Invariant | `test_output_is_a_subsequence` |
| 13.1 raising the threshold never removes a gap | Invariant | `test_raising_the_threshold_never_removes_a_gap` |
| 13.1 more notes never add a gap | Invariant | `test_more_notes_never_add_a_gap` |
| 13.1 threshold below 1 raises | Invariant | `test_threshold_below_one_raises` |
| 13.2 marker format/parse | Round-trip | `tests/unit/test_citations.py::test_marker_round_trip` |
| 13.3 progress messages 1-200 characters | Invariant | `tests/unit/test_agent_rules.py::test_progress_messages_are_short` |
| 13.4 only retrieved IDs survive | Invariant | `test_citations.py::test_only_retrieved_ids_survive` |
| 13.4 no marker text remains | Invariant | `test_no_marker_text_remains` |
| 13.4 invalid markers change nothing | Invariant | `test_invalid_markers_change_nothing` |
| 13.4 kept sections and counts | Oracle | `test_kept_sections_match_oracle` |
| 13.4 numbering 1..n in first-appearance order | Invariant | `test_numbers_are_contiguous_in_first_appearance_order` |
| 13.4 adding a valid marker never drops a section | Invariant | `test_adding_a_valid_marker_never_drops_a_section` |
| 13.4 each conflict placed at most once | Invariant | `test_each_conflict_placed_at_most_once` |
| 13.4 a blank line before a disagreement marker changes nothing (CP4 finding) | Invariant | `test_citations.py::test_a_blank_line_before_a_disagreement_marker_changes_nothing` |
| 13.5 scope key | Round-trip | `tests/unit/test_guide_rules.py::test_scope_key_round_trip` |
| AP1 trimming | Invariant | `test_agent_rules.py::test_trimming_property` |
| 13.2 tool arguments round-trip and match the declared schema | Round-trip, Invariant | `tests/services/test_agent_tools.py::test_arguments_round_trip_and_match_the_declared_schema` |
| 13.2 tool results round-trip | Round-trip | `test_agent_tools.py::test_results_round_trip` |
| 13.2 `ToolRegistry.call` never raises for any raw arguments | Invariant | `test_agent_tools.py::test_call_never_raises` |
| 13.3 the loop is bounded and ends in text, `AgentStopped` or the model error | Invariant | `tests/services/test_agent_runner.py::test_loop_is_bounded` |
| 13.5 each run conflict appears exactly once; section order kept | Invariant | `tests/unit/test_guide_assembly.py::test_each_conflict_appears_once_and_order_is_kept` |
| 13.5 `compare(v, v)` is empty | Invariant | `test_guide_assembly.py::test_compare_with_itself_is_empty` |
| 13.5 added and removed are symmetric | Invariant | `test_guide_assembly.py::test_added_and_removed_are_symmetric` |
| 13.5 version numbers only grow and are never reused | Stateful | `tests/services/test_guides_stateful.py::TestVersionNumbers` |

The citation-validator properties use 500 examples when `HYPOTHESIS_PROFILE=ci` (U4-TEST-4). The generators are in `tests/strategies.py`: `lecture_counts`, `guide_scopes`, `citation_cases` (with `CitationCase.render(include_invalid)`) and `tool_histories`.
