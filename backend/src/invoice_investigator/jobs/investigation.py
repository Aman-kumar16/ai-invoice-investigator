"""Run model calls outside the transaction and never replay an uncertain paid call."""

import logging
from datetime import datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from ..db.models import AuditEvent, DemoSession, InvestigationRecord, InvoiceRecord
from ..db.session import engine, now
from ..infrastructure.gemini_budget import GeminiLimitReached, GeminiMinuteLimit
from ..investigation.agent import investigate
from ..investigation.evidence import snapshot
from ..investigation.local import local_findings
from ..investigation.schemas import Findings
from ..matching.schemas import MatchingResult

log = logging.getLogger(__name__)


def claim() -> str | None:
    with Session(engine()) as db, db.begin():
        row = db.execute(
            select(InvestigationRecord, DemoSession)
            .join(InvoiceRecord, InvestigationRecord.invoice_id == InvoiceRecord.id)
            .join(DemoSession, InvoiceRecord.session_id == DemoSession.id)
            .where(
                InvestigationRecord.status == "queued",
                DemoSession.expires_at > now(),
                or_(
                    InvestigationRecord.available_at.is_(None),
                    InvestigationRecord.available_at <= now(),
                ),
            )
            .order_by(
                DemoSession.last_served_at.asc().nulls_first(),
                InvestigationRecord.created_at,
                InvestigationRecord.invoice_id,
            )
            .limit(1)
            .with_for_update(of=(DemoSession, InvestigationRecord), skip_locked=True)
        ).first()
        if row is None:
            return None
        job, session = row
        session.last_served_at = now()
        job.status = "processing"
        job.started_at = now()
        db.add(
            AuditEvent(invoice_id=job.invoice_id, actor="system", action="investigation_started")
        )
        return job.invoice_id


def expire_stalled(db: Session) -> None:
    expired = db.scalars(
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
        .returning(InvestigationRecord.invoice_id)
    )
    for key in expired:
        db.add(AuditEvent(invoice_id=key, actor="system", action="investigation_timed_out"))


def finish(
    invoice_id: str,
    result: Findings | None,
    *,
    limit_message: str | None = None,
    retry_at: datetime | None = None,
) -> None:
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
        if retry_at is not None:
            job.status = "queued"
            job.started_at = None
            job.available_at = retry_at
        elif result is None:
            job.finished_at = now()
            job.status = "failed"
            job.error = limit_message or "Investigation unavailable. Review the evidence manually."
        else:
            job.finished_at = now()
            job.status = "completed"
            job.result = result.model_dump()
        db.add(
            AuditEvent(
                invoice_id=job.invoice_id, actor="system", action="investigation_" + job.status
            )
        )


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
            match = MatchingResult.model_validate(invoice.matching)
            if match.investigation_mode == "local":
                result = local_findings(invoice, match)
            else:
                facts, evidence = snapshot(db, invoice)
        # Release the database connection before waiting for a model response.
        if match.investigation_mode == "gemini":
            result = investigate(facts, evidence)
    except GeminiMinuteLimit as exc:
        finish(key, None, retry_at=exc.retry_at)
        return True
    except GeminiLimitReached as exc:
        finish(key, None, limit_message=str(exc))
        return True
    except Exception as exc:  # noqa: BLE001 - contain failures at the worker boundary
        # Never log provider responses, document contents or credentials.
        log.warning("Investigation failed: %s", type(exc).__name__)
        result = None
    finish(key, result)
    return True
