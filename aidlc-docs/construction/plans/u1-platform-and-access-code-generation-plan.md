# U1 Platform and Access: Code Generation Plan

**Stage**: CONSTRUCTION - Code Generation (unit U1)
**Unit**: U1 Platform and Access (C1 Web Shell and Auth, C2 Accounts, C3 Courses and Membership, C15 Jobs and Progress)
**Owner (driver)**: Amanda Johnson
**Project type**: Greenfield, one FastAPI application (modular monolith). Workspace root: `/home/amandajohnsonco2023/Info-5940-MidSem-Milestone`
**Branch**: `unit/u1-platform-and-access` (one branch per unit; merged to `main` through a reviewed pull request).
**Approval**: plan approved by the team on 2026-12-04, including plan-level decisions (a)-(e).
**This plan is the single source of truth for U1 Code Generation.** Steps run in order; each step is checked off in this file as soon as it is done. Anything the plan does not say is not built. A design decision that comes up while coding stops the step: the design documents are updated and the decision is logged in `audit.md` before coding continues.

---

## 1. Unit Context

### 1.1 Inputs (all approved)
- Functional design: `construction/u1-platform-and-access/functional-design/` (`domain-entities.md`, `business-rules.md` BR-x and P-x, `business-logic-model.md`, `frontend-components.md`)
- NFR requirements: `construction/u1-platform-and-access/nfr-requirements/` (U1-x IDs, `tech-stack-decisions.md`)
- NFR design: `construction/u1-platform-and-access/nfr-design/` (patterns R, P, S, T; logical components L1-L12)
- Application design: `inception/application-design/component-methods.md` (C1, C2, C3, C15), `unit-of-work.md`, `unit-of-work-dependency.md` (CP1)

### 1.2 Stories implemented (build order Must, then Should, then Could)

| Story | Priority | Implemented in steps | Done at |
|---|---|---|---|
| US-1.1 Sign up | Must | 4, 7, 10, 11, 12 | CP1 |
| US-1.2 Log in and out | Must | 4, 7, 10, 11, 12 | CP1 |
| US-1.3 Use my seeded instructor account | Must | 7 (seeding), 10, 12 | CP1 |
| US-2.1 Create a course | Must | 4, 7, 10, 11, 12 | CP2 (U1 part at CP1; automatic website import is U2) |
| US-2.2 Share and regenerate join codes | Must | 4, 7, 10, 11, 12 | CP1 |
| US-2.3 Join a course with a student code | Must | 4, 7, 10, 11, 12 | CP1 |
| US-3.5 Browse the course outline (U1 part: outline, exams, lecture page frame) | Must | 4, 7, 10, 11, 12 | CP3 (completed by U2, U3) |
| US-2.4 Join as a TA with the instructor code | Should | 7, 12 | CP1 |
| US-2.5 Request a course that isn't on Margins | Could | 4, 7, 10, 11, 12 | CP1 |
| US-2.6 Act on course requests | Could | 7, 10, 11, 12 | CP1 |

Story checklist (checked when the story's code and tests are written):
- [x] US-1.1
- [x] US-1.2
- [x] US-1.3
- [x] US-2.1
- [x] US-2.2
- [x] US-2.3
- [x] US-3.5 (U1 part)
- [x] US-2.4
- [x] US-2.5
- [x] US-2.6

### 1.3 Dependencies
- On other units: **none**. U1 is first in the build order.
- External: Python 3.12, uv, packages in `tech-stack-decisions.md`; HTMX 2.x and Pico 2.x files downloaded once and committed.

### 1.4 Interfaces U1 provides to later units
`create_app`; `get_session` and `session_factory`; `Settings`/`get_settings`; `Clock`; auth dependencies and `CourseContext`; domain exceptions; `run_with_rerun`; `JobService`, `JobRunner`, `UserFacingError`; `CourseStructureService.get_outline`, `replace_structure` (with `before_remove`), `lectures_for_scope`; `select_exam_lectures`; `check_public_url_syntax`; the 8 table models and enums; `base.html`, form and job-status partials; `render_markdown`; shared test fixtures (`tests/conftest.py`) and generators (`tests/strategies.py`).

### 1.5 Database entities owned
`User`, `Course`, `Membership`, `CourseRequest`, `Lecture`, `Exam`, `Job`, `JobEvent` (`domain-entities.md`), with the constraints there and the indexes of NFR design P3.

### 1.6 Code layout

```text
pyproject.toml, uv.lock, .env.example, .gitignore, README.md
.github/workflows/ci.yml
app/
  __init__.py
  main.py              entry point for `fastapi dev app/main.py`: app = create_app() (L3)
  factory.py           create_app, lifespan, router and handler registration (L3)
  config.py            Settings, get_settings (L1)
  clock.py             Clock, SystemClock (L2)
  db.py                engine, PRAGMAs, session_factory, get_session, init_db (L4)
  logging_setup.py     configure_logging, RedactingFilter (L10)
  errors.py            NotSignedIn, NotFound, PermissionDenied, ValidationFailed,
                       RetryLimitReached, UserFacingError
  rerun.py             run_with_rerun (BR-11.1)
  templating.py        Jinja2 environment, filters (local_*, render_markdown, format_join_code)
  web/
    deps.py            auth and app.state dependencies (L5)
    htmx.py            is_htmx, redirect, render_page_or_partial (L6)
    handlers.py        exception handlers (L6)
    routes.py          GET / redirect
    timefmt.py         local_date, local_time, local_datetime (pure)
    markdown.py        render_markdown (pure)
    permissions.py     can() and the action list (pure; BR-7.5)
  accounts/
    models.py, rules.py (pure), passwords.py, services.py, seed.py, routes.py, cli.py
  courses/
    models.py, rules.py (pure), services.py, structure.py (CourseStructureService,
    select_exam_lectures), requests.py (CourseRequestService), routes.py,
    request_routes.py
  jobs/
    models.py, services.py (JobService), runner.py (JobRunner, InlineExecutor), routes.py
  demo/
    service.py (seed_demo), cli.py
  templates/           base.html, pages, partials/, errors/
  static/              htmx.min.js, pico.classless.min.css, app.css
tests/
  conftest.py          Hypothesis profiles, settings, clock, app, client, users of each role
  strategies.py        shared generators (business rules 10.6)
  timing.py            TIMING_MARGIN helper (U1-TEST-7)
  unit/                pure helper tests (properties and examples)
  services/            service and job tests (database-backed)
  web/                 route, template and HTMX tests (planned as routes/; see code-summary.md section 2)
  integration/test_cp1.py
```

**Plan-level decisions [for review]:** (a) table models live in each package's `models.py` (later units add their own); `db.init_db` imports all model modules before `create_all`. (b) `can()` lives in `app/web/permissions.py` because route dependencies and every service use it. (c) `seed-demo` gets its own small package `app/demo/` because it uses both accounts and courses. (d) Tests are grouped by layer (`unit`, `services`, `routes`, `integration`), not by unit, so later units add files to the same folders. (e) Repository layer: none (AD-8, services use the session). Database migrations: none (`create_all`, U1-REL-3).

---

## 2. Steps

### Step 1: Project structure setup (done)
- [x] `pyproject.toml`: project metadata, `requires-python = ">=3.12"`, runtime and dev dependencies with the lower bounds in `tech-stack-decisions.md` 1-2 (`tzdata` on every platform, with no platform marker), `[project.scripts]` `seed-instructors = "app.accounts.cli:main"` and `seed-demo = "app.demo.cli:main"`, ruff settings (3.9), pytest settings (`testpaths`, `markers`), coverage settings (4.3).
- [x] `uv lock` and `uv sync`; commit `uv.lock`.
- [x] `.gitignore` (`.venv/`, `data/`, `.env`, `__pycache__/`, `.pytest_cache/`, `.coverage`, `.hypothesis/`, `.ruff_cache/`).
- [x] `.env.example` listing every setting (U1-MAINT-5): `SESSION_SECRET` and `GEMINI_API_KEY` with placeholder values only (plus the command to generate a secret), `BCRYPT_ROUNDS=12`, `DATABASE_URL=sqlite:///data/margins.db`, `JOB_MAX_WORKERS=4`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `GEMINI_EMBEDDING_MODEL=gemini-embedding-001` (D10). `Settings` uses the same model IDs as defaults.
- [x] Empty packages from section 1.6.
- Traces: U1-MAINT-2, U1-MAINT-5, NFR-1.

### Step 2: Static assets (done)
- [x] Download the latest HTMX 2.x `htmx.min.js` and Pico 2.x `pico.classless.min.css` from their official release files into `app/static/`; record the exact versions and SHA-256 hashes in `tech-stack-decisions.md` 3.6 and in a comment in `base.html` (Step 11).
- [x] `app/static/app.css`: focus outline, field error style with "⚠" plus text, role and status badges with text labels, `#flash` area (U1-UX-2).
- Traces: U1-UX-1 to U1-UX-3.

### Step 3: Core infrastructure (business logic support) (done)
- [x] `config.py`: `Settings` (pydantic-settings) with `SESSION_SECRET` (min 32), `BCRYPT_ROUNDS` (12, 4-15), `DATABASE_URL` (default `sqlite:///data/margins.db`), `JOB_MAX_WORKERS` (4, 1-16), `GEMINI_API_KEY` (optional `SecretStr`), `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`; `get_settings()` cached; the error for a short secret says how to generate one (U1-SEC-4).
- [x] `clock.py`: `Clock` protocol, `SystemClock` (T1).
- [x] `db.py`: `make_engine` with `check_same_thread=False` and the `connect` event for WAL, `busy_timeout=5000`, `foreign_keys=ON`; creates `data/`; `session_factory`; `get_session` (closes, never commits); `init_db` (imports models, `create_all`) (L4, U1-REL-1, U1-REL-3).
- [x] `logging_setup.py`: `configure_logging(settings)` and `RedactingFilter` on root and uvicorn handlers (S4).
- [x] `errors.py`: domain exceptions; `rerun.py`: `run_with_rerun(use_case, attempts=3)` raising `RetryLimitReached` (BR-11.1, D3).
- Traces: T1, R5, S4, U1-LOG-1.

### Step 4: Pure business rules (done)
- [x] `accounts/rules.py`: `normalize_email`, `check_email_syntax`, `check_display_name`, `check_password_length` (8-72 UTF-8 bytes), `safe_next`, `session_is_valid(login_at, now)`.
- [x] `courses/rules.py`: `normalize_course_code`, `Term` (`parse`, `str`), `generate_join_code(rand=secrets)`, `normalize_join_code`, `format_join_code`, `resolve_join`, `check_public_url_syntax`, `url_compare_key`, `classify_exam_range`.
- [x] `select_exam_lectures` (and `select_range`) in `courses/rules.py`, so the pure-module import check covers it; `courses/structure.py` re-exports it (Step 7). Enums in `courses/enums.py` and `jobs/enums.py` (pure).
- [x] `web/permissions.py`: `Action` enum and `can(action, role, is_instructor)` (BR-7.5).
- [x] `web/timefmt.py`: `local_date`, `local_time`, `local_datetime` for America/New_York, no platform `strftime` codes (U1-UX-5).
- [x] `web/markdown.py`: `render_markdown` (markdown-it-py, `html=False`, links limited to http, https, mailto) (BR-9.x).
- [x] No database, framework or clock imports in these modules (U1-MAINT-1, T2).
- Traces: business rules sections 1-7, 9; US-1.1, US-1.2, US-2.1 to US-2.5, US-3.5.

### Step 5: Pure business rules tests (done)
- [x] `tests/conftest.py` Hypothesis profiles `dev` and `ci` exactly as `tech-stack-decisions.md` 4.2 (PBT-08, U1-TEST-2).
- [x] `tests/strategies.py`: all generators in business rules 10.6 (PBT-07).
- [x] Property tests (Hypothesis): **P-1.1, P-1.2, P-2.1, P-2.2, P-2.4, P-2.5, P-3.1, P-3.2, P-3.3, P-3.4, P-3.5, P-3.6, P-3.7, P-3.8, P-3.9, P-3.10, P-3.13**, each test named after its property ID and stating its category (round-trip, invariant, idempotence, oracle) in the docstring (PBT-02 to PBT-05).
- [x] Example tests next to the properties (PBT-10): each field rule and message at its limits (U1-SEC-7); `safe_next` known attacks (`//evil`, `/\evil`, `https://evil`); time formatting on both DST changeover days and a UTC time on the previous New York day (U1-UX-5); `render_markdown` with `<script>` and `javascript:` links.
- [x] Import check test: pure modules import no `sqlmodel`, `sqlalchemy`, `fastapi`, `starlette` or `app.clock` (U1-MAINT-1).
- Traces: PBT-02 to PBT-05, PBT-07, PBT-08, PBT-10.

### Step 6: Data models (done)
- [x] Enums (`CourseRole`, `JoinCodeKind`, `Season`, `OutlineStatus`, `ExamRangeStatus`, `CourseRequestStatus`, `JobKind`, `JobStatus`) stored as their lowercase values.
- [x] `accounts/models.py`: `User`. `courses/models.py`: `Course`, `Membership`, `CourseRequest`, `Lecture`, `Exam`. `jobs/models.py`: `Job`, `JobEvent`. Fields, unique constraints, partial unique indexes (`CourseRequest` open per user and URL key; `Job` active exclusive kind) and the P3 indexes (`Job(course_id, kind, status)`, `JobEvent(job_id, id)`, `CourseRequest(status, created_at)`).
- [x] Value objects: `CourseContext`, `CourseWithRole`, `CourseOutline`, `ExtractedLecture`, `ExtractedExam`, `ExtractedOutline`, `StructureChange`, `GuideScope` variants, `JobStatusView`, `SeedReport`, and the forms (`SignUpForm`, `LoginForm`, `CourseForm`, `JoinForm`, `CourseRequestForm`) with types and length limits. Done as: tables in `*/models.py` with `UTCDateTime` (`app/dbtypes.py`; SQLite keeps no offset); views as frozen dataclasses, `Extracted*` as Pydantic models; forms in `accounts/forms.py` and `courses/forms.py` with `app/forms.py:parse_form` giving the exact BR messages; `SeedReport` in `accounts/seed.py` (Step 7).
- Traces: `domain-entities.md`, P3, S5, S6.

### Step 7: Services and jobs (done)
- [x] `accounts/passwords.py`: `hash_password`, `verify_password` with `bcrypt` and `BCRYPT_ROUNDS` (U1-SEC-1).
- [x] `accounts/services.py`: `AccountService(session, clock, settings)`: `sign_up` (EmailTaken also on a race), `authenticate` (one generic failure), `get` (US-1.1, US-1.2).
- [x] `accounts/seed.py`: `seed_instructors(session, path)` with whole-file validation, one transaction, temporary passwords printed once (BR-2.13 to BR-2.18; US-1.3).
- [x] `courses/services.py`: `CourseService` (`create_course` with membership and two codes in one use case and `run_with_rerun` for code collisions, `get_course`, `list_my_courses`, `regenerate_join_code`) and `MembershipService` (`join_by_code` with `resolve_join`, `get_role`) (US-2.1 to US-2.4).
- [x] `courses/requests.py`: `CourseRequestService` (`submit`, `list_open`, `list_mine`, `create_from_request`, `dismiss`) (US-2.5, US-2.6).
- [x] `courses/structure.py`: `CourseStructureService` (`get_outline`, `replace_structure` with `before_remove` in the same transaction, `lectures_for_scope`) (US-3.5; used by U2 and U4).
- [x] `jobs/services.py`: `JobService` (`create` with `JobAlreadyActive` and rerun, `mark_running`, `add_event` refusing pending changes, `succeed`, `fail`, `get_status` with "Waiting to start..." / "Starting...", `recover_interrupted`) (BR-8.x, D1, D2).
- [x] `jobs/runner.py`: `JobRunner(executor, session_factory, clock)` with `start(job, work)`, `_run` (R3 steps), `shutdown()`; `InlineExecutor` (R1-R3).
- [x] `demo/service.py`: `seed_demo(session, clock, settings)` through the existing services, idempotent, fixed local demo passwords (U1-MAINT-4).
- [x] Every service commits once per use case and rolls back on exceptions; every service re-checks `can()` (R5, BR-7.5).

### Step 8: Services and jobs tests (done)
- [x] Property tests: **P-2.3** (low bcrypt cost, few examples), **P-2.6**, **P-3.11**, **P-3.12**, **P-15.1** (stateful `RuleBasedStateMachine`, PBT-06), **P-15.2**, **P-15.3**; `deadline=None` with a comment only where `tech-stack-decisions.md` 4.2 allows.
- [x] Example tests for every business rule scenario in sections 2-8 and 11 not covered by a property (PBT-10), including: duplicate email, wrong password, seeding file errors with line numbers, duplicate course, join outcomes from BR-4.6, regenerate makes the old code fail, request duplicates and already-handled requests, `lectures_for_scope` messages, `replace_structure` with `None`.
- [x] Reliability tests: forced failure midway leaves nothing written (U1-REL-7); job writes while status reads run in another thread without "database is locked" (U1-REL-2); two threads creating the same exclusive job get one job (S5); a forced join-code collision redraws (S6); a use case that always collides runs 3 times then `RetryLimitReached` (D3); `add_event` with pending changes raises (D2); startup recovery (U1-REL-4); job failure logs the traceback at ERROR (U1-REL-5).
- [x] `seed_demo` run twice gives the same rows and includes an `incomplete` exam (U1-MAINT-4).

### Step 9: Business logic summary (done)
- [x] `aidlc-docs/construction/u1-platform-and-access/code/business-logic-summary.md`: modules, public functions, which P-x and BR-x each test covers, locked dependency versions, and any design decision made during Steps 3-8.

### Step 10: Web layer (routes and dependencies) (done)
- [x] `templating.py`: Jinja2 environment with autoescape and filters.
- [x] `web/deps.py`: `get_settings_dep`, `get_clock`, `get_job_runner`, `get_current_user` (clears invalid sessions), `require_user`, `require_instructor_flag`, `require_member` (404 for non-members), `require_course_instructor` (S1).
- [x] `web/htmx.py`: `is_htmx`, `redirect` (303 or 204 plus `HX-Redirect`), `render_page_or_partial` (S2, S3). Implemented as `render(request, page, ctx, partial=...)`, plus `flash`/`pop_flashes` (session-stored messages) and `current_page`.
- [x] `web/handlers.py`: handlers for `NotSignedIn` (303 or 204 plus `HX-Redirect` using `HX-Current-URL`), `NotFound`, `PermissionDenied`, `ValidationFailed` (422), `JobAlreadyActive`, `RetryLimitReached` (409), `Exception` (500); HTMX errors go to `#flash` with `HX-Retarget` and `HX-Reswap` (business rules 7.2, S1, S3, R6).
- [x] `main.py`: `create_app(settings=None, clock=None, executor=None)`, `SessionMiddleware` settings from `tech-stack-decisions.md` 3.2, lifespan (logging, `init_db`, startup recovery, executor; shutdown) (L3, R4).
  - Review fix (2026-12-04): the first version built `app` lazily through a module `__getattr__`, which the FastAPI CLI cannot find, so `uv run fastapi dev app/main.py` failed. `create_app` moved to `app/factory.py`; `app/main.py` is now `app = create_app()`; tests import `app.factory`.
- [x] Routes from `frontend-components.md`: `accounts/routes.py` (sign-up, login, logout), `courses/routes.py` (My courses, join, create course, course page, lecture page, settings, regenerate), `courses/request_routes.py` (request, list, dismiss), `jobs/routes.py` (job status), `web/routes.py` (`/`). Every state change is a POST (U1-SEC-5).
- [x] `accounts/cli.py` and `demo/cli.py` entry points (seed-instructors, seed-demo; the demo command prints the "local demo passwords only" warning).

### Step 11: Frontend templates (done)
- [x] `base.html`: header and navigation (BR-7.4), `#flash` area, local Pico, `app.css`, HTMX with `defer`, the `htmx-config` meta tag from NFR design S3 (with 409), asset version comment.
- [x] Partials: `flash.html`, `form_field.html`, one form partial per form, `job_status.html` (polling only while active), `error_message.html`, join-code card, request row.
- [x] Pages: sign-up, login, My courses (with join form and my requests), create course, course outline, lecture page, course settings, request a course, requested courses; `errors/403.html`, `404.html`, `409.html`, `500.html`.
- [x] Forms: normal POST plus `hx-post` (D5); visible labels, `aria-invalid`, `aria-describedby`; semantic HTML (U1-UX-2, U1-UX-6).
- [x] `data-testid` on every interactive element, named `{component}-{element-role}` (for example `signup-form-submit-button`) (code-generation automation rule).
- [x] No `|safe` on user or model content (U1-SEC-10).

### Step 12: Web layer and frontend tests (done)
- [x] Example route tests for every acceptance scenario of US-1.1, US-1.2, US-1.3, US-2.1 to US-2.6 and the U1 part of US-3.5 (PBT-10).
- [x] Permissions: signed-out redirect with `next`; non-member 404; student 403 on instructor pages; no instructor flag 403; no join code in any student response (BR-4.4, BR-7.x).
- [x] Sessions: cookie flags (U1-SEC-2); expired after 7 days with `FixedClock`; tampered cookie signed out (U1-SEC-3); short `SESSION_SECRET` refused (U1-SEC-4).
- [x] HTMX: signed-out HTMX request gives 204 with `HX-Redirect` (S1); success redirects for HTMX (S2); the four S3 tests (failed sign-up 422 partial with message and kept inputs; same as a normal POST; `htmx-config` first-match check including 409; `PermissionDenied` to `#flash`); active and final job partials (P1).
- [x] Every GET route leaves the database unchanged (U1-SEC-5); templates contain no `|safe` (U1-SEC-10).
- [x] Logging: log-capture test for sign-up, failed login, seeding and a forced 500 shows no secret (U1-SEC-9); redaction of a secret in a message and a traceback (S4); INFO events for login failure and job failure (U1-LOG-2).
- [x] Startup: PRAGMAs read back from an app connection (U1-REL-1); unhandled error gives the 500 page and the server keeps serving (U1-REL-6).
- [x] Start command (added at review, 2026-12-04): `tests/integration/test_start_command.py` runs `fastapi dev app/main.py` in a subprocess from a temporary folder (no `.env`) and gets 200 from `/login`; without `SESSION_SECRET` it exits with the help text (U1-SEC-4).
- [x] Timed tests with `tests/timing.py` (fastest of 3 after a warm-up, limit x `TIMING_MARGIN`) on demo-scale data: every U1 page under 1 s; job status under 0.1 s with 200 events (U1-PERF-2, U1-PERF-3, U1-TEST-7).

### Step 13: Web layer and frontend summary (done)
- [x] `aidlc-docs/construction/u1-platform-and-access/code/web-and-frontend-summary.md`: routes table (method, path, access, template, tests), templates, `data-testid` list, HTMX behavior, design decisions made during Steps 10-12.

### Step 14: CP1 integration test (done)
- [x] `tests/integration/test_cp1.py`: seeded instructor logs in and creates a course; a student signs up, logs in, joins with the student code and sees the seeded outline; a TA joins with the instructor code; a non-member is refused; a job runs and its status is polled to the end; a student requests a course and an instructor creates it from the request, and another request is dismissed (CP1, U1-TEST-6).

### Step 15: Documentation (done)
- [x] `README.md`: add "Running Margins locally" (uv install, `.env` from `.env.example`, `uv run fastapi dev app/main.py`), `uv run seed-demo` with the demo logins labeled **local demo passwords only**, `uv run seed-instructors <file.csv>` with the CSV format, deleting `data/margins.db` when a unit changes a table (U1-REL-3), running tests (`HYPOTHESIS_PROFILE`, `TIMING_MARGIN`), CI. Existing README sections are kept.

### Step 16: Deployment artifacts (done)
- [x] `.github/workflows/ci.yml` as in `tech-stack-decisions.md` 4.4 (`uv sync --locked`, `ruff check`, `pytest` with coverage, `HYPOTHESIS_PROFILE=ci`, `TIMING_MARGIN=3`, no secrets) (U1-TEST-4). The app is local only; there is nothing else to deploy.
  - Review fix (2026-12-04): the first version used `astral-sh/setup-uv@v10`, a tag that does not exist, so every GitHub run failed in "Set up job". Actions are now pinned to exact release tags (`actions/checkout@v7.0.1`, `astral-sh/setup-uv@v10.4.2`) under the pinning rule in `tech-stack-decisions.md` 4.4.
- [x] Confirm that each action tag exists on GitHub before committing the workflow (added at review, 2026-12-04).

### Step 17: Local verification (done)
- [x] Run `uv run ruff check` and `uv run pytest --cov` (with `HYPOTHESIS_PROFILE=ci`) locally, and start the app with the documented command `uv run fastapi dev app/main.py` and load `/login` (added at review, 2026-12-04). Fix failures in this stage. Record the results (tests passed, coverage percentage) in the code summary. Build and Test repeats this formally later.
  - Result (2026-12-04): `uv lock --check` consistent; `ruff check` clean; `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov`: 282 passed, coverage 95.96% (gate 80%).
  - Result after the review fix (2026-12-04): 284 passed, coverage 96.08%; `uv run fastapi dev app/main.py` from the repository root serves `/login` with 200.
- [x] After pushing, confirm the CI run passes on GitHub (`gh run watch <run-id> --exit-status` or `gh pr checks <pr>`); a local run does not prove the workflow itself works (added at review, 2026-12-04).
  - Result (2026-12-04): push run 47420751682 for commit a6ea5fd succeeded (every step; 284 passed, coverage 96.08%); both checks on PR #10 pass.

### Step 18: Unit summary and progress (done)
- [x] `aidlc-docs/construction/u1-platform-and-access/code/code-summary.md`: files created, stories covered, P-x to test mapping, PBT compliance, how to run, open items for U2.
- [x] Check off the stories in section 1.2; update `aidlc-state.md`.

---

## 3. Property-to-Test Map (U1-TEST-3)

All **24** properties from business rules section 10 (2 for C1, 6 for C2, 13 for C3, 3 for C15); none added.

| Property | Test file | Step |
|---|---|---|
| P-1.1, P-1.2 | `tests/unit/test_web_rules.py` | 5 |
| P-2.1, P-2.2, P-2.4, P-2.5 | `tests/unit/test_account_rules.py` | 5 |
| P-3.1 to P-3.10, P-3.13 | `tests/unit/test_course_rules.py` | 5 |
| P-2.3, P-2.6 | `tests/services/test_accounts.py` | 8 |
| P-3.11, P-3.12 | `tests/services/test_structure.py` | 8 |
| P-15.1 (stateful), P-15.2, P-15.3 | `tests/services/test_jobs.py` | 8 |

## 4. Extension Compliance Plan (Property-Based Testing, full)

| Rule | How this plan meets it |
|---|---|
| PBT-01 | Properties identified in Functional Design (business rules 10) |
| PBT-02 Round-trip | P-2.3, P-3.2, P-3.4 |
| PBT-03 Invariant | P-1.1, P-2.2, P-2.5, P-3.1, P-3.3 to P-3.9, P-3.11, P-3.13, P-15.2, P-15.3 |
| PBT-04 Idempotence | P-2.1, P-2.6, P-3.1, P-3.8, P-3.10, P-3.12 |
| PBT-05 Oracle | P-1.2, P-2.4, P-3.5, P-3.9, P-3.13 |
| PBT-06 Stateful | P-15.1 (`RuleBasedStateMachine`) |
| PBT-07 Generators | `tests/strategies.py` with domain generators |
| PBT-08 Shrinking, reproducibility | `dev`/`ci` profiles; CI uses `ci`; shrinking never disabled |
| PBT-09 Framework | Hypothesis |
| PBT-10 Examples alongside | Example tests for every story scenario (Steps 5, 8, 12) |

## 5. Scope Estimate
18 steps; about 45 application files (Python modules and templates) and about 20 test files. Steps 1-9 build the business logic and its tests, Steps 10-14 the web layer, pages and CP1, Steps 15-18 documentation, CI and verification.
