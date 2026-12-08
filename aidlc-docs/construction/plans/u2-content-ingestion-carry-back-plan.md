# U2 Content Ingestion: Gap Fixes and Carry-Back Plan

**Stage**: CONSTRUCTION - after U2 Code Generation (gap fixes requested by the driver, 2026-12-08: "okay fix all the fiable gaps")
**Driver**: Namra Shah
**Why**: the final-project requirements check (see `audit.md`) found three fixable gaps for U2: design documents missing decisions made during code generation, the README missing how a user gets a Gemini API key, and U2's changes not yet carried back to Inception (Step 4 of the assignment: "review each unit's final design files and propagate any changes back up the chain to requirements and user stories. Make a plan for how to do this step by step before executing."). Gap 4 (context resets at past gates) cannot be fixed retroactively; it applies to U3-U5 sessions.
**Scope**: U2 only. U3-U5 carry their own changes back when their code is generated; the team does the final Step 4 review after all units.

---

## Steps

- [x] Step 1: Design documents reflect every decision made during code generation (`business-logic-summary.md` CD1-CD20, `web-and-frontend-summary.md` WD1-WD7)
  - [x] `business-rules.md`: BR-U2-1.1 (titles collapse inner spaces), BR-U2-3.3 (PDFs that open with an empty password are read), BR-U2-3.8 (long blocks cut to `max_chars - overlap`), section 16 messages added (retry, already running, already indexed)
  - [x] `domain-entities.md`: `Source.id` and `Passage.id` are never reused (CD14)
  - [x] `tech-stack-decisions.md`: empty `GEMINI_API_KEY` means no key (CD10); quieted loggers and the extraction-failure warning (CD19)
  - [x] `frontend-components.md`: Refresh while an import runs (WD5)
  - [x] U1 `nfr-design-patterns.md` S4: the redacting filter rewrites only records that contain a secret (CD20; U1 document edit, for U1-owner review)
- [x] Step 2: README explains how a user gets a Gemini API key (assignment: "explain in your README how an end user can obtain one")
- [x] Step 3: `requirements.md` carries U2's decisions (FR-3.1 to FR-3.3, FR-3.7, FR-4.1 to FR-4.3, FR-4.5 to FR-4.7, NFR-4, A2) with a decision row D12
- [x] Step 4: `stories.md` carries U2's decisions (US-3.1 to US-3.3, US-4.1 to US-4.4, US-4.7)
- [x] Step 5: `TechnicalEnvironment.md` (libraries, settings, key setup, model check script, offline tests). `Vision.md` needs no change: its MVP scope and key capabilities already match (typed notes, suggested lectures, "Anonymous classmate", public sites only, one team key); the journey that says "photographed notes" and "assigns" is the labeled Full Vision, not the MVP
- [x] Step 6: Rerun the test suite (documents only; no code changes expected), log in `audit.md`, commit and push

## Changes Carried Back (from the approved U2 design answers)

| Where | Was | Now | Source |
|---|---|---|---|
| FR-3.1 | Same-site pages one level deep with a page cap | Same host and the entered page's folder; at most 20 pages and 15 PDFs, 5 MB each; content links first; `robots.txt`; 5 minutes of fetching; skipped items reported | FD Q17-Q20, Q25; NFR Q11, Q14, Q15 |
| FR-3.2 | Public http/https, timeouts, size caps, no private addresses | Also ports 80/443 only, every resolved address checked, and the connection pinned to the checked address | NFR Q12, Q13 |
| FR-3.3 | Outline and exams if listed | Fewer than 2 numbered or dated lectures = no schedule; dated lectures without numbers are numbered by date; exam ranges only when the site states them; the course term completes dates without a year | FD Q22-Q24; CD18 |
| FR-3.7 | Website sources searchable | Also listed in their own "Course website" section, never tagged or counted; a copy of instructor material is stored once, as instructor material | FD Q8, Q26 |
| FR-4.1 | `.md`, `.txt`, text `.pdf`, 5 MB | Also UTF-8 only; a PDF needs 200 characters of text and at most 300 pages; at most about 250,000 characters (300 passages); only the extracted text is kept | FD Q2, Q10, Q11; NFR Q8, Q10 |
| FR-4.2 | Instructors can upload professor material | Everything a course instructor uploads is instructor material | FD Q4 |
| FR-4.3 | Suggest a lecture | Suggest up to 2 lectures, for notes and instructor material; "Re-tag needed" only when a Refresh removed all of a note's lectures | FD Q14, Q15, Q27 |
| FR-4.5 | Choose name display | Default "Anonymous classmate" | FD Q3 |
| FR-4.6 | Delete and replace | Hard delete; a replacement may change file type; title and tags kept; a failed replacement keeps the old version | FD Q6, Q7 |
| FR-4.7 | Passages embedded | About 1,000-character passages split at headings and paragraphs; 3,072-dimension embeddings; failures leave "Indexing pending" with a Retry indexing button | FD Q9, Q12, Q13; NFR Q4 |
| NFR-4 | Errors are retryable | 30 s / 20 s timeouts, up to 3 attempts; no rate limiter, so a large import on the free tier can leave some pages pending | NFR Q1-Q3, Q6; live run |
| A2 | One member's key for local runs | Each teammate uses their own free-tier key, kept only in their own `.env` | Driver change 2026-12-08 (replaces NFR clarification 2: A) |
| US-3.2 | "Lecture range unknown" | "Lecture range not listed on the course website" (U1 BR-6.3 wording) | U1 FD; FD Q24 |
