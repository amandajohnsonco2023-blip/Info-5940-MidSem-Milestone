"""Upload form (domain-entities.md 3.1; BR-U2-1.1, BR-U2-1.6)."""

from typing import ClassVar, Literal

from pydantic import field_validator

from app.forms import Form, field_error
from app.ingestion.limits import TITLE_MAX

MSG_TITLE = f"Enter a title (up to {TITLE_MAX} characters)"


class UploadForm(Form):
    title: str = ""
    # "anonymous" is the default for students (FD Q3: B); instructors never see the choice.
    name_display: Literal["anonymous", "named"] = "anonymous"

    messages: ClassVar[dict[str, str]] = {"title": MSG_TITLE,
                                          "name_display": "Choose how your name appears"}

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not 1 <= len(cleaned) <= TITLE_MAX:
            raise field_error(MSG_TITLE)
        return cleaned

    @property
    def anonymous(self) -> bool:
        return self.name_display == "anonymous"
