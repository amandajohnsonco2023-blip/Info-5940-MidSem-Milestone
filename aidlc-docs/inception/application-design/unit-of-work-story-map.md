# Margins: Unit of Work Story Map

**Stage**: INCEPTION - Units Generation (revised 2026-12-04 for sequential construction)

Every one of the 40 stories in `stories.md` (39 at Units Generation; US-7.6 added in U4, D17) is assigned to exactly **one primary unit** (the unit that owns delivering it and its acceptance criteria). **Contributing units** provide a service the story needs or add their part to it. Priorities are kept from `stories.md`; Must stories are built first in each unit (Q3: A).

Units, in build order: **U1** Platform and Access, **U2** Content Ingestion, **U3** Trust and Retrieval, **U4** Agent Core and Study Guides, **U5** Chat, Coverage and Evaluation.

> **Revision 2026-12-04.** Units are built one at a time (U1 → U5). The **M1** (walking skeleton) column is replaced by a **Checkpoint** column: the unit checkpoint at which the story's acceptance criteria are fully met (see `unit-of-work-dependency.md` section 3). A story whose contributing unit is built later than its primary unit is completed at that later checkpoint. Contributions that came from U4's model client now come from U2, and US-7.3 no longer needs U5, because C9 moved to U2 and `gaps.py` moved to U4. Could stories are built in their own unit after its Must and Should stories, so they reach that unit's checkpoint.

---

## 1. Story Map

| Story | Title | Priority | Primary unit | Contributing units | Key journey | Checkpoint |
|---|---|---|---|---|---|---|
| US-1.1 | Sign up | Must | U1 | | Yes | CP1 |
| US-1.2 | Log in and out | Must | U1 | | Yes | CP1 |
| US-1.3 | Use my seeded instructor account | Must | U1 | | | CP1 |
| US-2.1 | Create a course | Must | U1 | U2 (automatic website import) | | CP2 |
| US-2.2 | Share and regenerate join codes | Must | U1 | | | CP1 |
| US-2.3 | Join a course with a student code | Must | U1 | | Yes | CP1 |
| US-2.4 | Join as a TA with the instructor code | Should | U1 | | | CP1 |
| US-2.5 | Request a course that isn't on Margins | Could | U1 | | | CP1 |
| US-2.6 | Act on course requests | Could | U1 | | | CP1 |
| US-3.1 | Import the course outline from the public website | Must | U2 | U1 (outline storage, jobs) | | CP2 |
| US-3.2 | See exams from the course website | Should | U2 | U1 (exam storage) | | CP2 |
| US-3.3 | Refresh the course website import | Should | U2 | U1 (jobs) | | CP2 |
| US-3.4 | Understand when no schedule was found | Must | U2 | U1 (outline page) | | CP2 |
| US-3.5 | Browse the course outline | Must | U1 | U2 (imported data, tagged notes), U3 (badges, upvote counts) | Yes | CP3 |
| US-4.1 | Upload a note | Must | U2 | U1 (jobs) | Yes | CP2 |
| US-4.2 | Tag a note to lectures | Must | U2 | U1 (lectures) | Yes | CP2 |
| US-4.3 | Choose how my name appears | Must | U2 | | Yes | CP2 |
| US-4.4 | Browse and read class notes | Must | U2 | U3 (badges, upvote counts) | | CP3 |
| US-4.5 | Delete my note | Should | U2 | U3 (trust rows), U4 ("(removed note)" citations) | | CP4 |
| US-4.6 | Replace my note with a new version | Should | U2 | U3 (weights kept) | | CP3 |
| US-4.7 | Upload professor material | Must | U2 | U3 (top weight) | | CP3 |
| US-5.1 | Upvote a helpful note | Must | U3 | U2 (sources) | | CP3 |
| US-5.2 | Flag a note as matching the slides | Should | U3 | U2 (sources) | | CP3 |
| US-5.3 | Endorse a note | Must | U3 | U2 (sources) | | CP3 |
| US-6.1 | Understand how sources are ranked | Should | U3 | | | CP3 |
| US-6.2 | Notes that agree with the class gain trust over time | Should | U3 | U4 (agent runs `compare_passages`) | | CP4 |
| US-7.1 | Generate a study guide for an exam or lecture range | Must | U4 | U1 (scopes, jobs), U3 (retrieval, conflicts) | | CP4 |
| US-7.2 | Verify every statement in the guide | Must | U4 | U2 (presenter, note pages) | | CP4 |
| US-7.3 | See what nobody covered | Must | U4 | U1 (outline) | | CP4 |
| US-7.4 | Generate a topic guide for a course without a schedule | Should | U4 | U1 (no-schedule state) | | CP4 |
| US-7.5 | Revisit saved guides and compare versions | Should | U4 | | | CP4 |
| US-7.6 | Delete a guide or version (added in U4, D17) | Could | U4 | | | CP4 |
| US-8.1 | See where sources disagree | Must | U3 | U4 (guide displays conflicts) | | CP4 |
| US-8.2 | Resolve a conflict | Should | U3 | U5 (coverage view entry point) | | CP5 |
| US-9.1 | See coverage per lecture | Must | U5 | U1 (outline), U2 (tags), U3 (endorsements, conflicts), U4 (`gaps.py`) | | CP5 |
| US-9.2 | Analyze the course for conflicts | Should | U5 | U4 (`analyze_course` profile), U3 (conflicts), U1 (jobs) | | CP5 |
| US-9.3 | Find notes worth endorsing | Could | U5 | U3 (weights) | | CP5 |
| US-10.1 | Ask a question and get a cited answer | Must | U5 | U4 (agent, citations), U3 (retrieval) | Yes | CP5 |
| US-10.2 | Be told plainly when the notes don't cover my question | Must | U5 | U4 (citation validator) | Yes | CP5 |
| US-10.3 | Keep my chat history private | Should | U5 | U1 (auth) | | CP5 |

**Seeded setup.** Checkpoint integration tests may use seed data for setup that a later unit delivers (for example, CP1 uses a seeded outline because website import arrives in U2).

---

## 2. Totals by Unit

| Order | Unit | Must | Should | Could | Total | Stories |
|---|---|---|---|---|---|---|
| 1 | U1 Platform and Access | 7 | 1 | 2 | **10** | 1.1, 1.2, 1.3, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 3.5 |
| 2 | U2 Content Ingestion | 7 | 4 | 0 | **11** | 3.1, 3.2, 3.3, 3.4, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7 |
| 3 | U3 Trust and Retrieval | 3 | 4 | 0 | **7** | 5.1, 5.2, 5.3, 6.1, 6.2, 8.1, 8.2 |
| 4 | U4 Agent Core and Study Guides | 3 | 2 | 1 | **6** | 7.1, 7.2, 7.3, 7.4, 7.5, 7.6 |
| 5 | U5 Chat, Coverage and Evaluation | 3 | 2 | 1 | **6** | 9.1, 9.2, 9.3, 10.1, 10.2, 10.3 |
| | **Total** | **23** | **13** | **4** | **40** | |

Totals match `stories.md` (23 Must, 13 Should, 4 Could, after US-7.6 was added in U4). Story assignments did not change in the 2026-12-04 revision.

**By checkpoint:** CP1: 9 stories; CP2: 7; CP3: 8; CP4: 9; CP5: 7 (6 from U5, 1 from U3). Total 40. All 40 stories, including the 4 Could stories, are met by CP5.

**Load note.** Story counts are uneven on purpose: U3 and U4 have fewer stories but carry the hardest non-story work (the weight formula and property tests for U3; the agent loop, tools and citation validator for U4). After the revision, U2 also carries the model client (Gemini timeouts and retries), and U5 carries the full key-journey test and the evaluation harness. U1 and U2 have more stories, but most are standard web and file handling.

---

## 3. Validation

- **All 40 stories assigned:** yes, each to exactly one primary unit (section 2 totals = 40), and each to exactly one checkpoint.
- **Each component in exactly one unit:** C1, C2, C3, C15 → U1; C4, C5, C6, C9 → U2; C7, C8, C11 → U3; C10, C12 → U4; C13, C14, C16 → U5 (16 components). One documented split: C13's pure module `gaps.py` is built and owned by U4.
- **Epics:** each epic sits in one primary unit, except E3 (website), which splits between U2 (import, US-3.1 to US-3.4) and U1 (browsing, US-3.5), and E8 (conflicts), which sits in U3 while its display in guides is a U4 contribution.
- **Key journey:** all 9 key-journey stories are Must. U1 delivers sign-up, login and joining at CP1; U2 delivers upload, tagging and naming at CP2; the outline browsing story completes at CP3; cited chat completes the journey at CP5.
- **Dependencies:** no unit depends on a unit built after it; later units only extend earlier features (see `unit-of-work-dependency.md` section 1).
