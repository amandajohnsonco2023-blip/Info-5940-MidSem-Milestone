# Performance Test Instructions

## Purpose
Check Margins against NFR-3 (performance and scale). Margins runs locally for a class demo, so there is no load or stress testing of a deployed service; the targets are response times at demo scale.

## Performance Requirements (NFR-3, NFR-4)
| Requirement | Target |
|---|---|
| Demo scale | 1-2 courses, about 10-30 users, about 25 lectures and up to about 200 notes per course |
| Ordinary page loads | under 1 second locally |
| Study guide generation | about 2 minutes, with progress |
| Analyze course | about 5 minutes for 10 lectures, with progress |
| Chat answer | about 20 seconds |
| Concurrent users | not load-tested; single local server, `JOB_MAX_WORKERS=4` background jobs |

## 1. Page Load Tests (automated)
`tests/web/test_timing.py` (17 tests, marked `timed`) seeds demo scale (25 lectures, about 200 notes, 50 conflicts, 50 chat threads) and checks that the fastest of several loads is under 1 second for the course, lecture, settings, join and course-request pages, the guide pages, the chat pages and the coverage page and Endorse action, and that job status polling answers in under 100 ms with 200 events.
```bash
TIMING_MARGIN=3 uv run pytest -m timed
```
`TIMING_MARGIN` multiplies each limit for slower machines (CI uses 3). Skip with `-m "not timed"`.

## 2. AI Feature Timings (manual, real key)
The AI timings depend on Google's API and the free tier's rate limits, so they are measured live, not in pytest.
```bash
uv run python scripts/evaluate.py
```
The evaluation prints and reports the time of each step on the 10-lecture planted course: indexing 31 notes, Analyze course, one Final-exam guide and 8 chat answers. Chat and Analyze course can also be timed by hand in the browser (see `e2e-test-instructions.md`).

## 3. Results
| Measure | Target | Measured | Source |
|---|---|---|---|
| Page loads at demo scale | < 1 s | all 17 timed tests pass (with `TIMING_MARGIN=3`) | pytest on `main`, 2026-12-11 |
| Study guide (10 lectures, 31 notes) | about 2 min | 33-42 s | three evaluation runs, 2026-12-10 |
| Analyze course (10 lectures) | about 5 min | 154-251 s | three evaluation runs, 2026-12-10 |
| Chat answer | about 20 s | about 10 s (driver's estimate, not timed); 8 probes in 60-64 s per run (about 8 s each) | CP5 live check; evaluation runs |
| Indexing 31 notes | — | 101-138 s | evaluation runs |

## 4. If a Target Is Missed
1. Find the slow step in the evaluation report's timings or the app log.
2. For pages: look for per-row queries (the coverage page uses grouped queries, tested at 5 and 25 lectures).
3. For AI steps: check for rate-limit retries in the log; on the free tier, wait and rerun before changing code.
4. Change code only through the workflow, then rerun the timed tests and the evaluation.
