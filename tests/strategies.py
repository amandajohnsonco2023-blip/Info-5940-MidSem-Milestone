"""Shared Hypothesis generators (business rules 10.6, PBT-07). Later units reuse these."""

import ipaddress
import string
from datetime import date, timedelta

from hypothesis import strategies as st

from app.courses.enums import CourseRole, Season
from app.courses.rules import JOIN_ALPHABET, JOIN_CODE_LENGTH, Term
from app.jobs.enums import JobKind
from app.web.permissions import Action

# --- Accounts -----------------------------------------------------------------------------

_local_chars = string.ascii_letters + string.digits + "._+-"
_label = st.text(string.ascii_lowercase + string.digits, min_size=1, max_size=12)


@st.composite
def emails(draw) -> str:
    """Valid addresses in mixed case, sometimes with surrounding spaces."""
    local = draw(st.text(_local_chars, min_size=1, max_size=20))
    labels = draw(st.lists(_label, min_size=1, max_size=3))
    tld = draw(st.text(string.ascii_letters, min_size=2, max_size=6))
    address = f"{local}@{'.'.join(labels)}.{tld}"
    address = "".join(
        ch.upper() if draw(st.booleans()) else ch for ch in address
    )
    pad = st.text(" \t\n", max_size=3)
    return draw(pad) + address + draw(pad)


invalid_emails = st.one_of(
    st.just(""),
    st.text(_local_chars, min_size=1, max_size=20),  # no @
    st.builds(lambda a, b: f"{a}@@{b}.com", _label, _label),
    st.builds(lambda b: f"@{b}.com", _label),  # empty local part
    st.builds(lambda a, b: f"{a}@{b}", _label, _label),  # domain without a dot
)

display_names = st.text(min_size=1, max_size=50).map(str.strip).filter(lambda s: 1 <= len(s) <= 50)

_multibyte = "éßøλжאあ😀"


@st.composite
def passwords_by_bytes(draw, min_bytes: int = 0, max_bytes: int = 90) -> str:
    """Passwords mixing ASCII and multi-byte characters, with a byte length in the range."""
    chars = draw(
        st.lists(st.sampled_from(string.ascii_letters + string.digits + " !@" + _multibyte),
                 max_size=max_bytes)
    )
    out = ""
    for ch in chars:
        if len((out + ch).encode()) > max_bytes:
            break
        out += ch
    while len(out.encode()) < min_bytes:
        out += draw(st.sampled_from(string.ascii_letters))
    return out


valid_passwords = passwords_by_bytes(8, 72)

safe_paths = st.builds(
    lambda first, rest: "/" + first + rest,
    st.sampled_from(string.ascii_letters + string.digits + "-_."),
    st.text(string.ascii_letters + string.digits + "-_./?=&", max_size=40),
)

# --- Courses ------------------------------------------------------------------------------

course_codes = st.text(string.ascii_letters + string.digits + " -\t", min_size=1, max_size=30)
seasons = st.sampled_from(list(Season))
terms = st.builds(Term, seasons, st.integers(2020, 2100))
roles = st.sampled_from(list(CourseRole))
optional_roles = st.one_of(st.none(), roles)
actions = st.sampled_from(list(Action))
join_codes = st.text(JOIN_ALPHABET, min_size=JOIN_CODE_LENGTH, max_size=JOIN_CODE_LENGTH)


@st.composite
def messy_join_input(draw, code: str) -> str:
    """The code with random case changes and spaces or dashes inserted (BR-1.3)."""
    out = []
    for ch in code:
        out.append(draw(st.sampled_from(["", " ", "-", "  ", " - "])))
        out.append(ch.lower() if draw(st.booleans()) else ch)
    out.append(draw(st.sampled_from(["", " ", "-"])))
    return "".join(out)


# --- IP literals and URLs -----------------------------------------------------------------

_blocked_v4_networks = [
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
    "172.16.0.0/12", "192.168.0.0/16", "224.0.0.0/4", "240.0.0.0/4",
]
_blocked_v6_networks = ["::1/128", "::/128", "fe80::/10", "fc00::/7", "ff00::/8"]


def _address_in(network: str):
    net = ipaddress.ip_network(network)
    return st.integers(0, net.num_addresses - 1).map(lambda i: net[i])


blocked_ips = st.one_of(
    st.sampled_from(_blocked_v4_networks).flatmap(_address_in),
    st.sampled_from(_blocked_v6_networks).flatmap(_address_in),
    # IPv4-mapped IPv6 forms of blocked IPv4 addresses.
    st.sampled_from(_blocked_v4_networks)
    .flatmap(_address_in)
    .map(lambda ip: ipaddress.IPv6Address(f"::ffff:{ip}")),
)

public_ips = st.one_of(
    st.tuples(st.sampled_from([*range(1, 10), *range(11, 100)]),
              st.integers(0, 255), st.integers(0, 255), st.integers(1, 254))
    .map(lambda t: ipaddress.IPv4Address(".".join(map(str, t)))),
    st.integers(0, 2**112 - 1).map(lambda i: ipaddress.IPv6Address((0x2600 << 112) | i)),
)


def ip_host(ip) -> str:
    return f"[{ip}]" if ip.version == 6 else str(ip)


host_names = st.builds(
    lambda labels, tld: ".".join([*labels, tld]),
    st.lists(_label.filter(lambda s: s != "localhost"), min_size=1, max_size=3),
    st.text(string.ascii_lowercase, min_size=2, max_size=6).filter(lambda s: s != "localhost"),
)
url_paths = st.text(string.ascii_letters + string.digits + "-_/.", max_size=30).map(
    lambda p: "/" + p.lstrip("/")
)
url_schemes = st.sampled_from(["http", "https", "HTTP", "Https"])


@st.composite
def public_urls(draw) -> str:
    host = draw(st.one_of(host_names, public_ips.map(ip_host)))
    return f"{draw(url_schemes)}://{host}{draw(url_paths)}"


@st.composite
def blocked_ip_urls(draw) -> str:
    return f"{draw(url_schemes)}://{ip_host(draw(blocked_ips))}{draw(url_paths)}"


any_urls = st.one_of(
    public_urls(),
    blocked_ip_urls(),
    st.text(max_size=60),
    st.builds(lambda s, h: f"{s}://user:pw@{h}/", url_schemes, host_names),
    st.builds(lambda h: f"ftp://{h}/", host_names),
)

# --- Outlines -----------------------------------------------------------------------------


class FakeLecture:
    def __init__(self, number: int) -> None:
        self.number = number

    def __repr__(self) -> str:
        return f"L{self.number}"


class FakeExam:
    def __init__(self, first: int | None, last: int | None) -> None:
        self.first_lecture = first
        self.last_lecture = last

    def __repr__(self) -> str:
        return f"Exam({self.first_lecture}, {self.last_lecture})"


lecture_number_sets = st.sets(st.integers(1, 60), max_size=30)  # gaps in numbering
lecture_lists = lecture_number_sets.flatmap(
    lambda nums: st.permutations(sorted(nums)).map(lambda ns: [FakeLecture(n) for n in ns])
)
optional_bounds = st.one_of(st.none(), st.integers(1, 60))
fake_exams = st.builds(FakeExam, optional_bounds, optional_bounds)


@st.composite
def extracted_outlines(draw, max_lectures: int = 12):
    """Valid ExtractedOutline values (unique lecture numbers and exam names)."""
    from app.courses.models import ExtractedExam, ExtractedLecture, ExtractedOutline

    numbers = draw(st.sets(st.integers(1, 40), max_size=max_lectures))
    start = date(2026, 8, 31)
    lectures = [
        ExtractedLecture(
            number=n,
            date=draw(st.one_of(st.none(), st.just(start + timedelta(days=2 * n)))),
            title=f"Lecture {n} " + draw(st.text(string.ascii_letters, max_size=10)),
            topics=draw(st.lists(st.text(string.ascii_letters, min_size=1, max_size=12),
                                 max_size=3)),
        )
        for n in sorted(numbers)
    ]
    exam_names = draw(st.sets(st.sampled_from(["Prelim 1", "Prelim 2", "Final", "Midterm"]),
                              max_size=3))
    exams = [
        ExtractedExam(name=name, date=None, first_lecture=draw(optional_bounds),
                      last_lecture=draw(optional_bounds))
        for name in sorted(exam_names)
    ]
    return ExtractedOutline(lectures=lectures, exams=exams)


# --- Jobs ---------------------------------------------------------------------------------

job_kinds = st.sampled_from(list(JobKind))
event_messages = st.text(min_size=1, max_size=200).filter(lambda s: s.strip() != "")


# === U2 Content Ingestion (functional design 18.6; NFR requirements U2-TEST-3) =============

# --- Model client (C9) --------------------------------------------------------------------

json_scalars = st.one_of(
    st.none(), st.booleans(), st.integers(-10**6, 10**6),
    st.floats(allow_nan=False, allow_infinity=False, width=32), st.text(max_size=20),
)
json_values = st.recursive(
    json_scalars,
    lambda children: st.one_of(st.lists(children, max_size=4),
                               st.dictionaries(st.text(string.ascii_letters, min_size=1,
                                                       max_size=8), children, max_size=4)),
    max_leaves=10,
)
json_objects = st.dictionaries(st.text(string.ascii_letters, min_size=1, max_size=8),
                               json_values, max_size=4)
tool_names = st.from_regex(r"[a-z_][a-z0-9_]{0,15}", fullmatch=True)
tool_ids = st.one_of(
    st.text(string.ascii_letters + string.digits, min_size=1, max_size=10).map(lambda s: "t" + s),
    st.integers(0, 10**19).map(lambda n: f"call_{n}"),  # Gemini's own IDs look like this
)
signatures = st.none() | st.binary(min_size=1, max_size=32)
nonempty_text = st.text(min_size=1, max_size=60).filter(lambda s: s != "")


@st.composite
def model_messages(draw):
    """Valid Margins messages of every role, with tool calls and results."""
    from app.llm.types import Message, ToolCall, ToolResult

    role = draw(st.sampled_from(["user", "model", "tool"]))
    if role == "user":
        return Message(role="user", text=draw(nonempty_text))
    if role == "tool":
        results = draw(st.lists(st.builds(ToolResult, tool_ids, tool_names, json_objects),
                                min_size=1, max_size=3))
        return Message(role="tool", tool_results=tuple(results))
    calls = tuple(draw(st.lists(st.builds(ToolCall, tool_ids, tool_names, json_objects,
                                          signatures), max_size=3)))
    text = draw(st.none() | nonempty_text) if calls else draw(nonempty_text)
    return Message(role="model", text=text, tool_calls=calls)


# --- Ingestion (C6) -----------------------------------------------------------------------

_words = st.text(string.ascii_letters + "éß", min_size=1, max_size=12)
long_words = st.text(string.ascii_lowercase, min_size=40, max_size=400)


@st.composite
def sentences(draw) -> str:
    words = draw(st.lists(st.one_of(_words, _words, _words, long_words), min_size=1,
                          max_size=25))
    return " ".join(words) + draw(st.sampled_from([".", "?", "!", ""]))


@st.composite
def markdown_notes(draw, max_blocks: int = 20) -> str:
    """Markdown-like notes: headings, paragraphs of sentences, blank lines, CRLF sometimes."""
    blocks = []
    for _ in range(draw(st.integers(1, max_blocks))):
        if draw(st.integers(0, 4)) == 0:
            blocks.append("#" * draw(st.integers(1, 6)) + " " + draw(_words))
        else:
            blocks.append(" ".join(draw(st.lists(sentences(), min_size=1, max_size=4))))
    sep = draw(st.sampled_from(["\n\n", "\n\n\n", "\r\n\r\n", "\n\f\n"]))
    return sep.join(blocks)


note_texts = st.one_of(markdown_notes(), st.text(max_size=3000))


@st.composite
def paged_texts(draw):
    """(text, pages) like extract_pdf_text output: non-empty pages joined by a page break."""
    from app.ingestion.parsing import PAGE_BREAK

    page_texts = draw(st.lists(st.text(string.ascii_letters + " .\n", min_size=1,
                                       max_size=400).filter(lambda s: s.strip()),
                               min_size=1, max_size=8))
    numbers = sorted(draw(st.sets(st.integers(1, 40), min_size=len(page_texts),
                                  max_size=len(page_texts))))
    pages, parts, offset = [], [], 0
    for number, page_text in zip(numbers, page_texts, strict=True):
        if parts:
            offset += len(PAGE_BREAK)
        pages.append((number, offset))
        parts.append(page_text)
        offset += len(page_text)
    return PAGE_BREAK.join(parts), pages


file_names = st.builds(
    lambda stem, ext: f"{stem}.{ext}",
    st.text(string.ascii_letters + " ._-", min_size=1, max_size=20),
    st.sampled_from(["md", "MD", "Md", "txt", "TXT", "pdf", "Pdf", "docx", "png", "md.exe",
                     "tar.gz", "", "html"]),
)
upload_sizes = st.one_of(st.integers(-1, 10), st.integers(5 * 1024 * 1024 - 3,
                                                          5 * 1024 * 1024 + 3),
                         st.integers(0, 10 * 1024 * 1024))


@st.composite
def raw_suggestions(draw):
    from app.ingestion.suggest import LectureSuggestion, SuggestionConfidence

    return draw(st.lists(st.builds(LectureSuggestion,
                                   lecture_number=st.integers(-2, 40),
                                   confidence=st.sampled_from(list(SuggestionConfidence))),
                         max_size=10))


finite_vectors = st.lists(st.floats(allow_nan=False, allow_infinity=False, width=32),
                          max_size=64)


# --- Sources (C5) ---------------------------------------------------------------------------

@st.composite
def source_and_viewer(draw):
    """A source-like object of any kind and a viewer of any role, uploader or not."""
    from types import SimpleNamespace

    from app.sources.enums import IndexingStatus, SourceKind

    kind = draw(st.sampled_from(list(SourceKind)))
    uploader_id = None if kind is SourceKind.website else draw(st.integers(1, 5))
    viewer_id = draw(st.integers(1, 5))
    role = draw(st.sampled_from(list(CourseRole)))
    if kind is SourceKind.professor_material:
        # Only course instructors upload professor material (BR-U2-1.7).
        if viewer_id == uploader_id:
            role = CourseRole.course_instructor
    source = SimpleNamespace(
        id=1, course_id=1, kind=kind, uploader_id=uploader_id,
        anonymous=kind is SourceKind.student_note and draw(st.booleans()),
        title=draw(st.text(string.ascii_letters + " ", min_size=1, max_size=30)),
        indexing_status=draw(st.sampled_from(list(IndexingStatus))),
        retag_needed=draw(st.booleans()), created_at=None, updated_at=None,
        text="", original_filename=None, origin_url=None, processing_job_id=None,
    )
    viewer = SimpleNamespace(user=SimpleNamespace(id=viewer_id), role=role)
    name = draw(st.sampled_from(["Priya Raman", "Jordan Lee", "Sam Okafor"]))
    return source, viewer, name


tag_maps = st.dictionaries(st.integers(1, 20), st.sets(st.integers(1, 15), max_size=5),
                           max_size=10)
removed_lecture_sets = st.sets(st.integers(1, 15), max_size=8)


# --- Course site import (C4) -----------------------------------------------------------------

SCOPE = "https://www.cs.example.edu/courses/cs2110/2026fa/"
_path_words = st.sampled_from(["lectures", "slides", "schedule", "staff", "notes", "exam",
                               "about", "hw", "syllabus", "a", "b", "01", "02"])
_link_texts = st.sampled_from(["Lecture 1", "Slides", "Staff", "Office hours", "Prelim 1",
                               "Calendar", "Home", "Notes", "Resources", "", "Syllabus"])


@st.composite
def hrefs(draw) -> str:
    """Relative, absolute in and out of scope, other hosts, fragments, odd schemes."""
    words = draw(st.lists(_path_words, min_size=1, max_size=3))
    leaf = "/".join(words) + draw(st.sampled_from(["", ".html", ".pdf", ".PDF", "/"]))
    return draw(st.sampled_from([
        leaf,
        "./" + leaf,
        "../" + leaf,
        "/courses/cs2110/2026fa/" + leaf,
        "/courses/cs2110/2025sp/" + leaf,
        "/" + leaf,
        "https://www.cs.example.edu/courses/cs2110/2026fa/" + leaf,
        "HTTPS://WWW.CS.EXAMPLE.EDU/courses/cs2110/2026fa/" + leaf,
        "https://courses.cis.example.edu/" + leaf,
        "http://www.cs.example.edu:8080/courses/cs2110/2026fa/" + leaf,
        "mailto:staff@example.edu",
        "javascript:void(0)",
        "#top",
        "",
    ])) + draw(st.sampled_from(["", "#section", "?x=1"]))


link_lists = st.lists(st.tuples(hrefs(), _link_texts), max_size=40)


def html_with_links(links: list[tuple[str, str]]) -> str:
    from html import escape

    items = "".join(f'<li><a href="{escape(h, quote=True)}">{escape(t)}</a></li>'
                    for h, t in links)
    return f"<html><head><title>Course</title></head><body><ul>{items}</ul></body></html>"


@st.composite
def crawl_links(draw):
    from app.ingestion.site.urls import CrawlLink

    n = draw(st.integers(0, 60))
    return [CrawlLink(url=f"{SCOPE}item{i}" + (".pdf" if draw(st.booleans()) else ".html"),
                      link_text="", is_pdf=False, priority=draw(st.booleans()), page_order=i)
            for i in range(n)]


@st.composite
def html_pages(draw) -> tuple[str, list[str]]:
    """(html, secrets) where secrets appear only inside script/style/comments."""
    secret = "SECRET" + draw(st.text(string.ascii_uppercase, min_size=3, max_size=6))
    visible = draw(st.lists(st.text(string.ascii_letters + " <>&", max_size=20), max_size=5))
    from html import escape

    body = "".join(f"<p>{escape(v)}</p>" for v in visible)
    html = (f"<html><head><style>.{secret} {{}}</style></head><body>{body}"
            f"<script>var x = '{secret}';</script><!-- {secret} -->"
            f"<noscript>{secret}</noscript><table><tr><td>a</td><td>b</td></tr></table>"
            f"</body></html>")
    return html, [secret]


@st.composite
def raw_outlines(draw):
    """Model outputs: numbered, dated, both, neither, with non-lecture entries and duplicates."""
    from app.ingestion.site.outline import RawOutline, RawOutlineEntry

    start = date(2026, 8, 27)
    entries = []
    for _ in range(draw(st.integers(0, 25))):
        kind = draw(st.sampled_from(["lecture", "lecture", "lecture", "exam", "review",
                                     "holiday", "other"]))
        number = draw(st.one_of(st.none(), st.integers(-3, 1005), st.integers(1, 30)))
        day = draw(st.one_of(st.none(), st.integers(0, 120)))
        when = draw(st.sampled_from(["iso", "bad", "datetime"])) if day is not None else None
        date_text = (None if day is None else
                     (start + timedelta(days=day)).isoformat() if when == "iso" else
                     f"{(start + timedelta(days=day)).isoformat()}T10:00" if when == "datetime"
                     else "Sept 1st")
        entries.append(RawOutlineEntry(
            kind=kind, number=number, date=date_text,
            title=draw(st.one_of(st.none(), st.text(max_size=250),
                                 st.sampled_from(["Prelim 1", "prelim  1", "Final", "Intro"]))),
            topics=draw(st.lists(st.text(max_size=120), max_size=25)),
            exam_first_lecture=draw(st.one_of(st.none(), st.integers(-1, 40))),
            exam_last_lecture=draw(st.one_of(st.none(), st.integers(-1, 40))),
        ))
    return RawOutline(entries=entries)


robots_texts = st.lists(
    st.tuples(st.sampled_from(["*", "MarginsBot", "OtherBot"]),
              st.lists(st.tuples(st.sampled_from(["Disallow", "Allow"]),
                                 st.sampled_from(["/", "/courses/", "/courses/cs2110/",
                                                  "/courses/cs2110/2026fa/slides/", "/private",
                                                  ""])), max_size=4)),
    max_size=3,
).map(lambda groups: "\n\n".join(
    f"User-agent: {agent}\n" + "\n".join(f"{k}: {v}" for k, v in rules)
    for agent, rules in groups))


# --- U3: trust, retrieval and conflicts (business-rules 11.5; PBT-07) ---------------------------

from app.conflicts.decisions import VersionSupport  # noqa: E402
from app.sources.enums import SourceKind  # noqa: E402
from app.trust.weighting import WeightInputs  # noqa: E402

SIGNAL_SOURCE_KINDS = (SourceKind.student_note, SourceKind.website)


@st.composite
def weight_inputs(draw, kinds=tuple(SourceKind)) -> WeightInputs:
    """Counts 0-500 with agreed <= comparisons, for every kind."""
    comparisons = draw(st.integers(0, 500))
    return WeightInputs(
        kind=draw(st.sampled_from(kinds)), upvotes=draw(st.integers(0, 500)),
        flags=draw(st.integers(0, 500)), endorsed=draw(st.booleans()),
        agreed=draw(st.integers(0, comparisons)), comparisons=comparisons)


note_weight_inputs = weight_inputs(kinds=SIGNAL_SOURCE_KINDS)

_unit_floats = st.floats(-1e3, 1e3, allow_nan=False, allow_infinity=False, width=32)


@st.composite
def query_and_matrix(draw, max_rows: int = 12):
    """A query vector and a matrix with the same width; rows may be all zeros."""
    dim = draw(st.integers(1, 8))
    query = draw(st.lists(_unit_floats, min_size=dim, max_size=dim))
    zero_row = [0.0] * dim
    rows = draw(st.lists(st.one_of(st.just(zero_row),
                                   st.lists(_unit_floats, min_size=dim, max_size=dim)),
                         max_size=max_rows))
    return query, rows


@st.composite
def version_supports(draw) -> list[VersionSupport]:
    """1-6 versions over sources 1-12; a source supports at most one version (BR-U3-6.4);
    some sources are instructor material."""
    n = draw(st.integers(1, 6))
    sources = draw(st.lists(st.integers(1, 12), unique=True, min_size=n, max_size=12))
    owner = {s: draw(st.integers(0, n - 1)) for s in sources}
    for index in range(n):  # every version gets at least one source
        owner[sources[index]] = index
    instructor = frozenset(draw(st.sets(st.sampled_from(sources), max_size=3)))
    return [VersionSupport(index, frozenset(s for s, o in owner.items() if o == index),
                           instructor) for index in range(n)]


topics = st.text(st.characters(codec="utf-8", exclude_categories=("Cs",)), min_size=1,
                 max_size=60)


# --- U4: agent core and study guides (business-rules 13; PBT-07) -------------------------------

from dataclasses import dataclass as _dataclass  # noqa: E402

from app.agent.messages import ToolRecord, ToolRound  # noqa: E402
from app.guides.scopes import GuideScopeChoice  # noqa: E402
from app.llm.types import Message, ToolCall  # noqa: E402


@st.composite
def lecture_counts(draw):
    """Lectures (unique IDs, titles) in order, note counts (some lectures missing from the
    map) and a threshold of at least 1 (BR-U4-7.1)."""
    ids = draw(st.lists(st.integers(1, 500), unique=True, max_size=30))
    lectures = [(i, f"Lecture title {i}") for i in ids]
    counts = {i: draw(st.integers(0, 10)) for i in ids if draw(st.booleans())}
    return lectures, counts, draw(st.integers(1, 6))


guide_scopes = st.one_of(
    st.builds(GuideScopeChoice.exam, st.integers(1, 10_000)),
    st.builds(GuideScopeChoice.range, st.integers(1, 200), st.integers(1, 200)),
    st.just(GuideScopeChoice.whole()),
)

# Citation cases: passages 1-20 are retrieved (sources 1-6); 100-120 are not. Conflicts 1-3 are
# allowed; 50-52 are not.
RETRIEVED_IDS = range(1, 21)
INVALID_PASSAGES = range(100, 121)
ALLOWED_CONFLICTS = (1, 2, 3)
INVALID_CONFLICTS = (50, 51, 52)
_WORDS = ("alpha", "beta", "gamma", "delta", "trees", "graphs", "loops", "proofs", "sets")


@_dataclass(frozen=True)
class TextBlock:
    item: bool  # list item, else paragraph
    words: str
    groups: tuple[tuple[int, ...], ...]  # marker groups of passage IDs


@_dataclass(frozen=True)
class ConflictLine:
    ids: tuple[int, ...]


@_dataclass(frozen=True)
class CitationCase:
    """A generated guide (all headings level 2, unique titles) and the facts to check it."""

    sections: tuple[tuple[str, tuple[TextBlock | ConflictLine, ...]], ...]
    retrieved: dict[int, int]
    allowed: tuple[int, ...]

    def render(self, include_invalid: bool = True, glue_conflicts: bool = False) -> str:
        """`glue_conflicts` writes each disagreement line directly under the line above, with
        no blank line, which Markdown joins into that block (live CP4 finding)."""
        parts: list[str] = []
        for title, blocks in self.sections:
            parts.append(f"## {title}")
            previous_item = False
            for block in blocks:
                if isinstance(block, ConflictLine):
                    ids = [i for i in block.ids if include_invalid or i in self.allowed]
                    text = "".join(f"[C{i}]" for i in ids)
                    previous_item = False
                    if text and glue_conflicts:
                        parts[-1] += f"\n{text}"
                    elif text:
                        parts.append(text)
                    continue
                markers = ""
                for group in block.groups:
                    ids = [i for i in group if include_invalid or i in self.retrieved]
                    if ids:
                        markers += " [" + ", ".join(f"P{i}" for i in ids) + "]"
                line = f"{block.words}{markers}."
                if block.item:
                    # consecutive items form one list: no blank line between them
                    if previous_item:
                        parts[-1] += f"\n- {line}"
                    else:
                        parts.append(f"- {line}")
                else:
                    parts.append(line)
                previous_item = block.item
        return "\n\n".join(parts) + "\n"


@st.composite
def citation_cases(draw) -> CitationCase:
    retrieved = {p: draw(st.integers(1, 6)) for p in RETRIEVED_IDS}
    passage = st.one_of(st.sampled_from(list(RETRIEVED_IDS)),
                        st.sampled_from(list(INVALID_PASSAGES)))
    text_block = st.builds(
        TextBlock, st.booleans(),
        st.lists(st.sampled_from(_WORDS), min_size=1, max_size=6).map(" ".join),
        st.lists(st.lists(passage, min_size=1, max_size=3).map(tuple), max_size=2).map(tuple))
    conflict_line = st.builds(ConflictLine, st.lists(
        st.sampled_from(ALLOWED_CONFLICTS + INVALID_CONFLICTS), min_size=1, max_size=2).map(tuple))
    blocks = st.lists(st.one_of(text_block, text_block, conflict_line), max_size=5).map(tuple)
    count = draw(st.integers(1, 6))
    sections = tuple((f"Topic {i + 1}", draw(blocks)) for i in range(count))
    return CitationCase(sections, retrieved, ALLOWED_CONFLICTS)


# Agent message histories (NFR Design AP1).
@st.composite
def tool_histories(draw):
    """Model turns with tool calls, each followed by its tool round. Retrieval results reuse
    markers P1-P15, so passages repeat across calls; each marker always has the same text."""
    history: list = []
    index = 0
    for turn in range(draw(st.integers(0, 14))):
        calls, records = [], []
        for _ in range(draw(st.integers(1, 3))):
            index += 1
            call_id = f"call-{index}"
            if draw(st.booleans()):
                markers = draw(st.lists(st.integers(1, 15), unique=True, max_size=5))
                content = {"passages": [
                    {"marker": f"P{m}", "source_title": f"Note {m % 4}", "text": f"text of P{m}"}
                    for m in markers]}
                name = "retrieve_passages"
            else:
                content = {"sources": [{"source_id": draw(st.integers(1, 9))}]}
                name = "get_source_weights"
            calls.append(ToolCall(call_id, name, {}, signature=f"sig-{turn}".encode()))
            records.append(ToolRecord(index, call_id, name, content))
        history.append(Message(role="model", tool_calls=tuple(calls)))
        history.append(ToolRound(tuple(records)))
    return history


# --- U5 (tech-stack-decisions.md section 3; P-U5-1 to P-U5-12) ------------------------------

from datetime import UTC as _UTC  # noqa: E402
from datetime import datetime as _datetime  # noqa: E402

from app.agent.citations import (  # noqa: E402
    BlockKind,
    CitedBlock,
    CitedOutput,
    CitedSection,
    SectionCitation,
)
from app.agent.prompts import NOT_COVERED_PREFIX  # noqa: E402
from app.coverage.rows import CandidateInput, LectureInfo  # noqa: E402

_answer_words = st.text(string.ascii_letters + " ", min_size=1, max_size=40).filter(
    lambda t: t.strip() and not t.strip().startswith("Not covered"))


@st.composite
def chat_cited_outputs(draw) -> CitedOutput:
    """One-section answers: blocks with or without citations, sometimes "not covered" lines.
    Citation numbers are per source, 1..k, as U4's validator gives them."""
    sources = draw(st.lists(st.integers(1, 60), min_size=0, max_size=5, unique=True))
    blocks = []
    for _ in range(draw(st.integers(0, 6))):
        kind = draw(st.sampled_from([BlockKind.paragraph, BlockKind.list_item]))
        if draw(st.integers(0, 4)) == 0:
            text = f"{NOT_COVERED_PREFIX} {draw(_answer_words).strip()}"
            blocks.append(CitedBlock(kind, text, no_source=True))
            continue
        cites = tuple(sorted(draw(st.sets(st.integers(1, len(sources)), max_size=3)))) \
            if sources else ()
        blocks.append(CitedBlock(kind, draw(_answer_words).strip(), cites=cites,
                                 no_source=not cites))
    citations = tuple(SectionCitation(n, s, (100 + n,)) for n, s in enumerate(sources, 1))
    return CitedOutput((CitedSection((), None, tuple(blocks), citations),), 0, 0, frozenset())


def chat_exchanges():
    body = st.text(string.ascii_letters + " [],0123456789", max_size=60)
    return st.lists(st.tuples(st.text(min_size=1, max_size=40), body), max_size=8)


def questions():
    return st.text(max_size=1100)


@st.composite
def coverage_inputs(draw):
    count = draw(st.integers(0, 25))
    lectures = [LectureInfo(i + 1, i + 1, f"Lecture {i + 1}") for i in range(count)]
    ids = [lec.lecture_id for lec in lectures]
    def counts(top):
        return {i: draw(st.integers(0, top)) for i in ids if draw(st.booleans())}
    notes = counts(6)
    endorsed = counts(6)
    instructor = counts(2)
    conflicts = {i: (draw(st.integers(0, 4)), draw(st.integers(0, 4)))
                 for i in ids if draw(st.booleans())}
    return lectures, notes, endorsed, instructor, conflicts, draw(st.integers(1, 4))


@st.composite
def candidate_inputs(draw):
    base = _datetime(2026, 9, 1, tzinfo=_UTC)
    items = []
    for source_id in draw(st.lists(st.integers(1, 500), max_size=30, unique=True)):
        items.append(CandidateInput(
            source_id, draw(st.booleans()), draw(st.booleans()), draw(st.booleans()),
            draw(st.sampled_from([0.1, 0.25, 0.5, 0.75, 1.0])),
            base + timedelta(hours=draw(st.integers(0, 2000)))))
    return items


def lecture_id_lists():
    return st.lists(st.integers(1, 9999), max_size=25)


@st.composite
def note_texts_with_facts(draw):
    facts = draw(st.lists(st.text(string.ascii_letters + string.digits + ".=", min_size=1,
                                  max_size=12), min_size=1, max_size=4, unique=True))
    filler = draw(st.text(string.ascii_letters + " \n", max_size=80))
    present = draw(st.lists(st.booleans(), min_size=len(facts), max_size=len(facts)))
    text = filler + " " + " ".join(f for f, p in zip(facts, present, strict=True) if p)
    return text, facts, present
