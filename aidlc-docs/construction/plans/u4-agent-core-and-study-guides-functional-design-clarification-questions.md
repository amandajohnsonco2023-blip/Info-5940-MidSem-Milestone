# U4 Agent Core and Study Guides: Functional Design Clarification Questions

**Stage**: CONSTRUCTION - Functional Design (unit U4), Step 5 (ambiguity analysis)
**Driver**: Ram Vaidya
**Source**: answers in `u4-agent-core-and-study-guides-functional-design-plan.md` Part B (Questions 1-24, answered 2026-12-09; Question 18 decided upstream by U2)

## Ambiguity Analysis Summary

All answers are clear letter choices: A for every question except Question 5 (C), Question 13 (B) and Question 19 (B). The answers agree with one another. Two of them need a follow-up before the design is written:

| Item | Source answer | Why it needs a follow-up |
|---|---|---|
| Clarification 1 | Question 5: C (each section needs at least one valid citation anywhere in it) | FR-7.3 and US-7.2 say every claim cites its source. With a section-level check, a section with one cited paragraph could also show paragraphs with no source, and the guide would not say which ones. Either the requirement changes, carried back at the end of U4, or the design adds something so uncited text is not presented as grounded. |
| Clarification 2 | Question 19: B (course instructors can delete a guide or a version) | No story covers deleting guides, so it is new scope. It needs a priority, and the design needs to know what deleting the last version does and what happens if a guide is deleted while it is being regenerated. |

Question 13 (B: sections first, then "Coverage gaps", then the notes) needs no follow-up: the notes are short and still shown on every guide.

---

## Clarification 1
In Question 5 you chose a section-level check: a section needs at least one valid citation anywhere in it. FR-7.3 and US-7.2 say every claim cites its source. How should uncited paragraphs and bullets inside a cited section be handled?

A) Keep the section-level check, and mark each paragraph or bullet without a valid citation with a visible "No source" tag, so students can see which lines are not backed by a note. FR-7.3 and US-7.2 are updated at carry-back to say "every section cites at least one source; uncited lines are marked" **(Recommended: keeps your choice and stays honest about grounding)**

B) Keep the section-level check with no marking, and update FR-7.3 and US-7.2 at carry-back to "every section cites at least one source"

C) Change to the paragraph and bullet check (Question 5: A): uncited items are removed, and a section left with nothing is dropped

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Clarification 2
Deleting guides (Question 19: B) is not in any story. What priority should it have?

A) Could: built after US-7.5 in U4, and added to `stories.md` at carry-back as a new story, US-7.6 "Delete a guide or version" (course instructors) **(Recommended: matches how the team treats extras; no planned cuts, but it is built last)**

B) Should: built with US-7.4 and US-7.5

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Clarification 3
What should deleting do?

A) After a confirm step, deleting a version removes it and its citations for good. Deleting the last remaining version also deletes the guide. Deleting a guide removes all its versions **(Recommended: simple, and nothing else refers to guides)**

B) Deleted versions and guides are hidden from members but kept in the database, and course instructors can restore them

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Clarification 4
What if a course instructor deletes a guide while it is being regenerated?

A) Deleting is allowed. When the running job finishes, it saves its result as a new guide with one version, as if the guide were new **(Recommended: no locking, and the generated result is not wasted)**

B) Deleting is refused until the job finishes, with a message saying the guide is being regenerated

C) Deleting is allowed, and the running job's result is thrown away when it finishes

X) Other (please describe after [Answer]: tag below)

[Answer]: A
