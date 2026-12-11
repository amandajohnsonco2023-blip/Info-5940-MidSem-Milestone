"""GeminiClient: timeouts, retries, structured output, embeddings (C9; NFR design UR3).

Behavior (U2-REL-1 to U2-REL-4, U2-SEC-5):
- every request goes through `call_with_retries`: at most 3 attempts for 429, 5xx, timeouts
  and connection errors, waiting about 2 s then 4 s plus jitter, or `Retry-After` up to 20 s;
  other 4xx errors fail at once; the caller sees only `ModelUnavailableError`;
- `generate_structured` retries once more when the output doesn't match the schema;
- `embed` checks count and dimension and L2-normalizes every vector;
- one INFO line per call with metadata only, never prompt text, output or the key.
"""

import logging
import math
import random
import time
from collections.abc import Callable
from typing import Any

import httpx
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from app.llm.messages import text_of, to_provider, tool_calls_of
from app.llm.transport import GeminiTransport
from app.llm.types import (
    EmbedTask,
    Message,
    ModelOutputError,
    ModelTurn,
    ModelUnavailableError,
    T,
    ToolDeclaration,
)

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 2.0
JITTER_SECONDS = 1.0
RETRY_AFTER_CAP_SECONDS = 20.0
STRUCTURED_OUTPUT_RETRIES = 1
MAX_EMBED_TEXTS = 100  # API limit per request; callers send at most 50 (U2-PERF-6)

_TASK_TYPES = {EmbedTask.document: "RETRIEVAL_DOCUMENT", EmbedTask.query: "RETRIEVAL_QUERY"}
_RETRYABLE_EXC = (httpx.TimeoutException, httpx.TransportError, TimeoutError, ConnectionError)


class _Fatal(Exception):
    """An error retrying won't fix (bad request, bad key, permission)."""


def backoff_seconds(attempt: int, rand: Callable[[], float] = random.random) -> float:
    """Wait before attempt `attempt + 1`: 2 s, 4 s, ... plus 0-1 s jitter."""
    return BACKOFF_BASE_SECONDS * 2 ** (attempt - 1) + JITTER_SECONDS * rand()


def retry_after_seconds(error: BaseException) -> float | None:
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    value = headers.get("retry-after") or headers.get("Retry-After")
    try:
        return max(0.0, float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


def is_retryable(error: BaseException) -> bool:
    if isinstance(error, errors.APIError):
        return error.code == 429 or (error.code or 0) >= 500
    return isinstance(error, _RETRYABLE_EXC)


def call_with_retries[R](
    op: Callable[[], R],
    *,
    attempts: int = MAX_ATTEMPTS,
    sleep: Callable[[float], None] = time.sleep,
    rand: Callable[[], float] = random.random,
) -> tuple[R, int]:
    """Run `op` with the U2-REL-2 policy. Returns (result, attempts used).

    Raises ModelUnavailableError after the last retryable failure or at once for a fatal one.
    """
    for attempt in range(1, attempts + 1):
        try:
            return op(), attempt
        except Exception as error:  # noqa: BLE001 - every failure is classified below
            if not is_retryable(error) or attempt == attempts:
                log.info("model request failed: %s after %d attempt(s)",
                         type(error).__name__, attempt)
                unavailable = ModelUnavailableError()
                unavailable.attempts = attempt
                raise unavailable from error
            hint = retry_after_seconds(error)
            wait = min(hint, RETRY_AFTER_CAP_SECONDS) if hint is not None else backoff_seconds(
                attempt, rand)
            sleep(wait)
    raise AssertionError("unreachable")  # pragma: no cover


def l2_normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0 or not math.isfinite(norm):
        raise ModelOutputError()
    return [x / norm for x in vector]


def _tokens(response: Any) -> str:
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return ""
    prompt = getattr(usage, "prompt_token_count", None)
    output = getattr(usage, "candidates_token_count", None)
    return f" tokens_in={prompt} tokens_out={output}" if prompt is not None else ""


class GeminiClient:
    """The production ModelClient (only importer of google-genai besides transport/messages)."""

    def __init__(
        self,
        transport: GeminiTransport,
        *,
        model: str,
        embedding_model: str,
        embedding_dim: int,
        timeout_seconds: int,
        embed_timeout_seconds: int,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
        perf_counter: Callable[[], float] = time.perf_counter,
        attempts: int = MAX_ATTEMPTS,
    ) -> None:
        self.transport = transport
        self.model = model
        self.embedding_model = embedding_model
        self.embedding_dim = embedding_dim
        self.timeout_ms = timeout_seconds * 1000
        self.embed_timeout_ms = embed_timeout_seconds * 1000
        self.sleep = sleep
        self.rand = rand
        self.perf_counter = perf_counter
        # U5-REL-1: chat builds a second client with attempts=1 so a failure inside a
        # request shows Retry quickly; everything else keeps MAX_ATTEMPTS.
        self.attempts = attempts

    # --- helpers -----------------------------------------------------------------------------

    def _call(self, kind: str, model: str, op: Callable[[], Any]) -> Any:
        started = self.perf_counter()
        outcome, attempts, response = "error", 0, None
        try:
            response, attempts = call_with_retries(op, attempts=self.attempts, sleep=self.sleep,
                                                   rand=self.rand)
            outcome = "ok"
            return response
        except ModelUnavailableError as error:
            attempts = getattr(error, "attempts", 0)
            raise
        finally:
            latency = int((self.perf_counter() - started) * 1000)
            log.info("model call kind=%s model=%s attempts=%s outcome=%s latency_ms=%d%s",
                     kind, model, attempts, outcome, latency, _tokens(response))

    def _generate(self, messages: list[Message], config: types.GenerateContentConfig,
                  kind: str) -> Any:
        contents = to_provider(messages)
        return self._call(kind, self.model, lambda: self.transport.generate_content(
            self.model, contents, config))

    @staticmethod
    def _parts(response: Any) -> list[types.Part]:
        candidates = getattr(response, "candidates", None) or []
        if not candidates or candidates[0].content is None:
            raise ModelOutputError()
        return list(candidates[0].content.parts or [])

    # --- ModelClient ---------------------------------------------------------------------------

    def generate(self, messages: list[Message], tools: list[ToolDeclaration] | None = None,
                 system: str | None = None) -> ModelTurn:
        config = types.GenerateContentConfig(
            system_instruction=system,
            http_options=types.HttpOptions(timeout=self.timeout_ms),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            tools=[types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t.name, description=t.description,
                                          parameters_json_schema=t.parameters)
                for t in tools])] if tools else None,
        )
        parts = self._parts(self._generate(messages, config, "generate"))
        turn = ModelTurn(text=text_of(parts), tool_calls=tool_calls_of(parts))
        if turn.text is None and not turn.tool_calls:
            raise ModelOutputError()
        return turn

    def generate_structured(self, messages: list[Message], schema: type[T],
                            system: str | None = None) -> T:
        config = types.GenerateContentConfig(
            system_instruction=system,
            http_options=types.HttpOptions(timeout=self.timeout_ms),
            response_mime_type="application/json",
            response_schema=schema,
        )
        for attempt in range(STRUCTURED_OUTPUT_RETRIES + 1):
            response = self._generate(messages, config, "structured")
            parsed = parse_structured(response, schema)
            if parsed is not None:
                return parsed
            log.info("structured output did not match %s (attempt %d)", schema.__name__,
                     attempt + 1)
        raise ModelOutputError()

    def embed(self, texts: list[str], task: EmbedTask = EmbedTask.document) -> list[list[float]]:
        if not texts:
            return []
        if len(texts) > MAX_EMBED_TEXTS:
            raise ValueError(f"At most {MAX_EMBED_TEXTS} texts per embedding request")
        config = types.EmbedContentConfig(
            task_type=_TASK_TYPES[task],
            output_dimensionality=self.embedding_dim,
            http_options=types.HttpOptions(timeout=self.embed_timeout_ms),
        )
        response = self._call("embed", self.embedding_model, lambda: self.transport.embed_content(
            self.embedding_model, list(texts), config))
        embeddings = getattr(response, "embeddings", None) or []
        vectors = [list(e.values or []) for e in embeddings]
        if len(vectors) != len(texts) or any(len(v) != self.embedding_dim for v in vectors):
            raise ModelOutputError()
        return [l2_normalize(v) for v in vectors]


def parse_structured[S: BaseModel](response: Any, schema: type[S]) -> S | None:
    """The response as a valid `schema` object, or None (P-9.4)."""
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, schema):
        try:
            return schema.model_validate(parsed.model_dump())
        except ValidationError:
            return None
    text = None
    try:
        text = response.text
    except Exception:  # noqa: BLE001 - malformed responses have no text
        text = None
    if not text:
        return None
    try:
        return schema.model_validate_json(text)
    except ValidationError:
        return None
