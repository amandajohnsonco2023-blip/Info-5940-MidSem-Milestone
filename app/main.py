"""Entry point for the documented start command: `uv run fastapi dev app/main.py` (L3).

The FastAPI CLI finds `app` below. Settings come from the environment and `.env`; a missing
or short SESSION_SECRET stops startup with instructions (U1-SEC-4). Tests use
`app.factory.create_app` and never import this module.
"""

from app.factory import create_app

app = create_app()
