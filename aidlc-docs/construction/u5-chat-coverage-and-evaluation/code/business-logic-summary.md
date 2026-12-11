# U5 Chat, Coverage and Evaluation: Business Logic Summary

**Stage**: CONSTRUCTION - Code Generation (unit U5), plan Steps 8 and 14
**Driver**: Anushka Vijay

Markdown summary of the generated business logic. The code itself is at the repository root (`app/chat/`, `app/coverage/`, `app/evaluation/`).

---

## 1. Pure Modules (plan Step 6)

| Module | Public functions and types | Rules |
|---|---|---|
| `app/chat/outcome.py` | `decide_answer(cited) -> ChatAnswer`, `number_citations(blocks)`, `not_covered_answer()`, `AnswerOutcome`, `ChatAnswer`, `NOT_COVERED`, `NOT_COVERED_PREFIX` (re-exported from `app/agent/prompts.py` so the prompt and the check use one string) | BR-U5-3.2 to 3.5 |
| `app/chat/history.py` | `history_for_model(exchanges, keep=3)`, `strip_citation_numbers(text)`, `format_user_message(history, question)`, `CHAT_HISTORY_EXCHANGES`, `HISTORY_HEADER` | BR-U5-4 |
| `app/chat/titles.py` | `check_question(text)` (raises `ValidationFailed({"question": ...})`), `thread_title(question)`, `QUESTION_MAX_CHARS`, `THREAD_TITLE_MAX_CHARS` | BR-U5-1.5, BR-U5-6.1 |
| `app/chat/model_pair.py` | `ChatModelPair(chat, normal)`: `generate` and `generate_structured` to the chat client, `embed` to the normal client | U5-REL-1 |
| `app/coverage/rows.py` | `build_rows(...)`, `pick_candidates(sources, limit=10)`, `is_candidate`, `LectureInfo`, `CoverageRow` (with `status_label`), `CandidateInput`, `CoverageStatus` | BR-U5-8.3 to 8.5, BR-U5-9.1 to 9.2 |
| `app/coverage/analysis_plan.py` | `encode_retry`, `decode_retry`, `should_skip`, `analyzing_message`, `skipped_message`, `done_message`, `stopped_message`, `LectureAnalysis`, `LectureAnalysisStatus` | BR-U5-10.4, 11.1, 12.2 to 12.4 |
| `app/evaluation/manifest.py` | `PlantedManifest` and its parts (Pydantic, cross-field validation), `parse_manifest(text)`, `load_manifest(path)`, `missing_files(manifest, folder)`, `ManifestError` | BR-U5-14.2, 14.6 |
| `app/evaluation/generation.py` | `note_prompt(course, spec) -> (system, user)`, `missing_facts(text, spec)` | BR-U5-14.3, 14.4 |
| `app/evaluation/matching.py` | `match_gaps`, `match_conflict`, `match_contradiction`, `citation_validity`, `match_probe`, `StoredConflict`, `GapMatch`, `ItemResult` | BR-U5-15.2 to 15.6 |

### 1.1 Decisions made while generating (Steps 6-7)

- **Citation numbers come from U4's validator, renumbered by first use.** `CitationValidator` already numbers sources per section; chat answers are one section, so `number_citations` keeps one number per source and renumbers 1..k in order of first use after uncited blocks are removed (P-U5-2).
- **The "not covered" line is recognized by its prefix even if it carries a marker**, and is never part of the body; its text becomes `uncovered_part`.
- **Manifest file names must be under `notes/`** (`notes/<name>.md|.txt`), so a manifest cannot point the scripts at files elsewhere.
- **Manifest consistency checks go further than BR-U5-14.6 listed**, all cheap and offline: each planted conflict's values must appear in its two sources' `must_contain` facts; planted missing and thin lectures must match the tagged student-note counts; the contradiction's instructor file must be instructor material. These catch a broken planted set before any model call.
- `datetime` is imported as `dt` in `rows.py` and `manifest.py` because both have a field named `date`.

## 2. Property-to-Test Map

| Property | Test |
|---|---|
| P-U5-1 Chat outcome | `tests/unit/test_chat_rules.py::test_p_u5_1_outcome` |
| P-U5-2 Citation numbering | `tests/unit/test_chat_rules.py::test_p_u5_2_citation_numbering` |
| P-U5-3 History trimming | `tests/unit/test_chat_rules.py::test_p_u5_3_history_trimming` |
| P-U5-4 Thread title | `tests/unit/test_chat_rules.py::test_p_u5_4_thread_title` |
| P-U5-5 Question limits | `tests/unit/test_chat_rules.py::test_p_u5_5_question_limits` |
| P-U5-6 Coverage rows | `tests/unit/test_coverage_rows.py::test_p_u5_6_rows` |
| P-U5-7 Candidates | `tests/unit/test_coverage_rows.py::test_p_u5_7_candidates` |
| P-U5-8 Retry list | `tests/unit/test_analysis_plan.py::test_p_u5_8_*` (round-trip, partition) |
| P-U5-9 Skip rule | `tests/unit/test_analysis_plan.py::test_p_u5_9_skip_rule` |
| P-U5-10 Evaluation matching | `tests/unit/test_evaluation_rules.py::test_p_u5_10_conflict_matching` |
| P-U5-11 Manifest validation | `tests/unit/test_evaluation_rules.py::test_p_u5_11_*` |
| P-U5-12 Planted-fact check | `tests/unit/test_evaluation_rules.py::test_p_u5_12_*` (invariant, metamorphic) |

Generators are in `tests/strategies.py` (U5 section). All run under the project's Hypothesis profiles (U5-TEST-2).

## 3. Services (plan Steps 9-14)

### 3.1 ChatService (`app/chat/service.py`, C12)

| Method | What it does | Rules |
|---|---|---|
| `list_threads(ctx)`, `latest_thread_id(ctx)` | The reader's own threads, newest activity first | BR-U5-2.1 |
| `get_thread(ctx, thread_id)` | One thread with resolved citations; another user's thread is `NotFound` (404) | BR-U5-2.3, U5-SEC-2 |
| `ask(ctx, thread_id, question)` | Checks the question, sends the last 3 exchanges, runs the chat profile with the time budget, validates citations, saves both messages | BR-U5-1, BR-U5-3 to BR-U5-6 |

- The agent runs with `ChatModelPair`: answers use the one-attempt chat client (30 s timeout); embeddings use the normal client.
- Model failures, a stopped run and missing keys all become `ChatUnavailable` ("The assistant couldn't answer right now. Try again."). Nothing is saved, so the student can resend.
- An answer with no valid citation becomes the "not covered" answer. It is saved like any other answer.
- Saving runs under `run_with_rerun`, so two answers for the same thread take positions one after the other.
- One log line per answer: course, thread, outcome, model turns, tool calls. No question or answer text (U5-SEC-5).

### 3.2 CoverageService (`app/coverage/service.py`, C13)

| Method | What it does | Rules |
|---|---|---|
| `coverage_view(ctx)` | Rows, untagged-note count, unassigned conflicts, candidates, analysis panel | BR-U5-8, BR-U5-9 |
| `candidates(ctx)`, `endorse_candidate(ctx, source_id)` | Up to 10 unendorsed indexed notes by weight; endorsing goes through U3's `TrustService` | BR-U5-9 (Could) |
| `start_analysis(ctx, retry_job_id=None)` | Starts the `course_analysis` job, or returns the running one; a retry runs only the lectures in the failed job's retry list | BR-U5-10.1, BR-U5-12.4, AR2, AR3 |

- Instructor-only. Students get `PermissionDenied`.
- Counts come from grouped queries, so the number of queries stays the same with 5 or 25 lectures (PF2).

### 3.3 Analysis job (`app/coverage/analysis.py`)

- Lectures run in number order. A lecture with fewer than 2 indexed sources in scope is skipped. Scope is the lecture's tagged sources, plus untagged notes, plus website sources.
- Each lecture gets one `analyze_course` agent run, scoped to that lecture. U3's `compare_passages` stores and commits conflicts as they are found (AR1).
- Reaching the cap keeps what was found and marks the lecture "analyzed at limit". This is not a failure.
- An AI service failure raises `AnalysisStopped`. Its `result_ref` is `retry:<ids>` for the failing lecture and every lecture after it. Any other error fails the job with `ANALYSIS_FAILED` and no retry list, so Retry runs the whole course again.

### 3.4 Decisions made while generating (Steps 9-13)

- `CoverageService` takes `thin_threshold` and an optional model and `JobRunner` instead of the whole settings object. The route passes them in (Step 16). This keeps the service testable without settings.
- `start_analysis` takes no background argument. U1's `JobRunner` already runs the work in the background.
- The analysis prompt includes `lecture_id=<id>` so the model can pass it to `compare_passages`.
- Progress messages follow BR-U5-11.1 exactly ("Analyzing Lecture {k} of {N}: {title}", where k counts lectures in this run).

### 3.5 Service tests

| Test file | Covers |
|---|---|
| `tests/services/test_chat.py` | Ask, history, not covered, unavailable, other users' threads, ordering, logging |
| `tests/services/test_chat_stateful.py` | Thread positions stay 1..n with no gaps (stateful property) |
| `tests/services/test_coverage.py` | Rows, conflict counts, students blocked, no schedule, query count with 25 lectures, candidates, skip, success, cap, AI failure at the first, a middle and the last lecture, retry of the rest, other errors, already running |
