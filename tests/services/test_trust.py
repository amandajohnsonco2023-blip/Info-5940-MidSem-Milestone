"""TrustService and WeightService against a real SQLite database (plan Step 10).

US-5.1, US-5.2, US-5.3, US-6.2; BR-U3-1 to 3; P-7.8. U2 integration: uploads get their
initial weight and deletes remove trust rows (BR-U3-9).
"""

import dataclasses

import pytest
from sqlmodel import select

from app.errors import NotFound, PermissionDenied
from app.sources.enums import SourceKind
from app.sources.models import Source
from app.trust.models import Endorsement, SlidesFlag, Upvote
from app.trust.rules import MSG_INSTRUCTOR_MATERIAL, MSG_OWN_FLAG, MSG_OWN_UPVOTE
from app.trust.service import TrustService, WeightService
from tests.helpers import make_course, make_user
from tests.u2_helpers import make_world, services, upload
from tests.u3_helpers import add_source, weight_of


@pytest.fixture
def world(session):
    return make_world(session)


@pytest.fixture
def trust(session, clock):
    return TrustService(session, clock)


@pytest.fixture
def note(session, world):
    return add_source(session, world.course.id, "Heaps keep the smallest item on top.",
                      uploader_id=world.student.id, anonymous=True)


def test_upvote_toggles_and_changes_the_weight(session, world, trust, note):
    assert trust.toggle_upvote(world.classmate, note.id) is True
    assert weight_of(session, note.id) == pytest.approx(1 + 0.5 / 6)
    assert trust.toggle_upvote(world.prof, note.id) is True  # instructors may upvote too
    assert weight_of(session, note.id) == pytest.approx(1 + 0.5 * 2 / 7)
    assert trust.toggle_upvote(world.classmate, note.id) is False
    assert trust.toggle_upvote(world.prof, note.id) is False
    assert weight_of(session, note.id) == 1.0
    assert session.exec(select(Upvote)).all() == []


def test_own_note_and_instructor_material_refuse_signals(session, world, trust, note):
    with pytest.raises(PermissionDenied) as own:
        trust.toggle_upvote(world.me, note.id)
    assert own.value.message == MSG_OWN_UPVOTE
    with pytest.raises(PermissionDenied) as own_flag:
        trust.toggle_slides_flag(world.me, note.id)
    assert own_flag.value.message == MSG_OWN_FLAG
    material = add_source(session, world.course.id, "Official notes",
                          kind=SourceKind.professor_material, uploader_id=world.instructor.id)
    for action in (lambda: trust.toggle_upvote(world.me, material.id),
                   lambda: trust.toggle_slides_flag(world.me, material.id),
                   lambda: trust.set_endorsement(world.prof, material.id, True)):
        with pytest.raises(PermissionDenied) as denied:
            action()
        assert denied.value.message == MSG_INSTRUCTOR_MATERIAL
    assert weight_of(session, material.id) == 3.0


def test_slides_flag_is_for_students_only(session, world, trust, note):
    assert trust.toggle_slides_flag(world.classmate, note.id) is True
    assert weight_of(session, note.id) == pytest.approx(1 + 0.25 / 4)
    with pytest.raises(PermissionDenied):
        trust.toggle_slides_flag(world.prof, note.id)
    assert trust.toggle_slides_flag(world.classmate, note.id) is False
    assert session.exec(select(SlidesFlag)).all() == []


def test_endorsement_is_idempotent_and_staff_only(session, world, trust, note):
    with pytest.raises(PermissionDenied):
        trust.set_endorsement(world.classmate, note.id, True)
    trust.set_endorsement(world.prof, note.id, True)
    trust.set_endorsement(world.prof, note.id, True)
    assert len(session.exec(select(Endorsement)).all()) == 1
    assert weight_of(session, note.id) == 1.5
    assert trust.course_has_endorsements(world.course.id)
    second = make_user(session, instructor=True)
    other_course = make_course(session, second)
    assert not trust.course_has_endorsements(other_course.id)
    trust.set_endorsement(world.prof, note.id, False)
    trust.set_endorsement(world.prof, note.id, False)
    assert weight_of(session, note.id) == 1.0
    assert not trust.course_has_endorsements(world.course.id)


def test_website_sources_take_signals(session, world, trust):
    page = add_source(session, world.course.id, "Course page", kind=SourceKind.website)
    assert trust.toggle_upvote(world.me, page.id) is True
    assert trust.toggle_slides_flag(world.me, page.id) is True
    trust.set_endorsement(world.prof, page.id, True)
    summary = trust.trust_summary(world.me, page.id)
    assert (summary.upvotes, summary.flags, summary.endorsed) == (1, 1, True)
    assert not summary.own_source and summary.signals_apply


def test_sources_of_other_courses_are_not_found(session, world, trust):
    second = make_user(session, instructor=True)
    other_course = make_course(session, second)
    elsewhere = add_source(session, other_course.id, "Elsewhere", uploader_id=second.id)
    with pytest.raises(NotFound):
        trust.toggle_upvote(world.me, elsewhere.id)
    with pytest.raises(NotFound):
        trust.trust_summary(world.me, elsewhere.id)


def test_trust_summaries_hold_counts_and_never_names(session, world, trust, note):
    trust.toggle_upvote(world.classmate, note.id)
    trust.toggle_slides_flag(world.classmate, note.id)
    mine = trust.trust_summaries(world.me)[note.id]
    theirs = trust.trust_summaries(world.classmate)[note.id]
    staff = trust.trust_summaries(world.prof)[note.id]
    assert mine.own_source and not mine.can_upvote and not mine.can_flag
    assert theirs.upvoted_by_me and theirs.flagged_by_me and theirs.can_upvote
    assert staff.can_endorse and not staff.can_flag and staff.can_upvote
    values = " ".join(str(v) for v in dataclasses.asdict(theirs).values())
    for name in ("Priya", "Jordan", "Rivera", world.student.email):
        assert name not in values
    assert trust.trust_summaries(world.me, []) == {}


def test_p_7_8_startup_recompute_is_idempotent_and_backfills(session, world, trust, note):
    """P-7.8 Idempotence: recomputing twice stores the same weights; sources saved before U3
    (instructor material at U2's default 1.0) get their real weight."""
    material = add_source(session, world.course.id, "Slides", kind=SourceKind.professor_material,
                          uploader_id=world.instructor.id)
    material.weight = 1.0  # as U2 stored it before U3 existed
    session.add(material)
    session.commit()
    trust.toggle_upvote(world.classmate, note.id)
    note_row = session.get(Source, note.id)
    note_row.weight = 2.0  # stale value, e.g. after a constant changed
    session.add(note_row)
    session.commit()
    weights = WeightService(session)
    assert weights.recompute_all() == 2
    first = (weight_of(session, material.id), weight_of(session, note.id))
    weights.recompute_all()
    assert (weight_of(session, material.id), weight_of(session, note.id)) == first
    assert first == (3.0, pytest.approx(1 + 0.5 / 6))


def test_get_weights_and_ranking_explanation(session, world, trust, note):
    trust.set_endorsement(world.prof, note.id, True)
    got = WeightService(session).get_weights([note.id])[note.id]
    assert (got.weight, got.endorsed, got.upvotes) == (1.5, True, 0)
    explanation = WeightService(session).ranking_explanation()
    assert explanation.precedence[0] == "Instructor material"
    assert any("2.75" in line for line in explanation.lines)


def test_uploaded_instructor_material_starts_at_the_top_weight(session, session_factory, clock,
                                                               world):
    service, _ = services(session, session_factory, clock)
    material, _ = upload(service, world.prof, title="Official notes")
    student_note, _ = upload(service, world.me, title="My notes")
    assert weight_of(session, material.id) == 3.0
    assert weight_of(session, student_note.id) == 1.0


def test_delete_removes_trust_rows(session, session_factory, clock, world, trust):
    service, _ = services(session, session_factory, clock)
    student_note, _ = upload(service, world.me)
    trust.toggle_upvote(world.classmate, student_note.id)
    trust.toggle_slides_flag(world.classmate, student_note.id)
    trust.set_endorsement(world.prof, student_note.id, True)
    service.delete(world.me, student_note.id)
    session.expire_all()
    for model in (Upvote, SlidesFlag, Endorsement):
        assert session.exec(select(model)).all() == []


def test_replace_keeps_signals_and_weight(session, session_factory, clock, world, trust):
    from app.sources.service import UploadedFile

    service, _ = services(session, session_factory, clock)
    student_note, _ = upload(service, world.me)
    trust.toggle_upvote(world.classmate, student_note.id)
    before = weight_of(session, student_note.id)
    service.replace_file(world.me, student_note.id,
                         UploadedFile("v2.md", b"# Version two\n\nNew text about nodes.\n"))
    session.expire_all()
    assert len(session.exec(select(Upvote)).all()) == 1
    assert weight_of(session, student_note.id) == before
