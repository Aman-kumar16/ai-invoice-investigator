"""Short database leases keep model calls outside of transactions."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import AuditEvent, DemoSession, InvoiceRecord, Job
from ..db.session import engine, now
from ..extraction import ExtractionError, TransientExtractionError, extract
from ..extraction.errors import ExtractionDeferred
from ..invoices.processing import save_result
from ..invoices.schemas import InvoiceData
from ..review.replacements import finish_replacement

MAX_ATTEMPTS = 3
LEASE = timedelta(minutes=5)
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Work:
    invoice_id: str
    attempt: int
    content: bytes
    filename: str


def claim() -> Work | None:
    with Session(engine()) as db, db.begin():
        row = db.execute(
            select(Job, InvoiceRecord.content, InvoiceRecord.filename, DemoSession)
            .join(InvoiceRecord, Job.invoice_id == InvoiceRecord.id)
            .join(DemoSession)
            .where(
                DemoSession.expires_at > now(),
                Job.status.in_(("queued", "processing")),
                Job.available_at <= now(),
            )
            .order_by(
                DemoSession.last_served_at.asc().nulls_first(),
                InvoiceRecord.created_at,
                Job.invoice_id,
            )
            .limit(1)
            .with_for_update(of=(DemoSession, Job), skip_locked=True)
        ).first()
        if row is None:
            return None
        job, content, filename, session = row
        # Claiming the job and recording its session's turn must be atomic.
        session.last_served_at = now()
        if job.attempts >= MAX_ATTEMPTS:
            job.status = "failed"
            job.error = "Processing timed out. Please resubmit the invoice."
            expired = db.get(InvoiceRecord, job.invoice_id)
            if expired:
                record_outcome(db, expired)
            return None
        job.attempts += 1
        db.add(
            AuditEvent(
                invoice_id=job.invoice_id,
                actor="system",
                action="processing",
                details={"attempt": job.attempts},
            )
        )
        job.status = "processing"
        job.available_at = now() + LEASE
        return Work(job.invoice_id, job.attempts, content, filename)


def finish(
    work: Work,
    data: InvoiceData | None = None,
    error: str | None = None,
    retry=False,
    *,
    retry_at: datetime | None = None,
):
    with Session(engine()) as db, db.begin():
        # A deleted session or superseded lease invalidates a late model response.
        record = db.scalar(
            select(InvoiceRecord)
            .join(DemoSession)
            .where(InvoiceRecord.id == work.invoice_id, DemoSession.expires_at > now())
            .with_for_update()
        )
        if (
            record is None
            or record.job.status != "processing"
            or record.job.attempts != work.attempt
        ):
            return
        if data is not None:
            save_result(db, record, data)
            record.job.status = "completed"
        elif retry_at is not None:
            record.job.status = "queued"
            record.job.available_at = retry_at
            # Deferral occurs before the provider call and spends no extraction attempt.
            record.job.attempts -= 1
        elif retry and work.attempt < MAX_ATTEMPTS:
            record.job.status = "queued"
            record.job.available_at = now() + timedelta(seconds=10 * work.attempt)
        else:
            record.job.status = "failed"
            record.job.error = error
        record_outcome(db, record)


def record_outcome(db: Session, record: InvoiceRecord) -> None:
    record.history.append(
        AuditEvent(
            actor="system",
            action=record.job.status,
            details={
                "matching": record.matching,
                "error": record.job.error,
                "replaces": record.replaces,
            },
        )
    )
    if record.job.status in ("completed", "failed"):
        finish_replacement(db, record)


def process_one() -> bool:
    work = claim()
    if work is None:
        return False
    try:
        data = extract(work.content, work.filename)
        finish(work, data=data)
    except ExtractionDeferred as exc:
        finish(work, retry_at=exc.retry_at)
    except TransientExtractionError as exc:
        finish(work, error=str(exc), retry=True)
    except ExtractionError as exc:
        finish(work, error=str(exc))
    except Exception as exc:  # noqa: BLE001 - isolate jobs and never expose document data
        log.error("Failed job %s: %s", work.invoice_id, type(exc).__name__)
        finish(work, error="Invoice processing failed.")
    return True
