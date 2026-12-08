"""HTML to text, page titles and links (BR-U2-11.9) with BeautifulSoup and html.parser."""

from bs4 import BeautifulSoup, Comment

from app.ingestion.parsing import normalize_text

_DROP = ("script", "style", "noscript", "template", "head")
_BLOCKS = ("p", "div", "section", "article", "header", "footer", "nav", "main", "aside", "li",
           "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr", "br", "pre",
           "blockquote", "dl", "dt", "dd", "hr", "tbody", "thead", "caption", "figure")
_CELLS = ("td", "th")


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def page_title(html: str) -> str | None:
    soup = _soup(html)
    if soup.title is None:
        return None
    title = " ".join(soup.title.get_text(" ").split())
    return title or None


def extract_html_text(html: str) -> str:
    """Visible text with line breaks between blocks and " | " between table cells (P-4.6)."""
    soup = _soup(html)
    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()
    for tag in soup.find_all(_DROP):
        tag.decompose()
    for tag in soup.find_all(_CELLS):
        tag.append(" | ")
    for tag in soup.find_all(_BLOCKS):
        tag.insert_before("\n")
        tag.append("\n")
    lines = (" ".join(line.split()) for line in soup.get_text().split("\n"))
    text = "\n".join(line.removesuffix(" |").rstrip() for line in lines)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return normalize_text(text)


def extract_links(html: str) -> list[tuple[str, str]]:
    """(href, link text) for every <a href> in page order."""
    return [(a.get("href", ""), a.get_text(" ")) for a in _soup(html).find_all("a", href=True)]
