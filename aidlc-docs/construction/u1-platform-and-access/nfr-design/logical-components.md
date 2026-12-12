# U1 Platform and Access: Logical Components

**Stage**: CONSTRUCTION - NFR Design (unit U1)
**Inputs**: [`nfr-design-patterns.md`](nfr-design-patterns.md), `nfr-requirements/tech-stack-decisions.md`, `component-methods.md` (C1, C2, C3, C15)

These are the runtime pieces that carry U1's non-functional patterns. They are local to one process: no queues, caches or external services. Module paths are the planned locations; Code Generation may adjust them and record the change.

---

## 1. Component Diagram

```text
Browser (HTML pages, Pico, HTMX, #flash area)
        |
        | HTTP GET/POST, session cookie, HX-Request headers
        v
+----------------------------------------------------------------------+
| FastAPI app (create_app)                                             |
|   SessionMiddleware (signed cookie: user_id, login_at)               |
|   Exception handlers: NotSignedIn, NotFound, PermissionDenied,       |
|     ValidationFailed (422), JobAlreadyActive,                        |
|     RetryLimitReached (409), Exception (500)                         |
|   StaticFiles /static (pico, app.css, htmx.min.js)                   |
|   Templates (Jinja2 autoescape, local_* filters, render_markdown)    |
+----------------------------------------------------------------------+
        |
        | Depends(...)
        v
+----------------------------------------------------------------------+
| Dependencies                                                         |
|   get_settings_dep, get_clock, get_job_runner   (read app.state)     |
|   get_session          (one Session per request)                     |
|   get_current_user, require_user, require_member,                    |
|   require_course_instructor, require_instructor_flag                 |
+----------------------------------------------------------------------+
        |
        | route calls service(session, clock)
        v
+----------------------------------------------------------------------+
| Services (commit once per use case)                                  |
|   AccountService, CourseService, MembershipService,                  |
|   CourseRequestService, CourseStructureService, JobService           |
|   Pure helpers: normalize, join codes, can, safe_next, ...           |
+----------------------------------------------------------------------+
        |                                   |
        | SQL                               | JobRunner.start(job, work)
        v                                   v
+-------------------------------+   +-------------------------------+
| SQLite data/margins.db        |   | JobRunner                     |
|   WAL, busy_timeout 5000 ms,  |   |   ThreadPoolExecutor          |
|   foreign_keys ON             |   |   (JOB_MAX_WORKERS, def. 4)   |
|   create_all on startup       |<--|   worker: own Session,        |
|                               |   |   run work, succeed or fail   |
+-------------------------------+   +-------------------------------+

Cross-cutting: Settings (pydantic-settings), Clock, logging with
RedactingFilter on every handler, lifespan (startup and shutdown).
```

Text alternative: the browser sends requests to the FastAPI app, which checks the session cookie and maps errors to responses. Routes get the settings, clock, job runner, database session and current user through dependencies, then call services. Services read and write SQLite and commit once per use case. A service that starts a job commits the job row and hands it to `JobRunner`, whose worker threads open their own sessions to SQLite. Settings, the clock, logging and the app lifespan are shared by all of them.

---

## 2. Components

| # | Component | Module | Responsibility | Patterns |
|---|---|---|---|---|
| L1 | Settings | `app/config.py` | `Settings` (pydantic-settings) from env and `.env`: `SESSION_SECRET` (min 32), `BCRYPT_ROUNDS` (12; 4-15), `DATABASE_URL`, `JOB_MAX_WORKERS` (4; 1-16), `GEMINI_API_KEY` (optional `SecretStr` until U2), `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`. `get_settings()` is cached. *(Later units added `GEMINI_EMBEDDING_DIM`, `GEMINI_TIMEOUT_SECONDS` (60) and `GEMINI_EMBED_TIMEOUT_SECONDS` (20) (U2, U4), `THIN_THRESHOLD` and `GUIDE_TIME_BUDGET_SECONDS` (U4), `CHAT_TIME_BUDGET_SECONDS` and `CHAT_MODEL_TIMEOUT_SECONDS` (U5); `GEMINI_API_KEY` stays optional.)* | T1, U1-SEC-4, U1-MAINT-5 |
| L2 | Clock | `app/clock.py` | `Clock` protocol (`now()` in UTC), `SystemClock`; `FixedClock` lives in `tests/` | T1 |
| L3 | App factory, entry point and lifespan | `app/factory.py`, `app/main.py` | `app/main.py` holds only `app = create_app()`, a real module-level variable, so the documented start command `uv run fastapi dev app/main.py` finds it; a missing or short `SESSION_SECRET` stops startup there with the help text (U1-SEC-4). Tests import `app/factory.py` and never `app/main.py`, so they need no `.env` (Code Generation review fix, 2026-12-04). `create_app(settings=None, clock=None, executor=None)` *(later units added `model_client`, `fetcher_factory` (U2) and `chat_model_client` (U5), and each unit's `install(app)` call)*: stores settings, clock and job runner in `app.state`; adds `SessionMiddleware`, routers, exception handlers, static files and templates. Lifespan startup: logging, engine and tables, startup recovery, executor. Lifespan shutdown: `JobRunner.shutdown()` | R1, R4 |
| L4 | Database engine and sessions | `app/db.py` | `make_engine(url)` with `check_same_thread=False` and a `connect` event that sets WAL, `busy_timeout=5000`, `foreign_keys=ON`; creates `data/`; `session_factory`; `get_session` (one per request, closed at the end, never commits) | R5, U1-REL-1 |
| L5 | Auth dependencies | `app/web/deps.py` | `get_current_user` (with `session_is_valid`), `require_user` (raises `NotSignedIn`), `require_instructor_flag`, `require_member`, `require_course_instructor`; `get_settings_dep`, `get_clock`, `get_job_runner` | S1, T1 |
| L6 | Error and HTMX response handling | `app/web/handlers.py`, `app/web/htmx.py` (domain exceptions in `app/errors.py`) | `is_htmx(request)`; `redirect(request, url)` (303 or 204 plus `HX-Redirect`); `render(request, page, ctx, partial=...)` (the partial for HTMX requests, the page otherwise; forms re-render with 422); `flash(request, message)` stores a one-time message in the session until the next page shows it; exception handlers for `NotSignedIn`, `NotFound`, `PermissionDenied`, `ValidationFailed`, `JobAlreadyActive`, `RetryLimitReached` (409), `Exception` (HTMX: fragment plus `HX-Retarget: #flash`, `HX-Reswap: innerHTML`) | S1, S2, S3, R6 |
| L7 | Templates and static assets | `app/templates/`, `app/static/` | `base.html` with the `htmx-config` meta tag (S3), the `#flash` area, Pico, `app.css`, `htmx.min.js` (local files only); form partials per form; `partials/job_status.html` (P1); `partials/error_message.html` | S3, P1, U1-UX-1 to U1-UX-3 |
| L8 | Services | `app/accounts/services.py`, `app/courses/services.py`, `app/jobs/services.py` | Business rules; constructor `(session, clock)`; one commit per use case, rollback on exception; uniqueness races handled by rollback and rerun of the use case, at most 3 attempts (`run_with_rerun`), then `RetryLimitReached` | R5, S5, S6 |
| L9 | Job runner | `app/jobs/runner.py` | `JobRunner(executor, session_factory, clock)`; `start(job, work)`; `_run` (R3 steps); `shutdown()`; `InlineExecutor` for tests | R1, R2, R3 |
| L10 | Logging setup | `app/logging_setup.py` | `configure_logging(settings)`: `basicConfig` at INFO with the agreed format; installs `RedactingFilter` on every handler of the root and uvicorn loggers | S4, U1-LOG-1 to U1-LOG-4 |
| L11 | Pure helpers | `app/accounts/rules.py`, `app/courses/rules.py`, `app/web/timefmt.py`, `app/web/markdown.py` | Normalization, `generate_join_code(rand=secrets)`, `resolve_join`, `can`, `safe_next`, `session_is_valid`, URL syntax check, exam ranges, `local_*` filters, `render_markdown`. No database, framework or clock imports | T2, U1-MAINT-1 |
| L12 | Models and indexes | `app/models.py` (or one per package) | The 8 U1 tables from `domain-entities.md`, plus the indexes of pattern P3 and the partial unique indexes on `Job` and `CourseRequest` | P3, S5, S6 |

---

## 3. Key Interactions

### 3.1 Request with a job (for example a later unit's import)
1. Route depends on `require_course_instructor`, `get_session`, `get_clock`, `get_job_runner`.
2. Feature service calls `JobService.create(...)` (commit). If an active exclusive job exists: `JobAlreadyActive(job_id)`, the route shows that job.
3. Feature service calls `JobRunner.start(job, work)`; it returns at once.
4. Route returns the page with `partials/job_status.html` (polling while active).
5. Worker thread: own session, `running`, `work(session, job_id)` (progress through `add_event` between use cases), then `succeeded` or `failed`.
6. Poll: `GET .../jobs/{job_id}/status` runs two queries; the final partial has no trigger, so polling stops.

### 3.2 Signed-out HTMX poll
1. Session expired (clock past `login_at` + 7 days): `get_current_user` clears it; `require_user` raises `NotSignedIn`.
2. Handler sees `HX-Request: true`: returns 204 with `HX-Redirect: /login?next=<path of HX-Current-URL>`.
3. HTMX loads the login page as a full page.

### 3.3 Failed sign-up through HTMX
1. `hx-post="/signup"` with a short password.
2. Service raises `ValidationFailed`; handler returns 422 with `partials/signup_form.html`, errors and kept inputs.
3. The `htmx-config` rule for 422 swaps it into the form (`outerHTML`).

### 3.4 Startup and shutdown
1. Startup: settings (fail fast on a short `SESSION_SECRET`), logging with `RedactingFilter`, engine with PRAGMAs, `create_all`, startup recovery (log count), executor started.
2. Shutdown: `executor.shutdown(wait=False, cancel_futures=True)`; waiting jobs are dropped (still `queued`), running jobs finish before the process exits; the next startup fails any that were left.

---

## 4. Test Doubles and Fixtures

| Fixture | Replaces | Used by |
|---|---|---|
| `settings` | `Settings(_env_file=None, session_secret=<32+ chars>, bcrypt_rounds=4, database_url=<tmp_path file>)` | Every app test (U1-TEST-5) |
| `clock` | `FixedClock` | Session expiry, timestamps, startup recovery |
| `app` / `client` | `create_app(settings, clock, executor=InlineExecutor())` with `TestClient` | Route tests |
| `threaded_runner` | Real `ThreadPoolExecutor(max_workers=2)` | U1-REL-2, S5 race test |
| `caplog` with the redaction filter installed | none | U1-SEC-9, S4 |

---

## 5. Not Included (and why)

| Component | Why not |
|---|---|
| Message queue, worker process, Redis | One process at demo scale (NFR-3); a thread pool is enough (Q1) |
| Cache | Pages meet their targets with indexes (Q5) |
| Circuit breaker, retry library | No retries in U1 (Q3); U2's Gemini client owns model retries (NFR-4) |
| CSRF middleware | Decided in NFR Requirements (Q4: A) |
| Migration tool | `create_all` and rebuild (U1-REL-3) |
| OpenTelemetry (FastAPI's built-in telemetry) | Console logging only (U1-LOG-1); turned off in `create_app` because it crashes with opentelemetry-api 1.46 (`tech-stack-decisions.md` 3.5) |

---

## 6. Extension Compliance (this stage)

| Rule | Status | Note |
|---|---|---|
| PBT-08 Shrinking and reproducibility | Compliant | Profiles and CI settings unchanged (T4); `InlineExecutor` and `FixedClock` keep job and time-based tests deterministic |
| PBT-01 to PBT-07, PBT-09, PBT-10 | N/A at this stage | Properties were identified in Functional Design and the framework chosen in NFR Requirements; tests are written at Code Generation. This design keeps the pure-function boundaries they need (T2) |
| Security Baseline | Disabled | Skipped per `aidlc-state.md`; NFR-2 essentials kept (S1-S7) |
| Resiliency Baseline | Disabled | Skipped per `aidlc-state.md` |
