"""Install U4 into the app (composition root for C10 and C12).

`app/factory.py` calls `install` once, after U3's install. Routes build `GuideService` from
`app.state` (the model client from U2's wiring, U1's job runner, settings).
"""

from fastapi import FastAPI

from app.guides.routes import router


def install(app: FastAPI) -> None:
    app.include_router(router)
