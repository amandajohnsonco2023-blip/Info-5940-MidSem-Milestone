"""Model client lifetime and injection (NFR design UT1, UR6; Q8: A, Q9: A)."""

from fastapi import Request

from app.config import Settings
from app.llm.gemini import GeminiClient
from app.llm.transport import GoogleGenAITransport
from app.llm.types import ModelClient
from app.llm.unavailable import UnavailableModelClient


def build_model_client(settings: Settings) -> ModelClient:
    """One client for the whole app: Gemini when a key is set, otherwise the null client."""
    if settings.gemini_api_key is None:
        return UnavailableModelClient()
    return GeminiClient(
        GoogleGenAITransport(settings.gemini_api_key.get_secret_value()),
        model=settings.gemini_model,
        embedding_model=settings.gemini_embedding_model,
        embedding_dim=settings.gemini_embedding_dim,
        timeout_seconds=settings.gemini_timeout_seconds,
        embed_timeout_seconds=settings.gemini_embed_timeout_seconds,
    )


def get_model_client(request: Request) -> ModelClient:
    return request.app.state.model_client
