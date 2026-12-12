# Margins

Margins is a web platform where students in the same course pool their lecture notes, and an AI agent turns that shared pool into a study guide grounded in the course itself. Every line of a guide cites the notes behind it, disagreements between notes are shown side by side, and lectures nobody took notes on are listed as gaps. Margins is our INFO 5940 final project; it runs locally on a laptop and uses Google Gemini for its AI features.

## Team

| Name | NetID |
|---|---|
| Amanda Johnson | alj73 |
| Nancy Khosla | nk549 |
| Ram Vaidya | rmv42 |
| Namra Shah | nns33 |
| Anushka Vijay | asv48 |

**Coding agent:** Claude Code
**Development workflow:** AI-DLC v1.0.1

## Repository Guide

This repository is named `Info-5940-MidSem-Milestone` because it started as our mid-semester submission; it now holds the finished project.

| Path | Contents |
|------|----------|
| `Vision.md` | Vision document (AI-DLC input) |
| `TechnicalEnvironment.md` | Technical environment document (AI-DLC input) |
| `CLAUDE.md`, `.aidlc-rule-details/` | AI-DLC v1.0.1 rule files for Claude Code |
| `aidlc-docs/inception/` | Inception artifacts: requirements, user stories, plans, application design, units of work |
| `aidlc-docs/construction/` | Construction artifacts per unit: functional design, NFR requirements and design, code generation plans and summaries; build and test instructions |
| `aidlc-docs/audit.md`, `aidlc-docs/aidlc-state.md` | AI-DLC record of our inputs, approvals, and stage progress |
| `app/` | The Margins application (FastAPI, SQLite, Jinja2 templates, HTMX) |
| `tests/` | Unit, service, web, integration and property-based tests (pytest, Hypothesis) |
| `scripts/` | Model check, planted-set generator and evaluation scripts |
| `reports/` | The committed evaluation report |
| `.env.example` | Settings template; copy it to `.env` |

## Problem and Why an LLM Fits It

Students in the same course take notes on the same lectures, but each set is incomplete in its own way: one student misses a definition, another skips a lecture, a third writes an example down wrong. Before exams, students trade notes in group chats and end up with a pile of overlapping, inconsistently formatted and sometimes contradictory documents, with no clear picture of what the course expects them to know. Shared drives store notes without reconciling them, and general-purpose chatbots summarize one student's upload without knowing what the rest of the class wrote or what the course covers. Margins is for undergraduates in lecture-based courses who want one trustworthy study guide built from the class's collective notes, and for professors and TAs who want a lightweight way to point students toward accurate material.

An LLM fits because the core work is reading and reconciling unstructured text written by many people. Matching "the same idea" across notes with different vocabulary and structure takes language understanding, not keyword search, and so does telling a factual disagreement from a rewording and connecting notes to the lectures on a course website. Margins keeps the model grounded: it only works from the class's own material, every claim it writes must cite a stored source, and ordinary code, not the model, decides permissions, trust weights and coverage.

## How Margins Uses LLMs

Margins uses the Google Gemini API through the official `google-genai` Python SDK: `gemini-3.5-flash-lite` for every text-generation call and `gemini-embedding-001` (3,072 dimensions) for semantic search. Our original choice, `gemini-2.5-flash`, is no longer available to new projects, so we switched during Construction (requirements D10). Model IDs are `.env` settings, so changing the model needs no code change. We use one hosted provider, not local models, so prompts, tool schemas and tests behave the same on every laptop (`TechnicalEnvironment.md` section 3).

- **Ingestion** (FR-3, FR-4; unit U2): when a course is created with a website URL, Margins imports the public site once (same-site pages one level deep and linked PDFs). The model extracts the lecture outline and any exams, and the page text is stored as searchable "Course website" sources. Uploaded notes (Markdown, plain text or typed PDF) are split into passages and embedded, and the model suggests up to two lectures to tag.
- **Retrieval and trust** (FR-5, FR-6; unit U3): search ranks passages by 0.8 × cosine similarity (computed in numpy) + 0.2 × the source's quality weight. The weight is computed by deterministic code from upvotes, "matches the slides" flags, instructor endorsements and how often a note agrees with the class majority; instructor material has the top weight. Each course has a "How sources are ranked" page generated from the same constants.
- **Study-guide agent** (FR-7; unit U4): a function-calling loop the team wrote on `google-genai`, with no LangChain or LlamaIndex. For an exam, a lecture range or the whole course, the agent decides which tools to call and when it has enough evidence. Its tools are `get_course_outline`, `list_sources_for_lecture`, `retrieve_passages`, `compare_passages`, `find_coverage_gaps`, `get_source_weights` and `get_resolved_conflicts`. Each run has caps on model steps and tool calls and a 150-second time budget; at a limit, the agent writes once more from what it has and the guide says it stopped early. Progress messages are written by code, never by the model.
- **Citations** (FR-7.3, FR-10.2): the model cites the IDs of passages it retrieved as `[P<id>]` markers, and code drops any ID that was not retrieved. Readers see numbered links to the note, labeled with its title and author ("Anonymous classmate", the uploader's name or "Course website: ..."). A section with no valid citation is left out and counted; an uncited line inside a cited section is marked **No source**.
- **Conflict detection** (FR-8; units U3 and U4): `compare_passages` sends the model up to 12 passages from at least 2 sources, with no titles or names, and records only factual differences (definitions, formulas, numbers, claims). A disagreement stores every version with quoted excerpts and the number of sources supporting it; the majority version is labeled "More commonly reported" and instructor material "Authoritative (instructor material)". Course instructors resolve disagreements, and later guides and chat use the chosen version.
- **Coverage** (FR-7.3, FR-9; units U4 and U5): missing and thin lectures are computed by code from tagged student notes (fewer than `THIN_THRESHOLD`, default 2, is thin), never by the model. Course instructors get a per-lecture **Coverage** tab and an **Analyze course** action that runs the comparison lecture by lecture without making a guide.
- **Cited chat** (FR-10; unit U5): the same agent loop with a smaller tool set (`get_course_outline`, `retrieve_passages`, `get_source_weights`, `get_resolved_conflicts`), a 15-second budget and one 30-second model attempt. Uncited sentences are removed; if nothing cited remains, chat replies "The course notes and website don't cover this question." Conversations are private to their author.
- **Evaluation** (NFR-5; unit U5): a script runs the live agent on a planted course and reports which planted gaps and conflicts it found (results below in Running Margins).

Note and website text is always passed to the model as content, never as instructions, and model output is rendered as Markdown with raw HTML disabled (FR-7.7, NFR-2).

**Sources:** `aidlc-docs/inception/requirements/requirements.md` (FR-3 to FR-10, NFR-2 to NFR-5, decisions D10-D19) and the unit designs in `aidlc-docs/construction/u2-content-ingestion/`, `u3-trust-and-retrieval/`, `u4-agent-core-and-study-guides/` and `u5-chat-coverage-and-evaluation/`.

## Final Scope

### What shipped

All 40 user stories in `aidlc-docs/inception/application-design/unit-of-work-story-map.md` were built, in five units merged into `main` one at a time.

| Unit | Driver | Stories | What it delivers | Pull request |
|---|---|---|---|---|
| U1 Platform and Access | Amanda Johnson | US-1.1 to 1.3, US-2.1 to 2.6, US-3.5 | Sign-up and login, seeded instructor accounts, courses, student and instructor join codes, TA access, course requests, the course outline page, `seed-demo`, CI | #10 |
| U2 Content Ingestion | Namra Shah | US-3.1 to 3.4, US-4.1 to 4.7 | Course website import (outline, exams, website sources), Refresh, note and instructor-material upload, lecture tagging and suggestions, anonymity, indexing, the Gemini model client | #11 |
| U3 Trust and Retrieval | Nancy Khosla | US-5.1 to 5.3, US-6.1, US-6.2, US-8.1, US-8.2 | Upvotes, slides flags, endorsements, quality weights and the ranking help page, weighted retrieval, conflict storage and resolution | #12 |
| U4 Agent Core and Study Guides | Ram Vaidya | US-7.1 to 7.6 | The agent loop and tools, cited study guides with disagreements and coverage gaps, versions, compare and delete | #13 |
| U5 Chat, Coverage and Evaluation | Anushka Vijay | US-9.1 to 9.3, US-10.1 to 10.3 | Cited private chat, the Coverage tab, Analyze course, notes worth reviewing, the planted-set evaluation | #14 |

### What changed during Construction, and why

No story was cut. These decisions changed the requirements and were carried back to them (`requirements.md` section 5):

- **Model (D10):** `gemini-3.5-flash-lite` replaced `gemini-2.5-flash`, which returns "no longer available to new users" for new Google AI Studio projects.
- **Trust (D14, U3):** upvotes use a simple saturating score instead of a Bayesian average, because it needs no course-wide statistics. Source precedence (instructor material, endorsed note, majority, slides flag, upvotes) only breaks ties inside a disagreement: versions are ordered by how many sources support them, so an endorsed note does not outrank a larger majority.
- **Guides (D17, U4):** the planned `cite_source` tool became `[P<id>]` markers checked by code, and `get_resolved_conflicts` was added so guides use instructors' resolutions. Instructors can delete a guide or version (US-7.6, added in U4).
- **Chat and evaluation (D13, D18, U5):** chat makes one 30-second model attempt within a 15-second search budget, because it answers inside the page request. The evaluation set is model-generated planted notes instead of real class notes, so it is repeatable and every planted fact is checked. Analyze course runs one lecture at a time, so its target became about 5 minutes for a 10-lecture course (NFR-3; measured 154-251 seconds).
- **Platform and ingestion (D15, D16):** details such as password limits, local copies of Pico.css and HTMX, and the import limits, recorded in the requirements.

### Known limitations

From the team's open items (`aidlc-docs/construction/plans/final-carry-back-plan.md`):

- Refresh re-creates every website source, so upvotes, flags, endorsements and resolved disagreements on website pages are lost.
- Disagreements found by Analyze course do not appear in guides; a guide shows only what its own run compared plus resolved ones.
- A course's website URL can't be added or corrected after the course is created.
- Planted conflict recall was 3, 4 and 3 of 5 over three runs, against a target of 4 of 5; the model decides what to compare, so results vary.
- Chat response time was estimated, not measured. There is no password change.

### Out of scope

University SSO and verified instructor identity; handwritten or scanned notes, audio and video; login-protected sites such as Canvas; scheduled site syncing and hand-edited outlines; guides or search across courses; quizzes and flashcards; co-editing, comments, following and notifications; mobile apps; cloud deployment; plagiarism checks; fine-tuning; downvotes (`requirements.md` section 6).

## How We Worked Together

- **One AI-DLC workflow, one driver at a time.** Our course required a single workflow, so we built the units one after another instead of in parallel. The early Inception stages (requirements, user stories and workflow planning) ran as team sessions; Anushka Vijay drove Application Design and Units Generation. In Construction, the driver rotated by unit: U1 Amanda Johnson, U2 Namra Shah, U3 Nancy Khosla, U4 Ram Vaidya, U5 Anushka Vijay (`aidlc-docs/aidlc-state.md`, Unit Sequence).
- **Pull requests with owner review.** Each unit was built on its own branch and merged into `main` through a pull request reviewed by a teammate (pull requests #10 to #14). When a later unit changed an earlier unit's files, that unit's owner reviewed those edits. CI ran ruff and the tests with coverage on every pull request.
- **Approvals recorded in `audit.md`.** Every stage approval, answer to a question and change request is logged in `aidlc-docs/audit.md` with the raw input and a timestamp, and stage progress is tracked in `aidlc-docs/aidlc-state.md`.
- **After the units.** Build and Test (#15), carrying Construction decisions back to the requirements and stories (#16, #19), a UI polish change request (#17), a state-file cleanup (#18) and updates to earlier units' designs made stale by later units (#20) went through the same pull-request process.

## Running Margins Locally

Margins runs on your own machine. It needs Python 3.12 or newer and [uv](https://docs.astral.sh/uv/). Pico.css and HTMX are committed under `app/static/`. Importing a course website, indexing notes, study guides, chat and Analyze course use the internet and Google Gemini; everything else works offline.

1. Install the dependencies:
   ```bash
   uv sync --locked
   ```
2. Create your `.env` from `.env.example` and set a session secret of at least 32 characters:
   ```bash
   cp .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
   Paste the printed value after `SESSION_SECRET=`. `.env` is git-ignored; never commit it.
   Then set `GEMINI_API_KEY` to your own key (see "Getting a Gemini API key" below). Put it only in your own `.env`, never in chat, commits or issues. To run without the model, leave the line empty (`GEMINI_API_KEY=`); the placeholder copied from `.env.example` does not count as empty. Without a key, uploaded notes are saved as "Indexing pending" and website imports fail with a retryable message.
3. Load the demo data (optional, see below) and start the app:
   ```bash
   uv run seed-demo
   uv run fastapi dev app/main.py
   ```
   Then open <http://127.0.0.1:8000>. The database is created at `data/margins.db` the first time the app starts.

### Demo data

```bash
uv run seed-demo
```

This creates a demo course, "Applied Machine Learning (Demo)" (DEMO 5940, Fall 2026), with 12 lectures and three exams (one with an incomplete lecture range), and these accounts. **These are local demo passwords only. Never use them for a real account.**

| Role | Email | Password |
|---|---|---|
| Instructor | `demo.instructor@margins.example` | `demo-instructor-pw` |
| Student | `demo.student1@margins.example` | `demo-student-pw` |
| Student | `demo.student2@margins.example` | `demo-student-pw` |

Running it again changes nothing. The command also prints the course's join codes.

### Instructor accounts

Instructor accounts are created by the team, never through the website. Write a CSV file with the header `email,display_name`:

```csv
email,display_name
ada.lovelace@example.edu,Prof. Lovelace
```

Then run:

```bash
uv run seed-instructors instructors.csv
```

The whole file is checked first; if any row is invalid, the command lists every problem with its line number and changes nothing. A new email gets an instructor account with a temporary password, **printed once** in the terminal; hand it to the instructor directly. An existing account keeps its password and is marked as an instructor. Running the command again with the same file changes nothing.

### Getting a Gemini API key

Margins uses Google Gemini (`gemini-3.5-flash-lite` for text, `gemini-embedding-001` for embeddings).

1. Go to [Google AI Studio](https://aistudio.google.com/apikey) and sign in with a Google account. If a university account is blocked from AI Studio, use a personal Google account.
2. Click **Create API key** (let it create a new Google Cloud project if it asks) and copy the key.
3. Paste it into your `.env` after `GEMINI_API_KEY=`, replacing the placeholder, with no quotes or spaces.
4. Check it: `uv run python scripts/check_model.py` should print three `PASS` lines.

New keys start on Google's free tier, which is enough for a demo. The free tier limits requests per minute; if a large course-site import leaves some pages "Indexing pending", wait a minute and click **Retry indexing** on those pages. A paid key only needs to replace the value in `.env`. Each team member uses their own free-tier key; never share or commit a key.

### Notes and course websites

- **Check the key and models:** `uv run python scripts/check_model.py` makes one function-calling round trip, one structured output and one embedding with your key, and prints pass or fail with timings (never the key). It is not part of the tests or CI.
- **Course website import:** creating a course with a website URL imports it automatically; course instructors can **Refresh** from the course page. Margins reads the entered page plus same-site pages in the same folder one level deep (at most 20 pages and 15 PDFs, 5 MB each, 5 minutes of fetching), respects `robots.txt`, and only fetches public `http`/`https` addresses on ports 80 and 443. Pages and PDFs it couldn't use are listed in the import's progress ("Skipped 2 of 15 PDFs (too large)").
- **Uploads:** `.md`, `.txt` (UTF-8) and typed `.pdf` files up to 5 MB and about 250,000 characters. Students choose "Anonymous classmate" (the default) or their name; course instructors' uploads are Instructor material with their name. After upload, Margins indexes the note and suggests up to two lectures to tag.
- **Known limitations:** when a site lists dated lectures without numbers, Margins numbers them by date, so a lecture inserted mid-semester shifts later numbers on Refresh; Refresh replaces all website sources; duplicate detection between website PDFs and instructor uploads only catches identical text; pages that need JavaScript may show no schedule.

### Study guides

- **Generate:** open a course's **Guides** tab and choose an exam or a lecture range (or "Whole course (by topic)" when the course has no schedule). The agent reads the outline, searches the notes, compares sources on the same topic and writes the guide; the progress panel shows each step, and the page opens the new version when it finishes. Every member of the course shares the same guide for a scope; **Regenerate** adds a version, and **Compare with previous** shows what changed.
- **Reading a guide:** every line ends with numbered citations that open the note. A line marked **No source** is not backed by a note, and sections with no source are left out (the guide says how many). Disagreements between sources are shown with every version and its sources; coverage gaps list lectures with no notes or fewer than `THIN_THRESHOLD` notes (default 2).
- **Settings:** `GUIDE_TIME_BUDGET_SECONDS` (default 150) limits how long the agent works before writing; `GEMINI_TIMEOUT_SECONDS` (default 60) is the timeout for one text-generation request, long enough for a full guide.
- **Deleting:** course instructors can delete a version or a whole guide.

### Chat and coverage

- **Chat:** every course member has a **Chat** tab. Ask a question in your own words; the answer comes only from the class's notes, instructor material and course website, with numbered citations that jump to the source list and open the note. If the materials don't cover the question, Chat says "The course notes and website don't cover this question."; if they cover only part, it answers that part and says what isn't covered. Follow-up questions keep the last three exchanges as context. Conversations are private: other students and instructors can't open them.
- **Coverage (course instructors):** the **Coverage** tab shows each lecture's tagged notes, endorsed notes, instructor material and open or resolved disagreements, labeled Missing, Thin or Covered. **Analyze course** checks each lecture for factual disagreements between sources without making a guide (about 3-4 minutes for 10 lectures on the free tier); if the AI service fails partway, **Retry the remaining lectures** continues where it stopped. "Notes worth reviewing" lists up to 10 unendorsed notes by weight with an **Endorse** button.
- **Settings:** `CHAT_TIME_BUDGET_SECONDS` (default 15) limits how long the chat agent searches before answering; `CHAT_MODEL_TIMEOUT_SECONDS` (default 30) is the timeout for chat's model calls, which are tried once.

### Evaluation (NFR-5)

The evaluation runs the live agent on a planted course and reports which planted gaps, conflicts and the instructor-material contradiction it found. It needs your own `GEMINI_API_KEY` in `.env`, uses a temporary database (never `data/margins.db`) and is not part of the tests or CI.

```bash
uv run python scripts/generate_planted_set.py --check
uv run python scripts/evaluate.py
```

- The planted course ("Applied Machine Learning", 10 lectures, 30 student notes and one instructor handout) is described in `tests/fixtures/planted_set/manifest.toml`. Its notes were generated once by the model with `generate_planted_set.py`, checked for every planted fact, reviewed and committed, so every run uses the same notes. `--check` only re-runs the fact check.
- `evaluate.py` takes about 6-8 minutes on the free tier and writes `reports/evaluation-<date>.md` (git-ignored; the team committed the report it cites, `reports/evaluation-2026-12-10-2032.md`).
- Results on 2026-12-10 over three runs: planted conflicts found 3, 4 and 3 of 5; every planted missing and thin lecture reported; chat probes 7, 8 and 8 of 8. Results vary between runs because the model decides what to compare.

### Resetting the database

Margins creates its tables at startup and has no migration tool. New tables are added to an existing database automatically. When a code change alters an existing table, stop the app, delete the database and start again (then run `uv run seed-demo` again if you want the demo data):

```bash
rm data/margins.db*
```

### Running the tests

```bash
uv run ruff check
uv run pytest --cov
```

- `HYPOTHESIS_PROFILE=ci` runs the property-based tests with more examples and a fixed seed (as CI does). The default `dev` profile is faster.
- `TIMING_MARGIN=3` multiplies the time limits of the timed tests (marked `timed`). Use it on a slower machine; CI sets it to 3. Skip them with `-m "not timed"`.
- To run exactly what CI runs: `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov`.
- Tests use their own temporary databases and a throwaway session secret. They never need `.env` or a Gemini key, and never use the network: they run against a fake model client and a fake internet, and any test that opens a real network connection or DNS lookup fails.

### Continuous integration

GitHub Actions (`.github/workflows/ci.yml`) runs `uv sync --locked`, `ruff check` and `pytest` with coverage (at least 80%) on every push and pull request, using `HYPOTHESIS_PROFILE=ci` and `TIMING_MARGIN=3`. It uses no repository secrets.
