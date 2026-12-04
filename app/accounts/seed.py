"""Instructor seeding (US-1.3, BR-2.13 to BR-2.18). The only code that sets is_instructor."""

import csv
import logging
import secrets
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from sqlmodel import Session, select

from app.accounts import rules
from app.accounts.models import User
from app.accounts.passwords import DEFAULT_ROUNDS, hash_password
from app.clock import Clock

log = logging.getLogger(__name__)

HEADER = ["email", "display_name"]


def temporary_password() -> str:
    """16 URL-safe characters from a cryptographic source (BR-2.15)."""
    return secrets.token_urlsafe(12)


@dataclass(frozen=True)
class SeedRow:
    line: int
    email: str
    display_name: str


@dataclass
class SeedReport:
    created: list[tuple[str, str]] = field(default_factory=list)  # (email, temporary password)
    flagged: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)


class SeedFileError(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


def read_seed_file(path: Path) -> list[SeedRow]:
    """Read and validate the whole CSV first (BR-2.13, BR-2.14). Raises SeedFileError."""
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if [h.strip() for h in header or []] != HEADER:
            raise SeedFileError(["Line 1: the header must be: email,display_name"])
        raw = [(number, row) for number, row in enumerate(reader, start=2) if any(row)]
    return validate_rows(raw)


def validate_rows(raw: Iterable[tuple[int, list[str]]]) -> list[SeedRow]:
    problems: list[str] = []
    rows: list[SeedRow] = []
    seen: dict[str, int] = {}
    for line, values in raw:
        if len(values) != 2:
            problems.append(f"Line {line}: expected 2 values (email, display_name)")
            continue
        email = rules.normalize_email(values[0])
        name = rules.clean_display_name(values[1])
        if problem := rules.email_problem(email):
            problems.append(f"Line {line}: {problem}")
        if problem := rules.display_name_problem(name):
            problems.append(f"Line {line}: {problem}")
        if email in seen:
            problems.append(f"Line {line}: duplicate email (also on line {seen[email]})")
        seen.setdefault(email, line)
        rows.append(SeedRow(line, email, name))
    if problems:
        raise SeedFileError(problems)
    return rows


def seed_instructor_rows(
    session: Session,
    rows: list[SeedRow],
    clock: Clock,
    bcrypt_rounds: int = DEFAULT_ROUNDS,
    make_password: Callable[[], str] = temporary_password,
) -> SeedReport:
    """Create or flag instructor accounts in one transaction (BR-2.15 to BR-2.17)."""
    report = SeedReport()
    try:
        for row in rows:
            user = session.exec(select(User).where(User.email == row.email)).first()
            if user is None:
                password = make_password()
                session.add(
                    User(
                        email=row.email,
                        display_name=row.display_name,
                        password_hash=hash_password(password, bcrypt_rounds),
                        is_instructor=True,
                        created_at=clock.now(),
                    )
                )
                report.created.append((row.email, password))
            elif not user.is_instructor:
                user.is_instructor = True
                session.add(user)
                report.flagged.append(row.email)
            else:
                report.unchanged.append(row.email)
        session.commit()
    except BaseException:
        session.rollback()
        raise
    log.info(
        "Seeded instructors: %d created, %d flagged, %d unchanged",
        len(report.created),
        len(report.flagged),
        len(report.unchanged),
    )
    return report


def seed_instructors(
    session: Session, path: Path, clock: Clock, bcrypt_rounds: int = DEFAULT_ROUNDS
) -> SeedReport:
    return seed_instructor_rows(session, read_seed_file(path), clock, bcrypt_rounds)
