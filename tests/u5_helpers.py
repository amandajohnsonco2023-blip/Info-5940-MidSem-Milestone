"""U5 test helpers: a chat service on U4's seed course and scripted chat runs."""

from app.chat.service import ChatService
from tests.u4_helpers import call, fake, pids, text, tools


def chat_service(session, clock, chat=None, normal=None, **kwargs) -> ChatService:
    return ChatService(session, clock, model=normal or fake(), chat_model=chat or fake(),
                       **kwargs)


def script_answer(chat, answer: str, query: str = "balanced tree height") -> None:
    """One search, then the final answer text."""
    chat.queue_turn(tools(call("retrieve_passages", query=query, top_k=8)))
    chat.queue_turn(text(answer))


def cited_answer(session, seed) -> str:
    p = pids(session, seed)
    return (f"A balanced tree has height log n. [P{p['material']}][P{p['a']}]\n\n"
            f"One note says n instead [P{p['b']}].")
