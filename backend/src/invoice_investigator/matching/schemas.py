from typing import Literal

from pydantic import BaseModel


class MatchIssue(BaseModel):
    kind: Literal["price_mismatch", "quantity_mismatch", "missing_receipt", "review"]
    line_number: str | None
    message: str
    expected: str | None
    actual: str | None
    net_delta: str | None


class MatchingResult(BaseModel):
    status: Literal["matched", "hold", "review"]
    po_number: str | None
    receipt_ids: list[str]
    issues: list[MatchIssue]
