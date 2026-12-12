# U1 Platform and Access: NFR Design Patterns

**Stage**: CONSTRUCTION - NFR Design (unit U1)
**Inputs**: `nfr-requirements/nfr-requirements.md` (U1-x IDs), `nfr-requirements/tech-stack-decisions.md`, functional design (`business-rules.md` BR-x, properties P-x), answers Q1-Q12 in `construction/plans/u1-platform-and-access-nfr-design-plan.md`
**Related**: [`logical-components.md`](logical-components.md)

Each pattern says what is built, why, and how it is tested, and traces to the U1 NFR IDs and business rules it serves. Decisions made in this document beyond the 12 answers are marked **[design decision]** and listed in section 7; the team agreed to all of them on review (D3 with a 3-attempt cap).

---

## 1. Resilience Patterns

### R1. Dedicated job executor (Q1: A)
- `JobRunner` owns a `concurrent.futures.ThreadPoolExecutor(max_workers=settings.job_max_workers, thread_name_prefix="job")`, created in the app's lifespan startup and shut down in lifespan shutdown.
- `JobRunner.start(job, work)` is called **after** the job row is committed (R5); it submits `_run(job_id, work)` to the executor and returns at once. The request that started the job can finish, fail or be cancelled without affecting the job.
- Tests construct the app with `InlineExecutor` (`submit` runs the function at once and returns a finished future), so a route test sees the final job state when the response arrives.
- **Shutdown**: `executor.shutdown(wait=False, cancel_futures=True)`. Jobs still waiting are dropped and stay `queued` in the database. Python waits for running job threads before the process exits; a second Ctrl-C forces the exit. Either way, startup recovery (R4) marks them failed on the next start.
- Traces: BR-8.5, U1-REL-5; changes `JobRunner.start` in `component-methods.md` (done, team request).

### R2. Bounded job concurrency (Q2: A)
- `JOB_MAX_WORKERS` setting, default **4**, range 1-16. A fifth job waits in the executor's queue with status `queued`.
- The status view shows **"Waiting to start..."** while `queued`, and "Starting..." once `running` with no event yet. **[design decision D1]**: this refines BR-8.8, which today has only "Starting...".
- Traces: NFR-3, BR-8.8, U1-PERF-1.

### R3. Failure containment, no automatic retries (Q3: A)
- `_run` wraps the whole job in `try/except Exception` (`KeyboardInterrupt` and `SystemExit` are not caught):
  1. Open a new `Session` from the session factory (never the request's session).
  2. `JobService.mark_running(job_id)` (commit).
  3. `work(session, job_id)`.
  4. Success: `JobService.succeed(job_id, result_ref)` (commit).
  5. `UserFacingError(msg)`: `session.rollback()`, then `fail(job_id, msg)`.
  6. Any other exception: `session.rollback()`, log at ERROR with traceback and job ID, then `fail(job_id, "Something went wrong. Please try again.")`.
  7. If marking the job failed itself raises (for example the database is locked past 5 s), log at ERROR and give up; startup recovery fails the job on the next start. The worker thread never raises.
- **No retries** at the job level or on "database is locked". The only wait is SQLite's `busy_timeout` of 5 s (U1-REL-1). The user retries with the Try again hint (BR-8.9). U2's Gemini client owns retries for model calls (NFR-4), so retries never stack at two levels.
- Known limit: in WAL mode a transaction that reads and then writes can still get "database is locked" without waiting if another writer committed in between. At demo scale this is rare; it shows as the 500 page (request) or a failed job, and the user retries. Accepted with Q3.
- Traces: BR-8.5, BR-8.9, U1-REL-5, U1-REL-6, U1-LOG-3; tested by P-15.2 and a log-capture test.

### R4. Startup recovery
- Lifespan startup order: load settings, configure logging (S4), create engine and tables, run `JobService.recover_interrupted(now)` (every `queued`/`running` job becomes `failed` with "This task was interrupted. Please try again."), log the count, then start the executor.
- Traces: BR-8.6, U1-REL-4, U1-LOG-2; tested by P-15.1 (recovery is one of the state-machine commands).

### R5. One commit per use case (Q10: A)
- `get_session` yields one `Session` per request and closes it at the end; closing discards anything not committed.
- **Service methods commit** once, at the end of each use case, and roll back on any exception before re-raising. Multi-row rules (course plus membership plus codes; request marked `created` with its course; `replace_structure`) are therefore all-or-nothing in one place (U1-REL-7).
- Routes never call `commit`. Pure helpers never touch a session.
- Background work uses the same services on the job's own session. A job's work is a sequence of use cases, each committed on its own; when one fails, R3 rolls back **its** uncommitted changes, and earlier committed use cases stay (each leaves a consistent state by design).
- **[design decision D2]**: `JobService.add_event` commits (so polling sees it at once) and therefore **refuses to run when the session has uncommitted changes** (raises a programming error). Work functions report progress only between use cases. This keeps a progress event from silently committing half of a use case.
- Uniqueness races are handled by **rerunning the use case, not with savepoints** **[design decision D3]**: on `IntegrityError`, the service rolls back the whole transaction and then acts (S5, S6). Reason: SQLAlchemy documents that the default SQLite driver does not handle `SAVEPOINT` correctly without extra connection hooks.
- **Rerun cap (team review)**: a use case runs **at most 3 times** in total, through one shared helper `run_with_rerun(use_case, attempts=3)`. After the third collision it raises `RetryLimitReached`; nothing is saved and the user sees "This couldn't be saved because of a change made at the same moment. Please try again." (409; BR-11.1, business rules 7.2). Collisions the user must fix (email taken, course already exists) are never rerun. Test: a use case whose insert always collides runs exactly 3 times and raises `RetryLimitReached`; the route shows the 409 message. This is a bounded rerun of a lost race, not a retry of a failure, so it does not conflict with Q3.
- Traces: U1-REL-7, BR-3.3, BR-5.6, BR-6.2, BR-6.5; tested by example tests that force a failure midway.

### R6. Unhandled request errors
- One exception handler for `Exception` renders the 500 page (or the HTMX fragment, P4) with "Something went wrong. Please try again." and logs the traceback at ERROR. The server keeps running.
- Traces: U1-REL-6, U1-LOG-3.

---

## 2. Scalability Patterns

U1 is built for demo scale only (NFR-3, U1-PERF-1): one process, one SQLite file, 10-30 users, local only. No caching, sharding, queues or horizontal scaling. The only scalability control is **bounded job concurrency** (R2), which also limits parallel Gemini calls in later units.

Connection use stays inside SQLAlchemy's default pool for file SQLite (5 connections plus 10 overflow): at most 4 job threads plus a few concurrent requests. No pool tuning.

---

## 3. Performance Patterns

### P1. Self-stopping polling (Q4: A)
- While the job is active, `partials/job_status.html` renders its root element with `hx-get="/courses/{course_id}/jobs/{job_id}/status"`, `hx-trigger="every 1.5s"`, `hx-swap="outerHTML"`.
- When the job is final, the server returns the same partial **without** those attributes, so the swap replaces the polling element and polling stops. No status 286, no custom JavaScript.
- Test: the active partial contains `hx-trigger="every 1.5s"`; the final partial contains no `hx-trigger` and no `hx-get`.
- Traces: BR-8.9, BR-8.10, U1-PERF-3.

### P2. Cheap status query
- `get_status` runs exactly two queries while active: the job by primary key (checked against `course_id`, BR-8.7), and the latest event (`WHERE job_id = ? ORDER BY id DESC LIMIT 1`). The full event list is loaded only once the job is final.
- Traces: U1-PERF-3 (under 0.1 s x `TIMING_MARGIN` with 200 events).

### P3. Indexes (Q5: A)
Only indexes that U1 queries use. Several of the ones listed in the question already exist as the leading columns of unique constraints from `domain-entities.md`, so they are not created twice **[design decision D4]**:

| Query | Index used | New? |
|---|---|---|
| My courses (memberships of a user) | unique (`user_id`, `course_id`) on `Membership` | No (covers `Membership(user_id)`) |
| Lecture page, outline (`course_id`, `number`) | unique (`course_id`, `number`) on `Lecture` | No |
| Exams of a course | unique (`course_id`, `name_key`) on `Exam` | No (covers `Exam(course_id)`) |
| Active or latest job of a course and kind | `ix_job_course_kind_status` on `Job(course_id, kind, status)` | **Yes** |
| Latest event of a job | `ix_jobevent_job` on `JobEvent(job_id, id)` | **Yes** |
| Requested courses (open, oldest first) | `ix_courserequest_status_created` on `CourseRequest(status, created_at)` | **Yes** |
| Join by code | unique indexes on `student_join_code` and `instructor_join_code` | No |
| Login by email | unique `User.email` | No |

The timed route tests (U1-PERF-2, U1-PERF-3, U1-TEST-7) confirm the targets. No other tuning.

### P4. Cheap pages
- Pages load what they show with a fixed number of queries (no per-row queries in templates): My courses joins `Membership` and `Course` in one query.
- Static files are served by Starlette `StaticFiles` from `app/static/`; no build step.

---

## 4. Security Patterns

### S1. Auth dependencies and signed-out handling (Q6: A)
- `get_current_user` reads `user_id` and `login_at` from the session, calls the pure `session_is_valid(login_at, clock.now())` (P-1.2), clears the session when invalid, and loads the user. A tampered cookie fails Starlette's signature check and arrives as an empty session.
- `require_user` raises `NotSignedIn`. One exception handler maps it:
  - normal request: `303` to `/login?next=<path and query>`;
  - HTMX request (`HX-Request: true`): `204` with `HX-Redirect: /login?next=<page>`, where `<page>` is the path and query of the `HX-Current-URL` header (the page the user is on, not the partial's URL).
  - Both pass `next` through `safe_next` (BR-2.12) when it is used after login.
- `require_member`, `require_course_instructor` and `require_instructor_flag` follow `component-methods.md` C1 and use `can()` (BR-7.5); services re-check.
- Traces: BR-2.9, BR-2.12, BR-7.1 to BR-7.6, U1-SEC-2, U1-SEC-3, U1-SEC-12; tests: P-1.2, P-2.5, expired and tampered cookie examples, and an HTMX request to a protected partial returns 204 with `HX-Redirect`.

### S2. Redirects that work for HTMX
- A helper `redirect(request, url)` returns `303` for normal requests and `204` plus `HX-Redirect` for HTMX requests. Every success redirect after a POST uses it (sign-up, login, join, create course, request a course). Without it, HTMX would follow the 303 inside the request and swap a whole page into the form.

### S3. Errors shown to HTMX requests (Q11: A)
- **Form errors (422)**: each form lives in its own partial (for example `partials/signup_form.html`) included by its page. On `ValidationFailed` the route returns status **422** with the form partial for HTMX requests and the whole page for normal requests, with field errors, `aria-invalid`, `aria-describedby` and the user's inputs kept.
- **HTMX configuration** in `base.html`, as a `<meta name="htmx-config">` tag with this `responseHandling` list (HTMX uses the first rule whose `code` pattern matches):

```json
{"responseHandling": [
  {"code": "204", "swap": false},
  {"code": "[23]..", "swap": true},
  {"code": "422", "swap": true},
  {"code": "403|404|409|500", "swap": true, "error": true},
  {"code": "[45]..", "swap": false, "error": true}
]}
```

- **403, 404, 409, 500 for HTMX requests** return a small `partials/error_message.html` fragment with headers `HX-Retarget: #flash` and `HX-Reswap: innerHTML`, so the message appears in the shared `#flash` area in `base.html` (`role="status"`, `aria-live="polite"`) instead of replacing part of the page. Normal requests get the full 403/404/409/500 pages from business rules 7.2.
- **Forms are progressively enhanced [design decision D5]**: U1's core forms (sign-up, login, join, create course, request a course) keep `method="post"` and `action` so they work without JavaScript (U1-UX-4), and add `hx-post`, `hx-target="this"`, `hx-swap="outerHTML"` so a validation error replaces only the form. Success uses S2.
- **Tests (team request)**:
  1. Failed sign-up as an HTMX request (`HX-Request: true`, password too short): status 422, body is the form partial, contains the error message text and the user's email and display name, field has `aria-invalid="true"` and `aria-describedby` pointing at the message.
  2. The same failed sign-up as a normal POST: 422, full page with the same message.
  3. Configuration test: render `base.html`, parse the `htmx-config` JSON, and apply HTMX's first-match rule in a small Python helper: 422 swaps without error; 403, 404, 409, 500 swap with error; 400 does not swap; 204 does not swap; 200 swaps. This catches a rule added in the wrong order.
  4. An HTMX request that raises `PermissionDenied` returns 403 with `HX-Retarget: #flash`.
  5. Manual browser check at Build and Test: submit sign-up with a 5-character password and see the message under the field (pytest does not run JavaScript, so this step confirms HTMX really swaps the 422).
- Traces: business rules 7.2, NFR-6, U1-UX-2, U1-UX-4.

### S4. Redacting log filter (Q9: A)
- `RedactingFilter` is installed at startup on **every handler** of the root logger and of the `uvicorn`, `uvicorn.error` and `uvicorn.access` loggers (a filter on a handler sees records from all child loggers; a filter on a logger does not).
- For each record it builds the final message (`record.getMessage()`) and replaces every current secret value with `[redacted]`. Only when a secret was found does it store the redacted message back in `record.msg` with empty `record.args`; other records keep their `args`, because formatters such as uvicorn's access log read them (changed at U2 Code Generation, 2026-12-08, CD20: clearing `args` on every record broke every access-log line). It does the same for the formatted traceback (`record.exc_text`) and `record.stack_info`.
- Secret values: `SESSION_SECRET` and `GEMINI_API_KEY` (when set). Values shorter than 8 characters are ignored so the filter never rewrites ordinary words.
- It is a safety net. The rule stays: never pass passwords, hashes, secrets or cookies to a log call; the app never logs request bodies, headers or cookies (uvicorn's access log has the method, path and status only).
- Tests: the U1-SEC-9 log-capture test, plus a unit test that a log line and a traceback containing the secret come out with `[redacted]`.
- Traces: U1-SEC-9, U1-LOG-4, BR-2.11.

### S5. One active exclusive job per course, in the database (Q7: A)
- Partial unique index `uq_job_active_exclusive` on `Job(course_id, kind)` where `status IN ('queued','running') AND kind IN ('site_import','course_analysis')` (already in `domain-entities.md` 2.7). Enum columns store the lowercase value strings, so the `WHERE` clause matches them.
- `JobService.create` inserts and commits. On `IntegrityError` it rolls back (R5), loads the active job of that course and kind, and raises `JobAlreadyActive(job_id)`; the route then shows that job (business rules 7.2). If that job finished in the meantime (no active job found), the use case is rerun, within the 3-attempt cap (BR-11.1). Two quick clicks give one job.
- Tests: P-15.1 (at most one active job per course and exclusive kind after every command); an example test with two threads calling `create` at once gets one job and one `JobAlreadyActive` with the same ID.
- Traces: BR-8.4, Functional Design Q16.

### S6. Join codes unique across both columns (Q8: A)
- Unique index on `Course.student_join_code` and on `Course.instructor_join_code` (already in `domain-entities.md` 2.2).
- Before saving a new code, the service checks it against **both** columns of every course. On a collision it draws again.
- If the insert or update still raises `IntegrityError` on a join-code column (another request saved the same code a moment earlier), the service rolls back and reruns the use case with new codes, at most **3 attempts** in total (BR-11.1), then `RetryLimitReached` (409). Within each attempt, code draws keep the **10-draw limit** of BR-4.2 (after that, the 500 page). An `IntegrityError` on another constraint (course code and term) becomes the normal "course already exists" error instead.
- Accepted gap: two simultaneous saves where one course's student code equals another's instructor code are not caught by the indexes (each index covers one column). With 31^8 codes this does not happen at demo scale.
- Tests: P-3.3, and an example test where the random source is forced to repeat an existing code (from the other column) shows a redraw.
- Traces: BR-4.1, BR-4.2, BR-4.3.

### S7. Other NFR-2 essentials (already decided, kept)
bcrypt cost from settings (U1-SEC-1, U1-PERF-4); `SessionMiddleware` cookie flags (U1-SEC-2); POST-only state changes with a route test over every GET route (U1-SEC-5); `secrets` for codes and temporary passwords (U1-SEC-8); Jinja autoescape and `render_markdown` (U1-SEC-10); `safe_next` (U1-SEC-12).

---

## 5. Testability Patterns

### T1. Injectable clock and settings (Q12: A)
- `Clock` protocol with `now() -> datetime` (timezone-aware UTC). `SystemClock` in the app, `FixedClock(at)` with `advance(delta)` in tests.
- `get_settings()` builds `Settings` once (cached). The app factory `create_app(settings=None, clock=None, executor=None)` stores them in `app.state` *(later units added test seams: `model_client` and `fetcher_factory` (U2), `chat_model_client` (U5))*; the dependencies `get_settings_dep`, `get_clock` and `get_job_runner` read `app.state`, so tests can either pass their own values to `create_app` or use `app.dependency_overrides`.
- Services take the clock in their constructor next to the session (`AccountService(session, clock)`); pure functions take `now` as an argument (`session_is_valid(login_at, now)`).
- Gemini settings are optional until U2 (`GEMINI_API_KEY: SecretStr | None = None`), so CI and U1 tests run with no key.
- Tests this enables: the 7-day session rule by advancing a `FixedClock` 7 days (no waiting); the `SESSION_SECRET` minimum by building `Settings(_env_file=None, session_secret="short")` and expecting a validation error (no `.env` editing).
- Traces: P-1.2, U1-SEC-3, U1-SEC-4, U1-MAINT-5.

### T2. Pure-function boundaries for properties (PBT)
The pure helpers the U1 properties rely on (normalization, `generate_join_code`, `resolve_join`, `safe_next`, `session_is_valid`, URL syntax check, exam range selection, time formatting, `can`) have no database, framework or clock imports, so Hypothesis can call them directly (U1-MAINT-1). Randomness enters `generate_join_code` through an injectable source that defaults to `secrets`.

### T3. Deterministic background jobs in tests
`InlineExecutor` (R1) makes jobs run inside the test. The concurrency tests that need real threads (U1-REL-2, S5) build a real `ThreadPoolExecutor` explicitly.

### T4. PBT-08 kept
Nothing here changes the Hypothesis `dev`/`ci` profiles, shrinking or seed reporting from `tech-stack-decisions.md` 4.2. CI still runs with `HYPOTHESIS_PROFILE=ci` and `TIMING_MARGIN=3`.

---

## 6. Traceability Summary

| Pattern | Answers | NFR IDs | Business rules / properties |
|---|---|---|---|
| R1 Job executor | Q1 | U1-REL-5 | BR-8.5 |
| R2 Concurrency limit | Q2 | U1-PERF-1 | BR-8.8 |
| R3 Failure containment | Q3 | U1-REL-5, U1-REL-6, U1-LOG-3 | BR-8.5, BR-8.9, P-15.2 |
| R4 Startup recovery | (decided) | U1-REL-4 | BR-8.6, P-15.1 |
| R5 Commit per use case | Q10 | U1-REL-7 | BR-3.3, BR-5.6, BR-6.2, BR-6.5 |
| R6 Unhandled errors | (decided) | U1-REL-6 | 7.2 |
| P1 Self-stopping polling | Q4 | U1-PERF-3 | BR-8.9, BR-8.10 |
| P2 Status query | (decided) | U1-PERF-3 | BR-8.7, BR-8.8 |
| P3 Indexes | Q5 | U1-PERF-2, U1-PERF-3 | |
| S1 Auth and signed-out | Q6 | U1-SEC-2, U1-SEC-3, U1-SEC-12 | BR-2.9, BR-2.12, BR-7.x, P-1.2, P-2.5 |
| S2 HTMX redirects | Q6, Q11 | U1-UX-4 | |
| S3 HTMX errors | Q11 | U1-UX-2, U1-UX-4 | 7.2 |
| S4 Log redaction | Q9 | U1-SEC-9, U1-LOG-4 | BR-2.11 |
| S5 Active job index | Q7 | | BR-8.4, BR-11.1, P-15.1 |
| S6 Join code uniqueness | Q8 | U1-SEC-8 | BR-4.1, BR-4.2, BR-11.1, P-3.3 |
| T1 Clock and settings | Q12 | U1-SEC-3, U1-SEC-4, U1-MAINT-5 | P-1.2 |

---

## 7. Design Decisions (agreed on team review)

| ID | Decision | Reason | Documents updated |
|---|---|---|---|
| D1 | Queued jobs show "Waiting to start..."; "Starting..." only once running | Q2 option A text; a fifth job can wait | `business-rules.md` BR-8.8; `frontend-components.md` section 5; `business-logic-model.md` 6.3 |
| D2 | `add_event` refuses to run with uncommitted changes | Keeps a progress event from committing half a use case (Q10) | None |
| D3 | Uniqueness races rerun the use case without savepoints, **at most 3 attempts**, then `RetryLimitReached` (409) with a clear message | SQLite driver savepoint caveat; the cap (team review) means a collision can never loop forever | `business-rules.md` BR-4.2, new BR-11.1, 7.2 error mapping |
| D4 | No duplicate indexes where a unique constraint already leads with the column; no `Membership(course_id)` index, because U1 has no members page (team decision at Code Generation review, 2026-12-04) | Q5: only indexes the queries use | None |
| D5 | U1 core forms use `hx-post` on top of a normal POST form | Gives the 422 swap (Q11) a real use in U1 and the sign-up test a real path; still works without JavaScript | `frontend-components.md` (forms note, `#flash`, `error_message.html`); `nfr-requirements.md` U1-UX-4 wording |
| D6 | Queued jobs cancelled at shutdown stay `queued` until startup recovery | Simplest shutdown with Q1 | None |
