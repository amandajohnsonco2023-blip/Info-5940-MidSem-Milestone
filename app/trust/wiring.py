"""Install U3 into the app (composition root for C7, C8 and C11).

`app/factory.py` calls `install` once and `on_startup` after U2's startup work.
"""

import logging

from fastapi import FastAPI
from sqlmodel import Session

from app.conflicts.routes import router as conflicts_router
from app.trust import pages
from app.trust.routes import router as trust_router
from app.trust.service import WeightService

log = logging.getLogger(__name__)


def install(app: FastAPI) -> None:
    extensions = getattr(app.state, "page_extensions", {})
    for page, extension in pages.EXTENSIONS.items():
        extensions.setdefault(page, []).append(extension)
    app.state.page_extensions = extensions
    app.include_router(trust_router)
    app.include_router(conflicts_router)


def on_startup(app: FastAPI, session: Session) -> int:
    """BR-U3-3.10 (Q7: A): recompute every weight once (backfill; new constants apply)."""
    count = WeightService(session).recompute_all()
    log.info("Recomputed trust weights for %d source(s)", count)
    return count
