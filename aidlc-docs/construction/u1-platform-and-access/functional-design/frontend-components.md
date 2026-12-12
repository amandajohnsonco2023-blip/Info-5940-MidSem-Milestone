# U1 Platform and Access: Frontend Components

**Stage**: CONSTRUCTION - Functional Design (U1)
**Related**: [`business-rules.md`](business-rules.md), [`business-logic-model.md`](business-logic-model.md)

Pages are server-rendered Jinja2 templates with HTMX for partial updates (NFR-6). There is no client-side state beyond what HTMX swaps; "props" below are the template context variables. Every form field has a visible label, errors are shown next to the field as text (not color alone), and every control is keyboard-reachable (NFR-6).

**Forms (U1 NFR Design D5):** every form is a normal `method="post"` form with an `action`, so it works without JavaScript, and also has `hx-post`, `hx-target="this"` and `hx-swap="outerHTML"`. Each form lives in its own partial (for example `partials/signup_form.html`) included by its page. A validation error returns 422 with the form partial (HTMX) or the whole page (no JavaScript); `base.html` configures HTMX to swap 422 responses. Success redirects use 303 (normal) or 204 plus `HX-Redirect` (HTMX).

---

## 1. Layout and Shared Partials

| Template | Context | Behavior |
|---|---|---|
| `base.html` | `user?`, `flash_messages`, `course_ctx?` | Header with "Margins", "My courses" and Log out (POST form) when signed in; "Create course" and "Requested courses" only when `user.is_instructor` (BR-7.4). Course pages add a course sub-navigation (Outline; Settings only for course instructors). *(Changed by later units: the built row is Outline, Notes, Guides, Chat, Upload, then Coverage and Settings for course instructors only (U2, U4, U5); the current page's link has `aria-current="page"` (UI polish, 2026-12-11).)* Flash messages set before a redirect wait in the signed session cookie and are removed when the next full page shows them (Code Generation note, 2026-12-04). |
| `partials/flash.html` | `messages` | Success and info messages, `role="status"`, shown inside the `#flash` area of `base.html` (`aria-live="polite"`) |
| `partials/error_message.html` | `message` | 403, 404, 409 or 500 message for HTMX requests, swapped into `#flash` with `HX-Retarget` and `HX-Reswap` (U1 NFR Design S3) |
| `partials/form_field.html` | `field`, `value`, `error?` | Label, input, error text linked with `aria-describedby`; keeps the user's input (except passwords) |
| `partials/job_status.html` | `JobStatusView`, `course_id` | See section 5 |
| `errors/404.html`, `errors/403.html`, `errors/500.html` | `message` | Messages from business rules 7.2, with a link to "My courses" |

---

## 2. Account Pages

| Page | Route | Context | Form and validation | Result |
|---|---|---|---|---|
| Sign up | `GET/POST /signup` | `form`, `errors` | Email (type email, max 254), display name (max 50), password (min 8; server checks 8-72 bytes, BR-2.1) | Success: signed in, redirect `/courses`. Errors: 422 with field messages; "An account with this email already exists" (BR-2.3) |
| Log in | `GET/POST /login?next=` | `form`, `error?`, `next` | Email, password | Success: redirect `safe_next(next)` (BR-2.12). Failure: "Email or password is incorrect" (BR-2.6) |
| Log out | `POST /logout` | none | Button in the header | Clear cookie, redirect `/login` |

Signed-in users who open `/signup` or `/login` are redirected to `/courses`. `GET /` redirects to `/courses`.

---

## 3. Course Pages

| Page | Route | Access | Context | Behavior |
|---|---|---|---|---|
| My courses | `GET /courses` | signed in | `courses: list[CourseWithRole]`, `my_requests`, `user` | Course cards with name, code, term and role label (US-1.2); "Join a course" form; "Request a course" link; "My course requests" table with status (BR-5.9). Empty state: "You're not in any courses yet. Enter a join code from your instructor." |
| Join | `POST /join` (form on My courses; `GET /join` shows it alone) | signed in | `form`, `error?` | One code field (up to 20 chars, any case, spaces or dashes allowed). Outcomes from BR-4.6, then redirect to the course page; no match: "That code doesn't match any course" |
| Create course | `GET/POST /courses/new[?request_id=]` | `is_instructor` | `form`, `errors`, `seasons`, `years`, `request?` | Name, code, term (season select plus year select: current and next year), website URL (optional). Prefilled from a request when `request_id` is given (BR-5.6). Errors per business rules 3.1, including the duplicate message (BR-3.2) |
| Course page (outline) | `GET /courses/{course_id}` | member | `course_ctx`, `outline: CourseOutline` | Lecture list: number, date or "Date not listed", title, topics; each lecture links to its page. Exam list with dates and ranges; an exam whose range is not `complete` shows its short reason instead, for example "Lecture range incomplete on the course website" (BR-6.10). Empty states BR-6.11 and BR-6.12. Area reserved for tagged-note counts (U2) and "Not tied to a lecture" (U2) |
| Lecture page | `GET /courses/{course_id}/lectures/{lecture_id}` | member | `course_ctx`, `lecture`, `prev_id?`, `next_id?` | Number, date, title, topics; previous and next links. Sections for tagged notes and professor material are added by U2, badges and upvotes by U3. A lecture of another course gives 404 |
| Course settings | `GET /courses/{course_id}/settings` | course instructor | `course_ctx`, both codes formatted | Two code cards (student, instructor), each with the code, a copy button, the role it grants ("Students who enter this code join as students." / "TAs who enter this code become course instructors of this course only.") and a Regenerate button |
| Regenerate code | `POST /courses/{course_id}/join-codes/{kind}/regenerate` | course instructor | `kind`, new code | HTMX request with a confirm prompt ("The old code will stop working."); swaps only that code card |

---

## 4. Course Request Pages

| Page | Route | Access | Context | Behavior |
|---|---|---|---|---|
| Request a course | `GET/POST /course-requests/new` | signed in | `form`, `errors` | Course name, website URL, instructor email (business rules 5.1). Success: flash "Request sent to Margins instructors", redirect `/courses`. Duplicate: "You've already requested this course" (BR-5.3) |
| Requested courses | `GET /course-requests` | `is_instructor` | `requests` (open, oldest first) | Table: course name, URL (as text, not a link the server fetches), instructor email, date; "Create course" link (to `/courses/new?request_id=`) and "Dismiss" button per row. Empty state: "No open course requests." |
| Dismiss | `POST /course-requests/{request_id}/dismiss` | `is_instructor` | none | HTMX: removes the row and shows "Request dismissed". Already handled: "This request was already handled" (BR-5.8) |

---

## 5. Job-Status Partial (C15)

| Item | Detail |
|---|---|
| Route | `GET /courses/{course_id}/jobs/{job_id}` (member of the course; else 404, BR-8.7) |
| Context | `JobStatusView`: `status`, `latest_message`, `step`, `total`, `events`, `error_message`, `result_ref`, `is_final` |
| While active | Shows a progress indicator and the latest message with the step counter, for example "Reading linked PDFs (3 of 8)..."; "Waiting to start..." while the job is queued, and "Starting..." once it is running but has no event yet (BR-8.8). The element has `hx-get` to the same route with `hx-trigger="every 1.5s"` and `hx-swap="outerHTML"` (BR-8.10). The message area is an `aria-live="polite"` region |
| When final | The returned partial has no polling trigger, so polling stops. Success: "Done" and a link to the result when `result_ref` is set. Failure: the error message and a "Try again" hint (NFR-4). A collapsed `<details>` "Show all steps" lists every event (BR-8.9) |
| Used by | U2 (site import, source processing), U4 (guide generation), U5 (course analysis). Each feature page embeds the partial after starting a job, or after `JobAlreadyActive` (BR-8.4) |
| Escaping | All messages are plain text, always escaped (BR-9.3) |

---

## 6. Navigation Flows

1. **New student (key journey start):** `/signup` -> `/courses` (empty state) -> enter join code -> `/courses/{id}` outline -> lecture page.
2. **Seeded instructor:** `/login` -> `/courses` -> "Create course" -> course page -> Settings -> share the student code (and instructor code with TAs).
3. **TA:** `/signup` -> join with the instructor code -> course page with Settings visible.
4. **Course request:** student `/course-requests/new` -> `/courses` shows "open"; instructor `/course-requests` -> "Create course" (prefilled) -> request becomes "created" in the student's list; or "Dismiss" -> "dismissed".
5. **Signed out:** any page -> `/login?next=<path>` -> back to that page after login.

---

## 7. Form Validation Summary

Server-side validation is the source of truth (Pydantic forms, BR rules). HTML attributes (`required`, `maxlength`, `type="email"`, `minlength="8"`) are only a convenience and never replace the server checks.

| Form | Fields and limits | Rules |
|---|---|---|
| `SignUpForm` | email <= 254, display name 1-50, password 8-72 bytes | BR-1.1, BR-2.1, BR-2.3 |
| `LoginForm` | email, password (non-empty) | BR-2.6 |
| `CourseForm` | name 1-100, code 1-20, season, year 2020-2100, website URL optional <= 2048 | BR-1.2, BR-3.2, BR-3.4 |
| `JoinForm` | code <= 20 before normalization | BR-1.3, BR-4.5 |
| `CourseRequestForm` | course name 1-100, website URL required, instructor email | BR-3.4, BR-5.2, BR-5.3 |
