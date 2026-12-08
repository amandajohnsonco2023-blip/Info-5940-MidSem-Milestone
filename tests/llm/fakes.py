"""FakeGeminiTransport: scripted google-genai responses and errors (NFR design UT2)."""

import json
from collections import deque
from typing import Any

import httpx
from google.genai import errors, types


def text_response(text: str, prompt_tokens: int = 10, output_tokens: int = 5):
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(
            role="model", parts=[types.Part.from_text(text=text)]))],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=prompt_tokens, candidates_token_count=output_tokens),
    )


def json_response(value: Any):
    return text_response(json.dumps(value))


def call_response(name: str, args: dict, call_id: str | None = None, text: str | None = None):
    parts = [types.Part.from_text(text=text)] if text else []
    parts.append(types.Part(function_call=types.FunctionCall(id=call_id, name=name, args=args)))
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts))])


def empty_response():
    return types.GenerateContentResponse(candidates=[])


def embed_response(vectors: list[list[float]]):
    return types.EmbedContentResponse(
        embeddings=[types.ContentEmbedding(values=v) for v in vectors])


def rate_limited(retry_after: str | None = None) -> errors.ClientError:
    headers = {"retry-after": retry_after} if retry_after is not None else {}
    return errors.ClientError(
        429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}},
        httpx.Response(429, headers=headers))


def server_error(code: int = 503) -> errors.ServerError:
    return errors.ServerError(code, {"error": {"code": code, "message": "unavailable"}})


def client_error(code: int = 400) -> errors.ClientError:
    return errors.ClientError(code, {"error": {"code": code, "message": "bad request"}})


def timeout() -> httpx.ReadTimeout:
    return httpx.ReadTimeout("timed out")


class FakeGeminiTransport:
    """Returns queued responses (or raises queued errors) and records every request."""

    def __init__(self) -> None:
        self.generate_queue: deque[Any] = deque()
        self.embed_queue: deque[Any] = deque()
        self.requests: list[tuple[str, str, Any, Any]] = []

    def queue(self, *items: Any) -> "FakeGeminiTransport":
        self.generate_queue.extend(items)
        return self

    def queue_embed(self, *items: Any) -> "FakeGeminiTransport":
        self.embed_queue.extend(items)
        return self

    def _next(self, queue: deque[Any]) -> Any:
        item = queue.popleft()
        if isinstance(item, BaseException):
            raise item
        return item

    def generate_content(self, model, contents, config):
        self.requests.append(("generate", model, contents, config))
        return self._next(self.generate_queue)

    def embed_content(self, model, contents, config):
        self.requests.append(("embed", model, contents, config))
        return self._next(self.embed_queue)
