from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Citation(BaseModel):
    id: str
    title: str
    text: str


class Findings(BaseModel):
    tool_trace: list[dict] = Field(default_factory=list)
    cause: str
    recommendation: str
    uncertain: bool
    gaps: list[str]
    citations: list[Citation]


class Investigation(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    status: Literal["queued", "processing", "completed", "failed"]
    result: Findings | None
    error: str | None
