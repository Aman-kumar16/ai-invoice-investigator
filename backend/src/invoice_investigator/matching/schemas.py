from typing import Literal

from pydantic import BaseModel, computed_field


class MatchIssue(BaseModel):
    kind: Literal[
        "price_mismatch",
        "quantity_mismatch",
        "missing_receipt",
        "invalid_order",
        "duplicate_invoice",
        "unexpected_charge",
        "review",
    ]
    related_invoice_id: str | None = None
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

    @computed_field  # type: ignore[prop-decorator]  # mypy cannot combine these decorators.
    @property
    def investigation_mode(self) -> Literal["local", "gemini"]:
        # These checks need only the invoice and records already available in this session.
        local = {"invalid_order", "duplicate_invoice", "unexpected_charge"}
        return "local" if any(issue.kind in local for issue in self.issues) else "gemini"
