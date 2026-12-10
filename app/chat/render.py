"""Turn the `[n]` markers in a rendered answer into links to its source list
(frontend-components.md section 1, Accessibility)."""

import re

from markupsafe import Markup

_MARKER = re.compile(r"\[(\d+)\]")


def cite_links(html: Markup, message_id: int) -> Markup:
    """`html` is already-escaped Markdown output; markers become in-page anchors."""
    def link(match: re.Match[str]) -> str:
        n = match.group(1)
        return (f'<a href="#source-{int(message_id)}-{n}" class="cite-link" '
                f'data-testid="chat-cite-link">[{n}]</a>')
    return Markup(_MARKER.sub(link, str(html)))  # noqa: S704 - input is escaped Markdown output
