"""Session-scoped V1 invoice reads."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.v1.models import Invoice, InvoiceLine, ProcessingJob


def register(db: Session, session_id: str):
    return db.execute(
        select(Invoice, ProcessingJob)
        .join(ProcessingJob)
        .where(Invoice.session_id == session_id)
        .order_by(Invoice.created_at.desc(), Invoice.id.desc())
    )


def find_invoice(db: Session, session_id: str, invoice_id: str) -> Invoice | None:
    return db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.session_id == session_id)
    )


def lines(db: Session, invoice_id: str):
    return db.scalars(
        select(InvoiceLine)
        .where(InvoiceLine.invoice_id == invoice_id)
        .order_by(InvoiceLine.po_line_reference, InvoiceLine.id)
    ).all()
