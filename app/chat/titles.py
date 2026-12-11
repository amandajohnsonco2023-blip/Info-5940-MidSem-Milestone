"""Question limits and thread titles (BR-U5-1.5, BR-U5-6.1; P-U5-4, P-U5-5). Pure."""

from app.errors import ValidationFailed

QUESTION_MAX_CHARS = 1000
THREAD_TITLE_MAX_CHARS = 60
QUESTION_EMPTY = "Type a question first."
QUESTION_TOO_LONG = "Questions can be at most 1,000 characters."
_ELLIPSIS = "..."


def check_question(text: str) -> str:
    """Return the trimmed question or raise `ValidationFailed` with the field message."""
    question = (text or "").strip()
    if not question:
        raise ValidationFailed({"question": QUESTION_EMPTY})
    if len(question) > QUESTION_MAX_CHARS:
        raise ValidationFailed({"question": QUESTION_TOO_LONG})
    return question


def thread_title(question: str) -> str:
    """Whitespace collapsed; longer than 60 characters is cut at the last space at or before
    character 57 (or at 57 without one) and "..." is added."""
    collapsed = " ".join(question.split())
    if len(collapsed) <= THREAD_TITLE_MAX_CHARS:
        return collapsed
    limit = THREAD_TITLE_MAX_CHARS - len(_ELLIPSIS)
    cut = collapsed.rfind(" ", 0, limit + 1)
    head = collapsed[:cut] if cut > 0 else collapsed[:limit]
    return head.rstrip() + _ELLIPSIS
