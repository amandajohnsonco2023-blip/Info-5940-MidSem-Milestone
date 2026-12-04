# U1 Platform and Access: Functional Design Plan

**Stage**: CONSTRUCTION - Functional Design (unit U1)
**Unit**: U1 Platform and Access (C1 Web Shell and Auth, C2 Accounts, C3 Courses and Membership, C15 Jobs and Progress)
**Owner (driver)**: Amanda Johnson. U1 is unit 1 of 5 in the sequential build order (U1 → U2 → U3 → U4 → U5).
**Stories**: US-1.1, US-1.2, US-1.3, US-2.1, US-2.2, US-2.3, US-3.5 (Must); US-2.4 (Should); US-2.5, US-2.6 (Could; built in U1 after the Must and Should stories). US-3.5 covers the outline part in U1; U2 and U3 complete it at CP3.
**Checkpoint**: CP1 Platform (see `unit-of-work-dependency.md` section 3)
**Owned tables**: `User`, `Course`, `Membership`, `CourseRequest`, `Lecture`, `Exam`, `Job`, `JobEvent`
**Inputs**: `unit-of-work.md`, `unit-of-work-story-map.md`, `components.md`, `component-methods.md`, `services.md`, `requirements.md` (FR-1, FR-2, FR-3.5, FR-3.6, FR-7.1, NFR-2, NFR-4, NFR-7), `stories.md`
**Extensions**: Property-Based Testing enabled (full, PBT-01 to PBT-10). Security Baseline and Resiliency Baseline disabled.

---

## Part A: Plan Steps

- [x] Step 1: Analyze unit context (unit definition, story map, component methods, requirements)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part B below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed)
  - Answers received 2026-12-04 (all 18). No vague answers. Q11 follow-up resolved: U2 design already validates at fetch time (see audit.md). Q13 confirmed by the team: B as written (duplicates blocked per submitting user only; different users may request the same course).
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u1-platform-and-access/functional-design/`
  - [x] `domain-entities.md`: the eight owned tables, fields, constraints, relationships, enums (`CourseRole`, `JoinCodeKind`, `JobKind`, `JobStatus`, `CourseRequestStatus`)
  - [x] `business-rules.md`: validation limits, account rules, permission matrix, join-code rules, course-request rules, outline replacement, exam-range selection, job lifecycle, error mapping
  - [x] `business-logic-model.md`: flows for sign-up, login/logout, seeding, course creation, join by code, code regeneration, course requests, outline read/replace, `lectures_for_scope`, job run and polling
  - [x] `frontend-components.md`: pages and partials (sign-up, login, My courses, course page/outline, lecture detail, course settings, join, request forms, Requested courses, job-status partial), with form validation and endpoints
  - [x] "Testable Properties" section (PBT-01; in `business-rules.md` section 10) covering every U1 component, with category per property, or an explicit "No PBT properties identified" with rationale
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval (approved 2026-12-04)
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Questions

Fill in the letter after each `[Answer]:` tag. Choose "Other" and describe if no option fits.

### Accounts and Sessions (C2, C1)

## Question 1
How should email addresses be compared for uniqueness and login?

A) Trim whitespace and lowercase the whole address before storing and comparing ("Amy@Cornell.edu" and "amy@cornell.edu" are the same account)

B) Store and compare exactly as typed (case-sensitive)

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Trim and lowercase so one person can't end up with two accounts.

## Question 2
What field limits should sign-up enforce? (bcrypt only uses the first 72 bytes of a password, so a maximum matters.)

A) Email max 254 chars; display name 1-50 chars; password 8-72 bytes (reject longer passwords with a clear message)

B) Email max 254 chars; display name 1-100 chars; password 8-128 chars, pre-hashed with SHA-256 before bcrypt so long passwords are fully used

C) Other (please describe after [Answer]: tag below)

[Answer]: A. A plain 72-byte limit avoids the pitfalls of pre-hashing before bcrypt.

## Question 3
How long should a login session last?

A) Fixed 7 days from login, then sign in again; logout clears the cookie

B) Browser session only (cookie expires when the browser closes)

C) Fixed 30 days from login

D) Other (please describe after [Answer]: tag below)

[Answer]: A. 7 days is long enough that testers and demo users don't get logged out mid-session.

## Question 4
Should login attempts be limited?

A) No limit for the MVP (local-only demo; Security Baseline is disabled)

B) Simple in-memory limit: after 5 failed attempts for an email, refuse attempts for 5 minutes (same generic message)

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Margins runs only on our laptops and we turned off the Security Baseline in Inception, so we'd rather spend effort on the LLM features.

## Question 5
How does the instructor seeding command (US-1.3) get passwords and handle existing accounts?

A) List file is CSV `email,display_name`; the command generates a random temporary password per new account and prints it once to the console; an existing account with that email is given the instructor flag and keeps its password

B) List file is CSV `email,display_name,password`; the command hashes the given password; an existing account is flagged and its password is left unchanged

C) Same as B, but an existing account's password is overwritten with the one in the file

D) Other (please describe after [Answer]: tag below)

[Answer]: A. Our team seeds instructor accounts for the demo and hands over the temporary password directly. Password change stays out of scope because no story covers it.

### Courses and Membership (C3)

## Question 6
How should "course code plus term must be unique" (US-2.1) be checked?

A) Normalize before comparing: trim, collapse spaces, uppercase the code ("info  5940" = "INFO 5940"); term chosen from a fixed list (Fall/Spring/Summer/Winter + year), so it needs no normalization

B) Normalize code as in A; term is free text, compared trimmed and case-insensitive

C) Compare exactly as typed

D) Other (please describe after [Answer]: tag below)

[Answer]: A. A fixed term list prevents duplicates like "fall 2026" vs "Fall 2026".

## Question 7
What should join codes look like?

A) 8 characters from an unambiguous uppercase alphabet (no 0/O, 1/I/L), random, unique across all courses and both kinds; input is matched case-insensitively with spaces/dashes ignored

B) 6 characters, same alphabet and matching rules as A

C) A readable word-based code such as "maple-river-42"

D) Other (please describe after [Answer]: tag below)

[Answer]: A. 8 characters without look-alike letters are hard to guess and easy to type from a slide.

## Question 8
What happens when a member enters a join code whose role is lower than or equal to the role they already have (for example a course instructor enters the student code)?

A) Never downgrade: keep the existing role and show "You're already in this course"; only student → course instructor upgrades happen (US-2.4)

B) Set the role to whatever the code grants, even if that is a downgrade

C) Other (please describe after [Answer]: tag below)

[Answer]: A. A TA who uses a student code by mistake should never lose instructor permissions.

## Question 9
Should the course creator (professor) be distinguished from TAs who joined with the instructor code?

A) No: one role, `course_instructor`, with identical permissions; store `created_by` on the course for display only

B) Yes: roles `professor` and `ta`, where only the professor can regenerate join codes

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Matches our approved design and README, where TAs get instructor permissions in their course.

## Question 10
Can a course be edited or deleted after creation, and can members be removed? (No story covers this.)

A) Out of scope for the MVP: no edit, no delete, no member removal

B) Course instructors can edit name, term and website URL only (no delete, no member removal)

C) Course instructors can edit fields and remove members; no course delete

D) Other (please describe after [Answer]: tag below)

[Answer]: A. No story covers editing or deleting courses; for the demo we can recreate a course if needed.

## Question 11
How should the course website URL be validated at course creation (US-2.1: "Enter a public http or https URL")?

A) Syntax check only in U1 (http/https scheme, has a host, not an IP literal in a private/loopback/link-local range); the full DNS-resolving safe-fetch check happens in U2 at import time

B) Call U2's `validate_public_url` (including DNS resolution) at creation and reject on failure

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Since we now build units in order, U2's URL checker doesn't exist yet. U2 should validate the URL when it fetches the site; please confirm U2's plan covers that.

## Question 12
When a signed-in user opens a course they are not a member of, what should they see?

A) 404 "Course not found" (does not reveal that the course exists)

B) 403 "You're not a member of this course" with a link to the join page

C) Other (please describe after [Answer]: tag below)

[Answer]: A. A 404 doesn't reveal that a course the user isn't in exists.

### Course Requests (C3, US-2.5, US-2.6)

## Question 13
How should course requests behave?

A) Duplicates allowed; any instructor-flagged user may create or dismiss any open request; a resolved request cannot be reopened; the submitter sees status (open, created, dismissed) on "My courses"

B) Same as A, but a user cannot submit a second open request with the same website URL (show "You've already requested this course")

C) Other (please describe after [Answer]: tag below)

[Answer]: B. Blocking duplicate pending requests costs little and keeps the instructor's request list clean. Confirmed: B as written, so the check is per submitting user.

### Course Structure and Exam Ranges (C3)

## Question 14
When a website refresh calls `replace_structure`, how should lectures be replaced so that note tags survive for lectures that still exist (US-3.3)?

A) Match by lecture number: update existing `Lecture` rows in place (same id), insert new numbers, delete numbers that disappeared; U2 then marks notes tagged to deleted lectures as "Re-tag needed"

B) Delete and recreate all lectures; U2 remaps tags by lecture number afterwards

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Updating lecture rows in place keeps their IDs stable, so note tags survive a refresh (US-3.3).

## Question 15
How should an exam's lecture range and a custom range select lectures (`select_exam_lectures`, `lectures_for_scope`)?

A) Inclusive range by lecture number (start ≤ number ≤ end), returned sorted by number; numbers in the range that don't exist in the outline are simply skipped; an empty result or a range with start > end is rejected as "This range has no lectures"

B) Same as A, but if any number in the range is missing from the outline the scope is rejected

C) Other (please describe after [Answer]: tag below)

[Answer]: A. Course websites often skip lecture numbers, so ranges should tolerate gaps.

### Jobs and Progress (C15)

## Question 16
Who can see a job's progress, and can the same kind of job run twice at once for a course?

A) Any member of the course can poll its status; at most one queued/running job per (course, kind) for `site_import` and `course_analysis` (a second request shows the running job); `source_processing` and `guide_generation` may run concurrently

B) Only the requester can poll; no concurrency limit

C) Any member can poll; at most one queued/running job per (course, kind) for every kind

D) Other (please describe after [Answer]: tag below)

[Answer]: A. Allows parallel work but stops two imports or analyses of the same course from running at the same time.

## Question 17
What should happen to jobs left "running" when the app is restarted (background tasks die with the process)?

A) On startup, mark every queued/running job as failed with "This task was interrupted. Please try again."

B) Leave them; the page shows them as running until the user retries

C) Other (please describe after [Answer]: tag below)

[Answer]: A. A job cut off by a restart should show as failed, not "running" forever.

## Question 18
What should the job-status partial show while polling?

A) The latest progress message plus a step counter where known (for example "Reading linked PDFs (3 of 8)..."); on finish, the full event list is collapsible

B) The full list of progress events, newest last

C) Only the latest message

D) Other (please describe after [Answer]: tag below)

[Answer]: A. The latest message plus a step count shows progress during the roughly 2-minute guide generation.
