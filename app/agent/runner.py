"""The tool-calling loop (BR-U4-1; NFR Design AR5, AP1, AP2, AS5).

Each step sends the conversation (rebuilt by `build_messages`), the profile's system prompt
plus CONTENT_RULE and the allowed tool declarations. Tool calls run one at a time. The loop
stops on text, or when a cap or the time budget is reached; then one final turn with no tools
asks for the answer (`final_after_cap`) or the run raises `AgentStopped`.
"""

import logging
from collections.abc import Callable

from app.agent import progress
from app.agent.context import AgentOutput, StopReason, ToolContext
from app.agent.errors import AgentStopped
from app.agent.limits import KEEP_RECENT_TOOL_RESULTS
from app.agent.messages import HistoryItem, ToolRecord, ToolRound, build_messages
from app.agent.profiles import AgentProfile
from app.agent.prompts import FINAL_TURN_INSTRUCTION
from app.agent.registry import MSG_BUDGET_USED, ToolOutcome, ToolRegistry
from app.llm.prompting import CONTENT_RULE
from app.llm.types import Message

log = logging.getLogger(__name__)

Progress = Callable[[str], None]


class AgentRunner:
    def __init__(self, registry: ToolRegistry,
                 keep_recent: int = KEEP_RECENT_TOOL_RESULTS) -> None:
        self.registry = registry
        self.keep_recent = keep_recent

    def run(self, profile: AgentProfile, ctx: ToolContext, user_message: str,
            on_progress: Progress) -> AgentOutput:
        run = ctx.run
        first = Message.user(user_message)
        history: list[HistoryItem] = []
        declarations = self.registry.declarations(profile.allowed_tools)
        system = f"{profile.system_prompt}\n\n{CONTENT_RULE}"
        started = None
        index = 0
        try:
            while not self._limit_reached(profile, ctx, started):
                messages = build_messages(first, history, self.keep_recent)
                if started is None:
                    started = ctx.clock.now()
                turn = ctx.model.generate(messages, declarations, system)
                run.model_turns += 1
                if turn.tool_calls:
                    # Kept as received: signatures go back unchanged (U2 CD17).
                    history.append(Message(role="model", text=turn.text or None,
                                           tool_calls=turn.tool_calls))
                    records = []
                    for call in turn.tool_calls:
                        index += 1
                        outcome = self._call(profile, ctx, call.name, call.arguments)
                        if outcome.progress and outcome.error is None:
                            on_progress(outcome.progress)
                        records.append(ToolRecord(index, call.id, call.name, outcome.content))
                    history.append(ToolRound(tuple(records)))
                    continue
                if turn.text and turn.text.strip():
                    return self._done(profile, ctx, turn.text, StopReason.final_answer, started)
                # An empty turn counts as a step; the loop continues (BR-U4-1.3).

            if not profile.final_turn_on_cap:
                raise AgentStopped("cap")
            on_progress(progress.WRITING)
            messages = build_messages(first, history, self.keep_recent)
            turn = ctx.model.generate(messages, None, f"{system}\n\n{FINAL_TURN_INSTRUCTION}")
            run.model_turns += 1
            if turn.text and turn.text.strip():
                return self._done(profile, ctx, turn.text, StopReason.final_after_cap, started)
            raise AgentStopped()
        except Exception as error:
            self._log_run(profile, ctx, type(error).__name__, started)
            raise

    def _call(self, profile: AgentProfile, ctx: ToolContext, name: str,
              arguments: dict) -> ToolOutcome:
        run = ctx.run
        if run.tool_calls >= profile.max_tool_calls:
            run.tool_errors += 1
            return ToolOutcome.failed(MSG_BUDGET_USED)
        run.tool_calls += 1
        outcome = self.registry.call(name, arguments, ctx, profile.allowed_tools)
        if outcome.error is not None:
            run.tool_errors += 1
        return outcome

    @staticmethod
    def _limit_reached(profile: AgentProfile, ctx: ToolContext, started) -> bool:
        run = ctx.run
        if run.model_turns >= profile.max_steps or run.tool_calls >= profile.max_tool_calls:
            return True
        if profile.time_budget_seconds is not None and started is not None:
            elapsed = (ctx.clock.now() - started).total_seconds()
            return elapsed >= profile.time_budget_seconds
        return False

    def _done(self, profile: AgentProfile, ctx: ToolContext, text: str, reason: StopReason,
              started) -> AgentOutput:
        self._log_run(profile, ctx, reason.value, started)
        return AgentOutput(text, reason, ctx.run)

    @staticmethod
    def _log_run(profile: AgentProfile, ctx: ToolContext, outcome: str, started) -> None:
        """U4-SEC-3: counts and outcome only; never arguments, prompts or text."""
        run = ctx.run
        seconds = (ctx.clock.now() - started).total_seconds() if started is not None else 0.0
        log.info("Agent run %s: course %s, %s, %d steps, %d tool calls (%d errors), %.1fs",
                 profile.name, ctx.course_id, outcome, run.model_turns, run.tool_calls,
                 run.tool_errors, seconds)
