# U1 Platform and Access: Tech Stack Decisions

**Unit**: U1 Platform and Access
**Fixed earlier (not revisited)**: Python 3.12+, uv, `pyproject.toml` + committed `uv.lock`; FastAPI, Pydantic v2, Jinja2, HTMX; SQLModel + SQLite; markdown-it-py; pytest, pytest-cov, ruff, Hypothesis (NFR-1, NFR-5, TechnicalEnvironment.md).

**Version policy (Q16: A)**: `pyproject.toml` gives lower bounds only; `uv.lock` holds the exact versions and is committed. Upgrades happen only in a PR that runs `uv lock --upgrade` and passes CI. The bounds below are minimums known to have the features U1 uses; Code Generation records the locked versions in the unit's code summary.

---

## 1. Runtime Dependencies Added by U1

| Package | Bound | Used for | Decision and reason |
|---|---|---|---|
| `fastapi[standard]` | `>=0.115` | Web framework; the `standard` extra brings `uvicorn`, `fastapi-cli` (for `uv run fastapi dev app/main.py`), `jinja2`, `python-multipart` (form posts) and `httpx` | Already chosen (NFR-1). The extra also installs `email-validator`; U1 does not use it (Q5: A) |
| `sqlmodel` | `>=0.0.22` | Models and sessions on SQLite | Already chosen (NFR-1) |
| `pydantic` | `>=2.9` | Form and settings validation | Already chosen (NFR-1) |
| `pydantic-settings` | `>=2.6` | Load `SESSION_SECRET`, `BCRYPT_ROUNDS`, `DATABASE_URL` (and later `GEMINI_*`) from the environment and `.env` in one validated `Settings` class; `SESSION_SECRET` has `min_length=32`, so a short secret stops startup (U1-SEC-4) | **New, chosen in this stage.** Pydantic's own package; avoids hand-written `.env` parsing. Flagged for team review |
| `bcrypt` | `>=4.2` | `hash_password` / `verify_password` (Q1: A) | Direct use, no passlib. Recent bcrypt raises an error on inputs over 72 bytes; U1 rejects those earlier anyway (BR-2.1) |
| `itsdangerous` | `>=2.2` | Required by Starlette `SessionMiddleware` for cookie signing (Q3: A) | Not installed by FastAPI on its own |
| `markdown-it-py` | `>=3.0` | `render_markdown` with `html=False` and a link-scheme check (BR-9.2) | Already chosen |
| `tzdata` | `>=2024.1`, every platform | Time zone database for `zoneinfo` (`America/New_York`) | **New, chosen in this stage; on every platform per team review.** Windows, minimal Linux images, CI images and the team's Chromebook Linux container may lack a system time zone database; `zoneinfo` falls back to this package |

## 2. Development Dependencies (`[dependency-groups] dev`)

| Package | Bound | Used for |
|---|---|---|
| `pytest` | `>=8.3` | Test runner |
| `pytest-cov` | `>=5.0` | Coverage with `--cov-fail-under=80` |
| `hypothesis` | `>=6.115` | Property-based tests (PBT-09) |
| `ruff` | `>=0.8` | Lint |

`httpx` (needed by FastAPI's `TestClient`) comes with `fastapi[standard]`.

## 3. Component Settings

### 3.1 Password hashing (Q1: A, Q2: A)
- `bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=settings.bcrypt_rounds))`; `bcrypt.checkpw` to verify.
- `BCRYPT_ROUNDS` default **12**; the test settings set **4** (bcrypt's minimum). Values below 4 or above 15 fail settings validation.

### 3.2 Sessions (Q3: A)
- `SessionMiddleware(secret_key=settings.session_secret, session_cookie="margins_session", max_age=7*24*3600, same_site="lax", https_only=False)`.
- Session contents: `user_id` (int) and `login_at` (UTC ISO 8601 string). The current-user dependency calls the pure check `session_is_valid(login_at, now)` (P-1.2) and clears the session if it fails.
- Starlette re-sends the cookie with a fresh `max_age` on every response, so the 7-day limit from login is enforced by `login_at`, not by the cookie lifetime (BR-2.9).

### 3.3 CSRF (Q4: A)
- No token library. Rule for all units: state changes use POST (HTMX `hx-post`); GET handlers are read-only.

### 3.4 SQLite (Q6: A, Q7: A)
- `DATABASE_URL` default `sqlite:///data/margins.db`; engine created with `connect_args={"check_same_thread": False}` (FastAPI runs sync routes and background tasks in worker threads).
- A SQLAlchemy `connect` event runs on each connection: `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`, `PRAGMA foreign_keys=ON`.
- `SQLModel.metadata.create_all(engine)` on startup, then interrupted-job recovery (BR-8.6). No Alembic.
- `.gitignore` adds `data/` (the `.db`, `-wal` and `-shm` files). *(U5 also added `reports/` for evaluation reports, U5-EVAL-2.)*
- Timestamps are timezone-aware UTC `datetime` values.

### 3.5 Logging (Q9: A)
- `logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")` in `app/main.py`; one logger per module (`logging.getLogger(__name__)`).
- No log files, no third-party logging library.
- FastAPI's built-in OpenTelemetry bridge is turned off in `create_app` (`telemetry={"tracing": False, "metrics": False, "logs": False}`). Found during Code Generation: FastAPI 0.165.1 with opentelemetry-api 1.46.0 (pulled in by `fastapi[standard]`) misdetects a configured logger provider and then calls `get_logger` with an outdated signature, so every request fails with a `TypeError`. Margins exports no telemetry (console logging only), so turning it off loses nothing, and the locked versions stay as they are.

### 3.6 Frontend assets (Q10: A, Q12: B)
| File | Source | Version | License |
|---|---|---|---|
| `app/static/htmx.min.js` | npm package `htmx.org@2.0.11`, file `dist/htmx.min.js` (npm integrity checked) | **HTMX 2.0.11** (recorded at U1 Code Generation, 2026-12-04); SHA-256 `d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717` | 0BSD |
| `app/static/pico.classless.min.css` | npm package `@picocss/pico@2.1.1`, file `css/pico.classless.min.css` (npm integrity checked) | **Pico 2.1.1**, classless build (recorded at U1 Code Generation, 2026-12-04); SHA-256 `61207a40ffc02a42d1e50143651c121beab70ed413c934c1ff84fa263ba436b0` | MIT |
| `app/static/app.css` | Written by the team | n/a | n/a |

No CDN links. `base.html` loads Pico, then `app.css`, then HTMX with `defer`.

*UI polish (2026-12-11, `construction/plans/ui-polish-plan.md`):* the app is pinned to Pico's light theme (`data-theme="light"` on `<html>`; it no longer follows the computer's dark setting). `app.css` sets Pico's variables from one palette (paper `#f7f9fc`, ink `#1d2333`, pen blue `#2d4c9e`, pencil `#5c6576`, ruled line `#dce3ee`, margin red `#b8443b`, highlighter `#f2d54b`, leaf green `#2e7350`, each with a light tint); every text color pair meets WCAG AA 4.5:1. Reading text uses a local book-serif stack (Charter, Iowan Old Style, Source Serif, Georgia); no fonts are downloaded.

### 3.7 Dates and times (Q11: A)
- `zoneinfo.ZoneInfo("America/New_York")` (standard library, with the `tzdata` package installed on every platform).
- Jinja filters `local_date` ("Tue, Sep 2"), `local_time` ("3:05 PM"), `local_datetime` ("Tue, Sep 2, 3:05 PM"), built from `weekday()`, month abbreviations and `hour % 12 or 12`, not from `%-d`/`%-I` (unsupported on Windows).

### 3.8 Demo data (Q8: A)
- Console script `seed-demo` in `[project.scripts]` (alongside `seed-instructors`), run as `uv run seed-demo`. Logic in a service function so tests can call it on a temporary database.
- It goes through the existing services only: the demo instructor is flagged by the `seed_instructors` logic (so the instructor flag is still set only by the seeding code, US-1.3, FR-1.3), the course is created by `CourseService`, students join with the student code, and the outline is written by `replace_structure` (the only outline writer, BR-6.1).

### 3.9 Lint (ruff)
- `target-version = "py312"`, `line-length = 100`.
- Rule sets: `E`, `F`, `W`, `I` (imports), `B` (bugbear), `UP` (pyupgrade), `S311` (no `random` for security values), `S307` (no `eval`), `S301` (no `pickle`), matching NFR-1's ban on `eval`/`exec`/`pickle` on user content.
- `flake8-bugbear.extend-immutable-calls` lists `fastapi.Depends`, `Query`, `Form` and `Path`, so B008 accepts FastAPI's dependency defaults (the documented FastAPI pattern).

## 4. Testing and PBT (PBT-08, PBT-09; Q13: A, Q14: A, Q15: A)

### 4.1 Framework selection (PBT-09)
**Hypothesis** is the property-based testing framework for all units.

| PBT-09 requirement | How Hypothesis meets it |
|---|---|
| Custom generators for domain types | `@st.composite` strategies in `tests/strategies.py` (emails, passwords by byte length, course codes, terms, join codes, IP literals and URLs, outlines, job command sequences) |
| Automatic shrinking | On by default; never disabled in this project |
| Seed-based reproducibility | `ci` profile uses `derandomize=True`; in `dev`, a failure prints the shrunk example and a `@reproduce_failure` blob / seed |
| Integration with the test runner | Hypothesis' pytest plugin (installed with Hypothesis); `pytest --hypothesis-seed=<n>` replays a run |
| Stateful testing (PBT-06) | `hypothesis.stateful.RuleBasedStateMachine` for P-15.1 |

### 4.2 Profiles (in `tests/conftest.py`)

```python
from hypothesis import settings, HealthCheck
import os

settings.register_profile("dev", max_examples=100)
settings.register_profile(
    "ci",
    max_examples=200,
    derandomize=True,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.getenv("HYPOTHESIS_PROFILE", "dev"))
```

`deadline=None` is set per test, only on bcrypt and database-backed properties (P-2.3, P-2.6, P-3.11, P-3.12, P-15.1, P-15.2), with a comment. P-2.3 also lowers `max_examples` because each example hashes twice.

### 4.3 Coverage (Q15: A)
In `pyproject.toml`:
- `[tool.coverage.run] source = ["app"]`, `omit = ["app/main.py", "app/*/routes.py", "app/*/cli.py", "app/*/__main__.py"]`
- `[tool.coverage.report] fail_under = 80`, `show_missing = true`
- Templates are not Python and are not measured. Route modules stay tested by route tests.

### 4.4 CI (Q14: A)
`.github/workflows/ci.yml`, on `push` and `pull_request`:
1. `actions/checkout@v7.0.1`
2. `astral-sh/setup-uv@v10.4.2` (with Python 3.12)
3. `uv sync --locked`
4. `uv run ruff check`
5. `uv run pytest --cov --cov-report=term-missing` with `HYPOTHESIS_PROFILE=ci` and `TIMING_MARGIN=3` (timed tests allow 3x their target on shared runners; U1-TEST-7)

**Pinning rule** (team decision at Code Generation review, 2026-12-04): every action is pinned to an **exact release tag** (`vX.Y.Z`), never a bare major tag (`vX`) or a branch. Not every action publishes bare major tags: `astral-sh/setup-uv` has none after `v7`, so `@v10` could not be resolved and CI failed before running any step. Exact tags keep CI reproducible like `uv.lock` and stay readable. Commit SHAs were considered and not chosen: more protection than a local class project with the Security Baseline off needs. Before using a new tag, check that it exists (`gh api repos/<owner>/<action>/git/ref/tags/<tag>`). Version bumps are made by hand in a reviewed pull request.

No repository secrets are used. `GEMINI_API_KEY` is not set, so any accidental live model call fails instead of spending quota; later units use `FakeModelClient` in tests. Tests set their own throwaway `SESSION_SECRET`.

## 5. Considered and Not Chosen

| Option | Why not |
|---|---|
| passlib (Q1) | Unmaintained; breaks with recent bcrypt releases |
| Custom `TimestampSigner` cookie (Q3) | More code than `SessionMiddleware` for the same result |
| CSRF tokens (Q4) | Local demo, Security Baseline off; SameSite=Lax plus POST-only changes accepted |
| `EmailStr` / email-validator (Q5) | The BR rule is enough; keeps validation in our own tested function |
| Alembic (Q7) | Demo data is disposable; rebuild instead |
| HTMX from a CDN (Q10) | Needs internet; versions could drift between laptops |
| Hand-written CSS only (Q12) | More styling work before the demo |
| python-dotenv + `os.environ` | Would need hand-written validation; `pydantic-settings` validates in one place |
