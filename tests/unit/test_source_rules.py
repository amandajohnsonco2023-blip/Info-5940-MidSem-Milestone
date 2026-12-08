"""Source pure rules: presenter, permissions, re-tag effects, hashes (P-5.1 to P-5.5)."""

from dataclasses import asdict
from types import SimpleNamespace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.courses.enums import CourseRole
from app.sources.enums import IndexingStatus, SourceAction, SourceKind
from app.sources.presenter import (
    ANONYMOUS,
    YOU_ANONYMOUS,
    author_label,
    present_detail,
    present_source,
)
from app.sources.rules import can_source_action, content_hash, hash_key, retag_effects
from tests.strategies import removed_lecture_sets, source_and_viewer, tag_maps

STUDENT, INSTRUCTOR = CourseRole.student, CourseRole.course_instructor


@given(source_and_viewer())
def test_p_5_1_anonymous_names_never_reach_other_students(case):
    """P-5.1 (invariant): no name or uploader_id in the view for another student."""
    source, viewer, name = case
    view = present_source(source, name, viewer)
    assert "uploader_id" not in asdict(view)
    others_see = (source.kind is SourceKind.student_note and source.anonymous
                  and viewer.role is STUDENT and viewer.user.id != source.uploader_id)
    if others_see:
        assert view.author_label == ANONYMOUS
        assert name not in repr(asdict(view))


@given(source_and_viewer())
def test_p_5_2_presenter_oracle(case):
    """P-5.2 (oracle): the author label table of BR-U2-10."""
    source, viewer, name = case
    label = present_source(source, name, viewer).author_label
    mine = source.uploader_id == viewer.user.id
    if source.kind is SourceKind.website:
        expected = "Course website"
    elif source.kind is SourceKind.professor_material or not source.anonymous:
        expected = name
    elif mine:
        expected = YOU_ANONYMOUS
    elif viewer.role is INSTRUCTOR:
        expected = f"{name} (shown to students as Anonymous classmate)"
    else:
        expected = ANONYMOUS
    assert label == expected
    if viewer.role is INSTRUCTOR and source.kind is not SourceKind.website:
        assert name in label or label == YOU_ANONYMOUS


def test_retag_badge_only_for_the_uploader():
    source = SimpleNamespace(id=1, course_id=1, kind=SourceKind.student_note, uploader_id=7,
                             anonymous=False, title="t", indexing_status=IndexingStatus.indexed,
                             retag_needed=True, created_at=None, updated_at=None)
    me = SimpleNamespace(user=SimpleNamespace(id=7), role=STUDENT)
    other = SimpleNamespace(user=SimpleNamespace(id=8), role=INSTRUCTOR)
    assert present_source(source, "A", me).retag_needed is True
    assert present_source(source, "A", other).retag_needed is False


def test_website_sources_get_an_origin_label():
    source = SimpleNamespace(id=1, course_id=1, kind=SourceKind.website, uploader_id=None,
                             anonymous=False, title="lec07.pdf", retag_needed=False,
                             indexing_status=IndexingStatus.indexed, created_at=None,
                             updated_at=None)
    viewer = SimpleNamespace(user=SimpleNamespace(id=1), role=STUDENT)
    assert present_source(source, None, viewer).origin_label == "Course website: lec07.pdf"


def test_detail_permissions_follow_the_table():
    source = SimpleNamespace(id=1, course_id=1, kind=SourceKind.student_note, uploader_id=7,
                             anonymous=True, title="t", indexing_status="pending",
                             retag_needed=False, created_at=None, updated_at=None, text="x",
                             original_filename="a.md", origin_url=None, processing_job_id=None)
    owner = SimpleNamespace(user=SimpleNamespace(id=7), role=STUDENT)
    ta = SimpleNamespace(user=SimpleNamespace(id=9), role=INSTRUCTOR)
    mine = present_detail(source, "A", owner, (), has_schedule=False)
    assert mine.can_replace and mine.can_delete and mine.can_change_name and mine.can_retry
    assert not mine.can_edit_tags  # no schedule, no tag step (US-3.4)
    theirs = present_detail(source, "A", ta, (), has_schedule=True)
    assert theirs.can_retry and not (theirs.can_replace or theirs.can_delete
                                     or theirs.can_edit_tags or theirs.can_change_name)


def test_author_label_examples():
    assert author_label(SourceKind.professor_material, False, "Prof X", STUDENT, False) == "Prof X"
    assert author_label(SourceKind.student_note, True, "Ann", STUDENT, False) == ANONYMOUS


# --- permissions (P-5.5) --------------------------------------------------------------------

EXPECTED = {
    # (action, kind): who may (uploader, instructor)
    SourceAction.edit_tags: {"uploader"},
    SourceAction.replace: {"uploader"},
    SourceAction.delete: {"uploader"},
    SourceAction.retry: {"uploader", "instructor"},
}


@given(st.sampled_from(list(SourceAction)), st.sampled_from([None, STUDENT, INSTRUCTOR]),
       st.booleans(), st.sampled_from(list(SourceKind)))
def test_p_5_5_permission_table(action, role, is_uploader, kind):
    """P-5.5 (oracle, invariant): the table in business rules section 2."""
    if kind is SourceKind.website:
        is_uploader = False
    allowed = can_source_action(action, role, is_uploader, kind)
    if role is None:
        expected = False
    elif action is SourceAction.view:
        expected = True
    elif kind is SourceKind.website:
        expected = action is SourceAction.retry and role is INSTRUCTOR
    elif action is SourceAction.change_name:
        expected = is_uploader and kind is SourceKind.student_note
    else:
        who = EXPECTED[action]
        expected = (is_uploader and "uploader" in who) or (role is INSTRUCTOR
                                                          and "instructor" in who)
    assert allowed == expected
    if role is STUDENT and allowed:
        assert can_source_action(action, INSTRUCTOR, is_uploader, kind)


# --- re-tag effects (P-5.3) -----------------------------------------------------------------


@given(tag_maps, removed_lecture_sets)
def test_p_5_3_retag_effects(tags, removed):
    """P-5.3 (oracle, idempotence)."""
    deleted, flagged = retag_effects(tags, removed)
    for source_id, lecture_ids in tags.items():
        assert deleted.get(source_id, set()) == lecture_ids & removed
        assert (source_id in flagged) == (bool(lecture_ids) and lecture_ids <= removed)
    remaining = {s: t - deleted.get(s, set()) for s, t in tags.items()}
    again_deleted, again_flagged = retag_effects(remaining, removed)
    assert again_deleted == {} and again_flagged == set()


def test_retag_examples():
    deleted, flagged = retag_effects({1: {5}, 2: {5, 6}, 3: set(), 4: {7}}, {5})
    assert deleted == {1: {5}, 2: {5}} and flagged == {1}


# --- hashes (P-5.4) -------------------------------------------------------------------------

_spacing = st.text(" \t\n\r\f", min_size=1, max_size=3)


@given(st.lists(st.text("abcXYZ.é", min_size=1, max_size=8), min_size=1, max_size=8), st.data())
def test_p_5_4_hash_ignores_case_and_whitespace(words, data):
    """P-5.4 (idempotence, invariant)."""
    plain = " ".join(words)
    messy = data.draw(_spacing).join(w.upper() for w in words) + data.draw(_spacing)
    assert hash_key(hash_key(messy)) == hash_key(messy)
    assert content_hash(plain) == content_hash(messy)


def test_hash_differs_for_different_text():
    assert content_hash("node next") != content_hash("node prev")


@pytest.mark.parametrize("role", [STUDENT, INSTRUCTOR])
def test_non_members_can_do_nothing(role):
    assert not can_source_action(SourceAction.view, None, True, SourceKind.student_note)
