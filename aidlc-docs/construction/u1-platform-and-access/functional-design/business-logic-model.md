# U1 Platform and Access: Business Logic Model

**Stage**: CONSTRUCTION - Functional Design (U1)
**Related**: [`domain-entities.md`](domain-entities.md), [`business-rules.md`](business-rules.md) (rule IDs BR-x.y), [`frontend-components.md`](frontend-components.md)

Each flow lists its steps in order. Routes parse input and apply auth dependencies; services hold the logic, re-check permissions and commit their own changes (services.md section 1). Flows are written as numbered steps; there are no diagrams in this document.

---

## 1. Interface Changes from Application Design

Functional design adds three details to the method contracts in `component-methods.md`. That file is updated to match.

| Method | Change | Reason |
|---|---|---|
| `require_member(course_id)` | Gives **404** (not 403) when the user is not a member | Q12: A, do not reveal that a course exists |
| `CourseStructureService.replace_structure` | New optional argument `before_remove: Callable[[list[int]], None]`; returns `StructureChange` | BR-6.5: U2 must handle notes tagged to removed lectures in the same transaction, before the lecture rows are deleted |
| `JobService.create` | Raises `JobAlreadyActive(job_id)` for an exclusive kind that already has an active job | Q16: A |

New pure helpers (all in U1, all property-tested): `classify_exam_range`, `normalize_email`, `normalize_course_code`, `normalize_join_code`, `format_join_code`, `generate_join_code`, `resolve_join`, `can`, `check_public_url_syntax`, `url_compare_key`, `safe_next`, `session_is_valid`.

---

## 2. Accounts and Sessions

### 2.1 Sign-up (US-1.1)
1. Route validates `SignUpForm` (BR-2.1, section 2.1 limits). On errors, re-render with field errors and inputs kept (password cleared).
2. `AccountService.sign_up` normalizes the email (BR-1.1) and checks it is not taken (BR-2.3). Taken: raise `EmailTaken`; the route shows "An account with this email already exists".
3. Hash the password with bcrypt (BR-2.2); insert `User` with `is_instructor = False` (BR-2.4).
4. Route calls `login_user` (flow 2.2 step 4) and redirects to "My courses" (BR-2.5).

### 2.2 Login (US-1.2)
1. Route validates `LoginForm` (both fields non-empty; any failure gives the generic message, BR-2.6).
2. `AccountService.authenticate` normalizes the email and loads the user.
3. Unknown email or wrong password: return `None`. The route shows "Email or password is incorrect" (BR-2.6). No attempt limit (BR-2.7).
4. Success: `login_user` stores `user_id` and `login_at` in the signed cookie (BR-2.8).
5. Redirect to `safe_next(next)` (BR-2.12), which defaults to "My courses".

### 2.3 Every request
1. `get_current_user` reads the signed cookie. Missing, unsigned, or `session_is_valid(login_at, now)` false (BR-2.9): treat as signed out and clear the cookie.
2. Load the user by ID; a missing user is treated as signed out.
3. `require_user` redirects signed-out users to `/login?next=<path>` (BR-7.1).

### 2.4 Logout
1. POST `/logout` clears the cookie and redirects to the login page (BR-2.10).

### 2.5 Seeding instructors (US-1.3)
Command: `uv run seed-instructors <file.csv>` (module `app.accounts.cli`; the logic is in `app.accounts.seed`).
1. Read the CSV; require the header `email,display_name`.
2. Validate every row and check for duplicate normalized emails (BR-2.13, BR-2.14). Any problem: print all problems with line numbers, exit non-zero, change nothing.
3. In one transaction, for each row: new email: create an instructor account with a random 16-character temporary password (BR-2.15). Existing, not flagged: set the flag (BR-2.16). Already flagged: unchanged.
4. Commit, then print the `SeedReport`: each new account with its temporary password (shown only here), the flagged accounts and the unchanged ones.

---

## 3. Courses and Membership

### 3.1 Create a course (US-2.1; also flow 4.3)
1. `require_instructor_flag` (BR-3.1, 403 otherwise).
2. Route validates `CourseForm`: name, code (normalized, BR-1.2), term, optional website URL through `check_public_url_syntax` (BR-3.4).
3. `CourseService.create_course` checks (code, season, year) is unique (BR-3.2).
4. Generate two join codes not used by any course (BR-4.1, BR-4.2).
5. Insert `Course` (`outline_status = not_imported`, `created_by = creator`) and a `Membership` for the creator as `course_instructor` (BR-3.3). Commit.
6. Redirect to the course page. U2 later adds: if a website URL was given, start the site import job here (BR-3.5).

### 3.2 My courses (US-1.2)
1. `CourseService.list_my_courses` returns each membership's course with the role, sorted by term (newest first), then code. Within one year the season order is Winter, Spring, Summer, Fall (Winter session is in January), so Fall is the newest.
2. The page also shows the user's own course requests and their status (BR-5.9), and, for instructor-flagged users, "Create course" and "Requested courses" links (BR-7.4).

### 3.3 Join by code (US-2.3, US-2.4)
1. Route validates `JoinForm` (code input up to 20 chars before normalization).
2. `MembershipService.join_by_code` normalizes the code (BR-1.3) and looks it up in both code columns.
3. No match: raise `ValidationFailed("That code doesn't match any course")` (BR-4.5).
4. Match: find the existing membership, then apply `resolve_join(existing_role, code_role)` (BR-4.6): create, upgrade (set `role_changed_at`), or no change.
5. Commit; flash the outcome message; redirect to the course page (BR-4.8).

### 3.4 Show and regenerate join codes (US-2.2)
1. `require_course_instructor` (404 for non-members, 403 for students; BR-7.2, BR-7.3).
2. Settings page shows both codes in display format (BR-1.4) with copy buttons and the role each grants.
3. Regenerate (POST, kind): generate a new unique code (BR-4.2), replace the column, commit. The old code stops matching immediately (BR-4.3). Return the updated code partial.

### 3.5 Open a course page (US-3.5)
1. `require_member(course_id)`: course missing or user not a member gives 404 (BR-7.2); otherwise `CourseContext`.
2. `CourseStructureService.get_outline` returns status, lectures (by number), exams and `has_schedule`.
3. The page shows the outline or the right empty state (BR-6.10 to BR-6.12).

---

## 4. Course Requests

### 4.1 Submit (US-2.5)
1. `require_user`; route validates `CourseRequestForm` (section 5.1 of business rules).
2. `CourseRequestService.submit` computes `url_compare_key` (BR-5.2) and checks the user has no open request with that key (BR-5.3). Duplicate: "You've already requested this course".
3. Insert with `status = open`; flash "Request sent to Margins instructors"; redirect to "My courses".

### 4.2 List (US-2.6)
1. `require_instructor_flag`; `list_open` returns open requests, oldest first (BR-5.4).

### 4.3 Create from request (US-2.6)
1. `require_instructor_flag`; load the request; resolved: "This request was already handled" (BR-5.8).
2. Show the course form prefilled with name and website URL (BR-5.6).
3. On submit, `create_from_request` runs flow 3.1 steps 2-5 and sets the request to `created` with `resolved_by`, `resolved_at` and `course_id`, in one transaction. A validation error leaves the request open.

### 4.4 Dismiss (US-2.6)
1. `require_instructor_flag`; resolved request: "This request was already handled".
2. Set `dismissed`, `resolved_by`, `resolved_at`; commit; the request leaves the open list (BR-5.7).

---

## 5. Course Structure

### 5.1 `replace_structure(course_id, outline, before_remove=None)` (called by U2)
1. If `outline` is not `None`, validate it fully (BR-6.2) and classify exam ranges with `classify_exam_range` (BR-6.3). Invalid: raise `ValidationFailed`; nothing changes.
2. Load the current lectures and exams of the course.
3. Lectures by number (BR-6.4): compute kept, added and removed numbers (`outline = None`: all current lectures are removed, BR-6.7).
4. If any are removed, call `before_remove(removed_ids)` (BR-6.5). An exception from the hook aborts the whole replacement.
5. Update kept lectures in place, insert added ones, delete removed ones.
6. Exams by `name_key` the same way (BR-6.6).
7. Set `outline_status` (`imported`, or `no_schedule` for `None`) and `outline_updated_at` (BR-6.7). Commit once.
8. Return `StructureChange(added, kept, removed)` (lecture IDs).

### 5.2 `get_outline(course_id)`
Returns `CourseOutline(status, lectures sorted by number, exams sorted by date then name, has_schedule)`.

### 5.3 `lectures_for_scope(course_id, scope)` (used by U4)
1. Load the outline; compute `has_schedule`.
2. `WholeCourseScope`: with a schedule, reject "Choose an exam or a lecture range"; without, return `[]` (topic mode) (BR-6.17).
3. `ExamScope` or `RangeScope` without a schedule: reject "This course has no lecture schedule; choose Whole course" (BR-6.17).
4. `ExamScope`: load the exam in this course (else 404, BR-6.18) and apply `select_exam_lectures` (BR-6.14).
5. `RangeScope(first, last)`: same inclusive selection (BR-6.15).
6. Empty result or `first > last`: reject "This range has no lectures" (BR-6.16).

---

## 6. Jobs and Progress

### 6.1 Start a job (used by U2, U4, U5)
1. The feature service calls `JobService.create(course_id, requester_id, kind)`.
2. For an exclusive kind with an active job, raise `JobAlreadyActive(job_id)` (BR-8.4); the route shows that job's progress partial instead.
3. Otherwise insert the job as `queued` and commit.
4. The service calls `JobRunner.start(job, work)`, which submits the job to the runner's thread pool and returns at once (U1 NFR Design Q1: A); the route returns the page with the job-status partial.

### 6.2 Run (inside the background task)
1. Open a new database session (never the request's session).
2. Mark the job `running` with `started_at` (BR-8.1).
3. Call `work(session, job_id)`; the work reports progress with `JobService.add_event(job_id, message, step, total)` (BR-8.2) between its use cases, each of which commits.
4. Work returns its `result_ref` (or `None`): anything it left uncommitted is discarded, and the job is marked `succeeded` with that `result_ref` (BR-8.3).
5. Work raises: roll back the work's changes, then mark `failed` with the `UserFacingError` message or the generic message (and the error's `result_ref`, if it carries one; *changed by U5, BR-U5-12.3*), and log the details on the server (BR-8.5). Never re-raise.
6. Close the session.

### 6.3 Poll (job-status partial)
1. `require_member(course_id)`; load the job and check it belongs to that course (else 404, BR-8.7).
2. `get_status` builds `JobStatusView`: latest message and step counter, "Waiting to start..." while queued, or "Starting..." while running with no event yet (BR-8.8); when final, all events, the result link or the error message (BR-8.9).
3. The partial keeps polling every ~1.5 seconds while active and stops when final (BR-8.10).

### 6.4 Startup recovery
1. On app startup, after tables are created, mark every `queued` or `running` job `failed` with "This task was interrupted. Please try again." and set `finished_at` (BR-8.6).

---

## 7. App Startup (C1)

1. Load settings from `.env` as listed for `config.py` in `components.md` (`SESSION_SECRET`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`, caps; the Gemini settings are read but unused until U2). Tests replace the database through the `get_session` dependency. A missing `SESSION_SECRET` stops startup with a clear message.
2. Create the database tables and turn on foreign keys.
3. Run job startup recovery (6.4).
4. Register the routers and the error handlers (business rules 7.2), mount static files, and set up the templates with the `render_markdown` filter (BR-9.2).

---

## 8. Story Traceability

| Story | Flows | Rules |
|---|---|---|
| US-1.1 Sign up | 2.1 | BR-1.1, BR-2.1 to BR-2.5 |
| US-1.2 Log in and out | 2.2, 2.3, 2.4, 3.2 | BR-2.6 to BR-2.12, BR-7.1 |
| US-1.3 Seeded instructor | 2.5 | BR-2.13 to BR-2.18, BR-7.4 |
| US-2.1 Create a course | 3.1 | BR-3.1 to BR-3.6 |
| US-2.2 Join codes | 3.4 | BR-4.1 to BR-4.4 |
| US-2.3 Join with student code | 3.3 | BR-4.5 to BR-4.8, BR-7.2 |
| US-2.4 Join as TA | 3.3 | BR-4.6, BR-4.7, BR-4.9, BR-7.6 |
| US-2.5 Request a course | 4.1 | BR-5.1 to BR-5.3, BR-5.9 |
| US-2.6 Act on requests | 4.2, 4.3, 4.4 | BR-5.4 to BR-5.8 |
| US-3.5 Browse outline (U1 part) | 3.5, 5.1, 5.2 | BR-6.1 to BR-6.13 |
| Platform for later units | 5.3, 6.1 to 6.4, 7 | BR-6.14 to BR-6.18, BR-8.x, BR-9.x |
