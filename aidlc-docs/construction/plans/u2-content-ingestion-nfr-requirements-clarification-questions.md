# U2 Content Ingestion: NFR Requirements Clarification Questions

**Stage**: CONSTRUCTION - NFR Requirements (unit U2), Step 5 (ambiguity analysis)
**Driver**: Namra Shah
**Source**: answers in `u2-content-ingestion-nfr-requirements-plan.md` Part B (Questions 1-20, all answered 2026-12-08)

## Ambiguity Analysis Summary

All 20 answers are clear letter choices. Two follow-ups are needed before the NFR artifacts are generated:

| Item | Source answers | Why it needs a follow-up |
|---|---|---|
| Clarification 1 | Question 9 (A: "a CS 2110 site import finishes within 5 minutes") and Question 15 (A: "5 minutes for fetching") | The fetch phase alone may use the full 5 minutes, and outline extraction, saving and indexing come after it, so the two answers can't both hold in the worst case. |
| Clarification 2 | Question 20: "A, teammates can use before U3-U5 but i will use my key for the entire project" | It is not stated how teammates run Margins with live Gemini if the driver's key is used for the whole project: by giving teammates the key for their own `.env`, or by having only the driver run live-model work. This also affects Question 3 (B, no rate limiter): a shared key means every teammate's runs draw on one free-tier quota. |

---

## Clarification 1
How should the 5-minute import target (Question 9) and the 5-minute fetch limit (Question 15) fit together?

A) Keep the 5-minute fetch limit; restate the target as "fetching within 5 minutes and the whole import within 7 minutes" (extraction, saving and indexing get about 2 more minutes) (Recommended: a normal CS 2110 import still finishes in a few minutes; only a slow site reaches the limits)

B) Lower the fetch limit to 3 minutes so the whole import fits in 5 minutes (more items may be skipped on a slow site)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, 7 minutes total still fits a normal import

## Clarification 2
Your key will be used for the entire project. How will teammates run Margins with the live model?

A) You share the key privately with teammates (never in chat, commits or issues); each puts it in their own git-ignored `.env`; `scripts/check_model.py` lets them confirm their setup. Everyone's runs share one free-tier quota, which matches assumption A2 ("one team member's Gemini API key is used for local runs"); retries (Question 2) absorb occasional rate limits (Recommended)

B) Only you run live-model work (manual checks, U4's CP4 spot check, U5's evaluation script); teammates develop and test with `FakeModelClient` and need no key; `scripts/check_model.py` is mainly for you

X) Other (please describe after [Answer]: tag below)

[Answer]: A
