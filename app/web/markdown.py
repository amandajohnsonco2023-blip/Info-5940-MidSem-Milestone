"""Safe Markdown rendering: raw HTML off, links limited to http, https and mailto (BR-9.2)."""

from markdown_it import MarkdownIt
from markupsafe import Markup

ALLOWED_LINK_SCHEMES = ("http:", "https:", "mailto:")


def _link_is_allowed(url: str) -> bool:
    cleaned = "".join(ch for ch in url if not ch.isspace() and ord(ch) >= 32).lower()
    return cleaned.startswith(ALLOWED_LINK_SCHEMES)


_md = MarkdownIt("commonmark", {"html": False})
_md.validateLink = _link_is_allowed  # type: ignore[method-assign]


def render_markdown(text: str) -> Markup:
    """Render Markdown to HTML. Input HTML comes out as escaped text, so the result is safe."""
    # Safe: markdown-it escapes all input HTML because html=False.
    return Markup(_md.render(text))
