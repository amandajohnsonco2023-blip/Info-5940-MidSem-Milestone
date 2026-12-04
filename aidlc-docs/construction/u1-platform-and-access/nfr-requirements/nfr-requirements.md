# U1 Platform and Access: NFR Requirements

**Unit**: U1 Platform and Access (C1 Web Shell and Auth, C2 Accounts, C3 Courses and Membership, C15 Jobs and Progress)
**Inputs**: `requirements.md` NFR-1 to NFR-7; U1 functional design (`business-rules.md` BR-x, testable properties P-x); answers Q1-Q16 in `construction/plans/u1-platform-and-access-nfr-requirements-plan.md`
**Extensions**: Property-Based Testing (full). Security Baseline and Resiliency Baseline disabled; the NFR-2 essentials still apply.

Each requirement has an ID, a measurable check, and its trace. Library choices are in `tech-stack-decisions.md`.

---

## 1. Scale and Performance

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U1-PERF-1 | Designed for demo scale only: 1-2 courses, 10-30 users, about 25 lectures and 3 exams per course, a few hundred job events. No caching, pagination or connection pooling beyond SQLite defaults. | Route tests run against a database seeded at that size | NFR-3 |
| U1-PERF-2 | Every U1 page and HTMX partial (sign-up and login pages, My courses, join, create course, course page, lecture page, course settings with join codes, request a course, requested courses, job status; no members page, since no story asks for one (team decision at Code Generation review, 2026-12-04)) responds in **under 1 second** locally at demo scale. Login and sign-up are allowed the bcrypt time on top (about 0.2-0.3 s at cost 12). | One route test per page with the demo-scale data asserts elapsed time < 1 s × `TIMING_MARGIN` (test bcrypt cost 4); see U1-TEST-7 | NFR-3 |
| U1-PERF-3 | The job-status partial is cheap enough to poll every 1.5 s: one query for the job, one for its latest event; under 100 ms locally. | Route test asserts elapsed time < 0.1 s × `TIMING_MARGIN` with 200 events on the job; see U1-TEST-7 | BR-8.10, NFR-3 |
| U1-PERF-4 | bcrypt cost is **12** in the app and **4** in tests (Q2: A). The cost is a setting (`BCRYPT_ROUNDS`, default 12, minimum 4). | Unit test: a hash made by the app has `$2b$12$` prefix; test settings use 4 | BR-2.2 |

## 2. Security (NFR-2 essentials)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U1-SEC-1 | Passwords are hashed with the `bcrypt` package directly, through U1's `hash_password` / `verify_password` (Q1: A). No passlib. Passwords outside 8-72 UTF-8 bytes are rejected before hashing, never truncated. | P-2.3, P-2.4; dependency list review | BR-2.1, BR-2.2 |
| U1-SEC-2 | Sessions use Starlette `SessionMiddleware` signed with `SESSION_SECRET`; the session holds only `user_id` and `login_at` (Q3: A), plus, between a redirect and the next page, any pending flash messages (plain user-facing text such as "Course created"; never secrets; Code Generation note, 2026-12-04). Cookie: `HttpOnly`, `SameSite=Lax`, `max_age` 7 days, not `Secure` (the app runs on plain `http://127.0.0.1`). | Route tests inspect the `Set-Cookie` header | BR-2.8 |
| U1-SEC-3 | U1 code rejects a session whose `login_at` is 7 days old or more, even though Starlette re-sends the cookie on each response. A tampered or unsigned cookie is treated as signed out. | P-1.2; example tests for expired and tampered cookies | BR-2.9 |
| U1-SEC-4 | The app refuses to start if `SESSION_SECRET` is missing or shorter than 32 characters, with a message telling the developer how to generate one (`python -c "import secrets; print(secrets.token_urlsafe(32))"`). | Unit test of settings loading (missing and short); start-command test: `fastapi dev app/main.py` without `SESSION_SECRET` exits with the help text (Code Generation review fix, 2026-12-04) | Q3: A, NFR-2 |
| U1-SEC-5 | No CSRF tokens (Q4: A). Protection is the `SameSite=Lax` cookie plus a strict rule: **every state change is a POST**; no GET route changes data. Accepted risk: another page served from the same site (`127.0.0.1` on another port) could submit forms; acceptable for a local demo with the Security Baseline off. | Route test lists every GET route and checks none writes to the database; code review | BR-2.10, BR-7.x |
| U1-SEC-6 | Email syntax uses the hand-written BR rule (one `@`, non-empty local part, domain with a dot, max 254 chars) after normalization (Q5: A). No `email-validator` call. | P-2.1, P-2.2; example tests | BR-1.1, sign-up fields |
| U1-SEC-7 | Every form field has a Pydantic type and length limit matching the functional design field tables. | Example tests at each limit | NFR-2 |
| U1-SEC-8 | Join codes and temporary instructor passwords are generated with `secrets`, never `random`. (The fixed demo passwords of U1-MAINT-4 are the only non-random passwords.) | Code review; ruff rule `S311` enabled | BR-2.15, BR-4.1 |
| U1-SEC-9 | Never logged, printed in errors, or sent to a template: passwords, password hashes, `SESSION_SECRET`, cookie values, `GEMINI_API_KEY` (Q9: A). Temporary instructor passwords are printed only once by the seeding command. | Log-capture test: sign-up, failed login, seeding and a forced 500 produce no secret strings in `caplog` | BR-2.11, NFR-2 |
| U1-SEC-10 | Safe rendering: Jinja2 autoescape on for every template; no `\|safe` on user or model content; `render_markdown` with raw HTML off and only `http`, `https`, `mailto` links. | P-1.1; ruff/grep check in CI for `\|safe` in templates | BR-9.1 to BR-9.3 |
| U1-SEC-11 | URL syntax check without DNS (`check_public_url_syntax`) for course and request URLs. | P-3.7 | BR-3.4 |
| U1-SEC-12 | Open redirect prevention on the `next` parameter. | P-2.5 | BR-2.12 |
| U1-SEC-13 | Login has no attempt limit (accepted for the MVP). | n/a (documented exception) | BR-2.7 |

## 3. Reliability and Data

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U1-REL-1 | SQLite runs in **WAL** journal mode with `busy_timeout = 5000` ms and `foreign_keys = ON`, set on every new connection (Q6: A). One database file at `data/margins.db`, git-ignored; the `data/` folder is created on startup if missing. | Test opens a connection from the app engine and reads the three PRAGMAs | NFR-1, BR-8.5 |
| U1-REL-2 | A background job writing while a page reads does not raise "database is locked" at demo scale. | Test runs a job that adds 50 events while 50 status reads run in another thread; no `OperationalError` | Q6: A, BR-8.10 |
| U1-REL-3 | Schema is created with `SQLModel.metadata.create_all` on startup (Q7: A). New tables in later units appear automatically. When a unit **changes an existing table**, the developer deletes `data/margins.db` and runs `seed-demo` again; the README documents this and the unit's code summary says when it is needed. No Alembic. | README check at Build and Test | Q7: A |
| U1-REL-4 | On startup, every `queued` or `running` job is marked `failed` with "This task was interrupted. Please try again." | P-15.1 (startup recovery command) | BR-8.6 |
| U1-REL-5 | `JobRunner` never lets an exception escape; any exception leaves the job `failed` with a user message, and the traceback is logged at ERROR with the job ID. | P-15.2; log-capture test | BR-8.5 |
| U1-REL-6 | Any unhandled exception in a request gives the 500 page "Something went wrong. Please try again." and an ERROR log with the traceback; the server keeps running. | Route test with a failing dependency | BR error mapping |
| U1-REL-7 | Multi-row changes that must happen together (course plus membership plus codes; request marked `created` with its course; `replace_structure`) run in one transaction; a failure leaves nothing half-written. | Example tests that force a failure midway | BR-3.3, BR-5.6, BR-6.2, BR-6.5 |

## 4. Logging and Observability

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U1-LOG-1 | Python `logging` to the console only, level INFO, format `%(asctime)s %(levelname)s %(name)s: %(message)s` (Q9: A). No log files. | Code review | Q9: A |
| U1-LOG-2 | INFO events: startup (database path, journal mode, number of interrupted jobs marked failed), sign-up, login success, login failure (normalized email only), logout, course created, join (user ID, course ID, resulting role), join code regenerated, course request submitted/created/dismissed, job queued/started/succeeded/failed (job ID, kind, course ID). | Log-capture tests for login failure and job failure | Q9: A |
| U1-LOG-3 | ERROR: full traceback for unhandled request exceptions and failed jobs. | U1-REL-5, U1-REL-6 tests | BR-8.5 |
| U1-LOG-4 | Secrets rule U1-SEC-9 applies to every log line. | U1-SEC-9 test | BR-2.11 |

## 5. Usability and Accessibility

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U1-UX-1 | Styling: **Pico.css** (classless build, v2) committed under `app/static/`, plus a small `app/static/app.css` for project rules (Q12: B). No npm, no CDN. | File present; `base.html` links only local files | NFR-1, NFR-6 |
| U1-UX-2 | `app.css` keeps a visible focus outline on every focusable element (never `outline: none` without a replacement), shows field errors as text with a "⚠" icon plus words, and gives role labels and status badges a text label (never color alone). Pico's `aria-invalid` styling is used together with the error text. | Template review; route test that an invalid form returns the error text and `aria-describedby` | NFR-6, frontend-components |
| U1-UX-3 | HTMX is a pinned copy `app/static/htmx.min.js` (HTMX 2.x, exact version recorded in `tech-stack-decisions.md` when downloaded), committed (Q10: A). The app works with no internet connection. | `base.html` links only local files; manual offline check at Build and Test | NFR-1, NFR-6 |
| U1-UX-4 | Pages still work without JavaScript for the core forms (sign-up, login, join, create course, request): forms are normal POSTs that HTMX enhances with `hx-post` (U1 NFR Design D5); HTMX also does the partial updates (job polling, code regeneration, dismiss). | Route tests post forms without HTMX headers | NFR-6 |
| U1-UX-5 | All timestamps are stored in UTC (timezone-aware) and shown in **America/New_York** (Q11: A): dates as "Tue, Sep 2", times as "3:05 PM", date and time as "Tue, Sep 2, 3:05 PM". Formatting lives in pure Jinja filters (`local_date`, `local_time`, `local_datetime`) that do not use platform-specific `strftime` codes such as `%-d`. Lecture and exam dates from the course outline are calendar dates and are shown without time zone conversion. | Example tests including both DST changeover days and a UTC time that falls on the previous New York day | Q11: A, NFR-6 |
| U1-UX-6 | Every form field has a visible label; every control is reachable by keyboard; semantic HTML (`nav`, `main`, `table` with headers, `button` for actions). | Template review checklist at Code Generation | NFR-6 |

## 6. Maintainability

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U1-MAINT-1 | Layering: routes call services; services hold business rules and re-check permissions (`can`); pure helpers (normalization, join codes, URL checks, exam ranges, session expiry, time formatting) have no database or framework imports. | Code review; import check test for pure modules | NFR-7, BR-7.5 |
| U1-MAINT-2 | Dependencies: lower bounds in `pyproject.toml`, exact versions in the committed `uv.lock`; upgrades only through a PR that runs `uv lock --upgrade` (Q16: A). CI installs with `uv sync --locked`. | CI fails if `uv.lock` is out of date | NFR-1 |
| U1-MAINT-3 | `ruff check` is clean (rules listed in `tech-stack-decisions.md`). | CI | NFR-5 |
| U1-MAINT-4 | A **`seed-demo`** command (`uv run seed-demo`) creates, on an empty or existing database: a demo instructor, two demo students, and one course with a seeded outline (lectures and exams, including one exam with an incomplete range); the students are members; it prints the course name, both join codes and the three logins (Q8: A). It is idempotent: running it again finds the demo users and course and changes nothing. The demo accounts use fixed passwords printed by the command and listed in the README, so the README test and the video demo are repeatable. The README labels them as **local demo passwords only**, never to be used for real accounts, and the command prints the same warning. The command logic is a service function that tests call with their own temporary database. | Example test: two runs give the same rows; outline contains an `incomplete` exam; README check at Build and Test for the "local demo passwords only" label | Q8: A, CP1 |
| U1-MAINT-5 | Settings (`SESSION_SECRET`, `BCRYPT_ROUNDS`, `DATABASE_URL`, later `GEMINI_*`) are read in one place from the environment and `.env`; `.env.example` lists every setting with a placeholder. | Unit test of settings; `.env.example` review | NFR-2, NFR-7 |

## 7. Testability and Quality (NFR-5, PBT)

| ID | Requirement | How it is checked | Trace |
|---|---|---|---|
| U1-TEST-1 | Coverage: 80% or more, measured on business logic only (Q15: A): `app/*/services.py`, pure helper modules, `app/jobs/`. Excluded from the measured set (but still tested by route tests): route modules, templates, `app/main.py`, CLI wrapper modules. `--cov-fail-under=80` in CI. | CI coverage step | NFR-5 |
| U1-TEST-2 | Hypothesis profiles in `tests/conftest.py` (Q13: A): `dev` (100 examples, random seed; Hypothesis prints the failing seed and shrunk example) and `ci` (200 examples, `derandomize=True`, `print_blob=True`). `HYPOTHESIS_PROFILE` selects the profile; default `dev`. Shrinking is never disabled. `deadline=None` only on bcrypt and database-backed property tests (P-2.3, P-2.6, P-3.11, P-3.12, P-15.1, P-15.2), each with a comment saying why. | Config review; CI log shows `ci` profile | PBT-08, PBT-09 |
| U1-TEST-3 | All U1 properties P-1.1, P-1.2, P-2.1 to P-2.6, P-3.1 to P-3.13, P-15.1 to P-15.3 are implemented as Hypothesis tests, with shared strategies in `tests/strategies.py`. | Code Generation plan maps each P-x to a test | PBT-01 to PBT-07, PBT-10 |
| U1-TEST-4 | **CI** (Q14: A): a GitHub Actions workflow `.github/workflows/ci.yml` runs on every push and pull request: `uv sync --locked`, `uv run ruff check`, `uv run pytest` with `HYPOTHESIS_PROFILE=ci` and the coverage threshold. It needs **no secrets**: no `GEMINI_API_KEY` is defined, tests set their own throwaway `SESSION_SECRET`, and any LLM use in later units goes through `FakeModelClient`. | Workflow file review; first CI run green | PBT-08, NFR-5 |
| U1-TEST-5 | Tests use a fresh temporary SQLite database per test (file in `tmp_path`, same PRAGMAs as the app) and never touch `data/margins.db`. | Fixture review | U1-REL-1 |
| U1-TEST-6 | CP1 integration test covers the checkpoint journey with `seed-demo`-style setup. | CP1 test | CP1 |
| U1-TEST-7 | Timed tests (U1-PERF-2, U1-PERF-3) keep the real targets but multiply each limit by a safety margin read from the `TIMING_MARGIN` environment variable (default 1). The CI workflow sets `TIMING_MARGIN=3`, so shared GitHub Actions runners do not fail the build when the app is fine. A teammate on a slower machine (for example a Chromebook Linux container) may set the same variable locally. The test failure message shows the measured time, the target and the margin. Each timed test takes the fastest of 3 runs after one warm-up request, to reduce noise. | Fixture review; CI workflow sets the variable | NFR-3 (team review 2026-12-04) |

---

## 8. Not Applicable to U1

| Area | Why |
|---|---|
| Availability, failover, disaster recovery | Local, single-process demo app (NFR-1); Resiliency Baseline off |
| Horizontal scaling, load balancing | Demo scale only (NFR-3) |
| Gemini errors, timeouts and agent limits (NFR-4) | No model calls in U1; C9 Model Client arrives in U2 |
| Upload allowlist and size cap | Uploads arrive in U2 |
| Fetching rules after DNS resolution | U2 (`validate_public_url`); U1 only does the syntax check |

## 9. Extension Compliance (this stage)

| Rule | Status | Note |
|---|---|---|
| PBT-09 Framework selection | Compliant | Hypothesis, with the pytest plugin; strategies, shrinking and seed reproducibility documented in `tech-stack-decisions.md` |
| PBT-08 Shrinking and reproducibility | Compliant (requirements set) | U1-TEST-2 and U1-TEST-4; verified at Code Generation and Build and Test |
| PBT-01 to PBT-07, PBT-10 | N/A at this stage | Properties were identified in Functional Design; tests are written at Code Generation (U1-TEST-3) |
| Security Baseline | Disabled | Skipped per `aidlc-state.md`; NFR-2 essentials kept above |
| Resiliency Baseline | Disabled | Skipped per `aidlc-state.md` |
