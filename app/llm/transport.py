"""The thin seam between GeminiClient and google-genai (NFR design UT2, Q18: A).

Only this module and `messages.py` import google-genai (U2-MAINT-1). Tests replace
`GoogleGenAITransport` with a fake that returns scripted responses and errors.
"""

from typing import Any, Protocol

from google import genai
from google.genai import types


class GeminiTransport(Protocol):
    def generate_content(self, model: str, contents: list[types.Content],
                         config: types.GenerateContentConfig) -> Any: ...

    def embed_content(self, model: str, contents: list[str],
                      config: types.EmbedContentConfig) -> Any: ...


class GoogleGenAITransport:
    """One google-genai client for the whole app. Retries are ours (UR3), so the SDK's are off."""

    def __init__(self, api_key: str) -> None:
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
        )

    def generate_content(self, model, contents, config):
        return self._client.models.generate_content(model=model, contents=contents, config=config)

    def embed_content(self, model, contents, config):
        return self._client.models.embed_content(model=model, contents=contents, config=config)
