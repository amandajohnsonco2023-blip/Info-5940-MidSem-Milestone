"""Chat tables (U5 domain-entities.md 1.1-1.2; NFR Design PF3).

Citation labels are not stored: answers keep the cited source IDs and labels are built for the
viewer each time the thread is shown (BR-U5-3.6).
"""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, Column, Index, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.chat.outcome import AnswerOutcome
from app.dbtypes import UTCDateTime


class MessageRole(StrEnum):
    question = "question"
    answer = "answer"


class ChatThread(SQLModel, table=True):
    """One conversation of one user in one course; created by its first answer (BR-U5-6.3)."""

    __tablename__ = "chat_threads"
    __table_args__ = (
        Index("ix_chat_thread_owner", "course_id", "user_id", "last_activity_at"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    course_id: int = Field(foreign_key="courses.id")
    user_id: int = Field(foreign_key="users.id")
    title: str = Field(max_length=60)
    created_at: datetime = Field(sa_type=UTCDateTime)
    last_activity_at: datetime = Field(sa_type=UTCDateTime)


class ChatMessage(SQLModel, table=True):
    """Questions and answers alternate; positions are 0..n-1 within a thread (CC1)."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        UniqueConstraint("thread_id", "position", name="uq_chat_message_position"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    thread_id: int = Field(foreign_key="chat_threads.id")
    position: int
    role: MessageRole
    outcome: AnswerOutcome | None = None
    body: str
    cited_source_ids: list[int] = Field(default_factory=list,
                                        sa_column=Column(JSON, nullable=False))
    uncovered_part: str | None = None
    created_at: datetime = Field(sa_type=UTCDateTime)
