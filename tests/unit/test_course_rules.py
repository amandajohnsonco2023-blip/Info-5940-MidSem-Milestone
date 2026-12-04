"""Pure course rules: properties P-3.1 to P-3.10, P-3.13 and examples (business rules 1, 3-7)."""

import ipaddress
from urllib.parse import urlsplit

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from app.courses.enums import CourseRole, ExamRangeStatus, Season
from app.courses.rules import (
    JOIN_ALPHABET,
    MSG_COURSE_CODE,
    Term,
    check_public_url_syntax,
    classify_exam_range,
    course_code_problem,
    course_name_problem,
    format_join_code,
    generate_join_code,
    join_message,
    normalize_course_code,
    normalize_join_code,
    resolve_join,
    select_exam_lectures,
    select_range,
    term_problem,
    url_compare_key,
)
from app.web.permissions import COURSE_ACTIONS, INSTRUCTOR_FLAG, Action, can
from tests.strategies import (
    FakeExam,
    FakeLecture,
    actions,
    any_urls,
    blocked_ip_urls,
    course_codes,
    fake_exams,
    host_names,
    ip_host,
    join_codes,
    lecture_lists,
    messy_join_input,
    optional_bounds,
    optional_roles,
    public_ips,
    public_urls,
    roles,
    terms,
    url_paths,
)

# --- P-3.1 course codes -------------------------------------------------------------------


@given(st.one_of(course_codes, st.text()))
def test_p_3_1_normalize_course_code_idempotent_and_clean(value):
    """P-3.1 (idempotence, invariant)."""
    out = normalize_course_code(value)
    assert normalize_course_code(out) == out
    assert out == out.upper()
    assert out == out.strip()
    assert "  " not in out


# --- P-3.2 terms --------------------------------------------------------------------------


@given(terms)
def test_p_3_2_term_round_trip(term):
    """P-3.2 (round-trip): Term.parse(str(t)) == t."""
    assert Term.parse(str(term)) == term


# --- P-3.3, P-3.4 join codes --------------------------------------------------------------


@given(st.data())
def test_p_3_3_generated_join_codes_use_the_alphabet(data):
    """P-3.3 (invariant): 8 characters, all from the alphabet (default and injected source)."""
    for code in (
        generate_join_code(),
        generate_join_code(lambda alphabet: data.draw(st.sampled_from(alphabet))),
    ):
        assert len(code) == 8
        assert set(code) <= set(JOIN_ALPHABET)


@given(join_codes, st.data())
def test_p_3_4_join_code_round_trip_and_messy_input(code, data):
    """P-3.4 (round-trip, invariant)."""
    assert normalize_join_code(format_join_code(code)) == code
    assert normalize_join_code(data.draw(messy_join_input(code))) == code


# --- P-3.5 resolve_join -------------------------------------------------------------------


@given(optional_roles, roles)
def test_p_3_5_resolve_join_takes_the_higher_role(existing, code_role):
    """P-3.5 (oracle, invariant): max(existing, code_role), never lower than existing."""
    rank = {None: 0, CourseRole.student: 1, CourseRole.course_instructor: 2}
    expected = max([existing, code_role], key=lambda r: rank[r])
    outcome = resolve_join(existing, code_role)
    assert outcome.role == expected
    assert rank[outcome.role] >= rank[existing]


# --- P-3.6 permissions --------------------------------------------------------------------


@given(actions, st.booleans())
def test_p_3_6_permission_matrix_invariants(action, is_instructor):
    """P-3.6 (invariant)."""
    if can(action, CourseRole.student, is_instructor):
        assert can(action, CourseRole.course_instructor, is_instructor)
    if action in COURSE_ACTIONS:
        assert not can(action, None, is_instructor)
    for role in (None, CourseRole.student, CourseRole.course_instructor):
        if can(action, role, True) != can(action, role, False):
            assert action in INSTRUCTOR_FLAG


# --- P-3.7 URL syntax ---------------------------------------------------------------------


@given(any_urls)
def test_p_3_7_accepted_urls_are_http_with_host_and_no_credentials(url):
    """P-3.7 (invariant): anything accepted is http(s), has a host and no credentials."""
    if check_public_url_syntax(url):
        parts = urlsplit(url)
        assert parts.scheme.lower() in ("http", "https")
        assert parts.hostname
        assert parts.username is None and parts.password is None


@given(blocked_ip_urls())
def test_p_3_7_blocked_ip_literals_are_rejected(url):
    """P-3.7 (invariant): private, loopback, link-local, multicast, reserved, unspecified."""
    assert not check_public_url_syntax(url)


@given(public_urls())
def test_p_3_7_public_ips_and_host_names_are_accepted(url):
    """P-3.7 (invariant): public IP literals and ordinary host names are accepted."""
    assert check_public_url_syntax(url)


# --- P-3.8 url_compare_key ----------------------------------------------------------------


@given(st.one_of(public_urls(), any_urls))
def test_p_3_8_url_compare_key_is_idempotent(url):
    """P-3.8 (idempotence)."""
    key = url_compare_key(url)
    assert url_compare_key(key) == key


@given(
    st.sampled_from(["http", "https"]),
    st.one_of(host_names, public_ips.map(ip_host)),
    url_paths,
    st.booleans(),
    st.booleans(),
    st.booleans(),
    st.booleans(),
)
def test_p_3_8_equivalent_urls_share_a_key(scheme, host, path, upper, port, fragment, slash):
    """P-3.8 (invariant): scheme/host case, default port, fragment, trailing slash ignored."""
    base = f"{scheme}://{host}{path}"
    variant_scheme = scheme.upper() if upper else scheme
    variant_host = host.upper() if upper else host
    default_port = ":80" if scheme == "http" else ":443"
    variant = f"{variant_scheme}://{variant_host}{default_port if port else ''}{path}"
    if slash:
        variant += "/"
    if fragment:
        variant += "#section-2"
    assert url_compare_key(variant) == url_compare_key(base)


# --- P-3.9, P-3.10 exam lectures ----------------------------------------------------------


@given(lecture_lists, fake_exams)
def test_p_3_9_select_exam_lectures_matches_brute_force(lectures, exam):
    """P-3.9 (oracle, invariant)."""
    result = select_exam_lectures(lectures, exam)
    if exam.first_lecture is None or exam.last_lecture is None:
        expected = []
    else:
        expected = sorted(
            (lec for lec in lectures if exam.first_lecture <= lec.number <= exam.last_lecture),
            key=lambda lec: lec.number,
        )
    assert result == expected
    numbers = [lec.number for lec in result]
    assert numbers == sorted(numbers)
    assert len(numbers) == len(set(numbers))
    assert all(lec in lectures for lec in result)
    if exam.first_lecture is not None and exam.last_lecture is not None:
        if exam.first_lecture > exam.last_lecture:
            assert result == []


@given(lecture_lists, fake_exams)
def test_p_3_10_select_exam_lectures_is_idempotent(lectures, exam):
    """P-3.10 (idempotence)."""
    once = select_exam_lectures(lectures, exam)
    assert select_exam_lectures(once, exam) == once


# --- P-3.13 exam range status -------------------------------------------------------------


@given(optional_bounds, optional_bounds)
def test_p_3_13_classify_exam_range(first, last):
    """P-3.13 (invariant, oracle)."""
    status = classify_exam_range(first, last)
    both = first is not None and last is not None
    assert (status is ExamRangeStatus.complete) == (both and first <= last)
    assert (status is ExamRangeStatus.not_listed) == (first is None and last is None)
    assert (status is ExamRangeStatus.incomplete) == ((first is None) != (last is None))
    assert (status is ExamRangeStatus.unclear) == (both and first > last)


# --- Examples (PBT-10) --------------------------------------------------------------------


def test_course_code_example():
    assert normalize_course_code("  info   5940 ") == "INFO 5940"


@pytest.mark.parametrize(
    ("code", "ok"),
    [("INFO 5940", True), ("CS-1110", True), ("X" * 20, True), ("X" * 21, False),
     ("", False), ("INFO_5940", False), ("INFO 59/40", False)],
)
def test_course_code_rule(code, ok):
    result = course_code_problem(normalize_course_code(code))
    assert (result is None) is ok
    if not ok:
        assert result == MSG_COURSE_CODE


@pytest.mark.parametrize(("name", "ok"), [("A", True), ("x" * 100, True), ("x" * 101, False),
                                          ("", False)])
def test_course_name_limits(name, ok):
    assert (course_name_problem(name) is None) is ok


@pytest.mark.parametrize(
    ("season", "year", "ok"),
    [("Fall", 2026, True), ("Winter", 2100, True), ("Autumn", 2026, False),
     ("Fall", 2019, False), ("Fall", 2101, False), (None, 2026, False), ("Fall", None, False)],
)
def test_term_rule(season, year, ok):
    assert (term_problem(season, year) is None) is ok


def test_term_display():
    assert str(Term(Season.Fall, 2026)) == "Fall 2026"
    with pytest.raises(ValueError):
        Term.parse("Fall")


def test_join_code_format_example():
    assert format_join_code("ABCDEFGH") == "ABCD-EFGH"
    assert normalize_join_code(" abcd - efgh ") == "ABCDEFGH"


@pytest.mark.parametrize(
    ("existing", "code_role", "role", "message"),
    [
        (None, CourseRole.student, CourseRole.student, "You joined INFO 5940"),
        (None, CourseRole.course_instructor, CourseRole.course_instructor,
         "You joined INFO 5940 as a course instructor"),
        (CourseRole.student, CourseRole.student, CourseRole.student,
         "You're already in this course"),
        (CourseRole.student, CourseRole.course_instructor, CourseRole.course_instructor,
         "You're now a course instructor in INFO 5940"),
        (CourseRole.course_instructor, CourseRole.student, CourseRole.course_instructor,
         "You're already in this course"),
        (CourseRole.course_instructor, CourseRole.course_instructor,
         CourseRole.course_instructor, "You're already in this course"),
    ],
)
def test_resolve_join_table(existing, code_role, role, message):
    """BR-4.6 table, all six cells."""
    outcome = resolve_join(existing, code_role)
    assert outcome.role == role
    assert join_message(outcome, "INFO 5940") == message


@pytest.mark.parametrize(
    ("action", "role", "flag", "allowed"),
    [
        (Action.create_course, CourseRole.course_instructor, False, False),
        (Action.create_course, None, True, True),
        (Action.view_course, None, True, False),
        (Action.view_course, CourseRole.student, False, True),
        (Action.manage_course, CourseRole.student, True, False),
        (Action.manage_course, CourseRole.course_instructor, False, True),
        (Action.join_course, None, False, True),
        (Action.act_on_course_request, CourseRole.course_instructor, False, False),
    ],
)
def test_permission_matrix_examples(action, role, flag, allowed):
    assert can(action, role, flag) is allowed


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://www.cs.cornell.edu/courses/cs4780/2026fa/", True),
        ("http://8.8.8.8/schedule", True),
        ("https://[2606:4700::1111]/", True),
        ("ftp://example.com/", False),
        ("https://user:pw@example.com/", False),
        ("https://user@example.com/", False),
        ("http://localhost:8000/", False),
        ("http://LOCALHOST./", False),
        ("http://app.localhost/", False),
        ("http://127.0.0.1/", False),
        ("http://127.1/", False),
        ("http://2130706433/", False),
        ("http://10.1.2.3/", False),
        ("http://169.254.169.254/latest/meta-data", False),
        ("http://[::1]/", False),
        ("http://[::ffff:192.168.0.1]/", False),
        ("http://[fe80::1]/", False),
        ("http://224.0.0.1/", False),
        ("http://example.com:99999/", False),
        ("https://", False),
        ("not a url", False),
        ("https://example.com/" + "a" * 2030, False),  # 2050 characters
    ],
)
def test_url_syntax_examples(url, ok):
    assert check_public_url_syntax(url) is ok


def test_url_compare_key_example():
    a = url_compare_key("HTTPS://Www.Cornell.EDU:443/info5940/?term=fa#top")
    b = url_compare_key("https://www.cornell.edu/info5940?term=fa")
    assert a == b == "https://www.cornell.edu/info5940?term=fa"
    assert url_compare_key("https://x.edu/?a=1") != url_compare_key("https://x.edu/?a=2")


def test_select_exam_lectures_examples():
    lectures = [FakeLecture(n) for n in (5, 1, 2, 4, 9)]
    assert [x.number for x in select_exam_lectures(lectures, FakeExam(2, 5))] == [2, 4, 5]
    assert select_exam_lectures(lectures, FakeExam(None, 5)) == []
    assert select_exam_lectures(lectures, FakeExam(6, 2)) == []
    assert [x.number for x in select_range(lectures, 1, 1)] == [1]


@pytest.mark.parametrize(
    ("first", "last", "status", "reason"),
    [
        (1, 6, ExamRangeStatus.complete, None),
        (None, None, ExamRangeStatus.not_listed, "Lecture range not listed on the course website"),
        (3, None, ExamRangeStatus.incomplete, "Lecture range incomplete on the course website"),
        (8, 2, ExamRangeStatus.unclear, "Lecture range unclear on the course website"),
    ],
)
def test_exam_range_examples(first, last, status, reason):
    assert classify_exam_range(first, last) is status
    assert status.reason == reason


@given(public_ips)
def test_public_ip_strategy_is_global(ip):
    """Guard for the generator itself: every 'public' address really is global."""
    assume(not isinstance(ip, ipaddress.IPv6Address) or ip.ipv4_mapped is None)
    assert ip.is_global
