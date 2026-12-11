"""GeminiClient through a fake transport: retries, timeouts, parsing, logging (P-9.2 to P-9.4)."""

import logging

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel

from app.config import Settings
from app.llm.deps import build_model_client
from app.llm.fake import FakeModelClient, fake_vector
from app.llm.gemini import (
    MAX_ATTEMPTS,
    RETRY_AFTER_CAP_SECONDS,
    GeminiClient,
    backoff_seconds,
    call_with_retries,
)
from app.llm.types import (
    MSG_MODEL_UNAVAILABLE,
    EmbedTask,
    Message,
    ModelOutputError,
    ModelUnavailableError,
    ToolDeclaration,
)
from app.llm.unavailable import UnavailableModelClient
from tests.llm.fakes import (
    FakeGeminiTransport,
    call_response,
    client_error,
    embed_response,
    empty_response,
    json_response,
    rate_limited,
    server_error,
    text_response,
    timeout,
)

DIM = 4
SECRET_NOTE = "PRIVATE-NOTE-TEXT-should-never-be-logged"


class Suggestion(BaseModel):
    lecture_number: int
    confidence: str


def make_client(transport: FakeGeminiTransport, sleeps: list[float] | None = None) -> GeminiClient:
    record = sleeps if sleeps is not None else []
    return GeminiClient(
        transport, model="gemini-test", embedding_model="embed-test", embedding_dim=DIM,
        timeout_seconds=30, embed_timeout_seconds=20, sleep=record.append, rand=lambda: 0.5,
    )


HELLO = [Message.user("hello")]

# --- retries (P-9.3) ------------------------------------------------------------------------

failures = st.sampled_from(["429", "503", "500", "timeout"])


@given(st.lists(failures, max_size=5))
def test_p_9_3_retry_policy(failure_kinds):
    """P-9.3 (invariant): k retryable failures then success -> result if k < 3 attempts, else
    ModelUnavailableError; never any other exception type."""
    make = {"429": rate_limited, "503": lambda: server_error(503),
            "500": lambda: server_error(500), "timeout": timeout}
    transport = FakeGeminiTransport().queue(*[make[k]() for k in failure_kinds],
                                            text_response("ok"))
    sleeps: list[float] = []
    client = make_client(transport, sleeps)
    if len(failure_kinds) < MAX_ATTEMPTS:
        assert client.generate(HELLO).text == "ok"
        assert len(transport.requests) == len(failure_kinds) + 1
    else:
        with pytest.raises(ModelUnavailableError):
            client.generate(HELLO)
        assert len(transport.requests) == MAX_ATTEMPTS
    assert len(sleeps) == min(len(failure_kinds), MAX_ATTEMPTS - 1)


@pytest.mark.parametrize("code", [400, 401, 403, 404])
def test_other_client_errors_are_not_retried(code):
    transport = FakeGeminiTransport().queue(client_error(code), text_response("never"))
    with pytest.raises(ModelUnavailableError) as info:
        make_client(transport).generate(HELLO)
    assert len(transport.requests) == 1
    assert info.value.message == MSG_MODEL_UNAVAILABLE


def test_backoff_is_2_then_4_seconds_plus_jitter():
    assert backoff_seconds(1, lambda: 0.0) == 2.0
    assert backoff_seconds(2, lambda: 0.999) == pytest.approx(4.999)


def test_retry_after_is_honored_and_capped():
    sleeps: list[float] = []
    transport = FakeGeminiTransport().queue(rate_limited("5"), rate_limited("120"),
                                            text_response("ok"))
    assert make_client(transport, sleeps).generate(HELLO).text == "ok"
    assert sleeps == [5.0, RETRY_AFTER_CAP_SECONDS]


def test_unknown_exceptions_become_unavailable_without_retry():
    calls = []

    def op():
        calls.append(1)
        raise RuntimeError("boom")

    with pytest.raises(ModelUnavailableError):
        call_with_retries(op, sleep=lambda s: None)
    assert len(calls) == 1


def test_timeouts_are_set_per_request():
    transport = FakeGeminiTransport().queue(text_response("ok")).queue_embed(
        embed_response([[1.0, 0, 0, 0]]))
    client = make_client(transport)
    client.generate(HELLO)
    client.embed(["x"])
    assert transport.requests[0][3].http_options.timeout == 30_000
    assert transport.requests[1][3].http_options.timeout == 20_000


# --- generate ---------------------------------------------------------------------------------

def test_generate_returns_tool_calls_and_sends_declarations():
    transport = FakeGeminiTransport().queue(call_response("get_lecture", {"number": 5}))
    tool = ToolDeclaration("get_lecture", "Look up a lecture",
                           {"type": "object", "properties": {"number": {"type": "integer"}}})
    turn = make_client(transport).generate(HELLO, tools=[tool], system="Use tools.")
    call = turn.tool_calls[0]
    assert call.name == "get_lecture" and call.arguments == {"number": 5}
    assert turn.tool_calls[0].id == "margins-local-0"
    config = transport.requests[0][3]
    assert config.system_instruction == "Use tools."
    assert config.automatic_function_calling.disable is True
    assert config.tools[0].function_declarations[0].name == "get_lecture"


def test_generate_with_no_candidates_is_an_output_error():
    transport = FakeGeminiTransport().queue(empty_response())
    with pytest.raises(ModelOutputError):
        make_client(transport).generate(HELLO)


# --- structured output (P-9.4) -----------------------------------------------------------------

structured_values = st.one_of(
    st.fixed_dictionaries({"lecture_number": st.integers(1, 99),
                           "confidence": st.sampled_from(["high", "low"])}),
    st.fixed_dictionaries({"lecture_number": st.text(max_size=3)}),
    st.dictionaries(st.text(max_size=5), st.integers(), max_size=2),
    st.lists(st.integers(), max_size=2),
)


@given(structured_values, structured_values)
def test_p_9_4_structured_output_is_valid_or_an_error(first, second):
    """P-9.4 (invariant): the result validates against the schema, or ModelOutputError."""
    transport = FakeGeminiTransport().queue(json_response(first), json_response(second))
    try:
        result = make_client(transport).generate_structured(HELLO, Suggestion)
    except ModelOutputError:
        return
    assert isinstance(result, Suggestion)
    Suggestion.model_validate(result.model_dump())


def test_invalid_then_valid_output_is_retried_once():
    transport = FakeGeminiTransport().queue(
        text_response("not json"), json_response({"lecture_number": 5, "confidence": "high"}))
    result = make_client(transport).generate_structured(HELLO, Suggestion)
    assert result == Suggestion(lecture_number=5, confidence="high")
    assert len(transport.requests) == 2


def test_two_invalid_outputs_raise_output_error():
    transport = FakeGeminiTransport().queue(text_response("{}"), text_response("[1]"))
    with pytest.raises(ModelOutputError):
        make_client(transport).generate_structured(HELLO, Suggestion)


def test_structured_request_asks_for_json_with_the_schema():
    transport = FakeGeminiTransport().queue(json_response({"lecture_number": 1,
                                                           "confidence": "low"}))
    make_client(transport).generate_structured(HELLO, Suggestion)
    config = transport.requests[0][3]
    assert config.response_mime_type == "application/json"
    assert config.response_schema is Suggestion


# --- embeddings (P-9.2 for the fake; checks for the real client) ---------------------------------

@given(st.lists(st.text(max_size=40), max_size=6), st.integers(1, 64))
def test_p_9_2_fake_embeddings_are_deterministic(texts, dimension):
    """P-9.2 (invariant): one vector per text, one dimension, equal texts -> equal vectors."""
    fake = FakeModelClient(dimension)
    vectors = fake.embed(texts)
    assert len(vectors) == len(texts)
    assert all(len(v) == dimension for v in vectors)
    for text, vector in zip(texts, vectors, strict=True):
        assert vector == fake_vector(text, dimension)
        assert sum(x * x for x in vector) == pytest.approx(1.0)


def test_fake_embeddings_are_closer_for_shared_words():
    fake = FakeModelClient(256)
    a, b, c = fake.embed(["linked list node next", "linked list node", "binary tree root"])
    dot = lambda x, y: sum(i * j for i, j in zip(x, y, strict=True))  # noqa: E731
    assert dot(a, b) > dot(a, c)


def test_embed_normalizes_and_sends_task_and_dimension():
    transport = FakeGeminiTransport().queue_embed(embed_response([[3, 4, 0, 0], [0, 0, 0, 2]]))
    vectors = make_client(transport).embed(["a", "b"], task=EmbedTask.query)
    assert vectors == [[0.6, 0.8, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
    config = transport.requests[0][3]
    assert config.task_type == "RETRIEVAL_QUERY" and config.output_dimensionality == DIM


@pytest.mark.parametrize("vectors", [
    [[1, 0, 0, 0]],  # one vector for two texts
    [[1, 0, 0, 0], [1, 0, 0]],  # wrong dimension
    [[1, 0, 0, 0], [0, 0, 0, 0]],  # zero vector
])
def test_bad_embedding_responses_are_output_errors(vectors):
    transport = FakeGeminiTransport().queue_embed(embed_response(vectors))
    with pytest.raises(ModelOutputError):
        make_client(transport).embed(["a", "b"])


def test_embed_refuses_more_than_the_api_limit():
    with pytest.raises(ValueError):
        make_client(FakeGeminiTransport()).embed(["x"] * 101)


def test_embed_of_nothing_makes_no_request():
    transport = FakeGeminiTransport()
    assert make_client(transport).embed([]) == []
    assert transport.requests == []


# --- missing key, fake scripting, logging -------------------------------------------------------

def test_no_key_gives_the_unavailable_client(tmp_path):
    settings = Settings(_env_file=None, session_secret="s" * 32, gemini_api_key="")
    client = build_model_client(settings)
    assert isinstance(client, UnavailableModelClient)
    for call in (lambda: client.generate(HELLO), lambda: client.embed(["x"]),
                 lambda: client.generate_structured(HELLO, Suggestion)):
        with pytest.raises(ModelUnavailableError) as info:
            call()
        assert info.value.message == MSG_MODEL_UNAVAILABLE


def test_a_key_gives_the_gemini_client():
    settings = Settings(_env_file=None, session_secret="s" * 32, gemini_api_key="k" * 39)
    client = build_model_client(settings)
    assert isinstance(client, GeminiClient) and client.embedding_dim == 3072


def test_fake_client_scripting():
    fake = FakeModelClient(8)
    fake.queue_structured(Suggestion, {"lecture_number": 2, "confidence": "high"})
    fake.on_structured(Suggestion, lambda m, s: Suggestion(lecture_number=9, confidence="low"))
    assert fake.generate_structured(HELLO, Suggestion).lecture_number == 2
    assert fake.generate_structured(HELLO, Suggestion).lecture_number == 9
    fake.fail_embed(times=1)
    with pytest.raises(ModelUnavailableError):
        fake.embed(["x"])
    assert len(fake.embed(["x"])) == 1
    with pytest.raises(ModelUnavailableError):
        fake.generate(HELLO)  # nothing queued
    assert fake.count("embed") == 2


def test_log_lines_have_metadata_but_no_content_or_key(caplog):
    """U2-SEC-5: one INFO line per call; no prompt text, output or key."""
    transport = FakeGeminiTransport().queue(rate_limited(), text_response(SECRET_NOTE + " out"))
    caplog.set_level(logging.INFO)
    make_client(transport).generate([Message.user(SECRET_NOTE)], system=SECRET_NOTE)
    records = [r.getMessage() for r in caplog.records]
    line = next(m for m in records if m.startswith("model call"))
    assert "kind=generate" in line and "attempts=2" in line and "outcome=ok" in line
    assert "tokens_in=10" in line
    assert all(SECRET_NOTE not in m for m in records)


def test_failed_call_is_logged_with_attempts(caplog):
    transport = FakeGeminiTransport().queue(server_error(), server_error(), server_error())
    caplog.set_level(logging.INFO)
    with pytest.raises(ModelUnavailableError):
        make_client(transport).generate(HELLO)
    line = next(r.getMessage() for r in caplog.records
                if r.getMessage().startswith("model call"))
    assert "attempts=3" in line and "outcome=error" in line


# --- U5 chat client (U5-REL-1) ------------------------------------------------------------------

def make_chat_client(transport: FakeGeminiTransport, sleeps: list[float]) -> GeminiClient:
    return GeminiClient(
        transport, model="gemini-test", embedding_model="embed-test", embedding_dim=DIM,
        timeout_seconds=30, embed_timeout_seconds=20, sleep=sleeps.append, rand=lambda: 0.5,
        attempts=1,
    )


@pytest.mark.parametrize("failure", [rate_limited, lambda: server_error(503), timeout])
def test_one_attempt_client_fails_on_the_first_retryable_error(failure):
    """U5-REL-1: the chat client makes one attempt and never sleeps before failing."""
    transport = FakeGeminiTransport().queue(failure(), text_response("never"))
    sleeps: list[float] = []
    with pytest.raises(ModelUnavailableError):
        make_chat_client(transport, sleeps).generate(HELLO)
    assert len(transport.requests) == 1
    assert sleeps == []


def test_default_client_still_retries_three_times():
    """U5-REL-1 leaves every other caller on MAX_ATTEMPTS."""
    assert make_client(FakeGeminiTransport()).attempts == MAX_ATTEMPTS == 3


def test_chat_client_builder():
    from app.llm.deps import build_chat_model_client

    keyed = Settings(_env_file=None, session_secret="s" * 32, gemini_api_key="k" * 39,
                     chat_model_timeout_seconds=30)
    client = build_chat_model_client(keyed)
    assert isinstance(client, GeminiClient)
    assert client.attempts == 1 and client.timeout_ms == 30_000
    no_key = Settings(_env_file=None, session_secret="s" * 32, gemini_api_key="")
    assert isinstance(build_chat_model_client(no_key), UnavailableModelClient)
