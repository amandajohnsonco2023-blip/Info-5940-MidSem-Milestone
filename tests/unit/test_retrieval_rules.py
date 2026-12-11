"""C8 pure rules: cosine, combined score, ranking cap, lecture filter (business-rules 11.2)."""

import numpy as np
import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from app.retrieval.scoring import (
    QUERY_MAX_CHARS,
    Scored,
    clean_query,
    combine_scores,
    cosine_similarities,
    lecture_filter_allows,
    rank_passages,
)
from app.sources.enums import SourceKind
from tests.strategies import query_and_matrix

weights = st.floats(0.5, 3.0)
similarities = st.floats(-1.0, 1.0)


@given(query_and_matrix())
def test_p_8_1_cosine_is_bounded_and_never_nan(data):
    """P-8.1 Invariant: in [-1, 1], no NaN (zero vectors give 0), a vector with itself is 1."""
    query, rows = data
    sims = cosine_similarities(np.array(query), np.array(rows).reshape(len(rows), len(query)))
    assert sims.shape == (len(rows),)
    assert not np.isnan(sims).any()
    assert ((sims >= -1) & (sims <= 1)).all()
    q = np.array(query)
    if np.linalg.norm(q) > 1e-6:
        assert cosine_similarities(q, q.reshape(1, -1))[0] == pytest.approx(1.0)


@given(query_and_matrix(), st.floats(0.01, 100), st.floats(0.01, 100))
def test_p_8_2_cosine_ignores_positive_scaling(data, a, b):
    """P-8.2 Invariant: scaling the query or the rows by a positive factor changes nothing."""
    query, rows = data
    assume(rows)
    q, m = np.array(query), np.array(rows)
    assert np.allclose(cosine_similarities(q, m), cosine_similarities(a * q, b * m), atol=1e-6)


@given(st.lists(st.tuples(similarities, weights, weights), min_size=1, max_size=20),
       st.floats(0, 1))
def test_p_8_3_combined_score_is_bounded_and_prefers_trust_on_ties(rows, alpha):
    """P-8.3 Invariant: in [-0.8, 1.0] at alpha 0.2; equal similarity and higher weight never
    scores lower; alpha 0 is plain similarity."""
    sims = np.array([r[0] for r in rows])
    w1 = np.array([min(r[1], r[2]) for r in rows])
    w2 = np.array([max(r[1], r[2]) for r in rows])
    default = combine_scores(sims, w1)
    assert ((default >= -0.8 - 1e-12) & (default <= 1.0 + 1e-12)).all()
    assert (combine_scores(sims, w2, alpha) >= combine_scores(sims, w1, alpha) - 1e-12).all()
    assert np.allclose(combine_scores(sims, w1, 0.0), sims)


scored_lists = st.lists(st.builds(Scored, st.integers(1, 10_000), st.integers(1, 8),
                                  similarities, st.floats(-1, 1)),
                        max_size=60, unique_by=lambda s: s.passage_id)


@given(scored_lists, st.integers(1, 50))
def test_p_8_4_ranking_is_capped_sorted_and_deterministic(items, top_k):
    """P-8.4 Invariant: at most top_k, at most 3 per source, score descending, ties by ID."""
    ranked = rank_passages(items, top_k)
    assert len(ranked) <= top_k
    assert max([sum(1 for r in ranked if r.source_id == s) for s in range(1, 9)]) <= 3
    keys = [(-r.score, r.passage_id) for r in ranked]
    assert keys == sorted(keys)
    assert rank_passages(list(reversed(items)), top_k) == ranked


tag_sets = st.sets(st.integers(1, 10), max_size=4)


@given(st.sampled_from(list(SourceKind)), tag_sets, st.one_of(st.none(), tag_sets))
def test_p_8_5_lecture_filter(kind, tags, lectures):
    """P-8.5 Invariant: allowed exactly when untagged, a website source, no filter, or tagged
    to a lecture in the set."""
    allowed = lecture_filter_allows(kind, tags, lectures)
    expected = (not lectures or kind is SourceKind.website or not tags
                or bool(tags & lectures))
    assert allowed == expected


def test_clean_query():
    assert clean_query("  what is a heap?  ") == "what is a heap?"
    assert clean_query("") is None and clean_query("   ") is None and clean_query(None) is None
    assert clean_query("x" * QUERY_MAX_CHARS) is not None
    assert clean_query("x" * (QUERY_MAX_CHARS + 1)) is None


def test_cosine_examples():
    q = np.array([1.0, 0.0])
    sims = cosine_similarities(q, np.array([[1.0, 0.0], [0.0, 0.0], [-3.0, 0.0], [1.0, 1.0]]))
    assert sims.tolist() == pytest.approx([1.0, 0.0, -1.0, 2 ** -0.5])
    assert cosine_similarities(q, np.zeros((0, 2))).shape == (0,)


def test_trust_breaks_a_near_tie_but_not_relevance():
    near_tie = combine_scores(np.array([0.70, 0.69]), np.array([1.0, 2.75]))
    assert near_tie[1] > near_tie[0]
    far = combine_scores(np.array([0.9, 0.3]), np.array([0.5, 3.0]))
    assert far[0] > far[1]
