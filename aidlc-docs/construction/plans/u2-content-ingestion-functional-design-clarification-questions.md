# U2 Content Ingestion: Functional Design Clarification Questions

**Stage**: CONSTRUCTION - Functional Design (unit U2), Step 5 (ambiguity analysis)
**Driver**: Namra Shah
**Source**: answers in `u2-content-ingestion-functional-design-plan.md` Part C (Questions 1-29, all answered 2026-12-08)

## Ambiguity Analysis Summary

All 29 answers are clear letter choices and consistent with one another. Two follow-ups are needed before the design is generated:

| Item | Source answer | Why it needs a follow-up |
|---|---|---|
| Clarification 1 | Question 2: "A, extracted text is what guides cite anyway and for the MVP this could work with security issues" | The choice (A) is clear, but the reason can be read two ways: "works without security issues" or "works, with some security issues accepted". The second reading would add a known-risk note to the design. |
| Clarification 2 | Question 23: "A, lecture numbers keep tags stable across refresh" | Numbers that Margins assigns in date order (not taken from the site) can shift if the site later inserts a lecture mid-semester; BR-6.4 then matches the wrong lectures and tags move silently. Question 27's rule only flags removed lectures, so this case is not covered by any answer. |

---

## Clarification 1
In Question 2 you chose A (keep only the extracted text) with the reason "for the MVP this could work with security issues". Which did you mean?

A) "Without security issues": keeping no uploaded files avoids file-storage security risks (no stored binaries, no file paths, nothing to serve back), so no extra design note is needed

B) "With some security issues": there are security risks you accept for the MVP; the design should record them as known risks (please describe them after the [Answer]: tag)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, I meant without security issues

## Clarification 2
When the site lists dated lectures without numbers (Question 23: A), Margins numbers them 1, 2, 3... in date order. If the site later inserts a lecture mid-semester, every later number shifts on Refresh and tags follow the numbers to the wrong lectures without any badge. How should U2 handle this?

A) Accept it and record it as a known limitation in the design; numbering and matching follow BR-6.4 unchanged (Recommended: the demo site CS 2110 has its own lecture numbers, so the case does not arise in the demo, and U2 must finish today)

B) Only for schedules whose numbers Margins assigned: on Refresh, U2 compares the old and new outlines before calling `replace_structure`; notes tagged to a lecture number whose date changed show "Re-tag needed" to their uploader (contained in U2, no change to U1)

C) Only for schedules whose numbers Margins assigned: match lectures by date instead of number on Refresh (changes U1's BR-6.4 and `replace_structure`, which are already merged)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, demo site has its own numbers and U2 finishes today
