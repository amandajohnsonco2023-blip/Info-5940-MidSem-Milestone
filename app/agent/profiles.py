"""Agent profiles: allowed tools, caps and prompts (BR-U4-3; U4-PERF-3, U4-PERF-5)."""

from dataclasses import dataclass

from app.agent.limits import ANALYZE_CAPS, CHAT_CAPS, guide_caps
from app.agent.prompts import (
    ANALYZE_SYSTEM_PROMPT,
    CHAT_FINAL_TURN_INSTRUCTION,
    CHAT_SYSTEM_PROMPT,
    FINAL_TURN_INSTRUCTION,
    GUIDE_SYSTEM_PROMPT,
)


@dataclass(frozen=True)
class AgentProfile:
    name: str
    system_prompt: str
    allowed_tools: frozenset[str]
    max_steps: int
    max_tool_calls: int
    final_turn_on_cap: bool
    time_budget_seconds: float | None = None  # checked between steps (AR5)
    # BR-U5-5.3 (U5 Q7: A): each profile words its own final turn; guides keep U4's text.
    final_turn_instruction: str = FINAL_TURN_INSTRUCTION


GUIDE_TOOLS = frozenset({
    "get_course_outline", "list_sources_for_lecture", "retrieve_passages", "compare_passages",
    "find_coverage_gaps", "get_source_weights", "get_resolved_conflicts"})
CHAT_TOOLS = frozenset({
    "get_course_outline", "retrieve_passages", "get_source_weights", "get_resolved_conflicts"})
ANALYZE_TOOLS = frozenset({"list_sources_for_lecture", "retrieve_passages", "compare_passages"})


def guide_profile(lecture_count: int | None, time_budget_seconds: float | None) -> AgentProfile:
    caps = guide_caps(lecture_count)
    return AgentProfile("guide", GUIDE_SYSTEM_PROMPT, GUIDE_TOOLS, caps.max_steps,
                        caps.max_tool_calls, final_turn_on_cap=True,
                        time_budget_seconds=time_budget_seconds)


def chat_profile(time_budget_seconds: float | None) -> AgentProfile:
    """The chat profile with its time budget (U5-PERF-4) and chat final-turn wording."""
    return AgentProfile("chat", CHAT_SYSTEM_PROMPT, CHAT_TOOLS, CHAT_CAPS.max_steps,
                        CHAT_CAPS.max_tool_calls, final_turn_on_cap=True,
                        time_budget_seconds=time_budget_seconds,
                        final_turn_instruction=CHAT_FINAL_TURN_INSTRUCTION)


# Without a time budget; kept for U4's profile tests. Chat itself uses `chat_profile`.
CHAT_PROFILE = chat_profile(None)
ANALYZE_COURSE_PROFILE = AgentProfile("analyze_course", ANALYZE_SYSTEM_PROMPT, ANALYZE_TOOLS,
                                      ANALYZE_CAPS.max_steps, ANALYZE_CAPS.max_tool_calls,
                                      final_turn_on_cap=False)
