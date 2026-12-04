# AI-DLC State Tracking

## Project Information
- **Project Name**: Margins
- **Project Type**: Greenfield
- **Start Date**: 2026-11-19T17:32:00Z
- **Current Phase**: CONSTRUCTION
- **Current Stage**: Code Generation - U1 Platform and Access (Part 2 generation complete; awaiting approval)

## Input Documents
- `README.md` - problem, planned LLM integration, scope, team
- `Vision.md` - users, MVP features, out-of-scope list, open questions
- `TechnicalEnvironment.md` - stack, provider, test tooling, security essentials

## Workspace State
- **Existing Code**: Yes (U1 on branch `unit/u1-platform-and-access`)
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
| 1 | U1 Platform and Access | Amanda Johnson | Functional Design, NFR Requirements and NFR Design approved; Code Generation complete on branch `unit/u1-platform-and-access` (282 tests, 96% coverage); awaiting approval, then pull request review |
| 2 | U2 Content Ingestion (includes C9 Model Client) | TBD | Not started (model check with `gemini-3.5-flash-lite` runs after Functional Design, before NFR Requirements) |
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
- [ ] Functional Design - EXECUTE (every unit) - U1 approved 2026-12-04 (`construction/u1-platform-and-access/functional-design/`); U2-U5 not started
- [ ] NFR Requirements - EXECUTE (units with LLM, fetching, auth or upload work) - U1 approved 2026-12-04 (`construction/u1-platform-and-access/nfr-requirements/`); U2-U5 not started
- [ ] NFR Design - EXECUTE (same units) - U1 approved 2026-12-04 (`construction/u1-platform-and-access/nfr-design/`); U2-U5 not started
- [ ] Infrastructure Design - SKIP
- [ ] Code Generation - EXECUTE - IN PROGRESS: U1 Part 1 approved 2026-12-04; U1 Part 2 complete 2026-12-04, awaiting approval (plan: `construction/plans/u1-platform-and-access-code-generation-plan.md`; summary: `construction/u1-platform-and-access/code/code-summary.md`)
- [ ] Build and Test - EXECUTE

### 🟡 OPERATIONS PHASE
- [ ] Operations - PLACEHOLDER

## Current Status
- **Lifecycle Phase**: CONSTRUCTION
- **Current Stage**: Code Generation - U1 Platform and Access
- **Next Stage**: After approval: U1 pull request review and merge, then Functional Design - U2 Content Ingestion (Build and Test runs after all units)
- **Status**: U1 Functional Design approved 2026-12-04. U1 NFR Requirements approved 2026-12-04. U1 NFR Design approved 2026-12-04. U1 Code Generation plan approved 2026-12-04 (18 steps); Part 2 complete 2026-12-04 (all 18 steps checked; 282 tests pass; coverage 95.96%); awaiting approval.
- **Milestone note**: The team stops after INCEPTION for the mid-semester milestone; CONSTRUCTION is deferred until after the midpoint.
