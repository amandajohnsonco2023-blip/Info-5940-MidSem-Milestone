# Final Carry-Back: Questions

Plan: `construction/plans/final-carry-back-plan.md`. Please answer each question by writing the letter after its [Answer]: tag. The recommended option is listed first.

## Question 1
How deep should the review go for units that already have a carry-back (U2 with D12, U3 with D14, U5 with D13)?

A) Re-check them: confirm each existing note still matches the unit's final files, fix stale notes, and add anything the earlier carry-back missed (U5's functional side, FR-9 and FR-10, has none yet). Full review only for U1 and U4 (Recommended)

B) Leave them alone: review only U1, U4 and U5's functional side

C) Redo all five units from scratch as if no carry-back had been made

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
How should the new carry-backs be recorded in the decisions table of `requirements.md`?

A) One decision row per unit with new changes, numbered in build order after D14 (for example D15 U1, D16 U4, D17 U5 functional side), plus one row for corrections to D12-D14 if any are needed (Recommended)

B) A single decision row D15, "Final carry-back", covering all units

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Should application design (`components.md`, `component-methods.md`, `application-design.md`, `unit-of-work.md`) be updated to the built interfaces where it still shows the planned ones, as U3 and U5 already did for their components?

A) Yes, for U1, U2 and U4 components, so all five units are treated the same way (Recommended)

B) No: leave application design as planned; differences stay documented only in each unit's code summary

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
What should happen with `Vision.md`, `TechnicalEnvironment.md` and `personas.md`?

A) Check them and change a statement only if it is now wrong, recording the decision either way (the same rule U2 and U3 used) (Recommended)

B) Do not change them; record any mismatch in the plan only

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
When should the team review the findings?

A) After Step 3: review the Comparison tables and proposed changes before any Inception document is edited, then again at the end (Recommended)

B) Only at the end, after all documents are edited

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
If a review finds that the code does something a requirement says it should not (a real gap, like D14's FR-6.1 precedence note), what should happen?

A) Record the built behavior in a "Built in" note and list the gap as an open item for the team; do not change code in this change request (Recommended)

B) Stop and ask the team for each one whether to change the requirement or open a separate code change request

X) Other (please describe after [Answer]: tag below)

[Answer]: A
