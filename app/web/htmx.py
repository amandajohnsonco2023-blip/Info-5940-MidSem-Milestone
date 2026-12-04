"""HTMX-aware responses: redirects, page-or-partial rendering, flash messages (S2, S3)."""

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import RedirectResponse, Response

FLASH_KEY = "_flash"


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def current_page(request: Request) -> str:
    """The page the user is on: HX-Current-URL for HTMX requests, else this request's path."""
    if is_htmx(request) and (url := request.headers.get("HX-Current-URL")):
        parts = urlsplit(url)
        return parts.path + (f"?{parts.query}" if parts.query else "")
    query = request.url.query
    return request.url.path + (f"?{query}" if query else "")


def redirect(request: Request, url: str) -> Response:
    """303 for normal requests; 204 plus HX-Redirect for HTMX, so HTMX loads a whole page."""
    if is_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": url})
    return RedirectResponse(url, status_code=303)


def flash(request: Request, message: str, kind: str = "info") -> None:
    """Queue a message for the next page (stored in the signed session cookie)."""
    request.session.setdefault(FLASH_KEY, [])
    request.session[FLASH_KEY] = [*request.session[FLASH_KEY], {"message": message, "kind": kind}]


def pop_flashes(request: Request) -> list[dict[str, str]]:
    if "session" not in request.scope:
        return []
    return request.session.pop(FLASH_KEY, [])


def render(
    request: Request,
    template: str,
    context: Mapping[str, Any] | None = None,
    *,
    partial: str | None = None,
    status_code: int = 200,
    headers: Mapping[str, str] | None = None,
) -> Response:
    """Render `partial` for HTMX requests when given, otherwise the whole page."""
    templates = request.app.state.templates
    name = partial if partial is not None and is_htmx(request) else template
    ctx: dict[str, Any] = {
        "user": getattr(request.state, "user", None),
        "flashes": pop_flashes(request) if name == template else [],
    }
    ctx.update(context or {})
    return templates.TemplateResponse(
        request, name, ctx, status_code=status_code, headers=dict(headers or {})
    )
