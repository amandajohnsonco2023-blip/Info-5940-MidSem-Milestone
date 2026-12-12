# U4 Agent Core and Study Guides: Business Logic Model

**Stage**: CONSTRUCTION - Functional Design (U4)
**Inputs**: plan answers Q1-Q24 and clarifications 1-4, `services.md` (Flows C and F), `component-methods.md` (C10, C12, C13), U1-U3 code on `unit/u3-trust-and-retrieval` at `f1b07f4`
**Related**: [`domain-entities.md`](domain-entities.md), [`business-rules.md`](business-rules.md), [`frontend-components.md`](frontend-components.md)

Rule IDs (BR-U4-x.y) refer to `business-rules.md`.

---

## 1. Interface Changes from Application Design

| Application Design | Functional Design | Why |
|---|---|---|
| `ToolContext(course_id, viewer_role, session, scope_lecture_ids)` | `ToolContext(course, acting_viewer, session, model, clock, scope_lecture_ids, run)` | Tools need the model client and clock for U3 calls, and the run state for citation checks; the viewer is always the acting student (BR-U4-2.2) |
| `AgentOutput(text, retrieved_passage_ids, steps, stopped_reason)` | `AgentOutput(text, stop_reason, run)` | `run` carries retrieved passages, conflicts and gaps for assembly |
| `CitationValidator.validate(text, retrieved)` | `validate(text, retrieved, allowed_conflicts) -> CitedOutput` | Disagreement markers are checked by the same pass (BR-U4-4.3) |
| `AgentProfile(name, system_prompt, allowed_tools, max_steps, max_tool_calls)` | adds `final_turn_on_cap` | Q1: A |
| `GuideService.start_generation(ctx, scope) -> Job` | `-> GenerationStart` | Already-running and empty-scope outcomes (Q15: A, Q17: A) |
| (none) | `GuideService.delete_version(ctx, version_id)`, `delete_guide(ctx, guide_id)` | Q19: B, clarifications 2-4 |
| `find_coverage_gaps(lectures, note_counts, thin_threshold=2)` | unchanged; threshold from `THIN_THRESHOLD` | Q21: A |

---

## 2. Starting a Guide (US-7.1, US-7.4)

`GuideService.start_generation(ctx, choice)`:

1. Turn the form's `GuideScopeChoice` into U1's `GuideScope` and call `CourseStructureService.lectures_for_scope(course_id, scope)`. A scope error is shown on the form (BR-U4-8.1).
2. Compute the scope key and find or create the `Guide` (commit).
3. If `Guide.active_job_id` names a queued or running job, return `GenerationStart(job_id, already_running=True)` (BR-U4-8.4).
4. Count indexed retrieval candidates for the scope (BR-U3-4.2, BR-U3-4.3). If there are none, compute the coverage report (section 6) and return `GenerationStart(empty_scope=report)`; nothing else changes (BR-U4-8.5).
5. Create a `guide_generation` job (U1 `JobService.create`), set `Guide.active_job_id`, commit, and start the work function with `JobRunner.start(job, work)`. The work function receives the course ID, the requester ID, the scope and the scope key, **not** the guide ID (so clarification 4: A works).
6. Return `GenerationStart(job_id, already_running=False)`. The page shows U1's job progress panel.

---

## 3. Generating (job work function; Flow C)

`GuideService.generate(course_id, requester_id, scope, scope_key, job_id)`:

1. Event "Starting the guide...". Resolve the scope again with `lectures_for_scope` (a refresh may have changed it; an error fails the job, BR-U4-8.8). Build the scope label.
2. Build the `ToolContext`: the course, the acting student viewer (BR-U4-2.2), the scope's lecture IDs (or `None` for whole course) and an empty `RunState`.
3. Write the user message in code: the scope label, the lectures in scope (number and title), and for a whole-course guide the source titles (BR-U4-6.4).
4. `AgentRunner.run(guide_profile, ctx, message, on_progress)` (section 4). `on_progress` adds a job event (BR-U4-11).
5. Event "Checking citations...". If `run.gaps` is empty, compute the coverage report now (BR-U4-7.4).
6. `CitationValidator.validate(text, run.retrieved, found ∪ resolved conflict IDs)` (section 5). `UngroundedOutput` fails the job.
7. Assemble the `GuideDocument` (section 7).
8. Event "Saving the guide...". In one transaction: find the guide by (course, scope key), creating it if it was deleted (BR-U4-8.7); add the `GuideVersion` with the next number and its `GuideCitation` rows; update `updated_at` and `exam_name`; clear `active_job_id`. Commit.
9. `JobService.succeed(job_id, "guide_version:<id>")`.

**On any failure** (model error, `AgentStopped`, `UngroundedOutput`, scope error): roll back, clear `active_job_id` if the guide still exists, `JobService.fail(job_id, "Guide generation failed; try again.")`, and log the reason (BR-U4-8.8). Nothing is saved.

---

## 4. The Agent Loop (C10)

`AgentRunner.run(profile, ctx, user_message, on_progress)`:

```
messages = [user(user_message)]
declarations = registry.declarations(profile.allowed_tools)
system = profile.system_prompt + CONTENT_RULE
loop:
    if run.model_turns == profile.max_steps or run.tool_calls == profile.max_tool_calls:
        break                                            # cap reached (BR-U4-1.4)
    turn = model.generate(messages, declarations, system)  # model errors propagate
    run.model_turns += 1
    if turn.tool_calls:
        messages += model message with the calls (signatures kept, BR-U4-1.2)
        results = []
        for call in turn.tool_calls:
            if run.tool_calls == profile.max_tool_calls:
                results += error(call, "Tool budget used up; write your answer now")
                continue
            run.tool_calls += 1
            outcome = registry.call(call.name, call.arguments, ctx)   # never raises, except
                                                                      # ModelUnavailableError
            if outcome is not an error: on_progress(spec.progress(ctx, args))
            results += outcome
        messages += tool message with results
        continue
    if turn.text: return AgentOutput(turn.text, final_answer, run)
    # empty turn: loop again (BR-U4-1.3)
# cap reached
if not profile.final_turn_on_cap: raise AgentStopped
on_progress("Writing the guide...")
turn = model.generate(messages + [user(FINAL_TURN_INSTRUCTION)], tools=None, system)
# changed by U5 (BR-U5-5.3): the instruction is profile.final_turn_instruction (guides keep FINAL_TURN_INSTRUCTION)
if turn.text: return AgentOutput(turn.text, final_after_cap, run)
raise AgentStopped
```

`ToolRegistry.call(name, raw_args, ctx)`:
1. Unknown or not allowed: tool error "Unknown tool".
2. Validate `raw_args` with the tool's arguments model; on failure, tool error with field names and reasons (no values).
3. Check scope and course rules (BR-U4-2.3).
4. Run the tool. `ValidationFailed`/`NotFound` become tool errors; `ModelUnavailableError` is re-raised; other exceptions roll back, are logged, and become "The tool failed; try a different approach" (BR-U4-2.10).
5. Return the result model dumped to JSON.

---

## 5. Validating Citations (C10)

`CitationValidator.validate(text, retrieved, allowed_conflicts)`:

1. Parse the Markdown into sections and blocks with markdown-it tokens (BR-U4-4.1).
2. For each block: find citation markers; keep the valid ones (ID in `retrieved`), drop the rest; remove all marker text (BR-U4-4.2). A block that is only `[C<id>]` becomes a `disagreement` block if the ID is allowed and not yet placed; other `[C..]` text is removed (BR-U4-4.3).
3. For each section: keep it if it has a valid citation or a disagreement block, else drop it and count it (BR-U4-4.4). Keep parent headings of kept sections.
4. In kept sections, flag each paragraph or list item without a valid marker as `no_source` and count it (BR-U4-4.5).
5. Number sources per section in order of first appearance; set each block's `cites`; build `SectionCitation(number, source_id, passage_ids)` (BR-U4-4.7).
6. If no kept section has a valid citation, raise `UngroundedOutput` (BR-U4-4.6). Return `CitedOutput`.

---

## 6. Coverage Report (`gaps.py`; US-7.3)

1. No schedule: `CoverageReport(available=False)` (BR-U4-7.5).
2. Otherwise: lectures in scope as `(id, "Lecture <n>: <title>")` in lecture order; counts = `SourceService.list_lecture_counts(course_id)[id].notes` (0 when absent); `find_coverage_gaps(lectures, counts, THIN_THRESHOLD)` (BR-U4-7.1 to 7.3).
3. The `find_coverage_gaps` tool returns this report to the model and records it in `run.gaps`; the runner computes it if the tool was never called (BR-U4-7.4).

---

## 7. Assembling a Version (C12)

1. Sections from `CitedOutput`, in the model's order (BR-U4-6.1).
2. For each disagreement block: take the conflict from `run.found_conflicts` or `run.resolved_conflicts` and store a `DisagreementSnapshot` (BR-U4-5.2 to 5.4).
3. Conflicts in the run that were not placed: append to their lecture's section, or to a final "Other disagreements" section (BR-U4-5.5).
4. Add the coverage report and the notes: no endorsements (from `TrustService.course_has_endorsements`), sections left out, uncited lines, stopped early (BR-U4-6.5, BR-U4-6.6).
5. The template renders the parts in the order of BR-U4-6.3.

---

## 8. Viewing a Version (US-7.2, US-7.5)

`GuideService.get_version(ctx, version_id)`:
1. Load the version and its guide; 404 if the guide is in another course (BR-U4-10.1).
2. Collect every source ID used by citations and disagreement supports; load the sources that still exist with their uploaders' names.
3. Label each one with `present_source(source, uploader_name, ctx)` for this reader; missing sources (deleted, or `source_id` NULL) get "(removed note)" and no link (BR-U4-10.2).
4. Load U3 `trust_summaries(ctx, source_ids)` for the badges (BR-U4-10.4).
5. Build `GuideVersionView`: sections with resolved citations, disagreement blocks with resolved supports, coverage, notes, the version list, `can_delete` (course instructors), `can_regenerate` and the blocked reason (BR-U4-8.9), "Generated by" for course instructors (BR-U4-10.3).

`GuideService.list_guides(ctx)`: guides with at least one version, grouped and ordered as in BR-U4-8.10, with `generating` from `active_job_id` (BR-U4-8.4).

---

## 9. Comparing Versions (US-7.5; Could)

`GuideService.compare_versions(ctx, older_id, newer_id)`:
1. Both versions must belong to the same guide in this course, else 404.
2. Key each section by its normalized heading path; build `added`, `removed`, and for matched sections a line diff of their block texts (citation numbers and "No source" flags ignored) (BR-U4-8.11).
3. Return `VersionDiff`.

---

## 10. Deleting (Q19: B; Could)

`GuideService.delete_version(ctx, version_id)` and `delete_guide(ctx, guide_id)`:
1. Course instructors only (403 for students), after the confirm step on the page.
2. Delete the version's citations and the version; if no versions remain, delete the guide. `delete_guide` deletes all versions, their citations and the guide (BR-U4-8.12).
3. A job still running for the guide is not stopped; when it finishes it saves into a re-created guide (BR-U4-8.7).

---

## 11. Deleting a Note (US-4.5; Flow F)

U2 `remove_source_rows(session, source_ids)` gains one U4 step after `remove_trust_rows`: `UPDATE guide_citations SET source_id = NULL WHERE source_id IN (...)` (BR-U4-9.1). Saved guides then show "(removed note)" (section 8, step 3).

---

## 12. Story Traceability

| Story | Where |
|---|---|
| US-7.1 Generate a guide for an exam or range (Must) | Sections 2-4; BR-U4-1, BR-U4-8.1 to 8.8, BR-U4-11 |
| US-7.2 Verify every statement (Must) | Sections 5, 7, 8; BR-U4-2.2, BR-U4-3.5, BR-U4-4, BR-U4-6.5 to 6.7, BR-U4-10 |
| US-7.3 See what nobody covered (Must) | Section 6; BR-U4-7 |
| US-7.4 Topic guide without a schedule (Should) | Sections 2-3; BR-U4-6.1, BR-U4-6.4, BR-U4-7.5 |
| US-7.5 Revisit saved guides and compare (Should; compare Could) | Sections 8-9; BR-U4-8.9 to 8.11 |
| US-8.1 Disagreements in guides (Must; U4 part) | Section 7; BR-U4-5 |
| US-8.2 Resolved conflicts in guides (Should; U4 part) | BR-U4-2.8, BR-U4-5.3 |
| US-4.5 Delete my note (Should; U4 part) | Section 11; BR-U4-9.1, BR-U4-10.2 |
| US-6.2 Agreement scores (Should; U4 part) | BR-U4-2.6, BR-U4-9.4 |
| New: delete a guide or version (Could; to be added to `stories.md` as US-7.6 at carry-back, clarification 2: A) | Section 10; BR-U4-8.12 |
| Provided to U5 | `AgentRunner`, `AgentProfile` (`chat`, `analyze_course`), `ToolContext`, `CitationValidator`, `find_coverage_gaps` |
