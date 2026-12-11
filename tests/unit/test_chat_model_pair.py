"""ChatModelPair sends agent turns to the chat client and embeddings to the normal client
(U5-REL-1, logical-components section 2)."""

from pydantic import BaseModel

from app.chat.model_pair import ChatModelPair
from app.llm.fake import FakeModelClient
from app.llm.types import EmbedTask, Message, ModelTurn


class Shape(BaseModel):
    value: int


def test_each_method_reaches_the_right_client():
    chat, normal = FakeModelClient(4), FakeModelClient(4)
    pair = ChatModelPair(chat=chat, normal=normal)
    chat.queue_turn(ModelTurn(text="answer", tool_calls=[]))
    chat.queue_structured(Shape, {"value": 3})

    assert pair.generate([Message.user("q")]).text == "answer"
    assert pair.generate_structured([Message.user("q")], Shape).value == 3
    vectors = pair.embed(["query"], task=EmbedTask.query)

    assert len(vectors) == 1 and len(vectors[0]) == 4
    assert [kind for kind, _ in chat.calls] == ["generate", "structured"]
    assert [kind for kind, _ in normal.calls] == ["embed"]
