"""Form parsing: Pydantic form models whose validators carry the exact user messages.

Each form class lists a fallback message per field (`messages`), used when a field is
missing or has the wrong type. `parse_form` turns any validation error into
`ValidationFailed({field: message})` (U1-SEC-7).
"""

from collections.abc import Mapping
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic_core import PydanticCustomError

from app.errors import ValidationFailed

# Hard cap on any single submitted text value, far above every field limit.
MAX_RAW_LENGTH = 5000


def field_error(message: str) -> PydanticCustomError:
    """Raise this from a validator to show `message` exactly."""
    return PydanticCustomError("field", message)


class Form(BaseModel):
    model_config = ConfigDict(str_max_length=MAX_RAW_LENGTH, frozen=True)
    messages: ClassVar[dict[str, str]] = {}


def parse_form[F: Form](form_cls: type[F], data: Mapping[str, Any]) -> F:
    clean = {k: v for k, v in data.items() if k in form_cls.model_fields}
    try:
        return form_cls.model_validate(clean)
    except ValidationError as exc:
        errors: dict[str, str] = {}
        for err in exc.errors():
            name = str(err["loc"][0]) if err["loc"] else "_form"
            if name in errors:
                continue
            if err["type"] == "field":
                errors[name] = err["msg"]
            else:
                errors[name] = form_cls.messages.get(name, "Check this field")
        raise ValidationFailed(errors) from None
