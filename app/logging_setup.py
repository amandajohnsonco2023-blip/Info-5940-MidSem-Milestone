"""Console logging with a redacting filter as a safety net for secrets (L10, S4, U1-LOG-1)."""

import logging

from app.config import Settings

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
REDACTED = "[redacted]"
MIN_SECRET_LENGTH = 8
REDACTED_LOGGERS = ("", "uvicorn", "uvicorn.error", "uvicorn.access")


class RedactingFilter(logging.Filter):
    """Replace secret values in the final message, traceback and stack text with [redacted].

    Installed on handlers (not loggers), so it sees records from every child logger.
    It never drops a record.
    """

    def __init__(self, secrets: list[str]) -> None:
        super().__init__()
        self.secrets = [s for s in secrets if s and len(s) >= MIN_SECRET_LENGTH]

    def _redact(self, text: str) -> str:
        for secret in self.secrets:
            if secret in text:
                text = text.replace(secret, REDACTED)
        return text

    def filter(self, record: logging.LogRecord) -> bool:
        if not self.secrets:
            return True
        message = record.getMessage()
        redacted = self._redact(message)
        if redacted != message:
            # Only rewrite records that held a secret: formatters such as uvicorn's access
            # log read record.args, so clearing them on every record broke every access
            # line (found at U2 Code Generation, Step 21).
            record.msg = redacted
            record.args = ()
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = self._redact(record.exc_text)
        if record.stack_info:
            record.stack_info = self._redact(record.stack_info)
        return True


def install_redaction(secrets: list[str]) -> RedactingFilter:
    """Put one RedactingFilter on every handler of the root and uvicorn loggers."""
    redactor = RedactingFilter(secrets)
    for name in REDACTED_LOGGERS:
        for handler in logging.getLogger(name).handlers:
            for old in [f for f in handler.filters if isinstance(f, RedactingFilter)]:
                handler.removeFilter(old)
            handler.addFilter(redactor)
    return redactor


def configure_logging(settings: Settings) -> RedactingFilter:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    return install_redaction(settings.secret_values())
