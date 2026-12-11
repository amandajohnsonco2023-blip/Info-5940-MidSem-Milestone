# Build Instructions

**Stage**: CONSTRUCTION - Build and Test (whole product, U1-U5)
**Commit built**: `main` at `dad357f` (pull requests #10-#14 merged)

Margins is a Python web app with no compile step. "Building" means installing the exact locked dependencies, configuring `.env`, creating the database and starting the server.

## Prerequisites
- **Build tool**: [uv](https://docs.astral.sh/uv/) 0.11 or newer (installs Python itself if needed).
- **Python**: 3.12 or newer (`requires-python = ">=3.12"`). Checked on 3.12 (CI), 3.13 (cloud check) and 3.14.4 (driver's Mac).
- **Dependencies**: declared in `pyproject.toml`, pinned in the committed `uv.lock`. Runtime: FastAPI, Jinja2, HTMX (vendored in `app/static/`), SQLModel/SQLite, numpy, google-genai, bcrypt, pypdf, httpx. Dev: pytest, pytest-cov, Hypothesis, ruff.
- **Environment variables** (`.env`, git-ignored; copy from `.env.example`):

  | Variable | Required | Notes |
  |---|---|---|
  | `SESSION_SECRET` | Yes | At least 32 characters; the app refuses to start otherwise |
  | `GEMINI_API_KEY` | For AI features | Each team member's own key; never committed or logged |
  | `DATABASE_URL` | No | Default `sqlite:///data/margins.db` |
  | `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL` | No | Defaults `gemini-3.5-flash-lite`, `gemini-embedding-001` |
  | `THIN_THRESHOLD`, `GUIDE_TIME_BUDGET_SECONDS`, `CHAT_TIME_BUDGET_SECONDS`, `CHAT_MODEL_TIMEOUT_SECONDS`, `GEMINI_TIMEOUT_SECONDS` | No | Defaults 2, 150, 15, 30, 60 |
- **System**: macOS or Linux, about 500 MB of disk for the virtual environment, network access to PyPI for the first install and to Google's API for AI features.

## Build Steps

### 1. Install dependencies
```bash
uv sync --locked
```

### 2. Configure the environment
```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```
Put the printed value after `SESSION_SECRET=` and your own key after `GEMINI_API_KEY=`, then check the key:
```bash
uv run python scripts/check_model.py
```

### 3. Build and start
```bash
uv run seed-demo
uv run fastapi dev app/main.py
```
Tables are created at startup. `seed-demo` adds the demo course and the demo accounts it prints.

### 4. Verify the build
- **Expected output**: `uv sync --locked` finishes without resolving changes; `fastapi dev` serves `http://127.0.0.1:8000`; `/` redirects to the login page; the demo instructor sees Outline, Notes, Guides, Chat, Upload, Coverage and Settings.
- **Artifacts**: `.venv/` (environment), `data/margins.db` (SQLite database, git-ignored), `reports/` (evaluation reports, git-ignored except the committed cited one).
- **Acceptable warnings**: a `DeprecationWarning` from FastAPI's telemetry about `opentelemetry._logs`; a uv note that `UV_NATIVE_TLS` is deprecated on machines that set it.

## Troubleshooting

### `uv: command not found`
- **Cause**: uv is not installed or not on the shell's PATH.
- **Solution**: `curl -LsSf https://astral.sh/uv/install.sh | sh`, then `source "$HOME/.local/bin/env"` (or `brew install uv`).

### `uv sync --locked` fails
- **Cause**: `pyproject.toml` was edited without updating `uv.lock`, or the network blocks PyPI.
- **Solution**: run `uv lock` and commit `uv.lock`, or retry on a network that reaches PyPI.

### The app will not start: session secret
- **Cause**: `SESSION_SECRET` missing or shorter than 32 characters.
- **Solution**: generate one as in step 2.

### AI features say to try again, or notes stay "Indexing pending"
- **Cause**: missing or invalid `GEMINI_API_KEY`, or the free tier's per-minute limit.
- **Solution**: run `scripts/check_model.py`; wait a minute and retry.

### Errors about a missing column after pulling new code
- **Cause**: a unit changed an existing table; Margins has no migrations.
- **Solution**: stop the app, `rm data/margins.db*`, start again and rerun `uv run seed-demo`.
