"""Stateful property test of trust, conflicts and deletes together (plan Step 10; PBT-06).

Random sequences of upvotes, flags, endorsements, comparisons (scripted model) and deletes.
After every step: every stored weight equals `compute_weight` of the current counts, there is
at most one agreement record per (conflict, source), and no trust or conflict row points at a
deleted source or an empty conflict.
"""

from collections import Counter

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule
from sqlmodel import select

from app.conflicts.grouping import VersionGrouping
from app.conflicts.models import Conflict, ConflictSupport, ConflictVersion
from app.conflicts.service import ConflictService
from app.courses.enums import CourseRole
from app.errors import PermissionDenied
from app.retrieval.views import RetrievedPassage
from app.sources.models import Source
from app.sources.service import SourceService
from app.trust.models import AgreementRecord, Endorsement, SlidesFlag, Upvote
from app.trust.service import TrustService, WeightService
from app.trust.weighting import compute_weight
from tests.helpers import FixedClock, add_member, context, make_user, scratch_database
from tests.u2_helpers import make_world
from tests.u3_helpers import add_source, first_passage, grouping, model

TEXTS = ["Heaps are O(log n) to insert.", "Heaps are O(1) to insert.",
         "Heaps are O(n) to insert.", "Heaps store the minimum at the root."]


class TrustMachine(RuleBasedStateMachine):
    @initialize()
    def start(self):
        self._db = scratch_database()
        _, self.session = self._db.__enter__()
        self.clock = FixedClock()
        self.fake = model()
        world = make_world(self.session)
        extra = make_user(self.session, name="Sam Ortiz")
        add_member(self.session, extra, world.course, CourseRole.student)
        self.world = world
        self.students = [world.me, world.classmate,
                         context(extra, world.course, CourseRole.student)]
        self.sources = []
        for i, text in enumerate(TEXTS * 2):
            uploader = self.students[i % 3]
            source = add_source(self.session, world.course.id, text,
                                uploader_id=uploader.user.id)
            self.sources.append((source.id, uploader))
        self.trust = TrustService(self.session, self.clock)
        self.conflicts = ConflictService(self.session, self.clock, self.fake)

    def teardown(self):
        if hasattr(self, "_db"):
            self._db.__exit__(None, None, None)

    def _live(self):
        return [(sid, up) for sid, up in self.sources if self.session.get(Source, sid)]

    @rule(who=st.integers(0, 2), pick=st.integers(0, 100))
    def upvote(self, who, pick):
        live = self._live()
        if live:
            sid, _ = live[pick % len(live)]
            try:
                self.trust.toggle_upvote(self.students[who], sid)
            except PermissionDenied:
                pass

    @rule(who=st.integers(0, 2), pick=st.integers(0, 100))
    def flag(self, who, pick):
        live = self._live()
        if live:
            sid, _ = live[pick % len(live)]
            try:
                self.trust.toggle_slides_flag(self.students[who], sid)
            except PermissionDenied:
                pass

    @rule(pick=st.integers(0, 100), on=st.booleans())
    def endorse(self, pick, on):
        live = self._live()
        if live:
            self.trust.set_endorsement(self.world.prof, live[pick % len(live)][0], on)

    @rule(topic=st.sampled_from(["Heap insert", "Heap root"]),
          groups=st.lists(st.integers(0, 2), min_size=2, max_size=8))
    def compare(self, topic, groups):
        live = self._live()
        if len(live) < 2:
            return
        chosen = live[:len(groups)]
        sources = [self.session.get(Source, sid) for sid, _ in chosen]
        public = {p.id: p for p in SourceService(self.session, None).present_many(
            self.world.prof, sources)}
        passages = [RetrievedPassage(first_passage(self.session, s.id).id, s.text, 1, 1,
                                     public[s.id]) for s in sources]
        versions: dict[int, list[int]] = {}
        for passage, group in zip(passages, groups, strict=False):
            versions.setdefault(group, []).append(passage.passage_id)
        answer = grouping(*[(f"Version {g}", ids) for g, ids in sorted(versions.items())])
        self.fake.on_structured(VersionGrouping, lambda messages, system: answer)
        self.conflicts.compare(self.world.prof, topic, passages)

    @rule(pick=st.integers(0, 100))
    def resolve(self, pick):
        open_ = self.session.exec(select(Conflict)).all()
        if open_:
            view = self.conflicts.get(self.world.prof, open_[pick % len(open_)].id)
            self.conflicts.resolve(self.world.prof, view.id,
                                   view.versions[pick % len(view.versions)].id, endorse=False)

    @rule(pick=st.integers(0, 100))
    def delete(self, pick):
        live = self._live()
        if live:
            sid, uploader = live[pick % len(live)]
            SourceService(self.session, self.clock).delete(uploader, sid)

    @invariant()
    def weights_match_the_formula(self):
        if not hasattr(self, "session"):
            return
        self.session.expire_all()
        inputs = WeightService(self.session).inputs(sid for sid, _ in self.sources)
        for sid, values in inputs.items():
            assert self.session.get(Source, sid).weight == compute_weight(values)

    @invariant()
    def no_orphans_and_one_record_per_pair(self):
        if not hasattr(self, "session"):
            return
        live = {s.id for s in self.session.exec(select(Source))}
        for table in (Upvote, SlidesFlag, Endorsement, AgreementRecord, ConflictSupport):
            assert {row.source_id for row in self.session.exec(select(table))} <= live
        pairs = Counter((r.conflict_id, r.source_id)
                        for r in self.session.exec(select(AgreementRecord)))
        assert all(n == 1 for n in pairs.values())
        for conflict in self.session.exec(select(Conflict)):
            versions = self.session.exec(select(ConflictVersion).where(
                ConflictVersion.conflict_id == conflict.id)).all()
            assert len(versions) >= 2
            for version in versions:
                assert self.session.exec(select(ConflictSupport).where(
                    ConflictSupport.version_id == version.id)).first() is not None


TrustMachine.TestCase.settings = settings(max_examples=25, stateful_step_count=15,
                                          deadline=None)
test_trust_state_machine = TrustMachine.TestCase
