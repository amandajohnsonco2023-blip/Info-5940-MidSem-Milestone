"""U5 coverage rows and endorsement candidates (P-U5-6, P-U5-7)."""

from datetime import UTC, datetime

from hypothesis import given

from app.coverage.gaps import GapStatus, find_coverage_gaps
from app.coverage.rows import (
    CANDIDATE_LIMIT,
    CandidateInput,
    CoverageStatus,
    LectureInfo,
    build_rows,
    is_candidate,
    pick_candidates,
)
from tests.strategies import candidate_inputs, coverage_inputs


@given(coverage_inputs())
def test_p_u5_6_rows(data):
    """P-U5-6 (invariant, oracle find_coverage_gaps): one row per lecture in order; endorsed
    never exceeds tagged; the status agrees with find_coverage_gaps; conflict totals match."""
    lectures, notes, endorsed, instructor, conflicts, threshold = data
    rows = build_rows(lectures, notes, endorsed, instructor, conflicts, threshold)
    assert [r.lecture_id for r in rows] == [lec.lecture_id for lec in lectures]
    oracle = {g.lecture_id: g.status for g in find_coverage_gaps(
        [(lec.lecture_id, lec.title) for lec in lectures], notes, threshold)}
    for row in rows:
        assert 0 <= row.endorsed_notes <= row.tagged_notes
        expected = {GapStatus.missing: CoverageStatus.missing,
                    GapStatus.thin: CoverageStatus.thin}.get(oracle.get(row.lecture_id),
                                                              CoverageStatus.covered)
        assert row.status is expected
        assert row.has_instructor_material == (instructor.get(row.lecture_id, 0) > 0)
    assert sum(r.open_conflicts + r.resolved_conflicts for r in rows) == sum(
        o + r for o, r in conflicts.values())


def test_rows_example():
    lectures = [LectureInfo(10, 1, "Intro"), LectureInfo(11, 2, "Trees"), LectureInfo(12, 3, "SVM")]
    rows = build_rows(lectures, {10: 3, 11: 1}, {10: 1}, {12: 1}, {11: (2, 1)}, 2)
    assert [(r.number, r.tagged_notes, r.endorsed_notes, r.status_label) for r in rows] == [
        (1, 3, 1, "Covered"), (2, 1, 0, "Thin"), (3, 0, 0, "Missing")]
    assert rows[2].has_instructor_material and (rows[1].open_conflicts,
                                                rows[1].resolved_conflicts) == (2, 1)


@given(candidate_inputs())
def test_p_u5_7_candidates(sources):
    """P-U5-7 (invariant, oracle: sort the eligible set): at most 10, all eligible, ordered by
    (weight desc, created_at desc, id desc), and nothing left out ranks above the last one."""
    picked = pick_candidates(sources)
    assert len(picked) <= CANDIDATE_LIMIT and all(is_candidate(s) for s in picked)
    def key(s):
        return (-s.weight, -s.created_at.timestamp(), -s.source_id)
    oracle = sorted((s for s in sources if is_candidate(s)), key=key)
    assert picked == oracle[:CANDIDATE_LIMIT]


def test_candidates_example():
    t = datetime(2026, 10, 1, tzinfo=UTC)
    sources = [
        CandidateInput(1, True, True, False, 0.5, t),
        CandidateInput(2, True, True, True, 0.9, t),     # endorsed
        CandidateInput(3, False, True, False, 1.0, t),   # instructor material or website
        CandidateInput(4, True, False, False, 0.9, t),   # still indexing
        CandidateInput(5, True, True, False, 0.5, t.replace(day=2)),
    ]
    assert [s.source_id for s in pick_candidates(sources)] == [5, 1]
