"""Pure account rules: normalization, field checks, redirects and session expiry.

No database, framework or clock imports (U1-MAINT-1). Business rules sections 1 and 2.
"""

from datetime import datetime, timedelta

EMAIL_MAX = 254
DISPLAY_NAME_MAX = 50
PASSWORD_MIN_BYTES = 8
PASSWORD_MAX_BYTES = 72
SESSION_LIFETIME = timedelta(days=7)
DEFAULT_AFTER_LOGIN = "/courses"

MSG_EMAIL = "Enter a valid email address"
MSG_DISPLAY_NAME = "Enter a display name (up to 50 characters)"
MSG_PASSWORD_SHORT = "Use at least 8 characters"
MSG_PASSWORD_LONG = (
    "Use at most 72 bytes (about 72 characters; fewer if you use accented letters or emoji)"
)
MSG_EMAIL_TAKEN = "An account with this email already exists"
MSG_LOGIN_FAILED = "Email or password is incorrect"


def normalize_email(value: str) -> str:
    """BR-1.1: trim surrounding whitespace, then lowercase."""
    return value.strip().lower()


def email_problem(normalized: str) -> str | None:
    """Sign-up email rule (2.1) on an already normalized address; None when valid."""
    if not normalized or len(normalized) > EMAIL_MAX or normalized.count("@") != 1:
        return MSG_EMAIL
    local, domain = normalized.split("@")
    if not local or "." not in domain:
        return MSG_EMAIL
    return None


def clean_display_name(value: str) -> str:
    return value.strip()


def display_name_problem(cleaned: str) -> str | None:
    if not 1 <= len(cleaned) <= DISPLAY_NAME_MAX:
        return MSG_DISPLAY_NAME
    return None


def password_byte_length(password: str) -> int:
    return len(password.encode("utf-8"))


def password_problem(password: str) -> str | None:
    """BR-2.1: accepted exactly when the UTF-8 length is 8-72 bytes. Never trimmed."""
    size = password_byte_length(password)
    if size < PASSWORD_MIN_BYTES:
        return MSG_PASSWORD_SHORT
    if size > PASSWORD_MAX_BYTES:
        return MSG_PASSWORD_LONG
    return None


def safe_next(url: str | None) -> str:
    """BR-2.12: return `url` only if it is a local path; otherwise "My courses".

    A local path starts with "/" but not "//" or "/\\". It also may not contain whitespace or
    control characters, because browsers drop tabs and newlines from URLs ("/\\t/evil" would
    become "//evil").
    """
    if not url or not url.startswith("/") or url.startswith("//") or url.startswith("/\\"):
        return DEFAULT_AFTER_LOGIN
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return DEFAULT_AFTER_LOGIN
    return url


def session_is_valid(login_at: datetime | None, now: datetime) -> bool:
    """BR-2.9: valid exactly when less than 7 days have passed since login."""
    if login_at is None:
        return False
    return now - login_at < SESSION_LIFETIME
