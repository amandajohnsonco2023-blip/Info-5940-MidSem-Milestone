"""Accounts (C2): sign-up, authentication, lookup. One commit per use case (R5)."""

import logging

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.accounts import rules
from app.accounts.forms import SignUpForm
from app.accounts.models import User
from app.accounts.passwords import DEFAULT_ROUNDS, hash_password, verify_password
from app.clock import Clock
from app.errors import NotFound, ValidationFailed

log = logging.getLogger(__name__)


class EmailTaken(ValidationFailed):
    def __init__(self) -> None:
        super().__init__({"email": rules.MSG_EMAIL_TAKEN})


class AccountService:
    def __init__(self, session: Session, clock: Clock, bcrypt_rounds: int = DEFAULT_ROUNDS):
        self.session = session
        self.clock = clock
        self.bcrypt_rounds = bcrypt_rounds

    def find_by_email(self, email: str) -> User | None:
        normalized = rules.normalize_email(email)
        return self.session.exec(select(User).where(User.email == normalized)).first()

    def sign_up(self, form: SignUpForm) -> User:
        """Create a student account (BR-2.3, BR-2.4). Raises EmailTaken."""
        try:
            if self.find_by_email(form.email) is not None:
                raise EmailTaken()
            user = User(
                email=form.email,
                display_name=form.display_name,
                password_hash=hash_password(form.password, self.bcrypt_rounds),
                is_instructor=False,
                created_at=self.clock.now(),
            )
            self.session.add(user)
            self.session.commit()
        except IntegrityError:
            # A simultaneous sign-up took the email: the user must choose another (no rerun).
            self.session.rollback()
            raise EmailTaken() from None
        except BaseException:
            self.session.rollback()
            raise
        log.info("Sign-up: user %s", user.id)
        return user

    def authenticate(self, email: str, password: str) -> User | None:
        """None on any failure; the caller shows one generic message (BR-2.6)."""
        user = self.find_by_email(email) if email else None
        if user is None or not password or not verify_password(password, user.password_hash):
            log.info("Login failed for %s", rules.normalize_email(email) or "(empty email)")
            return None
        log.info("Login: user %s", user.id)
        return user

    def get(self, user_id: int) -> User:
        user = self.session.get(User, user_id)
        if user is None:
            raise NotFound()
        return user
