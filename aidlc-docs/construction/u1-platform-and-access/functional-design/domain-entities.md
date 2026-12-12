# U1 Platform and Access: Domain Entities

**Stage**: CONSTRUCTION - Functional Design (U1)
**Inputs**: `components.md` section 4, `component-methods.md` (C1, C2, C3, C15), plan answers Q1-Q18 in `construction/plans/u1-platform-and-access-functional-design-plan.md`
**Related**: [`business-rules.md`](business-rules.md), [`business-logic-model.md`](business-logic-model.md), [`frontend-components.md`](frontend-components.md)

U1 owns eight tables: `User`, `Course`, `Membership`, `CourseRequest`, `Lecture`, `Exam`, `Job`, `JobEvent`. This document fixes their fields, constraints and relationships, plus the enums and value objects that later units import. Field limits are summarized here; the full validation rules and messages are in `business-rules.md`.

Conventions:
- Every `id` is an auto-increment integer primary key.
- Every timestamp is stored in UTC.
- "Normalized" values are stored in their normalized form (see `business-rules.md` section 1). Uniqueness is checked on the stored value.
- Foreign keys are enforced (SQLite `PRAGMA foreign_keys=ON`).

---

## 1. Enums

| Enum | Values | Notes |
|---|---|---|
| `CourseRole` | `student`, `course_instructor` | Ordered: `student` < `course_instructor`. One role for professors and TAs (Q9: A). Display labels: "Student", "Course instructor". |
| `JoinCodeKind` | `student`, `instructor` | `student` grants `CourseRole.student`; `instructor` grants `CourseRole.course_instructor`. |
| `Season` | `Spring`, `Summer`, `Fall`, `Winter` | Part of a course term (Q6: A). |
| `OutlineStatus` | `not_imported`, `imported`, `no_schedule` | `not_imported`: no website URL, or the import has not finished yet. `imported`: an outline is stored. `no_schedule`: the website was read but no schedule was found (FR-3.5). |
| `ExamRangeStatus` | `complete`, `not_listed`, `incomplete`, `unclear` | Why an exam can or cannot be chosen as a guide scope (BR-6.3). Reasons shown next to the exam: `not_listed` "Lecture range not listed on the course website"; `incomplete` "Lecture range incomplete on the course website"; `unclear` "Lecture range unclear on the course website". |
| `CourseRequestStatus` | `open`, `created`, `dismissed` | `created` and `dismissed` are final (Q13). |
| `JobKind` | `site_import`, `source_processing`, `guide_generation`, `course_analysis` | `site_import` and `course_analysis` are **exclusive kinds**: at most one active job per course (Q16: A). |
| `JobStatus` | `queued`, `running`, `succeeded`, `failed` | `succeeded` and `failed` are final. "Active" means `queued` or `running`. |

---

## 2. Tables

### 2.1 `User` (C2)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `email` | str | Normalized (trimmed, lowercased; Q1: A); max 254 chars; **unique** |
| `display_name` | str | Trimmed; 1-50 chars |
| `password_hash` | str | bcrypt hash; the password itself is never stored or logged |
| `is_instructor` | bool | Default `False`. Set only by the seeding command (FR-1.3) |
| `created_at` | datetime | Set on insert |

Relationships: has many `Membership`, `CourseRequest` (as submitter), `Job` (as requester).

### 2.2 `Course` (C3)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `name` | str | Trimmed; 1-100 chars |
| `code` | str | Normalized (trimmed, inner spaces collapsed, uppercase; Q6: A); 1-20 chars |
| `term_season` | `Season` | Required |
| `term_year` | int | 2020-2100 |
| `website_url` | str or null | Optional; max 2048 chars; passes the URL syntax check (Q11: A) |
| `student_join_code` | str | 8 chars from the join-code alphabet; **unique** |
| `instructor_join_code` | str | 8 chars from the join-code alphabet; **unique** |
| `outline_status` | `OutlineStatus` | Default `not_imported` |
| `outline_updated_at` | datetime or null | Set by `replace_structure` |
| `created_by` | FK `User.id` | The course creator, shown for display only (Q9: A) |
| `created_at` | datetime | Set on insert |

Constraints:
- **Unique** (`code`, `term_season`, `term_year`) (US-2.1).
- No join code appears twice across all courses and both columns (Q7: A). The service checks both columns before saving; the two unique column indexes back it up.

Relationships: has many `Membership`, `Lecture`, `Exam`, `Job`; later units add `Source`, `Guide`, `Conflict`, `ChatThread`.

### 2.3 `Membership` (C3)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `user_id` | FK `User.id` | Required |
| `course_id` | FK `Course.id` | Required |
| `role` | `CourseRole` | Required |
| `joined_at` | datetime | Set on insert |
| `role_changed_at` | datetime or null | Set when a student is upgraded (US-2.4) |

Constraints: **unique** (`user_id`, `course_id`). Rows are never deleted in the MVP (Q10: A).

### 2.4 `CourseRequest` (C3)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `submitted_by` | FK `User.id` | Required |
| `course_name` | str | Trimmed; 1-100 chars |
| `website_url` | str | Required; max 2048 chars; passes the URL syntax check |
| `website_url_key` | str | Comparison key from `url_compare_key(website_url)` (see `business-rules.md` 5.2) |
| `instructor_email` | str | Normalized like `User.email`; max 254 chars |
| `status` | `CourseRequestStatus` | Default `open` |
| `created_at` | datetime | Set on insert |
| `resolved_by` | FK `User.id` or null | The instructor who created or dismissed it |
| `resolved_at` | datetime or null | |
| `course_id` | FK `Course.id` or null | Set when status is `created` |

Constraints:
- **Partial unique index** (`submitted_by`, `website_url_key`) where `status = 'open'` (Q13: B as written; per submitting user only).
- `status = open` exactly when `resolved_by`, `resolved_at` are null; `course_id` is set only when `status = created`.

### 2.5 `Lecture` (C3; written through `replace_structure`, which U2 calls)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK; **stable across refreshes** while the lecture number still exists (Q14: A) |
| `course_id` | FK `Course.id` | Required |
| `number` | int | 1-999 |
| `date` | date or null | Optional; sites do not always list dates |
| `title` | str | Trimmed; 1-200 chars |
| `topics` | list of str (JSON) | 0-20 items, each trimmed, 1-100 chars |

Constraints: **unique** (`course_id`, `number`). Ordered by `number` everywhere.

### 2.6 `Exam` (C3; written through `replace_structure`)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK; stable across refreshes while an exam with the same name key exists |
| `course_id` | FK `Course.id` | Required |
| `name` | str | Trimmed; 1-100 chars (for example "Prelim 1") |
| `name_key` | str | Name casefolded with whitespace collapsed; used to match exams on refresh |
| `date` | date or null | Optional |
| `first_lecture` | int or null | Lecture number, 1-999 |
| `last_lecture` | int or null | Lecture number, 1-999 |
| `range_status` | `ExamRangeStatus` | Set by `replace_structure` from the extracted range (BR-6.3) |

Constraints:
- **Unique** (`course_id`, `name_key`).
- `first_lecture` and `last_lecture` are both null or both set, with `first_lecture <= last_lecture`.
- `range_status = complete` exactly when both bounds are set. Any other status means the exam is shown with its reason but cannot be chosen as a guide scope (see `business-rules.md` 6.3).

### 2.7 `Job` (C15)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `course_id` | FK `Course.id` | Required |
| `requester_id` | FK `User.id` | Required |
| `kind` | `JobKind` | Required |
| `status` | `JobStatus` | Default `queued` |
| `created_at` | datetime | Set on insert |
| `started_at` | datetime or null | Set on `queued -> running` |
| `finished_at` | datetime or null | Set on reaching a final status |
| `result_ref` | str or null | Max 200 chars, for example `guide_version:12`; set on `succeeded`, and also on `failed` when the work's `UserFacingError` carries one *(changed by U5, BR-U5-12.3: a failed Analyze course job keeps its list of lectures not yet analyzed)* |
| `error_message` | str or null | User-facing, max 300 chars; set only on `failed` |

Constraints: **partial unique index** (`course_id`, `kind`) where `status IN ('queued','running') AND kind IN ('site_import','course_analysis')` (Q16: A).

### 2.8 `JobEvent` (C15)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK; insertion order is display order |
| `job_id` | FK `Job.id` | Required |
| `created_at` | datetime | Set on insert |
| `message` | str | 1-200 chars, plain text (never rendered as HTML) |
| `step` | int or null | Optional step counter, at least 1 |
| `total` | int or null | Optional; when set, `step` is set and `step <= total` |

---

## 3. Value Objects (Pydantic, not tables)

| Name | Fields | Used by |
|---|---|---|
| `CourseContext` | `course: Course`, `user: User`, `role: CourseRole` | Returned by `require_member`; passed to every course-scoped service method |
| `CourseWithRole` | `course`, `role` | "My courses" |
| `Term` | `season: Season`, `year: int`; `str()` gives "Fall 2026" | Course forms and display |
| `CourseOutline` | `status: OutlineStatus`, `lectures: list[Lecture]`, `exams: list[Exam]`, `has_schedule: bool` | `get_outline`; the agent tool `get_course_outline` (U4) |
| `ExtractedLecture` | `number`, `date?`, `title`, `topics` | Input to `replace_structure` (U2's extractor produces it) |
| `ExtractedExam` | `name`, `date?`, `first_lecture?`, `last_lecture?` | Input to `replace_structure` |
| `ExtractedOutline` | `lectures: list[ExtractedLecture]`, `exams: list[ExtractedExam]` | Input to `replace_structure`; `None` means "no schedule found" |
| `StructureChange` | `added: list[int]`, `kept: list[int]`, `removed: list[int]` (lecture IDs) | Returned by `replace_structure` |
| `GuideScope` | one of `ExamScope(exam_id)`, `RangeScope(first, last)`, `WholeCourseScope()` | `lectures_for_scope`; guide generation (U4) |
| `JobStatusView` | `job_id`, `kind`, `status`, `latest_message?`, `step?`, `total?`, `events: list[JobEvent]` (filled only when final), `error_message?`, `result_ref?`, `is_final` | The job-status partial |
| `SeedReport` | `created: list[(email, temp_password)]`, `flagged: list[email]`, `unchanged: list[email]` | Seeding command output |
| Forms | `SignUpForm`, `LoginForm`, `CourseForm`, `JoinForm`, `CourseRequestForm` | Route input; limits in `business-rules.md` |

`has_schedule` is true exactly when `status = imported` and there is at least one lecture.

---

## 4. Relationships Summary

| From | To | Cardinality | Notes |
|---|---|---|---|
| `User` | `Membership` | 1 to many | |
| `Course` | `Membership` | 1 to many | |
| `Course` | `User` (`created_by`) | many to 1 | display only |
| `User` | `CourseRequest` (`submitted_by`) | 1 to many | |
| `CourseRequest` | `Course` | many to 0..1 | set when created from the request |
| `Course` | `Lecture`, `Exam` | 1 to many | replaced only through `replace_structure` (FR-3.6) |
| `Exam` | `Lecture` | range by number | not a foreign key; resolved by `select_exam_lectures` |
| `Course` | `Job` | 1 to many | |
| `Job` | `JobEvent` | 1 to many | |
