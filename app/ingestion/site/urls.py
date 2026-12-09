"""URL safety, crawl scope, link selection and crawl caps (BR-U2-11.1 to 11.7). Pure.

The resolver is passed in, so `validate_public_url` is testable without DNS (P-4.1).
"""

import ipaddress
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit, urlunsplit

from app.courses.rules import _ip_is_public, check_public_url_syntax
from app.ingestion.site.limits import (
    ALLOWED_PORTS,
    MAX_LINKED_PAGES,
    MAX_PDFS,
    PRIORITY_KEYWORDS,
)

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str], list[IPAddress]]


class UnsafeUrl(ValueError):
    """The URL is not a public http(s) address on a standard port."""


@dataclass(frozen=True)
class ValidatedUrl:
    url: str  # without fragment
    scheme: str
    host: str  # lowercase, no trailing dot, IPv6 without brackets
    port: int
    addresses: tuple[IPAddress, ...]


@dataclass(frozen=True)
class CrawlLink:
    url: str
    link_text: str
    is_pdf: bool
    priority: bool
    page_order: int


@dataclass(frozen=True)
class CrawlPlan:
    pages: list[CrawlLink] = field(default_factory=list)
    pdfs: list[CrawlLink] = field(default_factory=list)
    over_cap: list[CrawlLink] = field(default_factory=list)


def _host(parts) -> str:
    return (parts.hostname or "").rstrip(".").lower()


def validate_public_url(url: str, resolve: Resolver) -> ValidatedUrl:
    """BR-U2-11.1, U2-SEC-3: http(s), port 80/443 only, no credentials, and every resolved
    address public. IP literals are checked without resolving."""
    if not check_public_url_syntax(url):
        raise UnsafeUrl(url)
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    port = parts.port if parts.port is not None else ALLOWED_PORTS[scheme]
    if port != ALLOWED_PORTS[scheme]:
        raise UnsafeUrl(url)
    host = _host(parts)
    try:
        addresses: tuple[IPAddress, ...] = (ipaddress.ip_address(host),)
    except ValueError:
        try:
            addresses = tuple(resolve(host))
        except Exception:  # noqa: BLE001 - an unresolvable host is not fetchable
            raise UnsafeUrl(url) from None
    if not addresses or not all(_ip_is_public(ip) for ip in addresses):
        raise UnsafeUrl(url)
    clean = urlunsplit((scheme, parts.netloc, parts.path or "/", parts.query, ""))
    return ValidatedUrl(clean, scheme, host, port, addresses)


def normalize_url(url: str) -> str:
    """Lowercase scheme and host, drop default port and fragment; idempotent."""
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    host = _host(parts)
    netloc = f"[{host}]" if ":" in host else host
    try:
        port = parts.port
    except ValueError:
        port = None
    if port is not None and ALLOWED_PORTS.get(scheme) != port:
        netloc += f":{port}"
    return urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))


def scope_folder(url: str) -> tuple[str, str]:
    """BR-U2-11.4: (host, folder) where folder is the path up to and including the last '/'."""
    parts = urlsplit(normalize_url(url))
    path = parts.path or "/"
    return _host(parts), path[: path.rfind("/") + 1]


def in_scope(url: str, scope_url: str) -> bool:
    try:
        parts = urlsplit(url)
        parts.port  # noqa: B018 - raises ValueError for a bad port
    except ValueError:
        return False
    if parts.scheme.lower() not in ALLOWED_PORTS:
        return False
    host, folder = scope_folder(scope_url)
    return _host(parts) == host and (urlsplit(normalize_url(url)).path or "/").startswith(folder)


def _priority(link_text: str, url: str) -> bool:
    haystack = f"{link_text} {urlsplit(url).path}".lower()
    return any(word in haystack for word in PRIORITY_KEYWORDS)


def same_site_links(page_url: str, links: Iterable[tuple[str, str]],
                    scope_url: str | None = None) -> list[CrawlLink]:
    """BR-U2-11.4, 11.7 (P-4.2, P-4.3): in-scope links from (href, text) pairs, resolved against
    the page, without fragments, de-duplicated, never the scope page itself; priority links
    first, page order within each group."""
    scope_url = scope_url or page_url
    excluded = {normalize_url(scope_url), normalize_url(page_url)}
    seen: set[str] = set()
    found: list[CrawlLink] = []
    for order, (href, text) in enumerate(links):
        href = (href or "").strip()
        if not href or href.lower().startswith(("javascript:", "mailto:", "data:", "tel:")):
            continue
        try:
            absolute = normalize_url(urljoin(page_url, href))
        except ValueError:
            continue
        if absolute in seen or absolute in excluded or not in_scope(absolute, scope_url):
            continue
        seen.add(absolute)
        label = " ".join((text or "").split())
        found.append(CrawlLink(
            url=absolute, link_text=label,
            is_pdf=urlsplit(absolute).path.lower().endswith(".pdf"),
            priority=_priority(label, absolute), page_order=order,
        ))
    return sorted(found, key=lambda link: (not link.priority, link.page_order))


def plan_crawl(links: Iterable[CrawlLink], max_pages: int = MAX_LINKED_PAGES,
               max_pdfs: int = MAX_PDFS) -> CrawlPlan:
    """BR-U2-11.6 (P-4.4): split into pages and PDFs, keep priority order, cap each kind;
    everything dropped is reported as over the cap."""
    ordered = sorted(dict.fromkeys(links), key=lambda link: (not link.priority, link.page_order))
    pages = [link for link in ordered if not link.is_pdf]
    pdfs = [link for link in ordered if link.is_pdf]
    return CrawlPlan(pages=pages[:max_pages], pdfs=pdfs[:max_pdfs],
                     over_cap=pages[max_pages:] + pdfs[max_pdfs:])
