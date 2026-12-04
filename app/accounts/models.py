"""Account table (domain-entities.md 2.1)."""

from datetime import datetime

from sqlmodel import Field, SQLModel

from app.dbtypes import UTCDateTime


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(max_length=254, unique=True)  # normalized (BR-1.1)
    display_name: str = Field(max_length=50)
    password_hash: str = Field(repr=False)  # bcrypt; never logged (BR-2.11)
    is_instructor: bool = False  # set only by the seeding command (FR-1.3)
    created_at: datetime = Field(sa_type=UTCDateTime)
