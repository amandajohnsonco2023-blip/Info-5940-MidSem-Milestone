"""RetrievalService against a real SQLite database (plan Step 10; BR-U3-4; US-6.2).

FakeModelClient vectors are bag-of-words hashes, so passages sharing the query's words are
the most similar.
"""

import pytest

from app.errors import ValidationFailed
from app.llm.types import EmbedTask, ModelUnavailableError
from app.retrieval.service import RetrievalService
from app.sources.enums import IndexingStatus, SourceKind
from app.trust.service import TrustService
from tests.u2_helpers import lecture_ids, make_world, set_outline
from tests.u3_helpers import add_source, model

HEAP = "Binary heaps keep the smallest key at the root of the tree."
HASH = "Hash tables resolve collisions with chaining or open addressing."


@pytest.fixture
def world(session):
    return make_world(session)


@pytest.fixture
def fake():
    return model()


@pytest.fixture
def retrieval(session, fake):
    return RetrievalService(session, fake)


def ids(results):
    return [r.source_id for r in results]


def test_most_relevant_first_and_query_embedded_as_a_query(session, world, retrieval, fake):
    heap = add_source(session, world.course.id, HEAP, uploader_id=world.student.id)
    table = add_source(session, world.course.id, HASH, uploader_id=world.other.id)
    results = retrieval.search(world.course.id, "heaps smallest key root", world.me)
    assert ids(results)[0] == heap.id and table.id in ids(results)
    assert results[0].similarity > results[1].similarity
    assert fake.calls[-1] == ("embed", {"texts": ["heaps smallest key root"],
                                        "task": EmbedTask.query})


def test_only_indexed_sources_are_searched(session, world, retrieval):
    add_source(session, world.course.id, HEAP, status=IndexingStatus.pending)
    add_source(session, world.course.id, HEAP, status=IndexingStatus.processing)
    ready = add_source(session, world.course.id, HASH)
    assert ids(retrieval.search(world.course.id, "heaps", world.me)) == [ready.id]


def test_lecture_filter_keeps_untagged_and_website_sources(session, clock, world, retrieval):
    set_outline(session, clock, world.course.id)
    lec = lecture_ids(session, world.course.id)
    in_set = add_source(session, world.course.id, HEAP, lecture_ids=[lec[1]])
    both = add_source(session, world.course.id, HEAP, lecture_ids=[lec[1], lec[2]])
    outside = add_source(session, world.course.id, HEAP, lecture_ids=[lec[2]])
    untagged = add_source(session, world.course.id, HEAP)
    website = add_source(session, world.course.id, HEAP, kind=SourceKind.website)
    found = set(ids(retrieval.search(world.course.id, "heaps", world.me, lecture_ids=[lec[1]])))
    assert found == {in_set.id, both.id, untagged.id, website.id}
    assert outside.id not in found
    everything = set(ids(retrieval.search(world.course.id, "heaps", world.me, lecture_ids=[])))
    assert outside.id in everything


def test_kind_filter(session, world, retrieval):
    add_source(session, world.course.id, HEAP)
    material = add_source(session, world.course.id, HEAP, kind=SourceKind.professor_material,
                          uploader_id=world.instructor.id)
    found = retrieval.search(world.course.id, "heaps", world.me,
                             kinds={SourceKind.professor_material})
    assert ids(found) == [material.id]
    assert retrieval.search(world.course.id, "heaps", world.me, kinds=set()) == []


def test_at_most_three_passages_per_source(session, world, retrieval):
    long_note = add_source(session, world.course.id, HEAP * 5,
                           passages=[f"{HEAP} part {i}" for i in range(6)])
    other = add_source(session, world.course.id, HASH)
    results = retrieval.search(world.course.id, "heaps smallest key", world.me, top_k=12)
    assert ids(results).count(long_note.id) == 3
    assert other.id in ids(results)
    assert len(retrieval.search(world.course.id, "heaps", world.me, top_k=2)) == 2


def test_trust_breaks_a_tie_between_equally_relevant_notes(session, clock, world, retrieval):
    """US-6.2: equally relevant notes, the endorsed one ranks first."""
    plain = add_source(session, world.course.id, HEAP, uploader_id=world.student.id)
    endorsed = add_source(session, world.course.id, HEAP, uploader_id=world.other.id)
    TrustService(session, clock).set_endorsement(world.prof, endorsed.id, True)
    results = retrieval.search(world.course.id, "heaps smallest key root", world.me)
    assert ids(results)[:2] == [endorsed.id, plain.id]
    assert results[0].similarity == pytest.approx(results[1].similarity)
    assert results[0].score > results[1].score


def test_empty_course_makes_no_model_call(session, world, retrieval, fake):
    assert retrieval.search(world.course.id, "anything", world.me) == []
    assert fake.count("embed") == 0


def test_anonymous_uploaders_stay_anonymous(session, world, retrieval):
    add_source(session, world.course.id, HEAP, uploader_id=world.student.id, anonymous=True)
    seen_by_classmate = retrieval.search(world.course.id, "heaps", world.classmate)[0]
    assert seen_by_classmate.public_source.author_label == "Anonymous classmate"
    assert "Priya" not in repr(seen_by_classmate)
    seen_by_staff = retrieval.search(world.course.id, "heaps", world.prof)[0]
    assert "Priya Raman" in seen_by_staff.public_source.author_label


def test_errors(session, world, retrieval, fake):
    add_source(session, world.course.id, HEAP)
    with pytest.raises(ValidationFailed):
        retrieval.search(world.course.id, "   ", world.me)
    with pytest.raises(ValidationFailed):
        retrieval.search(world.course.id, "x" * 2001, world.me)
    with pytest.raises(ValidationFailed):
        retrieval.search(world.course.id, "heaps", world.me, top_k=0)
    fake.fail_embed()
    with pytest.raises(ModelUnavailableError):
        retrieval.search(world.course.id, "heaps", world.me)


def test_passages_with_another_dimension_are_skipped(session, world, retrieval):
    add_source(session, world.course.id, HEAP, dim=8)  # e.g. indexed with another model
    good = add_source(session, world.course.id, HEAP)
    assert ids(retrieval.search(world.course.id, "heaps", world.me)) == [good.id]
