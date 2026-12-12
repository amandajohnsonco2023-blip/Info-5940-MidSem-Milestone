# U1 Platform and Access: Business Rules

**Stage**: CONSTRUCTION - Functional Design (U1)
**Decisions applied**: plan answers Q1-Q18 (`construction/plans/u1-platform-and-access-functional-design-plan.md`)
**Related**: [`domain-entities.md`](domain-entities.md), [`business-logic-model.md`](business-logic-model.md), [`frontend-components.md`](frontend-components.md)

Rule IDs (BR-x.y) are referenced by the code generation plan and by tests. The functions named in `code` font are pure (no database, no network) unless stated otherwise. They are the property-based test targets listed in section 10.

---

## 1. Normalization

| ID | Rule |
|---|---|
| BR-1.1 | `normalize_email(s)`: trim surrounding whitespace, then lowercase the whole address (Q1: A). Used at sign-up, login, seeding and course requests. |
| BR-1.2 | `normalize_course_code(s)`: trim, collapse runs of whitespace to one space, uppercase ("info  5940" becomes "INFO 5940") (Q6: A). |
| BR-1.3 | `normalize_join_code(s)`: remove all spaces and dashes, uppercase. Input matching is case-insensitive and ignores spaces and dashes (Q7: A). |
| BR-1.4 | `format_join_code(code)`: display as two groups of four, "ABCD-EFGH". `normalize_join_code(format_join_code(c)) == c`. |
| BR-1.5 | Text fields (display name, course name, lecture title, topics, exam name) are trimmed before length checks. Passwords are **never** trimmed or changed. |
| BR-1.6 | All normalization functions are idempotent: applying one twice gives the same result as applying it once. |

---

## 2. Accounts and Sessions (C2, C1)

### 2.1 Sign-up fields (Q2: A; US-1.1)

| Field | Rule | Error message (shown next to the field; other inputs kept) |
|---|---|---|
| Email | Required; after BR-1.1, max 254 chars; must contain exactly one `@` with a non-empty part before it and a domain containing a dot after it | "Enter a valid email address" |
| Display name | Required; 1-50 chars after trimming | "Enter a display name (up to 50 characters)" |
| Password | 8-72 **bytes** in UTF-8 | Under 8: "Use at least 8 characters". Over 72 bytes: "Use at most 72 bytes (about 72 characters; fewer if you use accented letters or emoji)" |

| ID | Rule |
|---|---|
| BR-2.1 | A password is accepted if and only if `8 <= len(password.encode("utf-8")) <= 72`. Longer passwords are rejected, never silently truncated or pre-hashed (Q2: A). |
| BR-2.2 | Passwords are stored only as bcrypt hashes (FR-1.2). `verify_password(p, hash_password(p))` is always true. |
| BR-2.3 | Email must be unique after normalization. A duplicate gives "An account with this email already exists" and creates no account (US-1.1). |
| BR-2.4 | Sign-up always creates `is_instructor = False` (FR-1.1). No page or form field can set it (FR-1.3). |
| BR-2.5 | After a successful sign-up the user is signed in and redirected to "My courses" (US-1.1). |

### 2.2 Login and logout (US-1.2)

| ID | Rule |
|---|---|
| BR-2.6 | Any login failure (unknown email, wrong password, empty field) shows exactly one message: "Email or password is incorrect". The email field is kept; the password field is cleared. |
| BR-2.7 | No limit on login attempts in the MVP (Q4: A; Margins runs only on team laptops and the Security Baseline is off). |
| BR-2.8 | A login stores the user ID and the login time in a cookie signed with `SESSION_SECRET`. The cookie is HttpOnly and SameSite=Lax. |
| BR-2.9 | A session lasts **7 days from login**, fixed, not extended by activity (Q3: A). A cookie older than that is treated as signed out. |
| BR-2.10 | Logout clears the cookie (POST only) and redirects to the login page. |
| BR-2.11 | Passwords, password hashes, the session secret and cookie values are never logged (US-1.2). |
| BR-2.12 | `safe_next(url)`: after login, redirect to the `next` parameter only if it is a relative path that starts with `/` and not with `//` or `/\`; otherwise redirect to "My courses". This prevents open redirects. A path containing whitespace or control characters is also rejected, because browsers drop tabs and newlines from URLs ("/\t/evil" would become "//evil") (refined at U1 Code Generation). |

### 2.3 Instructor seeding command (Q5: A; US-1.3, FR-1.3)

| ID | Rule |
|---|---|
| BR-2.13 | Input is a CSV file with header `email,display_name`. Emails are normalized (BR-1.1) and both fields follow the sign-up limits. |
| BR-2.14 | The whole file is validated before any change. If any row is invalid, or two rows have the same normalized email, the command prints every problem with its line number, changes nothing and exits with a non-zero code. |
| BR-2.15 | For a new email: create an account with `is_instructor = True` and a random temporary password of 16 URL-safe characters, generated with a cryptographic random source. The password is printed once to the console and never stored or logged anywhere else. |
| BR-2.16 | For an existing email: set `is_instructor = True`; keep the password and display name. Already-flagged accounts are reported as unchanged. |
| BR-2.17 | Running the command twice with the same file changes nothing the second time (idempotent; the second report lists every row as unchanged). |
| BR-2.18 | There is no password-change feature in the MVP; the team hands the temporary password to the instructor directly (Q5: A). |

---

## 3. Courses (C3)

### 3.1 Course fields (US-2.1, FR-2.1)

| Field | Rule | Error message |
|---|---|---|
| Name | Required; 1-100 chars | "Enter a course name (up to 100 characters)" |
| Code | Required; after BR-1.2, 1-20 chars of letters, digits, spaces and dashes | "Enter a course code such as INFO 5940" |
| Term | Season from the fixed list and a year from 2020 to 2100; the form offers the current year and the next year | "Choose a term" |
| Website URL | Optional; if given, must pass BR-3.4 | "Enter a public http or https URL" |

| ID | Rule |
|---|---|
| BR-3.1 | Only users with `is_instructor = True` can create a course (FR-2.1). Others get 403. |
| BR-3.2 | (`code`, `term_season`, `term_year`) must be unique. A duplicate gives "INFO 5940 already exists for Fall 2026" (with the actual values) and creates nothing. |
| BR-3.3 | On creation, the creator becomes a member with role `course_instructor`, and both join codes are generated (BR-4.1). |
| BR-3.4 | `check_public_url_syntax(url)` (Q11: A) accepts a URL only if: it is at most 2048 chars; the scheme is `http` or `https`; it has a host; it has no user name or password; the host is not `localhost` or a name ending in `.localhost`; and if the host is an IP address literal, the address is global (not private, loopback, link-local, multicast, reserved or unspecified, IPv4 or IPv6; an IPv4-mapped IPv6 address is checked as IPv4). A host made only of digits and dots that is not a valid IPv4 address (for example "127.1") is rejected, because HTTP clients read it as an IP address (refined at U1 Code Generation). U1 does **not** resolve DNS names. U2 re-checks the URL after DNS resolution and on every redirect when it fetches the site (FR-3.2, `validate_public_url`). |
| BR-3.5 | When a course is created with a website URL, its `outline_status` stays `not_imported` until the import finishes. U1 only stores the URL; U2 adds the automatic start of the import (US-2.1 second scenario, completed at CP2). |
| BR-3.6 | Courses cannot be edited or deleted, and members cannot be removed in the MVP (Q10: A). |

---

## 4. Join Codes and Membership (C3)

| ID | Rule |
|---|---|
| BR-4.1 | `generate_join_code()`: 8 characters drawn with a cryptographic random source from the 31-character alphabet `ABCDEFGHJKMNPQRSTUVWXYZ23456789` (no 0, O, 1, I or L) (Q7: A). |
| BR-4.2 | A new code must differ from every student and instructor code of every course. On a collision, draw again (up to 10 tries, then fail with a server error; with 31^8 possible codes this does not happen at demo scale). If saving still hits a join-code collision from a simultaneous save, the whole use case is run again, at most **3 attempts** in total (BR-11.1). |
| BR-4.3 | Regenerating a code replaces it immediately; the old code no longer matches any course (US-2.2). Only course instructors of that course can regenerate. |
| BR-4.4 | Join codes are shown only to course instructors of the course. No page, partial or response sent to a student contains either code (US-2.2). |
| BR-4.5 | Joining: the entered code is normalized (BR-1.3) and compared with both code columns. No match gives "That code doesn't match any course" and changes nothing (US-2.3). |
| BR-4.6 | `resolve_join(existing_role, code_role)` decides the result (Q8: A): |

| Existing role | Student code | Instructor code |
|---|---|---|
| none | create membership as `student`; "You joined {course}" | create membership as `course_instructor`; "You joined {course} as a course instructor" |
| `student` | no change; "You're already in this course" | upgrade to `course_instructor` (US-2.4); "You're now a course instructor in {course}" |
| `course_instructor` | no change; "You're already in this course" | no change; "You're already in this course" |

| ID | Rule |
|---|---|
| BR-4.7 | A role never goes down: the resulting role is always the higher of the existing role and the code's role. |
| BR-4.8 | After any join outcome the user lands on the course page (US-2.3). |
| BR-4.9 | Joining with the instructor code never sets the global `is_instructor` flag (US-2.4). A role in one course gives no rights in any other course. |

---

## 5. Course Requests (C3; US-2.5, US-2.6; Q13: B)

### 5.1 Request fields

| Field | Rule | Error message |
|---|---|---|
| Course name | Required; 1-100 chars | "Enter a course name (up to 100 characters)" |
| Website URL | Required; must pass BR-3.4 | "Enter a public http or https URL" |
| Instructor email | Required; email rules from 2.1 | "Enter a valid email address" |

### 5.2 Rules

| ID | Rule |
|---|---|
| BR-5.1 | Any signed-in user can submit a request. Success shows "Request sent to Margins instructors". No email or notification is sent (FR-2.5). |
| BR-5.2 | `url_compare_key(url)`: lowercase the scheme and host, drop a default port (80 for http, 443 for https), drop the fragment, and drop trailing `/` characters from the path (all of them, so that the key is idempotent; dropping only one would change "/a//" again on a second pass; refined at U1 Code Generation). Query strings are kept. Idempotent. |
| BR-5.3 | A user cannot have two **open** requests with the same `url_compare_key`. The second attempt shows "You've already requested this course" and creates nothing. Different users may request the same course, and a user may request it again after the earlier request is resolved (Q13: B as written). |
| BR-5.4 | The "Requested courses" list shows open requests only, oldest first, to every instructor-flagged user: course name, URL, instructor email and date (US-2.6). |
| BR-5.5 | Any instructor-flagged user may create a course from, or dismiss, any open request. |
| BR-5.6 | "Create course" opens the course form prefilled with the request's name and website URL. Saving a valid course creates it (BR-3.1 to BR-3.5) and marks the request `created`, in one transaction. If the course form is invalid, the request stays `open`. |
| BR-5.7 | "Dismiss" marks the request `dismissed`. |
| BR-5.8 | `created` and `dismissed` are final. Acting on a resolved request shows "This request was already handled" and changes nothing. |
| BR-5.9 | Submitters see the status of their own requests (open, created, dismissed) on "My courses" (US-2.5). Students never see other users' requests. |

---

## 6. Course Structure and Scopes (C3)

### 6.1 Outline storage

| ID | Rule |
|---|---|
| BR-6.1 | The outline cannot be edited by hand (FR-3.6). The only writer is `replace_structure`, called by U2's site import (first import and Refresh). |
| BR-6.2 | `replace_structure(course_id, outline, before_remove)` validates the whole outline first. Duplicate lecture numbers, duplicate exam name keys, or any field outside the limits in `domain-entities.md` raise `ValidationFailed`, and nothing changes. |
| BR-6.3 | Exam ranges: `classify_exam_range(first, last)` sets `range_status`: both bounds with `first <= last` gives `complete` (range stored); neither bound gives `not_listed`; only one bound gives `incomplete`; `first > last` gives `unclear`. For every status except `complete` the exam is stored with **no range**, shown with the reason from `ExamRangeStatus`, and cannot be chosen as a scope. Sites often list exams without clear ranges. |
| BR-6.4 | Lectures are matched by **number** (Q14: A): a number in both the old and the new outline keeps its `Lecture.id` and gets the new date, title and topics; a new number is inserted; a number that disappeared is deleted. |
| BR-6.5 | Before any lecture is deleted, `before_remove(removed_lecture_ids)` is called inside the same transaction, so U2 can mark notes tagged to those lectures "Re-tag needed" and remove their tags (US-3.3). U1 has no tag table, so in U1 the hook defaults to doing nothing. |
| BR-6.6 | Exams are matched by `name_key` the same way: same key keeps its `Exam.id`, new keys are inserted, missing keys are deleted. |
| BR-6.7 | `outline = None` means "no schedule found": all lectures and exams are removed (calling `before_remove` first) and `outline_status` becomes `no_schedule` (FR-3.5). Otherwise `outline_status` becomes `imported`. `outline_updated_at` is set either way. |
| BR-6.8 | Replacing the structure with the same outline twice leaves the same lectures, exams and IDs (idempotent). |
| BR-6.9 | If U2's import fails, it does not call `replace_structure`, so the previous outline is kept (US-3.1). |

### 6.2 Outline display (US-3.5, U1 part)

| ID | Rule |
|---|---|
| BR-6.10 | The course page lists lectures by number with date (or "Date not listed"), title and topics; exams are listed with date and lecture range, or, when the range is not `complete`, with the short reason from BR-6.3 (for example "Lecture range incomplete on the course website") so students know why the exam can't be picked. U4's scope picker shows the same reason next to such exams. |
| BR-6.11 | `outline_status = no_schedule` shows "No lecture schedule was found on the course website" with a short explanation that guides are organized by topic and coverage reporting is off (FR-3.5). |
| BR-6.12 | `outline_status = not_imported` shows "The course outline will appear after the course website is imported" when the course has a website URL, and "This course has no website, so it has no lecture outline" when it has none. Both run the course without lectures. |
| BR-6.13 | Tagged-note counts, notes on lecture pages and "Not tied to a lecture" are added by U2; badges and upvote counts by U3. US-3.5 is fully accepted at CP3. |

### 6.3 Exam and custom ranges (Q15: A; FR-7.1)

| ID | Rule |
|---|---|
| BR-6.14 | `select_exam_lectures(lectures, exam)` returns the lectures whose number satisfies `first_lecture <= number <= last_lecture`, sorted by number. Numbers in the range that have no lecture are skipped. An exam with no range returns an empty list. |
| BR-6.15 | `lectures_for_scope(course_id, scope)`: `ExamScope` uses BR-6.14 on the course's lectures; `RangeScope(first, last)` uses the same inclusive rule. |
| BR-6.16 | An exam or range scope that selects no lectures, or a range with `first > last`, is rejected with "This range has no lectures". |
| BR-6.17 | `ExamScope` and `RangeScope` are allowed only when the course has a schedule; otherwise "This course has no lecture schedule; choose Whole course". `WholeCourseScope` is allowed only when the course has **no** schedule and returns an empty list, which tells U4 to organize by topic (FR-7.1, FR-3.5); otherwise "Choose an exam or a lecture range". Students in a scheduled course who want everything can choose a custom range from the first to the last lecture. |
| BR-6.18 | An `ExamScope` for an exam of another course is treated as not found (404). |

---

## 7. Permissions and Visibility (C1; NFR-7)

### 7.1 Permission matrix

"Member" means any role in that course. Course pages are checked with the role **in that course** only (US-2.4).

| Action | Signed out | Signed in, not a member | Student | Course instructor | Needs `is_instructor` |
|---|---|---|---|---|---|
| Sign-up, login pages | yes | redirect to My courses | redirect | redirect | no |
| My courses, join, submit course request | redirect to login | yes | yes | yes | no |
| Create course | redirect to login | 403 | 403 | 403 | **yes** (then allowed) |
| Requested courses list, create from request, dismiss | redirect to login | 403 | 403 | 403 | **yes** (then allowed) |
| Course page, outline, lecture pages | redirect to login | **404** | yes | yes | no |
| Poll a job of the course | redirect to login | **404** | yes | yes | no |
| Course settings, see join codes, regenerate codes | redirect to login | **404** | **403** | yes | no |

| ID | Rule |
|---|---|
| BR-7.1 | Signed-out users can reach only the sign-up and login pages (and static files). Every other URL redirects to `/login?next=<path>` (FR-1.4, US-1.2). |
| BR-7.2 | A signed-in user who opens a course they don't belong to gets 404 "Course not found", the same as a course that doesn't exist, so the page does not reveal that the course exists (Q12: A). |
| BR-7.3 | A student opening an instructor-only page of their own course gets 403 "Only course instructors can do this". |
| BR-7.4 | A user without the instructor flag who opens "Create course" or "Requested courses" gets 403 (US-1.3); the navigation does not show those links. |
| BR-7.5 | `can(action, role, is_instructor)` is one pure function that encodes the matrix above. Route dependencies use it, and services re-check it. Properties: a course instructor can do everything a student can; a non-member can do no course action; `is_instructor` adds only "create course" and the course-request actions. |
| BR-7.6 | A course role never grants anything in a different course (US-2.4, FR-2.4). |

### 7.2 Error mapping (C1)

| Exception | HTTP | What the user sees |
|---|---|---|
| Not signed in or session expired | 303 to `/login?next=...` | Login page |
| `NotFound` (including non-member course access) | 404 | "Course not found" or "Page not found" page with a link to My courses |
| `PermissionDenied` | 403 | Message from BR-7.3 or BR-7.4, with a link back |
| `ValidationFailed` | 422 | The same form, with field errors and the user's inputs kept. Includes the rule errors `EmailTaken` (BR-2.3), `CourseExists` (BR-3.2), duplicate request (BR-5.3) and "This request was already handled" (BR-5.8), which are subclasses |
| `JobAlreadyActive(job_id)` | 200 | The page shows the existing job's progress instead of starting a new one (BR-8.4) |
| `RetryLimitReached` | 409 | "This couldn't be saved because of a change made at the same moment. Please try again." Nothing was saved (BR-11.1) |
| Any other exception | 500 | "Something went wrong. Please try again." Details go to the server log only (no secrets, BR-2.11) |

---

## 8. Jobs and Progress (C15)

| ID | Rule |
|---|---|
| BR-8.1 | Allowed transitions: `queued -> running`, `running -> succeeded`, `running -> failed`, and `queued -> failed` (interrupted before starting). `succeeded` and `failed` are final; no transition leaves them. Any other transition raises an error. |
| BR-8.2 | Progress events can be added only while a job is `running`. Each event has a message of 1-200 chars and an optional step counter (`step`, `total` with `1 <= step <= total`). |
| BR-8.3 | `succeed` may set a `result_ref`; `fail` must set a user-facing `error_message` (max 300 chars, NFR-4) and may also set a `result_ref` *(changed by U5, BR-U5-12.3: `fail(job_id, message, result_ref=None)`, used for Analyze course's retry list)*. |
| BR-8.4 | For the exclusive kinds `site_import` and `course_analysis`, a course has at most one active job per kind. Asking for another raises `JobAlreadyActive` with the active job's ID, and the page shows that job (Q16: A). `source_processing` and `guide_generation` may run in parallel. |
| BR-8.5 | `JobRunner` opens its own database session, marks the job `running`, runs the work, and then marks it `succeeded`, or `failed` on any exception. It never lets an exception escape. A work function may raise `UserFacingError(message)` to choose the failure message; any other exception gives "Something went wrong. Please try again." and the details go to the server log. |
| BR-8.6 | On app startup, every `queued` or `running` job is marked `failed` with "This task was interrupted. Please try again." (Q17: A). Background tasks do not survive a restart. |
| BR-8.7 | Any member of the course can poll a job of that course (Q16: A). A job of another course, or of a course the user is not in, gives 404. |
| BR-8.8 | The status view shows the latest event message and, when known, the step counter, for example "Reading linked PDFs (3 of 8)..." (Q18: A). While the job is `queued` it shows "Waiting to start..." (a job waits when `JOB_MAX_WORKERS` jobs are already running; U1 NFR Design D1). Once `running`, before the first event, it shows "Starting...". |
| BR-8.9 | When the job is final, the partial stops polling and shows the outcome: success with a link to the result when there is one, or the error message with a retry hint. The full event list is available in a collapsed "Show all steps" section. |
| BR-8.10 | The page polls about every 1.5 seconds while the job is active (NFR-3 progress requirement). |

---

## 9. Safe Rendering (C1; FR-7.7, NFR-2)

| ID | Rule |
|---|---|
| BR-9.1 | Jinja2 autoescaping is on for every template. `\|safe` is never applied to user or model content. |
| BR-9.2 | `render_markdown(text)` uses markdown-it-py with raw HTML disabled. Any HTML in the input appears as escaped text, never as markup. Links are allowed only with `http`, `https` or `mailto` schemes. |
| BR-9.3 | Job event messages, course names, lecture titles and topics are plain text and are always escaped. |

---


## 10. Testable Properties (PBT-01)

Each property gives its category from the PBT-01 table. These become property-based test requirements in Code Generation (PBT-02 to PBT-08), next to example-based tests for every story scenario (PBT-10). Generators are listed so they can be shared (PBT-07).

### 10.1 C2 Accounts

| # | Property | Category | Target |
|---|---|---|---|
| P-2.1 | `normalize_email(normalize_email(s)) == normalize_email(s)` | Idempotence | BR-1.1 |
| P-2.2 | `normalize_email(s)` has no surrounding whitespace and equals its own lowercase form; addresses that differ only in case and surrounding spaces normalize to the same value | Invariant | BR-1.1, BR-2.3 |
| P-2.3 | `verify_password(p, hash_password(p))` is true, and `verify_password(q, hash_password(p))` is false for `q != p` (valid passwords only; low bcrypt cost and few examples in tests to keep them fast) | Round-trip | BR-2.2 |
| P-2.4 | A password is accepted exactly when its UTF-8 length is 8-72 bytes (checked against a direct byte-count oracle, including multi-byte characters) | Oracle | BR-2.1 |
| P-2.5 | `safe_next(url)` always returns a path starting with `/` and not with `//` or `/\`; a safe relative path is returned unchanged | Invariant | BR-2.12 |
| P-2.6 | Seeding the same valid file twice: the second run creates nothing, flags nothing, and leaves the users table unchanged | Idempotence | BR-2.17 |

### 10.2 C3 Courses and Membership

| # | Property | Category | Target |
|---|---|---|---|
| P-3.1 | `normalize_course_code` is idempotent; its output is uppercase with no leading, trailing or double spaces | Idempotence, Invariant | BR-1.2 |
| P-3.2 | `Term.parse(str(t)) == t` for every valid term | Round-trip | Term display |
| P-3.3 | `generate_join_code()` gives 8 characters, all from the alphabet | Invariant | BR-4.1 |
| P-3.4 | `normalize_join_code(format_join_code(c)) == c`; and for any code with random case changes, spaces and dashes inserted, normalizing gives the original code | Round-trip, Invariant | BR-1.3, BR-1.4 |
| P-3.5 | `resolve_join(existing, code_role)` gives `max(existing, code_role)` (none counted as lowest), and never a lower role than `existing` | Oracle, Invariant | BR-4.6, BR-4.7 |
| P-3.6 | `can(...)`: for every action, if a student may do it then a course instructor may too; a non-member may do no course action; flipping `is_instructor` changes only "create course" and the course-request actions | Invariant | BR-7.5 |
| P-3.7 | `check_public_url_syntax`: every accepted URL has scheme http or https, a host, and no credentials; every URL whose host is a private, loopback, link-local, multicast, reserved or unspecified IP literal (IPv4 or IPv6) is rejected; public IP literals and ordinary host names with http/https are accepted | Invariant | BR-3.4 |
| P-3.8 | `url_compare_key` is idempotent; URLs that differ only in scheme/host case, default port, fragment or one trailing slash get the same key | Idempotence, Invariant | BR-5.2 |
| P-3.9 | `select_exam_lectures(lectures, exam)` equals a brute-force filter-and-sort oracle; its output is sorted, has no duplicates, is a subset of the input, and contains every input lecture in the range; an exam with no range or `first > last` gives an empty list | Oracle, Invariant | BR-6.14, BR-6.16 |
| P-3.10 | Applying `select_exam_lectures` to its own output with the same exam gives the same output | Idempotence | BR-6.14 |
| P-3.11 | After `replace_structure(outline)`, the set of stored lecture numbers equals the outline's; every number present before and after keeps its `Lecture.id`; `before_remove` receives exactly the IDs of the numbers that disappeared | Invariant | BR-6.4, BR-6.5 |
| P-3.12 | Replacing with the same outline twice gives the same lectures, exams and IDs as replacing once | Idempotence | BR-6.8 |
| P-3.13 | `classify_exam_range(first, last)` gives `complete` exactly when both are set and `first <= last`, `not_listed` exactly when both are missing, `incomplete` exactly when one is missing, and `unclear` otherwise; an exam stored with any status but `complete` has no range | Invariant, Oracle | BR-6.3 |

### 10.3 C15 Jobs and Progress

| # | Property | Category | Target |
|---|---|---|---|
| P-15.1 | **Stateful test** (PBT-06): random sequences of create, start, add event, succeed, fail and startup recovery, run against `JobService` and a simple model of allowed transitions. After every command: the real and model statuses match; final statuses never change; events exist only for jobs that were running; there is at most one active job per (course, exclusive kind) | Invariant (stateful) | BR-8.1, BR-8.2, BR-8.4, BR-8.6 |
| P-15.2 | `JobRunner` with a work function that raises any exception always leaves the job `failed` with a non-empty user message and never re-raises | Invariant | BR-8.5 |
| P-15.3 | The status view's step text, when `step` and `total` are set, contains "(step of total)" and `1 <= step <= total` holds for every stored event | Invariant | BR-8.2, BR-8.8 |

### 10.4 C1 Web Shell and Auth

| # | Property | Category | Target |
|---|---|---|---|
| P-1.1 | For any input text containing HTML tags (generated, including `<script>`, event attributes and `javascript:` links), `render_markdown` output contains no unescaped tag from the input and no `javascript:` link | Invariant | BR-9.2 |
| P-1.2 | Session expiry: for any login time and current time, the session is valid exactly when `now - login_time < 7 days` (pure check function against a direct comparison) | Oracle | BR-2.9 |

### 10.5 Not property-tested

| Item | Rationale |
|---|---|
| Cookie signing and unsigning | Done by the web framework's session library, not U1 code; covered by example tests of login, logout and expiry |
| bcrypt itself | Third-party library; U1 only tests its own wrapper (P-2.3) |
| Page templates and HTMX partials | Presentation; covered by example-based route tests for each story scenario |
| Course request lifecycle | Three statuses with two final ones; fully covered by example tests of BR-5.3 to BR-5.8 |

### 10.6 Shared generators (PBT-07)

`tests/strategies.py` (reused by later units): valid and invalid emails (mixed case, surrounding spaces), display names, passwords by byte length (ASCII and multi-byte), course codes with irregular spacing, terms, join codes and messy join-code input, roles and actions, private and public IPv4/IPv6 literals and URLs, lecture lists with gaps in numbering, exams with and without valid ranges, extracted outlines, and job command sequences.

---

## 11. Concurrent Saves (U1 NFR Design D3)

| ID | Rule |
|---|---|
| BR-11.1 | When a save fails because a simultaneous request saved a conflicting unique value (join code, active exclusive job), the service rolls back the whole use case and runs it again. A use case runs **at most 3 times** in total. After the third failure it raises `RetryLimitReached`, nothing is saved, and the user sees "This couldn't be saved because of a change made at the same moment. Please try again." (409, business rules 7.2). A collision with a rule the user must fix (email taken, course already exists) is never rerun; it gives its normal message. |
