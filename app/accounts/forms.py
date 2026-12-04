"""Account forms (business rules 2.1)."""

from pydantic import field_validator

from app.accounts import rules
from app.forms import Form, field_error


class SignUpForm(Form):
    messages = {
        "email": rules.MSG_EMAIL,
        "display_name": rules.MSG_DISPLAY_NAME,
        "password": rules.MSG_PASSWORD_SHORT,
    }

    email: str
    display_name: str
    password: str

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = rules.normalize_email(value)
        if problem := rules.email_problem(value):
            raise field_error(problem)
        return value

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, value: str) -> str:
        value = rules.clean_display_name(value)
        if problem := rules.display_name_problem(value):
            raise field_error(problem)
        return value

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        # Never trimmed or changed (BR-1.5).
        if problem := rules.password_problem(value):
            raise field_error(problem)
        return value


class LoginForm(Form):
    """Login shows one generic message on any failure (BR-2.6); no per-field rules here."""

    messages = {"email": rules.MSG_LOGIN_FAILED, "password": rules.MSG_LOGIN_FAILED}

    email: str = ""
    password: str = ""
