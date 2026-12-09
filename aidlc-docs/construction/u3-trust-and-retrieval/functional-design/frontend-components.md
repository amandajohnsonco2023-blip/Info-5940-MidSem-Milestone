# U3 Trust and Retrieval: Frontend Components

**Stage**: CONSTRUCTION - Functional Design (U3)
**Inputs**: plan answers Q21-Q24, U1 and U2 `frontend-components.md`, U2 templates in `app/templates/sources/`, stories US-5.1 to 5.3, US-6.1, US-8.2, US-3.5, US-4.4
**Related**: [`domain-entities.md`](domain-entities.md), [`business-rules.md`](business-rules.md), [`business-logic-model.md`](business-logic-model.md)

Server-rendered Jinja with HTMX, reusing U1's layout and partials and U2's source templates. Templates receive `PublicSource`, `TrustSummary` and `ConflictView` only (NFR-7). Badges always include text, not color alone; buttons are real `<button>`s with labels and `aria-pressed` for toggles (NFR-6).

---

## 1. Shared Partials

| Partial | Contents |
|---|---|
| `partials/trust_badges.html` | "Instructor material", "Instructor-endorsed", "Matches slides (n)" (when n > 0) and "n upvotes"; each badge links to "How sources are ranked" (US-6.1) |
| `partials/trust_bar.html` | The badges plus controls for the viewer: Upvote toggle (`aria-pressed`, count); "Matches slides" toggle (students); "Endorse" / "Remove endorsement" (course instructors). On the viewer's own source the Upvote and Matches slides buttons are disabled with visible text "You can't upvote your own note" (Q24: A). No controls on instructor material. HTMX POST swaps the whole bar (`hx-target` the bar, `hx-swap="outerHTML"`) |

## 2. Changes to U1 and U2 Pages (US-3.5, US-4.4)

| Page | U3 addition |
|---|---|
| Note page (`/courses/{id}/sources/{source_id}`) | `trust_bar` under the title |
| Notes list (`/courses/{id}/notes`) and "Course website" section | `trust_badges` on each row |
| Lecture page (`lectures/{lecture_id}`) | `trust_badges` on each note |
| Course page | Link "How sources are ranked"; for course instructors, link "Disagreements (n open)" |

## 3. "How sources are ranked" (`GET /courses/{id}/ranking`, all members)

Generated from `RankingExplanation` (FR-6.4):
1. "When sources disagree" – the precedence list: instructor material > instructor-endorsed > what most notes say > matches slides > upvotes.
2. "How a note's trust is calculated" – one plain sentence per signal with its constant (upvotes, slides flags, endorsement, agreement with the class), and that instructor material always ranks highest.
3. "How search uses trust" – relevance comes first; trust breaks near-ties.
No numeric weights of real notes are shown (Q8: A).

## 4. Disagreements (`GET /courses/{id}/conflicts`, course instructors; Q21: A)

| Element | Behavior |
|---|---|
| Filters | Status (Open / Resolved / All) and lecture (including "No lecture"); GET parameters |
| Conflict card | Topic, lecture, status; each version with its statement, labels ("Authoritative (instructor material)", "More commonly reported", "Resolved by course staff"), support count, and its sources (presented author label, title link, quoted excerpt). Tie shows "Sources are split" |
| Resolve form | Radio per version, checkbox "Endorse the notes behind this version", button "Save resolution". POST `/courses/{id}/conflicts/{conflict_id}/resolve`; HTMX swaps the card. On a resolved conflict the button reads "Change resolution" |
| Empty state | "No disagreements found yet. They appear after study guides or course analysis compare notes." |

U5's coverage view links to this page filtered by lecture.

## 5. Interaction Flows

```
Upvote:   Note page -> Upvote -> trust bar swaps (count +1, pressed)
          -> click again -> removed
Endorse:  Note page (instructor) -> Endorse -> badge appears everywhere
Resolve:  Course page -> Disagreements -> pick version (+ endorse) -> card shows "Resolved by course staff"
Explain:  Any badge -> How sources are ranked
```

## 6. Endpoints

| Method and path | Who | Result |
|---|---|---|
| POST `/courses/{id}/sources/{sid}/upvote` | members (rules BR-U3-1.2) | trust bar |
| POST `/courses/{id}/sources/{sid}/slides-flag` | students | trust bar |
| POST `/courses/{id}/sources/{sid}/endorse` (form `endorsed=true|false`) | course instructors | trust bar |
| GET `/courses/{id}/ranking` | members | page |
| GET `/courses/{id}/conflicts` | course instructors | page |
| POST `/courses/{id}/conflicts/{cid}/resolve` | course instructors | conflict card |

Every endpoint re-checks permissions in the service; a non-HTMX POST redirects back to the page it came from.
