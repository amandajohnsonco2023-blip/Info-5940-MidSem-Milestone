# Margins UI Polish: Plan

**Stage**: CONSTRUCTION - change request after all five units (Code Generation only; no requirement changes)
**Driver**: Nancy Khosla
**Requested**: 2026-12-11: "colors dont go well together, things arent conistent. overall just does not look that great" (scope chosen: whole app look)
**Status**: approved 2026-12-11 with one change from the driver: "i agree but lets not have a dark version". The app is pinned to the light theme; the dark values below are dropped.

## What is wrong now (found while planning)

- **Light colors on a dark page.** Pico switches to its dark theme from the computer's setting, but every unit added colors chosen for a white page (dark reds `#a4161a`, browns `#8a5a00`, greys `#555555`, light tints `#e8f5e9`). On the dark theme they clash and several are hard to read.
- **Five units, five color sets.** 103 lines of `app.css` were added unit by unit: 14 different hard-coded colors, four badge colors that mean similar things, three border styles.
- **Pico defaults left as they are.** Full-width buttons and large inputs everywhere (for example the huge Upvote buttons on the note page), plain links as badges, and no shared spacing.

## Design direction: "margin notes"

Margins is a place where a class pools its notes. The look borrows from a student's notebook: cool ruled paper, blue pen ink, a red margin line, and a highlighter for what needs attention.

| Token | Light | Dark | Used for |
|---|---|---|---|
| Paper | `#F7F9FC` | `#151A24` | page background |
| Ink | `#1D2333` | `#E6EAF2` | text |
| Pen blue | `#2D4C9E` | `#93ABEF` | links, primary buttons, focus ring, trust badges |
| Pencil | `#5F6878` | `#9BA4B6` | secondary text (`.muted`), quiet borders |
| Ruled line | `#DCE3EE` | `#2A3242` | borders, table rules, dividers |
| Margin red | `#B8443B` | `#E2766C` | errors and the margin line only |
| Highlighter | `#F2D54B` | `#E3C548` | disagreements, "needs attention" (always behind dark text, or as a band) |
| Leaf green | `#2E7350` | `#7FC79E` | endorsed, covered, success |

- **Type**: interface in the system sans (as now); notes, guides and chat answers in a book serif stack already on most computers (Charter, Iowan Old Style, Source Serif, Georgia), so reading text feels like notes and controls feel like an app. No downloaded fonts: the app keeps local assets only (U1 decision, no CDN).
- **Layout**: one left-aligned reading column (about 72 characters wide) with the red margin line on its left on wide screens; the course navigation as a tab row under the header with the current page underlined; compact buttons that size to their text.
- **One memorable thing**: the red margin line. Everything else stays quiet.
- **Badges**: one pill style with three meanings: trust (pen blue), good (leaf green), attention (highlighter); role badges reuse them.
- **Checked against generic defaults**: not cream paper with a terracotta accent, not black with one neon accent, no all-caps labels, no identical shadowed cards.

## Steps

- [x] **Step 1: Tokens.** In `app.css`, set Pico's own variables (background, text, primary, muted, borders, fonts, spacing, button and input sizes) from the table above, for the light theme only, and pin the page to it (`data-theme="light"` on `<html>`, `color-scheme: light`), so Pico never switches to dark and its elements and ours share one palette.
- [x] **Step 2: Replace hard-coded colors.** Every color in `app.css` becomes a token; the badge rules become the single badge system; tinted backgrounds (diff, disagreement) use the light palette.
- [x] **Step 3: Layout.** Header and both navs, the reading column and margin line, headings scale, forms, tables (courses, requests, coverage), the flash and error areas, job progress.
- [x] **Step 4: Components.** Trust bar and badges (U3), notes list and note page (U2), study guides and disagreement blocks (U4), chat and coverage statuses (U5), join codes (U1).
- [x] **Step 5: Small template change.** `base.html` sets `data-theme="light"` and marks the current course tab with `aria-current="page"` (for the underline and for screen readers). No other template changes, so every `data-testid` and text stays as it is.
- [x] **Step 6: Check.** Build a one-page style sample from the app's real markup (nav, notes list, note with trust bar, form with errors, guide with a disagreement, coverage table, chat) and screenshot it at desktop and phone width (also with the computer set to dark, to confirm the page stays light); check text contrast against WCAG AA (4.5:1) with a script; then the driver runs `uv run pytest -q` and clicks through the app.
- [x] **Step 7: Log and deliver.** `audit.md`, `aidlc-state.md`, this plan's boxes; record the palette in U1's `tech-stack-decisions.md` next to the Pico entry; package `app.css` and `base.html` for a branch and a pull request (U1 owner reviews, since these are U1 files).

## Not changing

Requirements, stories, page structure, wording and behavior. NFR-6 (keyboard focus, text plus color, contrast) is kept or improved.

## Result (2026-12-11)

- `app/static/app.css` rewritten around the tokens (light only); every earlier class kept, every hard-coded color replaced; Pico's full-width submit buttons now size to their text; wide tables scroll inside their own box.
- `app/templates/base.html`: `data-theme="light"`; the current course tab has `aria-current="page"` (variable `nav_base`, so it can't clash with templates that set `base`). No other template changed, so every `data-testid` and text is unchanged.
- Checked here: rendered the real `base.html`, notes list, trust bar, disagreement block and coverage table with sample data and screenshotted them at 360, 390, 768, 1024 and 1400 px (no sideways scrolling at any width) and with the computer set to dark (the page stays light); 14 text and background pairs measured from 5.0:1 to 14.9:1 (WCAG AA needs 4.5:1).
- Fixed after the first screenshots: square bullets on the notes list, underlined bold note titles, a filled Log out button, a centered table caption, a full-width join code, and the header and coverage table overflowing on phones.
- Driver's click-through in the Codespace: "looks good" (2026-12-11). Remaining: pull request for U1-owner review.
