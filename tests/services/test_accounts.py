"""Accounts and seeding: P-2.3, P-2.6 and business rules 2 examples."""

import logging
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlmodel import select

from app.accounts.forms import SignUpForm
from app.accounts.models import User
from app.accounts.passwords import hash_password, verify_password
from app.accounts.seed import (
    SeedFileError,
    read_seed_file,
    seed_instructor_rows,
    seed_instructors,
    validate_rows,
)
from app.accounts.services import AccountService, EmailTaken
from app.errors import NotFound
from tests.helpers import TEST_BCRYPT_ROUNDS, TEST_PASSWORD, make_user, scratch_database
from tests.strategies import display_names, emails, valid_passwords

# --- P-2.3 password hashing round trip -----------------------------------------------------


# deadline=None: each example runs bcrypt twice (tech-stack-decisions 4.2). Few examples.
@settings(max_examples=15, deadline=None)
@given(valid_passwords, valid_passwords)
def test_p_2_3_hash_then_verify_round_trip(password, other):
    """P-2.3 (round-trip): the password verifies; any different password does not."""
    hashed = hash_password(password, TEST_BCRYPT_ROUNDS)
    assert verify_password(password, hashed)
    if other != password:
        assert not verify_password(other, hashed)


def test_app_hash_uses_cost_12_by_default():
    assert hash_password("password123").startswith("$2b$12$")


def test_verify_password_handles_a_malformed_hash():
    assert verify_password("password123", "not-a-hash") is False


# --- P-2.6 seeding is idempotent -----------------------------------------------------------

seed_rows = st.lists(
    st.tuples(emails(), display_names), min_size=1, max_size=4,
    unique_by=lambda row: row[0].strip().lower(),
)


# deadline=None: database-backed and hashes passwords (tech-stack-decisions 4.2).
@settings(max_examples=20, deadline=None)
@given(seed_rows, st.lists(st.booleans(), min_size=4, max_size=4))
def test_p_2_6_seeding_twice_changes_nothing_the_second_time(rows, existing_flags):
    """P-2.6 (idempotence): the second run creates nothing, flags nothing, changes no user."""
    from tests.helpers import FixedClock

    with scratch_database() as (_, session):
        clock = FixedClock()
        parsed = validate_rows((i + 2, [email, name]) for i, (email, name) in enumerate(rows))
        # Some emails already have student accounts before seeding.
        for row, exists in zip(parsed, existing_flags, strict=False):
            if exists:
                make_user(session, email=row.email)
        seed_instructor_rows(session, parsed, clock, TEST_BCRYPT_ROUNDS,
                             make_password=lambda: "temporary-pass-1")
        before = [(u.id, u.email, u.display_name, u.password_hash, u.is_instructor)
                  for u in session.exec(select(User).order_by(User.id)).all()]
        second = seed_instructor_rows(session, parsed, clock, TEST_BCRYPT_ROUNDS)
        after = [(u.id, u.email, u.display_name, u.password_hash, u.is_instructor)
                 for u in session.exec(select(User).order_by(User.id)).all()]
        assert second.created == [] and second.flagged == []
        assert sorted(second.unchanged) == sorted(r.email for r in parsed)
        assert before == after


# --- Sign-up and login (US-1.1, US-1.2) ----------------------------------------------------


def signup_form(email="New.Student@Cornell.edu ", name="New Student", password=TEST_PASSWORD):
    return SignUpForm(email=email, display_name=name, password=password)


def test_sign_up_creates_a_student_account(session, clock):
    user = AccountService(session, clock, TEST_BCRYPT_ROUNDS).sign_up(signup_form())
    assert user.email == "new.student@cornell.edu"
    assert user.is_instructor is False  # BR-2.4
    assert user.password_hash != TEST_PASSWORD and user.password_hash.startswith("$2b$04$")
    assert user.created_at == clock.now()


def test_duplicate_email_after_normalization_is_refused(session, clock):
    service = AccountService(session, clock, TEST_BCRYPT_ROUNDS)
    service.sign_up(signup_form())
    with pytest.raises(EmailTaken) as error:
        service.sign_up(signup_form(email="  NEW.student@cornell.EDU"))
    assert error.value.errors == {"email": "An account with this email already exists"}
    assert len(session.exec(select(User)).all()) == 1


def test_authenticate(session, clock, caplog):
    service = AccountService(session, clock, TEST_BCRYPT_ROUNDS)
    user = service.sign_up(signup_form())
    assert service.authenticate(" NEW.STUDENT@cornell.edu", TEST_PASSWORD).id == user.id
    with caplog.at_level(logging.INFO):
        assert service.authenticate("new.student@cornell.edu", "wrong password") is None
        assert service.authenticate("nobody@cornell.edu", TEST_PASSWORD) is None
        assert service.authenticate("", "") is None
    # Login failures log the normalized email only, never the password (U1-LOG-2, U1-SEC-9).
    assert "Login failed for new.student@cornell.edu" in caplog.text
    assert "wrong password" not in caplog.text


def test_get_missing_user_is_not_found(session, clock):
    with pytest.raises(NotFound):
        AccountService(session, clock).get(999)


# --- Seeding (US-1.3) ----------------------------------------------------------------------


def write_csv(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "instructors.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_seed_creates_flags_and_reports(session, clock, tmp_path):
    existing = make_user(session, email="ta@cornell.edu")
    path = write_csv(tmp_path, "email,display_name\nProf@Cornell.edu,Prof Ada\nta@cornell.edu,TA\n")
    report = seed_instructors(session, path, clock, TEST_BCRYPT_ROUNDS)
    assert [email for email, _ in report.created] == ["prof@cornell.edu"]
    temp_password = report.created[0][1]
    assert len(temp_password) == 16  # BR-2.15
    assert report.flagged == ["ta@cornell.edu"]
    prof = session.exec(select(User).where(User.email == "prof@cornell.edu")).one()
    assert prof.is_instructor and verify_password(temp_password, prof.password_hash)
    session.refresh(existing)
    assert existing.is_instructor and existing.display_name == "Test User"  # BR-2.16


def test_seed_file_problems_change_nothing(session, clock, tmp_path):
    path = write_csv(
        tmp_path,
        "email,display_name\nnot-an-email,Ann\nok@cornell.edu,\nok@cornell.edu,Again\n",
    )
    with pytest.raises(SeedFileError) as error:
        seed_instructors(session, path, clock, TEST_BCRYPT_ROUNDS)
    assert error.value.problems == [
        "Line 2: Enter a valid email address",
        "Line 3: Enter a display name (up to 50 characters)",
        "Line 4: duplicate email (also on line 3)",
    ]
    assert session.exec(select(User)).all() == []


def test_seed_file_needs_the_header(tmp_path):
    with pytest.raises(SeedFileError) as error:
        read_seed_file(write_csv(tmp_path, "mail,name\na@b.co,A\n"))
    assert error.value.problems == ["Line 1: the header must be: email,display_name"]


def test_seed_never_logs_temporary_passwords(session, clock, tmp_path, caplog):
    path = write_csv(tmp_path, "email,display_name\nprof@cornell.edu,Prof\n")
    with caplog.at_level(logging.DEBUG):
        report = seed_instructors(session, path, clock, TEST_BCRYPT_ROUNDS)
    assert report.created[0][1] not in caplog.text
