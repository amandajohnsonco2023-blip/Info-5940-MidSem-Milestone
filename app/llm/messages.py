"""Convert Margins messages to and from the Gemini format (BR-U2-13.5, P-9.1).

Gemini accepts only roles `user` and `model`; tool results go back as role `user` with
function-response parts (D10 model check, 2026-12-08).
"""

from google.genai import types

from app.llm.types import Message, ToolCall, ToolResult

# Prefix for IDs Margins makes up when Gemini sends a call without one. Gemini's own IDs
# start with "call_", so this must differ (live check, CD17).
SYNTHETIC_ID_PREFIX = "margins-local-"


def _provider_id(tool_id: str) -> str | None:
    """IDs Margins made up for calls Gemini sent without one are not sent back."""
    return None if tool_id.startswith(SYNTHETIC_ID_PREFIX) else tool_id


def _local_id(provider_id: str | None, index: int) -> str:
    return provider_id or f"{SYNTHETIC_ID_PREFIX}{index}"


def to_provider(messages: list[Message]) -> list[types.Content]:
    contents: list[types.Content] = []
    for message in messages:
        parts: list[types.Part] = []
        if message.text:
            parts.append(types.Part.from_text(text=message.text))
        for call in message.tool_calls:
            parts.append(types.Part(
                function_call=types.FunctionCall(id=_provider_id(call.id), name=call.name,
                                                 args=dict(call.arguments)),
                thought_signature=call.signature))
        for result in message.tool_results:
            parts.append(types.Part(function_response=types.FunctionResponse(
                id=_provider_id(result.call_id), name=result.name,
                response=dict(result.content))))
        role = "model" if message.role == "model" else "user"
        contents.append(types.Content(role=role, parts=parts))
    return contents


def tool_calls_of(parts: list[types.Part]) -> tuple[ToolCall, ...]:
    calls = [p for p in parts if p.function_call is not None]
    return tuple(
        ToolCall(id=_local_id(p.function_call.id, i), name=p.function_call.name or "",
                 arguments=dict(p.function_call.args or {}), signature=p.thought_signature)
        for i, p in enumerate(calls)
    )


def text_of(parts: list[types.Part]) -> str | None:
    texts = [p.text for p in parts if p.text and not getattr(p, "thought", False)]
    return "".join(texts) if texts else None


def from_provider(contents: list[types.Content]) -> list[Message]:
    messages: list[Message] = []
    for content in contents:
        parts = list(content.parts or [])
        responses = [p.function_response for p in parts if p.function_response is not None]
        if content.role == "model":
            messages.append(Message(role="model", text=text_of(parts),
                                    tool_calls=tool_calls_of(parts)))
        elif responses:
            messages.append(Message(role="tool", tool_results=tuple(
                ToolResult(call_id=_local_id(r.id, i), name=r.name or "",
                           content=dict(r.response or {}))
                for i, r in enumerate(responses))))
        else:
            messages.append(Message(role="user", text=text_of(parts)))
    return messages
