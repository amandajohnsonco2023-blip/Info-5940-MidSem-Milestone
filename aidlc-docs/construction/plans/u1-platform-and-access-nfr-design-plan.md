# U1 Platform and Access: NFR Design Plan

**Stage**: CONSTRUCTION - NFR Design (unit U1)
**Unit**: U1 Platform and Access (C1 Web Shell and Auth, C2 Accounts, C3 Courses and Membership, C15 Jobs and Progress)
**Owner (driver)**: Amanda Johnson
**Inputs**: approved `construction/u1-platform-and-access/nfr-requirements/` (`nfr-requirements.md`, `tech-stack-decisions.md`); approved functional design; `component-methods.md`
**Extensions**: Property-Based Testing enabled (full). At this stage no PBT rule produces new artifacts; the design must keep PBT-08 (seeded, shrinking runs in CI) and the pure-function boundaries the properties rely on. Security Baseline and Resiliency Baseline disabled.

**Already decided (not asked again):** bcrypt cost 12/4; Starlette `SessionMiddleware` with `login_at` check; no CSRF tokens, POST-only changes; SQLite WAL + `busy_timeout` 5 s + foreign keys; `create_all`, no Alembic; console logging at INFO; Pico + committed HTMX; America/New_York display; Hypothesis `dev`/`ci` profiles; GitHub Actions CI with `TIMING_MARGIN=3`; `seed-demo`; `pydantic-settings`; `tzdata` everywhere.

**Category review (all five required categories):**

| Category | Applies to U1? | Questions |
|---|---|---|
| Resilience patterns | Yes: background jobs, startup recovery, unhandled errors | Q1, Q2, Q3 |
| Scalability patterns | Mostly no: demo scale, one process, local only (NFR-3). Only bounded job concurrency matters | Q2 |
| Performance patterns | Yes: page and polling targets (U1-PERF-2, U1-PERF-3) | Q4, Q5 |
| Security patterns | Yes: auth dependencies, signed-out handling with HTMX, uniqueness rules, log redaction | Q6, Q7, Q8, Q9 |
| Logical components | Yes: job runner, database session and transaction boundary, settings and clock, error handling | Q1, Q10, Q11, Q12 |

---

## Part A: Plan Steps

- [x] Step 1: Analyze the approved NFR requirements and tech stack decisions for U1
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed)
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u1-platform-and-access/nfr-design/`
  - [x] `nfr-design-patterns.md`: resilience, performance, security and testability patterns, each traced to U1-NFR IDs and BR-x
  - [x] `logical-components.md`: job runner and executor, database engine and session/transaction boundary, settings and clock, auth dependencies, error and HTMX response handling, logging, static assets; with a text diagram
- [x] Step 7: Present completion message (with extension compliance summary)
- [x] Step 8: Wait for explicit approval
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Fill in the letter after each `[Answer]:` tag. Choose "Other" and describe if no option fits.

### Resilience and Jobs

## Question 1
What should run background jobs? (`JobRunner.start(background, job, work)` in `component-methods.md` currently takes FastAPI `BackgroundTasks`.)

A) A dedicated `ThreadPoolExecutor` owned by `JobRunner`, created when the app starts and shut down when it stops. Jobs start right after the job row is committed, independent of the request; tests can run a job synchronously with an inline executor. `component-methods.md` changes `JobRunner.start(job, work)` (no `background` argument)

B) FastAPI `BackgroundTasks` as currently written: the job runs in the request's worker thread pool after the response is sent

C) Other (please describe after [Answer]: tag below)

[Answer]: A: a thread pool owned by JobRunner keeps 2-minute jobs independent of the request that started them. Please update JobRunner.start in component-methods.md and log that change in audit.md.

## Question 2
How many jobs may run at the same time? (Later units run 2-minute guide and analysis jobs that call Gemini.)

A) At most 4 at once; extra jobs wait as `queued` with "Waiting to start..." shown. The limit is a setting (`JOB_MAX_WORKERS`, default 4)

B) No limit

C) Other (please describe after [Answer]: tag below)

[Answer]: A: 4 workers is plenty at demo scale. Because it's a setting (JOB_MAX_WORKERS), we can lower it later if the Gemini free-tier rate limits or a slower laptop like our Chromebook need it.

## Question 3
Should a failed job, or a database write that hits "database is locked" after the 5-second wait, be retried automatically?

A) No automatic retries in U1: the job fails with its user message and the user clicks retry (BR-8.9). The 5-second `busy_timeout` is the only wait. Later units decide their own retries for Gemini calls (NFR-4)

B) Retry a job once automatically before marking it failed

C) Other (please describe after [Answer]: tag below)

[Answer]: A: no automatic retries in U1. The Gemini client in U2 will handle retries for model calls, and retrying at both levels could multiply our API usage. Users can click retry.

### Performance

## Question 4
How should the job-status partial stop polling when the job is done? (BR-8.9, BR-8.10)

A) The active partial carries `hx-get` with `hx-trigger="every 1.5s"` and `hx-swap="outerHTML"`; when the job is final, the server returns the final partial **without** the trigger, so polling stops by itself

B) Keep the trigger on the page and return HTTP status 286, which tells HTMX to stop polling

C) Other (please describe after [Answer]: tag below)

[Answer]: A: the final partial simply leaves out the polling trigger, so polling stops without extra JavaScript.

## Question 5
Which database indexes should U1 add beyond primary keys and unique constraints? (U1-PERF-2, U1-PERF-3)

A) Only those the U1 queries use: `Membership(user_id)`, `Lecture(course_id, number)`, `Exam(course_id)`, `Job(course_id, kind, status)`, `JobEvent(job_id, id)`, `CourseRequest(status, created_at)`. The timed tests confirm the targets; no other tuning

B) None beyond keys; add indexes only if a timed test fails

C) Other (please describe after [Answer]: tag below)

[Answer]: A: only the indexes U1's queries actually use; later units add their own.

### Security

## Question 6
How should signed-out requests be redirected when the request came from HTMX? (A normal 303 redirect inside an HTMX request would swap the login page into a small part of the page.)

A) One exception handler for "not signed in": normal requests get `303` to `/login?next=<path>`; HTMX requests (header `HX-Request: true`) get `204` with an `HX-Redirect: /login?next=<current page>` header so the whole page goes to login

B) Always return `303`; accept the odd partial swap

C) Other (please describe after [Answer]: tag below)

[Answer]: A: HX-Redirect sends a signed-out user to the login page instead of swapping a login form into part of a page.

## Question 7
How should "at most one active job per course and exclusive kind" (BR-8.4) be guaranteed, given that two clicks could arrive at the same time?

A) A partial unique index in SQLite on `Job(course_id, kind)` where `status IN ('queued','running') AND kind IN ('site_import','course_analysis')`. `JobService.create` inserts; on an integrity error it loads the active job and raises `JobAlreadyActive(job_id)`

B) A check-then-insert in `JobService.create` only (a rare race could create two jobs)

C) Other (please describe after [Answer]: tag below)

[Answer]: A: a partial unique index enforces one active job per course and kind in the database itself, which also covers two quick clicks. JobAlreadyActive lets us show the running job, as decided in Functional Design Q16.

## Question 8
How should join codes stay unique across both code columns (BR-4.2: a new code must differ from every student **and** instructor code)?

A) A unique index on each column, plus a check against both columns before saving; on an integrity error from a simultaneous insert, draw again (within the 10-try limit)

B) Move codes into a separate `JoinCode` table (`code` unique, `course_id`, `kind`) so one unique index covers both kinds; this changes `domain-entities.md`

C) Other (please describe after [Answer]: tag below)

[Answer]: A: unique indexes plus a check against both columns keeps join codes in the courses table, so domain-entities.md doesn't need a new table.

## Question 9
Besides the rule "never pass secrets to a log call" and the log-capture test (U1-SEC-9), should there be a safety net in the logging setup?

A) Yes: a logging filter installed at startup that replaces the current values of `SESSION_SECRET` and `GEMINI_API_KEY` with `[redacted]` in any log message, and never logs request bodies or cookies

B) No filter; rely on the rule and the test

C) Other (please describe after [Answer]: tag below)

[Answer]: A: a redacting log filter is a safety net for the log-capture test from NFR Requirements.

### Logical Components

## Question 10
Where is the transaction boundary for a request?

A) One `Session` per request from `get_session`; **service methods commit** at the end of each use case (one commit per use case, rollback on exception), so multi-row rules (U1-REL-7) live in one place and background jobs use the same services with their own session

B) The `get_session` dependency commits after the route returns and rolls back on any exception; services never commit

C) Other (please describe after [Answer]: tag below)

[Answer]: A: one save per use case keeps each action all-or-nothing.

## Question 11
How should errors be returned to HTMX requests? (By default HTMX does not swap 4xx/5xx responses into the page, so an error would show nothing.)

A) Form validation errors return the form partial with **status 422**, and `base.html` configures HTMX (`htmx.config.responseHandling`) to swap 422 responses; 403/404/500 for HTMX requests return a small error message fragment that is swapped into a shared `#flash` area with `HX-Retarget`/`HX-Reswap`

B) Return every HTMX error as status 200 with an error fragment

C) Other (please describe after [Answer]: tag below)

[Answer]: A: 422 for form errors and a shared #flash area for other errors. HTMX 2 does not swap 4xx responses by default, so the design must configure HTMX to swap 422 responses into the form, and include a test that a failed sign-up shows its error message on the page.

## Question 12
How should code get the current time and the settings, so tests can control them (session expiry P-1.2, job timestamps, timed tests)?

A) A small `Clock` (`now() -> datetime` in UTC) and `get_settings()` (cached), both provided as FastAPI dependencies and passed into services; tests override them with `app.dependency_overrides` and a fixed clock. Pure functions take `now` as an argument. Gemini settings are optional until U2, so CI and U1 tests need no key

B) Call `datetime.now(UTC)` and a module-level `settings` object directly; tests patch them

C) Other (please describe after [Answer]: tag below)

[Answer]: A: an injectable Clock and get_settings() let tests check the 7-day session rule and the SESSION_SECRET minimum without waiting or editing .env.
