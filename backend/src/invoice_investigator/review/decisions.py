"""V1 human review and approval eligibility."""

from collections import defaultdict
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from ..db.session import now
from ..db.v1.models import (
    AuditEvent,
    Investigation,
    Invoice,
    InvoiceLine,
    PurchaseOrderLine,
    Session,
)
from ..db.v1.states import ApprovalStatus, InvestigationStatus, ValidationStatus
from ..invoices.billing import reservations


class Action(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    ESCALATE = "escalate"


class DecisionConflict(ValueError):
    pass


def check_billing(db: DbSession, invoice: Invoice) -> None:
    if not invoice.purchase_order_id:
        raise DecisionConflict("Approval requires a verified purchase order.")
    quantities: dict[str, Decimal] = defaultdict(Decimal)
    lines = db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id)).all()
    if not lines:
        raise DecisionConflict("Approval requires verified invoice lines.")
    for line in lines:
        if not line.purchase_order_line_id or line.quantity is None or line.quantity <= 0:
            raise DecisionConflict("Approval requires verified quantities on every invoice line.")
        quantities[line.purchase_order_line_id] += line.quantity
    for line_id, quantity, *_ in reservations(db, invoice):
        if line_id in quantities and quantity is not None:
            quantities[line_id] += quantity
    for line_id, total in quantities.items():
        po_line = db.get_one(PurchaseOrderLine, line_id)
        received = sum(receipt.received_quantity for receipt in po_line.receipts)
        if total > min(po_line.quantity, received):
            raise DecisionConflict("Cumulative billing exceeds ordered or received quantity.")


def require_approval(db: DbSession, invoice: Invoice, investigation: Investigation | None) -> None:
    if invoice.approval_status != ApprovalStatus.PENDING:
        raise DecisionConflict("This invoice already has a final decision.")
    if invoice.validation_status == ValidationStatus.EXCEPTION:
        failed = {
            check.get("check")
            for check in invoice.validation_results or []
            if check.get("status") == "failed"
        }
        if not failed or not failed <= {"unit_price", "unexpected_charges"}:
            raise DecisionConflict("This invoice has an exception that blocks approval.")
        if not investigation or investigation.status != InvestigationStatus.COMPLETED:
            raise DecisionConflict("Complete the investigation before approving this exception.")
    elif invoice.validation_status != ValidationStatus.MATCHED:
        raise DecisionConflict("Invoice validation must complete before approval.")
    check_billing(db, invoice)


def decide(db: DbSession, invoice: Invoice, action: Action, reason: str | None) -> None:
    # Same lock as validation completion. Refresh reads made before waiting for it.
    db.execute(select(Session.id).where(Session.id == invoice.session_id).with_for_update())
    db.refresh(invoice)
    if invoice.approval_status != ApprovalStatus.PENDING:
        raise DecisionConflict("This invoice already has a final decision.")
    investigation = db.scalar(select(Investigation).where(Investigation.invoice_id == invoice.id))
    if not reason and (
        action != Action.APPROVE or invoice.validation_status == ValidationStatus.EXCEPTION
    ):
        raise DecisionConflict("A reason is required for this decision.")
    if action == Action.APPROVE:
        require_approval(db, invoice, investigation)
        invoice.approval_status = ApprovalStatus.APPROVED
        event = "decision_approved"
    elif action == Action.REJECT:
        invoice.approval_status = ApprovalStatus.REJECTED
        event = "decision_rejected"
    else:
        event = "decision_escalated"
    if (
        action != Action.ESCALATE
        and investigation
        and investigation.status == InvestigationStatus.COMPLETED
    ):
        investigation.status = InvestigationStatus.RESOLVED
        investigation.resolved_at = now()
        investigation.resolution_notes = reason
    db.add(AuditEvent(invoice_id=invoice.id, event_type=event, details={"reason": reason}))
