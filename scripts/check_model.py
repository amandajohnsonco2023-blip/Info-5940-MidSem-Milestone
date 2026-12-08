"""Check the Gemini key and models by hand (U2-MAINT-4; requirements D10).

    uv run python scripts/check_model.py

Makes three live calls through Margins' own GeminiClient, using GEMINI_* from `.env`:
a function-calling round trip (the tool result goes back as role "user"), one structured
output with the lecture-suggestion schema, and one embedding at GEMINI_EMBEDDING_DIM.
Prints pass or fail and timings; never prints the key. Not part of pytest or CI.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic_settings import BaseSettings, SettingsConfigDict  # noqa: E402

from app.ingestion.suggest import LectureSuggestionResult  # noqa: E402
from app.llm.gemini import GeminiClient  # noqa: E402
from app.llm.transport import GoogleGenAITransport  # noqa: E402
from app.llm.types import Message, ToolDeclaration, ToolResult  # noqa: E402


class _GeminiOnly(BaseSettings):
    """Only the GEMINI_* settings, so the check runs without SESSION_SECRET."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dim: int = 3072
    gemini_timeout_seconds: int = 30
    gemini_embed_timeout_seconds: int = 20


TOOL = ToolDeclaration(
    "get_lecture", "Look up a lecture of the course by its number and return its title.",
    {"type": "object", "properties": {"number": {"type": "integer"}}, "required": ["number"]})
OUTLINE = ("L4 (2026-09-08): Recursion\nL5 (2026-09-10): Linked Data - nodes, references\n"
           "L6 (2026-09-15): Trees")
NOTE = "class Node { int val; Node next; } Inserting at the head: the new node points to the head."


def timed(label: str, call) -> bool:
    started = time.perf_counter()
    try:
        detail = call()
    except Exception as error:  # noqa: BLE001 - report every failure, never the key
        print(f"FAIL {label} ({time.perf_counter() - started:.2f} s): {type(error).__name__}: "
              f"{getattr(error, 'message', '')}")
        return False
    print(f"PASS {label} ({time.perf_counter() - started:.2f} s): {detail}")
    return True


def main() -> int:
    raw = _GeminiOnly()
    if not raw.gemini_api_key:
        print("GEMINI_API_KEY is empty in .env. Add your own key from "
              "https://aistudio.google.com/apikey (never commit it).")
        return 2
    client = GeminiClient(
        GoogleGenAITransport(raw.gemini_api_key), model=raw.gemini_model,
        embedding_model=raw.gemini_embedding_model, embedding_dim=raw.gemini_embedding_dim,
        timeout_seconds=raw.gemini_timeout_seconds,
        embed_timeout_seconds=raw.gemini_embed_timeout_seconds)
    print(f"Key present (length {len(raw.gemini_api_key)}); model {raw.gemini_model}; "
          f"embeddings {raw.gemini_embedding_model} at {raw.gemini_embedding_dim} dimensions")

    def round_trip() -> str:
        question = Message.user("What is lecture 5 of the course called? Use the tool.")
        first = client.generate([question], tools=[TOOL], system="Answer using the tools.")
        call = first.tool_calls[0]
        result = Message(role="tool", tool_results=(ToolResult(call.id, call.name, {
            "title": "Linked Data" if int(call.arguments.get("number", 0)) == 5 else "?"}),))
        second = client.generate([question, Message(role="model", text=first.text,
                                                    tool_calls=first.tool_calls), result],
                                 tools=[TOOL], system="Answer using the tools.")
        return f"tool {call.name}({call.arguments}) -> {second.text!r}"

    def structured() -> str:
        result = client.generate_structured(
            [Message.user(f"Outline:\n{OUTLINE}\n\nNote:\n{NOTE}")], LectureSuggestionResult,
            system="Which lectures does the note cover? Confidence high, medium or low.")
        return str([(s.lecture_number, s.confidence.value) for s in result.suggestions])

    def embed() -> str:
        vectors = client.embed(["Title: Lecture 5\n\nA node holds a value and next."])
        return f"{len(vectors)} vector of {len(vectors[0])} dimensions"

    results = [timed("function-calling round trip", round_trip),
               timed("structured output", structured), timed("embedding", embed)]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
