"""Version numbers under random saves and deletes (business-rules 13.5; PBT-06)."""

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule
from sqlmodel import select

from app.agent.citations import CitedOutput
from app.agent.context import AgentOutput, RunState, StopReason
from app.coverage.report import CoverageReport
from app.guides.document import GuideDocument
from app.guides.models import Guide, GuideVersion
from app.guides.scopes import GuideScopeChoice
from app.guides.service import GuideService
from app.jobs.enums import JobKind
from app.jobs.services import JobService
from tests.helpers import FixedClock, scratch_database
from tests.u2_helpers import make_world
from tests.u4_helpers import set_schedule

EMPTY = GuideDocument(coverage=CoverageReport(available=False, thin_threshold=2))
CITED = CitedOutput((), 0, 0, frozenset())
OUTPUT = AgentOutput("text", StopReason.final_answer, RunState())
CHOICE = GuideScopeChoice.range(1, 2)
KEY = "range:1-2"


class VersionNumbers(RuleBasedStateMachine):
    """Invariant: within one guide, numbers only grow and a number is never used twice."""

    def __init__(self) -> None:
        super().__init__()
        self._db = scratch_database()
        _, self.session = self._db.__enter__()
        self.clock = FixedClock()
        self.world = make_world(self.session)
        set_schedule(self.session, self.clock, self.world.course.id)
        self.job_id = JobService(self.session, self.clock).create(
            self.world.course.id, self.world.student.id, JobKind.guide_generation).id
        self.service = GuideService(self.session, self.clock)
        self.used: dict[int, list[int]] = {}  # guide ID -> numbers in the order they were used

    def teardown(self) -> None:
        self._db.__exit__(None, None, None)

    def _versions(self) -> list[GuideVersion]:
        self.session.expire_all()
        return list(self.session.exec(select(GuideVersion)).all())

    @rule()
    def save(self) -> None:
        version_id = self.service._save(
            self.world.course.id, self.world.student.id, CHOICE, KEY, self.job_id, None,
            "Lectures 1-2", [], EMPTY, False, CITED, OUTPUT)
        version = self.session.get(GuideVersion, version_id)
        self.used.setdefault(version.guide_id, []).append(version.number)

    @precondition(lambda self: bool(self._versions()))
    @rule(pick=st.integers(min_value=0, max_value=100))
    def delete_version(self, pick: int) -> None:
        versions = self._versions()
        chosen = versions[pick % len(versions)]
        self.service.delete_version(self.world.prof, chosen.guide_id, chosen.id)

    @precondition(lambda self: bool(self._versions()))
    @rule()
    def delete_guide(self) -> None:
        guide = self.session.exec(select(Guide)).first()
        self.service.delete_guide(self.world.prof, guide.id)

    @invariant()
    def numbers_increase_and_are_never_reused(self) -> None:
        for numbers in self.used.values():
            assert numbers == sorted(set(numbers))
        for version in self._versions():
            guide = self.session.get(Guide, version.guide_id)
            assert guide is not None and version.number <= guide.last_version_number


VersionNumbers.TestCase.settings = settings(max_examples=25, stateful_step_count=12,
                                            deadline=None)
TestVersionNumbers = VersionNumbers.TestCase
