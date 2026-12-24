"""Short database leases keep model calls outside of transactions."""

import logging
import time
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import investigation_jobs
from .db import DemoSession, InvoiceLine, InvoiceRecord, Job, Supplier, engine, now
from .extraction import ExtractionError, TransientExtractionError, extract, validate_invoice
from .matching import match_invoice
from .schemas import InvoiceData

MAX_ATTEMPTS = 3
LEASE = timedelta(minutes=5)
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Work:
    invoice_id: str
    attempt: int
    content: bytes
    filename: str


def cleanup() -> None:
    with Session(engine()) as db, db.begin():
        investigation_jobs.expire_stalled(db)
        db.execute(delete(DemoSession).where(DemoSession.expires_at <= now()))


def claim() -> Work | None:
    with Session(engine()) as db, db.begin():
        row = db.execute(
            select(Job, InvoiceRecord.content, InvoiceRecord.filename)
            .join(InvoiceRecord, Job.invoice_id == InvoiceRecord.id)
            .join(DemoSession)
            .where(
                DemoSession.expires_at > now(),
                Job.status.in_(("queued", "processing")),
                Job.available_at <= now(),
            )
            .order_by(Job.available_at)
            .limit(1)
            .with_for_update(of=Job, skip_locked=True)
        ).first()
        if row is None:
            return None
        job, content, filename = row
        if job.attempts >= MAX_ATTEMPTS:
            job.status = "failed"
            job.error = "Processing timed out. Please resubmit the invoice."
            return None
        job.attempts += 1
        job.status = "processing"
        job.available_at = now() + LEASE
        return Work(job.invoice_id, job.attempts, content, filename)


def normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def identify_supplier(db: Session, data: InvoiceData) -> str | None:
    if not data.supplier_name and not data.supplier_vat_id:
        return None
    # A name alone is useful in this small demo, but ambiguity must remain visible.
    matches = []
    for supplier in db.scalars(select(Supplier)):
        if data.supplier_vat_id and supplier.vat_id:
            if normalize(data.supplier_vat_id) == normalize(supplier.vat_id):
                return supplier.id
        elif data.supplier_name and normalize(supplier.name) == normalize(data.supplier_name):
            matches.append(supplier.id)
    return matches[0] if len(matches) == 1 else None


def number(value: str | None) -> Decimal | None:
    return Decimal(value) if value is not None else None


def save_result(db: Session, invoice: InvoiceRecord, data: InvoiceData) -> None:
    invoice.extracted = data.model_dump()
    invoice.invoice_number = data.invoice_number
    invoice.invoice_date = date.fromisoformat(data.invoice_date) if data.invoice_date else None
    invoice.payment_due_date = (
        date.fromisoformat(data.payment_due_date) if data.payment_due_date else None
    )
    invoice.currency = data.currency
    invoice.net_total = number(data.net_total)
    invoice.vat_total = number(data.vat_total)
    invoice.gross_total = number(data.gross_total)
    invoice.po_number = data.po_number
    invoice.supplier_id = identify_supplier(db, data)
    warnings = validate_invoice(data)
    if not invoice.supplier_id:
        warnings.append("No unique matching supplier in demo records.")
    invoice.warnings = warnings
    result = match_invoice(db, invoice, data)
    invoice.matching = result.model_dump()
    invoice.validation_status = result.status
    for position, line in enumerate(data.lines, 1):
        db.add(
            InvoiceLine(
                invoice_id=invoice.id,
                position=position,
                description=line.description,
                po_line_number=line.po_line_number,
                unit=line.unit,
                quantity=number(line.quantity),
                unit_price=number(line.unit_price),
                net_amount=number(line.net_amount),
                vat_rate=number(line.vat_rate),
            )
        )


def finish(work: Work, data: InvoiceData | None = None, error: str | None = None, retry=False):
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
        elif retry and work.attempt < MAX_ATTEMPTS:
            record.job.status = "queued"
            record.job.available_at = now() + timedelta(seconds=10 * work.attempt)
        else:
            record.job.status = "failed"
            record.job.error = error


def process_one() -> bool:
    work = claim()
    if work is None:
        return False
    try:
        data = extract(work.content, work.filename)
        finish(work, data=data)
    except TransientExtractionError as exc:
        finish(work, error=str(exc), retry=True)
    except ExtractionError as exc:
        finish(work, error=str(exc))
    except Exception as exc:  # noqa: BLE001 - isolate jobs and never expose document data
        log.error("Failed job %s: %s", work.invoice_id, type(exc).__name__)
        finish(work, error="Invoice processing failed.")
    return True


def run() -> None:
    metrics = logging.getLogger("invoice_investigator.investigator")
    metrics.setLevel(logging.INFO)
    metrics.addHandler(logging.StreamHandler())
    metrics.propagate = False
    next_cleanup = 0.0
    while True:
        try:
            if time.monotonic() >= next_cleanup:
                cleanup()
                next_cleanup = time.monotonic() + 30
            processed = process_one()
            if not investigation_jobs.process_one() and not processed:
                time.sleep(1)
        except SQLAlchemyError:
            log.error("Database operation failed. Retrying shortly.")
            time.sleep(5)


if __name__ == "__main__":
    run()
