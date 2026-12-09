"""CP3 Trust and Retrieval (unit-of-work-dependency.md section 3; plan Step 16).

Offline, end to end through U2's real upload and indexing path with FakeModelClient:
notes are uploaded and indexed, classmates upvote and flag, an instructor endorses,
retrieval ranks the endorsed note above an equally relevant one, a comparison records the
majority and moves weights, the instructor resolves it, and deleting a note cleans up.
"""

import pytest
from sqlmodel import select

from app.conflicts.enums import ConflictStatus, VersionLabel
from app.conflicts.grouping import VersionGrouping
from app.conflicts.models import Conflict
from app.conflicts.service import ConflictService
from app.courses.enums import CourseRole
from app.retrieval.service import RetrievalService
from app.sources.enums import SourceKind
from app.trust.service import TrustService
from tests.helpers import add_member, context, make_user
from tests.u2_helpers import make_world, services, upload
from tests.u3_helpers import grouping, weight_of

SAME = b"# Heaps\n\nA binary heap keeps the smallest key at the root.\n"
DIFFERENT = b"# Heaps\n\nA binary heap keeps the largest key at the root.\n"


def test_cp3_trust_and_retrieval(session, session_factory, clock):
    world = make_world(session)
    third_user = make_user(session, name="Sam Ortiz")
    add_member(session, third_user, world.course, CourseRole.student)
    third = context(third_user, world.course, CourseRole.student)
    sources, fake = services(session, session_factory, clock)
    trust = TrustService(session, clock)
    retrieval = RetrievalService(session, fake)
    conflicts = ConflictService(session, clock, fake)

    # Same title: U2 embeds the title with the text, so a, b and the material are equally
    # relevant to any query.
    a, _ = upload(sources, world.me, SAME, title="Heap notes")
    b, _ = upload(sources, world.classmate, SAME, title="Heap notes")
    c, _ = upload(sources, third, DIFFERENT, title="Heap notes")
    material, _ = upload(sources, world.prof, SAME, title="Heap notes")
    assert weight_of(session, material.id) == 3.0

    # Signals (US-5.1 to 5.3).
    trust.toggle_upvote(world.classmate, a.id)
    trust.toggle_slides_flag(third, a.id)
    trust.set_endorsement(world.prof, b.id, True)
    assert weight_of(session, b.id) == 1.5

    # Retrieval: equally relevant notes, trust breaks the tie (US-6.2); instructor material
    # (weight 3.0) is first of all.
    found = retrieval.search(world.course.id, "binary heap smallest key root", world.me,
                             kinds={SourceKind.student_note})
    order = [r.source_id for r in found]
    assert order.index(b.id) < order.index(a.id) < order.index(c.id)
    everything = retrieval.search(world.course.id, "binary heap smallest key root", world.me)
    assert everything[0].source_id == material.id

    # A comparison with a scripted grouping: a, b and the material against c (US-8.1).
    passages = {r.source_id: r for r in everything}
    compared = [passages[s.id] for s in (a, b, c, material)]
    fake.queue_structured(VersionGrouping, grouping(
        ("Smallest key at the root", [passages[a.id].passage_id, passages[b.id].passage_id,
                                      passages[material.id].passage_id]),
        ("Largest key at the root", [passages[c.id].passage_id])))
    view = conflicts.compare(world.prof, "Heap root", compared).conflict
    top = view.versions[0]
    assert top.statement == "Smallest key at the root"
    assert set(top.labels) == {VersionLabel.authoritative, VersionLabel.more_common}
    assert weight_of(session, c.id) < 1.0 < weight_of(session, a.id)

    # The instructor resolves it (US-8.2).
    resolved = conflicts.resolve(world.prof, view.id, top.id, endorse=False)
    assert resolved.status is ConflictStatus.resolved
    assert conflicts.resolved_for_lectures(world.me, None)[0].chosen.id == top.id

    # Deleting the only note on the other side removes the disagreement (US-4.5, BR-U3-9.1).
    sources.delete(third, c.id)
    session.expire_all()
    assert session.exec(select(Conflict)).all() == []
    assert weight_of(session, a.id) == pytest.approx(1 + 0.5 / 6 + 0.25 / 4)
