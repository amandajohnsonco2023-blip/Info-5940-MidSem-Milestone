# U4 Agent Core and Study Guides: NFR Design Clarification Questions

**Stage**: CONSTRUCTION - NFR Design (unit U4)
**Why**: Q4 was answered B: passages are shown once per run, and the text of tool results older than the last 10 tool calls is dropped. That keeps each request small, but it has a side effect the question did not spell out.

**The side effect:** the model writes the whole guide at the end of the run. A 10-lecture guide may search about 20 times, so by the time it writes, the notes it read for the first lectures would be gone from the conversation. It would still see the passage IDs, but not their text, so early sections may be thinner or have more "No source" lines. Only the CP4 live run can show how much this matters.

Answer by putting a letter after the `[Answer]:` tag. **(Recommended)** marks the AI's suggestion, not a default.

## Clarification 1
How should the trimming from Q4: B work?

A) As chosen, always on: only `retrieve_passages` results are trimmed (the small results of the other tools are always kept); a trimmed result keeps its passage IDs and source titles with "(text removed to save space; search again to see it)"; a passage searched again after its text was removed is shown in full again

B) As in A, but the number of recent tool calls kept is a setting, `AGENT_KEEP_RECENT_TOOL_RESULTS` (default 10; 0 turns trimming off). The CP4 live run makes one guide with trimming on and one with it off, compares time, rate-limit errors and "No source" lines, and the default is set from that result and recorded in `audit.md` **(Recommended: keeps your choice, and lets real data decide whether the quality cost is worth it)**

C) No trimming after all; use Q4: A (each passage shown once, nothing dropped)

D) Other (please describe after [Answer]: tag below)

[Answer]: A
