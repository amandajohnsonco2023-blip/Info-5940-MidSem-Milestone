"""Coverage gaps (business-rules 13.1; BR-U4-7.1)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.coverage.gaps import CoverageGap, GapStatus, find_coverage_gaps
from app.coverage.report import MSG_NO_SCHEDULE, build_report
from tests.strategies import lecture_counts


def reference(lectures, counts, threshold):
    """Brute force, written straight from BR-U4-7.1."""
    out = []
    for lecture_id, title in lectures:
        count = counts.get(lecture_id, 0)
        if count == 0:
            out.append(CoverageGap(lecture_id, title, 0, GapStatus.missing))
        elif 0 < count < threshold:
            out.append(CoverageGap(lecture_id, title, count, GapStatus.thin))
    return out


@given(lecture_counts())
def test_matches_reference(case):
    """Oracle: equals a brute-force reference."""
    lectures, counts, threshold = case
    assert find_coverage_gaps(lectures, counts, threshold) == reference(lectures, counts, threshold)


@given(lecture_counts())
def test_status_rules(case):
    """Invariant: missing exactly at 0, thin exactly at 0 < count < threshold, else absent."""
    lectures, counts, threshold = case
    by_id = {g.lecture_id: g for g in find_coverage_gaps(lectures, counts, threshold)}
    for lecture_id, _ in lectures:
        count = counts.get(lecture_id, 0)
        if count == 0:
            assert by_id[lecture_id].status is GapStatus.missing
        elif count < threshold:
            assert by_id[lecture_id].status is GapStatus.thin
        else:
            assert lecture_id not in by_id


@given(lecture_counts())
def test_output_is_a_subsequence(case):
    """Invariant: same order as the input, no duplicates, nothing added."""
    lectures, counts, threshold = case
    ids = [g.lecture_id for g in find_coverage_gaps(lectures, counts, threshold)]
    order = [lecture_id for lecture_id, _ in lectures]
    assert len(ids) == len(set(ids))
    positions = [order.index(i) for i in ids]
    assert positions == sorted(positions)


@given(lecture_counts(), st.integers(0, 5))
def test_raising_the_threshold_never_removes_a_gap(case, extra):
    """Invariant: a higher threshold keeps every gap; statuses only change from absent to thin."""
    lectures, counts, threshold = case
    low = {g.lecture_id: g.status for g in find_coverage_gaps(lectures, counts, threshold)}
    high = {g.lecture_id: g.status
            for g in find_coverage_gaps(lectures, counts, threshold + extra)}
    assert set(low) <= set(high)
    for lecture_id, status in low.items():
        assert high[lecture_id] is status


@given(lecture_counts(), st.data())
def test_more_notes_never_add_a_gap(case, data):
    """Invariant: raising a lecture's count never adds it to the output."""
    lectures, counts, threshold = case
    if not lectures:
        return
    lecture_id, _ = data.draw(st.sampled_from(lectures))
    before = {g.lecture_id for g in find_coverage_gaps(lectures, counts, threshold)}
    raised = {**counts, lecture_id: counts.get(lecture_id, 0) + data.draw(st.integers(1, 5))}
    after = {g.lecture_id for g in find_coverage_gaps(lectures, raised, threshold)}
    assert after <= before


@given(st.integers(-10, 0))
def test_threshold_below_one_raises(threshold):
    """Invariant: thin_threshold < 1 always raises ValueError."""
    with pytest.raises(ValueError):
        find_coverage_gaps([(1, "Intro")], {}, threshold)


def test_examples():
    lectures = [(1, "Intro"), (2, "Regression"), (3, "Trees")]
    gaps = find_coverage_gaps(lectures, {2: 1, 3: 2}, 2)
    assert gaps == [CoverageGap(1, "Intro", 0, GapStatus.missing),
                    CoverageGap(2, "Regression", 1, GapStatus.thin)]
    assert find_coverage_gaps([], {}, 2) == []


def test_report_texts():
    report = build_report(True, [(10, 4, "Trees"), (11, 2, "Regression")], {11: 1}, 2)
    assert [(g.label, g.count_text) for g in report.missing] == [("Lecture 4: Trees", "no notes")]
    assert [(g.label, g.count_text) for g in report.thin] == [("Lecture 2: Regression", "1 note")]
    assert report.summary == ""
    full = build_report(True, [(10, 4, "Trees")], {10: 3}, 2)
    assert full.summary == "Every lecture in this guide has at least 2 notes."
    none = build_report(False, [], {}, 2)
    assert not none.available and none.summary == MSG_NO_SCHEDULE
