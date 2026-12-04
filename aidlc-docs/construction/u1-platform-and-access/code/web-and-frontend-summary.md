# U1 Platform and Access: Web Layer and Frontend Summary

**Stage**: CONSTRUCTION - Code Generation (unit U1), plan Steps 10-12
**Branch**: `unit/u1-platform-and-access`
**Status at the end of Step 12**: 281 tests pass (`HYPOTHESIS_PROFILE=ci`, `TIMING_MARGIN=3`), 96% line coverage, ruff clean.

---

## 1. Application Factory (`app/factory.py`) and Entry Point (`app/main.py`)

- `create_app(settings=None, clock=None, executor=None)` builds the engine, session factory, templates and `JobRunner` and stores them on `app.state`. Tests pass a temporary database, a `FixedClock` and an `InlineExecutor`.
- Lifespan: `configure_logging` (with the redacting filter), `init_db`, `JobService.recover_interrupted`, one INFO startup line (database path, WAL, number of interrupted jobs). On shutdown, `job_runner.shutdown()` and `engine.dispose()` run.
- `SessionMiddleware`: cookie `margins_session`, `max_age` 7 days, `SameSite=Lax`, HttpOnly, not Secure (U1-SEC-2).
- `/docs`, `/redoc` and `/openapi.json` are off. FastAPI's built-in telemetry is off (section 6).
- `ROUTERS` lists every router. The GET-route test reads it, so a new GET route has to be added to that test.
- Entry point: `app/main.py` contains only `app = create_app()`, so `uv run fastapi dev app/main.py` finds it. Settings come from the environment and `.env`; a missing or short `SESSION_SECRET` stops startup with the help text. Tests import `app.factory` and never `app.main`, so they need no `.env`. `tests/integration/test_start_command.py` runs the documented command in a subprocess.
- Review fix (2026-12-04): the first version built `app` lazily through a module `__getattr__` so tests could import the module without `.env`. The FastAPI CLI looks for `app` in `dir(module)`, where a lazy attribute does not appear, so the documented command failed. No test ran the command; the start-command tests now do.

## 2. Routes

Access levels: **signed out** (anyone), **signed in**, **flag** (instructor account), **member** (course member, else 404), **course instr.** (course instructor, else 403).

| Method | Path | Access | Template (HTMX partial) | Tests |
|---|---|---|---|---|
| GET | `/` | anyone | redirect to `/courses` | GET-route test |
| GET, POST | `/signup` | signed out | `signup.html` (`partials/signup_form.html`) | `test_accounts_web.py`, S3 tests |
| GET, POST | `/login` | signed out | `login.html` (`partials/login_form.html`) | `test_accounts_web.py` |
| POST | `/logout` | anyone | redirect to `/login` | `test_logout_ends_the_session` |
| GET | `/courses` | signed in | `my_courses.html` | US-1.2, US-2.4, US-2.5 tests |
| GET, POST | `/join` | signed in | `join.html` (`partials/join_form.html`) | US-2.3, US-2.4 tests |
| GET, POST | `/courses/new` (`?request_id=`) | flag | `course_new.html` (`partials/course_form.html`) | US-2.1, US-2.6 tests |
| GET | `/courses/{course_id}` | member | `course.html` | US-3.4, US-3.5 tests |
| GET | `/courses/{course_id}/lectures/{lecture_id}` | member | `lecture.html` | `test_lecture_page_with_previous_and_next` |
| GET | `/courses/{course_id}/settings` | course instr. | `course_settings.html` | US-2.2 tests |
| POST | `/courses/{course_id}/join-codes/{kind}/regenerate` | course instr. | redirect (`partials/join_code_card.html`) | US-2.2 tests |
| GET, POST | `/course-requests/new` | signed in | `request_new.html` (`partials/request_form.html`) | US-2.5 tests |
| GET | `/course-requests` | flag | `requests.html` | US-2.6 tests |
| POST | `/course-requests/{request_id}/dismiss` | flag | redirect (`partials/request_row_done.html`) | US-2.6 tests |
| GET | `/courses/{course_id}/jobs/{job_id}/status` | member | `partials/job_status.html` | P1 tests, timed test |

Every state change is a POST. A test calls every GET route as signed-out, student and instructor, with and without HTMX headers, and checks that the database is unchanged (U1-SEC-5).

## 3. Responses and HTMX (NFR design S1 to S3, P1, R6)

| Situation | Normal request | HTMX request |
|---|---|---|
| Not signed in (`NotSignedIn`) | 303 to `/login?next=<path>` | 204 + `HX-Redirect: /login?next=<HX-Current-URL path>` |
| Success after a POST | 303 to the next page (flash message stored) | 204 + `HX-Redirect` |
| Form error (`ValidationFailed` caught in the route) | 422 full page, inputs kept, password never echoed | 422 form partial, swapped by the `htmx-config` rule |
| 403, 404, 409, 500 | `errors/<status>.html` | `partials/error_message.html` + `HX-Retarget: #flash`, `HX-Reswap: innerHTML` |
| `JobAlreadyActive` | 200 with the active job's status partial | same |
| Unhandled exception | 500 "Something went wrong. Please try again."; traceback in the ERROR log only | same, in `#flash` |

- `base.html` carries the `htmx-config` meta tag from S3. A test reads the tag back and mirrors htmx 2.0.11's matching (the first rule whose unanchored `RegExp(code)` matches) for 200, 204, 422, 403, 404, 409, 500, 400, 401 and 503.
- The job-status partial polls `every 1.5s` only while the job is queued or running. The final partial has no `hx-get`, so polling stops (P1).
- Flash messages: `flash(request, message)` stores a message in the signed session cookie (`_flash`). The next full page shows it and removes it. Partials never consume it.

## 4. Templates

Pages: `base.html`, `signup.html`, `login.html`, `my_courses.html`, `join.html`, `course_new.html`, `course.html`, `lecture.html`, `course_settings.html`, `request_new.html`, `requests.html`, `errors/error.html` and `errors/403.html`, `404.html`, `409.html`, `500.html` (each extends `error.html` with its own heading).

Partials: `flash.html`, `error_message.html`, `form_field.html` (macros `field` and `form_error`), `signup_form.html`, `login_form.html`, `join_form.html`, `course_form.html`, `request_form.html`, `join_code_card.html`, `request_row.html`, `request_row_done.html`, `job_status.html`.

- Forms are normal POST forms with `hx-post`, `hx-target="this"` and `hx-swap="outerHTML"` (D5). They work without JavaScript (U1-UX-4).
- Every field has a visible `<label>`. An invalid field gets `aria-invalid="true"` and `aria-describedby="<field>-error"`, pointing at a `<small class="field-error">` with the message (U1-UX-2, U1-UX-6).
- Semantic HTML: `nav` (main and course), `main`, `table` with `th scope="col"`, `button` for actions, and `#flash` with `role="status"` and `aria-live="polite"`.
- Autoescape is on. No template uses `|safe`, `Markup` or `autoescape false`, which a test checks. Course and user names are escaped, which another test checks (U1-SEC-10).
- `base.html` loads only `/static/` files (U1-UX-1, U1-UX-3), checked by a test.
- Filters: `local_date`, `local_time`, `local_datetime`, `calendar_date`, `markdown`, `join_code`.

## 5. `data-testid` Values

Pattern: `{component}-{element-role}`. Form inputs get theirs through the `field` macro.

| Template | Values |
|---|---|
| `base.html` | `nav-home-link`, `nav-my-courses-link`, `nav-create-course-link`, `nav-requested-courses-link`, `nav-logout-form`, `nav-logout-button`, `nav-login-link`, `nav-signup-link`, `course-nav-outline-link`, `course-nav-settings-link` |
| `partials/flash.html`, `error_message.html` | `flash-message`, `flash-error-message` |
| `partials/form_field.html` | the input's own test ID, and `<field>-error` for its message (for example `email-error`) |
| `partials/signup_form.html` | `signup-form`, `signup-form-error`, `signup-form-email-input`, `signup-form-display-name-input`, `signup-form-password-input`, `signup-form-submit-button` |
| `partials/login_form.html` | `login-form`, `login-form-error`, `login-form-email-input`, `login-form-password-input`, `login-form-submit-button` |
| `signup.html`, `login.html` | `signup-login-link`, `login-signup-link` |
| `my_courses.html` | `course-card`, `course-card-link`, `course-card-role`, `my-courses-empty`, `my-courses-request-link`, `my-requests-table`, `my-request-row` |
| `partials/join_form.html` | `join-form`, `join-form-code-input`, `join-form-submit-button` |
| `partials/course_form.html` | `course-form`, `course-form-error`, `course-form-name-input`, `course-form-code-input`, `course-form-season-select`, `course-form-year-select`, `term-error`, `course-form-website-input`, `course-form-submit-button` |
| `course.html` | `course-role`, `outline-no-schedule`, `outline-not-imported`, `lecture-table`, `lecture-row`, `lecture-link-<number>`, `exam-list`, `exam-item` |
| `lecture.html` | `lecture-back-link`, `lecture-topics`, `lecture-prev-link`, `lecture-next-link` |
| `partials/join_code_card.html` | `join-code-card-<kind>`, `join-code-<kind>`, `join-code-copy-button-<kind>`, `join-code-regenerate-form-<kind>`, `join-code-regenerate-button-<kind>` (kind: `student`, `instructor`) |
| `partials/request_form.html` | `request-form`, `request-form-error`, `request-form-name-input`, `request-form-website-input`, `request-form-email-input`, `request-form-submit-button` |
| `requests.html`, `request_row.html`, `request_row_done.html` | `requests-table`, `requests-empty`, `request-row`, `request-create-link-<id>`, `request-dismiss-form-<id>`, `request-dismiss-button-<id>`, `request-row-done` |
| `partials/job_status.html` | `job-status`, `job-status-message`, `job-status-steps-toggle` |
| `errors/error.html` | `error-message`, `error-home-link` |

## 6. Design Decisions Made During Steps 10-12 (recorded in the design documents and `audit.md`)

| Decision | Where recorded |
|---|---|
| FastAPI's built-in OpenTelemetry bridge is off: with opentelemetry-api 1.46 it misdetects a logger provider and every request fails with a `TypeError`. Margins exports no telemetry. | `tech-stack-decisions.md` 3.5; `logical-components.md` section 5 |
| Ruff B008 accepts FastAPI `Depends`, `Query`, `Form` and `Path` defaults (`extend-immutable-calls`) | `tech-stack-decisions.md` 3.9 |
| Flash messages wait in the signed session cookie between a redirect and the next page | `nfr-requirements.md` U1-SEC-2; `frontend-components.md` (`base.html`); `logical-components.md` L6 |
| Exception handlers live in `app/web/handlers.py`, and the plan's `render_page_or_partial` is `render(request, page, ctx, partial=...)` | `logical-components.md` L6; code generation plan Step 10 |
| An unsafe `next` on the login page becomes `/courses` in the hidden field (it is not left empty) | this summary (behavior of BR-2.12 `safe_next`) |
| Routes read form posts through one async dependency (`form_data`) and stay synchronous, so database work runs in FastAPI's thread pool | this summary |
| Course creation with a website URL saves the URL and shows "The course outline will appear after the course website is imported". The import itself is U2 (US-3.1). | this summary; story checklist note at Step 18 |

## 7. Test Files for Steps 10-12

| File | Covers |
|---|---|
| `tests/web/conftest.py` | `web` fixture (real app, temporary SQLite, `FixedClock`, `InlineExecutor`), `text()` (unescaped page text), `HTMX` headers |
| `tests/web/test_accounts_web.py` | US-1.1, US-1.2, US-1.3; safe `next` |
| `tests/web/test_courses_web.py` | US-2.1 to US-2.4; join codes hidden from students (BR-4.4); non-member 404; US-3.4 and US-3.5 (U1 part) |
| `tests/web/test_requests_web.py` | US-2.5, US-2.6, with and without HTMX |
| `tests/web/test_htmx_and_errors.py` | S1, S2, the four S3 tests, P1 job partials, `JobAlreadyActive`, 409, 500 with ERROR traceback and continued service (U1-REL-6) |
| `tests/web/test_platform_web.py` | Cookie flags and contents, 7-day expiry, tampered and forged cookies, deleted user (U1-SEC-2, U1-SEC-3); `SESSION_SECRET` checks (U1-SEC-4); log capture with the filter removed (U1-SEC-9); redaction (S4); INFO events (U1-LOG-2); PRAGMAs (U1-REL-1); startup recovery (U1-REL-4); GET routes do not write (U1-SEC-5); no `|safe`, local assets only (U1-SEC-10, U1-UX-3) |
| `tests/web/test_timing.py` (`timed`) | Every U1 page under 1 s and the job status under 0.1 s with 200 events, at demo scale, times `TIMING_MARGIN` (U1-PERF-2, U1-PERF-3, U1-TEST-7) |
| `tests/timing.py` | `fastest` (warm-up, then the fastest of 3) and `limit` |
