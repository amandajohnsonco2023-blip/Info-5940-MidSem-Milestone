"""ConflictService against a real SQLite database with a scripted model (plan Step 10).

US-8.1, US-8.2, US-6.2; BR-U3-5 to 9; P-11.6 end to end.
"""

import pytest
from sqlmodel import select

from app.conflicts.enums import ConflictStatus, VersionLabel
from app.conflicts.grouping import VersionGrouping
from app.conflicts.models import Conflict, ConflictResolution, ConflictSupport, ConflictVersion
from app.conflicts.service import ConflictService
from app.courses.enums import CourseRole
from app.errors import NotFound, PermissionDenied, ValidationFailed
from app.llm.types import ModelUnavailableError
from app.retrieval.views import RetrievedPassage
from app.sources.enums import SourceKind
from app.sources.models import Source
from app.sources.service import SourceService
from app.trust.models import AgreementRecord, Endorsement
from tests.helpers import add_member, context, make_user
from tests.u2_helpers import lecture_ids, make_world, set_outline
from tests.u3_helpers import add_source, first_passage, grouping, model, records, weight_of

LOG = "Binary search runs in O(log n) time."
LINEAR = "Binary search runs in O(n) time."


@pytest.fixture
def world(session):
    w = make_world(session)
    w.third = make_user(session, name="Sam Ortiz")
    add_member(session, w.third, w.course, CourseRole.student)
    return w


@pytest.fixture
def fake():
    return model()


@pytest.fixture
def conflicts(session, clock, fake):
    return ConflictService(session, clock, fake)


def retrieved(session, ctx, sources: list[Source]) -> list[RetrievedPassage]:
    public = {p.id: p for p in SourceService(session, None).present_many(ctx, sources)}
    result = []
    for source in sources:
        passage = first_passage(session, source.id)
        result.append(RetrievedPassage(passage.id, passage.text, 0.9, 0.9, public[source.id]))
    return result


@pytest.fixture
def notes(session, world):
    """a and b say O(log n); c says O(n)."""
    a = add_source(session, world.course.id, LOG, uploader_id=world.student.id)
    b = add_source(session, world.course.id, LOG, uploader_id=world.other.id)
    c = add_source(session, world.course.id, LINEAR, uploader_id=world.third.id)
    return a, b, c


def script_two_one(session, fake, a, b, c):
    pa, pb, pc = (first_passage(session, s.id).id for s in (a, b, c))
    fake.queue_structured(VersionGrouping, grouping(("O(log n)", [pa, pb]), ("O(n)", [pc])))


def test_one_source_makes_no_model_call(session, world, conflicts, fake, notes):
    a, _, _ = notes
    result = conflicts.compare(world.prof, "Binary search", retrieved(session, world.prof, [a]))
    assert not result.found and fake.count("structured") == 0


def test_wording_only_is_not_a_conflict(session, world, conflicts, fake, notes):
    fake.queue_structured(VersionGrouping, grouping(factual=False))
    result = conflicts.compare(world.prof, "Binary search",
                               retrieved(session, world.prof, list(notes)))
    assert not result.found
    assert session.exec(select(Conflict)).all() == []


def test_majority_is_stored_and_moves_weights(session, world, conflicts, fake, notes):
    a, b, c = notes
    script_two_one(session, fake, a, b, c)
    result = conflicts.compare(world.prof, "Binary search",
                               retrieved(session, world.prof, [a, b, c]))
    assert result.found
    view = result.conflict
    assert [v.statement for v in view.versions] == ["O(log n)", "O(n)"]
    assert view.versions[0].labels == (VersionLabel.more_common,)
    assert [v.count for v in view.versions] == [2, 1] and not view.split
    assert records(session) == {(view.id, a.id): "agreed", (view.id, b.id): "agreed",
                                (view.id, c.id): "disagreed"}
    assert weight_of(session, a.id) == pytest.approx(1.1)
    assert weight_of(session, c.id) == pytest.approx(0.9)
    prompt = fake.calls[-1][1]["messages"][0].text
    assert "Priya" not in prompt and a.title not in prompt  # no names or titles (BR-U3-5.3)


def test_p_11_6_recomparing_replaces_records_and_never_inflates(session, world, conflicts, fake,
                                                                 notes):
    """P-11.6 Idempotence (end to end): the same comparison twice, under a differently written
    topic, keeps one conflict and one record per source."""
    a, b, c = notes
    passages = retrieved(session, world.prof, [a, b, c])
    script_two_one(session, fake, a, b, c)
    first = conflicts.compare(world.prof, "Binary search", passages).conflict
    script_two_one(session, fake, a, b, c)
    second = conflicts.compare(world.prof, "  binary   SEARCH! ", passages).conflict
    assert second.id == first.id
    assert len(session.exec(select(Conflict)).all()) == 1
    assert len(records(session)) == 3
    assert weight_of(session, a.id) == pytest.approx(1.1)


def test_a_tie_is_split_and_writes_no_records(session, world, conflicts, fake, notes):
    a, _, c = notes
    pa, pc = first_passage(session, a.id).id, first_passage(session, c.id).id
    fake.queue_structured(VersionGrouping, grouping(("O(log n)", [pa]), ("O(n)", [pc])))
    view = conflicts.compare(world.prof, "Binary search",
                             retrieved(session, world.prof, [a, c])).conflict
    assert view.split and all(VersionLabel.more_common not in v.labels for v in view.versions)
    assert records(session) == {}
    assert weight_of(session, a.id) == 1.0


def test_instructor_material_is_authoritative_and_gets_no_record(session, world, conflicts,
                                                                 fake, notes):
    a, b, _ = notes
    material = add_source(session, world.course.id, LINEAR, kind=SourceKind.professor_material,
                          uploader_id=world.instructor.id)
    pa, pb, pm = (first_passage(session, s.id).id for s in (a, b, material))
    fake.queue_structured(VersionGrouping, grouping(("O(log n)", [pa, pb]), ("O(n)", [pm])))
    view = conflicts.compare(world.prof, "Binary search",
                             retrieved(session, world.prof, [a, b, material])).conflict
    by_statement = {v.statement: v for v in view.versions}
    assert VersionLabel.authoritative in by_statement["O(n)"].labels
    assert VersionLabel.more_common in by_statement["O(log n)"].labels
    assert (view.id, material.id) not in records(session)
    assert weight_of(session, material.id) == 3.0


def test_resolve_with_endorse_overrides_the_majority(session, world, conflicts, fake, notes):
    a, b, c = notes
    script_two_one(session, fake, a, b, c)
    view = conflicts.compare(world.prof, "Binary search",
                             retrieved(session, world.prof, [a, b, c])).conflict
    minority = next(v for v in view.versions if v.statement == "O(n)")
    resolved = conflicts.resolve(world.prof, view.id, minority.id, endorse=True)
    assert resolved.status is ConflictStatus.resolved
    assert resolved.versions[0].id == minority.id and resolved.versions[0].chosen
    assert VersionLabel.resolved in resolved.versions[0].labels
    assert records(session)[(view.id, c.id)] == "agreed"
    assert records(session)[(view.id, a.id)] == "disagreed"
    assert weight_of(session, c.id) == pytest.approx(1 + 0.5 + 0.1)
    assert session.exec(select(Endorsement.source_id)).all() == [c.id]
    majority = next(v for v in view.versions if v.statement == "O(log n)")
    changed = conflicts.resolve(world.prof, view.id, majority.id, endorse=False)
    assert changed.chosen.id == majority.id
    assert records(session)[(view.id, c.id)] == "disagreed"
    assert len(session.exec(select(ConflictResolution)).all()) == 1
    assert session.exec(select(Endorsement.source_id)).all() == [c.id]  # not removed


def test_a_resolved_conflict_is_not_reopened(session, world, conflicts, fake, notes):
    a, b, c = notes
    passages = retrieved(session, world.prof, [a, b, c])
    script_two_one(session, fake, a, b, c)
    view = conflicts.compare(world.prof, "Binary search", passages).conflict
    conflicts.resolve(world.prof, view.id, view.versions[1].id, endorse=False)
    calls = fake.count("structured")
    again = conflicts.compare(world.prof, "Binary search", passages)
    assert again.found and again.conflict.status is ConflictStatus.resolved
    assert fake.count("structured") == calls  # no model call for a resolved key


def test_students_cannot_list_or_resolve(session, world, conflicts, fake, notes):
    a, b, c = notes
    script_two_one(session, fake, a, b, c)
    view = conflicts.compare(world.prof, "Binary search",
                             retrieved(session, world.prof, [a, b, c])).conflict
    with pytest.raises(PermissionDenied):
        conflicts.list_conflicts(world.me)
    with pytest.raises(PermissionDenied):
        conflicts.resolve(world.me, view.id, view.versions[0].id, endorse=False)
    with pytest.raises(ValidationFailed):
        conflicts.resolve(world.prof, view.id, 999_999, endorse=False)
    with pytest.raises(NotFound):
        conflicts.get(world.prof, 999_999)


def test_listing_and_filters(session, clock, world, conflicts, fake, notes):
    set_outline(session, clock, world.course.id)
    lec = lecture_ids(session, world.course.id)
    a, b, c = notes
    passages = retrieved(session, world.prof, [a, b, c])
    script_two_one(session, fake, a, b, c)
    with_lecture = conflicts.compare(world.prof, "Search", passages, lecture_id=lec[1]).conflict
    script_two_one(session, fake, a, b, c)
    general = conflicts.compare(world.prof, "Search", passages).conflict
    assert with_lecture.id != general.id  # same topic, different lecture: different key
    assert {v.id for v in conflicts.list_conflicts(world.prof)} == {with_lecture.id, general.id}
    assert [v.id for v in conflicts.list_conflicts(world.prof, lecture_id=lec[1])] == [
        with_lecture.id]
    assert [v.id for v in conflicts.list_conflicts(world.prof, no_lecture=True)] == [general.id]
    assert conflicts.list_conflicts(world.prof, status=ConflictStatus.resolved) == []
    assert conflicts.open_count(world.course.id) == 2
    conflicts.resolve(world.prof, general.id, general.versions[0].id, endorse=False)
    resolved = conflicts.resolved_for_lectures(world.me, [lec[2]])
    assert [r.conflict_id for r in resolved] == [general.id]  # no-lecture conflicts included
    assert resolved[0].chosen.statement == "O(log n)" and len(resolved[0].others) == 1
    with pytest.raises(NotFound):
        conflicts.compare(world.prof, "Search", passages, lecture_id=999_999)


def test_deleting_one_side_removes_the_conflict(session, clock, world, conflicts, fake, notes):
    a, b, c = notes
    script_two_one(session, fake, a, b, c)
    conflicts.compare(world.prof, "Binary search", retrieved(session, world.prof, [a, b, c]))
    third = context(world.third, world.course, CourseRole.student)
    SourceService(session, clock).delete(third, c.id)
    session.expire_all()
    for table in (Conflict, ConflictVersion, ConflictSupport, AgreementRecord):
        assert session.exec(select(table)).all() == []
    assert weight_of(session, a.id) == 1.0 and weight_of(session, b.id) == 1.0


def test_deleting_the_chosen_side_reopens_a_larger_conflict(session, clock, world, conflicts,
                                                            fake, notes):
    a, b, c = notes
    d = add_source(session, world.course.id, "Binary search is O(1).",
                   uploader_id=world.student.id)
    pa, pb, pc, pd = (first_passage(session, s.id).id for s in (a, b, c, d))
    fake.queue_structured(VersionGrouping, grouping(("O(log n)", [pa, pb]), ("O(n)", [pc]),
                                                    ("O(1)", [pd])))
    view = conflicts.compare(world.prof, "Binary search",
                             retrieved(session, world.prof, [a, b, c, d])).conflict
    chosen = next(v for v in view.versions if v.statement == "O(1)")
    conflicts.resolve(world.prof, view.id, chosen.id, endorse=False)
    SourceService(session, clock).delete(world.me, d.id)
    after = conflicts.get(world.prof, view.id)
    assert after.status is ConflictStatus.open and after.chosen is None
    assert [v.statement for v in after.versions] == ["O(log n)", "O(n)"]
    assert records(session, view.id) == {(view.id, a.id): "agreed",
                                         (view.id, b.id): "agreed",
                                         (view.id, c.id): "disagreed"}


def test_model_failure_stores_nothing(session, world, conflicts, fake, notes):
    fake.queue_structured(VersionGrouping, ModelUnavailableError())
    with pytest.raises(ModelUnavailableError):
        conflicts.compare(world.prof, "Binary search",
                          retrieved(session, world.prof, list(notes)))
    assert session.exec(select(Conflict)).all() == []


def test_topic_validation(session, world, conflicts, notes):
    passages = retrieved(session, world.prof, list(notes))
    for topic in ("", "   ", "!!!", "x" * 201):
        with pytest.raises(ValidationFailed):
            conflicts.compare(world.prof, topic, passages)


def test_refresh_removing_the_lecture_keeps_the_conflict(session, clock, world, conflicts, fake,
                                                         notes):
    set_outline(session, clock, world.course.id, numbers=(1, 2, 3))
    lec = lecture_ids(session, world.course.id)
    a, b, c = notes
    script_two_one(session, fake, a, b, c)
    view = conflicts.compare(world.prof, "Binary search",
                             retrieved(session, world.prof, [a, b, c]), lecture_id=lec[3]).conflict
    set_outline(session, clock, world.course.id, numbers=(1, 2))
    session.expire_all()
    assert session.get(Conflict, view.id).lecture_id is None
    assert conflicts.get(world.prof, view.id).lecture is None
