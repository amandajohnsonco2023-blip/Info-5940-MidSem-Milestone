"""U5 chat rules: outcome, citation numbering, history, titles, question limits
(business-rules.md Testable Properties P-U5-1 to P-U5-5)."""

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.agent.citations import (
    BlockKind,
    CitationValidator,
    CitedBlock,
    CitedOutput,
    CitedSection,
    SectionCitation,
)
from app.agent.errors import UngroundedOutput
from app.chat.history import (
    CHAT_HISTORY_EXCHANGES,
    HISTORY_HEADER,
    format_user_message,
    history_for_model,
    strip_citation_numbers,
)
from app.chat.outcome import (
    NOT_COVERED,
    NOT_COVERED_PREFIX,
    AnswerOutcome,
    decide_answer,
)
from app.chat.titles import (
    QUESTION_EMPTY,
    QUESTION_MAX_CHARS,
    QUESTION_TOO_LONG,
    check_question,
    thread_title,
)
from app.errors import ValidationFailed
from tests.strategies import chat_cited_outputs, chat_exchanges, questions

NUMBERS = re.compile(r"\[(\d+)\]")


# --- P-U5-1 and P-U5-2 ----------------------------------------------------------------------

def _has_cited_block(output: CitedOutput) -> bool:
    return any(b.cites and not b.no_source and not b.text.startswith(NOT_COVERED_PREFIX)
               for s in output.sections for b in s.blocks)


@given(chat_cited_outputs())
def test_p_u5_1_outcome(output):
    """P-U5-1 (invariant): not_covered exactly when no block has a citation; partly_covered
    exactly when a "not covered" line is kept; the body never contains uncited text."""
    answer = decide_answer(output)
    has_line = any(b.text.startswith(NOT_COVERED_PREFIX) for s in output.sections
                   for b in s.blocks)
    if not _has_cited_block(output):
        assert answer.outcome is AnswerOutcome.not_covered
        assert answer.body == NOT_COVERED and answer.cited_source_ids == ()
        return
    expected = AnswerOutcome.partly_covered if has_line else AnswerOutcome.cited
    assert answer.outcome is expected
    assert NOT_COVERED_PREFIX not in answer.body
    for line in answer.body.splitlines():
        if line.strip():
            assert NUMBERS.search(line), f"uncited line kept: {line!r}"


@given(chat_cited_outputs())
def test_p_u5_2_citation_numbering(output):
    """P-U5-2 (invariant): numbers are 1..k in order of first use, with one source ID each."""
    answer = decide_answer(output)
    if answer.outcome is AnswerOutcome.not_covered:
        return
    used = [int(n) for n in NUMBERS.findall(answer.body)]
    first_use = list(dict.fromkeys(used))
    assert first_use == list(range(1, len(first_use) + 1))
    assert len(answer.cited_source_ids) == len(first_use)
    assert len(set(answer.cited_source_ids)) == len(answer.cited_source_ids)


def _answer(*blocks, sources=(5,)):
    citations = tuple(SectionCitation(n, s, (n,)) for n, s in enumerate(sources, 1))
    return CitedOutput((CitedSection((), None, tuple(blocks), citations),), 0, 0, frozenset())


def test_only_a_not_covered_line_is_not_covered():
    output = _answer(CitedBlock(BlockKind.paragraph, f"{NOT_COVERED_PREFIX} the exam date",
                                no_source=True))
    assert decide_answer(output).outcome is AnswerOutcome.not_covered


def test_the_last_not_covered_line_wins():
    output = _answer(
        CitedBlock(BlockKind.paragraph, "Gradient descent updates weights.", cites=(1,)),
        CitedBlock(BlockKind.paragraph, f"{NOT_COVERED_PREFIX} part one", no_source=True),
        CitedBlock(BlockKind.paragraph, f"{NOT_COVERED_PREFIX} part two", no_source=True))
    answer = decide_answer(output)
    assert answer.outcome is AnswerOutcome.partly_covered
    assert answer.uncovered_part == "part two"
    assert answer.body == "Gradient descent updates weights. [1]"


def test_uncited_sentence_is_removed_and_list_items_keep_their_bullets():
    output = _answer(
        CitedBlock(BlockKind.paragraph, "From general knowledge, Adam is popular.",
                   no_source=True),
        CitedBlock(BlockKind.list_item, "Learning rate 0.1", cites=(2,)),
        CitedBlock(BlockKind.list_item, "Momentum 0.9", cites=(1, 2)),
        sources=(7, 9))
    answer = decide_answer(output)
    assert answer.body == "- Learning rate 0.1 [1]\n- Momentum 0.9 [2][1]"
    assert answer.cited_source_ids == (9, 7)


def test_forged_marker_is_dropped_by_the_validator():
    """U5-SEC-3: [P999] was never retrieved, so the sentence has no valid citation."""
    text = "Real fact [P1].\n\nInvented fact [P999]."
    answer = decide_answer(CitationValidator().validate(text, {1: 42}))
    assert answer.body == "Real fact. [1]" and answer.cited_source_ids == (42,)


def test_no_valid_marker_at_all_raises_ungrounded():
    with pytest.raises(UngroundedOutput):
        CitationValidator().validate("Only general knowledge here.", {1: 42})


# --- P-U5-3 ---------------------------------------------------------------------------------

@given(chat_exchanges())
def test_p_u5_3_history_trimming(exchanges):
    """P-U5-3 (invariant): min(n, 3) items, the last ones in order, no citation numbers."""
    history = history_for_model(exchanges)
    assert len(history) == min(len(exchanges), CHAT_HISTORY_EXCHANGES)
    assert [h.question for h in history] == [q for q, _ in exchanges][-CHAT_HISTORY_EXCHANGES:]
    for item in history:
        assert not re.search(r"\[\d+(?:\s*,\s*\d+)*\]", item.answer_text)


def test_history_message_frames_earlier_answers_as_conversation():
    history = history_for_model([("What is ReLU?", "ReLU is max(0, x). [1]")])
    message = format_user_message(history, "And its gradient?")
    assert message.startswith(HISTORY_HEADER)
    assert "Assistant: ReLU is max(0, x)." in message and "[1]" not in message
    assert message.endswith("New question: And its gradient?")
    assert format_user_message([], "Hi") == "Hi"
    assert strip_citation_numbers("A [1][2] and B [3, 4].") == "A and B."


# --- P-U5-4 and P-U5-5 ----------------------------------------------------------------------

@given(st.text(min_size=1, max_size=300).filter(lambda t: t.strip()))
def test_p_u5_4_thread_title(question):
    """P-U5-4 (invariant, idempotence): at most 60 characters, non-empty, a prefix of the
    collapsed question, equal to it when it fits; the title of a title is unchanged."""
    collapsed = " ".join(question.split())
    title = thread_title(question)
    assert 0 < len(title) <= 60
    if len(collapsed) <= 60:
        assert title == collapsed
    else:
        assert title.endswith("...") and collapsed.startswith(title[:-3])
    assert thread_title(title) == title


def test_title_cut_at_a_word_boundary_and_without_spaces():
    words = "How does stochastic gradient descent differ from batch gradient descent here"
    assert thread_title(words) == "How does stochastic gradient descent differ from batch..."
    assert thread_title("x" * 80) == "x" * 57 + "..."
    assert thread_title("y" * 60) == "y" * 60


@given(questions())
def test_p_u5_5_question_limits(text):
    """P-U5-5 (invariant): accepted exactly when 1 <= len(trimmed) <= 1,000."""
    trimmed = text.strip()
    if 1 <= len(trimmed) <= QUESTION_MAX_CHARS:
        assert check_question(text) == trimmed
    else:
        with pytest.raises(ValidationFailed) as info:
            check_question(text)
        expected = QUESTION_EMPTY if not trimmed else QUESTION_TOO_LONG
        assert info.value.errors == {"question": expected}


def test_question_of_exactly_1000_and_1001_characters():
    assert check_question("q" * 1000) == "q" * 1000
    with pytest.raises(ValidationFailed):
        check_question("q" * 1001)
