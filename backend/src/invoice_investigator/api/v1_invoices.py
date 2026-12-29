"""V1 invoice submission and persisted results."""

import json
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Text, cast, select

from ..db.v1.models import AuditEvent, Investigation, Invoice, ProcessingJob
from ..db.v1.states import ApprovalStatus, JobStatus, JobType, ValidationStatus
from ..extraction.errors import ExtractionError
from ..infrastructure import storage
from ..investigation import workflow as investigation_workflow
from ..investigation.result import InvestigationView
from ..invoices import catalogue, queries, submission
from ..jobs import queue
from ..review import decisions
from .dependencies import Database
from .v1_sessions import InvoiceSession

router = APIRouter(prefix="/api/v1", tags=["Invoices"])


class SubmitRequest(BaseModel):
    sample_id: str


class SubmissionResponse(BaseModel):
    invoice_id: str


class DecisionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    action: decisions.Action
    reason: str | None = Field(default=None, max_length=4000)


class DecisionResponse(BaseModel):
    invoice_id: str
    approval_status: ApprovalStatus


class RegisterEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    invoice_number: str | None
    supplier_name: str | None
    gross_amount: Decimal | None
    currency: str | None
    validation_status: ValidationStatus
    approval_status: ApprovalStatus
    created_at: datetime
    processing_status: JobStatus | None = None


class LineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    purchase_order_line_id: str | None
    po_line_reference: str | None
    item_name: str | None
    quantity: Decimal | None
    unit_of_measure: str | None
    unit_price: Decimal | None
    net_amount: Decimal | None
    vat_rate: Decimal | None


class ChargeResponse(BaseModel):
    description: str
    amount: Decimal


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    job_type: JobType
    status: JobStatus
    attempts: int
    available_at: datetime
    error: str | None


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    event_type: str
    details: dict
    created_at: datetime


class ReviewResponse(BaseModel):
    can_investigate: bool
    approval_reason_required: bool
    approval_block_reason: str | None


class InvoiceDetail(RegisterEntry):
    po_number: str | None
    purchase_order_id: str | None
    supplier_id: str | None
    supplier_vat_id: str | None
    invoice_date: date | None
    due_date: date | None
    net_amount: Decimal | None
    tax_amount: Decimal | None
    file_name: str
    additional_charges: list[ChargeResponse]
    validation_results: list[dict] | None
    lines: list[LineResponse]
    job: JobResponse | None
    investigation: InvestigationView | None
    audit_events: list[AuditEventResponse]
    review: ReviewResponse


def review_view(
    db: Database,
    invoice: Invoice,
    job: ProcessingJob | None,
    investigation: Investigation | None,
) -> ReviewResponse:
    approval_block_reason = None
    try:
        decisions.require_approval(db, invoice, investigation)
    except decisions.DecisionConflict as exc:
        approval_block_reason = str(exc)
    can_investigate = True
    try:
        investigation_workflow.require_investigation(invoice, job, investigation is not None)
    except investigation_workflow.InvestigationConflict:
        can_investigate = False
    return ReviewResponse(
        can_investigate=can_investigate,
        approval_reason_required=invoice.validation_status == ValidationStatus.EXCEPTION,
        approval_block_reason=approval_block_reason,
    )


def require_invoice(db: Database, sid: str, invoice_id: str) -> Invoice:
    invoice = queries.find_invoice(db, sid, invoice_id)
    if invoice is None:
        raise HTTPException(404, "Invoice not found.")
    return invoice


def require_sample(sample_id: str) -> catalogue.Sample:
    try:
        sample = catalogue.find_sample(sample_id)
    except (OSError, ValueError):
        raise HTTPException(503, "Invoice catalogue unavailable.") from None
    if sample is None:
        raise HTTPException(404, "Invoice sample not found.")
    return sample


def pdf_response(key: str) -> Response:
    try:
        pdf = storage.read_pdf(key)
    except ExtractionError:
        raise HTTPException(503, "Invoice PDF unavailable.") from None
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/invoice-samples", response_model=list[catalogue.SampleInfo])
def invoice_samples():
    try:
        return catalogue.samples()
    except (OSError, ValueError):
        raise HTTPException(503, "Invoice catalogue unavailable.") from None


@router.get(
    "/invoice-samples/{sample_id}",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def preview(sample_id: str) -> Response:
    return pdf_response(require_sample(sample_id).file_path)


@router.post("/invoices", status_code=202)
def post_invoice(request: SubmitRequest, db: Database, sid: InvoiceSession) -> SubmissionResponse:
    return SubmissionResponse(
        invoice_id=submission.submit(db, sid, require_sample(request.sample_id))
    )


@router.get("/invoices")
def list_invoices(db: Database, sid: InvoiceSession) -> list[RegisterEntry]:
    return [
        RegisterEntry.model_validate(invoice).model_copy(update={"processing_status": job.status})
        for invoice, job in queries.register(db, sid)
    ]


@router.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: str, db: Database, sid: InvoiceSession) -> InvoiceDetail:
    invoice = require_invoice(db, sid, invoice_id)
    job = db.get(ProcessingJob, invoice.id)
    investigation = db.scalar(select(Investigation).where(Investigation.invoice_id == invoice.id))
    # Read JSON numeric values as Decimal without a binary floating-point conversion.
    charges = db.scalar(
        select(cast(Invoice.additional_charges, Text)).where(Invoice.id == invoice.id)
    )
    return InvoiceDetail.model_validate(
        {
            **RegisterEntry.model_validate(invoice).model_dump(),
            **{
                field: getattr(invoice, field)
                for field in (
                    "po_number",
                    "purchase_order_id",
                    "supplier_id",
                    "supplier_vat_id",
                    "invoice_date",
                    "due_date",
                    "net_amount",
                    "tax_amount",
                    "file_name",
                    "validation_results",
                )
            },
            "processing_status": job.status if job else None,
            "additional_charges": json.loads(charges or "[]", parse_float=Decimal),
            "lines": queries.lines(db, invoice.id),
            "job": job,
            "review": review_view(db, invoice, job, investigation),
            "audit_events": db.scalars(
                select(AuditEvent)
                .where(AuditEvent.invoice_id == invoice.id)
                .order_by(AuditEvent.created_at, AuditEvent.id)
            ).all(),
            "investigation": InvestigationView.from_record(investigation)
            if investigation
            else None,
        }
    )


@router.get(
    "/invoices/{invoice_id}/document",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def document(invoice_id: str, db: Database, sid: InvoiceSession) -> Response:
    return pdf_response(require_invoice(db, sid, invoice_id).file_path)


@router.post("/invoices/{invoice_id}/retry", status_code=202)
def retry(invoice_id: str, db: Database, sid: InvoiceSession) -> SubmissionResponse:
    invoice = require_invoice(db, sid, invoice_id)
    if not queue.retry(db, invoice):
        raise HTTPException(409, "Only a failed job can be retried.")
    return SubmissionResponse(invoice_id=invoice.id)


@router.post("/invoices/{invoice_id}/decision")
def decision(
    invoice_id: str, request: DecisionRequest, db: Database, sid: InvoiceSession
) -> DecisionResponse:
    invoice = require_invoice(db, sid, invoice_id)
    try:
        decisions.decide(db, invoice, request.action, request.reason)
    except decisions.DecisionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return DecisionResponse(invoice_id=invoice.id, approval_status=invoice.approval_status)


@router.post("/invoices/{invoice_id}/investigate", status_code=202)
def investigate(invoice_id: str, db: Database, sid: InvoiceSession) -> SubmissionResponse:
    invoice = require_invoice(db, sid, invoice_id)
    try:
        investigation_workflow.start(db, invoice)
    except investigation_workflow.InvestigationConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return SubmissionResponse(invoice_id=invoice.id)
