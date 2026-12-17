"""Request and response schemas."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, model_validator

from notes_service.models import BODY_MAX_LENGTH, TITLE_MAX_LENGTH

TitleStr = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_MAX_LENGTH)
]
BodyStr = Annotated[str, StringConstraints(max_length=BODY_MAX_LENGTH)]

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TitleStr
    body: BodyStr = ""


class NoteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TitleStr | None = None
    body: BodyStr | None = None

    @field_validator("title", "body", mode="before")
    @classmethod
    def _reject_null(cls, value: Any) -> Any:
        # Only runs for values that were explicitly provided.
        if value is None:
            raise ValueError("must not be null")
        return value

    @model_validator(mode="after")
    def _require_a_field(self) -> "NoteUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one of title or body must be provided")
        return self


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    body: str
    created_at: datetime
    updated_at: datetime
