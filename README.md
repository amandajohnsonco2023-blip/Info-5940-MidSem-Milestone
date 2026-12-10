# Info-5940-MidSem-Milestone

# Margins

Margins is a web platform where students in the same course pool their lecture notes, and an AI agent turns that shared pool into a study guide grounded in the course itself.

## Team

Nancy Khosla (nk549),
Amanda Johnson (alj73), 
Ram Vaidya (rmv42), 
Namra Shah (nns33),
Anushka Vijay (asv48)

**Coding agent:** Claude Code
**AI-DLC version:** v1.0.1

## Repository Guide

| Path | Contents |
|------|----------|
| `Vision.md` | Vision document (AI-DLC input) |
| `TechnicalEnvironment.md` | Technical environment document (AI-DLC input) |
| `CLAUDE.md`, `.aidlc-rule-details/` | AI-DLC v1.0.1 rule files for Claude Code |
| `aidlc-docs/inception/` | Inception artifacts: requirements, user stories, plans, application design, units of work |
| `aidlc-docs/audit.md`, `aidlc-docs/aidlc-state.md` | AI-DLC record of our inputs, approvals, and stage progress |
| `aidlc-docs/construction/` | Construction artifacts per unit: functional design, NFR requirements and design, code generation plans and summaries |
| `app/` | The Margins application (FastAPI, SQLite, Jinja2 templates, HTMX) |
| `tests/` | Unit, service, web, integration and property-based tests (pytest, Hypothesis) |

## Running Margins Locally

Margins runs on your own machine. It needs Python 3.12 or newer and [uv](https://docs.astral.sh/uv/). Pico.css and HTMX are committed under `app/static/`. From unit U2 on, importing a course website and indexing notes use the internet and Google Gemini; everything else works offline.

1. Install the dependencies:
   ```bash
   uv sync
   ```
2. Create your `.env` from the example and set a session secret of at least 32 characters:
   ```bash
   cp .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
   Paste the printed value into `SESSION_SECRET`. `.env` is git-ignored; never commit it.
   For notes and course websites (U2), also set `GEMINI_API_KEY` (see "Getting a Gemini API key" below). Put it only in your own `.env`, never in chat, commits or issues. Without a key the app still runs; uploaded notes are saved as "Indexing pending" and website imports fail with a retryable message.
3. Start the app:
   ```bash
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
3. Paste it into your `.env` after `GEMINI_API_KEY=`, with no quotes or spaces.
4. Check it: `uv run python scripts/check_model.py` should print three `PASS` lines.

New keys start on Google's free tier, which is enough for a demo. The free tier limits requests per minute; if a large course-site import leaves some pages "Indexing pending", wait a minute and click **Retry indexing** on those pages. A paid key only needs to replace the value in `.env`. Each team member uses their own free-tier key; never share or commit a key.

### Notes and course websites (unit U2)

- **Check the key and models:** `uv run python scripts/check_model.py` makes one function-calling round trip, one structured output and one embedding with your key, and prints pass or fail with timings (never the key). It is not part of the tests or CI.
- **Course website import:** creating a course with a website URL imports it automatically; course instructors can **Refresh** from the course page. Margins reads the entered page plus same-site pages in the same folder one level deep (at most 20 pages and 15 PDFs, 5 MB each, 5 minutes of fetching), respects `robots.txt`, and only fetches public `http`/`https` addresses on ports 80 and 443. Pages and PDFs it couldn't use are listed in the import's progress ("Skipped 2 of 15 PDFs (too large)").
- **Uploads:** `.md`, `.txt` (UTF-8) and typed `.pdf` files up to 5 MB and about 250,000 characters. Students choose "Anonymous classmate" (the default) or their name; course instructors' uploads are Instructor material with their name. After upload, Margins indexes the note and suggests up to two lectures to tag.
- **Known limitations:** when a site lists dated lectures without numbers, Margins numbers them by date, so a lecture inserted mid-semester shifts later numbers on Refresh; Refresh replaces all website sources; duplicate detection between website PDFs and instructor uploads only catches identical text; pages that need JavaScript may show no schedule.

### Study guides (unit U4)

- **Generate:** open a course's **Guides** tab and choose an exam or a lecture range (or "Whole course (by topic)" when the course has no schedule). The agent reads the outline, searches the notes, compares sources on the same topic and writes the guide; the progress panel shows each step, and the page opens the new version when it finishes. Every member of the course shares the same guide for a scope; **Regenerate** adds a version, and **Compare with previous** shows what changed.
- **Reading a guide:** every line ends with numbered citations that open the note. A line marked **No source** is not backed by a note, and sections with no source are left out (the guide says how many). Disagreements between sources are shown with every version and its sources; coverage gaps list lectures with no notes or fewer than `THIN_THRESHOLD` notes (default 2).
- **Settings:** `GUIDE_TIME_BUDGET_SECONDS` (default 150) limits how long the agent works before writing; `GEMINI_TIMEOUT_SECONDS` is now 60 by default because a guide is a long answer.
- **Deleting:** course instructors can delete a version or a whole guide.

### Chat and coverage (unit U5)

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

### When a unit changes the database

Margins creates its tables at startup and has no migration tool. New tables (such as U2's `sources`, `source_lecture_tags` and `passages`) are added to an existing database automatically. When a unit changes an existing table, stop the app, delete the database and start again (then run `uv run seed-demo` again if you want the demo data):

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
- Tests use their own temporary databases and a throwaway session secret. They never need `.env` or a Gemini key, and never use the network: they run against a fake model client and a fake internet, and any test that opens a real network connection or DNS lookup fails.

### Continuous integration

GitHub Actions (`.github/workflows/ci.yml`) runs `uv sync --locked`, `ruff check` and `pytest` with coverage (at least 80%) on every push and pull request, using `HYPOTHESIS_PROFILE=ci` and `TIMING_MARGIN=3`. It uses no repository secrets.

## Problem and Why an LLM Fits It

Students in the same course take notes on the same lectures, but each set of notes is incomplete in its own way: one student misses a definition, another skips a lecture, a third writes down an example incorrectly. When exams approach, students try to fill these gaps by trading notes in group chats, which leaves them with a pile of overlapping, inconsistently formatted, and sometimes contradictory documents and no clear picture of what the course actually expects them to know. Existing tools do not solve this. Shared drives store notes but do not reconcile them, and general-purpose chatbots summarize whatever one student uploads without knowing what the rest of the class wrote or what the course covers. Margins is for undergraduate students in lecture-based courses who want one trustworthy study guide built from the class's collective notes, and for professors and TAs who want a lightweight way to point students toward accurate material.

An LLM is the right tool because the core work is reading and reconciling unstructured text written by many different people. Notes vary in vocabulary, structure, and detail, so matching "the same idea" across them requires language understanding rather than keyword search. The system also has to judge which version of a conflicting explanation is more reliable, explain those judgments in plain language, and connect topics in the notes to topics listed on a course website. These are tasks rule-based software handles poorly and LLMs handle well, especially when their output is grounded in and cited back to the source notes.

## Planned LLM Integration

The central component is a study-guide agent. Rather than making a single summarization call, the agent decides which tools to use and in what order: it reads the course's lecture outline, searches the class's notes, instructor material, and course-website text for relevant passages, checks which lectures are missing or thin on notes, looks up each source's quality weight, and compares passages on the same topic to find disagreements. It then writes a study guide for an exam, a range of lectures, or the whole course, organized by lecture and topic. The guide merges overlapping notes, flags factual disagreements (definitions, formulas, numbers, claims, not rewording) with every version shown, cites the sources behind each section, and lists lectures with missing or thin coverage. A second feature, grounded chat, lets students ask questions about the class's material; the agent searches the same sources, follows the same trust order, answers with citations, and says explicitly when the materials do not cover a question.

The course website is imported once rather than fetched during each guide: when an instructor creates a course page or clicks refresh, Margins fetches the public site, same-site pages one level deep, and linked PDFs, extracts the lecture outline and any exams the site lists, and stores the page text as searchable website sources. Uploaded notes (Markdown, plain text, or text-based PDF) are split into passages and embedded for semantic search. The agent's tools are a course-outline lookup, semantic search over the course's sources, a coverage check, a passage comparison for conflicts, a source-weight lookup, and a lookup of conflicts instructors have already resolved. Deterministic logic stays in ordinary code: permission checks, the coverage check (a lecture with no tagged notes is "missing," one with fewer than two is "thin," and untagged notes do not count), and each note's quality weight, which combines upvotes, the "matches the slides" flag, instructor endorsements, and how often the note agrees with the rest of the class. Search results rank by relevance and quality weight, and website text ranks like an ordinary student note. When sources disagree, the agent follows a fixed precedence: instructor material first, then instructor-endorsed notes, then what most notes say, then notes flagged as matching the slides, then upvotes. Citations are checked in two layers: the agent cites the IDs of passages it retrieved, and code rejects any ID that does not match a stored source; readers then see note-level citations (the note title and uploader or "Anonymous classmate," or "Course website: page or file") that link to the full source. We will use the Google Gemini API through the official `google-genai` Python SDK: `gemini-3.5-flash-lite` for the study-guide agent, chat, and all other text generation, and `gemini-embedding-001` for semantic search. Google recommends `gemini-3.5-flash-lite` for new projects (`gemini-2.5-flash`, our original choice, is no longer available to new users), and we will confirm its function calling with a test call before building on it. Model IDs are settings in `.env`, so a later model change needs no code change. We chose one hosted provider over local Ollama models during Requirements Analysis so that prompts, tool schemas, and testing stay consistent across the team's laptops.

## Scope and Feasibility

By the final project deadline, Margins will let students sign up, join a course page with a student join code, upload typed notes (Markdown, plain text, or text-based PDF), tag them to one or more lectures with a suggestion from the system, and upvote classmates' notes or flag them as matching the slides. Instructor accounts are set up by our team, and TAs join with an instructor join code and get instructor permissions in that course. Instructors can upload their own slides, handouts, and notes as authoritative material, endorse notes, and resolve conflicts between notes. The system imports each course's lecture outline from its public website, along with exams when the site lists them; if no schedule is found, the course runs in topic-only mode without a coverage report. For an exam, a lecture range, or the whole course, a student can generate a cited study guide that reports missing and thin lectures and flags conflicts. Students can also ask questions in a grounded chat that draws on notes, instructor material, and the course website, and instructors get a per-lecture coverage view. Together these features form a complete loop, from contributing notes to studying from the class's combined knowledge, so the project is substantially more than a single LLM feature.

To keep the project achievable, we are deliberately leaving out features that add web-development work without strengthening the core product: comments and discussion threads, following users, notifications, real-time co-editing, handwriting recognition, mobile apps, and integration with Canvas or other systems that require login. We will demo with one or two courses whose websites are public. The product runs locally on our laptops, so we avoid cloud deployment work entirely. We also recognize that some courses restrict sharing materials; class pages are opt-in, and professor endorsement gives instructors a visible role in what is shared.

## Collaboration Plan

Our team will meet twice a week: one in-person working session on campus each week, used for AI-DLC sessions where we answer the agent's questions and review documents together, and one shorter online check-in over Zoom to review progress and plan next steps. Between meetings we will communicate in a shared imessage group chat. During Inception, one member runs the coding agent and commits changes while everyone takes part in decisions during shared sessions. During Construction, we will divide units of work among members, work on separate branches, and merge through pull requests that at least one other teammate reviews. We will rotate who leads discussion so that both product and technical decisions involve the whole team.
