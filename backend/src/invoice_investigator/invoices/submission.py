"""Create a V1 invoice and queue its initial work in the caller's transaction."""

from sqlalchemy.orm import Session

from ..db.session import new_id
from ..db.v1.models import AuditEvent, Invoice, ProcessingJob
from .catalogue import Sample


def submit(db: Session, session_id: str, sample: Sample) -> str:
    invoice_id = new_id()
    db.add(
        Invoice(
            id=invoice_id,
            session_id=session_id,
            file_name=sample.file_name,
            file_path=sample.file_path,
        )
    )
    db.flush()
    db.add_all(
        [
            ProcessingJob(invoice_id=invoice_id),
            AuditEvent(invoice_id=invoice_id, event_type="submitted"),
        ]
    )
    return invoice_id
