"""Site import pure rules: URL safety, scope, links, caps, robots, HTML text, outlines
(P-4.1 to P-4.8). Synthetic pages only; no Cornell pages are committed."""

import ipaddress
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.courses.structure import _outline_problems, name_key
from app.ingestion.site.html_text import extract_html_text, extract_links, page_title
from app.ingestion.site.limits import MAX_LINKED_PAGES, MAX_PDFS
from app.ingestion.site.outline import (
    OutlinePage,
    RawOutline,
    RawOutlineEntry,
    _name_key,
    build_outline,
    choose_outline_pages,
    outline_messages,
)
from app.ingestion.site.robots import RobotsRules
from app.ingestion.site.urls import (
    UnsafeUrl,
    normalize_url,
    plan_crawl,
    same_site_links,
    scope_folder,
    validate_public_url,
)
from tests.strategies import (
    SCOPE,
    any_urls,
    blocked_ips,
    crawl_links,
    html_pages,
    html_with_links,
    link_lists,
    public_ips,
    raw_outlines,
    robots_texts,
)

PUBLIC = ipaddress.ip_address("132.236.207.20")


def resolver(*ips):
    return lambda host: list(ips)


# --- validate_public_url (P-4.1) -------------------------------------------------------------


@given(any_urls, st.lists(st.one_of(public_ips, blocked_ips), min_size=1, max_size=3))
def test_p_4_1_accepted_urls_are_public(url, addresses):
    """P-4.1 (invariant): accepted -> http(s), host, no credentials, port 80/443, every
    address public; any blocked resolved address -> refused."""
    try:
        valid = validate_public_url(url, resolver(*addresses))
    except UnsafeUrl:
        return
    parts = urlsplit(url)
    assert parts.scheme.lower() in ("http", "https") and parts.hostname
    assert parts.username is None and parts.password is None
    assert valid.port == {"http": 80, "https": 443}[valid.scheme]
    assert all(ip.is_global for ip in valid.addresses)


@given(st.lists(public_ips, max_size=2), blocked_ips, st.lists(public_ips, max_size=2))
def test_p_4_1_one_blocked_address_is_enough_to_refuse(before, bad, after):
    with pytest.raises(UnsafeUrl):
        validate_public_url("https://course.example.edu/", resolver(*before, bad, *after))


@pytest.mark.parametrize("url", [
    "https://course.example.edu:8443/", "http://course.example.edu:443/",
    "https://course.example.edu:80/", "http://user:pw@course.example.edu/",
    "ftp://course.example.edu/", "http://localhost/", "http://127.0.0.1/",
    "http://[::1]/", "http://169.254.169.254/latest", "http://10.0.0.5/", "file:///etc/passwd",
])
def test_unsafe_url_examples(url):
    with pytest.raises(UnsafeUrl):
        validate_public_url(url, resolver(PUBLIC))


@pytest.mark.parametrize("url", ["https://course.example.edu:443/a", "http://course.example.edu:80/",
                                 "https://course.example.edu/a#frag"])
def test_safe_url_examples(url):
    assert "#" not in validate_public_url(url, resolver(PUBLIC)).url


def test_unresolvable_or_empty_answers_are_refused():
    def fails(host):
        raise OSError("no such host")

    with pytest.raises(UnsafeUrl):
        validate_public_url("https://nowhere.example.edu/", fails)
    with pytest.raises(UnsafeUrl):
        validate_public_url("https://nowhere.example.edu/", resolver())


# --- scope and links (P-4.2, P-4.3) ------------------------------------------------------------


@given(link_lists)
def test_p_4_2_links_are_in_scope_unique_and_ordered(links):
    """P-4.2 (invariant)."""
    found = same_site_links(SCOPE, extract_links(html_with_links(links)))
    host, folder = scope_folder(SCOPE)
    urls = [link.url for link in found]
    assert len(urls) == len(set(urls))
    for link in found:
        parts = urlsplit(link.url)
        assert parts.hostname == host and parts.path.startswith(folder)
        assert "#" not in link.url and link.url != normalize_url(SCOPE)
        assert link.is_pdf == parts.path.lower().endswith(".pdf")
    flags = [link.priority for link in found]
    assert flags == sorted(flags, reverse=True)
    for group in (True, False):
        orders = [link.page_order for link in found if link.priority is group]
        assert orders == sorted(orders)


@given(link_lists)
def test_p_4_3_link_selection_is_idempotent(links):
    """P-4.3 (idempotence): links rebuilt from the output give the same output."""
    first = same_site_links(SCOPE, extract_links(html_with_links(links)))
    again = same_site_links(SCOPE, [(link.url, link.link_text) for link in first])
    assert [(l.url, l.is_pdf, l.priority) for l in again] == \
        [(l.url, l.is_pdf, l.priority) for l in first]  # noqa: E741


def test_scope_examples():
    links = [("lectures/05.html", "Lecture 5"), ("/courses/cs2110/2025sp/", "Old"),
             ("https://courses.cis.example.edu/x", "CIS"), ("staff.html", "Staff"),
             ("slides/lec05.pdf#page=2", "slides"), ("lectures/05.html#top", "again"),
             ("https://www.cs.example.edu/courses/cs2110/2026fa/", "Home")]
    found = same_site_links(SCOPE, links)
    assert [l.url.removeprefix(SCOPE) for l in found] == ["lectures/05.html",  # noqa: E741
                                                           "slides/lec05.pdf", "staff.html"]
    assert scope_folder("https://WWW.cs.example.edu/courses/cs2110/2026fa/index.html") == \
        ("www.cs.example.edu", "/courses/cs2110/2026fa/")
    assert scope_folder("https://example.edu") == ("example.edu", "/")


# --- crawl caps (P-4.4) -------------------------------------------------------------------------


@given(crawl_links())
def test_p_4_4_caps_and_reported_drops(links):
    """P-4.4 (invariant): at most 19 pages and 15 PDFs; everything else is over the cap."""
    plan = plan_crawl(links)
    assert len(plan.pages) <= MAX_LINKED_PAGES and len(plan.pdfs) <= MAX_PDFS
    assert all(not l.is_pdf for l in plan.pages) and all(l.is_pdf for l in plan.pdfs)  # noqa: E741
    assert sorted(map(id, plan.pages + plan.pdfs + plan.over_cap)) == sorted(map(id, links))


# --- robots (P-4.5) -----------------------------------------------------------------------------


@given(robots_texts, st.sampled_from(["", "slides/a.pdf", "lectures/1.html", "notes/x"]))
def test_p_4_5_robots_matches_the_standard_parser(text, path):
    """P-4.5 (oracle): same decision as urllib.robotparser for MarginsBot."""
    oracle = RobotFileParser()
    oracle.parse(text.splitlines())
    url = SCOPE + path
    assert RobotsRules(text).allows(url) == oracle.can_fetch("MarginsBot", url)


def test_robots_examples():
    rules = RobotsRules("User-agent: *\nDisallow: /courses/cs2110/2026fa/slides/")
    assert not rules.allows(SCOPE + "slides/a.pdf") and rules.allows(SCOPE + "lectures/1")
    assert RobotsRules(None).allows(SCOPE + "anything")
    assert not RobotsRules("User-agent: Margins\nDisallow: /").allows(SCOPE)  # prefix rule


# --- HTML text (P-4.6) --------------------------------------------------------------------------


@given(html_pages())
def test_p_4_6_html_text_has_no_tags_or_hidden_content(page):
    """P-4.6 (invariant): no input tag and nothing from script/style/comments/noscript."""
    html, hidden = page
    text = extract_html_text(html)
    for secret in hidden:
        assert secret not in text
    assert "<p>" not in text and "<script" not in text and "<td>" not in text


def test_html_text_and_title_examples():
    html = ("<html><head><title> CS 2110 \n Fall 2026 </title></head><body><h1>Schedule</h1>"
            "<table><tr><td>1</td><td>Aug 27</td><td>Intro</td></tr></table>"
            "<p>Tom &amp; Jerry</p></body></html>")
    assert extract_html_text(html) == "Schedule\n\n1 | Aug 27 | Intro\n\nTom & Jerry"
    assert page_title(html) == "CS 2110 Fall 2026"
    assert page_title("<p>no title</p>") is None


# --- build_outline (P-4.7, P-4.8) ---------------------------------------------------------------


def _expected_no_schedule(raw: RawOutline) -> bool:
    from app.ingestion.site.outline import _date, _number

    candidates = [e for e in raw.entries if e.kind == "lecture"
                  and (_number(e.number) is not None or _date(e.date) is not None)]
    if len(candidates) < 2:
        return True
    numbered = {_number(e.number) for e in candidates if _number(e.number) is not None}
    if all(_number(e.number) is not None for e in candidates):
        return len(numbered) < 2
    if all(_date(e.date) is not None for e in candidates):
        return False
    return len(numbered) < 2


@given(raw_outlines())
def test_p_4_7_no_schedule_oracle_and_valid_output(raw):
    """P-4.7 (oracle, invariant): None exactly per BR-U2-11.12; otherwise at least 2 lectures
    with unique numbers in 1-999 that pass U1's outline validation."""
    outline = build_outline(raw)
    assert (outline is None) == _expected_no_schedule(raw)
    if outline is not None:
        numbers = [lec.number for lec in outline.lectures]
        assert len(numbers) >= 2 and len(set(numbers)) == len(numbers)
        assert all(1 <= n <= 999 for n in numbers)
        assert _outline_problems(outline) == []


@given(raw_outlines())
def test_p_4_8_assigned_numbers_follow_dates_and_drop_ranges(raw):
    """P-4.8 (invariant): numbers Margins assigns are 1..n in date order, and then no exam
    has a range (FD Q23: A, Q24: A)."""
    from app.ingestion.site.outline import _date, _number

    outline = build_outline(raw)
    candidates = [e for e in raw.entries if e.kind == "lecture"
                  and (_number(e.number) is not None or _date(e.date) is not None)]
    assigned = outline is not None and not all(_number(e.number) is not None
                                               for e in candidates) and \
        all(_date(e.date) is not None for e in candidates)
    if assigned:
        assert [lec.number for lec in outline.lectures] == list(range(1, len(outline.lectures)
                                                                     + 1))
        dates = [lec.date for lec in outline.lectures]
        assert dates == sorted(dates)
        assert all(e.first_lecture is None and e.last_lecture is None for e in outline.exams)


def _entry(**kwargs):
    return RawOutlineEntry(**{"kind": "lecture", **kwargs})


def test_numbered_dated_table_like_cs2110():
    raw = RawOutline(entries=[
        _entry(number=1, date="2026-08-27", title="Introduction", topics=["Java", " "]),
        _entry(number=2, date="2026-09-01", title="Linked  Data"),
        _entry(kind="exam", title="Prelim 1", date="2026-10-01",
               exam_first_lecture=1, exam_last_lecture=2),
        _entry(kind="holiday", title="Fall break"),
    ])
    outline = build_outline(raw)
    assert [(l.number, l.title) for l in outline.lectures] == [  # noqa: E741
        (1, "Introduction"), (2, "Linked Data")]
    assert outline.lectures[0].topics == ["Java"]
    assert outline.exams[0].first_lecture == 1 and outline.exams[0].last_lecture == 2


def test_dated_list_without_numbers_like_cs4820():
    raw = RawOutline(entries=[
        _entry(date="2026-09-03", title="Greedy"), _entry(kind="review", date="2026-09-02"),
        _entry(date="2026-08-28", title="Stable matching"),
        _entry(kind="exam", title="Prelim", exam_first_lecture=1, exam_last_lecture=2),
    ])
    outline = build_outline(raw)
    assert [(l.number, l.title) for l in outline.lectures] == [  # noqa: E741
        (1, "Stable matching"), (2, "Greedy")]
    assert outline.exams[0].first_lecture is None  # never from Margins' own numbering


def test_topic_list_like_cs3780_is_no_schedule():
    raw = RawOutline(entries=[_entry(title=t) for t in ["Linear regression", "Kernels",
                                                         "Boosting"]])
    assert build_outline(raw) is None
    assert build_outline(RawOutline(entries=[_entry(number=1, title="Only one")])) is None


def test_missing_titles_and_long_fields_are_fixed():
    raw = RawOutline(entries=[_entry(number=3), _entry(number=4, title="x" * 300,
                                                       topics=["t" * 150] * 25)])
    outline = build_outline(raw)
    assert outline.lectures[0].title == "Lecture 3"
    assert len(outline.lectures[1].title) == 200
    assert len(outline.lectures[1].topics) == 20 and len(outline.lectures[1].topics[0]) == 100


def test_duplicate_numbers_and_exam_names_keep_the_first():
    raw = RawOutline(entries=[_entry(number=1, title="A"), _entry(number=1, title="B"),
                              _entry(number=2, title="C"), _entry(kind="exam", title="Prelim 1"),
                              _entry(kind="exam", title="prelim  1")])
    outline = build_outline(raw)
    assert [l.title for l in outline.lectures] == ["A", "C"]  # noqa: E741
    assert [e.name for e in outline.exams] == ["Prelim 1"]


@given(st.text(max_size=40))
def test_local_name_key_matches_u1(name):
    assert _name_key(name) == name_key(name)


# --- outline input pages (FD Q21: A) ------------------------------------------------------------


def _page(url, link_text=None, entry=False):
    return OutlinePage(url=url, title=url, text="x" * 30_000, link_text=link_text,
                       is_entry=entry)


def test_entry_plus_three_schedule_like_pages_trimmed():
    pages = [_page(SCOPE, entry=True), _page(SCOPE + "staff.html", "Staff"),
             _page(SCOPE + "lectures/lec01/", "Lecture 1: Intro"),  # one lecture: not chosen
             _page(SCOPE + "lectures/", "Lectures"), _page(SCOPE + "a.html", "Schedule"),
             _page(SCOPE + "a.html", "Schedule again"),  # same page twice: chosen once
             _page(SCOPE + "b.html", "Syllabus"), _page(SCOPE + "c.html", "Calendar")]
    chosen = choose_outline_pages(pages)
    assert [p.url for p in chosen] == [SCOPE, SCOPE + "lectures/", SCOPE + "a.html",
                                       SCOPE + "b.html"]
    [message] = outline_messages(pages, "Fall 2026")
    assert message.text.count("<source_text") == 4
    assert len(message.text) < 4 * 20_500
    assert message.text.startswith("This course runs in Fall 2026.")
    assert not outline_messages(pages)[0].text.startswith("This course runs")
