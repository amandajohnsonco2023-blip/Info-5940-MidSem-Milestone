"""The model client used when no GEMINI_API_KEY is set (NFR design UR6, U2-REL-5).

Every call raises ModelUnavailableError, which every caller already handles: indexing becomes
"Indexing pending", suggestions become "No suggestion", imports fail with a retryable message.
"""

from app.llm.types import EmbedTask, Message, ModelTurn, ModelUnavailableError, T, ToolDeclaration


class UnavailableModelClient:
    def generate(self, messages: list[Message], tools: list[ToolDeclaration] | None = None,
                 system: str | None = None) -> ModelTurn:
        raise ModelUnavailableError()

    def generate_structured(self, messages: list[Message], schema: type[T],
                            system: str | None = None) -> T:
        raise ModelUnavailableError()

    def embed(self, texts: list[str], task: EmbedTask = EmbedTask.document) -> list[list[float]]:
        raise ModelUnavailableError()
