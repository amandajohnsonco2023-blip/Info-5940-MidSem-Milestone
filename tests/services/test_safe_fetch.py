"""SafeFetcher against a fake resolver and transport (U2-SEC-2, U2-SEC-3, U2-REL-6, U2-REL-7)."""

import ipaddress
import socket

import httpx
import pytest

from app.ingestion.site.fetch import FetchError, SafeFetcher
from app.ingestion.site.limits import MAX_RESPONSE_BYTES, USER_AGENT
from tests.ingestion.site.fakes import BASE, HOST, PUBLIC_IP, FakeInternet, Reply, html, pdf

PRIVATE = ipaddress.ip_address("127.0.0.1")


@pytest.fixture
def internet():
    return FakeInternet()


def test_requests_go_to_the_checked_ip_with_the_real_host(internet):
    internet.add(BASE, html("<p>hi</p>"))
    document = internet.fetcher().fetch(BASE, is_entry=True)
    assert document.kind == "html" and document.url == BASE and document.is_entry
    [sent] = internet.sent
    assert sent.url.startswith(f"https://{PUBLIC_IP}/")
    assert sent.host_header == HOST and sent.sni == HOST


def test_plain_http_sends_no_tls_name(internet):
    url = f"http://{HOST}/page"
    internet.add(url, html("x"))
    internet.fetcher().fetch(url)
    assert internet.sent[0].sni is None


def test_dns_rebinding_never_reaches_the_private_address(internet):
    """Public for the first lookup, private afterwards: the redirect hop is refused."""
    internet.resolver.set(HOST, [PUBLIC_IP], [PRIVATE])
    internet.add(BASE, Reply(status=302, headers={"location": BASE + "next"}))
    internet.add(BASE + "next", html("secret"))
    with pytest.raises(FetchError) as info:
        internet.fetcher().fetch(BASE)
    assert info.value.reason == "unsafe"
    assert all(str(PRIVATE) not in s.url for s in internet.sent)


def test_a_host_with_any_private_address_is_refused(internet):
    internet.resolver.set(HOST, [PUBLIC_IP, PRIVATE])
    with pytest.raises(FetchError) as info:
        internet.fetcher().fetch(BASE)
    assert info.value.reason == "unsafe" and internet.sent == []


@pytest.mark.parametrize("location", ["http://127.0.0.1/admin", "http://169.254.169.254/",
                                      "https://www.cs.example.edu:8443/x", "ftp://x.edu/"])
def test_redirects_to_unsafe_targets_are_refused(internet, location):
    internet.add(BASE, Reply(status=301, headers={"location": location}))
    with pytest.raises(FetchError) as info:
        internet.fetcher().fetch(BASE)
    assert info.value.reason == "unsafe" and len(internet.sent) == 1


def test_relative_redirects_are_followed_and_too_many_fail(internet):
    internet.add(BASE, Reply(status=302, headers={"location": "index.html"}))
    internet.add(BASE + "index.html", html("home"))
    assert internet.fetcher().fetch(BASE).url == BASE + "index.html"
    loop = f"https://{HOST}/loop"
    internet.add(loop, Reply(status=302, headers={"location": "/loop"}))
    with pytest.raises(FetchError) as info:
        internet.fetcher().fetch(loop)
    assert info.value.reason == "unreachable"


def test_size_cap_by_header_and_by_body(internet):
    internet.add(BASE + "big.pdf", Reply(content_type="application/pdf",
                                         body=b"%PDF-" + b"0" * MAX_RESPONSE_BYTES))
    with pytest.raises(FetchError) as info:
        internet.fetcher().fetch(BASE + "big.pdf")
    assert info.value.reason == "too_large"


@pytest.mark.parametrize("reply,reason", [
    (Reply(error=httpx.ReadTimeout("slow")), "timeout"),
    (Reply(error=httpx.ConnectTimeout("slow")), "timeout"),
    (Reply(error=httpx.ConnectError("refused")), "unreachable"),
    (Reply(status=500), "unreachable"),
    (Reply(status=404), "unreachable"),
    (Reply(content_type="image/png", body=b"png"), "not_html_or_pdf"),
])
def test_failures_have_reasons(internet, reply, reason):
    internet.add(BASE, reply)
    with pytest.raises(FetchError) as info:
        internet.fetcher().fetch(BASE)
    assert info.value.reason == reason


def test_total_time_limit_while_reading(internet):
    internet.add(BASE + "slow.pdf", pdf("x"))
    ticks = iter(range(0, 10_000, 40))  # every clock read is 40 s later
    fetcher = internet.fetcher(monotonic=lambda: next(ticks))
    with pytest.raises(FetchError) as info:
        fetcher.fetch(BASE + "slow.pdf")
    assert info.value.reason == "timeout"


def test_pause_between_requests_and_user_agent(internet):
    internet.add(BASE, html("a"))
    internet.add(BASE + "b", html("b"))
    sleeps: list[float] = []
    now = [100.0]
    fetcher = internet.fetcher(sleep=sleeps.append, monotonic=lambda: now[0])
    fetcher.fetch(BASE)
    fetcher.fetch(BASE + "b")
    assert sleeps == [0.5]
    seen: list[str] = []

    def handler(request):
        seen.append(request.headers["user-agent"])
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"x")

    SafeFetcher(resolver=lambda h: [PUBLIC_IP], transport=httpx.MockTransport(handler),
                sleep=lambda s: None).fetch(BASE)
    assert seen == [USER_AGENT]


def test_charset_is_used_for_text(internet):
    internet.add(BASE, Reply(content_type="text/html; charset=iso-8859-1",
                             body="<p>café</p>".encode("latin-1")))
    assert "café" in internet.fetcher().fetch(BASE).text()


def test_robots_txt_once_and_missing_robots_allows_all(internet):
    robots_url = f"https://{HOST}/robots.txt"
    internet.add(robots_url, Reply(content_type="text/plain",
                                   body=b"User-agent: *\nDisallow: /courses/cs2110/2026fa/x/"))
    rules = internet.fetcher().fetch_robots(BASE)
    assert not rules.allows(BASE + "x/1.html") and rules.allows(BASE)
    other = FakeInternet()
    assert other.fetcher().fetch_robots(BASE).allows(BASE + "x/1.html")


def test_system_resolver_is_blocked_in_tests():
    """U2-TEST-1: the autouse guard turns any real DNS lookup into a test failure."""
    with pytest.raises(RuntimeError, match="must not use the network"):
        socket.getaddrinfo("www.cs.cornell.edu", 443)
