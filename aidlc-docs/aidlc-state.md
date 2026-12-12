# AI-DLC State Tracking

## Project Information
- **Project Name**: Margins
- **Project Type**: Greenfield
- **Start Date**: 2026-11-19T17:32:00Z
- **Current Phase**: CONSTRUCTION
- **Current Stage**: Build and Test complete (approved 2026-12-11); Operations is a placeholder in AI-DLC v1.0.1, so the AI-DLC workflow is complete

## Input Documents
- `README.md` - problem, planned LLM integration, scope, team
- `Vision.md` - users, MVP features, out-of-scope list, open questions
- `TechnicalEnvironment.md` - stack, provider, test tooling, security essentials

## Workspace State
- **Existing Code**: Yes (U1-U5 merged into `main` through PRs #10-#14; UI polish change request merged through PR #17)
- **Programming Languages**: Python 3.12
- **Build System**: uv + pyproject.toml (hatchling)
- **Project Structure**: `app/` (FastAPI application), `tests/`, `.github/workflows/ci.yml`
- **Reverse Engineering Needed**: No
- **Workspace Root**: /home/amandajohnsonco2023/Info-5940-MidSem-Milestone

## Code Location Rules
- **Application Code**: Workspace root (NEVER in aidlc-docs/)
- **Documentation**: aidlc-docs/ only
- **Structure patterns**: See code-generation.md Critical Rules

## Extension Configuration
| Extension | Enabled | Decided At |
|---|---|---|
| Security Baseline | No | Requirements Analysis |
| Resiliency Baseline | No | Requirements Analysis |
| Property-Based Testing | Yes (full enforcement, PBT-01 to PBT-10) | Requirements Analysis |

## Execution Plan Summary
- **Total Stages**: 13 (7 Inception, 6 Construction) plus the Operations placeholder
- **Stages to Execute**: Application Design; Units Generation; per unit, one unit at a time (U1 → U5): Functional Design, NFR Requirements and NFR Design (units with LLM, fetching, auth or upload work), Code Generation (Must, then Should, then Could stories); then Build and Test
- **Stages to Skip**: Reverse Engineering (greenfield); Infrastructure Design (local only, SQLite, no cloud)

## Unit Sequence (revised 2026-12-04)
Units are built one at a time by one driver (final project instructions: one AI-DLC workflow, one driver at a time).

| Order | Unit | Owner (driver) | Status |
|---|---|---|---|
| 1 | U1 Platform and Access | Amanda Johnson | **Complete** (CP1): Functional Design, NFR Requirements, NFR Design and Code Generation approved; PR #10 reviewed and merged into `main` 2026-12-04 (284 tests, 96.08% coverage, CI passing) |
| 2 | U2 Content Ingestion (includes C9 Model Client) | Namra Shah | **Complete**: merged into `main` via pull request #11 (2026-12-08). Functional Design, NFR Requirements, NFR Design and Code Generation approved 2026-12-08; D10 model check passed; 681 tests, coverage 96.38%, CI passing; manual live run on CS 2110 and CS 3780. manual browser check by the driver passed 2026-12-08 (checklist A-G). |
| 3 | U3 Trust and Retrieval | Nancy Khosla | **Complete**: merged into `main` via pull request #12 (2026-12-10). Carried back to Inception 2026-12-11 (requirements D14; plan `construction/plans/u3-trust-and-retrieval-carry-back-plan.md`). Functional Design approved 2026-12-09; NFR stages skipped; Code Generation Part 1 approved 2026-12-09; Part 2 code and tests generated; driver's test run 2026-12-09: 811 passed, coverage 96.27%; manual browser check passed; Code Generation approved 2026-12-09 by Nancy Khosla |
| 4 | U4 Agent Core and Study Guides (includes `gaps.py`) | Ram Vaidya | **Complete**: merged into `main` via pull request #13 (2026-12-10). Functional Design, NFR Requirements and NFR Design approved 2026-12-09; Code Generation Part 2 generated 2026-12-09 (plan Steps 1-17 and 20); Code Generation approved 2026-12-09 by Ram Vaidya. Test run and live CP4 spot check 2026-12-09 on the driver's Mac (driver's key, dummy notes); four findings on disagreement placement and formulas fixed; ruff passes, 1045 passed, coverage 96.47% |
| 5 | U5 Chat, Coverage and Evaluation | Anushka Vijay | **Complete**: merged into `main` via pull request #14 (2026-12-10). Functional Design approved 2026-12-09 (Q20 changed to model-generated notes; clarifications CQ1-CQ3); NFR Requirements approved 2026-12-09; NFR Design approved 2026-12-10. Code Generation plan approved 2026-12-10; Part 2 Steps 1-24 complete 2026-12-10 (driver's run 1213 passed, coverage 96.23%; browser and CP5 live check passed; planted set generated and committed; evaluation 3, 4 and 3 of 5 planted conflicts over three runs, gaps exact; carry-back D13). **Code Generation approved 2026-12-10 by Anushka Vijay.** |

Milestones M0-M3 are replaced by checkpoints CP1-CP5, one per unit (see `inception/application-design/unit-of-work-dependency.md` section 3).

## Stage Progress
### 🔵 INCEPTION PHASE
- [x] Workspace Detection
- [-] Reverse Engineering (SKIPPED - greenfield)
- [x] Requirements Analysis (approved)
- [x] User Stories (approved)
- [x] Workflow Planning (approved)
- [x] Application Design (approved)
- [x] Units Generation (approved)

### 🟢 CONSTRUCTION PHASE
- [x] Functional Design - EXECUTE (every unit) - COMPLETE: U1 approved 2026-12-04 (`construction/u1-platform-and-access/functional-design/`); U2 approved 2026-12-08 (`construction/u2-content-ingestion/functional-design/`); U3 approved 2026-12-09 (`construction/u3-trust-and-retrieval/functional-design/`); U4 approved 2026-12-09 (`construction/u4-agent-core-and-study-guides/functional-design/`; driver Ram Vaidya); U5 approved 2026-12-09 (`construction/u5-chat-coverage-and-evaluation/functional-design/`; driver Anushka Vijay)
- [x] NFR Requirements - EXECUTE (units with LLM, fetching, auth or upload work) - COMPLETE: U1 approved 2026-12-04 (`construction/u1-platform-and-access/nfr-requirements/`); U2 approved 2026-12-08 (`construction/u2-content-ingestion/nfr-requirements/`); U3 skipped per plan; U4 approved 2026-12-09 (`construction/u4-agent-core-and-study-guides/nfr-requirements/`); U5 approved 2026-12-09 (`construction/u5-chat-coverage-and-evaluation/nfr-requirements/`)
- [x] NFR Design - EXECUTE (same units) - COMPLETE: U1 approved 2026-12-04 (`construction/u1-platform-and-access/nfr-design/`); U2 approved 2026-12-08 (`construction/u2-content-ingestion/nfr-design/`); U3 skipped per plan; U4 approved 2026-12-09 (`construction/u4-agent-core-and-study-guides/nfr-design/`); U5 approved 2026-12-10 (`construction/u5-chat-coverage-and-evaluation/nfr-design/`)
- [ ] Infrastructure Design - SKIP
- [x] Code Generation - EXECUTE - COMPLETE (all five units merged into `main`, pull requests #10-#14): U1 approved 2026-12-04 (Part 1 plan and Part 2 code; review rounds 1-3; PR #10 merged into `main`; plan: `construction/plans/u1-platform-and-access-code-generation-plan.md`; summary: `construction/u1-platform-and-access/code/code-summary.md`); U2 approved 2026-12-08 (plan: `construction/plans/u2-content-ingestion-code-generation-plan.md`; summary: `construction/u2-content-ingestion/code/code-summary.md`; branch `unit/u2-content-ingestion`, merged into `main` through PR #11); U3 approved 2026-12-09 (plan: `construction/plans/u3-trust-and-retrieval-code-generation-plan.md`; summary: `construction/u3-trust-and-retrieval/code/code-summary.md`; merged into `main` through PR #12); U4 approved 2026-12-09 (Part 1 plan and Part 2 code; 1045 tests pass, coverage 96.47%; live CP4 check done and its findings fixed; summary: `construction/u4-agent-core-and-study-guides/code/code-summary.md`); U5 approved 2026-12-10 (Part 1 plan and Part 2 code; driver Anushka Vijay; plan: `construction/plans/u5-chat-coverage-and-evaluation-code-generation-plan.md`; summary: `construction/u5-chat-coverage-and-evaluation/code/code-summary.md`)
- [x] Build and Test - EXECUTE - COMPLETE: approved 2026-12-11 by Anushka Vijay (`construction/build-and-test/`); `main` at `dad357f`: 1215 passed, coverage 96.41% (cloud check) and 96.20% (driver's Mac, Python 3.14.4)

### 🟡 OPERATIONS PHASE
- [ ] Operations - PLACEHOLDER

## Change Requests After the Units

- UI polish (driver Nancy Khosla, 2026-12-11): light-only "margin notes" palette in `app.css`, current course tab in `base.html`; plan `construction/plans/ui-polish-plan.md`; approved by the driver 2026-12-11 ("looks good"); merged into `main` through PR #17 (2026-12-12).
- Final carry-back of U1-U5 design files to requirements and user stories (2026-12-12): plan `construction/plans/final-carry-back-plan.md`, questions `construction/plans/final-carry-back-questions.md`; branch `docs/final-carry-back`; Q1-Q6 answered A and plan approved 2026-12-12; review approved; all 9 steps done 2026-12-12: decision rows D15 (U1), D16 (U2), D17 (U4), D18 (U5), D19 (corrections) in `requirements.md`, story notes, application design, TechnicalEnvironment.md and Vision.md updated; 8 open items recorded in the plan (no code change); merged into `main` through PR #19.
- Earlier-unit design updates (2026-12-12): stale U1-U4 Construction design statements changed by later units (plan `construction/plans/earlier-unit-design-updates-plan.md`, questions `construction/plans/earlier-unit-design-updates-questions.md`); branch `docs/earlier-unit-design-updates`; Q1-Q3 answered A and plan approved 2026-12-12; diff approved; 22 stale statements updated in 18 U1, U2 and U4 design files (U3 unchanged), each with an inline marker naming the later unit; merged into `main` through PR #20.
- Final README (project Step 5, 2026-12-12): README.md rewritten to describe what Margins built (How Margins Uses LLMs, Final Scope, How We Worked Together) and fix stale run steps; Q1-Q5 answered (A, A, B, A, A) and plan approved; diff approved; README.md only (no code or design files); branch `docs/final-readme`; merged into `main` through PR #21 (2026-12-12).

## Current Status
- **Lifecycle Phase**: CONSTRUCTION
- **Current Stage**: Build and Test complete (approved 2026-12-11); Operations is a placeholder in AI-DLC v1.0.1, so the AI-DLC workflow is complete
- **Next Stage**: none in AI-DLC (Operations placeholder; Margins runs locally only); remaining course work: final presentation, demo and peer evaluation
- **Status**: All five units complete and merged into `main` (U1 PR #10, U2 PR #11, U3 PR #12, U4 PR #13, U5 PR #14); checkpoints CP1-CP5 reached. Build and Test approved 2026-12-11 (PR #15); U3 carry-back merged (PR #16); UI polish change request merged (PR #17); state cleanup (PR #18), final carry-back (PR #19), earlier-unit design updates (PR #20) and final README (PR #21) merged.
