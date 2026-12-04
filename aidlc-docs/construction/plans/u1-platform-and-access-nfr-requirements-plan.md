# U1 Platform and Access: NFR Requirements Plan

**Stage**: CONSTRUCTION - NFR Requirements (unit U1)
**Unit**: U1 Platform and Access (C1 Web Shell and Auth, C2 Accounts, C3 Courses and Membership, C15 Jobs and Progress)
**Owner (driver)**: Amanda Johnson
**Inputs**: approved functional design in `construction/u1-platform-and-access/functional-design/`; `requirements.md` NFR-1 to NFR-7; `TechnicalEnvironment.md`
**Extensions**: Property-Based Testing enabled (full). At this stage PBT-09 applies: the PBT framework must be selected and documented in the tech stack decisions. Security Baseline and Resiliency Baseline disabled.

**Already decided (not asked again):** Python 3.12+, uv, `pyproject.toml` and `uv.lock`; FastAPI, Pydantic v2, Jinja2, HTMX; SQLModel and SQLite; markdown-it-py with raw HTML off; pytest, pytest-cov (80% on business logic), ruff, Hypothesis; local only on `127.0.0.1:8000`; demo scale (1-2 courses, 10-30 users); pages under 1 second locally (NFR-3); no Gemini calls in U1.

---

## Part A: Plan Steps

- [x] Step 1: Analyze the approved functional design and the NFRs that apply to U1
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed)
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u1-platform-and-access/nfr-requirements/`
  - [x] `nfr-requirements.md`: U1 performance, security, reliability, maintainability, testability and usability requirements, each measurable and traced to NFR-x and BR-x
  - [x] `tech-stack-decisions.md`: libraries and versions policy for U1 (password hashing, sessions, Markdown, database settings, HTMX delivery, test tooling including Hypothesis configuration for PBT-08/PBT-09)
- [x] Step 7: Present completion message (with PBT compliance summary)
- [x] Step 8: Wait for explicit approval (changes requested and applied; approved 2026-12-04)
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Fill in the letter after each `[Answer]:` tag. Choose "Other" and describe if no option fits.

### Security and Sessions

## Question 1
Which library should hash passwords?

A) The `bcrypt` package directly, wrapped in U1's `hash_password` / `verify_password` (passlib is no longer maintained and has known breakage with recent bcrypt releases)

B) passlib with its bcrypt backend

C) Other (please describe after [Answer]: tag below)

[Answer]: A. passlib is unmaintained and breaks with recent bcrypt, so we use bcrypt directly.

## Question 2
What bcrypt cost factor should be used?

A) 12 in the app (about 0.2-0.3 seconds per login on a laptop); tests use the minimum cost (4) so the suite stays fast

B) 10 everywhere (faster, weaker)

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Cost 12 is safe for real logins; cost 4 in tests keeps the suite fast.

## Question 3
How should the signed session cookie be implemented?

A) Starlette's `SessionMiddleware` (signs with `SESSION_SECRET` via itsdangerous) storing `user_id` and `login_at`; U1 code rejects sessions older than 7 days (BR-2.9). Startup refuses a `SESSION_SECRET` shorter than 32 characters

B) A custom cookie signed with itsdangerous `TimestampSigner` and a 7-day max age, without the middleware

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Starlette sessions plus our 7-day check is enough. Refusing a short SESSION_SECRET at startup protects teammates from a weak .env.

## Question 4
Should forms be protected against cross-site request forgery (CSRF)?

A) Rely on the `SameSite=Lax` session cookie plus POST-only state changes; no CSRF tokens (local demo, Security Baseline off)

B) Add a per-session CSRF token to every form and HTMX request, checked by a small dependency

C) Other (please describe after [Answer]: tag below)

[Answer]: A. The app runs only on our laptops and the Security Baseline is off, so SameSite cookies plus POST-only changes are enough.

## Question 5
How should email addresses be validated?

A) The simple rule already in BR-2.1 (one `@`, non-empty local part, domain with a dot), hand-written; no extra dependency

B) Pydantic `EmailStr`, which adds the `email-validator` package (stricter, checks more syntax rules)

C) Other (please describe after [Answer]: tag below)

[Answer]: A. The simple rule from Functional Design, with no extra dependency.

### Data and Reliability

## Question 6
How should SQLite be configured, given that background jobs write while pages read?

A) WAL journal mode, `busy_timeout` of 5 seconds, foreign keys on; one database file at `data/margins.db` (git-ignored)

B) SQLite defaults plus foreign keys on

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Background jobs write while pages read, and we don't want "database is locked" errors during the demo.

## Question 7
How should schema changes be handled as units add tables?

A) `SQLModel.metadata.create_all` on startup only; when a unit changes an existing table, delete the local database and re-seed (demo data only, documented in the README)

B) Alembic migrations from U1 onward

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Demo data is disposable, so rebuilding the database is simpler than setting up Alembic.

## Question 8
Should U1 provide a demo data command, so teammates can get a working course quickly?

A) Yes: a `seed-demo` command that creates a demo instructor, two students, one course with a seeded outline (lectures and exams, including one exam with an incomplete range) and prints the logins; used by the CP1 check and later units

B) No: use the instructor seeding command and the UI only

C) Other (please describe after [Answer]: tag below)

[Answer]: A. A one-command demo course makes the fresh-laptop README test and the video demo much easier. Yes, update TechnicalEnvironment.md to mention it.

## Question 9
What should the app log, and where?

A) Python `logging` to the console at INFO: startup, sign-up/login success and failure (email only, never passwords), course creation, joins, job start/finish/failure with job ID; full exception tracebacks at ERROR. No log files

B) Only errors (tracebacks) to the console

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Console logging at INFO, and never log passwords, session secrets, or API keys.

### Usability and Frontend Delivery

## Question 10
How should HTMX be delivered to the browser?

A) A pinned copy of `htmx.min.js` committed under `app/static/`, so the app works offline and everyone runs the same version

B) Load it from a CDN in `base.html`

C) Other (please describe after [Answer]: tag below)

[Answer]: A. A committed HTMX copy works offline and keeps all five laptops on the same version.

## Question 11
How should dates and times be shown?

A) Stored in UTC; shown in `America/New_York` (Cornell's time zone), dates as "Tue, Sep 2" and times as "3:05 PM"

B) Shown in UTC

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Our users are at Cornell, so show times in America/New_York.

## Question 12
What styling approach should the pages use? (No npm build is allowed.)

A) One small hand-written `app/static/app.css` (readable defaults, visible focus outlines, error text with an icon and words, not color alone)

B) A classless CSS file such as Pico.css committed under `app/static/`, plus a few custom rules

C) Other (please describe after [Answer]: tag below)

[Answer]: B. Pico.css gives a polished look with almost no styling work, which matters for the demo.

### Testing and Quality (PBT-08, PBT-09)

## Question 13
How should Hypothesis be configured?

A) Two profiles in `tests/conftest.py`: `dev` (100 examples, default randomness, failing seed printed by Hypothesis) and `ci` (200 examples, `derandomize=True` for a fixed, reproducible run, `print_blob=True`); `HYPOTHESIS_PROFILE` picks the profile; deadline disabled only for bcrypt and database tests

B) Hypothesis defaults with no profiles

C) Other (please describe after [Answer]: tag below)

[Answer]: A. A fixed-seed profile makes failing property tests reproducible (PBT-08).

## Question 14
The repository has no CI yet. PBT-08 requires property tests to run in CI with a fixed or logged seed. What should we do?

A) Add a GitHub Actions workflow in U1 that runs `uv run ruff check`, `uv run pytest` with the `ci` Hypothesis profile and the coverage check on every push and pull request

B) No CI: each teammate runs the same command before opening a PR, documented in the README (this would be recorded as a documented exception to PBT-08's CI requirement)

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Add a GitHub Actions workflow so property tests run in CI as PBT-08 requires. CI must use FakeModelClient and need no Gemini key or other secrets. Yes, update TechnicalEnvironment.md to mention it.

## Question 15
Which code counts as "business logic" for the 80% coverage target (NFR-5)?

A) Services and pure modules (`app/*/services.py`, pure helper modules, `app/jobs/`); routes, templates, `main.py` and CLI wrappers are excluded from the measured set but still tested by route tests

B) The whole `app/` package

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Services and pure logic are what NFR-5 means by business logic.

## Question 16
Should version numbers be pinned?

A) Lower bounds in `pyproject.toml` (for example `fastapi>=0.115`), exact versions locked in the committed `uv.lock`; upgrades only by a deliberate `uv lock --upgrade` in a PR

B) Exact pins in `pyproject.toml` as well

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Minimum versions in pyproject.toml and exact versions in uv.lock keep all five laptops identical.
