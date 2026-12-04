"""Domain exceptions shared by every unit. C1 maps them to HTTP responses (business rules 7.2)."""


class NotSignedIn(Exception):
    """No valid session; the user is sent to the login page."""


class NotFound(Exception):
    """404. Also used for courses the user is not a member of (BR-7.2)."""

    def __init__(self, message: str = "Page not found") -> None:
        super().__init__(message)
        self.message = message


class PermissionDenied(Exception):
    """403 with a message from BR-7.3 or BR-7.4."""

    def __init__(self, message: str = "You don't have permission to do this.") -> None:
        super().__init__(message)
        self.message = message


class ValidationFailed(Exception):
    """422: the form is shown again with field errors and the user's inputs kept.

    `errors` maps a field name to its message; the key "_form" is a message for the whole form.
    """

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


class RetryLimitReached(Exception):
    """409: a save lost a race with a simultaneous request three times (BR-11.1)."""

    message = (
        "This couldn't be saved because of a change made at the same moment. Please try again."
    )


class UserFacingError(Exception):
    """Raised by job work to choose the failure message the user sees (BR-8.5)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class JobAlreadyActive(Exception):
    """An exclusive job of this kind is already active for the course (BR-8.4).

    The page shows that job's progress instead of starting a new one.
    """

    def __init__(self, job_id: int) -> None:
        super().__init__(f"Job {job_id} is already active")
        self.job_id = job_id
