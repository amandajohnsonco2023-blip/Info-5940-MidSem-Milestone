"""Agent pure rules: caps (U4-PERF-3), progress messages (business-rules 13.3, BR-U4-11) and the
conversation trimming property (NFR Design AP1)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.agent import progress
from app.agent.limits import (
    ANALYZE_CAPS,
    CHAT_CAPS,
    KEEP_RECENT_TOOL_RESULTS,
    PROGRESS_MAX_CHARS,
    Caps,
    guide_caps,
)
from app.agent.messages import (
    ALREADY_SHOWN,
    TEXT_REMOVED,
    ToolRecord,
    ToolRound,
    build_messages,
)
from app.agent.prompts import GUIDE_SYSTEM_PROMPT
from app.llm.types import Message, ToolCall
from tests.strategies import tool_histories


@pytest.mark.parametrize("lectures, caps", [
    (1, Caps(7, 13)), (3, Caps(9, 19)), (10, Caps(16, 40)), (16, Caps(22, 58)),
    (20, Caps(24, 60)), (40, Caps(24, 60)), (None, Caps(14, 34)), (0, Caps(14, 34)),
])
def test_guide_caps(lectures, caps):
    """U4-PERF-3: steps min(6 + L, 24), tool calls min(10 + 3L, 60); whole course uses L = 8."""
    assert guide_caps(lectures) == caps


def test_u5_profile_caps():
    """U5-PERF-3 keeps chat at 6 and 8; U5-PERF-5 sets per-lecture analysis to 8 and 12
    (U4's provisional value was 30 and 60)."""
    assert CHAT_CAPS == Caps(6, 8) and ANALYZE_CAPS == Caps(8, 12)


# --- Progress messages (BR-U4-11) -------------------------------------------------------------

titles = st.text(min_size=0, max_size=400)


@given(st.dictionaries(st.integers(1, 50), st.tuples(st.integers(1, 99), titles), max_size=8),
       st.lists(st.integers(1, 60), max_size=6))
def test_progress_messages_are_short(labels, lecture_ids):
    """Invariant: every progress message is 1-200 characters, whatever the lecture titles."""
    messages = [progress.retrieving(lecture_ids, labels), progress.retrieving(None, labels)]
    messages += [progress.listing(i, labels) for i in lecture_ids]
    for message in messages:
        assert 1 <= len(message) <= PROGRESS_MAX_CHARS


def test_progress_examples():
    labels = {3: (3, "Trees"), 4: (4, "Graphs"), 5: (5, "Heaps"), 9: (9, "Sorting")}
    assert progress.retrieving([3], labels) == "Retrieving notes for Lecture 3: Trees..."
    assert progress.retrieving([5, 3, 4], labels) == "Retrieving notes for Lectures 3-5..."
    assert progress.retrieving([3, 9], labels) == "Retrieving notes for 2 lectures..."
    assert progress.retrieving(None, labels) == "Retrieving notes..."
    assert progress.listing(4, labels) == "Listing notes for Lecture 4: Graphs..."
    long = progress.retrieving([1], {1: (1, "x" * 300)})
    assert len(long) == PROGRESS_MAX_CHARS and long.endswith("...")


# --- Conversation trimming (AP1) --------------------------------------------------------------

FIRST = Message.user("Write the guide.")


def _records(history):
    return [r for item in history if isinstance(item, ToolRound) for r in item.records]


@given(tool_histories(), st.integers(0, 12))
def test_trimming_property(history, keep):
    """Invariant (AP1): at most `keep` tool calls show search text; each passage's text appears
    at most once; every retrieved marker is still listed; model turns are unchanged; other tool
    results are unchanged."""
    messages = build_messages(FIRST, history, keep)
    assert messages[0] == FIRST
    sent_models = [m for m in messages if m.role == "model"]
    assert sent_models == [m for m in history if isinstance(m, Message)]

    originals = {r.call_id: r for r in _records(history)}
    total = len(originals)
    shown_text: dict[str, int] = {}
    calls_with_text = set()
    for message in messages:
        for result in message.tool_results:
            record = originals[result.call_id]
            if record.name != "retrieve_passages":
                assert result.content == record.content
                continue
            markers = [p["marker"] for p in result.content["passages"]]
            assert markers == [p["marker"] for p in record.content["passages"]]
            for passage in result.content["passages"]:
                if passage["text"] not in (ALREADY_SHOWN, TEXT_REMOVED):
                    assert passage["text"] == f"text of {passage['marker']}"
                    shown_text[passage["marker"]] = shown_text.get(passage["marker"], 0) + 1
                    calls_with_text.add(record.index)
    assert all(count == 1 for count in shown_text.values())
    assert all(index > total - keep for index in calls_with_text)
    assert len(calls_with_text) <= keep


def test_trimming_example():
    def retrieve(index, markers):
        content = {"passages": [{"marker": m, "text": f"text of {m}"} for m in markers]}
        return ToolRecord(index, f"c{index}", "retrieve_passages", content)

    call = ToolCall("c", "retrieve_passages", {}, signature=b"sig")
    model = Message(role="model", tool_calls=(call,))
    history = [model, ToolRound((retrieve(1, ["P1", "P2"]),)),
               model, ToolRound((retrieve(2, ["P2", "P3"]),)),
               model, ToolRound((retrieve(3, ["P1"]),))]
    texts = [[p["text"] for p in r.content["passages"]]
             for m in build_messages(FIRST, history, 2) for r in m.tool_results]
    assert texts == [[TEXT_REMOVED, TEXT_REMOVED], ["text of P2", "text of P3"], ["text of P1"]]
    texts = [[p["text"] for p in r.content["passages"]]
             for m in build_messages(FIRST, history, KEEP_RECENT_TOOL_RESULTS)
             for r in m.tool_results]
    assert texts == [["text of P1", "text of P2"], [ALREADY_SHOWN, "text of P3"], [ALREADY_SHOWN]]


def test_guide_prompt_covers_the_live_check_findings():
    """Live CP4 findings: pass lecture_id to compare_passages, put disagreement markers on
    their own line with blank lines around them, and write formulas without LaTeX."""
    prompt = GUIDE_SYSTEM_PROMPT
    assert "with lecture_id when they are about one lecture" in prompt
    assert "with a blank line before and after it" in prompt
    assert "does not render LaTeX" in prompt
