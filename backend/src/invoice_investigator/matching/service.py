"""Exact three-way matching against approved demo procurement records."""

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import InvoiceLine, InvoiceRecord, PurchaseOrder
from ..invoices.schemas import InvoiceData
from .rules import compare, review
from .schemas import MatchingResult


def match_invoice(db: Session, invoice: InvoiceRecord, data: InvoiceData) -> MatchingResult:
    # Serialize same-order matches so concurrent jobs cannot spend the same quantity.
    order = db.scalar(
        select(PurchaseOrder)
        .where(
            PurchaseOrder.number == data.po_number,
            PurchaseOrder.supplier_id == invoice.supplier_id,
            PurchaseOrder.status == "approved",
        )
        .with_for_update()
    )
    if not order or order.currency != data.currency:
        reason = (
            "No approved order for this supplier and reference."
            if not order
            else "Check the invoice and order currencies."
        )
        return MatchingResult(
            status="review", po_number=data.po_number, receipt_ids=[], issues=[review(reason)]
        )
    history = db.execute(
        select(InvoiceLine.po_line_number, InvoiceLine.quantity)
        .join(InvoiceRecord)
        .where(
            InvoiceRecord.session_id == invoice.session_id,
            InvoiceRecord.po_number == order.number,
            InvoiceRecord.id != invoice.id,
            InvoiceRecord.validation_status == "matched",
        )
    )
    billed: dict[str, Decimal] = defaultdict(Decimal)
    for number, quantity in history:
        if number and quantity:
            billed[number] += quantity
    return compare(data, order, billed, invoice.warnings)
