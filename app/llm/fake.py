"""FakeModelClient: scripted, deterministic stand-in used by every unit's tests (BR-U2-13.6).

- `queue_turn(turn_or_error)`: next `generate` results, in order.
- `queue_structured(schema, value_or_error)` / `on_structured(schema, fn)`: structured outputs.
  `fn(messages, system)` returns an object of `schema` (or raises); queued values win.
- `fail_embed(error, times=None)`: the next `times` embed calls (all if None) raise `error`.
- `embed` is a deterministic bag-of-words hash: equal texts give equal vectors and texts
  sharing words are more similar. Vectors are L2-normalized.
- `calls` records (kind, details) for assertions.
"""

import hashlib
import math
import re
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from app.llm.types import (
    EmbedTask,
    Message,
    ModelTurn,
    ModelUnavailableError,
    T,
    ToolDeclaration,
)

DEFAULT_DIMENSION = 3072
_WORD = re.compile(r"[a-z0-9]+")


def fake_vector(text: str, dimension: int) -> list[float]:
    vector = [0.0] * dimension
    for word in _WORD.findall(text.lower()):
        index = int.from_bytes(hashlib.sha256(word.encode()).digest()[:8], "big") % dimension
        vector[index] += 1.0
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0:
        vector[0] = 1.0
        return vector
    return [x / norm for x in vector]


class FakeModelClient:
    def __init__(self, dimension: int = DEFAULT_DIMENSION) -> None:
        self.dimension = dimension
        self.turns: deque[ModelTurn | Exception] = deque()
        self.structured: dict[type, deque[Any]] = defaultdict(deque)
        self.handlers: dict[type, Callable[[list[Message], str | None], Any]] = {}
        self.embed_error: Exception | None = None
        self.embed_failures_left: int | None = None
        self.calls: list[tuple[str, dict[str, Any]]] = []

    # --- scripting -----------------------------------------------------------------------------

    def queue_turn(self, turn: ModelTurn | Exception) -> None:
        self.turns.append(turn)

    def queue_structured(self, schema: type[BaseModel], value: Any) -> None:
        self.structured[schema].append(value)

    def on_structured(self, schema: type[T], fn: Callable[[list[Message], str | None], T]) -> None:
        self.handlers[schema] = fn

    def fail_embed(self, error: Exception | None = None, times: int | None = None) -> None:
        self.embed_error = error or ModelUnavailableError()
        self.embed_failures_left = times

    def recover(self) -> None:
        self.embed_error = None
        self.embed_failures_left = None

    def count(self, kind: str) -> int:
        return sum(1 for k, _ in self.calls if k == kind)

    # --- ModelClient ---------------------------------------------------------------------------

    def generate(self, messages: list[Message], tools: list[ToolDeclaration] | None = None,
                 system: str | None = None) -> ModelTurn:
        self.calls.append(("generate", {"messages": messages, "tools": tools, "system": system}))
        if not self.turns:
            raise ModelUnavailableError()
        turn = self.turns.popleft()
        if isinstance(turn, Exception):
            raise turn
        return turn

    def generate_structured(self, messages: list[Message], schema: type[T],
                            system: str | None = None) -> T:
        self.calls.append(("structured", {"messages": messages, "schema": schema,
                                          "system": system}))
        queue = self.structured.get(schema)
        if queue:
            value = queue.popleft()
            if isinstance(value, Exception):
                raise value
            return value if isinstance(value, schema) else schema.model_validate(value)
        handler = self.handlers.get(schema)
        if handler is None:
            raise ModelUnavailableError()
        return handler(messages, system)

    def embed(self, texts: list[str], task: EmbedTask = EmbedTask.document) -> list[list[float]]:
        self.calls.append(("embed", {"texts": list(texts), "task": task}))
        if self.embed_error is not None:
            if self.embed_failures_left is None or self.embed_failures_left > 0:
                if self.embed_failures_left is not None:
                    self.embed_failures_left -= 1
                raise self.embed_error
        return [fake_vector(text, self.dimension) for text in texts]
