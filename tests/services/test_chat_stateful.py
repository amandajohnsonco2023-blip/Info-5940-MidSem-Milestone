"""Chat threads under random questions from several users (U5 plan Step 11; PBT-06).

Invariants: positions in every thread are 0..n-1 with no gaps, questions and answers
alternate, and each user sees only their own threads.
"""

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule
from sqlmodel import select

from app.chat.models import ChatMessage, ChatThread, MessageRole
from app.chat.outcome import AnswerOutcome, ChatAnswer
from app.chat.service import ChatService
from tests.helpers import FixedClock, scratch_database
from tests.u2_helpers import make_world

ANSWER = ChatAnswer(AnswerOutcome.cited, "Fact. [1]", (1,))


class ThreadPositions(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self._db = scratch_database()
        _, self.session = self._db.__enter__()
        self.clock = FixedClock()
        self.world = make_world(self.session)
        self.service = ChatService(self.session, self.clock)
        self.users = [self.world.me, self.world.classmate, self.world.prof]
        self.owned: dict[int, int] = {}  # thread ID -> user ID

    def teardown(self) -> None:
        self._db.__exit__(None, None, None)

    @rule(who=st.integers(0, 2))
    def new_thread(self, who: int) -> None:
        ctx = self.users[who]
        thread_id, _ = self.service._save(ctx, None, "Question?", ANSWER)
        self.owned[thread_id] = ctx.user.id

    @rule(who=st.integers(0, 2), pick=st.integers(0, 100))
    def follow_up(self, who: int, pick: int) -> None:
        ctx = self.users[who]
        mine = [t for t, u in self.owned.items() if u == ctx.user.id]
        if mine:
            self.service._save(ctx, mine[pick % len(mine)], "More?", ANSWER)

    @invariant()
    def positions_have_no_gaps_and_alternate(self) -> None:
        self.session.expire_all()
        for thread in self.session.exec(select(ChatThread)).all():
            rows = self.session.exec(select(ChatMessage).where(
                ChatMessage.thread_id == thread.id).order_by(ChatMessage.position)).all()
            assert [m.position for m in rows] == list(range(len(rows)))
            assert all(m.role is (MessageRole.question if m.position % 2 == 0
                                  else MessageRole.answer) for m in rows)

    @invariant()
    def each_user_sees_only_their_threads(self) -> None:
        for ctx in self.users:
            seen = {t.id for t in self.service.list_threads(ctx)}
            assert seen == {t for t, u in self.owned.items() if u == ctx.user.id}


ThreadPositions.TestCase.settings = settings(max_examples=25, stateful_step_count=12,
                                             deadline=None)
TestThreadPositions = ThreadPositions.TestCase
