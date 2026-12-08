"""Provider-neutral model-client types (domain-entities 3.3; component-methods C9).

Pure: no SDK, database or framework imports. Only `app/llm/messages.py` and
`app/llm/transport.py` know the Gemini wire format.
"""

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal, Protocol, TypeVar

from pydantic import BaseModel

from app.errors import UserFacingError

MSG_MODEL_UNAVAILABLE = "The AI service isn't available right now. Please try again later."
MSG_MODEL_OUTPUT = "The AI service gave an answer Margins couldn't read. Please try again."

TOOL_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,63}$")

Role = Literal["user", "model", "tool"]
T = TypeVar("T", bound=BaseModel)


class EmbedTask(StrEnum):
    document = "document"  # passages being indexed (U2)
    query = "query"  # questions being searched (U3)


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    # Opaque provider token that must be sent back unchanged when this turn is replayed
    # (Gemini 3 "thought_signature"; found by the live check at Code Generation, CD17).
    signature: bytes | None = None


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    name: str
    content: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Message:
    """One conversation turn. `user` has text; `model` has text and/or tool calls;
    `tool` has tool results only (sent to Gemini as role `user`, D10 finding)."""

    role: Role
    text: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    tool_results: tuple[ToolResult, ...] = ()

    def __post_init__(self) -> None:
        if self.role == "user" and (not self.text or self.tool_calls or self.tool_results):
            raise ValueError("A user message has text only")
        if self.role == "model" and (self.tool_results or (not self.text and not self.tool_calls)):
            raise ValueError("A model message has text and/or tool calls")
        if self.role == "tool" and (self.text or self.tool_calls or not self.tool_results):
            raise ValueError("A tool message has tool results only")

    @classmethod
    def user(cls, text: str) -> "Message":
        return cls(role="user", text=text)


@dataclass(frozen=True)
class ToolDeclaration:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema, usually Model.model_json_schema()

    def __post_init__(self) -> None:
        if not TOOL_NAME.match(self.name):
            raise ValueError(f"Invalid tool name {self.name!r}")


@dataclass(frozen=True)
class ModelTurn:
    text: str | None
    tool_calls: tuple[ToolCall, ...] = ()


class ModelUnavailableError(UserFacingError):
    """Timeouts, rate limits after retries, server errors, missing key (BR-U2-13.2)."""

    def __init__(self, message: str = MSG_MODEL_UNAVAILABLE) -> None:
        super().__init__(message)
        self.user_message = message


class ModelOutputError(UserFacingError):
    """Output that does not match the requested schema or shape (BR-U2-13.3)."""

    def __init__(self, message: str = MSG_MODEL_OUTPUT) -> None:
        super().__init__(message)
        self.user_message = message


class ModelClient(Protocol):
    def generate(self, messages: list[Message], tools: list[ToolDeclaration] | None = None,
                 system: str | None = None) -> ModelTurn: ...

    def generate_structured(self, messages: list[Message], schema: type[T],
                            system: str | None = None) -> T: ...

    def embed(self, texts: list[str], task: EmbedTask = EmbedTask.document) -> list[list[float]]:
        ...
