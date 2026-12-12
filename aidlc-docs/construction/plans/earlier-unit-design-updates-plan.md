# Earlier-Unit Design Updates Plan

**Stage**: CONSTRUCTION - change request after Build and Test and the final carry-back (PR #19)
**Requested**: 2026-12-12: "update the earlier units' design files that later units made out of date (for example U2's 30 s timeout and U1's failed-job rule, plus the rest listed at the end of the carry-back plan's comparison). Design documents only, no code changes."
**Branch**: `docs/earlier-unit-design-updates` from `main` (`7fd2709`)
**Scope**: the Construction design files of U1-U4 (`functional-design/`, `nfr-requirements/`, `nfr-design/`) where a later unit (U2-U5) or a change request changed the behavior they describe. No application code, tests, Inception documents or other units' files change. Inception was already brought up to date by D15-D19.
**Questions**: `earlier-unit-design-updates-questions.md` (Q1-Q3)
**Status**: plan created 2026-12-12; Q1-Q3 answered A (all recommended) and plan approved 2026-12-12 ("all recommended. plan approved"); diff approved 2026-12-12 ("yes"); all steps done 2026-12-12.

---

## Known items (from `final-carry-back-plan.md`, "Outside this plan's scope")

| # | Earlier unit's file | Stale statement | Changed by | Built |
|---|---|---|---|---|
| K1 | U1 `functional-design/domain-entities.md` (Job `result_ref`) | "set only on `succeeded`" | U5 (BR-U5-12.3) | also kept on a failed Analyze course job (its retry list) |
| K2 | U1 `functional-design/business-rules.md` BR-8.3 | "`succeed` may set a `result_ref`; `fail` must set ... `error_message`" | U5 | `fail(job_id, message, result_ref=None)` |
| K3 | U2 `nfr-requirements/nfr-requirements.md` U2-REL-1 | text-generation timeout **30 s** | U4 (U4-REL-2) | 60 s; embeddings still 20 s |
| K4 | U2 `nfr-requirements/nfr-requirements.md` U2-REL-2 | worst case per call about 1.5 minutes | U4 | about 3 minutes with 60 s; chat's own client uses 1 attempt (U5) |
| K5 | U2 `nfr-requirements/tech-stack-decisions.md` section 2 | `GEMINI_TIMEOUT_SECONDS` default `30` | U4 | `60` |
| K6 | U4 `nfr-requirements/nfr-requirements.md` U4-PERF-5 | provisional `analyze_course` caps 30 steps / 60 tool calls | U5 (U5-PERF-5) | 8 steps / 12 tool calls per lecture; chat 6 / 8 confirmed |

## Candidates to check (from the later units' "modified files" tables)

Each later unit's code summary lists its edits to earlier units' files. Step 2 checks each one against the earlier unit's design files and keeps only those that make a design statement wrong (an added hook that the design already allows is not stale).

| From | Edit to earlier unit's area | Earlier design files to check |
|---|---|---|
| U2 | `logging_setup.py` redaction fix (CD20) | U1 `nfr-design/` (log redaction pattern) |
| U2, U3, U4, U5 | `factory.py` installs later units; `db.py` `MODEL_MODULES`; `base.html` nav links (Notes, Guides, Chat, Coverage) | U1 `functional-design/frontend-components.md`, `business-logic-model.md`, `nfr-design/logical-components.md` |
| U4, U5 | New settings in `config.py` (`THIN_THRESHOLD`, `GUIDE_TIME_BUDGET_SECONDS`, `CHAT_*`); `.gitignore` `reports/` | U1 `nfr-requirements/tech-stack-decisions.md` (settings list), U2 `tech-stack-decisions.md` |
| U3 | `GEMINI_EMBEDDING_DIM` read from `.env` as text (bug fix) | U2 `tech-stack-decisions.md`, `nfr-design/` |
| U3, U4 | `remove_source_rows` extended (`remove_trust_rows`, `clear_guide_citations`); upload sets `initial_weight` | U2 `functional-design/business-rules.md` BR-U2-7, BR-U2-8, `business-logic-model.md`, `domain-entities.md` (`Source.weight`) |
| U5 | `GeminiClient(..., attempts=)`; `build_chat_model_client` | U2 `nfr-design/logical-components.md`, `nfr-design-patterns.md` (C9) |
| U5 | Chat and analyze prompts filled in; `chat_profile(time_budget)`; per-profile final-turn instruction; `ANALYZE_CAPS` | U4 `functional-design/business-rules.md`, `business-logic-model.md`, `nfr-design/` |
| UI polish | `app.css`, `base.html` light theme | U1 `tech-stack-decisions.md` 3.6 (already updated by the change request; confirm only), U1 `frontend-components.md` |

U3's design files are expected to need nothing: U4 and U5 did not change U3 files (confirmed in the carry-back), except one spacing rule in `app.css`.

## Steps

- [x] **Step 1: Log and set up.** Log the request in `audit.md` (raw input, ISO timestamp, appended); record the change request in `aidlc-state.md`; create this plan and the questions file on the new branch.
- [x] **Step 2: Confirm each item.** For K1-K6 and every candidate row, read the earlier unit's design file and the code on `main` that the later unit changed, and record in "Findings" below: **Stale** (quote the statement, the built behavior and the source) or **Still true**. The code is read only to confirm the built value.
- [x] **Step 3: Draft the edits** in the style chosen in Q1, only in the files and statements marked Stale. Nothing else in those files is reworded.
- [x] **Step 4: Show the diff for approval** before saving (`git diff` of the drafted files). No file is written to the branch before approval: the drafts are prepared in the scratch area and copied in after approval.
- [x] **Step 5: Save and check.** Copy the approved edits in; check that only the planned design files, this plan, `audit.md` and `aidlc-state.md` changed and that no code, test or Inception file is in the diff; check Markdown tables keep their column counts.
- [x] **Step 6: Log and deliver.** Tick this plan's boxes; log the approval and the changes in `audit.md`; update `aidlc-state.md`; commit on `docs/earlier-unit-design-updates`, push, and open a pull request (documents only).

## Findings

Checked against the code on `main` (`7fd2709`). Each Stale row is changed in the style chosen in Q1 (built value plus an inline marker naming the later unit and its rule).

| # | File | Result | Change |
|---|---|---|---|
| K1 | U1 `functional-design/domain-entities.md` Job `result_ref` | **Stale** | also set on `failed` (U5, BR-U5-12.3; `app/jobs/runner.py`) |
| K2 | U1 `functional-design/business-rules.md` BR-8.3 | **Stale** | `fail` may set a `result_ref` (U5) |
| F1 | U1 `functional-design/business-logic-model.md` JobRunner step 5 | **Stale** | failed job keeps the error's `result_ref` (U5) |
| F2 | U1 `functional-design/frontend-components.md` `base.html` course nav | **Stale** | built row Outline, Notes, Guides, Chat, Upload, Coverage, Settings; `aria-current` (U2, U4, U5, UI polish) |
| F3 | U1 `nfr-design/nfr-design-patterns.md` T1 `create_app` | **Stale** | U2 and U5 test seams |
| F4 | U1 `nfr-design/logical-components.md` L1 Settings | **Stale** | settings added by U2, U4, U5 |
| F5 | U1 `nfr-design/logical-components.md` L3 `create_app` | **Stale** | seams and each unit's `install(app)` |
| F6 | U1 `nfr-requirements/tech-stack-decisions.md` 3.4 `.gitignore` | **Stale** | `reports/` (U5) |
| K3 | U2 `nfr-requirements/nfr-requirements.md` U2-REL-1 | **Stale** | 60 s (U4, U4-REL-2) |
| K4 | U2 `nfr-requirements/nfr-requirements.md` U2-REL-2 | **Stale** | worst case about 3 minutes; chat client 1 attempt (U5) |
| K5 | U2 `nfr-requirements/tech-stack-decisions.md` `GEMINI_TIMEOUT_SECONDS` | **Stale** | `60` (U4) |
| F7 | U2 `nfr-requirements/tech-stack-decisions.md` `MAX_ATTEMPTS` | **Stale** | default of `attempts=`; chat uses 1 (U5) |
| F8 | U2 `functional-design/domain-entities.md` `Source.weight` | **Stale** | upload sets `initial_weight(kind)` (U3, BR-U3-9.2) |
| F9 | U2 `nfr-design/logical-components.md` model client lifetime | **Stale** | second chat client on `app.state` (U5) |
| F10 | U2 `nfr-design/nfr-design-patterns.md` UT2 | **Stale** | `attempts=` (U5) |
| K6 | U4 `nfr-requirements/nfr-requirements.md` U4-PERF-5 | **Stale** | analyze 8 / 12 per lecture; chat 6 / 8 confirmed (U5) |
| F11 | U4 `nfr-requirements/nfr-requirements.md` U4-MAINT-4 | **Stale** | U5 also set caps and chat's final turn and budget |
| F12 | U4 `nfr-requirements/tech-stack-decisions.md` `CHAT_CAPS`, `ANALYZE_CAPS` | **Stale** | confirmed / 8 and 12 (U5) |
| F13 | U4 `functional-design/domain-entities.md` `AgentProfile` | **Stale** | `final_turn_instruction` (U5, BR-U5-5.3) |
| F14 | U4 `functional-design/business-logic-model.md` final turn | **Stale** | per-profile instruction (U5) |
| F15 | U4 `functional-design/business-rules.md` BR-U4-3.2 | **Stale** | `chat_profile(time_budget)`, final turn, 15 s budget (U5) |
| F16 | U4 `nfr-design/logical-components.md` `profiles.py`, `prompts.py` | **Stale** | `chat_profile`; placeholders filled (U5) |

**Still true (no change):** U1 S4 log redaction (already records U2's CD20 fix); U1 `GEMINI_API_KEY` optional; U1 tech-stack 3.6 (already records the UI polish); U2 BR-U2-8.3 (already says U3 and U4 extend the delete step); U2 `GEMINI_EMBEDDING_DIM` (U3's fix changed parsing only); U2 `call_with_retries(attempts=3)` (still the default); U4 BR-U4-3.3 (`analyze_course` still has no final turn). U3's design files: no later-unit change (U5's one `app.css` spacing rule is not in a design statement).

Step 5 check (2026-12-12): only the 18 planned design files, this plan, the questions file, `audit.md` and `aidlc-state.md` changed; no code, test or Inception file. Two table rows the column check flags (U4 BR-U4-6.7 and U4-SEC-6, a `|safe` inside backticks) were already on `main` and are not touched.
