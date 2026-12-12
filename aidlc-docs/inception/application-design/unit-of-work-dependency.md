# Margins: Unit of Work Dependencies

**Stage**: INCEPTION - Units Generation (revised 2026-12-04 for sequential construction)

How the five units depend on each other, what each hands to the units built after it, and how the team checks integration as each unit lands.

> **Revision 2026-12-04.** The final project instructions require one AI-DLC workflow with one driver at a time. Units are now built **one at a time in the order U1 → U2 → U3 → U4 → U5**, replacing the original plan of contracts first, then parallel work (Q4: A), a cross-unit walking skeleton (Q5: A) and parallel feature branches (Q8: A). The M0-M3 milestones are replaced by one checkpoint per unit. C9 Model Client moved from U4 to U2 and `gaps.py` moved from U5 to U4, so no unit needs code from a unit built after it. Each unit builds all of its stories, Must, then Should, then Could; no cuts are planned. The decisions and reasons are logged in `audit.md`.

---

## 1. Dependency Matrix

Units are listed in build order. Read across: the row unit **depends on** the column unit.
- **F** = needs the column unit's **finished implementation**. Because units are built in order, every F points to a unit that is already built.
- **L** = a **later** unit extends this unit's feature after it lands (for example by adding badges to a page). The row unit works without it; the affected story is fully accepted at the later unit's checkpoint (see the story map).

| Depends on → | U1 Platform | U2 Ingestion | U3 Trust/Retrieval | U4 Agent/Guides | U5 Chat/Coverage |
|---|---|---|---|---|---|
| **U1 Platform and Access** | | L (tagged notes on outline, US-3.5) | L (badges, upvote counts, US-3.5) | | |
| **U2 Content Ingestion** | F (auth, courses, outline, jobs) | | L (weights on upload, delete, replace; badges on note lists) | L ("(removed note)" citations, US-4.5) | |
| **U3 Trust and Retrieval** | F (auth, course context) | F (`Source`, `Passage`, presenter, `ModelClient` for conflict grouping) | | L (`compare_passages` runs, US-6.2; conflict display in guides, US-8.1) | L (coverage-view entry point, US-8.2) |
| **U4 Agent Core and Guides** | F (auth, outline, scopes, jobs) | F (presenter, `ModelClient`) | F (retrieval, weights, conflicts) | | |
| **U5 Chat, Coverage and Eval** | F (auth, outline, jobs) | F (presenter, sources) | F (conflicts, weights, endorsements) | F (`AgentRunner`, profiles, `gaps.py`) | |

### Why no unit waits on a later one
In the original assignment, three dependencies pointed forward in build order: U2 and U3 needed U4's `ModelClient`, and U4 needed U5's `gaps.py`. Moving C9 Model Client to U2 and `gaps.py` to U4 removes all three. Every remaining forward entry is an **L**: the later unit adds its part to an earlier unit's feature, and the earlier unit is complete and testable without it. No stubs of later units are needed; tests use `FakeModelClient` from U2 onward.

At the code level, U3 and U4 still use each other (U4's tools call U3's services; U4's agent runs `compare_passages`, which records agreements through U3's `TrustService`). This is not a blocking cycle: U3's services are finished first, and U4's tools are adapters registered at app startup.

---

## 2. What Each Unit Hands to Later Units

| Unit | Provides | Used by |
|---|---|---|
| U1 | Runnable app skeleton; `get_session` and background session factory; auth dependencies and `CourseContext`; `JobService`/`JobRunner`; `CourseStructureService.get_outline`, `replace_structure`, `lectures_for_scope`; U1 table models; base layout; shared test fixtures | U2-U5 |
| U2 | `ModelClient` protocol, `GeminiClient`, `FakeModelClient`; `Source`, `SourceLectureTag`, `Passage` models; `present_source` and `PublicSource`; `SourceService.list_sources`/`get_source`; `IngestionService.process_source` | U3-U5 |
| U3 | `RetrievalService.search` and `RetrievedPassage`; `WeightService.get_weights`; `ConflictService.compare`/`resolved_for_lectures`; `TrustService.course_has_endorsements` | U4, U5 |
| U4 | `AgentRunner.run`, `AgentProfile` (including `chat` and `analyze_course`), `ToolContext`; `CitationValidator.validate`; `gaps.py` | U5 |
| U5 | Nothing (last unit); completes the key journey | |

Signatures come from `component-methods.md`. Each unit's Functional Design may refine the signatures it provides. Once a unit is built, changing something it provides needs review by that unit's owner and by the owners of later units already built on it.

---

## 3. Unit Checkpoints

The original milestones M0 (contracts), M1 (cross-unit walking skeleton), M2 (all Must stories) and M3 (Should and Could) assumed parallel teams and are retired. Each unit now ends with a **checkpoint**: a working, tested part of the key journey, proven by an integration test that the unit adds to `tests/integration/`.

```mermaid
flowchart LR
    CP1["CP1 Platform<br/>U1"]
    CP2["CP2 Content<br/>U2"]
    CP3["CP3 Trust and Retrieval<br/>U3"]
    CP4["CP4 Guides<br/>U4"]
    CP5["CP5 Key journey<br/>U5"]
    BT["Build and Test"]
    CP1 --> CP2
    CP2 --> CP3
    CP3 --> CP4
    CP4 --> CP5
    CP5 --> BT
```

### Text Alternative

```
CP1 Platform (U1) -> CP2 Content (U2) -> CP3 Trust and Retrieval (U3)
  -> CP4 Guides (U4) -> CP5 Key journey (U5) -> Build and Test
```

| Checkpoint | Done when (proven by that unit's integration test, with `FakeModelClient` where an LLM is involved) |
|---|---|
| **CP1 Platform (U1)** | A seeded instructor logs in and creates a course; a student signs up, logs in, joins with the student code and sees the course outline (seeded outline data); a TA joins with the instructor code; non-members are refused; a background job runs and its status can be polled; a student requests a course and an instructor creates it from the request or dismisses it |
| **CP2 Content (U2)** | A student uploads a `.md`, `.txt` or `.pdf` note, tags it to a lecture and chooses how their name appears; the note is chunked and embedded; a course website is imported into an outline and website sources; tagged-note counts appear on the outline; live Gemini embedding and extraction checked by hand |
| **CP3 Trust and Retrieval (U3)** | Upvotes, endorsements and slides flags change weights; retrieval returns passages ranked by similarity and weight; conflicts are decided; badges and upvote counts appear on lecture pages and note lists (US-3.5 and US-4.4 fully accepted) |
| **CP4 Guides (U4)** | A study guide for an exam or lecture range is generated as a job with progress, cites only retrieved passages, shows conflicts and reports coverage gaps; plus a manual spot check of one guide generated with the live model (citations, conflicts, gaps), logged in `audit.md` |
| **CP5 Key journey (U5)** | The full key journey works: sign up, join, upload, embed, ask a question and get a cited answer, or a plain "not covered" answer; coverage view, endorsement candidates and course analysis work; evaluation harness runs on the planted set |
| **Build and Test** | pytest green with 80 percent or more coverage on business logic, ruff clean, PBT rules compliant, no live Gemini in the regular suite |

All 40 stories (US-7.6 added in U4, D17), including the Could stories, are met by CP5. Every story's checkpoint is in the story map.

---

## 4. Integration Practice (revised Q8 and Q9)

- **One driver, one unit at a time.** The unit owner drives that unit's AI-DLC stages and approvals. The next unit's Functional Design starts only after the current unit's checkpoint passes and its branch is merged.
- **One branch per unit**, named after the unit (for example `u1-platform-and-access`), with a commit at each approved stage.
- At the end of each unit, merge to `main` through a PR reviewed by at least one other teammate. `main` must always start the app and pass the test suite.
- Changes a later unit makes to an earlier unit's code (the **L** entries above) are listed in the later unit's code generation plan and reviewed by the earlier unit's owner.
- **Integration tests are added as each unit lands:** each unit adds the integration test for its checkpoint, using U1's shared fixtures. U5 adds the full key-journey test and owns the evaluation harness. Each unit owns its unit and property-based tests.

---

## 5. Shared Resources and Coordination Points

| Shared resource | Rule |
|---|---|
| `pyproject.toml` / `uv.lock` | U1 creates them; each later unit adds the dependencies it needs on its own branch |
| SQLite schema | Each unit creates only its own tables (Q6: A); cross-unit foreign keys point at U1 and U2 tables |
| `Source.weight` column | Owned by U2's table, **written only by U3's `WeightService`**; left at its default until U3 is built |
| Base layout template | U1 owns it; units add their own templates under `app/templates/<package>/` |
| `app/coverage/` | `gaps.py` is U4's; everything else is U5's |
| Gemini API key | Each team member's own free-tier key in their local `.env`; never shared or committed |
| Agent tools | Live in U4's `app/agent/tools/`; the owner of the unit whose service a tool wraps reviews that tool |
