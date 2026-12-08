# U2 Content Ingestion: Frontend Components

**Stage**: CONSTRUCTION - Functional Design (U2)
**Driver**: Namra Shah
**Related**: [`business-rules.md`](business-rules.md), [`business-logic-model.md`](business-logic-model.md); U1 [`frontend-components.md`](../../u1-platform-and-access/functional-design/frontend-components.md)

Pages follow U1's conventions: server-rendered Jinja2 templates with HTMX, "props" are template context variables, every form is a normal `method="post"` form that also uses `hx-post` (U1 NFR Design D5), errors appear next to the field as text, controls are keyboard-reachable, and badges carry text, not color alone (NFR-6). Every source shown on any page comes from `present_source` (`PublicSource` / `PublicSourceDetail`); templates never receive a raw `Source` (NFR-7). U2 templates live in `app/templates/sources/` and `app/templates/ingestion/`.

The course sub-navigation (U1 `base.html`) gains a **Notes** link (Q29: A) and an **Upload** link.

---

## 1. Shared Partials

| Partial | Context | Behavior |
|---|---|---|
| `sources/partials/source_item.html` | `PublicSource` | One list row: title (link to the note page); kind badge for instructor material ("Instructor material"); author label; lecture tags as "L5, L6" links (or "Not tied to a lecture"); "Last updated <date>"; status text when not indexed ("Indexing..." or "Indexing pending"); "Re-tag needed" badge when `retag_needed` (uploader only, BR-U2-6.5). U3 adds badges and upvote counts here later |
| `sources/partials/source_list.html` | `sources`, `empty_message` | List of `source_item`s or the empty message |
| `sources/partials/lecture_checkboxes.html` | `lectures`, `checked_ids`, `suggested_ids` | One checkbox per lecture, "L<n>: <title> (<date or Date not listed>)"; suggested lectures are pre-checked and marked "Suggested" |
| U1 `partials/job_status.html` | `JobStatusView` | Reused for upload processing and site import progress (BR-8.8 to BR-8.10) |

---

## 2. Course Page Additions (`GET /courses/{course_id}`; US-3.5, US-3.4, Q8, Q27, Q28)

U1's course page gains these sections; U1 reserved space for them (U1 BR-6.13).

| Section | Shown to | Context | Behavior |
|---|---|---|---|
| Import status | every member while a `site_import` job is active; course instructors always | `import_job: JobStatusView?`, `outline_updated_at`, `last_import_outcome` | Active: the job-status partial with live progress (BR-U2-15.6). Course instructors also see "Last imported <date>", the latest outcome (summary with skipped counts, or the failure message) and a **Refresh** button (`POST /courses/{id}/import`), shown only when the course has a website URL. Refresh while a job is active shows "An import of the course website is already running." and that job's progress (WD5) |
| Re-tag notice | the uploader, when `count_retag_needed > 0` | `retag_count` | "N of your notes need new lecture tags" with a link to the Notes page |
| Lecture list counts | every member | `counts: dict[lecture_id, LectureNoteCounts]` | Next to each lecture: "3 notes · 1 instructor material" or "No notes yet" (BR-U2-15.1) |
| Not tied to a lecture | every member, when the course has a schedule | `untagged: list[PublicSource]` | `source_list` with empty message "Every note is tied to a lecture." (US-3.5) |
| All notes (no-schedule course) | every member, when the course has no schedule | `untagged` | The same list titled "Notes", since no lectures exist (US-3.4) |
| Course website | every member, when website sources exist | `website_sources: list[PublicSource]` | Separate section, "Course website", listing each page or PDF by title with "Course website: <page or file>" (Q8: A); never tagged or counted |

---

## 3. Upload Flow (US-4.1, US-4.7, US-4.2, US-4.3; Q3, Q4, Q16)

### 3.1 Upload form: `GET/POST /courses/{course_id}/sources/new` (member)

| Field | Shown to | Rules |
|---|---|---|
| File | everyone | `accept=".md,.txt,.pdf"`; server checks BR-U2-1.2 to 1.5 |
| Title | everyone | Required, max 200 (BR-U2-1.1) |
| Name display | students only | Radio group, **"Anonymous classmate" selected by default** (Q3: B), and "Show my name (<display name>)". Hint: "Course instructors always see your name." |
| Instructor note | course instructors only | Text, no field: "This will be saved as Instructor material and shown with your name." (Q3, Q4: A) |

- Context: `course_ctx`, `form`, `errors`, `is_instructor`.
- Success: 303 (or `HX-Redirect`) to the processing view. Errors: 422 with the form partial and the messages from business rules sections 1 and 3.1; the title and name choice are kept (the file must be chosen again).

### 3.2 Processing view: `GET /courses/{course_id}/sources/{source_id}/processing` (uploader)

| Context | Behavior |
|---|---|
| `source: PublicSource`, `job: JobStatusView`, `has_schedule` | Shows the note title and the job-status partial with "Reading file...", "Indexing N passages...", "Suggesting a lecture..." (Q16: A). A **"Tag by hand now"** link to the tag step is always visible when the course has a schedule. When the job succeeds the partial shows **"Continue to lecture tags"** (schedule) or **"Go to your note"** (no schedule, US-3.4). When it fails it shows the BR-U2-4.4 message with "Go to your note" (tags can still be set) |

### 3.3 Tag step: `GET/POST /courses/{course_id}/sources/{source_id}/tags` (uploader; course has a schedule)

| Context | Behavior |
|---|---|
| `source`, `lectures`, `checked_ids` (current tags), `suggested_ids` | Heading "Which lectures does this note cover?". Suggestion line: "Suggested: L5 Linked Data, L6 Trees" or "No suggestion". `lecture_checkboxes`. Buttons **Save tags** and **Leave untagged**. The same page is used later to edit tags (FR-4.3). Saving clears "Re-tag needed" (BR-U2-6.4) and redirects to the note page with "Tags saved". In a no-schedule course this route gives 404 |

---

## 4. Notes Page: `GET /courses/{course_id}/notes` (member; US-4.4, Q29)

| Context | Behavior |
|---|---|
| `sources: list[PublicSource]`, `filter`, `lectures` | All student notes and instructor material, newest first (BR-U2-15.3). Filter control (a GET form, works without JavaScript): "All", "Instructor material", "Not tied to a lecture", or one lecture (select). An "Upload a note" button. Empty states: "No notes yet. Be the first to upload one." and, for a filter, "No notes match this filter." |

---

## 5. Note Page: `GET /courses/{course_id}/sources/{source_id}` (member; US-4.4)

| Area | Shown to | Behavior |
|---|---|---|
| Header | everyone | Title; kind badge; author label (BR-U2-10); lecture tags as links (or "Not tied to a lecture"); "Uploaded <date>" and "Last updated <date>"; file name (uploads) or "Course website: <page or file>" with a link to `origin_url` (website sources, opens the public site) |
| Status | everyone, when not indexed | "Indexing..." with the job-status partial, or "Indexing pending: this note isn't searchable yet." |
| Retry indexing | uploader or course instructor, when `pending` | `POST .../retry` button (Q13: A); shows the job-status partial |
| Re-tag needed | uploader only | Badge plus "The course schedule changed and this note lost its lectures." with a link to the tag step |
| Owner actions | uploader only (BR-U2-2.1) | **Edit tags** (link to 3.3; not shown for no-schedule courses or website sources); **Name display** (students' notes only: a two-option form posting to `.../anonymity`); **Replace file** (link to 6); **Delete** (`POST .../delete` with an `hx-confirm` prompt "Delete this note? This can't be undone.") |
| Content | everyone | `source.text` rendered with `render_markdown` (raw HTML off) (BR-U2-15.7) |

A source of another course, or a non-member, gives 404 (U1 BR-7).

---

## 6. Replace Form: `GET/POST /courses/{course_id}/sources/{source_id}/replace` (uploader; US-4.6)

| Context | Behavior |
|---|---|
| `source`, `errors` | Single file field ("Upload a new version"), with the hint "Title, lecture tags and name display stay the same." Validation errors: 422 with the BR-U2-1/3.1 message, old version unchanged. Success: redirect to the note page, which shows the replace job's progress; the old content stays visible until the job succeeds. Failure: the job shows the BR-U2-7.4 message |

---

## 7. Lecture Page Additions (`GET /courses/{course_id}/lectures/{lecture_id}`; US-3.5)

| Section | Context | Behavior |
|---|---|---|
| Instructor material | `material: list[PublicSource]` | Tagged professor material, newest first (BR-U2-15.4) |
| Notes | `notes: list[PublicSource]` | Tagged student notes, newest first. Empty: "No notes for this lecture yet." with an "Upload a note" link |

---

## 8. Routes Summary

| Method and path | Access | Service call |
|---|---|---|
| `GET/POST /courses/{id}/sources/new` | member | `SourceService.upload` |
| `GET /courses/{id}/sources/{sid}/processing` | uploader | `get_source`, U1 `get_status` |
| `GET/POST /courses/{id}/sources/{sid}/tags` | uploader | `set_lecture_tags` |
| `POST /courses/{id}/sources/{sid}/anonymity` | uploader (student note) | `set_anonymity` |
| `GET/POST /courses/{id}/sources/{sid}/replace` | uploader | `replace_file` |
| `POST /courses/{id}/sources/{sid}/delete` | uploader | `delete` |
| `POST /courses/{id}/sources/{sid}/retry` | uploader or course instructor | `IngestionService.retry_indexing` |
| `GET /courses/{id}/sources/{sid}` | member | `get_source` |
| `GET /courses/{id}/notes` | member | `list_sources` |
| `POST /courses/{id}/import` | course instructor | `SiteImportService.start_import` |
| U1 `GET /courses/{id}`, `GET /courses/{id}/lectures/{lid}` | member | plus U2 reads (business logic model section 10) |
| U1 `GET /courses/{id}/jobs/{job_id}/status` | member | U1 job-status polling, reused |
