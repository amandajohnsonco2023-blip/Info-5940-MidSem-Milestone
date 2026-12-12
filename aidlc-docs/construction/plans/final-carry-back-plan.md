# Final Carry-Back Plan: U1-U5 Design Files to Requirements and User Stories

**Stage**: CONSTRUCTION - change request after Build and Test (final project Step 4: "review each unit's final design files and propagate any changes back up the chain to requirements and user stories. Make a plan for how to do this step by step before executing.")
**Requested**: 2026-12-12, after all five units, Build and Test (PR #15), the U3 carry-back (PR #16), the UI polish change request (PR #17) and the state cleanup (PR #18) were merged into `main`
**Branch**: `docs/final-carry-back` from `main` (`5abde53`)
**Scope**: documents only. No application code, tests or CI change. Inception documents are changed only where a unit's final design says something different from them.
**Questions**: `construction/plans/final-carry-back-questions.md` (Q1-Q6). Execution starts after they are answered and this plan is approved.
**Status**: plan created 2026-12-12; questions answered (Q1-Q6: A, all recommended) and plan approved as written 2026-12-12 ("all recommended. plan is approved as written"); Steps 2-3 done 2026-12-12; review approved 2026-12-12 ("i approve"); Steps 5-9 done 2026-12-12.

---

## Where each unit stands today

| Unit | Earlier carry-back | What is already in Inception | What this plan must still do |
|---|---|---|---|
| U1 Platform and Access | None (U1 was built before carry-backs started; D11 records only the `seed-demo` command and CI) | No "Built in U1" notes | Full review: FR-1, FR-2, FR-3.4-3.6 (outline storage and page), NFR-1, NFR-2, NFR-6, NFR-7 and the U1 stories (US-1.x, US-2.x, US-3.5) against U1's final design, including later edits to U1 files by U2-U5 and the UI polish (`tech-stack-decisions.md` 3.6) |
| U2 Content Ingestion | D12 (2026-12-08, `u2-content-ingestion-carry-back-plan.md`) | 12 "Built in U2 (D12)" notes; 3 story notes | Re-check: confirm D12 still matches U2's final files, and add anything changed after 2026-12-08 (U3's `GEMINI_EMBEDDING_DIM` fix, U4's timeout change to the model client, other later edits) |
| U3 Trust and Retrieval | D14 (2026-12-11, `u3-trust-and-retrieval-carry-back-plan.md`) | 13 "Built in U3 (D14)" notes; US-8.2 note; application design updated | Re-check only: D14 was made from the final merged files; confirm nothing changed after it (UI polish) |
| U4 Agent Core and Study Guides | Partial (Code Generation Step 20): FR-7.3 and US-7.2 citation rule, new story US-7.6, `component-methods.md` | No decision row and no "Built in U4" notes | Full review: FR-7.1-FR-7.7, FR-8.3, NFR-3 (guide time), NFR-4 (agent reliability) and US-7.1-US-7.6, US-8.1 against U4's final design (Functional Design, NFR Requirements, NFR Design, code summary) |
| U5 Chat, Coverage and Evaluation | D13 (2026-12-10) covers NFR-3, NFR-4, NFR-5 only | 3 "Built in U5 (D13)" notes, all on NFRs | Full review of the functional side: FR-9.1-FR-9.3, FR-10 and the U5 stories (coverage, Analyze course, chat, evaluation); re-check the D13 notes |

Change requests after the units: the UI polish (PR #17) is checked under U1, because it changed U1's `app.css`, `base.html` and `tech-stack-decisions.md` 3.6. Build and Test changed no design file; its results are checked against NFR-5.

## Steps

- [x] **Step 1: Log and set up.** Log the request in `audit.md` (raw input, ISO timestamp, appended), record this change request in `aidlc-state.md`, create this plan and the questions file. *(Done while planning; ticked when the plan is approved.)*
- [x] **Step 2: Gather each unit's final decisions.** For U1-U5, in build order, read the unit's final design files on `main`:
  - `functional-design/` (`domain-entities.md`, `business-rules.md`, `business-logic-model.md`, `frontend-components.md`) and the answers in that unit's plan and clarification files
  - `nfr-requirements/` and `nfr-design/` where the unit has them (not U3)
  - `code/code-summary.md` and `code/business-logic-summary.md` (and `web-and-frontend-summary.md` for U1 and U2), especially the "decisions made during code generation" sections, and each later unit's list of edits to earlier units' files

  The code is read only where a design file and a code summary disagree, to find out which one is right. Output: one list per unit of decisions that touch a requirement, an assumption or a story, each with its source.
- [x] **Step 3: Compare and record.** For each unit, add a section to "Comparison" below with one row per requirement, assumption and story criterion that the unit owns (owner from `unit-of-work-story-map.md` and `unit-of-work.md`), marked:
  - **Matches**: with the evidence
  - **Already carried back**: the D12, D13, D14 or U4 Step 20 note is present and still true
  - **Differs**: what the Inception document says, what was built, and the source
  - **Stale note**: an earlier carry-back note that a later unit or change request made wrong

  Where a requirement is shared between units (for example FR-8.3 by U3 and U4, FR-8.4 by U3 and U5, US-2.1 by U1 and U2), each unit judges only its own part and names the other owner.
- [x] **Step 4: Review gate (see Q5).** Present the Comparison tables and the proposed list of changes to the team before any Inception document is edited.
- [x] **Step 5: Update `requirements.md`.** For each **Differs** and **Stale note** row, add or correct a short "*Built in Ux (Dnn):*" note under that requirement, in the style of D12-D14: plain language, one or two sentences, no code names unless needed. Leave matching requirements unchanged. Add decision rows as chosen in Q2, after D14, naming what was carried back, the sources and the other documents affected.
- [x] **Step 6: Update `stories.md` only where an acceptance criterion changed.** Add a "*Built in Ux:*" line under a story only if what a tester would check is different from what the story says. Add a new story only if a unit built a user-facing feature that no story covers (as U4 did with US-7.6), and then also update the traceability table in `stories.md` and `unit-of-work-story-map.md`. Stories that still hold are listed as unchanged in the Comparison section.
- [x] **Step 7: Check the other upstream documents.** As chosen in Q3 and Q4: `Vision.md`, `TechnicalEnvironment.md`, `personas.md`, and application design (`components.md`, `component-methods.md`, `application-design.md`, `unit-of-work.md`). Change a statement only if it is now wrong, and record the decision for each document either way.
- [x] **Step 8: Consistency check.** Every new note names an existing decision row and every decision row names its sources; story IDs and requirement IDs referenced in notes exist; no two notes on one requirement contradict each other; Markdown tables keep their column counts; no application code or test file is in the diff (`git diff --stat main`).
- [x] **Step 9: Log and deliver.** Tick this plan's boxes as each step is done; log the approval and the changes in `audit.md`; update `aidlc-state.md`; commit on `docs/final-carry-back` and open a pull request (documents only, so no new tests; anyone may rerun `uv run pytest -q` as a check).

## Comparison

Method: one read-only review per unit of its final design files (functional design, NFR requirements, NFR design, code summaries and plan answers) against `requirements.md`, `stories.md` and the unit map; code read only where a design file and a code summary disagreed. Every **Differs** and **Stale note** row below was spot-checked against the cited code or file on `main` (`5abde53`). "Matches" and "Already carried back" rows are listed by ID only.

Proposed decision rows (Q2: A): **D15** U1, **D16** U2 (changes after D12), **D17** U4, **D18** U5 functional side, **D19** corrections to D12-D14 notes made wrong by later units. U3 has no new changes, so no row.

### U1 Platform and Access (full review)

Matches: section 2 roles, FR-2.3, FR-2.4, FR-3.6, FR-7.1 (U1 part), NFR-1 (libraries go in D15), NFR-4 (U1 part), NFR-5 (D11 covers CI). Already carried back: US-2.1 note (U1 Q11: A).

| Item | Result | Inception says / built | Source |
|---|---|---|---|
| FR-1.1 | **Differs** | Email, name, password. Built: emails trimmed and lowercased (case-insensitive); name 1-50 chars; password 8-72 UTF-8 bytes, longer refused, not cut; signed in after sign-up | BR-1.1, BR-2.1, BR-2.5; FD Q1, Q2 |
| FR-1.2 | **Differs** | bcrypt, signed cookie, log out. Built: session lasts 7 days from login, not extended by activity; no login-attempt limit; no password change | BR-2.7 to 2.10, 2.18; U1-SEC-13 |
| FR-1.3 | **Differs** | CLI from a list file. Built: `uv run seed-instructors <file.csv>`; whole file validated first, nothing changes on any error; new account gets a 16-char temporary password printed once; existing account keeps its password; idempotent | BR-2.13 to 2.18 |
| FR-1.4 | **Differs** (minor) | Only sign-up and login reachable. Built: redirect to login and back to the requested page (internal paths only); signed-in users skip login/sign-up | BR-7.1, BR-2.12 |
| FR-2.1 | **Differs** | Name, code, term, URL. Built: code normalized to capitals; term is season + year; code + term unique; **courses cannot be edited or deleted** | BR-3.2, 3.4, 3.6; FD Q6, Q10, Q11 |
| FR-2.2 | **Differs** | Two codes visible to instructors. Built: 8 chars, no look-alikes, shown as ABCD-EFGH on Settings; input ignores case/spaces/dashes; a role never goes down | BR-1.3, 1.4, 4.1 to 4.7; FD Q7, Q8 |
| FR-2.5 | **Differs** | Request fields, list, create/dismiss. Built: all fields required; one open request per user per website ("You've already requested this course"); submitter sees status; "This request was already handled" | BR-5.2 to 5.9; FD Q13 |
| FR-3.4 (U1 part) | **Differs** | "fetched when the URL is first added". Built: URL only at creation; no URL means no import and no Refresh | BR-3.6; U2 BR-U2-11.19 |
| FR-3.5 (U1 part) | **Differs** | Only "no schedule found". Built: no-URL message "This course has no website, so it has no lecture outline"; waiting-for-import message | BR-6.11, 6.12; `course.html` |
| FR-3.3 (U1 storage) | **Differs** (small) | D12 note gives one range message. Built also: "Lecture range incomplete" and "Lecture range unclear" | BR-6.3 |
| NFR-2 (U1 part) | **Differs** (minor) | Built: refuses to start without a 32+ char `SESSION_SECRET`; HttpOnly, SameSite=Lax; no CSRF tokens, no login limit (accepted); log redaction | U1-SEC-2, 4, 5, 13 |
| NFR-3 (U1 part) | **Differs** | Built: progress polled about every 1.5 s; at most 4 background tasks ("Waiting to start..."); one import / one analysis per course; restart marks unfinished tasks "This task was interrupted. Please try again." | BR-8.4 to 8.10 |
| NFR-6 | **Differs** | Built: local Pico.css, one light theme ignoring dark mode (UI polish), WCAG AA, forms work without JavaScript; times in America/New_York | U1-UX-1, 4, 5; ui-polish-plan |
| NFR-7 (U1 part) | **Differs** (minor) | Built: non-member gets 404 "Course not found"; student on instructor page gets 403 | BR-7.2, 7.3 |

Stories: US-1.1 **Differs** (72-byte maximum; case-insensitive email); US-2.5 **Differs** (duplicate open request refused). Matches: US-1.2, US-1.3, US-2.2, US-2.3, US-2.4, US-2.6, US-3.5 (U1 part). No story covers: the no-URL course page, job progress states ("Waiting to start...", "interrupted"), New York times, 404/409 error pages; proposed as notes, not new stories.

### U2 Content Ingestion (re-check of D12)

Already carried back and still true: FR-3.1, FR-3.2, FR-3.7, FR-4.1, FR-4.2, FR-4.3 (two notes), FR-4.5, FR-4.6 (D12 and D14 notes agree), FR-4.7, A2; US-3.2, US-4.1, US-4.2, US-4.4, US-4.7. Matches: FR-3.5, FR-3.6, FR-4.4, NFR-2, NFR-5, NFR-7, A1; US-3.4, US-3.5, US-4.5.

Changes to U2's area after D12: U3 `GEMINI_EMBEDDING_DIM` fix (no requirement change, as D14 says); U3/U4 hooks in the delete path; **U4 raised the text-generation timeout from 30 to 60 s** (`.env.example` line 27); U5 one-attempt chat client; UI polish (CSS only).

| Item | Result | Inception says / built | Source |
|---|---|---|---|
| FR-3.3 | **Differs** (D12 incomplete) | Range kept "only when the site states it". Built: also dropped when Margins numbered lectures by date | BR-U2-11.13 |
| FR-3.4 | **Differs** | "Refresh replaces the outline and exam list". Built: Refresh also deletes and re-creates **every website source**, so upvotes, flags, endorsements, agreement records and disagreement sides on website pages are lost and guide citations show "(removed note)"; with date numbering, a lecture added mid-term shifts tags | BR-U2-11.16, 8.5, L-1; `app/sources/service.py` `remove_website_sources` |
| NFR-3 (U2 part) | **Differs** | Uploads "under 1 second". Built: a PDF upload is parsed in the request and may take up to about 5 s ("Uploading and reading your file..."); indexing within about 15 s; site import at most 5 min fetching, about 7 min total | U2-PERF-2 to 4 |
| NFR-4 D12 note | **Stale note** → D19 | "time out after 30 seconds". Now 60 s for text generation (U4), 20 s embeddings, 3 attempts; chat has its own client (D13) | U4-REL-2; `app/config.py`, `.env.example` |
| A4 | **Differs** | "website PDF also uploaded counts once". Built: any website page or PDF with identical text (case and spacing ignored); an instructor upload removes an identical website source | BR-U2-9.1 to 9.4 |

Stories: US-2.1 **Differs** (minor; a non-80/443 port is accepted at creation but the import fails); US-3.1 **Differs** (minor; "Indexing pending" website pages and Retry indexing); US-3.3 **Differs** (Refresh loses trust signals and citations on website pages); US-4.3 **Differs** (course instructors and TAs have no name choice in a course they teach; TA should leave this story's personas); US-4.6 **Differs** (type may change; old version stays until the new one is indexed; failure message; no new suggestion).

### U3 Trust and Retrieval (re-check of D14)

All 13 D14 notes, the US-8.2 line, the numpy line and the application-design updates are present and still true. No U3 file changed after 43e5e98; the UI polish changed colors and layout only (badge text and the ranking page are unchanged). Stories US-5.1 to US-8.2 unchanged.

| Item | Result | Inception says / built | Source |
|---|---|---|---|
| FR-6.5 D14 note | **Stale note** → D19 | "Each result keeps its raw similarity for 'not covered' decisions (FR-10)". U5 chose no similarity floor; chat never reads similarity | U5 FD Q1: A; no `similarity` in `app/chat`, `app/agent` |
| FR-6.1 | Already carried back; **gap still open** | `order_versions` still sorts by support count first | `app/conflicts/decisions.py` |

### U4 Agent Core and Study Guides (full review)

Already carried back (Step 20): FR-7.3 section-citation rule, US-7.2 scenarios, US-7.6, `component-methods.md` C10, C12, C13. Matches: FR-7.4 (display), FR-7.7, FR-5.4 (U4 part), FR-8.3/FR-8.5 display, FR-4.6 "(removed note)", NFR-2, NFR-5, NFR-6, NFR-7 (U4 parts); US-8.2, US-4.5. Step 20 was incomplete: persona map lacks US-7.6, story map and `unit-of-work.md` still say 39 stories / U4 = 5.

| Item | Result | Inception says / built | Source |
|---|---|---|---|
| FR-7.1 | **Differs** | Three scopes. Built: one shared guide per course and scope; a running request shows "This guide is already being generated. Showing its progress."; empty scope starts nothing ("There are no notes for these lectures yet."); exams without a usable range shown disabled | BR-U4-8.1, 8.4, 8.5; FD Q15-Q17 |
| FR-7.2 | **Differs** | Tool `cite_source`; "hard cap on steps and tool calls". Built: `[P<id>]` markers instead of `cite_source`; `get_resolved_conflicts` added; caps `min(6+L, 24)` steps and `min(10+3L, 60)` tool calls (whole course L = 8); 150 s budget; at a limit, one final turn and "This guide stopped early and may be incomplete." | BR-U4-1.4, 1.5; U4-PERF-3, 4; `app/agent/limits.py` |
| FR-7.3 citations | **Differs** | "cites note title and uploader". Built: numbered links [1] [2] plus a "Sources" list per section; labels follow each reader | FD Q8, Q18; BR-U4-10.2 |
| FR-7.3 disagreements | **Differs** | "flags disagreements". Built: shows disagreements compared in that run plus resolved ones; open ones stored earlier (e.g. by Analyze course) are not shown | BR-U4-5.1, 5.5; FD Q10, Q11 |
| FR-7.3 coverage gaps | **Differs** | "fewer than a threshold". Built: only tagged student notes count; `THIN_THRESHOLD` = 2; section written by code | BR-U4-7.2 to 7.4 |
| FR-7.5 / NFR-3 | **Differs** (minor) | About 2 minutes. Built: about 2 min, up to 4 with free-tier retries; measured 33-42 s; progress text written by code | U4-PERF-2, 4; B&T summary |
| FR-7.6 | **Differs** | No delete. Built: instructors delete a version or a guide (confirm, permanent, numbers not reused); guides for exams removed by Refresh keep versions but can't be regenerated; Compare shows changed lines | FD Q19, Q20; BR-U4-8.9 to 8.12 |
| NFR-4 | **Differs** | Caps as FR-7.2; final turn instead of failure | U4-PERF-3, 4 |
| Section 8 success criterion | **Differs** | "every statement links to a source note". Since the Step 20 change, lines can be marked "No source" | BR-U4-4.5 |

Stories: US-7.1 **Differs** (the step-limit scenario no longer fails; empty-scope and already-running cases); US-7.2 **Differs** (numbered citations and Sources list); US-7.3 **Differs** (minor; what counts toward coverage; no-gaps text); US-7.4 **Differs** (minor; at most 5 topics); US-7.5 **Differs** (minor; Compare lines, exams no longer on the website); US-8.1 **Differs** (guide shows only this run's and resolved disagreements).

### U5 Chat, Coverage and Evaluation (full review of FR-9 and FR-10; re-check of D13)

Already carried back (D13) and still true: NFR-3, NFR-4 (chat client), NFR-5 (results match Build and Test). Matches: FR-4.4 (coverage side), FR-8.4 (D14 note), FR-9.3, FR-10.4, NFR-6, NFR-7; US-8.2 (entry point).

| Item | Result | Inception says / built | Source |
|---|---|---|---|
| FR-9.1 | **Differs** | Five per-lecture items. Built: counts only student notes tagged to the lecture; Missing / Thin (< 2) / Covered labels; lines for untagged notes and disagreements not tied to a lecture; non-zero counts link to the Disagreements page; Coverage tab for course instructors only | BR-U5-8.1 to 8.7; FD Q12, Q13 |
| FR-9.2 | **Differs** | Per-lecture conflict detection. Built: lectures one after another; scope adds untagged notes and website pages; lecture with < 2 sources skipped; button hidden without schedule; one run per course ("Analysis is already running."); summary line | BR-U5-10, 11, 12; FD Q16-Q19 |
| FR-9.4 | **Differs** (small) | "highest-weighted unendorsed notes". Built: up to 10 indexed student notes (no website pages), ties newest first; "No unendorsed notes to review." | BR-U5-9; FD Q14, Q15 |
| FR-10.1 | **Differs** | Built: staff can chat too; question 1-1,000 chars; last 3 exchanges sent; resolved topics answered with "Course staff resolved this."; chat never records disagreements | BR-U5-1, 2, 4.1; FD Q4, Q5, Q8, Q11 |
| FR-10.2 | **Differs** | Note-level citations. Built: numbered markers and a source list; uncited sentences removed; fixed text "The course notes and website don't cover this question."; partial answers end "Not covered by the course materials: ..."; no similarity threshold | BR-U5-2.5, 2.6, 3; FD Q1-Q3 |
| FR-10.3 | **Differs** | Built: threads titled with the first question (60 chars), no rename or delete, latest thread opens first, others' threads (instructors included) 404, failed questions save nothing | BR-U5-5, 6, 7; FD Q6, Q9, Q10 |
| NFR-4 (chat) | **Differs** (small) | "answers with no citations are treated as failures". Built: saved and shown as "not covered"; only an empty run shows "Try again" | BR-U5-5.4, 5.5 |
| NFR-5 D13 note | Already carried back (optional addition) | The run also asks 8 chat probes (2 not covered) and measures citation validity | BR-U5-14, 15 |

Stories: US-9.1 **Differs** (counts link to the Disagreements page, where Resolve is; labels; tab hidden from students); US-9.2 **Differs** (skips, hidden button, already-running message, summary); US-10.1 **Differs** (length limits, numbered citations, error text, resolved topics); US-10.3 **Differs** (latest thread, titles, no rename/delete, 404). Matches: US-9.3, US-10.2 (optional notes).

### Application design (Q3: A, U1, U2 and U4; U3 and U5 were done in D14 and D13)

- `components.md`: section 1 code tree and C1 (U1 built `factory.py`, `app/demo/`, shared modules; `main.py` only creates the app); C4, C5, C6, C9 responsibilities (U2: one structured call; text kept, not the file; old passages kept until re-index succeeds; `ModelOutputError`, no-key client, second chat client); C10, C12, C13 (U4: time budget and final turn, delete, `GuideDocument` entity, `app/coverage/report.py`); C15 (one active job per kind, restart recovery, `fail(..., result_ref)`); entities `GuideVersion`, `ChatMessage`, `ChatThread`; C16 and its location (U5's `app/evaluation/` and planted-set script, not covered by D13).
- `component-methods.md`: C1 `login_user(request, user, now)`, `logout_user(request)`, `create_app(..., chat_model_client)`; C9 `attempts=` and the chat client; C15 `fail(job_id, user_message, result_ref=None)`; `seed_demo`.
- `application-design.md`: AD-11 says uploads return at once (PDFs parse in the request, up to 5 s); 39 → 40 stories; C16 location.
- `unit-of-work.md` and `unit-of-work-story-map.md`: U4 owner and story count (6, with US-7.6), totals 40 stories / 4 Could / CP4 = 9; U1 packages (`pyproject.toml` console scripts, CI, test layout); U2 "rate-limit handling" (none built) and extension points; U5 packages (`app/evaluation/`). `unit-of-work-dependency.md`: 39 → 40.

### Other upstream documents (Q4: A, only statements now wrong)

- **TechnicalEnvironment.md**: line 30 "time out after 30 s" (now 60 s for text generation; chat 30 s, one attempt) **wrong**; section 7 snippet names modules that do not exist (`app.auth.require_member`, `app.services.notes`, `app.templating.templates`) **wrong**; section 2 lists U2 and U3 libraries but not U1's (`pydantic-settings`, `bcrypt`, `itsdangerous`, `tzdata`, Pico.css, HTMX) **incomplete**.
- **Vision.md**: "cite the source behind every claim" (lines 118, 201, 224) **wrong** since uncited lines are marked; "refresh ... replaces the outline and exam list" (216) **incomplete**, also replaces website sources; whole-course scope (feature area 4) only without a schedule **wrong**; open question "Weight constants and thresholds" (380) **resolved**; endorsed notes "outrank" the majority / "presented ahead ... in 100% of cases" (58, 319, 344) **wrong for the built ordering** (FR-6.1 gap); grounded refusals "4 of 5" (56, 202) cannot be measured, the harness has 2 not-covered probes; "endorse the note behind it" (228, 304) singular, built endorses every note behind the version (minor).
- **personas.md**: no change. **stories.md persona map**: add US-7.6 for IN and TA; remove TA from US-4.3.

### Open items for the team (Q6: A, recorded, no code change)

1. **Refresh removes trust on website pages** (U2, U3). Unchanged pages are re-created, so their upvotes, flags, endorsements, resolved disagreements and guide citations are lost. Possible fix: keep a website source whose URL and text are unchanged.
2. **Disagreements found by Analyze course do not reach guides** (U4, U5). A guide shows only what its own run compared plus resolved ones; the planted instructor-material contradiction was stored but not shown in 2 of 3 evaluation runs (FR-7.4, US-8.1). Possible fix: also show stored open disagreements for the guide's lectures.
3. **FR-6.1 precedence** inside a disagreement is still only a tie-breaker (from D14), and the "How sources are ranked" page words it as a strict order.
4. **A course's website URL can never be added or corrected** (U1, U2): courses cannot be edited, Refresh needs a URL, and code + term must be unique, so the course cannot be recreated.
5. **Port mismatch** (U1, U2, minor): ports other than 80/443 pass course creation but the import always refuses them.
6. **Chat response time was only estimated** at CP5 and in Build and Test (U5-PERF-2 asked for measured times).
7. **Conflict recall** was 3, 4 and 3 of 5 against the Vision target of 4 of 5 (model behavior; reported, D13).
8. No password change; seeded instructors keep their printed temporary password (by design, BR-2.18).

### Outside this plan's scope (construction documents made stale by later units)

U1 `domain-entities.md` 2.7 and BR-8.3 (`result_ref` on failed jobs, U5); U2 `nfr-requirements.md` U2-REL-1/2 and `tech-stack-decisions.md` section 2 (30 s timeout, U4); U4 U4-PERF-5 (analysis caps 30/60, settled by U5 at 8/12). Not Inception documents; listed so the team can decide whether to fix them separately.

## Changes Carried Back

| Document | Change | Decision |
|---|---|---|
| `requirements.md` | "*Built in U1 (D15)*" notes on FR-1.1 to FR-1.4, FR-2.1, FR-2.2, FR-2.5, FR-3.3 to FR-3.5, NFR-2, NFR-3, NFR-6, NFR-7 | D15 |
| `requirements.md` | "*Built in U2 (D16)*" notes on FR-3.3, FR-3.4, NFR-3; A4 changed | D16 |
| `requirements.md` | "*Built in U4 (D17)*" notes on FR-7.1, FR-7.2, FR-7.3 (citations, disagreements, coverage gaps), FR-7.5, FR-7.6, NFR-3, NFR-4; section 8 first criterion changed | D17 |
| `requirements.md` | "*Built in U5 (D18)*" notes on FR-9.1, FR-9.2, FR-9.4, FR-10.1 to FR-10.3, NFR-4 | D18 |
| `requirements.md` | NFR-4 D12 note: 60 s text-generation timeout; FR-6.5 D14 note: similarity not used for "not covered" | D19 |
| `requirements.md` section 5 | Decision rows D15-D19 | - |
| `stories.md` | "*Built in*" lines on US-1.1, US-2.1 (U2 part), US-2.5, US-3.1, US-3.3, US-3.4, US-4.3, US-4.6, US-7.1 to US-7.5, US-8.1, US-9.1, US-9.2, US-10.1, US-10.3; TA removed from US-4.3 personas; US-7.6 added to the IN and TA persona rows | D15-D18 |
| `components.md` | Code tree note; built notes on C1, C4, C5, C6, C9, C10, C12, C13, C14, C15, C16; C16 location; `GuideVersion`, `ChatThread`, `ChatMessage` entities | D15-D19 |
| `component-methods.md` | C1 `login_user`, `logout_user`, `create_app`; `seed_demo`; C9 timeouts, `attempts=`, chat client; C15 `fail(..., result_ref)` | D15, D18, D19 |
| `application-design.md` | AD-11 upload parsing; C16 location; caps; 40 stories | D16-D18 |
| `component-dependency.md` | Agent loop stop conditions | D17 |
| `unit-of-work.md` | U4 owner and story count; total 40; U1, U2, U4, U5 packages; Could step US-7.6; built test layout | D15-D18 |
| `unit-of-work-story-map.md` | US-7.6 row; U4 = 6; totals 40 / 4 Could; CP4 = 9 | D17 |
| `unit-of-work-dependency.md` | 40 stories | D17 |
| `TechnicalEnvironment.md` | Section 2 U1 libraries; section 3 timeouts; section 7 note that the snippets are planning patterns, with the built names | D15, D19 |
| `Vision.md` | Short "as built" qualifiers: grounded-refusal measure, source precedence (FR-6.1), whole-course scope, citations, Refresh, "notes behind it"; open question on weight constants marked resolved | D14, D16-D18 |

Unchanged after checking: `personas.md`; every requirement and story marked Matches or Already carried back in the Comparison.

Step 8 check (2026-12-12): every D15-D19 reference has a decision row; every story and requirement ID referenced in new text exists; every changed Markdown table keeps its column count; only Markdown files changed (`git diff --name-only`). Construction documents of earlier units made stale by later units are left for a separate change (see "Outside this plan's scope").
