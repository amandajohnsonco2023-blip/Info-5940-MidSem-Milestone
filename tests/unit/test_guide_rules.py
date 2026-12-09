"""Guide pure rules: scope keys and labels (business-rules 13.5; BR-U4-8.1)."""

import pytest
from hypothesis import given

from app.guides.scopes import (
    WHOLE_LABEL,
    GuideScopeChoice,
    GuideScopeKind,
    scope_from_key,
    scope_key,
    scope_label,
)
from tests.strategies import guide_scopes


@given(guide_scopes)
def test_scope_key_round_trip(choice):
    """Round-trip: scope_from_key(scope_key(s)) == s."""
    assert scope_from_key(scope_key(choice)) == choice


@pytest.mark.parametrize("key", ["", "exam:", "exam:x", "exam:0", "range:3", "range:a-b",
                                 "range:0-2", "whole:1", "other:1"])
def test_bad_keys_raise(key):
    with pytest.raises(ValueError):
        scope_from_key(key)


@pytest.mark.parametrize("kwargs", [
    {"kind": GuideScopeKind.exam}, {"kind": GuideScopeKind.exam, "exam_id": 1, "first": 1},
    {"kind": GuideScopeKind.range, "first": 1}, {"kind": GuideScopeKind.whole_course,
                                                 "exam_id": 2},
])
def test_invalid_choices(kwargs):
    with pytest.raises(ValueError):
        GuideScopeChoice(**kwargs)


def test_labels():
    assert scope_label(GuideScopeChoice.exam(4), [1, 2, 8], "Prelim 1") == "Prelim 1 (Lectures 1-8)"
    assert scope_label(GuideScopeChoice.range(3, 7), [3, 4, 5, 6, 7]) == "Lectures 3-7"
    assert scope_label(GuideScopeChoice.range(5, 5), [5]) == "Lecture 5"
    assert scope_label(GuideScopeChoice.whole(), []) == WHOLE_LABEL
