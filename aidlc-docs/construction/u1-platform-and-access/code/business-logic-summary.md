# U1 Platform and Access: Business Logic Summary

**Stage**: CONSTRUCTION - Code Generation (unit U1), plan Steps 1-8
**Branch**: `unit/u1-platform-and-access`
**Status**: 198 tests passing (`HYPOTHESIS_PROFILE=ci`), ruff clean, 90% line coverage on the measured business logic at the end of Step 8 (settings and logging are tested in Step 12).

---

## 1. Locked Versions (U1-MAINT-2)

Python 3.12.16 (CI and laptops use `>=3.12`). From `uv.lock`:

| Package | Version | Package | Version |
|---|---|---|---|
| fastapi | 0.165.1 | starlette | 1.10.0 |
| sqlmodel | 0.0.50 | sqlalchemy | 2.1.9 |
| pydantic | 2.14.4 | pydantic-settings | 2.16.4 |
| bcrypt | 5.1.0 | itsdangerous | 2.2.0 |
| markdown-it-py | 4.3.0 | jinja2 | 3.1.6 |
| tzdata | 2026.6 | uvicorn | 0.55.0 |
| hypothesis | 6.170.28 | pytest | 9.2.0 |
| pytest-cov | 7.1.0 | ruff | 0.17.6 |

Static assets: HTMX 2.0.11, Pico 2.1.1 classless (SHA-256 in `tech-stack-decisions.md` 3.6).

## 2. Modules

| Module | Contents | Rules |
|---|---|---|
| `app/config.py` | `Settings` (pydantic-settings), `get_settings()` | U1-SEC-4, U1-MAINT-5 |
| `app/clock.py` | `Clock`, `SystemClock` | T1 |
| `app/db.py`, `app/dbtypes.py` | `make_engine` (WAL, `busy_timeout`, foreign keys), `init_db`, `make_session_factory`, `get_session`; `UTCDateTime` | R5, U1-REL-1, U1-REL-3 |
| `app/logging_setup.py` | `configure_logging`, `RedactingFilter`, `install_redaction` | S4, U1-LOG-1 |
| `app/errors.py` | `NotSignedIn`, `NotFound`, `PermissionDenied`, `ValidationFailed`, `RetryLimitReached`, `UserFacingError`, `JobAlreadyActive` | business rules 7.2 |
| `app/rerun.py` | `run_with_rerun` (3 attempts), `Collision` | BR-11.1 |
| `app/forms.py` | `Form`, `parse_form`, `field_error` | U1-SEC-7 |
| `app/services_base.py` | `require` (permission re-check), `integrity_mentions`, `has_pending_changes` | BR-7.5, R5 |
| `app/accounts/rules.py` (pure) | `normalize_email`, `email_problem`, `display_name_problem`, `password_problem`, `safe_next`, `session_is_valid` | BR-1.1, BR-2.x |
| `app/accounts/passwords.py` | `hash_password`, `verify_password` | U1-SEC-1 |
| `app/accounts/forms.py` | `SignUpForm`, `LoginForm` | 2.1 |
| `app/accounts/services.py` | `AccountService` (`sign_up`, `authenticate`, `get`, `find_by_email`), `EmailTaken` | US-1.1, US-1.2 |
| `app/accounts/seed.py`, `cli.py` | `read_seed_file`, `validate_rows`, `seed_instructor_rows`, `seed_instructors`; `seed-instructors` command | US-1.3, BR-2.13 to BR-2.18 |
| `app/courses/enums.py`, `rules.py` (pure) | enums; course code, `Term`, join codes, `resolve_join`, `join_message`, URL syntax, `url_compare_key`, `classify_exam_range`, `select_range`, `select_exam_lectures` | BR-1.x, BR-3.x to BR-6.x |
| `app/courses/models.py` | `Course`, `Membership`, `CourseRequest`, `Lecture`, `Exam`; `CourseContext`, `CourseWithRole`, `CourseOutline`, `Extracted*`, `StructureChange`, scopes | domain-entities |
| `app/courses/forms.py` | `CourseForm`, `JoinForm`, `CourseRequestForm` | 3.1, 4, 5.1 |
| `app/courses/services.py` | `CourseService` (create, list, regenerate), `MembershipService` (`join_by_code`, `get_role`) | US-2.1 to US-2.4 |
| `app/courses/requests.py` | `CourseRequestService` (`submit`, `list_open`, `list_mine`, `get_open`, `create_from_request`, `dismiss`) | US-2.5, US-2.6 |
| `app/courses/structure.py` | `CourseStructureService` (`get_outline`, `get_lecture_page`, `replace_structure`, `lectures_for_scope`) | US-3.5, BR-6.x |
| `app/jobs/enums.py`, `models.py`, `services.py`, `runner.py` | `JobKind`, `JobStatus`, transitions; `Job`, `JobEvent`, `JobStatusView`; `JobService`; `JobRunner`, `InlineExecutor` | BR-8.x, R1-R4, D1, D2 |
| `app/web/permissions.py`, `timefmt.py`, `markdown.py` (pure) | `can`; `local_date`, `local_time`, `local_datetime`; `render_markdown` | BR-7.5, U1-UX-5, BR-9.2 |
| `app/demo/service.py`, `cli.py` | `seed_demo`; `seed-demo` command | U1-MAINT-4 |

## 3. Property-to-Test Map (all 24 U1 properties)

| Property | Test |
|---|---|
| P-1.1 | `tests/unit/test_web_rules.py::test_p_1_1_render_markdown_emits_no_input_html_or_script_links` |
| P-1.2 | `tests/unit/test_web_rules.py::test_p_1_2_session_valid_exactly_under_seven_days` |
| P-2.1, P-2.2, P-2.4, P-2.5 | `tests/unit/test_account_rules.py::test_p_2_*` |
| P-2.3, P-2.6 | `tests/services/test_accounts.py::test_p_2_3_*`, `test_p_2_6_*` |
| P-3.1 to P-3.10, P-3.13 | `tests/unit/test_course_rules.py::test_p_3_*` |
| P-3.11, P-3.12 | `tests/services/test_structure.py::test_p_3_11_*`, `test_p_3_12_*` |
| P-15.1 (stateful) | `tests/services/test_jobs.py::TestJobStateMachine` |
| P-15.2, P-15.3 | `tests/services/test_jobs.py::test_p_15_2_*`, `test_p_15_3_*` |

Each property test names its category (round-trip, invariant, idempotence, oracle) in its docstring. `deadline=None` appears only on the bcrypt and database-backed properties, each with a comment.

## 4. Reliability Checks (NFR design)

| Check | Test |
|---|---|
| U1-REL-2 writes while reading, no lock errors | `test_job_writes_while_pages_read_do_not_lock` |
| U1-REL-4 startup recovery | `test_startup_recovery_fails_interrupted_jobs` (and P-15.1) |
| U1-REL-5 failed job, traceback at ERROR | `test_runner_failure_rolls_back_uncommitted_work_and_logs` |
| U1-REL-7 all-or-nothing | `test_forced_failure_midway_leaves_nothing`, `test_hook_failure_aborts_the_replacement`, `test_invalid_course_leaves_the_request_open` |
| S5 one active exclusive job under a race | `test_two_threads_creating_the_same_exclusive_job_get_one_job` |
| S6 join-code redraw across both columns | `test_join_code_collision_with_either_column_draws_again`, `test_join_code_gives_up_after_ten_draws` |
| D2 no half-saved use case from progress | `test_add_event_refuses_pending_changes` |
| D3 rerun cap 3, then 409 | `test_simultaneous_code_collision_reruns_at_most_three_times` |
| R1/R2 pool, queued job waits | `test_pool_runs_jobs_off_the_calling_thread` |

## 5. Design Decisions Made During Steps 1-8 (all recorded in the design documents and `audit.md`)

| Decision | Where recorded |
|---|---|
| `url_compare_key` drops all trailing slashes (one is not idempotent) | `business-rules.md` BR-5.2 |
| `safe_next` also rejects whitespace and control characters | BR-2.12 |
| URL syntax also rejects all-digits-and-dots hosts that are not IPv4; IPv4-mapped IPv6 checked as IPv4 | BR-3.4 |
| `UTCDateTime` column type (SQLite keeps no offset) | this summary; `app/dbtypes.py` |
| Work functions return the `result_ref` | `component-methods.md` C15, `business-logic-model.md` 6.2 |
| `join_by_code` returns `JoinResult(course, membership, message)`; added `find_by_email`, `seed_instructor_rows`, `list_mine`, `get_open`, `get_lecture_page`, `mark_running`, `recover_interrupted` | `component-methods.md` C2, C3, C15 |
| Seeding command is `uv run seed-instructors` | `business-logic-model.md` 2.5 |
| Term order within a year: Winter, Spring, Summer, Fall | `business-logic-model.md` 3.2 |
| Rule errors (`EmailTaken`, `CourseExists`, duplicate request, already handled) are `ValidationFailed` subclasses (422) | `business-rules.md` 7.2 |
| `select_exam_lectures` lives in `courses/rules.py` (pure) and is re-exported by `courses/structure.py` | code generation plan Step 4 |
| Value objects are frozen dataclasses; `Extracted*` and forms are Pydantic | code generation plan Step 6 |

## 6. Resolved Item

U1-PERF-2 named a "members" page, but no story asks for one. The team decided at the Code Generation review (2026-12-04) that none is needed: U1-PERF-2 no longer mentions it, and the `Membership(course_id)` index, which only that page would have used, was removed (NFR design P3, D4).
