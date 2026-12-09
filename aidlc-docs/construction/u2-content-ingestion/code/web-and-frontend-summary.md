# U2 Content Ingestion: Web and Frontend Summary

**Stage**: CONSTRUCTION - Code Generation (U2), Step 18
**Driver**: Namra Shah
**Related**: [`business-logic-summary.md`](business-logic-summary.md), functional design [`frontend-components.md`](../functional-design/frontend-components.md)

---

## 1. Routes

| Method and path | Access | Template / response | Tests |
|---|---|---|---|
| `GET /courses/{id}/sources/new` | member | `sources/upload.html` | `tests/web/test_sources_web.py` |
| `POST /courses/{id}/sources/new` | member | 303 to processing; 422 with `sources/partials/upload_form.html` (HTMX) or the page | same |
| `GET /courses/{id}/sources/{sid}/processing` | uploader | `sources/processing.html`; HTMX polls `sources/partials/processing_status.html` | same |
| `GET/POST /courses/{id}/sources/{sid}/tags` | uploader; 404 without a schedule | `sources/tags.html`; POST 303 to the note | same |
| `POST /courses/{id}/sources/{sid}/anonymity` | uploader of a student note | 303 to the note | same |
| `GET/POST /courses/{id}/sources/{sid}/replace` | uploader | `sources/replace.html`; 422 with `replace_form.html` | same |
| `POST /courses/{id}/sources/{sid}/delete` | uploader | 303 to Notes (204 + `HX-Redirect` for HTMX) | same |
| `POST /courses/{id}/sources/{sid}/retry` | uploader or course instructor | 303 to the note | same |
| `GET /courses/{id}/sources/{sid}` | member | `sources/note.html` | same |
| `GET /courses/{id}/notes?filter=` | member | `sources/notes.html` (`instructor`, `untagged`, `lecture:<id>`) | same |
| `POST /courses/{id}/import` | course instructor | 303 to the course page; "already running" message when an import is active | `tests/web/test_import_web.py` |
| U1 `GET /courses/{id}`, `GET /courses/{id}/lectures/{lid}` | member | U1 templates plus U2 partials via page extensions | both files |

Permission errors use U1's handlers: 403 with "You can't do this with this note." and 404 "Note not found" (to `#flash` for HTMX).

## 2. Templates

| Template | Purpose |
|---|---|
| `sources/upload.html`, `partials/upload_form.html` | Upload form: file, title, name display (students; "Anonymous classmate" checked by default), instructor note (course instructors), `hx-indicator` "Uploading and reading your file..." |
| `sources/processing.html`, `partials/processing_status.html` | Live progress, then "Continue to lecture tags" or "Go to your note"; "Tag by hand now" while running |
| `sources/tags.html`, `partials/lecture_checkboxes.html` | Suggestion line ("Suggested: ..." or "No suggestion"), checkboxes with "Suggested" labels, Save tags / Leave untagged |
| `sources/note.html` | Header (kind badge, author label, lectures, dates, file name or website link), status, Retry indexing, Re-tag needed, owner actions in a `<details>`, text via `render_markdown` |
| `sources/replace.html`, `partials/replace_form.html` | Replace file |
| `sources/notes.html` | Notes page with a GET filter form |
| `partials/source_item.html`, `partials/source_list.html` | One list row; a list with an empty message |
| `partials/course_sections.html` | Course page: import status with U1's job partial, Last imported, Refresh; re-tag notice; "Not tied to a lecture" (or "Notes" without a schedule); "Course website" |
| `partials/lecture_sections.html` | Lecture page: instructor material, then notes |

U1 templates edited (reviewed by the U1 owner): `course.html` (a Notes column with per-lecture counts and the U2 sections, only when U2 context is present), `lecture.html` (U2 sections), `base.html` (Notes and Upload links in the course navigation), `static/app.css` (warning badge, list spacing, HTMX indicator).

## 3. `data-testid` Values

`upload-form`, `upload-form-file-input`, `upload-form-title-input`, `upload-form-anonymous-radio`, `upload-form-named-radio`, `upload-form-name-display`, `upload-form-instructor-note`, `upload-form-submit-button`, `file-error`; `processing-status`, `processing-status-message`, `processing-continue-link`, `processing-note-link`, `processing-tag-now-link`; `tag-form`, `tag-form-lectures`, `tag-form-lecture-{n}`, `tag-form-suggested-{n}`, `tag-form-suggestion`, `tag-form-save-button`, `tag-form-untag-button`; `note`, `note-title`, `note-author`, `note-updated`, `note-content`, `note-instructor-badge`, `note-website-badge`, `note-lecture-link`, `note-origin-link`, `note-pending`, `note-retry-form`, `note-retry-button`, `note-retag-needed`, `note-retag-link`, `note-owner-actions`, `note-edit-tags-link`, `note-name-form`, `note-name-anonymous-radio`, `note-name-named-radio`, `note-name-save-button`, `note-replace-link`, `note-delete-form`, `note-delete-button`; `replace-form`, `replace-form-file-input`, `replace-form-submit-button`; `notes-filter-form`, `notes-filter-select`, `notes-filter-button`, `notes-upload-link`, `notes-list`; `source-item`, `source-item-link-{id}`, `source-item-author`, `source-item-instructor-badge`, `source-item-retag-badge`, `source-item-lecture-link`, `source-item-status`; `course-import`, `course-import-last`, `course-refresh-form`, `course-refresh-button`, `course-retag-notice`, `course-retag-link`, `course-untagged`, `course-untagged-list`, `course-upload-link`, `course-notes-link`, `course-website-sources`, `course-website-list`, `lecture-count-{n}`; `lecture-material`, `lecture-notes`, `lecture-upload-link`; `course-nav-notes-link`, `course-nav-upload-link`.

## 4. HTMX Behavior

- Upload and replace forms post with `hx-post` and `hx-encoding="multipart/form-data"`; a 422 swaps the form partial (U1 D5), and `hx-disabled-elt` disables the button while the file is read.
- The processing view polls itself every 1.5 s while the job runs and stops when final; the course and note pages reuse U1's job-status partial.
- Delete uses `hx-confirm` "Delete this note? This can't be undone." and still works as a plain POST form without JavaScript.

## 5. Design Decisions Made in Steps 14-17

| # | Decision | Why |
|---|---|---|
| WD1 | U2 adds to U1's pages through `app.state.page_extensions` and `page_extensions(...)` in `app/web/deps.py`; U1 templates include U2 partials only when U2 context is present (`course_sources is defined`, `lecture_sources is defined`) | Keeps U1 free of U2 imports (consistency check r2) |
| WD2 | `app/sources/wiring.py` installs U2 (model client, fetcher factory, course-created hook, page extensions, routers) and its startup step; `app/factory.py` calls it | One composition-root line in U1 (r3) |
| WD3 | `create_app(..., model_client=None, fetcher_factory=None)`; the shared web fixture passes `FakeModelClient` and an empty `FakeInternet` | No network or live model in any test (r1) |
| WD4 | The CP1 test switches off U2's course-created hook and passes the U2 fakes; CP1 checks U1 alone and starts its own import job | CP1 collided with the automatic import (one active import per course); CP2 covers the automatic import |
| WD5 | Refresh while an import is running shows "An import of the course website is already running." on the course page (flash) instead of U1's bare job partial | A plain POST would otherwise render a fragment as a page |
| WD6 | The processing view has its own small partial (job message plus the next-step links) instead of U1's job partial | FD Q16 asks for "Continue to lecture tags" when processing finishes |
| WD7 | Upload file bodies are read with a 5 MB + 1 byte limit after Starlette has received the form | Starlette parses multipart bodies before the route runs; acceptable for the local demo (Security Baseline off) |

## 6. Test Results (after Step 17)

`uv run pytest -q tests/web`: 106 passed (83 U1 + 23 U2). U2 web tests cover every route above, the anonymity scan across all U2 pages and partials as another student, permissions (non-member 404, non-uploader 403, student 403 on Refresh, instructor retry), the HTMX 422 partials, GET routes never writing, and timing (U2 pages under 1 s with 60 tagged notes; a 300-page PDF upload under 5 s).
