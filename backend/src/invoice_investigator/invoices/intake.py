"""Session-scoped HTTP operations for invoice intake."""

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import AuditEvent, DemoSession, InvoiceRecord, Job


class IntakeError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


MAX_SIZE = 5 * 1024**2


def enqueue(db: Session, sid: str, filename: str, content: bytes, sample_id=None) -> InvoiceRecord:
    if len(content) > MAX_SIZE:
        raise IntakeError(413, "Maximum file size is 5 MiB.")
    suffix = Path(filename).suffix.lower()
    xml = content.removeprefix(b"\xef\xbb\xbf").lstrip()
    if not (
        (suffix == ".pdf" and content.startswith(b"%PDF-"))
        or (suffix == ".xml" and xml.startswith(b"<"))
    ):
        raise IntakeError(415, "Choose a PDF or XML invoice with a matching file extension.")
    db.execute(select(DemoSession.id).filter_by(id=sid).with_for_update())
    count = db.execute(
        select(func.count()).select_from(InvoiceRecord).filter_by(session_id=sid)
    ).scalar_one()
    if count >= 20:
        raise IntakeError(429, "Session limit reached (20 invoices).")
    row = InvoiceRecord(
        session_id=sid, filename=filename, content=content, sample_id=sample_id, job=Job()
    )
    row.history.append(
        AuditEvent(actor="reviewer", action="submitted", details={"filename": filename})
    )
    db.add(row)
    db.flush()
    return row
