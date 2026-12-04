# U1 Platform and Access: Code Summary

**Stage**: CONSTRUCTION - Code Generation (unit U1), Part 2 complete (plan Steps 1-18)
**Branch**: `unit/u1-platform-and-access` (to be merged to `main` through a reviewed pull request)
**Driver**: Amanda Johnson
**Details**: `business-logic-summary.md` (Steps 1-9) and `web-and-frontend-summary.md` (Steps 10-13)

---

## 1. Result

| Check | Result (2026-12-04) |
|---|---|
| `uv lock --check` | Consistent (76 packages) |
| `uv run ruff check` | Clean |
| `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov` | **284 passed**, 0 failed |
| Coverage (gate 80%; `main.py`, routes and CLIs are excluded from the gate but still tested) | **96.08%** |
| CP1 integration test | Passes; ran 10 times in a row without failure |
| GitHub Actions CI (`.github/workflows/ci.yml`) | Passes on GitHub: push run 47420751682 (commit a6ea5fd) and both checks on PR #10. Earlier runs failed in "Set up job" because of the nonexistent `setup-uv@v10` tag (review fix, section 7). |
| Documented start command `uv run fastapi dev app/main.py` | Serves `/login` with 200, run by hand from the repository root and by `tests/integration/test_start_command.py` (review fix) |

One warning remains in the test output: a `DeprecationWarning` raised inside FastAPI's telemetry module when it imports `opentelemetry._logs`. It comes from a third-party package, and Margins turns that telemetry off.

## 2. Files Created

| Area | Files |
|---|---|
| Project | `pyproject.toml`, `uv.lock`, `.gitignore`, `.env.example`, `README.md` (new "Running Margins Locally" section; existing sections kept), `.github/workflows/ci.yml` (actions pinned to exact release tags) |
| Application (49 Python modules) | `app/main.py` (entry point), `factory.py`, `config.py`, `clock.py`, `db.py`, `dbtypes.py`, `logging_setup.py`, `errors.py`, `rerun.py`, `forms.py`, `services_base.py`, `templating.py`; `app/accounts/` (rules, models, forms, passwords, services, seed, routes, cli); `app/courses/` (enums, rules, models, forms, services, requests, structure, routes, request_routes); `app/jobs/` (enums, models, services, runner, routes); `app/web/` (deps, htmx, handlers, routes, permissions, timefmt, markdown); `app/demo/` (service, cli); package `__init__.py` files |
| Templates (28) | 11 pages, 12 partials and 5 error pages under `app/templates/` (list in `web-and-frontend-summary.md` section 4) |
| Static (3) | `htmx.min.js` 2.0.11, `pico.classless.min.css` 2.1.1 (SHA-256 in `tech-stack-decisions.md` 3.6), `app.css` |
| Tests (28 Python files) | `tests/conftest.py`, `helpers.py`, `strategies.py`, `timing.py`; `tests/unit/` (4 test files), `tests/services/` (5), `tests/web/` (`conftest.py` and 6 test files), `tests/integration/` (`test_cp1.py`, `test_start_command.py`) |

**Layout differences from plan section 1.6:**
- Web tests are in `tests/web/`, not `tests/routes/`.
- The app, client and settings fixtures are in `tests/web/conftest.py`. The shared `tests/conftest.py` keeps the Hypothesis profiles and the clock and database fixtures.
- Value objects and enums live in `models.py` and `enums.py` (plan Step 6 note).
- `dbtypes.py`, `forms.py` and `services_base.py` are small shared modules the layout did not list.
- `create_app` lives in `app/factory.py`; `app/main.py` is only the entry point (review fix, section 7).

## 3. Stories

| Story | Status | Main tests |
|---|---|---|
| US-1.1 Sign up | Done | `tests/web/test_accounts_web.py`, S3 tests, P-2.1 to P-2.4 |
| US-1.2 Log in and out | Done | `test_accounts_web.py`, session tests in `test_platform_web.py`, P-1.2, P-2.5 |
| US-1.3 Seeded instructor account | Done | `tests/services/test_accounts.py` (seeding, P-2.6), `test_accounts_web.py` |
| US-2.1 Create a course | U1 part done; fully done at CP2. Starting the website import is U2 (US-3.1); until then the course page says the outline appears after the import. | `tests/web/test_courses_web.py`, `tests/services/test_courses.py` |
| US-2.2 Share and regenerate join codes | Done | `test_courses_web.py` (including "students never see a join code") |
| US-2.3 Join with a student code | Done | `test_courses_web.py`, P-3.4 to P-3.6 |
| US-3.5 Browse the course outline (U1 part) | U1 part done: outline, exams, lecture page frame. Tagged notes, badges and counts come with U2 and U3 (CP3). | `test_courses_web.py`, `tests/services/test_structure.py` |
| US-2.4 Join as a TA | Done | `test_courses_web.py`, CP1 |
| US-2.5 Request a course | Done | `tests/web/test_requests_web.py` |
| US-2.6 Act on course requests | Done | `test_requests_web.py`, CP1 |

## 4. Property-to-Test Map (all 24 U1 properties; PBT-01)

| Property | Category | Test |
|---|---|---|
| P-1.1 | Invariant | `tests/unit/test_web_rules.py` |
| P-1.2 | Oracle | `tests/unit/test_web_rules.py` |
| P-2.1, P-2.2, P-2.4, P-2.5 | Idempotence, invariant, oracle, invariant | `tests/unit/test_account_rules.py` |
| P-2.3, P-2.6 | Round-trip, idempotence | `tests/services/test_accounts.py` |
| P-3.1 to P-3.10, P-3.13 | See business rules 10 | `tests/unit/test_course_rules.py` |
| P-3.11, P-3.12 | Invariant, idempotence | `tests/services/test_structure.py` |
| P-15.1 | Stateful (`RuleBasedStateMachine`) | `tests/services/test_jobs.py::TestJobStateMachine` |
| P-15.2, P-15.3 | Invariant | `tests/services/test_jobs.py` |

## 5. PBT Extension Compliance (full enforcement)

| Rule | Status | Evidence |
|---|---|---|
| PBT-01 Property identification | Compliant | All 24 properties in business rules 10 have tests; none added or dropped |
| PBT-02 Round-trip | Compliant | P-2.3, P-3.2, P-3.4 |
| PBT-03 Invariants | Compliant | P-1.1, P-2.2, P-2.5, P-3.1, P-3.3 to P-3.9, P-3.11, P-3.13, P-15.2, P-15.3 |
| PBT-04 Idempotence | Compliant | P-2.1, P-2.6, P-3.1, P-3.8, P-3.10, P-3.12 |
| PBT-05 Oracle | Compliant | P-1.2, P-2.4, P-3.5, P-3.9, P-3.13 |
| PBT-06 Stateful | Compliant | P-15.1 `RuleBasedStateMachine` (create, start, event, succeed, fail, startup recovery) |
| PBT-07 Generators | Compliant | `tests/strategies.py` domain generators (emails, codes, terms, URLs, outlines, job kinds, events) |
| PBT-08 Shrinking and reproducibility | Compliant | `dev`/`ci` profiles; CI uses `ci` (`derandomize`, `print_blob`); shrinking never disabled; `deadline=None` only on bcrypt and database-backed properties, each with a comment |
| PBT-09 Framework | Compliant | Hypothesis 6.170.28 |
| PBT-10 Examples alongside | Compliant | Example tests for every U1 story scenario (section 3) and every reliability check |

## 6. How to Run

See the README section "Running Margins Locally":
- `uv sync`, then copy `.env.example` to `.env` with a `SESSION_SECRET` of 32 or more characters.
- `uv run fastapi dev app/main.py`.
- `uv run seed-demo` (local demo passwords only) and `uv run seed-instructors <file.csv>`.
- `uv run pytest --cov`.

## 7. Design Decisions Made During Code Generation

All of these are recorded in the design documents and `audit.md`. Lists: `business-logic-summary.md` section 5 and `web-and-frontend-summary.md` section 6.

**Review fix (Request Changes round 1, 2026-12-04):** the documented start command `uv run fastapi dev app/main.py` (README, `TechnicalEnvironment.md`, `requirements.md` line 180) failed with "Could not find FastAPI app in module". Cause: `app/main.py` built `app` lazily through a module `__getattr__`, which the FastAPI CLI cannot see. Fix: `create_app` moved to `app/factory.py`, and `app/main.py` became `app = create_app()`. The review also found that a missing `SESSION_SECRET` (as opposed to a short one) stopped startup without the help text that U1-SEC-4 requires; it now goes through the same check. Added `tests/integration/test_start_command.py`. Recorded in `logical-components.md` L3, `nfr-requirements.md` U1-SEC-4 (verification), the plan (Steps 10, 12, 17) and `web-and-frontend-summary.md` section 1.

**Review fix (Request Changes round 3, 2026-12-04):** CI failed on GitHub for every push and on PR #10 because `ci.yml` used `astral-sh/setup-uv@v10`, a tag that does not exist (setup-uv publishes exact tags such as `v10.4.2`; its last bare major tag is `v7`). The local verification could not show this, and an earlier note in this summary's completion message wrongly suggested GitHub Actions might be disabled. Fix: actions pinned to exact release tags (`actions/checkout@v7.0.1`, `astral-sh/setup-uv@v10.4.2`); pinning rule added to `tech-stack-decisions.md` 4.4; plan Steps 16 and 17 now check that tags exist and that the GitHub run passes after pushing.

Requirements and stories impact: **none**. `requirements.md` and `stories.md` were not changed; every decision refines a U1 design document.

## 8. Open Items

Resolved at the Code Generation review (2026-12-04):
- **No members page.** No story asks for one. U1-PERF-2 no longer mentions it, and the unused `Membership(course_id)` index was removed.
- **Code generation decisions agreed:** FastAPI telemetry off; flash messages in the signed session cookie; test folder names.

Still open:

| Item | For |
|---|---|
| US-2.1 "the website import starts automatically" is U2 work (US-3.1), recorded as a U2 responsibility in `unit-of-work.md`. U1 stores the URL; U2 starts a `site_import` job after `create_course` and `create_from_request`. US-2.1 is fully done at CP2. | U2 |
| US-3.5 note counts, tagged notes, badges and "Not tied to a lecture" | U2, U3 (template comments mark where they go) |

## 9. Interfaces Ready for U2

- Application: `create_app`, `get_session`, `session_factory`, `Settings` (with `gemini_*` fields), `Clock`.
- Auth dependencies: `require_member`, `require_course_instructor`. `CourseContext`.
- Exceptions and errors: domain exceptions, `UserFacingError`, `run_with_rerun`.
- Jobs: `JobService`, `JobRunner.start(job, work)`, where `work(session, job_id)` returns the `result_ref`.
- Course structure: `CourseStructureService.replace_structure(course_id, outline, before_remove)`, `get_outline`, `lectures_for_scope`, `select_exam_lectures`, `check_public_url_syntax`.
- Templates and rendering: `render(request, page, ctx, partial=...)`, `flash`, `base.html`, `partials/form_field.html` macros, `partials/job_status.html`, `render_markdown`.
- Test support: `tests/helpers.py`, `tests/strategies.py`, `tests/web/conftest.py`.
