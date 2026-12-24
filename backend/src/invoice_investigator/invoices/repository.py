"""Session-scoped invoice queries."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import InvoiceRecord


def list_for_session(db: Session, sid: str):
    return db.scalars(
        select(InvoiceRecord)
        .where(InvoiceRecord.session_id == sid)
        .order_by(InvoiceRecord.created_at.desc())
    )


def find_for_session(
    db: Session, sid: str, invoice_id: UUID, *, lock: bool = False
) -> InvoiceRecord | None:
    query = select(InvoiceRecord).where(
        InvoiceRecord.id == str(invoice_id), InvoiceRecord.session_id == sid
    )
    if lock:
        query = query.with_for_update(of=InvoiceRecord)
    return db.scalar(query)
