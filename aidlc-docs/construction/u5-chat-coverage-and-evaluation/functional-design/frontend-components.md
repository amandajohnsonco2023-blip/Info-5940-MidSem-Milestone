# U5 Chat, Coverage and Evaluation: Frontend Components

**Stage**: CONSTRUCTION - Functional Design (unit U5)

Server-rendered Jinja2 templates with HTMX, using U1's base layout and Pico.css (no frontend build, TechnicalEnvironment.md section 2). Templates live in `app/templates/chat/` and `app/templates/coverage/`.

---

## 1. Chat Page (`chat/index.html`)

Reached from a "Chat" link in the course navigation (`base.html`), shown to every course member (BR-U5-1.1).

| Component | Template | Content and behavior |
|---|---|---|
| Thread list | `chat/partials/thread_list.html` | "New conversation" button (link to `/chat/new`); the viewer's own threads, newest activity first, each with its title and relative date; the open thread is highlighted (`aria-current`) (BR-U5-6.2) |
| Conversation | `chat/partials/conversation.html` | Exchanges in order. A question shows as the user's text. An answer shows its rendered body and, for `cited` and `partly_covered`, the source list (component below). `partly_covered` shows the "Not covered by the course materials: ..." line as a separate muted note. `not_covered` shows the fixed message in a muted box. Empty conversation: "Ask a question about this course. Answers come only from your class's notes, instructor material and the course website." |
| Source list | `chat/partials/sources.html` | Numbered rows matching the `[n]` markers: label from `present_source`, U3's `trust/partials/trust_badges.html`, link to the note page or website page; "(removed note)" without a link (BR-U5-3.5, 3.6). Reuses the guide citation styles (`guides/partials/citations.html` classes) |
| Question form | `chat/partials/ask_form.html` | `<textarea name="question" maxlength="1000" required>` with a live character count; hidden `thread_id`; "Ask" button. `hx-post="/courses/{id}/chat/ask"`, `hx-target` the conversation, `hx-swap="beforeend"`, `hx-indicator` a "Searching your class's notes..." spinner; `hx-disabled-elt` disables the form while waiting (BR-U5-1.2) |
| Error box | `chat/partials/error.html` | Retryable message (`CHAT_RETRY`) with a "Retry" button that re-submits the same form; validation messages (`QUESTION_EMPTY`, `QUESTION_TOO_LONG`) under the textarea. The textarea keeps its text (`hx-swap-oob` updates only the error area) |

**Interaction**
1. The user types and presses Ask. The button is disabled and the spinner shows.
2. Success: the new question and answer are appended, the textarea is cleared, the thread list is refreshed out of band (a new thread appears at the top with its title), and `thread_id` is set to the thread.
3. Failure: the error box shows with Retry; nothing is appended; the textarea keeps the question.

**Accessibility**: the conversation region is `aria-live="polite"`; citation markers are links to `#source-{message}-{n}` anchors in the source list; the spinner has visible text.

## 2. Coverage Page (`coverage/index.html`)

Reached from a "Coverage" link in the course navigation (`base.html`), shown only to course instructors (BR-U5-8.1).

| Component | Template | Content and behavior |
|---|---|---|
| Coverage table | `coverage/partials/table.html` | Columns: Lecture (number and title, links to U1's lecture page), Date, Notes (tagged), Endorsed, Instructor material (Yes / No), Open disagreements, Resolved disagreements, Status. Status shows "Missing", "Thin" or "Covered" as a text label (not only a color). Non-zero disagreement counts link to `/courses/{id}/conflicts?lecture={id}&status=open|resolved` (BR-U5-8.4) |
| Table notes | same partial | Untagged-notes line and unassigned-disagreements line, each shown only when non-zero (BR-U5-8.7); the thin threshold in a caption: "Thin = fewer than 2 tagged notes." |
| No-schedule state | `coverage/partials/no_schedule.html` | U4's no-schedule message instead of the table; no Analyze button (BR-U5-8.6, BR-U5-11.2) |
| Analysis panel | `coverage/partials/analysis.html` | "Analyze course" button (`hx-post`), explanation "Finds disagreements between sources lecture by lecture, without making a guide." While a job runs: U1's job progress partial polled every 1-2 seconds with the latest events. After success: `ANALYSIS_DONE` line and the time it ran; the table reloads. After failure: `ANALYSIS_STOPPED` message, the list of lectures not analyzed, and "Retry the remaining lectures" (`retry_job_id` hidden field) (BR-U5-11, 12) |
| Endorsement candidates | `coverage/partials/candidates.html` | Heading "Notes worth reviewing"; up to 10 rows: title link, author label, trust badges, "Endorse" button (`hx-post` to the candidate endorse route, `hx-target` the whole candidates partial, `hx-swap="outerHTML"`). Empty: `NO_CANDIDATES` (BR-U5-9) |

## 3. Routes Used by the Pages

| Route | Method | Who | Returns |
|---|---|---|---|
| `/courses/{id}/chat` | GET | Members | Chat page with the most recent own thread |
| `/courses/{id}/chat/new` | GET | Members | Chat page with an empty conversation |
| `/courses/{id}/chat/threads/{thread_id}` | GET | Thread owner (else 404) | Chat page with that thread |
| `/courses/{id}/chat/ask` | POST (HTMX) | Members; thread owner for an existing thread | New exchange partial plus out-of-band thread list; or error partial |
| `/courses/{id}/coverage` | GET | Course instructors | Coverage page |
| `/courses/{id}/coverage/candidates/{source_id}/endorse` | POST (HTMX) | Course instructors | Candidates partial |
| `/courses/{id}/coverage/analyze` | POST (HTMX) | Course instructors | Analysis panel with progress |
| `/courses/{id}/coverage/analysis/{job_id}/status` | GET (HTMX polling) | Course instructors | Progress partial; on completion triggers a table reload |
| `/courses/{id}/conflicts?lecture=...&status=...` | GET | Course instructors | U3's Disagreements page (link target only) |

## 4. Form Validation

| Field | Rule | Message |
|---|---|---|
| `question` | Trimmed, 1-1,000 characters (also `maxlength` in HTML) | `QUESTION_EMPTY`, `QUESTION_TOO_LONG` |
| `thread_id` | Optional int; must be the viewer's thread in this course | 404 |
| `retry_job_id` | Optional int; a failed `course_analysis` job of this course | 404 |
