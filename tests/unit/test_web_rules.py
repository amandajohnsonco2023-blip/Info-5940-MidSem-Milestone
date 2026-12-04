"""Pure web rules: P-1.1 (safe Markdown), P-1.2 (session expiry), time formatting examples."""

import string
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.accounts.rules import SESSION_LIFETIME, session_is_valid
from app.web.markdown import render_markdown
from app.web.timefmt import format_calendar_date, local_date, local_datetime, local_time

# --- P-1.1 safe Markdown ------------------------------------------------------------------

MARKDOWN_TAGS = {
    "p", "a", "em", "strong", "code", "pre", "ul", "ol", "li", "blockquote", "hr", "br",
    "img", "h1", "h2", "h3", "h4", "h5", "h6",
}
ALLOWED_ATTRS = {"href", "src", "alt", "title", "start", "class"}

hostile_html = st.sampled_from(
    [
        "<script>alert(1)</script>",
        "<img src=x onerror=alert(1)>",
        '<a href="javascript:alert(1)">x</a>',
        "<iframe src=//evil></iframe>",
        "<div onclick='x()'>d</div>",
        "<svg/onload=alert(1)>",
        "<style>body{}</style>",
        "<b>bold</b>",
    ]
)
hostile_links = st.sampled_from(
    [
        "[x](javascript:alert(1))",
        "[x](JaVaScRiPt:alert(1))",
        "[x](  javascript:alert(1))",
        "[x](java\tscript:alert(1))",
        "![i](javascript:alert(1))",
        "<javascript:alert(1)>",
        "[x](data:text/html,<script>)",
        "[x](vbscript:msgbox)",
    ]
)
plain = st.text(string.ascii_letters + string.digits + " *_#-\n`>", max_size=30)
markdown_documents = st.lists(st.one_of(hostile_html, hostile_links, plain), max_size=8).map(
    "".join
)


class _TagCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, list[tuple[str, str | None]]]] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, attrs))


@given(markdown_documents)
def test_p_1_1_render_markdown_emits_no_input_html_or_script_links(text):
    """P-1.1 (invariant): only Markdown's own tags, only http/https/mailto links."""
    html = str(render_markdown(text))
    collector = _TagCollector()
    collector.feed(html)
    for tag, attrs in collector.tags:
        assert tag in MARKDOWN_TAGS, tag
        for name, value in attrs:
            assert name in ALLOWED_ATTRS, name
            if name in ("href", "src"):
                assert (value or "").lower().startswith(("http:", "https:", "mailto:")), value
    assert "<script" not in html.lower()


def test_render_markdown_examples():
    html = str(render_markdown("**bold** [site](https://cornell.edu) <b>x</b>"))
    assert "<strong>bold</strong>" in html
    assert '<a href="https://cornell.edu">site</a>' in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html
    assert "<a" not in str(render_markdown("[x](javascript:alert(1))"))
    assert "<a" not in str(render_markdown("[x](/relative/path)"))


# --- P-1.2 session expiry -----------------------------------------------------------------

moments = st.datetimes(
    min_value=datetime(2024, 1, 1), max_value=datetime(2030, 1, 1), timezones=st.just(UTC)
)


@given(moments, moments)
def test_p_1_2_session_valid_exactly_under_seven_days(login_at, now):
    """P-1.2 (oracle): valid exactly when now - login_at < 7 days."""
    assert session_is_valid(login_at, now) == (now - login_at < timedelta(days=7))


def test_session_expiry_examples():
    login = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
    assert session_is_valid(login, login + SESSION_LIFETIME - timedelta(seconds=1))
    assert not session_is_valid(login, login + SESSION_LIFETIME)
    assert not session_is_valid(None, login)


# --- Time formatting (U1-UX-5) ------------------------------------------------------------


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=UTC)


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (utc(2026, 9, 2, 19, 5), "Wed, Sep 2, 3:05 PM"),
        # 03:00 UTC on Sep 2 is still the evening of Sep 1 in New York.
        (utc(2026, 9, 2, 3, 0), "Tue, Sep 1, 11:00 PM"),
        # Spring forward, Sun Mar 8 2026: 1:59 AM EST, then 3:00 AM EDT.
        (utc(2026, 3, 8, 6, 59), "Sun, Mar 8, 1:59 AM"),
        (utc(2026, 3, 8, 7, 0), "Sun, Mar 8, 3:00 AM"),
        # Fall back, Sun Nov 1 2026: 1:30 AM happens twice.
        (utc(2026, 11, 1, 5, 30), "Sun, Nov 1, 1:30 AM"),
        (utc(2026, 11, 1, 6, 30), "Sun, Nov 1, 1:30 AM"),
        (utc(2026, 11, 1, 17, 0), "Sun, Nov 1, 12:00 PM"),
        (utc(2026, 11, 2, 5, 0), "Mon, Nov 2, 12:00 AM"),
    ],
)
def test_local_datetime(moment, expected):
    assert local_datetime(moment) == expected


def test_naive_times_are_read_as_utc():
    assert local_time(datetime(2026, 9, 2, 19, 5)) == "3:05 PM"
    assert local_date(datetime(2026, 9, 2, 3, 0)) == "Tue, Sep 1"


def test_calendar_dates_are_not_converted():
    assert format_calendar_date(date(2026, 9, 2)) == "Wed, Sep 2"
