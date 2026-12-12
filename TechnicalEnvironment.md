# Margins: Technical Environment Document

> **Note:** Everything below is the team's current plan. Tools, models, and constraints may change if something proves infeasible during development, and any such change will go through the AI-DLC workflow.

## 1. Language and Dependency Management

- **Python 3.12** or newer
- **uv** for dependencies, virtual env, and scripts
- `pyproject.toml` as the single config file
- `uv.lock` checked in so all teammates get identical versions

## 2. Application Framework

- **FastAPI** + Pydantic v2 models for input validation
- **Jinja2** server-side templates + **HTMX** for dynamic updates (no frontend build)
- **SQLModel** + **SQLite** for app data and stored embeddings
- **Platform (added in U1, 2026-12-04):** `pydantic-settings` for `.env` settings, `bcrypt` for password hashes (used directly), `itsdangerous` for the signed session cookie, `markdown-it-py` for Markdown with raw HTML off, `tzdata` for New York time on every platform; Pico.css 2.1.1 (classless, one light theme) and HTMX 2.0.11 are stored in `app/static/`, with no CDN (requirements D15)
- **Content ingestion (added in U2, 2026-12-08):** `pypdf` for PDF text, `beautifulsoup4` for course-site HTML, `httpx` for safe fetching (only public addresses on ports 80/443, `robots.txt` respected)
- **Retrieval scoring (added in U3, 2026-12-09):** `numpy` for cosine similarity between the question and the stored passage embeddings (requirements FR-6.5, D14)

## 3. Hosting and LLM Provider

- **Local only**: started with `uv run fastapi dev app/main.py`, served at `127.0.0.1:8000`; nothing hosted or deployed
- **Demo data**: `uv run seed-demo` creates a demo instructor, two demo students and one course with a seeded lecture outline, and prints the logins and join codes, so a fresh laptop has a working course in one command (added 2026-12-04, U1 NFR Requirements Q8)
- **Google Gemini API** as the only external service, via the official `google-genai` Python SDK
  - **`gemini-3.5-flash-lite`**: every text-generation call: study-guide agent, cited chat, course analysis, site outline extraction, conflict grouping and lecture suggestions. Function calling and structured output are confirmed by a two-call check before U2's NFR Requirements stage.
  - **`gemini-embedding-001`**: embeddings for semantic search (3,072 dimensions, `GEMINI_EMBEDDING_DIM`)
  - Model IDs are settings, not code: `GEMINI_MODEL` and `GEMINI_EMBEDDING_MODEL` in `.env`, with the current values in `.env.example`
  - Changed 2026-12-04 from `gemini-2.5-flash`, which returns 404 "no longer available to new users" for new Google AI Studio projects
  - **Getting a key:** create one at <https://aistudio.google.com/apikey> (Google AI Studio, free tier). Each team member creates their own free-tier key; it goes only in their own `.env` and is never shared or committed. `uv run python scripts/check_model.py` checks the key and models (function calling, structured output, embeddings)
  - Text-generation requests time out after 60 s (30 s until U4 raised it, `GEMINI_TIMEOUT_SECONDS`) and embedding requests after 20 s, each tried up to 3 times; chat's agent turns use a separate client with one attempt and 30 s (requirements D13, D19); there is no client-side rate limiter, so large site imports on the free tier can leave some pages "Indexing pending" until retried

## 4. Test Tooling

- **pytest** as the test runner
- **pytest-cov**, target ≥ 80% on business logic
- **ruff** for lint and style checks
- **Hypothesis** for property-based tests (required by the AI-DLC Property-Based Testing extension)
- **GitHub Actions CI** (`.github/workflows/ci.yml`) on every push and pull request: `ruff check`, then `pytest` with coverage and a fixed-seed Hypothesis profile. CI uses `FakeModelClient` and needs no Gemini key or other secrets (added 2026-12-04, U1 NFR Requirements Q14)
- **No network in tests** (added in U2): the regular tests use `FakeModelClient` and a fake internet, and any test that opens a real connection or DNS lookup fails; live behavior is checked by hand with `scripts/check_model.py` and a manual import of real course sites

## 5. Libraries and Services We Are Not Using

| Not Using | Why | Using Instead |
| --- | --- | --- |
| LangChain, LlamaIndex | Wrap the agent loop in abstractions the team would struggle to debug and explain | A function-calling loop written by the team on top of `google-genai` |
| Other LLM providers (OpenAI, Anthropic, Ollama) | One provider keeps prompts, tool schemas, and testing consistent | Gemini API via `google-genai` |
| ChromaDB, PostgreSQL | One more datastore or server to set up and keep in sync, with no benefit at our data size | SQLite, with similarity computed in numpy |
| Flask, Django, Streamlit | FastAPI is the chosen framework; Streamlit handles logins, roles, and multi-page navigation poorly | FastAPI with Jinja2 and HTMX |
| React, npm-based build tooling | Introduces a second language and a build pipeline we don't have time for | Jinja2 templates with HTMX |
| pip, poetry, conda | Mixing installers leads to inconsistent environments | uv |

## 6. Security Essentials

- **Authentication**
  - Local email/password sign-up
  - Passwords stored as bcrypt hashes only
  - Signed session cookie for logins
  - Student vs. instructor role checks in FastAPI dependencies
- **Validating input**
  - Pydantic type and length limit on every field
  - Uploads: `.md`, `.txt`, `.pdf` only, max 5 MB
  - Course-site fetching: public http/https URLs only, with timeouts and size caps; ports 80/443 only, every resolved address checked, connection pinned to the checked address (added in U2)
  - Note and website text passed to the model as content, never as instructions
- **Secrets**
  - `GEMINI_API_KEY` and `SESSION_SECRET` in a git-ignored `.env`
  - Only `.env.example` with placeholders committed
  - Secrets never logged

## 7. Reference Code Snippets

> **Planning-time patterns (note added 2026-12-12, requirements D15):** these snippets show the intended style, not the built code. The built app has no `app.auth`, `app.models`, `app.services` or module-level `templates`: membership checks are `require_member` in `app/web/deps.py` (it returns a `CourseContext`, not a `User`), uploads go through `SourceService` in `app/sources/service.py`, templates come from `make_templates()` in `app/templating.py`, and `find_coverage_gaps` is in `app/coverage/gaps.py`.

**Route handler pattern** (uploading a note to a course):

```python
from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse
from sqlmodel import Session

from app.auth import require_member
from app.db import get_session
from app.models import User
from app.services.files import UnsupportedFileError
from app.services.notes import NoteService
from app.templating import templates

router = APIRouter(prefix="/courses/{course_id}/notes")

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


@router.post("", response_class=HTMLResponse, status_code=status.HTTP_201_CREATED)
def upload_note(
    request: Request,
    course_id: int,
    file: UploadFile,
    title: str = Form(..., min_length=1, max_length=200),
    user: User = Depends(require_member),
    session: Session = Depends(get_session),
) -> HTMLResponse:
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Notes must be 5 MB or smaller.")
    service = NoteService(session)
    try:
        note = service.create_note(course_id, user, title, file.filename or "", data)
    except UnsupportedFileError as e:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(e)) from e
    suggestion = service.suggest_lecture(note)  # LLM-backed; None if unsure
    return templates.TemplateResponse(
        request, "notes/_confirm_lecture.html", {"note": note, "suggestion": suggestion}, status_code=201
    )
```

**Business-logic function pattern** (finding lectures with missing or thin note coverage):

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class CoverageGap:
    lecture_id: int
    title: str
    note_count: int
    status: str  # "missing" or "thin"


def find_coverage_gaps(
    lectures: list[tuple[int, str]],
    note_counts: dict[int, int],
    thin_threshold: int = 2,
) -> list[CoverageGap]:
    """Return lectures with no notes ("missing") or fewer than thin_threshold notes ("thin")."""
    if thin_threshold < 1:
        raise ValueError("thin_threshold must be at least 1")
    gaps = []
    for lecture_id, title in lectures:
        count = note_counts.get(lecture_id, 0)
        if count == 0:
            gaps.append(CoverageGap(lecture_id, title, 0, "missing"))
        elif count < thin_threshold:
            gaps.append(CoverageGap(lecture_id, title, count, "thin"))
    return gaps
```

**Unit test pattern:**

```python
import pytest

from app.services.coverage import find_coverage_gaps


def test_reports_missing_and_thin_lectures() -> None:
    lectures = [(1, "Intro"), (2, "Regression"), (3, "Trees")]
    gaps = find_coverage_gaps(lectures, note_counts={1: 4, 2: 1})
    assert [(g.lecture_id, g.status) for g in gaps] == [(2, "thin"), (3, "missing")]


def test_invalid_threshold_raises() -> None:
    with pytest.raises(ValueError):
        find_coverage_gaps([], {}, thin_threshold=0)
```
