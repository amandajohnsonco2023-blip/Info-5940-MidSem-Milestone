"""U5 Analyze course rules (P-U5-8, P-U5-9)."""

from hypothesis import given
from hypothesis import strategies as st

from app.coverage.analysis_plan import (
    LectureAnalysis,
    LectureAnalysisStatus,
    decode_retry,
    done_message,
    encode_retry,
    should_skip,
    skipped_message,
    stopped_message,
)
from tests.strategies import lecture_id_lists


@given(lecture_id_lists())
def test_p_u5_8_retry_list_round_trip(ids):
    """P-U5-8 (round-trip): decode(encode(ids)) == ids; 25 IDs fit U1's 200-character limit."""
    text = encode_retry(ids)
    assert decode_retry(text) == ids
    assert len(text) <= 200


@given(st.lists(st.integers(1, 30), max_size=25), st.integers(0, 25))
def test_p_u5_8_analyzed_and_remaining_partition_the_lectures(ids, stop):
    stop = min(stop, len(ids))
    analyzed, remaining = ids[:stop], decode_retry(encode_retry(ids[stop:]))
    assert analyzed + remaining == ids


@given(st.integers(0, 50))
def test_p_u5_9_skip_rule(count):
    """P-U5-9 (invariant): skipped exactly when fewer than two sources are in scope."""
    assert should_skip(count) == (count < 2)


def test_decode_ignores_other_result_refs():
    assert decode_retry(None) == [] and decode_retry("guide_version:4") == []
    assert decode_retry("retry:") == [] and decode_retry("retry:3, x,5") == [3, 5]


def test_messages():
    lectures = [
        LectureAnalysis(1, 1, "Intro", LectureAnalysisStatus.analyzed, 2),
        LectureAnalysis(2, 2, "Trees", LectureAnalysisStatus.analyzed_at_limit, 1),
        LectureAnalysis(3, 3, "SVM", LectureAnalysisStatus.skipped),
    ]
    assert done_message(lectures) == (
        "Analysis finished: 2 lectures analyzed, 1 skipped, 3 new disagreements.")
    assert skipped_message(4) == "Skipped Lecture 4: fewer than two sources"
    assert stopped_message(5, 4, 6) == (
        "Analysis stopped at Lecture 5 because the AI service failed. "
        "4 lectures were analyzed; 6 were not.")
