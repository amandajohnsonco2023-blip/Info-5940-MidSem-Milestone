"""SafeFetcher: the only network code besides Gemini (BR-U2-11.1 to 11.3; NFR design US1, UR7).

For every request and every redirect hop: resolve the host once, check every address
(`validate_public_url`), then connect to that checked IP with the real host name in the
`Host` header and as the TLS server name (`sni_hostname`), so certificates are still checked
against the real site and DNS can't change the address between check and connect (U2-SEC-2).
Responses are streamed and abandoned past 5 MB or 30 seconds. One request at a time, with a
0.5-second pause between requests (U2-REL-7).
"""

import ipaddress
import logging
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from app.ingestion.site.limits import (
    CONNECT_TIMEOUT_SECONDS,
    MAX_REDIRECTS,
    MAX_RESPONSE_BYTES,
    READ_TIMEOUT_SECONDS,
    REQUEST_PAUSE_SECONDS,
    TOTAL_TIMEOUT_SECONDS,
    USER_AGENT,
)
from app.ingestion.site.robots import RobotsRules
from app.ingestion.site.urls import IPAddress, Resolver, UnsafeUrl, validate_public_url

log = logging.getLogger(__name__)

_REDIRECTS = {301, 302, 303, 307, 308}
_KINDS = {"text/html": "html", "application/xhtml+xml": "html", "application/pdf": "pdf",
          "text/plain": "text"}


class FetchError(Exception):
    """A fetch that failed; `reason` is a SkippedItem reason (domain-entities 3.2)."""

    def __init__(self, reason: str, url: str) -> None:
        super().__init__(f"{reason}: {url}")
        self.reason = reason
        self.url = url


@dataclass(frozen=True)
class FetchedDocument:
    url: str  # final URL after redirects, with the real host name
    kind: str  # "html" | "pdf" | "text"
    data: bytes
    charset: str | None
    link_text: str | None = None
    is_entry: bool = False

    def text(self) -> str:
        try:
            return self.data.decode(self.charset or "utf-8", errors="replace")
        except LookupError:
            return self.data.decode("utf-8", errors="replace")


def system_resolver(host: str) -> list[IPAddress]:
    infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos))


def _content_type(response: httpx.Response) -> tuple[str, str | None]:
    raw = response.headers.get("content-type", "")
    main = raw.split(";")[0].strip().lower()
    charset = None
    for part in raw.split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value:
            charset = value.strip("\"' ")
    return main, charset


class SafeFetcher:
    def __init__(self, resolver: Resolver = system_resolver,
                 transport: httpx.BaseTransport | None = None,
                 monotonic: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.resolver = resolver
        self.monotonic = monotonic
        self.sleep = sleep
        self._last_request: float | None = None
        self._client = httpx.Client(
            transport=transport,
            timeout=httpx.Timeout(connect=CONNECT_TIMEOUT_SECONDS, read=READ_TIMEOUT_SECONDS,
                                  write=READ_TIMEOUT_SECONDS, pool=CONNECT_TIMEOUT_SECONDS),
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,*/*;q=0.5"},
            trust_env=False,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "SafeFetcher":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # --- one hop ------------------------------------------------------------------------------

    def _pause(self) -> None:
        if self._last_request is not None:
            wait = REQUEST_PAUSE_SECONDS - (self.monotonic() - self._last_request)
            if wait > 0:
                self.sleep(wait)
        self._last_request = self.monotonic()

    def _pinned_request(self, url: str) -> httpx.Request:
        """US1 steps 1-4: validate, then address the checked IP with the real host name."""
        valid = validate_public_url(url, self.resolver)
        ip = valid.addresses[0]
        ip_host = f"[{ip}]" if ip.version == 6 else str(ip)
        parts = urlsplit(valid.url)
        target = urlunsplit((valid.scheme, ip_host, parts.path or "/", parts.query, ""))
        extensions = {"sni_hostname": valid.host} if valid.scheme == "https" else {}
        return self._client.build_request("GET", target, headers={"Host": valid.host},
                                          extensions=extensions)

    def _read(self, response: httpx.Response, url: str, started: float) -> bytes:
        declared = response.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
            raise FetchError("too_large", url)
        body = bytearray()
        for chunk in response.iter_bytes():
            body.extend(chunk)
            if len(body) > MAX_RESPONSE_BYTES:
                raise FetchError("too_large", url)
            if self.monotonic() - started > TOTAL_TIMEOUT_SECONDS:
                raise FetchError("timeout", url)
        return bytes(body)

    # --- public -------------------------------------------------------------------------------

    def fetch(self, url: str, *, link_text: str | None = None, is_entry: bool = False,
              accept: tuple[str, ...] = ("html", "pdf")) -> FetchedDocument:
        """Fetch one URL safely, following at most 5 redirects, each re-checked."""
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            try:
                request = self._pinned_request(current)
            except UnsafeUrl:
                raise FetchError("unsafe", current) from None
            self._pause()
            started = self.monotonic()
            try:
                response = self._client.send(request, stream=True)
                try:
                    if response.status_code in _REDIRECTS and "location" in response.headers:
                        current = urljoin(current, response.headers["location"])
                        continue
                    if response.status_code >= 400:
                        raise FetchError("unreachable", current)
                    main, charset = _content_type(response)
                    kind = _KINDS.get(main)
                    if kind is None or kind not in accept:
                        raise FetchError("not_html_or_pdf", current)
                    data = self._read(response, current, started)
                finally:
                    response.close()
            except httpx.TimeoutException:
                raise FetchError("timeout", current) from None
            except httpx.HTTPError:
                raise FetchError("unreachable", current) from None
            log.info("fetched %s (%s, %d bytes)", current, kind, len(data))
            return FetchedDocument(url=current, kind=kind, data=data, charset=charset,
                                   link_text=link_text, is_entry=is_entry)
        raise FetchError("unreachable", current)

    def fetch_robots(self, url: str) -> RobotsRules:
        """BR-U2-11.8: robots.txt once per import; anything but a readable file allows all."""
        parts = urlsplit(url)
        robots_url = urlunsplit((parts.scheme.lower(), parts.netloc, "/robots.txt", "", ""))
        try:
            document = self.fetch(robots_url, accept=("text",))
        except FetchError as error:
            log.info("robots.txt not used (%s): %s", error.reason, robots_url)
            return RobotsRules(None)
        return RobotsRules(document.text())
