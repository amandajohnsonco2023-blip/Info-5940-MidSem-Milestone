# End-to-End Test Instructions

Complete user workflows through the browser with the real Gemini API. Automated equivalents with fakes are CP1-CP5 (`integration-test-instructions.md`).

## Setup
```bash
uv run seed-demo
uv run fastapi dev app/main.py
```
Open http://127.0.0.1:8000. Demo accounts (local passwords printed by `seed-demo`): instructor Dana (`demo.instructor@margins.example`), students Sam (`demo.student1@margins.example`) and Riley (`demo.student2@margins.example`).

## Workflow 1: Student builds a study guide (US-3.5, US-4, US-5.1, US-7, US-8.1)
1. As Sam, open the demo course and check the lecture outline.
2. Upload two or three `.md` notes tagged to the same lecture, one disagreeing on a fact. Wait for "indexed".
3. Upvote a classmate's note.
4. Open **Guides → Generate a guide** for Prelim 1. Expected: progress steps, then a guide with numbered citations that open the notes, a disagreement block showing both versions, and coverage gaps.

## Workflow 2: Student asks Chat (US-10)
1. As Sam, open **Chat** and ask about the uploaded notes. Expected: a cited answer; `[n]` jumps to the source list.
2. Ask something the notes don't cover. Expected: "The course notes and website don't cover this question."
3. As Riley, open Sam's thread URL. Expected: 404.

## Workflow 3: Instructor reviews the course (US-9, US-5.3, US-8.2)
1. As Dana, open **Coverage**. Expected: Missing / Thin / Covered labels and counts.
2. Endorse a note under "Notes worth reviewing". Expected: it leaves the list and shows "Instructor-endorsed".
3. Click **Analyze course**. Expected: progress, "Analysis finished: …", and the disagreement count links to Disagreements filtered by lecture.
4. On **Disagreements**, resolve the conflict. Expected: a later guide or chat answer uses the resolved version.

## Workflow 4: Course website import (US-2.1, US-3.1 to US-3.4)
1. As Dana, create a course with a public course website URL. Expected: the outline is built from the site's schedule, and skipped pages are listed in the progress.

## Recording Results
Note each workflow's outcome and any times. Results of the checks run so far are in `build-and-test-summary.md` and `audit.md`.
