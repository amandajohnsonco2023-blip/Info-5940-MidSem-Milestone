# Margins: Units of Work

**Stage**: INCEPTION - Units Generation (revised 2026-12-04 for sequential construction)
**Inputs**: `unit-of-work-plan.md` (answers Q1-Q11, approved), `application-design.md` and the four detailed design documents (approved), `stories.md`
**Related**: [`unit-of-work-dependency.md`](unit-of-work-dependency.md), [`unit-of-work-story-map.md`](unit-of-work-story-map.md)

Margins is one FastAPI application (a modular monolith). A **unit of work** here is a set of components, tables and stories that one teammate owns. Units are **modules inside one app**, not separately deployed services (Q10: A).

> **Revision 2026-12-04 (sequential construction).** The final project instructions require one AI-DLC workflow with one driver at a time, so units are built **one at a time, in the order U1 → U2 → U3 → U4 → U5**, instead of in parallel after shared contracts. Two components moved so that no unit needs code from a unit built after it: **C9 Model Client moved from U4 to U2**, and **`gaps.py` (the pure coverage-gap module of C13) moved from U5 to U4**. The M0-M3 milestones are replaced by one checkpoint per unit (see `unit-of-work-dependency.md` section 3). Could stories stay in their own unit's build order, after its Must and Should stories (revised again 2026-12-04; no cuts are planned). The decisions and reasons are logged in `audit.md`.

---

## 1. Units at a Glance (Q1: A, Q2: A)

| Order | Unit | Components | Stories (Must / Should / Could) | Owner | NFR stages in Construction (Q11: A) |
|---|---|---|---|---|---|
| 1 | **U1 Platform and Access** | C1 Web Shell and Auth, C2 Accounts, C3 Courses and Membership, C15 Jobs and Progress | 10 (7 / 1 / 2) | Amanda Johnson | Yes (auth, sessions) |
| 2 | **U2 Content Ingestion** | C5 Sources, C6 Ingestion Pipeline, C4 Course Site Import, **C9 Model Client** | 11 (7 / 4 / 0) | Namra Shah | Yes (uploads, safe fetching, Gemini client) |
| 3 | **U3 Trust and Retrieval** | C7 Trust and Weighting, C8 Retrieval, C11 Conflicts | 7 (3 / 4 / 0) | Nancy Khosla | No |
| 4 | **U4 Agent Core and Study Guides** | C10 Agent Core, C12 Study Guides, **`gaps.py` from C13** | 6 (3 / 2 / 1; US-7.6 added in U4, D17) | Ram Vaidya | Yes (agent) |
| 5 | **U5 Chat, Coverage and Evaluation** | C14 Cited Chat, C13 Coverage and Course Analysis (except `gaps.py`), C16 Evaluation Harness | 6 (3 / 2 / 1) | Anushka Vijay | Yes (chat uses the agent) |
| | **Total** | 16 components | **40 (23 / 13 / 4)** | | |

**Owners and drivers (Q7: B, revised).** U1's owner is Amanda Johnson. U2's owner is Namra Shah (assigned 2026-12-08). U5's owner is Anushka Vijay (assigned 2026-12-09). Owners for U3-U5 are assigned by the team **before each unit's Functional Design begins**; record them in the table above. The unit owner is the **driver** of the AI-DLC workflow for that unit: they run its stages and give its approvals. Only one unit is in progress at a time.

Every component belongs to exactly one unit, with one documented split: C13's pure module `gaps.py` belongs to U4 and the rest of C13 belongs to U5. Every story has exactly one primary unit (see the story map). Within each unit, **Must stories are built first**, then Should, then Could (Q3: A). No story cuts are planned; if the team falls behind, any cut is decided through the workflow and logged in `audit.md`.

---

## 2. Unit Definitions

### U1: Platform and Access (build order 1; owner: Amanda Johnson)
**Goal:** the application frame everyone builds on, plus accounts, courses and background jobs.

**Components:** C1 Web Shell and Auth, C2 Accounts, C3 Courses and Membership, C15 Jobs and Progress
**Packages:** `app/main.py`, `app/config.py`, `app/db.py`, `app/templating.py`, `app/web/`, `app/accounts/`, `app/courses/`, `app/jobs/`
*Built in U1 (D15):* also `app/factory.py` (`create_app`), shared modules (`clock.py`, `errors.py`, `forms.py`, `logging_setup.py`, `dbtypes.py`), `app/demo/` (`seed-demo`, D11), console scripts `seed-instructors` and `seed-demo` in `pyproject.toml`, and `.github/workflows/ci.yml`.
**Owns tables (Q6: A):** `User`, `Course`, `Membership`, `CourseRequest`, `Lecture`, `Exam`, `Job`, `JobEvent`

**Responsibilities**
- App startup, router registration, database setup, settings from `.env`, `.env.example`
- Session cookie, auth dependencies (`require_user`, `require_instructor_flag`, `require_member`, `require_course_instructor`), error mapping
- Layout templates, navigation, safe Markdown filter (raw HTML off)
- Sign-up, login, logout, bcrypt, instructor seeding command
- Courses, join codes, joining, "My courses", course requests
- Course outline and exams storage, `lectures_for_scope`, `select_exam_lectures`; outline browsing page (US-3.5)
- Job table, `JobRunner`, job-status HTMX partial
- Shared test fixtures (test database, app client, signed-in users of each role) that later units reuse

**Provides to later units:** runnable app skeleton; `get_session` and background session factory; auth dependencies and `CourseContext`; `JobService`/`JobRunner`; `CourseStructureService.get_outline`, `replace_structure` and `lectures_for_scope`; the table models above; base layout; shared test fixtures.

**Build order inside the unit**
1. Must: skeleton and auth dependencies first, then US-1.1, US-1.2, US-1.3, US-2.1, US-2.2, US-2.3, US-3.5 (outline part)
2. Should: US-2.4
3. Could: US-2.5, US-2.6

**US-3.5 is completed progressively.** U1 delivers the outline (number, date, title, topics) and the lecture page frame, tested with seeded outline data. U2 adds tagged-note counts, the notes on each lecture page and "Not tied to a lecture"; U3 adds badges and upvote counts. The story's acceptance criteria are fully met at checkpoint CP3.

**Testing focus:** permission rules (property tests over roles), `select_exam_lectures` (property tests), password hashing, join-code flows. Integration test for checkpoint CP1.

---

### U2: Content Ingestion (build order 2)
**Goal:** get notes, professor material and course websites into the system as searchable passages, and provide the model client every later unit uses.

**Components:** C5 Sources, C6 Ingestion Pipeline, C4 Course Site Import, C9 Model Client (moved from U4)
**Packages:** `app/sources/`, `app/ingestion/` (including `app/ingestion/site/`), `app/llm/`
**Owns tables:** `Source` (the `weight` column is written only by U3's `WeightService`), `SourceLectureTag`, `Passage`

**Responsibilities**
- `ModelClient` protocol, `GeminiClient` (timeouts, retries, rate-limit handling), `FakeModelClient`. *Built in U2 (D12, D16):* no client-side rate limiter, only retries on 429; also `UnavailableModelClient` and `quote_content`; `remove_source_rows` became the shared delete path that U3 and U4 extend.
- Upload (type allowlist, 5 MB cap), professor material, delete, replace, anonymity, lecture tags
- `present_source`: the single anonymity presenter used by every other unit
- Parse, chunk, embed (through `ModelClient`), lecture suggestion
- Safe fetcher, same-site crawl, HTML and PDF text extraction, outline and exam extraction, refresh, "no schedule" state
- Website sources
- Tagged-note counts and note lists on U1's outline and lecture pages (US-3.5)
- **Automatic website import on course creation (US-2.1)** (team decision at Code Generation review, 2026-12-04): when a course is created with a website URL, through `CourseService.create_course` or `CourseRequestService.create_from_request`, U2 starts a `site_import` job (US-3.1) right after the course is saved, using U1's `JobService.create` and `JobRunner.start`. A course without a URL starts no import. U2's Functional Design defines how this is wired in (for example a hook the course-creation routes call) and the course page's progress display. US-2.1 is fully done at CP2.

**Provides to later units:** `ModelClient`, `GeminiClient` and `FakeModelClient`; `Source`/`SourceLectureTag`/`Passage` models; `present_source` and `PublicSource`; `SourceService.list_sources`/`get_source`; `IngestionService.process_source`.

**Weights before U3 exists.** U2 leaves `Source.weight` at its default (not yet weighted). Nothing reads weights until U3 builds retrieval. During U3 Code Generation, U3 adds `WeightService` recompute calls to the upload, delete and replace flows and backfills existing sources; that edit to U2 code is listed in U3's code generation plan and reviewed by the U2 owner.

**Build order inside the unit**
1. `ModelClient` protocol and `FakeModelClient`, then `GeminiClient`
2. Must: US-4.1, US-4.2, US-4.3, US-4.4, US-4.7, US-3.1, US-3.4
3. Should: US-4.5, US-4.6, US-3.2, US-3.3

**Model check (before NFR Requirements; requirements D10):** after U2's Functional Design, the U2 driver runs one function-calling round trip and one structured-output call with `gemini-3.5-flash-lite` and the driver's own key, by hand. Results go in `audit.md` and feed NFR Requirements (timeouts, retries). If either call fails, the model choice is decided through the workflow before NFR Requirements.

**Testing focus:** `chunk_text` (property tests: coverage of the text, size bounds), `validate_public_url` and `same_site_links` (property tests), anonymity presenter, upload limits; `GeminiClient` retry and timeout behavior against a fake transport; site extraction with `FakeModelClient`. Integration test for checkpoint CP2.

---

### U3: Trust and Retrieval (build order 3; owner: Nancy Khosla)
**Goal:** decide how much to trust each source, find the best passages, and decide conflicts.

**Components:** C7 Trust and Weighting, C8 Retrieval, C11 Conflicts
**Packages:** `app/trust/`, `app/retrieval/`, `app/conflicts/`
**Owns tables:** `Upvote`, `SlidesFlag`, `Endorsement`, `AgreementRecord`, `Conflict`, `ConflictVersion`, `ConflictSupport` (added in U3 Functional Design, requirements D14), `ConflictResolution`; writes `Source.weight`

**Responsibilities**
- Upvotes, slides flags, endorsements; "How sources are ranked" page
- `weighting.py` (smoothing, weight formula, precedence); `WeightService` recompute-on-change, including hooking recompute into U2's upload, delete and replace flows and backfilling existing sources
- Badges and upvote counts on U1's lecture pages and U2's note lists (US-3.5, US-4.4)
- `RetrievalService.search` (cosine similarity plus weight)
- `ConflictService.compare` (LLM grouping through U2's `ModelClient`, then `decisions.py`), storing conflicts, agreement records, instructor resolution

**Provides to later units:** `RetrievalService.search` and `RetrievedPassage`; `WeightService.get_weights`; `ConflictService.compare` and `resolved_for_lectures`; `TrustService.course_has_endorsements`.

**Build order inside the unit**
1. Must: retrieval first, then US-5.1, US-5.3, US-8.1
2. Should: US-5.2, US-6.1, US-6.2, US-8.2

**Testing focus:** the most property-based testing of any unit: weight bounds and monotonicity, smoothing, precedence ordering, `decide_majority` (ties, counts), `cosine_similarities` and `combine_scores`. Integration test for checkpoint CP3.

**NFR stages:** skipped (Q11: A). Its one LLM call (conflict grouping) goes through the `ModelClient` built in U2, whose NFR decisions cover it.

---

### U4: Agent Core and Study Guides (build order 4)
**Goal:** the shared agent loop and study guides.

**Components:** C10 Agent Core, C12 Study Guides, `gaps.py` from C13 (moved from U5)
**Packages:** `app/agent/`, `app/guides/`, `app/coverage/gaps.py` (the only U4 file in `app/coverage/`; the rest of that package is U5's). *Built in U4 (D17):* U4 also built `app/coverage/report.py` (`CoverageReport`).
**Owns tables:** `Guide`, `GuideVersion`, `GuideCitation`

**Responsibilities**
- Agent loop with caps, tool registry, all seven tools (as adapters over U1 and U3 services and pure functions), agent profiles (including `chat` and `analyze_course`, used by U5), citation validator, prompt safety
- `gaps.py` (`find_coverage_gaps`), used by the agent's `find_coverage_gaps` tool (study guides reach it only through that tool, US-7.3) and later by U5's coverage view
- Guide scopes, generation job, versions, compare versions, "no endorsements" note; delete a guide or version (US-7.6, added in U4)
- Conflict display in guides (US-8.1) and "(removed note)" citations (US-4.5)

**Provides to later units:** `AgentRunner.run`, `AgentProfile`, `ToolContext` and the agent profiles; `CitationValidator.validate`; `gaps.py`.

**Build order inside the unit**
1. `gaps.py`, then the agent loop and tools
2. Must: US-7.1, US-7.2, US-7.3
3. Should: US-7.4, US-7.5
4. Could: US-7.6 (added in U4, D17)

**Testing focus:** agent loop with scripted fake turns (caps, invalid tool arguments, model errors), tool argument/result serialization (property tests), citation validator (property tests: only retrieved IDs survive), `find_coverage_gaps` (property tests). Integration test for checkpoint CP4. **Manual spot check at CP4:** one guide generated with the live model, checked by hand for correct citations, shown conflicts and reported gaps; findings logged in `audit.md`.

---

### U5: Chat, Coverage and Evaluation (build order 5)
**Goal:** the student chat, the instructor coverage view and analysis, and proof that the whole system works.

**Components:** C14 Cited Chat, C13 Coverage and Course Analysis (except `gaps.py`), C16 Evaluation Harness
**Packages:** `app/chat/`, `app/coverage/` (except `gaps.py`), `scripts/evaluate.py`. *Built in U5 (D13, D18):* also `app/evaluation/`, `scripts/generate_planted_set.py` and `tests/fixtures/planted_set/`.
**Owns tables:** `ChatThread`, `ChatMessage`

**Responsibilities**
- Chat threads, `ask` using the `chat` profile, "not covered" answers, privacy
- Coverage view (using U4's `gaps.py`), endorsement candidates, "Analyze course" job, the coverage-view entry point for conflict resolution (US-8.2)
- **Full key-journey integration test** (sign up to cited chat answer) and the live evaluation harness with the planted test set (Q9, revised: each earlier unit adds the integration test for its own checkpoint)

**Provides:** nothing to later units; U5 completes the key journey.

**Build order inside the unit**
1. Must: US-10.1, US-10.2, US-9.1
2. Should: US-10.3, US-9.2
3. Could: US-9.3
4. Key-journey integration test; evaluation harness once guides and analysis work

**Testing focus:** chat privacy, coverage view, integration tests, evaluation report. Integration test for checkpoint CP5.

---

## 3. Code Organization Strategy (greenfield; Q10: A)

**Deployment model:** one repository, one FastAPI application, one process, started with `uv run fastapi dev app/main.py`. One `pyproject.toml` and one `uv.lock` at the root.

```
Info-5940-MidSem-Milestone/
  pyproject.toml, uv.lock, .env.example        # U1 creates; later units add dependencies
  app/
    main.py, config.py, db.py, templating.py    # U1
    web/                                        # U1  (C1)
    accounts/                                   # U1  (C2)
    courses/                                    # U1  (C3)
    jobs/                                       # U1  (C15)
    sources/                                    # U2  (C5)
    ingestion/                                  # U2  (C6)
      site/                                     # U2  (C4)
    llm/                                        # U2  (C9)
    trust/                                      # U3  (C7)
    retrieval/                                  # U3  (C8)
    conflicts/                                  # U3  (C11)
    agent/                                      # U4  (C10)
      tools/                                    # U4  (adapters over other units' services)
    guides/                                     # U4  (C12)
    coverage/
      gaps.py                                   # U4  (pure module of C13)
      (everything else)                         # U5  (C13)
    chat/                                       # U5  (C14)
    templates/<package>/                        # each unit owns the folder for its package
  scripts/
    evaluate.py                                 # U5  (C16)
    seed_instructors.py                         # U1  (or a CLI entry point; built as the console script `seed-instructors`, D15)
    generate_planted_set.py                     # U5  (C16, D13)
  tests/
    <package>/                                  # each unit: unit and property-based tests
    coverage/test_gaps.py                       # U4  (property tests for gaps.py; built as tests/unit/test_coverage_gaps.py)
    integration/                                # each unit: its checkpoint test; U5: full key journey
    fixtures/planted_set/                       # U5: evaluation test set
  aidlc-docs/                                   # documentation only; never application code
```

*Built (D15):* tests are organized by kind rather than by package: `tests/unit/`, `tests/services/`, `tests/routes/`, `tests/web/`, `tests/ingestion/`, `tests/llm/` and `tests/integration/`, with shared helpers at the top of `tests/`. CI runs from `.github/workflows/ci.yml` (D11).

**Package rules**
- Inside each feature package: `routes.py`, `service.py` (or several services), `models.py` (SQLModel tables), pure modules such as `weighting.py`, and `schemas.py` (Pydantic forms and views).
- Tests mirror packages, and each file follows the code it tests: U4 owns `tests/coverage/test_gaps.py`; U5 owns the rest of `tests/coverage/`.
- `models.py` and pure modules are **leaves**: they import nothing from other units' services, so any unit may import them.
- A unit calls another unit's code only through that unit's **service** methods, pure functions or presenter, as listed in `component-methods.md`. No reaching into another unit's tables to write.
- **Units are built in order, and a unit only calls units built before it.** When a later unit adds to an earlier unit's feature (for example U3 adding weight recompute calls to U2's upload flow, or badges to U1's lecture page), the change is listed in the later unit's code generation plan and reviewed by the earlier unit's owner.
- `app/agent/tools/` (U4) is the only place where agent tools adapt other units' services.
- Only `app/llm/` imports `google-genai`.
- The regular test suite never calls live Gemini; `scripts/evaluate.py` is the only live caller and is run by hand.

---

## 4. Readiness for Construction

Units go through these stages **one unit at a time, in build order**. A unit's checkpoint (see `unit-of-work-dependency.md` section 3) must pass before the next unit's Functional Design starts.

| Order | Unit | Functional Design | NFR Requirements | NFR Design | Infrastructure Design | Code Generation |
|---|---|---|---|---|---|---|
| 1 | U1 | Execute | Execute | Execute | Skip | Execute |
| 2 | U2 | Execute | Execute | Execute | Skip | Execute |
| 3 | U3 | Execute | Skip | Skip | Skip | Execute |
| 4 | U4 | Execute | Execute | Execute | Skip | Execute |
| 5 | U5 | Execute | Execute | Execute | Skip | Execute |

Functional Design runs for every unit because the Property-Based Testing extension (PBT-01) requires a "Testable Properties" section per unit. Construction started on 2026-12-04 with U1 Functional Design.
