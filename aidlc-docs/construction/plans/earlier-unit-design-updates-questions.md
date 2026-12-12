# Earlier-Unit Design Updates: Questions

Plan: `construction/plans/earlier-unit-design-updates-plan.md`. Please answer each question by writing the letter after its [Answer]: tag. The recommended option is listed first.

## Question 1
How should a stale statement be changed?

A) Change the value to what was built and add a short inline marker with the old value and the reason, for example "**60 s** *(changed from 30 s by U4, U4-REL-2)*", so a reader of the design sees both (Recommended)

B) Replace the statement with the built behavior and add no marker (the git history keeps the old value)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
What about the earlier units' code summaries and plan files (`code/*.md`, `construction/plans/*`)?

A) Leave them unchanged: they record what was generated and decided at the time; only the design files (`functional-design/`, `nfr-requirements/`, `nfr-design/`) describe the current design (Recommended)

B) Update them too where they repeat a stale value

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
How wide should the scope be?

A) The six known items plus anything Step 2 confirms as stale from the candidate list (Recommended)

B) Only the six known items (K1-K6)

X) Other (please describe after [Answer]: tag below)

[Answer]: A
