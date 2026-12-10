"""Install U5 chat into the app (composition root for C12's chat pages).

`app/factory.py` calls `install` once, after U4's install. Routes build `ChatService` from
`app.state`: the normal model client for embeddings and the chat model client for answers.
"""

from fastapi import FastAPI

from app.chat.render import cite_links
from app.chat.routes import router
from app.llm.deps import build_chat_model_client
from app.llm.types import ModelClient


def install(app: FastAPI, chat_model_client: ModelClient | None = None) -> None:
    state = app.state
    state.chat_model_client = chat_model_client or build_chat_model_client(state.settings)
    state.templates.env.filters["cite_links"] = cite_links
    app.include_router(router)
