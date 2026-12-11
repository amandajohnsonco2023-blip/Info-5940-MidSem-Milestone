# Unit Test Execution

The regular suite never calls the live Gemini API or the network: it uses a fake model client, a fake internet and temporary databases, and needs no `.env`.

## Run Unit Tests

### 1. Execute all tests (as CI does)
```bash
uv run ruff check
HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov
```
Only the pure and service-level tests:
```bash
uv run pytest tests/unit tests/services
```

| Folder | Tests | What they cover |
|---|---|---|
| `tests/unit/` | 471 | Pure rules: accounts, courses, sources, chunking, URLs, trust weights, retrieval scoring, conflicts, citations, guide assembly, coverage gaps and rows, chat outcome and history, evaluation matching; property-based tests (Hypothesis) |
| `tests/services/` | 553 | Services against a real SQLite database: accounts, courses, structure, site import, safe fetching, sources, jobs, trust, retrieval, conflicts, agent runner and tools, guides, chat, coverage, evaluation runner; stateful property tests for trust, guides and chat threads |

### 2. Review results
- **Expected**: all tests pass, 0 failures; ruff prints "All checks passed!".
- **Coverage**: at least 80% on `app/` (enforced by `fail_under = 80`); measured 96.41%.
- **Report**: printed by `pytest --cov` (`--cov-report=term-missing` lists uncovered lines).
- **Profiles**: `HYPOTHESIS_PROFILE=dev` (default, 100 examples) is faster; `ci` uses 200 examples and a fixed seed.

### 3. Fix failing tests
1. Read the failing test's output (pytest prints the assertion and, for Hypothesis, the minimal failing example).
2. Reproduce it alone: `uv run pytest path/to/test_file.py::test_name -x`.
3. Fix the code (or the test if the design changed through the workflow, recorded in `audit.md`).
4. Rerun the full suite until it passes.
