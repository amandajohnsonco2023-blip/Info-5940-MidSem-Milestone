"""Application factory and lifespan (L3; NFR design R1, R4).

Run locally with: uv run fastapi dev app/main.py
"""

import logging
from concurrent.futures import Executor
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.accounts.routes import router as accounts_router
from app.accounts.rules import SESSION_LIFETIME
from app.clock import Clock, SystemClock
from app.config import Settings, get_settings
from app.courses.request_routes import router as requests_router
from app.courses.routes import router as courses_router
from app.db import init_db, make_engine, make_session_factory
from app.jobs.routes import router as jobs_router
from app.jobs.runner import JobRunner, make_executor
from app.jobs.services import JobService
from app.logging_setup import configure_logging
from app.templating import TEMPLATE_DIR, make_templates
from app.web.handlers import register_handlers
from app.web.routes import router as web_router

log = logging.getLogger(__name__)

STATIC_DIR = TEMPLATE_DIR.parent / "static"
SESSION_COOKIE = "margins_session"
ROUTERS = (web_router, accounts_router, courses_router, requests_router, jobs_router)
TELEMETRY_OFF = {"tracing": False, "metrics": False, "logs": False}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state = app.state
    configure_logging(state.settings)
    init_db(state.engine)
    session = state.session_factory()
    try:
        recovered = JobService(session, state.clock).recover_interrupted()
    finally:
        session.close()
    log.info(
        "Margins started: database %s, journal mode WAL, %d interrupted job(s) marked failed",
        state.engine.url.database,
        recovered,
    )
    try:
        yield
    finally:
        state.job_runner.shutdown()
        state.engine.dispose()


def create_app(
    settings: Settings | None = None,
    clock: Clock | None = None,
    executor: Executor | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    clock = clock or SystemClock()
    app = FastAPI(
        title="Margins",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # Console logging only (U1-LOG-1). FastAPI's built-in OpenTelemetry bridge is off:
        # with opentelemetry-api 1.46 it misdetects a logger provider and crashes every
        # request (TypeError in get_logger).
        telemetry=TELEMETRY_OFF,
    )

    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    app.state.settings = settings
    app.state.clock = clock
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.templates = make_templates()
    app.state.job_runner = JobRunner(
        executor or make_executor(settings.job_max_workers), session_factory, clock
    )

    # The cookie holds only user_id and login_at; 7 days from login is enforced by login_at.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret.get_secret_value(),
        session_cookie=SESSION_COOKIE,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        same_site="lax",
        https_only=False,
    )
    register_handlers(app)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    for router in ROUTERS:
        app.include_router(router)
    return app


_app: FastAPI | None = None


def __getattr__(name: str) -> FastAPI:
    """`fastapi dev app/main.py` looks up `app`; build it once, only when asked.

    Importing this module (for example `create_app` in tests) needs no .env.
    """
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(name)
