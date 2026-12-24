"""Review transitions run inside the caller's locked invoice transaction."""

from sqlalchemy.orm import Session

from ..db.models import AuditEvent, InvoiceRecord
from ..invoices.schemas import InvoiceData
from ..matching.service import match_invoice
from ..matching.updates import available_update
from .schemas import Review, ReviewRequest


class Conflict(ValueError):
    """The invoice state no longer permits this action."""


def describe(row: InvoiceRecord) -> Review:
    resolution = None
    if row.validation_status in ("hold", "review"):
        if row.decision in ("rejected", "superseded"):
            resolution = "resolved"
        else:
            resolution = "awaiting_action" if row.recipient or row.replaced_by else "open"
    elif row.validation_status == "matched" and any(
        event.action in ("revalidate", "apply_update") for event in row.history
    ):
        resolution = "resolved"
    return Review.model_validate(
        {
            "decision": row.decision,
            "resolution": resolution,
            "recipient": row.recipient,
            "available_update": available_update(row)
            if row.decision == "pending" and not row.replaced_by
            else None,
            "replaces": row.replaces,
            "replaced_by": row.replaced_by,
            "history": row.history,
        }
    )


def require_pending(row: InvoiceRecord) -> None:
    if row.job.status != "completed" or row.decision != "pending" or row.replaced_by:
        raise Conflict("This invoice is no longer available for review.")
    if row.investigation and row.investigation.status in ("queued", "processing"):
        raise Conflict("Wait for the investigation to finish.")


def require_exception(row: InvoiceRecord) -> None:
    require_pending(row)
    if row.validation_status not in ("hold", "review"):
        raise Conflict("An unresolved exception is required.")


def review(db: Session, row: InvoiceRecord, request: ReviewRequest) -> None:
    action = request.action
    if row.job.status != "completed":
        raise Conflict("Processing must complete before review.")
    details: dict[str, object] = {}
    if action in ("approve", "reject"):
        require_pending(row)
        if action == "approve" and row.validation_status != "matched":
            raise Conflict("Only matched invoices can be approved.")
        row.decision = "approved" if action == "approve" else "rejected"
        row.recipient = None
        details["decision"] = row.decision
    elif action == "escalate":
        require_exception(row)
        row.recipient = request.recipient
        details["recipient"] = row.recipient
    elif action in ("apply_update", "revalidate"):
        require_exception(row)
        if action == "apply_update":
            update = available_update(row)
            if not update or update != row.recipient:
                raise Conflict("Escalate to the responsible team before applying a demo update.")
            row.demo_update = update
            row.recipient = None
            details["update"] = update
        result = match_invoice(db, row, InvoiceData.model_validate(row.extracted))
        details.update(previous=row.matching, matching=result.model_dump())
        row.validation_status = result.status
        row.matching = result.model_dump()
        if result.status == "matched":
            row.recipient = None
    row.history.append(
        AuditEvent(actor="reviewer", action=action, note=request.note, details=details)
    )
    db.flush()
