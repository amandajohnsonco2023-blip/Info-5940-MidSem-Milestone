# U2 Content Ingestion: Functional Design Plan

**Stage**: CONSTRUCTION - Functional Design (unit U2)
**Unit**: U2 Content Ingestion (C5 Sources, C6 Ingestion Pipeline, C4 Course Site Import, C9 Model Client)
**Owner (driver)**: Namra Shah. U2 is unit 2 of 5 in the sequential build order (U1 → U2 → U3 → U4 → U5).
**Stories**: US-3.1, US-3.4, US-4.1, US-4.2, US-4.3, US-4.4, US-4.7 (Must); US-3.2, US-3.3, US-4.5, US-4.6 (Should). U2 also completes the U2 part of US-2.1 (automatic website import on course creation) and of US-3.5 (tagged-note counts, notes on lecture pages, "Not tied to a lecture").
**Checkpoint**: CP2 Content (see `unit-of-work-dependency.md` section 3)
**Owned tables**: `Source` (its `weight` column is written only by U3's `WeightService`), `SourceLectureTag`, `Passage`
**Inputs**: `unit-of-work.md` (U2 section), `unit-of-work-story-map.md`, `unit-of-work-dependency.md`, `components.md` and `component-methods.md` (C4, C5, C6, C9), `services.md`, `requirements.md` (FR-3, FR-4, NFR-2, NFR-4, NFR-5, NFR-7, A1, A4, D10), `stories.md`, U1 `business-rules.md` section 6 and U1 `code-summary.md` section 9
**Extensions**: Property-Based Testing enabled (full, PBT-01 to PBT-10). Security Baseline and Resiliency Baseline disabled.
**Demo and test sites (from the U2 planning discussion, see `audit.md`)**: CS 2110 Fall 2026 (`https://www.cs.cornell.edu/courses/cs2110/2026fa/`, numbered and dated lecture table, a page per lecture, same-site slide PDFs) and CS 3780 Fall 2026 (`https://www.cs.cornell.edu/courses/cs3780/2026fa/`, no schedule). Neither lists exam lecture ranges.

---

## Part A: Plan Steps

- [x] Step 1: Analyze unit context (unit definition, story map, component methods, requirements, U1 interfaces)
- [x] Step 2: Create this plan
- [x] Step 3: Generate questions (Part C below)
- [x] Step 4: Store plan
- [x] Step 5: Collect answers and analyze for ambiguity (follow-up questions if needed) - 29 answers collected 2026-12-08; 2 follow-ups answered in `u2-content-ingestion-functional-design-clarification-questions.md`
- [x] Step 6: Generate artifacts in `aidlc-docs/construction/u2-content-ingestion/functional-design/`
  - [x] `domain-entities.md`: `Source`, `SourceLectureTag`, `Passage`; enums (`SourceKind`, `IndexingStatus`); value types (`FetchedDocument`, `ExtractedOutline`, `Chunk`, `PublicSource`, `PublicSourceDetail`, `LectureSuggestion`); model-client message types
  - [x] `business-rules.md`: upload validation, parsing, chunking, indexing status, lecture suggestion, tagging, anonymity presenter, professor material, delete and replace, safe-fetch and crawl rules, outline and exam extraction, no-schedule rule, refresh and re-tag, duplicate handling (A4), auto-import on course creation, error messages
  - [x] `business-logic-model.md`: flows for upload and processing, tagging, anonymity change, delete, replace, site import (fetch, crawl, extract, store), refresh, auto-import, model-client calls
  - [x] `frontend-components.md`: upload form, tag step, note list and note page, lecture-page note lists and counts, "Not tied to a lecture", course-page import progress and refresh, no-schedule message, "Re-tag needed" badge
  - [x] "Testable Properties" section (PBT-01; in `business-rules.md`) covering every U2 component, with a category per property, or an explicit "No PBT properties identified" with rationale
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval - approved 2026-12-08 by Namra Shah
- [x] Step 9: Record approval; update `aidlc-state.md`

---

## Part B: Already Decided (not asked again)

These come from approved documents. Change them only through the workflow.

| Decision | Source |
|---|---|
| Upload types `.md`, `.txt`, text-based `.pdf`; 5 MB cap; title 1-200 characters | FR-4.1, US-4.1 |
| Only course instructors (professors and TAs) can upload professor material; students never see the option | FR-4.2, US-4.7 |
| Tagging is optional; a note can have several lectures; untagged notes are searchable but don't count toward coverage | FR-4.3, FR-4.4, US-4.2 |
| Anonymous notes show "Anonymous classmate" to students; course instructors always see the real name; `present_source` is the only place names are exposed | FR-4.5, NFR-7, AD-13 |
| Embedding fails → note saved as "Indexing pending" and excluded from search | US-4.1 |
| Replace keeps the source ID, ratings and endorsement; a failed replacement leaves the old version | FR-4.6, US-4.6 |
| Safe fetching: http/https only; private, loopback and link-local addresses refused after DNS resolution and on redirects; timeouts and size caps | FR-3.2, C4 |
| Crawl the entered page plus same-site pages one level deep, with a page cap; download linked PDFs | FR-3.1 |
| The outline is never edited by hand and never inferred from notes; `replace_structure` is the only writer; lectures matched by number on refresh | FR-3.6, BR-6.1 to BR-6.9 |
| Exam ranges are classified by U1's `classify_exam_range` (`complete`, `not_listed`, `incomplete`, `unclear`) | BR-6.3 |
| Website sources rank like ordinary notes and are cited as "Course website: <page or file>" | FR-3.7 |
| Only course instructors can Refresh; the site is never re-fetched automatically | FR-3.4, US-3.3 |
| Every model call goes through `ModelClient`; model IDs come from settings (`gemini-3.5-flash-lite`, `gemini-embedding-001`) | C9, D10 |
| Website and note text are passed to the model as content, never as instructions | NFR-2 |
| `Source.weight` stays at its default in U2; U3 writes it | unit-of-work.md |

---

## Part C: Questions

Put the letter after each `[Answer]:` tag, followed by a short reason (for example "A — keeps citations stable for U4"). Choose X and describe your own answer if no option fits. Options marked (Recommended) are the AI's suggestion, not a default.

### Sources and Upload (C5)

## Question 1
Can two notes in the same course have the same title?

A) Yes, titles don't need to be unique; the note page and citations also show the uploader label and upload date to tell them apart (Recommended: students often name notes "Lecture 5")

B) No, a title must be unique within the course (case-insensitive); the upload is refused with "A note with this title already exists"

X) Other (please describe after [Answer]: tag below)

[Answer]: A, students often name notes generally like "Lecture 5"

## Question 2
Should Margins keep the original uploaded file, or only the extracted text?

A) Keep only the extracted text; the note page shows that text rendered as Markdown (Recommended: no file storage to manage, and the text is what guides cite)

B) Keep the original file too, and offer a "Download original" link on the note page (useful for PDFs with diagrams)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, extracted text is what guides cite anyway and for the MVP this could work with security issues

## Question 3
What should the name choice default to on the upload form, and does it apply to professor material?

A) Default "Show my name"; professor material always shows the instructor's name (no anonymous option for instructor material)

B) Default "Anonymous classmate"; professor material always shows the instructor's name

C) No default: the uploader must pick one; professor material always shows the instructor's name

X) Other (please describe after [Answer]: tag below)

[Answer]: B, anonymous by default encourages more students to share

## Question 4
When a course instructor uploads a file, can they choose to upload it as an ordinary student-style note instead of professor material?

A) No: everything a course instructor uploads is professor material (Recommended: simplest, and matches US-4.7 "saved with type Instructor material")

B) Yes: course instructors see a choice "Instructor material" (default) or "Regular note"

X) Other (please describe after [Answer]: tag below)

[Answer]: A, keeps it simple and matches US-4.7

## Question 5
Who can change a note's lecture tags after upload?

A) Only the uploader (Recommended: matches FR-4.3 "Tags can be changed later by the uploader")

B) The uploader and any course instructor (instructors can fix wrong tags)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, matches FR-4.3 and keeps ownership clear

## Question 6
When an uploader replaces a note's file (US-4.6), what happens to its tags and title?

A) Tags and title are kept; no new lecture suggestion; the uploader can retag afterwards; the replacement may be a different allowed type (for example `.md` replaced by `.pdf`) (Recommended)

B) Tags are kept but a new suggestion is shown if it differs; the title can be changed in the same form

C) Tags are cleared and the tag step runs again

X) Other (please describe after [Answer]: tag below)

[Answer]: A, keeps replace simple with no extra model call

## Question 7
What does deleting a note (US-4.5) remove in U2, given that U3 and U4 tables don't exist yet?

A) U2 deletes the source, its tags and passages in one transaction, through a single `delete` entry point that later units extend (U3 adds upvotes, flags, endorsement and agreement rows; U4 makes saved guides show "(removed note)") (Recommended: keeps one delete path, as the unit plan says later units edit U2 flows)

B) U2 only marks the source as deleted (soft delete) and hides it; real removal happens later

X) Other (please describe after [Answer]: tag below)

[Answer]: A, one delete path that U3 and U4 extend

## Question 8
How should website sources (pages and PDFs fetched from the course site) appear in the course?

A) Listed in their own "Course website" section on the course page, never tagged to lectures, and never counted in lecture note counts (Recommended: coverage is about student notes; keeps website text clearly separate)

B) Same as A, but a website page or PDF that is linked from a lecture's row in the schedule is also shown on that lecture's page (still not counted in note counts)

C) Website sources are not shown in lists at all; they are only used by search, guides and chat

X) Other (please describe after [Answer]: tag below)

[Answer]: A, keeps website text separate from student note counts

### Parsing and Chunking (C6)

## Question 9
How should note text be split into passages for embedding and citation?

A) By structure first: split at Markdown headings, blank-line paragraphs and PDF page breaks, then pack pieces into passages of about 1,000 characters with about 150 characters of overlap; a single paragraph longer than the limit is split by sentences (Recommended: passages follow the note's own sections, which reads better in citations)

B) Fixed windows of about 1,500 characters with 200 characters of overlap, ignoring structure (simplest)

C) Larger passages of about 2,500 characters with 300 characters of overlap (fewer embedding calls, coarser citations)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, passages follow the note's sections so citations read better

## Question 10
When is a PDF treated as having "no extractable text" (for example a scan) and rejected?

A) When the whole PDF yields fewer than 200 non-whitespace characters (Recommended: slide decks often have little text per page, like CS 2110's first slides, so a per-page rule would reject real slides)

B) When the average is fewer than 20 non-whitespace characters per page

C) Only when no text at all can be extracted

X) Other (please describe after [Answer]: tag below)

[Answer]: A, slide decks often have little text per page

## Question 11
How should `.md` and `.txt` files be decoded?

A) UTF-8 only (a leading byte-order mark is allowed); anything else is refused with "This file isn't UTF-8 text. Save it as UTF-8 and try again." (Recommended: predictable, matches TechnicalEnvironment.md security essentials)

B) Try UTF-8, then fall back to Windows-1252 so older files still work

X) Other (please describe after [Answer]: tag below)

[Answer]: A, predictable and matches TechnicalEnvironment.md security essentials

## Question 12
What text should be embedded for each passage?

A) The passage text with a short header: the note title and, for website sources, the page or file name (Recommended: improves search for short passages like "see slide 3" without changing what is cited)

B) The passage text only

X) Other (please describe after [Answer]: tag below)

[Answer]: A, the header gives short passages context for search

## Question 13
How does a note in "Indexing pending" get indexed again after a failure?

A) A "Retry indexing" button on the note page for the uploader and course instructors; it starts a new processing job (Recommended: matches "I see a retryable message" in US-4.1, with no hidden background behavior)

B) Automatic retry: the next upload or Refresh in the course also retries pending notes

C) Both A and B

X) Other (please describe after [Answer]: tag below)

[Answer]: A, matches US-4.1 with no hidden background behavior

### Lecture Suggestion (C6, C9)

## Question 14
How should Margins suggest which lecture a new note covers (US-4.2)?

A) One `generate_structured` call: the model gets the course outline (number, date, title, topics) and the note's first ~4,000 characters, and returns up to N lecture numbers with a confidence (high, medium, low); only high or medium suggestions are shown, otherwise "No suggestion" (Recommended: CS 2110 titles like "Linked Data" need language understanding, and the result is explainable)

B) Embedding similarity only: compare the note's passages with each lecture's title and topics; suggest the best lecture if similarity is above a threshold (no extra model call, but titles are short so matches are weak)

C) Embedding similarity picks the top 3 candidate lectures, then one model call chooses among them

X) Other (please describe after [Answer]: tag below)

[Answer]: A, CS 2110 titles need language understanding

## Question 15
How many lectures can a suggestion contain, and which uploads get one?

A) Up to 2 lectures (a note can span two consecutive lectures); suggestions for student notes and professor material (Recommended: US-4.7 says professor material can be tagged too)

B) Exactly 1 lecture; student notes only (as component-methods.md currently says)

C) Up to 3 lectures; student notes and professor material

X) Other (please describe after [Answer]: tag below)

[Answer]: A, notes often span two consecutive lectures

## Question 16
What does the uploader see while the note is being processed?

A) After upload, the page shows processing progress ("Reading file...", "Indexing 12 passages...", "Suggesting a lecture..."), then the tag step with the suggestion; the uploader can skip ahead and tag by hand at any time (Recommended: uses U1's job-status partial; the suggestion usually arrives within seconds)

B) The tag step appears immediately with "Suggestion loading..." and fills in when ready

X) Other (please describe after [Answer]: tag below)

[Answer]: A, reuses U1's job-status partial and shows errors in context

### Course Site Import (C4)

## Question 17
Which links count as "same site" for the crawl?

A) Same host and inside the entered URL's folder (for `https://www.cs.cornell.edu/courses/cs2110/2026fa/` only pages under `/courses/cs2110/2026fa/`) (Recommended: stops the crawl from wandering into the rest of the department site; skips `courses.cis.cornell.edu`)

B) Same host, any path

C) Same registered domain, including other subdomains (`*.cornell.edu`)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, keeps the crawl inside the course folder

## Question 18
What caps should one import use? (CS 2110 has about 25 lecture pages and one or two slide PDFs per lecture, some about 3 MB; every fetched page and PDF becomes passages to embed.)

A) At most 20 HTML pages and 15 PDFs per import; 5 MB per response; PDFs over the size cap are skipped and logged (Recommended: covers a full CS 2110 schedule page plus most lecture pages and slides, while keeping embedding calls within free-tier limits; NFR Requirements can tune the numbers after the model check)

B) At most 10 HTML pages and 5 PDFs (fast, but most lecture slides are skipped)

C) At most 40 HTML pages and 30 PDFs (fullest coverage, slowest import, highest embedding use)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, covers most CS 2110 slides within free-tier limits

## Question 19
When a site has more links than the caps allow, which are fetched first?

A) Links whose link text or path suggests course content (schedule, syllabus, calendar, lecture, slides, notes, exam, prelim) first, then the rest in page order (Recommended)

B) Page order only

X) Other (please describe after [Answer]: tag below)

[Answer]: A, so lecture and slide links get fetched first

## Question 20
Should the crawler respect the site's `robots.txt`?

A) Yes: fetch `robots.txt` once per import and skip disallowed paths; if `robots.txt` can't be fetched, continue (Recommended: polite and easy; cs.cornell.edu allows `/courses/`)

B) No

X) Other (please describe after [Answer]: tag below)

[Answer]: A, polite and cs.cornell.edu allows /courses/ anyway

## Question 21
Which fetched text is sent to the model to extract the outline and exams?

A) The entered page plus up to 3 fetched pages whose link text or path suggests a schedule, syllabus or calendar, each trimmed to a size limit (Recommended: CS 2110's schedule is on the entered page, CS 4820's is on a `lectures/` subpage)

B) The entered page only

C) All fetched HTML pages, trimmed to fit (more text, slower and noisier)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, covers schedules on subpages like CS 4820

## Question 22
When does an import count as "no schedule found" (US-3.4)?

A) When the model finds fewer than 2 lectures that each have a number or a date taken from the site; a plain topic list (like CS 3780's) is not a schedule (Recommended)

B) When the model finds no lectures at all

X) Other (please describe after [Answer]: tag below)

[Answer]: A, a plain topic list like CS 3780's isn't a schedule

## Question 23
How should lectures be numbered when the site lists dated lectures without numbers (as CS 4820 does)?

A) Number them 1, 2, 3... in date order, skipping entries that aren't lectures (review sessions, exams, holidays) (Recommended: lecture numbers are how tags survive a refresh, BR-6.4)

B) Treat a schedule without numbers as "no schedule found"

X) Other (please describe after [Answer]: tag below)

[Answer]: A, lecture numbers keep tags stable across refresh

## Question 24
None of the checked Cornell sites states which lectures an exam covers. How should exam lecture ranges be set (US-3.2)?

A) Only from what the site states; otherwise the exam is stored with no range (`not_listed`) and shown as "Lecture range not listed on the course website" (Recommended: honest, and matches BR-6.3; students can still pick a custom lecture range for guides)

B) If the site doesn't state a range, infer it from dates (lectures after the previous exam and before this exam's date) and show it as "Estimated from the schedule"; this would need a new range status in U1's `ExamRangeStatus`

X) Other (please describe after [Answer]: tag below)

[Answer]: A, only what the site states, matches BR-6.3

## Question 25
If parts of an import fail (some PDFs time out, one page is too large), what happens?

A) The import continues; skipped items are listed in the job's progress log ("Skipped 2 of 15 PDFs"); the import fails only if the entered page can't be fetched or the outline extraction call fails, and then the previous outline and website sources are kept (Recommended: matches US-3.1 and BR-6.9)

B) Any failure fails the whole import and keeps the previous outline

X) Other (please describe after [Answer]: tag below)

[Answer]: A, partial failures shouldn't block the whole import

## Question 26
How should Margins handle a document that is both a website PDF and a file an instructor uploaded (assumption A4: it counts once, as professor material)?

A) Compare a content hash of the extracted text: on import, a website PDF whose hash matches existing professor material in the course is not stored as a website source; on instructor upload, a matching website source is removed (Recommended)

B) Compare file names only

C) Don't deduplicate in U2; accept the duplicate for the MVP

X) Other (please describe after [Answer]: tag below)

[Answer]: A, a content hash catches renamed copies of the same PDF

## Question 27
On Refresh (US-3.3), what happens to the "Re-tag needed" badge?

A) Notes tagged only to removed lectures lose those tags and show "Re-tag needed" to their uploader until the uploader saves tags again (even an empty set); notes that still have at least one surviving tag lose the removed tag and show no badge (Recommended)

B) Any note that lost any tag shows "Re-tag needed"

X) Other (please describe after [Answer]: tag below)

[Answer]: A, keeps the badge rare and avoids badge fatigue

## Question 28
Where should the automatic website import on course creation (US-2.1) be wired in?

A) In the service layer: after `CourseService.create_course` and `CourseRequestService.create_from_request` save a course with a URL, they call a single U2 entry point (`SiteImportService.start_import`) in the same request; the course page then shows the job's progress (Recommended: both creation paths are covered and tested in one place)

B) In the two web routes, after the service call returns

X) Other (please describe after [Answer]: tag below)

[Answer]: A, covers both creation paths in one place

### Pages (frontend)

## Question 29
Where can students browse all notes in a course (US-4.4)?

A) A "Notes" page per course listing every note and professor material, with simple filters (lecture, untagged, instructor material) and newest first; lecture pages also list their tagged notes (Recommended)

B) Only on lecture pages plus a "Not tied to a lecture" list (no separate notes page)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, a simple ui for students to study before exams
