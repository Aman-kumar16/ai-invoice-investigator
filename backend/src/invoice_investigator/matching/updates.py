"""Simulated external responses for the two synthetic procurement scenarios."""

from datetime import date
from decimal import Decimal
from typing import Literal

from ..db.models import InvoiceRecord, OrderLine, PurchaseOrder, Receipt
from .schemas import MatchingResult

DemoUpdate = Literal["procurement", "receiving"]


def available_update(invoice: InvoiceRecord) -> DemoUpdate | None:
    if (
        invoice.demo_update is not None
        or invoice.validation_status != "hold"
        or not invoice.matching
        or invoice.supplier_id != "SUP-001"
    ):
        return None
    match = MatchingResult.model_validate(invoice.matching)
    issues = {issue.kind for issue in match.issues if issue.line_number == "1"}
    if (
        invoice.sample_id == "DEV-PRICE-A"
        and invoice.po_number == "PO-001"
        and "price_mismatch" in issues
    ):
        return "procurement"
    if invoice.po_number == "PO-002" and "missing_receipt" in issues:
        return "receiving"
    return None


def order_snapshot(order: PurchaseOrder, update: str | None) -> PurchaseOrder:
    """Build a transient copy for matching and evidence. Never edit shared database rows."""
    if update is None:
        return order
    snapshot = PurchaseOrder(
        number=order.number,
        supplier_id=order.supplier_id,
        currency=order.currency,
        issued_date=order.issued_date,
        status=order.status,
    )
    for source in order.lines:
        line = OrderLine(
            po_number=order.number,
            number=source.number,
            description=source.description,
            quantity=source.quantity,
            unit=source.unit,
            unit_price=source.unit_price,
            receipts=list(source.receipts),
        )
        snapshot.lines.append(line)
        if line.number != "1":
            continue
        if update == "procurement" and order.number == "PO-001":
            line.unit_price = Decimal(120)
        elif update == "receiving" and order.number == "PO-002" and not line.receipts:
            line.receipts.append(
                Receipt(
                    receipt_id="GR-DEMO-002",
                    po_number=order.number,
                    line_number=line.number,
                    received_date=date(2026, 12, 11),
                    quantity=Decimal(2),
                    unit="C62",
                )
            )
    return snapshot
