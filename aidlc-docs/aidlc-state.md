# AI-DLC State Tracking

## Project Information
- **Project Name**: Margins
- **Project Type**: Greenfield
- **Start Date**: 2026-11-19T17:32:00Z
- **Current Phase**: CONSTRUCTION
- **Current Stage**: Functional Design - U2 Content Ingestion (in progress; U1 complete, PR #10 merged into `main` 2026-12-04)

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
| 2 | U2 Content Ingestion (includes C9 Model Client) | Namra Shah | **In progress**: Functional Design, NFR Requirements and NFR Design approved 2026-12-08; D10 model check passed; Code Generation Part 1 approved and Part 2 generated 2026-12-08 (680 tests, coverage 96.38%, manual live run on CS 2110 and CS 3780); awaiting approval |
| 3 | U3 Trust and Retrieval | TBD | Not started |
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
- [ ] Functional Design - EXECUTE (every unit) - U1 approved 2026-12-04 (`construction/u1-platform-and-access/functional-design/`); U2 approved 2026-12-08 (`construction/u2-content-ingestion/functional-design/`); U3-U5 not started
- [ ] NFR Requirements - EXECUTE (units with LLM, fetching, auth or upload work) - U1 approved 2026-12-04 (`construction/u1-platform-and-access/nfr-requirements/`); U2 approved 2026-12-08 (`construction/u2-content-ingestion/nfr-requirements/`); U3 skipped per plan; U4-U5 not started
- [ ] NFR Design - EXECUTE (same units) - U1 approved 2026-12-04 (`construction/u1-platform-and-access/nfr-design/`); U2 approved 2026-12-08 (`construction/u2-content-ingestion/nfr-design/`); U3 skipped per plan; U4-U5 not started
- [ ] Infrastructure Design - SKIP
- [ ] Code Generation - EXECUTE - IN PROGRESS: U1 approved 2026-12-04 (Part 1 plan and Part 2 code; review rounds 1-3; PR #10 merged into `main`; plan: `construction/plans/u1-platform-and-access-code-generation-plan.md`; summary: `construction/u1-platform-and-access/code/code-summary.md`); U2-U5 not started
- [ ] Build and Test - EXECUTE

### 🟡 OPERATIONS PHASE
- [ ] Operations - PLACEHOLDER

## Current Status
- **Lifecycle Phase**: CONSTRUCTION
- **Current Stage**: Code Generation - U2, Part 2 Generation complete (22 steps; 680 tests pass, coverage 96.38%; manual live run done; CI passing on GitHub, run 48165087093); awaiting the driver's approval. Driver Namra Shah; branch `unit/u2-content-ingestion`.
- **Next Stage**: CP2 checkpoint and U2 review/merge, then U3 Functional Design. Build and Test runs after all units.
- **Status**: U1 Functional Design, NFR Requirements, NFR Design and Code Generation approved 2026-12-04. U1 code (18 plan steps, three review rounds: start command, members page and US-2.1 scope, CI action pinning) merged into `main` through PR #10 (merge commit 4aa6f13); 284 tests pass, coverage 96.08%, CI passing on GitHub. CP1 reached.
- **Milestone note**: The team stops after INCEPTION for the mid-semester milestone; CONSTRUCTION is deferred until after the midpoint.
