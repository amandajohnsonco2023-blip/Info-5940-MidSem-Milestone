"""Pure account rules: properties P-2.1, P-2.2, P-2.4, P-2.5 and examples (business rules 2)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.accounts import rules
from app.accounts.rules import (
    MSG_DISPLAY_NAME,
    MSG_EMAIL,
    MSG_PASSWORD_LONG,
    MSG_PASSWORD_SHORT,
    clean_display_name,
    display_name_problem,
    email_problem,
    normalize_email,
    password_problem,
    safe_next,
)
from tests.strategies import emails, invalid_emails, passwords_by_bytes, safe_paths

# --- Properties ---------------------------------------------------------------------------


@given(st.one_of(emails(), st.text()))
def test_p_2_1_normalize_email_is_idempotent(value):
    """P-2.1 (idempotence): normalizing twice equals normalizing once."""
    once = normalize_email(value)
    assert normalize_email(once) == once


@given(emails(), st.text(" \t", max_size=3), st.text(" \t", max_size=3))
def test_p_2_2_normalized_email_invariants(address, left, right):
    """P-2.2 (invariant): no surrounding whitespace, lowercase, case and spaces ignored."""
    normalized = normalize_email(address)
    assert normalized == normalized.strip()
    assert normalized == normalized.lower()
    assert normalize_email(left + address.swapcase() + right) == normalized


@given(passwords_by_bytes(0, 90))
def test_p_2_4_password_accepted_exactly_at_8_to_72_bytes(password):
    """P-2.4 (oracle): accepted exactly when the UTF-8 byte count is 8-72."""
    oracle = 8 <= len(password.encode("utf-8")) <= 72
    assert (password_problem(password) is None) == oracle


@given(st.one_of(st.none(), st.text(), safe_paths, st.text().map(lambda s: "/" + s)))
def test_p_2_5_safe_next_always_returns_a_local_path(url):
    """P-2.5 (invariant): the result starts with "/" and never with "//" or "/\\"."""
    result = safe_next(url)
    assert result.startswith("/")
    assert not result.startswith("//")
    assert not result.startswith("/\\")
    assert not any(ch.isspace() or ord(ch) < 32 for ch in result)


@given(safe_paths)
def test_p_2_5_safe_relative_path_is_unchanged(path):
    """P-2.5 (invariant): a safe relative path is returned unchanged."""
    assert safe_next(path) == path


# --- Examples (PBT-10) --------------------------------------------------------------------


@given(emails())
def test_generated_valid_emails_pass(address):
    assert email_problem(normalize_email(address)) is None


@given(invalid_emails)
def test_generated_invalid_emails_fail(address):
    assert email_problem(normalize_email(address)) == MSG_EMAIL


def test_normalize_email_example():
    assert normalize_email("  Alice@Cornell.EDU \n") == "alice@cornell.edu"


@pytest.mark.parametrize(
    ("address", "ok"),
    [
        ("a@b.co", True),
        ("a" * 245 + "@cornell.edu", False),  # 257 characters
        ("a" * 242 + "@cornell.edu", True),  # exactly 254
        ("a" * 243 + "@cornell.edu", False),  # 255
        ("a@b", False),
        ("@b.com", False),
        ("a@b@c.com", False),
        ("", False),
    ],
)
def test_email_rule_examples(address, ok):
    assert (email_problem(address) is None) is ok


@pytest.mark.parametrize(
    ("name", "ok"),
    [("A", True), ("x" * 50, True), ("x" * 51, False), ("   ", False), ("  Ann  ", True)],
)
def test_display_name_limits(name, ok):
    result = display_name_problem(clean_display_name(name))
    assert (result is None) is ok
    if not ok:
        assert result == MSG_DISPLAY_NAME


@pytest.mark.parametrize(
    ("password", "expected"),
    [
        ("a" * 7, MSG_PASSWORD_SHORT),
        ("a" * 8, None),
        ("a" * 72, None),
        ("a" * 73, MSG_PASSWORD_LONG),
        ("é" * 36, None),  # 72 bytes
        ("é" * 37, MSG_PASSWORD_LONG),  # 74 bytes, only 37 characters
        ("😀" * 2, None),  # 8 bytes in two characters
        ("  spaces  ", None),  # never trimmed: 10 bytes
    ],
)
def test_password_limits(password, expected):
    assert password_problem(password) == expected


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "courses",
        "https://evil.example",
        "//evil.example",
        "/\\evil.example",
        "/\t/evil.example",
        "/\n/evil.example",
        "/ok path",
    ],
)
def test_safe_next_rejects_unsafe_targets(url):
    assert safe_next(url) == rules.DEFAULT_AFTER_LOGIN


def test_safe_next_keeps_local_path_with_query():
    assert safe_next("/courses/3?tab=outline") == "/courses/3?tab=outline"
