# U3 Trust and Retrieval: Domain Entities

**Stage**: CONSTRUCTION - Functional Design (U3)
**Inputs**: `components.md` (C7, C8, C11), `component-methods.md`, plan answers Q1-Q24 in `construction/plans/u3-trust-and-retrieval-functional-design-plan.md`, U2 `domain-entities.md` and U2 code (`app/sources/models.py`, `app/ingestion/models.py`)
**Related**: [`business-rules.md`](business-rules.md), [`business-logic-model.md`](business-logic-model.md), [`frontend-components.md`](frontend-components.md)

U3 owns eight tables (the seven from application design plus `ConflictSupport`, section 2.7) and writes one U2 column, `Source.weight`. Conventions are U1's: integer `id` primary keys (`sqlite_autoincrement`, as U2 does, so IDs are never reused), UTC timestamps, foreign keys enforced. Rows that point at a source are removed by U2's single delete step `remove_source_rows`, which U3 extends (BR-U3-9.1). Rule IDs (BR-U3-x) are in `business-rules.md`.

---

## 1. Enums

| Enum | Values | Notes |
|---|---|---|
| `ConflictStatus` | `open`, `resolved` | `resolved` can change version but never returns to `open` (Q20: A) |
| `AgreementOutcome` | `agreed`, `disagreed` | One per source per conflict (BR-U3-7.2) |
| `VersionLabel` | `authoritative`, `more_common`, `resolved` | Display labels: "Authoritative (instructor material)", "More commonly reported", "Resolved by course staff". A version can carry several labels |
| `TrustAction` | `upvote`, `slides_flag`, `endorse`, `view_conflicts`, `resolve_conflict` | Input to the pure permission function `can_trust_action` (BR-U3-2) |

U3 reuses U2's `SourceKind` and `IndexingStatus`, and U1's `CourseRole`.

---

## 2. Tables

### 2.1 `Upvote` (C7)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `source_id` | int | FK `Source.id`; indexed |
| `user_id` | int | FK `User.id` |
| `created_at` | datetime | |

Unique (`source_id`, `user_id`). No downvotes (FR-5.1).

### 2.2 `SlidesFlag` (C7)

Same fields and uniqueness as `Upvote` (Q2: A: students only).

### 2.3 `Endorsement` (C7)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `source_id` | int | FK `Source.id`; **unique** (one per source, Q3: A) |
| `endorsed_by` | int | FK `User.id` (a course instructor of that course) |
| `created_at` | datetime | |

### 2.4 `AgreementRecord` (C7; written by C11)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `conflict_id` | int | FK `Conflict.id` |
| `source_id` | int | FK `Source.id`; indexed |
| `outcome` | `AgreementOutcome` | |
| `created_at` | datetime | |

Unique (`conflict_id`, `source_id`): one record per source per conflict, replaced rather than added on re-runs (Q14: A). Only for student notes and website sources (Q13: A).

### 2.5 `Conflict` (C11)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `course_id` | int | FK `Course.id`; indexed |
| `lecture_id` | int or null | FK `Lecture.id`, set null if the lecture is removed by a Refresh |
| `topic` | str | Trimmed; 1-200 chars; as phrased by the caller (U4/U5) |
| `topic_key` | str | `normalize_topic(topic)` (BR-U3-6.6) |
| `status` | `ConflictStatus` | Default `open` |
| `majority_version_id` | int or null | The version with strictly more sources than any other; null on a tie |
| `created_at` | datetime | |
| `updated_at` | datetime | Last comparison or resolution |

Unique (`course_id`, `lecture_id`, `topic_key`) (Q14: A; SQLite treats null lecture IDs as distinct, so the service checks the key itself, BR-U3-6.6).

### 2.6 `ConflictVersion` (C11)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `conflict_id` | int | FK `Conflict.id` |
| `position` | int | Display order (support count descending, then first appearance) |
| `statement` | str | The version's claim in one sentence, 1-500 chars (from the model) |

### 2.7 `ConflictSupport` (C11)

The sources behind a version (Q16: A). Not in the application-design entity list; added here because a version can have several sources and must survive note re-indexing.

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `version_id` | int | FK `ConflictVersion.id` |
| `source_id` | int | FK `Source.id`; indexed |
| `excerpt` | str | Quoted text from the source's passage, 1-500 chars |

Unique (`version_id`, `source_id`). A source supports at most one version of a conflict (BR-U3-6.4).

### 2.8 `ConflictResolution` (C11)

| Field | Type | Constraints |
|---|---|---|
| `id` | int | PK |
| `conflict_id` | int | FK `Conflict.id`; **unique** (one current resolution) |
| `version_id` | int | FK `ConflictVersion.id` (must belong to the conflict) |
| `resolved_by` | int | FK `User.id` |
| `resolved_at` | datetime | Updated when the choice changes (Q20: A) |

### 2.9 `Source.weight` (U2 column, written only by U3)

Float, default 1.0 (U2), which equals the formula's neutral value, so sources not yet recomputed already rank as neutral notes. Bounds: 0.5-2.75 for notes and website sources, exactly 3.0 for instructor material (BR-U3-3).

### 2.10 Relationships

```mermaid
erDiagram
    Source ||--o{ Upvote : receives
    Source ||--o{ SlidesFlag : receives
    Source ||--o| Endorsement : has
    Source ||--o{ AgreementRecord : has
    Conflict ||--o{ AgreementRecord : produces
    Conflict ||--o{ ConflictVersion : has
    ConflictVersion ||--o{ ConflictSupport : "supported by"
    Source ||--o{ ConflictSupport : supports
    Conflict ||--o| ConflictResolution : "resolved by"
    ConflictVersion ||--o| ConflictResolution : chosen
```

Text alternative: a Source receives many Upvotes and SlidesFlags, has at most one Endorsement and many AgreementRecords. A Conflict has many ConflictVersions and produces AgreementRecords; each version is supported by ConflictSupport rows, each pointing at one Source. A Conflict has at most one ConflictResolution, which points at the chosen version.

---

## 3. Value Objects

### 3.1 Trust and weighting (C7)

| Type | Fields | Notes |
|---|---|---|
| `WeightInputs` | `kind: SourceKind`, `upvotes: int`, `flags: int`, `endorsed: bool`, `agreed: int`, `comparisons: int` | Counts from the tables; `agreed <= comparisons` |
| `WeightConfig` | constants in BR-U3-3.2 | Frozen; one instance `DEFAULT_WEIGHT_CONFIG` in `app/trust/weighting.py` |
| `SourceWeight` | `source_id`, `weight`, `upvotes`, `flags`, `endorsed` | Returned by `get_weights` |
| `TrustSummary` | `upvotes`, `upvoted_by_me`, `flags`, `flagged_by_me`, `endorsed`, `can_upvote`, `can_flag`, `can_endorse`, `own_note` | What badges and controls need for one source and viewer; no user names |
| `RankingExplanation` | precedence list, plain-language lines per signal, the constants | Built from `WeightConfig` (FR-6.4) |

### 3.2 Retrieval (C8)

| Type | Fields | Notes |
|---|---|---|
| `RetrievedPassage` | `passage_id`, `text`, `similarity`, `score`, `public_source: PublicSource`, `page_from`, `page_to` | `public_source` is built by U2's `present_source` for the viewer (NFR-7) |

### 3.3 Conflicts (C11)

| Type | Fields | Notes |
|---|---|---|
| `VersionGrouping` (model output) | `factual: bool`, `versions: list[{statement, passage_ids: list[int], excerpt_by_passage: dict}]` | Pydantic schema for `generate_structured` |
| `VersionSupport` | `version_index`, `source_ids: frozenset[int]`, `has_instructor_material: bool` | Input to `decide_majority` |
| `MajorityDecision` | `majority_index: int | None`, `counts: list[int]`, `tie: bool` | |
| `LabeledVersion` | `version_index`, `labels: list[VersionLabel]`, `count` | Output of `label_versions` |
| `ComparisonResult` | `conflict_id: int | None`, `found: bool`, `versions: list[ConflictVersionView]`, `split: bool` | `found = False` means no factual conflict (or skipped) |
| `ConflictVersionView` | `id`, `statement`, `labels`, `count`, `supports: list[(PublicSource, excerpt)]`, `chosen: bool` | Presented for the viewer |
| `ConflictView` | `id`, `topic`, `lecture: LectureRef | None`, `status`, `versions`, `split`, `resolved_by_label`, `resolved_at` | For the Disagreements page and U4/U5 |
| `ResolvedConflict` | `conflict_id`, `topic`, `lecture_id`, `chosen: ConflictVersionView`, `others: list[ConflictVersionView]` | For U4 guides ("Resolved by course staff") |
