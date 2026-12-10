"""Install U5 coverage into the app (composition root for C13's pages).

`app/factory.py` calls `install` once, after the chat install.
"""

from fastapi import FastAPI

from app.coverage.routes import router


def install(app: FastAPI) -> None:
    app.include_router(router)
