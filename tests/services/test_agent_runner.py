"""AgentRunner (BR-U4-1; business-rules 13.3; NFR Design AR5, AP1, AS5)."""

import logging
from datetime import timedelta
from types import SimpleNamespace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel

from app.agent import progress
from app.agent.context import StopReason, ToolContext, acting_context
from app.agent.errors import AgentStopped
from app.agent.messages import ALREADY_SHOWN
from app.agent.profiles import AgentProfile, guide_profile
from app.agent.prompts import FINAL_TURN_INSTRUCTION
from app.agent.registry import MSG_BUDGET_USED, ToolRegistry, ToolSpec
from app.agent.runner import AgentRunner
from app.agent.tools import build_registry
from app.agent.tools.common import Args, NoArgs
from app.llm.fake import FakeModelClient
from app.llm.types import ModelTurn, ModelUnavailableError, ToolCall
from tests.helpers import FixedClock
from tests.u4_helpers import call, fake, seed_course, text, tool_context, tools

GUIDE_TEXT = "## Lecture 1: Intro\n\nA fact [P1].\n"


# --- A stub world with no database, for the loop itself ----------------------------------------

class _Session:
    def rollback(self) -> None:
        pass


class Echo(BaseModel):
    ok: bool = True


class CountArgs(Args):
    n: int


def stub_context(clock=None) -> ToolContext:
    course = SimpleNamespace(id=1)
    return ToolContext(acting=acting_context(course), session=_Session(), model=None,
                       clock=clock or FixedClock(), scope_lecture_ids=(1,), scope_label="x",
                       has_schedule=True, thin_threshold=2, lecture_labels={1: (1, "Intro")})


def stub_registry(on_call=None) -> ToolRegistry:
    def run(ctx, args):
        if on_call:
            on_call(ctx)
        return Echo()

    return ToolRegistry([
        ToolSpec("ok_tool", "ok", NoArgs, run, lambda ctx, args: "Working..."),
        ToolSpec("count_tool", "count", CountArgs, run, lambda ctx, args: "Counting..."),
    ])


def profile(steps=4, calls=6, final=True, budget=None) -> AgentProfile:
    return AgentProfile("test", "Test prompt", frozenset({"ok_tool", "count_tool"}), steps, calls,
                        final_turn_on_cap=final, time_budget_seconds=budget)


def run_stub(model, prof, registry=None, clock=None):
    ctx = stub_context(clock)
    ctx.model = model
    events: list[str] = []
    output = AgentRunner(registry or stub_registry()).run(prof, ctx, "Go", events.append)
    return output, ctx, events


def generate_calls(model: FakeModelClient):
    return [args for kind, args in model.calls if kind == "generate"]


def test_final_answer():
    model = FakeModelClient()
    model.queue_turn(tools(call("ok_tool")))
    model.queue_turn(text("Done."))
    output, ctx, events = run_stub(model, profile())
    assert (output.text, output.stop_reason) == ("Done.", StopReason.final_answer)
    assert (ctx.run.model_turns, ctx.run.tool_calls) == (2, 1)
    assert events == ["Working..."]
    first = generate_calls(model)[0]
    assert "Test prompt" in first["system"] and "source_text" in first["system"]
    assert {t.name for t in first["tools"]} == {"ok_tool", "count_tool"}


def test_step_cap_then_final_turn_without_tools():
    model = FakeModelClient()
    for _ in range(2):
        model.queue_turn(tools(call("ok_tool")))
    model.queue_turn(text("Late answer."))
    output, ctx, events = run_stub(model, profile(steps=2))
    assert output.stop_reason is StopReason.final_after_cap
    last = generate_calls(model)[-1]
    assert last["tools"] is None and FINAL_TURN_INSTRUCTION in last["system"]
    assert events[-1] == progress.WRITING
    assert ctx.run.model_turns == 3


def test_tool_cap_refuses_extra_calls_in_a_turn():
    model = FakeModelClient()
    model.queue_turn(tools(call("ok_tool"), call("ok_tool"), call("ok_tool")))
    model.queue_turn(text("Answer."))
    output, ctx, _ = run_stub(model, profile(calls=2))
    assert ctx.run.tool_calls == 2
    results = generate_calls(model)[1]["messages"][-1].tool_results
    assert results[2].content == {"error": MSG_BUDGET_USED}
    assert output.stop_reason is StopReason.final_after_cap


def test_time_budget_goes_to_the_final_turn():
    clock = FixedClock()
    model = FakeModelClient()
    model.queue_turn(tools(call("ok_tool")))
    model.queue_turn(text("Answer."))
    registry = stub_registry(lambda ctx: clock.advance(timedelta(seconds=151)))
    output, _, _ = run_stub(model, profile(steps=10, budget=150), registry, clock)
    assert output.stop_reason is StopReason.final_after_cap
    assert generate_calls(model)[-1]["tools"] is None


def test_no_text_after_the_cap_stops():
    model = FakeModelClient()
    model.queue_turn(tools(call("ok_tool")))
    model.queue_turn(ModelTurn(None))
    with pytest.raises(AgentStopped):
        run_stub(model, profile(steps=1))


def test_profile_without_final_turn_stops_at_the_cap():
    model = FakeModelClient()
    model.queue_turn(tools(call("ok_tool")))
    with pytest.raises(AgentStopped):
        run_stub(model, profile(steps=1, final=False))
    assert len(generate_calls(model)) == 1


def test_empty_turns_count_as_steps():
    model = FakeModelClient()
    model.queue_turn(ModelTurn(None))
    model.queue_turn(ModelTurn("  "))
    model.queue_turn(text("Answer."))
    output, ctx, _ = run_stub(model, profile(steps=2))
    assert output.stop_reason is StopReason.final_after_cap and ctx.run.model_turns == 3


@pytest.mark.parametrize("position", [0, 1, 2])
def test_model_errors_end_the_run(position):
    model = FakeModelClient()
    script = [tools(call("ok_tool")), tools(call("ok_tool")), text("Answer.")]
    script[position] = ModelUnavailableError()
    for turn in script:
        model.queue_turn(turn)
    with pytest.raises(ModelUnavailableError):
        run_stub(model, profile(steps=5))


def test_bad_tools_go_back_to_the_model():
    model = FakeModelClient()
    model.queue_turn(tools(call("nope"), call("count_tool", n="x"), call("count_tool", m=1)))
    model.queue_turn(text("Answer."))
    _, ctx, events = run_stub(model, profile())
    results = generate_calls(model)[1]["messages"][-1].tool_results
    assert results[0].content == {"error": "Unknown tool"}
    assert results[1].content["error"].startswith("Invalid arguments: n:")
    assert "'x'" not in results[1].content["error"]  # values are never echoed
    assert "Extra inputs" in results[2].content["error"]
    assert ctx.run.tool_errors == 3 and events == []


def test_signatures_are_sent_back_unchanged():
    model = FakeModelClient()
    first = call("ok_tool")
    model.queue_turn(ModelTurn("thinking", (first,)))
    model.queue_turn(text("Answer."))
    run_stub(model, profile())
    replayed = generate_calls(model)[1]["messages"][1]
    assert replayed.role == "model" and replayed.tool_calls == (first,)
    assert replayed.tool_calls[0].signature == first.signature


# --- Loop property (business-rules 13.3) -------------------------------------------------------

turns = st.one_of(
    st.just(ModelTurn(None)),
    st.text(max_size=5).map(lambda t: ModelTurn(t)),
    st.lists(st.sampled_from([("ok_tool", {}), ("count_tool", {"n": 1}), ("count_tool", {}),
                              ("unknown", {}), ("ok_tool", {"extra": 1})]),
             min_size=1, max_size=4).map(
        lambda calls: ModelTurn(None, tuple(ToolCall(f"c{i}", n, a)
                                            for i, (n, a) in enumerate(calls)))),
)


@given(st.lists(turns, max_size=12), st.integers(0, 6), st.integers(0, 8), st.booleans())
def test_loop_is_bounded(script, steps, max_calls, final):
    """Invariant: model calls <= max_steps + 1, executed tool calls <= max_tool_calls, and the
    run returns text or raises AgentStopped or the model error; final_after_cap only at a cap."""
    model = FakeModelClient()
    for turn in script:
        model.queue_turn(turn)
    prof = profile(steps=steps, calls=max_calls, final=final)
    ctx = stub_context()
    ctx.model = model
    try:
        output = AgentRunner(stub_registry()).run(prof, ctx, "Go", lambda m: None)
    except (AgentStopped, ModelUnavailableError):
        output = None
    assert len(generate_calls(model)) <= steps + 1
    assert ctx.run.tool_calls <= max_calls
    if output is not None:
        assert output.text.strip()
        if output.stop_reason is StopReason.final_after_cap:
            assert ctx.run.model_turns - 1 >= steps or ctx.run.tool_calls >= max_calls


# --- With the real tools and database ----------------------------------------------------------

def test_guide_run_with_real_tools_trims_repeats(session, clock, caplog):
    seed = seed_course(session, clock)
    model = fake()
    ctx = tool_context(session, clock, model, seed.world, numbers=[1, 2, 3])
    query = "balanced tree height zebra-secret"
    model.queue_turn(tools(call("get_course_outline")))
    model.queue_turn(tools(call("retrieve_passages", query=query)))
    model.queue_turn(tools(call("retrieve_passages", query=query)))
    model.queue_turn(text(GUIDE_TEXT + "zebra-secret"))
    caplog.set_level(logging.DEBUG)
    events: list[str] = []
    output = AgentRunner(build_registry()).run(guide_profile(3, 150), ctx, "Write.",
                                               events.append)
    assert output.stop_reason is StopReason.final_answer
    assert events[0] == progress.OUTLINE and events[1].startswith("Retrieving notes")
    last = generate_calls(model)[-1]["messages"]
    second_search = last[-1].tool_results[0].content["passages"]
    assert second_search and all(p["text"] == ALREADY_SHOWN for p in second_search)
    assert "zebra-secret" not in caplog.text  # U4-SEC-3: no queries or text in logs
    assert any("Agent run guide" in r.getMessage() for r in caplog.records)


# --- U5 edits: per-profile final turn and the chat profile (BR-U5-5.3, U5-PERF-4) -----------

def test_chat_final_turn_uses_the_chat_wording():
    """BR-U5-5.3 (U5 Q7: A): the chat profile's final turn asks for an answer, not a guide."""
    from app.agent.profiles import chat_profile
    from app.agent.prompts import CHAT_FINAL_TURN_INSTRUCTION

    model = FakeModelClient()
    for _ in range(6):
        model.queue_turn(tools(call("retrieve_passages")))
    model.queue_turn(text("Short answer."))
    registry = ToolRegistry([
        ToolSpec("retrieve_passages", "x", NoArgs, lambda ctx, args: Echo(),
                 lambda ctx, args: "Searching...")])
    output, _, _ = run_stub(model, chat_profile(None), registry)
    last = generate_calls(model)[-1]
    assert output.stop_reason is StopReason.final_after_cap
    assert CHAT_FINAL_TURN_INSTRUCTION in last["system"]
    assert FINAL_TURN_INSTRUCTION not in last["system"]


def test_guide_final_turn_keeps_the_guide_wording():
    assert guide_profile(3, None).final_turn_instruction == FINAL_TURN_INSTRUCTION


def test_chat_time_budget_moves_to_the_final_turn():
    """U5-PERF-4: past the chat budget, the next step is the final turn with no tools."""
    from app.agent.profiles import chat_profile

    clock = FixedClock()
    model = FakeModelClient()
    model.queue_turn(tools(call("retrieve_passages")))
    model.queue_turn(text("Answer."))
    registry = ToolRegistry([
        ToolSpec("retrieve_passages", "x", NoArgs,
                 lambda ctx, args: (clock.advance(timedelta(seconds=16)), Echo())[1],
                 lambda ctx, args: "Searching...")])
    output, _, _ = run_stub(model, chat_profile(15), registry, clock)
    assert output.stop_reason is StopReason.final_after_cap
    assert generate_calls(model)[-1]["tools"] is None


def test_u5_profiles_and_prompts():
    from app.agent.limits import MAX_TOPICS
    from app.agent.profiles import ANALYZE_COURSE_PROFILE, chat_profile
    from app.agent.prompts import ANALYZE_SYSTEM_PROMPT, CHAT_SYSTEM_PROMPT, NOT_COVERED_PREFIX

    chat = chat_profile(15)
    assert (chat.max_steps, chat.max_tool_calls, chat.time_budget_seconds) == (6, 8, 15)
    assert (ANALYZE_COURSE_PROFILE.max_steps, ANALYZE_COURSE_PROFILE.max_tool_calls) == (8, 12)
    assert ANALYZE_COURSE_PROFILE.final_turn_on_cap is False
    assert NOT_COVERED_PREFIX in CHAT_SYSTEM_PROMPT
    assert "instructor material; notes endorsed by course staff" in CHAT_SYSTEM_PROMPT
    assert f"at most {MAX_TOPICS}" in ANALYZE_SYSTEM_PROMPT and MAX_TOPICS == 5
