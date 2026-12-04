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
