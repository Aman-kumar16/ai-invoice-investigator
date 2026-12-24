"""Session-scoped HTTP operations for invoice intake."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, UploadFile

from ..db.models import AuditEvent, InvestigationRecord, InvoiceRecord
from ..invoices.intake import MAX_SIZE, IntakeError, enqueue
from ..invoices.repository import find_for_session, list_for_session
from ..review.replacements import submit_replacement
from ..review.schemas import ReviewRequest
from ..review.service import Conflict, review
from ..samples import SAMPLES, sample_directory
from .dependencies import Database, SessionId
from .responses import Invoice, view

api = APIRouter(prefix="/api/v1")


def _invoice(
    db: Database, sid: SessionId, invoice_id: UUID, *, lock: bool = False
) -> InvoiceRecord:
    row = find_for_session(db, sid, invoice_id, lock=lock)
    if row is None:
        raise HTTPException(404, "Invoice not found.")
    return row


def _submit(
    db: Database, sid: SessionId, filename: str, content: bytes, sample_id: str | None = None
) -> Invoice:
    try:
        return view(enqueue(db, sid, filename, content, sample_id))
    except IntakeError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@api.get("/invoices")
def list_invoices(db: Database, sid: SessionId) -> list[Invoice]:
    return [view(row) for row in list_for_session(db, sid)]


@api.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: UUID, db: Database, sid: SessionId) -> Invoice:
    return view(_invoice(db, sid, invoice_id))


@api.post("/invoices", status_code=202)
def upload(file: UploadFile, db: Database, sid: SessionId, replaces: UUID | None = None) -> Invoice:
    name = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
    if len(name) > 255 or not name.isprintable():
        raise HTTPException(400, "Invalid filename.")
    if replaces is None:
        return _submit(db, sid, name, file.file.read(MAX_SIZE + 1))
    original = _invoice(db, sid, replaces, lock=True)
    try:
        return view(submit_replacement(db, original, name, file.file.read(MAX_SIZE + 1)))
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except IntakeError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@api.post("/invoices/{invoice_id}/review")
def record_review(
    invoice_id: UUID, request: ReviewRequest, db: Database, sid: SessionId
) -> Invoice:
    row = _invoice(db, sid, invoice_id, lock=True)
    try:
        review(db, row, request)
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return view(row)


@api.post("/samples/{case_id}", status_code=202)
def sample(case_id: str, db: Database, sid: SessionId) -> Invoice:
    if case_id not in SAMPLES:
        raise HTTPException(404, "Sample not found.")
    directory = sample_directory()
    try:
        content = (directory / "invoice.pdf").read_bytes()
    except OSError:
        raise HTTPException(503, "Sample temporarily unavailable.") from None
    return _submit(db, sid, f"{case_id}.pdf", content, case_id)


@api.post("/invoices/{invoice_id}/investigate", status_code=202)
def investigate_invoice(invoice_id: UUID, db: Database, sid: SessionId) -> Invoice:
    row = _invoice(db, sid, invoice_id, lock=True)
    if (
        row.decision != "pending"
        or row.replaced_by
        or row.job.status != "completed"
        or row.validation_status != "hold"
    ):
        raise HTTPException(409, "Only held invoices can be investigated.")
    if row.investigation is None:
        row.investigation = InvestigationRecord()
        row.history.append(AuditEvent(actor="reviewer", action="investigation_requested"))
        db.flush()
    return view(row)
