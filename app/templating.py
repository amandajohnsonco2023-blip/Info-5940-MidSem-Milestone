"""Jinja2 environment: autoescape on, display filters (BR-9.1, U1-UX-5)."""

from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.courses.rules import format_join_code
from app.web.markdown import render_markdown
from app.web.timefmt import format_calendar_date, local_date, local_datetime, local_time

TEMPLATE_DIR = Path(__file__).parent / "templates"


def make_templates() -> Jinja2Templates:
    templates = Jinja2Templates(directory=str(TEMPLATE_DIR))
    env = templates.env
    env.autoescape = True
    env.filters.update(
        local_date=local_date,
        local_time=local_time,
        local_datetime=local_datetime,
        calendar_date=format_calendar_date,
        markdown=render_markdown,
        join_code=format_join_code,
    )
    return templates
