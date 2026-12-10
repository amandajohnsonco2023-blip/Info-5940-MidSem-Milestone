"""Database engine, sessions and schema creation (L4, U1-REL-1, U1-REL-3)."""

import importlib
from collections.abc import Callable, Iterator
from pathlib import Path

from fastapi import Request
from sqlalchemy import event
from sqlalchemy.engine import Engine, make_url
from sqlmodel import Session, SQLModel, create_engine

# Every module that defines tables. Later units append theirs here so create_all sees them.
MODEL_MODULES = [
    "app.accounts.models",
    "app.courses.models",
    "app.jobs.models",
    "app.sources.models",  # U2
    "app.ingestion.models",  # U2
    "app.trust.models",  # U3
    "app.conflicts.models",  # U3
    "app.guides.models",  # U4
    "app.chat.models",  # U5
]

SessionFactory = Callable[[], Session]


def _set_sqlite_pragmas(dbapi_connection, _record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def make_engine(database_url: str) -> Engine:
    """Create the engine. For SQLite: create the folder and set the PRAGMAs on every connection."""
    url = make_url(database_url)
    connect_args: dict = {}
    if url.get_backend_name() == "sqlite":
        # Sync routes and job threads share the engine across threads.
        connect_args["check_same_thread"] = False
        if url.database and url.database != ":memory:":
            Path(url.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(database_url, connect_args=connect_args)
    if url.get_backend_name() == "sqlite":
        event.listen(engine, "connect", _set_sqlite_pragmas)
    return engine


def import_models() -> None:
    for module in MODEL_MODULES:
        importlib.import_module(module)


def init_db(engine: Engine) -> None:
    """Create any missing tables. No migrations: a changed table means rebuilding the file."""
    import_models()
    SQLModel.metadata.create_all(engine)


def make_session_factory(engine: Engine) -> SessionFactory:
    def factory() -> Session:
        # expire_on_commit=False lets services return objects that templates read after commit.
        return Session(engine, expire_on_commit=False)

    return factory


def get_session(request: Request) -> Iterator[Session]:
    """One session per request. It never commits: services commit once per use case (R5).

    Closing the session discards anything that was not committed.
    """
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()
