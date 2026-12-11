# Integration Test Instructions

## Purpose
Check that the five units work together through the real app: routes, services, the database, jobs, the agent and the model client interface.

## Test Scenarios (automated, `tests/integration/` and `tests/web/`)

Each checkpoint test builds the whole app with `create_app`, a temporary database, inline jobs, the fake model client and a fake internet, and drives it over HTTP like a browser.

| Scenario | Units | Test | Expected result |
|---|---|---|---|
| CP1 Accounts and courses | U1 | `test_cp1.py` | Sign up, log in, instructor creates a course, student joins by code, roles enforced |
| CP2 Content ingestion | U1 → U2 | `test_cp2.py` | Course website import builds the outline; uploads are parsed, chunked, embedded and tagged |
| CP3 Trust and retrieval | U2 → U3 | `test_cp3.py` | Upvotes and endorsements change weights; retrieval ranks by relevance and trust; conflicts are stored with versions and labels |
| CP4 Study guides | U3 → U4 | `test_cp4.py` | The agent generates a cited guide with disagreement blocks and coverage gaps; anonymous authors stay anonymous; a prompt-injection note has no effect |
| CP5 Chat and coverage | U2-U4 → U5 | `test_cp5.py` | A student's cited answer links to the note; a not-covered answer; another student gets 404 on the thread and 403 on Coverage |
| Start command | U1 | `test_start_command.py` | The documented start command and settings work |
| Web layer | all | `tests/web/` (184 tests) | Every page and HTMX partial, permissions (403/404), validation (422), error pages, escaping |

## Setup
No services to start: SQLite is a file, jobs run inline in tests, and the model and internet are fakes.

## Run Integration Tests
```bash
uv run pytest tests/integration tests/web
```
- **Expected**: 7 integration tests and 184 web tests pass.
- **Logs**: pytest output; the app logs to stderr during tests (captured by pytest, shown on failure).

## Live Integration Checks (manual, with a real key)
Each unit's driver also ran its checkpoint against the real Gemini API and a browser (recorded in `audit.md` and each unit's `code-summary.md`). To repeat the end-to-end check on `main`:
```bash
uv run seed-demo
uv run fastapi dev app/main.py
```
Then follow `e2e-test-instructions.md`.

## Cleanup
Tests delete their temporary databases themselves. For a manual run, stop the server (Ctrl+C) and, if wanted, `rm data/margins.db*`.
