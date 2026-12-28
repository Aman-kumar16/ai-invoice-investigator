"""Authorize and queue a single V1 investigation for an eligible invoice."""

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from ..db.session import now
from ..db.v1.models import AuditEvent, Investigation, Invoice, ProcessingJob, Session
from ..db.v1.states import ApprovalStatus, JobStatus, JobType, ValidationStatus


class InvestigationConflict(ValueError):
    pass


def start(db: DbSession, invoice: Invoice) -> None:
    job = db.scalar(
        select(ProcessingJob).where(ProcessingJob.invoice_id == invoice.id).with_for_update()
    )
    db.execute(select(Session.id).where(Session.id == invoice.session_id).with_for_update())
    db.refresh(invoice)
    if (
        invoice.approval_status != ApprovalStatus.PENDING
        or invoice.validation_status != ValidationStatus.EXCEPTION
    ):
        raise InvestigationConflict("Only pending invoice exceptions can be investigated.")
    if not job or job.job_type != JobType.INVOICE_PROCESSING or job.status != JobStatus.COMPLETED:
        raise InvestigationConflict(
            "Invoice processing must be complete and investigation can run once."
        )
    failed = {
        check.get("check")
        for check in invoice.validation_results or []
        if check.get("status") == "failed"
    }
    if not failed or failed == {"duplicate_invoice"}:
        raise InvestigationConflict("No eligible discrepancy to investigate.")
    if db.scalar(select(Investigation.id).where(Investigation.invoice_id == invoice.id)):
        raise InvestigationConflict("An investigation already exists for this invoice.")
    job.job_type = JobType.INVESTIGATION
    job.status = JobStatus.QUEUED
    job.attempts = 0
    job.available_at = now()
    job.error = None
    job.claim_token = None
    db.add_all(
        [
            Investigation(invoice_id=invoice.id),
            AuditEvent(invoice_id=invoice.id, event_type="investigation_requested"),
        ]
    )
