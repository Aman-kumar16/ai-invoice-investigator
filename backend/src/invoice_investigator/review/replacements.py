"""Preserve the original while its replacement is being processed."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import AuditEvent, InvoiceRecord
from ..invoices.intake import enqueue
from .service import require_exception


def submit_replacement(
    db: Session, original: InvoiceRecord, name: str, content: bytes
) -> InvoiceRecord:
    require_exception(original)
    replacement = enqueue(db, original.session_id, name, content)
    replacement.replaces = original.id
    original.replaced_by = replacement.id
    original.history.append(
        AuditEvent(
            actor="reviewer", action="replacement_submitted", details={"invoice": replacement.id}
        )
    )
    db.flush()
    return replacement


def finish_replacement(db: Session, replacement: InvoiceRecord) -> None:
    if not replacement.replaces:
        return
    original = db.scalar(
        select(InvoiceRecord)
        .where(
            InvoiceRecord.id == replacement.replaces,
            InvoiceRecord.session_id == replacement.session_id,
            InvoiceRecord.replaced_by == replacement.id,
        )
        .with_for_update(of=InvoiceRecord)
    )
    if original is None:
        return
    if replacement.job.status == "completed":
        original.decision = "superseded"
        original.recipient = None
        action = "superseded"
    else:
        original.replaced_by = None
        action = "replacement_failed"
    original.history.append(
        AuditEvent(actor="system", action=action, details={"invoice": replacement.id})
    )
