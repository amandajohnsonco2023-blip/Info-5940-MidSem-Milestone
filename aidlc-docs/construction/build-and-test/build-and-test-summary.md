# Build and Test Summary

**Stage**: CONSTRUCTION - Build and Test (whole product)
**Commit**: `main` at `dad357f`, 2026-12-11 (U1 #10, U2 #11, U3 #12, U4 #13, U5 #14 merged)
**Run by**: Claude in a clean checkout on Linux, Python 3.13; repeated by Anushka Vijay on her Mac (section 6).

## 1. Build Status
- **Build tool**: uv 0.11 (`uv sync --locked`), Python 3.12+
- **Build status**: Success. Installs from `uv.lock` with no changes; `ruff check` passes; the app starts and `seed-demo` creates the demo course and accounts.
- **Artifacts**: `.venv/`, `data/margins.db` (git-ignored), `reports/` (git-ignored except the cited evaluation report)
- **Smoke check of the running app**: as instructor Dana, the course, Guides, Chat, Coverage, Disagreements and Settings pages return 200 and the nav shows all seven tabs; as student Sam, Guides and Chat return 200, Coverage returns 403 and there is no Coverage tab.

## 2. Test Execution Summary

### Unit and service tests
- **Total**: 1024 (`tests/unit` 471, `tests/services` 553)
- **Coverage**: 96.41% of `app/` (minimum 80%)
- **Status**: Pass

### Integration and web tests
- **Scenarios**: CP1-CP5 and the start command (7 tests) plus 184 web tests
- **Status**: Pass

### Whole suite
`HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov`: **1215 passed, 0 failed** in 4 min 28 s (one known FastAPI deprecation warning).

### Performance
| Measure | Target | Result | Status |
|---|---|---|---|
| Page loads at demo scale (17 timed tests) | < 1 s | all pass | Pass |
| Study guide, 10 lectures | about 2 min | 33-42 s (evaluation runs) | Pass |
| Analyze course, 10 lectures | about 5 min | 154-251 s | Pass |
| Chat answer | about 20 s | about 8-10 s | Pass (chat timed only roughly) |

### Additional tests
- **Security**: Pass. Permission, anonymity, private-thread, upload, safe-fetch, injection and escaping tests pass; `pip-audit` found no known vulnerabilities in the locked runtime dependencies; `bandit` found no High issues and two reviewed Medium findings (B704 on already-escaped Markdown output). See `security-test-instructions.md`.
- **End-to-end**: Pass for every unit's live checkpoint run with a real key and a browser (recorded in `audit.md`); the U5 browser and CP5 live check passed on 2026-12-10.
- **Contract tests**: N/A (one app, no separate services).
- **Evaluation (NFR-5, live)**: three runs on the planted course: planted conflicts found 3, 4 and 3 of 5; coverage gaps exact; chat probes 8 of 8 in the last two runs; citation validity 100%. Report: `reports/evaluation-2026-12-10-2032.md`.

## 3. Overall Status
- **Build**: Success
- **All tests**: Pass
- **Ready for Operations**: Yes for the local demo. Operations is a placeholder in this workflow; Margins runs locally only (NFR-1), with no deployment planned in the course.

## 4. Known Limitations
- The model's conflict checks vary between runs (3-4 of 5 planted conflicts); the Vision target of at least 4 of 5 was met in one of three runs.
- Guides did not place the detected instructor-material contradiction in two runs.
- On the free tier, rate limits can leave website pages "Indexing pending" or make a chat answer show "Try again".
- Chat answer times were estimated, not timed, in the CP5 live check.

## 5. Instruction Files
- `build-instructions.md`
- `unit-test-instructions.md`
- `integration-test-instructions.md`
- `performance-test-instructions.md`
- `security-test-instructions.md`
- `e2e-test-instructions.md`

## 6. Team Member's Run
Anushka Vijay ran the suite on `main` on her Mac (macOS, Python 3.14.4) on 2026-12-11: `HYPOTHESIS_PROFILE=ci TIMING_MARGIN=3 uv run pytest --cov` gave **1215 passed, 0 failed, coverage 96.20%** in 1 min 32 s (the same one FastAPI deprecation warning). The ruff output and the GitHub Actions status were not pasted into the record.
