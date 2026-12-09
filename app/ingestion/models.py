"""Passage table (domain-entities.md 2.3; NFR design UP2)."""

from sqlalchemy import Column, Index, LargeBinary, Text, UniqueConstraint
from sqlmodel import Field, SQLModel


class Passage(SQLModel, table=True):
    __tablename__ = "passages"
    __table_args__ = (
        UniqueConstraint("source_id", "ordinal", name="uq_passage_source_ordinal"),
        Index("ix_passage_course", "course_id"),
        {"sqlite_autoincrement": True},  # new IDs on every re-index (domain-entities 2.3, CD14)
    )

    id: int | None = Field(default=None, primary_key=True)
    source_id: int = Field(foreign_key="sources.id")
    course_id: int = Field(foreign_key="courses.id")
    ordinal: int
    text: str = Field(sa_column=Column(Text, nullable=False))
    char_start: int
    char_end: int
    page_from: int | None = None
    page_to: int | None = None
    embedding: bytes = Field(sa_column=Column(LargeBinary, nullable=False))  # pack_vector
