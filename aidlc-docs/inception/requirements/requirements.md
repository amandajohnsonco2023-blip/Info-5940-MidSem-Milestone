# Margins: Requirements

## 1. Intent Analysis

| Item | Value |
|---|---|
| **User request** | "Using AI-DLC, start the Inception phase for our product Margins. Read README.md, Vision.md and our tech environment doc first. They are our input documents." |
| **Request type** | New project (greenfield) |
| **Scope** | System-wide: web app, accounts and roles, course-site ingestion, notes ingestion, weighting, retrieval, two LLM agents, instructor views |
| **Complexity** | Complex (multiple personas, agentic LLM features, LLM output that must stay grounded) |
| **Requirements depth** | Comprehensive (traceability to inputs and answers) |
| **Inputs** | `README.md`, `Vision.md`, `TechnicalEnvironment.md`, `requirement-verification-questions.md` (Q1-Q23), `requirement-clarification-questions.md` (CQ1-CQ12) |

**Summary.** Margins is a locally run web app where students in one course pool their typed lecture notes. Instructors also upload authoritative course materials. A Gemini-backed agent builds cited study guides and answers cited chat questions from that pool, and checks it against the public course website. The agent flags disagreements between sources and reports lectures with no coverage. Source precedence is: professor material, then endorsed notes, then the majority of notes, then student "matches slides" flags, then upvotes.

### Traceability Key
- **V-n**: Vision.md section 2, MVP feature n
- **Qn**: answer to requirement-verification-questions.md
- **CQn**: answer to requirement-clarification-questions.md
- **TE-n**: TechnicalEnvironment.md section n

Where a clarification answer replaces an earlier answer, the clarification wins (for example CQ6 replaces Q6).

---

## 2. Users and Roles

| Role | How the role is obtained | Key permissions |
|---|---|---|
| **Student** | Self sign-up (email and password) | Join courses by code, upload notes, upvote, flag "matches slides", request courses, generate guides, chat |
| **Instructor (professor)** | Account **seeded by the team** through a setup script or admin command from a small list, for example names copied from the demo courses' public pages (CQ4) | Everything a student can do, plus: create courses, upload professor material, endorse notes, view coverage, run "analyze course", resolve conflicts, act on course requests |
| **TA** | Joins a course with the course's **instructor join code** (Q2) | Instructor permissions **within that course only** |

**Note.** "Instructor" is a global account flag (seeded) that allows creating courses. "Course instructor" is a per-course membership role that instructor-flagged accounts and TAs hold. Both are checked in FastAPI dependencies (TE-6).

---

## 3. Functional Requirements

### FR-1 Accounts and Authentication (V-1, TE-6)
- **FR-1.1** Users sign up with email, display name and password. Sign-up always creates a student-level account.
- **FR-1.2** Passwords are stored only as bcrypt hashes. A login sets a signed session cookie, and users can log out.
- **FR-1.3** An admin CLI command or setup script creates instructor-flagged accounts from a list file. There is no UI path to gain the instructor flag (CQ4).
- **FR-1.4** Unauthenticated users can only reach the sign-up and login pages.

### FR-2 Courses and Membership (V-1, Q2, Q3, Q4, CQ5)
- **FR-2.1** Only instructor-flagged users can create a course. A course has a name, a code (for example "INFO 5940"), a term, and an optional public course website URL. Its creator becomes a course instructor.
- **FR-2.2** Each course has two join codes, both visible to course instructors:
  - a **student join code**, which gives student membership (Q3)
  - an **instructor join code**, which gives TA/course-instructor membership (Q2)
- **FR-2.3** Course instructors can regenerate either join code.
- **FR-2.4** A user can belong to several courses. Every feature works inside one course at a time; nothing searches across courses.
- **FR-2.5** **Course requests (CQ5):**
  - Any signed-in user can submit a request with course name, course website URL and instructor email.
  - Requests appear on a "Requested courses" list visible to all instructor-flagged users.
  - An instructor can create a course from a request (fields prefilled) or dismiss it. Either action marks the request resolved.
  - No email or notification is sent.

### FR-3 Course Structure from the Public Website (V-2, Q5, CQ6, CQ11, TE-6)
- **FR-3.1** When a course has a website URL, the system fetches the entered page plus same-site pages it links to, one level deep, with a cap on page count. It also downloads linked PDFs (lecture slides, handouts) and extracts their text (Q5).
  - *Built in U2 (D12):* "same-site" means the same host and the entered page's folder; at most 20 pages and 15 PDFs per import, 5 MB each, content-looking links (schedule, lecture, slides, exam...) first; `robots.txt` is respected; fetching stops after 5 minutes; skipped pages and PDFs are listed in the import's progress.
- **FR-3.2** Fetching accepts only public http/https URLs, uses timeouts and per-response size caps, and refuses private, loopback and link-local addresses (TE-6).
  - *Built in U2 (D12):* only ports 80 and 443; every address a host resolves to must be public, and the connection goes to that checked address, also on each redirect.
- **FR-3.3** The agent extracts a **lecture outline** (number, date, title, topics) and, if the site lists them, **exams** (name, date, lecture range) (CQ11).
  - *Built in U2 (D12):* a site with fewer than 2 numbered or dated lectures has no schedule (FR-3.5); dated lectures without numbers are numbered 1, 2, 3... by date; an exam's lecture range is kept only when the site states it (otherwise "Lecture range not listed on the course website"); the course term completes dates the site shows without a year.
- **FR-3.4** The site is fetched when the URL is first added and again only when a course instructor clicks **Refresh** (V-2). Refresh replaces the outline and exam list.
- **FR-3.5** **No schedule found (CQ6: A):**
  - The course page shows a clear "No lecture schedule was found on the course website" message with a short explanation.
  - The course runs without lectures. Guides are organized by topic only, and coverage reporting is disabled.
  - The system does not infer a schedule from notes.
- **FR-3.6** The outline cannot be edited by hand. The only way to change it is to refresh from the website (CQ6: A; this deliberately departs from Vision.md feature 2's "review and correct").
- **FR-3.7** The text of fetched website pages and PDFs becomes searchable **website sources**. These rank like ordinary student notes, not as authoritative material (CQ2: B). The guide cites them as "Course website: <page or file>".
  - *Built in U2 (D12):* they are listed in their own "Course website" section, never tagged to lectures or counted in note counts; a website document identical to uploaded instructor material is stored once, as instructor material (A4).

### FR-4 Notes and Professor Material Upload (V-3, Q7, Q8, Q9, CQ2, CQ7, TE-6)
- **FR-4.1** Course members can upload typed notes as `.md`, `.txt` or text-based `.pdf`, up to 5 MB each, with a title. Other types and oversize files are rejected with a clear message (TE-6).
  - *Built in U2 (D12):* `.md` and `.txt` must be UTF-8; a PDF needs at least 200 characters of text and at most 300 pages; a note can hold about 250,000 characters (300 passages); only the extracted text is kept, not the file; titles need not be unique.
- **FR-4.2** **Professor material (CQ2: B):**
  - Course instructors can upload course materials (slides, handouts, their own notes) through the same flow.
  - These are stored with source type `professor_material`, labeled "Instructor material" in the UI, and are authoritative (see FR-6).
  - *Built in U2 (D12):* everything a course instructor uploads is instructor material, always shown with their name.
- **FR-4.3** **Lecture tagging is optional (CQ7: C):**
  - After upload, the system suggests a lecture (LLM-backed; no suggestion if unsure). *Built in U2 (D12):* up to 2 lectures, for notes and instructor material.
  - The uploader can accept it, choose one or more lectures, or leave the note untagged.
  - Tags can be changed later by the uploader.
  - *Built in U2 (D12):* when a Refresh removes every lecture a note was tagged to, the note shows "Re-tag needed" to its uploader until they save tags again.
- **FR-4.4** Untagged notes are still used as general sources, retrieved by relevance. They **do not count** toward per-lecture coverage (CQ7: C).
- **FR-4.5** **Visibility and anonymity (Q8: B):**
  - All course members can see all notes.
  - At upload the uploader chooses to show their display name or appear as "Anonymous classmate". They can change this choice later. *Built in U2 (D12):* "Anonymous classmate" is selected by default.
  - Course instructors always see the real name.
- **FR-4.6** **Delete and replace (Q9: C):**
  - An uploader can delete their own note. This removes its passages, upvotes, flags and endorsement. Saved guide versions that cited it show the citation as "(removed note)".
  - An uploader can replace the file with a new version. The note keeps its ID, ratings and endorsement; its passages are re-indexed.
  - Each note shows a "Last updated" timestamp (Q9).
  - *Built in U2 (D12):* delete removes the note in one transaction (no soft delete); a replacement may be a different allowed type, keeps the title and tags, and leaves the old version in place if it can't be indexed.
  - *Built in U3 (D14):* deleting a note also removes its upvotes, flags, endorsement and agreement records and its side of any disagreement (a disagreement left with one side is removed); replacing a note keeps all of them.
- **FR-4.7** Notes are split into passages and each passage is embedded with `gemini-embedding-001`. Embeddings are stored in SQLite (TE-2, TE-3).
  - *Built in U2 (D12):* passages of about 1,000 characters split at headings and paragraphs, with overlap; 3,072-dimension embeddings; if embedding fails the note is saved as "Indexing pending", left out of search, and the uploader or a course instructor can click **Retry indexing**.

### FR-5 Ratings, Flags and Endorsements (V-4, Q10, Q12)
- **FR-5.1** A course member can **upvote** another member's note at most once and can remove the upvote. Users cannot upvote their own notes. There are no downvotes (Q10: C).
  - *Built in U3 (D14):* course website pages can be upvoted too; instructor material cannot (it already has the top weight). Course instructors may upvote. Pages show only the count, never who upvoted.
- **FR-5.2** A student can flag another member's note as **"matches the posted lecture slides"** at most once, and can remove the flag. It is a weaker signal than an endorsement (Q12: C).
  - *Built in U3 (D14):* also allowed on course website pages, not on instructor material; course instructors endorse instead of flagging. The note shows "Matches slides (n)".
- **FR-5.3** A course instructor can **endorse** a note and remove the endorsement. Endorsed notes show an "Instructor-endorsed" badge.
  - *Built in U3 (D14):* a note has at most one endorsement, shared by the course staff, and any course instructor can remove it. Course website pages can be endorsed; instructor material cannot.
- **FR-5.4** If a course has no endorsements, the product works on the other signals. Guides note that no instructor has endorsed any source (Q12).

### FR-6 Quality Weight and Source Precedence (V-4, V-5, Q11, CQ8, CQ9)
- **FR-6.1** **Precedence** when sources disagree, highest first (CQ9: B):
  1. Professor material
  2. Instructor-endorsed note
  3. Majority of notes (cross-source agreement)
  4. "Matches slides" flagged note
  5. Upvotes
  - *Built in U3 (D14):* the order is one sort key in the weight module and is shown on the help page. Inside a disagreement, versions are listed by how many sources support them (a staff choice first), and the order only breaks ties: instructor material is always labeled "Authoritative (instructor material)", but an endorsed note's version is not moved ahead of a larger majority, and sources inside a version keep the comparison's order. Endorsements, flags and upvotes still raise a note's weight in search (FR-6.5).
- **FR-6.2** Each note's **quality weight** is computed by **deterministic code** in one configurable module (Q11: B). Its inputs are:
  - a smoothed upvote score (Bayesian average, so a few early votes cannot swing it)
  - a "matches slides" bonus
  - an endorsement bonus
  - an **agreement score** (CQ8: B; see FR-6.3)
  - a fixed top weight for professor material
  - *Built in U3 (D14):* upvotes are smoothed toward zero with a saturating score, `n / (n + 5)` (flags `n / (n + 3)`), instead of a Bayesian average against the course: it needs no course-wide statistics and one vote adds little.
- **FR-6.3** **Agreement score (CQ8: B):**
  - Whenever conflict analysis runs (guide generation or "analyze course"), it records, per compared claim, which notes agreed with the majority version and which did not.
  - A note's agreement score is a smoothed ratio of majority-agreements to comparisons, computed deterministically from these stored records.
  - It changes over time as more analyses run.
  - *Built in U3 (D14):* agreement is `(agreed + 2) / (comparisons + 4)`: neutral (0.5) with no comparisons, and one comparison moves it to at most 0.6 or 0.4. Records are written only when a disagreement has a majority (ties write none) and only for notes and website pages. Comparing the same topic again replaces that disagreement's records instead of adding to them, so repeated guides can't inflate a score. An instructor's resolution replaces the majority.
- **FR-6.4** The weight formula and its constants live in one place and are documented in plain language on a "How sources are ranked" help page (Q11: D spirit). The exact constants are set in Functional Design.
  - *Built in U3 (D14):* every note starts at 1.0; upvotes add up to 0.5 (5 upvotes give half), slides flags up to 0.25 (3 flags give half), an endorsement 0.5, and agreement moves the weight by up to ±0.5, so note weights stay between 0.5 and 2.75; instructor material is fixed at 3.0. Weights are recomputed whenever a signal changes and for every note when the app starts; the number itself is not shown. Each course has its own "How sources are ranked" page, generated from the same constants.
- **FR-6.5** Retrieval ranks passages by a combination of semantic relevance (cosine similarity computed in numpy) and the source's quality weight (V-5).
  - *Built in U3 (D14):* score = 0.8 × cosine similarity + 0.2 × the weight scaled to 0-1; 12 passages per search by default, at most 3 from one note; only indexed notes; a lecture filter keeps untagged notes and course website pages. Each result keeps its raw similarity for "not covered" decisions (FR-10).

### FR-7 Study Guide Generation, Agentic (V-6, Q13, Q14, Q15, Q18, CQ3, CQ10, CQ11)
- **FR-7.1** A course member chooses a scope:
  - an **exam**, when exams were extracted, which selects that exam's lecture range
  - a **custom lecture range**
  - **whole course / by topic**, when there is no schedule
- **FR-7.2** The agent is a function-calling loop written by the team on `google-genai` with `gemini-3.5-flash-lite` (the model set in `GEMINI_MODEL`; D10), with no LangChain or LlamaIndex (TE-3, TE-5).
  - It chooses which tools to call, in what order, and when it has enough evidence.
  - Planned tools: `get_course_outline`, `list_sources_for_lecture`, `retrieve_passages`, `compare_passages`, `find_coverage_gaps`, `get_source_weights`, `cite_source`.
  - The loop has a hard cap on steps and tool calls.
- **FR-7.3** The guide is organized by topic, or by lecture then topic when a schedule exists. It:
  - **merges** overlapping content into one section per topic
  - **cites** the source of every claim at **note level** (note title and uploader display or "Anonymous classmate"). The citation links to the full note (Q14: A).
  - **every section cites at least one source**; a section with no valid citation is left out, and the guide says how many were left out. A paragraph or bullet without a citation inside a cited section is marked "No source" (U4 Functional Design Q7: A and clarification 1: A).
  - **flags disagreements** (FR-8)
  - **reports coverage gaps**: lectures in scope with no tagged notes ("missing") or fewer than a threshold ("thin"). This is skipped when the course has no schedule (FR-3.5).
  - states when no endorsements exist (FR-5.4)
- **FR-7.4** **Professor material vs. student notes (CQ3: C):** when they differ, the guide shows both versions as a disagreement and marks the professor version **"Authoritative (instructor material)"**.
- **FR-7.5** Generation shows step-by-step progress (for example "Retrieving notes for Lecture 3...") and should finish within about 2 minutes at demo scale (Q18: B).
- **FR-7.6** **Saved guides with version history (Q15: C, CQ11: A):**
  - Every generated guide is saved per course and scope, and is visible to all course members.
  - Guides are grouped by exam when they have an exam scope.
  - Regenerating creates a new version. Users can view earlier versions and compare two versions.
- **FR-7.7** Guides render Markdown with markdown-it-py with raw HTML disabled, and Jinja2 autoescaping stays on. `|safe` is never applied to notes or model output (TE-5).

### FR-8 Conflict Detection and Resolution (Q13, Q17, CQ10)
- **FR-8.1** The agent compares retrieved passages on the same topic. It flags a conflict only for **factual** differences (definitions, formulas, numbers, claims), not wording (Q13: A).
  - *Built in U3 (D14):* a comparison runs only when the passages come from at least 2 sources, sends at most 12 passages, and gives the model only passage text and IDs (no titles or names); passages the model cites that were not sent are dropped.
- **FR-8.2** A conflict records:
  - the topic and lecture (if any)
  - each differing version with its source(s)
  - the number of sources supporting each version
  - which version is the **majority** (Q13: "combination of majority and LLM")
  - *Built in U3 (D14):* each version keeps a quoted excerpt (up to 500 characters) from each supporting source, stored by source so it survives re-indexing; instructor material counts as one source toward the majority; a disagreement is identified by course, lecture and topic, so comparing the same topic again updates it.
- **FR-8.3** In the guide, students see every version of a conflict. The majority version is labeled "More commonly reported", and professor material is labeled per FR-7.4 (CQ10: B).
- **FR-8.4** Conflicts are stored and shown to course instructors in the coverage view (FR-9) (CQ10: B). There are no notifications or email.
  - *Built in U3 (D14):* conflicts are listed and resolved on an instructor-only "Disagreements" page per course (filters for status and lecture); the coverage view shows each lecture's open and resolved counts and links to that page.
- **FR-8.5** **Resolution (CQ10: B):**
  - A course instructor can resolve a conflict by choosing the correct version, which can also endorse the note behind it.
  - Resolved conflicts are used in later guide generations: the chosen version is presented as resolved by the instructor.
  - *Built in U3 (D14):* "Endorse the notes behind this version" endorses every note and website page in the chosen version; a resolution can be changed later (there is no reopen); a resolved topic is not compared again; if every source of the chosen version is deleted, the disagreement becomes open again.
- **FR-8.6** Conflict records feed the agreement score (FR-6.3).

### FR-9 Instructor Coverage View and Course Analysis (V-8, Q17)
- **FR-9.1** Course instructors see, per lecture:
  - the number of tagged notes
  - how many are endorsed
  - whether professor material exists
  - the number of open and resolved conflicts
  - missing or thin status
- **FR-9.2** An **"Analyze course"** action (instructor only) runs conflict detection per lecture without producing a guide. It refreshes the conflicts in the view (Q17: B). It shows progress the same way as FR-7.5.
- **FR-9.3** When the course has no schedule, the view shows the "no schedule" limitation instead of per-lecture rows (FR-3.5).
- **FR-9.4** The view lists the highest-weighted unendorsed notes as candidates for review.

### FR-10 Cited Chat, Agentic (V-7, Q16)
- **FR-10.1** Course members can ask questions in a per-course chat. The agent can call retrieval and course-outline tools, applying the precedence rules in FR-6.1.
- **FR-10.2** Every answer cites its sources at note level (website sources as "Course website: ..."). When the sources do not support an answer, the agent says so plainly and does not answer from general knowledge.
- **FR-10.3** Chat history is saved per user per course and is visible only to that user (Q16: B). Users can start a new conversation.
- **FR-10.4** The rendering rules in FR-7.7 apply.

---

## 4. Non-Functional Requirements

### NFR-1 Technology Constraints (TE-1 to TE-5, CQ1)
- Python 3.12+, managed with uv, configured in `pyproject.toml`, with `uv.lock` committed
- FastAPI and Pydantic v2; Jinja2 and HTMX; SQLModel and SQLite (no other datastore)
- **LLM provider: Google Gemini only** (`gemini-3.5-flash-lite` for every text-generation call, `gemini-embedding-001` for embeddings) through `google-genai` (CQ1: A; model changed by D10)
- Model IDs are settings, `GEMINI_MODEL` and `GEMINI_EMBEDDING_MODEL` in `.env`, with the current values in `.env.example` (D10)
- Runs locally only, with `uv run fastapi dev app/main.py` on `127.0.0.1:8000`
- Not used: LangChain/LlamaIndex, other LLM providers, ChromaDB/Postgres, Flask/Django/Streamlit, React/npm, `eval`/`exec`/`pickle` on user or model content

### NFR-2 Security Essentials (TE-6, CQ12: A)
The Security Baseline extension is **not** enforced (Q21: B). These essentials are still **required**:
- bcrypt password hashes, a signed session cookie, and role checks in FastAPI dependencies
- Pydantic type and length limits on every input field
- an upload allowlist (`.md`, `.txt`, `.pdf`) and a 5 MB cap
- safe fetching: public http/https only, timeouts, size caps, no private or loopback addresses
- note and website text passed to the model as **content, never as instructions**; prompts separate the system instructions from the quoted source text
- no `|safe` on user or model content; Markdown rendered with raw HTML disabled
- `GEMINI_API_KEY` and `SESSION_SECRET` kept in a git-ignored `.env`, with only `.env.example` committed and secrets never logged

### NFR-3 Performance and Scale (Q18, Q19)
- Designed and tested for **demo scale**: 1-2 courses, about 10-30 users, about 25 lectures and up to about 200 notes per course (Q19: A).
- Study guide generation should finish within about 2 minutes, with streamed or polled step-by-step progress (Q18: B).
- *Built in U5 (D13):* "Analyze course" runs one lecture after another and should finish within about **5 minutes** for a 10-lecture course, with polled progress (measured 154-251 seconds on the 10-lecture evaluation course).
- Chat answers should normally return within about 20 seconds.
- Ordinary page loads (lists, uploads without the lecture suggestion) should respond in under 1 second locally.

### NFR-4 Reliability of LLM Features
- Gemini errors, timeouts and rate limits are caught and shown to the user as a clear retryable message; the app does not crash.
- The agent loop has a maximum number of steps and tool calls.
- Malformed tool-call arguments from the model are validated with Pydantic and returned to the model as tool errors.
- Guides and chat answers with no citations are treated as failures, not shown as grounded output.
- *Built in U5 (D13):* chat's agent turns use **one attempt and a 30-second timeout** (with a 15-second time budget after which the chat run must answer), because chat answers inside the page request; a failed call shows "The assistant couldn't answer right now. Try again." and nothing is saved. Analyze course keeps U2's normal retries; when the AI service fails partway, lectures already analyzed keep their results and the instructor can retry only the remaining lectures.
- The Resiliency Baseline extension is **not** enforced (Q22: B).
- *Built in U2 (D12):* model requests time out after 30 seconds (20 for embeddings) and are tried up to 3 times; there is no client-side rate limiter (U2 NFR Q3: B), so on the free tier a large site import can leave some website pages "Indexing pending" until retried (8 of 26 in the live CS 2110 run).

### NFR-5 Testability and Quality (TE-4, Q20, Q23)
- pytest, with pytest-cov at **80% or more on business logic**, and ruff lint checks clean
- Deterministic logic (weights, agreement score, coverage gaps, permissions, chunking, URL validation, exam-range selection) stays in plain functions that can be tested without the LLM.
- **Property-based testing is enforced in full (PBT-01 to PBT-10)** (Q23: A). This adds **Hypothesis** to the dev dependencies, which TechnicalEnvironment.md does not list yet. Expected property targets:
  - weight monotonicity and bounds
  - chunking round-trip and coverage of the source text
  - coverage-gap invariants
  - smoothing behavior
  - permission rules
  - serialization of agent tool arguments and results
- The regular pytest suite does **not** call the live Gemini API. The model client sits behind a small interface so tests can use fakes.
- **Evaluation script (Q20: B):**
  - an on-demand script, outside the regular pytest suite, runs the live agent on a planted test set with known gaps, conflicts, and a professor-material contradiction
  - it reports whether each planted item was found
  - *Built in U5 (D13):* the planted set is **model-generated, not real notes**: one course ("Applied Machine Learning", 10 lectures) with 30 student notes in varied writing styles and one instructor handout, generated once from a manifest with `scripts/generate_planted_set.py`, fact-checked, reviewed and committed under `tests/fixtures/planted_set/`. `scripts/evaluate.py` runs on a scratch database and writes `reports/evaluation-<date>.md`; the cited report is committed. Results over three runs on 2026-12-10 (`gemini-3.5-flash-lite`): planted conflicts found 3, 4 and 3 of 5; coverage gaps exact every run; chat probes 7, 8 and 8 of 8; citation validity 100% on the final counting; the professor contradiction was detected by Analyze course in two of three runs but not placed in the guide.

### NFR-6 Usability
- Server-rendered pages with HTMX, usable on a laptop browser
- Basic accessibility: semantic HTML, labeled form fields, keyboard-reachable controls, and badges that don't rely on color alone
- Citations and conflict versions are visibly linked to their sources so a student can check a claim in one click.

### NFR-7 Maintainability and Privacy
- Clear separation between routes, services (business logic), the agent and its tools, and the model client
- Anonymity is enforced server-side: student-facing templates never receive the real name of an anonymous uploader.
- Course data is visible only to that course's members.

---

## 5. Decisions That Change the Input Documents

| # | Decision | Source | Documents to update |
|---|---|---|---|
| D1 | The LLM provider is Gemini, not Ollama | CQ1: A | README.md (Planned LLM Integration), Vision.md (Planned models, open question 3) |
| D2 | Instructors can upload authoritative professor material | Q1, CQ2: B | Vision.md features 3 and 4 |
| D3 | Instructor accounts are seeded by the team; no self-declared instructor role | CQ4: B | Vision.md feature 1 |
| D4 | The lecture outline cannot be edited by hand; if no schedule is found, there is no lecture structure | CQ6: A | Vision.md feature 2 |
| D5 | A course-request list is added | Q4, CQ5: B | Vision.md section 2 |
| D6 | Cross-source agreement feeds the stored note weight | CQ8: B | Vision.md feature 4 |
| D7 | Exams are extracted and guides can be scoped by exam | CQ11: A | Vision.md features 2 and 6 |
| D8 | Instructors can resolve conflicts | CQ10: B | Vision.md feature 8 |
| D9 | Hypothesis is added for property-based testing | Q23: A | TechnicalEnvironment.md section 4 |
| D10 | Every text-generation call uses `gemini-3.5-flash-lite` instead of `gemini-2.5-flash`; model IDs become `.env` settings (decided 2026-12-04 in Construction) | Team test of API keys: `gemini-2.5-flash` returns 404 "no longer available to new users" for the new Google AI Studio project; `gemini-3.8-flash` timed out after 30 seconds; `gemini-3.5-flash-lite` works and Google recommends it for new projects | README.md (Planned LLM Integration), TechnicalEnvironment.md section 3, Vision.md (assumption, dependency, open question 3), `components.md` (C9, `config.py`) |
| D12 | U2 Construction decisions carried back to FR-3.1 to FR-3.3, FR-3.7, FR-4.1 to FR-4.3, FR-4.5 to FR-4.7, NFR-4 and A2 (2026-12-08); new libraries `pypdf`, `beautifulsoup4`, `httpx` | U2 Functional Design Q1-Q29, NFR Requirements Q1-Q20, NFR Design Q1-Q11, live run; `construction/plans/u2-content-ingestion-carry-back-plan.md` | `stories.md` (US-3.1 to US-3.3, US-4.1 to US-4.4, US-4.7), TechnicalEnvironment.md sections 3, 4, 6 |
| D13 | U5 Construction decisions carried back to NFR-3 (Analyze course about 5 minutes), NFR-4 (chat client one attempt, 30 seconds, 15-second budget) and NFR-5 (model-generated planted set instead of real notes; results of three runs) (2026-12-10) | U5 Functional Design Q20 (revised to B) and CQ1-CQ3, NFR Requirements Q3 and Q5, evaluation runs recorded in `audit.md` | Vision.md (evaluation set paragraph, risks), `component-methods.md` (C13, C14, C16), README.md |
| D14 | U3 Construction decisions carried back to FR-4.6, FR-5.1 to FR-5.3, FR-6.1 to FR-6.5 (the FR-6.4 constants) and FR-8.1, FR-8.2, FR-8.4, FR-8.5 (2026-12-11); FR-6.1 precedence is applied inside a disagreement only as a tie-breaker (see its note); new library `numpy`; a U2 settings fix (`GEMINI_EMBEDDING_DIM` read from `.env`) changes no requirement | U3 Functional Design Q1-Q24 and BR-U3-1 to BR-U3-9, Code Generation decisions (`construction/u3-trust-and-retrieval/code/business-logic-summary.md` section 4), `construction/plans/u3-trust-and-retrieval-carry-back-plan.md` | `stories.md` (US-8.2), TechnicalEnvironment.md section 2, `components.md` (C7, C8, C11, entities), `component-methods.md` (C7, C8, C11), `application-design.md`, `unit-of-work.md` (U3 tables) |
| D11 | Two development tools are added: a `seed-demo` command that creates a demo course with seeded outline and demo logins, and a GitHub Actions CI workflow (ruff, pytest with coverage, fixed-seed Hypothesis profile, no secrets) (decided 2026-12-04 in Construction) | U1 NFR Requirements Q8: A and Q14: A; PBT-08 requires property tests in CI | TechnicalEnvironment.md sections 3 and 4 |

---

## 6. Out of Scope (confirmed from Vision.md section 3, plus decisions)
- University SSO, production-grade auth, and automatic verification of instructor identity (CQ4)
- OCR of handwritten or scanned notes; audio or video transcription
- Login-protected course sites (Canvas and other LMSs)
- Scheduled or continuous site syncing; inferring a schedule from notes (CQ6)
- Editing the lecture outline by hand (CQ6)
- Guides across courses or search across courses
- Quizzes, flashcards, spaced repetition
- Real-time co-editing; comments and threads; following users
- Notifications, email, mobile apps
- Cloud deployment
- Plagiarism and academic-integrity checks
- Fine-tuning models
- Downvotes (Q10)

---

## 7. Assumptions
- **A1.** Demo course websites are public and server-rendered. Pages that need JavaScript to show their content may yield no schedule (handled by FR-3.5).
- **A2.** One team member's Gemini API key is used for local runs; the free or paid tier limits are acceptable for demo scale. *Changed in U2 (D12):* each team member uses their own Gemini API key on the free tier, kept only in their own git-ignored `.env`; keys are never shared or committed.
- **A3.** "Majority" means more distinct sources support one version than any other. A tie is shown as a tie with no majority label.
- **A4.** A website PDF that is also uploaded by an instructor counts once, as professor material.

---

## 8. Success Criteria (from Vision.md section 1)
- A student uploads notes, generates a guide for an exam or lecture range, and every statement links to a source note.
- The guide clearly separates agreed, disputed (with majority and authoritative labels) and missing content.
- An instructor's endorsement, uploaded material or conflict resolution visibly changes what the next guide says or prioritizes.
- The evaluation script finds the planted gaps and conflicts in the test set.

---

## 9. Extension Compliance Summary (Requirements Analysis stage)

| Extension | Status | Notes |
|---|---|---|
| Security Baseline | Disabled (Q21: B) | Skipped and logged. TE-6 essentials are kept as NFR-2 (CQ12: A). |
| Resiliency Baseline | Disabled (Q22: B) | Skipped and logged. |
| Property-Based Testing | Enabled, full | **PBT-01 to PBT-08 and PBT-10: N/A at this stage.** They apply in Functional Design and Code Generation; candidate properties are recorded in NFR-5. **PBT-09 (framework selection): compliant.** Hypothesis is chosen for Python (NFR-5, D9). |
