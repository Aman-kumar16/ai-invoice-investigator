"""Shared structured output contract for XML, model responses and the REST API."""

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, field_validator


def _decimal(value: str) -> str | None:
    return value if re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,8})?", value) else None


def _date(value: str) -> str | None:
    try:
        return value if date.fromisoformat(value).isoformat() == value else None
    except ValueError:
        return None


Amount = Annotated[str, AfterValidator(_decimal)] | None
IsoDate = Annotated[str, AfterValidator(_date)] | None


class _Fields(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("*")
    @classmethod
    def clean_text(cls, value):
        if isinstance(value, str) and (not value or "\x00" in value or len(value) > 1024):
            return None
        return value


class Line(_Fields):
    description: str | None
    po_line_number: str | None
    unit: str | None
    quantity: Amount
    unit_price: Amount
    net_amount: Amount
    vat_rate: Amount


class InvoiceData(_Fields):
    invoice_number: str | None
    invoice_date: IsoDate
    supplier_name: str | None
    supplier_vat_id: str | None
    buyer_name: str | None
    po_number: str | None
    currency: str | None
    payment_due_date: IsoDate
    net_total: Amount
    vat_total: Amount
    gross_total: Amount
    lines: list[Line]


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


class Citation(BaseModel):
    id: str
    title: str
    text: str


class Findings(BaseModel):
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
