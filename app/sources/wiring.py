"""Install U2 into the app (composition root; NFR design logical components section 2).

`app/factory.py` calls `install` once; it is the only U1 file that imports U2 (U2-MAINT-2).
"""

import logging
from collections.abc import Callable

from fastapi import FastAPI
from sqlmodel import Session

from app.ingestion.service import IngestionService
from app.ingestion.site.fetch import SafeFetcher
from app.ingestion.site.routes import router as import_router
from app.ingestion.site.service import start_import_after_create
from app.llm.deps import build_model_client
from app.llm.types import ModelClient
from app.sources import pages
from app.sources.routes import router as sources_router

QUIET_LOGGERS = ("google_genai", "google.genai", "httpx", "httpx2", "httpcore", "pypdf")


def install(app: FastAPI, model_client: ModelClient | None = None,
            fetcher_factory: Callable[[], SafeFetcher] | None = None) -> None:
    state = app.state
    state.model_client = model_client or build_model_client(state.settings)
    state.fetcher_factory = fetcher_factory or SafeFetcher
    state.on_course_created = start_import_after_create(
        state.session_factory, state.clock, lambda: state.model_client, state.job_runner,
        lambda: state.fetcher_factory())
    extensions = getattr(state, "page_extensions", {})
    extensions.setdefault("course_page", []).append(pages.course_page)
    extensions.setdefault("lecture_page", []).append(pages.lecture_page)
    state.page_extensions = extensions
    app.include_router(sources_router)
    app.include_router(import_router)


def on_startup(app: FastAPI, session: Session) -> int:
    """Run after U1's startup recovery: interrupted sources become "Indexing pending"."""
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)  # never log request bodies (US5)
    return IngestionService(session, app.state.clock, app.state.model_client
                            ).recover_interrupted()
