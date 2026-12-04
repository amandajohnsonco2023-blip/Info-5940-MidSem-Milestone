"""Pure course rules: codes, terms, join codes, URLs, exam ranges.

No database, framework or clock imports (U1-MAINT-1). Business rules sections 1, 3-6.
"""

import ipaddress
import re
import secrets
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit, urlunsplit

from app.courses.enums import CourseRole, ExamRangeStatus, Season

COURSE_NAME_MAX = 100
COURSE_CODE_MAX = 20
YEAR_MIN, YEAR_MAX = 2020, 2100
URL_MAX = 2048
JOIN_CODE_LENGTH = 8
JOIN_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 31 characters: no 0, O, 1, I or L
JOIN_INPUT_MAX = 20
LECTURE_NUMBER_MIN, LECTURE_NUMBER_MAX = 1, 999

MSG_COURSE_NAME = "Enter a course name (up to 100 characters)"
MSG_COURSE_CODE = "Enter a course code such as INFO 5940"
MSG_TERM = "Choose a term"
MSG_URL = "Enter a public http or https URL"
MSG_NO_MATCH = "That code doesn't match any course"

_COURSE_CODE_CHARS = re.compile(r"^[A-Z0-9 -]+$")
_JOIN_SEPARATORS = re.compile(r"[\s-]")
_DIGITS_AND_DOTS = re.compile(r"^[0-9.]+$")


# --- Course fields ---------------------------------------------------------------------------


def clean_text(value: str) -> str:
    """BR-1.5: text fields are trimmed before length checks."""
    return value.strip()


def course_name_problem(cleaned: str) -> str | None:
    return None if 1 <= len(cleaned) <= COURSE_NAME_MAX else MSG_COURSE_NAME


def normalize_course_code(value: str) -> str:
    """BR-1.2: trim, collapse whitespace runs to one space, uppercase."""
    return " ".join(value.split()).upper()


def course_code_problem(normalized: str) -> str | None:
    if not 1 <= len(normalized) <= COURSE_CODE_MAX or not _COURSE_CODE_CHARS.match(normalized):
        return MSG_COURSE_CODE
    return None


@dataclass(frozen=True)
class Term:
    season: Season
    year: int

    def __str__(self) -> str:
        return f"{self.season.value} {self.year}"

    @classmethod
    def parse(cls, text: str) -> "Term":
        """Inverse of str(): "Fall 2026" -> Term(Fall, 2026). Raises ValueError otherwise."""
        parts = text.split()
        if len(parts) != 2:
            raise ValueError(MSG_TERM)
        season = Season(parts[0])
        if not parts[1].isdigit():
            raise ValueError(MSG_TERM)
        year = int(parts[1])
        if not YEAR_MIN <= year <= YEAR_MAX:
            raise ValueError(MSG_TERM)
        return cls(season, year)


def term_problem(season: str | None, year: int | None) -> str | None:
    if season not in {s.value for s in Season} or year is None:
        return MSG_TERM
    if not YEAR_MIN <= year <= YEAR_MAX:
        return MSG_TERM
    return None


# --- Join codes -------------------------------------------------------------------------------


def generate_join_code(choice: Callable[[str], str] = secrets.choice) -> str:
    """BR-4.1: 8 characters from the 31-character alphabet, cryptographic random by default."""
    return "".join(choice(JOIN_ALPHABET) for _ in range(JOIN_CODE_LENGTH))


def normalize_join_code(value: str) -> str:
    """BR-1.3: remove spaces and dashes, uppercase."""
    return _JOIN_SEPARATORS.sub("", value).upper()


def format_join_code(code: str) -> str:
    """BR-1.4: two groups of four, "ABCD-EFGH"."""
    return f"{code[:4]}-{code[4:]}"


@dataclass(frozen=True)
class JoinOutcome:
    role: CourseRole
    change: str  # "created", "upgraded" or "unchanged"


def resolve_join(existing: CourseRole | None, code_role: CourseRole) -> JoinOutcome:
    """BR-4.6, BR-4.7: the resulting role is the higher of the two; a role never goes down."""
    if existing is None:
        return JoinOutcome(code_role, "created")
    if code_role.rank > existing.rank:
        return JoinOutcome(code_role, "upgraded")
    return JoinOutcome(existing, "unchanged")


def join_message(outcome: JoinOutcome, course_name: str) -> str:
    """Messages from the BR-4.6 table."""
    if outcome.change == "unchanged":
        return "You're already in this course"
    if outcome.change == "upgraded":
        return f"You're now a course instructor in {course_name}"
    if outcome.role is CourseRole.course_instructor:
        return f"You joined {course_name} as a course instructor"
    return f"You joined {course_name}"


# --- URLs --------------------------------------------------------------------------------------


def _ip_is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    blocked = (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )
    return ip.is_global and not blocked


def check_public_url_syntax(url: str) -> bool:
    """BR-3.4: a public http(s) URL by syntax only (no DNS; U2 re-checks after resolving).

    A host made only of digits and dots that is not a valid IPv4 address (for example
    "127.1" or "2130706433") is rejected too, because browsers and HTTP clients read it as
    an IP address.
    """
    if not url or len(url) > URL_MAX or any(ch.isspace() for ch in url):
        return False
    try:
        parts = urlsplit(url)
        parts.port  # noqa: B018  (raises ValueError for a bad port)
    except ValueError:
        return False
    if parts.scheme.lower() not in ("http", "https"):
        return False
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return False
    host = parts.hostname
    if not host:
        return False
    host = host.rstrip(".")
    if not host:
        return False
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return not _DIGITS_AND_DOTS.match(host)
    return _ip_is_public(ip)


def url_problem(url: str) -> str | None:
    return None if check_public_url_syntax(url) else MSG_URL


_DEFAULT_PORTS = {"http": 80, "https": 443}


def url_compare_key(url: str) -> str:
    """BR-5.2: comparison key for duplicate course requests.

    Lowercase scheme and host, drop a default port, drop the fragment, drop trailing "/"
    from the path (all of them, so the key is idempotent), keep the query.
    """
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    if ":" in host:
        host = f"[{host}]"
    try:
        port = parts.port
    except ValueError:
        port = None
    netloc = host if port is None or _DEFAULT_PORTS.get(scheme) == port else f"{host}:{port}"
    path = parts.path.rstrip("/")
    return urlunsplit((scheme, netloc, path, parts.query, ""))


# --- Exam ranges and scopes ------------------------------------------------------------------


def classify_exam_range(first: int | None, last: int | None) -> ExamRangeStatus:
    """BR-6.3."""
    if first is None and last is None:
        return ExamRangeStatus.not_listed
    if first is None or last is None:
        return ExamRangeStatus.incomplete
    if first <= last:
        return ExamRangeStatus.complete
    return ExamRangeStatus.unclear


class _Numbered(Protocol):
    number: int


class _Ranged(Protocol):
    first_lecture: int | None
    last_lecture: int | None


def select_range[L: _Numbered](lectures: Iterable[L], first: int, last: int) -> list[L]:
    """Inclusive lecture-number range, sorted by number, without duplicates (BR-6.15)."""
    chosen: dict[int, L] = {}
    for lecture in lectures:
        if first <= lecture.number <= last and lecture.number not in chosen:
            chosen[lecture.number] = lecture
    return [chosen[n] for n in sorted(chosen)]


def select_exam_lectures[L: _Numbered](lectures: Sequence[L], exam: _Ranged) -> list[L]:
    """BR-6.14: lectures inside the exam's range; an exam with no range gives []."""
    if exam.first_lecture is None or exam.last_lecture is None:
        return []
    return select_range(lectures, exam.first_lecture, exam.last_lecture)
