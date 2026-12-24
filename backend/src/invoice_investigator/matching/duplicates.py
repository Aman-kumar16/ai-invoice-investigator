"""Find a possible repeat without claiming that the supplier made a mistake."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import InvoiceRecord
from .schemas import MatchIssue


def duplicate_issue(db: Session, invoice: InvoiceRecord) -> MatchIssue | None:
    if not invoice.supplier_id or not invoice.invoice_number:
        return None

    # A match already reserves quantity. For two holds, prefer the earlier upload
    # so they cannot keep each other on hold forever during revalidation.
    candidates = db.execute(
        select(
            InvoiceRecord.id,
            InvoiceRecord.invoice_number,
            InvoiceRecord.validation_status,
            InvoiceRecord.created_at,
        )
        .where(
            InvoiceRecord.session_id == invoice.session_id,
            InvoiceRecord.supplier_id == invoice.supplier_id,
            InvoiceRecord.id != invoice.id,
            InvoiceRecord.decision.not_in(("rejected", "superseded")),
            InvoiceRecord.validation_status.in_(("matched", "hold", "review")),
        )
        .order_by(
            (InvoiceRecord.validation_status == "matched").desc(),
            InvoiceRecord.created_at,
            InvoiceRecord.id,
        )
    )
    for key, number, status, created in candidates:
        # A supplier may keep the invoice number on a correction.
        if (
            key == invoice.replaces
            or not number
            or number.casefold() != invoice.invoice_number.casefold()
        ):
            continue
        if status != "matched" and (created, key) > (invoice.created_at, invoice.id):
            continue
        return MatchIssue(
            kind="duplicate_invoice",
            line_number=None,
            related_invoice_id=key,
            message="Another invoice from this supplier has the same invoice number. Compare both before deciding.",
            expected=None,
            actual=None,
            net_delta=None,
        )
    return None
