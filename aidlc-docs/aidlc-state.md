# AI-DLC State Tracking

## Project Information
- **Project Name**: Margins
- **Project Type**: Greenfield
- **Start Date**: 2026-11-19T17:32:00Z
- **Current Phase**: CONSTRUCTION
- **Current Stage**: Code Generation - U3 Trust and Retrieval (driver: Nancy Khosla), Part 2 generated; Code Generation approved 2026-12-09; pull request and CP3 next. In parallel: CP2 review and merge - U2 (pull request from `unit/u2-content-ingestion`, U1 owner reviews the U1 file edits; driver Namra Shah).

## Input Documents
- `README.md` - problem, planned LLM integration, scope, team
- `Vision.md` - users, MVP features, out-of-scope list, open questions
- `TechnicalEnvironment.md` - stack, provider, test tooling, security essentials

## Workspace State
- **Existing Code**: Yes (U1 merged into `main` through PR #10)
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
| 2 | U2 Content Ingestion (includes C9 Model Client) | Namra Shah | **Code complete, awaiting CP2 review and merge**: Functional Design, NFR Requirements, NFR Design and Code Generation approved 2026-12-08; D10 model check passed; 681 tests, coverage 96.38%, CI passing; manual live run on CS 2110 and CS 3780. manual browser check by the driver passed 2026-12-08 (checklist A-G). Branch `unit/u2-content-ingestion`; U1 edits need U1-owner review |
| 3 | U3 Trust and Retrieval | Nancy Khosla | **In progress**: Functional Design approved 2026-12-09; NFR stages skipped; Code Generation Part 1 approved 2026-12-09; Part 2 code and tests generated; driver's test run 2026-12-09: 811 passed, coverage 96.27%; manual browser check passed; Code Generation approved 2026-12-09 by Nancy Khosla. Next: pull request (U2 owner reviews U2 edits, U1 owner the U1 edits), merge, CP3. Branch `unit/u3-trust-and-retrieval` from `main` |
| 4 | U4 Agent Core and Study Guides (includes `gaps.py`) | TBD | Not started |
| 5 | U5 Chat, Coverage and Evaluation | TBD | Not started |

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
- [ ] Functional Design - EXECUTE (every unit) - U1 approved 2026-12-04 (`construction/u1-platform-and-access/functional-design/`); U2 approved 2026-12-08 (`construction/u2-content-ingestion/functional-design/`); U3 approved 2026-12-09 (`construction/u3-trust-and-retrieval/functional-design/`); U4-U5 not started
- [ ] NFR Requirements - EXECUTE (units with LLM, fetching, auth or upload work) - U1 approved 2026-12-04 (`construction/u1-platform-and-access/nfr-requirements/`); U2 approved 2026-12-08 (`construction/u2-content-ingestion/nfr-requirements/`); U3 skipped per plan; U4-U5 not started
- [ ] NFR Design - EXECUTE (same units) - U1 approved 2026-12-04 (`construction/u1-platform-and-access/nfr-design/`); U2 approved 2026-12-08 (`construction/u2-content-ingestion/nfr-design/`); U3 skipped per plan; U4-U5 not started
- [ ] Infrastructure Design - SKIP
- [ ] Code Generation - EXECUTE - IN PROGRESS: U1 approved 2026-12-04 (Part 1 plan and Part 2 code; review rounds 1-3; PR #10 merged into `main`; plan: `construction/plans/u1-platform-and-access-code-generation-plan.md`; summary: `construction/u1-platform-and-access/code/code-summary.md`); U2 approved 2026-12-08 (plan: `construction/plans/u2-content-ingestion-code-generation-plan.md`; summary: `construction/u2-content-ingestion/code/code-summary.md`; branch `unit/u2-content-ingestion`, not yet merged); U3-U5 not started
- [ ] Build and Test - EXECUTE

### 🟡 OPERATIONS PHASE
- [ ] Operations - PLACEHOLDER

## Current Status
- **Lifecycle Phase**: CONSTRUCTION
- **Current Stage**: U3 Code Generation Code Generation approved 2026-12-09 (811 passed, coverage 96.27%; browser check passed); next: pull request from `unit/u3-trust-and-retrieval` and CP3 (plan `construction/plans/u3-trust-and-retrieval-code-generation-plan.md` approved 2026-12-09); U3 Functional Design approved 2026-12-09 (driver Nancy Khosla). In parallel, U2 is in CP2 review and merge (pull request from `unit/u2-content-ingestion`; the U1 owner reviews the U1 file edits, code-summary.md section 2; driver Namra Shah). U2's changes are already carried back to requirements.md (D12), stories.md and TechnicalEnvironment.md.
- **Next Stage**: finish Code Generation Part 2 - U3 (driver runs tests in the Codespace); then pull request (U2 owner reviews the U2 file edits) and CP3. Build and Test runs after all units.
- **Status**: U1 Functional Design, NFR Requirements, NFR Design and Code Generation approved 2026-12-04. U1 code (18 plan steps, three review rounds: start command, members page and US-2.1 scope, CI action pinning) merged into `main` through PR #10 (merge commit 4aa6f13); 284 tests pass, coverage 96.08%, CI passing on GitHub. CP1 reached.
- **Milestone note**: The team stops after INCEPTION for the mid-semester milestone; CONSTRUCTION is deferred until after the midpoint.
