"""Course, join and course request forms (business rules 3.1, 4, 5.1)."""

from pydantic import field_validator

from app.accounts import rules as account_rules
from app.courses import rules
from app.courses.enums import Season
from app.forms import Form, field_error


class CourseForm(Form):
    messages = {
        "name": rules.MSG_COURSE_NAME,
        "code": rules.MSG_COURSE_CODE,
        "season": rules.MSG_TERM,
        "year": rules.MSG_TERM,
        "website_url": rules.MSG_URL,
    }

    name: str
    code: str
    season: Season
    year: int
    website_url: str | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = rules.clean_text(value)
        if problem := rules.course_name_problem(value):
            raise field_error(problem)
        return value

    @field_validator("code")
    @classmethod
    def _code(cls, value: str) -> str:
        value = rules.normalize_course_code(value)
        if problem := rules.course_code_problem(value):
            raise field_error(problem)
        return value

    @field_validator("year")
    @classmethod
    def _year(cls, value: int) -> int:
        if not rules.YEAR_MIN <= value <= rules.YEAR_MAX:
            raise field_error(rules.MSG_TERM)
        return value

    @field_validator("website_url", mode="before")
    @classmethod
    def _website_url(cls, value: str | None) -> str | None:
        if value is None or not str(value).strip():
            return None
        value = str(value).strip()
        if problem := rules.url_problem(value):
            raise field_error(problem)
        return value


class JoinForm(Form):
    messages = {"code": rules.MSG_NO_MATCH}

    code: str

    @field_validator("code")
    @classmethod
    def _code(cls, value: str) -> str:
        if not value.strip() or len(value) > rules.JOIN_INPUT_MAX:
            raise field_error(rules.MSG_NO_MATCH)
        return rules.normalize_join_code(value)


class CourseRequestForm(Form):
    messages = {
        "course_name": rules.MSG_COURSE_NAME,
        "website_url": rules.MSG_URL,
        "instructor_email": account_rules.MSG_EMAIL,
    }

    course_name: str
    website_url: str
    instructor_email: str

    @field_validator("course_name")
    @classmethod
    def _course_name(cls, value: str) -> str:
        value = rules.clean_text(value)
        if problem := rules.course_name_problem(value):
            raise field_error(problem)
        return value

    @field_validator("website_url")
    @classmethod
    def _website_url(cls, value: str) -> str:
        value = value.strip()
        if problem := rules.url_problem(value):
            raise field_error(problem)
        return value

    @field_validator("instructor_email")
    @classmethod
    def _instructor_email(cls, value: str) -> str:
        value = account_rules.normalize_email(value)
        if problem := account_rules.email_problem(value):
            raise field_error(problem)
        return value
