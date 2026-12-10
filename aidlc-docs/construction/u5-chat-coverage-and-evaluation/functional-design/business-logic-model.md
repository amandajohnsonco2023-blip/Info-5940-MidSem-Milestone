# U5 Chat, Coverage and Evaluation: Business Logic Model

**Stage**: CONSTRUCTION - Functional Design (unit U5)
**Inputs**: `business-rules.md`, `domain-entities.md`, U1-U4 service interfaces (`code-summary.md` of each unit)

Services follow the approved layering (AD-8): routes handle HTTP only; `ChatService` and `CoverageService` hold the logic and take a SQLModel `Session`; pure modules hold the rules that the property tests target.

---

## 1. Pure Modules (no database, no model)

| Module | Functions | Rules |
|---|---|---|
| `app/chat/outcome.py` | `decide_answer(cited: CitedOutput) -> ChatAnswer` (keeps cited blocks and one "not covered" line, numbers citations, picks the outcome); `number_citations(blocks) -> (body, source_ids)` | BR-U5-3.2 to 3.5 |
| `app/chat/history.py` | `history_for_model(exchanges, keep=3) -> list[ChatHistoryItem]`; `strip_citation_numbers(text)` | BR-U5-4 |
| `app/chat/titles.py` | `thread_title(question) -> str`; `check_question(text) -> str` (raises `ValidationFailed` with the message) | BR-U5-6.1, BR-U5-1.5 |
| `app/coverage/rows.py` | `build_rows(lectures, note_counts, endorsed_counts, conflict_counts, thin_threshold) -> list[CoverageRow]`; `pick_candidates(sources, limit=10)` | BR-U5-8.3 to 8.5, BR-U5-9.1, 9.2 |
| `app/coverage/analysis_plan.py` | `encode_retry(ids)`, `decode_retry(text)`; `should_skip(source_count)`; `summarize(lectures, events)` | BR-U5-10.4, BR-U5-12.3, 12.4 |
| `app/evaluation/matching.py` | `match_gaps`, `match_conflict`, `match_contradiction`, `citation_validity`, `match_probe` | BR-U5-15.2 to 15.6 |
| `app/evaluation/manifest.py` | `load_manifest(path) -> PlantedManifest` (validates) | BR-U5-14.2, 14.6 |
| `app/evaluation/generation.py` | `note_prompt(course, spec) -> (system, user)`; `missing_facts(text, spec) -> list[str]` | BR-U5-14.3, 14.4 |

---

## 2. Flow: Ask a Question (US-10.1, US-10.2)

```
POST /courses/{id}/chat/ask   form: question, thread_id (optional)
  require_member -> CourseContext
  ChatService.ask(ctx, thread_id, question)
    1. check_question(question)                       -> 422 partial with message, text kept (BR-U5-1.5)
    2. thread = own thread or None                     -> 404 if not the viewer's (BR-U5-7.2)
    3. history = history_for_model(last exchanges)     (BR-U5-4)
    4. tool_ctx = ToolContext(acting_context(course), whole course, has_schedule, lecture_labels)
    5. output = AgentRunner(registry).run(CHAT_PROFILE, tool_ctx, message(history, question), no-op progress)
         model errors -> ChatUnavailable               (BR-U5-5.2)
         AgentStopped -> ChatUnavailable               (BR-U5-5.4)
    6. cited = CitationValidator().validate(output.text, output.run.retrieved_sources())
    7. answer = decide_answer(cited)                   (BR-U5-3.2 to 3.4)
    8. one transaction: create thread if new (title = thread_title(question)),
       add question + answer messages, set last_activity_at   (BR-U5-5.1)
  -> HTMX swaps in the new exchange; the box is cleared; thread list updated
  ChatUnavailable -> HTMX error partial with Retry; the box keeps the question; nothing saved
```

**Notes**
- Step 5 passes a no-op progress callback: chat shows only a loading indicator (AD-15).
- Step 6 uses the passages retrieved in this run only, so an earlier answer in the history can never be cited (BR-U5-4.2).
- The final-turn instruction comes from the profile (BR-U5-5.3), which needs the U4 change listed in section 7.

## 3. Flow: Open Chat and Threads (US-10.3)

```
GET /courses/{id}/chat                      -> most recent own thread, or empty conversation (BR-U5-6.3)
GET /courses/{id}/chat/new                  -> empty conversation, thread list unchanged
GET /courses/{id}/chat/threads/{thread_id}  -> ChatService.get_thread(ctx, thread_id): 404 unless owner
  ChatThreadView: messages in position order; for each answer, citation views built now:
    present_source(source, viewer role) for each cited_source_id, or "(removed note)" (BR-U5-3.6)
    trust badges from TrustService.trust_summaries(ctx, source_ids)
    body rendered with render_markdown (BR-U5-3.7)
```

## 4. Flow: Coverage View (US-9.1, US-9.3)

```
GET /courses/{id}/coverage   require_course_instructor (students 403)
  CoverageService.coverage_view(ctx)
    outline = CourseStructureService.get_outline(course)
    if no schedule: rows = [], no-schedule message, no Analyze button       (BR-U5-8.6)
    else:
      note_counts     = SourceService.list_lecture_counts(course)          (tagged student notes, instructor material)
      endorsed_counts = endorsed tagged student notes per lecture          (one grouped query)
      conflict_counts = open / resolved conflicts per lecture, and unassigned (one grouped query)
      rows = build_rows(...) using find_coverage_gaps for the status      (BR-U5-8.3 to 8.5)
      untagged = student notes with no tag                                 (BR-U5-8.7)
    candidates = pick_candidates(indexed unendorsed student notes)        (BR-U5-9)
    analysis panel = active course_analysis job, or summary of the last one (BR-U5-11.4)
```

```
POST /courses/{id}/coverage/candidates/{source_id}/endorse   require_course_instructor
  TrustService.set_endorsement(ctx, source_id, True)      (U3 rules; weight recomputed)
  -> refreshed candidates partial                          (BR-U5-9.4)
```

## 5. Flow: Analyze Course and Retry (US-9.2)

```
POST /courses/{id}/coverage/analyze      (optional form field retry_job_id)
  require_course_instructor; course must have a schedule (else 422)
  lectures = all lectures in outline order, or decode_retry(job.result_ref) for a retry (BR-U5-12.4)
  JobService.create(course, requester, course_analysis)   -> already running: show its progress (BR-U5-10.1)
  JobRunner.start(background, job, work)
  -> progress panel polled with HTMX

work(session, job_id):
  for k, lecture in enumerate(lectures, 1):
    if should_skip(indexed sources in scope):              (BR-U5-10.3, 10.4)
      add_event("Skipped Lecture n: fewer than two sources"); continue
    add_event("Analyzing Lecture k of N: title")
    tool_ctx = ToolContext(acting, scope_lecture_ids=(lecture.id,), ...)
    try: AgentRunner.run(ANALYZE_COURSE_PROFILE, tool_ctx, lecture message, add_event)
         -> analyzed (or analyzed_at_limit on AgentStopped)  (BR-U5-10.6)
    except model error:
         fail(job, ANALYSIS_STOPPED, result_ref=encode_retry(this and later lectures))  (BR-U5-12.1 to 12.3)
         return
  succeed(job); add_event(ANALYSIS_DONE)                   (BR-U5-11.1)
```

Conflicts and agreement records are written by U3's `ConflictService.compare` inside the `compare_passages` tool; analysis code writes only job events (BR-U5-10.5).

## 6a. Flow: Generate the Planted Set (once)

```
uv run python scripts/generate_planted_set.py [--regenerate FILE ...] [--check]
  1. read .env; no GEMINI_API_KEY -> EVAL_NO_KEY, exit 1 (not needed for --check)
  2. load_manifest (validate personas, lectures, conflicts)          (BR-U5-14.6)
  3. for each source spec:
       file exists and not in --regenerate -> skip
       (system, user) = note_prompt(course, spec); text = GeminiClient.generate(...)
       write notes/<file>
  4. for each file: missing_facts(text, spec) -> any missing: GEN_MISSING_FACT, exit 1   (BR-U5-14.4)
  5. print the files written and checked
team: read, edit if needed, rerun --check, commit the files                   (BR-U5-14.5)
```

## 6. Flow: Evaluation Run (NFR-5)

```
uv run python scripts/evaluate.py [--manifest tests/fixtures/planted_set/manifest.toml]
  1. read .env; no GEMINI_API_KEY -> EVAL_NO_KEY, exit 1          (BR-U5-15.1)
  2. load_manifest (validate; every file exists and passes the fact check) -> invalid: message, exit 1   (BR-U5-14.6)
  3. scratch database in a temp folder; create tables; seed instructor + student accounts
  4. create course; replace_structure(outline, exams); upload sources; index with GeminiClient
  5. run Analyze course (BR-U5-10/11) and time it
  6. generate one exam guide over the planted lectures (U4 GuideService) and time it
  7. ask every chat probe in a fresh thread (ChatService.ask) and time it
  8. match results (section 1) -> EvaluationReport
  9. write reports/evaluation-<date>.md; print the summary; exit 0   (BR-U5-15.7)
```

## 7. Changes Outside U5 (for the owners' review in the pull request)

| Unit | File | Change | Rule |
|---|---|---|---|
| U4 (Ram Vaidya) | `app/agent/profiles.py`, `app/agent/runner.py` | `AgentProfile.final_turn_instruction` (default: today's guide wording); runner uses it; chat profile gets the chat wording | BR-U5-5.3 |
| U4 | `app/agent/prompts.py` | Replace the `CHAT_SYSTEM_PROMPT` and `ANALYZE_SYSTEM_PROMPT` placeholders | BR-U5-2, BR-U5-10.7 |
| U1 (Amanda Johnson) | `app/jobs/services.py` | `JobService.fail(job_id, user_message, result_ref=None)` | BR-U5-12.3 |
| U1 | `app/templates/base.html` (course navigation; corrected from `course.html` at Code Generation planning) | "Chat" link for members; "Coverage" link for course instructors | BR-U5-1.1, BR-U5-8.1 |

**Carry-back after U5 Code Generation (CQ3: A):** new decision in `requirements.md` section 5 for the model-generated planted set; update NFR-5 ("real notes") and Vision.md (success-metrics paragraph and the "Not enough real notes" risk) (BR-U5-14.7).

## 8. Story Traceability

| Story | Flows | Rules |
|---|---|---|
| US-10.1 Ask a question and get a cited answer (Must) | 2, 3 | BR-U5-1, 2, 3, 5 |
| US-10.2 Told plainly when not covered (Must) | 2 | BR-U5-2.5, 2.6, 3.3, 3.4 |
| US-10.3 Private chat history (Should) | 3 | BR-U5-6, 7 |
| US-9.1 Coverage per lecture (Must) | 4 | BR-U5-8 |
| US-9.2 Analyze the course (Should) | 5 | BR-U5-10, 11, 12 |
| US-9.3 Notes worth endorsing (Could) | 4 | BR-U5-9 |
| US-8.2 contribution: entry point to Resolve | 4 | BR-U5-8.4 |
| CP5 and NFR-5 evaluation | 6, 6a | BR-U5-14, 15, 16 |
