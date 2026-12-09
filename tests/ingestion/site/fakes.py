"""A fake internet for site-import tests: resolver, transport and generated course sites.

The transport sees what SafeFetcher really sends (an IP address in the URL, the real host in
the Host header and the TLS name), rebuilds the real URL from the Host header, and serves
pages from a dict. Nothing touches the network (U2-TEST-1).
"""

import ipaddress
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.ingestion.site.fetch import SafeFetcher
from tests.pdf_builder import make_pdf

PUBLIC_IP = ipaddress.ip_address("93.184.216.34")
HOST = "www.cs.example.edu"
BASE = f"https://{HOST}/courses/cs2110/2026fa/"


@dataclass
class Reply:
    status: int = 200
    content_type: str = "text/html; charset=utf-8"
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    error: Exception | None = None


def html(body: str, title: str = "CS 2110") -> Reply:
    return Reply(body=f"<html><head><title>{title}</title></head><body>{body}</body></html>"
                 .encode())


def pdf(*pages: str) -> Reply:
    return Reply(content_type="application/pdf", body=make_pdf(list(pages)))


class FakeResolver:
    """host -> queue of answers (each a list of IPs); the last answer repeats."""

    def __init__(self) -> None:
        self.answers: dict[str, deque[list]] = defaultdict(deque)
        self.calls: list[str] = []

    def set(self, host: str, *answers: list) -> None:
        self.answers[host] = deque(answers)

    def __call__(self, host: str):
        self.calls.append(host)
        queue = self.answers.get(host)
        if not queue:
            return [PUBLIC_IP]
        return queue.popleft() if len(queue) > 1 else queue[0]


@dataclass
class Sent:
    url: str  # what was really requested (IP address in the host part)
    host_header: str
    sni: str | None
    real_url: str


class FakeInternet:
    def __init__(self) -> None:
        self.pages: dict[str, Reply | Callable[[], Reply]] = {}
        self.sent: list[Sent] = []
        self.resolver = FakeResolver()

    def add(self, url: str, reply: Reply | Callable[[], Reply]) -> None:
        self.pages[url] = reply

    def handler(self, request: httpx.Request) -> httpx.Response:
        host = request.headers["host"]
        parts = urlsplit(str(request.url))
        real = urlunsplit((parts.scheme, host, parts.path, parts.query, ""))
        self.sent.append(Sent(str(request.url), host, request.extensions.get("sni_hostname"),
                              real))
        reply = self.pages.get(real)
        if callable(reply):
            reply = reply()
        if reply is None:
            return httpx.Response(404, text="not found")
        if reply.error is not None:
            raise reply.error
        headers = {"content-type": reply.content_type, **reply.headers}
        return httpx.Response(reply.status, headers=headers, content=reply.body)

    def fetcher(self, **kwargs) -> SafeFetcher:
        kwargs.setdefault("sleep", lambda seconds: None)
        return SafeFetcher(resolver=self.resolver, transport=httpx.MockTransport(self.handler),
                           **kwargs)

    def factory(self, **kwargs) -> Callable[[], SafeFetcher]:
        return lambda: self.fetcher(**kwargs)

    def requested(self) -> list[str]:
        return [s.real_url for s in self.sent]


def cs2110_like_site(internet: FakeInternet, lectures: int = 4, base: str = BASE) -> None:
    """A numbered, dated schedule on the entry page; a page and a slide PDF per lecture."""
    rows = "".join(
        f'<tr><td>{n}</td><td>Sep {n}</td><td><a href="lectures/{n:02d}.html">Lecture {n}: '
        f'Topic {n}</a></td></tr>' for n in range(1, lectures + 1))
    internet.add(base, html(f"<h1>Schedule</h1><table>{rows}</table>"
                            '<a href="staff.html">Staff</a>'
                            '<a href="https://courses.cis.example.edu/x">CIS</a>'))
    internet.add(base + "staff.html", html("<p>Office hours are on Tuesdays.</p>", "Staff"))
    for n in range(1, lectures + 1):
        internet.add(base + f"lectures/{n:02d}.html",
                     html(f"<h1>Lecture {n}</h1><p>Notes about topic {n} and linked nodes.</p>"
                          f'<a href="../slides/lec{n:02d}.pdf">slides</a>', f"Lecture {n}"))
        internet.add(base + f"slides/lec{n:02d}.pdf",
                     pdf(f"Lecture {n} slides\n" + f"Topic {n} explained with nodes. " * 12))


def topic_list_site(internet: FakeInternet, base: str = BASE) -> None:
    """Like CS 3780: topics but no numbered or dated schedule."""
    internet.add(base, html("<h1>Topics</h1><ul><li>Linear regression</li><li>Kernels</li>"
                            "<li>Boosting</li></ul>"))
