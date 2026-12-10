# U5 Chat, Coverage and Evaluation: Functional Design Clarification Questions

**Stage**: CONSTRUCTION - Functional Design (unit U5), change request after the artifacts were generated
**Change requested by the driver (2026-12-09)**: "can we go change Q20 to model generated notes that we intentionally will make have different tones and content to highlight conflicts"

The new Q20 answer (B, with the driver's own variation) leaves three points open. Answer each by putting a letter after its `[Answer]:` tag, with a short reason. Options marked **(Recommended)** are the AI's suggestion, not a default.

---

## Clarification Question 1
When are the model-generated notes created?

A) Once, by a helper script (`scripts/generate_planted_set.py`) that calls Gemini with the user's own key. The team reads and, where needed, edits the generated files, then commits them to `tests/fixtures/planted_set/`. The evaluation always reads the committed files and never generates notes **(Recommended: every evaluation run uses the same notes, so results stay comparable, and generation costs free-tier requests only once)**

B) Fresh notes are generated at the start of every evaluation run

C) Teammates generate the notes once by hand in a chatbot and commit them; no generation script

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Clarification Question 2
How are the different tones and the planted conflicts put into the notes?

A) The manifest describes each note: its writer persona (for example a terse bullet-point note taker, a detailed paragraph writer, a student who uses abbreviations), its lectures, and the facts it must state, including the deliberately different value for each planted conflict and the contradiction with the instructor material. The generation prompt uses that description. After generation, a check confirms each planted fact appears in its note and stops with a message if one is missing **(Recommended: the conflicts are guaranteed to be in the notes, and the varied personas make rewording look different from factual disagreement, which tests FR-8.1)**

B) The model writes all notes in varied tones from the lecture list alone; a script then edits planted wrong values into chosen notes

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Clarification Question 3
NFR-5 in `requirements.md` asks for "real notes", and Vision.md says the evaluation set is built from team members' own notes (success metrics, risk "Not enough real notes"). How should that be updated?

A) Record the change as a new decision in `requirements.md` section 5 and update NFR-5 and Vision.md at U5's carry-back, after code generation, the same way U2 carried its decisions back (D12) **(Recommended: one carry-back pass for all of U5's changes, as the team did for U2)**

B) Update `requirements.md` and Vision.md now, before approving the Functional Design

C) Other (please describe after [Answer]: tag below)

[Answer]: A
