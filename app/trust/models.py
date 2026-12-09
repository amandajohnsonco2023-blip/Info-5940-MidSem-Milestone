"""Trust tables (domain-entities.md 2.1 to 2.4).

Rows that point at a source are removed by U2's single delete step `remove_source_rows`,
which calls `app.trust.cleanup.remove_trust_rows` first (BR-U3-9.1).
"""

from datetime import datetime

from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.dbtypes import UTCDateTime
from app.trust.enums import AgreementOutcome


class Upvote(SQLModel, table=True):
    __tablename__ = "upvotes"
    __table_args__ = (
        UniqueConstraint("source_id", "user_id", name="uq_upvote_source_user"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    source_id: int = Field(foreign_key="sources.id")
    user_id: int = Field(foreign_key="users.id")
    created_at: datetime = Field(sa_type=UTCDateTime)


class SlidesFlag(SQLModel, table=True):
    __tablename__ = "slides_flags"
    __table_args__ = (
        UniqueConstraint("source_id", "user_id", name="uq_slides_flag_source_user"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    source_id: int = Field(foreign_key="sources.id")
    user_id: int = Field(foreign_key="users.id")
    created_at: datetime = Field(sa_type=UTCDateTime)


class Endorsement(SQLModel, table=True):
    """At most one per source, the course's endorsement (Q3: A)."""

    __tablename__ = "endorsements"
    __table_args__ = (
        UniqueConstraint("source_id", name="uq_endorsement_source"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    source_id: int = Field(foreign_key="sources.id")
    endorsed_by: int = Field(foreign_key="users.id")
    created_at: datetime = Field(sa_type=UTCDateTime)


class AgreementRecord(SQLModel, table=True):
    """One per (conflict, source); a conflict's set is always replaced, never added to
    (BR-U3-7.4). Only student notes and website sources get records (Q13: A)."""

    __tablename__ = "agreement_records"
    __table_args__ = (
        UniqueConstraint("conflict_id", "source_id", name="uq_agreement_conflict_source"),
        Index("ix_agreement_source", "source_id"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    conflict_id: int = Field(foreign_key="conflicts.id")
    source_id: int = Field(foreign_key="sources.id")
    outcome: AgreementOutcome
    created_at: datetime = Field(sa_type=UTCDateTime)
