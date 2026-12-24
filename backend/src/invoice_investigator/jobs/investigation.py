"""Run model calls outside the transaction and never replay an uncertain paid call."""

import logging
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..db.models import DemoSession, InvestigationRecord, InvoiceRecord
from ..db.session import engine, now
from ..investigation.agent import investigate
from ..investigation.evidence import snapshot
from ..investigation.schemas import Findings

log = logging.getLogger(__name__)


def claim() -> str | None:
    with Session(engine()) as db, db.begin():
        job = db.scalar(
            select(InvestigationRecord)
            .join(InvoiceRecord)
            .join(DemoSession)
            .where(InvestigationRecord.status == "queued", DemoSession.expires_at > now())
            .order_by(InvestigationRecord.created_at)
            .limit(1)
            .with_for_update(of=InvestigationRecord, skip_locked=True)
        )
        if not job:
            return None
        job.status = "processing"
        job.started_at = now()
        return job.invoice_id


def expire_stalled(db: Session) -> None:
    db.execute(
        update(InvestigationRecord)
        .where(
            InvestigationRecord.status == "processing",
            InvestigationRecord.started_at < now() - timedelta(minutes=5),
        )
        .values(
            status="failed",
            finished_at=now(),
            error="Investigation timed out.",
        )
    )


def finish(invoice_id: str, result: Findings | None) -> None:
    with Session(engine()) as db, db.begin():
        job = db.scalar(
            select(InvestigationRecord)
            .join(InvoiceRecord)
            .join(DemoSession)
            .where(
                InvestigationRecord.invoice_id == invoice_id,
                InvestigationRecord.status == "processing",
                DemoSession.expires_at > now(),
            )
            .with_for_update(of=InvestigationRecord)
        )
        if job is None:
            return
        job.finished_at = now()
        if result is None:
            job.status = "failed"
            job.error = "Investigation unavailable. Review the evidence manually."
        else:
            job.status = "completed"
            job.result = result.model_dump()


def process_one() -> bool:
    key = claim()
    if key is None:
        return False
    try:
        with Session(engine()) as db:
            invoice = db.scalar(
                select(InvoiceRecord)
                .join(DemoSession)
                .where(InvoiceRecord.id == key, DemoSession.expires_at > now())
            )
            if invoice is None:
                return True
            facts, evidence = snapshot(db, invoice)
        result = investigate(facts, evidence)
    except Exception as exc:  # noqa: BLE001 - contain failures at the worker boundary
        # Never log provider responses, document contents or credentials.
        log.warning("Investigation failed: %s", type(exc).__name__)
        result = None
    finish(key, result)
    return True
