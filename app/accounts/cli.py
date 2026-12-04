"""`uv run seed-instructors <file.csv>`: create or flag instructor accounts (US-1.3)."""

import sys
from pathlib import Path

from sqlmodel import Session

from app.accounts.seed import SeedFileError, seed_instructors
from app.clock import SystemClock
from app.config import get_settings
from app.db import init_db, make_engine
from app.logging_setup import configure_logging


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage: seed-instructors <file.csv>  (header: email,display_name)")
        return 2
    settings = get_settings()
    configure_logging(settings)
    engine = make_engine(settings.database_url)
    init_db(engine)
    try:
        with Session(engine) as session:
            report = seed_instructors(session, Path(args[0]), SystemClock(), settings.bcrypt_rounds)
    except SeedFileError as exc:
        print("Nothing was changed. Fix these problems and run the command again:")
        for problem in exc.problems:
            print(f"  {problem}")
        return 1
    except FileNotFoundError:
        print(f"File not found: {args[0]}")
        return 1
    if report.created:
        print("New instructor accounts (temporary passwords are shown only now):")
        for email, password in report.created:
            print(f"  {email}  {password}")
    for email in report.flagged:
        print(f"Flagged as instructor: {email}")
    for email in report.unchanged:
        print(f"Unchanged (already an instructor): {email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
