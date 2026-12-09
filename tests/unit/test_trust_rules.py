"""C7 pure rules: weight formula, precedence and permissions (business-rules 11.1).

Properties are named after their IDs (P-7.x) with the category in the docstring.
P-7.8 (recompute idempotent) needs the database: tests/services/test_trust.py.
"""

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.courses.enums import CourseRole
from app.sources.enums import SourceKind
from app.trust.enums import TrustAction
from app.trust.rules import (
    MSG_INSTRUCTOR_MATERIAL,
    MSG_OWN_FLAG,
    MSG_OWN_UPVOTE,
    can_trust_action,
    denial_message,
)
from app.trust.weighting import (
    DEFAULT_WEIGHT_CONFIG as C,
)
from app.trust.weighting import (
    PRECEDENCE,
    WeightInputs,
    compute_weight,
    initial_weight,
    normalized_weight,
    precedence_rank,
    ranking_lines,
    smoothed_score,
)
from tests.strategies import note_weight_inputs, weight_inputs

NOTE = SourceKind.student_note


def with_(inputs: WeightInputs, **changes) -> WeightInputs:
    values = {**inputs.__dict__, **changes}
    return WeightInputs(**values)


# --- properties ------------------------------------------------------------------------------


@given(weight_inputs())
def test_p_7_1_weights_are_bounded_and_instructor_material_is_on_top(inputs):
    """P-7.1 Invariant: notes and website sources in [0.5, 2.75]; instructor material 3.0."""
    weight = compute_weight(inputs)
    if inputs.kind is SourceKind.professor_material:
        assert weight == C.professor_weight
    else:
        assert C.min_note_weight <= weight <= C.max_note_weight < C.professor_weight


@given(note_weight_inputs)
def test_p_7_2_weight_is_monotonic_in_every_signal(inputs):
    """P-7.2 Invariant: more upvotes, flags, endorsement or agreement never lowers the weight;
    a disagreed comparison never raises it."""
    weight = compute_weight(inputs)
    assert compute_weight(with_(inputs, upvotes=inputs.upvotes + 1)) >= weight
    assert compute_weight(with_(inputs, flags=inputs.flags + 1)) >= weight
    assert compute_weight(with_(inputs, endorsed=True)) >= weight
    if inputs.agreed < inputs.comparisons:
        assert compute_weight(with_(inputs, agreed=inputs.agreed + 1)) >= weight
    assert compute_weight(with_(inputs, comparisons=inputs.comparisons + 1)) <= weight


@pytest.mark.parametrize("kind", [SourceKind.student_note, SourceKind.website])
def test_p_7_3_no_signals_is_exactly_neutral(kind):
    """P-7.3 Invariant: no signals and no comparisons give exactly 1.0 (U2's default)."""
    assert compute_weight(WeightInputs(kind=kind)) == 1.0
    assert initial_weight(kind) == 1.0


@given(note_weight_inputs, st.booleans())
def test_p_7_4_one_comparison_moves_the_weight_by_at_most_0_1(inputs, agreed):
    """P-7.4 Invariant: US-6.2 "one comparison can't swing it"."""
    after = with_(inputs, comparisons=inputs.comparisons + 1,
                  agreed=inputs.agreed + (1 if agreed else 0))
    assert abs(compute_weight(after) - compute_weight(inputs)) <= 0.1 + 1e-12


@given(st.integers(0, 1000), st.integers(0, 1000), st.floats(0, 1), st.floats(0.1, 50))
def test_p_7_5_smoothed_score_lies_between_prior_and_observed(a, b, prior, strength):
    """P-7.5 Invariant: equals the prior with no data; otherwise between prior and ratio."""
    positives, total = min(a, b), max(a, b)
    score = smoothed_score(positives, total, prior, strength)
    if total == 0:
        assert math.isclose(score, prior)
    else:
        low, high = sorted((prior, positives / total))
        assert low - 1e-12 <= score <= high + 1e-12


@given(weight_inputs())
def test_p_7_6_compute_weight_matches_a_reference(inputs):
    """P-7.6 Oracle: an independent transcription of business-rules 3.1."""
    if inputs.kind is SourceKind.professor_material:
        expected = 3.0
    else:
        u = inputs.upvotes / (inputs.upvotes + 5)
        f = inputs.flags / (inputs.flags + 3)
        e = 1 if inputs.endorsed else 0
        a = (inputs.agreed + 2) / (inputs.comparisons + 4)
        expected = 1.0 + 0.5 * u + 0.25 * f + 0.5 * e + (a - 0.5)
    assert math.isclose(compute_weight(inputs), expected, abs_tol=1e-12)


ranks = st.tuples(st.sampled_from(list(SourceKind)), st.booleans(), st.booleans(),
                  st.booleans(), st.floats(0, 1))


@given(st.lists(ranks, min_size=1, max_size=20))
def test_p_7_7_precedence_follows_fr_6_1(items):
    """P-7.7 Invariant: sorted by precedence, a higher category always comes first."""
    ordered = sorted(items, key=lambda r: precedence_rank(*r), reverse=True)
    keys = [(r[0] is SourceKind.professor_material, r[1], r[2], r[3]) for r in ordered]
    for higher, lower in zip(keys, keys[1:], strict=False):
        assert higher >= lower  # categories compared in FR-6.1 order, never inverted


@given(st.sampled_from(list(TrustAction)), st.sampled_from(list(CourseRole)), st.booleans(),
       st.sampled_from(list(SourceKind)))
def test_p_7_9_trust_permissions(action, role, own, kind):
    """P-7.9 Invariant: nobody upvotes or flags their own source; nothing applies to
    instructor material; instructors can do everything students can except flag."""
    allowed = can_trust_action(action, role, own, kind)
    if action in (TrustAction.upvote, TrustAction.slides_flag) and own:
        assert not allowed
    if action in (TrustAction.upvote, TrustAction.slides_flag, TrustAction.endorse) \
            and kind is SourceKind.professor_material:
        assert not allowed
    if role is CourseRole.student and can_trust_action(action, CourseRole.student, own, kind) \
            and action is not TrustAction.slides_flag:
        assert can_trust_action(action, CourseRole.course_instructor, own, kind)
    if not allowed:
        assert denial_message(action, role, own, kind)


# --- examples ------------------------------------------------------------------------------


def test_examples_from_the_help_page():
    assert compute_weight(WeightInputs(NOTE, upvotes=5)) == pytest.approx(1.25)
    assert compute_weight(WeightInputs(NOTE, upvotes=1)) == pytest.approx(1 + 0.5 / 6)
    assert compute_weight(WeightInputs(NOTE, flags=3)) == pytest.approx(1.125)
    assert compute_weight(WeightInputs(NOTE, endorsed=True)) == pytest.approx(1.5)
    assert compute_weight(WeightInputs(NOTE, agreed=1, comparisons=1)) == pytest.approx(1.1)
    assert compute_weight(WeightInputs(NOTE, agreed=0, comparisons=1)) == pytest.approx(0.9)
    assert (C.min_note_weight, C.max_note_weight) == (0.5, 2.75)
    assert initial_weight(SourceKind.professor_material) == 3.0


def test_weight_inputs_refuse_impossible_counts():
    with pytest.raises(ValueError):
        WeightInputs(NOTE, agreed=2, comparisons=1)
    with pytest.raises(ValueError):
        WeightInputs(NOTE, upvotes=-1)
    with pytest.raises(ValueError):
        smoothed_score(1, 1, 0.5, 0)


def test_normalized_weight_maps_the_range_to_0_1():
    assert normalized_weight(0.5) == 0.0
    assert normalized_weight(3.0) == 1.0
    assert normalized_weight(10) == 1.0 and normalized_weight(-3) == 0.0


def test_precedence_order_example():
    material = precedence_rank(SourceKind.professor_material, False, False, False, 0.0)
    endorsed = precedence_rank(NOTE, True, False, False, 0.0)
    majority = precedence_rank(NOTE, False, True, True, 0.9)
    flagged = precedence_rank(NOTE, False, False, True, 0.0)
    upvoted = precedence_rank(NOTE, False, False, False, 0.9)
    assert sorted([upvoted, flagged, majority, endorsed, material], reverse=True) == [
        material, endorsed, majority, flagged, upvoted]
    assert len(PRECEDENCE) == 5


def test_ranking_lines_state_the_constants():
    text = " ".join(ranking_lines())
    for number in ("1.0", "0.5", "0.25", "2.75", "3.0", "0.1"):
        assert number in text
    assert "never by the AI" in text


def test_permission_messages():
    student, staff = CourseRole.student, CourseRole.course_instructor
    assert denial_message(TrustAction.upvote, student, True, NOTE) == MSG_OWN_UPVOTE
    assert denial_message(TrustAction.slides_flag, student, True, NOTE) == MSG_OWN_FLAG
    assert denial_message(TrustAction.upvote, student, False,
                          SourceKind.professor_material) == MSG_INSTRUCTOR_MATERIAL
    assert can_trust_action(TrustAction.upvote, staff, False, SourceKind.website)
    assert not can_trust_action(TrustAction.slides_flag, staff, False, NOTE)
    assert not can_trust_action(TrustAction.endorse, student, False, NOTE)
    assert not can_trust_action(TrustAction.resolve_conflict, student, False)
    assert can_trust_action(TrustAction.view_conflicts, staff, False)
