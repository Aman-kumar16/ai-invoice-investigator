"""Serialize invoice, matching and investigation states."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from ..db.models import InvoiceRecord
from ..investigation.schemas import Investigation
from ..invoices.schemas import InvoiceData
from ..matching.schemas import MatchingResult
from ..review.schemas import Review
from ..review.service import describe


class Invoice(BaseModel):
    review: Review
    id: str
    filename: str
    created_at: datetime
    status: Literal["queued", "processing", "completed", "failed"]
    error: str | None
    supplier_id: str | None
    warnings: list[str]
    data: InvoiceData | None
    matching: MatchingResult | None
    investigation: Investigation | None


def view(row: InvoiceRecord) -> Invoice:
    return Invoice.model_validate(
        {
            "id": row.id,
            "review": describe(row),
            "filename": row.filename,
            "created_at": row.created_at.replace(tzinfo=UTC),
            "status": row.job.status,
            "error": row.job.error,
            "supplier_id": row.supplier_id,
            "warnings": row.warnings,
            "data": row.extracted,
            "matching": row.matching,
            "investigation": row.investigation,
        }
    )
