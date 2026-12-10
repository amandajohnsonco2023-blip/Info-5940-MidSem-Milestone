"""One ModelClient for chat runs that splits work between two clients (U5-REL-1).

U4's runner calls `generate` on the `ToolContext` model, and U3's retrieval calls `embed` on
the same object. Chat wants its agent turns on the fast-fail client (one attempt, 30 s) while
query embeddings keep the normal client's timeout and retries, so this wrapper sends each
method to the right one. U3 and U4 code is unchanged (logical-components section 2).
"""

from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel

from app.llm.types import EmbedTask, Message, ModelClient, ModelTurn, ToolDeclaration

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ChatModelPair:
    chat: ModelClient
    normal: ModelClient

    def generate(self, messages: list[Message], tools: list[ToolDeclaration] | None = None,
                 system: str | None = None) -> ModelTurn:
        return self.chat.generate(messages, tools=tools, system=system)

    def generate_structured(self, messages: list[Message], schema: type[T],
                            system: str | None = None) -> T:
        return self.chat.generate_structured(messages, schema, system=system)

    def embed(self, texts: list[str], task: EmbedTask = EmbedTask.document) -> list[list[float]]:
        return self.normal.embed(texts, task=task)
