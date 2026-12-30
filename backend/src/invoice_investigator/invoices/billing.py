"""Read quantities reserved by eligible invoices in the same session."""

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..db.v1.models import Invoice, InvoiceLine, PurchaseOrderLine
from ..db.v1.states import ApprovalStatus, ValidationStatus
from .units import PIECE_ALIASES


def reservations(db: Session, invoice: Invoice):
    return db.execute(
        select(
            InvoiceLine.purchase_order_line_id,
            InvoiceLine.quantity,
            Invoice.id,
            Invoice.invoice_number,
            Invoice.approval_status,
        )
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .join(PurchaseOrderLine, PurchaseOrderLine.id == InvoiceLine.purchase_order_line_id)
        .where(
            Invoice.session_id == invoice.session_id,
            Invoice.purchase_order_id == invoice.purchase_order_id,
            Invoice.id != invoice.id,
            InvoiceLine.quantity > 0,
            or_(
                InvoiceLine.unit_of_measure == PurchaseOrderLine.unit_of_measure,
                and_(
                    func.lower(func.trim(InvoiceLine.unit_of_measure)).in_(PIECE_ALIASES),
                    func.lower(func.trim(PurchaseOrderLine.unit_of_measure)).in_(PIECE_ALIASES),
                ),
            ),
            or_(
                Invoice.approval_status == ApprovalStatus.APPROVED,
                and_(
                    Invoice.approval_status == ApprovalStatus.PENDING,
                    Invoice.validation_status == ValidationStatus.MATCHED,
                ),
            ),
        )
        .order_by(Invoice.created_at, Invoice.id, InvoiceLine.id)
    ).all()
