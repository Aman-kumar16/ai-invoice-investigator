"""Claim and finish V1 jobs in short PostgreSQL transactions."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from random import uniform

from sqlalchemy import select, text
from sqlalchemy.orm import Session as DbSession

from ..db.session import engine, new_id, now
from ..db.v1.models import AuditEvent, Investigation, Invoice, ProcessingJob, Session
from ..db.v1.states import ApprovalStatus, InvestigationStatus, JobStatus, JobType, ValidationStatus
from ..investigation.result import Result
from ..invoices.persist_validation import persist
from ..invoices.schemas import InvoiceData

MAX_ATTEMPTS = 4
LEASE = timedelta(minutes=5)


@dataclass(frozen=True)
class Claim:
    invoice_id: str
    token: str
    file_path: str
    job_type: JobType


def claim() -> Claim | None:
    with DbSession(engine()) as db, db.begin():
        # A misconfigured worker must fail explicitly instead of seeing an empty queue under RLS.
        db.execute(text("SET LOCAL row_security = off"))
        while True:
            row = db.execute(
                select(ProcessingJob, Invoice)
                .join(Invoice, Invoice.id == ProcessingJob.invoice_id)
                .join(Session, Session.id == Invoice.session_id)
                .where(
                    ProcessingJob.status.in_((JobStatus.QUEUED, JobStatus.PROCESSING)),
                    ProcessingJob.available_at <= now(),
                    Session.expires_at > now(),
                )
                .order_by(ProcessingJob.available_at, Invoice.created_at, Invoice.id)
                .limit(1)
                .with_for_update(of=ProcessingJob, skip_locked=True)
            ).first()
            if row is None:
                return None
            job, invoice = row
            if job.attempts >= MAX_ATTEMPTS:
                fail(db, job, invoice, "Invoice processing lease expired.")
                db.flush()
                continue
            token = new_id()
            job.status = JobStatus.PROCESSING
            job.attempts += 1
            job.available_at = now() + LEASE
            job.claim_token = token
            db.add(AuditEvent(invoice_id=invoice.id, event_type="processing_started"))
            return Claim(invoice.id, token, invoice.file_path, job.job_type)


def investigation_for(db: DbSession, invoice: Invoice) -> Investigation:
    return db.scalars(select(Investigation).where(Investigation.invoice_id == invoice.id)).one()


def fail(db: DbSession, job: ProcessingJob, invoice: Invoice, error: str) -> None:
    job.claim_token = None
    job.status = JobStatus.FAILED
    job.error = error
    if job.job_type == JobType.INVESTIGATION:
        investigation_for(db, invoice).status = InvestigationStatus.FAILED
    else:
        invoice.validation_status = ValidationStatus.FAILED
    db.add(
        AuditEvent(
            invoice_id=invoice.id,
            event_type="processing_failed",
            details={"job_type": job.job_type},
        )
    )


def finish(
    work: Claim,
    *,
    extraction: InvoiceData | None = None,
    investigation: Result | None = None,
    error: str | None = None,
    transient: bool = False,
    retry_at: datetime | None = None,
    deferred: bool = False,
) -> None:
    with DbSession(engine()) as db, db.begin():
        job = db.scalar(
            select(ProcessingJob)
            .where(
                ProcessingJob.invoice_id == work.invoice_id,
                ProcessingJob.job_type == work.job_type,
                ProcessingJob.status == JobStatus.PROCESSING,
                ProcessingJob.claim_token == work.token,
                ProcessingJob.available_at > now(),
            )
            .with_for_update()
        )
        if job is None:
            return
        invoice = db.get_one(Invoice, job.invoice_id)
        # The session lock serializes duplicate detection and billing reservations, even across POs.
        session = db.scalar(
            select(Session).where(Session.id == invoice.session_id).with_for_update()
        )
        if session is None or session.expires_at <= now() or job.available_at <= now():
            return
        db.refresh(invoice)
        job.claim_token = None
        if extraction is not None or investigation is not None:
            if work.job_type == JobType.INVOICE_PROCESSING and extraction is not None:
                persist(db, invoice, extraction)
                event = "validation_completed"
                status = invoice.validation_status.value
            elif work.job_type == JobType.INVESTIGATION and investigation is not None:
                row = investigation_for(db, invoice)
                investigation.persist(row)
                row.status = InvestigationStatus.COMPLETED
                if invoice.approval_status != ApprovalStatus.PENDING:
                    row.status = InvestigationStatus.RESOLVED
                    row.resolved_at = now()
                    decision = db.scalar(
                        select(AuditEvent)
                        .where(
                            AuditEvent.invoice_id == invoice.id,
                            AuditEvent.event_type.in_(("decision_approved", "decision_rejected")),
                        )
                        .order_by(AuditEvent.id.desc())
                        .limit(1)
                    )
                    row.resolution_notes = decision.details.get("reason") if decision else None
                event = "investigation_completed"
                status = row.status.value
            else:
                raise ValueError("Worker result does not match the claimed job stage.")
            job.status = JobStatus.COMPLETED
            job.error = None
            db.add(
                AuditEvent(
                    invoice_id=invoice.id,
                    event_type=event,
                    details={"status": status},
                )
            )
        elif deferred or (transient and job.attempts < MAX_ATTEMPTS):
            job.status = JobStatus.QUEUED
            if deferred:
                job.attempts -= 1
                job.available_at = max(now(), retry_at or now())
            else:
                delay = timedelta(seconds=5 * 2 ** (job.attempts - 1) + uniform(0, 3))
                instant = now() + delay
                job.available_at = max(instant, retry_at or instant)
        else:
            fail(db, job, invoice, error or "Invoice processing failed.")


def retry(db: DbSession, invoice: Invoice) -> bool:
    job = db.scalar(
        select(ProcessingJob)
        .where(
            ProcessingJob.invoice_id == invoice.id,
            ProcessingJob.status == JobStatus.FAILED,
        )
        .with_for_update()
    )
    if job is None:
        return False
    job.status = JobStatus.QUEUED
    job.attempts = 0
    job.available_at = now()
    job.error = None
    job.claim_token = None
    if job.job_type == JobType.INVESTIGATION:
        investigation_for(db, invoice).status = InvestigationStatus.PENDING
    else:
        invoice.validation_status = ValidationStatus.PENDING
    db.add(
        AuditEvent(
            invoice_id=invoice.id,
            event_type="processing_retried",
            details={"job_type": job.job_type},
        )
    )
    return True
