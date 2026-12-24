"""Human review commands and public history."""

from datetime import UTC, datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Recipient = Literal["procurement", "receiving", "supplier", "approver"]


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action: Literal["note", "approve", "reject", "escalate", "revalidate", "apply_update"]
    note: str | None = Field(default=None, min_length=1, max_length=1000)
    recipient: Recipient | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if self.action in ("reject", "note", "escalate") and not self.note:
            raise ValueError("Provide a reason or note.")
        if (self.action == "escalate") != bool(self.recipient):
            raise ValueError("Select a recipient only for escalation.")
        if self.note and chr(0) in self.note:
            raise ValueError("Invalid note.")
        return self


class Event(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    at: datetime
    actor: str
    action: str
    note: str | None
    details: dict[str, object]

    @field_validator("at")
    @classmethod
    def as_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Review(BaseModel):
    decision: Literal["pending", "approved", "rejected", "superseded"]
    resolution: Literal["open", "awaiting_action", "resolved"] | None
    recipient: Recipient | None
    available_update: Literal["procurement", "receiving"] | None
    replaces: str | None
    replaced_by: str | None
    history: list[Event]
